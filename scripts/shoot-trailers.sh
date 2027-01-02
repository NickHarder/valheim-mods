#!/usr/bin/env bash
set -euo pipefail

# Automated & Interactive Valheim 1.0 Trailer Capture Launcher (macOS arm64 / Doorstop)
# Builds & stages tools/ValheimTrailerDirector into .valheim-macos-profile/BepInEx/plugins/
# and launches ValheimModded.app cleanly without ever modifying vanilla Steam Valheim.app.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

PROFILE_DIR="${PROFILE_DIR:-${ROOT_DIR}/.valheim-macos-profile}"
MANAGED_DIR="${MANAGED_DIR:-${ROOT_DIR}/.valheim-server/valheim_server_Data/Managed}"
DIRECTOR_DIR="${ROOT_DIR}/tools/ValheimTrailerDirector"
DIRECTOR_CSPROJ="${DIRECTOR_DIR}/ValheimTrailerDirector.csproj"
DIRECTOR_DLL="${DIRECTOR_DIR}/bin/Release/net48/ValheimTrailerDirector.dll"
PLUGIN_STAGE_DIR="${PROFILE_DIR}/BepInEx/plugins/ValheimTrailerDirector"
PLUGIN_STAGE_DLL="${PLUGIN_STAGE_DIR}/ValheimTrailerDirector.dll"

OUT_DIR="${VALHEIM_TRAILER_OUT_DIR:-${ROOT_DIR}/trailers/public/takes}"
AUDIO_DIR="${VALHEIM_TRAILER_AUDIO_DIR:-${ROOT_DIR}/trailers/public/real-audio}"
RAW_DIR="${VALHEIM_TRAILER_RAW_DIR:-${ROOT_DIR}/trailers/raw-takes}"
ANIM_OUT_DIR="${VALHEIM_TRAILER_ANIM_OUT_DIR:-/Users/nharder/.gemini/antigravity-cli/brain/51749724-5de4-483b-ab28-87a4518f9adb/scratch/anim_strips}"

STEAM_APP_ID="892970"

log() {
  printf '[shoot-trailers] %s\n' "$*"
}

warn() {
  printf '[shoot-trailers][WARN] %s\n' "$*" >&2
}

die() {
  printf '[shoot-trailers][ERROR] %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Valheim Trailer Director — Automated & Interactive Trailer Capture CLI

Usage:
  ./scripts/shoot-trailers.sh --smoke [--no-build]
      Build & stage ValheimTrailerDirector, capture 5s music_test.wav + 4s smoke.mp4
      in isolated local stage world (TTT_PartyTrailerStage), then quit and unstage plugin.

  ./scripts/shoot-trailers.sh --all [--no-build]
      Run the full automated 3-music-stem + 16-gameplay-take slate, write manifest.json,
      then quit and unstage plugin cleanly.

  ./scripts/shoot-trailers.sh --filter <ids> [--no-build]
      Re-shoot specific comma-separated take/stem IDs (e.g. "ph_morph,flood_drakkar"),
      then quit and unstage plugin cleanly.

  ./scripts/shoot-trailers.sh --co-direct [--no-build]
      Keep ValheimTrailerDirector staged and launch into TTT_PartyTrailerStage for live
      interactive co-directing:
        [F10] Toggle recording -> trailers/raw-takes/codirect_NN.mp4
        [F11] Toggle HUD-less smooth cinema camera
        [F12] Advance & stage next preset scene

  ./scripts/shoot-trailers.sh --verify-animations [--anim-only 1,2,3,4,5] [--no-build]
      Silently (AudioListener.volume=0) launch Valheim 1.0, capture 3-keyframe animation
      strips (anim_01_{a,b,c}.png .. anim_10_{a,b,c}.png) + anim_manifest.json, unstage
      ValheimTrailerDirector via cleanup trap, verify log cleanliness, and stitch horizontal
      comparison strips + contact sheet via scripts/stitch-anim-strips.py.

  ./scripts/shoot-trailers.sh --unstage
      Cleanly remove ValheimTrailerDirector from .valheim-macos-profile/BepInEx/plugins/.

  ./scripts/shoot-trailers.sh --help
      Show this help message.
EOF
}

