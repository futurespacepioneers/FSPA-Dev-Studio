#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON_BIN="${PYTHON_BIN:-}"
if [ -z "$PYTHON_BIN" ]; then
  if [ -x ".venv/bin/python" ]; then
    PYTHON_BIN=".venv/bin/python"
  else
    PYTHON_BIN="python3"
  fi
fi

# Generate icon.icns if needed
if [ ! -f "build/icon.icns" ]; then
  "$PYTHON_BIN" build/make_icon.py
  sips -s format icns build/icon.png --out build/icon.icns >/dev/null
fi
rm -rf build/icon.iconset

# Build .app bundle via PyInstaller
"$PYTHON_BIN" -m PyInstaller --clean --noconfirm build/fspa_dev_studio.spec

# Ad-hoc sign bundle so macOS handles local launches cleanly
codesign --force --deep --sign - "dist/FSPA Dev Studio.app" || true

# Package compressed .dmg with Applications drag-install link
DMG_STAGING="build/dmg_staging"
DMG_OUT="dist/FSPA-Dev-Studio-macOS.dmg"
rm -rf "$DMG_STAGING" "$DMG_OUT"
mkdir -p "$DMG_STAGING"
cp -R "dist/FSPA Dev Studio.app" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"

hdiutil create \
  -volname "FSPA Dev Studio" \
  -srcfolder "$DMG_STAGING" \
  -ov \
  -format UDZO \
  "$DMG_OUT"

rm -rf "$DMG_STAGING"

echo "Built macOS app bundle: dist/FSPA Dev Studio.app"
echo "Built macOS DMG installer: $DMG_OUT"
