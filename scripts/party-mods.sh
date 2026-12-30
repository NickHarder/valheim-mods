#!/usr/bin/env bash
set -euo pipefail

# Unified CLI for building, testing, packaging, bundling, launching (macOS), and staging
# dedicated servers for the 5-Mod Valheim 1.0 Party Mods Suite:
# ValheimPropHunt, ValheimTTT, ValheimFlood, ValheimDeathrun, and ValheimPartyHub.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

PH_DIR="${ROOT_DIR}/valheim-prop-hunt"
TTT_DIR="${ROOT_DIR}/valheim-ttt"
FLOOD_DIR="${ROOT_DIR}/valheim-flood"
DR_DIR="${ROOT_DIR}/valheim-deathrun"
PHUB_DIR="${ROOT_DIR}/valheim-party-hub"
MANAGED_DIR_DEFAULT="${ROOT_DIR}/.valheim-server/valheim_server_Data/Managed"
MANAGED_DIR="${MANAGED_DIR:-${MANAGED_DIR_DEFAULT}}"

PH_SLN="${PH_DIR}/ValheimPropHunt.sln"
TTT_SLN="${TTT_DIR}/ValheimTTT.sln"
FLOOD_SLN="${FLOOD_DIR}/ValheimFlood.sln"
DR_SLN="${DR_DIR}/ValheimDeathrun.sln"
PHUB_SLN="${PHUB_DIR}/ValheimPartyHub.sln"
PH_DLL="${PH_DIR}/src/ValheimPropHunt/bin/Release/net48/ValheimPropHunt.dll"
TTT_DLL="${TTT_DIR}/src/ValheimTTT/bin/Release/net48/ValheimTTT.dll"
FLOOD_DLL="${FLOOD_DIR}/src/ValheimFlood/bin/Release/net48/ValheimFlood.dll"
DR_DLL="${DR_DIR}/src/ValheimDeathrun/bin/Release/net48/ValheimDeathrun.dll"
PHUB_DLL="${PHUB_DIR}/src/ValheimPartyHub/bin/Release/net48/ValheimPartyHub.dll"
FLOOD_TEST_CSPROJ="${FLOOD_DIR}/tests/ValheimFlood.Tests/ValheimFlood.Tests.csproj"
DR_TEST_CSPROJ="${DR_DIR}/tests/ValheimDeathrun.Tests/ValheimDeathrun.Tests.csproj"
PHUB_TEST_CSPROJ="${PHUB_DIR}/tests/ValheimPartyHub.Tests/ValheimPartyHub.Tests.csproj"
INTEGRATION_TEST_CSPROJ="${ROOT_DIR}/tests/ValheimPartySuite.IntegrationTests/ValheimPartySuite.IntegrationTests.csproj"
INTEGRATION_TEST_DLL="${ROOT_DIR}/tests/ValheimPartySuite.IntegrationTests/bin/Release/net8.0/ValheimPartySuite.IntegrationTests.dll"

VALHEIM_APP_PATH="${VALHEIM_APP_PATH:-${HOME}/Library/Application Support/Steam/steamapps/common/Valheim/Valheim.app}"
PROFILE_DIR="${PROFILE_DIR:-${ROOT_DIR}/.valheim-macos-profile}"
STEAM_APP_ID="896660"

log() {
  printf '[party-mods] %s\n' "$*"
}

warn() {
  printf '[party-mods][WARN] %s\n' "$*" >&2
}

die() {
  printf '[party-mods][ERROR] %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Valheim Party Mods — Unified Workspace CLI
Manages the 5-Mod Valheim 1.0 Party Mods Suite individually or together:
  ValheimPropHunt, ValheimTTT, ValheimFlood, ValheimDeathrun, ValheimPartyHub

Usage:
  ./scripts/party-mods.sh <command> [options]

Commands:
  setup [--force] [LOCAL_MANAGED_DIR]
      Fetch Valheim 1.0 Managed DLLs into .valheim-server/valheim_server_Data/Managed
      (or copy from an existing local Steam Valheim install).

  build [--mod all|prophunt|ttt|flood|deathrun|partyhub|integration]
      Build Release binaries against the shared MANAGED_DIR (when --mod all,
      also builds tests/ValheimPartySuite.IntegrationTests if present).

  test [--mod all|prophunt|ttt|flood|deathrun|partyhub|integration]
      Run dotnet test -c Release --no-build (automatically builds first if Release
      outputs are missing), including Mono.Cecil Valheim 1.0 API audits.
      With --mod all, runs all 5 mod suites + tests/ValheimPartySuite.IntegrationTests.

  package [--mod all|prophunt|ttt|flood|deathrun|partyhub]
      Build verified POSIX Thunderstore release archives:
        - valheim-prop-hunt/dist/ValheimPropHunt-<ver>.zip (+ .sha256)
        - valheim-ttt/dist/ValheimTTT-<ver>.zip (+ .sha256)
        - valheim-flood/dist/ValheimFlood-<ver>.zip (+ .sha256)
        - valheim-deathrun/dist/ValheimDeathrun-<ver>.zip (+ .sha256)
        - valheim-party-hub/dist/ValheimPartyHub-<ver>.zip (+ .sha256)

  bundle-party-pack [--suite-version <ver>] [--out-dir <dir>]
      Build and self-verify both 1-click Friend Bundles into root dist/:
        - dist/ValheimPartySuite-AllInOne-1.1.0.zip (+ .sha256)
        - dist/ValheimPartyNight-Profile.r2z (+ .sha256)

  verify-coexistence
      Verify zero hotkey/RPC/ZDO collisions (31 unique hotkeys across 5 mods),
      4-quadrant 2D sky-arena/holding-room spatial isolation, shared AppDomain
      mutex & PartyHub provider bus, Thunderstore archive + friend bundle parity,
      and 5-mod staging cleanly into BepInEx/plugins/.

  publish-thunderstore [--mod all|prophunt|ttt|flood|deathrun|partyhub] [--dry-run]
      Verify Thunderstore readiness (thunderstore.toml, manifest.json,
      CHANGELOG.md, README.md, icon.png, dist zip) and publish via tcli.
      Pass --dry-run to inspect readiness without requiring TCLI_AUTH_TOKEN.

  launch-macos [--mod all|prophunt|ttt|flood|deathrun|partyhub] [--build] [--refresh] [--dry-run]
               [--arch auto|native|x86_64|arm64] [-- <extra Valheim args>]
      Launch non-destructive .valheim-macos-profile/ValheimModded.app with Prop Hunt,
      TTT, Flood, Deathrun, PartyHub, or ALL 5 mods loaded together (never modifies vanilla Steam Valheim.app).

  stage-server <target-dir> [--mod all|prophunt|ttt|flood|deathrun|partyhub] [--force]
      Stage BepInEx/plugins DLLs (ValheimPropHunt, ValheimTTT, ValheimFlood,
      ValheimDeathrun, ValheimPartyHub, Jotunn if cached) and starter configs
      into <target-dir> (accepts either server root or .../BepInEx).
      When --mod all is used, writes com.valheimttt.mod.cfg with
      WorldActivationMode = TttWorldNamesOnly so all 5 mods coexist on one server.

  help, --help, -h
      Show this help message.

Examples:
  ./scripts/party-mods.sh setup
  ./scripts/party-mods.sh build --mod all
  ./scripts/party-mods.sh test --mod all
  ./scripts/party-mods.sh package --mod all
  ./scripts/party-mods.sh bundle-party-pack
  ./scripts/party-mods.sh verify-coexistence
  ./scripts/party-mods.sh publish-thunderstore --mod all --dry-run
  ./scripts/party-mods.sh launch-macos --mod all --dry-run
  ./scripts/party-mods.sh launch-macos --mod all --build -- -windowed -screen-width 1600 -screen-height 900
  ./scripts/party-mods.sh stage-server ./server-config/bepinex --mod all
EOF
}

validate_mod() {
  local mod="$1"
  case "$mod" in
    all|prophunt|ttt|flood|deathrun|partyhub|integration) return 0 ;;
    *) die "Invalid --mod value '${mod}'. Expected: all, prophunt, ttt, flood, deathrun, partyhub, or integration." ;;
  esac
}

require_managed_dir() {
  if [[ ! -f "${MANAGED_DIR}/assembly_valheim.dll" ]]; then
    die "Valheim 1.0 Managed DLLs not found at '${MANAGED_DIR}'. Run './scripts/party-mods.sh setup' first."
  fi
}

sha256_file() {
  local f="$1"
  if [[ ! -f "$f" ]]; then
    printf ''
    return 0
  fi
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$f" | awk '{print $1}'
  elif command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$f" | awk '{print $1}'
  else
    python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$f"
  fi
}

sha256_short() {
  local h
  h="$(sha256_file "$1")"
  if [[ -z "$h" ]]; then
    printf 'none'
  else
    printf '%s' "${h:0:12}"
  fi
}

