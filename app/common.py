import re
from datetime import date, datetime, timedelta, timezone

DAY = timedelta(days=1)


def parse_day(s):
    return (
        datetime.strptime(s, "%d/%m/%Y").date() if "/" in s else date.fromisoformat(s)
    )


def instant(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t


def phone(s):
    digits = re.sub(r"\D", "", s)
    if len(digits) == 15 and digits.startswith("00225"):
        digits = digits[2:]
    if len(digits) == 13 and digits.startswith("225"):
        digits = digits[3:]
    return digits if len(digits) == 10 else ""


def require(ok, msg):
    if not ok:
        raise ValueError(msg)
