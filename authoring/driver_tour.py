"""Render the silent French driver tour. Needs Playwright, Chrome and imageio-ffmpeg."""

import base64
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from urllib.request import ProxyHandler, Request, build_opener

from imageio_ffmpeg import get_ffmpeg_exe
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "app/static"
TOTAL = 11
SECONDS = 6


def b64(data):
    return base64.b64encode(data).decode("ascii")


def capture(browser, base, work):
    client = build_opener(ProxyHandler({}))
    headers = {"Origin": base, "Content-Type": "application/json", "X-Rive-Desk": "1"}

    def api(path, **data):
        body = json.dumps(data).encode() if data else None
        with client.open(Request(base + path, body, headers), timeout=5) as response:
            return json.load(response)

    def save(op, **fields):
        api("/api?demo", rev=api("/rev?demo"), op=op, **fields)

    code = "LBP-11"
    save(
        "ownership",
        driver=code,
        date="2027-02-01",
        status="active",
        target=1000000,
        share=25,
    )
    phone = browser.new_page(
        viewport={"width": 390, "height": 850},
        device_scale_factor=2,
        locale="fr-FR",
        has_touch=True,
        is_mobile=True,
    )
    phone.set_default_timeout(8000)
    frame = browser.new_page(
        viewport={"width": 1600, "height": 900}, device_scale_factor=1.2
    )
    font = b64((ASSETS / "inter.woff2").read_bytes())
    logo = b64((ASSETS / "mark.svg").read_bytes())
    waves = "".join(
        f'<path d="M870 {460+i*8} C 1240 {940-i*6} 1320 {72+i*8} 1710 {280+i*9}"/>'
        for i in range(32)
    )
    frame.set_content(
        """<!doctype html><html lang="fr"><style>
      @font-face{font-family:Inter;src:url(data:font/woff2;base64,FONT);font-weight:100 900}
      body{margin:0;background:#f4f8f4;color:#113630;font:500 24px Inter}
      aside{position:absolute;inset:0 0 0 955px;background:linear-gradient(154deg,#0c6756,#0a382e)}
      svg{position:absolute;inset:0;stroke:#80e5ba;stroke-width:1.1;fill:none;opacity:.21}
      header,footer,section{position:absolute;left:109px}
      header{top:76px;display:flex;align-items:center;font-weight:760;font-size:46px;letter-spacing:-2.4px}
      header img{width:58px;margin-right:10px}
      header span{font-size:22px;font-weight:540;letter-spacing:-.6px;color:#46675d;margin-left:24px;border-left:1px solid #bbd1c9;padding:5px 24px}
      section{top:448px;transform:translateY(-50%);width:775px}
      b{color:#05765d;font-size:21px;letter-spacing:2.5px;text-transform:uppercase}
      h1{font-weight:665;font-size:73px;line-height:1.06;letter-spacing:-3.6px;margin:23px 0 25px}
      p{font-size:32px;font-weight:460;letter-spacing:-.7px;line-height:1.42;color:#365951;margin:0;width:734px;text-wrap:pretty}
      footer{bottom:78px;color:#476961;font-size:20px;display:flex;gap:17px;align-items:center}
      #steps{display:flex;gap:6px;margin-right:16px}
      i{display:block;width:25px;height:5px;background:#cfdfd8;border-radius:3px}
      #screen{position:absolute;top:37px;left:1100px;height:810px;border-radius:39px;border:8px solid #092620;box-shadow:0 21px 42px #001f1d55,0 0 0 2px #648b82}
      </style><aside></aside><svg viewBox="0 0 1600 900">WAVES</svg>
      <header><img src="data:image/svg+xml;base64,LOGO">Rive<span>Espace chauffeur</span></header>
      <section><b></b><h1></h1><p></p></section><footer><div id="steps"></div>Abidjan · Données fictives</footer>
      <img id="screen"></html>""".replace("FONT", font)
        .replace("LOGO", logo)
        .replace("WAVES", waves)
    )
    scenes = []

    def shot(label, heading, sentence):
        phone.evaluate("document.fonts.ready")
        phone.wait_for_selector("#toast:empty", state="attached")
        image = b64(phone.screenshot(animations="disabled"))
        number = len(scenes) + 1
        frame.evaluate(
            """async ([number,label,title,body,png]) => {
            const el = s=>document.querySelector(s);
            el('b').textContent=String(number).padStart(2,'0')+"   /   "+label;
            el('h1').innerHTML=title;
            el('p').textContent=body;
            el('#steps').innerHTML='<i style="background:#078467"></i>'.repeat(number)
                +'<i></i>'.repeat(11-number);
            el('#screen').src='data:image/png;base64,'+png;
            await el('#screen').decode();await document.fonts.ready;
            if(el('section').getBoundingClientRect().bottom>755)throw Error('Caption overflow');
        }""",
            [number, label, heading, sentence, image],
        )
        name = f"scene-{number:02}.png"
        frame.screenshot(path=work / name)
        scenes.append(name)

    def tap(key):
        phone.locator(f'[data-action="{key}"]').first.tap()

    def reload():
        phone.reload()
        phone.wait_for_selector("nav")

    phone.goto(base + "/driver?demo")
    choice = phone.locator(f'[data-driver="{code}"]')
    choice.wait_for()
    assert phone.inner_text("main h1") == "Choisir un chauffeur"
    search = phone.locator("#findDriver")
    search.fill("Kon")
    search.blur()
    assert phone.locator("[data-driver]").count() >= 2
    shot(
        "Démonstration",
        "Le compte<br>de Koné Adama",
        "Dans cette démonstration locale, les premières lettres du nom suffisent pour retrouver Adama parmi les chauffeurs fictifs.",
    )
    choice.tap()
    phone.wait_for_selector("nav")
    assert phone.evaluate("account.demo && account.code === 'LBP-11'")
    shot(
        "Accueil",
        "66 000 FCFA<br>à régler",
        "Ce lundi 22 février, Adama retrouve son solde, son dernier paiement et le tarif de sa voiture.",
    )
    tap("balance")
    shot(
        "Calcul",
        "D’où vient<br>ce montant ?",
        "Sur les 198 000 FCFA facturés en février, Adama a déjà versé 132 000 FCFA. Il reste six journées à régler.",
    )
    tap("unpaid")
    shot(
        "Journées",
        "Du 15 au 20 février",
        "Chaque journée coûte 11 000 FCFA. Le prochain versement couvrira d’abord le lundi 15, la plus ancienne journée impayée.",
    )
    tap("home")
    tap("simulate")
    shot(
        "Essai Wave",
        "Un versement<br>de 11 000 FCFA",
        "Adama essaie le paiement Wave dans le registre de test. Aucun argent réel ne circule.",
    )
    phone.tap("#simulate button")
    phone.wait_for_function("() => account.balance === 55000")
    tap("receipt:" + phone.evaluate("account.payments[0].id"))
    shot(
        "Reçu",
        "Le 15 février<br>est réglé",
        "Le reçu indique la référence et la journée couverte. Le solde passe de 66 000 à 55 000 FCFA.",
    )
    tap("close")
    save(
        "whatsapp",
        driver=code,
        channel="direct",
        kind="reminder",
        text="Bonjour Adama, il reste 55 000 FCFA à régler. Si vous avez déjà payé, merci de nous communiquer la référence de votre reçu.",
    )
    reload()
    tap("messages")
    shot(
        "Messages",
        "Le bureau écrit<br>à Adama",
        "Cette relance simulée apparaît dans sa conversation privée. Adama se souvient d’un autre versement, en espèces.",
    )
    tap("claim")
    phone.select_option("#compose select", "cashCheck")
    phone.fill("#compose [name=amount]", "11000")
    phone.fill("#compose [name=date]", "2027-02-22")
    phone.fill("#compose [name=text]", "Reçu de caisse A04")
    phone.locator("#compose [name=text]").blur()
    shot(
        "Déclaration",
        "Un reçu manque<br>à l’appel",
        "Adama indique la date, le montant et le numéro du reçu de caisse. Le bureau doit encore vérifier ce paiement.",
    )
    phone.tap("#compose button")
    phone.wait_for_function("() => account.hold && account.balance === 55000")
    tap("home")
    shot(
        "Vérification",
        "Les relances<br>s’arrêtent",
        "Le solde reste à 55 000 FCFA. Adama attend la réponse du bureau avant de payer à nouveau.",
    )
    key = api("/api?demo")["messages"][-1]["case"]
    save("cash", ref="A04", driver=code, at="2027-02-22T08:00", amount=11000)
    save(
        "review",
        key=key,
        claim="CASH-A04",
        note="Reçu de caisse A04 vérifié dans le registre de test.",
    )
    reload()
    tap("messages")
    assert phone.evaluate(
        "!account.hold && account.balance===44000 && account.ownership.accumulated===38500"
    )
    shot(
        "Confirmation",
        "44 000 FCFA<br>restent à régler",
        "Le bureau a vérifié puis enregistré le reçu A04. Le lien dans la conversation permet à Adama de le consulter.",
    )
    tap("vehicle")
    shot(
        "Rachat du véhicule",
        "38 500 FCFA<br>de contributions",
        "Dans cet exemple fictif, 25 % des sommes versées pour les journées réglées vont au rachat. Ce suivi ne change pas le solde à payer.",
    )
    assert len(scenes) == TOTAL and api("/rev") == 0
    return scenes


def render(work, scenes):
    playlist = "".join(f"file '{s}'\nduration {SECONDS}\n" for s in scenes)
    (work / "shots.txt").write_text(playlist + f"file '{scenes[-1]}'\n")
    output = ROOT / "Rive-driver.mp4"
    subprocess.run(
        [
            get_ffmpeg_exe(),
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-i",
            "shots.txt",
            "-vf",
            "fps=25,format=yuv420p",
            "-c:v",
            "libx264",
            "-frames:v",
            str(TOTAL * SECONDS * 25),
            "-preset",
            "veryfast",
            "-crf",
            "15",
            "-an",
            "-movflags",
            "+faststart",
            str(output),
        ],
        cwd=work,
        check=True,
    )
    print(output.name, len(scenes) * SECONDS, "seconds", output.stat().st_size, "bytes")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        base = "http://127.0.0.1:" + port
        server = subprocess.Popen(
            [sys.executable, "run.py"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=dict(os.environ, PORT=port, RIVE_HOME=tmp),
        )
        try:
            assert server.stdout.readline().strip() == "Rive · " + base
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome")
                scenes = capture(browser, base, work)
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=5)
        render(work, scenes)
