# Rive · Reconciliation decisions

**22 February 2027, 08:00 UTC · Abidjan · XOF**  
[Daily report](../results/report-en.md) · [Français](assumptions-fr.md) · [Source files](../fleet_dataset/) · [Allocation detail](../results/allocations.csv)

> **Original assessment only.** These dated notes use the supplied rates of 11,000 XOF for Economy and 14,000 XOF for Comfort. Changing a rate and running `python3 results.py` updates the reports and CSVs. These notes retain the original figures for comparison.

Confirm the provisional payer links, disputed code, missing receipt and breakdown with operations before requesting payment on those accounts. No funds moved and no reminders were sent.

## What needs verification

| Evidence | Treatment at cutoff | What could change |
| --- | --- | --- |
| **Unidentified payment** · Tanoh Emmanuel, 13 Feb 20:14, `T_DPBC2ZTDETKJLT`, 11,000. No memo or registered number. | Keep in suspense. Ask for the transaction ID or receipt from the intended driver. | Once verified, the driver’s balance falls by 11,000. Fleet debt falls by at most their existing debt. |
| **Conflicting code** · Doumbia Mamadou’s registered number sent 11,000 on 18 Feb at 19:26, `T_CRE6V6FWZLUZ6W`. Memo says LBP-03. Traoré paid separately at 22:42, `T_SQBEU9BR1N9ZVR`. | Credit LBP-13 provisionally. Name, number and normal payment pattern agree. Confirm with both drivers. | Following the memo would leave LBP-13 owing 11,000, LBP-03 in credit by 11,000 and total overdue at 332,000. Net debt would be unchanged. |
| **Konan’s third-party payer** · Koffi Adjoua Marie, number ending 8945. Explicit LBP-04 references on 5, 6 and 19 Feb, “Konan” on 8 and 10 Feb, blank on 9, 11, 12, 13, 18 and 20 Feb. | Credit all 11 receipts of 11,000 to LBP-04. The same number and consistent pattern support the six blank memos. The surname alone gives no link to LBP-09. | Holding all eight receipts without a code would leave LBP-04 owing 88,000, total overdue at 409,000 and suspense at 99,000. Holding only the six blank entries would leave LBP-04 owing 66,000. |
| **Aka’s third-party payer** · Diomande Yacouba, number ending 2717. Four LBP-19 references on 3, 9, 10 and 15 Feb. “Christian” on 19 Feb. | Credit all five receipts of 11,000 to LBP-19. Confirm this payer and Konan’s with the drivers before reusing either relationship. | Holding the name-only entry would leave LBP-19 owing 11,000. |
| **Missing receipt** · On 18 Feb at 09:30, dispatch reported that LBP-05 claimed to have sent 11,000 the previous day. | No supporting Wave entry on 17 Feb. Count 17 receipts of 8,000. The 13 Feb suspense item predates the claim. Request proof and reconcile to the wallet. | A newly verified additional receipt of 11,000 would reduce LBP-05’s debt from 68,000 to 57,000. |
| **Disputed breakdown** · DT-06, V-18 on 17–19 Feb. No garage inspection. Dispatch could not reach the driver on 18 Feb. Yango shows 9, 10 and 13 trips on the respective days. | Keep all three charges. Confirm who drove and check garage records before following up. | Waiving all three would clear LBP-18 and lower total overdue to 288,000. |

Each alternative changes one assumption at a time. The baseline keeps **321,000 overdue**, **30,000 in credit** and **11,000 in suspense** separate.

## Dates, charges and credits

