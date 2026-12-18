# Rive on Cloudflare

Open the [dashboard](https://rive-fleet.ansarctica.workers.dev/), [driver app](https://rive-fleet.ansarctica.workers.dev/driver) or [Ask Rive](https://rive-fleet.ansarctica.workers.dev/#ask). No password is required. The site starts in French. Select **EN** for English. The [walkthrough](https://rive-fleet.ansarctica.workers.dev/demo) opens independently of the dashboard. Pass `?lang=fr` for French captions and `&t=219.52` to start at the payment simulation.

**Use fictional data only.** Anyone can try the dashboard and choose any driver. Driver selection is a convenience. It does not verify identity.

## Try both views

1. Open the dashboard and select **Driver app**. Pick a name or search by driver ID. To change drivers, open **Profile → Switch driver**.
2. The top bar links the two views of the same fleet. Select **Dashboard** in the driver app to return. Both views receive changes over WebSockets.
3. To practice payments, open the [test dashboard](https://rive-fleet.ansarctica.workers.dev/?demo), then select **Driver app**. Choose LBP-11 and simulate a payment. The test workspace has its own balances. No money moves and no real messaging service is connected.

## Data and recovery

Each browser gets a random demo ID stored in that browser. The link between views carries the sample ID. Anyone with a copy of that link can view, edit and reset the same sample. Opening a normal link in a new tab uses the browser’s own sample. Clearing browser storage can lose access to your sample. Use **Data → Back up** first. Check the restore preview before replacing a ledger.

One Python Worker serves the app and static assets. A SQLite-backed Durable Object keeps each sample’s ledger and test workspace separate. A driver selection lasts up to 12 hours and is tied to one sample, workspace and driver identity. Resets and restores clear selections for the affected workspace. Uploads and serialized ledgers are limited to 8 MiB each. Saved demo data can be removed after 30 days without edits. The storage limit for all public ledgers combined is 512 MiB.

Public demos start from the fictional files in `fleet_dataset`. The earlier password-protected cloud ledger, the local Mac ledger and the standalone file are separate. The public Worker never opens the former private ledger or uses its login credentials.

## Ask Rive

All visitors share the same estimated OpenAI allowance. Open Ask Rive to see today's estimate and the cumulative total.

| Limit | Scope |
| --- | --- |
| $1.00 | All cloud visitors together, resets at midnight UTC |
| $4.00 | Cumulative cloud spending, including prior usage |
| $0.10 | One question, including follow-ups by the model and any verification retry |
| $0.50 | Separate cumulative allowance for local servers using the supplied split configuration |

Ask Rive uses GPT‑6 Luna with High reasoning and requests [Fast mode](https://developers.openai.com/api/docs/guides/fast-mode) for interactive questions. It estimates spending using [GPT‑6 Luna rates](https://developers.openai.com/api/docs/models/gpt-6-luna). For requests larger than 260,000 bytes, Rive asks OpenAI to count the input tokens. If the Fast estimate exceeds the remaining budget for a question, Rive checks whether Standard fits before requesting a reply. An answer displays **Fast** when the provider confirms it on every call.

The hosted app accepts up to three concurrent investigations and ten paid submissions per minute across all visitors. It reserves the estimated cost before each model call, then adjusts both counters using reported token usage and service tier. A call crossing midnight settles against its original UTC day. Missing usage can leave the reservation in place. A new browser, a demo reset or a redeployment keeps the same spending counters.

The daily limit is part of the $4 total. Previews remain free when a limit is reached. The counters are estimates. Check [OpenAI usage](https://platform.openai.com/usage) for actual billing.

## Develop and deploy

From the project root, install the pinned Wrangler CLI and start the local emulator. Leave the paid key out of `cloud/.dev.vars`.

```sh
cd cloud
npm ci
npm run dev
```

With the emulator on port 8787, run the following from the repository root in a second terminal. The browser checks use Playwright and Chrome. All checks use fictional data and avoid paid calls.

```sh
python3 -m unittest cloud.test_storage
python3 cloud/check.py
python3 cloud/check_browser.py
python3 cloud/check_video.py
```

In `cloud`, run `npm run check` for a dry run. The build includes the narrated MP4 and generates the player’s WebVTT tracks from both SRT files. It regenerates `cloud/dist` from explicit lists of server files and public assets. Keep private data out of both lists and the sample dataset.

For a routine deployment, check the target account with `npx wrangler whoami`, confirm the Worker name in `wrangler.jsonc` and run `npm run deploy` from `cloud`. The existing secrets and database persist. A GitHub push alone does not deploy the Worker.

For the first deployment or an OpenAI key rotation, set up a private `.env` at the repository root using `.env.example`. Run `python3 credentials.py --provision` from `cloud` to build and deploy with the OpenAI key as a Worker secret. Never put a key in source control, a public file, a URL or the Worker configuration.

This configuration targets the [free SQLite Durable Objects tier](https://developers.cloudflare.com/durable-objects/platform/pricing/). Traffic and storage remain subject to [Workers limits](https://developers.cloudflare.com/workers/platform/limits/).
