"""Integration tests for the CLI dispatch framework (real executions)."""

from __future__ import annotations

import json

import pytest

from omega import PHASE, VERSION
from omega.cli import main


@pytest.fixture(autouse=True)
def _isolated_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


class TestImplementedCommands:
    def test_version_reports_real_constants(self, capsys) -> None:
        assert main(["version"]) == 0
        out = capsys.readouterr().out
        assert f"omega {VERSION} (phase {PHASE})" in out
        assert "python 3." in out

    def test_selfcheck_passes_and_reports_checks(self, capsys) -> None:
        assert main(["selfcheck"]) == 0
        out = capsys.readouterr().out
        for name in ("version", "diagnostics", "collector", "config", "properties"):
            assert name in out
        assert "[ok]" in out and "FAIL" not in out

    def test_selfcheck_json_is_parseable(self, capsys) -> None:
        assert main(["selfcheck", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["status"] == "ok" and len(payload["results"]) == 5
        assert all(entry["status"] == "ok" for entry in payload["results"])

    def test_config_prints_effective_configuration(self, capsys) -> None:
        assert main(["config"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["log_level"] == "info"
        assert payload["scheduler_policy"] == "round_robin"

    def test_config_respects_environment(self, capsys, monkeypatch) -> None:
        monkeypatch.setenv("OMEGA_VM_STACK_LIMIT", "321")
        assert main(["config"]) == 0
        assert json.loads(capsys.readouterr().out)["vm_stack_limit"] == 321

    def test_log_level_flag_configures_logging(self, capsys, monkeypatch) -> None:
        monkeypatch.setenv("OMEGA_LOG_LEVEL", "error")
        import logging

        assert main(["--log-level", "debug", "version"]) == 0
        assert logging.getLogger("omega").level == logging.DEBUG

    def test_missing_config_file_fails_cleanly(self, capsys) -> None:
        code = main(["--config", "does-not-exist.json", "version"])
        captured = capsys.readouterr()
        assert code == 1
        assert "does-not-exist.json" in captured.err


class TestPlannedCommands:
    @pytest.mark.parametrize(
        "argv",
        [
            ["compile", "example.om"],
            ["run", "example.om"],
            ["analyse", "example.py"],
            ["database", "shell"],
            ["vm", "status"],
            ["os", "simulate"],
            ["cluster", "start"],
            ["optimise", "example.om"],
            ["verify", "example.om"],
            ["benchmark"],
        ],
    )
    def test_planned_commands_exit_three_with_honest_message(
        self, argv: list[str], capsys
    ) -> None:
        assert main(argv) == 3
        err = capsys.readouterr().err
        assert "not implemented yet" in err and "docs/LEDGER.md" in err


class TestArgumentErrors:
    def test_no_command_prints_usage_and_returns_two(self, capsys) -> None:
        assert main([]) == 2
        assert "usage" in capsys.readouterr().err.lower()
