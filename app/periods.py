"""Resolve a single reporting interval against the frozen GMT desk clock."""

import re
import unicodedata
from datetime import date, timedelta

from . import dated

_EN = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
_FR = ["un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix"]
_COUNT_WORDS = {
    word: n for words in (_EN, _FR) for n, word in enumerate(words, start=1)
}
_COUNT_WORDS["une"] = 1
_WEEKS = (
    rf"(?:last|past|previous) (?P<weeks_en>[1-9]\d?|{'|'.join(_EN)}) "
    r"(?:(?:full|completed|calendar) )?weeks?|"
    rf"(?P<weeks_fr>[1-9]\d?|une|{'|'.join(_FR[1:])}) "
    r"(?:(?:dernieres?|precedentes?) semaines?(?: completes?)?|semaines? precedentes?)"
)
_SPAN = re.compile(
    r"\b(?:(?P<today>today|aujourd.hui)|(?P<yesterday>yesterday|hier)|"
    r"(?P<week>this week|week to date|cette semaine|semaine en cours)|"
    r"(?P<previous>last week|previous week|la semaine (?:derniere|precedente)|semaine derniere)|"
    rf"(?P<weeks>{_WEEKS})|"
    r"(?P<month>this month|month to date|ce mois(?:-ci)?)|"
    rf"(?P<rolling>(?:(?:last|past) (?P<en>[1-9]\d?|{'|'.join(_EN)}) (?:calendar )?days?|"
    rf"(?P<fr>[1-9]\d?|{'|'.join(_FR)}) derniers? jours?(?: calendaires?)?)"
    # An explicit inclusion confirms the default endpoint. Do not absorb a
    # second interval ("and today"), an exclusion or a different endpoint.
    r"(?:,? (?:(?:including|counting) today|"
    r"(?:y compris|en comptant|(?:en )?incluant) aujourd.hui|"
    r"aujourd.hui (?:inclus|compris)))?)|"
    r"(?P<period>this period|current period|whole period|full period|cette periode|periode en cours))\b"
)
# A stray constraint must not turn a failed parse into a whole-fleet comparison.
_EXTRA = re.compile(
    rf"\d|\b{dated._MONTH}|\b(?:tomorrow|since|until|ytd|yesterday|as of|"
    r"weeks?|months?|weekends?|weekdays?|quarters?|years?|"
    r"hier|demain|depuis|semaines?|mois|week-ends?|trimestres?|annees?|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|"
    r"morning|afternoon|evening|noon|midnight|matin|midi|minuit|soir)\b"
)
_COUNT = re.compile(
    r"\b(?:top[\s-]*(?:\d{1,2}|sept)|\d{1,2} (?:(?:top|best|highest|meilleurs?) )?"
    r"(?:drivers|earners|chauffeurs))\b"
)
# Never interpret an unsupported interval as the whole close. This also
# guards the unfiltered ranking and comparison operations.
_OTHER_SPAN = re.compile(
    r"\b(?:(?:last|past|prior|previous|next|first|premier\w*|dernier\w*) "
    r"(?:[\w-]+ ){0,4}(?:days?|jours?|hours?|heures?)|"
    r"\w+ (?:derniers?|prochains?) (?:jours?|heures?)|days? ago|il y a \w+ jours?)\b"
)


