#!/usr/bin/env bash
# Publishes the GitHub release of a version tag with the MSI and its checksum (#240).
# Usage: publish.sh <tag> <version> <dir with *.msi>; needs gh with GH_TOKEN and GITHUB_REPOSITORY.
# A release made by hand for the tag (e.g. via "Draft a new release") is taken over: the files are
# attached (same names replaced), title and notes come from CHANGELOG.md, a draft is published.
set -euo pipefail

tag="$1"; version="$2"; dir="$3"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is not set}"

awk -v v="$version" '
  $0 ~ "^## \\[" v "\\]" { on = 1; next }
  on && /^## \[/ { exit }
  on && !/^\[[^]]*\]: / { print }
' CHANGELOG.md > notes.md
test -s notes.md || { echo "CHANGELOG.md hat keinen Text für $version." >&2; exit 1; }

shopt -s nullglob
msis=("$dir"/*.msi)
[ "${#msis[@]}" -ge 1 ] || { echo "Keine MSI in $dir." >&2; exit 1; }
(cd "$dir" && sha256sum *.msi > SHA256SUMS.txt)
files=("${msis[@]}" "$dir/SHA256SUMS.txt")

if gh release view "$tag" --repo "$repo" --json tagName > /dev/null 2>&1; then
  echo "Release $tag existiert bereits: Dateien anhängen, Titel und Text setzen, veröffentlichen."
  gh release upload "$tag" "${files[@]}" --repo "$repo" --clobber
  gh release edit "$tag" --repo "$repo" --verify-tag --title "RouteRide $version" --notes-file notes.md --draft=false
else
  gh release create "$tag" "${files[@]}" --repo "$repo" --verify-tag --title "RouteRide $version" --notes-file notes.md
fi
