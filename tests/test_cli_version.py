"""Three-fact version introspection tests (PYTHON-DIST-002).

Every --version report must state the source version and git head, the installed
distribution metadata and the newest dist/ artifact with its byte parity.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
import zipfile
from importlib import metadata
from pathlib import Path

import pytest

from nlp2env import version as version_module
from nlp2env_mcp import server as mcp_server
from uri2env import cli as uri2env_cli

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()

ENTRYPOINTS = [(uri2env_cli, "uri2env"), (mcp_server, "nlp2env-mcp")]
MODULES = [("uri2env.cli", "uri2env"), ("nlp2env_mcp.server", "nlp2env-mcp")]


def _installed_version() -> str:
    try:
        return metadata.version("nlp2env")
    except metadata.PackageNotFoundError:
        return "not-installed"


def _installed_mode() -> str:
    return version_module.installed_metadata()["mode"]


def _write_wheel(path: Path, entries: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)


def _write_sdist(path: Path, entries: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in entries.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


def _source_entries(source_root: Path) -> dict[str, bytes]:
    """Every packaged Python module of the source tree, keyed by archive name."""
    entries: dict[str, bytes] = {}
    for package in sorted(p for p in source_root.iterdir() if (p / "__init__.py").is_file()):
        for module in sorted(package.rglob("*.py")):
            name = str(module.relative_to(source_root)).replace(os.sep, "/")
            entries[name] = module.read_bytes()
    return entries


@pytest.mark.parametrize(("entrypoint", "prog"), ENTRYPOINTS)
@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_cli_version_reports_three_facts(entrypoint, prog: str, flag: str, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        entrypoint.main([flag])
    assert exc.value.code == 0

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 4
    assert lines[0] == f"{prog} {EXPECTED_VERSION}"
    assert lines[1].startswith(f"source: {EXPECTED_VERSION} (commit ")
    assert lines[2].startswith(f"installed: {_installed_version()} (")
    assert lines[3].startswith("built: ")


@pytest.mark.parametrize(("module_name", "prog"), MODULES)
@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_cli_version_subprocess(module_name: str, prog: str, flag: str) -> None:
    result = subprocess.run(
        [sys.executable, "-B", "-m", module_name, flag],
        cwd=REPO_ROOT,
        env={"PATH": "", "PYTHONPATH": str(REPO_ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    lines = result.stdout.splitlines()
    assert lines[0] == f"{prog} {EXPECTED_VERSION}"
    assert lines[1].startswith("source: ")
    assert lines[2].startswith("installed: ")
    assert lines[3].startswith("built: ")


def test_uri2env_version_skips_update_probe(monkeypatch) -> None:
    import uri2env.autoupdate as autoupdate

    calls: list[tuple] = []
    monkeypatch.setattr(autoupdate, "check_for_updates", lambda *args: calls.append(args))
    with pytest.raises(SystemExit) as exc:
        uri2env_cli.main(["--version"])
    assert exc.value.code == 0
    assert calls == []


def test_source_version_prefers_version_file(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n', encoding="utf-8")
    assert version_module.source_version(tmp_path) == "9.9.9"


def test_source_version_falls_back_to_pyproject(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n', encoding="utf-8")
    assert version_module.source_version(tmp_path) == "1.2.3"


def test_newest_artifact_selects_newest_by_mtime(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    old = dist / "nlp2env-0.0.1-py3-none-any.whl"
    new = dist / "nlp2env-0.0.2-py3-none-any.whl"
    old.write_bytes(b"old")
    new.write_bytes(b"new")
    os.utime(old, (1000, 1000))
    os.utime(new, (2000, 2000))
    assert version_module.newest_artifact(tmp_path) == new


def test_newest_artifact_absent_without_dist(tmp_path: Path) -> None:
    assert version_module.newest_artifact(tmp_path) is None


def test_artifact_parity_detects_match_and_drift(tmp_path: Path) -> None:
    source_root = tmp_path / "src"
    package = source_root / "nlp2env"
    package.mkdir(parents=True)
    (package / "__init__.py").write_bytes(b"")
    (package / "module.py").write_bytes(b"VALUE = 1\n")

    matching = tmp_path / "nlp2env-0.0.0-py3-none-any.whl"
    _write_wheel(
        matching,
        {"nlp2env/__init__.py": b"", "nlp2env/module.py": b"VALUE = 1\n"},
    )
    assert version_module.artifact_parity(matching, source_root) == "match"

    differing = tmp_path / "nlp2env-0.0.1-py3-none-any.whl"
    _write_wheel(
        differing,
        {"nlp2env/__init__.py": b"", "nlp2env/module.py": b"VALUE = 2\n"},
    )
    assert version_module.artifact_parity(differing, source_root) == "differs"

    stale = tmp_path / "nlp2env-0.0.2-py3-none-any.whl"
    _write_wheel(stale, {"nlp2env/__init__.py": b""})
    assert version_module.artifact_parity(stale, source_root) == "differs"


def test_artifact_parity_detects_match_and_drift_for_sdist(tmp_path: Path) -> None:
    source_root = tmp_path / "src"
    package = source_root / "nlp2env"
    package.mkdir(parents=True)
    (package / "__init__.py").write_bytes(b"")
    (package / "module.py").write_bytes(b"VALUE = 1\n")

    matching = tmp_path / "nlp2env-0.0.0.tar.gz"
    _write_sdist(
        matching,
        {
            "nlp2env-0.0.0/src/nlp2env/__init__.py": b"",
            "nlp2env-0.0.0/src/nlp2env/module.py": b"VALUE = 1\n",
        },
    )
    assert version_module.artifact_parity(matching, source_root) == "match"

    differing = tmp_path / "nlp2env-0.0.1.tar.gz"
    _write_sdist(
        differing,
        {
            "nlp2env-0.0.1/src/nlp2env/__init__.py": b"",
            "nlp2env-0.0.1/src/nlp2env/module.py": b"VALUE = 2\n",
        },
    )
    assert version_module.artifact_parity(differing, source_root) == "differs"


def test_artifact_parity_unknown_for_unsupported_artifact(tmp_path: Path) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_bytes(b"not-an-artifact")
    assert version_module.artifact_parity(notes) == "unknown"


def test_artifact_parity_unknown_for_unreadable_archive(tmp_path: Path) -> None:
    broken = tmp_path / "nlp2env-0.0.0.tar.gz"
    broken.write_bytes(b"not-an-archive")
    assert version_module.artifact_parity(broken) == "unknown"


def test_version_report_states_source_installed_and_built(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    dist = tmp_path / "dist"
    dist.mkdir()
    wheel = dist / "nlp2env-9.9.9-py3-none-any.whl"
    _write_wheel(wheel, _source_entries(REPO_ROOT / "src"))

    report = version_module.version_report("demo", tmp_path)
    lines = report.splitlines()
    assert lines[0] == "demo 9.9.9"
    assert lines[1] == "source: 9.9.9 (commit unknown)"
    assert lines[2] == f"installed: {_installed_version()} ({_installed_mode()})"
    assert lines[3].startswith("built: nlp2env-9.9.9-py3-none-any.whl (")
    assert f"{wheel.stat().st_size} bytes" in lines[3]
    assert "parity: match" in lines[3]


def test_version_report_without_artifact(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    report = version_module.version_report("demo", tmp_path)
    assert report.splitlines()[3] == "built: none"
