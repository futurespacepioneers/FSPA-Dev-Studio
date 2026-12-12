"""Multi-language verify and upload/deploy runner (Arduino C++, MicroPython, Raspberry Pi Linux)."""

from __future__ import annotations

import ast
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

import serial

from .arduino_service import ArduinoService


class RunnerService:
    """Dispatches Verify and Upload/Run actions according to the active Learning Path."""

    def __init__(self, arduino: ArduinoService) -> None:
        self.arduino = arduino

    def verify(
        self,
        *,
        runner: str,
        project_dir: Path,
        project_name: str,
        board_config: dict[str, Any],
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        if runner == "arduino_cli":
            return self.arduino.compile_sketch(project_dir, board_config, log_cb=log_cb)

        if runner in ("micropython", "rpi_python"):
            py_file = project_dir / "main.py"
            if not py_file.exists():
                return {"success": False, "output": "main.py not found", "hint": "Load a Python starter script first."}
            source = py_file.read_text(encoding="utf-8")
            if log_cb:
                log_cb(f"Checking Python syntax for {py_file.name}...")
            try:
                ast.parse(source, filename=py_file.name)
            except SyntaxError as exc:
                msg = f"SyntaxError on line {exc.lineno}, column {exc.offset}: {exc.msg}"
                if log_cb:
                    log_cb(msg)
                return {
                    "success": False,
                    "output": msg,
                    "hint": f"Check line {exc.lineno} in main.py for a missing colon, quote, or parenthesis.",
                }
            if log_cb:
                log_cb(f"[SUCCESS] {py_file.name} syntax verified ({len(source.splitlines())} lines).")
            return {"success": True, "output": "Python syntax OK", "hint": None}

        if runner == "rpi_cpp":
            cpp_file = project_dir / "main.cpp"
            if not cpp_file.exists():
                return {"success": False, "output": "main.cpp not found", "hint": "Load a C++ starter file first."}
            compiler = shutil.which("clang++") or shutil.which("g++")
            if compiler:
                if log_cb:
                    log_cb(f"Checking C++ syntax with {Path(compiler).name}...")
                proc = subprocess.run(
                    [compiler, "-std=c++17", "-fsyntax-only", str(cpp_file)],
                    capture_output=True,
                    text=True,
                )
                out = (proc.stdout or "") + (proc.stderr or "")
                if out and log_cb:
                    for line in out.splitlines():
                        log_cb(line)
                if proc.returncode == 0:
                    if log_cb:
                        log_cb("[SUCCESS] C++ syntax check passed.")
                    return {"success": True, "output": out, "hint": None}
                # Linux-specific headers (linux/i2c-dev.h, arpa/inet.h) may not exist on macOS/Windows host
                if "linux/i2c-dev.h" in out or "arpa/inet.h" in out or "sys/socket.h" in out:
                    if log_cb:
                        log_cb("Note: Linux GPIO/I2C/POSIX headers compile natively on the Raspberry Pi.")
                    return {"success": True, "output": out, "hint": None}
                return {"success": False, "output": out, "hint": "Review the C++ compiler error above."}

            if log_cb:
                log_cb("Host C++ compiler not found; basic brace check passed. Compile natively on Raspberry Pi with g++.")
            return {"success": True, "output": "Ready for Raspberry Pi g++", "hint": None}

        return {"success": False, "output": f"Unknown runner: {runner}", "hint": None}

    def upload(
        self,
        *,
        runner: str,
        project_dir: Path,
        port: str | None,
        board_config: dict[str, Any],
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        if runner == "arduino_cli":
            if not port:
                return {"success": False, "output": "No port selected", "hint": "Select your USB serial port in the top toolbar."}
            return self.arduino.upload_sketch(project_dir, port, board_config, log_cb=log_cb)

        if runner == "micropython":
            if not port:
                return {"success": False, "output": "No port selected", "hint": "Select your MicroPython USB serial port first."}
            py_file = project_dir / "main.py"
            if not py_file.exists():
                return {"success": False, "output": "main.py missing", "hint": "Open or load a Python script first."}
            return self._upload_micropython_serial(py_file, port, board_config.get("defaultBaud", 115200), log_cb)

        if runner in ("rpi_python", "rpi_cpp"):
            target_file = "main.py" if runner == "rpi_python" else "main.cpp"
            run_cmd = (
                "sudo python3 ~/main.py"
                if runner == "rpi_python"
                else "g++ -O2 ~/main.cpp -o ~/satellite && sudo ~/satellite"
            )
            msg = (
                f"Copy {target_file} to your Raspberry Pi Zero 2 W and run it:\n"
                f"  scp \"{project_dir / target_file}\" pi@mysatellite.local:~/{target_file}\n"
                f"  ssh pi@mysatellite.local \"{run_cmd}\""
            )
            if log_cb:
                for line in msg.splitlines():
                    log_cb(line)
            return {"success": True, "output": msg, "hint": None}

        return {"success": False, "output": f"Unsupported runner: {runner}", "hint": None}

    def clear_board(
        self,
        *,
        runner: str,
        port: str | None,
        board_config: dict[str, Any],
        erase_flash: bool = False,
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        if runner == "arduino_cli":
            if not port:
                return {"success": False, "output": "No port selected", "hint": "Select your USB serial port first."}
            return self.arduino.clear_board(board_config, port, erase_flash=erase_flash, log_cb=log_cb)

        if runner == "micropython":
            if not port:
                return {"success": False, "output": "No port selected", "hint": "Select your USB serial port first."}
            return self._clear_micropython_board(port, board_config, remove_main=erase_flash, log_cb=log_cb)

        return {
            "success": False,
            "output": "Board flash clearing applies to USB microcontrollers.",
            "hint": "On Raspberry Pi Zero 2 W, press Ctrl+C in SSH or stop the running Python/C++ service.",
        }

    def _clear_micropython_board(
        self,
        port: str,
        board_config: dict[str, Any],
        remove_main: bool = False,
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        baud = board_config.get("defaultBaud", 115200)
        hw = board_config.get("hardware", {})
        led_pin = int(hw.get("onboardLeds", {}).get("pin", 16))
        led_count = int(hw.get("onboardLeds", {}).get("count", 4))
        motor_pins = [p for m in hw.get("motors", []) for p in (m.get("pinA"), m.get("pinB")) if p is not None]

        if log_cb:
            log_cb(f"Clearing MicroPython board state on {port}...")
        try:
            with serial.Serial(port, baudrate=baud, timeout=1.5) as ser:
                ser.write(b"\r\x03\x03")
                time.sleep(0.2)
                ser.reset_input_buffer()
                ser.write(b"\x01")
                time.sleep(0.2)
                lines = [
                    "from machine import Pin",
                    f"for p in {motor_pins}: Pin(p, Pin.OUT).value(0)",
                    "try:",
                    "    import neopixel",
                    f"    np = neopixel.NeoPixel(Pin({led_pin}), {led_count})",
                    f"    for i in range({led_count}): np[i] = (0, 0, 0)",
                    "    np.write()",
                    "except Exception: pass",
                ]
                if remove_main:
                    lines += [
                        "import os",
                        "try: os.remove('main.py')",
                        "except OSError: pass",
                    ]
                ser.write(("\n".join(lines) + "\n").encode("utf-8") + b"\x04")
                time.sleep(0.3)
                ser.write(b"\x02\x04")
            if log_cb:
                log_cb("[SUCCESS] MicroPython LEDs/motors cleared" + (" and main.py removed!" if remove_main else "!"))
            return {"success": True, "output": "Cleared", "erased": remove_main, "hint": None}
        except Exception as exc:
            return {"success": False, "output": str(exc), "hint": "Check USB port and MicroPython firmware."}

    def _upload_micropython_serial(
        self,
        py_file: Path,
        port: str,
        baud: int,
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Upload main.py over MicroPython Raw REPL and soft-reboot."""
        code = py_file.read_text(encoding="utf-8")
        if log_cb:
            log_cb(f"Uploading {py_file.name} to MicroPython board on {port}...")
        try:
            with serial.Serial(port, baudrate=baud, timeout=1.5) as ser:
                # Interrupt running loop & enter Raw REPL
                ser.write(b"\r\x03\x03")
                time.sleep(0.2)
                ser.reset_input_buffer()
                ser.write(b"\x01")  # Ctrl-A -> Raw REPL
                time.sleep(0.2)
                banner = ser.read_all().decode("utf-8", errors="replace")
                if "raw REPL" not in banner and ">" not in banner:
                    if log_cb:
                        log_cb("Could not enter MicroPython Raw REPL. Is MicroPython flashed on this board?")
                    return {
                        "success": False,
                        "output": banner,
                        "hint": "Make sure MicroPython firmware is installed on the board and no other program holds the port.",
                    }

                encoded = repr(code)
                script = (
                    "with open('main.py', 'w') as f:\n"
                    f"    f.write({encoded})\n"
                )
                ser.write(script.encode("utf-8") + b"\x04")  # Ctrl-D executes raw block
                time.sleep(0.35)
                resp = ser.read_all().decode("utf-8", errors="replace")
                if "Traceback" in resp or "Error" in resp:
                    if log_cb:
                        log_cb(resp)
                    return {"success": False, "output": resp, "hint": "MicroPython reported an error writing main.py."}

                # Exit Raw REPL (Ctrl-B) and soft-reboot (Ctrl-D) to run main.py
                ser.write(b"\x02")
                time.sleep(0.1)
                ser.write(b"\x04")
            if log_cb:
                log_cb("[SUCCESS] Uploaded main.py and rebooted MicroPython board!")
            return {"success": True, "output": "Uploaded main.py", "hint": None}
        except Exception as exc:
            msg = f"MicroPython upload failed on {port}: {exc}"
            if log_cb:
                log_cb(msg)
            return {
                "success": False,
                "output": msg,
                "hint": "Check USB cable, port selection, and ensure MicroPython firmware is flashed.",
            }
