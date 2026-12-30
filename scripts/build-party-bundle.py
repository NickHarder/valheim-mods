#!/usr/bin/env python3
"""Build and self-verify the 5-Mod Valheim 1.0 Party Night Friend Bundles.

Uses Python 3 standard library only and emits strictly deterministic POSIX zip
archives into root ``dist/``:

  1. dist/ValheimPartySuite-AllInOne-<suite_ver>.zip (+ .sha256)
     100%-offline All-in-One Thunderstore-compatible mod archive containing all
     5 Release DLLs + pre-configured coexistence configs (including TTT
     ``WorldActivationMode = TttWorldNamesOnly`` and PartyHub ``MenuKey = F2``).

  2. dist/ValheimPartyNight-Profile.r2z (+ .sha256)
     1-click r2modman / Gale profile archive containing ``export.r2x`` pinning
     BepInExPack_Valheim 5.4.2360, Jotunn 2.30.3, and all 5 ``nharder-Valheim*``
     mods dynamically read from each submodule's ``packaging/manifest.json``,
     plus all 5 coexistence starter configs and 4 Live Balance Studio JSONs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import struct
import sys
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SUITE_VERSION = "1.1.0"
SUITE_PACKAGE_NAME = "ValheimPartySuite_AllInOne"
SUITE_WEBSITE_URL = "https://github.com/NickHarder/valheim-mods"
SUITE_DESCRIPTION = (
    "All-in-One Valheim 1.0 Party Night Suite: ValheimPartyHub [F2] + "
    "Prop Hunt [F4] + TTT [F6] + Flood [F7] + Deathrun [F8] with "
    "pre-configured coexistence settings."
)
PROFILE_NAME = "ValheimPartyNight"
MAX_DESCRIPTION_LEN = 250
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DETERMINISTIC_ZIP_DATETIME = (2026, 1, 1, 0, 0, 0)

BEPINEX_PKG_NAME = "denikson-BepInExPack_Valheim"
BEPINEX_VERSION = (5, 4, 2360)
JOTUNN_PKG_NAME = "ValheimModding-Jotunn"
JOTUNN_VERSION = (2, 30, 3)

REQUIRED_DEPENDENCIES = (
    f"{BEPINEX_PKG_NAME}-{BEPINEX_VERSION[0]}.{BEPINEX_VERSION[1]}.{BEPINEX_VERSION[2]}",
    f"{JOTUNN_PKG_NAME}-{JOTUNN_VERSION[0]}.{JOTUNN_VERSION[1]}.{JOTUNN_VERSION[2]}",
)


@dataclass(frozen=True)
class ModSpec:
    short_key: str
    mod_name: str
    submodule_dir: str
    default_namespace: str
    dist_zip_dll_entries: Tuple[str, ...]
    bundle_dll_entry: str
    config_entry: str


MOD_SPECS: Tuple[ModSpec, ...] = (
    ModSpec(
        short_key="prophunt",
        mod_name="ValheimPropHunt",
        submodule_dir="valheim-prop-hunt",
        default_namespace="nharder",
        dist_zip_dll_entries=("plugins/ValheimPropHunt/ValheimPropHunt.dll",),
        bundle_dll_entry="plugins/ValheimPropHunt/ValheimPropHunt.dll",
        config_entry="config/com.nharder.valheimprophunt.cfg",
    ),
    ModSpec(
        short_key="ttt",
        mod_name="ValheimTTT",
        submodule_dir="valheim-ttt",
        default_namespace="nharder",
        dist_zip_dll_entries=(
            "plugins/ValheimTTT.dll",
            "plugins/ValheimTTT/ValheimTTT.dll",
        ),
        bundle_dll_entry="plugins/ValheimTTT/ValheimTTT.dll",
        config_entry="config/com.valheimttt.mod.cfg",
    ),
    ModSpec(
        short_key="flood",
        mod_name="ValheimFlood",
        submodule_dir="valheim-flood",
        default_namespace="nharder",
        dist_zip_dll_entries=("plugins/ValheimFlood/ValheimFlood.dll",),
        bundle_dll_entry="plugins/ValheimFlood/ValheimFlood.dll",
        config_entry="config/com.nharder.valheimflood.cfg",
    ),
    ModSpec(
        short_key="deathrun",
        mod_name="ValheimDeathrun",
        submodule_dir="valheim-deathrun",
        default_namespace="nharder",
        dist_zip_dll_entries=("plugins/ValheimDeathrun/ValheimDeathrun.dll",),
        bundle_dll_entry="plugins/ValheimDeathrun/ValheimDeathrun.dll",
        config_entry="config/com.nharder.valheimdeathrun.cfg",
    ),
    ModSpec(
        short_key="partyhub",
        mod_name="ValheimPartyHub",
        submodule_dir="valheim-party-hub",
        default_namespace="nharder",
        dist_zip_dll_entries=("plugins/ValheimPartyHub/ValheimPartyHub.dll",),
        bundle_dll_entry="plugins/ValheimPartyHub/ValheimPartyHub.dll",
        config_entry="config/com.nharder.valheimpartyhub.cfg",
    ),
)


@dataclass
class ResolvedMod:
    spec: ModSpec
    namespace: str
    version_str: str
    version_tuple: Tuple[int, int, int]
    description: str
    dll_bytes: bytes
    dll_sha256: str
    dll_source: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_semver_triplet(version_str: str, label: str) -> Tuple[int, int, int]:
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version_str.strip())
    if not match:
        raise ValueError(
            f"{label}: expected strict major.minor.patch SemVer, got {version_str!r}"
        )
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def load_manifest_no_bom(manifest_path: Path, expected_name: str) -> dict:
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}")
    raw = manifest_path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"{manifest_path} must be UTF-8 without BOM")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid UTF-8/JSON in {manifest_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{manifest_path} root must be a JSON object")
    if data.get("name") != expected_name:
        raise ValueError(
            f"{manifest_path}: expected name {expected_name!r}, got {data.get('name')!r}"
        )
    return data


def read_thunderstore_namespace(mod_dir: Path, default_namespace: str) -> str:
    toml_path = mod_dir / "packaging" / "thunderstore.toml"
    if not toml_path.is_file():
        return default_namespace
    text = toml_path.read_text(encoding="utf-8")
    match = re.search(r'^\s*namespace\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1).strip() if match else default_namespace


def verify_pe_dll_bytes(data: bytes, label: str) -> None:
    if len(data) < 64:
        raise ValueError(f"{label}: DLL is empty or truncated ({len(data)} bytes)")
    if data[:2] != b"MZ":
        raise ValueError(f"{label}: DLL does not begin with PE 'MZ' magic bytes")


def read_dll_from_zip(zip_path: Path, candidate_entries: Sequence[str]) -> Tuple[bytes, str]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        for entry in candidate_entries:
            if entry in names:
                return zf.read(entry), entry
    raise FileNotFoundError(
        f"{zip_path}: none of expected DLL entries {list(candidate_entries)} found"
    )


def resolve_mod(root_dir: Path, spec: ModSpec) -> ResolvedMod:
    mod_dir = root_dir / spec.submodule_dir
    manifest_path = mod_dir / "packaging" / "manifest.json"
    manifest = load_manifest_no_bom(manifest_path, spec.mod_name)

    version_str = str(manifest.get("version_number", "")).strip()
    version_tuple = parse_semver_triplet(version_str, str(manifest_path))
    description = str(manifest.get("description", "")).strip()
    namespace = read_thunderstore_namespace(mod_dir, spec.default_namespace)

    deps = manifest.get("dependencies", [])
    if not isinstance(deps, list):
        raise ValueError(f"{manifest_path}: 'dependencies' must be a list")
    missing_deps = [d for d in REQUIRED_DEPENDENCIES if d not in deps]
    if missing_deps:
        raise ValueError(
            f"{manifest_path}: missing pinned dependencies: {', '.join(missing_deps)}"
        )

    exact_zip = mod_dir / "dist" / f"{spec.mod_name}-{version_str}.zip"
    release_dll = (
        mod_dir
        / "src"
        / spec.mod_name
        / "bin"
        / "Release"
        / "net48"
        / f"{spec.mod_name}.dll"
    )

    zip_dll_bytes: Optional[bytes] = None
    zip_source_desc: Optional[str] = None
    if exact_zip.is_file():
        zip_dll_bytes, matched_entry = read_dll_from_zip(
            exact_zip, spec.dist_zip_dll_entries
        )
        verify_pe_dll_bytes(zip_dll_bytes, f"{exact_zip.name}:{matched_entry}")
        zip_source_desc = f"{exact_zip.relative_to(root_dir)}:{matched_entry}"

    release_dll_bytes: Optional[bytes] = None
    if release_dll.is_file():
        release_dll_bytes = release_dll.read_bytes()
        verify_pe_dll_bytes(release_dll_bytes, str(release_dll.relative_to(root_dir)))

    if zip_dll_bytes is not None and release_dll_bytes is not None:
        zip_sha = sha256_bytes(zip_dll_bytes)
        rel_sha = sha256_bytes(release_dll_bytes)
        if zip_sha != rel_sha:
            raise ValueError(
                f"{spec.mod_name}: SHA-256 mismatch between dist zip DLL "
                f"({zip_source_desc}, {zip_sha[:12]}...) and Release DLL "
                f"({release_dll.relative_to(root_dir)}, {rel_sha[:12]}...). "
                f"Run './scripts/party-mods.sh package --mod {spec.short_key}' to refresh."
            )
        chosen_bytes = zip_dll_bytes
        chosen_sha = zip_sha
        chosen_source = f"{zip_source_desc} (parity verified vs Release net48 DLL)"
    elif zip_dll_bytes is not None:
        chosen_bytes = zip_dll_bytes
        chosen_sha = sha256_bytes(zip_dll_bytes)
        chosen_source = zip_source_desc or str(exact_zip)
    elif release_dll_bytes is not None:
        chosen_bytes = release_dll_bytes
        chosen_sha = sha256_bytes(release_dll_bytes)
        chosen_source = str(release_dll.relative_to(root_dir))
    else:
        raise FileNotFoundError(
            f"{spec.mod_name}: neither {exact_zip.relative_to(root_dir)} nor "
            f"{release_dll.relative_to(root_dir)} exists. "
            f"Run './scripts/party-mods.sh build --mod {spec.short_key}' and "
            f"'./scripts/party-mods.sh package --mod {spec.short_key}' first."
        )

    return ResolvedMod(
        spec=spec,
        namespace=namespace,
        version_str=version_str,
        version_tuple=version_tuple,
        description=description,
        dll_bytes=chosen_bytes,
        dll_sha256=chosen_sha,
        dll_source=chosen_source,
    )


def validate_png_256(data: bytes, label: str) -> None:
    if len(data) < 24 or data[:8] != PNG_SIGNATURE or data[12:16] != b"IHDR":
        raise ValueError(f"{label}: not a valid PNG image")
    width, height = struct.unpack(">II", data[16:24])
    if (width, height) != (256, 256):
        raise ValueError(f"{label}: expected 256x256 PNG, got {width}x{height}")


def _png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", crc)


def generate_fallback_icon_png() -> bytes:
    """Generate a crisp 256x256 RGBA PNG (Nordic shield + Bifrost arc + golden Viking crown)."""
    width = 256
    height = 256
    cx = 127.5
    cy = 127.5

    bifrost = (
        (235, 76, 66),
        (244, 152, 52),
        (247, 214, 72),
        (84, 206, 128),
        (68, 178, 242),
        (158, 110, 245),
    )

    rows = bytearray()
    for y in range(height):
        rows.append(0)  # PNG filter type 0 (None)
        dy = y - cy
        for x in range(width):
            dx = x - cx
            dist = math.hypot(dx, dy)

            # Deep fjord midnight background with subtle radial vignette
            t_bg = min(1.0, dist / 180.0)
            r = int(14 + (28 - 14) * (1.0 - t_bg))
            g = int(20 + (40 - 20) * (1.0 - t_bg))
            b = int(34 + (68 - 34) * (1.0 - t_bg))

            # Shield circle border (burnished gold)
            if 104.0 <= dist <= 114.0:
                shade = 0.85 + 0.15 * math.sin((x + y) * 0.06)
                r = int(226 * shade)
                g = int(178 * shade)
                b = int(72 * shade)
            elif dist < 104.0:
                # Inner midnight shield
                r, g, b = 18, 28, 48

                # Upper Bifrost rainbow arc
                if dy < 16.0 and 58.0 <= dist <= 94.0:
                    band_idx = min(
                        len(bifrost) - 1,
                        max(0, int((dist - 58.0) / ((94.0 - 58.0) / len(bifrost)))),
                    )
                    br, bg_, bb = bifrost[band_idx]
                    r, g, b = br, bg_, bb

                # Golden Viking Crown silhouette centered in shield
                in_crown_base = (-46.0 <= dx <= 46.0) and (20.0 <= dy <= 44.0)
                in_crown_band = (-48.0 <= dx <= 48.0) and (36.0 <= dy <= 46.0)
                in_left_spike = (-46.0 <= dx <= -16.0) and (
                    dy <= 20.0 and dy >= -18.0 + abs(dx + 31.0) * 2.5
                )
                in_mid_spike = (-20.0 <= dx <= 20.0) and (
                    dy <= 20.0 and dy >= -30.0 + abs(dx) * 2.4
                )
                in_right_spike = (16.0 <= dx <= 46.0) and (
                    dy <= 20.0 and dy >= -18.0 + abs(dx - 31.0) * 2.5
                )
                if (
                    in_crown_base
                    or in_crown_band
                    or in_left_spike
                    or in_mid_spike
                    or in_right_spike
                ):
                    r, g, b = 246, 202, 74
                    if in_crown_band:
                        r, g, b = 204, 148, 38
                    # Crown jewels
                    if math.hypot(dx, dy - 30.0) <= 5.0:
                        r, g, b = 228, 58, 68
                    elif math.hypot(dx + 26.0, dy - 30.0) <= 4.0:
                        r, g, b = 64, 186, 245
                    elif math.hypot(dx - 26.0, dy - 30.0) <= 4.0:
                        r, g, b = 82, 214, 134

            rows.extend((r, g, b, 255))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=9)
    return (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def resolve_icon_png(root_dir: Path) -> Tuple[bytes, str]:
    dedicated = root_dir / "assets" / "icon-all-in-one.png"
    partyhub_icon = root_dir / "valheim-party-hub" / "packaging" / "icon.png"

    if dedicated.is_file():
        data = dedicated.read_bytes()
        validate_png_256(data, str(dedicated.relative_to(root_dir)))
        if partyhub_icon.is_file():
            hub_bytes = partyhub_icon.read_bytes()
            dedicated_sha = sha256_bytes(data)
            hub_sha = sha256_bytes(hub_bytes)
            if dedicated_sha == hub_sha:
                raise ValueError(
                    f"{dedicated.relative_to(root_dir)} must have a distinct SHA-256 from "
                    f"{partyhub_icon.relative_to(root_dir)} (both are {dedicated_sha[:16]}...)"
                )
        return data, str(dedicated.relative_to(root_dir))

    fallback = generate_fallback_icon_png()
    validate_png_256(fallback, "generated fallback icon.png")
    return fallback, "generated 256x256 fallback PNG"


def build_suite_manifest_bytes(suite_version: str) -> bytes:
    if len(SUITE_DESCRIPTION) > MAX_DESCRIPTION_LEN:
        raise ValueError(
            f"Suite description exceeds {MAX_DESCRIPTION_LEN} chars ({len(SUITE_DESCRIPTION)})"
        )
    payload = {
        "name": SUITE_PACKAGE_NAME,
        "version_number": suite_version,
        "website_url": SUITE_WEBSITE_URL,
        "description": SUITE_DESCRIPTION,
        "dependencies": list(REQUIRED_DEPENDENCIES),
    }
    return (json.dumps(payload, indent=2) + "\n").encode("utf-8")


def build_suite_readme_bytes(root_dir: Path, mods: Sequence[ResolvedMod], suite_version: str) -> bytes:
    root_readme = root_dir / "README.md"
    if root_readme.is_file():
        content = root_readme.read_text(encoding="utf-8")
        if content.strip():
            return content.encode("utf-8")

    mod_lines = "\n".join(
        f"- **{m.spec.mod_name} `v{m.version_str}`**" for m in mods
    )
    fallback = (
        f"# Valheim Party Night Suite All-in-One (`v{suite_version}`)\n\n"
        "Pre-configured 5-mod Valheim 1.0 party suite with zero hotkey, RPC, ZDO, or sky-arena conflicts.\n\n"
        "## Included Mods\n"
        f"{mod_lines}\n\n"
        "## Quick Install (r2modman / Gale)\n"
        "1. Install `denikson-BepInExPack_Valheim` (`5.4.2360`) and `ValheimModding-Jotunn` (`2.30.3`).\n"
        f"2. Click **Settings -> Import local mod** and select `ValheimPartySuite-AllInOne-{suite_version}.zip`.\n"
        "3. Launch Valheim and press **`[F2]`** in-game to open the Party Night Command Center.\n"
        "   - Hold **`[Shift+F2]`** anytime to open vanilla Valheim's `ConnectPanel`.\n"
    )
    return fallback.encode("utf-8")


def build_suite_changelog_bytes(mods: Sequence[ResolvedMod], suite_version: str) -> bytes:
    lines = [
        f"# Changelog — Valheim Party Night Suite All-in-One (`v{suite_version}`)",
        "",
        f"## [{suite_version}] — 5-Mod Coexistence Friend Bundle",
        "",
        "### Bundled Mods (Verified Release DLLs)",
    ]
    for m in mods:
        lines.append(
            f"- **{m.spec.mod_name}** `v{m.version_str}` (`{m.namespace}-{m.spec.mod_name}`) — SHA-256 `{m.dll_sha256[:16]}`"
        )
    lines.extend(
        [
            "",
            "### Pinned Runtime Dependencies",
            f"- `{BEPINEX_PKG_NAME}` `{BEPINEX_VERSION[0]}.{BEPINEX_VERSION[1]}.{BEPINEX_VERSION[2]}`",
            f"- `{JOTUNN_PKG_NAME}` `{JOTUNN_VERSION[0]}.{JOTUNN_VERSION[1]}.{JOTUNN_VERSION[2]}`",
            "",
            "### Pre-Configured Coexistence Defaults",
            "- `config/com.nharder.valheimpartyhub.cfg`: `[General]` (`MenuKey = F2` with `[Shift+F2]` vanilla ConnectPanel pass-through, `UiScale = 1.0`), `[Playlist]` (`IntermissionSeconds = 10`, `BarrierTimeoutSeconds = 6`), `[Podium]` (`PodiumSeconds = 15`, `EnablePodiumEmotes = true`), `[Scoring]` (`FinalLegDoubleCrowns = true`, `CrownLeaderBounty = true`), `[UI]` (`EnableLeaderCrown = true`), `[Permissions]` (`AdminSteamIds =`).",
            "- `config/com.valheimttt.mod.cfg`: `WorldActivationMode = TttWorldNamesOnly` so TTT stays cleanly dormant on survival worlds until launched on a `TTT*` world or via `[F2]` Party Night Hub.",
            "- `config/com.nharder.valheimprophunt.cfg`: NE quadrant `(4096, 5600, 4096)`, `MenuKey = F4`.",
            "- `config/com.nharder.valheimflood.cfg`: NW quadrant `(-4096, 5600, 4096)`, `MenuKey = F7`.",
            "- `config/com.nharder.valheimdeathrun.cfg`: SE quadrant `(4096, 5600, -4096)`, `MenuKey = F8`.",
            "",
        ]
    )
    return "\n".join(lines).encode("utf-8")


def build_coexistence_configs() -> Dict[str, bytes]:
    prophunt_cfg = """## Starter coexistence configuration for ValheimPropHunt (com.nharder.valheimprophunt)
