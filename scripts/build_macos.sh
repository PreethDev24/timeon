#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m pip install -r requirements.txt
python3 -m PyInstaller --noconfirm --clean TimeOn.spec

ARCH="$(uname -m)"
if [[ "$ARCH" == "arm64" ]]; then
  DMG_NAME="TimeOn.dmg"
else
  DMG_NAME="TimeOn-intel.dmg"
fi

rm -rf dist/dmg dist/release
mkdir -p dist/dmg dist/release
cp -R dist/TimeOn.app dist/dmg/
ln -s /Applications dist/dmg/Applications

hdiutil detach "/Volumes/TimeOn" -force >/dev/null 2>&1 || true

created=0
for attempt in 1 2 3 4 5; do
  if hdiutil create -volname "TimeOn" -srcfolder dist/dmg -ov -format UDZO "dist/release/${DMG_NAME}"; then
    created=1
    break
  fi
  echo "hdiutil create failed on attempt ${attempt}, retrying..."
  sleep 3
done

if [[ "$created" -ne 1 ]]; then
  echo "Could not create dist/release/${DMG_NAME}"
  exit 1
fi

echo "Built dist/release/${DMG_NAME} for ${ARCH}"
