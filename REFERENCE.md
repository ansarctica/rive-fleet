# Rive · Local workstation reference

[Project and results](README.md) · [Hosted dashboard](https://rive-fleet.ansarctica.workers.dev/) · [Cloud deployment](cloud/README.md)

The two short demonstrations are included as silent, captioned MP4 files. Open [Ask Rive](docs/demo/ask-rive.mp4) to follow a recorded ranking back to the trip data, or [Trace a receipt](docs/demo/trace-a-receipt.mp4) to follow a cash correction by hand.

These instructions cover the local Python server, the offline copy and optional development tools. Links to `127.0.0.1` open a running local server.

**For the local app, extract the folder and open [Start Rive.command](Start%20Rive.command) on Mac or [Start Rive.bat](Start%20Rive.bat) on Windows.** Python 3.10+ and a current browser are enough. The app opens in French. Select EN for English. From a terminal, run `python3 run.py --open` in this folder. The [local address](http://127.0.0.1:8471/) works while the server is running.

**For a standalone offline copy**, open [Rive.html](Rive.html) in current desktop Chrome. Its bundled Python runtime loads on first use. Accounting and the built-in **Ledger tools** work without a connection. Ask Rive runs on the hosted site or the local Python server with an OpenAI API key.

**En français** · Lancez **Start Rive** pour le bureau local. Seul l’assistant en ligne nécessite une clé API OpenAI sur ce serveur. Sans installation, ouvrez [Rive.html](Rive.html) dans Chrome. Consultez le [guide du matin](docs/guide-fr.md) et les [22 soldes](results/report-fr.md). Le simulateur est isolé. Aucun message n’est envoyé.

At 08:00 GMT on 22 February 2027, nine drivers owe **321,000 XOF** in the supplied synthetic data. The largest debt is LBP-09 at 85,000 XOF. Verify LBP-05 and LBP-18 before requesting payment. One driver has 30,000 XOF in credit and a separate 11,000 XOF payment remains unidentified.

| Deliverable | English | Français |
| --- | --- | --- |
| Part A · payment recommendation, sources and rollout | [Five-page system map](docs/part-a/system-en.pdf) | [Schéma du système](docs/part-a/system-fr.pdf) |
| Daily operations | [Morning guide](docs/guide-en.md) | [Guide du matin](docs/guide-fr.md) |
| Part B · sample summary and all 22 balances | [Daily report](results/report-en.md) | [Point du jour](results/report-fr.md) |
| Assumptions, exceptions and alternatives | [Decisions](docs/assumptions-en.md) | [Décisions](docs/assumptions-fr.md) |
| [4 min 39 s walkthrough](Rive-demo.mp4) with selectable subtitles | [English captions](Rive-demo.en.srt) | [Sous-titres français](Rive-demo.fr.srt) |

[Balances](results/balances.csv) · [Charges](results/charges.csv) · [Transactions](results/transactions.csv) · [Allocations](results/allocations.csv) · [Exceptions](results/exceptions.csv) · [Implementation and live switch](docs/04-Implementation.md)

## Try both sides together

[Watch the 66-second driver walkthrough in French](Rive-driver.mp4). This silent supplement follows Koné from his balance to a claim and its outcome. The main 4:39 walkthrough uses an isolated copy of the application. It includes one clearly labelled replay of an actual Luna response and two selectable subtitle tracks.

**Local workstation access.** The [management desk](http://127.0.0.1:8471/) opens directly without a sign-in. Anyone on this computer can view and change the fleet ledger or choose any driver. Keep Rive on one trusted workstation with fictional records. The offline file contains the entire fleet and is for management only.

Open the [driver app](http://127.0.0.1:8471/driver) for the current ledger or [the test workspace](http://127.0.0.1:8471/driver?demo) to practice. Search by name or driver ID and tap a name. No driver password is required. Tap the initials and choose **Switch driver** to return to the list.

1. In **Overview**, open Koné Adama (LBP-11). Choose **Driver access → Try in test workspace**. The amber banner marks the separate rehearsal ledger. Switch to EN in the header if needed.
2. Select **Open driver app**. Koné’s account opens directly in a new tab. Tap his initials and choose EN for English.
3. **Simulate Wave payment** for 11,000 FCFA. The driver sees 55,000 remaining. Open the newest receipt to see 15 February covered. The management test ledger shows the same change. The working ledger still shows 66,000. No money moves.
4. Back in the test desk, open **Draft → Simulate WhatsApp send** for LBP-11. In the driver tab, open **Messages** and ask which day the receipt covered. Find Koné in **Messages → Needs reply** on the desk and reply there. His payment is already recorded. No payment report is needed.
5. Under **Driver access → Vehicle ownership**, try a fictional target of 1,000,000 and a 25% share from 1 February 2027. **Vehicle** now shows 35,750 contributed. Deposits stay separate. Without terms, the app shows **Terms pending**.

The Wave simulation button is limited to eligible accounts in the test workspace. Both tabs check for changes. An open form preserves the draft if another person updates the account.

**Français** · Dans [l’espace de test](http://127.0.0.1:8471/driver?demo), touchez **Koné Adama**. Pour revenir à la liste, touchez les initiales puis **Changer de chauffeur**. Au bureau, **Messages → À répondre** regroupe les échanges en attente. Toute personne sur cet ordinateur peut modifier le registre et ouvrir chaque compte chauffeur. Utilisez uniquement des données fictives. Consultez le [guide du matin](docs/guide-fr.md).

## Verify it in a minute

1. Open **Overview**. The red day counts show the largest arrears. Switch to **Verify** for evidence-only French drafts. Open **Daily report** to print the management summary.
2. Open Koffi Arsène, LBP-09. Opening debt of 44,000 plus nine charges of 11,000 less receipts of 58,000 leaves 85,000. Select a day to see its funding or a payment to see the days covered. His replacement has a separate account.
3. Search for **WA-11**. The cashier’s 20,000 correction supersedes 22,000. It covers 11,000 on 9 February and 9,000 on 10 February.
4. Choose the date at the top. Replay 11 February, first with messages available by 08:00 and then with later repair evidence. LBP-08 moves from 22,000 pending verification to zero. **Current close** returns to the working ledger. Neither replay edits it.

## A short morning routine

- **Overview** puts the outstanding amount and worklist together. Seven drivers totaling 220,000 XOF are eligible for drafts. Two accounts totaling 101,000 XOF need evidence first. Select a metric to inspect it, or open **Total collected** and select a chart date.
- **Payments** opens by day. Expand a date or search for a payer, driver, amount or receipt. Set dates and filters to narrow the totals. **Export view** includes the entire selection, including collapsed days and receipts beyond the current page.
- **Drivers** shows the calendar, payment allocations, trip history and French statement. Select **Schedule follow-up** on an overdue account to defer contact without changing the balance. The reporting cutoff controls that date. Staff can end the pause with a reason. A cleared account automatically loses its pause. Evidence checks remain separate.
- **Vehicles** flags missing, expired and soon-to-expire insurance records. **Data** contains imports, backups, rate tests and the separate simulator.

See [payment cases](docs/payment-edges.md) and [calendar decisions](docs/calendar-edges.md) for the extra assumptions, including partial returns, ambiguous references, deposit installments, one-off billable days and future vehicle handovers.

## Messages and payment reports

Open [Messages](http://127.0.0.1:8471/#messages) on the desk. Search by driver name, code or message text. To start a conversation, select someone under **Drivers without a conversation**. A hold or scheduled pause limits what you can send. The internal group opens separately through **Operations group**. The desk sends the office side of each private conversation. Use the [driver app](http://127.0.0.1:8471/driver) to write as a driver, flag a missing payment or dispute a charge.

**Needs reply** lists conversations where the driver wrote last. **Review** lists those with open cases. Replying clears the first flag and leaves the review open. Messages in the normal workspace survive a restart. The separate server test workspace resets on restart. Rive sends nothing to WhatsApp.

Under the [fleet rules](fleet_dataset/README.md), drivers normally pay without sending a separate report.

- **Wave** payments appear in the company’s Wave Business statement. The driver should include their ID in the transfer message.
- **Cash** goes to the Yopougon office. The cashier reports it in the [internal group](fleet_dataset/whatsapp_ops_group_export.txt). Check the till and record each receipt once. Search the group for **WA-11** to see Bamba’s 22,000 XOF report corrected to 20,000 XOF.
- **Missing payment** is an optional driver report. It pauses reminders while the office checks the evidence. On 18 February, operations reported that Ouattara said he had sent 11,000 XOF the day before. His balance remains 68,000 XOF because the statement lacks a matching transaction.

## Small screens

The manager site has a [phone layout](docs/manager-mobile-en.png). On a narrow screen, open the menu beside the Rive logo to switch sections. Use the hosted links above for a separate phone. The local Python server listens on this computer only. There is no native mobile app.

## Ask Rive

Open [Ask Rive](http://127.0.0.1:8471/#ask) from the management header to investigate the fleet. Open it from a driver’s account to restrict the question to that account. **Selecting Ask sends the question to the paid OpenAI API.** Use fictional records only. For direct questions about balances, reminders and contact lists, the model chooses a complete reply built from the current records. This also works for a single simulated payment, a clear follow-up about a previous ranking and some deposit breakdowns. For broader questions the model writes the explanation. Rive supplies the figures, dates and links and checks the result before display. The assistant cannot edit the ledger, approve decisions or send messages.

**Try the sample account.** [Open Ask Rive for LBP-09](http://127.0.0.1:8471/#ask/LBP-09/balance). The link only selects the account. Ask “How much does LBP-09 owe?” The sample balance is 85,000 FCFA. Follow up with “Which receipt partly funded 2 February, how much was covered and what remains?” In the [French example](docs/ask-rive-allocation-fr.png), open the [receipt](docs/ask-rive-receipt-fr.png) and the [charge](docs/ask-rive-charge-fr.png) to check the 3,000 FCFA covered and 8,000 FCFA unpaid.

From the header, open **Try a fleet question** and select an example to fill the empty question box. You can edit it before pressing **Ask**. Try “Last week, chart the top five earners and show daily fleet trips.” Select a bar to open its account or day. Earnings mean gross Yango fares before expenses. Missing days have unknown activity. The desk uses the GMT close as its clock. Last week runs from Monday through Sunday. The last seven days include the partial cutoff day.

Try **“Top 5 earners last 3 weeks”** for the three most recent complete Monday–Sunday weeks. In the sample that means 1–21 February 2027. Ask for “the last 21 days” to include the partial day on 22 February. For a simple weekly ranking, Rive calculates the totals first and sends Luna the ranked rows by driver code. Rive checks the reply and attaches the chart, coverage notes and supporting records. Questions with additional filters or requests use the broader analysis.

### More questions for the sample fleet

- “Who is eligible for a reminder today? Explain the blocked amounts and show the reviews.”
- “Which day had the most trips across the fleet? Also find the largest assigned Wave payment. Take the latest if tied and link both records.”
- “Reconcile the Wave wallet movement to driver payments. Account for the fees and deposits.”
- “Compare gross fares and net payments for 8–14 February with 15–21 February. How much did each total change?”
- “Compare the trips during the disputed outage with the days still unpaid for LBP-18.”

### What goes to OpenAI

**What OpenAI sees → Preview locally** runs on this computer without contacting OpenAI. Review the question, model, records, instructions and allowed links. Rive replaces recognized names, phone numbers, plates and transaction IDs with codes locally. Personal details can remain in free text. Confirm any suggested spelling against the linked account before acting.

- A standalone balance question, a simple reminder decision, a list of debtors or eligible reminders, a short driver label such as `LB-9` or a request to open that driver’s chat can use just the relevant facts and allowed links. **Exact data** shows what the model receives. It has no further access to records or messages for that request. A label alone prompts a clarification.
- For broader questions, Rive can send a small account in full or start with a summary and let the model read additional records in scope. Where available, compare **Initial data** with **All available data** and inspect **Allowed queries**. The model can follow receipts to service dates and check related reviews.
- **Send all records in scope up front** bypasses focused inputs and summary lookups for that question. The account boundary and message selections still apply.
- An investigation can include message activity. For original wording, select up to 12 operations messages in fleet view or private messages in an account. **Include all source text** makes conversations, senders, notes and payment memos in scope available for one question. Fleet scope includes all private conversations, group messages, review evidence, incident details and the change log.
- Follow-ups can include up to four prior exchanges for the same scope and ledger revision. Replies may mention earlier attachments. Uncheck **Include prior questions and answers** to start fresh or choose **Clear**. Reloading or changing the ledger revision clears the thread.

**Check a day or a waiver.** Ask “Across all disputed breakdown days, how many trips were recorded, how much was charged and what remains unpaid?” Open the reference beside the amount. A [category total](docs/ask-rive-dispute-en.png) opens **View service days**. Each row opens the underlying driver charge. A missing Yango record leaves activity unknown. A trip record alone cannot establish why a breakdown was reported.

**Check an answer** by selecting the account, receipt, date, message or review beside a point. Expand **Records and inline references** for the numbered citations and any extra lookup count. Choose **Back to answer** after inspecting a detail. After opening a list, reopen Ask Rive from the header. Rive evaluates supported calculations locally. A message can establish what someone reported. Confirm money received against a posted receipt. Even a correct figure can answer the wrong question.

**Try “Who owes us?” and “Who can I remind today?”** In the sample, nine accounts owe 321,000 FCFA. Two balances are on hold, leaving [seven drivers eligible for reminders](docs/ask-rive-ready-en.png) for 220,000 FCFA. If a driver is also on a contact pause, wait until the pause ends before asking for evidence.

**What Rive checks.** The assistant matches a receipt to its account and posting date, then checks how much went to each service day. A sum cannot count the same payment through two different links. In the [departure example](docs/ask-rive-departure-fr.png), two receipts of 10,000 FCFA each have different posting dates and both count. If a draft fails verification twice, the desk withholds it. Explanations, especially guesses about intent or missing records, still need review. See the [verification examples](docs/ask-rive-results.md).

### Setup and limits

The management server calls the paid OpenAI Responses API. It always uses **GPT‑6 Luna** with **Medium** reasoning. The server rejects requests to change these settings and never switches models. A rejected API request, a quota error or a timeout stops the attempt. If a draft fails the evidence checks, Rive can request one correction and will withhold a second invalid answer.

Ask Rive requests [Fast mode](https://developers.openai.com/api/docs/guides/fast-mode) at [twice the Standard token rates](https://developers.openai.com/api/docs/models/gpt-6-luna). A large call can use Standard when the Fast reservation would exceed the remaining per-question allowance. OpenAI may also serve a request at Standard speed. The answer shows **Fast** only when OpenAI confirms it for every model call.

**Set up a separate installation.** Copy `.env.example` to `.env` beside `run.py`, restrict it to your account and fill in `OPENAI_API_KEY`. Use plain, unquoted values. The server looks first for the environment variable `OPENAI_API_KEY`, then an absolute path in the environment variable `RIVE_OPENAI_KEY_FILE`, then the local `.env` key, then a legacy file pointer in `.private/key-path`. Restart the server after changing its process environment. Local state and secrets stay out of Git and the submission ZIP. Anyone with access to the local manager desk can submit paid questions.

**Check the estimate** with `python3 -m app.api_budget` in the Rive folder. The split configuration uses **$0.50 locally** and **$4.00 in total on Cloudflare**. All visitors share a **$0.80 daily limit** within that cloud allowance. Only the daily counter resets at midnight UTC. An unconfigured standalone server defaults to $4.50. Each has a **$0.05 limit per question**, including lookups and any correction. The [local counter](app/api_budget.py) persists in `.private/usage.sqlite3` across restarts, workspaces and paid tests in the same folder. It reserves funds before each generation and reconciles them with returned token usage. A timeout can leave the reservation in place. Deleting the file or running a separate copy starts a fresh counter.

Set `RIVE_API_BUDGET_USD` on the local server to change the local cumulative allowance. Use `0` to pause online questions. These are local estimates at [Luna rates](https://developers.openai.com/api/docs/models/gpt-6-luna). Other applications, billing adjustments and changes in price can affect the actual credit balance. Check the [OpenAI usage dashboard](https://platform.openai.com/usage) for account usage. The offline file, historical replay and test workspace offer **Ledger tools → Local calculations**. The driver app has its own local statement.

You can close the panel during analysis or submit up to three independent questions at once. A fourth can receive a busy response. While a reply is pending, a new question in that thread starts without history. A manual retry needs a fresh selection of any attachments. See the [evaluation results and limitations](docs/ask-rive-results.md).

## Storage and recovery

The [hosted demo](cloud/README.md) uses separate cloud storage. A shared link grants access to that fictional workspace. For the local versions, choose one of the stores below.

Use a single trusted operator and fictional records. Browser changes live in IndexedDB for this file path and browser profile. Moving the file, private browsing or clearing browser data can lose that workspace. The standalone simulator has its own persistent store. Use **Data → Back up** before moving, resetting or changing versions. **Restore** previews a compatible JSON snapshot, then replaces the working ledger after confirmation. Never open a backup from an untrusted source. The files contain readable personal and payment fields.

The local server runs the same accounting code with filesystem storage. Set the PORT environment variable if port 8471 is occupied. Keep one server running in a writable folder and stop it with Ctrl+C. State lives in `.local/state.json` with previous revisions alongside it. The server simulator clears on restart.

The browser and server have separate stores. Use a backup to transfer a close. Each driver session loads only the selected account’s statement. Driver sessions expire after 30 idle minutes or 12 hours total. Restarting clears driver sessions and test data. Backups exclude session tokens.

Keep the server on loopback. Use the hosted demo on a phone. A real fleet would require individual staff identities, verified driver enrollment and access controls. No Wave, Yango or WhatsApp account is connected. The offline file and backups must stay private. See the [implementation notes](docs/04-Implementation.md) for the access model and deployment limits.

## Run tests and adjust the rules

The one-page PDFs in `docs` are dated snapshots of the supplied fleet. After a rule change, regenerate the current reports and CSVs with `python3 results.py`. The snapshot PDFs stay on the original tariff. Run `python3 authoring/handouts.py` on the original data to reproduce them with Python Playwright and Chrome.

The standard checks run offline. **Commands with `RIVE_LIVE_API=1` spend API credit.** Start with a single fictional case. Full suites can make hundreds of requests. The flag only controls test and extraction scripts. Selecting **Ask** on the live management desk submits a paid question.

| Command from the project root | Use |
| --- | --- |
| `python3 -m unittest discover -s tests` | Run the standard-library accounting, evidence and operations tests. |
| `python3 -m unittest discover -s tests -p test_provenance.py` | Try wrong account assignments, swapped amounts, duplicate entries, missing sources and misleading wording without an API call. |
| `python3 results.py` | Generate both sample reports and five audit CSVs from the supplied inputs. Local decisions stay separate. |
| `python3 tests/browser.py` | Run workflow checks against a temporary local server on port 8464. |
| `python3 tests/messages_browser.py` | Verify the simulated WhatsApp workflow and message selection in Chrome with a mock assistant, plus a separate offline pass. |
| `python3 tests/desk_browser.py` | Exercise date filters, the follow-up lifecycle, the assistant and allocation links on port 8485. Uses a mocked model unless you explicitly set `RIVE_LIVE_API=1`. |
| `python3 tests/assistant_browser.py` | Check local preview, source selection, numbered citations, navigation and follow-ups in a temporary workspace. |
| `python3 tests/source_links_browser.py` | Check links to individual messages and audit log entries in French and English, including repeated text, in Chrome without a model call. |
| `python3 tests/day_evidence_browser.py` | Verify the day and downtime totals against the charge rows and open the links in English and French, including on a phone-sized screen. |
| `python3 tests/analytics_browser.py` | Check clarifications, chat links, charts and small screens with simulated model replies. |
| `RIVE_LIVE_API=1 python3 tests/analytics_live.py` | Run the fictional analytics cases, three at once. Pass case names to select a subset. |
| `RIVE_LIVE_API=1 python3 tests/verification_live.py` | Ask the same questions after changing fictional balances and contact restrictions. |
| `python3 tests/assistant_timing.py` | Measure Chrome and verification overhead with simulated English and French replies. Set `RIVE_LIVE_API=1` to add two online investigations. |
| `python3 tests/assistant_parallel.py` | Measure three independent, overlapping questions through verified answers. Uses a mock unless `RIVE_LIVE_API=1`. |
| `RIVE_LIVE_API=1 python3 tests/assistant_live.py refund` | Send one fictional case with full records. Omitting the case runs the paid suite. |
| `RIVE_LIVE_API=1 python3 tests/assistant_live.py --desk priority two_records crosscheck daily peak untrusted` | Exercise the default desk route on six online questions, including scoped reads, permissions and links. |
| `RIVE_LIVE_API=1 python3 tools/assistant_profile.py --desk peak two_records` | Measure requests, usage, validation retries and read counts without printing questions, records or answers. |
| `RIVE_LIVE_API=1 python3 tools/assistant_profile.py --analytics balance` | Check one short paid question. See the [live checks and their limitations](docs/ask-rive-results.md). |
| `python3 tests/driver_browser.py` | Exercise the management and driver tabs together, including access, simulation, ownership, messages, stale drafts and disconnection. |
| `python3 tests/driver_edges_browser.py` | Test six driver statements, matched allocations, refunds, deposits and account switching on small screens. |
| `python3 tests/offline.py` | Exercise the standalone file offline in an isolated browser profile. |
| `python3 docs/part-a/render.py` | Print the two editable HTML system maps and verify space above every footer. |
| `npm ci --prefix portable --ignore-scripts` followed by `python3 portable/build.py` | Rebuild Rive.html after changing code, data, rules or maps. Node 24+ with npm is sufficient. |

Browser checks and map rendering require Google Chrome and the optional Python package Playwright. The application, reports and unit tests use the standard library on the server. The optional video tooling in [authoring](authoring/) uses macOS speech synthesis, Playwright, Chrome and ffmpeg or imageio-ffmpeg. Run `python3 authoring/driver_tour.py` with imageio-ffmpeg installed to record the separate driver walkthrough. The [runtime notices](portable/NOTICE.md) identify the embedded software.

For a live change, open **Data → Test a rate**. Choose Economy, 15 February 2027 and 12,000 XOF. Six billable days change for LBP-01, leaving 6,000 XOF due. LBP-09’s contract had already ended. No data is saved. To adopt that example in a copy, set the following property in [rules.json](app/rules.json) and restart the local server.

```json
"rates_from": {"2027-02-15": {"Economy": 12000}}
```

The latest applicable rate wins. With a full-period Economy override of 12,000, LBP-01 owes 18,000 instead. Sunday is 6 in `free_weekdays`. Rebuild the HTML separately. Restore the original rules before running the baseline tests. The written assessment assumptions describe the original tariff.
