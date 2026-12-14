#!/bin/bash
set -euo pipefail
trap 'rc=$?; if [ "$rc" -ne 0 ]; then echo "Build fehlgeschlagen (Code $rc)."; read -r -p "Enter zum Schließen" || true; fi' EXIT
cd "$(dirname "$0")"
if [ ! -d .git ]; then
  echo "Bitte einmalig die authentifizierte Git-Arbeitskopie einrichten."
  exit 1
fi
if [ "$(git branch --show-current)" != feature/license-management ]; then
  echo "Falscher Branch."
  exit 1
fi
echo "Aktualisiere Quellcode ..."
git pull --ff-only origin feature/license-management
echo "Erstelle DMG ..."
bash packaging/build-mac-local.sh
echo "DMG erfolgreich erstellt. Sie liegt im Ordner release."
read -r -p "Enter zum Schließen" || true
