# Calendar and vehicle decisions

Rive uses the Abidjan date of the close. Charges run through yesterday. Payments count through the exact cutoff. The supplied opening balances remain anchored to 31 January 2027.

## Change a calendar

Edit a copy of [rules.json](../app/rules.json). For example, these properties make 1 February free, open Sunday 14 February and change Economy rates from 15 February.

```json
{
  "free_dates": ["2027-02-01"],
  "billable_dates": ["2027-02-14"],
  "rates_from": {"2027-02-15": {"Economy": 12000}}
}
```

Keep the other properties. Restart the server or rebuild the standalone file. Verify any changes to prior charges before using a revised balance.

- The weekly calendar uses Monday 0 through Sunday 6. The two optional date lists override it. A date in both lists stops the close. A newly billable Sunday still requires the usual downtime checks.
- Rates are positive whole XOF. The latest effective change for a category wins. Two rates for the same category on the same date are rejected. Use ISO dates.
- The default limit of 1,830 days from the opening date protects against accidental far-future cutoffs. Set `max_close_days` to change it. Imports still need cumulative coverage. For longer histories, allow for the memory to rebuild every assigned day.

## Resolve exceptions

| Situation | Treatment |
| --- | --- |
| Vehicle handover | Contract and assignment endpoints are inclusive. Overlapping assignments for a car or driver are rejected, including planned changes. Record the last working day and the next start on separate dates. A missing assignment triggers review without adding a charge. |
| Rate changes this morning | Today's rate determines whether a receipt is below tariff. Arrears use the latest rate in the closed schedule. A former driver's payments still clear old debt. |
| Uncertain trip identity | Case, spaces and hyphens can vary in plates. Colliding plate keys stop the import. When the register has no Yango ID, a provisional match requires one consistent profile unique to that driver. Conflicting observations stay out of driver earnings. |
| Disputed downtime | Trips, online time, fares inconsistent with zero trips, a substitute plate or missing fleet coverage prevent relief on the affected dates. Check dispatch and the garage. Correct the source or split a mixed incident by day before approving relief. Changed assignment, tariff or plate evidence can reopen a manual waiver on import. |
| Insurance | The last recorded date is inclusive. The warning starts 30 days before expiry. Blank or invalid dates need confirmation. Verify with dispatch and record any actual downtime separately. |
| Deposit on an older account | Verify the opening deposit against historical records. Only signed deposit movements in this period are known. They never reduce the daily debt. |

Run `python3 -m unittest discover -s tests -p test_calendar_edges.py` for date, handover and evidence checks.
