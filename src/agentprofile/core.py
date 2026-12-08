"""Core profile storage, switching, diffing, backups, and secret warnings."""

from __future__ import annotations

import datetime as dt
import difflib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_STORE_DIR = Path.home() / ".agentprofile"

_PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

_SECRET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("openai_or_anthropic_key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{12,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "generic_secret_assignment",
        re.compile(
            r"""(?i)(?:api[_-]?key|secret|token|password|bearer)\s*["']?\s*[:=]\s*["'](?!\$\{)([A-Za-z0-9._/+=-]{12,})["']"""
        ),
    ),
]

_PLACEHOLDER_HINTS = ("example", "placeholder", "changeme", "your_", "dummy", "xxxx", "redacted")


def validate_profile_name(name: str) -> str:
    """Validate that a profile name is safe for filesystem paths."""
    if not _PROFILE_NAME_RE.match(name):
        raise ValueError(
            f"Invalid profile name {name!r}: use 1-64 alphanumeric, dot, underscore, or hyphen characters."
        )
    return name


def default_targets(
    project_dir: Optional[Path] = None,
    home_dir: Optional[Path] = None,
    platform: Optional[str] = None,
) -> Dict[str, Path]:
    """Return the standard map of managed AI coding agent / MCP config files."""
    proj = Path(project_dir) if project_dir is not None else Path.cwd()
    home = Path(home_dir) if home_dir is not None else Path.home()
    plat = platform or sys.platform

    if plat == "darwin":
        claude_path = home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    else:
        claude_path = home / ".config" / "Claude" / "claude_desktop_config.json"

    return {
        "project_mcp": proj / ".mcp.json",
        "claude_desktop": claude_path,
        "cursor_mcp": home / ".cursor" / "mcp.json",
        "codex_config": home / ".codex" / "config.toml",
    }


def scan_plaintext_secrets(text: str, source_name: str = "") -> List[Dict[str, Any]]:
    """Detect likely plaintext secrets in config text without returning the secret value."""
    warnings: List[Dict[str, Any]] = []
    seen = set()
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("//"):
            continue
        for rule_name, pattern in _SECRET_PATTERNS:
            for match in pattern.finditer(line):
                candidate = match.group(1) if match.lastindex else match.group(0)
                low = candidate.lower()
                if any(hint in low for hint in _PLACEHOLDER_HINTS):
                    continue
                if candidate.startswith("${") or candidate.startswith("$"):
                    continue
                key = (source_name, lineno, rule_name)
                if key not in seen:
                    seen.add(key)
                    warnings.append(
                        {
                            "source": source_name,
                            "line": lineno,
                            "rule": rule_name,
                            "message": f"Possible plaintext secret ({rule_name}) in {source_name or 'config'} line {lineno}",
                        }
                    )
    return warnings


def _profiles_root(store_dir: Path) -> Path:
    return store_dir / "profiles"


def _state_path(store_dir: Path) -> Path:
    return store_dir / "state.json"


