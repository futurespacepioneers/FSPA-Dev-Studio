from pathlib import Path
import pytest

from backend.project_service import ProjectService


def test_project_initialization_and_templates(tmp_path: Path):
    svc = ProjectService(workspace_dir=tmp_path / "ws")
    tree = svc.get_project_tree()
    paths = {f["path"] for f in tree["files"]}
    assert "MyCubeSat.ino" in paths
    assert "web/index.html" in paths
    assert "web/app.js" in paths

    res = svc.load_template("step8_satellite_api")
    assert res["openedFile"] == "MyCubeSat.ino"
    ino = svc.read_file("MyCubeSat.ino")
    assert "/api/config" in ino
    assert "index_html" not in ino  # Heavy UI kept off ESP32!

    write_info = svc.write_file("web/index.html", "<h1>Custom Satellite UI</h1>")
    assert write_info["isWebAsset"] is True
    assert "Custom Satellite UI" in svc.read_file("web/index.html")


def test_rejects_path_traversal(tmp_path: Path):
    svc = ProjectService(workspace_dir=tmp_path / "ws")
    with pytest.raises(ValueError):
        svc.read_file("../../etc/passwd")
    with pytest.raises(ValueError):
        svc.write_file("../escape.txt", "nope")


def test_all_learning_paths_and_templates_valid(tmp_path: Path):
    import json
    from backend.board_registry import BoardRegistry
    from backend.paths import get_app_root

    reg = BoardRegistry()
    svc = ProjectService(workspace_dir=tmp_path / "ws")
    root = get_app_root()

    for path_cfg in reg.list_paths():
        lessons_file = root / path_cfg["lessonsFile"]
        assert lessons_file.exists(), f"Missing lessonsFile for {path_cfg['id']}"
        curriculum = json.loads(lessons_file.read_text(encoding="utf-8"))
        for lesson in curriculum["lessons"]:
            tpl = lesson.get("templateFolder")
            if tpl:
                res = svc.load_template(tpl, runner=path_cfg["runner"])
                assert res["openedFile"]
            exp = lesson.get("explainer")
            if exp:
                text = exp["scaffold"]
                for sec in exp["sections"]:
                    assert sec["marker"] in text, f"Missing marker {sec['marker']} in {path_cfg['id']} {lesson['id']}"
                    text = text.replace(sec["marker"], sec["code"], 1)
                assert "[STEP " not in text

