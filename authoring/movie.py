"""Record the synthetic Rive walkthrough with a temporary, isolated state.

Run `python3 authoring/movie.py` on macOS with Samantha, Playwright, Chrome
and either ffmpeg or imageio-ffmpeg installed. Use --work DIR to cache narration
and keep the original captures. Add --capture-only to inspect before encoding.
Neither this script nor its dependencies are part of the runtime application.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import wave

from playwright.sync_api import sync_playwright

from finish_video import FPS, encode

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SAMPLE_RATE = 22050
SPEED = 158
VOICE = "Samantha"
STATEMENT = "wave_business_transactions.csv"
SCENES = []


def scene(chapter, caption, *beats):
    """A beat is one spoken sentence and the actions shown while it plays."""
    SCENES.append((chapter, caption, beats))


MORNING = "01   /   Morning close"
TRACE = "02   /   Follow a payment"
REVIEW = "03   /   Before contact"
CASH = "04   /   Payments"
CHECK = "05   /   Exceptions"
IMPORT = "06   /   Daily imports"
TEST = "07   /   Payment test"
HANDOVER = "08   /   Handover"

scene(
    MORNING,
    "Abidjan    •    Monday, 22 February 2027    •    08:00 GMT",
    ("It’s Monday morning in Abidjan.",),
    ("Who owes the fleet money, and who should we call?", "point .metric"),
)
scene(
    MORNING,
    "Nine drivers owe 321,000 FCFA. A separate credit belongs to one driver.",
    ("Nine drivers owe three hundred and twenty one thousand francs.", "lang:1"),
    (
        "We keep another driver’s credit separate.",
        "collections",
        'point #drawer .periodBox .listrow:has-text("Credits")',
    ),
)
scene(
    MORNING,
    "No Sunday receipts. The cutoff includes payments through 08:00 on Monday.",
    (
        "Sunday was free and no payments came in.",
        'point #drawer .listrow:has-text("Yesterday")',
    ),
    (
        "But we still count receipts through eight on Monday morning.",
        "close",
        "point .calendar",
    ),
)
scene(
    MORNING,
    "The daily report ranks debts and flags accounts that need a check first.",
    ("The manager opens the daily report.", "summary"),
    ("No car is logged as still off the road.",),
    ("One payment remains unidentified.",),
)
scene(
    MORNING,
    "Seven drivers are ready for reminders. Two others need a check first.",
    ("Which drivers can we contact today?", "close", "scroll .focus"),
    ("The ledger identifies seven drivers.", "subset:1"),
    ("Two others need verification first.", "subset:2"),
)
scene(
    MORNING,
    "Ask Rive    /    Replay of a verified Luna answer on the sample fleet.",
    (
        "We can also ask which drivers earned the most.",
        "subset:0",
        "assist",
        "question",
    ),
    ("The first driver here is on hold.", "ranking"),
    (
        "These are passenger fares. Only a verified payment reduces what he owes.",
        "point #answer .aiBar",
    ),
)

scene(
    TRACE,
    "LBP-09 owes 85,000 FCFA. Charges ended on his last day, 10 February.",
    ("Start with the largest debt.", "close", "scroll .focus"),
    ("This driver left on February tenth.", "driver:LBP-09"),
    ("His daily charges stopped that evening.",),
)
scene(
    TRACE,
    "44,000 opening debt + 99,000 in charges − 58,000 paid = 85,000 FCFA",
    (
        "Add nine daily charges to his opening debt, then subtract his payments.",
        "point #drawer .box",
    ),
    (
        "Two receipts came in after he left.",
        "detail:1",
        "point #drawer tr[data-act^='pay:']",
    ),
)
scene(
    TRACE,
    "A private statement is previewed here. The ownership terms still need to be signed.",
    ("The office can preview the driver's own statement.", "statement:LBP-09"),
    (
        "Ownership stays pending until there is a signed agreement.",
        "point .driverPhone h3:last-of-type",
    ),
    (
        "Then return to his receipts.",
        'click #drawer [data-act="driver:LBP-09"]',
        "detail:1",
    ),
)
scene(
    TRACE,
    "The 20 February payment goes to the oldest outstanding charges.",
    ("Open the most recent receipt.", 'click #drawer tr[data-act^="pay:"]'),
    (
        "Here’s how it pays down the oldest debt first.",
        "point #drawer h3 + div .listrow:last-child",
    ),
)

scene(
    REVIEW,
    "LBP-05 reported a transfer. The claim alone earns no credit.",
    ("The next driver says he paid by Wave.", "close", "driver:LBP-05"),
    (
        "Open his case to read the original message.",
        'click #drawer [data-act="issue:claim05"]',
    ),
    ("There’s no verified transaction yet.",),
)
scene(
    REVIEW,
    "Ask for the receipt first. The payment request stays on hold.",
    (
        "Go back to the account and check the French draft.",
        'click #drawer [data-act="driver:LBP-05"]',
        'click #drawer [data-act="draft:LBP-05"]',
    ),
    ("It asks for evidence.", "point #message"),
    ("The operator decides whether to send anything.",),
)
scene(
    REVIEW,
    "LBP-02    /    13,000 FCFA due. Review the French draft before copying it.",
    ("Here is a payment reminder for Bamba.", "close", "draft:LBP-02"),
    ("The draft includes the amount and his driver code.", "point #message"),
)

scene(
    CASH,
    "LBP-20   /   14,000 paid − 140 company fee = 13,860 added to the wallet",
    (
        "The final Wave receipt came in at seven forty one this morning.",
        "close",
        'click a[href="#payments"]',
        "pay:T_IMF4NLUSAET5VZ",
    ),
    ("The full fourteen thousand covers Saturday.", "point #drawer h3 + div .listrow"),
    ("The company pays the fee.", 'point #drawer .listrow:has-text("Company fees")'),
)
scene(
    CASH,
    "Nine office receipts total 163,000 FCFA.",
    ("Now filter the payments by cash.", "close", "filter:2"),
    ("These nine receipts came from messages sent by the office cashier.",),
)
scene(
    CASH,
    "WA-11   /   The correction replaces 22,000 with 20,000 FCFA.",
    ("Open the receipt from February tenth.", "pay:WA-11"),
    ("The cashier corrected the amount before close.", "point #drawer .notice"),
    ("Both messages stay on file, with a single receipt for twenty thousand.",),
)
scene(
    CASH,
    "11,000 covers 9 February. The remaining 9,000 goes to 10 February.",
    (
        "Eleven thousand covers the ninth.",
        "point #drawer h3 + div .listrow:first-child",
    ),
    ("Nine thousand goes to the tenth.", "point #drawer h3 + div .listrow:last-child"),
    ("A later receipt clears the last two thousand.",),
)
scene(
    CASH,
    "A small payment can be the final installment on a daily charge.",
    ("The partial filter shows payments below the daily rate.", "close", "filter:3"),
    ("Check the full account before following up.",),
)
scene(
    CASH,
    "Security deposits stay separate from daily charges.",
    ("Two new drivers paid security deposits.", "filter:4"),
    ("One paid in two installments.",),
    ("Neither deposit reduces daily debt.",),
)

scene(
    CHECK,
    "An unknown sender paid 11,000 FCFA on 13 February.",
    (
        "This payment has no reliable match.",
        'click a[href="#review"]',
        "issue:T_DPBC2ZTDETKJLT",
    ),
    ("It came four days before the transfer our driver described.",),
    ("Leave it unassigned until the payer supplies proof.",),
)
scene(
    CHECK,
    "Doumbia’s registered phone points to LBP-13. His memo says LBP-03.",
    (
        "Here, the name and phone agree with driver thirteen.",
        "close",
        "issue:T_CRE6V6FWZLUZ6W",
    ),
    ("The memo says three.",),
    ("Confirm or change the match only with evidence.", "point #review textarea"),
)
scene(
    CHECK,
    "V-18   /   The reported breakdown overlaps with 9, 10 and 13 trips.",
    ("Another driver reported an engine failure.", "close", "issue:DT-06"),
    ("Yet the car recorded trips on all three days.",),
    ("Keep the charges and investigate before requesting payment.",),
)
scene(
    CHECK,
    "V-08   /   A dated repair message fills a gap in the garage log.",
    (
        "For a different car, the garage log lacks an end date.",
        "close",
        'click a[href="#cars"]',
        "search V-08",
    ),
    ("Operations confirmed repairs on the eleventh.", "car:V-08"),
    ("The driver would return the next morning.", "point #drawer .box"),
)
scene(
    CHECK,
    "The garage record and return date support three waived days.",
    (
        "That evidence supports three waived days.",
        "driver:LBP-08",
        'scroll #drawer [data-act="charge:2027-02-10"]',
    ),
    ("A missing trip record alone would be insufficient.",),
)

scene(
    IMPORT,
    "Wave   /   327 unique movements. The opening balance is inferred.",
    ("For the daily update, open Data.", "close", 'click a[href="#data"]'),
    ("The running balances agree, but the opening is inferred.", "scroll #walletCheck"),
    ("Check both ends against the provider’s records.",),
)
scene(
    IMPORT,
    "A shortened statement would make a settled driver appear overdue.",
    (
        "Here’s a test file missing that last Saturday payment.",
        "import",
        "short",
        "preview",
    ),
    (
        "The preview flags driver twenty before we change anyone’s account.",
        "point #preview .listrow",
    ),
    ("Cancel and get the complete export.", "close"),
)
scene(
    IMPORT,
    "Full statement   /   Preview the balances before applying the update.",
    ("Now select the complete statement.", "import", "file"),
    ("The preview keeps arrears at three hundred and twenty one thousand.", "preview"),
    ("Apply the update.", "apply"),
)
scene(
    IMPORT,
    "Import the same statement again. Arrears remain 321,000 FCFA.",
    ("What happens if the office imports it twice?", "import", "file", "preview"),
    ("The ledger counts each transaction identifier only once.", "apply"),
    ("Total arrears stay unchanged.", 'click a[href="#home"]', "point .metric"),
)

scene(
    TEST,
    "Separate test workspace    •    Synthetic accounts    •    No live money",
    ("Let’s test the future connection.", "split"),
    ("On the left is a payment simulator.", "point #wallet"),
    ("The dashboard on the right uses a separate test ledger.", "right .testbar"),
)
scene(
    TEST,
    "LBP-11 owes 66,000 FCFA. Simulate a payment of 11,000 FCFA.",
    ("Driver eleven owes sixty six thousand francs.", "point #wallet"),
    ("Simulate a payment of eleven thousand.", "send"),
    ("The server checks the signed notification.",),
)
scene(
    TEST,
    "The test account now owes 55,000 FCFA. Test arrears fall to 310,000 FCFA.",
    ("His balance falls to fifty five thousand.", "point #wallet"),
    ("Fleet arrears fall by exactly the same amount.", "right .metric"),
    ("Even the report carries a test label.", "testReport"),
)
scene(
    TEST,
    "Replay the same notification. Both balances stay unchanged.",
    ("The network might deliver that notification twice.", "rightClose"),
    ("Replay it.", "retry"),
    (
        "The ledger recognizes the duplicate and leaves both balances alone.",
        "point #outcome",
    ),
)
scene(
    TEST,
    "The refund links to the original payment and restores the previous debt.",
    ("Now refund the payment.", "refund"),
    (
        "The reversal restores the debt and keeps the original receipt traceable.",
        "right .metric",
    ),
)
scene(
    TEST,
    "A declined payment earns no credit.",
    ("Finally, simulate a decline.", "decline", "fail"),
    ("No credit is posted.", "point #outcome"),
)

scene(
    HANDOVER,
    "Before launch, verify real receipts, fees and reversals with Wave.",
    ("Back in the ordinary workspace, the accounts are unchanged.", "single", "lang:0"),
    ("Before launch, verify a real receipt, its fee and a reversal with Wave.",),
)
scene(
    HANDOVER,
    "Rive    /    The morning close, with a trail back to each receipt.",
    ("The team can now see who owes what.", "summary"),
    ("The report shows which accounts need evidence, and where to start today.",),
)


def narrate(work):
    """Synthesize each sentence separately so subtitles follow actual speech."""
    sound = bytearray()
    subtitles = []
    shots = []
    total = 0
    for number, (chapter, caption, beats) in enumerate(SCENES, 1):
        start = total
        events = []
        for sentence, *actions in beats:
            key = hashlib.sha256(f"{VOICE}:{SPEED}:{sentence}".encode()).hexdigest()[
                :16
            ]
            name = work / f"voice-{key}.wav"
            if not name.exists() or name.stat().st_size <= 4096:
                subprocess.run(
                    [
                        "say",
                        "-v",
                        VOICE,
                        "-r",
                        str(SPEED),
                        f"--data-format=LEI16@{SAMPLE_RATE}",
                        "-o",
                        name,
                        sentence,
                    ],
                    check=True,
                )
            with wave.open(str(name), "rb") as audio:
                assert audio.getparams()[:3] == (1, 2, SAMPLE_RATE)
                voice = audio.readframes(audio.getnframes())
                if not voice:
                    raise RuntimeError(
                        "No speech produced. Check macOS voice availability."
                    )
            seconds = len(voice) / (2 * SAMPLE_RATE)
            cue = total + 0.20
            pad = round(cue * SAMPLE_RATE) * 2 - len(sound)
            sound.extend(bytes(pad))
            sound.extend(voice)
            subtitles.append([cue, cue + seconds, sentence])
            length = max(seconds, 1.16 * len(actions))
            for i, action in enumerate(actions):
                events.append([total + i * length / len(actions), action])
            total = cue + length
        total += 0.62
        shots.append(
            dict(
                number=number,
                chapter=chapter,
                caption=caption,
                start=start,
                end=total,
                events=events,
            )
        )
    total += 0.6
    sound.extend(bytes(round(total * SAMPLE_RATE) * 2 - len(sound)))
    with wave.open(str(work / "speech.wav"), "wb") as out:
        out.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "NONE"))
        out.writeframes(sound)
    print(
        f"{len(shots)} scenes, {len(subtitles)} captions, {total:.2f} seconds",
        flush=True,
    )
    return dict(shots=shots, subtitles=subtitles, total=total)


STUDIO = """<!doctype html><meta charset="utf-8">
<style>
@font-face {font-family:Inter;src:url(/inter.woff2)}
* {box-sizing:border-box}
body {margin:0;background:#103b33;color:white;font:20px Inter}
main {height:900px;display:flex;background:#f6f8f7}
iframe {flex:1;min-width:0;border:0}
footer {height:100px;display:flex;align-items:center;gap:28px;padding:0 38px}
strong {font-size:17px;color:#acf194;width:238px;flex:none}
span {font-weight:500;line-height:1.35}
b {position:fixed;bottom:0;left:0;height:4px;background:#acf194}
</style>
<main><iframe id="one" src="/"></iframe></main>
<footer><strong></strong><span></span></footer><b></b>"""

POINTER = """<svg xmlns="http://www.w3.org/2000/svg" width="52" height="52" viewBox="0 0 52 52">
<circle cx="24" cy="24" r="21" fill="#1bb777" fill-opacity=".16" stroke="#057e56" stroke-width="2.5"/>
<circle cx="24" cy="24" r="23" fill="none" stroke="#fff" stroke-opacity=".95"/>
<path d="M24 24l3 23 5.2-6.8 3.8 8.1 4.5-2.2-4.2-8.2 8.4-.2Z"
    fill="#0d2936" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>"""


def record(work, root, timeline, url):
    """Capture the real app before and after each action, on a speech-based clock."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel=(
                "chrome"
                if shutil.which("google-chrome")
                or Path("/Applications/Google Chrome.app").exists()
                else None
            )
        )
        pg = browser.new_page(viewport=dict(width=1440, height=1000), locale="en-GB")
        pg.set_default_timeout(4500)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.set_content(POINTER)
        pg.locator("svg").screenshot(path=work / "pointer.png", omit_background=True)
        pg.route(
            url + "/studio",
            lambda route: route.fulfill(content_type="text/html", body=STUDIO),
        )

        # Only the recording browser can nest the app in the caption frame.
        def framed(route):
            response = route.fetch()
            headers = response.headers
            headers["content-security-policy"] = headers[
                "content-security-policy"
            ].replace("frame-ancestors 'none'", "frame-ancestors 'self'")
            route.fulfill(response=response, headers=headers)

        for suffix in ["/", "/sim", "/?demo"]:
            pg.route(url + suffix, framed)

        # Replay the actual recorded response offline. No API access or paid calls.
        def replay(route):
            data = route.request.post_data_json
            assert data["question"] == "top 5 earners last 3 weeks"
            assert data["rev"] == 0 and data["lang"] == "en"
            route.fulfill(
                path=HERE / "recorded-ranking.json", content_type="application/json"
            )

        pg.route(url + "/assistant", replay)
        pg.goto(url + "/studio")
        a = pg.frame_locator("#one")
        b = pg.frame_locator("#two")
        a.locator("h1").wait_for()
        pg.evaluate("document.fonts.ready")
        statement = root / "fleet_dataset" / STATEMENT
        short = b"\n".join(statement.read_bytes().splitlines()[:-1]) + b"\n"
        captures = {}
        motions = []
        rev = 0

        def snapshot(when):
            frame = round(when * FPS)
            name = f"capture-{frame:05d}.png"
            if errors:
                raise AssertionError(errors)
            pg.screenshot(path=work / name, animations="disabled")
            captures[frame] = name

        def step(when, instruction):
            nonlocal rev
            op, _, arg = instruction.partition(" ")
            if op in ["single", "split"]:
                pg.evaluate(
                    """split=>{document.querySelector("main").innerHTML=split?
                '<iframe id="one" style="flex:0 0 446px" src="/sim"></iframe><iframe id="two" src="/?demo"></iframe>':
                '<iframe id="one" src="/"></iframe>'}""",
                    op == "split",
                )
                a.locator("h1").wait_for()
                if op == "split":
                    b.locator("h1").wait_for()
                snapshot(when)
                return

            frame = b if op in ["right", "rightClose", "testReport"] else a
            targets = {
                "question": "#ask textarea",
                "ranking": "#ask [type=submit]",
                "file": "#files",
                "short": "#files",
                "preview": "#import button",
                "apply": "#import button",
                "search": "#search",
                "send": "#simulate button",
                "fail": "#simulate button",
                "decline": "#simulate [name=mode]",
                "testReport": 'main [data-act="summary"]',
                "summary": 'main [data-act="summary"]',
                "rightClose": '[data-act="close"]',
            }
            selector = targets.get(op, arg or f'[data-act="{op}"]')
            loc = frame.locator(selector).first
            if op == "scroll":
                loc.evaluate(
                    "(e)=>e.scrollIntoView({block:'center',behavior:'instant'})"
                )
                snapshot(when + 0.12)
                return
            loc.scroll_into_view_if_needed()
            box = loc.bounding_box()
            assert box and box["height"] > 0, instruction
            pos = (
                round(box["x"] + box["width"] * (0.78 if box["width"] > 130 else 0.6)),
                round(box["y"] + box["height"] * 0.58),
            )
            assert 0 <= pos[0] < 1440 and 0 <= pos[1] < 900, (instruction, pos)
            motions.append((when, *pos))
            snapshot(when)
            loc.hover()
            snapshot(when + 0.44)
            if op in ["right", "point"]:
                return
            if op == "question":
                loc.fill("top 5 earners last 3 weeks")
            elif op == "file":
                loc.set_input_files(str(statement))
            elif op == "short":
                loc.set_input_files(
                    dict(name=STATEMENT, mimeType="text/csv", buffer=short)
                )
            elif op == "search":
                loc.fill(arg)
            elif op == "decline":
                loc.select_option("fail")
            else:
                loc.click()
                if op == "preview":
                    a.locator("#preview .notice").first.wait_for()
                    summary = a.locator("#preview").inner_text()
                    if any(action == "short" for _, action in shot["events"]):
                        assert (
                            "LBP-20" in summary
                            and "335,000" in summary
                            and "T_IMF4NLUSAET5VZ" in summary
                        )
                    else:
                        assert "321,000" in summary
                elif op == "apply":
                    a.locator("#drawer[open]").wait_for(state="hidden")
                    rev += 1
                    assert pg.frames[1].evaluate("R.rev") == rev
                    assert (
                        pg.frames[1].evaluate("debts().reduce((n,d)=>n+d.balance,0)")
                        == 321000
                    )
                elif op in ["send", "retry", "refund", "fail"]:
                    message = {
                        "send": "Notification processed",
                        "refund": "Notification processed",
                        "retry": "Duplicate ignored",
                        "fail": "Payment declined",
                    }[op]
                    a.locator("#outcome").filter(has_text=message).wait_for()
                    driver_balance, fleet_balance = (
                        (55000, 310000) if op in ["send", "retry"] else (66000, 321000)
                    )
                    a.locator("#wallet").filter(
                        has_text=f"{driver_balance:,}"
                    ).wait_for()
                    b.locator(".metric").first.filter(
                        has_text=f"{fleet_balance:,}"
                    ).wait_for()
                elif op == "testReport":
                    b.locator("#report .testmark").wait_for()
                    assert "310,000" in b.locator("#report").inner_text()
                elif op in ("subset:1", "subset:2"):
                    assert a.locator(".focus tbody tr").count() == (
                        7 if op == "subset:1" else 2
                    )
                elif op == "ranking":
                    a.locator("#answer .aiBar").first.filter(
                        has_text="940,100"
                    ).wait_for()
                    assert a.locator("#answer .aiBar").count() == 5
                elif op == "draft:LBP-02":
                    text = a.locator("#message").input_value()
                    assert "13 000" in text.replace(chr(8239), " ").replace(
                        chr(160), " "
                    )
                    assert "LBP-02" in text
            pg.wait_for_timeout(90)
            snapshot(when + 0.68)

        for shot in timeline["shots"]:
            print(shot["number"], shot["caption"], flush=True)
            pg.evaluate(
                """([ch, cap, progress])=>{
                document.querySelector("strong").textContent=ch;
                document.querySelector("span").textContent=cap;
                document.querySelector("b").style.width=progress+"%";
                }""",
                [shot["chapter"], shot["caption"], 100 * shot["number"] / len(SCENES)],
            )
            assert pg.locator("footer span").bounding_box()["height"] < 80
            snapshot(shot["start"])
            for when, instruction in shot["events"]:
                step(when, instruction)
            shutil.copyfile(
                work / captures[max(captures)], work / f"scene-{shot['number']:02}.png"
            )
        assert not errors, errors
        assert "321" in a.locator("#report").inner_text() and rev == 2
        timeline.update(captures=sorted(captures.items()), motions=motions)
        browser.close()


def produce(work, root):
    timeline = narrate(work)
    with tempfile.TemporaryDirectory() as local:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-B", "run.py"],
            cwd=root,
            env=dict(os.environ, PORT=str(port), RIVE_HOME=local),
            stdout=subprocess.PIPE,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        try:
            assert server.stdout.readline().strip() == "Rive · " + url
            record(work, root, timeline, url)
        finally:
            server.terminate()
            server.wait()
    (work / "timeline.json").write_text(
        json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work", type=Path, help="Keep raw captures and narration here"
    )
    parser.add_argument(
        "--root", type=Path, default=ROOT, help="Record this installation"
    )
    parser.add_argument("--capture-only", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = (args.work or Path(tmp)).resolve()
        if args.capture_only and not args.work:
            parser.error("Use --work with --capture-only")
        work.mkdir(exist_ok=True, parents=True)
        produce(work, args.root.resolve())
        if not args.capture_only:
            encode(work, args.root.resolve() / "Rive-demo.mp4")


if __name__ == "__main__":
    main()
