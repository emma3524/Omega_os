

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
        for name in (
            "version",
            "diagnostics",
            "collector",
            "config",
            "properties",
            "frontend",
        ):
            assert name in out
        assert "[ok]" in out and "FAIL" not in out

    def test_selfcheck_json_is_parseable(self, capsys) -> None:
        assert main(["selfcheck", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["status"] == "ok" and len(payload["results"]) == 6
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


class TestCompileCommand:
    def _write(self, tmp_path, name: str, source: str):
        path = tmp_path / name
        path.write_text(source, encoding="utf-8")
        return path

    def test_valid_source_reports_front_end_summary(self, tmp_path, capsys) -> None:
        path = self._write(
            tmp_path,
            "good.om",
            "func add(a: int, b: int) -> int {\n"
            "    return a + b;\n"
            "}\n"
            "func main() {\n"
            "    let t = add(2, 3);\n"
            "}\n",
        )
        assert main(["compile", str(path)]) == 0
        captured = capsys.readouterr()
        assert "front end ok" in captured.out
        assert "2 function(s)" in captured.out

    def test_semantic_errors_render_diagnostics_and_exit_one(
        self, tmp_path, capsys
    ) -> None:
        path = self._write(
            tmp_path,
            "bad.om",
            "func main() {\n"
            "    let x = 1;\n"
            "    x = 2;\n"
            "}\n",
        )
        assert main(["compile", str(path)]) == 1
        captured = capsys.readouterr()
        assert "OME3003" in captured.err and "cannot assign" in captured.err
        assert "bad.om:3:5" in captured.err

    def test_syntax_error_exits_one_with_code(self, tmp_path, capsys) -> None:
        path = self._write(tmp_path, "syn.om", "func main() { let = ; }")
        assert main(["compile", str(path)]) == 1
        assert "OME2101" in capsys.readouterr().err

    def test_missing_source_argument_returns_two(self, capsys) -> None:
        assert main(["compile"]) == 2
        assert "requires a source file" in capsys.readouterr().err

    def test_missing_file_fails_cleanly(self, capsys) -> None:
        assert main(["compile", "no-such-file.om"]) == 1
        assert "no-such-file.om" in capsys.readouterr().err

    def test_warning_only_source_succeeds_and_warns_on_stderr(
        self, tmp_path, capsys
    ) -> None:
        path = self._write(
            tmp_path, "warn.om", "func main() { let unused = 1; }\n"
        )
        assert main(["compile", str(path)]) == 0
        captured = capsys.readouterr()
        assert "OME3013" in captured.err and "front end ok" in captured.out


class TestArgumentErrors:
    def test_no_command_prints_usage_and_returns_two(self, capsys) -> None:
        assert main([]) == 2
        assert "usage" in capsys.readouterr().err.lower()