find_local_jotunn_dll() {
  local candidates=()
  if [[ -n "${NUGET_PACKAGES:-}" ]]; then
    candidates+=("${NUGET_PACKAGES}/jotunnlib/2.30.3/lib/net462/Jotunn.dll")
  fi
  candidates+=(
    "${ROOT_DIR}/.nuget/packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll"
    "${PH_DIR}/.nuget/packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll"
    "${TTT_DIR}/.nuget/packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll"
    "${FLOOD_DIR}/.nuget/packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll"
    "${DR_DIR}/.nuget/packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll"
    "${PHUB_DIR}/.nuget/packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll"
    "${HOME}/.nuget/packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll"
    "${PROFILE_DIR}/BepInEx/plugins/Jotunn/Jotunn.dll"
    "${PH_DIR}/.valheim-macos-profile/BepInEx/plugins/Jotunn/Jotunn.dll"
    "${PHUB_DIR}/src/ValheimPartyHub/bin/Release/net48/Jotunn.dll"
    "${FLOOD_DIR}/src/ValheimFlood/bin/Release/net48/Jotunn.dll"
    "${DR_DIR}/src/ValheimDeathrun/bin/Release/net48/Jotunn.dll"
    "/tmp/valheim-prophunt-packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll"
  )
  local c
  for c in "${candidates[@]}"; do
    if [[ -f "$c" ]]; then
      printf '%s\n' "$c"
      return 0
    fi
  done
  return 1
}

find_newest_zip() {
  local dir="$1"
  local pattern="$2"
  if [[ ! -d "$dir" ]]; then
    return 0
  fi
  python3 - "$dir" "$pattern" <<'PY' 2>/dev/null || true
import glob, os, sys
zips = [p for p in glob.glob(os.path.join(sys.argv[1], sys.argv[2])) if os.path.isfile(p)]
if zips:
    zips.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    print(zips[0])
PY
}

is_file_newer() {
  local a="$1"
  local b="$2"
  python3 - "$a" "$b" <<'PY' 2>/dev/null
import os, sys
sys.exit(0 if os.path.getmtime(sys.argv[1]) > os.path.getmtime(sys.argv[2]) else 1)
PY
}

# Stage a mod DLL from either the Release build or newest dist zip (whichever is newer).
stage_mod_dll() {
  local mod_name="$1"
  local release_dll="$2"
  local dist_dir="$3"
  local zip_glob="$4"
  local zip_entry="$5"
  local dest_dir="$6"
  local dest_name="$7"

  local dest_path="${dest_dir}/${dest_name}"
  local newest_zip
  newest_zip="$(find_newest_zip "$dist_dir" "$zip_glob")"

  mkdir -p "$dest_dir"

  if [[ -f "$release_dll" && -n "$newest_zip" && -f "$newest_zip" ]]; then
    if is_file_newer "$release_dll" "$newest_zip"; then
      cp -f "$release_dll" "$dest_path"
      log "Staged ${mod_name} from Release build -> ${dest_path} (sha256:$(sha256_short "$dest_path"))"
      return 0
    else
      unzip -o -j -q "$newest_zip" "$zip_entry" -d "$dest_dir"
      log "Staged ${mod_name} from $(basename "$newest_zip") -> ${dest_path} (sha256:$(sha256_short "$dest_path"))"
      return 0
    fi
  elif [[ -f "$release_dll" ]]; then
    cp -f "$release_dll" "$dest_path"
    log "Staged ${mod_name} from Release build -> ${dest_path} (sha256:$(sha256_short "$dest_path"))"
    return 0
  elif [[ -n "$newest_zip" && -f "$newest_zip" ]]; then
    unzip -o -j -q "$newest_zip" "$zip_entry" -d "$dest_dir"
    log "Staged ${mod_name} from $(basename "$newest_zip") -> ${dest_path} (sha256:$(sha256_short "$dest_path"))"
    return 0
  fi

  return 1
}

# ==============================================================================
# Subcommand: setup
# ==============================================================================
cmd_setup() {
  exec bash "${SCRIPT_DIR}/fetch-valheim-managed.sh" "$@"
}

# ==============================================================================
# Subcommand: build
# ==============================================================================
build_solution() {
  local label="$1"
  local sln_path="$2"
  local mod_assets="$3"
  local test_assets="$4"

  if [[ ! -f "${mod_assets}" || ! -f "${test_assets}" ]]; then
    log "NuGet project.assets.json missing for ${label}; running dotnet restore..."
    MANAGED_DIR="${MANAGED_DIR}" dotnet restore "${sln_path}" --disable-build-servers -p:ManagedDir="${MANAGED_DIR}" -v:minimal
  fi

  log "Building ${label} (Release) with MANAGED_DIR=${MANAGED_DIR}..."
  MANAGED_DIR="${MANAGED_DIR}" dotnet build "${sln_path}" -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -p:ManagedDir="${MANAGED_DIR}" -v:minimal
}

build_one() {
  local target="$1"
  require_managed_dir
  case "$target" in
    prophunt)
      build_solution "ValheimPropHunt" "${PH_SLN}" \
        "${PH_DIR}/src/ValheimPropHunt/obj/project.assets.json" \
        "${PH_DIR}/tests/ValheimPropHunt.Tests/obj/project.assets.json"
      ;;
    ttt)
      build_solution "ValheimTTT" "${TTT_SLN}" \
        "${TTT_DIR}/src/ValheimTTT/obj/project.assets.json" \
        "${TTT_DIR}/tests/ValheimTTT.Tests/obj/project.assets.json"
      ;;
    flood)
      build_solution "ValheimFlood" "${FLOOD_SLN}" \
        "${FLOOD_DIR}/src/ValheimFlood/obj/project.assets.json" \
        "${FLOOD_DIR}/tests/ValheimFlood.Tests/obj/project.assets.json"
      ;;
    deathrun)
      build_solution "ValheimDeathrun" "${DR_SLN}" \
        "${DR_DIR}/src/ValheimDeathrun/obj/project.assets.json" \
        "${DR_DIR}/tests/ValheimDeathrun.Tests/obj/project.assets.json"
      ;;
    partyhub)
      build_solution "ValheimPartyHub" "${PHUB_SLN}" \
        "${PHUB_DIR}/src/ValheimPartyHub/obj/project.assets.json" \
        "${PHUB_DIR}/tests/ValheimPartyHub.Tests/obj/project.assets.json"
      ;;
  esac
}

build_integration_tests() {
  require_managed_dir
  if [[ ! -f "${INTEGRATION_TEST_CSPROJ}" ]]; then
    die "Integration test project not found: ${INTEGRATION_TEST_CSPROJ}"
  fi

  local integration_assets="${ROOT_DIR}/tests/ValheimPartySuite.IntegrationTests/obj/project.assets.json"
  if [[ ! -f "${integration_assets}" ]]; then
    log "NuGet project.assets.json missing for ValheimPartySuite.IntegrationTests; running dotnet restore..."
    MANAGED_DIR="${MANAGED_DIR}" dotnet restore "${INTEGRATION_TEST_CSPROJ}" --disable-build-servers -p:ManagedDir="${MANAGED_DIR}" -v:minimal
  fi

  log "Building ValheimPartySuite.IntegrationTests (Release)..."
  MANAGED_DIR="${MANAGED_DIR}" dotnet build "${INTEGRATION_TEST_CSPROJ}" -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -v:minimal
}

