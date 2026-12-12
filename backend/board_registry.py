"""Extensible board configuration registry, languages, and learning paths."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .paths import get_app_root


class BoardRegistry:
    """Loads board JSON profiles, languages, learning paths, and vetted libraries."""

    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = config_dir or (get_app_root() / "config")
        self.boards: dict[str, dict[str, Any]] = {}
        self.libraries: dict[str, dict[str, Any]] = {}
        self.languages: dict[str, dict[str, Any]] = {}
        self.paths: dict[str, dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        """Reload board configurations, languages, learning paths, and libraries from disk."""
        self.boards.clear()
        self.libraries.clear()
        self.languages.clear()
        self.paths.clear()

        boards_dir = self.config_dir / "boards"
        if boards_dir.exists():
            for path in sorted(boards_dir.glob("*.json")):
                data = json.loads(path.read_text(encoding="utf-8"))
                board_id = data.get("id") or path.stem
                data["id"] = board_id
                self.boards[board_id] = data

        libs_file = self.config_dir / "libraries.json"
        if libs_file.exists():
            raw = json.loads(libs_file.read_text(encoding="utf-8"))
            for lib in raw.get("libraries", []):
                self.libraries[lib["id"]] = lib

        paths_file = self.config_dir / "paths.json"
        if paths_file.exists():
            raw_paths = json.loads(paths_file.read_text(encoding="utf-8"))
            for lang in raw_paths.get("languages", []):
                self.languages[lang["id"]] = lang
            for p in raw_paths.get("paths", []):
                self.paths[p["id"]] = p

    def list_boards(self) -> list[dict[str, Any]]:
        return list(self.boards.values())

    def get_board(self, board_id: str) -> dict[str, Any]:
        if board_id in self.boards:
            return self.boards[board_id]
        if self.boards:
            return next(iter(self.boards.values()))
        raise KeyError(f"Board configuration not found: {board_id}")

    def list_languages(self) -> list[dict[str, Any]]:
        return list(self.languages.values())

    def list_paths(self) -> list[dict[str, Any]]:
        return list(self.paths.values())

    def get_path(self, path_id: str) -> dict[str, Any]:
        if path_id in self.paths:
            return self.paths[path_id]
        if self.paths:
            return next(iter(self.paths.values()))
        return {
            "id": "nulllab_maker_esp32__cpp",
            "boardId": "nulllab_maker_esp32",
            "languageId": "cpp",
            "title": "Maker-ESP32 • C++ (Arduino)",
            "runner": "arduino_cli",
            "lessonsFile": "curriculum/lessons.json",
        }

    def find_path(self, board_id: str, language_id: str) -> dict[str, Any] | None:
        for p in self.paths.values():
            if p.get("boardId") == board_id and p.get("languageId") == language_id:
                return p
        return None

    def get_libraries_for_board(self, board_id: str) -> list[dict[str, Any]]:
        board = self.get_board(board_id)
        vetted_ids = board.get("vettedLibraries", list(self.libraries.keys()))
        return [self.libraries[lib_id] for lib_id in vetted_ids if lib_id in self.libraries]

    def get_driver_status(self, board_id: str, detected_ports: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Check whether USB-to-serial driver or network SBC setup looks ready on macOS or Windows."""
        board = self.get_board(board_id)
        usb_cfg = board.get("usbSerial", {})
        platform_key = "win32" if sys.platform.startswith("win") else "darwin"
        platform_info = usb_cfg.get("driverDownloads", {}).get(platform_key, {})

        likely_port_found = any(p.get("isLikelyBoard") for p in (detected_ports or []))
        kext_present = False
        conn_type = board.get("connectionType", "usb_serial")

        if conn_type == "network_ssh":
            kext_present = True
        elif board_id == "raspberry_pi_pico_w":
            kext_present = True
        elif sys.platform == "darwin":
            mac_paths = [
                Path("/Library/Extensions/SiLabsUSBDriver.kext"),
                Path("/Library/Extensions/SiLabsUSBDriver64.kext"),
                Path("/Applications/Install CP210x VCP Driver.app"),
            ]
            kext_present = any(p.exists() for p in mac_paths)
            if not kext_present and likely_port_found:
                kext_present = True

        ready = likely_port_found or kext_present
        return {
            "platform": platform_key,
            "connectionType": conn_type,
            "chip": usb_cfg.get("chip", "CP210x USB-to-UART"),
            "ready": ready,
            "likelyPortFound": likely_port_found,
            "driverDetected": kext_present,
            "downloadName": platform_info.get("name", "USB VCP Driver"),
            "downloadUrl": platform_info.get("url", "https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers"),
            "instructions": platform_info.get("instructions", []),
        }
