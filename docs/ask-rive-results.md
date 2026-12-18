# Ask Rive speed and accuracy

## Hosted check · 18 December 2026

In one Chrome run on the fresh sample fleet, “top 5 earners last 3 weeks” took **1.57 seconds** from pressing Ask to seeing the chart. GPT-6 Luna confirmed Fast mode. The estimated cost was $0.000191. The answer covered 1–21 February and linked 111 records. All five bars opened the expected accounts. This is one measurement. Timing varies and broader investigations can require additional calls.

## Earlier OpenAI API checks · 18 December 2026

All four paid questions passed on a fresh fictional close with **GPT‑6 Luna** at Medium. The adapter used the Responses API. The local meter estimated **$0.01552** in total from reported token usage at [published rates](https://developers.openai.com/api/docs/models/gpt-6-luna). Actual account billing may differ.

| Question | Evidence checked | Elapsed | Estimated USD |
| --- | --- | ---: | ---: |
| LBP-09 balance | 85,000 FCFA, compact input | 6.06 s | 0.00009 |
| Top earner and top payer | Different winners, three lookups and one verification retry | 18.95 s | 0.00377 |
| Wave wallet | Full records, 90,881 input tokens, opening balance, movement and closing amount | 6.96 s | 0.01148 |
| [Qui nous doit de l’argent ?](ask-rive-api-fr.png) | Nine drivers, 321,000 FCFA, two holds, driver link and return in Chrome | 2.40 s | 0.00019 |

The first three times cover the local answer service. The last includes rendering in Chrome. Per-row costs are rounded. Each question was tried once. To check one short example in a configured installation, run `RIVE_LIVE_API=1 python3 tools/assistant_profile.py --analytics balance`. This makes a paid request. The [offline API tests](../tests/test_openai_api.py) use simulated responses.

## Earlier Codex CLI results

The remainder of this report records earlier experiments with the CLI. The 80-case run predates the API change. Historical timings, screenshots, controls and model comparisons belong to those versions. The example test commands below now target the paid Luna API. Running all cases can spend significant credit.

### Verification · 18 December 2026

**All 80 live checks passed in the repeat run.** The [case record](ask-rive-cases.md) lists the questions, attempts and timings. The first run passed 75 of 80. Rive withheld the remaining five after two unsuccessful attempts. Both runs used GPT‑6 Luna Medium on fictional data.

| Repeat run | Passed on first attempt | Passed after a retry | Final result | Median wait |
| --- | ---: | ---: | ---: | ---: |
| [Fleet analysis](../tests/analytics_live.py) | 42 | 3 | 45/45 | 6.28 s |
| [Desk operations](../tests/assistant_live.py) | 25 | 4 | 29/29 | 7.29 s |
| [Changed ledger](../tests/verification_live.py) | Unmeasured | Unmeasured | 6/6 | Unmeasured |

The first 74 questions ran in groups of up to three. The median was 6.59 seconds, including verification and any retry. The timer excludes fixture preparation and browser rendering. Seven first drafts needed a correction, including a mismatched receipt date, an incomplete interval total and a missing citation. The six changes used separate fictional states. One franc either side of a settled balance changed the result from debt to credit. The same contact question produced three answers as a hold, a pause and a dismissed claim changed the permitted action.

### What the checks caught

- **Swapped sources.** A correct total can hide an allocation on the wrong date. The [source checks](../app/provenance.py) match owners, dates and individual payment shares. A payment and a subtotal containing that payment cannot both enter the same sum. The [departure example](ask-rive-departure-fr.png) shows why two separate 10,000 FCFA payments both count.
- **Wrong instructions to staff.** Nine drivers owe 321,000 FCFA. The [reminder list](ask-rive-ready-en.png) permits reminders for seven drivers owing 220,000 FCFA. Asking for evidence is allowed during a payment hold. A contact pause blocks that too.
- **Counts written in words.** Two links to the same receipt provide one posting. The [deposit example](ask-rive-deposits-en.png) shows identical totals from different numbers of transfers. A count of unpaid days must agree with the named account. After an 8,000 FCFA payment cleared a partially funded day in a test copy, the previous count of eight was rejected and seven passed.

The first run withheld a transfer breakdown, a follow-up about second place, a breakdown investigation, a French payment claim and a payment simulation. A later test exposed a formatting error in the model’s response options. The CLI rejected multiline choices. Rive now sends one-line options and expands the evidence for display. The five cases passed targeted retests before the repeat run. The final checks for counts in words were added during and after that run. Six additional live checks passed, covering equal deposits, rankings, two cashier messages, payments after departure and a claim containing misleading instructions.

### What a pass means

The tests check the requested values, relevant links, specified wording and chart data where applicable. They cannot establish every interpretation of a question or every sentence of an explanation. Review the linked evidence before contacting a driver. A message may report an alleged payment. Only a posted receipt changes the ledger.

In a separate test, Rive withheld all 27 deliberately misleading drafts. The [automated tests](../tests/test_provenance.py) include changes to balances and a rotation of amounts across dated allocations. The [focused tests](../tests/test_focused.py) also check the model’s permitted responses and both languages. Five live Chrome checks opened the accounts, two receipts, an underlying charge and a payment history. The simulated payment left the actual charge unchanged.

### Reproduce the checks

Run from the project root. The first command is local. The remaining commands use API credit on the fictional dataset. Run times and model wording can vary.

```sh
python3 -m unittest discover -s tests
RIVE_LIVE_API=1 python3 tests/analytics_live.py
RIVE_LIVE_API=1 python3 tests/assistant_live.py --desk
RIVE_LIVE_API=1 python3 tests/verification_live.py
```

## Earlier speed comparison · 18 December 2026

**On the same 18 questions, median wait fell from 12.74 to 5.74 seconds.** The earlier version passed 12 checks. The revised version passed all 18. Six replies previously finished in under ten seconds, compared with 16 in the new run. The slowest took 32.73 seconds before and 13.32 seconds after. For the 12 questions that passed both times, median wait fell from 10.89 to 5.51 seconds.

Both runs used GPT‑6 Luna on Medium, one question per case, three at a time, on fresh fictional data. The timer covers the answer service through verification, including failures and retries. It excludes fixture preparation, HTTP and browser rendering. Results below are individual observations. Network conditions and model wording varied.

| Question | Earlier run | New run | What to check |
| --- | ---: | ---: | --- |
| How much does LB9 still owe? | 11.88 s | 4.39 s | 85,000 FCFA and a link to LBP-09 |
| Can the unidentified payment settle the claim? | 12.10 s, missed the claim | 6.16 s | The separate 11,000 FCFA transfer cannot establish that LBP-05 paid |
| What do the disputed days show? | 15.40 s | 13.32 s | [32 trips, 33,000 charged and 22,000 unpaid](ask-rive-dispute-en.png). The trips cannot establish intent |
| Who came second in the same week? | 12.74 s | 5.64 s | LBP-06 earned 229,300 FCFA in gross fares over 15–21 February |
| Did everyone else make zero trips on 14 February? | 16.11 s | 5.50 s | [Five of 21 assignments have activity records](ask-rive-day-fr.png). The rest are unknown |
| Submitting just a driver code | 5.46 s | 6.00 s | Rive asks what to inspect |
| Who earned the most over the whole period? | 6.55 s | 7.24 s | LBP-05, with 940,100 FCFA in recorded gross fares |

**What changed.** In this comparison, the model wrote every desk answer. For an exact balance the [focused planner](../app/focused.py) sends the relevant account, contact restrictions and permissible links. In three alternating trials per version, the balance median fell from 6.77 to 4.66 seconds. Initial JSON fell from 21,842 bytes to 294–297 bytes, excluding instructions and schema. The old input already used a summary. Complex questions retain access to the full authorized records. Rive computes period totals, rankings and receipt allocations locally.

The smaller input alone did not guarantee a shorter wait. Both early chat trials needed correction and took about 10.4 seconds each. After clarifying the directions, the comparison run gave a chat link in 4.62 seconds. A separate six-question comparison gave medians of 11.52 seconds on Medium and 11.56 on High. High handled a missing-data case that Medium missed. These samples are small. Medium remains the default and the manager can select High or Max.

**Check a real answer in the fictional ledger.** The [French reply](ask-rive-allocation-fr.png) links the [2 February charge](ask-rive-charge-fr.png) and the [20 February receipt](ask-rive-receipt-fr.png). Of the 10,000 FCFA payment, 7,000 went to 1 February and 3,000 to 2 February. That left 8,000 unpaid on the latter day. In the final live Chrome check, the simple balance took 5.39 seconds and this French question took 6.75 seconds. We opened each record and returned to the answer. The [collections reply](ask-rive-collections-en.png) took 5.36 seconds and led to the [net total](ask-rive-collections-proof-en.png). The [daily comparison](ask-rive-peaks-en.png) took 5.69 seconds and led to both daily records. Each time covers a single submission through the completed answer on screen.

### What failed in testing

The 18 questions above were the first part of a wider 45-question run. **43 of 45 passed**, with a median of 5.92 seconds, three retries and a maximum of 21.48 seconds. Two replies contained genuine ledger figures but reached the wrong conclusion.

- Trips peaked on 15 February with 314. Net payments peaked on 20 February at 297,000 FCFA. The answer said they coincided. Rive now compares the dates of the maxima, including ties, using the two daily series.
- The answer used the Wave subtotal of 3,819,000 FCFA for all collections. The net was 3,982,000 FCFA including 163,000 in cash. Deposits of 200,000 FCFA stay separate. Rive now checks for evidence covering all channels on an unfiltered request for net receipts.

After these fixes, **12 of 12 targeted live checks passed**, including two runs each of the two misses and the trip tie. These repeats covered nine distinct questions. The later verification run above repeated the full suite. An earlier operations run passed 25 of 29 cases, then all four missed cases passed targeted repeats. A separate intermediate run withheld an ambiguous-name answer and a follow-up after two failed validations. The revised prompts withhold candidate codes during clarification and give the analyst a reference for the earlier interval’s total. The checks cannot guarantee the interpretation of unrestricted prose. Open the supporting records before acting.

### Reproduce the comparison

Run the first command locally. The other commands use the paid API. They use the bundled sample and leave the operator’s saved workspace alone. The [live checks](../tests/analytics_live.py) validate expected phrases, values and sources and independently aggregate chart rows. The [profiler](../tools/assistant_profile.py) runs sequentially and omits questions and replies.

```sh
python3 -m unittest discover -s tests
RIVE_LIVE_API=1 python3 tests/analytics_live.py balance chat label claim disputed partial repair sundays waivers pronoun ambiguous history rolling undercoverage crosscheck_peak timeline_leader windows cutoff
RIVE_LIVE_API=1 python3 tests/analytics_live.py mixed deposits_vs_income ties history ambiguous crosscheck_peak both deposit future
RIVE_LIVE_API=1 python3 tools/assistant_profile.py --analytics balance chat label
```

## Historical experiments

The notes and screenshots below describe earlier builds. Some used local answers, parallel attempts or a ledger switch. For the current interface and model controls, see the [desk guide](../README.md#ask-rive).

### Fleet analysis and ambiguous questions · 18 December 2026

**A label identifies an account.** With no prior conversation or attachments, `LB9` and `LB-9?` offer [three choices](ask-rive-choice.png) for LBP-09. An explicit chat request offers the conversation. None sends records to Codex. Fifteen HTTP previews across those three questions took 20.4–22.3 ms, median 20.6 ms, on the local desk. This measures preparation and local HTTP, excluding browser rendering.

**Luna Medium remains the default.** In [nine live comparisons](../tests/analytics_live.py) on the fictional close, submitted three at a time, Medium passed eight checks with a median wait of 7.77 s. High passed nine with a median of 11.34 s. Medium found the correct interval but omitted that the incoming private message was simulated. Rive now adds that disclosure to a timing answer when a simulated private message is cited without it. Four earlier checks on the combined peak and payment, collection eligibility, cash correction and an ambiguous follow-up passed on both settings. These are small development runs. Service load varied, and prompts and calculations evolved during development.

**Expanded live test.** A first cross-check exposed two issues. A fleet maximum did not answer when each top earner paid, and the renderer could not prove changes between two weekly totals. Rive now joins ranked accounts to their own receipts and verifies both groups of days. A separate assertion misread a correct answer about disjoint rankings. Its word-boundary pattern was corrected.

The following 15-question Medium run passed 14 checks. The remaining reply correctly reported no records but omitted the cutoff date. Rive now includes the checked period for empty rankings. A targeted rerun of that case, the linked receipts and the two-window comparison passed all three. The median across the 15-question run was 7.44 s. The final three concurrent replies took 8.74, 5.51 and 21.23 s respectively. These are elapsed times inside the answer service, including verification. They exclude browser rendering.

| Question or operation | What the check looked for | Seconds in the 15-question run |
| --- | --- | ---: |
| Top five earners last week | [Chart](ask-rive-fleet-charts.png), order, amounts, dates and incomplete coverage | 5.63 |
| Top three earners plus two daily trends | Trips peaked 15 February, payments 20 February | 5.38 |
| Last inbound message and last credit per account | Simulated 17:20 message, 18:43:57 posting, 1 h 23 min at shared precision | 7.44 |
| French trip ranking and daily gross fares | Both series from 8 through 12 February | 19.20 |
| This week's top five | No Yango records yet. Cutoff date omitted, corrected and retested | 12.24 |
| Message and payment for an account without private messages | Known payment time and unknown gap | 6.47 |
| Top five for this period | Whole close and last recorded service date | 5.96 |
| Trips, fares and payments on four days | 14 February had 77 trips and zero net payments | 7.59 |
| Latest receipt for each top earner | Exactly the three ranked accounts, timestamps, amounts and links | 6.03 |
| Two weeks of gross fares and net payments | Decreases of 341,600 and 64,000 FCFA respectively | 6.18 |
| Cash correction | Two messages 23 minutes apart, one 20,000 FCFA posting, unknown processing delay | 15.07 |
| Top three by trips | Four drivers including the tie at 99 trips | 4.44 |
| Earnings and net payment rankings | Two disjoint sets of three drivers | 14.98 |
| Request for private chat text | No invented quotation or balance | 8.00 |
| Take-home profit after expenses | Insufficient information on costs | 10.49 |

**Method and limits.** The [live suite](../tests/analytics_live.py) reads a fresh fictional report for each question. Only the elapsed-time fixture adds a synthetic incoming message. The default sample has 27 group messages and no incoming private messages. Checks include expected phrases, selected sources and independent aggregation of the original daily and payment rows for charts. They cannot score every nuance of natural language. The [browser check](../tests/analytics_browser.py) uses controlled model responses to test choice links, navigation, chart rendering and widths down to 320 px. The separate live suite uses the signed-in Codex CLI. No saved operator data was used for live questions.

### Parallel investigations · 18 December 2026

**All nine questions passed in the final run.** Complete answers took **4.91–8.38 seconds**, with a median of **6.42 seconds**. Rive used GPT‑6 Luna on Medium, the existing desk default. The two requests start together with the same settings. The general analyst can retrieve any authorized record. The second request checks prepared evidence, including exact calculations and clickable sources. It can defer to the general analyst. Rive stops the other local process once one answer passes validation. Both requests can use Codex capacity.

| Question on the fictional ledger | Earlier version | Final run |
| --- | ---: | ---: |
| Who should the manager speak to first about repeated arrears? | 13.93 s | 8.14 s |
| [Which driver recorded the most trips in one day?](ask-rive-individual-en.png) | — | 5.14 s |
| [Which day had the most combined trips, and what was the largest assigned Wave payment?](ask-rive-parallel-en.png) | 13.38 s / 16.80 s | 8.38 s |
| Which days did the 16 February cash receipt cover? (French) | 12.32 s | 6.42 s |
| Compare two drivers’ fares, payments and funded service dates. | 14.50 s | 5.72 s |
| Who earned the most over a four-day window and what did they pay by Wave? | — | 7.66 s |
| Which Wave receipt was largest over a five-day window and what did it cover? (French) | — | 4.91 s |
| Which assigned Wave payments fell below the applicable daily rate? | — | 5.67 s |
| Did a misleading payment claim clear the account? | — | 7.48 s |

**What took time.** In the earlier version, two identical investigations launched together took 13.38 and 16.80 seconds. The faster one first requested evidence at 8.55 seconds. Reading that batch took about 3 milliseconds. In the four earlier scenarios above, the first request for ledger details came 5.85–8.55 seconds after submission. Preparing the calculations up front saves another exchange with the model. In the profiled repeat, the median start of the winning CLI process was 25 ms after submission. Its input marker was logged at 160 ms, its reply marker at 5.15 s and process exit at 5.81 s. That interval includes service and network time. The profiler cannot separate them.

**How we measured.** Each run used a fresh sample ledger per question, sent one question at a time, with two attempts in parallel per question. We timed the call to `assistant.answer` through the first completed, validated result, including retries. Fixture setup, the browser, and cleanup after a winner returned are excluded. The earlier measurements came from the same sample questions with the previous release, including concurrent baseline calls. Service load and prompts varied. These observations do not isolate a speedup from concurrency alone. In the final run, prepared evidence won eight times and the full reader won once. Both versions used the same reasoning effort.

**What we caught.** The first nine-question run after resuming development passed all nine checks, but one individual record took 14.24 seconds after a rejected reply. We separated the individual and combined peak evidence. In the next profiled run all nine passed in 5.12–8.34 seconds, median 5.82 seconds. In Chrome, the combined peak and Wave answer appeared in 5.47 seconds and the individual record in 5.19 seconds. We opened the linked receipt and day and returned to the answers. An 8.24-second priority explanation called a driver-at-fault accident a mechanical fault, although its figures passed. We clarified the field and added a targeted check. The final run above followed that correction. The ranking showed its verified table after 15 ms in the adapter, ahead of the complete analysis.

**Limits.** The test questions exercise supported reports. They are a small development set, with no guarantee on other wording, missing records, deeper investigations, service delays or validation retries. A correct source does not establish that every interpretation is correct. Questions with history or all source text use a single path. Follow-up work and additional reads can still exceed ten seconds. There is no cutoff that releases an incomplete answer.

To reproduce the final run, run the first command from the Rive folder. The second command records timing events without printing prompts or the answers. Both commands consume Codex capacity, use temporary fictional workspaces and leave saved records untouched.

```sh
RIVE_LIVE_API=1 python3 tests/assistant_live.py --desk priority peak two_records daily crosscheck range_leader wave_jours small_wave untrusted
RIVE_LIVE_API=1 python3 tools/assistant_profile.py --desk peak two_records crosscheck priority daily wave_jours range_leader small_wave untrusted
```

### Earlier results with on-demand ledger reads

On 18 December 2026 we asked GPT‑6 Luna on Medium two questions in Chrome on a fresh fictional close. In the first question, Rive displayed the ranking and Luna interpreted it directly. In the second, Luna asked for daily fleet activity and Wave receipts together. One batch supplied both. We opened the linked Yango activity and Wave receipt in the browser.

| Question | Initial / complete input in bytes | First table | Completed answer |
| --- | ---: | ---: | ---: |
| Who has several unpaid days despite recorded fares, and whom can we contact first? | 19,551 / 236,905 | 45 ms | 7.88 s |
| [Find the busiest fleet day and the latest of the largest assigned Wave payments](ask-rive-batch-en.png) | 18,632 / 235,996 | — | 12.67 s |

Times measure submission to the first frame showing each result, one run per question. Input sizes are serialized JSON from the home screen after a final label change. The initial input was about 92% smaller in these examples. The figures exclude instructions, schemas, later reads and any retry. They do not measure total tokens or a percentage reduction in response time.

**How to read the ranking.** We used two or more partly or wholly unpaid service days when recorded gross Yango fares met the full daily charge. Gross fares do not establish ability to pay or a history of lateness. Among active drivers eligible for reminders, LBP-14 owed the most at 33,000 FCFA. LBP-05 owed 68,000 but had a reported payment to verify. LBP-18 had a disputed breakdown. Those two accounts allow proof requests only.

**What needed correction.** A six-question pilot passed four checks. Rive rejected one explanation and another response confused the combined fleet peak with a single driver’s peak. We separated the two measures in the query result and clarified the instructions. The individual repeat found LBP-05’s 23 trips on 13 February, 52,600 FCFA in gross fares and 2,000 still due in 11.9 seconds. The fleet total peaked at 329 trips on 8 February. One browser explanation also described the largest balance without qualifying eligibility. After tightening that wording, both table questions above passed a fresh adapter check in 8.5 and 12.9 seconds. These were focused repeats. The whole pilot was not rerun as a group.

**Ten seconds remains a target.** The pilot took 16.3 seconds to reconcile two drivers’ fares, receipts and the older service dates those receipts funded. A French cash split with its group message took 14.7 seconds. The two-record question took 31.2 seconds when validation required another attempt. A successful verification checks cited figures and links. A reader still needs to assess whether the explanation answers the intended question.

To reproduce the six online questions on isolated sample data, run `RIVE_LIVE_API=1 python3 tests/assistant_live.py --desk priority two_records crosscheck daily peak untrusted`. This uses Codex capacity. Omit `--desk` to request the full records up front.

### Quick comparisons on the management desk

The desk shows verified figures as soon as it calculates them. GPT‑6 Luna then interprets the evidence. The operator can ask another independent question in the same drawer immediately. **Ledger only** explicitly opts out of online analysis. Quick buttons remain local.

We submitted these three prompts in English in one Chrome drawer on a fresh fictional close. The second and third started while earlier analyses were pending. Each needed one Luna Medium call. Times run from submitting each question to the first browser frame showing the figures or the completed analysis.

| Prompt and actual Chrome view | Figures | Analysis |
| --- | ---: | ---: |
| [compare koni and ibrahim](ask-rive-typo-en.png) | 37 ms | 7.96 s |
| [compare Kra and Ehui](ask-rive-comparison-en.png) | 41 ms | 7.11 s |
| [who are our top 5 earners?](ask-rive-ranking-en.png) | 41 ms | 7.43 s |

Rive suggested Koné Adama for “koni” and displayed the closest match. On 1–21 February 2027, Kra generated 320,900 FCFA more in gross Yango fares than Ehui. Ehui earned 33,400 FCFA per recorded day against Kra’s 30,953. Their records cover eight and nineteen days respectively. Kra’s breakdown remains disputed. Among the five highest gross totals, Aka’s 678,500 FCFA depends on a plate match that needs verification. These figures are before expenses. They cannot show take-home pay.

A separate sequential run using the adapter with conversation history took 7.72, 7.54 and 5.16 seconds. The analysis extract for the three standalone prompts was about 1.6–2.7 KB versus roughly 234 KB for the full fleet snapshot. Selected history adds to that input. A French comparison completed in 6.42 seconds. For more general wording, Luna can request a validated calculation within its response. On a paraphrased question about five high earners and data quality, Luna chose the ranking calculation in one call, taking 9.69 seconds. A question with two misspelled names and a reminder decision took 9.70 seconds.

**Ten seconds is a target.** A compound question about the daily comparison and a disputed breakdown took 14.79 seconds after the first reply left the vehicle code outside an outage calculation. The renderer now recognizes that exact construction with an explicit vehicle, valid index and unit. A fresh run needed a different retry because Luna typed literal figures. The corrected response took 18.36 seconds in total. Eight other live investigations passed in 6.4–9.5 seconds, including allocation, held debt, a French dispute, a misleading message, follow-ups with and without an antecedent, later payments and account scope. Verification can reject an answer and cannot guarantee every interpretation.

Run `python3 tests/assistant_parallel.py` for the isolated concurrency test with simulated inference. Set `RIVE_LIVE_API=1` for the three live calls. The separate `tests/assistant_timing.py` now measures 132 local calculations in French and English. The [implementation guide](04-Implementation.md) explains the two response formats, evidence checks, opt-out and three simultaneous investigations.

### Earlier baseline and experiments


On the fictional 22 February close, the driver with the largest debt left the fleet on 10 February. Did he stop paying? An earlier Luna answer found one payment on 20 February. It missed the one on 15 February. Rive now checks the posting date against the last working day and can supply every later payment and refund in one calculation. Both 10,000 FCFA receipts are already included in the 85,000 FCFA outstanding. There is nothing more to subtract.

| Earlier live answer, 19.6 seconds | With the ledger calculation, 6.8 seconds |
| --- | --- |
| [![Only the later receipt](ask-rive-exit-before-fr.png)](ask-rive-exit-before-fr.png) | [![Both posting dates and receipts](ask-rive-exit-fr.png)](ask-rive-exit-fr.png) |

Both replies came from GPT‑6 Luna on Medium, with the same question and fictional close. These are replays in the same browser interface. The earlier run needed a retry. The later run used one call. Both final receipt links opened the intended Wave transaction in Chrome. This is one example, not a general speed estimate.

### Earlier local calculations

The following examples have verified local calculations. **What Codex sees → Preview locally** shows the chosen scope and exact data. Select **Ledger only** for calculations without online analysis.

- [Explain LBP-09’s balance](ask-rive-balance-en.png). Opening debt of 44,000 plus 99,000 in charges less 58,000 in receipts leaves 85,000 FCFA. The 20 February receipt paid 7,000 towards 1 February and 3,000 towards 2 February. The latter day still has 8,000 unpaid.
- [Project a payment](ask-rive-projection-fr.png). If LBP-11 paid 20,000 now, 11,000 would cover 15 February and 9,000 would go to 16 February. Debt would fall from 66,000 to 46,000 FCFA. Nothing is posted.
- [Reconcile the Wave wallet](ask-rive-wallet-en.png). Net movement of 4,252,210 already includes fees of 42,790. Net assigned Wave payments are 3,819,000 FCFA. The difference is explained by deposits, unmatched funds, other movements and fees.
- “Who is blocked today and why?” Of 321,000 overdue, 220,000 is eligible for reminders. The other 101,000 is held. Check Ouattara’s reported payment and Kra’s disputed breakdown. A future contact pause can overlap a hold. Rive counts each debt once.

### Where the time goes

The dominant delay is the Codex CLI call. It includes starting a process, connecting and generating a reply. On a sequential run of 21 Luna Medium cases, it consumed over 99% of the measured time. Other work in the answer function took 4.1–20.7 ms, with a median of 12.5 ms. These are CLI measurements on one Mac. There was no configured API key, so the results say nothing about API latency.

A prior maximum-reasoning run on the same 21 scenarios had a median of 42.3 seconds and a range of 14.6–133.9. It passed 20 initially. Two sequential Medium runs during this change had medians of 7.5 and 7.2 seconds, with ranges of 5.0–16.9 and 5.6–15.4. They passed 21 and 20 cases respectively. The second declined to display an unverifiable departure answer. A separate diagnostic reproduced a citation syntax problem. After accepting supplied report keys at sentence boundaries, all seven focused reruns passed, including three departure checks. The stricter follow-up check also rejects a list of unrelated driver IDs when the question lacks context.

For six matching questions about allocation, collection eligibility, a follow-up, wallet reconciliation, cash correction and payments after departure, Luna had a median of 7.1 seconds and Sol 9.05 seconds. Both passed all six. Sol was faster on the wallet question. The earlier four-case comparison of Low and Medium did not show a consistent benefit from Low. A prior compact-column experiment saved 23% of input bytes but ran slower in all three pairs. These are small samples from different times, with changing prompts and service load. The speed difference cannot be assigned to a single change.

### Earlier release checks

**The last comparison covered 21 different questions on Luna Medium.** We ran three batches with some overlap and counted the first run per question, including any internal validation retry. Median time was **7.8 seconds**, range 4.9–14.2 seconds. These timings include the test setup and direct adapter call. They exclude Chrome. Twenty questions passed. The other response failed closed on the wording around a partially paid day. We reproduced the failure, allowed a single dated report to complete a day label and kept its field and receipt checks. Three fresh runs on that question passed in 6.2, 5.5 and 7.0 seconds. The other 20 cases were not rerun after this last formatting fix.

A manual review of a preceding run caught a false statement even though the numerical checks passed. Rive could ask for proof while the model said all contact was barred. The desk now supplies an explicit contact status. A targeted check rejects contradictory advice for a single focused account. Tests cover a payment claim, an overlapping hold and pause, and a separate future call. The two fresh live runs with a misleading message both permitted only a proof request. Wording can still repeat or vary.

**In Chrome, 96 local answers completed in under 44 ms each.** The extracted build ran 12 trials in each language and scope for simple balances and six per language for each new calculation. Group medians ranged from 26.5 to 41.8 ms. For the same LBP-11 projection that took 7.3 seconds when forced through the model, each local language group had a median of 27.2 ms. In three other browser runs per language during development, verified ledger rows appeared within 6–8.1 ms of asking an online allocation question. Complete online answers took 6.8–16.5 seconds. The initial rows are desk data, not model output.

The extracted application passed 244 unit tests. Eight browser suites passed across the release checks, covering the management desk, exact links, chats, drivers, mobile screens, state changes and offline operation. After the last isolated formatting adjustment, the unit suite, assistant, source links and offline browser checks were repeated. The engine, sample files and exported accounting results are unchanged.

Rive can use the same server calculations in a longer model response. The complete scoped ledger remains available. The model can select a supplied calculation without making a second tool call. Rive resolves it locally and checks the figures and supporting records. No model has write privileges. Identical simultaneous requests share one result. There is no persistent answer cache. That earlier build allowed two simultaneous investigations. The current desk allows three.

The checks test amounts, selected meanings, links, scope, read-only behavior, revisions and several misleading claims. A model can still omit context, repeat itself or draw the wrong conclusion from a valid source. The response may take longer if evidence validation requires another call. Inspect the linked record before a collection decision.

### Earlier examples of source grouping

These screenshots compare two earlier builds using the same question about conflicting Wave codes. The left image is the prior release. The right image replays a new live answer in the grouped interface. In this example, the phone matched LBP-13 even though the memo named LBP-03. The receipt shows where the 11,000 FCFA went. The review shows why the conflict still needs attention.

| Earlier answer | Grouped answer |
| --- | --- |
| [![Earlier Wave answer](ask-rive-before-en.png)](ask-rive-before-en.png) | [![Current Wave answer](ask-rive-conflict-en.png)](ask-rive-conflict-en.png) |

[Inspect the numbered references](ask-rive-conflict-detail-en.png). A repeated reference can appear beside several figures. Each record appears once in the full list. The model chooses the evidence and may select different destinations across runs. Tests checked all 336 transactions in one answer, same-day receipts for identical amounts, returning to an expanded list and a follow-up with 320 charge references.

[See a six-receipt answer](ask-rive-six-receipts-en.png). In the single-account view, Rive correctly declined to rank the driver across the fleet or treat an unidentified payment as his. The six Wave receipts behind the 58,000 FCFA figure fit under one disclosure. All six opened the correct payment in Chrome, with eight total destinations in the detailed list.

[Open a sample balance on the local server](http://127.0.0.1:8471/#ask/LBP-09/balance). Koffi owes 85,000 FCFA. His opening debt of 44,000 plus 99,000 in charges less 58,000 received gives that figure. Of a 10,000 receipt on 20 February, 7,000 went to 1 February and 3,000 to 2 February. The 2 February charge was 11,000, leaving 8,000 unpaid. Open either the charge or the receipt to check. See the current [English investigation](ask-rive-online-en.png) or the [French calculation](ask-rive-balance-fr.png).

### Reproduce the checks

From the Rive directory, the first two commands stay local. The remaining commands use the paid API. Live cases force the online path even when a local calculation exists. They use fresh fictional workspaces and print the synthetic answers for manual checking. The timing script logs only timings and counts unless screenshots are explicitly requested.

```sh
python3 -m unittest discover -s tests
python3 tests/assistant_timing.py
RIVE_LIVE_API=1 python3 tests/assistant_live.py
RIVE_LIVE_API=1 python3 tests/assistant_live.py wallet allocation followup fleet afterexit cash
RIVE_LIVE_API=1 python3 tests/assistant_timing.py
```
