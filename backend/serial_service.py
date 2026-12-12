"""USB Serial port discovery, CP210x matching, and live Serial Monitor streaming."""

from __future__ import annotations

import re
import threading
import time
from typing import Any, Callable

import serial
import serial.tools.list_ports


IP_REGEX = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b")


class SerialService:
    """Manages serial port scanning and non-blocking Serial Monitor I/O."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ser: serial.Serial | None = None
        self._port: str | None = None
        self._baud: int = 115200
        self._running = False
        self._thread: threading.Thread | None = None
        self._was_connected_before_upload = False
        self._saved_port: str | None = None
        self._saved_baud: int = 115200

        self.detected_esp_ip: str | None = None
        self.on_line: Callable[[str], None] | None = None
        self.on_ip_detected: Callable[[str], None] | None = None
        self.on_status_change: Callable[[dict[str, Any]], None] | None = None

    def list_ports(self, board_config: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        usb_cfg = (board_config or {}).get("usbSerial", {})
        vid_pids = {
            (entry["vid"].upper(), entry["pid"].upper())
            for entry in usb_cfg.get("vidPids", [])
        }
        hints = [h.lower() for h in usb_cfg.get("macPortHints", ["slab_usbtouart", "usbserial"])]

        ports_out: list[dict[str, Any]] = []
        for p in serial.tools.list_ports.comports():
            vid = f"{p.vid:04X}" if p.vid is not None else None
            pid = f"{p.pid:04X}" if p.pid is not None else None
            device_lower = (p.device or "").lower()
            desc_lower = (p.description or "").lower()

            # Skip Bluetooth / debug-console virtual ports on macOS from top priority
            is_virtual_noise = any(
                noise in device_lower for noise in ("bluetooth", "debug-console", "wlan-debug")
            )
            is_likely = (
                (vid, pid) in vid_pids
                or any(h in device_lower or h in desc_lower for h in hints)
                or ("cp210" in desc_lower)
            ) and not is_virtual_noise

            ports_out.append({
                "device": p.device,
                "description": p.description or p.device,
                "manufacturer": p.manufacturer or "",
                "vid": vid,
                "pid": pid,
                "isLikelyBoard": is_likely,
            })

        ports_out.sort(key=lambda item: (not item["isLikelyBoard"], item["device"]))
        return ports_out

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "connected": bool(self._ser and self._ser.is_open),
                "port": self._port,
                "baud": self._baud,
                "detectedIp": self.detected_esp_ip,
            }

    def connect(self, port: str, baud: int = 115200) -> dict[str, Any]:
        self.disconnect()
        with self._lock:
            ser = serial.Serial(port=port, baudrate=baud, timeout=0.15)
            # Keep ESP32 out of bootloader reset
            try:
                ser.dtr = False
                ser.rts = False
            except Exception:
                pass
            self._ser = ser
            self._port = port
            self._baud = baud
            self._running = True
            self._thread = threading.Thread(target=self._read_loop, daemon=True)
            self._thread.start()

        st = self.status()
        if self.on_status_change:
            self.on_status_change(st)
        return st

    def disconnect(self) -> dict[str, Any]:
        with self._lock:
            self._running = False
            ser = self._ser
            self._ser = None
            self._port = None
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass
        st = self.status()
        if self.on_status_change:
            self.on_status_change(st)
        return st

    def send(self, text: str) -> bool:
        with self._lock:
            if not self._ser or not self._ser.is_open:
                return False
            self._ser.write(text.encode("utf-8", errors="replace"))
            return True

    def pause_for_upload(self, target_port: str) -> None:
        with self._lock:
            is_open = bool(self._ser and self._ser.is_open)
            same_port = self._port == target_port
            self._was_connected_before_upload = is_open and same_port
            self._saved_port = self._port
            self._saved_baud = self._baud
        if self._was_connected_before_upload:
            self.disconnect()
            time.sleep(0.15)

    def resume_after_upload(self) -> None:
        if self._was_connected_before_upload and self._saved_port:
            self._was_connected_before_upload = False
            try:
                time.sleep(0.25)
                self.connect(self._saved_port, self._saved_baud)
            except Exception:
                pass

    def _read_loop(self) -> None:
        buffer = bytearray()
        while True:
            with self._lock:
                if not self._running or not self._ser or not self._ser.is_open:
                    break
                ser = self._ser

            try:
                chunk = ser.read(256)
                if not chunk:
                    continue
                buffer.extend(chunk)
                while b"\n" in buffer:
                    idx = buffer.index(b"\n")
                    raw_line = bytes(buffer[:idx])
                    del buffer[: idx + 1]
                    line = raw_line.decode("utf-8", errors="replace").rstrip("\r")
                    self._handle_line(line)
            except Exception:
                time.sleep(0.05)
                with self._lock:
                    if not self._running:
                        break

    def _handle_line(self, line: str) -> None:
        if "IP" in line or "ip" in line:
            match = IP_REGEX.search(line)
            if match:
                ip = match.group(0)
                if not ip.startswith("0.") and ip != "192.168.4.1":
                    self.detected_esp_ip = ip
                    if self.on_ip_detected:
                        self.on_ip_detected(ip)
        if self.on_line:
            self.on_line(line)