find_doorstop_dylib() {
  local profile="$1"
  local candidates=(
    "${profile}/libdoorstop.dylib"
    "${profile}/doorstop_libs/libdoorstop.dylib"
    "${profile}/doorstop_libs/libdoorstop_arm64.dylib"
    "${profile}/doorstop_libs/libdoorstop_universal.dylib"
    "${profile}/doorstop_libs/libdoorstop_x64.dylib"
  )
  local c
  for c in "${candidates[@]}"; do
    if [[ -f "$c" ]]; then
      printf '%s\n' "$c"
      return 0
    fi
  done
  local found
  found="$(find "${profile}" -maxdepth 3 -type f -name 'libdoorstop*.dylib' 2>/dev/null | head -n 1 || true)"
  if [[ -n "$found" ]]; then
    printf '%s\n' "$found"
    return 0
  fi
  return 1
}

detect_archs() {
  local bin="$1"
  if [[ ! -f "$bin" ]]; then
    printf ''
    return 0
  fi
  if command -v lipo >/dev/null 2>&1; then
    local out
    out="$(lipo -archs "$bin" 2>/dev/null || true)"
    if [[ -n "$out" ]]; then
      printf '%s' "$out"
      return 0
    fi
  fi
  file -b "$bin" 2>/dev/null || true
}

unstage_director() {
  if [[ -d "${PLUGIN_STAGE_DIR}" ]]; then
    rm -rf "${PLUGIN_STAGE_DIR}"
    log "Unstaged ValheimTrailerDirector plugin cleanly (${PLUGIN_STAGE_DIR})."
  fi
}

build_director() {
  if [[ ! -f "${MANAGED_DIR}/assembly_valheim.dll" ]]; then
    die "Valheim 1.0 Managed DLLs missing at '${MANAGED_DIR}'. Run './scripts/party-mods.sh setup' first."
  fi
  if [[ ! -f "${DIRECTOR_CSPROJ}" ]]; then
    die "ValheimTrailerDirector.csproj not found at '${DIRECTOR_CSPROJ}'."
  fi

  local assets_file="${DIRECTOR_DIR}/obj/project.assets.json"
  if [[ ! -f "${assets_file}" ]]; then
    log "Restoring NuGet packages for ValheimTrailerDirector..."
    MANAGED_DIR="${MANAGED_DIR}" dotnet restore "${DIRECTOR_CSPROJ}" \
      --disable-build-servers -p:ManagedDir="${MANAGED_DIR}" -v:minimal
  fi

  log "Building ValheimTrailerDirector (Release)..."
  MANAGED_DIR="${MANAGED_DIR}" dotnet build "${DIRECTOR_CSPROJ}" -c Release \
    --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false \
    -p:ManagedDir="${MANAGED_DIR}" -v:minimal

  if [[ ! -f "${DIRECTOR_DLL}" ]]; then
    die "Build completed but '${DIRECTOR_DLL}' was not produced."
  fi
}

stage_director() {
  if [[ ! -f "${DIRECTOR_DLL}" ]]; then
    die "ValheimTrailerDirector.dll not found at '${DIRECTOR_DLL}'. Omit --no-build to build first."
  fi

  mkdir -p "${PLUGIN_STAGE_DIR}"
  cp -f "${DIRECTOR_DLL}" "${PLUGIN_STAGE_DLL}"

  if command -v xattr >/dev/null 2>&1; then
    xattr -crs "${PLUGIN_STAGE_DIR}" 2>/dev/null || true
  fi

  log "Staged ValheimTrailerDirector -> ${PLUGIN_STAGE_DLL}"
}

ensure_steam_running() {
  if pgrep -xq "steam_osx" 2>/dev/null || pgrep -f "Steam.app/Contents/MacOS/steam_osx" >/dev/null 2>&1; then
    log "Steam client is running."
    return 0
  fi

  if [[ -d "/Applications/Steam.app" ]]; then
    log "Steam is not running — starting Steam.app..."
    open -a Steam || true
    local waited=0
    while [[ $waited -lt 15 ]]; do
      if pgrep -xq "steam_osx" 2>/dev/null || pgrep -f "Steam.app/Contents/MacOS/steam_osx" >/dev/null 2>&1; then
        log "Steam started (after ${waited}s)."
        sleep 2
        return 0
      fi
      sleep 1
      waited=$((waited + 1))
    done
  fi

  warn "Steam does not appear to be running. If SteamAPI fails to initialize, start Steam first."
}

find_pillow_python() {
  local candidates=(
    "python3"
    "/usr/local/bin/python3-intel64"
    "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3-intel64"
    "/usr/local/bin/python3"
    "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3"
    "/opt/homebrew/bin/python3"
  )
  local py
  for py in "${candidates[@]}"; do
    if command -v "${py}" >/dev/null 2>&1 || [[ -x "${py}" ]]; then
      if "${py}" -c "from PIL import Image, ImageDraw" >/dev/null 2>&1; then
        printf '%s\n' "${py}"
        return 0
      fi
    fi
  done
  return 1
}

