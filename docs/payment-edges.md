# Payment decisions beyond the sample

These are pilot assumptions. See the [dated reconciliation](assumptions-en.md) for the specific exceptions in the provided statement.

| Situation | Accounting and operator action |
| --- | --- |
| Pending provider status | Wait for Wave confirmation. No credit, fees or wallet movement enter the close. Replace the cumulative statement to change a status and explain the change. Incremental imports refuse rewrites. |
| Phone or code conflict | A masked number cannot identify a payer. A code alone requires proof. A name following “pour” can flag a conflict. Lists such as `LBP-09 et 10` flag both accounts. Check the receipt and confirm a single beneficiary. |
| Deposit or daily payment | Review mixed or negative wording such as “hors caution” and an isolated “dépôt”. For a new contract, check unlabelled Wave payments before handover, at least half the deposit on the start day, and an exact half or full deposit in the following seven days unless clearly marked as rent. This is a check, never an automatic deposit based on amount. |
| Split instructions | A receipt has one beneficiary and purpose. It can cover many days under oldest-first allocation. Leave a genuine multi-driver or mixed deposit and rent transfer on hold until finance can document separate postings. |
| Same timestamp | Keep distinct Wave IDs. Resolve their order from the running balances when possible. Otherwise retain source order. Any remaining arithmetic gap stops import. Identical repeated IDs count once. Conflicting IDs and case collisions are rejected. `opening` and `credit` are reserved for allocations. |
| Cash recorded twice | Two different till IDs for the same driver, amount, time and purpose remain posted provisionally. Check the stubs before contacting the driver. Void an extra local entry or correct the existing signed-off receipt. If both are real, document the check. |
| Return of funds | Match a new Wave refund manually to an earlier receipt from the same sender and channel. A named deposit return requires a deposit receipt. A third-party return reverses the verified beneficiary’s original credit. A deposit return reduces deposits only. A payment return recalculates daily allocations. |
| Several partial returns | Each return needs its own link. The total cannot exceed the original amount. A change to the original or the refund can reopen both the link and dependent checks. If there is no eligible receipt, keep the return pending and obtain the missing evidence. |

Run `python3 -m unittest discover -s tests -p test_payment_edges.py` to reproduce these scenarios.
