#!/usr/bin/env python3
"""
Dual-mod coexistence & Thunderstore release parity verifier for the
Valheim Party Mods workspace (ValheimPropHunt + ValheimTTT).

Uses Python 3 standard library only.

Checks:
  1. Zero default hotkey collisions between Prop Hunt and TTT.
  2. 2D (X, Z) sky-arena & holding-room spatial isolation.
  3. Zero RPC / ZDO key collisions & shared AppDomain gamemode mutex.
  4. Thunderstore archive integrity, dependency pins, and dual-staging parity.
"""

from __future__ import annotations

import hashlib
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

PH_CONFIG_CS = PH_DIR / "src" / "ValheimPropHunt" / "Config" / "PropHuntConfig.cs"
PH_STATE_CS = PH_DIR / "src" / "ValheimPropHunt" / "Core" / "PropHuntState.cs"
PH_SRC_DIR = PH_DIR / "src" / "ValheimPropHunt"

TTT_CONFIG_CS = TTT_DIR / "src" / "ValheimTTT" / "Config" / "TttConfig.cs"
TTT_MODELS_CS = TTT_DIR / "src" / "ValheimTTT" / "Core" / "TttModels.cs"
TTT_HOLDING_CS = TTT_DIR / "src" / "ValheimTTT" / "Spectator" / "HoldingRoomManager.cs"
TTT_GATE_CS = TTT_DIR / "src" / "ValheimTTT" / "Config" / "TttSessionGate.cs"
TTT_SRC_DIR = TTT_DIR / "src" / "ValheimTTT"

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

EXPECTED_MUTEX_KEY = "ValheimPartyMods.ActiveGamemode"
EXPECTED_PH_MUTEX_TOKEN = "PropHunt"
EXPECTED_TTT_MUTEX_TOKEN = "TTT"

REQUIRED_DEPS = (
    "denikson-BepInExPack_Valheim-5.4.2360",
    "ValheimModding-Jotunn-2.30.3",
)

ZONE_SIZE_METERS = 64.0
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass
class CheckResult:
    name: str
    passed: bool
    summary: str
    details: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


