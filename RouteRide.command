#!/bin/sh
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)" || exit 1
export PATH="/opt/homebrew/opt/node@22/bin:/usr/local/opt/node@22/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ ! -x ".venv/bin/python" ]; then
  printf '%s\n' 'Die Python-Projektumgebung fehlt. Bitte zuerst docs/START.md befolgen.'
  printf '%s' 'Enter zum Schließen … '; read -r answer
  exit 1
fi
.venv/bin/python scripts/start.py --choose-trainer
result=$?
printf '%s' 'Enter zum Schließen … '; read -r answer
exit "$result"
