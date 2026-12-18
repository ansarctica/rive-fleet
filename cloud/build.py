"""Assemble two small allowlists. The server and public assets never share a root."""

import re
import shutil
from pathlib import Path

CLOUD = Path(__file__).resolve().parent
ROOT = CLOUD.parent
DIST = CLOUD / "dist"
SERVER = DIST / "server"
ASSETS = DIST / "assets"


def copy(src, dest):
    if src.is_symlink() or not src.is_file():
        raise ValueError(src.name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def build():
    if DIST.exists():
        shutil.rmtree(DIST)
    copy(ROOT / "run.py", SERVER / "run.py")
    for pattern in (
        "app/*.py",
        "app/*.json",
        "fleet_dataset/*.csv",
        "fleet_dataset/*.txt",
    ):
        for src in ROOT.glob(pattern):
            if src.name != "ledger_mcp.py":
                copy(src, SERVER / src.relative_to(ROOT))
    for name in ("worker.py", "storage.py", "transport.py"):
        copy(CLOUD / name, SERVER / name)
    for name in [
        "activity.js",
        "ai-links.js",
        "app.js",
        "assistant.js",
        "desk.css",
        "desk.js",
        "driver.css",
        "driver.html",
        "driver.js",
        "icons.js",
        "index.html",
        "inter.woff2",
        "manage.js",
        "mark.svg",
        "messages.js",
        "style.css",
        "Inter-LICENSE.txt",
        "Lucide-LICENSE.txt",
    ]:
        copy(ROOT / "app/static" / name, ASSETS / name)
    for name in ("system-en.pdf", "system-fr.pdf"):
        copy(ROOT / "docs/part-a" / name, ASSETS / name)
    for name in ("_redirects", "_headers", "hosted.js", "hosted.css"):
        copy(CLOUD / "public" / name, ASSETS / name)
    for name in ("demo.html", "demo.css", "demo.js"):
        copy(CLOUD / "public" / name, ASSETS / name)
    copy(ROOT / "docs/demo/poster.png", ASSETS / "poster.png")
    copy(ROOT / "Rive-demo.mp4", ASSETS / "Rive-demo.mp4")
    for lang in ("en", "fr"):
        for handout in ("quick", "sample"):
            name = f"{handout}-{lang}.pdf"
            copy(ROOT / "docs" / name, ASSETS / name)
        # WebVTT uses periods for fractional seconds. Preserve commas in speech.
        source = (ROOT / f"Rive-demo.{lang}.srt").read_text(encoding="utf-8-sig")
        vtt = re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", source)
        (ASSETS / f"demo.{lang}.vtt").write_text("WEBVTT\n\n" + vtt, encoding="utf-8")
    for name in ("index.html", "driver.html"):
        html = ASSETS / name
        html.write_text(
            html.read_text().replace(
                "</head>",
                '<link rel="stylesheet" href="/hosted.css" />\n    <script src="/hosted.js"></script>\n  </head>',
            )
        )


if __name__ == "__main__":
    build()
