"""Optional GitHub account connection and CubeSat project sync."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

import httpx

from .paths import get_user_data_dir


GITHUB_API = "https://api.github.com"


class GitHubService:
    """Allows students to optionally link a GitHub account and push sketches + progress."""

    def __init__(self, state_path: Path | None = None) -> None:
        self.state_path = state_path or (get_user_data_dir() / "github.json")
        self.client_id = os.environ.get("FSPA_GITHUB_CLIENT_ID", "")
        self.state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        if self.state_path.exists():
            try:
                return json.loads(self.state_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"connected": False, "token": None, "user": None, "lastRepo": None}

    def _save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    def status(self) -> dict[str, Any]:
        return {
            "connected": bool(self.state.get("connected") and self.state.get("token")),
            "user": self.state.get("user"),
            "lastRepo": self.state.get("lastRepo"),
            "deviceFlowConfigured": bool(self.client_id),
        }

    def disconnect(self) -> dict[str, Any]:
        self.state = {"connected": False, "token": None, "user": None, "lastRepo": None}
        self._save_state()
        return self.status()

    def _headers(self, token: str | None = None) -> dict[str, str]:
        tok = token or self.state.get("token") or ""
        return {
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def connect_with_token(self, token: str) -> dict[str, Any]:
        clean = token.strip()
        if not clean:
            raise ValueError("Please enter a valid GitHub Personal Access Token.")

        resp = httpx.get(f"{GITHUB_API}/user", headers=self._headers(clean), timeout=15.0)
        if resp.status_code != 200:
            raise ValueError(f"GitHub authentication failed ({resp.status_code}). Check token permissions.")

        user_data = resp.json()
        self.state["connected"] = True
        self.state["token"] = clean
        self.state["user"] = {
            "login": user_data.get("login"),
            "name": user_data.get("name") or user_data.get("login"),
            "avatarUrl": user_data.get("avatar_url"),
            "htmlUrl": user_data.get("html_url"),
        }
        self._save_state()
        return self.status()

    def start_device_flow(self, client_id: str | None = None) -> dict[str, Any]:
        cid = (client_id or self.client_id).strip()
        if not cid:
            raise ValueError("GitHub OAuth Device Flow requires an OAuth App Client ID, or sign in with a Personal Access Token.")
        resp = httpx.post(
            "https://github.com/login/device/code",
            headers={"Accept": "application/json"},
            data={"client_id": cid, "scope": "repo read:user"},
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
        data["client_id"] = cid
        return data

    def poll_device_flow(self, device_code: str, client_id: str | None = None) -> dict[str, Any]:
        cid = (client_id or self.client_id).strip()
        resp = httpx.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": cid,
                "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        if "access_token" in payload:
            return {"status": "authorized", "github": self.connect_with_token(payload["access_token"])}
        return {"status": payload.get("error", "authorization_pending"), "detail": payload.get("error_description")}

    def list_repos(self) -> list[dict[str, Any]]:
        if not self.state.get("token"):
            return []
        resp = httpx.get(
            f"{GITHUB_API}/user/repos?sort=updated&per_page=30",
            headers=self._headers(),
            timeout=15.0,
        )
        resp.raise_for_status()
        return [
            {
                "fullName": r["full_name"],
                "name": r["name"],
                "private": r["private"],
                "htmlUrl": r["html_url"],
            }
            for r in resp.json()
        ]

    def create_repo(self, name: str, private: bool = False) -> dict[str, Any]:
        if not self.state.get("token"):
            raise ValueError("Connect a GitHub account first.")
        resp = httpx.post(
            f"{GITHUB_API}/user/repos",
            headers=self._headers(),
            json={
                "name": name.strip(),
                "private": private,
                "description": "FSPA CubeSat flight software and local telemetry dashboard",
                "auto_init": True,
            },
            timeout=15.0,
        )
        if resp.status_code not in (200, 201):
            raise ValueError(f"Could not create repository: {resp.text}")
        r = resp.json()
        self.state["lastRepo"] = r["full_name"]
        self._save_state()
        return {"fullName": r["full_name"], "name": r["name"], "htmlUrl": r["html_url"]}

    def push_project(
        self,
        repo_full_name: str,
        project_dir: Path,
        progress_markdown: str,
        commit_message: str = "Update CubeSat mission code from FSPA Dev Studio",
    ) -> dict[str, Any]:
        if not self.state.get("token"):
            raise ValueError("Connect a GitHub account first.")

        files_to_push: list[tuple[str, bytes]] = []
        for path in sorted(project_dir.rglob("*")):
            if path.is_file() and not path.name.startswith("."):
                rel = path.relative_to(project_dir).as_posix()
                files_to_push.append((rel, path.read_bytes()))
        files_to_push.append(("PROGRESS_REPORT.md", progress_markdown.encode("utf-8")))

        pushed: list[str] = []
        with httpx.Client(headers=self._headers(), timeout=20.0) as client:
            for rel_path, content_bytes in files_to_push:
                url = f"{GITHUB_API}/repos/{repo_full_name}/contents/{rel_path}"
                existing_sha = None
                get_resp = client.get(url)
                if get_resp.status_code == 200:
                    existing_sha = get_resp.json().get("sha")

                body: dict[str, Any] = {
                    "message": commit_message,
                    "content": base64.b64encode(content_bytes).decode("ascii"),
                }
                if existing_sha:
                    body["sha"] = existing_sha

                put_resp = client.put(url, json=body)
                if put_resp.status_code not in (200, 201):
                    raise ValueError(f"Failed pushing {rel_path}: {put_resp.text}")
                pushed.append(rel_path)

        self.state["lastRepo"] = repo_full_name
        self._save_state()
        return {
            "repo": repo_full_name,
            "pushedFiles": pushed,
            "url": f"https://github.com/{repo_full_name}",
        }
