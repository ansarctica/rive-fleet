# Rive · Daily payments for an Abidjan fleet

[**Open the dashboard**](https://rive-fleet.ansarctica.workers.dev/) · [Watch the full demo · 4:39](https://rive-fleet.ansarctica.workers.dev/demo) · [Try the driver app](https://rive-fleet.ansarctica.workers.dev/driver) · [Lire le guide en français](docs/quick-fr.pdf)

**Nine drivers owe the fleet 321,000 FCFA. Seven are ready for a reminder.** One driver says he already paid. Another says his car broke down. Rive shows the team what each driver owes and what to check before asking for money.

Drivers earn fares on Yango, the ride-hailing platform. They owe the fleet a fixed daily amount for the car. They can pay into the company’s Wave mobile money account or bring cash to the office.

The demo opens in French. Select **EN** for English. No sign-in is needed. The fleet records are fictional. Payments and messages are simulated.

[Morning report](#the-morning-report) · [Payment rules](#how-rive-works-out-a-balance) · [When someone else pays](#what-if-someone-else-pays) · [Breakdowns](#when-is-a-day-free) · [Reports and guides](#reports-and-guides)

### Ask the AI who earned the most · 24 seconds

https://github.com/user-attachments/assets/2abbdeef-2329-4cb3-b2cc-f13e3008d507

Ouattara tops the list with **940,100 FCFA in passenger fares**. He still owes the fleet **68,000 FCFA**. The clip follows a recorded AI answer to the underlying trip records and shows why staff should ask for a receipt.

### Check a cash payment by hand · 23 seconds

https://github.com/user-attachments/assets/d04003d3-1716-4696-a1ce-180e002788fe

The cashier corrects Bamba’s payment from 22,000 to **20,000 FCFA**. Search **WA-11** in **Payments** to see exactly which days it covered.

<details>
<summary><strong>Play the full walkthrough on GitHub · 4:39</strong></summary>

https://github.com/user-attachments/assets/251cb857-ab4c-48ea-8fe7-eefb2004acc6

English narration · [Watch by chapter with English subtitles](https://rive-fleet.ansarctica.workers.dev/demo) · [Sous-titres français](https://rive-fleet.ansarctica.workers.dev/demo?lang=fr)

[0:44 · Trace a balance](https://rive-fleet.ansarctica.workers.dev/demo?t=43.6) · [1:13 · French drafts](https://rive-fleet.ansarctica.workers.dev/demo?t=72.84) · [1:50 · Corrected cash](https://rive-fleet.ansarctica.workers.dev/demo?t=109.52) · [3:02 · Import records](https://rive-fleet.ansarctica.workers.dev/demo?t=181.84) · [3:40 · Payment and refund](https://rive-fleet.ansarctica.workers.dev/demo?t=219.52)

</details>

## The morning report

**Monday 22 February 2027, 08:00 in Abidjan** · Amounts in FCFA · [View all 22 accounts](results/report-en.md#all-accounts)

| What the manager needs to know | What the records show |
| --- | --- |
| How much came in? | **0 FCFA** on Sunday. At 07:41 this morning, Bakayoko paid **14,000** and cleared Saturday’s charge. |
| How much is overdue? | **321,000** across 9 drivers. N’Guessan’s 30,000 credit stays on his own account. |
| Who owes the most? | Koffi Arsène **85,000** · Ouattara Ibrahim **68,000** · Koné Adama **66,000** |
| Who can we remind? | **Ready** lists **7 drivers owing 220,000**. Staff review each French draft. Rive sends nothing automatically. |
| Who needs a check first? | **Verify** lists **2 drivers owing 101,000**. Ask Ouattara for his receipt and check Kra’s breakdown with dispatch. |
| Which payment is still unassigned? | **11,000 FCFA** reached the company’s Wave account. The intended driver is still unknown. |
| Are any cars still out of service? | **0 of 21** according to the latest vehicle log. |

## How Rive works out a balance

**Balance = amount carried over + daily charges − payments credited to the driver.**

Rive builds a calendar for each driver from the [fleet’s records](fleet_dataset/). Select a day to find its receipts or a receipt to see the days it paid for. When staff correct a payment, Rive recalculates the calendar and the fleet totals.

**1. Work out what was due.** Start with January’s debt or credit. For 1–21 February, charge only days when the driver had both a contract and an assigned car. Count the first and last days. Economy costs **11,000 FCFA** per day and Comfort **14,000**. Sundays are free even if the driver works.

**2. Check what arrived.** Count successful Wave payments and verified office cash through 08:00 on 22 February. A driver who sends 11,000 gets the full 11,000, even if Wave takes 110 in fees. The company pays that fee. Passenger fares are evidence of work. They never reduce the driver’s debt by themselves.

**3. Find the right driver.** Rive checks both registered numbers, allowing for spacing and country codes. For a daily payment, a matching phone and a consistent or blank note let Rive credit the driver automatically. An unfamiliar number, conflicting code or unclear purpose sends the receipt to **Review**. The money stays in the wallet while staff check who should get credit. Even a valid driver code from a new sender needs confirmation.

**4. Pay the oldest debt first.** Use any credit carried over from January first. If the driver owes money from January, clear that debt before February charges, even if the payment note names a later day. A partial payment leaves the rest due. Excess money covers later days, then stays on that driver’s account as credit.

### Follow Bamba’s 20,000 FCFA

On 10 February the cashier [reported 22,000 at 17:12 and corrected it at 17:35](fleet_dataset/whatsapp_ops_group_export.txt#L11-L12). The two WhatsApp messages describe a single cash receipt. The office counts **20,000 once**.

| Day | Due | Paid by WA-11 | Still due after WA-11 |
| --- | ---: | ---: | ---: |
| 9 February | 11,000 | 11,000 | 0 |
| 10 February | 11,000 | 9,000 | 2,000 |

The first 2,000 of Bamba’s next receipt, **WA-16**, finished paying for 10 February. By the morning report, he had paid 163,000 in cash and 33,000 by Wave.

**11,000 carried over + 198,000 in daily charges − 196,000 paid = 13,000 FCFA still due.** Dividing 13,000 by the daily rate of 11,000 gives **1.18 days behind**.

## What if someone else pays?

Konan owed **198,000 FCFA** for 18 days at 11,000 per day. He sent **77,000 FCFA** from his own phone. Another **121,000 FCFA** came from Koffi Adjoua Marie’s number in eleven equal payments.

Three payments carried his code, **LBP-04**. Two mentioned **Konan** by name. Six had blank notes.

**My assumption for this report** is that all eleven payments were for Konan. The amount always matched his daily rate, and five notes identified him by code or name. The six blank notes still need confirmation. I applied this exception only to these receipts. New payments from that number go back to staff for review.

| Which of the eleven payments count? | Konan owes | Fleet total overdue |
| --- | ---: | ---: |
| All eleven, as in the report | **0** | **321,000** |
| Only the five with his name or code | 66,000 | 387,000 |
| Only the three with his code | 88,000 | 409,000 |

**The company has exactly the same money in all three cases.** Even if staff put eight receipts on hold, the amount ready for reminders stays at **220,000 FCFA**. Rive shows Konan owing 88,000 and pauses his reminder until the team checks the payments.

To see the eight receipts, open Konan’s case in **Review → Third-party payer** and choose **Hold receipts without codes**. Staff can record a reason for the hold and restore individual payments as proof arrives.

**What Rive can miss.** If one registered driver pays for a colleague and leaves the note blank, Rive initially credits the sender. Staff can reassign the original receipt and record why.

## What happens when the records disagree?

**Ouattara says he paid 11,000 by Wave on 17 February.** The statement has no matching receipt that day. There is an unidentified payment for exactly 11,000 from Tanoh Emmanuel, but it arrived **four days earlier**. The amount alone cannot tell us who paid for whom.

Ouattara started with 6,000 due and had 198,000 in new charges. His 17 payments of 8,000 covered 136,000. That leaves **68,000 FCFA due**, regardless of how much he earned on his 405 trips.

Rive keeps the 13 February payment unassigned and pauses Ouattara’s reminder. Staff ask for the transaction number and check it against the company statement. If they find an additional payment of 11,000, he will owe **57,000**. If they find a receipt already counted, linking it to his claim leaves the balance unchanged.

| Other cases in the records | Decision and reason |
| --- | --- |
| **The phone and code disagree** | Doumbia’s registered number sent 11,000 with Traoré’s code. Traoré paid separately that evening. I provisionally credited Doumbia and flagged both accounts for confirmation. Following the code instead would leave Doumbia owing 11,000 and Traoré 11,000 ahead. |
| **Only a first name appears** | Four payments from Diomande Yacouba carry Aka’s code, LBP-19. A fifth says “Christian”. I provisionally counted all five for Aka. Holding the last one would leave him owing 11,000. |
| **The same payment appears twice** | The Wave file repeats one identical transaction. Rive counts it once. If two records share a transaction number but disagree, the import stops for correction. Two different numbers can represent two real payments, even in the same second. |
| **A driver gets a refund** | Sanogo made two separate 14,000 payments on 5 February. The refund on 6 February reverses the second. Both dates remain visible and only the first 14,000 pays a charge. |
| **A driver changes cars or leaves** | Koffi Arsène returned his car on 10 February. Two later payments of 10,000 each reduced his debt to 85,000. Ehui took the car on 12 February with a separate account. Neither driver owes for 11 February. |
| **A new driver pays a deposit** | The fleet requires a 100,000 security deposit before handover. It stays separate from daily payments. Zadi paid in two instalments. The second arrived at 08:02 on his start date, so staff should check when he received the car. |

<details>
<summary><strong>What staff verify before changing a payment</strong></summary>

- **Wave.** A failed payment earns no credit. For a pending payment, wait for Wave to confirm the outcome. If a refund could apply to several receipts, check the original transaction before reversing any of them.
- **Cash.** The sample includes nine reviewed cashier receipts. Check new cashier messages against the till and receipt book before entering cash. A driver’s message alone opens a case. It cannot create a payment.
- **Unclear purpose.** Check mixed payment notes and possible deposit instalments before crediting a daily payment. For example, Rive flags an unlabelled 50,000 Wave transfer on the first contract day because it could be half the deposit.
- **Corrections.** Check the receipt number, time, sender, amount and driver. Record the reason for holding or moving the original payment. Reopen the case if new evidence changes the decision. Keep the original Wave amount from the statement.
- **Missing driver ID.** Aka’s Yango ID is missing from the driver register. I linked his 21 daily records provisionally using the plate, assignment dates and the name “Christian A.” Dispatch should confirm the ID. These records show activity only.

</details>

## When is a day free?

Apart from Sundays, a day is free if **the car was unavailable all day for a reason outside the driver’s control**. Staff check incident reports, garage or dispatch messages and Yango trips. Zero trips could mean a breakdown or simply a day off.

| What happened | How the team should treat it |
| --- | --- |
| **Company paperwork was missing** · V-15 | Police held the car on 3–4 February. Dispatch confirmed its release on the evening of the 4th. The car made no trips either day. Waive **22,000**. |
| **Clutch repair** · V-08 | The garage log had no return date. Dispatch confirmed work would resume on 12 February. The car made no trips on 9–11 February and 17 trips on the 12th. Waive **33,000**. |
| **Morning maintenance** · V-06 | The car returned at 11:00 and made nine trips. Charge the day. |
| **Sunday maintenance** · V-01 | The day was already free. There is no second deduction. |
| **Driver at fault** · V-14 | The accident report assigns responsibility to the driver. Keep three charges totalling **33,000**. There is no repair price to add. |
| **Personal illness** · Koné | The daily charge still applies during personal absence. Six unpaid days leave **66,000** due. |
| **Disputed breakdown** · Kra, V-18 | Kra reported an engine problem covering 17–19 February. The car recorded **9, 10 and 13 trips**. There was no garage inspection. Keep **33,000** provisional and pause reminders. Ask who drove and check the repair history. |

Rive blocks a waiver while the trips contradict Kra’s report. If staff resolve the discrepancy and verify all three days qualify, his balance falls to zero and the fleet’s overdue total falls to **288,000 FCFA**.

[Read every assumption and its effect on the figures](docs/assumptions-en.md) · [Décisions et hypothèses en français](docs/assumptions-fr.md)

## How the team uses Rive

1. **Check the money.** Back up the records. In **Data → Update files**, preview the new files. Compare the totals with the Wave statement and the cash in the till.
2. **Resolve exceptions.** In **Review**, investigate missing receipts, disputed payments and days off the road. Record decisions and reasons. A note alone leaves a case open.
3. **Choose the right message.** A driver appears in **Ready** only with money due, no blocking issue and no agreed delay. **Verify** gives staff a draft asking for evidence. Print **Daily report**, assign open cases and save a fresh backup.

<details>
<summary><strong>Compare the two French drafts</strong></summary>

**Bamba owes 13,000 FCFA. His draft asks for payment.**

> Bonjour Bamba Seydou, votre solde à régler est de 13 000 FCFA au 22/02/2027 à 08:00 GMT. Merci de régler par Wave avec le code LBP-02 ou au bureau de Yopougon. Si vous avez déjà payé, merci de nous transmettre le reçu. Équipe LBP

**Ouattara’s payment is under review. His draft asks for proof.**

> Bonjour Ouattara Ibrahim, votre dossier est en cours de vérification et le solde reste provisoire. Pourriez-vous nous transmettre la référence du versement déclaré et une copie du reçu ? Aucun règlement n’est demandé dans ce message. Merci. Équipe LBP

Staff decide whether to use a draft. Scheduling a follow-up pauses reminders until the chosen date. It never sends one automatically.

</details>

### Ask Rive

Open [Ask Rive](https://rive-fleet.ansarctica.workers.dev/#ask). Try **“Who owes us?”** and then **“Who can I remind today?”** The difference is **101,000 FCFA** across Ouattara and Kra. Open the supporting records beside the answer to check why.

The same payment rules run with or without AI. The assistant explains the figures and points to receipts, dates and messages. It cannot credit a driver, waive a charge or contact anyone. **Ask** sends the question and relevant records to OpenAI. Use fictional data only.

### What drivers see

In the [driver app](https://rive-fleet.ansarctica.workers.dev/driver), choose **Koné Adama**. He can check the days he owes, open a receipt or report a missing payment. The office sees his report and can reply after checking the till or Wave.

**Vehicle ownership** stays pending until the purchase agreement sets a target and a share of eligible payments. For example, a 25% share of Koné’s 132,000 would put 33,000 toward a 1,000,000 target. Those terms are illustrative. Deposits and unused credit stay separate.

<details>
<summary><strong>Try a payment, a repeat and a refund without changing the main demo</strong></summary>

[![Koné’s balance falls from 66,000 to 55,000, stays there on a repeat and returns to 66,000 after a refund.](docs/demo/payment.gif)](https://rive-fleet.ansarctica.workers.dev/demo?t=219.52)

Open the [simulator](https://rive-fleet.ansarctica.workers.dev/sim) and [test dashboard](https://rive-fleet.ansarctica.workers.dev/?demo) in the same browser. Simulate **11,000 FCFA for LBP-11**. Koné’s balance falls from 66,000 to 55,000 and the receipt covers 15 February. **Replay** leaves the balance at 55,000. **Refund** restores 66,000.

[Open the test driver app](https://rive-fleet.ansarctica.workers.dev/driver?demo) · [Watch the 66-second driver tour in French](https://github.com/ansarctica/rive-fleet/raw/refs/heads/main/Rive-driver.mp4)

</details>

## Reports and guides

| For the reviewer or team | English | Français |
| --- | --- | --- |
| Part A · Payment options, responsibilities and first four weeks | [Five-page plan](docs/part-a/system-en.pdf) | [Plan en cinq pages](docs/part-a/system-fr.pdf) |
| Part B · Morning report and all 22 balances | [Read](results/report-en.md) · [Print](docs/sample-en.pdf) | [Lire](results/report-fr.md) · [Imprimer](docs/sample-fr.pdf) |
| Operations | [One-page guide](docs/quick-en.pdf) · [Full guide](docs/guide-en.md) | [Fiche pratique](docs/quick-fr.pdf) · [Guide complet](docs/guide-fr.md) |
| Unclear cases and alternative calculations | [Decision log](docs/assumptions-en.md) | [Décisions](docs/assumptions-fr.md) |
| [Download the full demo](https://github.com/ansarctica/rive-fleet/raw/refs/heads/main/Rive-demo.mp4) | [English subtitles](Rive-demo.en.srt) | [Sous-titres français](Rive-demo.fr.srt) |

<details>
<summary><strong>Part B · See all 22 balances and check the 321,000 FCFA total</strong></summary>

## Part B

### All 22 balances

Amounts are in FCFA. **Expected** includes January debt or credit and February charges. **Received** includes payments assigned to that driver after refunds. A negative balance means the driver has paid ahead. Days behind show the amount owed divided by the daily rate.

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

**Why collect 321,000 when the fleet balance is 291,000?** N’Guessan has 30,000 in credit. That money belongs to his account. Using it to reduce what nine other drivers owe would hide 30,000 of unpaid charges.

| How the figures fit together | FCFA |
| --- | ---: |
| January debt of 108,000 less 23,000 already paid ahead | 85,000 |
| 312 Economy days at 11,000 plus 54 Comfort days at 14,000 | 4,188,000 |
| Amount expected across all accounts | **4,273,000** |
| Wave payments of 4,044,000 less 200,000 in deposits, 11,000 unidentified and 14,000 refunded | 3,819,000 |
| Add 163,000 in office cash to get total payments credited | **3,982,000** |
| Expected less credited, across all drivers | **291,000** |
| Add back the 30,000 credit that belongs to N’Guessan | **321,000 overdue** |

**Separate check on the company wallet.** Starting from the 1,250,000 implied by the first entry, all 327 unique Wave movements agree with the running balance, ending at 5,502,210. This check includes fees, company transfers and payouts. Finance still needs to compare both endpoints with the provider because a statement can balance internally and still be incomplete.

[Opening balances](results/balances.csv) · [Daily charges](results/charges.csv) · [Receipts](results/transactions.csv) · [Days each receipt covered](results/allocations.csv) · [Cases to check](results/exceptions.csv)

</details>

<details>
<summary><strong>Part A · How I would launch collections in Abidjan</strong></summary>

## Part A

### How drivers should pay

I would pilot **Wave Business** with five drivers for a week and keep the Yopougon cash desk open. Drivers could pay after work from their phones, include their driver code and keep the receipt. One company statement gives finance a place to verify a payment before asking anyone to pay again.

| Option | Business decision |
| --- | --- |
| [Wave Business](https://www.wave.com/en/business/) | Confirm remote payment terms in writing first. Under the in-person tariff used in my estimate, the first 20,000 per day are free to the merchant, then 1% applies. On 240,000 that would cost 2,200. The sample statement charges 1% from the first franc, so the report uses its actual fees. |
| Office cash | Keep a fallback for service outages. Issue numbered receipts and have two people count and sign each day. Allow for travel, staff time and theft risk. |
| [Orange Money](https://developer.orange.com/apis/om-webpay) or [MTN MoMo](https://www.mtn.ci/momo/business-2/) | Compare coverage, cost and reliability if the pilot shows drivers struggle with Wave. Each new wallet adds another statement to check. |
| Direct deductions through Yango | Wait for confirmation of eligibility, consent, fees and settlement. Cash rides may leave too little money in a driver’s platform account. |

### Who keeps the records up to date?

| Team | Responsibility |
| --- | --- |
| Operations and fleet lead | Record signed contracts, both phone numbers, rates, vehicle plates and exact handover dates. Resolve overlapping dates before charging. |
| Finance and cashier | Approve opening balances, record each cash receipt and check the till against the book daily. Compare Wave references, fees, refunds and balances with the company statement. Check deposits at handover and departure and issue monthly ownership statements. |
| Dispatch and supervisor | Match daily trips, hours and fares to the assigned driver. Record when a car stops and returns, why, who was responsible and what evidence supports each day waived. Check open cases daily. |
| Driver and dispatch | Record mileage at handover and weekly. Use odometer photos for service planning. Limit location records to staff handling incidents. |
| Administration | Check licences, insurance, inspections and permits at intake and renewal. Plan alerts 30, 7 and 1 day before expiry. |

The supplied files lack purchase terms, mileage, location and most document dates. The [five-page plan](docs/part-a/system-en.pdf) lists the fields to collect and the provider terms to confirm.

### First four weeks

1. **Week 1 · Work by hand.** Verify assignments and starting balances. Run the five-driver pilot if approved. Check every receipt against the till or wallet and give every unexplained payment an owner.
2. **Week 2 · Import files.** Compare Rive with the manual report for every driver. Import the same statement twice. Check a refund, a correction, a handover and a Sunday.
3. **Week 3 · Compare live payments with files.** Start with simulated payments. Once Wave grants access, verify each [payment notification](https://docs.wave.com/webhook) and compare the results with the [daily statement](https://docs.wave.com/balance-api). A repeat must add nothing, a refund must undo the right payment and the statement must catch missed notifications.
4. **Week 4 · Decide whether to switch.** Compare [Yango Fleetroom](https://yango.com/en_ci/driver/partner/) reports with driver statements. Test a read-only connection if available. Require seven consecutive mornings with no unexplained wallet difference, a successful backup restore and finance approval. Keep using files if any check fails.

The demo uses files and simulations. Before connecting real accounts, confirm [Wave merchant access](https://docs.wave.com/business), [Yango data access](https://fleet.yandex.ru/docs/api/en/all-resources) and which fields each provider supplies in Côte d’Ivoire. Keep the same matching rules and daily checks as the fleet grows. Track how long the morning review takes, duplicate credits and payments still unidentified after 24 hours.

### What I would ask before launch

- When is a payment late, and how much grace time does a driver get?
- Who can approve a third-party payment, refund, deposit release or free day? What proof do they need?
- What share buys the vehicle? What happens to that share after an early payoff, a replacement or a departure?
- Who can view driver records and locations, how long should we keep them and which records may an AI service process?

[How the system would switch from files to live data](docs/04-Implementation.md#live-switch)

</details>

## AI disclosure

I designed the product and the morning workflow. I used Codex to implement it, run checks, make the walkthrough and help with provider research and bilingual documentation.

I tried **“top 5 earners last 3 weeks”** myself. The first answer took about 20 seconds, so I asked for a faster way to calculate the ranking. Both videos that show this question use the same [recorded AI reply](authoring/recorded-ranking.json), labelled on screen.

An independent calculation from the supplied files matched all 22 balances under the assumptions above. In one early test, the assistant confused the **3,000 paid** for Koffi Arsène’s 2 February charge with the **8,000 still due**. Rive now checks those amounts separately. [See the checks and remaining limits](docs/ask-rive-results.md).

<details>
<summary><strong>Run Rive locally, check the results or try a different daily rate</strong></summary>

## Run locally

[Download and extract the project](https://github.com/ansarctica/rive-fleet/archive/refs/heads/main.zip). On a computer with Python 3.10 or later, open **Start Rive.command** on macOS or **Start Rive.bat** on Windows. For an offline management dashboard, open **Rive.html** in desktop Chrome. The offline copy stores its own changes.

Alternatively, run these commands with Git and Python installed.

```sh
git clone https://github.com/ansarctica/rive-fleet.git
cd rive-fleet
python3 run.py --open
```

On Windows use `py run.py --open`. The accounts and reports work without an API key or additional Python packages.

### Setup and limits

- **Fictional data only.** Each browser gets its own hosted sample. Anyone with a **Share** link can view and change that copy. Anyone using the local computer can open every sample account. A real rollout needs verified identities, permissions, access logs, retention rules and tested backups.
- **Optional AI.** Copy [.env.example](.env.example) to `.env`, enter `OPENAI_API_KEY` privately and restart the local server. The example sets a USD 0.50 allowance. The hosted demo shares estimated limits of USD 0.05 per question, USD 0.80 per UTC day and USD 4 overall. Use **What OpenAI sees → Preview locally** to inspect a request first.
- **Checks.** GPT-6 Luna explains the results. Rive checks amounts, dates and links to the source records. If the answer fails twice, Rive withholds it. The [optional cash tool](tools/ai_cash.py) suggests entries for staff to verify.
- **Storage.** The local server saves changes under `.local/`. The offline copy uses browser storage. Back up the version you use before moving or resetting it.

### Reproduce the results

```sh
python3 results.py
python3 -m unittest discover -s tests
python3 -m unittest cloud.test_storage
```

The first command rebuilds both reports and five CSVs. The PDFs and README preserve the original figures. The [reconciliation tests](tests/test_reconciliation.py) check all 22 accounts.

**Try a rate change.** In **Data → Test a rate**, choose Economy, 15 February 2027 and 12,000 FCFA. The preview raises overdue payments to 429,000. LBP-01 owes 6,000 for six affected days. LBP-09 left earlier and still owes 85,000.

[Local setup and rule changes](REFERENCE.md#run-tests-and-adjust-the-rules) · [Implementation](docs/04-Implementation.md) · [Cloud deployment](cloud/README.md) · [Offline notices](portable/NOTICE.md)

</details>