## Bundled by scripts/build-party-bundle.py — safe to customize.

[Timers]

## Duration (seconds) of the pre-round hiding phase while Seekers are blindfolded.
PreHideSeconds = 35

## Duration (seconds) of the active hunt phase.
ActiveHuntSeconds = 240

## Duration (seconds) to display round results before resetting.
RoundEndSeconds = 12

[Arena]

## NE coexistence quadrant sky arena X coordinate (default: 4096).
ArenaCenterX = 4096

## NE coexistence quadrant sky arena Z coordinate (default: 4096).
ArenaCenterZ = 4096

## Sky arena altitude clearing vanilla dungeons (default: 5600).
ArenaAltitudeY = 5600

[Controls]

## Key pressed to toggle the Prop Hunt lobby/match menu (default: F4).
MenuKey = F4
"""

    ttt_cfg = """## Starter coexistence configuration for ValheimTTT (com.valheimttt.mod)
## Bundled by scripts/build-party-bundle.py — safe to customize.

[General]

## Master toggle for ValheimTTT mode.
Enabled = true

## World activation guard:
##   TttWorldNamesOnly -> ONLY activates on worlds named TTT*, *TTT, *_TTT*, or *-TTT*
##                        (Recommended for 5-mod coexistence! PartyHub [F2] can still
##                        runtime-activate TTT on any survival world during a playlist.)
WorldActivationMode = TttWorldNamesOnly

