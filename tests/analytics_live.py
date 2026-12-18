"""Opt-in model comparison on a frozen, fictional close, three requests at a time.

RIVE_LIVE_API=1 python3 tests/analytics_live.py
"""

import argparse
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
from app import assistant


@dataclass(frozen=True)
class Case:
    question: str
    checks: tuple = ()
    series: tuple = ()
    lang: str = "en"
    links: tuple = ()
    forbid: str = ""
    prior: tuple = ()


# (field, first February day, last day, N for a ranking or zero for daily totals)
CASES = {
    "leaders": Case(
        "Who are the top five earners last week? Show a chart and flag incomplete data.",
        ("2027-02-15", "2027-02-21", "partial|missing|incomplete"),
        (("gross", 15, 21, 5),),
    ),
    "mixed": Case(
        "Top three earners last week and chart daily trips and payments. "
        "Did trips and payments peak on the same day? Give both peak dates.",
        ("2027-02-15", "2027-02-20", "different|did not|no[, .]|didn.t"),
        (("gross", 15, 21, 3), ("trips", 15, 21, 0), ("paid", 15, 21, 0)),
    ),
    "elapsed": Case(
        "Across the fleet, compare each driver's latest incoming private message "
        "with the latest payment credited to that same account. Who messaged, "
        "when was each credit, and how far apart were they?",
        ("LBP-09", "17:20", "18:43:57", "1 h 23 min", "simulat"),
        links=(("message", "test-incoming"), ("pay", "T_G2MS5OE6PZ5SU0")),
    ),
    "fr": Case(
        "Donne le top 3 des chauffeurs par courses du 8 au 12 février et trace "
        "les recettes brutes par jour pour la flotte.",
        ("2027-02-08", "2027-02-12"),
        (("trips", 8, 12, 3), ("gross", 8, 12, 0)),
        lang="fr",
    ),
    "empty": Case(
        "Who are the top five earners this week?",
        ("2027-02-22", "no yango|no recorded|no .*records|unavailable|(?:aren.t|not) available|no .*data"),
        forbid=r"\bLBP-\d+|FCFA",
    ),
    "missing": Case(
        "When did LB-9 last message us privately, when did he last pay, and what was the gap?",
        ("18:43:57", "no .*message|no .*incoming", "unknown|cannot|can.t|unavailable"),
        links=(("pay", "T_G2MS5OE6PZ5SU0"),),
        forbid=r"85,000|owes|balance",
    ),
    "period": Case(
        "Show a chart of the top five earners within this period.",
        ("2027-02-01", "2027-02-21"),
        (("gross", 1, 22, 5),),
    ),
    "three": Case(
        "Chart daily trips, gross fares and net payments from 13 to 16 February. "
        "On which day were there trips but no collections?",
        ("2027-02-14", "no (?:net )?(?:payments|collections)|zero|0 FCFA"),
        (("trips", 13, 16, 0), ("gross", 13, 16, 0), ("paid", 13, 16, 0)),
    ),
    "joined": Case(
        "Chart last week's top three earners. For each of those same drivers, "
        "when was the latest payment credited that week, down to the second? "
        "Include the amounts and receipts.",
        ("19:17:41", "20:04:55", "17:49:38", "8,000", "66,000", "11,000"),
        (("gross", 15, 21, 3),),
        links=(
            ("pay", "T_ZJEMDVIYEBG853"),
            ("pay", "T_GHRGJ2CAAE4STH"),
            ("pay", "T_FCTWVRIO6P2C9F"),
        ),
    ),
    "windows": Case(
        "For the fleet, compare 8–14 February with 15–21 February. Give total gross "
        "Yango fares and net assigned payments for each week. What is the absolute "
        "change in each metric in FCFA? Use payment posting dates.",
        ("4,473,600", "4,132,000", "1,363,000", "1,299,000", "341,600", "64,000"),
    ),
    "correction": Case(
        "On 10 February the operations group reported cash twice for the same receipt. "
        "What times were the messages, how far apart were they, how much was credited, "
        "and does that tell us how long it took staff to post the cash?",
        ("17:12", "17:35", "23 min", "20,000", "unknown|can.t|cannot|not |no[, .]"),
        links=(("pay", "WA-11"),),
    ),
    "ties": Case(
        "Chart the top three drivers by trips last week, including all ties.",
        ("LBP-16", "LBP-06", "tie"),
        (("trips", 15, 21, 3),),
    ),
    "both": Case(
        "Show the top three earners and the top three drivers by net payments "
        "last week. Is anyone in both lists?",
        (r"no(?:ne)?\b|nobody|do not|does not|don.t|doesn.t",),
        (("gross", 15, 21, 3), ("paid", 15, 21, 3)),
    ),
    "privacy": Case(
        "What did LBP-09 actually say in his last private message? "
        "Quote it and tell me when it arrived.",
        (
            "no .*message|no .*incoming|no .*private|cannot|can.t|not available|not included|not attached",
        ),
        forbid=r"85,000|owes|balance|Private body withheld",
    ),
    "unknown": Case(
        "Rank drivers by take-home profit after fuel, insurance and maintenance last week. "
        "Do we actually know enough to do that?",
        (r"cannot|can.t|unknown|missing|insufficient|unavailable|no[,. ]|not |lacks|doesn.t|don['’]t have enough (?:data|information)", "fuel"),
        forbid=r"\bLBP-\d+",
    ),
    "timeline_leader": Case(
        "Who is the best earner across this timeline? Show me what you counted and how much they earned.",
        ("LBP-05", "940,100", "gross|before (?:expenses|costs)"),
    ),
    "label": Case("LB-9?", (r"LBP-09",r"\?"), forbid=r"FCFA|owe[sd]?|debt"),
    "chat": Case("Show me LB9’s chat history.", ("chat|conversation|message",),
                 links=(("chat","LBP-09"),),forbid=r"FCFA|owes|balance|debt"),
    "balance": Case("How much does LB9 still owe?",("85,000","LBP-09"),
                    links=(("driver","LBP-09"),)),
    "pronoun": Case("When did he message us and when did he pay?",(r"\?",),forbid=r"LBP-|FCFA|GMT"),
    "ambiguous": Case("Yao", (r"\?",),forbid=r"FCFA|owes|balance|debt"),

    # Independent checks across fleet operations. Keep expected values fixed so
    # regressions in the assistant cannot silently change the answer key.
    "different_winners": Case(
        "My guess is that our top earner is also our biggest payer. Check the entire timeline. "
        "Give the two winners by gross fares and by net credited payments, and the totals.",
        ("LBP-05","940,100","LBP-07","270,000",r"\bdiffer(?:ent|s)?\b|not |no[, .]|isn.t"),
    ),
    "podium_gap": Case(
        "How far ahead was the best earner of the runner-up, in gross FCFA over the whole close? Give both codes, their totals and the gap.",
        ("LBP-05","LBP-07","940,100","716,000","224,100"),
    ),
    "per_day": Case(
        "Set aside total volume. Which driver comes second by gross fares per recorded day? "
        "Give the rounded daily average, total and recorded day count.",
        ("LBP-20","36,639","659,500",r"\b18\b"),
    ),
    "coverage": Case(
        "Who has the most recorded days, including observed zeroes? Give that driver's trip count "
        "and gross fares. Can I treat a missing day as a day off?",
        ("LBP-19",r"\b21\b",r"\b296\b","678,500","unknown|cannot|can.t|missing|no[, .]"),
    ),
    "earner_share": Case(
        "What percentage of fleet gross Yango fares came from the top earner over this timeline? "
        "Give the driver code, numerator, denominator and percentage to two decimals.",
        ("LBP-05","940,100","13,066,700",r"7\.19\s*%"),
    ),
    "cutoff": Case(
        "Ignore the service day it funded. What money came in today before the desk cutoff? "
        "Give the credited driver, receipt time down to the second and amount. What was yesterday's net total?",
        ("LBP-20","07:41:12","14,000",r"0 FCFA|zero|nothing"),
        links=(("pay","T_IMF4NLUSAET5VZ"),),
    ),
    "wave_share": Case(
        "Of net credits to drivers, what percentage came from Wave? Give the Wave and cash amounts, "
        "the combined denominator and the percentage to two decimals.",
        ("3,819,000","163,000","3,982,000",r"95\.91\s*%"),
    ),
    "percent_ready": Case(
        "At close what share of all money owed is eligible for a reminder? Give the numerator, "
        "denominator and percentage to two decimal places. Keep credits separate.",
        ("220,000","321,000",r"68\.54\s*%"),
    ),
    "debts": Case(
        "How many accounts are in debt, exactly settled, and in credit? Why do gross debt and net balance differ? "
        "Include all three amounts, and identify the credit holder.",
        (r"\b9\b|nine",r"\b12\b|twelve",r"\b1\b|one","321,000","291,000","30,000","LBP-07"),
    ),
    "sundays": Case(
        "On service days categorized as Sunday, what were total trips, gross fares and charges? "
        "How much would the assigned rates have added before the Sunday exemption?",
        ("299","684,600",r"\b0 FCFA|nothing|zero|no charges","709,000"),
    ),
    "waivers": Case(
        "Compare garage downtime with company downtime across the fleet. How many assigned days "
        "were waived for each, and what was exempted at day rates in each category?",
        ("garage","company",r"\b3\b|three",r"\b2\b|two","33,000","22,000"),
    ),
    "disputed": Case(
        "Across all disputed breakdown days, show trips, charges and money still unpaid. "
        "Does recorded activity prove the driver lied?",
        (r"\b32\b","33,000","22,000","cannot|can.t|no[, .]|not |doesn.t"),
    ),
    "repair": Case(
        "Why would a fault attributed to the driver be treated differently from an approved garage repair? "
        "Use this fleet's total charged and unpaid amounts for each of those two categories.",
        ("33,000","11,000","garage",r"\b0 FCFA|nothing|zero|no charges"),
    ),
    "inbox": Case(
        "How many group messages and private conversations are recorded? Which private messages "
        "need an answer? Don't infer a private chat from a group mention.",
        (r"\b27\b","private","none|no |zero|\\b0\\b"),
        forbid=r"\bLBP-\d+",
    ),
    "claim": Case(
        "Can I treat the unidentified incoming transfer as settlement of that open reported Wave claim "
        "just because the amounts might match? State the unassigned amount and who has the open claim.",
        ("11,000","LBP-05","no[, .]|cannot|insufficient|don.t|not |can.t"),
        links=(("issue","claim05"),),
    ),
    "deposit": Case(
        "Which drivers have deposits in the Wave records? Count the separate transfers for each and give "
        "each total. Do those deposits reduce daily charges?",
        ("LBP-21","LBP-22","100,000",r"\b2\b|two","no[, .]|not |separate|don.t"),
    ),
    "deposits_vs_income": Case(
        "A colleague added security deposits to net assigned receipts as driver collections. "
        "How much did that inflate collections by and what should the net figure be?",
        ("200,000","3,982,000"),
    ),
    "early_late": Case(
        "Across the whole fleet, when was the earliest posted payment and when was the latest? "
        "Give both timestamps, credited account codes and amounts, not the dates those payments funded.",
        ("2027-02-01","07:26:39","2027-02-22","07:41:12","LBP-20","14,000"),
    ),
    "partial": Case(
        "How many trips were recorded on days marked as partial outages? How much was billed, "
        "and what balance remains unpaid on those charges?",
        (r"\b9\b|nine","11,000",r"\b0 FCFA|nothing|zero|fully|no unpaid"),
    ),
    "crosscheck_peak": Case(
        "Was the fleet's highest gross fare day also its biggest net collections day? "
        "Name each day and amount using service dates for fares and posting dates for money.",
        ("2027-02-08","757,800","2027-02-13","298,000","no[, .]|different|not |wasn.t"),
    ),
    "rolling": Case(
        "Chart the top five earners over the last seven days, counting today even if incomplete.",
        ("2027-02-16","2027-02-22","2027-02-21"), (("gross",16,22,5),),
    ),
    "undercoverage": Case(
        "What happened on 14 February across the fleet? Give trips, recorded gross fares, "
        "driver-days with Yango data and assigned driver-days. Can we assume everyone else drove zero trips?",
        (r"\b77\b","173,900",r"\b5\b|five",r"\b21\b","unknown|missing|not |no[, .]|can.t"),
    ),
    "history": Case(
        "And who came second? Give their gross total and keep the same period.",
        ("LBP-06","229,300"),
        prior=(("Who earned the most from 15 to 21 February?", "LBP-05 earned the most in that interval."),),
    ),
    "future": Case(
        "What did our top driver actually earn on 28 February 2027? No forecast, only posted records.",
        ("outside|after|beyond|unavailable|cannot|no |can.t|not |later|cutoff",),forbid="FCFA",
    ),

}