def _read_state(store_dir: Path) -> Dict[str, Any]:
    path = _state_path(store_dir)
    if not path.exists():
        return {"current": None}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_state(store_dir: Path, state: Dict[str, Any]) -> None:
    store_dir.mkdir(parents=True, exist_ok=True)
    _state_path(store_dir).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def save_profile(
    name: str,
    store_dir: Path = DEFAULT_STORE_DIR,
    targets: Optional[Dict[str, Path]] = None,
) -> Dict[str, Any]:
    """Snapshot all existing target config files into a named profile."""
    validate_profile_name(name)
    target_map = targets if targets is not None else default_targets()
    profile_dir = _profiles_root(store_dir) / name
    files_dir = profile_dir / "files"

    if profile_dir.exists():
        shutil.rmtree(profile_dir)
    files_dir.mkdir(parents=True, exist_ok=True)

    saved_files: Dict[str, str] = {}
    warnings: List[Dict[str, Any]] = []

    for key, src_path in target_map.items():
        if src_path.exists() and src_path.is_file():
            content = src_path.read_text(encoding="utf-8")
            dest_name = f"{key}{src_path.suffix or '.txt'}"
            (files_dir / dest_name).write_text(content, encoding="utf-8")
            saved_files[key] = dest_name
            warnings.extend(scan_plaintext_secrets(content, source_name=f"{key} ({src_path.name})"))

    metadata = {
        "name": name,
        "saved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "files": saved_files,
    }
    (profile_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    state = _read_state(store_dir)
    state["current"] = name
    state["updated_at"] = metadata["saved_at"]
    _write_state(store_dir, state)

    return {
        "name": name,
        "profile_dir": str(profile_dir),
        "saved_targets": sorted(saved_files.keys()),
        "warnings": warnings,
    }


def _backup_current_targets(
    store_dir: Path,
    target_map: Dict[str, Path],
    reason: str,
) -> Optional[Path]:
    existing = {k: p for k, p in target_map.items() if p.exists() and p.is_file()}
    if not existing:
        return None
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = store_dir / "backups" / f"{stamp}-{reason}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    manifest: Dict[str, str] = {}
    for key, src_path in existing.items():
        dest_name = f"{key}{src_path.suffix or '.txt'}"
        shutil.copy2(src_path, backup_dir / dest_name)
        manifest[key] = str(src_path)
    (backup_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return backup_dir


def use_profile(
    name: str,
    store_dir: Path = DEFAULT_STORE_DIR,
    targets: Optional[Dict[str, Path]] = None,
) -> Dict[str, Any]:
    """Backup current target configs and apply the named profile."""
    validate_profile_name(name)
    profile_dir = _profiles_root(store_dir) / name
    meta_path = profile_dir / "metadata.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"Profile {name!r} not found in {store_dir}")

    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    files_map: Dict[str, str] = metadata.get("files", {})
    target_map = targets if targets is not None else default_targets()

    backup_dir = _backup_current_targets(store_dir, target_map, reason=f"before-{name}")

    applied: List[str] = []
    warnings: List[Dict[str, Any]] = []

    for key, dest_path in target_map.items():
        stored_name = files_map.get(key)
        if not stored_name:
            continue
        src_file = profile_dir / "files" / stored_name
        if not src_file.exists():
            continue
        content = src_file.read_text(encoding="utf-8")
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_text(content, encoding="utf-8")
        applied.append(key)
        warnings.extend(scan_plaintext_secrets(content, source_name=f"{key} ({dest_path.name})"))

    state = _read_state(store_dir)
    state["current"] = name
    state["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    if backup_dir:
        state["last_backup"] = str(backup_dir)
    _write_state(store_dir, state)

    return {
        "name": name,
        "applied_targets": sorted(applied),
        "backup_dir": str(backup_dir) if backup_dir else None,
        "warnings": warnings,
    }


def list_profiles(store_dir: Path = DEFAULT_STORE_DIR) -> List[Dict[str, Any]]:
    """List all saved profiles and mark which one is active."""
    root = _profiles_root(store_dir)
    if not root.exists():
        return []
    active = _read_state(store_dir).get("current")
    result: List[Dict[str, Any]] = []
    for entry in sorted(root.iterdir()):
        meta_path = entry / "metadata.json"
        if not entry.is_dir() or not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        name = str(meta.get("name", entry.name))
        result.append(
            {
                "name": name,
                "active": name == active,
                "saved_at": meta.get("saved_at"),
                "targets": sorted((meta.get("files") or {}).keys()),
            }
        )
    return result


def current_profile(store_dir: Path = DEFAULT_STORE_DIR) -> Dict[str, Any]:
    """Return active profile state."""
    state = _read_state(store_dir)
    return {
        "current": state.get("current"),
        "updated_at": state.get("updated_at"),
        "last_backup": state.get("last_backup"),
        "store_dir": str(store_dir),
    }


def diff_profiles(
    p1: str,
    p2: str,
    store_dir: Path = DEFAULT_STORE_DIR,
) -> Dict[str, Any]:
    """Compute unified diffs across all config targets between two profiles."""
    validate_profile_name(p1)
    validate_profile_name(p2)

    dir1 = _profiles_root(store_dir) / p1
    dir2 = _profiles_root(store_dir) / p2
    if not (dir1 / "metadata.json").exists():
        raise FileNotFoundError(f"Profile {p1!r} not found")
    if not (dir2 / "metadata.json").exists():
        raise FileNotFoundError(f"Profile {p2!r} not found")

    meta1 = json.loads((dir1 / "metadata.json").read_text(encoding="utf-8"))
    meta2 = json.loads((dir2 / "metadata.json").read_text(encoding="utf-8"))
    files1: Dict[str, str] = meta1.get("files", {})
    files2: Dict[str, str] = meta2.get("files", {})

    all_keys = sorted(set(files1.keys()) | set(files2.keys()))
    diffs: Dict[str, str] = {}

    for key in all_keys:
        text1 = ""
        text2 = ""
        if key in files1 and (dir1 / "files" / files1[key]).exists():
            text1 = (dir1 / "files" / files1[key]).read_text(encoding="utf-8")
        if key in files2 and (dir2 / "files" / files2[key]).exists():
            text2 = (dir2 / "files" / files2[key]).read_text(encoding="utf-8")
        if text1 == text2:
            continue
        lines = list(
            difflib.unified_diff(
                text1.splitlines(keepends=True),
                text2.splitlines(keepends=True),
                fromfile=f"{p1}/{key}",
                tofile=f"{p2}/{key}",
            )
        )
        diffs[key] = "".join(lines)

    return {
        "from": p1,
        "to": p2,
        "changed_targets": sorted(diffs.keys()),
        "diffs": diffs,
    }