def _normalize(question):
    text = unicodedata.normalize("NFKD", question.casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(text.split())


def _clean(question):
    return _COUNT.sub("top", _normalize(question))


def week_subject(question):
    """Remove a single, already resolved week phrase at either edge of a question."""
    text = _normalize(question).rstrip(" ?!.")
    match = _SPAN.search(text)
    if not match or not (match["previous"] or match["weeks"] or match["week"]):
        return ""
    before, after = text[: match.start()].strip(), text[match.end() :].strip()
    prefix = (
        r"(?:for|during|over|in|of|from|sur|pendant|durant|pour|des|ces|au cours de)"
    )
    article = r"(?:the|les|ces)"
    connector = rf"(?:(?:{prefix} )?{article}|{prefix})"
    if not before or re.fullmatch(connector, before):
        return after.lstrip(", ")
    if not after:
        return re.sub(rf" {connector}$", "", before).rstrip(", ")
    return ""


def restricted(question):
    """Guard legacy whole-close operations, including malformed date filters."""
    text = dated._CODE.sub("driver", _clean(question))
    return bool(_SPAN.search(text) or _EXTRA.search(text) or _OTHER_SPAN.search(text))


def resolve(payload):
    """Inclusive ISO bounds, or None for incomplete, conflicting or unclear dates.

    An unqualified new analysis may use the whole close. A follow-up needs
    an explicit interval, since its prior question might have narrowed it.
    """
    facts = payload["close"]
    text = _clean(payload["question"])
    if (
        "[outside scope]" in text
        or any(c.upper() not in facts["focus"] for c in dated._CODE.findall(text))
        or facts.get("suggestedNames")
        or facts.get("ambiguousNames")
    ):
        return None
    text = dated._CODE.sub("driver", text)
    spans = list(_SPAN.finditer(text))
    first = date.fromisoformat(facts["start"])
    end = date.fromisoformat(facts["cutoffGMT"][:10])
    if _OTHER_SPAN.search(_SPAN.sub(" ", text)):
        return None
    if not spans:
        if explicit := dated.window(dict(payload, question=text)):
            if _EXTRA.search(dated._POINT.sub(" ", text)):
                return None
            return explicit
        if payload.get("history") or _EXTRA.search(text):
            return None
        return first.isoformat(), end.isoformat()
    if len(spans) != 1:
        return None
    match = spans[0]
    rest = text[match.end() :]
    if match["week"] or match["previous"]:
        rest = re.sub(r"\b(?:that week|the same week|cette meme semaine)\b", "", rest)
    if _EXTRA.search(text[: match.start()] + " " + rest):
        return None
    if re.search(
        r"\b(?:before|after|until|since|avant|apres|depuis|prior to)(?: the| les)?\s*$",
        text[: match.start()],
    ):
        return None
    count = 1
    if match["weeks"] or match["rolling"]:
        # A compound number or a count of working periods isn't a calendar span.
        if re.search(
            r"(?:\w-|\b(?:ou|et|vingt|trente|quarante|cinquante|soixante|cent) |"
            r"\b(?:deux|trois|quatre|cinq|six|sept|huit|neuf) a )$",
            text[: match.start()],
        ) or re.match(
            r" (?:ago|earlier|from|ending|ended|worked|recorded|observed|available|"
            r"of (?:work|operation\w*|activity|service|trading|available|recorded|data)|"
            r"with (?:trips|activity|records|data)|ouvr\w*|travaill\w*|factur\w*|complets?|"
            r"de (?:service|travail|donnees)|d['’](?:activite|exploitation)|"
            r"avec (?:des )?(?:courses|donnees|releves))\b",
            rest,
        ):
            return None
        number = match["weeks_en"] or match["weeks_fr"] or match["en"] or match["fr"]
        count = int(number) if number.isdecimal() else _COUNT_WORDS[number]
    if match["today"]:
        start = end
    elif match["yesterday"]:
        start = end = end - timedelta(days=1)
    elif match["previous"] or match["weeks"]:
        # Weeks are complete Monday–Sunday blocks. Rolling days, below,
        # include the partial cutoff day and have a different endpoint.
        end -= timedelta(days=end.weekday() + 1)
        start = end - timedelta(days=7 * count - 1)
    elif match["week"]:
        start = end - timedelta(days=end.weekday())
    elif match["month"]:
        start = end.replace(day=1)
    elif match["rolling"]:
        start = end - timedelta(days=count - 1)
    else:
        if payload.get("history"):
            return None
        start = first
    if start < first or start > end:
        return None
    return start.isoformat(), end.isoformat()
