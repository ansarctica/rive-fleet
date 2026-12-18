"""Build a clean submission without the local review, installed packages or workspace state."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[1]
items = [
    "00-Start.html",
    "README.md",
    "REFERENCE.md",
    ".env.example",
    ".gitignore",
    "cloud",
    "Rive.html",
    "Rive-demo.mp4",
    "Rive-driver.mp4",
    "Rive-demo.en.srt",
    "Rive-demo.fr.srt",
    "Start Rive.command",
    "Start Rive.bat",
    "run.py",
    "results.py",
    "app",
    "fleet_dataset",
    "docs",
    "authoring",
    "portable",
    "tests",
    "tools",
    "examples",
    "results",
]
forbidden = {
    ".ruff_cache",
    "node_modules",
    ".dev.vars",
    ".wrangler",
    "dist",
    ".cache",
    ".git",
    "__pycache__",
    ".local",
    ".ds_store",
    "narration.srt",
    ".private",
    "key.rtf",
    "key-path",
    ".env",
    "usage.sqlite3",
}
assert "OPENAI_API_KEY=" in (root / ".env.example").read_text().splitlines()
dest = root / "Rive-Submission.zip"
with ZipFile(dest, "w", ZIP_DEFLATED, compresslevel=7) as archive:
    for item in items:
        path = root / item
        assert path.exists(), item
        for f in sorted(path.rglob("*")) if path.is_dir() else [path]:
            if (
                not f.is_file()
                or f.is_symlink()
                or forbidden.intersection(
                    part.lower() for part in f.relative_to(root).parts
                )
                or (f != root / ".env.example" and f.name.lower().startswith(".env."))
                or f.name.lower().startswith(
                    (".dev.vars", ".wrangler", "usage.sqlite3-")
                )
                or f.suffix.lower()
                in {
                    ".pyc",
                    ".pem",
                    ".key",
                    ".sqlite",
                    ".sqlite3",
                    ".rtf",
                    ".log",
                    ".zip",
                }
            ):
                continue
            archive.write(f, "Rive/" + f.relative_to(root).as_posix())
with ZipFile(dest) as archive:
    assert archive.testzip() is None
    print(len(archive.infolist()), "files in", dest.name, dest.stat().st_size, "bytes")
