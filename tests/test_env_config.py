"""Local configuration uses private temporary files only."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import api_budget, openai_api


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.env = root / ".env"
        for change in (
            patch.object(api_budget, "PRIVATE", root / ".private"),
            patch.dict(os.environ, {}, clear=True),
        ):
            change.start()
            self.addCleanup(change.stop)

    def test_local_and_environment_precedence(self):
        key = "sk-" + "x" * 48
        self.env.write_text(
            f"# personal settings\nOPENAI_API_KEY={key}\nRIVE_API_BUDGET_USD=0.50\n"
        )
        self.assertEqual(openai_api.api_key(), key)
        self.assertEqual(api_budget.limit(), api_budget.DOLLAR // 2)
        other = self.env.with_name("explicit.txt")
        other.write_text("sk-" + "a" * 42)
        os.environ["RIVE_OPENAI_KEY_FILE"] = str(other.resolve())
        self.assertEqual(openai_api.api_key(), other.read_text())
        os.environ["OPENAI_API_KEY"] = "sk-" + "b" * 42
        os.environ["RIVE_API_BUDGET_USD"] = "0"
        self.assertEqual(openai_api.api_key(), os.environ["OPENAI_API_KEY"])
        self.assertEqual(api_budget.limit(), 0)

    def test_invalid_or_ambiguous_file_fails_closed(self):
        self.env.write_text(
            "RIVE_API_BUDGET_USD=4\nRIVE_API_BUDGET_USD=0\nOPENAI_API_KEY=$KEY"
        )
        with self.assertRaisesRegex(api_budget.Failure, "^budget$"):
            api_budget.limit()
        with self.assertRaisesRegex(api_budget.Failure, "^api_key$"):
            openai_api.api_key()
