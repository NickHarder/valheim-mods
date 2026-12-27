#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_DIR="$ROOT_DIR/.valheim-server"
MANAGED_DIR="$TARGET_DIR/valheim_server_Data/Managed"
FILELIST="$SCRIPT_DIR/managed_filelist.txt"

if command -v DepotDownloader >/dev/null 2>&1; then
  DD_BIN="$(command -v DepotDownloader)"
elif command -v depotdownloader >/dev/null 2>&1; then
  DD_BIN="$(command -v depotdownloader)"
else
  cat >&2 <<'EOF'
Error: DepotDownloader was not found in PATH.

Install DepotDownloader first:
  macOS (Homebrew):
    brew tap steamre/tools && brew install depotdownloader

  Linux / Windows:
    Download the latest release binary from https://github.com/SteamRE/DepotDownloader/releases
    and place DepotDownloader (or depotdownloader) on your PATH.
EOF
  exit 1
fi

if [[ ! -f "$FILELIST" ]]; then
  echo "Error: Missing filelist at $FILELIST" >&2
  exit 1
fi

mkdir -p "$TARGET_DIR"

# Note: -depot 896662 (Linux dedicated server depot) is mandatory on macOS because
# AppID 896660 has no macOS depot and DepotDownloader downloads 0 files without it.
"$DD_BIN" \
  -app 896660 \
  -depot 896662 \
  -filelist "$FILELIST" \
  -dir "$TARGET_DIR"

if [[ ! -f "$MANAGED_DIR/assembly_valheim.dll" ]]; then
  echo "Error: Expected Valheim 1.0 assembly not found at $MANAGED_DIR/assembly_valheim.dll" >&2
  exit 1
fi

echo ""
echo "Valheim 1.0 Managed DLLs fetched successfully."
echo "Run the following in your shell so both valheim-prop-hunt and valheim-ttt share this cache:"
echo ""
echo "export MANAGED_DIR=\"$MANAGED_DIR\""
