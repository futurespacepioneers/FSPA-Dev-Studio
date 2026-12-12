from pathlib import Path
from fastapi.testclient import TestClient

from backend.app import AppState, create_app


def test_api_bootstrap_and_local_web_panel_hot_reload(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("FSPA_DATA_DIR", str(tmp_path / "data"))
    state = AppState()
    app = create_app(state)
    client = TestClient(app)

    boot = client.get("/api/bootstrap")
    assert boot.status_code == 200
    payload = boot.json()
    assert payload["activeBoardId"] == "nulllab_maker_esp32"
    assert payload["progress"]["hasActivePath"] is False
    assert len(payload["paths"]) == 6
    assert len(payload["progress"]["lessons"]) == 8

    # Onboarding: select Pico W + MicroPython path and verify Python syntax
    sel_resp = client.post(
        "/api/paths/select",
        json={"pathId": "raspberry_pi_pico_w__python", "studentName": "Grace Hopper", "prepareStarter": True},
    )
    assert sel_resp.status_code == 200
    sel_data = sel_resp.json()
    assert sel_data["progress"]["hasActivePath"] is True
    assert sel_data["activeBoardId"] == "raspberry_pi_pico_w"
    assert sel_data["openedFile"] == "main.py"

    verify_resp = client.post("/api/arduino/compile", json={})
    assert verify_resp.status_code == 200
    assert verify_resp.json()["success"] is True

    # Start over and return to onboarding
    reset_resp = client.post("/api/paths/start-over", json={"clearPath": True})
    assert reset_resp.status_code == 200
    assert reset_resp.json()["progress"]["hasActivePath"] is False

    # Select Maker-ESP32 C++ path — Lesson 2 code must NOT be loaded yet on Lesson 1!
    esp_resp = client.post(
        "/api/paths/select",
        json={"pathId": "nulllab_maker_esp32__cpp", "prepareStarter": True},
    )
    assert esp_resp.status_code == 200
    esp_data = esp_resp.json()
    assert esp_data["activeBoardId"] == "nulllab_maker_esp32"
    assert esp_data["activeProject"]["activeTemplate"] is None
    ino_resp = client.get("/api/files/read?path=MyCubeSat.ino")
    assert ino_resp.status_code == 200
    assert "Adafruit_NeoPixel" not in ino_resp.json()["content"]

    probe_resp = client.post("/api/arduino/probe", json={})
    assert probe_resp.status_code == 200
    assert "proofLines" in probe_resp.json()["probe"]

    # Cannot manually check off an auto-verified task (like installing a library)
    auto_task_resp = client.post("/api/progress/task", json={"taskId": "s3_lib", "completed": True})
    assert auto_task_resp.status_code == 400

    # Cannot jump to Lesson 2 until all Lesson 1 checklist items are completed
    locked_resp = client.post("/api/progress/lesson", json={"lessonId": "step2"})
    assert locked_resp.status_code == 400

    # Unlock Lesson 2 by completing Lesson 1 auto events, then start Lesson 2 fresh scaffold
    state.progress.record_event("portSelected", True, path_id="nulllab_maker_esp32__cpp")
    state.progress.set_task_completed("s1_core", True, path_id="nulllab_maker_esp32__cpp")
    state.progress.set_task_completed("s1_driver", True, path_id="nulllab_maker_esp32__cpp")
    start_l2 = client.post("/api/lessons/start", json={"lessonId": "step2", "forceReset": False})
    assert start_l2.status_code == 200
    assert start_l2.json()["openedFile"] == "MyCubeSat.ino"
    l2_code = client.get("/api/files/read?path=MyCubeSat.ino").json()["content"]
    assert "[STEP 2.1]" in l2_code
    assert "Adafruit_NeoPixel.h" not in l2_code  # Starts with clean scaffold, not full solution!

    # Record section completion
    sec_resp = client.post("/api/lessons/section-complete", json={"lessonId": "step2", "sectionId": "2.1"})
    assert sec_resp.status_code == 200
    step2 = next(l for l in sec_resp.json()["lessons"] if l["id"] == "step2")
    assert "2.1" in step2["completedSections"]

    # Edit local web panel file and verify served immediately with no-store
    write_resp = client.post(
        "/api/files/write",
        json={"path": "web/index.html", "content": "<html><body>Live CubeSat Panel</body></html>"},
    )
    assert write_resp.status_code == 200
    assert write_resp.json()["isWebAsset"] is True

    panel_resp = client.get("/web-panel/index.html")
    assert panel_resp.status_code == 200
    assert "Live CubeSat Panel" in panel_resp.text
    assert "no-store" in panel_resp.headers.get("cache-control", "")

    # Load Step 7 firmware template and verify progress task toggle
    tpl_resp = client.post("/api/templates/load", json={"templateFolder": "step8_satellite_api"})
    assert tpl_resp.status_code == 200
    assert tpl_resp.json()["openedFile"] == "MyCubeSat.ino"

    task_resp = client.post("/api/progress/task", json={"taskId": "s8_servos", "completed": True})
    assert task_resp.status_code == 200
    step8 = next(l for l in task_resp.json()["lessons"] if l["id"] == "step8")
    assert any(t["id"] == "s8_servos" and t["completed"] for t in step8["tasks"])

    # Verify all frontend IDE & Web Panel assets serve cleanly
    for asset in (
        "/",
        "/styles/ide.css",
        "/js/api.js",
        "/js/editor.js",
        "/js/serial_monitor.js",
        "/js/panel_host.js",
        "/js/tutorial.js",
        "/js/github_ui.js",
        "/js/startup_hub.js",
        "/js/updates_ui.js",
        "/js/main.js",
        "/web-panel/style.css",
        "/web-panel/app.js",
    ):
        resp = client.get(asset)
        assert resp.status_code == 200, f"Asset failed: {asset}"

    # Verify Markdown progress export and WebSocket event channel
    export_resp = client.get("/api/progress/export")
    assert export_resp.status_code == 200
    assert "FSPA Dev Studio" in export_resp.text

    upd_resp = client.get("/api/updates/status")
    assert upd_resp.status_code == 200
    assert upd_resp.json()["appVersion"] == "0.1.0"
    assert upd_resp.json()["curriculumVersion"] == "1.0.0"

    with client.websocket_connect("/ws/events") as ws:
        assert ws is not None

