from pathlib import Path

from backend.board_registry import BoardRegistry
from backend.progress_service import ProgressService


def test_progress_tracks_auto_and_manual_steps(tmp_path: Path):
    svc = ProgressService(state_path=tmp_path / "progress.json")
    reg = BoardRegistry()

    initial = svc.evaluate_curriculum(library_catalog=reg.libraries)
    assert len(initial["lessons"]) == 8
    assert initial["percent"] == 0
    assert initial["lessons"][0]["unlocked"] is True
    assert initial["lessons"][1]["unlocked"] is False

    svc.record_event("compiledTemplates", "step2_rgb_blink")
    svc.record_event("uploadedTemplates", "step2_rgb_blink")
    matched = svc.check_serial_line("Maker-ESP32 System Check: Ready!")
    assert "step2" in matched

    updated = svc.evaluate_curriculum(
        core_installed=True,
        driver_ready=True,
        port_selected=True,
        installed_library_names={"adafruit neopixel"},
        library_catalog=reg.libraries,
    )
    step1 = next(l for l in updated["lessons"] if l["id"] == "step1")
    step2 = next(l for l in updated["lessons"] if l["id"] == "step2")
    step3 = next(l for l in updated["lessons"] if l["id"] == "step3")
    assert step1["completed"] is True
    assert step2["completed"] is True
    assert step2["unlocked"] is True
    assert step3["unlocked"] is True
    assert updated["percent"] > 0

    svc.set_student_name("Ada Lovelace")
    md = svc.export_markdown_report(svc.evaluate_curriculum(library_catalog=reg.libraries))
    assert "Ada Lovelace" in md
    assert "Lesson 2" in md
