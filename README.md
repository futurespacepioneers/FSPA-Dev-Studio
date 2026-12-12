# FSPA Dev Studio

A focused, kid-friendly CubeSat IDE for **Future Space Pioneers Academy** (Windows & macOS) designed around the **NULLLAB Maker-ESP32** kit.

## Key Features

- **Arduino-Inspired Desktop IDE**: Familiar Verify, Upload, Board/Port selectors, Output console, and 115200-baud Serial Monitor—without overwhelming settings.
- **Extensible Board Configuration**: Scoped initially to `NULLLAB Maker-ESP32` (`config/boards/nulllab_maker_esp32.json`). Add new boards by dropping JSON profiles into `config/boards/`.
- **Pre-Vetted Library Manager**: One-click installation for the exact kit libraries (`Adafruit NeoPixel`, `ESP32Servo`, `Adafruit BNO055`, `Adafruit Unified Sensor`, `WiFiManager`, `AsyncTCP`, `ESP Async WebServer`, `ArduinoJson`).
- **Guided 8-Lesson Tutorial & Progress Tracker**: Walks students from USB drivers and LED blink through servos, H-bridge motors, BNO055 IMU, Wi-Fi provisioning, and the Modular Satellite API, tracking completion locally with Markdown export.
- **Local Web Control Panel (Zero-Reflash UI)**: Edit `web/index.html`, `web/style.css`, and `web/app.js` inside the IDE and test live against `mysatellite.local` (or the ESP32's IP) over WebSockets + REST `/api/config` without rebuilding firmware.
- **Optional GitHub Sync**: Connect via Personal Access Token or GitHub OAuth Device Flow to back up sketches, web UI files, and progress reports.

## Running Locally (Development)

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Running Tests

```bash
.venv/bin/pytest -v
```

## Building Standalone Desktop Apps

- **macOS**: `bash build/build_mac.sh` -> `dist/FSPA Dev Studio.app`
- **Windows**: `pwsh build/build_win.ps1` -> `dist/FSPADevStudio/FSPADevStudio.exe`
