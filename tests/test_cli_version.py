"""Version CLI tests for uri2env and nlp2env-mcp."""

import subprocess
import sys
from pathlib import Path

import pytest

from nlp2env_mcp import server as mcp_server
from uri2env import cli as uri2env_cli


def _expected_version() -> str:
    return (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="utf-8").strip()


@pytest.mark.parametrize(
    ("entrypoint", "prog"),
    [
        (uri2env_cli, "uri2env"),
        (mcp_server, "nlp2env-mcp"),
    ],
)
@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_cli_version_flags(entrypoint, prog: str, flag: str, capsys) -> None:
    expected = f"{prog} {_expected_version()}\n"
    with pytest.raises(SystemExit) as exc:
        entrypoint.main([flag])
    assert exc.value.code == 0
    assert capsys.readouterr().out == expected


@pytest.mark.parametrize(
    ("module_name", "prog"),
    [
        ("uri2env.cli", "uri2env"),
        ("nlp2env_mcp.server", "nlp2env-mcp"),
    ],
)
def test_cli_version_subprocess(module_name: str, prog: str) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-B", "-m", module_name, "--version"],
        cwd=repo_root,
        env={"PATH": "", "PYTHONPATH": str(repo_root / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"{prog} {_expected_version()}"
