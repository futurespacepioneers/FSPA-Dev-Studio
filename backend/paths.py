"""Cross-platform path resolution, curriculum overlay, and version compatibility checks."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from packaging.version import InvalidVersion, Version

from .version import APP_VERSION


def get_app_root() -> Path:
    """Return the root directory containing bundled config, curriculum, and frontend assets."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def get_user_data_dir() -> Path:
    """Return the writable per-user data directory for sketches, CLI binaries, and progress."""
    override = os.environ.get("FSPA_DATA_DIR")
    base = Path(override).expanduser() if override else Path.home() / ".fspa-dev-studio"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_bin_dir() -> Path:
    path = get_user_data_dir() / "bin"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_arduino_data_dir() -> Path:
    path = get_user_data_dir() / "arduino"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_workspace_dir() -> Path:
    path = get_user_data_dir() / "workspace"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_curriculum_override_dir() -> Path:
    override = os.environ.get("FSPA_DATA_DIR")
    base = Path(override).expanduser() if override else Path.home() / ".fspa-dev-studio"
    return base / "curriculum_override"


def is_curriculum_compatible(manifest: dict[str, Any], app_version: str = APP_VERSION) -> tuple[bool, str | None]:
    """Check whether a curriculum manifest supports the running application version."""
    try:
        current = Version(app_version.lstrip("v"))
    except InvalidVersion:
        return True, None

    min_raw = manifest.get("minAppVersion")
    max_raw = manifest.get("maxAppVersion")

    if min_raw:
        try:
            min_ver = Version(str(min_raw).lstrip("v"))
            if current < min_ver:
                return (
                    False,
                    f"Requires FSPA Dev Studio v{min_ver} or newer (installed: v{current}). Please update the application first.",
                )
        except InvalidVersion:
            pass

    if max_raw:
        try:
            max_ver = Version(str(max_raw).lstrip("v"))
            if current > max_ver:
                return (
                    False,
                    f"Supports FSPA Dev Studio up to v{max_ver} (installed: v{current}).",
                )
        except InvalidVersion:
            pass

    return True, None


def get_curriculum_dir() -> Path:
    """Return updated curriculum override if present and compatible, else bundled curriculum."""
    override = get_curriculum_override_dir()
    try:
        manifest_file = override / "manifest.json"
        if manifest_file.is_file() and (override / "lessons.json").is_file():
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            ok, _ = is_curriculum_compatible(manifest, APP_VERSION)
            if ok:
                return override
    except Exception:
        pass
    return get_app_root() / "curriculum"
