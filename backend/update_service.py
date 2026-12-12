"""Decoupled application and lesson-plan update service with version compatibility checks."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import httpx
from packaging.version import InvalidVersion, Version

from .paths import (
    get_app_root,
    get_curriculum_dir,
    get_curriculum_override_dir,
    get_user_data_dir,
    is_curriculum_compatible,
)
from .version import APP_VERSION


def _is_newer(remote_ver: str, local_ver: str) -> bool:
    try:
        return Version(remote_ver.lstrip("v")) > Version(local_ver.lstrip("v"))
    except InvalidVersion:
        return remote_ver.strip() != local_ver.strip()


class UpdateService:
    """Checks GitHub for independent application releases and compatible lesson-plan updates."""

    def __init__(self, config_path: Path | None = None, user_config_path: Path | None = None) -> None:
        self.bundled_config_path = config_path or (get_app_root() / "config" / "updates.json")
        self.user_config_path = user_config_path or (get_user_data_dir() / "updates_config.json")

    def get_config(self) -> dict[str, Any]:
        cfg = {
            "appRepo": "YOUR_GITHUB_USERNAME/fspa-dev-studio",
            "lessonsRepo": "YOUR_GITHUB_USERNAME/fspa-dev-studio",
            "lessonsBranch": "main",
            "lessonsSubpath": "curriculum",
            "autoCheckOnStartup": True,
        }
        if self.bundled_config_path.exists():
            try:
                cfg.update(json.loads(self.bundled_config_path.read_text(encoding="utf-8")))
            except Exception:
                pass
        if self.user_config_path.exists():
            try:
                cfg.update(json.loads(self.user_config_path.read_text(encoding="utf-8")))
            except Exception:
                pass
        return cfg

    def save_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        cfg = self.get_config()
        for key in ("appRepo", "lessonsRepo", "lessonsBranch", "lessonsSubpath", "autoCheckOnStartup"):
            if key in updates and updates[key] is not None:
                cfg[key] = updates[key].strip() if isinstance(updates[key], str) else updates[key]
        self.user_config_path.parent.mkdir(parents=True, exist_ok=True)
        self.user_config_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        return cfg

    def get_local_manifest(self) -> dict[str, Any]:
        cur_dir = get_curriculum_dir()
        manifest_path = cur_dir / "manifest.json"
        if manifest_path.is_file():
            try:
                return json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "curriculumVersion": "1.0.0",
            "minAppVersion": APP_VERSION,
            "maxAppVersion": None,
            "changelog": "",
            "files": [],
        }

    def get_status(self) -> dict[str, Any]:
        cur_dir = get_curriculum_dir()
        override_dir = get_curriculum_override_dir()
        manifest = self.get_local_manifest()
        return {
            "appVersion": APP_VERSION,
            "curriculumVersion": manifest.get("curriculumVersion", "1.0.0"),
            "minAppVersion": manifest.get("minAppVersion", APP_VERSION),
            "maxAppVersion": manifest.get("maxAppVersion"),
            "curriculumSource": "updated" if cur_dir == override_dir else "bundled",
            "config": self.get_config(),
        }

    def _lessons_base_url(self, cfg: dict[str, Any]) -> str:
        repo = cfg.get("lessonsRepo", "").strip("/")
        branch = cfg.get("lessonsBranch", "main").strip("/") or "main"
        subpath = cfg.get("lessonsSubpath", "").strip("/")
        base = f"https://raw.githubusercontent.com/{repo}/{branch}"
        return f"{base}/{subpath}" if subpath else base

    def check_app_update(self, client: httpx.Client | None = None) -> dict[str, Any]:
        cfg = self.get_config()
        repo = cfg.get("appRepo", "").strip()
        if not repo or "YOUR_GITHUB_USERNAME" in repo:
            return {
                "status": "not_configured",
                "currentVersion": APP_VERSION,
                "latestVersion": None,
                "updateAvailable": False,
                "message": "Set your GitHub app repository (owner/repo) in Update Settings to enable release checks.",
            }

        url = f"https://api.github.com/repos/{repo}/releases/latest"
        try:
            if client is not None:
                resp = client.get(url, timeout=10.0)
            else:
                resp = httpx.get(url, headers={"Accept": "application/vnd.github+json"}, timeout=10.0)
        except Exception as exc:
            return {
                "status": "error",
                "currentVersion": APP_VERSION,
                "updateAvailable": False,
                "message": f"Could not reach GitHub Releases: {exc}",
            }

        if resp.status_code == 404:
            return {
                "status": "no_releases",
                "currentVersion": APP_VERSION,
                "latestVersion": APP_VERSION,
                "updateAvailable": False,
                "message": f"No published GitHub releases found yet on {repo}.",
            }
        if resp.status_code != 200:
            return {
                "status": "error",
                "currentVersion": APP_VERSION,
                "updateAvailable": False,
                "message": f"GitHub Releases check returned HTTP {resp.status_code}.",
            }

        data = resp.json()
        tag = str(data.get("tag_name") or "").lstrip("v")
        assets = [
            {
                "name": a.get("name"),
                "url": a.get("browser_download_url"),
                "size": a.get("size"),
            }
            for a in data.get("assets", [])
        ]
        newer = bool(tag and _is_newer(tag, APP_VERSION))
        return {
            "status": "update_available" if newer else "up_to_date",
            "currentVersion": APP_VERSION,
            "latestVersion": tag or APP_VERSION,
            "updateAvailable": newer,
            "releaseUrl": data.get("html_url"),
            "notes": data.get("body") or "",
            "assets": assets,
            "message": (
                f"FSPA Dev Studio v{tag} is available!"
                if newer
                else f"Application is up to date (v{APP_VERSION})."
            ),
        }

    def check_lessons_update(self, client: httpx.Client | None = None) -> dict[str, Any]:
        cfg = self.get_config()
        repo = cfg.get("lessonsRepo", "").strip()
        local_manifest = self.get_local_manifest()
        local_ver = str(local_manifest.get("curriculumVersion", "1.0.0"))

        if not repo or "YOUR_GITHUB_USERNAME" in repo:
            return {
                "status": "not_configured",
                "currentVersion": local_ver,
                "latestVersion": None,
                "updateAvailable": False,
                "compatible": True,
                "message": "Set your GitHub lessons repository (owner/repo) in Update Settings to check for lesson updates.",
            }

        base_url = self._lessons_base_url(cfg)
        manifest_url = f"{base_url}/manifest.json"
        try:
            if client is not None:
                resp = client.get(manifest_url, timeout=10.0)
            else:
                resp = httpx.get(manifest_url, timeout=10.0)
        except Exception as exc:
            return {
                "status": "error",
                "currentVersion": local_ver,
                "updateAvailable": False,
                "compatible": True,
                "message": f"Could not fetch lesson manifest: {exc}",
            }

        if resp.status_code != 200:
            return {
                "status": "error",
                "currentVersion": local_ver,
                "updateAvailable": False,
                "compatible": True,
                "message": f"Lesson manifest unavailable (HTTP {resp.status_code}) at {manifest_url}.",
            }

        remote_manifest = resp.json()
        remote_ver = str(remote_manifest.get("curriculumVersion", "1.0.0"))
        compatible, compat_reason = is_curriculum_compatible(remote_manifest, APP_VERSION)
        newer = _is_newer(remote_ver, local_ver)

        if not compatible:
            return {
                "status": "app_upgrade_required",
                "currentVersion": local_ver,
                "latestVersion": remote_ver,
                "minAppVersion": remote_manifest.get("minAppVersion"),
                "maxAppVersion": remote_manifest.get("maxAppVersion"),
                "updateAvailable": newer,
                "compatible": False,
                "changelog": remote_manifest.get("changelog", ""),
                "message": compat_reason,
            }

        return {
            "status": "update_available" if newer else "up_to_date",
            "currentVersion": local_ver,
            "latestVersion": remote_ver,
            "minAppVersion": remote_manifest.get("minAppVersion"),
            "maxAppVersion": remote_manifest.get("maxAppVersion"),
            "updateAvailable": newer,
            "compatible": True,
            "changelog": remote_manifest.get("changelog", ""),
            "message": (
                f"Lesson Plans v{remote_ver} available (compatible with App v{APP_VERSION})."
                if newer
                else f"Lesson Plans are up to date (v{local_ver})."
            ),
        }

    def install_lessons_update(self, client: httpx.Client | None = None) -> dict[str, Any]:
        cfg = self.get_config()
        base_url = self._lessons_base_url(cfg)
        manifest_url = f"{base_url}/manifest.json"

        def fetch_text(url: str) -> str:
            r = client.get(url, timeout=15.0) if client is not None else httpx.get(url, timeout=15.0)
            r.raise_for_status()
            return r.text

        remote_manifest = json.loads(fetch_text(manifest_url))
        compatible, compat_reason = is_curriculum_compatible(remote_manifest, APP_VERSION)
        if not compatible:
            raise ValueError(compat_reason or "Lesson pack is not compatible with this application version.")

        files = remote_manifest.get("files") or []
        if not files:
            raise ValueError("Remote lesson manifest contains no files.")

        override_dir = get_curriculum_override_dir()
        override_dir.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(override_dir.parent)) as tmp_dir:
            stage = Path(tmp_dir) / "stage"
            stage.mkdir(parents=True, exist_ok=True)
            (stage / "manifest.json").write_text(json.dumps(remote_manifest, indent=2), encoding="utf-8")

            for rel in files:
                clean_rel = Path(rel)
                if clean_rel.is_absolute() or ".." in clean_rel.parts:
                    raise ValueError(f"Unsafe path in lesson manifest: {rel}")
                dest = (stage / clean_rel).resolve()
                if stage.resolve() not in dest.parents:
                    raise ValueError(f"Invalid path in lesson manifest: {rel}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                content = fetch_text(f"{base_url}/{clean_rel.as_posix()}")
                if dest.suffix == ".json":
                    json.loads(content)  # Validate JSON integrity before applying
                dest.write_text(content, encoding="utf-8")

            if override_dir.exists():
                shutil.rmtree(override_dir)
            shutil.move(str(stage), str(override_dir))

        return self.get_status()

    def restore_bundled_lessons(self) -> dict[str, Any]:
        override_dir = get_curriculum_override_dir()
        if override_dir.exists():
            shutil.rmtree(override_dir)
        return self.get_status()