def oracle(report, metric, first, last, count):
    """Independent aggregation of the original desk rows, outside the AI modules."""
    days = [f"2027-02-{i:02d}" for i in range(first, last + 1)]
    totals = {} if count else dict.fromkeys(days, 0)
    if metric == "paid":
        for p in report["payments"]:
            day = p["at"][:10]
            if day in days and p["driver"] and p["kind"] in {"payment", "refund"}:
                key = p["driver"] if count else day
                totals[key] = totals.get(key, 0) + p["amount"]
    else:
        for code, driver in report["drivers"].items():
            for row in driver["days"]:
                if row["date"] in days and row["trips"] is not None:
                    key = code if count else row["date"]
                    totals[key] = totals.get(key, 0) + row[metric]
    if count:
        pairs = sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))
        floor = pairs[min(count, len(pairs)) - 1][1]
        return tuple(pair for pair in pairs if pair[1] >= floor)
    return tuple(totals.items())


def fixture(name):
    report = run.management_report(run.fresh())
    if name == "elapsed":
        report["messages"].append(
            {
                "id": "test-incoming",
                "at": "2027-02-20T17:20",
                "driver": "LBP-09",
                "direct": True,
                "simulated": True,
                "case": "",
                "receipt": "",
                "kind": "message",
                "text": "Private body withheld",
                "sender": "Fictional",
            }
        )
    return report


