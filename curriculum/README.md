# FSPA CubeSat Lessons

Official lesson plans, multi-board / multi-language learning paths, and starter templates for **FSPA Dev Studio** ([futurespacepioneers/FSPA-Dev-Studio](https://github.com/futurespacepioneers/FSPA-Dev-Studio)).

## Supported Learning Paths

- **NULLLAB Maker-ESP32** — C++ (Arduino) & Python (MicroPython)
- **Raspberry Pi Pico W** — Python (MicroPython) & C++ (Arduino-Pico)
- **Raspberry Pi Zero 2 W / Zero W** — Python 3 & C++

All paths converge on the same **FSPA Wireless Satellite HTTP + WebSocket API** so the local Web Control Panel works identically across hardware and languages.

## Compatibility & Versioning

`manifest.json` declares:
- `curriculumVersion`: semantic version of this lesson pack
- `minAppVersion` / `maxAppVersion`: supported `FSPA Dev Studio` app versions

When `FSPA Dev Studio` checks this repository for lesson updates, it automatically verifies `minAppVersion` / `maxAppVersion` before applying updates.

## Licensing

- **Lesson plans & educational text:** [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)
- **Code templates & snippets:** [MIT License](./LICENSE)
