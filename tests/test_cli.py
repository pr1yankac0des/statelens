"""Tests for statelens.cli — CLI commands via Click's test runner."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from statelens.cli.main import cli


def test_cli_help() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "StateLens" in result.output


def test_cli_version() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert "statelens" in result.output.lower()


def test_cli_run_records_session(sample_script: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    output = tmp_path / "session.json"
    result = runner.invoke(cli, ["run", str(sample_script), "-o", str(output)])
    assert result.exit_code == 0, result.output
    assert output.exists()
    assert "Session saved to" in result.output


def test_cli_run_missing_script_fails() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["run", "/nonexistent/script.py"])
    assert result.exit_code != 0


def test_cli_run_reports_exception_exit_code(crashing_script: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    output = tmp_path / "session.json"
    result = runner.invoke(cli, ["run", str(crashing_script), "-o", str(output)])
    assert result.exit_code == 1
    assert output.exists()  # session should still be saved even on failure
    assert "Uncaught exception" in result.output


def test_cli_run_with_sqlite_output(sample_script: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    output = tmp_path / "session.db"
    result = runner.invoke(cli, ["run", str(sample_script), "-o", str(output)])
    assert result.exit_code == 0
    assert output.exists()


def test_cli_run_disables_tracing_options(sample_script: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    output = tmp_path / "session.json"
    result = runner.invoke(
        cli,
        [
            "run",
            str(sample_script),
            "-o",
            str(output),
            "--no-lines",
            "--no-variables",
            "--no-memory",
        ],
    )
    assert result.exit_code == 0
    assert output.exists()


def test_cli_report_generates_html(sample_script: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    session_path = tmp_path / "session.json"
    html_path = tmp_path / "report.html"
    run_result = runner.invoke(cli, ["run", str(sample_script), "-o", str(session_path)])
    assert run_result.exit_code == 0

    report_result = runner.invoke(
        cli, ["report", str(session_path), "-o", str(html_path), "--no-plugins"]
    )
    assert report_result.exit_code == 0, report_result.output
    assert html_path.exists()
    content = html_path.read_text()
    assert "<html" in content
    assert "sl-session-data" in content


def test_cli_report_missing_session_fails(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["report", str(tmp_path / "missing.json")])
    assert result.exit_code != 0


def test_cli_replay_quits_immediately(sample_script: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    session_path = tmp_path / "session.json"
    run_result = runner.invoke(cli, ["run", str(sample_script), "-o", str(session_path)])
    assert run_result.exit_code == 0

    replay_result = runner.invoke(cli, ["replay", str(session_path)], input="q\n")
    assert replay_result.exit_code == 0
    assert "StateLens Replay" in replay_result.output


def test_cli_replay_next_and_state(sample_script: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    session_path = tmp_path / "session.json"
    runner.invoke(cli, ["run", str(sample_script), "-o", str(session_path)])

    replay_result = runner.invoke(cli, ["replay", str(session_path)], input="n\nn\ns\nq\n")
    assert replay_result.exit_code == 0


def test_cli_doctor_runs_successfully() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["doctor"])
    assert result.exit_code == 0
    assert "StateLens Doctor" in result.output