## Prevent overwriting world and player saves while an active TTT session is running.
BlockWorldSavesInTtt = true

[Rounds]

## Minimum connected players to start a TTT round (set 2 for small-group testing).
MinPlayers = 4

[Voice]

## Server UDP voice relay port (forward 2458/udp alongside 2456-2457/udp).
VoiceUdpPort = 2458

## External public IP or DNS hostname for Docker/NAT/VPS hosting (leave blank for LAN).
VoicePublicHost =

## External UDP voice port advertised to clients.
VoicePublicPort = 2458
"""

    flood_cfg = """## Starter coexistence configuration for ValheimFlood (com.nharder.valheimflood)
## Bundled by scripts/build-party-bundle.py — safe to customize.

[Hotkeys]

## Toggle the ValheimFlood Host Menu modal (default: F7).
MenuKey = F7

## Toggle the Haldor Gold Build & Weapon Shop modal (default: N).
ShopKey = N

## Toggle the ValheimFlood match scoreboard overlay (default: O).
ScoreboardKey = O

## Trigger active utility: Basalt Bomb or Deck Plank Repair (default: P).
UtilityKey = P

[WorldSector]

## NW coexistence quadrant sky basin X coordinate (default: -4096).
BasinCenterX = -4096

## Sky basin floor Y elevation clearing dungeons and terrain (default: 5600).
BasinFloorY = 5600