main() {
  local mode=""
  local filter_value=""
  local anim_only_value="${VALHEIM_TRAILER_ANIM_ONLY:-}"
  local no_build=0

  if [[ $# -eq 0 ]]; then
    usage
    exit 1
  fi

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --smoke)
        mode="smoke"
        filter_value="smoke"
        shift
        ;;
      --all)
        mode="all"
        filter_value="all"
        shift
        ;;
      --filter)
        [[ $# -ge 2 ]] || die "--filter requires a comma-separated list of take/stem IDs."
        mode="filter"
        filter_value="$2"
        shift 2
        ;;
      --co-direct)
        mode="co-direct"
        shift
        ;;
      --verify-gamemodes)
        mode="verify-gamemodes"
        filter_value="verify-gamemodes"
        shift
        ;;
      --verify-animations)
        mode="verify-animations"
        filter_value="verify-animations"
        shift
        ;;
      --anim-only)
        [[ $# -ge 2 ]] || die "--anim-only requires a comma-separated list of sequence indices or slugs (e.g. '1,2,3,4,5')."
        anim_only_value="$2"
        if [[ -z "${mode}" ]]; then
          mode="verify-animations"
          filter_value="verify-animations"
        fi
        shift 2
        ;;
      --screenshots)
        mode="screenshots"
        filter_value="${VALHEIM_TRAILER_FILTER:-all}"
        shift
        ;;
      --shots)
        [[ $# -ge 2 ]] || die "--shots requires a comma-separated list of shot numbers/tags (e.g. '2,5,7,8,10,11')."
        mode="screenshots"
        filter_value="$2"
        shift 2
        ;;
      --unstage)
        unstage_director
        exit 0
        ;;
      --no-build)
        no_build=1
        shift
        ;;
      -h|--help|help)
        usage
        exit 0
        ;;
      *)
        die "Unknown argument: $1 (use --help for usage)."
        ;;
    esac
  done

  if [[ -z "${mode}" ]]; then
    die "Specify one of: --smoke, --all, --filter <ids>, --verify-gamemodes, --verify-animations [--anim-only <ids>], --screenshots, --shots <ids>, --co-direct, or --unstage."
  fi

  local overlay_bin="${PROFILE_DIR}/ValheimModded.app/Contents/MacOS/Valheim"
  local preloader_dll="${PROFILE_DIR}/BepInEx/core/BepInEx.Preloader.dll"
  local log_file="${PROFILE_DIR}/BepInEx/LogOutput.log"

  if [[ ! -x "${overlay_bin}" || ! -f "${preloader_dll}" ]]; then
    die "Modded macOS profile incomplete at '${PROFILE_DIR}'. Run './scripts/party-mods.sh launch-macos --mod all --dry-run' or '--refresh' first."
  fi

  local doorstop_dylib
  doorstop_dylib="$(find_doorstop_dylib "${PROFILE_DIR}" || true)"
  if [[ -z "${doorstop_dylib}" || ! -f "${doorstop_dylib}" ]]; then
    die "Doorstop dylib not found inside '${PROFILE_DIR}'."
  fi
  local doorstop_dir
  doorstop_dir="$(dirname "${doorstop_dylib}")"
  local doorstop_archs
  doorstop_archs="$(detect_archs "${doorstop_dylib}")"

  if [[ "${no_build}" -eq 0 ]]; then
    build_director
  fi

  # Register cleanup trap ONLY for automated shoots (co-direct keeps plugin staged!).
  if [[ "${mode}" != "co-direct" ]]; then
    trap unstage_director EXIT INT TERM
  fi

  stage_director
  ensure_steam_running

  # Ensure overlay binary is ad-hoc signed with disable-library-validation so macOS
  # permits loading Iron Gate's signed Frameworks/UnityPlayer.dylib + Doorstop dylib.
  local ent_plist="${PROFILE_DIR}/cache/overlay.entitlements.plist"
  mkdir -p "${PROFILE_DIR}/cache"
  cat > "${ent_plist}" <<'ENTEOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>com.apple.security.cs.allow-jit</key><true/>
  <key>com.apple.security.cs.allow-unsigned-executable-memory</key><true/>
  <key>com.apple.security.cs.allow-dyld-environment-variables</key><true/>
  <key>com.apple.security.cs.disable-library-validation</key><true/>
