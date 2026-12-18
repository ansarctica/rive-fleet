"""Opt-in checks on changing fictional records. Never load the operator workspace.

RIVE_LIVE_API=1 python3 tests/verification_live.py
"""

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
from app import assistant, operations


def variations():
    # One-franc boundaries deliberately keep the question and account constant.
    for amount, expected in (
        (84999, r"\b1 FCFA\b"),
        (85000, r"\b0 FCFA\b"),
        (85001, r"\b1 FCFA\b.*credit|credit.*\b1 FCFA\b"),
    ):
        state = run.fresh()
        operations.record_cash(
            state,
            run.management_report(state),
            {
                "driver": "LBP-09",
                "amount": amount,
                "at": "2027-02-22T07:50",
                "ref": "VERIFY-BOUNDARY",
            },
        )
        yield state, "How much does LB9 owe?", "en", expected, "LBP-09"
    state = run.fresh()
    yield state, "Puis-je relancer LBP-05 ?", "fr", r"preuve|justificatif", "case"
    state["followUps"] = {"LBP-05": {"date": "2027-02-26", "note": "Simulated pause"}}
    yield state, "Puis-je relancer LBP-05 ?", "fr", r"2027-02-26", "followUp-LBP-05"
    state = run.fresh()
    state["decisions"]["claim05"] = {"outcome": "reject", "note": "Fictional review"}
    yield (
        state,
        "Puis-je relancer LBP-05 ?",
        "fr",
        r"autorisée|pouvez relancer",
        "LBP-05",
    )


def main():
    if os.getenv("RIVE_LIVE_API") != "1":
        print("Skipped. Set RIVE_LIVE_API=1 to send fictional data to the paid OpenAI API.")
        return 0
    passed = 0
    for count, (state, question, lang, expected, ref) in enumerate(variations(), 1):
        report = run.management_report(state)
        query = {
            "rev": state["rev"],
            "lang": lang,
            "analyze": True,
            "question": question,
        }
        try:
            response = assistant.answer(report, query)
        except assistant.Failure as error:
            print("FAIL", count, error.code, flush=True)
            if error.code == "capacity":
                return 1
            continue
        text = response["answer"]
        ok = (
            response["model"] == assistant.MODEL
            and re.search(expected, text, re.IGNORECASE)
            and any(k.startswith(ref) for k in response["citations"])
        )
        print("PASS" if ok else "FAIL", count, text, flush=True)
        passed += bool(ok)
    print(passed, "of", count, "passed")
    return int(passed != count)


if __name__ == "__main__":
    sys.exit(main())