## NW coexistence quadrant sky basin Z coordinate (default: 4096).
BasinCenterZ = 4096

[MatchDefaults]

## Default ValheimFlood game mode selected in the Host Menu.
DefaultMode = ClassicFlood

## Default Sky Basin blueprint name.
DefaultBasinName = MeadhallBasin

[Server]

## Automatically sweep orphaned vf_round_piece ZDOs in the NW sky sector on boot.
AutoCleanupOrphansOnBoot = true
"""

    deathrun_cfg = """## Starter coexistence configuration for ValheimDeathrun (com.nharder.valheimdeathrun)
## Bundled by scripts/build-party-bundle.py — safe to customize.

[Controls]

## Opens the ValheimDeathrun Host Setup & Live Balance Studio modal (default: F8).
MenuKey = F8

## Toggles the Deathrun round scoreboard and Personal Best overlay (default: F9).
ScoreboardKey = F9

## Context action key: trap lever, grapple cast, barricade repair, or MelonBomb drop (default: L).
ActionKey = L

## Secondary context key: spectator cycle, Undead class cycle, or basalt pad (default: Semicolon).
SecondaryKey = Semicolon

[SkyArena]

## SE coexistence quadrant sky arena origin X coordinate (default: 4096).
CourseCenterX = 4096

## SE coexistence quadrant sky arena origin Y altitude (default: 5600).
CourseAltitudeY = 5600

## SE coexistence quadrant sky arena origin Z coordinate (default: -4096).
CourseCenterZ = -4096

[Match]

## Default game mode when starting a match without an explicit mode argument.
DefaultGameMode = LokisGauntlet

## Default embedded course blueprint for Loki's Gauntlet.
DefaultCourseName = BifrostRun

[Safety]

## Persist pre-match player inventory/position snapshots to disk for crash recovery on rejoin.
EnableCrashRecoverySnapshots = true
"""

    partyhub_cfg = """## Starter coexistence configuration for ValheimPartyHub (com.nharder.valheimpartyhub)