cmd_build() {
  local mod="all"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --mod)
        [[ $# -ge 2 ]] || die "--mod requires a value (all|prophunt|ttt|flood|deathrun|partyhub|integration)"
        mod="$2"
        shift 2
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        die "Unknown option for build: $1"
        ;;
    esac
  done
  validate_mod "$mod"

  if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
    build_one prophunt
  fi
  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    build_one ttt
  fi
  if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
    build_one flood
  fi
  if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
    build_one deathrun
  fi
  if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
    build_one partyhub
  fi
  if [[ "$mod" == "integration" ]] || [[ "$mod" == "all" && -f "${INTEGRATION_TEST_CSPROJ}" ]]; then
    build_integration_tests
  fi
  log "Build complete (--mod ${mod})."
}

# ==============================================================================
# Subcommand: test
# ==============================================================================
test_one() {
  local target="$1"
  require_managed_dir
  case "$target" in
    prophunt)
      local test_dll="${PH_DIR}/tests/ValheimPropHunt.Tests/bin/Release/net8.0/ValheimPropHunt.Tests.dll"
      if [[ ! -f "${PH_DLL}" || ! -f "${test_dll}" ]]; then
        log "Release test outputs missing for ValheimPropHunt; building first..."
        build_one prophunt
      fi
      log "Running ValheimPropHunt test suite (Release, --no-build)..."
      MANAGED_DIR="${MANAGED_DIR}" dotnet test "${PH_SLN}" -c Release --no-build --disable-build-servers -v:minimal
      ;;
    ttt)
      local test_dll="${TTT_DIR}/tests/ValheimTTT.Tests/bin/Release/net8.0/ValheimTTT.Tests.dll"
      if [[ ! -f "${TTT_DLL}" || ! -f "${test_dll}" ]]; then
        log "Release test outputs missing for ValheimTTT; building first..."
        build_one ttt
      fi
      log "Running ValheimTTT test suite (Release, --no-build)..."
      MANAGED_DIR="${MANAGED_DIR}" dotnet test "${TTT_SLN}" -c Release --no-build --disable-build-servers -v:minimal
      ;;
    flood)
      local test_dll="${FLOOD_DIR}/tests/ValheimFlood.Tests/bin/Release/net8.0/ValheimFlood.Tests.dll"
      if [[ ! -f "${FLOOD_DLL}" || ! -f "${test_dll}" ]]; then
        log "Release test outputs missing for ValheimFlood; building first..."
        build_one flood
      fi
      log "Running ValheimFlood test suite (Release, --no-build)..."
      MANAGED_DIR="${MANAGED_DIR}" dotnet test "${FLOOD_TEST_CSPROJ}" -c Release --no-build --disable-build-servers -v:minimal
      ;;
    deathrun)
      local test_dll="${DR_DIR}/tests/ValheimDeathrun.Tests/bin/Release/net8.0/ValheimDeathrun.Tests.dll"
      if [[ ! -f "${DR_DLL}" || ! -f "${test_dll}" ]]; then
        log "Release test outputs missing for ValheimDeathrun; building first..."
        build_one deathrun
      fi
      log "Running ValheimDeathrun test suite (Release, --no-build)..."
      MANAGED_DIR="${MANAGED_DIR}" dotnet test "${DR_TEST_CSPROJ}" -c Release --no-build --disable-build-servers -v:minimal
      ;;
    partyhub)
      local test_dll="${PHUB_DIR}/tests/ValheimPartyHub.Tests/bin/Release/net8.0/ValheimPartyHub.Tests.dll"
      if [[ ! -f "${PHUB_DLL}" || ! -f "${test_dll}" ]]; then
        log "Release test outputs missing for ValheimPartyHub; building first..."
        build_one partyhub
      fi
      log "Running ValheimPartyHub test suite (Release, --no-build)..."
      MANAGED_DIR="${MANAGED_DIR}" dotnet test "${PHUB_TEST_CSPROJ}" -c Release --no-build --disable-build-servers -v:minimal
      ;;
  esac
}

test_integration_tests() {
  require_managed_dir
  if [[ ! -f "${INTEGRATION_TEST_CSPROJ}" ]]; then
    die "Integration test project not found: ${INTEGRATION_TEST_CSPROJ}"
  fi
  if [[ ! -f "${INTEGRATION_TEST_DLL}" ]]; then
    log "Release test outputs missing for ValheimPartySuite.IntegrationTests; building first..."
    build_integration_tests
  fi
  log "Running ValheimPartySuite.IntegrationTests (5-mod AppDomain marathon fuzz + cross-DLL Cecil audit)..."
  MANAGED_DIR="${MANAGED_DIR}" dotnet test "${INTEGRATION_TEST_CSPROJ}" -c Release --no-build --disable-build-servers -v:minimal
}

cmd_test() {
  local mod="all"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --mod)
        [[ $# -ge 2 ]] || die "--mod requires a value (all|prophunt|ttt|flood|deathrun|partyhub|integration)"
        mod="$2"
        shift 2
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        die "Unknown option for test: $1"
        ;;
    esac
  done
  validate_mod "$mod"

  if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
    test_one prophunt
  fi
  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    test_one ttt
  fi
  if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
    test_one flood
  fi
  if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
    test_one deathrun
  fi
  if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
    test_one partyhub
  fi
  if [[ "$mod" == "integration" ]] || [[ "$mod" == "all" && -f "${INTEGRATION_TEST_CSPROJ}" ]]; then
    test_integration_tests
  fi
  log "All tests passed (--mod ${mod})."
}

# ==============================================================================
# Subcommand: package
# ==============================================================================
package_one() {
  local target="$1"
  case "$target" in
    prophunt)
      if [[ ! -f "${PH_DLL}" ]]; then
        log "ValheimPropHunt.dll not built yet; building Release first..."
        build_one prophunt
      fi
      log "Packaging ValheimPropHunt Thunderstore archive (--verify-versions)..."
      python3 "${PH_DIR}/scripts/package-thunderstore.py" --verify-versions
      ;;
    ttt)
      if [[ ! -f "${TTT_DLL}" ]]; then
        log "ValheimTTT.dll not built yet; building Release first..."
        build_one ttt
      fi
      log "Packaging ValheimTTT Thunderstore archive..."
      bash "${TTT_DIR}/scripts/package.sh"
      ;;
    flood)
      if [[ ! -f "${FLOOD_DLL}" ]]; then
        log "ValheimFlood.dll not built yet; building Release first..."
        build_one flood
      fi
      log "Packaging ValheimFlood Thunderstore archive (--verify-versions)..."
      python3 "${FLOOD_DIR}/scripts/package-thunderstore.py" --verify-versions
      ;;
    deathrun)
      if [[ ! -f "${DR_DLL}" ]]; then
        log "ValheimDeathrun.dll not built yet; building Release first..."
        build_one deathrun
      fi
      log "Packaging ValheimDeathrun Thunderstore archive (--verify-versions)..."
      python3 "${DR_DIR}/scripts/package-thunderstore.py" --verify-versions
      ;;
    partyhub)
      if [[ ! -f "${PHUB_DLL}" ]]; then
        log "ValheimPartyHub.dll not built yet; building Release first..."
        build_one partyhub
      fi
      log "Packaging ValheimPartyHub Thunderstore archive (--verify-versions)..."
      python3 "${PHUB_DIR}/scripts/package-thunderstore.py" --verify-versions
      ;;
  esac
}

cmd_package() {
  local mod="all"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --mod)
        [[ $# -ge 2 ]] || die "--mod requires a value (all|prophunt|ttt|flood|deathrun|partyhub)"
        mod="$2"
        shift 2
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        die "Unknown option for package: $1"
        ;;
    esac
  done
  validate_mod "$mod"
  [[ "$mod" != "integration" ]] || die "--mod integration is only supported for 'build' and 'test'."

  if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
    package_one prophunt
  fi
  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    package_one ttt
  fi
  if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
    package_one flood
  fi
  if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
    package_one deathrun
  fi
  if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
    package_one partyhub
  fi
  log "Packaging complete (--mod ${mod})."
}

# ==============================================================================
# Subcommand: bundle-party-pack
# ==============================================================================
cmd_bundle_party_pack() {
  python3 "${ROOT_DIR}/scripts/build-party-bundle.py" "$@"
}

# ==============================================================================
# Subcommand: verify-coexistence
# ==============================================================================
cmd_verify_coexistence() {
  python3 "${ROOT_DIR}/scripts/verify-coexistence.py" "$@"
}

# ==============================================================================
# Subcommand: publish-thunderstore
# ==============================================================================
ensure_tcli() {
  export PATH="${HOME}/.dotnet/tools:${PATH}"
  if ! command -v tcli >/dev/null 2>&1; then
    log "Installing Thunderstore CLI (tcli)..."
    dotnet tool update -g tcli || dotnet tool install -g tcli
    export PATH="${HOME}/.dotnet/tools:${PATH}"
  fi
  if ! command -v tcli >/dev/null 2>&1; then
    die "Thunderstore CLI (tcli) could not be found on PATH after installation."
  fi
}

publish_one_thunderstore() {
  local target="$1"
  local dry_run="$2"

  local mod_dir=""
  local mod_name=""
  local repo_slug=""
  case "$target" in
    prophunt)
      mod_dir="${PH_DIR}"
      mod_name="ValheimPropHunt"
      repo_slug="NickHarder/valheim-prop-hunt"
      ;;
    ttt)
      mod_dir="${TTT_DIR}"
      mod_name="ValheimTTT"
      repo_slug="NickHarder/valheim-ttt"
      ;;
    flood)
      mod_dir="${FLOOD_DIR}"
      mod_name="ValheimFlood"
      repo_slug="NickHarder/valheim-flood"
      ;;
    deathrun)
      mod_dir="${DR_DIR}"
      mod_name="ValheimDeathrun"
      repo_slug="NickHarder/valheim-deathrun"
      ;;
    partyhub)
      mod_dir="${PHUB_DIR}"
      mod_name="ValheimPartyHub"
      repo_slug="NickHarder/valheim-party-hub"
      ;;
  esac

  local toml_path="${mod_dir}/packaging/thunderstore.toml"
  local manifest_path="${mod_dir}/packaging/manifest.json"
  local changelog_path="${mod_dir}/CHANGELOG.md"
  local readme_path="${mod_dir}/README.md"
  local icon_path="${mod_dir}/packaging/icon.png"

  local missing=0
  local req_file
  for req_file in "${toml_path}" "${manifest_path}" "${changelog_path}" "${readme_path}" "${icon_path}"; do
    if [[ ! -s "${req_file}" ]]; then
      printf '[party-mods][ERROR] Missing or empty required Thunderstore file for %s: %s\n' "${mod_name}" "${req_file}" >&2
      missing=1
    fi
  done
  if [[ "$missing" -ne 0 ]]; then
    die "Thunderstore publish readiness check failed for ${mod_name}."
  fi

  local meta_lines
  meta_lines="$(python3 - "${manifest_path}" "${toml_path}" <<'PY'
