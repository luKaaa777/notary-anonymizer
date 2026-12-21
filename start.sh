#!/bin/sh
# Starts the app on Linux or macOS and opens the browser.
cd "$(dirname "$0")" || exit 1

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
  echo "Este necesar Python 3.12 sau mai nou."
  exit 1
fi
if [ ! -f .venv/gata ]; then
  echo "Prima pornire: se instalează componentele. Poate dura câteva minute."
  python3 -m venv .venv &&
    .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt &&
    touch .venv/gata || { echo "Instalarea nu a reușit."; exit 1; }
fi
exec .venv/bin/python -m app.main
