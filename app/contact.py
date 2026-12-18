"""One policy for the worklist, reports and Ask Rive. Never change the balance."""

# A wallet discrepancy without a known account can affect the entire close.
# Anonymous incoming money is different. Keep it apart until there is evidence.
COLLECTIVE = {"wallet", "importChange", "refundLink", "claim", "cashCheck"}
ADVISORY = {"duplicate", "illness", "message"}


def scope(case):
    codes = {case["driver"], *case.get("affected", [])} - {""}
    return not codes and case["kind"] in COLLECTIVE, codes


def contact_plan(report):
    """Keep evidence checks and dates independent, even when both apply."""
    cases = {code: [] for code in report["drivers"]}
    for item in report["issues"]:
        if item["decision"]:
            continue
        everyone, affected = scope(item)
        for code in cases if everyone else affected:
            if code in cases:
                cases[code].append(item)
    plans = {}
    for code, d in report["drivers"].items():
        blocking = [q for q in cases[code] if q["kind"] not in ADVISORY]
        waiting = (d.get("followUp") or {}).get("status") == "waiting"
        plans[code] = {
            "cases": [q["key"] for q in cases[code]],
            "holds": [q["key"] for q in blocking],
            "waiting": waiting,
            "ready": d["balance"] > 0 and not blocking and not waiting,
        }
    return plans