</dict>
</plist>
ENTEOF
  cp -f "${overlay_bin}" "${PROFILE_DIR}/cache/.valheim_ent.tmp"
  codesign --force --sign - --entitlements "${ent_plist}" "${PROFILE_DIR}/cache/.valheim_ent.tmp" >/dev/null 2>&1 || true
  mv -f "${PROFILE_DIR}/cache/.valheim_ent.tmp" "${overlay_bin}"
  chmod +x "${overlay_bin}"

  mkdir -p "${OUT_DIR}" "${AUDIO_DIR}" "${RAW_DIR}"
  if [[ "${mode}" == "verify-animations" ]]; then
    mkdir -p "${ANIM_OUT_DIR}"
  fi

  local corlib_override_dir=""
  if [[ -d "${PROFILE_DIR}/unstripped_corlib" ]]; then
    corlib_override_dir="${PROFILE_DIR}/unstripped_corlib"
  fi

  export DOORSTOP_ENABLE="TRUE"
  export DOORSTOP_ENABLED="1"
  export DOORSTOP_INVOKE_DLL_PATH="${preloader_dll}"
  export DOORSTOP_TARGET_ASSEMBLY="${preloader_dll}"
  export DOORSTOP_CORLIB_OVERRIDE_PATH="${corlib_override_dir}"
  export DOORSTOP_MONO_DLL_SEARCH_PATH_OVERRIDE="${corlib_override_dir}"
  export DYLD_INSERT_LIBRARIES="${doorstop_dylib}"
  export DYLD_LIBRARY_PATH="${doorstop_dir}${DYLD_LIBRARY_PATH:+:${DYLD_LIBRARY_PATH}}"
  export SteamAppId="${STEAM_APP_ID}"
  export SteamGameId="${STEAM_APP_ID}"
  printf '%s\n' "${STEAM_APP_ID}" > "${PROFILE_DIR}/steam_appid.txt"

  export VALHEIM_TRAILER_OUT_DIR="${OUT_DIR}"
  export VALHEIM_TRAILER_AUDIO_DIR="${AUDIO_DIR}"
  export VALHEIM_TRAILER_RAW_DIR="${RAW_DIR}"
  export VALHEIM_TRAILER_ANIM_OUT_DIR="${ANIM_OUT_DIR}"
  export VALHEIM_TRAILER_ANIM_ONLY="${anim_only_value}"

  if [[ "${mode}" == "co-direct" ]]; then
    export VALHEIM_TRAILER_AUTOSHOOT="0"
    export VALHEIM_TRAILER_CODIRECT="1"
    export VALHEIM_TRAILER_VERIFY_GAMEMODES="0"
    export VALHEIM_TRAILER_VERIFY_ANIMATIONS="0"
    export VALHEIM_TRAILER_SCREENSHOTS="0"
    export VALHEIM_TRAILER_FILTER="all"
  elif [[ "${mode}" == "verify-gamemodes" ]]; then
    export VALHEIM_TRAILER_AUTOSHOOT="0"
    export VALHEIM_TRAILER_CODIRECT="0"
    export VALHEIM_TRAILER_VERIFY_GAMEMODES="1"
    export VALHEIM_TRAILER_VERIFY_ANIMATIONS="0"
    export VALHEIM_TRAILER_SCREENSHOTS="0"
    export VALHEIM_TRAILER_FILTER="verify-gamemodes"
  elif [[ "${mode}" == "verify-animations" ]]; then
    export VALHEIM_TRAILER_AUTOSHOOT="0"
    export VALHEIM_TRAILER_CODIRECT="0"
    export VALHEIM_TRAILER_VERIFY_GAMEMODES="0"
    export VALHEIM_TRAILER_VERIFY_ANIMATIONS="1"
    export VALHEIM_TRAILER_SCREENSHOTS="0"
    export VALHEIM_TRAILER_FILTER="verify-animations"
  elif [[ "${mode}" == "screenshots" ]]; then
    export VALHEIM_TRAILER_AUTOSHOOT="0"
    export VALHEIM_TRAILER_CODIRECT="0"
    export VALHEIM_TRAILER_VERIFY_GAMEMODES="0"
    export VALHEIM_TRAILER_VERIFY_ANIMATIONS="0"
    export VALHEIM_TRAILER_SCREENSHOTS="1"
    export VALHEIM_TRAILER_FILTER="${filter_value:-all}"
  else
    export VALHEIM_TRAILER_AUTOSHOOT="1"
    export VALHEIM_TRAILER_CODIRECT="0"
    export VALHEIM_TRAILER_VERIFY_GAMEMODES="0"
    export VALHEIM_TRAILER_VERIFY_ANIMATIONS="0"
    export VALHEIM_TRAILER_SCREENSHOTS="0"
    export VALHEIM_TRAILER_FILTER="${filter_value}"
  fi

  local host_arch
  host_arch="$(uname -m)"
  local cmd=()
  if [[ "${doorstop_archs}" == *"arm64"* ]]; then
    log "Doorstop supports arm64 (${doorstop_archs}) -> launching natively on ${host_arch}."
  elif [[ "${doorstop_archs}" == *"x86_64"* ]]; then
    log "Doorstop is x86_64-only (${doorstop_archs}) -> wrapping with arch -x86_64."
    cmd+=(arch -x86_64 -e "DYLD_LIBRARY_PATH=${DYLD_LIBRARY_PATH}" -e "DYLD_INSERT_LIBRARIES=${DYLD_INSERT_LIBRARIES}")
  fi

  cmd+=(
    "${overlay_bin}"
    -windowed
    -screen-width 1920
    -screen-height 1080
    -console
  )

  log "Mode          : ${mode}"
  log "Filter        : ${VALHEIM_TRAILER_FILTER}"
  if [[ "${mode}" == "verify-animations" ]]; then
    log "Anim only     : ${VALHEIM_TRAILER_ANIM_ONLY:-all}"
    log "Anim out dir  : ${ANIM_OUT_DIR}"
  else
    log "Takes dir     : ${OUT_DIR}"
    log "Audio dir     : ${AUDIO_DIR}"
  fi
  log "BepInEx log   : ${log_file}"
  if [[ "${mode}" == "co-direct" ]]; then
    log "Co-Director hotkeys: [F10] Record  |  [F11] Cinema Cam  |  [F12] Next Scene"
    log "Note: ValheimTrailerDirector stays staged for co-directing. Run '--unstage' when done."
  fi

  local caffeinate_sec=240
  if [[ "${mode}" == "verify-animations" ]]; then
    caffeinate_sec=500
  fi

  cd "${PROFILE_DIR}"
  local exit_code=0
  if [[ "${mode}" != "co-direct" ]]; then
    caffeinate -u -t "${caffeinate_sec}" >/dev/null 2>&1 &
    (
      sleep 2
      osascript -e 'tell application "System Events" to set frontmost of (first process whose name is "Valheim") to true' >/dev/null 2>&1 || true
      sleep 3
      osascript -e 'tell application "System Events" to set frontmost of (first process whose name is "Valheim") to true' >/dev/null 2>&1 || true
    ) &
    set +e
    "${cmd[@]}"
    exit_code=$?
    set -e
  else
    set +e
    "${cmd[@]}"
    exit_code=$?
    set -e
  fi

  log "Valheim exited with code ${exit_code}."

  if [[ "${mode}" == "verify-animations" ]]; then
    if [[ -f "${log_file}" ]]; then
      local err_count
      err_count="$(grep -cE '\[Error[[:space:]]+:|NullReferenceException|MissingMethodException|MissingFieldException' "${log_file}" 2>/dev/null || true)"
      log "BepInEx log check: ${err_count:-0} error/exception lines detected (${log_file})."
      grep -E '\[AnimStrips\]' "${log_file}" 2>/dev/null | tail -n 30 || true
    fi

    if [[ -f "${ANIM_OUT_DIR}/anim_manifest.json" ]]; then
      log "Animation manifest ready: ${ANIM_OUT_DIR}/anim_manifest.json"
    else
      warn "Animation manifest not found at ${ANIM_OUT_DIR}/anim_manifest.json"
    fi

    local stitch_script="${SCRIPT_DIR}/stitch-anim-strips.py"
    if [[ -f "${stitch_script}" ]]; then
      local py_bin=""
      py_bin="$(find_pillow_python || true)"
      if [[ -n "${py_bin}" ]]; then
        log "Stitching animation strips with ${py_bin} ${stitch_script}..."
        "${py_bin}" "${stitch_script}" --dir "${ANIM_OUT_DIR}" || warn "stitch-anim-strips.py exited non-zero."
      else
        warn "No Python 3 interpreter with Pillow (PIL) found; skipping automatic strip stitching."
      fi
    fi
  elif [[ "${mode}" != "co-direct" && -f "${OUT_DIR}/manifest.json" ]]; then
    log "Manifest ready: ${OUT_DIR}/manifest.json"
  fi
  exit "${exit_code}"
}

main "$@"
