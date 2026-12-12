import json
from pathlib import Path

from backend.board_registry import BoardRegistry


def test_loads_default_maker_esp32_board():
    reg = BoardRegistry()
    boards = reg.list_boards()
    assert len(boards) >= 3
    board_ids = {b["id"] for b in boards}
    assert {"nulllab_maker_esp32", "raspberry_pi_pico_w", "raspberry_pi_zero_2w"} <= board_ids
    assert len(reg.list_paths()) == 6
    assert reg.find_path("raspberry_pi_pico_w", "python")["runner"] == "micropython"
    assert reg.find_path("raspberry_pi_zero_2w", "cpp")["runner"] == "rpi_cpp"

    board = reg.get_board("nulllab_maker_esp32")
    assert board["fqbn"] == "esp32:esp32:esp32"
    assert board["hardware"]["onboardLeds"]["pin"] == 16
    assert len(board["hardware"]["motors"]) == 3
    libs = reg.get_libraries_for_board("nulllab_maker_esp32")
    lib_ids = {l["id"] for l in libs}
    assert {"adafruit_neopixel", "esp32servo", "adafruit_bno055", "wifimanager", "esp_async_webserver"} <= lib_ids


def test_extensible_additional_board_config(tmp_path: Path):
    boards_dir = tmp_path / "boards"
    boards_dir.mkdir()
    (boards_dir / "custom_s3.json").write_text(
        json.dumps({
            "id": "fspa_s3",
            "name": "FSPA ESP32-S3",
            "fqbn": "esp32:esp32:esp32s3",
            "vettedLibraries": ["adafruit_neopixel"],
        }),
        encoding="utf-8",
    )
    (tmp_path / "libraries.json").write_text(
        json.dumps({
            "libraries": [
                {"id": "adafruit_neopixel", "displayName": "Adafruit NeoPixel", "arduinoCliName": "Adafruit NeoPixel"},
                {"id": "esp32servo", "displayName": "ESP32Servo", "arduinoCliName": "ESP32Servo"},
            ]
        }),
        encoding="utf-8",
    )

    reg = BoardRegistry(config_dir=tmp_path)
    assert len(reg.list_boards()) == 1
    assert reg.get_board("fspa_s3")["fqbn"] == "esp32:esp32:esp32s3"
    libs = reg.get_libraries_for_board("fspa_s3")
    assert [l["id"] for l in libs] == ["adafruit_neopixel"]


def test_driver_status_detects_matching_port():
    reg = BoardRegistry()
    status_none = reg.get_driver_status("nulllab_maker_esp32", detected_ports=[])
    assert "instructions" in status_none and len(status_none["instructions"]) > 0

    status_port = reg.get_driver_status(
        "nulllab_maker_esp32",
        detected_ports=[{"device": "/dev/cu.SLAB_USBtoUART", "isLikelyBoard": True}],
    )
    assert status_port["ready"] is True
    assert status_port["likelyPortFound"] is True