import json, re, sys
manifest_path, toml_path = sys.argv[1], sys.argv[2]
manifest = json.loads(open(manifest_path, "r", encoding="utf-8").read())
toml_txt = open(toml_path, "r", encoding="utf-8").read()
ns_match = re.search(r'^\s*namespace\s*=\s*"([^"]+)"', toml_txt, re.M)
namespace = ns_match.group(1) if ns_match else "unknown"
name = manifest.get("name", "")
version = manifest.get("version_number", "")
print(namespace)
print(name)
print(version)
PY
)"
  local ts_namespace ts_name ts_version
  ts_namespace="$(printf '%s\n' "${meta_lines}" | sed -n '1p')"
  ts_name="$(printf '%s\n' "${meta_lines}" | sed -n '2p')"
  ts_version="$(printf '%s\n' "${meta_lines}" | sed -n '3p')"

  if [[ -z "${ts_name}" || -z "${ts_version}" ]]; then
    die "Could not parse name/version_number from ${manifest_path}."
  fi

  local zip_path="${mod_dir}/dist/${ts_name}-${ts_version}.zip"
  if [[ ! -s "${zip_path}" ]]; then
    die "Missing Thunderstore archive for ${ts_name}: ${zip_path}. Run './scripts/party-mods.sh package --mod ${target}' first."
  fi

  local publish_cmd="tcli publish --config-path packaging/thunderstore.toml --token \"\$TCLI_AUTH_TOKEN\""

  if [[ "$dry_run" -eq 1 ]]; then
    echo "------------------------------------------------------------------------"
    echo " Thunderstore Package Ready (DRY-RUN): ${ts_namespace}-${ts_name}-${ts_version}"
    echo "------------------------------------------------------------------------"
    echo "  Namespace    : ${ts_namespace}"
    echo "  Package Name : ${ts_name}"
    echo "  Version      : ${ts_version}"
    echo "  Config       : ${toml_path}"
    echo "  Manifest     : ${manifest_path}"
    echo "  README       : ${readme_path}"
    echo "  CHANGELOG    : ${changelog_path}"
    echo "  Icon         : ${icon_path}"
    echo "  Archive      : ${zip_path} (sha256:$(sha256_short "${zip_path}"))"
    echo "  Command      : (cd \"${mod_dir}\" && ${publish_cmd})"
    echo "  GitHub Repo  : ${repo_slug}"
    return 0
  fi

  ensure_tcli
  log "Publishing ${ts_namespace}-${ts_name}-${ts_version} to Thunderstore..."
  (
    cd "${mod_dir}"
    tcli publish --config-path packaging/thunderstore.toml --token "${TCLI_AUTH_TOKEN}"
  )
  log "Published ${ts_namespace}-${ts_name}-${ts_version} successfully."
}

cmd_publish_thunderstore() {
  local mod="all"
  local dry_run=0

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --mod)
        [[ $# -ge 2 ]] || die "--mod requires a value (all|prophunt|ttt|flood|deathrun|partyhub)"
        mod="$2"
        shift 2
        ;;
      --dry-run)
        dry_run=1
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        die "Unknown option for publish-thunderstore: $1"
        ;;
    esac
  done
  validate_mod "$mod"
  [[ "$mod" != "integration" ]] || die "--mod integration is only supported for 'build' and 'test'."

  if [[ "$dry_run" -eq 0 && -z "${TCLI_AUTH_TOKEN:-}" ]]; then
    echo "[party-mods][ERROR] TCLI_AUTH_TOKEN is not set." >&2
    echo "" >&2
    echo "To publish to Thunderstore, set TCLI_AUTH_TOKEN locally or configure GitHub Secrets:" >&2
    echo "  export TCLI_AUTH_TOKEN=\"<your-thunderstore-api-token>\"" >&2
    if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
      echo "  gh secret set TCLI_AUTH_TOKEN -R NickHarder/valheim-prop-hunt" >&2
    fi
    if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
      echo "  gh secret set TCLI_AUTH_TOKEN -R NickHarder/valheim-ttt" >&2
    fi
    if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
      echo "  gh secret set TCLI_AUTH_TOKEN -R NickHarder/valheim-flood" >&2
    fi
    if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
      echo "  gh secret set TCLI_AUTH_TOKEN -R NickHarder/valheim-deathrun" >&2
    fi
    if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
      echo "  gh secret set TCLI_AUTH_TOKEN -R NickHarder/valheim-party-hub" >&2
    fi
    echo "" >&2
    echo "Or inspect package readiness offline with:" >&2
    echo "  ./scripts/party-mods.sh publish-thunderstore --mod ${mod} --dry-run" >&2
    exit 1
  fi

  if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
    publish_one_thunderstore prophunt "$dry_run"
  fi
  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    publish_one_thunderstore ttt "$dry_run"
  fi
  if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
    publish_one_thunderstore flood "$dry_run"
  fi
  if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
    publish_one_thunderstore deathrun "$dry_run"
  fi
  if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
    publish_one_thunderstore partyhub "$dry_run"
  fi

  if [[ "$dry_run" -eq 1 ]]; then
    log "Thunderstore dry-run readiness check passed (--mod ${mod})."
  else
    log "Thunderstore publish complete (--mod ${mod})."
  fi
}

