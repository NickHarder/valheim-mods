#!/usr/bin/env bash
set -euo pipefail

# Fetch Valheim 1.0 Managed DLLs (Steam AppID 896660 / Depot 896662) into
# .valheim-server/valheim_server_Data/Managed using SteamRE DepotDownloader,
# or copy them from a local Steam Valheim installation / Managed directory.
#
# Usage:
#   ./scripts/fetch-valheim-managed.sh [LOCAL_VALHEIM_OR_MANAGED_DIR] [--force]
#
# Options:
#   --force, -f   Re-fetch or re-copy even if assembly_valheim.dll already exists.
#   --help, -h    Show this help message.
#
# Environment variables:
#   MANAGED_DIR              Optional local Managed directory to copy DLLs from.
#   DEPOTDOWNLOADER_VERSION  Optional DepotDownloader version pin (default: latest release, fallback: 3.4.0).
#   DEPOTDOWNLOADER_BIN      Optional path to an existing DepotDownloader binary.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
FILELIST="${SCRIPT_DIR}/managed_filelist.txt"
SERVER_DIR="${ROOT_DIR}/.valheim-server"
TARGET_DIR="${SERVER_DIR}/valheim_server_Data/Managed"
TOOLS_DIR="${ROOT_DIR}/.tools/depotdownloader"
DEPOTDOWNLOADER_VERSION_EXPLICIT=0
if [[ -n "${DEPOTDOWNLOADER_VERSION:-}" ]]; then
  DEPOTDOWNLOADER_VERSION_EXPLICIT=1
else
  DEPOTDOWNLOADER_VERSION="3.4.0"
fi

FORCE=0
SOURCE_ARG=""

usage() {
  sed -n '4,18p' "$0" | sed 's/^# \{0,1\}//'
}

for arg in "$@"; do
  case "$arg" in
    --force|-f)
      FORCE=1
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    -*)
      echo "Error: Unknown option: $arg" >&2
      usage >&2
      exit 2
      ;;
    *)
      if [[ -z "$SOURCE_ARG" ]]; then
        SOURCE_ARG="$arg"
      else
        echo "Error: Unexpected argument: $arg" >&2
        usage >&2
        exit 2
      fi
      ;;
  esac
done

resolve_managed_source() {
  local candidate="$1"
  if [[ -z "$candidate" ]]; then
    return 1
  fi
  if [[ -f "${candidate}/assembly_valheim.dll" ]]; then
    printf '%s\n' "$candidate"
    return 0
  fi
  if [[ -f "${candidate}/valheim_server_Data/Managed/assembly_valheim.dll" ]]; then
    printf '%s\n' "${candidate}/valheim_server_Data/Managed"
    return 0
  fi
  if [[ -f "${candidate}/valheim_Data/Managed/assembly_valheim.dll" ]]; then
    printf '%s\n' "${candidate}/valheim_Data/Managed"
    return 0
  fi
  if [[ -f "${candidate}/Contents/Resources/Data/Managed/assembly_valheim.dll" ]]; then
    printf '%s\n' "${candidate}/Contents/Resources/Data/Managed"
    return 0
  fi
  if [[ -f "${candidate}/Valheim.app/Contents/Resources/Data/Managed/assembly_valheim.dll" ]]; then
    printf '%s\n' "${candidate}/Valheim.app/Contents/Resources/Data/Managed"
    return 0
  fi
  return 1
}

if [[ "$FORCE" -eq 0 && -f "${TARGET_DIR}/assembly_valheim.dll" ]]; then
  DLL_COUNT="$(find "$TARGET_DIR" -maxdepth 1 -type f -name '*.dll' | wc -l | tr -d '[:space:]')"
  echo "Valheim 1.0 Managed DLLs already present at ${TARGET_DIR} (${DLL_COUNT} DLLs). Pass --force to refresh."
  echo "export MANAGED_DIR=\"${TARGET_DIR}\""
  exit 0
fi

mkdir -p "$TARGET_DIR"
TARGET_DIR_REAL="$(cd "$TARGET_DIR" && pwd)"

# 1. Copy from explicit local path argument (or a distinct MANAGED_DIR env var).
COPY_SRC=""
if [[ -n "$SOURCE_ARG" ]]; then
  if ! RESOLVED_SRC="$(resolve_managed_source "$SOURCE_ARG")"; then
    echo "Error: Could not find assembly_valheim.dll under '${SOURCE_ARG}'." >&2
    echo "Expected a Managed/ directory, Steam Valheim install folder, or Valheim.app bundle." >&2
    exit 1
  fi
  RESOLVED_SRC_REAL="$(cd "$RESOLVED_SRC" && pwd)"
  if [[ "$RESOLVED_SRC_REAL" == "$TARGET_DIR_REAL" ]]; then
    echo "Source path already resolves to ${TARGET_DIR_REAL}; nothing to copy."
  else
    COPY_SRC="$RESOLVED_SRC_REAL"
  fi
