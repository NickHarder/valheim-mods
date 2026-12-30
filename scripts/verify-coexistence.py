#!/usr/bin/env python3
"""
5-Mod coexistence, AppDomain bus & Friend Bundle parity verifier for the
Valheim Party Mods workspace:
  ValheimPropHunt + ValheimTTT + ValheimFlood + ValheimDeathrun + ValheimPartyHub.

Uses Python 3 standard library only.

Checks:
  1. Zero default hotkey collisions across all 5 mods (31 unique hotkeys) + ConnectPanel [Shift+F2] pass-through.
  2. 2D (X, Z) sky-arena & holding-room spatial isolation across 4 quadrants, 0-arena PartyHub, and 4-mod Minimap.UpdateExplore guards.
  3. 5 disjoint RPC prefixes (PH_, TTT_, VF_, DR_, PHUB_), 4+0 ZDO prefixes (0 ZDO writes in PartyHub),
     4-way AppDomain mutex + read-only PartyHub access, and Pure-BCL Providers/OnRoundCompleted bus.
  4. 5 individual Thunderstore zips + 5-DLL BepInEx staging parity + Friend Bundles
     (dist/ValheimPartySuite-AllInOne-1.1.0.zip with distinct 6th crest icon.png and
     dist/ValheimPartyNight-Profile.r2z).

Options:
  --allow-missing-bundles   Skip failure when root dist/ Friend Bundles have not yet been generated.
  -h, --help                Show this help text and exit.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import os
import re
import struct
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
PH_DIR = ROOT_DIR / "valheim-prop-hunt"
TTT_DIR = ROOT_DIR / "valheim-ttt"
FLOOD_DIR = ROOT_DIR / "valheim-flood"
DR_DIR = ROOT_DIR / "valheim-deathrun"
PHUB_DIR = ROOT_DIR / "valheim-party-hub"
ROOT_DIST_DIR = ROOT_DIR / "dist"

PH_CONFIG_CS = PH_DIR / "src" / "ValheimPropHunt" / "Config" / "PropHuntConfig.cs"
PH_STATE_CS = PH_DIR / "src" / "ValheimPropHunt" / "Core" / "PropHuntState.cs"
PH_BRIDGE_CS = PH_DIR / "src" / "ValheimPropHunt" / "Core" / "PartyHubBridge.cs"
PH_SRC_DIR = PH_DIR / "src" / "ValheimPropHunt"

TTT_CONFIG_CS = TTT_DIR / "src" / "ValheimTTT" / "Config" / "TttConfig.cs"
TTT_MODELS_CS = TTT_DIR / "src" / "ValheimTTT" / "Core" / "TttModels.cs"
TTT_HOLDING_CS = TTT_DIR / "src" / "ValheimTTT" / "Spectator" / "HoldingRoomManager.cs"
TTT_GATE_CS = TTT_DIR / "src" / "ValheimTTT" / "Config" / "TttSessionGate.cs"
TTT_BRIDGE_CS = TTT_DIR / "src" / "ValheimTTT" / "Core" / "PartyHubBridge.cs"
TTT_SRC_DIR = TTT_DIR / "src" / "ValheimTTT"

FLOOD_CONFIG_CS = FLOOD_DIR / "src" / "ValheimFlood" / "Config" / "FloodConfig.cs"
FLOOD_ENUMS_CS = FLOOD_DIR / "src" / "ValheimFlood" / "Core" / "FloodEnums.cs"
FLOOD_BRIDGE_CS = FLOOD_DIR / "src" / "ValheimFlood" / "Core" / "PartyHubBridge.cs"
FLOOD_SRC_DIR = FLOOD_DIR / "src" / "ValheimFlood"

DR_CONFIG_CS = DR_DIR / "src" / "ValheimDeathrun" / "Config" / "DeathrunConfig.cs"
DR_ENUMS_CS = DR_DIR / "src" / "ValheimDeathrun" / "Core" / "DeathrunEnums.cs"
DR_BRIDGE_CS = DR_DIR / "src" / "ValheimDeathrun" / "Core" / "PartyHubBridge.cs"
DR_SRC_DIR = DR_DIR / "src" / "ValheimDeathrun"

PHUB_CONFIG_CS = PHUB_DIR / "src" / "ValheimPartyHub" / "Config" / "PartyHubConfig.cs"
PHUB_ENUMS_CS = PHUB_DIR / "src" / "ValheimPartyHub" / "Core" / "PartyHubEnums.cs"
PHUB_BUS_CS = PHUB_DIR / "src" / "ValheimPartyHub" / "Core" / "PartyAppDomainBus.cs"
PHUB_CONNECT_PATCH_CS = PHUB_DIR / "src" / "ValheimPartyHub" / "Patches" / "ConnectPanelPatch.cs"
PHUB_SRC_DIR = PHUB_DIR / "src" / "ValheimPartyHub"

PH_HOTKEY_NAMES = (
    "MenuKey",
    "ScoreboardKey",
    "DisguiseKey",
    "RotateLeftKey",
    "RotateRightKey",
    "LockPositionKey",
    "TauntKey",
    "DecoyDropKey",
    "SmokePuffKey",
    "ReconKey",
    "TackleKey",
    "ForsakenSurgeKey",
)

TTT_HOTKEY_NAMES = (
    "ProximityPushToTalkKey",
    "TraitorRadioPushToTalkKey",
    "BuyMenuKey",
    "DisguiserKey",
    "InventoryKey",
    "CorpseDragKey",
    "CorpseBagKey",
    "HostMenuKey",
    "HelpKey",
    "CalloutWheelKey",
)

FLOOD_HOTKEY_NAMES = (
    "MenuKey",
    "ShopKey",
    "ScoreboardKey",
    "UtilityKey",
)

DR_HOTKEY_NAMES = (
    "MenuKey",
    "ScoreboardKey",
    "ActionKey",
    "SecondaryKey",
)

PHUB_HOTKEY_NAMES = (
    "MenuKey",
)

EXPECTED_MOD_HOTKEY_SETS: Dict[str, Set[str]] = {
    "ValheimPropHunt": {"F4", "F3", "G", "Q", "E", "F", "T", "X", "C", "R", "K", "U"},
    "ValheimTTT": {"V", "Y", "M", "B", "I", "H", "J", "F6", "F1", "Z"},
    "ValheimFlood": {"F7", "N", "O", "P"},
    "ValheimDeathrun": {"F8", "F9", "L", "SEMICOLON"},
    "ValheimPartyHub": {"F2"},
}

EXPECTED_TOTAL_UNIQUE_HOTKEYS = 31

EXPECTED_MUTEX_KEY = "ValheimPartyMods.ActiveGamemode"
EXPECTED_PROVIDERS_KEY = "ValheimPartyMods.Providers"
EXPECTED_ROUND_COMPLETED_KEY = "ValheimPartyMods.OnRoundCompleted"
EXPECTED_MUTEX_TOKENS = {
    "PropHunt": "PropHunt",
    "TTT": "TTT",
    "Flood": "Flood",
    "Deathrun": "Deathrun",
}

REQUIRED_DEPS = (
    "denikson-BepInExPack_Valheim-5.4.2360",
    "ValheimModding-Jotunn-2.30.3",
)

# (ModLabel, ModDir, ZipPrefix, ZipDllEntry, StagedRelPath, AllInOneDllEntry, ThunderstoreFullName)
ARCHIVE_SPECS = (
    (
        "ValheimPropHunt",
        PH_DIR,
        "ValheimPropHunt",
        "plugins/ValheimPropHunt/ValheimPropHunt.dll",
        "ValheimPropHunt/ValheimPropHunt.dll",
        "plugins/ValheimPropHunt/ValheimPropHunt.dll",
        "nharder-ValheimPropHunt",
    ),
    (
        "ValheimTTT",
        TTT_DIR,
        "ValheimTTT",
        "plugins/ValheimTTT.dll",
        "ValheimTTT/ValheimTTT.dll",
        "plugins/ValheimTTT/ValheimTTT.dll",
        "nharder-ValheimTTT",
    ),
    (
        "ValheimFlood",
        FLOOD_DIR,
        "ValheimFlood",
        "plugins/ValheimFlood/ValheimFlood.dll",
        "ValheimFlood/ValheimFlood.dll",
        "plugins/ValheimFlood/ValheimFlood.dll",
        "nharder-ValheimFlood",
    ),
    (
        "ValheimDeathrun",
        DR_DIR,
        "ValheimDeathrun",
        "plugins/ValheimDeathrun/ValheimDeathrun.dll",
        "ValheimDeathrun/ValheimDeathrun.dll",
        "plugins/ValheimDeathrun/ValheimDeathrun.dll",
        "nharder-ValheimDeathrun",
    ),
    (
        "ValheimPartyHub",
        PHUB_DIR,
        "ValheimPartyHub",
        "plugins/ValheimPartyHub/ValheimPartyHub.dll",
        "ValheimPartyHub/ValheimPartyHub.dll",
        "plugins/ValheimPartyHub/ValheimPartyHub.dll",
        "nharder-ValheimPartyHub",
    ),
)

ALL_IN_ONE_ZIP_NAME = "ValheimPartySuite-AllInOne-1.1.0.zip"
PROFILE_R2Z_NAME = "ValheimPartyNight-Profile.r2z"
ALL_IN_ONE_ICON_PATH = ROOT_DIR / "assets" / "icon-all-in-one.png"
PHUB_ICON_PATH = PHUB_DIR / "packaging" / "icon.png"

REQUIRED_R2Z_BALANCE_JSONS = (
    "config/ValheimPropHunt/PropHuntBalance.json",
    "config/ValheimTTT/WeaponAndGadgetBalance.json",
    "config/ValheimFlood/FloodBalance.json",
    "config/ValheimDeathrun/DeathrunBalance.json",
)

ZONE_SIZE_METERS = 64.0
MIN_ARENA_PAIR_DISTANCE_M = 8192.0
MIN_ARENA_ORIGIN_DISTANCE_M = 5000.0
MAX_ORIGIN_DISTANCE_M = 9500.0
MIN_HOLDING_DISTANCE_M = 1024.0
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# Strip C# // and /* */ comments while preserving string/char literals.
_CS_TOKEN_RE = re.compile(
    r'@"(?:""|[^"])*"'
    r'|"(?:\\.|[^"\\])*"'
    r"|'(?:\\.|[^'\\])*'"
    r"|//[^\n]*"
    r"|/\*.*?\*/",
    re.DOTALL,
)


@dataclass
class CheckResult:
    name: str
    passed: bool
    summary: str
    details: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


def strip_csharp_comments(source: str) -> str:
    def _replace(match: re.Match) -> str:
        tok = match.group(0)
        if tok.startswith("//"):
            return ""
        if tok.startswith("/*"):
            return "\n" * tok.count("\n")
        return tok

    return _CS_TOKEN_RE.sub(_replace, source)


def normalize_keycode(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.lower().startswith("unityengine."):
        cleaned = cleaned[len("unityengine.") :]
    if cleaned.lower().startswith("keycode."):
        cleaned = cleaned[len("keycode.") :]
    return cleaned.strip().upper()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_keycode_bindings(
    source: str,
    hotkey_names: Sequence[str],
    label: str,
    const_sources: Optional[Sequence[str]] = None,
) -> Tuple[Dict[str, str], List[str]]:
    found: Dict[str, str] = {}
    errors: List[str] = []
    clean_source = strip_csharp_comments(source)

    for name in hotkey_names:
        pattern = re.compile(
            rf"\b{re.escape(name)}\s*=\s*(?:Register\()?\s*\w+\.Bind\([^;]*?(?:UnityEngine\.)?KeyCode\.([A-Za-z0-9_]+)",
            re.DOTALL,
        )
        match = pattern.search(clean_source)
        if match:
            found[name] = normalize_keycode(match.group(1))
            continue

        # Fallback: resolve a const/static KeyCode identifier passed as the 3rd Bind() argument
        ident_pat = re.compile(
            rf'\b{re.escape(name)}\s*=\s*(?:Register\()?\s*\w+\.Bind\(\s*[^,]+,\s*[^,]+,\s*([A-Za-z_][A-Za-z0-9_.]*)',
            re.DOTALL,
        )
        ident_match = ident_pat.search(clean_source)
        resolved: Optional[str] = None
        if ident_match:
            ident_tail = ident_match.group(1).split(".")[-1]
            search_blobs = [clean_source] + [strip_csharp_comments(s) for s in (const_sources or ())]
            const_pat = re.compile(
                rf"\b{re.escape(ident_tail)}\s*=\s*(?:UnityEngine\.)?KeyCode\.([A-Za-z0-9_]+)"
            )
            for blob in search_blobs:
                cm = const_pat.search(blob)
                if cm:
                    resolved = normalize_keycode(cm.group(1))
                    break

        if resolved:
            found[name] = resolved
        else:
            errors.append(f"{label}: could not parse default KeyCode for {name}")

    return found, errors


def parse_ttt_hotkeys(source: str) -> Tuple[Dict[str, str], List[str]]:
    found: Dict[str, str] = {}
    errors: List[str] = []
    clean_source = strip_csharp_comments(source)
    for name in TTT_HOTKEY_NAMES:
        pattern = re.compile(
            rf'\b{re.escape(name)}\s*=\s*(?:Register\()?\s*\w+\.Bind\(\s*"[^"]+"\s*,\s*"{re.escape(name)}"\s*,\s*(?:(?:UnityEngine\.)?KeyCode\.([A-Za-z0-9_]+)|"([A-Za-z0-9_]+)")',
            re.DOTALL,
        )
        match = pattern.search(clean_source)
        if not match:
            errors.append(f"TttConfig.cs: could not parse default KeyCode for {name}")
        else:
            raw_key = match.group(1) or match.group(2) or ""
            found[name] = normalize_keycode(raw_key)
    return found, errors


def check_hotkeys() -> CheckResult:
    errors: List[str] = []
    details: List[str] = []

    config_files = (
        ("PropHuntConfig.cs", PH_CONFIG_CS),
        ("TttConfig.cs", TTT_CONFIG_CS),
        ("FloodConfig.cs", FLOOD_CONFIG_CS),
        ("DeathrunConfig.cs", DR_CONFIG_CS),
        ("PartyHubConfig.cs", PHUB_CONFIG_CS),
    )
    missing = [str(path) for _, path in config_files if not path.is_file()]
    if missing:
        return CheckResult(
            "Check 1: Default Hotkey Isolation",
            False,
            f"Missing {len(missing)} config file(s)",
            errors=[f"Missing config file: {p}" for p in missing],
        )

    phub_const_sources = [read_text(PHUB_ENUMS_CS)] if PHUB_ENUMS_CS.is_file() else []

    ph_keys, ph_errs = parse_keycode_bindings(read_text(PH_CONFIG_CS), PH_HOTKEY_NAMES, "PropHuntConfig.cs")
    ttt_keys, ttt_errs = parse_ttt_hotkeys(read_text(TTT_CONFIG_CS))
    flood_keys, flood_errs = parse_keycode_bindings(read_text(FLOOD_CONFIG_CS), FLOOD_HOTKEY_NAMES, "FloodConfig.cs")
    dr_keys, dr_errs = parse_keycode_bindings(read_text(DR_CONFIG_CS), DR_HOTKEY_NAMES, "DeathrunConfig.cs")
    phub_keys, phub_errs = parse_keycode_bindings(
        read_text(PHUB_CONFIG_CS),
        PHUB_HOTKEY_NAMES,
        "PartyHubConfig.cs",
        const_sources=phub_const_sources,
    )
    errors.extend(ph_errs)
    errors.extend(ttt_errs)
    errors.extend(flood_errs)
    errors.extend(dr_errs)
    errors.extend(phub_errs)

    mod_key_maps: List[Tuple[str, Dict[str, str]]] = [
        ("ValheimPropHunt", ph_keys),
        ("ValheimTTT", ttt_keys),
        ("ValheimFlood", flood_keys),
        ("ValheimDeathrun", dr_keys),
        ("ValheimPartyHub", phub_keys),
    ]

    by_mod_key: Dict[str, Dict[str, List[str]]] = {}
    for mod_name, bindings in mod_key_maps:
        key_map: Dict[str, List[str]] = {}
        for binding_name, key in bindings.items():
            key_map.setdefault(key, []).append(binding_name)
        by_mod_key[mod_name] = key_map

        formatted = ", ".join(f"{k}={v}" for k, v in bindings.items())
        details.append(f"{mod_name} ({len(bindings)}): {formatted}")

        for key, bound_names in sorted(key_map.items()):
            if len(bound_names) > 1:
                errors.append(f"{mod_name} internal hotkey collision on '{key}': {', '.join(bound_names)}")

        expected_set = EXPECTED_MOD_HOTKEY_SETS.get(mod_name)
        if expected_set is not None and set(key_map.keys()) != expected_set:
            missing_expected = sorted(expected_set - set(key_map.keys()))
            unexpected = sorted(set(key_map.keys()) - expected_set)
            errors.append(
                f"{mod_name} default hotkey set drift "
                f"(missing={missing_expected}, unexpected={unexpected})"
            )

    for (mod_a, _), (mod_b, _) in itertools.combinations(mod_key_maps, 2):
        overlap = sorted(set(by_mod_key[mod_a].keys()) & set(by_mod_key[mod_b].keys()))
        for key in overlap:
            errors.append(
                f"Cross-mod hotkey collision on '{key}': "
                f"{mod_a}({', '.join(by_mod_key[mod_a][key])}) vs "
                f"{mod_b}({', '.join(by_mod_key[mod_b][key])})"
            )

    all_unique_keys: Set[str] = set()
    for key_map in by_mod_key.values():
        all_unique_keys.update(key_map.keys())

    total_unique = len(all_unique_keys)
    details.append(
        f"Total unique default hotkeys: {total_unique} "
        f"({len(ph_keys)} PH + {len(ttt_keys)} TTT + {len(flood_keys)} Flood + "
        f"{len(dr_keys)} Deathrun + {len(phub_keys)} PartyHub)"
    )

    if total_unique != EXPECTED_TOTAL_UNIQUE_HOTKEYS:
        errors.append(
            f"Expected exactly {EXPECTED_TOTAL_UNIQUE_HOTKEYS} unique default hotkeys across 5 mods, got {total_unique}"
        )

    # Verify ConnectPanelPatch.cs has ConnectPanel target + LeftShift & RightShift pass-through
    if not PHUB_CONNECT_PATCH_CS.is_file():
        errors.append(f"Missing ConnectPanel pass-through patch: {PHUB_CONNECT_PATCH_CS.relative_to(ROOT_DIR)}")
    else:
        patch_src = strip_csharp_comments(read_text(PHUB_CONNECT_PATCH_CS))
        has_connect_panel = bool(re.search(r"\bConnectPanel\b", patch_src))
        has_left_shift = bool(re.search(r"\bLeftShift\b", patch_src))
        has_right_shift = bool(re.search(r"\bRightShift\b", patch_src))
        if not has_connect_panel:
            errors.append("ConnectPanelPatch.cs does not reference ConnectPanel")
        if not has_left_shift or not has_right_shift:
            errors.append("ConnectPanelPatch.cs must check both LeftShift and RightShift for [Shift+F2] pass-through")
        if has_connect_panel and has_left_shift and has_right_shift:
            details.append(
                f"ConnectPanel [Shift+F2] pass-through verified: {PHUB_CONNECT_PATCH_CS.relative_to(ROOT_DIR)}"
            )

    passed = len(errors) == 0
    summary = (
        f"0 collisions ({total_unique} unique: {len(ph_keys)} PH + {len(ttt_keys)} TTT + "
        f"{len(flood_keys)} Flood + {len(dr_keys)} DR + {len(phub_keys)} Hub [F2])"
        if passed
        else f"{len(errors)} hotkey error(s) detected"
    )
    return CheckResult("Check 1: Default Hotkey Isolation", passed, summary, details=details, errors=errors)


def parse_const_float(source: str, const_name: str, label: str) -> Tuple[Optional[float], Optional[str]]:
    pattern = re.compile(
        rf"\bconst\s+float\s+{re.escape(const_name)}\s*=\s*([+-]?\d+(?:\.\d+)?)f?\s*;",
    )
    match = pattern.search(source)
    if not match:
        return None, f"{label}: could not parse const float {const_name}"
    return float(match.group(1)), None


def parse_bound_float(
    source: str,
    field_name: str,
    label: str,
    const_sources: Optional[Sequence[Tuple[str, str]]] = None,
) -> Tuple[Optional[float], Optional[str]]:
    pattern = re.compile(
        rf'\b{re.escape(field_name)}\s*=\s*(?:Register\()?\s*config\.Bind\(\s*"[^"]+"\s*,\s*"{re.escape(field_name)}"\s*,\s*([^,\)\n]+)',
        re.DOTALL,
    )
    match = pattern.search(source)
    if not match:
        return None, f"{label}: could not parse float default for {field_name}"

    raw_expr = match.group(1).strip()
    num_match = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)f?", raw_expr)
    if num_match:
        return float(num_match.group(1)), None

    ident_match = re.fullmatch(r"(?:[A-Za-z_][A-Za-z0-9_]*\.)*([A-Za-z_][A-Za-z0-9_]*)", raw_expr)
    if ident_match and const_sources:
        const_name = ident_match.group(1)
        for const_label, const_src in const_sources:
            val, err = parse_const_float(const_src, const_name, const_label)
            if err is None and val is not None:
                return val, None
        return None, f"{label}: could not resolve constant identifier '{raw_expr}' for {field_name}"

    return None, f"{label}: unsupported float default expression '{raw_expr}' for {field_name}"


def iter_cs_files(base_dir: Path) -> List[Path]:
    files: List[Path] = []
    for root, dirs, filenames in os.walk(base_dir):
        dirs[:] = [d for d in dirs if d not in ("bin", "obj", ".git")]
        for fname in filenames:
            if fname.endswith(".cs"):
                files.append(Path(root) / fname)
    files.sort()
    return files


def check_spatial_isolation() -> CheckResult:
    errors: List[str] = []
    details: List[str] = []

    required_files = (
        PH_CONFIG_CS,
        TTT_CONFIG_CS,
        TTT_MODELS_CS,
        TTT_HOLDING_CS,
        FLOOD_CONFIG_CS,
        FLOOD_ENUMS_CS,
        DR_CONFIG_CS,
        DR_ENUMS_CS,
    )
    missing = [str(p) for p in required_files if not p.is_file()]
    if missing:
        return CheckResult(
            "Check 2: 2D Spatial Isolation",
            False,
            f"Missing {len(missing)} required spatial source file(s)",
            errors=[f"Missing file: {p}" for p in missing],
        )

    ph_src = read_text(PH_CONFIG_CS)
    ttt_src = read_text(TTT_CONFIG_CS)
    ttt_models_src = read_text(TTT_MODELS_CS)
    ttt_holding_src = read_text(TTT_HOLDING_CS)
    flood_cfg_src = read_text(FLOOD_CONFIG_CS)
    flood_enums_src = read_text(FLOOD_ENUMS_CS)
    dr_cfg_src = read_text(DR_CONFIG_CS)
    dr_enums_src = read_text(DR_ENUMS_CS)

    def _collect(val_err: Tuple[Optional[float], Optional[str]]) -> Optional[float]:
        val, err = val_err
        if err:
            errors.append(err)
        return val

    ph_x = _collect(parse_bound_float(ph_src, "ArenaCenterX", "PropHuntConfig.cs"))
    ph_y = _collect(parse_bound_float(ph_src, "ArenaAltitudeY", "PropHuntConfig.cs"))
    ph_z = _collect(parse_bound_float(ph_src, "ArenaCenterZ", "PropHuntConfig.cs"))

    ttt_x = _collect(parse_bound_float(ttt_src, "ArenaCenterX", "TttConfig.cs"))
    ttt_y = _collect(parse_bound_float(ttt_src, "ArenaElevationY", "TttConfig.cs"))
    ttt_z = _collect(parse_bound_float(ttt_src, "ArenaCenterZ", "TttConfig.cs"))

    flood_consts = (("FloodEnums.cs", flood_enums_src),)
    flood_x = _collect(parse_bound_float(flood_cfg_src, "BasinCenterX", "FloodConfig.cs", flood_consts))
    flood_y = _collect(parse_bound_float(flood_cfg_src, "BasinFloorY", "FloodConfig.cs", flood_consts))
    flood_z = _collect(parse_bound_float(flood_cfg_src, "BasinCenterZ", "FloodConfig.cs", flood_consts))

    dr_consts = (("DeathrunEnums.cs", dr_enums_src),)
    dr_x = _collect(parse_bound_float(dr_cfg_src, "CourseCenterX", "DeathrunConfig.cs", dr_consts))
    dr_y = _collect(parse_bound_float(dr_cfg_src, "CourseAltitudeY", "DeathrunConfig.cs", dr_consts))
    dr_z = _collect(parse_bound_float(dr_cfg_src, "CourseCenterZ", "DeathrunConfig.cs", dr_consts))

    hold_off_x = _collect(parse_const_float(ttt_models_src, "HoldingRoomOffsetX", "TttModels.cs"))
    hold_y = _collect(parse_const_float(ttt_models_src, "HoldingRoomY", "TttModels.cs"))
    hold_off_z = _collect(parse_const_float(ttt_models_src, "HoldingRoomOffsetZ", "TttModels.cs"))

    if "HoldingRoomOffsetX" not in ttt_holding_src or "HoldingRoomOffsetZ" not in ttt_holding_src:
        errors.append("HoldingRoomManager.cs does not reference HoldingRoomOffsetX/HoldingRoomOffsetZ")

    ocean_min_x = _collect(parse_const_float(flood_enums_src, "OceanScanMinX", "FloodEnums.cs"))
    ocean_max_x = _collect(parse_const_float(flood_enums_src, "OceanScanMaxX", "FloodEnums.cs"))
    ocean_min_z = _collect(parse_const_float(flood_enums_src, "OceanScanMinZ", "FloodEnums.cs"))
    ocean_max_z = _collect(parse_const_float(flood_enums_src, "OceanScanMaxZ", "FloodEnums.cs"))

    coords = (
        ph_x, ph_y, ph_z,
        ttt_x, ttt_y, ttt_z,
        flood_x, flood_y, flood_z,
        dr_x, dr_y, dr_z,
        hold_off_x, hold_y, hold_off_z,
    )
    if errors or any(v is None for v in coords):
        return CheckResult("Check 2: 2D Spatial Isolation", False, "Failed to parse spatial coordinates", errors=errors)

    assert ph_x is not None and ph_y is not None and ph_z is not None
    assert ttt_x is not None and ttt_y is not None and ttt_z is not None
    assert flood_x is not None and flood_y is not None and flood_z is not None
    assert dr_x is not None and dr_y is not None and dr_z is not None
    assert hold_off_x is not None and hold_y is not None and hold_off_z is not None

    hold_x = ttt_x + hold_off_x
    hold_z = ttt_z + hold_off_z

    arenas: List[Tuple[str, str, float, float, float]] = [
        ("PropHunt", "NE", ph_x, ph_y, ph_z),
        ("TTT", "SW", ttt_x, ttt_y, ttt_z),
        ("Flood", "NW", flood_x, flood_y, flood_z),
        ("Deathrun", "SE", dr_x, dr_y, dr_z),
    ]

    for label, quad, ax, ay, az in arenas:
        origin_dist = math.hypot(ax, az)
        details.append(
            f"{label:<10} ({quad}): ({ax:7.1f}, Y={ay:6.1f}, {az:7.1f}) | "
            f"origin dist={origin_dist:.1f}m ({origin_dist / ZONE_SIZE_METERS:.1f} zones)"
        )
        if origin_dist < MIN_ARENA_ORIGIN_DISTANCE_M or origin_dist >= MAX_ORIGIN_DISTANCE_M:
            errors.append(
                f"{label} arena radial distance {origin_dist:.1f}m outside "
                f"[{MIN_ARENA_ORIGIN_DISTANCE_M:.1f}m, {MAX_ORIGIN_DISTANCE_M:.1f}m)"
            )

    # Verify Flood deep-ocean scan bounds remain strictly inside NW quadrant (X < 0, Z > 0)
    if None not in (ocean_min_x, ocean_max_x, ocean_min_z, ocean_max_z):
        assert ocean_min_x is not None and ocean_max_x is not None
        assert ocean_min_z is not None and ocean_max_z is not None
        details.append(
            f"Flood Ocean (NW): X=[{ocean_min_x:.0f}, {ocean_max_x:.0f}], Z=[{ocean_min_z:.0f}, {ocean_max_z:.0f}]"
        )
        if not (ocean_min_x < ocean_max_x < 0.0 and 0.0 < ocean_min_z < ocean_max_z):
            errors.append(
                f"Flood deep-ocean scanner bounds X=[{ocean_min_x}, {ocean_max_x}], "
                f"Z=[{ocean_min_z}, {ocean_max_z}] are not strictly inside NW quadrant (X < 0, Z > 0)"
            )

    dist_hold_origin = math.hypot(hold_x, hold_z)
    details.append(
        f"{'TTT Hold':<10} (NE): ({hold_x:7.1f}, Y={hold_y:6.1f}, {hold_z:7.1f}) | "
        f"origin dist={dist_hold_origin:.1f}m ({dist_hold_origin / ZONE_SIZE_METERS:.1f} zones)"
    )
    if dist_hold_origin >= MAX_ORIGIN_DISTANCE_M:
        errors.append(
            f"TTT holding room radial distance {dist_hold_origin:.1f}m is >= {MAX_ORIGIN_DISTANCE_M:.1f}m"
        )

    pair_parts: List[str] = []
    min_pair_dist = float("inf")
    for (name_a, _, ax, _, az), (name_b, _, bx, _, bz) in itertools.combinations(arenas, 2):
        dist = math.hypot(ax - bx, az - bz)
        min_pair_dist = min(min_pair_dist, dist)
        pair_parts.append(f"{name_a}<->{name_b}={dist:.1f}m ({dist / ZONE_SIZE_METERS:.1f}z)")
        if dist < MIN_ARENA_PAIR_DISTANCE_M:
            errors.append(
                f"2D {name_a}<->{name_b} arena distance {dist:.1f}m is < {MIN_ARENA_PAIR_DISTANCE_M:.1f}m (128.0 zones)"
            )
    details.append("Primary 2D separations (6 pairs): " + ", ".join(pair_parts))

    hold_parts: List[str] = []
    min_hold_dist = float("inf")
    for name_a, _, ax, _, az in arenas:
        dist = math.hypot(hold_x - ax, hold_z - az)
        min_hold_dist = min(min_hold_dist, dist)
        hold_parts.append(f"Hold<->{name_a}={dist:.1f}m ({dist / ZONE_SIZE_METERS:.1f}z)")
        if dist < MIN_HOLDING_DISTANCE_M:
            errors.append(
                f"TTT holding room <-> {name_a} arena distance {dist:.1f}m is < {MIN_HOLDING_DISTANCE_M:.1f}m (16.0 zones)"
            )
    details.append("Holding Room 2D separations (4 arenas): " + ", ".join(hold_parts))

    # Assert ValheimPartyHub defines 0 arena/sector coordinate configs
    if not PHUB_SRC_DIR.is_dir():
        errors.append(f"Missing PartyHub source directory: {PHUB_SRC_DIR}")
    else:
        arena_coord_re = re.compile(
            r"\b(?:Arena|Basin|Course|Sector|HoldingRoom|Quadrant)"
            r"(?:Center|Origin|Offset|Altitude|Elevation|Floor|Bounds|Min|Max)[XYZ]?\b"
        )
        phub_spatial_hits: List[str] = []
        for cs in iter_cs_files(PHUB_SRC_DIR):
            clean = strip_csharp_comments(read_text(cs))
            matches = sorted(set(arena_coord_re.findall(clean)))
            if matches:
                phub_spatial_hits.append(f"{cs.relative_to(ROOT_DIR)}: {', '.join(matches)}")
        if phub_spatial_hits:
            errors.append(
                "ValheimPartyHub must define 0 arena/sector coordinate configs, found: "
                + "; ".join(phub_spatial_hits)
            )
        else:
            details.append("ValheimPartyHub spatial footprint: 0 arena/sector coordinate configs (coordinator only)")

    # Assert Minimap.UpdateExplore guard exists across all 4 gamemode mods
    minimap_patch_re = re.compile(
        r"\[HarmonyPatch\([^\]]*typeof\s*\(\s*Minimap\s*\)[^\]]*UpdateExplore",
        re.DOTALL,
    )
    minimap_guards: List[str] = []
    for mod_name, src_dir in (
        ("PropHunt", PH_SRC_DIR),
        ("TTT", TTT_SRC_DIR),
        ("Flood", FLOOD_SRC_DIR),
        ("Deathrun", DR_SRC_DIR),
    ):
        if not src_dir.is_dir():
            errors.append(f"Missing source directory for {mod_name} Minimap.UpdateExplore check: {src_dir}")
            continue
        matched_files: List[str] = []
        for cs in iter_cs_files(src_dir):
            clean = strip_csharp_comments(read_text(cs))
            if minimap_patch_re.search(clean) or (
                "typeof(Minimap)" in clean and "UpdateExplore" in clean and "HarmonyPatch" in clean
            ):
                matched_files.append(cs.name)
        if not matched_files:
            errors.append(
                f"{mod_name} ({src_dir.relative_to(ROOT_DIR)}) is missing a Harmony Minimap.UpdateExplore guard"
            )
        else:
            minimap_guards.append(f"{mod_name}({', '.join(matched_files)})")

    if minimap_guards:
        details.append("Minimap.UpdateExplore guards: " + ", ".join(minimap_guards))

    passed = len(errors) == 0
    summary = (
        f"4 quadrants min pair {min_pair_dist:.0f}m ({min_pair_dist / ZONE_SIZE_METERS:.0f}z), "
        f"min Hold sep {min_hold_dist:.0f}m, 0-arena Hub, 4/4 Minimap guards"
        if passed
        else f"{len(errors)} spatial/minimap isolation violation(s)"
    )
    return CheckResult("Check 2: 2D Spatial Isolation", passed, summary, details=details, errors=errors)


def extract_class_block(source: str, class_name: str) -> str:
    match = re.search(rf"\bclass\s+{re.escape(class_name)}\b", source)
    if not match:
        return ""
    start_brace = source.find("{", match.end())
    if start_brace == -1:
        return ""
    depth = 0
    for idx in range(start_brace, len(source)):
        ch = source[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start_brace : idx + 1]
    return ""


def extract_mod_rpcs_and_zdos(
    src_dir: Path,
    rpc_prefix: str,
    zdo_prefix: Optional[str],
    rpc_class_name: Optional[str] = None,
    zdo_class_name: Optional[str] = None,
) -> Tuple[Set[str], Set[str]]:
    rpcs: Set[str] = set()
    zdos: Set[str] = set()

    rpc_call_re = re.compile(rf'(?:AddRPC|Register(?:<[^>]+>)?)\s*\(\s*"({re.escape(rpc_prefix)}[A-Za-z0-9_]+)"')
    rpc_const_re = re.compile(rf'const\s+string\s+\w+\s*=\s*"({re.escape(rpc_prefix)}[A-Za-z0-9_]+)"')
    zdo_hash_re = (
        re.compile(rf'"({re.escape(zdo_prefix)}[A-Za-z0-9_]+)"\s*\.\s*GetStableHashCode\s*\(')
        if zdo_prefix
        else None
    )
    zdo_const_re = (
        re.compile(rf'const\s+string\s+\w+\s*=\s*"({re.escape(zdo_prefix)}[A-Za-z0-9_]+)"')
        if zdo_prefix
        else None
    )

    for cs in iter_cs_files(src_dir):
        text = strip_csharp_comments(read_text(cs))
        rpcs.update(rpc_call_re.findall(text))
        if zdo_hash_re is not None:
            zdos.update(zdo_hash_re.findall(text))

        if rpc_class_name:
            rpc_block = extract_class_block(text, rpc_class_name)
            if rpc_block:
                rpcs.update(rpc_const_re.findall(rpc_block))

        if zdo_class_name and zdo_const_re is not None:
            zdo_block = extract_class_block(text, zdo_class_name)
            if zdo_block:
                zdos.update(zdo_const_re.findall(zdo_block))

    return rpcs, zdos


def check_rpcs_zdos_mutex() -> CheckResult:
    errors: List[str] = []
    details: List[str] = []

    mod_ns_specs = (
        ("PropHunt", PH_SRC_DIR, "PH_", "ph_", None, None),
        ("TTT", TTT_SRC_DIR, "TTT_", "ttt_", "TttRpcNames", "TttZdoKeys"),
        ("Flood", FLOOD_SRC_DIR, "VF_", "vf_", "FloodRpcNames", "FloodZdoKeys"),
        ("Deathrun", DR_SRC_DIR, "DR_", "dr_", "DeathrunRpcNames", "DeathrunZdoKeys"),
        ("PartyHub", PHUB_SRC_DIR, "PHUB_", None, "PartyHubRpcNames", None),
    )

    mod_rpcs: Dict[str, Set[str]] = {}
    mod_zdos: Dict[str, Set[str]] = {}

    for mod_name, src_dir, rpc_prefix, zdo_prefix, rpc_cls, zdo_cls in mod_ns_specs:
        if not src_dir.is_dir():
            errors.append(f"Missing source directory for {mod_name}: {src_dir}")
            mod_rpcs[mod_name] = set()
            mod_zdos[mod_name] = set()
            continue

        rpcs, zdos = extract_mod_rpcs_and_zdos(src_dir, rpc_prefix, zdo_prefix, rpc_cls, zdo_cls)
        mod_rpcs[mod_name] = rpcs
        mod_zdos[mod_name] = zdos

        if not rpcs:
            errors.append(f"No {rpc_prefix}* RPC names extracted from {src_dir.relative_to(ROOT_DIR)}")
        if zdo_prefix is not None and not zdos:
            errors.append(f"No {zdo_prefix}* ZDO keys extracted from {src_dir.relative_to(ROOT_DIR)}")

    # Verify every string constant in PartyHubRpcNames uses the PHUB_ prefix
    if PHUB_ENUMS_CS.is_file():
        enums_clean = strip_csharp_comments(read_text(PHUB_ENUMS_CS))
        rpc_block = extract_class_block(enums_clean, "PartyHubRpcNames")
        if not rpc_block:
            errors.append(f"PartyHubRpcNames class not found in {PHUB_ENUMS_CS.relative_to(ROOT_DIR)}")
        else:
            all_rpc_consts = re.findall(r'const\s+string\s+(\w+)\s*=\s*"([^"]+)"', rpc_block)
            if not all_rpc_consts:
                errors.append("PartyHubRpcNames defines 0 string constants")
            for const_name, const_val in all_rpc_consts:
                if not const_val.startswith("PHUB_"):
                    errors.append(
                        f"PartyHubRpcNames.{const_name} = {const_val!r} does not start with 'PHUB_'"
                    )
    else:
        errors.append(f"Missing PartyHubEnums.cs: {PHUB_ENUMS_CS.relative_to(ROOT_DIR)}")

    # Verify ZERO ZDO writes / spawns / destroys in valheim-party-hub/src
    if PHUB_SRC_DIR.is_dir():
        zdo_write_patterns = (
            ("zdo.Set(", re.compile(r"\b[A-Za-z0-9_]*zdo\s*\??\.\s*Set\s*\(", re.IGNORECASE)),
            ("ZDO.Set(", re.compile(r"\bZDO\s*\.\s*Set\s*\(")),
            ("CreateNewZDO(", re.compile(r"\bCreateNewZDO\s*\(")),
            ("DestroyZDO(", re.compile(r"\bDestroyZDO\s*\(")),
        )
        phub_zdo_violations: List[str] = []
        for cs in iter_cs_files(PHUB_SRC_DIR):
            clean = strip_csharp_comments(read_text(cs))
            for label, pat in zdo_write_patterns:
                if pat.search(clean):
                    phub_zdo_violations.append(f"{cs.relative_to(ROOT_DIR)} contains {label}")
            phub_zdo_keys = re.findall(r'"(phub_[A-Za-z0-9_]+)"\s*\.\s*GetStableHashCode\s*\(', clean, re.IGNORECASE)
            if phub_zdo_keys:
                phub_zdo_violations.append(
                    f"{cs.relative_to(ROOT_DIR)} defines ZDO keys: {', '.join(sorted(set(phub_zdo_keys)))}"
                )
        if phub_zdo_violations:
            for violation in phub_zdo_violations:
                errors.append(f"PartyHub zero-ZDO contract violated: {violation}")
        else:
            details.append("PartyHub ZDO write audit: 0 zdo.Set / ZDO.Set / CreateNewZDO / DestroyZDO calls")

    mod_names = [spec[0] for spec in mod_ns_specs]
    for mod_a, mod_b in itertools.combinations(mod_names, 2):
        rpc_overlap = {x.lower() for x in mod_rpcs[mod_a]} & {x.lower() for x in mod_rpcs[mod_b]}
        if rpc_overlap:
            errors.append(f"RPC name collision between {mod_a} and {mod_b}: {', '.join(sorted(rpc_overlap))}")

        zdo_overlap = {x.lower() for x in mod_zdos[mod_a]} & {x.lower() for x in mod_zdos[mod_b]}
        if zdo_overlap:
            errors.append(f"ZDO key collision between {mod_a} and {mod_b}: {', '.join(sorted(zdo_overlap))}")

    # 4-way shared AppDomain mutex verification
    mutex_specs = (
        ("PropHunt", PH_STATE_CS, r'CrossModActiveGamemodeKey\s*=\s*"([^"]+)"', r'CrossModPropHuntToken\s*=\s*"([^"]+)"'),
        ("TTT", TTT_GATE_CS, r'CrossModAppDomainKey\s*=\s*"([^"]+)"', r'CrossModGamemodeId\s*=\s*"([^"]+)"'),
        ("Flood", FLOOD_ENUMS_CS, r'CrossModMutexKey\s*=\s*"([^"]+)"', r'CrossModMutexToken\s*=\s*"([^"]+)"'),
        ("Deathrun", DR_ENUMS_CS, r'CrossModMutexKey\s*=\s*"([^"]+)"', r'CrossModMutexToken\s*=\s*"([^"]+)"'),
    )

    found_keys: Dict[str, Optional[str]] = {}
    found_tokens: Dict[str, Optional[str]] = {}

    for mod_name, path, key_pat, tok_pat in mutex_specs:
        if not path.is_file():
            errors.append(f"Missing mutex source file for {mod_name}: {path}")
            found_keys[mod_name] = None
            found_tokens[mod_name] = None
            continue

        src = read_text(path)
        m_key = re.search(key_pat, src)
        m_tok = re.search(tok_pat, src)
        mkey = m_key.group(1) if m_key else None
        mtok = m_tok.group(1) if m_tok else None
        found_keys[mod_name] = mkey
        found_tokens[mod_name] = mtok

        if "AppDomain.CurrentDomain.SetData" not in src or "AppDomain.CurrentDomain.GetData" not in src:
            errors.append(f"{path.name} ({mod_name}) does not use AppDomain.CurrentDomain GetData/SetData")

        if mkey != EXPECTED_MUTEX_KEY:
            errors.append(f"{mod_name} mutex key mismatch: got {mkey!r}, expected {EXPECTED_MUTEX_KEY!r}")

        expected_tok = EXPECTED_MUTEX_TOKENS[mod_name]
        if mtok != expected_tok:
            errors.append(f"{mod_name} mutex token mismatch: got {mtok!r}, expected {expected_tok!r}")

    non_null_tokens = [t for t in found_tokens.values() if t]
    if len({t.lower() for t in non_null_tokens}) != len(EXPECTED_MUTEX_TOKENS):
        errors.append(f"AppDomain mutex tokens are not 4 distinct values: {found_tokens!r}")

    # Pure-BCL AppDomain bus bridge verification across all 4 gamemode mods
    bridge_specs = (
        ("PropHunt", PH_BRIDGE_CS, PH_SRC_DIR),
        ("TTT", TTT_BRIDGE_CS, TTT_SRC_DIR),
        ("Flood", FLOOD_BRIDGE_CS, FLOOD_SRC_DIR),
        ("Deathrun", DR_BRIDGE_CS, DR_SRC_DIR),
    )
    bridge_ok: List[str] = []
    for mod_name, bridge_path, src_dir in bridge_specs:
        if not bridge_path.is_file():
            errors.append(f"{mod_name}: missing PartyHubBridge.cs at {bridge_path.relative_to(ROOT_DIR)}")
            continue
        b_clean = strip_csharp_comments(read_text(bridge_path))
        has_providers = EXPECTED_PROVIDERS_KEY in b_clean
        has_round_completed = EXPECTED_ROUND_COMPLETED_KEY in b_clean
        if not has_providers:
            errors.append(f"{mod_name} PartyHubBridge.cs missing {EXPECTED_PROVIDERS_KEY!r}")
        if not has_round_completed:
            errors.append(f"{mod_name} PartyHubBridge.cs missing {EXPECTED_ROUND_COMPLETED_KEY!r}")

        # Verify mod actually wires Register(...) and PublishRoundCompleted(...) outside the bridge file
        wired_register = False
        wired_publish = False
        for cs in iter_cs_files(src_dir):
            if cs == bridge_path:
                continue
            cs_clean = strip_csharp_comments(read_text(cs))
            if "PartyHubBridge.Register" in cs_clean:
                wired_register = True
            if "PartyHubBridge.PublishRoundCompleted" in cs_clean:
                wired_publish = True
        if not wired_register:
            errors.append(f"{mod_name}: PartyHubBridge.Register(...) is not called in {src_dir.relative_to(ROOT_DIR)}")
        if not wired_publish:
            errors.append(
                f"{mod_name}: PartyHubBridge.PublishRoundCompleted(...) is not called in {src_dir.relative_to(ROOT_DIR)}"
            )
        if has_providers and has_round_completed and wired_register and wired_publish:
            bridge_ok.append(mod_name)

    # Verify PartyAppDomainBus.cs consumer & read-only ActiveGamemode access in ValheimPartyHub
    if not PHUB_BUS_CS.is_file():
        errors.append(f"Missing PartyHub AppDomain bus consumer: {PHUB_BUS_CS.relative_to(ROOT_DIR)}")
    else:
        bus_clean = strip_csharp_comments(read_text(PHUB_BUS_CS))
        phub_core_blob = bus_clean + "\n" + (
            strip_csharp_comments(read_text(PHUB_ENUMS_CS)) if PHUB_ENUMS_CS.is_file() else ""
        )

        for key_name, key_literal in (
            ("ActiveGamemode", EXPECTED_MUTEX_KEY),
            ("Providers", EXPECTED_PROVIDERS_KEY),
            ("OnRoundCompleted", EXPECTED_ROUND_COMPLETED_KEY),
        ):
            if key_literal not in phub_core_blob:
                errors.append(
                    f"ValheimPartyHub Core (PartyAppDomainBus.cs / PartyHubEnums.cs) missing bus key {key_literal!r}"
                )

        if "AppDomain.CurrentDomain.GetData" not in bus_clean:
            errors.append("PartyAppDomainBus.cs does not call AppDomain.CurrentDomain.GetData")

        if not (
            EXPECTED_PROVIDERS_KEY in bus_clean
            or re.search(r"\b[A-Za-z0-9_]*Providers[A-Za-z0-9_]*Key\b", bus_clean)
        ):
            errors.append("PartyAppDomainBus.cs does not reference ValheimPartyMods.Providers")

        if not (
            EXPECTED_ROUND_COMPLETED_KEY in bus_clean
            or re.search(r"\b[A-Za-z0-9_]*RoundCompleted[A-Za-z0-9_]*Key\b", bus_clean)
        ):
            errors.append("PartyAppDomainBus.cs does not reference ValheimPartyMods.OnRoundCompleted")

        # Verify ValheimPartyHub NEVER writes to ActiveGamemode mutex key (read-only)
        write_mutex_re = re.compile(
            r'AppDomain\s*\.\s*CurrentDomain\s*\.\s*SetData\s*\(\s*'
            r'(?:"ValheimPartyMods\.ActiveGamemode"|[A-Za-z0-9_.]*ActiveGamemode[A-Za-z0-9_]*)\s*,',
            re.DOTALL,
        )
        for cs in iter_cs_files(PHUB_SRC_DIR):
            cs_clean = strip_csharp_comments(read_text(cs))
            if write_mutex_re.search(cs_clean):
                errors.append(
                    f"ValheimPartyHub must access {EXPECTED_MUTEX_KEY!r} read-only, "
                    f"but {cs.relative_to(ROOT_DIR)} calls SetData on it"
                )

    rpc_counts = " + ".join(f"{len(mod_rpcs[m])} {p}*" for m, _, p, _, _, _ in mod_ns_specs)
    zdo_counts = " + ".join(
        f"{len(mod_zdos[m])} {p}*" for m, _, _, p, _, _ in mod_ns_specs if p is not None
    ) + " + 0 PartyHub"
    total_rpcs = sum(len(v) for v in mod_rpcs.values())
    total_zdos = sum(len(v) for v in mod_zdos.values())
    gamemode_names = list(EXPECTED_MUTEX_TOKENS.keys())
    token_summary = " | ".join(f"{m}={found_tokens.get(m)!r}" for m in gamemode_names)

    details.append(f"RPCs ({total_rpcs} total, 0 collisions across 5 prefixes): {rpc_counts}")
    details.append(f"ZDOs ({total_zdos} total, 0 collisions across 4+0 prefixes): {zdo_counts}")
    details.append(f"AppDomain Mutex: key={EXPECTED_MUTEX_KEY!r} | {token_summary} | PartyHub=read-only")
    details.append(
        f"Pure-BCL AppDomain Bus (Providers + OnRoundCompleted): "
        f"{len(bridge_ok)}/4 gamemode bridges ({', '.join(bridge_ok) or 'none'}) -> PartyAppDomainBus.cs"
    )

    passed = len(errors) == 0
    summary = (
        f"{'+'.join(str(len(mod_rpcs[m])) for m in mod_names)} RPCs, "
        f"{'+'.join(str(len(mod_zdos[m])) for m in gamemode_names)}+0 ZDOs, 4+1 AppDomain bus OK"
        if passed
        else f"{len(errors)} RPC/ZDO/bus error(s)"
    )
    return CheckResult("Check 3: RPC/ZDO & AppDomain Bus", passed, summary, details=details, errors=errors)


def load_manifest_no_bom(raw_bytes: bytes, label: str) -> Tuple[Optional[dict], List[str]]:
    errors: List[str] = []
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        errors.append(f"{label}: manifest.json must be UTF-8 without BOM")
        raw_bytes = raw_bytes[3:]
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        errors.append(f"{label}: manifest.json is not valid UTF-8 ({exc})")
        return None, errors
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        errors.append(f"{label}: manifest.json is not valid JSON ({exc})")
        return None, errors
    if not isinstance(data, dict):
        errors.append(f"{label}: manifest.json root must be a JSON object")
        return None, errors
    return data, errors


def verify_sha256_sidecar(target_path: Path, label: str) -> List[str]:
    errors: List[str] = []
    sha_path = Path(f"{target_path}.sha256")
    if not sha_path.is_file():
        errors.append(f"{label}: missing SHA-256 sidecar {sha_path.name}")
        return errors

    sidecar_text = sha_path.read_text(encoding="utf-8").strip()
    tokens = sidecar_text.split()
    expected_hash = tokens[0].lower() if tokens else ""
    actual_hash = hashlib.sha256(target_path.read_bytes()).hexdigest().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        errors.append(f"{label}: malformed SHA-256 sidecar {sha_path.name}: {sidecar_text!r}")
    elif expected_hash != actual_hash:
        errors.append(
            f"{label}: SHA-256 mismatch for {target_path.name} "
            f"(sidecar={expected_hash[:12]}..., actual={actual_hash[:12]}...)"
        )
    return errors


def locate_latest_zip(dist_dir: Path, prefix: str, expected_version: Optional[str]) -> Optional[Path]:
    if expected_version:
        preferred = dist_dir / f"{prefix}-{expected_version}.zip"
        if preferred.is_file():
            return preferred
    candidates = [p for p in dist_dir.glob(f"{prefix}-*.zip") if p.is_file()]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def verify_png_256(data: bytes, label: str) -> Optional[str]:
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE):
        return f"{label}: icon.png is not a valid PNG file"
    if data[12:16] != b"IHDR":
        return f"{label}: icon.png missing IHDR header chunk"
    width, height = struct.unpack(">II", data[16:24])
    if (width, height) != (256, 256):
        return f"{label}: icon.png dimensions are {width}x{height}, expected 256x256"
    return None


def verify_single_archive(
    mod_label: str,
    mod_dir: Path,
    zip_prefix: str,
    expected_dll_entry: str,
) -> Tuple[Optional[Path], Optional[dict], Optional[bytes], List[str]]:
    errors: List[str] = []
    pkg_manifest_path = mod_dir / "packaging" / "manifest.json"
    if not pkg_manifest_path.is_file():
        return None, None, None, [f"{mod_label}: missing {pkg_manifest_path}"]

    pkg_manifest, m_errs = load_manifest_no_bom(pkg_manifest_path.read_bytes(), f"{mod_label} packaging/manifest.json")
    errors.extend(m_errs)
    expected_version = pkg_manifest.get("version_number") if isinstance(pkg_manifest, dict) else None

    dist_dir = mod_dir / "dist"
    zip_path = locate_latest_zip(dist_dir, zip_prefix, expected_version)
    if zip_path is None:
        errors.append(f"{mod_label}: no archive matching {dist_dir}/{zip_prefix}-*.zip")
        return None, pkg_manifest, None, errors

    errors.extend(verify_sha256_sidecar(zip_path, mod_label))

    zip_manifest: Optional[dict] = None
    dll_bytes: Optional[bytes] = None

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            for entry_name in names:
                if "\\" in entry_name:
                    errors.append(f"{mod_label}: zip entry contains backslash: {entry_name!r}")

            name_set = set(names)
            for req in ("manifest.json", "icon.png", "README.md", "CHANGELOG.md", expected_dll_entry):
                if req not in name_set:
                    errors.append(f"{mod_label}: zip {zip_path.name} missing required entry '{req}'")

            if "manifest.json" in name_set:
                zip_manifest, zm_errs = load_manifest_no_bom(
                    zf.read("manifest.json"), f"{mod_label} {zip_path.name}:manifest.json"
                )
                errors.extend(zm_errs)
                if zip_manifest and expected_version and zip_manifest.get("version_number") != expected_version:
                    errors.append(
                        f"{mod_label}: zip manifest version {zip_manifest.get('version_number')!r} "
                        f"!= packaging/manifest.json {expected_version!r}"
                    )

            if "icon.png" in name_set:
                png_err = verify_png_256(zf.read("icon.png"), f"{mod_label} {zip_path.name}")
                if png_err:
                    errors.append(png_err)

            for doc_name in ("README.md", "CHANGELOG.md"):
                if doc_name in name_set:
                    try:
                        doc_text = zf.read(doc_name).decode("utf-8").strip()
                        if not doc_text:
                            errors.append(f"{mod_label}: {doc_name} inside {zip_path.name} is empty")
                    except UnicodeDecodeError as exc:
                        errors.append(f"{mod_label}: {doc_name} inside {zip_path.name} is not valid UTF-8 ({exc})")

            if expected_dll_entry in name_set:
                dll_bytes = zf.read(expected_dll_entry)
                if len(dll_bytes) == 0:
                    errors.append(f"{mod_label}: {expected_dll_entry} inside {zip_path.name} is empty (0 bytes)")
                elif dll_bytes[:2] != b"MZ":
                    errors.append(
                        f"{mod_label}: {expected_dll_entry} inside {zip_path.name} does not start with PE 'MZ' header"
                    )
    except zipfile.BadZipFile as exc:
        errors.append(f"{mod_label}: invalid zip archive {zip_path.name}: {exc}")

    return zip_path, zip_manifest or pkg_manifest, dll_bytes, errors


def parse_export_r2x(text: str) -> Dict[str, Tuple[Optional[str], Optional[bool]]]:
    """
    Minimal stdlib parser for r2modman/Gale export.r2x mod entries.
    Returns mapping of mod name -> ("major.minor.patch", enabled_bool).
    """
    mods: Dict[str, Tuple[Optional[str], Optional[bool]]] = {}
    current_name: Optional[str] = None
    major: Optional[str] = None
    minor: Optional[str] = None
    patch: Optional[str] = None
    enabled: Optional[bool] = None

    def _flush() -> None:
        if current_name is not None:
            ver = f"{major}.{minor}.{patch}" if None not in (major, minor, patch) else None
            mods[current_name] = (ver, enabled)

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m_name = re.match(r"^-\s*name\s*:\s*['\"]?([^'\"\s#]+)['\"]?", line)
        if m_name:
            _flush()
            current_name = m_name.group(1)
            major = minor = patch = None
            enabled = None
            continue
        if current_name is None:
            continue
        m_maj = re.match(r"^major\s*:\s*(\d+)", line)
        if m_maj:
            major = m_maj.group(1)
            continue
        m_min = re.match(r"^minor\s*:\s*(\d+)", line)
        if m_min:
            minor = m_min.group(1)
            continue
        m_pat = re.match(r"^patch\s*:\s*(\d+)", line)
        if m_pat:
            patch = m_pat.group(1)
            continue
        m_en = re.match(r"^enabled\s*:\s*(true|false)", line, re.IGNORECASE)
        if m_en:
            enabled = m_en.group(1).lower() == "true"
            continue

    _flush()
    return mods


def verify_all_in_one_bundle(
    source_dll_hashes: Dict[str, str],
    allow_missing: bool,
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    details: List[str] = []

    bundle_path = ROOT_DIST_DIR / ALL_IN_ONE_ZIP_NAME
    if not bundle_path.is_file():
        if allow_missing:
            details.append(f"All-in-One bundle skipped (--allow-missing-bundles): {bundle_path.relative_to(ROOT_DIR)} not found")
            return details, errors
        errors.append(f"AllInOne bundle missing: {bundle_path.relative_to(ROOT_DIR)} (run bundle-party-pack first)")
        return details, errors

    errors.extend(verify_sha256_sidecar(bundle_path, "AllInOne"))

    try:
        with zipfile.ZipFile(bundle_path, "r") as zf:
            names = zf.namelist()
            for entry_name in names:
                if "\\" in entry_name:
                    errors.append(f"AllInOne: zip entry contains backslash: {entry_name!r}")
            name_set = set(names)

            for req in (
                "manifest.json",
                "icon.png",
                "README.md",
                "CHANGELOG.md",
                "config/com.valheimttt.mod.cfg",
                "config/com.nharder.valheimpartyhub.cfg",
            ):
                if req not in name_set:
                    errors.append(f"AllInOne: {bundle_path.name} missing required entry '{req}'")

            if "manifest.json" in name_set:
                manifest, m_errs = load_manifest_no_bom(zf.read("manifest.json"), f"{bundle_path.name}:manifest.json")
                errors.extend(m_errs)
                if isinstance(manifest, dict):
                    deps = list(manifest.get("dependencies", []))
                    for req_dep in REQUIRED_DEPS:
                        if req_dep not in deps:
                            errors.append(f"AllInOne manifest.json missing dependency pin '{req_dep}'")

            if "icon.png" in name_set:
                zip_icon_bytes = zf.read("icon.png")
                png_err = verify_png_256(zip_icon_bytes, bundle_path.name)
                if png_err:
                    errors.append(png_err)
                else:
                    zip_icon_sha = hashlib.sha256(zip_icon_bytes).hexdigest().lower()
                    icon_matches_dedicated = False

                    if not ALL_IN_ONE_ICON_PATH.is_file():
                        errors.append(
                            f"AllInOne: missing dedicated 6th suite crest {ALL_IN_ONE_ICON_PATH.relative_to(ROOT_DIR)}"
                        )
                    else:
                        dedicated_icon_bytes = ALL_IN_ONE_ICON_PATH.read_bytes()
                        ded_png_err = verify_png_256(
                            dedicated_icon_bytes, str(ALL_IN_ONE_ICON_PATH.relative_to(ROOT_DIR))
                        )
                        if ded_png_err:
                            errors.append(ded_png_err)
                        else:
                            dedicated_icon_sha = hashlib.sha256(dedicated_icon_bytes).hexdigest().lower()
                            if zip_icon_sha != dedicated_icon_sha:
                                errors.append(
                                    f"AllInOne: icon.png SHA-256 ({zip_icon_sha[:12]}...) != "
                                    f"{ALL_IN_ONE_ICON_PATH.relative_to(ROOT_DIR)} ({dedicated_icon_sha[:12]}...)"
                                )
                            else:
                                icon_matches_dedicated = True

                    if not PHUB_ICON_PATH.is_file():
                        errors.append(
                            f"AllInOne: missing PartyHub icon for distinct-crest audit: "
                            f"{PHUB_ICON_PATH.relative_to(ROOT_DIR)}"
                        )
                    else:
                        phub_icon_sha = hashlib.sha256(PHUB_ICON_PATH.read_bytes()).hexdigest().lower()
                        if zip_icon_sha == phub_icon_sha:
                            errors.append(
                                f"AllInOne: icon.png SHA-256 ({zip_icon_sha[:12]}...) must be distinct from "
                                f"{PHUB_ICON_PATH.relative_to(ROOT_DIR)} ({phub_icon_sha[:12]}...)"
                            )
                        elif icon_matches_dedicated:
                            details.append(
                                f"All-in-One icon crest: distinct 256x256 PNG verified "
                                f"(AllInOne={zip_icon_sha[:12]} == assets/icon-all-in-one.png != PartyHub={phub_icon_sha[:12]})"
                            )

            if "config/com.valheimttt.mod.cfg" in name_set:
                try:
                    ttt_cfg = zf.read("config/com.valheimttt.mod.cfg").decode("utf-8")
                    if not re.search(r"WorldActivationMode\s*=\s*TttWorldNamesOnly\b", ttt_cfg):
                        errors.append(
                            "AllInOne: config/com.valheimttt.mod.cfg must set WorldActivationMode = TttWorldNamesOnly"
                        )
                except UnicodeDecodeError as exc:
                    errors.append(f"AllInOne: config/com.valheimttt.mod.cfg is not valid UTF-8 ({exc})")

            if "config/com.nharder.valheimpartyhub.cfg" in name_set:
                try:
                    hub_cfg = zf.read("config/com.nharder.valheimpartyhub.cfg").decode("utf-8").strip()
                    if not hub_cfg:
                        errors.append("AllInOne: config/com.nharder.valheimpartyhub.cfg is empty")
                except UnicodeDecodeError as exc:
                    errors.append(f"AllInOne: config/com.nharder.valheimpartyhub.cfg is not valid UTF-8 ({exc})")

            matched_dlls = 0
            for mod_label, _, _, _, _, all_in_one_entry, _ in ARCHIVE_SPECS:
                if all_in_one_entry not in name_set:
                    errors.append(f"AllInOne: missing DLL entry '{all_in_one_entry}'")
                    continue
                dll_bytes = zf.read(all_in_one_entry)
                if len(dll_bytes) == 0 or dll_bytes[:2] != b"MZ":
                    errors.append(f"AllInOne: '{all_in_one_entry}' is empty or invalid PE binary")
                    continue
                bundle_hash = hashlib.sha256(dll_bytes).hexdigest().lower()
                src_hash = source_dll_hashes.get(mod_label)
                if src_hash and bundle_hash != src_hash:
                    errors.append(
                        f"AllInOne: SHA-256 mismatch for {all_in_one_entry} "
                        f"(bundle={bundle_hash[:12]}..., source={src_hash[:12]}...)"
                    )
                else:
                    matched_dlls += 1

            details.append(
                f"All-in-One bundle: {bundle_path.relative_to(ROOT_DIR)} "
                f"({bundle_path.stat().st_size:,} bytes, {matched_dlls}/5 DLL SHA-256 parity + coexistence configs)"
            )
    except zipfile.BadZipFile as exc:
        errors.append(f"AllInOne: invalid zip archive {bundle_path.name}: {exc}")

    return details, errors


def verify_r2z_profile_bundle(
    manifests: Dict[str, Optional[dict]],
    allow_missing: bool,
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    details: List[str] = []

    r2z_path = ROOT_DIST_DIR / PROFILE_R2Z_NAME
    if not r2z_path.is_file():
        if allow_missing:
            details.append(f"r2z profile skipped (--allow-missing-bundles): {r2z_path.relative_to(ROOT_DIR)} not found")
            return details, errors
        errors.append(f"r2z profile missing: {r2z_path.relative_to(ROOT_DIR)} (run bundle-party-pack first)")
        return details, errors

    errors.extend(verify_sha256_sidecar(r2z_path, "ProfileR2Z"))

    expected_r2x_packages: Dict[str, Optional[str]] = {
        "denikson-BepInExPack_Valheim": "5.4.2360",
        "ValheimModding-Jotunn": "2.30.3",
    }
    for mod_label, _, _, _, _, _, ts_full_name in ARCHIVE_SPECS:
        manifest = manifests.get(mod_label)
        expected_ver = manifest.get("version_number") if isinstance(manifest, dict) else None
        expected_r2x_packages[ts_full_name] = expected_ver

    try:
        with zipfile.ZipFile(r2z_path, "r") as zf:
            names = zf.namelist()
            for entry_name in names:
                if "\\" in entry_name:
                    errors.append(f"ProfileR2Z: zip entry contains backslash: {entry_name!r}")
            name_set = set(names)

            matched_r2x_packages = 0
            if "export.r2x" not in name_set:
                errors.append(f"ProfileR2Z: {r2z_path.name} missing required entry 'export.r2x'")
            else:
                try:
                    r2x_text = zf.read("export.r2x").decode("utf-8")
                    parsed_mods = parse_export_r2x(r2x_text)
                    for pkg_name, exp_ver in expected_r2x_packages.items():
                        if pkg_name not in parsed_mods:
                            errors.append(f"ProfileR2Z: export.r2x missing required package pin '{pkg_name}'")
                            continue
                        got_ver, got_enabled = parsed_mods[pkg_name]
                        pkg_ok = True
                        if exp_ver and got_ver != exp_ver:
                            errors.append(
                                f"ProfileR2Z: export.r2x version mismatch for '{pkg_name}' "
                                f"(got {got_ver!r}, expected {exp_ver!r})"
                            )
                            pkg_ok = False
                        if got_enabled is not True:
                            errors.append(f"ProfileR2Z: export.r2x package '{pkg_name}' is not enabled: true")
                            pkg_ok = False
                        if pkg_ok:
                            matched_r2x_packages += 1
                except UnicodeDecodeError as exc:
                    errors.append(f"ProfileR2Z: export.r2x is not valid UTF-8 ({exc})")

            if "config/com.valheimttt.mod.cfg" in name_set:
                ttt_cfg = zf.read("config/com.valheimttt.mod.cfg").decode("utf-8", errors="replace")
                if not re.search(r"WorldActivationMode\s*=\s*TttWorldNamesOnly\b", ttt_cfg):
                    errors.append("ProfileR2Z: config/com.valheimttt.mod.cfg missing WorldActivationMode = TttWorldNamesOnly")
            else:
                errors.append("ProfileR2Z: missing config/com.valheimttt.mod.cfg")

            if "config/com.nharder.valheimpartyhub.cfg" not in name_set:
                errors.append("ProfileR2Z: missing config/com.nharder.valheimpartyhub.cfg")

            valid_jsons = 0
            for json_entry in REQUIRED_R2Z_BALANCE_JSONS:
                if json_entry not in name_set:
                    errors.append(f"ProfileR2Z: missing balance JSON '{json_entry}'")
                    continue
                raw_json = zf.read(json_entry)
                if raw_json.startswith(b"\xef\xbb\xbf"):
                    errors.append(f"ProfileR2Z: '{json_entry}' must be UTF-8 without BOM")
                    raw_json = raw_json[3:]
                try:
                    parsed = json.loads(raw_json.decode("utf-8"))
                    if not isinstance(parsed, dict) or len(parsed) == 0:
                        errors.append(f"ProfileR2Z: '{json_entry}' must be a non-empty JSON object")
                    else:
                        valid_jsons += 1
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    errors.append(f"ProfileR2Z: '{json_entry}' is not valid JSON ({exc})")

            details.append(
                f"r2z Profile bundle: {r2z_path.relative_to(ROOT_DIR)} "
                f"({r2z_path.stat().st_size:,} bytes, {matched_r2x_packages}/7 pinned packages in export.r2x, {valid_jsons}/4 balance JSONs)"
            )
    except zipfile.BadZipFile as exc:
        errors.append(f"ProfileR2Z: invalid zip archive {r2z_path.name}: {exc}")

    return details, errors


def check_thunderstore_and_staging(allow_missing_bundles: bool = False) -> CheckResult:
    errors: List[str] = []
    details: List[str] = []

    manifests: Dict[str, Optional[dict]] = {}
    source_dll_hashes: Dict[str, str] = {}
    staged_targets: List[Tuple[str, bytes]] = []
    missing_dll_mods: List[str] = []

    for mod_label, mod_dir, zip_prefix, expected_dll_entry, staged_rel_path, _, _ in ARCHIVE_SPECS:
        zip_path, manifest, dll_bytes, mod_errs = verify_single_archive(
            mod_label,
            mod_dir,
            zip_prefix,
            expected_dll_entry,
        )
        errors.extend(mod_errs)
        manifests[mod_label] = manifest

        if zip_path:
            details.append(f"{mod_label} zip: {zip_path.relative_to(ROOT_DIR)} ({zip_path.stat().st_size:,} bytes)")

        if dll_bytes is not None:
            source_dll_hashes[mod_label] = hashlib.sha256(dll_bytes).hexdigest().lower()
            staged_targets.append((staged_rel_path, dll_bytes))
        else:
            missing_dll_mods.append(mod_label)

    # Verify identical pinned dependencies across all 5 mods
    deps_by_mod: Dict[str, List[str]] = {}
    for mod_label, manifest in manifests.items():
        mod_deps = list(manifest.get("dependencies", [])) if isinstance(manifest, dict) else []
        deps_by_mod[mod_label] = mod_deps
        for req_dep in REQUIRED_DEPS:
            if req_dep not in mod_deps:
                errors.append(f"{mod_label} manifest.json missing required dependency pin '{req_dep}'")

    canonical_mod = ARCHIVE_SPECS[0][0]
    canonical_deps = sorted(deps_by_mod.get(canonical_mod, []))
    dep_mismatches = [
        f"{mod_label}={deps}"
        for mod_label, deps in deps_by_mod.items()
        if sorted(deps) != canonical_deps
    ]
    if dep_mismatches:
        errors.append(
            f"Dependency pin mismatch across 5 mods (baseline {canonical_mod}={deps_by_mod.get(canonical_mod)}): "
            + ", ".join(dep_mismatches)
        )
    else:
        details.append(f"Shared dependency pins (5/5 identical): {', '.join(deps_by_mod[canonical_mod])}")

    # Simulated 5-mod staging into BepInEx/plugins/
    if not missing_dll_mods and len(staged_targets) == len(ARCHIVE_SPECS):
        seen_paths: Set[str] = set()
        staged_summary: List[str] = []
        with tempfile.TemporaryDirectory(prefix="valheim-party-5mod-stage-") as tmpdir:
            plugins_root = Path(tmpdir) / "BepInEx" / "plugins"
            for rel_path, content in staged_targets:
                norm_rel = rel_path.lower()
                if norm_rel in seen_paths:
                    errors.append(f"5-mod staging file collision at BepInEx/plugins/{rel_path}")
                    continue
                seen_paths.add(norm_rel)
                out_file = plugins_root / rel_path
                out_file.parent.mkdir(parents=True, exist_ok=True)
                out_file.write_bytes(content)
                size = out_file.stat().st_size
                if size <= 0:
                    errors.append(f"Staged DLL is empty: BepInEx/plugins/{rel_path}")
                else:
                    staged_summary.append(f"BepInEx/plugins/{rel_path} ({size:,} B)")

        details.append("Simulated 5-mod staging OK (0 collisions): " + ", ".join(staged_summary))
    else:
        errors.append(
            f"Skipped simulated 5-mod staging because DLLs could not be extracted for: {', '.join(missing_dll_mods)}"
        )

    # Validate Friend Bundles (All-in-One zip + r2z profile)
    aio_details, aio_errors = verify_all_in_one_bundle(source_dll_hashes, allow_missing=allow_missing_bundles)
    details.extend(aio_details)
    errors.extend(aio_errors)

    r2z_details, r2z_errors = verify_r2z_profile_bundle(manifests, allow_missing=allow_missing_bundles)
    details.extend(r2z_details)
    errors.extend(r2z_errors)

    passed = len(errors) == 0
    summary = (
        "All 5 zips, 5-DLL staging, All-in-One zip & .r2z profile verified"
        if passed
        else f"{len(errors)} Thunderstore/bundle/staging error(s)"
    )
    return CheckResult("Check 4: Thunderstore & Friend Bundles", passed, summary, details=details, errors=errors)


def main(argv: Sequence[str]) -> int:
    allow_missing_bundles = False
    for arg in argv:
        if arg in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        if arg == "--allow-missing-bundles":
            allow_missing_bundles = True
        else:
            print(f"Unknown argument: {arg}", file=sys.stderr)
            return 2

    results = [
        check_hotkeys(),
        check_spatial_isolation(),
        check_rpcs_zdos_mutex(),
        check_thunderstore_and_staging(allow_missing_bundles=allow_missing_bundles),
    ]

    print("=" * 100)
    print(" Valheim Party Mods — 5-Mod Coexistence & Friend Bundle Release Parity Audit")
    print("=" * 100)
    print(f"{'STATUS':<8} | {'CHECK':<40} | SUMMARY")
    print("-" * 100)
    for res in results:
        status = "PASS" if res.passed else "FAIL"
        print(f"{status:<8} | {res.name:<40} | {res.summary}")
    print("=" * 100)

    for res in results:
        print(f"\n[{('PASS' if res.passed else 'FAIL')}] {res.name}")
        for line in res.details:
            print(f"  - {line}")
        for err in res.errors:
            print(f"  ! ERROR: {err}")

    all_passed = all(r.passed for r in results)
    print(
        "\n"
        + (
            "RESULT: ALL 4 COEXISTENCE CHECKS PASSED (5-MOD SUITE + FRIEND BUNDLES)"
            if all_passed
            else "RESULT: 5-MOD COEXISTENCE VERIFICATION FAILED"
        )
    )
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
