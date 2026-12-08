"""Unit tests for agentprofile."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from agentprofile.cli import main
from agentprofile.core import (
    current_profile,
    default_targets,
    diff_profiles,
    list_profiles,
    save_profile,
    scan_plaintext_secrets,
    use_profile,
)


class AgentProfileTests(unittest.TestCase):
    def _setup_env(self, tmp: str):
        root = Path(tmp)
        store_dir = root / "store"
        project_dir = root / "project"
        home_dir = root / "home"
        project_dir.mkdir(parents=True)
        home_dir.mkdir(parents=True)
        targets = default_targets(project_dir=project_dir, home_dir=home_dir)
        return store_dir, project_dir, home_dir, targets

    def test_save_switch_and_automatic_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_dir, _, _, targets = self._setup_env(tmp)
            targets["project_mcp"].write_text('{"mcpServers": {"fs": {}}}\n', encoding="utf-8")
            targets["codex_config"].parent.mkdir(parents=True, exist_ok=True)
            targets["codex_config"].write_text('model = "o3"\n', encoding="utf-8")

            res1 = save_profile("work", store_dir=store_dir, targets=targets)
            self.assertEqual(res1["saved_targets"], ["codex_config", "project_mcp"])

            targets["project_mcp"].write_text('{"mcpServers": {}}\n', encoding="utf-8")
            save_profile("minimal", store_dir=store_dir, targets=targets)

            # Mutate live config before switching back to work
            targets["project_mcp"].write_text('{"mcpServers": {"temp": {}}}\n', encoding="utf-8")
            sw = use_profile("work", store_dir=store_dir, targets=targets)
            self.assertEqual(sw["name"], "work")
            self.assertIsNotNone(sw["backup_dir"])
            backup_file = Path(sw["backup_dir"]) / "project_mcp.json"
            self.assertTrue(backup_file.exists())
            self.assertIn("temp", backup_file.read_text(encoding="utf-8"))
            self.assertIn("fs", targets["project_mcp"].read_text(encoding="utf-8"))
            self.assertEqual(current_profile(store_dir=store_dir)["current"], "work")

    def test_list_and_diff_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_dir, _, _, targets = self._setup_env(tmp)
            targets["project_mcp"].write_text('{"mcpServers": {"a": 1}}\n', encoding="utf-8")
            save_profile("alpha", store_dir=store_dir, targets=targets)

            targets["project_mcp"].write_text('{"mcpServers": {"b": 2}}\n', encoding="utf-8")
            save_profile("beta", store_dir=store_dir, targets=targets)

            profiles = list_profiles(store_dir=store_dir)
            self.assertEqual([p["name"] for p in profiles], ["alpha", "beta"])
            self.assertTrue(profiles[1]["active"])

            diff = diff_profiles("alpha", "beta", store_dir=store_dir)
            self.assertEqual(diff["changed_targets"], ["project_mcp"])
            self.assertIn('-"mcpServers"' if False else '-{"mcpServers": {"a": 1}}', diff["diffs"]["project_mcp"])
            self.assertIn('+{"mcpServers": {"b": 2}}', diff["diffs"]["project_mcp"])

    def test_plaintext_secret_warning_without_leaking_value(self) -> None:
        sample = '{"env": {"OPENAI_API_KEY": "sk-proj-1234567890abcdef1234567890"}}\n'
        warnings = scan_plaintext_secrets(sample, source_name="project_mcp")
        self.assertGreaterEqual(len(warnings), 1)
        for w in warnings:
            self.assertNotIn("sk-proj-1234567890", w["message"])

        safe_sample = '{"env": {"OPENAI_API_KEY": "${OPENAI_API_KEY}"}}\n'
        self.assertEqual(scan_plaintext_secrets(safe_sample, source_name="project_mcp"), [])

    def test_cli_save_list_current_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_dir, project_dir, home_dir, targets = self._setup_env(tmp)
            targets["cursor_mcp"].parent.mkdir(parents=True, exist_ok=True)
            targets["cursor_mcp"].write_text('{"mcpServers": {"git": {}}}\n', encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(
                    [
                        "--store-dir",
                        str(store_dir),
                        "--project-dir",
                        str(project_dir),
                        "--home-dir",
                        str(home_dir),
                        "--json",
                        "save",
                        "dev",
                    ]
                )
            self.assertEqual(rc, 0)
            saved = json.loads(buf.getvalue())
            self.assertEqual(saved["name"], "dev")
            self.assertIn("cursor_mcp", saved["saved_targets"])

            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = main(["--store-dir", str(store_dir), "--json", "current"])
            self.assertEqual(rc2, 0)
            self.assertEqual(json.loads(buf2.getvalue())["current"], "dev")

    def test_missing_profile_raises_clean_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_dir = Path(tmp) / "store"
            with self.assertRaises(FileNotFoundError):
                use_profile("nonexistent", store_dir=store_dir)


if __name__ == "__main__":
    unittest.main()