- Apply the [fleet rules](../fleet_dataset/README.md) in Abidjan time. Include both contract and assignment endpoints. Charge 1–21 February, Monday to Saturday. Include receipts through 08:00 on 22 February. LBP-20’s 14,000 at 07:41:12 on 22 February cleared Saturday 20 February. At midnight the fleet would still have had 335,000 overdue.
- Of 378 potential vehicle-days (21 × 18), six precede V-21’s start on 8 February, one falls in the V-09 handover gap on 11 February and five qualify for waivers. **312 Economy days × 11,000 + 54 Comfort days × 14,000 = 4,188,000**.
- LBP-09 returned V-09 on 10 February. Charge nine days including the 10th. Opening debt of 44,000 plus 99,000 due less 38,000 by departure and 10,000 each on 15 and 20 February leaves 85,000. LBP-21 begins a separate account on 12 February, with eight billable days. LBP-22 starts on 8 February, with twelve.
- Apply the oldest unpaid amount first, even when the memo names a different day. Treat January debt as a single opening item. Apply opening credits before new receipts. Roll any surplus into later charges, then retain the credit. A payment date and the date it covers may differ.
- LBP-07 started with 12,000 in credit and paid 15,000 on each of 18 days against a 14,000 rate. Keep the resulting 30,000 credit available until the ownership agreement specifies its use. LBP-17’s 11,000 opening credit covered 1 February.
- LBP-03’s 22,000 on 6 February covers 5–6 February. LBP-06’s three 66,000 receipts each cover six days. LBP-16’s three 16,000 Saturday payments reduce her 33,000 opening debt by 15,000 overall. LBP-10 paid 9,000 on 11 February and LBP-21 paid 8,000 on 17 February. Their 2,000 and 3,000 shortfalls carry forward to 20 February under oldest-first allocation.

## Downtime and Yango checks

Billing uses evidence for the whole day. Availability at 08:00 is a separate question. V-06 returned at 11:00 on 3 February but the start time is missing. Dispatch first mentioned V-15 at 09:05 that day and V-14 at 12:10 on 16 February. These later reports alone cannot establish which cars were out at 08:00.

| Log | Evidence and decision |
| --- | --- |
| DT-01 · V-06 · 3 Feb | Vehicle returned at 11:00 after maintenance. Yango shows nine trips. Charge the day. |
| DT-02 · V-15 · 3–4 Feb | Plate 4626 CB 01. Company transport card missing. Dispatch confirmed release on the evening of 4 Feb and work restarting on 5 Feb. No trips on either impound day. Waive 22,000. |
| DT-03 · V-08 · 9–11 Feb | Open-ended clutch repair. Dispatch confirmed on 11 Feb at 15:22 that service would resume next morning. No Yango activity on 9–11 Feb, then 17 trips on 12 Feb. Waive 33,000. The garage payout is a company expense. |
| DT-04 · V-01 · 14 Feb | Sunday maintenance. This day was already free. |
| DT-05 · V-14 · 16–18 Feb | Plate 2940 FK 01. The incident report assigns fault to the driver. Keep 33,000 due despite three days without trips. Do not add an unpriced repair. |
| DT-06 · V-18 · 17–19 Feb | See the disputed breakdown above. The 20 Feb chat reports the car working again. |
| LBP-11 · 15–20 Feb | Six days without trips. The 16 Feb chat reports illness. Personal absence remains billable, including 15 Feb with no documented vehicle issue. |

The 376 Yango rows reconcile to 5,679 trips and 13,066,700 gross fares, including 8,466,800 cash fares. Passenger fares provide activity evidence only. Five drivers worked Sunday 21 February. No Sunday charge applies.

- The register lacks LBP-19’s Yango ID. Link 21 records by plate 4443 PA 01 during the assignment and the consistent name “Christian A.”. Verify ID `d680975d9bcf2213388e97eb42e88d51` before updating the register.
- LBP-05 logged 405 trips, 940,100 gross fares and at least 14 online hours on 3, 4, 9 and 13 February. Check the 15.4-hour peak and discuss the short payments. Online hours do not establish continuous driving or disposable income.

## Payment controls

