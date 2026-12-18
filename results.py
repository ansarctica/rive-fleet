"""Generate the assessment exports from the unchanged example, ignoring local decisions."""

import csv
from pathlib import Path

from app.ledger import close
from app.summary import markdown


def generate(dest):
    dest.mkdir(exist_ok=True)
    r = close()
    for lang in ("en", "fr"):
        (dest / f"report-{lang}.md").write_text(markdown(r, lang), encoding="utf-8")

    def write(name, header, rows):
        with (dest / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(header.split())
            w.writerows(rows)

    drivers = r["drivers"].values()
    write(
        "balances",
        "driver name vehicle rate_xof opening_xof expected_xof received_xof balance_xof days_behind deposit_xof",
        (
            [
                d[k]
                for k in [
                    "code",
                    "name",
                    "vehicle",
                    "rate",
                    "opening",
                    "expected",
                    "received",
                    "balance",
                    "behind",
                    "deposit",
                ]
            ]
            for d in drivers
        ),
    )
    write(
        "charges",
        "driver day vehicle reason trips charge_xof outstanding_xof",
        (
            [
                d["code"],
                c["date"],
                c.get("vehicle", ""),
                c["reason"],
                c["trips"],
                c["due"],
                c["left"],
            ]
            for d in drivers
            for c in d["days"]
        ),
    )
    write(
        "transactions",
        "id timestamp channel type payer reference amount_xof fee_xof driver match reversed_xof",
        (
            [
                p["id"],
                p["at"],
                p["source"],
                p["kind"],
                p["name"],
                p["memo"],
                p["amount"],
                p["fee"],
                p["driver"],
                p["method"],
                p.get("reversed", 0),
            ]
            for p in reversed(r["payments"])
        ),
    )
    allocations = [
        [d["code"], tx, c["date"], amt]
        for d in drivers
        for c in d["days"]
        for tx, amt in c["funded"]
    ]
    allocations.extend(
        [p["driver"], p["id"], k, x]
        for p in r["payments"]
        for k, x in p["covers"]
        if k == "credit" or x < 0
    )
    write(
        "allocations",
        "driver receipt covered_day_or_reversal_target amount_xof",
        allocations,
    )
    write(
        "exceptions",
        "case type driver transaction evidence",
        (
            [i[k] for k in ("key", "kind", "driver", "tx", "evidence")]
            for i in r["issues"]
        ),
    )


if __name__ == "__main__":
    generate(Path(__file__).resolve().parent / "results")
