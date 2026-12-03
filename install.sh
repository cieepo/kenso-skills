#!/usr/bin/env bash
# kenso-skills installer for macOS / Linux (alternative to the Claude Code plugin install).
# Usage:  curl -fsSL https://raw.githubusercontent.com/cieepo/kenso-skills/main/install.sh | bash
set -euo pipefail
REPO="cieepo/kenso-skills"
BRANCH="main"
DEST="$HOME/.claude/skills"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo
echo "  kenso-skills installer"
echo "  Downloading $REPO ..."
curl -fsSL "https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz" | tar -xz -C "$TMP"
SRC="$(find "$TMP" -maxdepth 1 -type d -name 'kenso-skills-*' | head -n 1)"
[ -d "$SRC/skills" ] || { echo "Download looks broken - try again."; exit 1; }
mkdir -p "$DEST"
count=0
for dir in "$SRC"/skills/*/; do
  name="$(basename "$dir")"
  rm -rf "${DEST:?}/$name"
  cp -R "$dir" "$DEST/$name"
  count=$((count + 1))
done
echo "  Installed $count skills into $DEST"
echo
echo "  Next: open Claude Code and type   /start"
echo