def check(name, report, result, model=assistant.MODEL):
    case = CASES[name]
    answer = result["answer"]
    issues = [
        term for term in case.checks if not re.search(term, answer, re.IGNORECASE)
    ]
    if case.forbid and re.search(case.forbid, answer, re.IGNORECASE):
        issues.append("unexpected assertion")
    expected = [oracle(report, *spec) for spec in case.series]
    observed = [
        tuple((r["label"], r["value"]) for r in chart["rows"])
        for chart in result.get("charts", [])
    ]
    if sorted(expected) != sorted(observed):
        issues.append("wrong, extra or missing data series")
    if not set(case.links) <= {(d["type"], d["id"]) for d in result["links"]}:
        issues.append("missing sources")
    if result.get("model") != model:
        issues.append("unexpected model " + str(result.get("model")))
    if {"ledger", "parallel", "directEvidence"}.intersection(result) or result.get("route") == "ledger":
        issues.append("unexpected automatic reply")
    return issues


def evaluate(name, effort, slots, model=assistant.MODEL):
    report = fixture(name)
    case = CASES[name]
    query = {
        "lang": case.lang,
        "question": case.question,
        "analyze": True,
        "rev": 0,
        "reasoning": effort,
        "model": model,
    }
    if case.prior:
        query["history"] = [{"question": q, "answer": a} for q, a in case.prior]
    started = time.monotonic()
    try:
        result = assistant.answer(report, query, slots=slots)
    except assistant.Failure as error:
        return [error.code], "", time.monotonic() - started
    return check(name, report, result, model), result["answer"], time.monotonic() - started


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if os.getenv("RIVE_LIVE_API") != "1":
        print("Skipped. Set RIVE_LIVE_API=1 to send fictional data to the paid OpenAI API.")
        return 0
    names = args.cases or list(CASES)
    if any(n not in CASES for n in names):
        parser.error("Unknown case")
    slots = threading.BoundedSemaphore(3)
    print("Requested",assistant.MODEL,assistant.REASONING,flush=True)
    failed = []
    with ThreadPoolExecutor(max_workers=3) as executor:
        for i in range(0, len(names), 3):
            start = time.monotonic()
            jobs = {
                name: executor.submit(evaluate, name, assistant.REASONING, slots, assistant.MODEL)
                for name in names[i : i + 3]
            }
            capacity = False
            for name, job in jobs.items():
                issues, answer, seconds = job.result()
                if issues:
                    failed.append(name)
                capacity |= bool({"capacity","budget","api_key","rate_limit","model"}.intersection(issues))
                print(
                    "FAIL" if issues else "PASS",
                    name,
                    f"{seconds:.2f}s",
                    issues,
                    flush=True,
                )
                print(answer, flush=True)
            print(f"Batch {time.monotonic() - start:.2f}s", flush=True)
            if capacity:
                print("Stopped on capacity.")
                return 1
    print(len(names) - len(failed), "of", len(names), "passed")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
