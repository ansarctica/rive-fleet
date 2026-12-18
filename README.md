# Rive · Fleet collections in Abidjan

**[Open the live dashboard](https://rive-fleet.ansarctica.workers.dev/) · [Watch with subtitles · 4:39](https://rive-fleet.ansarctica.workers.dev/demo) · [Try the driver app](https://rive-fleet.ansarctica.workers.dev/driver)**

**Nine drivers owe 321,000 FCFA. Seven can receive a reminder. Two need a closer look.** At the 08:00 close in Abidjan on 22 February 2027, one driver says he already paid. Another reported a breakdown on three days when his car recorded trips.

Rive calculates each balance from contracts and receipts. The assistant explains the figures and links to the evidence. Operations decides whom to contact.

### 1 · Ask Rive who earned the most · 24s

https://github.com/user-attachments/assets/2abbdeef-2329-4cb3-b2cc-f13e3008d507

The recorded AI answer ranks drivers by gross fares. Open Ouattara’s account to confirm **940,100 FCFA** in fares over 405 trips. He still owes **68,000 FCFA**. Because he reported a missing payment, the French draft asks for a receipt before any reminder.

### 2 · Trace a cash receipt manually · 23s

https://github.com/user-attachments/assets/d04003d3-1716-4696-a1ce-180e002788fe

Search for **WA-11**. The cashier corrected Bamba’s payment from 22,000 to **20,000 FCFA**. Follow the split across two days, then see how a later receipt cleared the last 2,000.

<details>
<summary><strong>Play the full walkthrough on GitHub · 4:39</strong></summary>

https://github.com/user-attachments/assets/251cb857-ab4c-48ea-8fe7-eefb2004acc6

Turn on sound for English narration. The [chapter player](https://rive-fleet.ansarctica.workers.dev/demo) also offers [French subtitles](https://rive-fleet.ansarctica.workers.dev/demo?lang=fr).

[0:44 · Trace a balance](https://rive-fleet.ansarctica.workers.dev/demo?t=43.6) · [1:13 · French drafts](https://rive-fleet.ansarctica.workers.dev/demo?t=72.84) · [1:50 · Corrected cash](https://rive-fleet.ansarctica.workers.dev/demo?t=109.52) · [3:02 · Imports](https://rive-fleet.ansarctica.workers.dev/demo?t=181.84) · [3:40 · Payment and refund](https://rive-fleet.ansarctica.workers.dev/demo?t=219.52)

</details>

The dashboard opens in French with fictional data. Select **EN** for English. No sign-in or installation is required. Each browser gets a separate fictional fleet. **Share** gives anyone with the link permission to view and change that copy. No money moves and no message goes to a driver.

**En français** · [Démonstration sous-titrée](https://rive-fleet.ansarctica.workers.dev/demo?lang=fr) · [Fiche pratique](docs/quick-fr.pdf) · [Rapport et 22 soldes](docs/sample-fr.pdf) · [Schéma du système](docs/part-a/system-fr.pdf) · [Choix de rapprochement](docs/assumptions-fr.md)

## Start with the morning close

Open [Overview](https://rive-fleet.ansarctica.workers.dev/) and select **Verify**. Compare Ouattara’s missing Wave receipt with Kra’s disputed breakdown. Then open **Ready** and read Bamba’s French draft. **Daily report** puts the figures below on one page for the manager.

| Abidjan · 22 February 2027, 08:00 GMT | Result |
| --- | --- |
| Collected yesterday, Sunday 21 February | 0 FCFA. Sunday was free. |
| Received today by 08:00 | 14,000 FCFA at 07:41. LBP-20 cleared Saturday. |
| Total overdue | **321,000 FCFA** across 9 of 22 drivers |
| Largest debts | Koffi 85,000 · Ouattara 68,000 · Koné 66,000 |
| Eligible for reminder drafts | 7 accounts · 220,000 FCFA |
| Verify first | 2 accounts · 101,000 FCFA |
| Vehicles still off the road | 0 of 21 according to the downtime log |
| Unidentified payment | 11,000 FCFA from Tanoh Emmanuel on 13 February |
| Carried credit and deposits | 30,000 FCFA credit on LBP-07 · 200,000 FCFA in security deposits |

| Material | English | Français |
| --- | --- | --- |
| Part A · Research, system map and launch plan | [5-page document](docs/part-a/system-en.pdf) | [Document de 5 pages](docs/part-a/system-fr.pdf) |
| Operations | [One-page guide](docs/quick-en.pdf) · [Detailed guide](docs/guide-en.md) | [Fiche pratique](docs/quick-fr.pdf) · [Guide détaillé](docs/guide-fr.md) |
| Part B · Daily summary and all 22 accounts | [Print](docs/sample-en.pdf) · [Read](results/report-en.md) | [Imprimer](docs/sample-fr.pdf) · [Lire](results/report-fr.md) |
| Ambiguous payments, waivers and alternatives | [Reconciliation decisions](docs/assumptions-en.md) | [Décisions](docs/assumptions-fr.md) |
| [Download the narrated demo](https://github.com/ansarctica/rive-fleet/raw/refs/heads/main/Rive-demo.mp4) · 4:39 | [English subtitles](Rive-demo.en.srt) | [Sous-titres français](Rive-demo.fr.srt) |

[Part A](#part-a) · [Part B](#part-b) · [All 22 balances](#all-22-balances) · [Run locally](#run-locally) · [AI disclosure](#ai-disclosure)

## Part A

### How drivers should pay

I would pilot one **Wave Business** account with five drivers for a week and keep the Yopougon cash desk open. Drivers use verified merchant details, add their driver code where possible and keep the receipt. The cashier checks the transaction ID against the business statement. If a debit is uncertain, investigate before asking anyone to pay twice.

[Wave Business](https://www.wave.com/en/business/) publishes a tariff for in-person payments. The first 20,000 FCFA per day are free to the merchant, then 1% applies. For 18 Economy and three Comfort payments, that would mean 240,000 FCFA credited to drivers, 2,200 in fees and 237,800 into the wallet. The supplied export charges 1% from the first franc. I use the recorded fees for reconciliation. I would get written pricing and settlement terms for **remote payments after a shift** before choosing that route.

| Route | Decision and trade-off |
| --- | --- |
| Wave Business | First choice if approved for this use. Drivers could pay after work without travelling to the office. A single statement makes missing or duplicate credits easier to spot. |
| Office cash | Keep it available during outages. Issue numbered receipts and have two staff count and sign at close. Allow for travel, staff time and theft risk. |
| [Orange Money](https://developer.orange.com/apis/om-webpay) or [MTN MoMo](https://www.mtn.ci/momo/business-2/) | Compare local terms, coverage and failed payments if drivers struggle with Wave. Every wallet adds another daily reconciliation. |
| Yango deductions | Defer until the platform confirms eligibility, consent, fees and settlement. Cash rides can leave too little in the platform account to deduct the daily amount. |

**What the providers offer.** [Yango Côte d’Ivoire](https://yango.com/en_ci/driver/partner/) describes Fleetroom analytics for fleet partners. I would request a sample day, match profiles and plates to assignments, then compare trips, time online, fares and commissions with driver statements. [Yango Pro](https://yango.com/driver/ci/abidjan/fr/) is the driver tool. The [Yandex Fleet API catalogue](https://fleet.yandex.ru/docs/api/en/all-resources) describes possible data feeds. Local API permissions, exports, GPS and deductions still need confirmation.

[Wave’s Côte d’Ivoire terms](https://www.wave.com/fr/terms_orabank_ci/) cover merchant services. Its [Business API](https://docs.wave.com/business) documents wallet access, [payment notifications](https://docs.wave.com/webhook) and [Checkout](https://docs.wave.com/checkout). With approval, I would tie each checkout request to a driver using a unique `client_reference`. Confirm the actual payer fields, limits and event types with the merchant account. A successful pilot means every payment settles exactly once with a traceable receipt by the next close.

### Data and responsibilities

| Record | Fields | Source, owner and frequency |
| --- | --- | --- |
| Driver and contract | Code, verified phones, Yango ID, dates, opening balance, ownership terms | Operations records signed contracts at onboarding and on change. Finance approves the opening. |
| Vehicle and assignment | Plate, category, model, dated rate, driver and handover dates | Fleet lead records each signed handover and resolves overlaps before charging. |
| Wave | Wallet, transaction ID, timestamps, status, gross, fee, net, payer, code and reversal link | Finance imports the daily statement. Add signed notifications when approved. |
| Cash | Receipt number, cashier, time, driver, purpose, amount, corrections and deposit reference | Cashier logs each receipt. A second person checks the till and messages at close. |
| Deposit and ownership | Amount held, release, purchase target, eligible share, changes and contributions | Finance checks the agreement at handover and departure, then issues monthly statements. |
| Trips and earnings | Profile, plate, day, trips, hours, gross fares, cash, fees and adjustments | Dispatch checks Fleetroom daily, using a file or manual totals until a feed is available. |
| Mileage and location | Odometer photo, service threshold, last working zone | Driver records mileage at handover and weekly. Dispatch records location for incidents and limits access. |
| Downtime | Vehicle, start and return, cause, fault, evidence, waiver and approver | A supervisor opens a case on report, checks it daily and closes it against garage or handover evidence. |
| Documents | Licence, insurance, inspection, permits, expiry and renewal owner | Admin checks originals at intake and renewal. Run daily alerts at 30, 7 and 1 day before expiry. |

The sample lacks purchase terms, mileage, location and most document dates. Those fields belong in the rollout plan. LBP-19 also lacks a registered Yango ID. The provisional match uses the plate, assignment and name. Dispatch should confirm it before updating the register.

### From files to live data

1. **Collect evidence.** Keep the original statement, cash record, dated assignments, downtime and trip totals. Preview each import against the current ledger. Flag removed receipts, coverage gaps and changed balances.
2. **Apply one set of rules.** The [ledger](app/ledger.py) calculates charges, matches receipts, allocates money and keeps both the payment date and the service day. A dispute enters review. A staff decision records its reason.
3. **Give each person the right view.** Management sees totals and a worklist. Operations can follow a balance down to a receipt. The [driver app](https://rive-fleet.ansarctica.workers.dev/driver) shows a statement, dates covered, messages and disputes. Use verified identities and restrict each driver to their own account before real use. The sample lets a reviewer switch drivers freely.
4. **Add provider feeds behind the same checks.** Verify signed Wave events server-side and store event IDs. Match by wallet, transaction and movement type because a reversal may reuse the original ID. Read every page of the [reconciliation API](https://docs.wave.com/balance-api) daily. Its wallet change can differ from a CSV’s gross payment. Compare a receipt, fee and reversal with the actual statement first. Keep Yango read-only.

The [hosted build](cloud/README.md) uses a Python Worker and SQLite storage on Cloudflare. WebSockets update shared screens. The [local server](run.py) and [offline build](portable/) use the same accounting code with independent storage. Before a real launch I would add staff roles, driver enrolment, access logs, approved retention periods, monitoring and tested restores. No Wave, Yango or WhatsApp account is connected.

### First four weeks

| Week | Work | Check before proceeding |
| --- | --- | --- |
| 1 · Manual close | Confirm assignments, rates and openings. Number cash receipts. Request provider samples and permissions. | Finance reconciles the till and wallet and assigns an owner to each unresolved item. |
| 2 · File imports | Automate validation, duplicate detection, allocation and the morning report. | Reconcile every account against the manual close. Import the same file twice and test a refund, correction, handover and Sunday. |
| 3 · Parallel checks | Start with simulated events. Run approved Wave feeds in a separate ledger alongside files. | Confirm that a duplicate adds nothing, a refund restores the balance and the statement catches a missed event. |
| 4 · Launch decision | Trial a read-only Yango feed if available. Flag stale inputs, conflicting downtime and expiries. | Require seven consecutive closes without an unexplained wallet difference, a successful restore and finance sign-off. Otherwise stay on files. |

I would measure time to close, duplicate credits and unmatched funds older than 24 hours. Add another wallet only if the measured improvement justifies the work.

**Questions before production**

- **Management** — What share buys the vehicle? How do extra payments, early payoff, replacement and departure affect ownership?
- **Finance** — What are the due hour and grace period? Who can approve a third-party payer, cash correction, refund or deposit release?
- **Operations** — What evidence qualifies for a waiver? Who resolves a dispute, pauses contact or escalates it to a supervisor?
- **Data owner** — Who may see locations and statements? What consent, retention, hosting and AI processing terms apply?

## Part B

### How the balance is calculated

The [seven synthetic exports and fleet rules](fleet_dataset/) cover 22 drivers and 21 vehicles. Charge Monday through Saturday from 1 to 21 February 2027, within both the contract and vehicle assignment. Include receipts through 08:00 GMT on 22 February. A payment posted on Monday can clear Saturday’s debt.

| Control | Calculation in FCFA | Result |
| --- | --- | ---: |
| Net opening | 108,000 debt − 23,000 credit | 85,000 |
| February charges | 312 Economy days × 11,000 + 54 Comfort days × 14,000 | 4,188,000 |
| Assigned Wave receipts | 4,044,000 gross − 200,000 deposits − 11,000 unidentified − 14,000 refunded | 3,819,000 |
| Total assigned | 3,819,000 Wave + 163,000 office cash | 3,982,000 |
| Net balance | 85,000 opening + 4,188,000 charges − 3,982,000 assigned | **291,000** |
| Amount to collect | Sum of positive balances, with LBP-07’s 30,000 credit kept separate | **321,000** |

The distinction matters. Subtracting one driver’s credit from other drivers’ debts would understate the worklist by 30,000 FCFA. Crediting the unmatched transfer to the wrong driver could send someone else a second payment request.

**Matching.** Normalize phone numbers and compare both registered lines, the code, payer history and assignment. Flag a conflict or new third-party payer for review. The [reviewed exceptions](app/rules.json) apply to this sample. Count distinct IDs even at the same timestamp. Keep one copy of a repeated transaction. Link refunds to the original payment.

**Allocation.** Apply opening credits and gross receipts to the oldest outstanding amount first. A payment can cover several days, and several receipts can fund one day. Carry excess forward. Fees are a fleet expense. Deposits, company transfers and passenger fares stay outside collections. Divide positive debt by the daily rate for equivalent days behind.

**Downtime.** Waive verified full days outside the driver’s control. Here the impound of V-15 and repair of V-08 remove five billable days. Partial maintenance, Sunday work, personal illness and a driver-at-fault accident each have different evidence in the [downtime decisions](docs/assumptions-en.md#downtime-and-yango-checks).

### Three receipts worth opening

- **A corrected cash entry.** On 10 February the cashier [reported 22,000 and corrected it to 20,000](fleet_dataset/whatsapp_ops_group_export.txt#L11-L12). Search **WA-11** in Payments. The single receipt assigns 11,000 to 9 February and 9,000 to 10 February. Bamba’s nine cash receipts total 163,000. Add 33,000 via Wave and his balance is 11,000 + 198,000 − 196,000 = **13,000**.
- **A payment after departure.** Koffi left on 10 February. His 44,000 opening debt plus nine 11,000 charges less 58,000 received leaves **85,000**. Two 10,000 payments arrived after departure. The replacement driver starts a separate account on 12 February. The last receipt put 3,000 toward 2 February, leaving 8,000 for that day.
- **Two transfers and a refund.** Sanogo sent two 14,000 payments under different IDs on 5 February. The refund on 6 February reverses the second. Both posting dates remain visible. Only one payment funds the charge.

### What still needs a decision

| Case | Treatment at the cutoff | If the evidence changes |
| --- | --- | --- |
| LBP-05 · Ouattara | Keep 68,000 due. His reported 17 February payment lacks a matching receipt. Ask for proof. | A verified additional 11,000 would leave 57,000. |
| LBP-18 · Kra | Keep 33,000 provisional. The vehicle logged 9, 10 and 13 trips on the reported breakdown days. Ask dispatch who drove and check the garage. | Approving all three waivers would reduce overdue to 288,000. |
| Tanoh · 13 February | Leave 11,000 unassigned. No reliable code or phone match. It predates Ouattara’s claim. | Require the transaction reference and driver evidence before allocation. |
| LBP-13 / LBP-03 | The registered number and name support Doumbia. The memo says LBP-03, who paid separately. Provisionally credit LBP-13. | Following the memo would increase overdue to 332,000 and create 11,000 of extra credit. |
| LBP-04 / LBP-19 | Repeated codes and consistent payer numbers support two third-party links. Confirm both before reuse. | Holding the six blank LBP-04 memos would add 66,000 to that balance. |

The [full decision log](docs/assumptions-en.md) records the alternative calculations, cash corrections, deposit timing, late payments, handover and all six downtime cases. The independent wallet check starts at an inferred 1,250,000 FCFA and reconciles all 327 unique movements to 5,502,210. Finance should verify both endpoints against the provider before relying on a real close.

### All 22 balances

All amounts are FCFA (XOF). **Expected** is the opening balance plus February charges. **Received** is the amount credited after refunds. Negative balances are credits. Deposits have their own column.

| Driver | Expected | Received | Balance | Days behind | Deposit |
| --- | ---: | ---: | ---: | ---: | ---: |
| LBP-01 · Kouassi Jean-Marc | 198,000 | 198,000 | 0 | 0.00 | 0 |
| LBP-02 · Bamba Seydou | 209,000 | 196,000 | **13,000** | 1.18 | 0 |
| LBP-03 · Traoré Moussa | 198,000 | 198,000 | 0 | 0.00 | 0 |
| LBP-04 · Konan Yao Firmin | 198,000 | 198,000 | 0 | 0.00 | 0 |
| LBP-05 · Ouattara Ibrahim | 204,000 | 136,000 | **68,000** | 6.18 | 0 |
| LBP-06 · Diabaté Awa | 198,000 | 198,000 | 0 | 0.00 | 0 |
| LBP-07 · N'Guessan Kouadio Serge | 240,000 | 270,000 | **-30,000** | 0.00 | 0 |
| LBP-08 · Coulibaly Lassina | 165,000 | 165,000 | 0 | 0.00 | 0 |
| LBP-09 · Koffi Arsène | 143,000 | 58,000 | **85,000** | 7.73 | 0 |
| LBP-10 · Yao Aya Pélagie | 198,000 | 196,000 | **2,000** | 0.18 | 0 |
| LBP-11 · Koné Adama | 198,000 | 132,000 | **66,000** | 6.00 | 0 |
| LBP-12 · Sanogo Drissa | 252,000 | 252,000 | 0 | 0.00 | 0 |
| LBP-13 · Doumbia Mamadou | 198,000 | 198,000 | 0 | 0.00 | 0 |
| LBP-14 · Kamagaté Souleymane | 198,000 | 165,000 | **33,000** | 3.00 | 0 |
| LBP-15 · Fofana Bakary | 176,000 | 176,000 | 0 | 0.00 | 0 |
| LBP-16 · Touré Mariam | 231,000 | 213,000 | **18,000** | 1.64 | 0 |
| LBP-17 · Soro Guillaume | 187,000 | 187,000 | 0 | 0.00 | 0 |
| LBP-18 · Kra Hervé | 198,000 | 165,000 | **33,000** | 3.00 | 0 |
| LBP-19 · Aka Christian | 198,000 | 198,000 | 0 | 0.00 | 0 |
| LBP-20 · Bakayoko Ali | 266,000 | 266,000 | 0 | 0.00 | 0 |
| LBP-21 · Ehui Patrick | 88,000 | 85,000 | **3,000** | 0.27 | 100,000 |
| LBP-22 · Zadi Rodrigue | 132,000 | 132,000 | 0 | 0.00 | 100,000 |
| **Fleet** | **4,273,000** | **3,982,000** | **291,000 net** | | **200,000** |

[Balances with opening amounts](results/balances.csv) · [438 opening and daily entries](results/charges.csv) · [Transactions](results/transactions.csv) · [413 allocations](results/allocations.csv) · [Exceptions](results/exceptions.csv)

### What operations does each morning

1. **Back up and preview.** In **Data → Update files**, choose the exports and check the cutoff. Compare opening and closing balances with the provider. Stop if a receipt disappears without an explanation.
2. **Reconcile cash and Wave.** Confirm the till, IDs, refunds and deposits. In **Review**, check unknown payers, conflicting references and downtime evidence.
3. **Choose the right draft.** In **Overview**, check the account, amount and newest receipt before copying any text. **Ready** prepares a French reminder. **Verify** asks for evidence only. Nothing is sent automatically.
4. **Hand over.** Print **Daily report**, assign unresolved cases and save a fresh backup.

**Reminder for LBP-02**

> Bonjour Bamba Seydou, votre solde à régler est de 13 000 FCFA au 22/02/2027 à 08:00 GMT. Merci de régler par Wave avec le code LBP-02 ou au bureau de Yopougon. Si vous avez déjà payé, merci de nous transmettre le reçu. Équipe LBP

**Request for evidence for LBP-05**

> Bonjour Ouattara Ibrahim, votre dossier est en cours de vérification et le solde reste provisoire. Pourriez-vous nous transmettre la référence du versement déclaré et une copie du reçu ? Aucun règlement n’est demandé dans ce message. Merci. Équipe LBP

### Try a payment, duplicate and refund

[![Animated example of Koné’s simulated payment. His balance drops from 66,000 to 55,000 FCFA, stays at 55,000 on retry and returns to 66,000 after a refund.](docs/demo/payment.gif)](https://rive-fleet.ansarctica.workers.dev/demo?t=219.52)

Open the [simulator](https://rive-fleet.ansarctica.workers.dev/sim) and the [test dashboard](https://rive-fleet.ansarctica.workers.dev/?demo) in the same browser. Simulate **11,000 FCFA for LBP-11**. Koné’s balance falls from 66,000 to 55,000 and fleet arrears from 321,000 to 310,000. Open the receipt to see 15 February covered. **Replay** leaves both balances unchanged. **Refund** restores them. The regular dashboard stays separate.

In the [test driver app](https://rive-fleet.ansarctica.workers.dev/driver?demo), choose Koné Adama. A missing-payment report pauses reminders while staff check the till or wallet. A claim alone never reduces the balance. [Watch the separate 66-second driver tour in French](https://github.com/ansarctica/rive-fleet/raw/refs/heads/main/Rive-driver.mp4).

**Vehicle ownership** stays pending without agreed terms. For illustration only, a 25% share of Koné’s 132,000 in eligible payments would put 33,000 toward a 1,000,000 target. The extra payment would take that to 35,750. Deposits and unused credit are excluded. A replacement driver inherits neither debt nor ownership progress.

## Ask Rive

[Open Ask Rive](https://rive-fleet.ansarctica.workers.dev/#ask) and try **“Who owes us?”** followed by **“Who can I remind today?”** The difference is 101,000 FCFA across two accounts. Open the source links before acting. For a narrower check, [select LBP-09](https://rive-fleet.ansarctica.workers.dev/#ask/LBP-09/balance) and ask which receipt partly covered 2 February.

The accounting engine calculates the balances. GPT-6 Luna can explain them and request scoped evidence. Rive verifies amounts, dates and source links before showing an answer. If verification fails twice, it withholds the answer. Staff still decide whether evidence is sufficient. The assistant cannot post money, waive charges or contact drivers.

**What OpenAI sees → Preview locally** lets you inspect the request first. Selecting **Ask** uses the paid API. Use fictional records only. The [evaluation notes](docs/ask-rive-results.md) include successful checks, failures and limits.

## Run locally

The dashboard, accounting engine, reports and unit tests need **Python 3.10+** and a current browser. They run without an API key or Python package installation.

```sh
git clone https://github.com/ansarctica/rive-fleet.git
cd rive-fleet
python3 run.py --open
```

On Windows, use `py run.py --open`. Alternatively, [download the repository](https://github.com/ansarctica/rive-fleet/archive/refs/heads/main.zip), extract it and open **Start Rive.command** on macOS or **Start Rive.bat** on Windows. For a standalone offline dashboard, open **Rive.html** in desktop Chrome. The offline file uses a separate store and includes the full fictional fleet.

### Setup and limits

- **Optional AI.** Copy [.env.example](.env.example) to `.env`, fill in `OPENAI_API_KEY` locally and restart. Keep that file private. The example sets a local USD 0.50 allowance. The hosted demo shares estimated limits of USD 0.05 per question, USD 0.80 per UTC day and USD 4 cumulative. Ledger calculations continue without AI.
- **Storage.** The local server listens on loopback and stores changes under `.local/`. The offline app uses browser storage. Back up before moving or resetting a copy. Anyone with access to the computer can open the local demo.
- **Deployment.** See the [Cloudflare setup](cloud/README.md), [local reference and test commands](REFERENCE.md), [implementation notes](docs/04-Implementation.md) and [offline runtime notices](portable/NOTICE.md).

### Reproduce the results

```sh
python3 results.py
python3 -m unittest discover -s tests
python3 -m unittest cloud.test_storage
```

The first command rebuilds both reports and five CSVs from the bundled files. The PDFs and README preserve the original figures. Tests cover matching, allocation, waivers, evidence, driver access, simulated payments and spending limits. The [reconciliation tests](tests/test_reconciliation.py) check every driver under the stated assumptions.

**Try a rule change.** In **Data → Test a rate**, choose Economy, 15 February 2027 and 12,000 FCFA. The preview raises the overdue total to 429,000. LBP-01 owes 6,000 for six affected days. LBP-09 left before the change and stays at 85,000. To adopt the example in a local copy, set `"rates_from": {"2027-02-15": {"Economy": 12000}}` in [rules.json](app/rules.json), restart the server and rerun the reports. Restore the original rate before running the baseline tests.

## AI disclosure

I designed the product and the morning workflow. I used Codex for implementation, automated checks, the walkthrough and help preparing the provider research and bilingual documentation.

I tried **“top 5 earners last 3 weeks”** myself. The first answer took about 20 seconds, too long for a routine question. I asked for a faster approach. Rive now calculates that ranking from recorded fares for the last three complete Monday–Sunday weeks. One later browser test displayed the chart in 1.57 seconds. That is a single observation. Both the short Ask Rive clip and the narrated walkthrough use the same [recorded reply](authoring/recorded-ranking.json), labelled on screen.

A separate automated calculation from the raw exports matched all 22 balances, 438 opening and daily rows and 413 allocations under the documented assumptions. An early assistant answer mixed up how much of 2 February had been paid. The checks now distinguish the 3,000 FCFA applied from the 8,000 still outstanding. The [optional cash extraction tool](tools/ai_cash.py) suggests entries for a cashier to review. Staff remain responsible for disputed matches, waivers and contact decisions.
