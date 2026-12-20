# Rive · morning guide

[One-page shift guide](quick-en.pdf) · [Sample report](sample-en.pdf) · [Open the hosted desk](https://rive-fleet.ansarctica.workers.dev/)

Launch **Start Rive** for the local server or open **Rive.html** in desktop Chrome for offline work. Select **EN**. Use fictional data only. Work from one copy. The date on Overview is the accounting cutoff in Abidjan, independent of your computer clock.

In the [phone layout](manager-mobile-en.png), tap the menu beside the Rive logo to change sections. The server runs on this computer only. A separate phone cannot reach it.

## At 08:00

1. In **Data**, back up the current ledger. Choose **Update files**. Select one or more of the seven original file names with the same columns in UTF-8. Supply cumulative files from 1 February 2027. Other sources carry forward. Tick **Wave only · append** only for an incremental Wave statement. Check the cutoff. Charges run through yesterday and payments through the exact cutoff.
2. Enter both independently read Wave portal balances when available. **Preview** and compare totals, removed IDs, changed accounts and coverage. A green arithmetic check alone cannot detect every missing row. Cancel unexplained changes. Explain a legitimate correction or quiet day and confirm coverage when moving forward. Use complete statements periodically even if you usually append.
3. **Add receipt** records office cash with a unique ID, driver, purpose and actual GMT time. **Import cash register** accepts one completed day from 22 February onward. Count all receipts and deposits for that day, including entries already posted manually. Do not re-enter the nine original cashier messages. If a new cashier message appears in Review, check it against the book before posting or closing.
4. In **Vehicles**, log a one-day incident with the reporter and evidence. Use one entry per day or import the full downtime log. Remove overlapping local entries with a reason before bringing the same events into the file. In **Review**, check the assignment, garage and Yango activity. Only verified full-day outages outside the driver’s control qualify. A missing record alone is insufficient. Correct contradictory sources before granting relief.
5. Open **Overview**. Sort the list by amount, driver or days. **Overdue** lists accounts ready for reminders. **Needs verification** shows the reason for each hold. **Postponed** shows the follow-up date. Review the text before copying. The app sends nothing. Print **Daily report** for management and back up the close.

**Drivers** gives each account one status. A zero balance is **Settled** and a negative balance is **Credit**. **Total outstanding** includes all three groups with positive balances. If an account has both a hold and a future follow-up, **Needs verification** takes priority. You can check the records while contact stays paused.

## From a total to a receipt

On Overview, choose **Total collected** and click a date on the chart. Under **Payments**, expand any day or enter a name, amount or receipt ID. Narrow it by date or channel. The export includes every match. An account’s calendar distinguishes paid, partly paid, unpaid and free days. Click a day to find its receipts. Select an allocation in a receipt to return to the charge.

**Remind me later** records a date and reason. This pauses drafts until that date’s close. A partial payment keeps the pause. Full settlement clears it. End a pause with a reason if needed. Evidence checks still apply. Nothing is sent on the follow-up date.

### Ask Rive

On the current management desk, open [Ask Rive](https://rive-fleet.ansarctica.workers.dev/#ask) from the header to compare the fleet or from a driver’s account to stay within that account. **Selecting Ask sends the question to the paid OpenAI API.** Use fictional data only. In the offline file or historical replay, use **Overview** to find accounts to check and open a driver’s calendar to trace payments.

1. [Open the assistant for LBP-09](https://rive-fleet.ansarctica.workers.dev/#ask/LBP-09/balance). The link only selects the account. Type “How much does LBP-09 owe?” Open **What OpenAI sees → Preview locally** to check the data, instructions and available links without sending anything to OpenAI.
2. Select **Ask**. The model writes the answer and Rive checks its figures and sources before showing it. The sample account owes 85,000 FCFA. You can close the panel during analysis and return later.
3. Ask “Which receipt partly covered 2 February? How much is still due for that day?” Open the receipt and charge beside the answer. In the sample, the 20 February payment covered 3,000 FCFA of 2 February, leaving 8,000 FCFA due. Choose **Back to answer** to return. **Records and inline references** lists each source and any additional lookups.

For a standalone balance question, driver label or chat link request, Rive can limit what it sends to the relevant facts and allowed links. The preview shows **Exact data**. The model has no other ledger or message access for that request. In a fresh conversation, try `LB-9` alone. The assistant asks what you need. For “Open the chat with LB-9”, select the conversation link yourself. Check any suggested name against the account.

For a large investigation, the model can start with a summary and request more records in scope. Compare **Initial data** and **All available data** in the preview. To bypass the smaller inputs, select **What OpenAI sees → Send all records in scope up front** for one question. Your message and source text choices still apply.

From the header, choose **Try a fleet question** and edit the example before submitting it. Try “Last week, chart the top five earners and show daily fleet trips.” Select a bar to open an account or day. Gross Yango fares are before expenses. A missing observation leaves activity unknown. Payments follow posting dates, with refunds deducted. At the sample GMT close on 22 February, last week means 15–21 February. The last seven days include 16–22 February.

For a [fleet day](ask-rive-day-fr.png) or [downtime category](ask-rive-dispute-en.png), open the citation, then choose **View service days**. Each row shows the applicable charge or exemption and any recorded trips and gross fares. Open the row to check that driver’s charge. A missing activity record cannot tell you how many trips the driver made.

Try “If LBP-11 pays 20,000 FCFA now, what would he still owe?” Rive applies the hypothetical payment to the oldest debt first. The actual balance and receipts stay unchanged. Always check the explanation against the sources. A reported payment can still be missing from the ledger. Only you can open links, simulate messages or record decisions.

Up to three independent questions can overlap. While a reply is pending, a new question in that conversation omits history. Afterward you can continue from the latest successful independent question. The tab keeps up to four exchanges for the same scope and ledger revision. Uncheck **Include prior questions and answers** to omit them or select **Clear** to discard them.

Ask Rive uses **GPT‑6 Luna** with High reasoning. It requests Fast mode and can use Standard to stay within the budget. If verification fails, Rive can request one paid correction within the $0.10 limit per question. Rive withholds a second unverifiable answer. Everyone using the hosted demo shares a $1.00 daily limit that resets at midnight UTC. See [API setup and spending limits](../README.md#setup-and-limits).

## Read and reply to messages

Open **Messages** in the main menu. Search the list or scan the latest activity. **Needs reply** shows who is waiting for an answer. **Review** shows conversations with open cases. Open a driver’s thread to reply. To start one, select the driver under **Drivers without a conversation**. If contact is on hold, Rive limits the available actions. Use the driver app to send the driver’s side of a private exchange. Staff can still simulate a cashier or operations report in the separate internal group. Rive saves these simulations locally. Nothing goes to WhatsApp.

Drivers do not need to report every payment. Check **Wave** payments against the company’s statement. For **cash**, the Yopougon cashier reports receipts in the internal group. Search the group for **WA-11**. The cashier corrected 22,000 to 20,000. Both messages open one receipt. Check the till and count 20,000 once.

The driver can use **Missing payment?** if a receipt is missing. This pauses reminders during review and leaves the balance unchanged. For a practice exchange, choose **Draft → Simulate WhatsApp send** on a driver account, then open **Messages** in the driver tab.

**Ask about chat** can send the sender, text and time of up to 12 selected messages to OpenAI for online processing. Use fictional data only. The selection clears after each request. **Include all source text** adds all chats, senders, notes and payment memos in scope. For the fleet, this includes every private thread, review evidence, the operations group and the change log. From an account it includes only that driver’s private messages and related notes and memos. Previous answers may mention earlier attachments. Preview the request before sending.

## Try the driver app

Use **Start Rive**. The [management desk](http://127.0.0.1:8471/) opens directly. **Anyone on this computer can change the fleet ledger and open any driver account.** Use one trusted workstation and fictional data only. The offline file is for management only.

1. Choose **Driver app** in the header to open the [driver list](http://127.0.0.1:8471/driver).
2. Search for **Koné Adama** or **LBP-11**. Select the driver to see the same balance as the dashboard.
3. In the driver app, **Balance details** explains the amount. Tap a receipt to see its days, then a day to see every contribution. Open the question mark for quick answers. **Messages** lets the driver write, dispute or report money already paid.
4. Simulate a Wave payment of 11,000 FCFA for LBP-11. Both views show the balance falling from 66,000 to 55,000. The new receipt covers 15 February. A review hold disables this action. No money moves.
5. When a driver reports a missing payment, check the statement or till in **Review**. Record a missing confirmed office receipt once. Match the receipt to the claim or reject the claim with evidence. The driver sees the outcome in **Messages**. Review notes stay on the desk. During a hold use the fixed acknowledgement. Investigate disputes and apply any corrections separately.
6. **Vehicles → V-11 → Vehicle ownership** saves an illustration only. For example, try a target of 1,000,000 FCFA and 25% from 1 February on LBP-11. The 33,000 attributed before the simulation becomes 35,750 after it. **Vehicle** shows the days behind the total. Amendments take effect on a later service day. Pausing stops new eligible days. Ending is final.
7. Tap the initials, then **Switch driver** to sign out and choose another account. Check the latest balance after losing connectivity. If a form is still open, retry with the same details. Verify the receipt list before starting a new payment.

## When something looks wrong

- **Pending Wave status** · Wait for the provider. Use a full replacement statement to confirm the final status. Never create a separate cash receipt.
- **Insurance** · Check the Vehicles filter for dates within 30 days, expired policies or missing dates. Confirm availability with dispatch separately.
- **Missing transfer** · Ask for a receipt. Confirm the exact credited Wave transaction or reject the claim with evidence. A case note keeps it open. Never assign Tanoh’s 13 February payment merely because it matches the amount reported for the 17th.
- **Wrong beneficiary or amount** · Open the receipt. Change or suspend the original posting. Void a wrong office receipt with a reason and use a fresh ID for a replacement. A Wave amount must come from the statement. Reopen a reviewed case to reverse its decision.
- **Third-party payer** · Check the sender and code with the driver. Suspend one disputed receipt or hold the group without explicit codes. Restore the individual payments only after verification.
- **Deposit** · Inspect the amount and timing separately. LBP-22’s last installment arrived at 08:02:51 on the start date. Confirm the handover time.
- **Stale revision** · Reload, verify the latest state and repeat the action only if necessary. Restore trusted backups under **Data**. Browser and server changes do not synchronize.

## Rehearse with the included examples

Back up first. At the original close, append [the single Wave receipt](../examples/wave_business_transactions.csv) with the append box checked. LBP-09 falls from 85,000 to 84,000 and total overdue falls to 320,000. Replaying that row changes no balance. Restore the backup.

For a separate practice close, move the cutoff to 23 February, 08:00. In this exercise only, assume no new Wave activity. Explain that assumption and confirm coverage. Import [the cashier register](../examples/cash.csv). Its count is 19,000 XOF. The missing Yango feed is flagged. Keep the close provisional until the evidence arrives. Restore the original backup after the exercise.

Under **Data → Wave simulation**, use **Replay** to repeat the last notification. The balance stays unchanged. **Refund** reverses the last simulated payment in both views.