# ==============================================================================
# Subcommand: launch-macos
# ==============================================================================
find_doorstop_dylib() {
  local profile="$1"
  local candidates=(
    "${profile}/libdoorstop.dylib"
    "${profile}/doorstop_libs/libdoorstop.dylib"
    "${profile}/doorstop_libs/libdoorstop_x64.dylib"
    "${profile}/doorstop_libs/libdoorstop_arm64.dylib"
    "${profile}/doorstop_libs/libdoorstop_universal.dylib"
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

print_status_line() {
  local label="$1"
  local state="$2"
  local detail="$3"
  printf '  %-10s %-24s %s\n' "[${state}]" "${label}" "${detail}"
}

cmd_launch_macos() {
  local mod="all"
  local build_first=0
  local refresh=0
  local dry_run=0
  local arch_override="auto"
  local extra_args=()

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --mod)
        [[ $# -ge 2 ]] || die "--mod requires a value (all|prophunt|ttt|flood|deathrun|partyhub)"
        mod="$2"
        shift 2
        ;;
      --build)
        build_first=1
        shift
        ;;
      --refresh)
        refresh=1
        shift
        ;;
      --dry-run)
        dry_run=1
        shift
        ;;
      --arch)
        [[ $# -ge 2 ]] || die "--arch requires a value (auto|native|x86_64|arm64)"
        arch_override="$2"
        shift 2
        ;;
      --)
        shift
        extra_args+=("$@")
        break
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        extra_args+=("$1")
        shift
        ;;
    esac
  done
  validate_mod "$mod"
  [[ "$mod" != "integration" ]] || die "--mod integration is only supported for 'build' and 'test'."

  if [[ "$build_first" -eq 1 ]]; then
    if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
      build_one prophunt
    fi
    if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
      build_one ttt
    fi
    if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
      build_one flood
    fi
    if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
      build_one deathrun
    fi
    if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
      build_one partyhub
    fi
    refresh=1
  fi

  # Seed read-only cached archives/doorstop from existing valheim-prop-hunt profile if present
  # so first-time root profile staging can work offline when already fetched.
  local legacy_profile="${PH_DIR}/.valheim-macos-profile"
  if [[ -d "${legacy_profile}" && "${PROFILE_DIR}" != "${legacy_profile}" ]]; then
    mkdir -p "${PROFILE_DIR}/cache"
    if [[ -d "${legacy_profile}/cache" ]]; then
      local cached_zip
      for cached_zip in "${legacy_profile}/cache"/*.zip; do
        [[ -f "$cached_zip" ]] || continue
        local base_zip
        base_zip="$(basename "$cached_zip")"
        if [[ ! -f "${PROFILE_DIR}/cache/${base_zip}" ]]; then
          cp -f "$cached_zip" "${PROFILE_DIR}/cache/${base_zip}"
        fi
      done
    fi
    if [[ -d "${legacy_profile}/doorstop_libs" && ! -d "${PROFILE_DIR}/doorstop_libs" ]]; then
      cp -R "${legacy_profile}/doorstop_libs" "${PROFILE_DIR}/doorstop_libs"
    fi
  fi

  local overlay_contents="${PROFILE_DIR}/ValheimModded.app/Contents"
  local overlay_bin="${overlay_contents}/MacOS/Valheim"
  local overlay_plist="${overlay_contents}/Info.plist"
  local overlay_stamp="${overlay_contents}/MacOS/.valheim_source.sha256"
  local preloader_dll="${PROFILE_DIR}/BepInEx/core/BepInEx.Preloader.dll"
  local jotunn_dll="${PROFILE_DIR}/BepInEx/plugins/Jotunn/Jotunn.dll"
  local log_file="${PROFILE_DIR}/BepInEx/LogOutput.log"

  local need_setup=0
  if [[ "$refresh" -eq 1 ]]; then
    need_setup=1
  elif [[ ! -d "${PROFILE_DIR}" || ! -f "${jotunn_dll}" || ! -f "${PROFILE_DIR}/steam_appid.txt" ]]; then
    need_setup=1
  elif [[ -d "${VALHEIM_APP_PATH}/Contents" && -r "${VALHEIM_APP_PATH}/Contents" ]]; then
    local src_bin="${VALHEIM_APP_PATH}/Contents/MacOS/Valheim"
    local src_plist="${VALHEIM_APP_PATH}/Contents/Info.plist"
    if [[ ! -x "${overlay_bin}" || ! -f "${overlay_plist}" || ! -f "${overlay_stamp}" ]]; then
      need_setup=1
    else
      local src_bin_hash staged_bin_hash src_plist_hash dst_plist_hash
      src_bin_hash="$(sha256_file "${src_bin}")"
      staged_bin_hash="$(tr -d '[:space:]' < "${overlay_stamp}")"
      src_plist_hash="$(sha256_file "${src_plist}")"
      dst_plist_hash="$(sha256_file "${overlay_plist}")"
      if [[ ( -n "$src_bin_hash" && "$src_bin_hash" != "$staged_bin_hash" ) || ( -n "$src_plist_hash" && "$src_plist_hash" != "$dst_plist_hash" ) ]]; then
        log "Steam update drift detected in Valheim.app — refreshing non-destructive overlay..."
        need_setup=1
      fi
    fi
  fi

  local local_jotunn=""
  local_jotunn="$(find_local_jotunn_dll || true)"

  if [[ "$need_setup" -eq 1 ]]; then
    local setup_args=()
    if [[ "$refresh" -eq 1 ]]; then
      setup_args+=(--refresh)
    fi
    if [[ "$dry_run" -eq 1 ]]; then
      setup_args+=(--offline)
    fi
    log "Syncing non-destructive macOS overlay harness at ${PROFILE_DIR}..."
    PROFILE_DIR="${PROFILE_DIR}" \
      VALHEIM_APP_PATH="${VALHEIM_APP_PATH}" \
      JOTUNN_CACHE_DLL="${local_jotunn:-/tmp/valheim-prophunt-packages/jotunnlib/2.30.3/lib/net462/Jotunn.dll}" \
      bash "${PH_DIR}/scripts/setup-macos-modded.sh" "${setup_args[@]}"
  fi

  # Stage or remove selected mod DLLs cleanly inside PROFILE_DIR/BepInEx/plugins/.
  local ph_dest_dir="${PROFILE_DIR}/BepInEx/plugins/ValheimPropHunt"
  local ph_dest_dll="${ph_dest_dir}/ValheimPropHunt.dll"
  local ttt_dest_dir="${PROFILE_DIR}/BepInEx/plugins/ValheimTTT"
  local ttt_dest_dll="${ttt_dest_dir}/ValheimTTT.dll"
  local flood_dest_dir="${PROFILE_DIR}/BepInEx/plugins/ValheimFlood"
  local flood_dest_dll="${flood_dest_dir}/ValheimFlood.dll"
  local dr_dest_dir="${PROFILE_DIR}/BepInEx/plugins/ValheimDeathrun"
  local dr_dest_dll="${dr_dest_dir}/ValheimDeathrun.dll"
  local phub_dest_dir="${PROFILE_DIR}/BepInEx/plugins/ValheimPartyHub"
  local phub_dest_dll="${phub_dest_dir}/ValheimPartyHub.dll"

  if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
    if ! stage_mod_dll "ValheimPropHunt" "${PH_DLL}" "${PH_DIR}/dist" "ValheimPropHunt-*.zip" "plugins/ValheimPropHunt/ValheimPropHunt.dll" "${ph_dest_dir}" "ValheimPropHunt.dll"; then
      warn "ValheimPropHunt.dll not found in build output or dist/. Run './scripts/party-mods.sh build --mod prophunt'."
    fi
  else
    if [[ -f "${ph_dest_dll}" ]]; then
      rm -f "${ph_dest_dll}"
      log "Removed ValheimPropHunt.dll from profile (--mod ${mod})."
    fi
  fi

  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    if ! stage_mod_dll "ValheimTTT" "${TTT_DLL}" "${TTT_DIR}/dist" "ValheimTTT-*.zip" "plugins/ValheimTTT.dll" "${ttt_dest_dir}" "ValheimTTT.dll"; then
      warn "ValheimTTT.dll not found in build output or dist/. Run './scripts/party-mods.sh build --mod ttt'."
    fi
  else
    if [[ -f "${ttt_dest_dll}" ]]; then
      rm -f "${ttt_dest_dll}"
      log "Removed ValheimTTT.dll from profile (--mod ${mod})."
    fi
  fi

  if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
    if ! stage_mod_dll "ValheimFlood" "${FLOOD_DLL}" "${FLOOD_DIR}/dist" "ValheimFlood-*.zip" "plugins/ValheimFlood/ValheimFlood.dll" "${flood_dest_dir}" "ValheimFlood.dll"; then
      warn "ValheimFlood.dll not found in build output or dist/. Run './scripts/party-mods.sh build --mod flood'."
    fi
  else
    if [[ -f "${flood_dest_dll}" ]]; then
      rm -f "${flood_dest_dll}"
      log "Removed ValheimFlood.dll from profile (--mod ${mod})."
    fi
  fi

  if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
    if ! stage_mod_dll "ValheimDeathrun" "${DR_DLL}" "${DR_DIR}/dist" "ValheimDeathrun-*.zip" "plugins/ValheimDeathrun/ValheimDeathrun.dll" "${dr_dest_dir}" "ValheimDeathrun.dll"; then
      warn "ValheimDeathrun.dll not found in build output or dist/. Run './scripts/party-mods.sh build --mod deathrun'."
    fi
  else
    if [[ -f "${dr_dest_dll}" ]]; then
      rm -f "${dr_dest_dll}"
      log "Removed ValheimDeathrun.dll from profile (--mod ${mod})."
    fi
  fi

  if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
    if ! stage_mod_dll "ValheimPartyHub" "${PHUB_DLL}" "${PHUB_DIR}/dist" "ValheimPartyHub-*.zip" "plugins/ValheimPartyHub/ValheimPartyHub.dll" "${phub_dest_dir}" "ValheimPartyHub.dll"; then
      warn "ValheimPartyHub.dll not found in build output or dist/. Run './scripts/party-mods.sh build --mod partyhub'."
    fi
  else
    if [[ -f "${phub_dest_dll}" ]]; then
      rm -f "${phub_dest_dll}"
      log "Removed ValheimPartyHub.dll from profile (--mod ${mod})."
    fi
  fi

  # Strip quarantine attributes without following symlinks into vanilla Valheim.app.
  if command -v xattr >/dev/null 2>&1; then
    xattr -crs "${PROFILE_DIR}" 2>/dev/null || true
  fi

  local doorstop_dylib doorstop_dir doorstop_archs
  doorstop_dylib="$(find_doorstop_dylib "${PROFILE_DIR}" || true)"
  if [[ -n "${doorstop_dylib}" ]]; then
    doorstop_dir="$(dirname "${doorstop_dylib}")"
    doorstop_archs="$(detect_archs "${doorstop_dylib}")"
  else
    doorstop_dylib="${PROFILE_DIR}/libdoorstop.dylib"
    doorstop_dir="${PROFILE_DIR}"
    doorstop_archs="missing"
  fi

  local host_arch effective_arch arch_reason
  host_arch="$(uname -m)"
  local launch_prefix=()
  effective_arch="${host_arch}"
  arch_reason=""

  case "${arch_override}" in
    native)
      effective_arch="${host_arch}"
      arch_reason="explicit --arch native (host=${host_arch})"
      ;;
    x86_64)
      launch_prefix=(arch -x86_64)
      effective_arch="x86_64"
      arch_reason="explicit --arch x86_64 (Rosetta 2)"
      ;;
    arm64)
      launch_prefix=(arch -arm64)
      effective_arch="arm64"
      arch_reason="explicit --arch arm64"
      ;;
    auto)
      if [[ "${doorstop_archs}" == *"arm64"* ]]; then
        effective_arch="${host_arch}"
        arch_reason="doorstop supports arm64 (${doorstop_archs}) -> native execution"
      elif [[ "${doorstop_archs}" == *"x86_64"* ]]; then
        launch_prefix=(arch -x86_64)
        effective_arch="x86_64"
        arch_reason="doorstop is x86_64-only (${doorstop_archs}) -> wrapping with arch -x86_64 (Rosetta 2)"
      else
        effective_arch="${host_arch}"
        arch_reason="doorstop dylib not yet staged -> defaulting to native (${host_arch})"
      fi
      ;;
    *)
      die "Invalid --arch value '${arch_override}'. Use auto, native, x86_64, or arm64."
      ;;
  esac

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

  local cmd=()
  if [[ ${#launch_prefix[@]} -gt 0 ]]; then
    cmd+=("${launch_prefix[@]}" -e "DYLD_LIBRARY_PATH=${DYLD_LIBRARY_PATH}" -e "DYLD_INSERT_LIBRARIES=${DYLD_INSERT_LIBRARIES}")
  fi
  cmd+=("${overlay_bin}")
  if [[ ${#extra_args[@]} -gt 0 ]]; then
    cmd+=("${extra_args[@]}")
  fi

  if [[ "$dry_run" -eq 1 ]]; then
    echo ""
    echo "========================================================================"
    echo " Valheim Party Mods — macOS Non-Destructive Launch Dry-Run"
    echo "========================================================================"
    echo "Selected mods     : ${mod}"
    echo "Profile directory : ${PROFILE_DIR}"
    echo "Vanilla source    : ${VALHEIM_APP_PATH} (UNMODIFIED / READ-ONLY)"
    echo "Host architecture : ${host_arch}"
    echo "Doorstop archs    : ${doorstop_archs}"
    echo "Arch decision     : ${arch_reason}"
    echo "LogOutput.log     : ${log_file}"
    echo ""
    echo "Resolved Launch Command:"
    printf '  '
    printf '%q ' "${cmd[@]}"
    printf '\n\n'
    echo "Staged File Verification:"
    if [[ -f "${overlay_bin}" ]]; then print_status_line "Overlay Valheim bin" "OK" "${overlay_bin}"; else print_status_line "Overlay Valheim bin" "PENDING" "${overlay_bin}"; fi
    if [[ -f "${PROFILE_DIR}/steam_appid.txt" ]]; then print_status_line "steam_appid.txt" "OK" "${PROFILE_DIR}/steam_appid.txt"; else print_status_line "steam_appid.txt" "PENDING" "${PROFILE_DIR}/steam_appid.txt"; fi
    if [[ -f "${preloader_dll}" ]]; then print_status_line "BepInEx.Preloader.dll" "OK" "${preloader_dll}"; else print_status_line "BepInEx.Preloader.dll" "PENDING" "${preloader_dll}"; fi
    if [[ -f "${doorstop_dylib}" ]]; then print_status_line "Doorstop dylib" "OK" "${doorstop_dylib}"; else print_status_line "Doorstop dylib" "PENDING" "${doorstop_dylib}"; fi
    if [[ -f "${jotunn_dll}" ]]; then print_status_line "Jotunn.dll (2.30.3)" "OK" "${jotunn_dll}"; else print_status_line "Jotunn.dll (2.30.3)" "PENDING" "${jotunn_dll}"; fi

    if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
      if [[ -f "${ph_dest_dll}" ]]; then
        print_status_line "ValheimPropHunt.dll" "OK" "${ph_dest_dll} (sha256:$(sha256_short "${ph_dest_dll}"))"
      else
        print_status_line "ValheimPropHunt.dll" "PENDING" "${ph_dest_dll}"
      fi
    else
      print_status_line "ValheimPropHunt.dll" "EXCLUDED" "not loaded for --mod ${mod}"
    fi

    if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
      if [[ -f "${ttt_dest_dll}" ]]; then
        print_status_line "ValheimTTT.dll" "OK" "${ttt_dest_dll} (sha256:$(sha256_short "${ttt_dest_dll}"))"
      else
        print_status_line "ValheimTTT.dll" "PENDING" "${ttt_dest_dll}"
      fi
    else
      print_status_line "ValheimTTT.dll" "EXCLUDED" "not loaded for --mod ${mod}"
    fi

    if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
      if [[ -f "${flood_dest_dll}" ]]; then
        print_status_line "ValheimFlood.dll" "OK" "${flood_dest_dll} (sha256:$(sha256_short "${flood_dest_dll}"))"
      else
        print_status_line "ValheimFlood.dll" "PENDING" "${flood_dest_dll}"
      fi
    else
      print_status_line "ValheimFlood.dll" "EXCLUDED" "not loaded for --mod ${mod}"
    fi

    if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
      if [[ -f "${dr_dest_dll}" ]]; then
        print_status_line "ValheimDeathrun.dll" "OK" "${dr_dest_dll} (sha256:$(sha256_short "${dr_dest_dll}"))"
      else
        print_status_line "ValheimDeathrun.dll" "PENDING" "${dr_dest_dll}"
      fi
    else
      print_status_line "ValheimDeathrun.dll" "EXCLUDED" "not loaded for --mod ${mod}"
    fi

    if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
      if [[ -f "${phub_dest_dll}" ]]; then
        print_status_line "ValheimPartyHub.dll" "OK" "${phub_dest_dll} (sha256:$(sha256_short "${phub_dest_dll}"))"
      else
        print_status_line "ValheimPartyHub.dll" "PENDING" "${phub_dest_dll}"
      fi
    else
      print_status_line "ValheimPartyHub.dll" "EXCLUDED" "not loaded for --mod ${mod}"
    fi

    echo ""
    echo "In-Game Hotkeys:"
    if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
      echo "  [F2] ValheimPartyHub Hub  |  /party start variety  |  [Shift+F2] Vanilla ConnectPanel"
    fi
    if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
      echo "  [F4] Prop Hunt Menu       |  /ph practice hider    |  /ph start"
    fi
    if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
      echo "  [F6] ValheimTTT Menu      |  Use a TTT_* world, /ttt_enable, or [F2] PartyHub"
    fi
    if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
      echo "  [F7] ValheimFlood Menu    |  /flood practice       |  /flood start"
    fi
    if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
      echo "  [F8] ValheimDeathrun Menu |  /dr practice runner   |  /dr start"
    fi
    echo "========================================================================"
    exit 0
  fi

  # Live launch preflight checks.
  if ! pgrep -xq "steam_osx" 2>/dev/null && ! pgrep -f "Steam.app/Contents/MacOS/steam_osx" >/dev/null 2>&1; then
    warn "Steam does not appear to be running. Start Steam first ('open -a Steam') so SteamAPI stays in the modded overlay."
  fi

  if [[ "${host_arch}" == "arm64" && "${effective_arch}" == "x86_64" ]]; then
    if ! pgrep -q oahd 2>/dev/null && [[ ! -f "/Library/Apple/usr/libexec/oah/libRosettaRuntime" ]]; then
      warn "x86_64 execution selected on Apple Silicon, but Rosetta 2 was not detected. Install via: softwareupdate --install-rosetta"
    fi
  fi

  local missing=0
  local required=("${overlay_bin}" "${preloader_dll}" "${doorstop_dylib}" "${jotunn_dll}")
  if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
    required+=("${ph_dest_dll}")
  fi
  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    required+=("${ttt_dest_dll}")
  fi
  if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
    required+=("${flood_dest_dll}")
  fi
  if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
    required+=("${dr_dest_dll}")
  fi
  if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
    required+=("${phub_dest_dll}")
  fi

  local req
  for req in "${required[@]}"; do
    if [[ ! -f "$req" ]]; then
      printf '[party-mods][ERROR] Required file missing: %s\n' "$req" >&2
      missing=1
    fi
  done
  if [[ "$missing" -ne 0 ]]; then
    die "Staging incomplete. Run './scripts/party-mods.sh launch-macos --mod ${mod} --build --refresh' with network access."
  fi

  log "Starting non-destructive modded Valheim (--mod ${mod}) from ${PROFILE_DIR}"
  log "Arch decision : ${arch_reason}"
  log "BepInEx log   : ${log_file}"
  log "Tail command  : tail -f \"${log_file}\""

  cd "${PROFILE_DIR}"
  exec "${cmd[@]}"
}

# ==============================================================================
# Subcommand: stage-server
# ==============================================================================
write_ttt_starter_config() {
  local cfg_path="$1"
  local mode="$2"
  local force="$3"

  if [[ -f "$cfg_path" && "$force" -eq 0 ]]; then
    log "Keeping existing TTT config (pass --force to overwrite): ${cfg_path}"
    return 0
  fi

  mkdir -p "$(dirname "$cfg_path")"
  cat > "$cfg_path" <<EOF
## Starter server configuration for ValheimTTT (com.valheimttt.mod)
## Staged by scripts/party-mods.sh — safe to customize.

[General]

## Master toggle for ValheimTTT mode.
Enabled = true

## World activation guard:
##   TttWorldNamesOnly -> ONLY activates on worlds named TTT*, *TTT, *_TTT*, or *-TTT*
##                        (Recommended for multi-mod dedicated servers hosting Prop Hunt, TTT, Flood & Deathrun!)
##   TttWorldsOnly     -> Activates on all dedicated servers and TTT* listen-server worlds
##   DedicatedOnly     -> Activates on dedicated servers only
##   Always            -> Activates on every world
WorldActivationMode = ${mode}

## Prevent overwriting world and player saves while an active TTT session is running.
BlockWorldSavesInTtt = true

[Rounds]

## Minimum connected players to start a TTT round (set 2 for small-group testing).
MinPlayers = 4

[Voice]

## Server UDP voice relay port (forward this UDP port alongside 2456-2457/udp).
VoiceUdpPort = 2458

## IMPORTANT for Docker / NAT / VPS hosting:
## Set this to your server's public IP or DNS hostname so clients connect to 2458/UDP voice.
VoicePublicHost =

## External UDP voice port advertised to clients (0 uses VoiceUdpPort).
VoicePublicPort = 2458
EOF
  log "Wrote starter TTT config (WorldActivationMode = ${mode}) -> ${cfg_path}"
}

write_prophunt_starter_config() {
  local cfg_path="$1"
  local force="$2"

  if [[ -f "$cfg_path" && "$force" -eq 0 ]]; then
    log "Keeping existing Prop Hunt config (pass --force to overwrite): ${cfg_path}"
    return 0
  fi

  mkdir -p "$(dirname "$cfg_path")"
  cat > "$cfg_path" <<'EOF'
## Starter server configuration for ValheimPropHunt (com.nharder.valheimprophunt)
## Staged by scripts/party-mods.sh — additional settings auto-populate on first server boot.

[Timers]

## Duration (seconds) of the pre-round hiding phase while Seekers are blindfolded.
PreHideSeconds = 35

## Duration (seconds) of the active hunt phase.
ActiveHuntSeconds = 240

## Duration (seconds) to display round results before resetting.
RoundEndSeconds = 12
EOF
  log "Wrote starter Prop Hunt config -> ${cfg_path}"
}

write_flood_starter_config() {
  local cfg_path="$1"
  local force="$2"

  if [[ -f "$cfg_path" && "$force" -eq 0 ]]; then
    log "Keeping existing Flood config (pass --force to overwrite): ${cfg_path}"
    return 0
  fi

  mkdir -p "$(dirname "$cfg_path")"
  cat > "$cfg_path" <<'EOF'
## Starter server configuration for ValheimFlood (com.nharder.valheimflood)
## Staged by scripts/party-mods.sh — additional settings auto-populate on first server boot.

[Hotkeys]

## Toggle the ValheimFlood Host Menu modal (default: F7; zero overlap with PropHunt/TTT/Deathrun).
MenuKey = F7

## Toggle the Haldor Gold Build & Weapon Shop modal (default: N).
ShopKey = N

## Toggle the ValheimFlood match scoreboard overlay (default: O).
ScoreboardKey = O

## Trigger active utility: Basalt Bomb (Flood modes) or Deck Plank Repair (Drakkar Ship Wars) (default: P).
UtilityKey = P

[WorldSector]

## Sky Basin center X coordinate in NW coexistence quadrant (default: -4096).
BasinCenterX = -4096

## Sky Basin floor Y elevation clearing dungeons and terrain (default: 5600).
BasinFloorY = 5600

## Sky Basin center Z coordinate in NW coexistence quadrant (default: 4096).
BasinCenterZ = 4096

[MatchDefaults]

## Default ValheimFlood game mode selected in the Host Menu.
DefaultMode = ClassicFlood

## Default Sky Basin blueprint name (MeadhallBasin, DvergrAtoll, AshlandsCaldera).
DefaultBasinName = MeadhallBasin

[Server]

## Automatically sweep orphaned vf_round_piece ZDOs in the NW sky sector after an unexpected crash.
AutoCleanupOrphansOnBoot = true
EOF
  log "Wrote starter Flood config -> ${cfg_path}"
}

write_deathrun_starter_config() {
  local cfg_path="$1"
  local force="$2"

  if [[ -f "$cfg_path" && "$force" -eq 0 ]]; then
    log "Keeping existing Deathrun config (pass --force to overwrite): ${cfg_path}"
    return 0
  fi

  mkdir -p "$(dirname "$cfg_path")"
  cat > "$cfg_path" <<'EOF'
## Starter server configuration for ValheimDeathrun (com.nharder.valheimdeathrun)
## Staged by scripts/party-mods.sh — additional settings auto-populate on first server boot.

[Controls]

## Opens the ValheimDeathrun Host Setup & Live Balance Studio modal.
MenuKey = F8

## Toggles the Deathrun round scoreboard and Personal Best overlay.
ScoreboardKey = F9

## Context action key: Loki quick-fire trap lever, Runner grapple cast, Siege barricade repair, or Derby MelonBomb drop.
ActionKey = L

## Secondary context key: Spectator target cycle, Siege Undead class cycle, or Derby clutch BombLava basalt pad.
SecondaryKey = Semicolon

[SkyArena]

## SE quadrant sky arena origin X coordinate (default 4096).
CourseCenterX = 4096

## SE quadrant sky arena origin Y altitude (default 5600).
CourseAltitudeY = 5600

## SE quadrant sky arena origin Z coordinate (default -4096).
CourseCenterZ = -4096

[Match]

## Default game mode when starting a match without an explicit mode argument.
DefaultGameMode = LokisGauntlet

## Default embedded course blueprint for Loki's Gauntlet.
DefaultCourseName = BifrostRun

[Safety]

## Persist pre-match player inventory/position snapshots to disk for automatic crash recovery on rejoin.
EnableCrashRecoverySnapshots = true
EOF
  log "Wrote starter Deathrun config -> ${cfg_path}"
}

write_partyhub_starter_config() {
  local cfg_path="$1"
  local force="$2"

  if [[ -f "$cfg_path" && "$force" -eq 0 ]]; then
    log "Keeping existing PartyHub config (pass --force to overwrite): ${cfg_path}"
    return 0
  fi

  mkdir -p "$(dirname "$cfg_path")"
  cat > "$cfg_path" <<'EOF'
## Starter server configuration for ValheimPartyHub (com.nharder.valheimpartyhub)
## Staged by scripts/party-mods.sh — additional settings auto-populate on first server boot.

[General]

## Hotkey to toggle the Party Night Hub modal. Hold Shift+F2 to open vanilla Valheim ConnectPanel.
MenuKey = F2

## UI scale multiplier for the Party Night Hub overlay and modal windows.
UiScale = 1.0

[Playlist]

## Total Bifrost Intermission countdown duration in seconds between playlist legs.
IntermissionSeconds = 10

## Maximum seconds to wait for human players to finish restoring survival snapshots before clearing the barrier.
BarrierTimeoutSeconds = 6

[Podium]

## Duration in seconds to display the All-Night Victory Podium ceremony after the final leg.
PodiumSeconds = 15

## Trigger native Valheim Player.StartEmote celebrations on clients during the Victory Podium ceremony.
EnablePodiumEmotes = true

[Scoring]

## Double Viking Crown payouts on the final leg of multi-leg playlists for comeback excitement.
FinalLegDoubleCrowns = true

## Award bonus Viking Crowns to players who defeat or outplace the current overall Crown Leader.
CrownLeaderBounty = true

[UI]

## Display the floating 3D Viking Leader Crown above the current overall standings leader.
EnableLeaderCrown = true

[Permissions]

## Optional comma-separated list of additional Steam64 or Steam_<id64> IDs allowed to control playlists and reset standings.
AdminSteamIds =
EOF
  log "Wrote starter PartyHub config -> ${cfg_path}"
}

cmd_stage_server() {
  local mod="all"
  local target_dir=""
  local force=0

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --mod)
        [[ $# -ge 2 ]] || die "--mod requires a value (all|prophunt|ttt|flood|deathrun|partyhub)"
        mod="$2"
        shift 2
        ;;
      --force|-f)
        force=1
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      -*)
        die "Unknown option for stage-server: $1"
        ;;
      *)
        if [[ -z "$target_dir" ]]; then
          target_dir="$1"
        else
          die "Unexpected argument for stage-server: $1"
        fi
        shift
        ;;
    esac
  done

  validate_mod "$mod"
  [[ "$mod" != "integration" ]] || die "--mod integration is only supported for 'build' and 'test'."
  if [[ -z "$target_dir" ]]; then
    die "Missing <target-dir>. Example: ./scripts/party-mods.sh stage-server ./server-config/bepinex --mod all"
  fi

  # Accept either a server root directory or a BepInEx directory directly.
  local trimmed_target="${target_dir%/}"
  local base_lower
  base_lower="$(basename "$trimmed_target" | tr '[:upper:]' '[:lower:]')"
  local bepinex_dir
  if [[ "$base_lower" == "bepinex" ]]; then
    bepinex_dir="$trimmed_target"
  else
    bepinex_dir="${trimmed_target}/BepInEx"
  fi

  mkdir -p "${bepinex_dir}/plugins" "${bepinex_dir}/config"

  # Stage Jotunn 2.30.3 if available in local cache.
  local jotunn_src=""
  jotunn_src="$(find_local_jotunn_dll || true)"
  local jotunn_dest="${bepinex_dir}/plugins/Jotunn/Jotunn.dll"
  if [[ -n "$jotunn_src" ]]; then
    mkdir -p "${bepinex_dir}/plugins/Jotunn"
    cp -f "$jotunn_src" "$jotunn_dest"
    log "Staged Jotunn 2.30.3 -> ${jotunn_dest} (sha256:$(sha256_short "$jotunn_dest"))"
  else
    warn "Local Jotunn.dll (2.30.3) not found in NuGet cache. Install ValheimModding-Jotunn 2.30.3+ into ${bepinex_dir}/plugins/Jotunn/."
  fi

  # Stage Prop Hunt if selected.
  if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
    if ! stage_mod_dll "ValheimPropHunt" "${PH_DLL}" "${PH_DIR}/dist" "ValheimPropHunt-*.zip" "plugins/ValheimPropHunt/ValheimPropHunt.dll" "${bepinex_dir}/plugins/ValheimPropHunt" "ValheimPropHunt.dll"; then
      die "ValheimPropHunt.dll not found. Build first with: ./scripts/party-mods.sh build --mod prophunt"
    fi
    write_prophunt_starter_config "${bepinex_dir}/config/com.nharder.valheimprophunt.cfg" "$force"
  fi

  # Stage TTT if selected.
  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    if ! stage_mod_dll "ValheimTTT" "${TTT_DLL}" "${TTT_DIR}/dist" "ValheimTTT-*.zip" "plugins/ValheimTTT.dll" "${bepinex_dir}/plugins/ValheimTTT" "ValheimTTT.dll"; then
      die "ValheimTTT.dll not found. Build first with: ./scripts/party-mods.sh build --mod ttt"
    fi
    local activation_mode="TttWorldsOnly"
    if [[ "$mod" == "all" ]]; then
      activation_mode="TttWorldNamesOnly"
    fi
    write_ttt_starter_config "${bepinex_dir}/config/com.valheimttt.mod.cfg" "$activation_mode" "$force"
  fi

  # Stage Flood if selected.
  if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
    if ! stage_mod_dll "ValheimFlood" "${FLOOD_DLL}" "${FLOOD_DIR}/dist" "ValheimFlood-*.zip" "plugins/ValheimFlood/ValheimFlood.dll" "${bepinex_dir}/plugins/ValheimFlood" "ValheimFlood.dll"; then
      die "ValheimFlood.dll not found. Build first with: ./scripts/party-mods.sh build --mod flood"
    fi
    write_flood_starter_config "${bepinex_dir}/config/com.nharder.valheimflood.cfg" "$force"
  fi

  # Stage Deathrun if selected.
  if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
    if ! stage_mod_dll "ValheimDeathrun" "${DR_DLL}" "${DR_DIR}/dist" "ValheimDeathrun-*.zip" "plugins/ValheimDeathrun/ValheimDeathrun.dll" "${bepinex_dir}/plugins/ValheimDeathrun" "ValheimDeathrun.dll"; then
      die "ValheimDeathrun.dll not found. Build first with: ./scripts/party-mods.sh build --mod deathrun"
    fi
    write_deathrun_starter_config "${bepinex_dir}/config/com.nharder.valheimdeathrun.cfg" "$force"
  fi

  # Stage PartyHub if selected.
  if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
    if ! stage_mod_dll "ValheimPartyHub" "${PHUB_DLL}" "${PHUB_DIR}/dist" "ValheimPartyHub-*.zip" "plugins/ValheimPartyHub/ValheimPartyHub.dll" "${bepinex_dir}/plugins/ValheimPartyHub" "ValheimPartyHub.dll"; then
      die "ValheimPartyHub.dll not found. Build first with: ./scripts/party-mods.sh build --mod partyhub"
    fi
    write_partyhub_starter_config "${bepinex_dir}/config/com.nharder.valheimpartyhub.cfg" "$force"
  fi

  echo ""
  echo "========================================================================"
  echo " Dedicated Server Staging Complete (--mod ${mod})"
  echo "========================================================================"
  echo " Staged BepInEx dir : ${bepinex_dir}"
  if [[ -f "${jotunn_dest}" ]]; then
    echo "   - Jotunn          : ${jotunn_dest}"
  fi
  if [[ "$mod" == "all" || "$mod" == "prophunt" ]]; then
    echo "   - ValheimPropHunt : ${bepinex_dir}/plugins/ValheimPropHunt/ValheimPropHunt.dll"
    echo "   - Prop Hunt cfg   : ${bepinex_dir}/config/com.nharder.valheimprophunt.cfg"
  fi
  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    echo "   - ValheimTTT      : ${bepinex_dir}/plugins/ValheimTTT/ValheimTTT.dll"
    echo "   - TTT cfg         : ${bepinex_dir}/config/com.valheimttt.mod.cfg"
  fi
  if [[ "$mod" == "all" || "$mod" == "flood" ]]; then
    echo "   - ValheimFlood    : ${bepinex_dir}/plugins/ValheimFlood/ValheimFlood.dll"
    echo "   - Flood cfg       : ${bepinex_dir}/config/com.nharder.valheimflood.cfg"
  fi
  if [[ "$mod" == "all" || "$mod" == "deathrun" ]]; then
    echo "   - ValheimDeathrun : ${bepinex_dir}/plugins/ValheimDeathrun/ValheimDeathrun.dll"
    echo "   - Deathrun cfg    : ${bepinex_dir}/config/com.nharder.valheimdeathrun.cfg"
  fi
  if [[ "$mod" == "all" || "$mod" == "partyhub" ]]; then
    echo "   - ValheimPartyHub : ${bepinex_dir}/plugins/ValheimPartyHub/ValheimPartyHub.dll"
    echo "   - PartyHub cfg    : ${bepinex_dir}/config/com.nharder.valheimpartyhub.cfg"
  fi
  echo ""
  echo " IMPORTANT — Dedicated Server Launch Rules (DO NOT USE -crossplay):"
  echo "   Omit -crossplay so Valheim uses direct Steamworks UDP (required for"
  echo "   deterministic SteamID64 auth, low-jitter hitreg, and 2458/UDP voice)."
  echo ""
  echo " Example Bare-Metal Linux Launch Command:"
  echo "   ./start_server_bepinex.sh -name \"Viking Party Night\" -port 2456 \\"
  echo "     -world \"PartyWorld\" -password \"changeme_secret\" -public 0"
  echo ""
  echo " Example Docker Launch (from workspace root):"
  echo "   docker compose up -d"
  echo ""
  echo " Firewall / Port Forwarding (UDP):"
  echo "   2456/udp  Valheim game traffic"
  echo "   2457/udp  Steam server query"
  if [[ "$mod" == "all" || "$mod" == "ttt" ]]; then
    echo "   2458/udp  ValheimTTT Opus 3D proximity & Traitor radio voice sidecar"
    echo ""
    echo " Voice Behind NAT / Docker:"
    echo "   Edit ${bepinex_dir}/config/com.valheimttt.mod.cfg -> [Voice]:"
    echo "     VoicePublicHost = <your.public.ip.or.domain>"
    echo "     VoicePublicPort = 2458"
  fi
  echo ""
  echo " Admin List:"
  echo "   Add each host's SteamID64 (one per line) to adminlist.txt so /party, /ph,"
  echo "   /ttt_*, /flood, and /dr commands work in-game."
  if [[ "$mod" == "all" ]]; then
    echo ""
    echo " 5-Mod Coexistence (WorldActivationMode = TttWorldNamesOnly):"
    echo "   - PartyHub  : [F2] or /party  (0 arenas, 0 ZDOs; [Shift+F2] -> vanilla ConnectPanel)"
    echo "   - Prop Hunt : [F4] or /ph     (NE sky sector  4096, 5600,  4096)"
    echo "   - TTT       : [F6] or /ttt_*  (SW sky sector -4096, 5600, -4096; TTT* worlds or [F2] PartyHub)"
    echo "   - Flood     : [F7] or /flood  (NW sky sector -4096, 5600,  4096)"
    echo "   - Deathrun  : [F8] or /dr     (SE sky sector  4096, 5600, -4096)"
  fi
  echo "========================================================================"
}

# ==============================================================================
# Entrypoint
# ==============================================================================
if [[ $# -eq 0 ]]; then
  usage
  exit 0
fi

SUBCMD="$1"
shift

case "${SUBCMD}" in
  setup)
    cmd_setup "$@"
    ;;
  build)
    cmd_build "$@"
    ;;
  test)
    cmd_test "$@"
    ;;
  package)
    cmd_package "$@"
    ;;
  bundle-party-pack)
    cmd_bundle_party_pack "$@"
    ;;
  verify-coexistence)
    cmd_verify_coexistence "$@"
    ;;
  publish-thunderstore)
    cmd_publish_thunderstore "$@"
    ;;
  launch-macos)
    cmd_launch_macos "$@"
    ;;
  stage-server)
    cmd_stage_server "$@"
    ;;
  help|-h|--help)
    usage
    exit 0
    ;;
  *)
    printf '[party-mods][ERROR] Unknown command: %s\n\n' "${SUBCMD}" >&2
    usage >&2
    exit 2
    ;;
esac