elif [[ -n "${MANAGED_DIR:-}" ]]; then
  if RESOLVED_SRC="$(resolve_managed_source "${MANAGED_DIR}")"; then
    RESOLVED_SRC_REAL="$(cd "$RESOLVED_SRC" && pwd)"
    if [[ "$RESOLVED_SRC_REAL" != "$TARGET_DIR_REAL" ]]; then
      COPY_SRC="$RESOLVED_SRC_REAL"
    fi
  fi
fi

if [[ -n "$COPY_SRC" ]]; then
  echo "Copying Valheim Managed DLLs from ${COPY_SRC} -> ${TARGET_DIR_REAL}..."
  cp -f "${COPY_SRC}"/*.dll "${TARGET_DIR_REAL}/"
else
  # 2. Download anonymously via SteamRE DepotDownloader (AppID 896660 / Depot 896662).
  if [[ ! -f "$FILELIST" ]]; then
    echo "Error: Missing filelist at ${FILELIST}" >&2
    exit 1
  fi

  cached_dd_is_compatible() {
    local marker="${TOOLS_DIR}/.dd_version"
    [[ -f "$marker" ]] || return 1
    local cached_ver
    cached_ver="$(tr -d '[:space:]' < "$marker")"
    if [[ "$DEPOTDOWNLOADER_VERSION_EXPLICIT" -eq 1 ]]; then
      [[ "$cached_ver" == "${DEPOTDOWNLOADER_VERSION}" ]]
    else
      [[ "$cached_ver" =~ ^([3-9]|[1-9][0-9]+)\. ]]
    fi
  }

  resolve_depotdownloader_release() {
    local asset="$1"
    local fallback_ver="${DEPOTDOWNLOADER_VERSION}"
    local fallback_url="https://github.com/SteamRE/DepotDownloader/releases/download/DepotDownloader_${fallback_ver}/${asset}"

    RESOLVED_URL="$fallback_url"
    RESOLVED_VERSION="$fallback_ver"

    if [[ "$DEPOTDOWNLOADER_VERSION_EXPLICIT" -eq 1 ]]; then
      return 0
    fi

    if ! command -v python3 >/dev/null 2>&1; then
      return 0
    fi

    local curl_args=(-fsSL -H "Accept: application/vnd.github+json")
    if [[ -n "${GITHUB_TOKEN:-}" ]]; then
      curl_args+=(-H "Authorization: Bearer ${GITHUB_TOKEN}")
    fi

    local api_json=""
    if api_json="$(curl "${curl_args[@]}" "https://api.github.com/repos/SteamRE/DepotDownloader/releases/latest" 2>/dev/null)"; then
      local parsed=""
      if parsed="$(printf '%s' "$api_json" | python3 - "$asset" <<'PY' 2>/dev/null
import json, re, sys
asset = sys.argv[1]
data = json.load(sys.stdin)
tag = str(data.get("tag_name", "")).strip()
ver = re.sub(r"^(?:DepotDownloader_|v)", "", tag)
url = ""
for a in data.get("assets", []):
    if a.get("name") == asset:
        url = str(a.get("browser_download_url", "")).strip()
        break
if url:
    print(ver or "3.4.0")
    print(url)
PY
)"; then
        local latest_ver latest_url
        latest_ver="$(printf '%s\n' "$parsed" | sed -n '1p')"
        latest_url="$(printf '%s\n' "$parsed" | sed -n '2p')"
        if [[ -n "$latest_url" ]]; then
          RESOLVED_VERSION="${latest_ver:-$fallback_ver}"
          RESOLVED_URL="$latest_url"
        fi
      fi
    fi
  }

  DD_CMD=()
  if [[ -n "${DEPOTDOWNLOADER_BIN:-}" && -x "${DEPOTDOWNLOADER_BIN}" ]]; then
    DD_CMD=("${DEPOTDOWNLOADER_BIN}")
  elif command -v DepotDownloader >/dev/null 2>&1; then
    DD_CMD=("$(command -v DepotDownloader)")
  elif command -v depotdownloader >/dev/null 2>&1; then
    DD_CMD=("$(command -v depotdownloader)")
  elif [[ -x "${TOOLS_DIR}/DepotDownloader" ]] && cached_dd_is_compatible; then
    DD_CMD=("${TOOLS_DIR}/DepotDownloader")
  elif [[ -f "${TOOLS_DIR}/DepotDownloader.dll" ]] && command -v dotnet >/dev/null 2>&1 && cached_dd_is_compatible; then
    DD_CMD=(dotnet "${TOOLS_DIR}/DepotDownloader.dll")
  else
    OS_RAW="$(uname -s)"
    ARCH_RAW="$(uname -m)"
    case "${OS_RAW}:${ARCH_RAW}" in
      Linux:x86_64|Linux:amd64)   ASSET="DepotDownloader-linux-x64.zip" ;;
      Linux:aarch64|Linux:arm64)  ASSET="DepotDownloader-linux-arm64.zip" ;;
      Darwin:x86_64)              ASSET="DepotDownloader-macos-x64.zip" ;;
      Darwin:arm64)               ASSET="DepotDownloader-macos-arm64.zip" ;;
      *)                          ASSET="DepotDownloader-framework.zip" ;;
    esac

    if [[ -e "${TOOLS_DIR}/DepotDownloader" || -e "${TOOLS_DIR}/DepotDownloader.dll" ]]; then
      echo "Refreshing cached DepotDownloader in ${TOOLS_DIR} (missing or incompatible 3.x version marker)..."
    fi

    FALLBACK_URL="https://github.com/SteamRE/DepotDownloader/releases/download/DepotDownloader_${DEPOTDOWNLOADER_VERSION}/${ASSET}"
    resolve_depotdownloader_release "$ASSET"
    URL="$RESOLVED_URL"
    TMP_ZIP="$(mktemp "${TMPDIR:-/tmp}/depotdownloader.XXXXXX.zip")"
    trap 'rm -f "$TMP_ZIP"' EXIT

    echo "DepotDownloader not found on PATH; downloading v${RESOLVED_VERSION} (${ASSET}) into ${TOOLS_DIR}..."
    rm -rf "$TOOLS_DIR"
    mkdir -p "$TOOLS_DIR"
    if ! curl -fsSL -o "$TMP_ZIP" "$URL"; then
      if [[ "$URL" != "$FALLBACK_URL" ]]; then
        echo "Latest release download failed; falling back to v${DEPOTDOWNLOADER_VERSION} (${ASSET})..." >&2
        RESOLVED_VERSION="${DEPOTDOWNLOADER_VERSION}"
        curl -fsSL -o "$TMP_ZIP" "$FALLBACK_URL"
      else
        exit 1
      fi
    fi
    unzip -qo "$TMP_ZIP" -d "$TOOLS_DIR"
    rm -f "$TMP_ZIP"
    trap - EXIT

    printf '%s\n' "${RESOLVED_VERSION}" > "${TOOLS_DIR}/.dd_version"

    if [[ -f "${TOOLS_DIR}/DepotDownloader" ]]; then
      chmod +x "${TOOLS_DIR}/DepotDownloader"
      if command -v xattr >/dev/null 2>&1; then
        xattr -d com.apple.quarantine "${TOOLS_DIR}/DepotDownloader" 2>/dev/null || true
      fi
      DD_CMD=("${TOOLS_DIR}/DepotDownloader")
    elif [[ -f "${TOOLS_DIR}/DepotDownloader.dll" ]] && command -v dotnet >/dev/null 2>&1; then
      DD_CMD=(dotnet "${TOOLS_DIR}/DepotDownloader.dll")
    else
      echo "Error: DepotDownloader executable not found in ${TOOLS_DIR} after extraction." >&2
      exit 1
    fi
  fi

  # Note: -depot 896662 (Linux dedicated server depot) is mandatory on macOS because
  # AppID 896660 has no macOS server depot and DepotDownloader downloads 0 files without it.
  echo "Downloading Valheim 1.0 Managed DLLs (AppID 896660 / Depot 896662) into ${SERVER_DIR}..."
  "${DD_CMD[@]}" \
    -app 896660 \
    -depot 896662 \
    -filelist "$FILELIST" \
    -dir "$SERVER_DIR"
fi

if [[ ! -f "${TARGET_DIR}/assembly_valheim.dll" ]]; then
  echo "Error: Expected Valheim 1.0 assembly not found at ${TARGET_DIR}/assembly_valheim.dll" >&2
  exit 1
fi

DLL_COUNT="$(find "$TARGET_DIR" -maxdepth 1 -type f -name '*.dll' | wc -l | tr -d '[:space:]')"
echo ""
echo "Valheim 1.0 Managed DLLs ready at ${TARGET_DIR} (${DLL_COUNT} DLLs)."
echo "Both valheim-prop-hunt and valheim-ttt automatically share this cache, or export:"
echo ""
echo "export MANAGED_DIR=\"${TARGET_DIR}\""
