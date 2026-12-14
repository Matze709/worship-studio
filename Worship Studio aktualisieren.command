#!/bin/bash
set -e
cd "$(dirname "$0")"
if [ ! -d .git ]; then
  echo "Dieser Ordner wurde als ZIP heruntergeladen. Für automatische Updates ist eine Git-Arbeitskopie erforderlich."
  echo "Aktuellen ZIP-Quellcode herunterladen:"
  open 'https://github.com/Matze709/worship-studio/archive/refs/heads/feature/license-management.zip'
  read -r -p "Enter zum Schließen"
  exit 0
fi
if [ "$(git branch --show-current)" != feature/license-management ]; then
  echo "Bitte den Entwicklungsbranch feature/license-management verwenden."
  exit 1
fi
git pull --ff-only origin feature/license-management
if [ -x .venv-build/bin/python ]; then
  .venv-build/bin/python -m pip install -r requirements-build.txt
fi
echo "Aktualisierung abgeschlossen."
read -r -p "Enter zum Schließen"
