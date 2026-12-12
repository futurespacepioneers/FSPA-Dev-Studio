# Extensible Board Configurations

FSPA Dev Studio intentionally scopes the IDE to vetted hardware configurations so students don't get lost in dozens of unrelated board settings.

## Adding a New Board Flavor

To support a new microcontroller or CubeSat revision in the future:

1. Duplicate `nulllab_maker_esp32.json` in `config/boards/` with a new unique filename (for example, `fspa_esp32_s3.json`).
2. Update `id`, `name`, `shortName`, `fqbn`, `corePackage`, and `boardManagerUrl`.
3. Update `usbSerial.vidPids`, `macPortHints`, and `driverDownloads` for that board's USB-to-Serial bridge (or native USB CDC).
4. Update `hardware` pin mappings (`onboardLeds`, `servos`, `motors`, `i2c`) and `vettedLibraries` (referencing IDs from `config/libraries.json`).
5. Restart FSPA Dev Studio (or click **Refresh Boards** in the Board & Drivers panel). The new board will appear in the board selector automatically.
