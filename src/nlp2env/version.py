"""Three-fact version introspection for the nlp2env CLI entrypoints.

Implements PYTHON-DIST-002 (wellmanifest/python): every --version report states
three distinct, verifiable runtime facts:

1. source   - version declared by the source tree plus the git commit SHA,
2. installed - distribution version from environment metadata and whether the
   runtime is an editable install or a standard site-packages install,
3. built   - the newest artifact in dist/ with its modification time, size and
   whether the packaged code matches the source byte-for-byte.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tarfile
import zipfile
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

DISTRIBUTION = "nlp2env"
ARTIFACT_SUFFIXES = (".whl", ".tar.gz")


def _project_root() -> Path | None:
    """Nearest ancestor of this module carrying a VERSION or pyproject.toml marker."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "VERSION").is_file() or (parent / "pyproject.toml").is_file():
            return parent
    return None


def _source_root(root: Path | None = None) -> Path | None:
    """Source package root (src/) of the checkout, when running from source."""
    root = root or _project_root()
    if root is None:
        return None
    source = root / "src"
    return source if source.is_dir() else None


def _pyproject_version(pyproject: Path) -> str | None:
    """Read project.version from pyproject.toml without a hard TOML dependency."""
    if not pyproject.is_file():
        return None
    text = pyproject.read_text(encoding="utf-8")
    try:
        import tomllib
    except ModuleNotFoundError:
        tomllib = None  # type: ignore[assignment]
    if tomllib is not None:
        try:
            data = tomllib.loads(text)
        except Exception:
            data = {}
        declared = data.get("project", {}).get("version")
        if isinstance(declared, str) and declared:
            return declared
    match = re.search(r'^\s*version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else None


def source_version(root: Path | None = None) -> str:
    """Version declared by the source tree: VERSION file, else pyproject.toml."""
    root = root or _project_root()
    if root is not None:
        version_file = root / "VERSION"
        if version_file.is_file():
            text = version_file.read_text(encoding="utf-8").strip()
            if text:
                return text
        declared = _pyproject_version(root / "pyproject.toml")
        if declared:
            return declared
    from nlp2env import __version__

    return __version__


def git_head(root: Path | None = None) -> str | None:
    """Short commit SHA of the source checkout, or None outside a git working tree."""
    root = root or _project_root()
    if root is None:
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def installed_metadata() -> dict[str, str]:
    """Installed distribution version and install mode (editable or site-packages)."""
    try:
        dist = metadata.distribution(DISTRIBUTION)
    except metadata.PackageNotFoundError:
        return {"version": "not-installed", "mode": "not-installed"}

    mode = "site-packages"
    try:
        direct_url = dist.read_text("direct_url.json")
    except Exception:
        direct_url = None
    if direct_url:
        try:
            info = json.loads(direct_url)
        except ValueError:
            info = {}
        if (info.get("dir_info") or {}).get("editable"):
            mode = "editable"

    location = Path(str(dist.locate_file(""))).resolve()
    try:
        import nlp2env

        module_path = Path(nlp2env.__file__).resolve()
    except Exception:
        module_path = None
    if mode != "editable" and module_path is not None and location not in module_path.parents:
        mode = "source"
    return {"version": dist.version, "mode": mode}


def newest_artifact(root: Path | None = None) -> Path | None:
    """Newest built artifact in the source tree dist/ directory."""
    root = root or _project_root()
    if root is None:
        return None
    dist_dir = root / "dist"
    if not dist_dir.is_dir():
        return None
    artifacts = [p for p in dist_dir.iterdir() if p.is_file() and p.name.endswith(ARTIFACT_SUFFIXES)]
    if not artifacts:
        return None
    return max(artifacts, key=lambda p: (p.stat().st_mtime, p.suffix == ".whl", p.name))


def _normalize_member(name: str) -> str:
    """Strip the distribution prefix and optional src/ segment of an archive member."""
    parts = name.split("/")
    if parts and re.match(r"^[A-Za-z0-9_.-]+-\d", parts[0]):
        parts = parts[1:]
    if parts and parts[0] == "src":
        parts = parts[1:]
    return "/".join(parts)


def _packaged_entries(artifact: Path) -> dict[str, bytes]:
    """Packaged Python modules of a wheel or sdist, keyed by source-relative path."""
    entries: dict[str, bytes] = {}
    if artifact.suffix == ".whl":
        with zipfile.ZipFile(artifact) as archive:
            for name in archive.namelist():
                if name.endswith(".py"):
                    entries[_normalize_member(name)] = archive.read(name)
        return entries
    with tarfile.open(artifact, "r:gz") as archive:
        for member in archive.getmembers():
            if not member.isfile() or not member.name.endswith(".py"):
                continue
            handle = archive.extractfile(member)
            if handle is not None:
                entries[_normalize_member(member.name)] = handle.read()
    return entries


def artifact_parity(artifact: Path, source_root: Path | None = None) -> str:
    """Byte-for-byte parity of the packaged modules against the source tree.

    Returns "match", "differs" or "unknown" when parity cannot be established
    (unsupported artifact, no source tree, unreadable archive).
    """
    if artifact.suffix not in (".whl", ".gz"):
        return "unknown"
    source_root = source_root or _source_root()
    if source_root is None:
        return "unknown"
    packages = {p.name for p in source_root.iterdir() if p.is_dir() and (p / "__init__.py").is_file()}
    try:
        packaged = _packaged_entries(artifact)
    except (OSError, KeyError, tarfile.TarError, zipfile.BadZipFile):
        return "unknown"

    source_files = {
        str(path.relative_to(source_root)).replace(os.sep, "/")
        for package in packages
        for path in (source_root / package).rglob("*.py")
    }
    if not source_files:
        return "unknown"

    mismatched = []
    for name, data in packaged.items():
        if name.split("/")[0] not in packages:
            continue
        source = source_root / name
        if not source.is_file() or source.read_bytes() != data:
            mismatched.append(name)
    for name in sorted(source_files):
        if name not in packaged:
            mismatched.append(name)
    return "differs" if mismatched else "match"


def version_report(prog: str, root: Path | None = None) -> str:
    """Build the three-fact --version report (PYTHON-DIST-002)."""
    root = root or _project_root()
    version = source_version(root)
    head = git_head(root)
    source_line = f"source: {version} (commit {head or 'unknown'})"

    installed = installed_metadata()
    installed_line = f"installed: {installed['version']} ({installed['mode']})"

    artifact = newest_artifact(root)
    if artifact is None:
        built_line = "built: none"
    else:
        stat = artifact.stat()
        modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        built_line = (
            f"built: {artifact.name} ({modified}, {stat.st_size} bytes, "
            f"parity: {artifact_parity(artifact)})"
        )

    return "\n".join([f"{prog} {version}", source_line, installed_line, built_line])
