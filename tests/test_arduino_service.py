from pathlib import Path

from backend.arduino_service import ArduinoService
from backend.board_registry import BoardRegistry


def test_ensure_config_uses_board_url(tmp_path: Path):
    reg = BoardRegistry()
    board = reg.get_board("nulllab_maker_esp32")
    svc = ArduinoService(bin_dir=tmp_path / "bin", data_dir=tmp_path / "arduino")
    cfg = svc.ensure_config(board)
    text = cfg.read_text(encoding="utf-8")
    assert "package_esp32_index.json" in text
    assert "enable_unsafe_install: true" in text


def test_compile_and_upload_friendly_hints(tmp_path: Path, monkeypatch):
    reg = BoardRegistry()
    board = reg.get_board("nulllab_maker_esp32")
    svc = ArduinoService(bin_dir=tmp_path / "bin", data_dir=tmp_path / "arduino")

    monkeypatch.setattr(
        svc,
        "_run_cli",
        lambda args, b, log_cb=None: (1, "fatal error: Adafruit_BNO055.h: No such file or directory"),
    )
    comp = svc.compile_sketch(tmp_path, board)
    assert comp["success"] is False
    assert "library" in comp["hint"].lower()

    monkeypatch.setattr(
        svc,
        "_run_cli",
        lambda args, b, log_cb=None: (1, "A fatal error occurred: Failed to connect to ESP32: Timed out waiting for packet header"),
    )
    up = svc.upload_sketch(tmp_path, "/dev/cu.SLAB_USBtoUART", board)
    assert up["success"] is False
    assert "boot" in up["hint"].lower()


def test_effective_fqbn_and_flash_fallback(tmp_path: Path, monkeypatch):
    reg = BoardRegistry()
    board = reg.get_board("nulllab_maker_esp32")
    svc = ArduinoService(bin_dir=tmp_path / "bin", data_dir=tmp_path / "arduino")

    assert svc._effective_fqbn(board) == "esp32:esp32:esp32:UploadSpeed=115200"

    calls = []

    def fake_run(args, b, log_cb=None):
        calls.append(args)
        if len(calls) == 1:
            return 2, "A fatal error occurred: Unable to verify flash chip connection"
        return 0, "Hash of data verified."

    monkeypatch.setattr(svc, "_run_cli", fake_run)
    res = svc.upload_sketch(tmp_path, "/dev/cu.usbserial-10", board)
    assert res["success"] is True
    assert any("FlashMode=dio" in " ".join(c) for c in calls)


def test_clear_board_generates_safe_idle_and_erases_flash(tmp_path: Path, monkeypatch):
    reg = BoardRegistry()
    board = reg.get_board("nulllab_maker_esp32")
    svc = ArduinoService(bin_dir=tmp_path / "bin", data_dir=tmp_path / "arduino")

    sketch_dir = svc._write_safe_idle_sketch(board)
    ino_text = (sketch_dir / "safe_idle_nulllab_maker_esp32.ino").read_text(encoding="utf-8")
    assert "rmtWrite" in ino_text
    assert "27, 13, 4, 2, 17, 12" in ino_text

    monkeypatch.setattr(svc, "compile_sketch", lambda s, b, log_cb=None: {"success": True, "output": "ok"})
    monkeypatch.setattr(svc, "upload_sketch", lambda s, p, b, log_cb=None: {"success": True, "output": "ok"})

    res_idle = svc.clear_board(board, "/dev/cu.usbserial-10", erase_flash=False)
    assert res_idle["success"] is True
    assert res_idle["erased"] is False

    fake_esptool = tmp_path / "esptool"
    fake_esptool.write_text("#!/bin/sh\necho Erased!\n", encoding="utf-8")
    monkeypatch.setattr(svc, "_find_esptool", lambda: fake_esptool)

    class FakeProc:
        stdout = ["Erasing flash (this may take a while)...\n", "Chip erase completed successfully\n"]
        def wait(self):
            return 0

    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: FakeProc())
    res_erase = svc.clear_board(board, "/dev/cu.usbserial-10", erase_flash=True)
    assert res_erase["success"] is True
    assert res_erase["erased"] is True
