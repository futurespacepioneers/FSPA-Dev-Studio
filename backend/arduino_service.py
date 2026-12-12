"""Bridge to arduino-cli for isolated ESP32 core, pre-vetted libraries, compiling, and flashing."""

from __future__ import annotations

import json
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Any, Callable

import httpx

from .paths import get_arduino_data_dir, get_bin_dir


ARDUINO_CLI_VERSION = "1.1.1"
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class ArduinoService:
    """Manages arduino-cli discovery/bootstrapping, cores, libraries, compile, and upload."""

    def __init__(self, bin_dir: Path | None = None, data_dir: Path | None = None) -> None:
        self.bin_dir = bin_dir or get_bin_dir()
        self.data_dir = data_dir or get_arduino_data_dir()
        self.config_file = self.data_dir / "arduino-cli.yaml"

    def find_cli(self) -> Path | None:
        exe_name = "arduino-cli.exe" if sys.platform.startswith("win") else "arduino-cli"
        local_bin = self.bin_dir / exe_name
        if local_bin.exists():
            return local_bin

        system_bin = shutil.which("arduino-cli")
        if system_bin:
            return Path(system_bin)

        for candidate in (Path("/opt/homebrew/bin/arduino-cli"), Path("/usr/local/bin/arduino-cli")):
            if candidate.exists():
                return candidate
        return None

    def ensure_config(self, board_config: dict[str, Any]) -> Path:
        """Write an isolated arduino-cli.yaml scoped to the kit board manager URL."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        board_url = board_config.get(
            "boardManagerUrl",
            "https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json",
        )
        data_path = str(self.data_dir / "data").replace("\\", "/")
        downloads_path = str(self.data_dir / "downloads").replace("\\", "/")
        user_path = str(self.data_dir / "user").replace("\\", "/")

        yaml_text = (
            "board_manager:\n"
            "  additional_urls:\n"
            f"    - {board_url}\n"
            "directories:\n"
            f"  data: {data_path}\n"
            f"  downloads: {downloads_path}\n"
            f"  user: {user_path}\n"
            "library:\n"
            "  enable_unsafe_install: true\n"
        )
        self.config_file.write_text(yaml_text, encoding="utf-8")
        return self.config_file

    def _download_spec(self) -> tuple[str, str]:
        machine = platform.machine().lower()
        if sys.platform.startswith("win"):
            return (
                f"https://github.com/arduino/arduino-cli/releases/download/v{ARDUINO_CLI_VERSION}/"
                f"arduino-cli_{ARDUINO_CLI_VERSION}_Windows_64bit.zip",
                "zip",
            )
        if sys.platform == "darwin":
            arch = "macOS_ARM64" if ("arm" in machine or "aarch64" in machine) else "macOS_64bit"
            return (
                f"https://github.com/arduino/arduino-cli/releases/download/v{ARDUINO_CLI_VERSION}/"
                f"arduino-cli_{ARDUINO_CLI_VERSION}_{arch}.tar.gz",
                "tar.gz",
            )
        arch = "Linux_ARM64" if ("arm" in machine or "aarch64" in machine) else "Linux_64bit"
        return (
            f"https://github.com/arduino/arduino-cli/releases/download/v{ARDUINO_CLI_VERSION}/"
            f"arduino-cli_{ARDUINO_CLI_VERSION}_{arch}.tar.gz",
            "tar.gz",
        )

    def install_arduino_cli(self, log_cb: Callable[[str], None] | None = None) -> Path:
        existing = self.find_cli()
        if existing:
            return existing

        url, fmt = self._download_spec()
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        archive_path = self.bin_dir / f"arduino-cli.{fmt}"
        if log_cb:
            log_cb(f"Downloading Arduino CLI v{ARDUINO_CLI_VERSION}...")

        with httpx.stream("GET", url, follow_redirects=True, timeout=120.0) as resp:
            resp.raise_for_status()
            with archive_path.open("wb") as fh:
                for chunk in resp.iter_bytes():
                    fh.write(chunk)

        exe_name = "arduino-cli.exe" if sys.platform.startswith("win") else "arduino-cli"
        dest_exe = self.bin_dir / exe_name

        if fmt == "zip":
            with zipfile.ZipFile(archive_path, "r") as zf:
                for member in zf.namelist():
                    if member.endswith(exe_name):
                        dest_exe.write_bytes(zf.read(member))
                        break
        else:
            with tarfile.open(archive_path, "r:gz") as tf:
                for member in tf.getmembers():
                    if member.name.endswith(exe_name) and member.isfile():
                        extracted = tf.extractfile(member)
                        if extracted is not None:
                            dest_exe.write_bytes(extracted.read())
                            break

        archive_path.unlink(missing_ok=True)
        if not sys.platform.startswith("win") and dest_exe.exists():
            dest_exe.chmod(dest_exe.stat().st_mode | stat.S_IEXEC)

        if log_cb:
            log_cb(f"Arduino CLI ready at {dest_exe}")
        return dest_exe

    def _run_cli(
        self,
        args: list[str],
        board_config: dict[str, Any],
        log_cb: Callable[[str], None] | None = None,
    ) -> tuple[int, str]:
        cli = self.find_cli()
        if not cli:
            return 127, "arduino-cli is not installed yet."

        self.ensure_config(board_config)
        cmd = [str(cli), "--no-color", "--config-file", str(self.config_file), *args]
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        lines: list[str] = []
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = ANSI_ESCAPE_RE.sub("", raw.rstrip("\r\n"))
            lines.append(line)
            if log_cb:
                log_cb(line)
        code = proc.wait()
        return code, "\n".join(lines)

    def _effective_fqbn(self, board_config: dict[str, Any]) -> str:
        fqbn = board_config.get("fqbn", "esp32:esp32:esp32")
        opts = (board_config.get("uploadFqbnOptions") or "").strip()
        if opts and ":" in fqbn and len(fqbn.split(":")) == 3:
            return f"{fqbn}:{opts}"
        return fqbn

    def get_environment_status(
        self,
        board_config: dict[str, Any],
        vetted_libraries: list[dict[str, Any]],
    ) -> dict[str, Any]:
        cli = self.find_cli()
        core_pkg = board_config.get("corePackage", "esp32:esp32")
        core_installed = False
        core_version = None
        installed_libs: dict[str, str] = {}

        if cli:
            code, out = self._run_cli(["core", "list", "--format", "json"], board_config)
            if code == 0 and out.strip():
                try:
                    parsed = json.loads(out)
                    platforms = parsed.get("platforms", parsed) if isinstance(parsed, dict) else parsed
                    for item in platforms or []:
                        if item.get("id") == core_pkg:
                            core_installed = True
                            core_version = item.get("installed_version") or item.get("installed")
                except Exception:
                    pass

            code, out = self._run_cli(["lib", "list", "--format", "json"], board_config)
            if code == 0 and out.strip():
                try:
                    parsed = json.loads(out)
                    libs = parsed.get("installed_libraries", parsed) if isinstance(parsed, dict) else parsed
                    for entry in libs or []:
                        lib_obj = entry.get("library", entry)
                        name = lib_obj.get("name", "")
                        if name:
                            installed_libs[name.lower()] = lib_obj.get("version", "installed")
                except Exception:
                    pass

        libs_status = []
        for lib in vetted_libraries:
            cli_name = lib["arduinoCliName"].lower()
            disp_name = lib["displayName"].lower()
            ver = installed_libs.get(cli_name) or installed_libs.get(disp_name)
            libs_status.append({
                **lib,
                "installed": bool(ver),
                "installedVersion": ver,
            })

        return {
            "cliInstalled": cli is not None,
            "cliPath": str(cli) if cli else None,
            "corePackage": core_pkg,
            "coreInstalled": core_installed,
            "coreVersion": core_version,
            "libraries": libs_status,
            "installedLibraryNames": set(installed_libs.keys()),
        }

    def probe_connection(
        self,
        board_config: dict[str, Any],
        port: str | None,
        detected_ports: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Collect concrete verification proof for CLI, board core, USB port, and serial handshake."""
        import serial

        proof_lines: list[str] = []
        cli = self.find_cli()
        cli_version = None
        if cli:
            code, out = self._run_cli(["version"], board_config)
            if code == 0 and out.strip():
                cli_version = out.strip().splitlines()[0]
                proof_lines.append(f"[OK] {cli_version}")
        else:
            proof_lines.append("[PENDING] Arduino CLI will be installed when installing Board Core.")

        env = self.get_environment_status(board_config, [])
        if env["coreInstalled"]:
            proof_lines.append(f"[OK] Board core {env['corePackage']} installed (v{env['coreVersion'] or 'ready'})")
        else:
            proof_lines.append(f"[MISSING] Board core {env['corePackage']} is not installed yet.")

        port_info = next((p for p in detected_ports if p["device"] == port), None) if port else None
        port_opened = False
        if port:
            try:
                with serial.Serial(port=port, baudrate=board_config.get("defaultBaud", 115200), timeout=0.3) as ser:
                    port_opened = bool(ser.is_open)
                vid_pid = (
                    f" (VID:{port_info['vid']} PID:{port_info['pid']})"
                    if port_info and port_info.get("vid")
                    else ""
                )
                proof_lines.append(f"[OK] Serial handshake succeeded on {port}{vid_pid}")
            except Exception as exc:
                proof_lines.append(f"[ERROR] Could not open {port}: {exc}")
        else:
            proof_lines.append("[PENDING] No USB serial port selected yet.")

        return {
            "cliInstalled": env["cliInstalled"],
            "cliVersion": cli_version,
            "coreInstalled": env["coreInstalled"],
            "coreVersion": env["coreVersion"],
            "portSelected": bool(port),
            "portOpened": port_opened,
            "proofLines": proof_lines,
        }

    def install_core(self, board_config: dict[str, Any], log_cb: Callable[[str], None] | None = None) -> dict[str, Any]:
        if not self.find_cli():
            self.install_arduino_cli(log_cb=log_cb)

        core_pkg = board_config.get("corePackage", "esp32:esp32")
        if log_cb:
            log_cb("Updating ESP32 board index...")
        code, out = self._run_cli(["core", "update-index"], board_config, log_cb=log_cb)
        if code != 0:
            return {"success": False, "output": out, "hint": "Could not download ESP32 board index. Check internet connection."}

        if log_cb:
            log_cb(f"Installing {core_pkg} core (first install may take 1-3 minutes)...")
        code, out = self._run_cli(["core", "install", core_pkg], board_config, log_cb=log_cb)
        return {
            "success": code == 0,
            "output": out,
            "hint": None if code == 0 else "ESP32 board core installation failed. Check internet and disk space.",
        }

    def install_libraries(
        self,
        lib_names: list[str],
        board_config: dict[str, Any],
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        if not self.find_cli():
            self.install_arduino_cli(log_cb=log_cb)

        if log_cb:
            log_cb("Updating library index...")
        self._run_cli(["lib", "update-index"], board_config, log_cb=log_cb)

        results = []
        all_ok = True
        for name in lib_names:
            if log_cb:
                log_cb(f"Installing library: {name}...")
            code, out = self._run_cli(["lib", "install", name], board_config, log_cb=log_cb)
            if code != 0 and name == "ESP Async WebServer":
                if log_cb:
                    log_cb("Retrying with fallback name 'ESPAsyncWebServer'...")
                code, out = self._run_cli(["lib", "install", "ESPAsyncWebServer"], board_config, log_cb=log_cb)
            ok = code == 0
            all_ok = all_ok and ok
            results.append({"name": name, "success": ok, "output": out})

        return {"success": all_ok, "results": results}

    def compile_sketch(
        self,
        sketch_dir: Path,
        board_config: dict[str, Any],
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        fqbn = self._effective_fqbn(board_config)
        if log_cb:
            log_cb(f"Compiling {sketch_dir.name} for {board_config.get('shortName', fqbn)} ({fqbn})...")

        code, out = self._run_cli(["compile", "--fqbn", fqbn, str(sketch_dir)], board_config, log_cb=log_cb)
        hint = None
        if code != 0:
            if "No such file or directory" in out and ".h" in out:
                hint = "A required library header is missing. Check the Pre-Vetted Libraries tab and install missing libraries."
            elif "platform" in out.lower() and "not found" in out.lower():
                hint = "Board core is not installed yet. Open Board & Drivers and click 'Install Board Core'."
            else:
                hint = "Review the highlighted error line in the Output console above."

        return {"success": code == 0, "exitCode": code, "output": out, "hint": hint}

    def upload_sketch(
        self,
        sketch_dir: Path,
        port: str,
        board_config: dict[str, Any],
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        fqbn = self._effective_fqbn(board_config)
        if log_cb:
            log_cb(f"Uploading {sketch_dir.name} to {port} ({fqbn})...")

        code, out = self._run_cli(
            ["upload", "-p", port, "--fqbn", fqbn, str(sketch_dir)],
            board_config,
            log_cb=log_cb,
        )

        # Fallback retry at 115200 baud + DIO flash mode if high-speed serial dropped packets
        lower = out.lower()
        if code != 0 and board_config.get("fqbn") == "esp32:esp32:esp32" and (
            "unable to verify flash chip connection" in lower or "no more data to read" in lower
        ):
            safe_fqbn = "esp32:esp32:esp32:UploadSpeed=115200,FlashMode=dio"
            if log_cb:
                log_cb(f"Retrying upload with safe serial & flash settings ({safe_fqbn})...")
            self._run_cli(["compile", "--fqbn", safe_fqbn, str(sketch_dir)], board_config, log_cb=log_cb)
            code, out = self._run_cli(
                ["upload", "-p", port, "--fqbn", safe_fqbn, str(sketch_dir)],
                board_config,
                log_cb=log_cb,
            )
            lower = out.lower()

        hint = None
        if code != 0:
            if "failed to connect" in lower or "timed out waiting for packet header" in lower:
                hint = "Hold down the BOOT button on the Maker-ESP32 for 2 seconds when 'Connecting...' appears, then release."
            elif "unable to verify flash chip connection" in lower or "no more data to read" in lower:
                hint = "Serial upload lost sync. Try plugging directly into a USB port (avoid unpowered hubs) or using another data-capable USB cable."
            elif "permission denied" in lower or "resource busy" in lower or "access is denied" in lower:
                hint = "Port is busy or driver permission is missing. Check USB cable, CP210x driver, and close other serial apps."
            else:
                hint = "Make sure the correct USB serial port is selected and the Maker-ESP32 is connected with a data cable."

        return {"success": code == 0, "exitCode": code, "output": out, "hint": hint}

    def _find_esptool(self) -> Path | None:
        tools_root = self.data_dir / "data" / "packages" / "esp32" / "tools" / "esptool_py"
        exe_name = "esptool.exe" if sys.platform.startswith("win") else "esptool"
        if tools_root.exists():
            for candidate in sorted(tools_root.glob(f"*/{exe_name}"), reverse=True):
                if candidate.is_file():
                    return candidate
        found = shutil.which("esptool") or shutil.which("esptool.py")
        return Path(found) if found else None

    def _write_safe_idle_sketch(self, board_config: dict[str, Any]) -> Path:
        board_id = board_config.get("id", "esp32")
        sketch_name = f"safe_idle_{board_id}"
        sketch_dir = self.data_dir / "safe_idle" / sketch_name
        sketch_dir.mkdir(parents=True, exist_ok=True)
        ino_path = sketch_dir / f"{sketch_name}.ino"

        hw = board_config.get("hardware", {})
        motors = hw.get("motors", [])
        motor_pins = ", ".join(str(p) for m in motors for p in (m.get("pinA"), m.get("pinB")) if p is not None)
        led_cfg = hw.get("onboardLeds", {})
        led_pin = int(led_cfg.get("pin", 16))
        led_count = int(led_cfg.get("count", 4))

        is_esp32 = "esp32" in board_config.get("fqbn", "")
        if is_esp32:
            led_code = (
                f"void clearWs2812(int pin, int numLeds) {{\n"
                f"  if (!rmtInit(pin, RMT_TX_MODE, RMT_MEM_NUM_BLOCKS_1, 10000000)) return;\n"
                f"  rmt_data_t data[96];\n"
                f"  int total = numLeds * 24;\n"
                f"  if (total > 96) total = 96;\n"
                f"  for (int i = 0; i < total; i++) {{\n"
                f"    data[i].level0 = 1;\n"
                f"    data[i].duration0 = 4;\n"
                f"    data[i].level1 = 0;\n"
                f"    data[i].duration1 = 8;\n"
                f"  }}\n"
                f"  rmtWrite(pin, data, total, RMT_WAIT_FOR_EVER);\n"
                f"}}\n"
            )
            clear_led_call = f"  clearWs2812({led_pin}, {led_count});\n"
        else:
            led_code = ""
            clear_led_call = "  pinMode(LED_BUILTIN, OUTPUT);\n  digitalWrite(LED_BUILTIN, LOW);\n"

        pins_init = (
            f"  const int motorPins[] = {{{motor_pins}}};\n"
            f"  for (int p : motorPins) {{ pinMode(p, OUTPUT); digitalWrite(p, LOW); }}\n"
            if motor_pins
            else ""
        )

        ino_text = (
            "// FSPA Dev Studio Safe-Idle Hardware Reset Sketch\n"
            f"{led_code}\n"
            "void setup() {\n"
            "  Serial.begin(115200);\n"
            f"{pins_init}"
            f"{clear_led_call}"
            "  Serial.println(\"Board cleared & safe idle!\");\n"
            "}\n\n"
            "void loop() {\n"
            "  delay(1000);\n"
            "}\n"
        )
        ino_path.write_text(ino_text, encoding="utf-8")
        return sketch_dir

    def clear_board(
        self,
        board_config: dict[str, Any],
        port: str,
        erase_flash: bool = False,
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Turn off latched RGB LEDs/motors via Safe-Idle sketch and optionally erase flash."""
        sketch_dir = self._write_safe_idle_sketch(board_config)
        if log_cb:
            log_cb("Compiling Safe-Idle reset sketch (clears LEDs & halts motors)...")
        comp = self.compile_sketch(sketch_dir, board_config, log_cb=log_cb)
        if not comp["success"]:
            return comp

        if log_cb:
            log_cb(f"Flashing Safe-Idle state to {port}...")
        up = self.upload_sketch(sketch_dir, port, board_config, log_cb=log_cb)
        if not up["success"]:
            return up

        if not erase_flash:
            if log_cb:
                log_cb("[SUCCESS] Onboard LEDs cleared and motors halted!")
            return {"success": True, "output": up["output"], "hint": None, "erased": False}

        esptool_bin = self._find_esptool()
        if not esptool_bin:
            msg = "Safe-Idle ran (LEDs & motors cleared), but esptool was not found to erase flash."
            if log_cb:
                log_cb(msg)
            return {"success": False, "output": msg, "hint": "Ensure ESP32 Board Core is installed."}

        if log_cb:
            log_cb(f"Erasing ESP32 flash memory via {esptool_bin.name} (dumping previous program)...")
        cmd = [str(esptool_bin), "--chip", "esp32", "--port", port, "--baud", "115200", "erase-flash"]
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        lines: list[str] = []
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = ANSI_ESCAPE_RE.sub("", raw.rstrip("\r\n"))
            lines.append(line)
            if log_cb:
                log_cb(line)
        code = proc.wait()
        out = "\n".join(lines)
        if code == 0 and log_cb:
            log_cb("[SUCCESS] Board LEDs cleared and ESP32 flash completely erased!")
        return {
            "success": code == 0,
            "output": out,
            "erased": code == 0,
            "hint": None if code == 0 else "Could not erase flash. Hold BOOT button if connection timed out.",
        }
