#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "Apple Silicon Mac erforderlich"; exit 1; }
PYTHON="${PYTHON:-python3.12}"
"$PYTHON" -c 'import platform, tkinter; assert platform.machine()=="arm64"'
"$PYTHON" -m venv .venv-build
source .venv-build/bin/activate
python -m pip install -r requirements-build.txt
python packaging/prepare_branding.py
python -m unittest -v
VERSION=0.17.15
python -m PyInstaller --noconfirm --clean --windowed --onedir --name 'Worship Studio' --icon assets/WorshipStudio.icns --add-data 'assets/logo.png:assets' --add-data 'assets/template-efk-logo.png:assets' --add-data 'assets/template-weekly-logo.png:assets' --add-data 'assets/template-birthday.png:assets' --add-data 'assets/app-icon.png:assets' --add-data 'assets/mac-app-icon.png:assets' --target-arch arm64 --osx-bundle-identifier local.worshipstudio.prototype --collect-all keyring --collect-data certifi --collect-all cv2 --collect-all cv2_enumerate_cameras --collect-all pypdfium2 --collect-all pypdfium2_raw --collect-all ffpyplayer --hidden-import PIL.ImageTk app.py
APP='dist/Worship Studio.app'
cp assets/WorshipStudio.icns "$APP/Contents/Resources/WorshipStudio.icns"
PLIST="$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c 'Set :CFBundleIconFile WorshipStudio.icns' "$PLIST" || /usr/libexec/PlistBuddy -c 'Add :CFBundleIconFile string WorshipStudio.icns' "$PLIST"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c 'Add :NSCameraUsageDescription string Live-Kamera' "$PLIST"
/usr/libexec/PlistBuddy -c 'Add :NSAppleEventsUsageDescription string PowerPoint-Folien importieren' "$PLIST"
codesign --force --sign - "$APP"
codesign --verify --deep --strict "$APP"
lipo "$APP/Contents/MacOS/Worship Studio" -verify_arch arm64
mkdir -p release
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
ditto "$APP" "$STAGE/Worship Studio.app"
ln -s /Applications "$STAGE/Applications"
DMG="release/Worship-Studio-$VERSION-macOS-arm64.dmg"
hdiutil create -volname 'Worship Studio' -srcfolder "$STAGE" -ov -format UDZO "$DMG"
hdiutil verify "$DMG"
open release