## Bundled by scripts/build-party-bundle.py — safe to customize.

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
"""

    return {
        "config/com.nharder.valheimprophunt.cfg": prophunt_cfg.encode("utf-8"),
        "config/com.valheimttt.mod.cfg": ttt_cfg.encode("utf-8"),
        "config/com.nharder.valheimflood.cfg": flood_cfg.encode("utf-8"),
        "config/com.nharder.valheimdeathrun.cfg": deathrun_cfg.encode("utf-8"),
        "config/com.nharder.valheimpartyhub.cfg": partyhub_cfg.encode("utf-8"),
    }


def _load_optional_json_template(candidates: Sequence[Path], fallback_obj: dict) -> bytes:
    for path in candidates:
        if path.is_file():
            raw = path.read_bytes()
            if raw.startswith(b"\xef\xbb\xbf"):
                raw = raw[3:]
            parsed = json.loads(raw.decode("utf-8"))
            if isinstance(parsed, dict):
                return (json.dumps(parsed, indent=2) + "\n").encode("utf-8")
    return (json.dumps(fallback_obj, indent=2) + "\n").encode("utf-8")


def build_default_balance_jsons(root_dir: Path) -> Dict[str, bytes]:
    prophunt_default = {
        "SchemaVersion": 1,
        "TackleDashDistance": 4.2,
        "TackleLungeDurationSec": 0.12,
        "TackleHitRadiusMeters": 3.2,
        "TackleSlowMultiplier": 0.2,
        "TacklePushForce": 12.0,
        "MuninCampRadiusMeters": 2.5,
        "MuninVisitDurationSec": 6.0,
        "MuninSurvivalScoreBonus": 40.0,
        "HuginBaitCooldownSec": 20.0,
        "ForsakenHiderNearChargePerSec": 4.0,
        "ForsakenSeekerPassiveChargePerSec": 1.5,
        "ForsakenTauntChargeGain": 25.0,
        "ForsakenHitChargeGain": 40.0,
        "ForsakenTackleChargeGain": 35.0,
        "EikthyrSpeedMultiplier": 1.22,
        "BonemassWhiffMultiplier": 0.4,
        "PortalCooldownSec": 12.0,
        "PortalArrivalOffsetMeters": 2.2,
        "MeadCooldownSec": 25.0,
        "MeadBuffDurationSec": 8.0,
        "LightfootJumpMultiplier": 1.45,
        "RatatoskSpeedMultiplier": 1.18,
        "FreezeTagThawRadiusMeters": 3.0,
        "FreezeTagThawDurationSec": 2.0,
        "MaxHiderSpeedMultiplier": 1.55,
        "BotSeekerSpeed": 5.8,
        "BotSeekerVisionRange": 9.0,
        "BotSeekerSwingCooldownSec": 2.2,
        "BotHiderScurrySpeed": 5.2,
        "BotHiderFleeSpeed": 6.6,
        "BotHiderSmokeFleeCooldownSec": 10.0,
        "WispHuntBotVisionRange": 5.5,
        "FogBotVisionRange": 6.5,
        "GuessWhoDefaultNpcCount": 30,
        "GuessWhoBodySwapRangeMeters": 5.0,
        "GuessWhoBodySwapCooldownSec": 4.0,
        "GuessWhoInnocentWhiffMultiplier": 1.5,
        "GuessWhoScatterRadiusMeters": 10.0,
        "GuessWhoScatterDurationSec": 3.5,
        "GuessWhoTaskCount": 3,
        "GuessWhoTaskScoreBonus": 30.0,
        "GuessWhoNpcJogChance": 0.14,
        "GuessWhoNpcSocialClusterChance": 0.25,
        "GuessWhoNpcFakeTaskChance": 0.22,
        "FootprintLifetimeSec": 3.5,
        "HearthDryRadiusMeters": 4.0,
        "MirageSwapCooldownSec": 18.0,
        "BeehiveDistractionDurationSec": 2.5,
        "WardBellCooldownSec": 35.0,
        "WardBellRadiusMeters": 11.0,
        "WardBellForsakenGrant": 35.0,
    }

    ttt_default = {
        "SchemaVersion": 1,
        "Weapons": {},
        "MeadHealHp": 15.0,
        "MeadDelaySec": 8.0,
        "MeadPoisonDps": 10.5,
        "MeadPoisonDurationSec": 10.0,
        "RavenFlightSec": 6.0,
        "RavenCooldownSec": 25.0,
        "RavenUses": 2,
        "RavenTetherRadius": 32.0,
        "WardRadiusMeters": 14.0,
        "WardCooldownSec": 4.0,
        "C4BlastRadius": 12.0,
        "C4BaseDamage": 250.0,
        "MediumEchoRange": 22.0,
        "MediumEchoInterval": 10.0,
        "MediumWitnessRadius": 14.0,
        "CinderStormInterval": 28.0,
        "CinderStormDuration": 10.0,
        "CinderStormDps": 3.0,
        "DraugrRiseDelaySec": 45.0,
        "DraugrMaxThralls": 4,
        "JackalKillsPerCredit": 2,
        "JackalAllowedShopItemIds": [
            "TTT_BodyArmor",
            "TTT_Radar",
            "TTT_Teleporter",
            "TTT_AssassinDagger",
            "TTT_SilencedBow",
            "TTT_FlareGun",
            "TTT_Disguiser",
            "TTT_OdinRavenHorn",
        ],
        "PocketPortalDurationSec": 25.0,
        "PocketPortalMaxTransits": 4,
        "TarFlaskSlowMultiplier": 0.65,
        "TarFlaskDurationSec": 5.0,
        "TarFlaskRadiusMeters": 4.0,
        "TarFlaskIgnitionBonusDamage": 45.0,
        "FramingVialTagRangeMeters": 3.0,
        "FramingVialTagWindowSec": 45.0,
        "FramingVialFalseDnaDurationSec": 40.0,
        "HearthRestedRadiusMeters": 4.5,
        "HearthRestedGatherSec": 6.0,
        "HearthRestedMistPierceMeters": 4.0,
        "HearthRestedEnabled": True,
        "MusicStingersEnabled": True,
        "TacticalRadarEnabled": True,
    }

    flood_default = {
        "SchemaVersion": 2,
        "BuildDurationSec": 90.0,
        "TeamBuildDurationSec": 105.0,
        "FloodRiseDurationSec": 15.0,
        "FightDurationSec": 180.0,
        "DrakkarPrepDurationSec": 20.0,
        "DrakkarFightDurationSec": 300.0,
        "RoundEndDurationSec": 15.0,
        "WaterHazardDps": 25.0,
        "BasaltPadLifetimeSec": 8.0,
        "BasaltBombCooldownSec": 20.0,
        "PlankRepairDurationSec": 2.5,
        "PlankRepairCooldownSec": 15.0,
        "PlankRepairHullFraction": 0.12,
        "PlankRepairRudderFraction": 0.2,
        "PowderKegHullDamageFraction": 0.4,
        "DrakkarHullHp": 2500.0,
        "DrakkarMastStageHp": 600.0,
        "DrakkarRudderHp": 450.0,
        "DrakkarKegHp": 200.0,
        "KarveHullHp": 1200.0,
        "KarveMastStageHp": 350.0,
        "KarveRudderHp": 250.0,
        "KarveKegHp": 150.0,
        "StartingGold": 500,
        "DamagePerGold": 3,
        "SurvivalGoldAmount": 15,
        "SurvivalGoldIntervalSec": 10.0,
        "RoundWinBonus": 200,
        "ParticipationFloorThreshold": 200,
        "ParticipationFloorBonus": 75,
        "MaxPiecesPerTeam": 60,
        "RoundsPerMatch": 5,
        "CatapultReloadSec": 6.0,
        "BotFireIntervalSec": 3.2,
        "EnableDynamicMusicAndIndoorAudio": True,
        "EnableTacticalMinimapRadar": True,
        "EnableStarterRaftBlueprints": True,
        "EnableAutoLifeRaftSafetyNet": True,
        "EnableLeviathanIslandTwist": True,
        "LeviathanBreachTimeSec": 90.0,
        "LeviathanBarnacleGoldBonus": 125,
        "LeviathanDiveDelaySec": 12.0,
        "EnableYardarmGrappleAndHarpoonWinch": True,
        "YardarmGrappleMaxLength": 32.0,
        "HarpoonWinchDurationSec": 10.0,
        "HarpoonWinchForce": 18500.0,
        "EnableMaelstromWhirlpool": True,
        "MaelstromRadiusMeters": 55.0,
        "MaelstromEyeRadiusMeters": 14.0,
        "MaelstromEyeCrushDps": 60.0,
        "EnableBoilingScaldTide": True,
        "BoilingScaldHullDps": 5.0,
        "EnableFlotsamAndGjallOvertime": True,
        "FlotsamSpawnIntervalSec": 45.0,
        "OvertimeGjallCount": 2,
        "EnableOdinWindSqualls": True,
        "WindSquallIntervalSec": 50.0,
        "WindSquallDurationSec": 20.0,
        "WindSquallGaleIntensity": 0.95,
    }

    deathrun_default = {
        "SchemaVersion": 1,
        "PrepDurationSec": 8.0,
        "GauntletDurationSec": 240.0,
        "FinaleSelectDurationSec": 12.0,
        "FinaleDuelDurationSec": 60.0,
        "RoundEndDurationSec": 10.0,
        "CheckpointLives": 0,
        "LokiRatioThreshold": 8,
        "LokiCatwalkSpeedMultiplier": 1.45,
        "RunnerAirControl": 0.65,
        "RunnerStaminaCostMultiplier": 0.25,
        "TrapCooldownScale": 1.0,
        "ThorTelegraphSec": 1.2,
        "BotLokiReactionDelaySec": 0.28,
        "SiegeFortifyDurationSec": 60.0,
        "SiegeNightDurationSec": 180.0,
        "SiegeExtractionDurationSec": 25.0,
        "SiegeStartingNails": 200,
        "SiegeRepairCostNails": 8,
        "SiegeRepairHpAmount": 80.0,
        "SiegeUndeadRespawnSec": 5.0,
        "SiegeHordeScale": 1.0,
        "DerbyDurationSec": 90.0,
        "DerbySuddenDeathSec": 20.0,
        "DerbyBombFuseSec": 2.0,
        "DerbyDefaultBlastRange": 2,
        "DerbyDefaultMaxBombs": 1,
        "DerbyPowerupDropChance": 0.28,
        "DerbyKnockbackMultiplier": 2.6,
        "BasaltPadLifetimeSec": 8.0,
        "DerbyBasaltPadLifetimeSec": 10.0,
        "CrowbarShoveMultiplier": 2.4,
    }

    return {
        "config/ValheimPropHunt/PropHuntBalance.json": _load_optional_json_template(
            (root_dir / "valheim-prop-hunt" / "packaging" / "PropHuntBalance.json",),
            prophunt_default,
        ),
        "config/ValheimTTT/WeaponAndGadgetBalance.json": _load_optional_json_template(
            (root_dir / "valheim-ttt" / "packaging" / "WeaponAndGadgetBalance.json",),
            ttt_default,
        ),
        "config/ValheimFlood/FloodBalance.json": _load_optional_json_template(
            (root_dir / "valheim-flood" / "packaging" / "FloodBalance.json",),
            flood_default,
        ),
        "config/ValheimDeathrun/DeathrunBalance.json": _load_optional_json_template(
            (root_dir / "valheim-deathrun" / "packaging" / "DeathrunBalance.json",),
            deathrun_default,
        ),
    }


def build_export_r2x_bytes(mods: Sequence[ResolvedMod]) -> Tuple[bytes, List[Tuple[str, Tuple[int, int, int]]]]:
    pinned: List[Tuple[str, Tuple[int, int, int]]] = [
        (BEPINEX_PKG_NAME, BEPINEX_VERSION),
        (JOTUNN_PKG_NAME, JOTUNN_VERSION),
    ]
    for m in mods:
        pinned.append((f"{m.namespace}-{m.spec.mod_name}", m.version_tuple))

    lines = [f"profileName: {PROFILE_NAME}", "mods:"]
    for pkg_name, (major, minor, patch) in pinned:
        lines.extend(
            [
                f"  - name: {pkg_name}",
                "    version:",
                f"      major: {major}",
                f"      minor: {minor}",
                f"      patch: {patch}",
                "    enabled: true",
            ]
        )
    lines.append("")
    return "\n".join(lines).encode("utf-8"), pinned


def write_deterministic_zip(zip_path: Path, entries: Sequence[Tuple[str, bytes]]) -> Tuple[str, Path]:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = zip_path.parent / f".{zip_path.name}.tmp"

    for arcname, _ in entries:
        if "\\" in arcname or arcname.startswith("/"):
            raise ValueError(f"Archive path must be relative POSIX forward-slash: {arcname!r}")

    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for arcname, data in entries:
                info = zipfile.ZipInfo(filename=arcname, date_time=DETERMINISTIC_ZIP_DATETIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3  # Unix / POSIX
                info.external_attr = 0o644 << 16
                zf.writestr(info, data)
        os.replace(tmp_path, zip_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise

    digest = sha256_file(zip_path)
    sha_path = Path(f"{zip_path}.sha256")
    sha_path.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    return digest, sha_path


def verify_sha256_sidecar(archive_path: Path, sha_path: Path) -> str:
    actual = sha256_file(archive_path)
    recorded = sha_path.read_text(encoding="utf-8").strip()
    expected = f"{actual}  {archive_path.name}"
    if recorded != expected:
        raise ValueError(
            f"SHA-256 sidecar mismatch for {archive_path.name}: {recorded!r} != {expected!r}"
        )
    return actual


def verify_all_in_one_zip(
    zip_path: Path,
    sha_path: Path,
    expected_entries: Sequence[Tuple[str, bytes]],
    mods: Sequence[ResolvedMod],
    suite_version: str,
    root_dir: Optional[Path] = None,
) -> str:
    zip_sha = verify_sha256_sidecar(zip_path, sha_path)
    expected_map = dict(expected_entries)

    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"{zip_path.name}: corrupt CRC in member {bad!r}")

        names = zf.namelist()
        for name in names:
            if "\\" in name or name.startswith("/"):
                raise ValueError(f"{zip_path.name}: non-POSIX entry path {name!r}")

        if sorted(names) != sorted(expected_map.keys()):
            raise ValueError(
                f"{zip_path.name}: entry mismatch. Expected {sorted(expected_map.keys())}, got {sorted(names)}"
            )

        manifest_raw = zf.read("manifest.json")
        if manifest_raw.startswith(b"\xef\xbb\xbf"):
            raise ValueError(f"{zip_path.name}: manifest.json must not contain a UTF-8 BOM")
        manifest = json.loads(manifest_raw.decode("utf-8"))
        if manifest.get("name") != SUITE_PACKAGE_NAME:
            raise ValueError(f"{zip_path.name}: unexpected manifest name {manifest.get('name')!r}")
        if manifest.get("version_number") != suite_version:
            raise ValueError(
                f"{zip_path.name}: manifest version {manifest.get('version_number')!r} != {suite_version!r}"
            )
        if manifest.get("website_url") != SUITE_WEBSITE_URL:
            raise ValueError(f"{zip_path.name}: unexpected website_url {manifest.get('website_url')!r}")
        for dep in REQUIRED_DEPENDENCIES:
            if dep not in manifest.get("dependencies", []):
                raise ValueError(f"{zip_path.name}: manifest missing dependency {dep!r}")

        zip_icon_bytes = zf.read("icon.png")
        validate_png_256(zip_icon_bytes, f"{zip_path.name}:icon.png")
        zip_icon_sha = sha256_bytes(zip_icon_bytes)

        if root_dir is not None:
            dedicated_icon = root_dir / "assets" / "icon-all-in-one.png"
            partyhub_icon = root_dir / "valheim-party-hub" / "packaging" / "icon.png"
            if dedicated_icon.is_file():
                dedicated_bytes = dedicated_icon.read_bytes()
                validate_png_256(dedicated_bytes, str(dedicated_icon.relative_to(root_dir)))
                dedicated_sha = sha256_bytes(dedicated_bytes)
                if zip_icon_sha != dedicated_sha:
                    raise ValueError(
                        f"{zip_path.name}: icon.png SHA-256 ({zip_icon_sha[:16]}...) does not match "
                        f"assets/icon-all-in-one.png ({dedicated_sha[:16]}...)"
                    )
            if partyhub_icon.is_file():
                partyhub_sha = sha256_bytes(partyhub_icon.read_bytes())
                if zip_icon_sha == partyhub_sha:
                    raise ValueError(
                        f"{zip_path.name}: icon.png SHA-256 ({zip_icon_sha[:16]}...) must NOT equal "
                        f"valheim-party-hub/packaging/icon.png ({partyhub_sha[:16]}...)"
                    )

        for m in mods:
            archived_dll = zf.read(m.spec.bundle_dll_entry)
            verify_pe_dll_bytes(archived_dll, f"{zip_path.name}:{m.spec.bundle_dll_entry}")
            archived_sha = sha256_bytes(archived_dll)
            if archived_sha != m.dll_sha256:
                raise ValueError(
                    f"{zip_path.name}: SHA-256 mismatch for {m.spec.bundle_dll_entry} "
                    f"(archived={archived_sha}, source={m.dll_sha256})"
                )

        ttt_cfg = zf.read("config/com.valheimttt.mod.cfg").decode("utf-8")
        if "WorldActivationMode = TttWorldNamesOnly" not in ttt_cfg:
            raise ValueError(f"{zip_path.name}: com.valheimttt.mod.cfg missing WorldActivationMode = TttWorldNamesOnly")

        phub_cfg = zf.read("config/com.nharder.valheimpartyhub.cfg").decode("utf-8")
        for stale_header in ("[Controls]", "[Intermission]"):
            if stale_header in phub_cfg:
                raise ValueError(
                    f"{zip_path.name}: com.nharder.valheimpartyhub.cfg contains stale header {stale_header!r}"
                )
        for required_line in (
            "[General]",
            "MenuKey = F2",
            "UiScale = 1.0",
            "[Playlist]",
            "IntermissionSeconds = 10",
            "BarrierTimeoutSeconds = 6",
            "[Podium]",
            "PodiumSeconds = 15",
            "EnablePodiumEmotes = true",
            "[Scoring]",
            "FinalLegDoubleCrowns = true",
            "CrownLeaderBounty = true",
            "[UI]",
            "EnableLeaderCrown = true",
            "[Permissions]",
            "AdminSteamIds =",
        ):
            if required_line not in phub_cfg:
                raise ValueError(f"{zip_path.name}: com.nharder.valheimpartyhub.cfg missing {required_line!r}")

    return zip_sha


def verify_r2z_profile(
    r2z_path: Path,
    sha_path: Path,
    expected_entries: Sequence[Tuple[str, bytes]],
    pinned_packages: Sequence[Tuple[str, Tuple[int, int, int]]],
    balance_keys: Sequence[str],
) -> str:
    r2z_sha = verify_sha256_sidecar(r2z_path, sha_path)
    expected_map = dict(expected_entries)

    with zipfile.ZipFile(r2z_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"{r2z_path.name}: corrupt CRC in member {bad!r}")

        names = zf.namelist()
        for name in names:
            if "\\" in name or name.startswith("/"):
                raise ValueError(f"{r2z_path.name}: non-POSIX entry path {name!r}")

        if sorted(names) != sorted(expected_map.keys()):
            raise ValueError(
                f"{r2z_path.name}: entry mismatch. Expected {sorted(expected_map.keys())}, got {sorted(names)}"
            )

        r2x_raw = zf.read("export.r2x")
        if r2x_raw.startswith(b"\xef\xbb\xbf"):
            raise ValueError(f"{r2z_path.name}: export.r2x must not contain a UTF-8 BOM")
        r2x_text = r2x_raw.decode("utf-8")
        if f"profileName: {PROFILE_NAME}" not in r2x_text:
            raise ValueError(f"{r2z_path.name}: export.r2x missing 'profileName: {PROFILE_NAME}'")

        if len(pinned_packages) != 7:
            raise ValueError(f"Expected 7 pinned packages in export.r2x, got {len(pinned_packages)}")

        for pkg_name, (major, minor, patch) in pinned_packages:
            block = (
                f"  - name: {pkg_name}\n"
                "    version:\n"
                f"      major: {major}\n"
                f"      minor: {minor}\n"
                f"      patch: {patch}\n"
                "    enabled: true"
            )
            if block not in r2x_text:
                raise ValueError(
                    f"{r2z_path.name}: export.r2x missing pinned package block for "
                    f"{pkg_name} {major}.{minor}.{patch}"
                )

        phub_cfg = zf.read("config/com.nharder.valheimpartyhub.cfg").decode("utf-8")
        for stale_header in ("[Controls]", "[Intermission]"):
            if stale_header in phub_cfg:
                raise ValueError(
                    f"{r2z_path.name}: com.nharder.valheimpartyhub.cfg contains stale header {stale_header!r}"
                )
        for required_header in ("[General]", "[Playlist]", "[Podium]", "[Scoring]", "[UI]", "[Permissions]"):
            if required_header not in phub_cfg:
                raise ValueError(
                    f"{r2z_path.name}: com.nharder.valheimpartyhub.cfg missing {required_header!r}"
                )

        for json_key in balance_keys:
            raw_json = zf.read(json_key)
            if raw_json.startswith(b"\xef\xbb\xbf"):
                raise ValueError(f"{r2z_path.name}: {json_key} must not contain a UTF-8 BOM")
            parsed = json.loads(raw_json.decode("utf-8"))
            if not isinstance(parsed, dict) or not parsed:
                raise ValueError(f"{r2z_path.name}: {json_key} must parse to a non-empty JSON object")

    return r2z_sha


def build_party_bundles(
    root_dir: Path,
    out_dir: Path,
    suite_version: str = DEFAULT_SUITE_VERSION,
) -> Tuple[Path, Path]:
    parse_semver_triplet(suite_version, "--suite-version")

    resolved_mods = [resolve_mod(root_dir, spec) for spec in MOD_SPECS]
    icon_bytes, icon_source = resolve_icon_png(root_dir)
    manifest_bytes = build_suite_manifest_bytes(suite_version)
    readme_bytes = build_suite_readme_bytes(root_dir, resolved_mods, suite_version)
    changelog_bytes = build_suite_changelog_bytes(resolved_mods, suite_version)
    configs = build_coexistence_configs()
    balance_jsons = build_default_balance_jsons(root_dir)
    export_r2x_bytes, pinned_packages = build_export_r2x_bytes(resolved_mods)

    # Artifact 1: Offline All-in-One Thunderstore zip
    aio_entries: List[Tuple[str, bytes]] = [
        ("manifest.json", manifest_bytes),
        ("icon.png", icon_bytes),
        ("README.md", readme_bytes),
        ("CHANGELOG.md", changelog_bytes),
    ]
    for m in resolved_mods:
        aio_entries.append((m.spec.bundle_dll_entry, m.dll_bytes))
    for cfg_key in (
        "config/com.nharder.valheimprophunt.cfg",
        "config/com.valheimttt.mod.cfg",
        "config/com.nharder.valheimflood.cfg",
        "config/com.nharder.valheimdeathrun.cfg",
        "config/com.nharder.valheimpartyhub.cfg",
    ):
        aio_entries.append((cfg_key, configs[cfg_key]))

    aio_zip_path = out_dir / f"ValheimPartySuite-AllInOne-{suite_version}.zip"
    _, aio_sha_path = write_deterministic_zip(aio_zip_path, aio_entries)
    aio_sha = verify_all_in_one_zip(
        aio_zip_path, aio_sha_path, aio_entries, resolved_mods, suite_version, root_dir=root_dir
    )

    # Artifact 2: 1-Click r2modman / Gale .r2z profile
    r2z_entries: List[Tuple[str, bytes]] = [("export.r2x", export_r2x_bytes)]
    for cfg_key in (
        "config/com.nharder.valheimprophunt.cfg",
        "config/com.valheimttt.mod.cfg",
        "config/com.nharder.valheimflood.cfg",
        "config/com.nharder.valheimdeathrun.cfg",
        "config/com.nharder.valheimpartyhub.cfg",
    ):
        r2z_entries.append((cfg_key, configs[cfg_key]))
    balance_keys = (
        "config/ValheimPropHunt/PropHuntBalance.json",
        "config/ValheimTTT/WeaponAndGadgetBalance.json",
        "config/ValheimFlood/FloodBalance.json",
        "config/ValheimDeathrun/DeathrunBalance.json",
    )
    for b_key in balance_keys:
        r2z_entries.append((b_key, balance_jsons[b_key]))

    r2z_path = out_dir / f"{PROFILE_NAME}-Profile.r2z"
    _, r2z_sha_path = write_deterministic_zip(r2z_path, r2z_entries)
    r2z_sha = verify_r2z_profile(
        r2z_path, r2z_sha_path, r2z_entries, pinned_packages, balance_keys
    )

    print("========================================================================")
    print(" Valheim Party Night Suite — Friend Bundle Builder (5-Mod Verified)")
    print("========================================================================")
    print("Resolved Submodule DLLs:")
    for m in resolved_mods:
        print(
            f"  [OK] {m.spec.mod_name:<16} v{m.version_str:<7} "
            f"sha256:{m.dll_sha256[:12]}  ({m.dll_source})"
        )
    print(f"  [OK] {'icon.png':<16} 256x256 ({icon_source})")
    print("")
    print("Emitted & Self-Verified Artifacts:")
    print(f"  1. {aio_zip_path}")
    print(f"     Sidecar : {aio_sha_path}")
    print(f"     SHA-256 : {aio_sha}")
    print(f"     Entries : {len(aio_entries)} POSIX files (5 DLLs + 5 configs + manifest/icon/docs)")
    print(f"  2. {r2z_path}")
    print(f"     Sidecar : {r2z_sha_path}")
    print(f"     SHA-256 : {r2z_sha}")
    print(f"     Entries : {len(r2z_entries)} POSIX files (export.r2x [7 pinned pkgs] + 5 configs + 4 balance JSONs)")
    print("========================================================================")
    return aio_zip_path, r2z_path


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build and self-verify the 5-mod Valheim Party Night Friend Bundles."
    )
    parser.add_argument(
        "--root-dir",
        type=Path,
        default=ROOT_DIR,
        help=f"Workspace root directory (default: {ROOT_DIR})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory for dist bundles (default: <root-dir>/dist)",
    )
    parser.add_argument(
        "--suite-version",
        default=DEFAULT_SUITE_VERSION,
        help=f"All-in-One suite SemVer version (default: {DEFAULT_SUITE_VERSION})",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    root_dir = args.root_dir.resolve()
    out_dir = args.out_dir.resolve() if args.out_dir else (root_dir / "dist")
    try:
        build_party_bundles(
            root_dir=root_dir,
            out_dir=out_dir,
            suite_version=args.suite_version,
        )
    except Exception as exc:
        print(f"[bundle-party-pack][ERROR] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
