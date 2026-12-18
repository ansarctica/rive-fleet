"""Build a self-contained HTML file with the same Python engine and UI."""

import base64, gzip, io, json, sys, zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
static = root / "app/static"
here = root / "portable"
runtime = Path(sys.argv[1]) if len(sys.argv) > 1 else here / "node_modules/pyodide"
assert json.loads((runtime / "package.json").read_text())["version"] == "0.27.7"


def b64(data):
    return base64.b64encode(data).decode("ascii")


def script(code):
    return "<script>" + code.replace("</script", "<\\/script") + "\n</script>"


def archive():
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for pattern in [
            "run.py",
            "app/*.py",
            "app/*.json",
            "fleet_dataset/*.csv",
            "fleet_dataset/*.txt",
        ]:
            for p in sorted(root.glob(pattern)):
                z.write(p, p.relative_to(root).as_posix())
    return bundle.getvalue()


files = [
    "pyodide.js",
    "pyodide.asm.js",
    "python_stdlib.zip",
    "pyodide.asm.wasm",
    "pyodide-lock.json",
]
assets = {
    f: b64(gzip.compress((runtime / f).read_bytes(), compresslevel=5, mtime=0))
    for f in files
}
assets["project"] = b64(archive())
mark = "data:image/svg+xml;base64," + b64((static / "mark.svg").read_bytes())
font = "data:font/woff2;base64," + b64((static / "inter.woff2").read_bytes())
css = "\n".join((static / f).read_text() for f in ("style.css", "desk.css")).replace(
    "url(inter.woff2)", "url(" + font + ")"
)
html = (static / "index.html").read_text().split("    <link")[0]
html += '<link rel="icon" href="' + mark + '"><style>' + css + "</style></head>\n"
html += (static / "index.html").read_text().split("</head>")[1].split("</body>")[0]
html = html.replace(
    '<div id="root"></div>',
    '<div id="root"><div class="boot"><img width="42" src="'
    + mark
    + '"><h1>Rive</h1><p>Ouverture du registre local · Loading offline workspace…</p><progress></progress></div></div>',
)
worker = (
    (here / "worker.js")
    .read_text()
    .replace("/*PYTHON*/", json.dumps((here / "bridge.py").read_text()))
)
docs = {
    lang: b64((root / "docs" / "part-a" / ("system-" + lang + ".pdf")).read_bytes())
    for lang in ("fr", "en")
}
html += script("const systemMaps=" + json.dumps(docs))
html += script(
    "const workerSource="
    + json.dumps(worker)
    + ";\nconst bundle="
    + json.dumps(assets)
    + ";"
)
html += script((here / "client.js").read_text())
for name in ["icons.js", "desk.js", "activity.js", "ai-links.js", "assistant.js", "messages.js", "app.js"]:
    html += script((static / name).read_text().replace("/mark.svg", mark))
(root / "Rive.html").write_text(html + "</body></html>", encoding="utf-8")
print((root / "Rive.html").stat().st_size, "bytes")