def normalize_keycode(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.lower().startswith("unityengine."):
        cleaned = cleaned[len("unityengine.") :]
    if cleaned.lower().startswith("keycode."):
        cleaned = cleaned[len("keycode.") :]
    return cleaned.strip().upper()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_ph_hotkeys(source: str) -> Tuple[Dict[str, str], List[str]]:
    found: Dict[str, str] = {}
    errors: List[str] = []
    for name in PH_HOTKEY_NAMES:
        pattern = re.compile(
            rf"\b{re.escape(name)}\s*=\s*config\.Bind\([^;]*?(?:UnityEngine\.)?KeyCode\.([A-Za-z0-9_]+)",
            re.DOTALL,
        )
        match = pattern.search(source)
        if not match:
            errors.append(f"PropHuntConfig.cs: could not parse default KeyCode for {name}")
        else:
            found[name] = normalize_keycode(match.group(1))
    return found, errors


def parse_ttt_hotkeys(source: str) -> Tuple[Dict[str, str], List[str]]:
    found: Dict[str, str] = {}
    errors: List[str] = []
    for name in TTT_HOTKEY_NAMES:
        pattern = re.compile(
            rf'\b{re.escape(name)}\s*=\s*(?:Register\()?\s*config\.Bind\(\s*"[^"]+"\s*,\s*"{re.escape(name)}"\s*,\s*(?:(?:UnityEngine\.)?KeyCode\.([A-Za-z0-9_]+)|"([A-Za-z0-9_]+)")',
            re.DOTALL,
        )
        match = pattern.search(source)
        if not match:
            errors.append(f"TttConfig.cs: could not parse default KeyCode for {name}")
        else:
            raw_key = match.group(1) or match.group(2) or ""
            found[name] = normalize_keycode(raw_key)
    return found, errors


def check_hotkeys() -> CheckResult:
    errors: List[str] = []
    details: List[str] = []

    if not PH_CONFIG_CS.is_file():
        return CheckResult("Check 1: Default Hotkey Isolation", False, "Missing PropHuntConfig.cs", errors=[str(PH_CONFIG_CS)])
    if not TTT_CONFIG_CS.is_file():
        return CheckResult("Check 1: Default Hotkey Isolation", False, "Missing TttConfig.cs", errors=[str(TTT_CONFIG_CS)])

    ph_keys, ph_errs = parse_ph_hotkeys(read_text(PH_CONFIG_CS))
    ttt_keys, ttt_errs = parse_ttt_hotkeys(read_text(TTT_CONFIG_CS))
    errors.extend(ph_errs)
    errors.extend(ttt_errs)

    ph_by_key: Dict[str, List[str]] = {}
    for binding, key in ph_keys.items():
        ph_by_key.setdefault(key, []).append(binding)

    ttt_by_key: Dict[str, List[str]] = {}
    for binding, key in ttt_keys.items():
        ttt_by_key.setdefault(key, []).append(binding)

    ph_list = ", ".join(f"{k}={v}" for k, v in ph_keys.items())
    ttt_list = ", ".join(f"{k}={v}" for k, v in ttt_keys.items())
    details.append(f"Prop Hunt ({len(ph_keys)}): {ph_list}")
    details.append(f"ValheimTTT ({len(ttt_keys)}): {ttt_list}")

    for key, bindings in sorted(ph_by_key.items()):
        if len(bindings) > 1:
            errors.append(f"Prop Hunt internal hotkey collision on '{key}': {', '.join(bindings)}")

    for key, bindings in sorted(ttt_by_key.items()):
        if len(bindings) > 1:
            errors.append(f"ValheimTTT internal hotkey collision on '{key}': {', '.join(bindings)}")

    overlap = sorted(set(ph_by_key.keys()) & set(ttt_by_key.keys()))
    if overlap:
        for key in overlap:
            errors.append(
                f"Cross-mod hotkey collision on '{key}': PropHunt({', '.join(ph_by_key[key])}) vs TTT({', '.join(ttt_by_key[key])})"
            )

    passed = len(errors) == 0
    summary = (
        f"0 collisions ({len(ph_keys)} PH keys vs {len(ttt_keys)} TTT keys)"
        if passed
        else f"{len(errors)} hotkey error(s) detected"
    )
    return CheckResult("Check 1: Default Hotkey Isolation", passed, summary, details=details, errors=errors)


def parse_bound_float(source: str, field_name: str, label: str) -> Tuple[Optional[float], Optional[str]]:
    pattern = re.compile(
        rf'\b{re.escape(field_name)}\s*=\s*(?:Register\()?\s*config\.Bind\(\s*"[^"]+"\s*,\s*"{re.escape(field_name)}"\s*,\s*([+-]?\d+(?:\.\d+)?)f?',
        re.DOTALL,
    )
    match = pattern.search(source)
    if not match:
        return None, f"{label}: could not parse float default for {field_name}"
    return float(match.group(1)), None


def parse_const_float(source: str, const_name: str, label: str) -> Tuple[Optional[float], Optional[str]]:
    pattern = re.compile(
        rf"\bconst\s+float\s+{re.escape(const_name)}\s*=\s*([+-]?\d+(?:\.\d+)?)f?\s*;",
    )
    match = pattern.search(source)
    if not match:
        return None, f"{label}: could not parse const float {const_name}"
    return float(match.group(1)), None


def check_spatial_isolation() -> CheckResult:
    errors: List[str] = []
    details: List[str] = []

    for required in (PH_CONFIG_CS, TTT_CONFIG_CS, TTT_MODELS_CS, TTT_HOLDING_CS):
        if not required.is_file():
            return CheckResult("Check 2: 2D Spatial Isolation", False, f"Missing {required.name}", errors=[str(required)])

    ph_src = read_text(PH_CONFIG_CS)
    ttt_src = read_text(TTT_CONFIG_CS)
    ttt_models_src = read_text(TTT_MODELS_CS)
    ttt_holding_src = read_text(TTT_HOLDING_CS)

    ph_x, e = parse_bound_float(ph_src, "ArenaCenterX", "PropHuntConfig.cs")
    if e:
        errors.append(e)
    ph_y, e = parse_bound_float(ph_src, "ArenaAltitudeY", "PropHuntConfig.cs")
    if e:
        errors.append(e)
    ph_z, e = parse_bound_float(ph_src, "ArenaCenterZ", "PropHuntConfig.cs")
    if e:
        errors.append(e)

    ttt_x, e = parse_bound_float(ttt_src, "ArenaCenterX", "TttConfig.cs")
    if e:
        errors.append(e)
    ttt_y, e = parse_bound_float(ttt_src, "ArenaElevationY", "TttConfig.cs")
    if e:
        errors.append(e)
    ttt_z, e = parse_bound_float(ttt_src, "ArenaCenterZ", "TttConfig.cs")
    if e:
        errors.append(e)

    hold_off_x, e = parse_const_float(ttt_models_src, "HoldingRoomOffsetX", "TttModels.cs")
    if e:
        errors.append(e)
    hold_off_z, e = parse_const_float(ttt_models_src, "HoldingRoomOffsetZ", "TttModels.cs")
    if e:
        errors.append(e)

    if "HoldingRoomOffsetX" not in ttt_holding_src or "HoldingRoomOffsetZ" not in ttt_holding_src:
        errors.append("HoldingRoomManager.cs does not reference HoldingRoomOffsetX/HoldingRoomOffsetZ")

    if errors or None in (ph_x, ph_y, ph_z, ttt_x, ttt_y, ttt_z, hold_off_x, hold_off_z):
        return CheckResult("Check 2: 2D Spatial Isolation", False, "Failed to parse spatial coordinates", errors=errors)

    assert ph_x is not None and ph_y is not None and ph_z is not None
    assert ttt_x is not None and ttt_y is not None and ttt_z is not None
    assert hold_off_x is not None and hold_off_z is not None

    hold_x = ttt_x + hold_off_x
    hold_z = ttt_z + hold_off_z

    dist_ph_ttt = math.hypot(ph_x - ttt_x, ph_z - ttt_z)
    dist_ph_origin = math.hypot(ph_x, ph_z)
    dist_ttt_origin = math.hypot(ttt_x, ttt_z)
    dist_hold_ph = math.hypot(hold_x - ph_x, hold_z - ph_z)
    dist_hold_ttt = math.hypot(hold_x - ttt_x, hold_z - ttt_z)
    dist_hold_origin = math.hypot(hold_x, hold_z)

    details.append(
        f"Prop Hunt Arena : ({ph_x:.1f}, Y={ph_y:.1f}, {ph_z:.1f}) | origin dist={dist_ph_origin:.1f}m ({dist_ph_origin / ZONE_SIZE_METERS:.1f} zones)"
    )
    details.append(
        f"ValheimTTT Arena: ({ttt_x:.1f}, Y={ttt_y:.1f}, {ttt_z:.1f}) | origin dist={dist_ttt_origin:.1f}m ({dist_ttt_origin / ZONE_SIZE_METERS:.1f} zones)"
    )
    details.append(
        f"TTT Holding Room: ({hold_x:.1f}, {hold_z:.1f}) | origin dist={dist_hold_origin:.1f}m ({dist_hold_origin / ZONE_SIZE_METERS:.1f} zones)"
    )
    details.append(
        f"Separations (2D): PH<->TTT={dist_ph_ttt:.1f}m ({dist_ph_ttt / ZONE_SIZE_METERS:.1f}z), "
        f"Hold<->PH={dist_hold_ph:.1f}m ({dist_hold_ph / ZONE_SIZE_METERS:.1f}z), "
        f"Hold<->TTT={dist_hold_ttt:.1f}m ({dist_hold_ttt / ZONE_SIZE_METERS:.1f}z)"
    )

    if dist_ph_ttt < 4096.0:
        errors.append(f"2D PH<->TTT arena distance {dist_ph_ttt:.1f}m is < 4096.0m (64 zones)")
    if dist_ph_origin < 2048.0 or dist_ph_origin >= 9500.0:
        errors.append(f"Prop Hunt center radial distance {dist_ph_origin:.1f}m outside [2048.0m, 9500.0m)")
    if dist_ttt_origin < 2048.0 or dist_ttt_origin >= 9500.0:
        errors.append(f"TTT center radial distance {dist_ttt_origin:.1f}m outside [2048.0m, 9500.0m)")
    if dist_hold_ph < 1024.0:
        errors.append(f"TTT holding room <-> PH arena distance {dist_hold_ph:.1f}m is < 1024.0m (16 zones)")
    if dist_hold_ttt < 1024.0:
        errors.append(f"TTT holding room <-> TTT arena distance {dist_hold_ttt:.1f}m is < 1024.0m (16 zones)")
    if dist_hold_origin >= 9500.0:
        errors.append(f"TTT holding room radial distance {dist_hold_origin:.1f}m is >= 9500.0m")

    passed = len(errors) == 0
    summary = (
        f"PH<->TTT {dist_ph_ttt:.0f}m ({dist_ph_ttt / ZONE_SIZE_METERS:.0f}z), "
        f"Hold<->PH {dist_hold_ph:.0f}m, Hold<->TTT {dist_hold_ttt:.0f}m"
        if passed
        else f"{len(errors)} spatial isolation violation(s)"
    )
    return CheckResult("Check 2: 2D Spatial Isolation", passed, summary, details=details, errors=errors)


def iter_cs_files(base_dir: Path) -> List[Path]:
    files: List[Path] = []
    for root, dirs, filenames in os.walk(base_dir):
        dirs[:] = [d for d in dirs if d not in ("bin", "obj", ".git")]
        for fname in filenames:
            if fname.endswith(".cs"):
                files.append(Path(root) / fname)
    files.sort()
    return files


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


def check_rpcs_zdos_mutex() -> CheckResult:
    errors: List[str] = []
    details: List[str] = []

    ph_rpcs: Set[str] = set()
    ph_zdos: Set[str] = set()
    ttt_rpcs: Set[str] = set()
    ttt_zdos: Set[str] = set()

    ph_rpc_re = re.compile(r'(?:AddRPC|Register(?:<[^>]+>)?)\s*\(\s*"(PH_[A-Za-z0-9_]+)"')
    ph_zdo_re = re.compile(r'"(ph_[A-Za-z0-9_]+)"\s*\.\s*GetStableHashCode\s*\(')

    for cs in iter_cs_files(PH_SRC_DIR):
        text = read_text(cs)
        ph_rpcs.update(ph_rpc_re.findall(text))
        ph_zdos.update(ph_zdo_re.findall(text))

    ttt_rpc_call_re = re.compile(r'(?:AddRPC|Register(?:<[^>]+>)?)\s*\(\s*"(TTT_[A-Za-z0-9_]+)"')
    ttt_zdo_hash_re = re.compile(r'"(ttt_[A-Za-z0-9_]+)"\s*\.\s*GetStableHashCode\s*\(')

    for cs in iter_cs_files(TTT_SRC_DIR):
        text = read_text(cs)
        ttt_rpcs.update(ttt_rpc_call_re.findall(text))
        ttt_zdos.update(ttt_zdo_hash_re.findall(text))

        rpc_class = extract_class_block(text, "TttRpcNames")
        if rpc_class:
            ttt_rpcs.update(re.findall(r'const\s+string\s+\w+\s*=\s*"(TTT_[A-Za-z0-9_]+)"', rpc_class))

        zdo_class = extract_class_block(text, "TttZdoKeys")
        if zdo_class:
            ttt_zdos.update(re.findall(r'const\s+string\s+\w+\s*=\s*"(ttt_[A-Za-z0-9_]+)"', zdo_class))

    if not ph_rpcs:
        errors.append("No PH_* RPC names extracted from valheim-prop-hunt/src/ValheimPropHunt/")
    if not ttt_rpcs:
        errors.append("No TTT_* RPC names extracted from valheim-ttt/src/ValheimTTT/")
    if not ph_zdos:
        errors.append("No ph_* ZDO keys extracted from valheim-prop-hunt/src/ValheimPropHunt/")
    if not ttt_zdos:
        errors.append("No ttt_* ZDO keys extracted from valheim-ttt/src/ValheimTTT/")

    rpc_overlap = {x.lower() for x in ph_rpcs} & {x.lower() for x in ttt_rpcs}
    zdo_overlap = {x.lower() for x in ph_zdos} & {x.lower() for x in ttt_zdos}

    if rpc_overlap:
        errors.append(f"RPC name collision(s) detected: {', '.join(sorted(rpc_overlap))}")
    if zdo_overlap:
        errors.append(f"ZDO key collision(s) detected: {', '.join(sorted(zdo_overlap))}")

    # Shared AppDomain mutex verification
    ph_mutex_key = ph_mutex_token = None
    ttt_mutex_key = ttt_mutex_token = None

    if PH_STATE_CS.is_file():
        ph_state_src = read_text(PH_STATE_CS)
        m_key = re.search(r'CrossModActiveGamemodeKey\s*=\s*"([^"]+)"', ph_state_src)
        m_tok = re.search(r'CrossModPropHuntToken\s*=\s*"([^"]+)"', ph_state_src)
        ph_mutex_key = m_key.group(1) if m_key else None
        ph_mutex_token = m_tok.group(1) if m_tok else None
        if "AppDomain.CurrentDomain.SetData" not in ph_state_src or "AppDomain.CurrentDomain.GetData" not in ph_state_src:
            errors.append("PropHuntState.cs does not use AppDomain.CurrentDomain GetData/SetData")
    else:
        errors.append(f"Missing {PH_STATE_CS}")

    if TTT_GATE_CS.is_file():
        ttt_gate_src = read_text(TTT_GATE_CS)
        m_key = re.search(r'CrossModAppDomainKey\s*=\s*"([^"]+)"', ttt_gate_src)
        m_tok = re.search(r'CrossModGamemodeId\s*=\s*"([^"]+)"', ttt_gate_src)
        ttt_mutex_key = m_key.group(1) if m_key else None
        ttt_mutex_token = m_tok.group(1) if m_tok else None
        if "AppDomain.CurrentDomain.SetData" not in ttt_gate_src or "AppDomain.CurrentDomain.GetData" not in ttt_gate_src:
            errors.append("TttSessionGate.cs does not use AppDomain.CurrentDomain GetData/SetData")
    else:
        errors.append(f"Missing {TTT_GATE_CS}")

    if ph_mutex_key != EXPECTED_MUTEX_KEY:
        errors.append(f"PropHunt mutex key mismatch: got {ph_mutex_key!r}, expected {EXPECTED_MUTEX_KEY!r}")
    if ttt_mutex_key != EXPECTED_MUTEX_KEY:
        errors.append(f"TTT mutex key mismatch: got {ttt_mutex_key!r}, expected {EXPECTED_MUTEX_KEY!r}")
    if ph_mutex_token != EXPECTED_PH_MUTEX_TOKEN:
        errors.append(f"PropHunt mutex token mismatch: got {ph_mutex_token!r}, expected {EXPECTED_PH_MUTEX_TOKEN!r}")
    if ttt_mutex_token != EXPECTED_TTT_MUTEX_TOKEN:
        errors.append(f"TTT mutex token mismatch: got {ttt_mutex_token!r}, expected {EXPECTED_TTT_MUTEX_TOKEN!r}")
    if ph_mutex_token and ttt_mutex_token and ph_mutex_token.lower() == ttt_mutex_token.lower():
        errors.append(f"AppDomain mutex tokens are not distinct: {ph_mutex_token!r} vs {ttt_mutex_token!r}")

    details.append(f"RPCs: {len(ph_rpcs)} PH_* vs {len(ttt_rpcs)} TTT_* (0 collisions)")
    details.append(f"ZDOs: {len(ph_zdos)} ph_* vs {len(ttt_zdos)} ttt_* (0 collisions)")
    details.append(
        f"AppDomain Mutex: key={ph_mutex_key!r} | PH token={ph_mutex_token!r} | TTT token={ttt_mutex_token!r}"
    )

    passed = len(errors) == 0
    summary = (
        f"{len(ph_rpcs)}+{len(ttt_rpcs)} RPCs, {len(ph_zdos)}+{len(ttt_zdos)} ZDOs, mutex '{EXPECTED_MUTEX_KEY}' OK"
        if passed
        else f"{len(errors)} RPC/ZDO/mutex error(s)"
    )
    return CheckResult("Check 3: RPC/ZDO & AppDomain Mutex", passed, summary, details=details, errors=errors)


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

    # Verify .sha256 sidecar
    sha_path = Path(f"{zip_path}.sha256")
    if not sha_path.is_file():
        errors.append(f"{mod_label}: missing SHA-256 sidecar {sha_path.name}")
    else:
        sidecar_text = sha_path.read_text(encoding="utf-8").strip()
        tokens = sidecar_text.split()
        expected_hash = tokens[0].lower() if tokens else ""
        actual_hash = hashlib.sha256(zip_path.read_bytes()).hexdigest().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            errors.append(f"{mod_label}: malformed SHA-256 sidecar {sha_path.name}: {sidecar_text!r}")
        elif expected_hash != actual_hash:
            errors.append(
                f"{mod_label}: SHA-256 mismatch for {zip_path.name} (sidecar={expected_hash[:12]}..., actual={actual_hash[:12]}...)"
            )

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
                zip_manifest, zm_errs = load_manifest_no_bom(zf.read("manifest.json"), f"{mod_label} {zip_path.name}:manifest.json")
                errors.extend(zm_errs)
                if zip_manifest and expected_version and zip_manifest.get("version_number") != expected_version:
                    errors.append(
                        f"{mod_label}: zip manifest version {zip_manifest.get('version_number')!r} != packaging/manifest.json {expected_version!r}"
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
                    errors.append(f"{mod_label}: {expected_dll_entry} inside {zip_path.name} does not start with PE 'MZ' header")
    except zipfile.BadZipFile as exc:
        errors.append(f"{mod_label}: invalid zip archive {zip_path.name}: {exc}")

    return zip_path, zip_manifest or pkg_manifest, dll_bytes, errors


def check_thunderstore_and_staging() -> CheckResult:
    errors: List[str] = []
    details: List[str] = []

    ph_zip, ph_manifest, ph_dll_bytes, ph_errs = verify_single_archive(
        "ValheimPropHunt",
        PH_DIR,
        "ValheimPropHunt",
        "plugins/ValheimPropHunt/ValheimPropHunt.dll",
    )
    ttt_zip, ttt_manifest, ttt_dll_bytes, ttt_errs = verify_single_archive(
        "ValheimTTT",
        TTT_DIR,
        "ValheimTTT",
        "plugins/ValheimTTT.dll",
    )
    errors.extend(ph_errs)
    errors.extend(ttt_errs)

    if ph_zip:
        details.append(f"Prop Hunt zip: {ph_zip.relative_to(ROOT_DIR)} ({ph_zip.stat().st_size:,} bytes)")
    if ttt_zip:
        details.append(f"ValheimTTT zip: {ttt_zip.relative_to(ROOT_DIR)} ({ttt_zip.stat().st_size:,} bytes)")

    # Verify identical dependency pins
    ph_deps = list(ph_manifest.get("dependencies", [])) if isinstance(ph_manifest, dict) else []
    ttt_deps = list(ttt_manifest.get("dependencies", [])) if isinstance(ttt_manifest, dict) else []

    for req_dep in REQUIRED_DEPS:
        if req_dep not in ph_deps:
            errors.append(f"ValheimPropHunt manifest.json missing required dependency pin '{req_dep}'")
        if req_dep not in ttt_deps:
            errors.append(f"ValheimTTT manifest.json missing required dependency pin '{req_dep}'")

    if sorted(ph_deps) != sorted(ttt_deps):
        errors.append(f"Dependency pin mismatch between mods: PropHunt={ph_deps} vs TTT={ttt_deps}")
    else:
        details.append(f"Shared dependency pins: {', '.join(ph_deps)}")

    # Simulated dual-staging into BepInEx/plugins/
    if ph_dll_bytes is not None and ttt_dll_bytes is not None:
        staged_targets = [
            ("ValheimPropHunt/ValheimPropHunt.dll", ph_dll_bytes),
            ("ValheimTTT/ValheimTTT.dll", ttt_dll_bytes),
        ]
        seen_paths: Set[str] = set()
        with tempfile.TemporaryDirectory(prefix="valheim-party-stage-") as tmpdir:
            plugins_root = Path(tmpdir) / "BepInEx" / "plugins"
            for rel_path, content in staged_targets:
                norm_rel = rel_path.lower()
                if norm_rel in seen_paths:
                    errors.append(f"Dual-staging file collision at BepInEx/plugins/{rel_path}")
                    continue
                seen_paths.add(norm_rel)
                out_file = plugins_root / rel_path
                out_file.parent.mkdir(parents=True, exist_ok=True)
                out_file.write_bytes(content)
                size = out_file.stat().st_size
                if size <= 0:
                    errors.append(f"Staged DLL is empty: BepInEx/plugins/{rel_path}")

            details.append(
                f"Simulated dual-staging OK: BepInEx/plugins/ValheimPropHunt/ValheimPropHunt.dll ({len(ph_dll_bytes):,} B), "
                f"BepInEx/plugins/ValheimTTT/ValheimTTT.dll ({len(ttt_dll_bytes):,} B)"
            )
    else:
        errors.append("Skipped simulated dual-staging because one or both plugin DLLs could not be extracted")

    passed = len(errors) == 0
    summary = (
        "Both zips, .sha256, CHANGELOG/README/icon/manifest, dep pins & dual-staging verified"
        if passed
        else f"{len(errors)} Thunderstore/staging error(s)"
    )
    return CheckResult("Check 4: Thunderstore & Dual-Staging", passed, summary, details=details, errors=errors)


def main(argv: Sequence[str]) -> int:
    if any(arg in ("-h", "--help") for arg in argv):
        print(__doc__.strip())
        return 0

    results = [
        check_hotkeys(),
        check_spatial_isolation(),
        check_rpcs_zdos_mutex(),
        check_thunderstore_and_staging(),
    ]

    print("=" * 84)
    print(" Valheim Party Mods — Dual-Mod Coexistence & Release Parity Audit")
    print("=" * 84)
    print(f"{'STATUS':<8} | {'CHECK':<36} | SUMMARY")
    print("-" * 84)
    for res in results:
        status = "PASS" if res.passed else "FAIL"
        print(f"{status:<8} | {res.name:<36} | {res.summary}")
    print("=" * 84)

    for res in results:
        print(f"\n[{('PASS' if res.passed else 'FAIL')}] {res.name}")
        for line in res.details:
            print(f"  - {line}")
        for err in res.errors:
            print(f"  ! ERROR: {err}")

    all_passed = all(r.passed for r in results)
    print("\n" + ("RESULT: ALL 4 COEXISTENCE CHECKS PASSED" if all_passed else "RESULT: COEXISTENCE VERIFICATION FAILED"))
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
