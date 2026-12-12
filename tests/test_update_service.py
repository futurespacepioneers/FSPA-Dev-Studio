import json
from pathlib import Path

import httpx
import pytest

from backend.paths import get_curriculum_dir
from backend.update_service import UpdateService


def test_app_and_lesson_updates_and_compatibility_gate(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("FSPA_DATA_DIR", str(tmp_path / "data"))
    svc = UpdateService()
    svc.save_config({
        "appRepo": "fspa/fspa-dev-studio",
        "lessonsRepo": "fspa/fspa-cubesat-lessons",
        "lessonsBranch": "main",
        "lessonsSubpath": "",
    })

    # 1. App update available via GitHub Releases
    def app_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/fspa/fspa-dev-studio/releases/latest"
        return httpx.Response(
            200,
            json={
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/fspa/fspa-dev-studio/releases/tag/v0.2.0",
                "body": "New release",
                "assets": [
                    {
                        "name": "FSPA-Dev-Studio-macOS.dmg",
                        "browser_download_url": "https://example.com/FSPA-Dev-Studio-macOS.dmg",
                        "size": 12345,
                    }
                ],
            },
        )

    app_res = svc.check_app_update(client=httpx.Client(transport=httpx.MockTransport(app_handler)))
    assert app_res["updateAvailable"] is True
    assert app_res["latestVersion"] == "0.2.0"
    assert app_res["assets"][0]["name"] == "FSPA-Dev-Studio-macOS.dmg"

    # 2. Incompatible lesson update (minAppVersion 0.9.0 > 0.1.0) MUST be blocked!
    def incompatible_lessons_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "curriculumVersion": "2.0.0",
                "minAppVersion": "0.9.0",
                "changelog": "Requires newer IDE",
                "files": ["lessons.json"],
            },
        )

    incompat_client = httpx.Client(transport=httpx.MockTransport(incompatible_lessons_handler))
    les_incompat = svc.check_lessons_update(client=incompat_client)
    assert les_incompat["status"] == "app_upgrade_required"
    assert les_incompat["compatible"] is False

    with pytest.raises(ValueError, match="v0.9.0 or newer"):
        svc.install_lessons_update(client=incompat_client)

    # 3. Compatible lesson update installs to curriculum_override and activates immediately
    def compatible_lessons_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/manifest.json"):
            return httpx.Response(
                200,
                json={
                    "curriculumVersion": "1.1.0",
                    "minAppVersion": "0.1.0",
                    "changelog": "Updated lesson notes",
                    "files": ["lessons.json"],
                },
            )
        if request.url.path.endswith("/lessons.json"):
            return httpx.Response(200, text=json.dumps({"title": "Updated Lessons", "lessons": []}))
        return httpx.Response(404)

    compat_client = httpx.Client(transport=httpx.MockTransport(compatible_lessons_handler))
    les_ok = svc.check_lessons_update(client=compat_client)
    assert les_ok["status"] == "update_available"
    assert les_ok["compatible"] is True

    status_after = svc.install_lessons_update(client=compat_client)
    assert status_after["curriculumVersion"] == "1.1.0"
    assert status_after["curriculumSource"] == "updated"
    assert "curriculum_override" in str(get_curriculum_dir())

    restored = svc.restore_bundled_lessons()
    assert restored["curriculumSource"] == "bundled"
