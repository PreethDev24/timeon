#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m pip install -r requirements.txt
python3 -m PyInstaller --noconfirm --clean TimeOn.spec

rm -rf dist/dmg dist/release
mkdir -p dist/dmg dist/release
cp -R dist/TimeOn.app dist/dmg/
ln -s /Applications dist/dmg/Applications

hdiutil create -volname "TimeOn" -srcfolder dist/dmg -ov -format UDZO dist/release/TimeOn.dmg
echo "Built dist/release/TimeOn.dmg"
