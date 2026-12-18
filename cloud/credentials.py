"""Provision only the server-side OpenAI secret for the public demo."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

CLOUD = Path(__file__).resolve().parent
ROOT = CLOUD.parent
PRIVATE = ROOT / ".private"
sys.path.insert(0, str(ROOT))
from app import api_budget, openai_api


def provision():
    # Use Wrangler's secret bindings. Never pass a secret on the command line.
    if api_budget.limit() > api_budget.DOLLAR // 2:
        raise ValueError(
            "Check the local .env allowance before provisioning the cloud key."
        )
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", dir=PRIVATE) as f:
        json.dump({"OPENAI_API_KEY": openai_api.api_key()}, f)
        f.flush()
        cli = CLOUD / "node_modules/.bin/wrangler"
        subprocess.run([cli, "deploy", "--secrets-file", f.name], cwd=CLOUD, check=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["--provision"]:
        raise SystemExit("Usage: python3 credentials.py --provision")
    from build import build

    build()
    provision()