1. Normalize Ivorian numbers to ten digits, retaining the initial zero. Check both registered lines, including nine LBP-10 payments from the second number. Read codes such as LBP07 and LBP4. A new sender with a code still needs verification. The payer exceptions above apply only to this export. Hold new conflicts for review.
2. From 328 Wave rows, count `T_BHGSGQ9S3I1Q9A` once. The two identical copies on 17 February have the same wallet balance. Keep distinct IDs sharing a timestamp, such as LBP-10 and LBP-17 on 5 February at 22:10:18.
3. Sanogo’s two 14,000 receipts on 5 February have separate IDs. Link the refund `T_GAUEXFMOYWTX80` on 6 February to the second, `T_49IIOJ767BH9VI` at 20:38:14. Keep both signed entries for daily collections. Only the first payment covers a charge.
4. Separate Ehui’s 100,000 deposit on 11 February and Zadi’s two 50,000 deposits on 6 and 8 February. At 08:00 on 8 February, Zadi was current on daily payments but 50,000 short of the required deposit. The remainder arrived at 08:02:51. Confirm the handover time. Earlier drivers’ deposits cannot be established from this period.
5. Count only **Caisse Bureau** confirmations. Bamba’s nine cash payments on 2, 4, 6, 10, 12, 13, 16, 19 and 20 February total 163,000. The 17:35 correction on 10 February replaces 22,000 at 17:12 with 20,000. Add Wave receipts of 22,000 and 11,000 on 9 and 18 February. Gross credit is 196,000.

## Driver app examples outside the assessment totals

The signed-in driver sees the same balance and allocations as the manager for their own account. Days behind express the debt in daily payments. For LBP-09, 85,000 ÷ 11,000 gives **7.73 days** even after departure.

- **Reporting a payment.** If LBP-11 reports paying 11,000 at the office, the debt stays at 66,000 and reminders pause. The manager checks the till. Recording a verified new receipt reduces the debt to 55,000 and covers 15 February. Linking the claim to that receipt tells the driver it was matched without changing the balance again. Voiding the receipt restores the debt and reopens the claim. A Wave claim also requires separate evidence from the correct channel. A dispute pauses reminders without automatically waiving a charge.
- **Simulating a payment.** A driver signed into the separate test workspace can simulate a Wave payment on an eligible account. The test receipt changes only that workspace. No funds move and no WhatsApp message leaves Rive.
- **Illustrative ownership only.** The supplied files contain no purchase terms. Suppose a manager enters an example for LBP-11 on V-11 from 1 February, with a 1,000,000 XOF target and a 25% share. The 132,000 allocated to eligible days contributes **33,000**. A further 11,000 allocated to 15 February raises that to **35,750**. Ownership tracking leaves daily debt unchanged.

Use the share in force on the day covered. Combine partial receipts for that day after corrections and refunds, round the contribution down to whole XOF and cap it at the remaining target. Exclude deposits, opening items, unused credit, waived days and days on another vehicle. A pause or termination excludes days from its effective date. Earlier eligible days can still receive late payments. A higher target applies only going forward. Handover transfers no progress to the next driver. The example makes no promise about ownership, refunds on departure or completion dates. See the [implementation notes](04-Implementation.md) for limits.

## Independent controls

| Check | Reconciliation in XOF |
| --- | ---: |
| Wave wallet, including company movements | 1,250,000 opening + 4,044,000 merchant receipts + 500,000 transfer − 235,000 payouts − 14,000 refund − 42,790 fees = **5,502,210** |
| Assigned Wave receipts | 4,044,000 − 200,000 deposits − 11,000 suspense − 14,000 refund = **3,819,000** |
| Total driver receipts | 3,819,000 Wave + 163,000 office cash = **3,982,000** |
| Expected including January | 4,188,000 charges + 108,000 opening debt − 23,000 opening credits = **4,273,000** |
| Net balance | 4,273,000 − 3,982,000 = **291,000** = 321,000 overdue − 30,000 credit |

The opening wallet amount is inferred from the first movement. All 327 unique running balances reconcile. The company bears 40,440 in merchant fees and 2,350 in payout fees. The two payouts are 185,000 to the garage and 50,000 for office costs.

An independent pass through the raw exports grouped receipts by payer, checked the cash correction and counted contract days and waivers separately. [Regression tests](../tests/test_reconciliation.py) preserve all 22 control balances and verify daily receipts, wallet movements, allocations, cutoffs and isolated simulations. They verify consistency with these stated decisions. The assessor’s private answer key was unavailable.
