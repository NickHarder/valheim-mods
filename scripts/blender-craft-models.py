#!/usr/bin/env python3
"""
Blender (bpy) 3D Hero Model Sculpting & Cycles AO/Normal/Emission Baking Suite
for Valheim 1.0 Party Suite Visual Overhaul.

Run headless:
    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python scripts/blender-craft-models.py [-- --models id1,id2]

Uses ONLY Blender's bundled Python (bpy, bmesh, mathutils, stdlib) — ZERO pip packages.

Unity 6 + Valheim Custom/Piece Export Contract:
  - Coordinate conversion: Blender Z-up RH (bx, by, bz) -> Unity Y-up LH (ux, uy, uz)
        ux = bx, uy = bz, uz = by
        Triangle winding swapped (i0, i2, i1) so every face is Unity LH clockwise outward:
        dot(cross(v1 - v0, v2 - v0), vn) > 0
  - Textures: 256x256 RGBA8 PNGs baked via Cycles CPU onto Smart UV Project (BakeUV):
        <id>_albedo.png   : Cycles Diffuse * Raytraced AO crevice darkening (sRGB)
        <id>_normal.png   : Cycles Tangent-Space Normal packed into Unity Desktop DXT5nm
                            (R=255, G=ny, B=255, A=nx)
        <id>_emission.png : Cycles Emission mask (pure 0,0,0 everywhere non-emissive)
  - Preview: 640x480 Cycles CPU shaded 3/4 turnaround render in assets/custom-models/previews/.
"""

import argparse
import json
import math
import os
import random
import struct
import sys
import time
import zlib
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

# =============================================================================
# Paths & Constants
# =============================================================================

SCRIPT_PATH = Path(__file__).resolve()
REPO_ROOT = SCRIPT_PATH.parent.parent
MODELS_OUT_DIR = REPO_ROOT / "assets" / "custom-models"
PREVIEW_OUT_DIR = MODELS_OUT_DIR / "previews"
MANIFEST_PATH = MODELS_OUT_DIR / "manifest.json"

TEX_SIZE = 256
HERO_TEX_SIZE = 512
HERO_MODEL_IDS = {
    "midgard_gather_totem",
    "ttt_blood_oath_stone",
    "deathrun_frost_obelisk",
    "deathrun_loki_pedestal",
    "flood_dragon_prow",
    "flood_viking_square_sail",
    "flood_viking_barge_hull",
    "deathrun_glacier_floe_tile",
    "deathrun_glacier_floe_02",
    "deathrun_glacier_floe_03",
    "deathrun_glacier_floe_04",
    "deathrun_glacier_floe_05",
}
MAX_TRIANGLES = 2500

# =============================================================================
# Pure-Python Color, Math & PNG Utilities
# =============================================================================


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 0.0
    t = clamp01((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def srgb_to_lin(c):
    c = clamp01(c)
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def lin_to_srgb(c):
    c = clamp01(c)
    if c <= 0.0031308:
        return c * 12.92
    return 1.055 * (c ** (1.0 / 2.4)) - 0.055


def hex_lin(hex_str, alpha=1.0):
    h = hex_str.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return (srgb_to_lin(r), srgb_to_lin(g), srgb_to_lin(b), alpha)


def hex_srgb(hex_str):
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def write_png_rgba(path, width, height, rgba_bytes):
    """Write an 8-bit RGBA PNG using pure Python stdlib (zlib + struct)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def make_chunk(chunk_type, data):
        chunk = chunk_type + data
        crc = zlib.crc32(chunk) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk + struct.pack(">I", crc)

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # Filter type 0 (None)
        row_start = y * stride
        raw.extend(rgba_bytes[row_start : row_start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(raw), level=6)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + make_chunk(b"IHDR", ihdr)
        + make_chunk(b"IDAT", compressed)
        + make_chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def hash2i(x, y, seed):
    n = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return n / 4294967295.0


def value_noise2(x, y, seed):
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = hash2i(ix, iy, seed)
    b = hash2i(ix + 1, iy, seed)
    c = hash2i(ix, iy + 1, seed)
    d = hash2i(ix + 1, iy + 1, seed)
    return lerp(lerp(a, b, ux), lerp(c, d, ux), uy)


def fbm2(x, y, seed, octaves=3):
    val = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for i in range(octaves):
        val += amp * value_noise2(x * freq, y * freq, seed + i * 31)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return val / norm


def dist_point_to_seg(px, py, ax, ay, bx, by):
    vx = bx - ax
    vy = by - ay
    wx = px - ax
    wy = py - ay
    c1 = vx * wx + vy * wy
    if c1 <= 0.0:
        return math.hypot(px - ax, py - ay)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - bx, py - by)
    t = c1 / c2
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def eval_cubic_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (
        p0 * (u * u * u)
        + p1 * (3.0 * u * u * t)
        + p2 * (3.0 * u * t * t)
        + p3 * (t * t * t)
    )


# =============================================================================
# Elder Futhark Vector Rune & Procedural Detail Image Builders
# =============================================================================

ELDER_FUTHARK = {
    # Each glyph is a list of normalized line segments in [0,1]x[0,1] (x right, y up)
    "F": [((0.28, 0.08), (0.28, 0.92)), ((0.28, 0.86), (0.78, 0.96)), ((0.28, 0.56), (0.72, 0.70))],
    "U": [((0.24, 0.08), (0.24, 0.92)), ((0.24, 0.90), (0.72, 0.64)), ((0.72, 0.64), (0.76, 0.08))],
    "P": [((0.28, 0.08), (0.28, 0.92)), ((0.28, 0.76), (0.74, 0.52)), ((0.74, 0.52), (0.28, 0.28))],
    "A": [((0.28, 0.08), (0.28, 0.92)), ((0.28, 0.88), (0.76, 0.66)), ((0.28, 0.58), (0.74, 0.36))],
    "R": [((0.24, 0.08), (0.24, 0.92)), ((0.24, 0.90), (0.72, 0.68)), ((0.72, 0.68), (0.26, 0.48)), ((0.26, 0.48), (0.76, 0.08))],
    "K": [((0.72, 0.88), (0.26, 0.50)), ((0.26, 0.50), (0.72, 0.12))],
    "G": [((0.20, 0.12), (0.80, 0.88)), ((0.20, 0.88), (0.80, 0.12))],
    "W": [((0.28, 0.08), (0.28, 0.92)), ((0.28, 0.92), (0.76, 0.68)), ((0.76, 0.68), (0.28, 0.42))],
    "H": [((0.22, 0.08), (0.22, 0.92)), ((0.78, 0.08), (0.78, 0.92)), ((0.22, 0.66), (0.78, 0.34))],
    "Z": [((0.50, 0.08), (0.50, 0.92)), ((0.50, 0.56), (0.18, 0.88)), ((0.50, 0.56), (0.82, 0.88))],
    "T": [((0.50, 0.08), (0.50, 0.92)), ((0.50, 0.92), (0.20, 0.64)), ((0.50, 0.92), (0.80, 0.64))],
    "O": [((0.50, 0.92), (0.22, 0.62)), ((0.50, 0.92), (0.78, 0.62)), ((0.22, 0.62), (0.76, 0.10)), ((0.78, 0.62), (0.24, 0.10))],
    "D": [((0.20, 0.10), (0.20, 0.90)), ((0.80, 0.10), (0.80, 0.90)), ((0.20, 0.10), (0.80, 0.90)), ((0.20, 0.90), (0.80, 0.10))],
    "N": [((0.50, 0.08), (0.50, 0.92)), ((0.22, 0.66), (0.78, 0.34))],
}


def make_bpy_image_from_buffer(name, w, h, buf, colorspace="sRGB"):
    """Create a Blender Image directly from a flat RGBA float list (bottom-up)."""
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(buf)
    img.pack()
    return img


def make_oathstone_front_images():
    """
    R6 AAA 512x1024 detail images for the Blood-Oath Stone front face (+Z) — mockup_v2_03 1:1 fidelity:
      - albedo/detail color map (deep V-chiseled weathered-granite braided Celtic serpent knotwork
        border with dark carved stone recesses + crisp beveled granite ribbons, ZERO red border washout,
        framing pure blazing ruby-crimson #FF2412 Elder Futhark glyphs with dark chiseled bevels)
      - height/bump map (deeply V-carved interlace ribbons, crisp rail trenches & razor-sharp rune bevels)
      - emission mask (ONLY the central vertical Elder Futhark runes glow blazing ruby-crimson #FF2412;
        ZERO emission on the rectangular Celtic knotwork border!)
    """
    W, H = 512, 1024
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.0] * (W * H * 4)
    emi_buf = [0.0] * (W * H * 4)

    runes = ["F", "P", "A", "R", "K", "Z"]
    col_u0, col_u1 = 0.35, 0.65
    col_v0, col_v1 = 0.215, 0.805
    slot_h = (col_v1 - col_v0) / len(runes)

    # Precompute rune segments in physical aspect-normalized space (W:H ~ 1:2)
    rune_segs = []
    for idx, ch in enumerate(runes):
        sv1 = col_v1 - idx * slot_h - slot_h * 0.12
        sv0 = col_v1 - (idx + 1) * slot_h + slot_h * 0.12
        for (ax, ay), (bx, by) in ELDER_FUTHARK[ch]:
            rune_segs.append((
                lerp(col_u0, col_u1, ax),
                lerp(sv0, sv1, ay),
                lerp(col_u0, col_u1, bx),
                lerp(sv0, sv1, by),
            ))

    c_crimson = hex_srgb("#FF2412")
    c_crimson_core = hex_srgb("#FF361A")

    for y in range(H):
        v = (y + 0.5) / H  # 0 at bottom, 1 at top
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4

            # Weathered mossy dark-granite stone with crisp chiseled grain
            n1 = fbm2(u * 12.0, v * 22.0, 701, 4)
            n2 = fbm2(u * 38.0, v * 72.0, 733, 3)
            chisel = fbm2(u * 75.0, v * 140.0, 769, 2)
            stone_v = 0.21 + 0.13 * n1 + 0.05 * (n2 - 0.5) + 0.025 * (chisel - 0.5)
            r = stone_v * 0.94
            g = stone_v * 0.98
            b = stone_v * 1.07
            ht = 0.54 + (n1 - 0.5) * 0.14 + (n2 - 0.5) * 0.08 + (chisel - 0.5) * 0.04
            er, eg, eb = 0.0, 0.0, 0.0

            # Mossy weathering creeping up base & side crevices of monolith
            moss_zone = smoothstep(0.26, 0.02, v) + 0.32 * smoothstep(0.20, 0.04, min(u, 1.0 - u)) * smoothstep(0.52, 0.08, v)
            if moss_zone > 0.01:
                moss_m = clamp01(moss_zone * smoothstep(0.34, 0.72, n1))
                r = lerp(r, 0.22, moss_m * 0.56)
                g = lerp(g, 0.33, moss_m * 0.56)
                b = lerp(b, 0.16, moss_m * 0.56)
                ht += moss_m * 0.04

            # Deep V-chiseled weathered-granite braided Celtic serpent knotwork border (ZERO emission!)
            in_braid = False
            braid_ht = 0.0
            braid_groove = 0.0
            braid_vein = 0.0
            for cx in (0.195, 0.805):
                du = u - cx
                if abs(du) < 0.098 and 0.08 <= v <= 0.89:
                    # Crisp double-beveled outer/inner framing rails with V-chiseled stone trenches
                    rail_d = abs(abs(du) - 0.081)
                    if rail_d < 0.014:
                        rp = math.sqrt(max(0.0, 1.0 - (rail_d / 0.014) ** 2))
                        in_braid = True
                        braid_ht = max(braid_ht, 0.56 + 0.30 * rp)
                    elif rail_d < 0.020:
                        trench = 1.0 - smoothstep(0.014, 0.020, rail_d)
                        in_braid = True
                        braid_ht = max(braid_ht, 0.16)
                        braid_groove = max(braid_groove, 0.78 * trench)
                    elif abs(du) < 0.070:
                        phase = (v - 0.08) * 10.0 * 2.0 * math.pi
                        xa = 0.035 * math.sin(phase)
                        xb = -0.035 * math.sin(phase)
                        da = abs(du - xa)
                        db = abs(du - xb)
                        a_over = math.cos(phase) >= 0.0
                        cross_t = abs(math.sin(phase))
                        rh = 0.0160
                        local_h = 0.10
                        local_vein = 0.0
                        # Smooth anti-aliased ribbon cross-section with crisp engraved central vein
                        if da < rh:
                            p = math.sqrt(max(0.0, 1.0 - (da / rh) ** 2))
                            vein = 0.10 * (1.0 - smoothstep(0.0, rh * 0.28, da))
                            dip = 0.0 if a_over else (1.0 - smoothstep(0.0, 0.44, cross_t)) * 0.34
                            cand_h = 0.46 + 0.44 * p - vein - dip
                            if cand_h > local_h:
                                local_h = cand_h
                                local_vein = max(local_vein, vein * 6.5)
                        if db < rh:
                            p = math.sqrt(max(0.0, 1.0 - (db / rh) ** 2))
                            vein = 0.10 * (1.0 - smoothstep(0.0, rh * 0.28, db))
                            dip = 0.0 if (not a_over) else (1.0 - smoothstep(0.0, 0.44, cross_t)) * 0.34
                            cand_h = 0.46 + 0.44 * p - vein - dip
                            if cand_h > local_h:
                                local_h = cand_h
                                local_vein = max(local_vein, vein * 6.5)
                        in_braid = True
                        braid_ht = max(braid_ht, local_h)
                        braid_vein = max(braid_vein, local_vein)
                        if local_h < 0.44:
                            braid_groove = max(braid_groove, 1.0 - local_h / 0.44)

            # Top arch & bottom interlace bar connecting the two vertical serpent braids
            for cy in (0.10, 0.87):
                dv = v - cy
                if abs(dv) < 0.053 and 0.13 <= u <= 0.87:
                    rail_d = abs(abs(dv) - 0.041)
                    if rail_d < 0.0085:
                        rp = math.sqrt(max(0.0, 1.0 - (rail_d / 0.0085) ** 2))
                        in_braid = True
                        braid_ht = max(braid_ht, 0.56 + 0.28 * rp)
                    elif rail_d < 0.0125:
                        trench = 1.0 - smoothstep(0.0085, 0.0125, rail_d)
                        in_braid = True
                        braid_ht = max(braid_ht, 0.16)
                        braid_groove = max(braid_groove, 0.78 * trench)
                    elif abs(dv) < 0.035:
                        phase = (u - 0.13) * 5.0 * 2.0 * math.pi
                        ya = 0.017 * math.sin(phase)
                        yb = -0.017 * math.sin(phase)
                        da = abs(dv - ya)
                        db = abs(dv - yb)
                        a_over = math.cos(phase) >= 0.0
                        cross_t = abs(math.sin(phase))
                        rh = 0.0102
                        local_h = 0.10
                        local_vein = 0.0
                        if da < rh:
                            p = math.sqrt(max(0.0, 1.0 - (da / rh) ** 2))
                            vein = 0.08 * (1.0 - smoothstep(0.0, rh * 0.28, da))
                            dip = 0.0 if a_over else (1.0 - smoothstep(0.0, 0.44, cross_t)) * 0.30
                            cand_h = 0.46 + 0.42 * p - vein - dip
                            if cand_h > local_h:
                                local_h = cand_h
                                local_vein = max(local_vein, vein * 6.5)
                        if db < rh:
                            p = math.sqrt(max(0.0, 1.0 - (db / rh) ** 2))
                            vein = 0.08 * (1.0 - smoothstep(0.0, rh * 0.28, db))
                            dip = 0.0 if (not a_over) else (1.0 - smoothstep(0.0, 0.44, cross_t)) * 0.30
                            cand_h = 0.46 + 0.42 * p - vein - dip
                            if cand_h > local_h:
                                local_h = cand_h
                                local_vein = max(local_vein, vein * 6.5)
                        in_braid = True
                        braid_ht = max(braid_ht, local_h)
                        braid_vein = max(braid_vein, local_vein)
                        if local_h < 0.44:
                            braid_groove = max(braid_groove, 1.0 - local_h / 0.44)

            if in_braid:
                # Pure deep V-chiseled weathered granite relief — ZERO crimson/coral emission!
                ht = clamp01(braid_ht + (chisel - 0.5) * 0.03)
                if braid_ht > 0.44:
                    # Raised hand-carved weathered granite Celtic ribbon bevel with dark central vein
                    hi = smoothstep(0.44, 0.88, braid_ht)
                    granite_hi = 0.39 + 0.08 * n1 + 0.03 * (chisel - 0.5)
                    r = lerp(r * 0.62, granite_hi * 0.96, hi * 0.72)
                    g = lerp(g * 0.64, granite_hi * 0.99, hi * 0.72)
                    b = lerp(b * 0.68, granite_hi * 1.05, hi * 0.72)
                    if braid_vein > 0.02:
                        vd = clamp01(braid_vein) * 0.45
                        r *= 1.0 - vd
                        g *= 1.0 - vd
                        b *= 1.0 - vd
                else:
                    # Deep V-chiseled dark charcoal-granite shadow pocket (pure carved stone, zero glow)
                    cavity = clamp01(braid_groove)
                    r *= lerp(0.58, 0.28, cavity)
                    g *= lerp(0.60, 0.29, cavity)
                    b *= lerp(0.64, 0.32, cavity)

            # Razor-sharp chiseled blazing ruby-crimson (#FF2412) Elder Futhark runes down center column
            # Aspect-corrected distance (width ~1.0, height ~2.0) so horizontal & vertical strokes match!
            if 0.29 <= u <= 0.71 and 0.17 <= v <= 0.82:
                min_d = 9.0
                for ax, ay, bx, by in rune_segs:
                    d = dist_point_to_seg(u, v * 1.95, ax, ay * 1.95, bx, by * 1.95)
                    if d < min_d:
                        min_d = d
                stroke_r = 0.0170
                bevel_r = 0.0285
                halo_r = 0.0365
                if min_d < halo_r:
                    # Sharp V-chiseled dark stone bevel around recessed blazing ruby-crimson rune
                    groove = 1.0 - smoothstep(0.0, bevel_r, min_d)
                    rim_lip = smoothstep(stroke_r * 0.95, bevel_r * 0.88, min_d) * (1.0 - smoothstep(bevel_r * 0.88, halo_r, min_d))
                    ht = lerp(ht, 0.04, groove * 0.98) + rim_lip * 0.12
                    core = 1.0 - smoothstep(stroke_r * 0.56, stroke_r * 1.04, min_d)
                    inner_hot = 1.0 - smoothstep(0.0, stroke_r * 0.52, min_d)
                    halo = 1.0 - smoothstep(stroke_r * 0.88, bevel_r * 1.12, min_d)
                    bevel_dark = smoothstep(stroke_r * 0.82, stroke_r * 1.12, min_d) * (1.0 - smoothstep(bevel_r * 0.75, halo_r, min_d))
                    # Crisp dark beveled stone edge + pure blazing ruby-crimson (#FF2412) core
                    r = lerp(r * (1.0 - bevel_dark * 0.55), c_crimson[0], core * 0.98)
                    g = lerp(g * (1.0 - bevel_dark * 0.55), c_crimson[1], core * 0.98)
                    b = lerp(b * (1.0 - bevel_dark * 0.55), c_crimson[2], core * 0.98)
                    # Pure blazing ruby-crimson emission (#FF2412) — zero coral washout across frame!
                    er = max(er, clamp01(c_crimson[0] * core + c_crimson[0] * halo * 0.15 + c_crimson_core[0] * inner_hot * 0.16))
                    eg = max(eg, clamp01(c_crimson[1] * core + c_crimson[1] * halo * 0.06 + c_crimson_core[1] * inner_hot * 0.08))
                    eb = max(eb, clamp01(c_crimson[2] * core + c_crimson[2] * halo * 0.03 + c_crimson_core[2] * inner_hot * 0.04))

            col_buf[idx4] = clamp01(r)
            col_buf[idx4 + 1] = clamp01(g)
            col_buf[idx4 + 2] = clamp01(b)
            col_buf[idx4 + 3] = 1.0

            hgt_buf[idx4] = clamp01(ht)
            hgt_buf[idx4 + 1] = clamp01(ht)
            hgt_buf[idx4 + 2] = clamp01(ht)
            hgt_buf[idx4 + 3] = 1.0

            emi_buf[idx4] = er
            emi_buf[idx4 + 1] = eg
            emi_buf[idx4 + 2] = eb
            emi_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("OathstoneFrontCol", W, H, col_buf, "sRGB"),
        make_bpy_image_from_buffer("OathstoneFrontHgt", W, H, hgt_buf, "Non-Color"),
        make_bpy_image_from_buffer("OathstoneFrontEmi", W, H, emi_buf, "sRGB"),
    )


def make_frost_obelisk_rune_images():
    """R3 AAA 384x768 razor-sharp chiseled icy-cyan (#58E8FF) Elder Futhark runes."""
    W, H = 384, 768
    hgt_buf = [0.55] * (W * H * 4)
    emi_buf = [0.0] * (W * H * 4)

    c_cyan = hex_srgb("#58E8FF")
    runes = ["P", "A", "Z", "O"]
    u0, u1 = 0.22, 0.78
    v0, v1 = 0.09, 0.91
    slot_h = (v1 - v0) / len(runes)
    segs = []
    for idx, ch in enumerate(runes):
        sv1 = v1 - idx * slot_h - slot_h * 0.13
        sv0 = v1 - (idx + 1) * slot_h + slot_h * 0.13
        for (ax, ay), (bx, by) in ELDER_FUTHARK[ch]:
            segs.append((lerp(u0, u1, ax), lerp(sv0, sv1, ay), lerp(u0, u1, bx), lerp(sv0, sv1, by)))

    for y in range(H):
        v = (y + 0.5) / H
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4
            min_d = 9.0
            for ax, ay, bx, by in segs:
                # True aspect correction (obelisk upper face ~0.39m wide x 1.22m tall -> aspect ~3.0)
                d = dist_point_to_seg(u, v * 2.8, ax, ay * 2.8, bx, by * 2.8)
                if d < min_d:
                    min_d = d
            sr = 0.036
            br = 0.056
            hr = 0.082
            ht = 0.56
            er = eg = eb = 0.0
            if min_d < hr:
                groove = 1.0 - smoothstep(0.0, br, min_d)
                lip = smoothstep(sr * 0.9, br * 0.9, min_d) * (1.0 - smoothstep(br * 0.9, hr, min_d))
                ht = lerp(0.56, 0.06, groove) + lip * 0.10
                core = 1.0 - smoothstep(sr * 0.55, sr * 1.05, min_d)
                inner_hot = 1.0 - smoothstep(0.0, sr * 0.55, min_d)
                halo = 1.0 - smoothstep(sr * 0.85, hr, min_d)
                er = clamp01(c_cyan[0] * core + 0.25 * inner_hot + c_cyan[0] * halo * 0.16)
                eg = clamp01(c_cyan[1] * core + 0.12 * inner_hot + c_cyan[1] * halo * 0.22)
                eb = clamp01(c_cyan[2] * core + 0.05 * inner_hot + c_cyan[2] * halo * 0.26)
            hgt_buf[idx4] = clamp01(ht)
            hgt_buf[idx4 + 1] = clamp01(ht)
            hgt_buf[idx4 + 2] = clamp01(ht)
            hgt_buf[idx4 + 3] = 1.0
            emi_buf[idx4] = er
            emi_buf[idx4 + 1] = eg
            emi_buf[idx4 + 2] = eb
            emi_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("FrostObeliskHgt", W, H, hgt_buf, "Non-Color"),
        make_bpy_image_from_buffer("FrostObeliskEmi", W, H, emi_buf, "sRGB"),
    )


def make_loki_rune_belt_images():
    """
    R8 AAA 1024x256 hammered forged dark-iron waist band (#24282E -> #42474F) with
    razor-sharp recessed vivid emerald (#18FF78) Elder Futhark runes and deep chiseled bevels.
    """
    W, H = 1024, 256
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.54] * (W * H * 4)
    emi_buf = [0.0] * (W * H * 4)

    c_em = hex_srgb("#18FF78")
    c_iron_dark = hex_srgb("#1C1F24")
    c_iron_mid = hex_srgb("#2E3238")
    c_iron_hi = hex_srgb("#4A4F57")

    runes = ["O", "R", "K", "Z", "G", "W", "P", "D"]
    slot_w = 1.0 / len(runes)
    segs = []
    for idx, ch in enumerate(runes):
        su0 = idx * slot_w + slot_w * 0.24
        su1 = (idx + 1) * slot_w - slot_w * 0.24
        for (ax, ay), (bx, by) in ELDER_FUTHARK[ch]:
            segs.append((lerp(su0, su1, ax), lerp(0.18, 0.82, ay), lerp(su0, su1, bx), lerp(0.18, 0.82, by)))

    for y in range(H):
        v = (y + 0.5) / H
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4
            n_hammer = fbm2(u * 56.0, v * 14.0, 811, 3)
            n_fine = fbm2(u * 130.0, v * 32.0, 829, 2)
            iron_t = clamp01(0.25 + 0.65 * n_hammer + 0.20 * (n_fine - 0.5))
            if iron_t < 0.5:
                k = iron_t * 2.0
                r = lerp(c_iron_dark[0], c_iron_mid[0], k)
                g = lerp(c_iron_dark[1], c_iron_mid[1], k)
                b = lerp(c_iron_dark[2], c_iron_mid[2], k)
            else:
                k = (iron_t - 0.5) * 2.0
                r = lerp(c_iron_mid[0], c_iron_hi[0], k)
                g = lerp(c_iron_mid[1], c_iron_hi[1], k)
                b = lerp(c_iron_mid[2], c_iron_hi[2], k)

            ht = 0.54 + (n_hammer - 0.5) * 0.14 + (n_fine - 0.5) * 0.06
            er = eg = eb = 0.0

            # Forged dark-iron top & bottom border rails with deep chamfer shadow trench
            if v < 0.11 or v > 0.89:
                ht = 0.86 + (n_hammer - 0.5) * 0.08
                r *= 1.18
                g *= 1.18
                b *= 1.18
            elif v < 0.16 or v > 0.84:
                ht = 0.24
                r *= 0.45
                g *= 0.45
                b *= 0.45
            else:
                # Subtle dark vertical facet divider seams between the 8 octagonal rune panels
                panel_frac = (u * 8.0) % 1.0
                seam_d = min(panel_frac, 1.0 - panel_frac)
                if seam_d < 0.035:
                    sm = 1.0 - smoothstep(0.0, 0.035, seam_d)
                    ht -= sm * 0.18
                    r *= 1.0 - sm * 0.45
                    g *= 1.0 - sm * 0.45
                    b *= 1.0 - sm * 0.45

                min_d = 9.0
                for ax, ay, bx, by in segs:
                    d = dist_point_to_seg(u * 6.6, v, ax * 6.6, ay, bx * 6.6, by)
                    if d < min_d:
                        min_d = d
                sr = 0.040
                br = 0.066
                hr = 0.084
                if min_d < hr:
                    groove = 1.0 - smoothstep(0.0, br, min_d)
                    lip = smoothstep(sr * 0.92, br * 0.88, min_d) * (1.0 - smoothstep(br * 0.88, hr, min_d))
                    ht = lerp(ht, 0.05, groove * 0.96) + lip * 0.12
                    core = 1.0 - smoothstep(sr * 0.52, sr * 1.04, min_d)
                    inner_hot = 1.0 - smoothstep(0.0, sr * 0.48, min_d)
                    halo = 1.0 - smoothstep(sr * 0.86, hr, min_d)
                    bevel_dark = smoothstep(sr * 0.82, sr * 1.08, min_d) * (1.0 - smoothstep(br * 0.78, hr, min_d))
                    r = lerp(r * (1.0 - bevel_dark * 0.62), c_em[0], core * 0.96)
                    g = lerp(g * (1.0 - bevel_dark * 0.62), c_em[1], core * 0.96)
                    b = lerp(b * (1.0 - bevel_dark * 0.62), c_em[2], core * 0.96)
                    # Pure vivid emerald (#18FF78) strictly inside recessed rune strokes (zero green washout!)
                    er = clamp01(c_em[0] * core + 0.12 * inner_hot + c_em[0] * halo * 0.10)
                    eg = clamp01(c_em[1] * core + 0.10 * inner_hot + c_em[1] * halo * 0.16)
                    eb = clamp01(c_em[2] * core + 0.08 * inner_hot + c_em[2] * halo * 0.10)

            col_buf[idx4] = clamp01(r)
            col_buf[idx4 + 1] = clamp01(g)
            col_buf[idx4 + 2] = clamp01(b)
            col_buf[idx4 + 3] = 1.0

            hgt_buf[idx4] = clamp01(ht)
            hgt_buf[idx4 + 1] = clamp01(ht)
            hgt_buf[idx4 + 2] = clamp01(ht)
            hgt_buf[idx4 + 3] = 1.0

            emi_buf[idx4] = er
            emi_buf[idx4 + 1] = eg
            emi_buf[idx4 + 2] = eb
            emi_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("LokiBeltCol", W, H, col_buf, "sRGB"),
        make_bpy_image_from_buffer("LokiBeltHgt", W, H, hgt_buf, "Non-Color"),
        make_bpy_image_from_buffer("LokiBeltEmi", W, H, emi_buf, "sRGB"),
    )


def make_viking_sail_images():
    """
    R3 AAA 512x512 weathered Viking wool/coarse-linen square sail:
      - Crisp anti-aliased brick-crimson (#AE3028) & warm cream (#EFE6D4) vertical wool stripes
      - Woven coarse-linen warp/weft bump normal
      - Stitched vertical panel seams, horizontal tier seams, and rope-bound outer hem border
    """
    W, H = 512, 512
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.0] * (W * H * 4)

    red_rgb = hex_srgb("#AE3028")
    cream_rgb = hex_srgb("#EFE6D4")
    hem_rgb = hex_srgb("#8C7355")
    stitch_rgb = hex_srgb("#59442E")

    for y in range(H):
        v = (y + 0.5) / H
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4

            # Smooth 1.5px anti-aliased stripe transitions at exact 0.2, 0.4, 0.6, 0.8 boundaries!
            stripe_f = u * 5.0
            stripe_idx = min(4, int(stripe_f))
            stripe_frac = stripe_f - stripe_idx
            is_red = (stripe_idx % 2 == 0)

            # Anti-alias color smoothly across the 0.008 stitched seam zone between adjacent stripes
            aa_w = 0.012
            if stripe_idx > 0 and stripe_frac < aa_w:
                t_aa = 0.5 + 0.5 * (stripe_frac / aa_w)
                c_self = red_rgb if is_red else cream_rgb
                c_prev = cream_rgb if is_red else red_rgb
                base = (lerp(c_prev[0], c_self[0], t_aa), lerp(c_prev[1], c_self[1], t_aa), lerp(c_prev[2], c_self[2], t_aa))
            elif stripe_idx < 4 and stripe_frac > 1.0 - aa_w:
                t_aa = 0.5 + 0.5 * ((1.0 - stripe_frac) / aa_w)
                c_self = red_rgb if is_red else cream_rgb
                c_next = cream_rgb if is_red else red_rgb
                base = (lerp(c_next[0], c_self[0], t_aa), lerp(c_next[1], c_self[1], t_aa), lerp(c_next[2], c_self[2], t_aa))
            else:
                base = red_rgb if is_red else cream_rgb

            # Authentic coarse-linen / wool warp & weft woven cloth micro-normal + organic hand-loomed thread slubs
            warp = math.sin(u * W * 1.55)
            weft = math.sin(v * H * 1.55)
            slub_u = fbm2(u * 48.0, v * 5.0, 919, 2) - 0.5
            slub_v = fbm2(u * 5.0, v * 48.0, 929, 2) - 0.5
            weave = 0.5 + 0.32 * warp * weft + 0.14 * math.sin(u * W * 0.78) + 0.10 * math.sin(v * H * 0.78) + 0.18 * (slub_u + slub_v)
            cloth_var = fbm2(u * 10.0, v * 10.0, 911, 3)
            stain = fbm2(u * 4.5, v * 6.0, 947, 3)
            salt_streak = fbm2(u * 12.0, v * 4.2, 977, 3)

            # Stitched vertical panel seams between the 5 stripes + dashed needle stitch marks
            seam_d = min(stripe_frac, 1.0 - stripe_frac) if (0 < stripe_idx < 4 or (stripe_idx == 0 and stripe_frac > 0.5) or (stripe_idx == 4 and stripe_frac < 0.5)) else 1.0
            seam = 1.0 - smoothstep(0.0, 0.022, seam_d)
            stitch_dash = 0.5 + 0.5 * math.sin(v * 220.0)
            stitch_v = (1.0 - smoothstep(0.0, 0.010, seam_d)) * stitch_dash

            # Horizontal stitched cloth tiers (4 horizontal wool bolts)
            ht_frac = (v * 4.0) % 1.0
            h_tier = 1.0 - smoothstep(0.0, 0.016, min(ht_frac, 1.0 - ht_frac))
            stitch_h = (1.0 - smoothstep(0.0, 0.008, min(ht_frac, 1.0 - ht_frac))) * (0.5 + 0.5 * math.sin(u * 220.0))

            # Rope-bound outer hem border with crisp double-stitch seam line
            edge_d = min(u, 1.0 - u, v, 1.0 - v)
            in_hem = 1.0 - smoothstep(0.018, 0.032, edge_d)
            hem_stitch = 1.0 - smoothstep(0.0, 0.006, abs(edge_d - 0.032))

            # Subtle warm sunlit belly lift + authentic sea-salt spray & weathered grime near bottom/hem
            belly_lift = 0.07 * math.sin(u * math.pi) * math.sin(v * math.pi)
            hem_weather = (1.0 - smoothstep(0.028, 0.11, edge_d)) * (0.06 + 0.07 * stain)
            bot_grime = smoothstep(0.30, 0.0, v) * (0.11 + 0.16 * stain)
            salt_tide = smoothstep(0.22, 0.03, v) * smoothstep(0.56, 0.80, salt_streak) * 0.22

            shade = 0.96 + 0.14 * (cloth_var - 0.42) + (weave - 0.5) * 0.12 + belly_lift
            shade *= 1.0 - seam * 0.17 - h_tier * 0.11 - bot_grime - hem_weather

            # Weathered brownish-ochre sea grime tint near bottom boom + subtle pale-salt crust streaks
            grime_rgb = (0.34, 0.26, 0.18)
            salt_rgb = (0.80, 0.77, 0.70)
            r = lerp(base[0] * shade, grime_rgb[0], bot_grime * 0.42)
            g = lerp(base[1] * shade, grime_rgb[1], bot_grime * 0.42)
            b = lerp(base[2] * shade, grime_rgb[2], bot_grime * 0.42)
            r = lerp(r, salt_rgb[0], salt_tide * 0.50)
            g = lerp(g, salt_rgb[1], salt_tide * 0.50)
            b = lerp(b, salt_rgb[2], salt_tide * 0.50)

            r = lerp(r, hem_rgb[0] * 0.88, in_hem * 0.82)
            g = lerp(g, hem_rgb[1] * 0.88, in_hem * 0.82)
            b = lerp(b, hem_rgb[2] * 0.88, in_hem * 0.82)

            st_k = max(stitch_v * 0.46, stitch_h * 0.38, hem_stitch * 0.60)
            r = lerp(r, stitch_rgb[0], st_k)
            g = lerp(g, stitch_rgb[1], st_k)
            b = lerp(b, stitch_rgb[2], st_k)

            # Coarse-linen weave normal + gentle wind-billow vertical folds + stitched seams
            fold = 0.5 + 0.5 * math.sin(u * 5.0 * math.pi * 2.0 + math.sin(v * 4.5) * 0.5)
            ht = 0.50 + (weave - 0.5) * 0.36 + (fold - 0.5) * 0.13 - seam * 0.25 - h_tier * 0.14 + in_hem * 0.24 - hem_stitch * 0.16

            col_buf[idx4] = clamp01(r)
            col_buf[idx4 + 1] = clamp01(g)
            col_buf[idx4 + 2] = clamp01(b)
            col_buf[idx4 + 3] = 1.0

            hgt_buf[idx4] = clamp01(ht)
            hgt_buf[idx4 + 1] = clamp01(ht)
            hgt_buf[idx4 + 2] = clamp01(ht)
            hgt_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("VikingSailCol", W, H, col_buf, "sRGB"),
        make_bpy_image_from_buffer("VikingSailHgt", W, H, hgt_buf, "Non-Color"),
    )


def make_log_endgrain_images():
    """
    R4 AAA 512x512 weathered Valheim cedar-brown concentric timber tree-ring end-grain
    (-12% desaturated toward authentic weathered timber) with radial heartwood checks
    and weathered bark rim.
    """
    W, H = 512, 512
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.0] * (W * H * 4)

    c_dark_ring = hex_srgb("#24150B")
    c_mid_wood = hex_srgb("#7C5838")
    c_sap_wood = hex_srgb("#C49D72")
    c_bark_rim = hex_srgb("#26160C")

    for y in range(H):
        v = (y + 0.5) / H
        ny = (v - 0.5) * 2.0
        for x in range(W):
            u = (x + 0.5) / W
            nx = (u - 0.5) * 2.0
            idx4 = (y * W + x) * 4

            rad = math.hypot(nx, ny)
            ang = math.atan2(ny, nx)
            wobble = (fbm2(nx * 2.5 + 3.1, ny * 2.5 + 1.7, 1409, 3) - 0.5) * 0.085
            r_eff = max(0.0, rad + wobble)

            # Crisp high-contrast concentric annual growth rings (~10 rings across radius)
            ring_wave = 0.5 + 0.5 * math.sin(r_eff * 10.0 * 2.0 * math.pi)
            ring_sharp = ring_wave ** 2.35

            heart_t = smoothstep(0.10, 0.80, r_eff)
            base_r = lerp(c_mid_wood[0], c_sap_wood[0], heart_t)
            base_g = lerp(c_mid_wood[1], c_sap_wood[1], heart_t)
            base_b = lerp(c_mid_wood[2], c_sap_wood[2], heart_t)

            r = lerp(c_dark_ring[0], base_r, ring_sharp)
            g = lerp(c_dark_ring[1], base_g, ring_sharp)
            b = lerp(c_dark_ring[2], base_b, ring_sharp)

            # 3 radial heartwood drying checks from pith outward
            crack_m = 0.0
            for c_ang in (0.45, 2.55, -1.75):
                da = abs(((ang - c_ang + math.pi) % (2.0 * math.pi)) - math.pi)
                arc_w = da * max(0.07, rad)
                if rad < 0.78:
                    c_hit = (1.0 - smoothstep(0.006, 0.028, arc_w)) * smoothstep(0.80, 0.14, rad)
                    crack_m = max(crack_m, c_hit)

            pith = 1.0 - smoothstep(0.04, 0.12, r_eff)
            bark = smoothstep(0.83, 0.94, rad)

            grain_n = fbm2(u * 32.0, v * 32.0, 1451, 3)
            r = lerp(r, c_dark_ring[0] * 0.52, max(pith * 0.78, crack_m * 0.88))
            g = lerp(g, c_dark_ring[1] * 0.52, max(pith * 0.78, crack_m * 0.88))
            b = lerp(b, c_dark_ring[2] * 0.52, max(pith * 0.78, crack_m * 0.88))

            r = lerp(r, c_bark_rim[0], bark * 0.94)
            g = lerp(g, c_bark_rim[1], bark * 0.94)
            b = lerp(b, c_bark_rim[2], bark * 0.94)

            shade = 0.90 + 0.20 * grain_n
            ht = 0.56 + (ring_sharp - 0.5) * 0.42 - crack_m * 0.56 - pith * 0.24 + bark * 0.18

            col_buf[idx4] = clamp01(r * shade)
            col_buf[idx4 + 1] = clamp01(g * shade)
            col_buf[idx4 + 2] = clamp01(b * shade)
            col_buf[idx4 + 3] = 1.0

            hgt_buf[idx4] = clamp01(ht)
            hgt_buf[idx4 + 1] = clamp01(ht)
            hgt_buf[idx4 + 2] = clamp01(ht)
            hgt_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("LogEndGrainCol", W, H, col_buf, "sRGB"),
        make_bpy_image_from_buffer("LogEndGrainHgt", W, H, hgt_buf, "Non-Color"),
    )


def make_totem_post_images():
    """
    R7 AAA 512x768 hand-chiseled weathered oak (#22160E -> #5C3F28 -> #8C6543) textures for midgard_gather_totem:
      - Deeply chiseled interlaced Norse diamond-plait knotwork braided relief panels with pitch-dark cavity AO
        (#090503), crisp steep-beveled ribbon crests, deep incised spine veins, and strong under-crossing shadows
      - Hand-adzed vertical wood-grain timber flutes & weathered oak checks for tactile carved relief in Unity
      - Front-face ONLY (+Z_unity) deeply V-carved warm ember-amber (#FF9C2E) Elder Futhark runes
        with charred bevel trench and bright chiseled oak rim catchlights
      - Side/back faces get matching hand-chiseled weathered oak + sculpted Norse knotwork panels with ZERO runes/emission!
    """
    W, H = 512, 768
    f_col = [0.0] * (W * H * 4)
    f_hgt = [0.0] * (W * H * 4)
    f_emi = [0.0] * (W * H * 4)
    s_col = [0.0] * (W * H * 4)
    s_hgt = [0.0] * (W * H * 4)

    c_dark = hex_srgb("#22160E")
    c_mid = hex_srgb("#3C281A")
    c_hi = hex_srgb("#5C3F28")
    c_ridge = hex_srgb("#906946")
    c_crest = hex_srgb("#A67C54")
    c_cav = hex_srgb("#090503")
    c_amber = hex_srgb("#FF9C2E")
    c_amber_hot = hex_srgb("#FFCC6E")
    c_moss = hex_srgb("#2A381D")

    # Spaced cleanly around the +0.11m forward-draped Gjallarhorn so Rune 4 (G) sits clearly ABOVE
    # the horn arc and Rune 5 (F) sits clearly BELOW — ZERO clipping across the 4th glowing rune!
    rune_layout = [
        ("F", 0.25, 0.75, 0.718, 0.788),
        ("P", 0.25, 0.75, 0.620, 0.674),
        ("A", 0.25, 0.75, 0.556, 0.608),
        ("G", 0.25, 0.75, 0.488, 0.542),
        ("F", 0.25, 0.75, 0.348, 0.398),
    ]
    rune_segs = []
    rune_boxes = []
    for ch, u0, u1, v0, v1 in rune_layout:
        rune_boxes.append((u0 - 0.08, u1 + 0.08, v0 - 0.018, v1 + 0.018))
        for (ax, ay), (bx, by) in ELDER_FUTHARK[ch]:
            rune_segs.append((lerp(u0, u1, ax), lerp(v0, v1, ay), lerp(u0, u1, bx), lerp(v0, v1, by)))

    for y in range(H):
        v = (y + 0.5) / H
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4

            # Deeply carved vertical wood-grain timber flutes + hand-adzed fibrous grain + deep oak drying checks
            g1 = fbm2(u * 26.0, v * 4.6, 1701, 4)
            g2 = fbm2(u * 78.0, v * 14.0, 1733, 3)
            grain_rib = 0.5 + 0.5 * math.sin(u * 54.0 + (g1 - 0.5) * 4.2 + math.sin(v * 7.0) * 0.45)

            # 6 subtle vertical hand-adzed timber flutes running down the beam with recessed dark groove valleys
            flute_phase = u * 6.0 + (fbm2(u * 6.0, v * 3.5, 1747, 2) - 0.5) * 0.24
            flute_f = flute_phase - math.floor(flute_phase)
            flute_groove = 1.0 - smoothstep(0.0, 0.14, min(flute_f, 1.0 - flute_f))
            flute_arch = math.sin(flute_f * math.pi) ** 0.75

            split = 0.0
            for su, sw in ((0.14, 0.0085), (0.31, 0.0095), (0.50, 0.0075), (0.69, 0.0095), (0.86, 0.0085)):
                wob = (fbm2(su * 10.0, v * 8.0, 1759, 2) - 0.5) * 0.024
                d_s = abs(u - (su + wob))
                split = max(split, 1.0 - smoothstep(0.0, sw, d_s))

            wood_t = clamp01(0.14 + 0.54 * g1 + 0.24 * (g2 - 0.5) + 0.18 * (grain_rib - 0.5) + 0.16 * (flute_arch - 0.5))
            if wood_t < 0.5:
                t = wood_t * 2.0
                r = lerp(c_dark[0], c_mid[0], t)
                g = lerp(c_dark[1], c_mid[1], t)
                b = lerp(c_dark[2], c_mid[2], t)
            else:
                t = (wood_t - 0.5) * 2.0
                r = lerp(c_mid[0], c_hi[0], t)
                g = lerp(c_mid[1], c_hi[1], t)
                b = lerp(c_mid[2], c_hi[2], t)

            # Deep crevice AO along beam chamfer edges, vertical flute valleys, and weathered splits
            edge_ao = smoothstep(0.0, 0.095, u) * smoothstep(0.0, 0.095, 1.0 - u)
            crevice_k = clamp01(max(split * 0.84, flute_groove * 0.56))
            r = lerp(r * (0.62 + 0.38 * edge_ao), c_cav[0], crevice_k)
            g = lerp(g * (0.62 + 0.38 * edge_ao), c_cav[1], crevice_k)
            b = lerp(b * (0.62 + 0.38 * edge_ao), c_cav[2], crevice_k)

            # Subtle worn chisel catchlight along timber flute crests
            crest_hi = smoothstep(0.72, 0.98, flute_arch) * smoothstep(0.45, 0.85, g1) * (1.0 - crevice_k)
            r = lerp(r, c_ridge[0], crest_hi * 0.28)
            g = lerp(g, c_ridge[1], crest_hi * 0.28)
            b = lerp(b, c_ridge[2], crest_hi * 0.28)

            ht = clamp01(
                0.56
                + (g1 - 0.5) * 0.26
                + (g2 - 0.5) * 0.14
                + (grain_rib - 0.5) * 0.10
                + (flute_arch - 0.5) * 0.22
                - flute_groove * 0.28
                - split * 0.44
            )

            if v < 0.18:
                moss_m = smoothstep(0.18, 0.03, v) * smoothstep(0.32, 0.72, g1)
                r = lerp(r, c_moss[0], moss_m * 0.55)
                g = lerp(g, c_moss[1], moss_m * 0.55)
                b = lerp(b, c_moss[2], moss_m * 0.55)

            # Deeply chiseled interlaced Norse geometric braided knotwork relief panels (top & bottom)
            # Steep-beveled 4-strand alternating over/under diagonal diamond plait lattice framed by carved oak rails
            for band_v0, band_v1 in ((0.218, 0.312), (0.836, 0.930)):
                if band_v0 <= v <= band_v1:
                    bv = (v - band_v0) / (band_v1 - band_v0)
                    # Outer deep V-chiseled framing trench (near-black crevice AO)
                    if bv < 0.068 or bv > 0.932:
                        ht = 0.02
                        r = lerp(r * 0.35, c_cav[0], 0.95)
                        g = lerp(g * 0.35, c_cav[1], 0.95)
                        b = lerp(b * 0.35, c_cav[2], 0.95)
                    # Raised sharply chamfered horizontal oak border molding with crisp diagonal chisel notches
                    elif bv < 0.158 or bv > 0.842:
                        rail_t = (bv - 0.068) / 0.090 if bv < 0.5 else (0.932 - bv) / 0.090
                        rail_p = math.sin(clamp01(rail_t) * math.pi) ** 0.65
                        notch = 0.80 + 0.20 * math.sin(u * 20.0 * 2.0 * math.pi)
                        ht = clamp01(0.42 + 0.56 * rail_p * notch)
                        hi_r = clamp01(rail_p * notch)
                        r = lerp(c_dark[0], c_crest[0], hi_r * 0.92)
                        g = lerp(c_dark[1], c_crest[1], hi_r * 0.92)
                        b = lerp(c_dark[2], c_crest[2], hi_r * 0.92)
                    # Inner shadow moat right inside border rail (deep carved pocket)
                    elif bv < 0.202 or bv > 0.798:
                        ht = 0.03
                        r = lerp(r * 0.30, c_cav[0], 0.96)
                        g = lerp(g * 0.30, c_cav[1], 0.96)
                        b = lerp(b * 0.30, c_cav[2], 0.96)
                    else:
                        # Interlaced geometric Norse Borre/Oseberg diagonal plait lattice
                        yv = (bv - 0.5) / 0.298  # [-1 .. +1]
                        # 3 crisp seamless repeats across face width
                        s1 = u * 3.0 + yv * 0.54
                        s2 = u * 3.0 - yv * 0.54
                        k1 = math.floor(s1 + 0.5)
                        k2 = math.floor(s2 + 0.5)
                        d1 = abs(s1 - k1)
                        d2 = abs(s2 - k2)

                        # Alternating over/under parity at every diagonal ribbon crossing!
                        s1_over = ((k1 + k2) % 2 == 0)
                        rw = 0.212
                        local_h = 0.01  # Deep pitch-shadowed carved cavity floor
                        under_ao = 0.0
                        vein_ao = 0.0

                        # Evaluate diagonal ribbon 1 (steep chiseled bevel + deep incised central spine groove)
                        h1 = 0.01
                        u1_ao = 0.0
                        v1_ao = 0.0
                        if d1 < rw:
                            t1 = d1 / rw
                            ridge1 = (max(0.0, 1.0 - t1 * t1)) ** 0.62
                            vein1 = 0.19 * (1.0 - smoothstep(0.0, 0.26, t1))
                            v1_ao = 1.0 - smoothstep(0.0, 0.24, t1)
                            # Deep under-pass shadow & height plunge when ribbon 2 crosses OVER ribbon 1
                            under1 = 0.0
                            if (not s1_over) and d2 < rw * 1.60:
                                u_fac = 1.0 - smoothstep(rw * 0.55, rw * 1.60, d2)
                                under1 = u_fac * 0.58
                                u1_ao = u_fac * 0.88
                            h1 = 0.38 + 0.60 * ridge1 - vein1 - under1

                        # Evaluate diagonal ribbon 2
                        h2 = 0.01
                        u2_ao = 0.0
                        v2_ao = 0.0
                        if d2 < rw:
                            t2 = d2 / rw
                            ridge2 = (max(0.0, 1.0 - t2 * t2)) ** 0.62
                            vein2 = 0.19 * (1.0 - smoothstep(0.0, 0.26, t2))
                            v2_ao = 1.0 - smoothstep(0.0, 0.24, t2)
                            under2 = 0.0
                            if s1_over and d1 < rw * 1.60:
                                u_fac = 1.0 - smoothstep(rw * 0.55, rw * 1.60, d1)
                                under2 = u_fac * 0.58
                                u2_ao = u_fac * 0.88
                            h2 = 0.38 + 0.60 * ridge2 - vein2 - under2

                        # Horizontal interlocking center-cord spine woven under the diamond junctions
                        dc = abs(yv)
                        hc = 0.01
                        uc_ao = 0.0
                        if dc < 0.195:
                            tc = dc / 0.195
                            rc_p = (max(0.0, 1.0 - tc * tc)) ** 0.68
                            cross_block = max(
                                1.0 - smoothstep(rw * 0.65, rw * 1.38, d1),
                                1.0 - smoothstep(rw * 0.65, rw * 1.38, d2),
                            )
                            hc = 0.30 + 0.44 * rc_p - cross_block * 0.48
                            uc_ao = cross_block * 0.82

                        # Combine taking whichever strand is physically on top
                        if d1 < rw and d2 < rw:
                            if s1_over:
                                local_h, under_ao, vein_ao = h1, u1_ao, v1_ao
                            else:
                                local_h, under_ao, vein_ao = h2, u2_ao, v2_ao
                        elif h1 >= h2 and h1 >= hc:
                            local_h, under_ao, vein_ao = h1, u1_ao, v1_ao
                        elif h2 >= h1 and h2 >= hc:
                            local_h, under_ao, vein_ao = h2, u2_ao, v2_ao
                        else:
                            local_h, under_ao, vein_ao = hc, uc_ao, 0.0

                        # Crisp edge bevel tuck where ribbons dive under top/bottom border shadow moats
                        edge_tuck = 1.0 - 0.32 * smoothstep(0.74, 1.0, abs(yv))
                        local_h = clamp01(local_h * edge_tuck)
                        ht = clamp01(local_h + (g2 - 0.5) * 0.04)

                        if local_h < 0.34:
                            cav_k = clamp01(1.0 - local_h / 0.34)
                            r = lerp(c_dark[0] * 0.55, c_cav[0], 0.35 + cav_k * 0.65)
                            g = lerp(c_dark[1] * 0.55, c_cav[1], 0.35 + cav_k * 0.65)
                            b = lerp(c_dark[2] * 0.55, c_cav[2], 0.35 + cav_k * 0.65)
                        else:
                            hi_k = smoothstep(0.34, 0.90, local_h)
                            r = lerp(c_dark[0], c_crest[0], hi_k)
                            g = lerp(c_dark[1], c_crest[1], hi_k)
                            b = lerp(c_dark[2], c_crest[2], hi_k)
                            # Deep crevice darkening in incised central ribbon spine vein & under-pass overlaps!
                            ao_dark = clamp01(max(under_ao * 0.86, vein_ao * 0.58))
                            r = lerp(r, c_cav[0], ao_dark)
                            g = lerp(g, c_cav[1], ao_dark)
                            b = lerp(b, c_cav[2], ao_dark)

            s_col[idx4] = clamp01(r)
            s_col[idx4 + 1] = clamp01(g)
            s_col[idx4 + 2] = clamp01(b)
            s_col[idx4 + 3] = 1.0

            s_hgt[idx4] = clamp01(ht)
            s_hgt[idx4 + 1] = clamp01(ht)
            s_hgt[idx4 + 2] = clamp01(ht)
            s_hgt[idx4 + 3] = 1.0

            # Front face ONLY: deeply V-carved amber-orange Elder Futhark runes (#FF9C2E warm ember core + shadow bevel)
            # Strictly ZERO emission outside the 5 carved Elder Futhark rune bounding boxes (zero bottom-post bleed!).
            fr, fg, fb, fht = r, g, b, ht
            er = eg = eb = 0.0
            in_rune_box = False
            if v >= 0.330 and v <= 0.806 and 0.17 <= u <= 0.83:
                for bu0, bu1, bv0, bv1 in rune_boxes:
                    if bu0 <= u <= bu1 and bv0 <= v <= bv1:
                        in_rune_box = True
                        break
            if in_rune_box:
                min_d = 9.0
                for ax, ay, bx, by in rune_segs:
                    d = dist_point_to_seg(u * 0.48, v * 3.25, ax * 0.48, ay * 3.25, bx * 0.48, by * 3.25)
                    if d < min_d:
                        min_d = d
                sr = 0.0148
                br = 0.0270
                hr = 0.0365
                if min_d < hr:
                    # Deep V-carved bevel trench + crisp raised chiseled oak rim catchlight
                    groove = 1.0 - smoothstep(0.0, br, min_d)
                    bevel_wall = smoothstep(sr * 0.68, br * 0.90, min_d) * (1.0 - smoothstep(br * 0.90, hr, min_d))
                    lip = smoothstep(br * 0.76, hr * 0.86, min_d) * (1.0 - smoothstep(hr * 0.86, hr, min_d))
                    fht = clamp01(lerp(fht, 0.01, groove * 0.99) + lip * 0.22)
                    core = 1.0 - smoothstep(sr * 0.48, sr * 1.02, min_d)
                    inner_hot = 1.0 - smoothstep(0.0, sr * 0.50, min_d)
                    halo = 1.0 - smoothstep(sr * 0.78, hr, min_d)
                    # Deep charred wood shadow along the V-bevel wall around the glowing amber core!
                    shadow_wall = clamp01(bevel_wall * 0.84)
                    fr = lerp(fr * (1.0 - shadow_wall * 0.74), c_amber[0], core * 0.95 + halo * 0.14)
                    fg = lerp(fg * (1.0 - shadow_wall * 0.76), c_amber[1], core * 0.95 + halo * 0.10)
                    fb = lerp(fb * (1.0 - shadow_wall * 0.78), c_amber[2], core * 0.95 + halo * 0.04)
                    # Crisp bright chiseled wood catchlight on outer V-groove rim
                    fr = lerp(fr, c_crest[0], lip * 0.48)
                    fg = lerp(fg, c_crest[1], lip * 0.48)
                    fb = lerp(fb, c_crest[2], lip * 0.48)
                    # Pure warm ember-amber core emission (#FF9C2E -> #FFC454 hot center; strictly zero blue/cyan bleed!)
                    er = clamp01(c_amber[0] * core + c_amber_hot[0] * inner_hot * 0.22 + c_amber[0] * halo * 0.14)
                    eg = clamp01(c_amber[1] * core + c_amber_hot[1] * inner_hot * 0.16 + c_amber[1] * halo * 0.09)
                    eb = clamp01(c_amber[2] * core * 0.72 + c_amber_hot[2] * inner_hot * 0.06 + c_amber[2] * halo * 0.02)

            f_col[idx4] = clamp01(fr)
            f_col[idx4 + 1] = clamp01(fg)
            f_col[idx4 + 2] = clamp01(fb)
            f_col[idx4 + 3] = 1.0

            f_hgt[idx4] = clamp01(fht)
            f_hgt[idx4 + 1] = clamp01(fht)
            f_hgt[idx4 + 2] = clamp01(fht)
            f_hgt[idx4 + 3] = 1.0

            f_emi[idx4] = er
            f_emi[idx4 + 1] = eg
            f_emi[idx4 + 2] = eb
            f_emi[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("TotemFrontCol", W, H, f_col, "sRGB"),
        make_bpy_image_from_buffer("TotemFrontHgt", W, H, f_hgt, "Non-Color"),
        make_bpy_image_from_buffer("TotemFrontEmi", W, H, f_emi, "sRGB"),
        make_bpy_image_from_buffer("TotemSideCol", W, H, s_col, "sRGB"),
        make_bpy_image_from_buffer("TotemSideHgt", W, H, s_hgt, "Non-Color"),
    )


def make_gjallarhorn_images():
    """
    R4 AAA 512x512 weathered dark-banded ivory-bone horn texture:
      - Organic weathered bone-ivory -> amber-ochre -> smoked dark-brown horn gradient
      - Authentic irregular dark keratin growth rings/bands & fine longitudinal bone striations
      - Oxidized grime patina adjacent to bronze mounting collars (ZERO pale matte plastic look!)
    """
    W, H = 512, 512
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.0] * (W * H * 4)

    c_ivory = hex_srgb("#C2A77D")
    c_mid = hex_srgb("#7D603D")
    c_band = hex_srgb("#3C2B1B")
    c_char = hex_srgb("#251C14")

    for y in range(H):
        v = (y + 0.5) / H
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4

            # Longitudinal fibrous keratin striations + organic weathered bone mottling
            striation = fbm2(u * 4.5, v * 34.0, 1811, 4)
            fine_grain = fbm2(u * 14.0, v * 64.0, 1831, 2)
            mottle = fbm2(u * 8.0, v * 8.0, 1847, 3)

            # Natural irregular dark keratin annular growth rings along horn length (u)
            ring_warp = u * 9.5 + (mottle - 0.5) * 0.65 + (striation - 0.5) * 0.22
            ring_wave = 0.5 + 0.5 * math.sin(ring_warp * 2.0 * math.pi)
            dark_band = smoothstep(0.62, 0.94, ring_wave) * (0.45 + 0.55 * mottle)
            fine_ridge = 0.5 + 0.5 * math.sin(ring_warp * 6.0 * math.pi)

            # Organic aged bone-ivory -> amber-ochre -> smoked dark charcoal-horn gradient
            grad = clamp01(smoothstep(0.08, 0.86, u) + (mottle - 0.5) * 0.22)
            if grad < 0.5:
                t = grad * 2.0
                r = lerp(c_ivory[0], c_mid[0], t)
                g = lerp(c_ivory[1], c_mid[1], t)
                b = lerp(c_ivory[2], c_mid[2], t)
            else:
                t = (grad - 0.5) * 2.0
                r = lerp(c_mid[0], c_char[0], t)
                g = lerp(c_mid[1], c_char[1], t)
                b = lerp(c_mid[2], c_char[2], t)

            # Weathered dark-banded keratin streaks across bone body
            r = lerp(r, c_band[0], dark_band * 0.58)
            g = lerp(g, c_band[1], dark_band * 0.58)
            b = lerp(b, c_band[2], dark_band * 0.58)

            # Crevice patina near bell collar (u < 0.14) and mouthpiece ferrule (u > 0.88)
            end_ao = 1.0 - 0.34 * (1.0 - smoothstep(0.0, 0.15, u)) - 0.26 * smoothstep(0.84, 1.0, u)
            shade = (0.80 + 0.26 * striation + 0.08 * (fine_grain - 0.5)) * end_ao
            ht = 0.50 + (striation - 0.5) * 0.26 + (fine_ridge - 0.5) * 0.12 - dark_band * 0.14

            col_buf[idx4] = clamp01(r * shade)
            col_buf[idx4 + 1] = clamp01(g * shade)
            col_buf[idx4 + 2] = clamp01(b * shade)
            col_buf[idx4 + 3] = 1.0

            hgt_buf[idx4] = clamp01(ht)
            hgt_buf[idx4 + 1] = clamp01(ht)
            hgt_buf[idx4 + 2] = clamp01(ht)
            hgt_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("GjallarhornIvoryCol", W, H, col_buf, "sRGB"),
        make_bpy_image_from_buffer("GjallarhornIvoryHgt", W, H, hgt_buf, "Non-Color"),
    )


def make_horn_collar_images():
    """
    R4 AAA 512x512 engraved hammered-bronze bell filigree collar texture:
      - Deep hammered dimple patina & oxidized dark-umber engraved channels
      - Crisp burnished antique-bronze braided filigree wave & double-beaded borders
    """
    W, H = 512, 512
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.0] * (W * H * 4)

    c_dark = hex_srgb("#382610")
    c_mid = hex_srgb("#9B7238")
    c_hi = hex_srgb("#DFB76A")

    for y in range(H):
        v = (y + 0.5) / H
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4

            n = fbm2(u * 18.0, v * 18.0, 1907, 4)
            hammer = fbm2(u * 42.0, v * 42.0, 1931, 2)
            ht = 0.50 + (n - 0.5) * 0.12 + (hammer - 0.5) * 0.08

            # Fine raised beaded filigree rim bands at u=0.09, 0.19, 0.81, 0.91
            for rb in (0.09, 0.19, 0.81, 0.91):
                dr = abs(u - rb)
                if dr < 0.030:
                    bead = 0.5 + 0.5 * math.sin(v * 30.0 * 2.0 * math.pi)
                    prof = math.sqrt(max(0.0, 1.0 - (dr / 0.030) ** 2))
                    ht = max(ht, 0.62 + 0.30 * prof * (0.76 + 0.24 * bead))

            # Engraved Norse interlocking double-wave scroll filigree in center (u in [0.23, 0.77])
            if 0.23 <= u <= 0.77:
                xu = (u - 0.5) / 0.25
                phase = v * 5.0 * 2.0 * math.pi
                d_wave = abs(xu - 0.48 * math.sin(phase))
                d_wave2 = abs(xu + 0.48 * math.sin(phase))
                ridge = max(
                    1.0 - smoothstep(0.04, 0.18, d_wave),
                    1.0 - smoothstep(0.04, 0.18, d_wave2),
                )
                groove = max(
                    1.0 - smoothstep(0.0, 0.055, d_wave),
                    1.0 - smoothstep(0.0, 0.055, d_wave2),
                )
                ht = ht + ridge * 0.26 - groove * 0.34

            t_col = clamp01((ht - 0.22) / 0.68)
            if t_col < 0.5:
                t2 = t_col * 2.0
                r = lerp(c_dark[0], c_mid[0], t2)
                g = lerp(c_dark[1], c_mid[1], t2)
                b = lerp(c_dark[2], c_mid[2], t2)
            else:
                t2 = (t_col - 0.5) * 2.0
                r = lerp(c_mid[0], c_hi[0], t2)
                g = lerp(c_mid[1], c_hi[1], t2)
                b = lerp(c_mid[2], c_hi[2], t2)

            shade = 0.88 + 0.20 * n + 0.06 * (hammer - 0.5)
            col_buf[idx4] = clamp01(r * shade)
            col_buf[idx4 + 1] = clamp01(g * shade)
            col_buf[idx4 + 2] = clamp01(b * shade)
            col_buf[idx4 + 3] = 1.0

            hgt_buf[idx4] = clamp01(ht)
            hgt_buf[idx4 + 1] = clamp01(ht)
            hgt_buf[idx4 + 2] = clamp01(ht)
            hgt_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("HornCollarCol", W, H, col_buf, "sRGB"),
        make_bpy_image_from_buffer("HornCollarHgt", W, H, hgt_buf, "Non-Color"),
    )


def make_viking_shield_images():
    """
    512x512 painted Norse quadrant/pinwheel Viking round shield face:
    Deep crimson (#8B231E), warm ochre gold (#B88635), linen-cream (#D2C5AA), forest teal (#2A574A)
    over weathered vertical oak planks with battle scratches and dark iron boss AO ring.
    """
    W, H = 512, 512
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.0] * (W * H * 4)

    c_crimson = hex_srgb("#8B231E")
    c_ochre = hex_srgb("#B88635")
    c_cream = hex_srgb("#D2C5AA")
    c_teal = hex_srgb("#2A574A")
    c_wood = hex_srgb("#4A3422")

    for y in range(H):
        v = (y + 0.5) / H
        ny = (v - 0.5) * 2.0
        for x in range(W):
            u = (x + 0.5) / W
            nx = (u - 0.5) * 2.0
            idx4 = (y * W + x) * 4

            rad = math.hypot(nx, ny)
            ang = math.atan2(ny, nx)

            # Curved Norse pinwheel swirl (8 alternating heraldic sectors)
            swirl = ang + rad * 0.82
            sec = int(math.floor(((swirl / (2.0 * math.pi)) % 1.0) * 8.0))
            palette = [c_crimson, c_cream, c_teal, c_ochre, c_crimson, c_cream, c_teal, c_ochre]
            base = palette[sec % 8]

            # Subtle dark painted dividing line between pinwheel arms
            sec_f = (((swirl / (2.0 * math.pi)) % 1.0) * 8.0) % 1.0
            div = 1.0 - smoothstep(0.0, 0.045, min(sec_f, 1.0 - sec_f))

            # Painted circular decorative accent ring at r=0.76
            ring = 1.0 - smoothstep(0.0, 0.032, abs(rad - 0.76))

            # Underlying vertical oak planks (6 planks across shield)
            plank_f = (u * 6.0) % 1.0
            plank_seam = 1.0 - smoothstep(0.0, 0.038, min(plank_f, 1.0 - plank_f))
            grain = fbm2(u * 46.0, v * 8.0, 1201, 3)
            wear = fbm2(u * 10.0, v * 10.0, 1237, 3)

            # Chipped paint wear near rim & battle scratches
            chip = smoothstep(0.68, 0.84, wear) * (0.25 + 0.65 * smoothstep(0.55, 0.92, rad))
            r = lerp(base[0], c_wood[0], chip * 0.65)
            g = lerp(base[1], c_wood[1], chip * 0.65)
            b = lerp(base[2], c_wood[2], chip * 0.65)

            # Ochre decorative accent ring & dark pinwheel outlines
            r = lerp(r, c_ochre[0] * 0.85, ring * 0.65)
            g = lerp(g, c_ochre[1] * 0.85, ring * 0.65)
            b = lerp(b, c_ochre[2] * 0.85, ring * 0.65)

            shade = (0.82 + 0.28 * grain) * (1.0 - plank_seam * 0.48 - div * 0.35)
            # Darken right around boss flange (r < 0.27) and outer rim (r > 0.88)
            if rad < 0.28:
                shade *= lerp(0.55, 1.0, smoothstep(0.20, 0.28, rad))
            if rad > 0.86:
                shade *= lerp(1.0, 0.62, smoothstep(0.86, 0.98, rad))

            ht = 0.56 + (grain - 0.5) * 0.16 - plank_seam * 0.34 - chip * 0.10 + ring * 0.06

            col_buf[idx4] = clamp01(r * shade)
            col_buf[idx4 + 1] = clamp01(g * shade)
            col_buf[idx4 + 2] = clamp01(b * shade)
            col_buf[idx4 + 3] = 1.0

            hgt_buf[idx4] = clamp01(ht)
            hgt_buf[idx4 + 1] = clamp01(ht)
            hgt_buf[idx4 + 2] = clamp01(ht)
            hgt_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("VikingShieldCol", W, H, col_buf, "sRGB"),
        make_bpy_image_from_buffer("VikingShieldHgt", W, H, hgt_buf, "Non-Color"),
    )


# =============================================================================
# Cycles Procedural Material Factory
# =============================================================================


def _new_mat(name, roughness=0.72, preview_metallic=0.0):
    mat = bpy.data.materials.new(name=name)
    mat["preview_metallic"] = float(preview_metallic)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0  # Kept 0 during bake; restored for preview
    bsdf.inputs["Emission Strength"].default_value = 0.0
    return mat, nt, bsdf


def _add_noise_ramp_bump(
    nt,
    bsdf,
    color_stops,
    scale=10.0,
    detail=6.0,
    roughness=0.65,
    scale_vec=(1.0, 1.0, 1.0),
    bump_strength=0.35,
    bump_dist=0.015,
    coord="OBJECT",
):
    tex = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = scale_vec
    nt.links.new(tex.outputs["Object" if coord == "OBJECT" else "Generated"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = detail
    noise.inputs["Roughness"].default_value = roughness
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    while len(cr.elements) > 2:
        cr.elements.remove(cr.elements[-1])
    for idx, (pos, hx) in enumerate(color_stops):
        if idx < 2:
            el = cr.elements[idx]
            el.position = pos
        else:
            el = cr.elements.new(pos)
        el.color = hex_lin(hx)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    if bump_strength > 0.0:
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = bump_dist
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return tex, mp, noise, ramp


def mat_dark_oak(name="DarkOak", axis="Z", dark="#24170E", mid="#3E2A1B", hi="#5D412B", scale=7.0, bump_strength=0.52):
    mat, nt, bsdf = _new_mat(name, roughness=0.78, preview_metallic=0.0)
    sv = (5.0, 5.0, 0.7) if axis == "Z" else ((0.7, 5.0, 5.0) if axis == "X" else (5.0, 0.7, 5.0))
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.20, dark), (0.54, mid), (0.86, hi)],
        scale=scale,
        detail=8.0,
        roughness=0.70,
        scale_vec=sv,
        bump_strength=bump_strength,
        bump_dist=0.014,
    )
    return mat


def mat_aged_pine(name="AgedPine", axis="Y"):
    return mat_dark_oak(name, axis=axis, dark="#3C2A1A", mid="#66492E", hi="#8C6A47", scale=6.5, bump_strength=0.45)


def mat_bark_log(name="BarkLog"):
    """R5 high-contrast weathered cedar-brown striated timber bark with deep dark bark crevices along log Y-axis."""
    mat, nt, bsdf = _new_mat(name, roughness=0.86, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (15.5, 0.80, 15.5)
    nt.links.new(tex.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.6
    noise.inputs["Detail"].default_value = 10.0
    noise.inputs["Roughness"].default_value = 0.78
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 3.1
    nt.links.new(mp.outputs["Vector"], vor.inputs["Vector"])

    # Sharpen Voronoi crevices so dark longitudinal bark grooves carve deeply between warm cedar ridges
    vor_sharp = nt.nodes.new("ShaderNodeMapRange")
    vor_sharp.inputs["From Min"].default_value = 0.02
    vor_sharp.inputs["From Max"].default_value = 0.26
    vor_sharp.clamp = True
    nt.links.new(vor.outputs["Distance"], vor_sharp.inputs["Value"])

    mul_v = nt.nodes.new("ShaderNodeMath")
    mul_v.operation = "MULTIPLY"
    mul_v.inputs[1].default_value = 0.62
    nt.links.new(vor_sharp.outputs["Result"], mul_v.inputs[0])

    mul_n = nt.nodes.new("ShaderNodeMath")
    mul_n.operation = "MULTIPLY"
    mul_n.inputs[1].default_value = 0.48
    nt.links.new(noise.outputs["Fac"], mul_n.inputs[0])

    add_h = nt.nodes.new("ShaderNodeMath")
    add_h.operation = "ADD"
    add_h.use_clamp = True
    nt.links.new(mul_v.outputs["Value"], add_h.inputs[0])
    nt.links.new(mul_n.outputs["Value"], add_h.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.22
    cr.elements[0].color = hex_lin("#1E120A")
    cr.elements[1].position = 0.54
    cr.elements[1].color = hex_lin("#593923")
    el2 = cr.elements.new(0.84)
    el2.color = hex_lin("#8F6544")
    nt.links.new(add_h.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.15
    bump.inputs["Distance"].default_value = 0.036
    nt.links.new(add_h.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_log_end(name="LogEnd", img_col=None, img_hgt=None):
    """Concentric cut wood end-grain rings + radial heartwood cracks on DetailUV."""
    if img_col is not None:
        return mat_detail_image(name, img_col, img_hgt, roughness=0.84, bump_strength=0.82)
    mat, nt, bsdf = _new_mat(name, roughness=0.82, preview_metallic=0.0)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.20, "#46311D"), (0.55, "#745536"), (0.85, "#9A7751")],
        scale=14.0,
        detail=6.0,
        roughness=0.60,
        scale_vec=(2.5, 2.5, 2.5),
        bump_strength=0.35,
        bump_dist=0.01,
    )
    return mat


def mat_wrought_iron(name="WroughtIron", dark="#24272D", mid="#3B4048", hi="#5C636E", roughness=0.52, preview_metallic=0.82):
    mat, nt, bsdf = _new_mat(name, roughness=roughness, preview_metallic=preview_metallic)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.22, dark), (0.56, mid), (0.86, hi)],
        scale=18.0,
        detail=7.0,
        roughness=0.65,
        scale_vec=(1.0, 1.0, 1.0),
        bump_strength=0.38,
        bump_dist=0.008,
    )
    return mat


def mat_oath_flagstone(name="OathFlagstone"):
    """R4 weathered cracked dark-granite flagstone slabs with Voronoi fractures & dark forest moss (#2D3F22-#3F542C) in crevices."""
    mat, nt, bsdf = _new_mat(name, roughness=0.85, preview_metallic=0.0)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    tex = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 5.5
    noise.inputs["Detail"].default_value = 9.0
    noise.inputs["Roughness"].default_value = 0.74
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    moss_noise = nt.nodes.new("ShaderNodeTexNoise")
    moss_noise.inputs["Scale"].default_value = 3.2
    moss_noise.inputs["Detail"].default_value = 6.0
    moss_noise.inputs["Roughness"].default_value = 0.68
    nt.links.new(tex.outputs["Object"], moss_noise.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 4.6
    nt.links.new(tex.outputs["Object"], vor.inputs["Vector"])

    # Weathered granite slab stone tones
    stone_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = stone_ramp.color_ramp
    cr.elements[0].position = 0.18
    cr.elements[0].color = hex_lin("#24272D")
    cr.elements[1].position = 0.62
    cr.elements[1].color = hex_lin("#3E434B")
    el2 = cr.elements.new(0.88)
    el2.color = hex_lin("#565C66")
    nt.links.new(noise.outputs["Fac"], stone_ramp.inputs["Fac"])

    # Sharp dark stone cracks from Voronoi edges
    crack_mask = nt.nodes.new("ShaderNodeMapRange")
    crack_mask.inputs["From Min"].default_value = 0.0
    crack_mask.inputs["From Max"].default_value = 0.065
    crack_mask.clamp = True
    nt.links.new(vor.outputs["Distance"], crack_mask.inputs["Value"])

    mix_crack = nt.nodes.new("ShaderNodeMix")
    mix_crack.data_type = "RGBA"
    mix_crack.inputs["A"].default_value = hex_lin("#131518")
    nt.links.new(crack_mask.outputs["Result"], mix_crack.inputs["Factor"])
    nt.links.new(stone_ramp.outputs["Color"], mix_crack.inputs["B"])

    # Lush dark forest moss (#2D3F22 -> #3F542C) creeping across upward faces & slab edges
    up_fac = nt.nodes.new("ShaderNodeMapRange")
    up_fac.inputs["From Min"].default_value = 0.28
    up_fac.inputs["From Max"].default_value = 0.85
    up_fac.clamp = True
    nt.links.new(sep_n.outputs["Z"], up_fac.inputs["Value"])

    m_patch = nt.nodes.new("ShaderNodeMapRange")
    m_patch.inputs["From Min"].default_value = 0.44
    m_patch.inputs["From Max"].default_value = 0.72
    m_patch.clamp = True
    nt.links.new(moss_noise.outputs["Fac"], m_patch.inputs["Value"])

    m_fac = nt.nodes.new("ShaderNodeMath")
    m_fac.operation = "MULTIPLY"
    m_fac.use_clamp = True
    nt.links.new(up_fac.outputs["Result"], m_fac.inputs[0])
    nt.links.new(m_patch.outputs["Result"], m_fac.inputs[1])

    moss_ramp = nt.nodes.new("ShaderNodeValToRGB")
    moss_ramp.color_ramp.elements[0].position = 0.25
    moss_ramp.color_ramp.elements[0].color = hex_lin("#2D3F22")
    moss_ramp.color_ramp.elements[1].position = 0.78
    moss_ramp.color_ramp.elements[1].color = hex_lin("#3F542C")
    nt.links.new(noise.outputs["Fac"], moss_ramp.inputs["Fac"])

    mix_moss = nt.nodes.new("ShaderNodeMix")
    mix_moss.data_type = "RGBA"
    nt.links.new(m_fac.outputs["Value"], mix_moss.inputs["Factor"])
    nt.links.new(mix_crack.outputs["Result"], mix_moss.inputs["A"])
    nt.links.new(moss_ramp.outputs["Color"], mix_moss.inputs["B"])
    nt.links.new(mix_moss.outputs["Result"], bsdf.inputs["Base Color"])

    # Deep stone grain + sharp fracture crack bump
    mul_c = nt.nodes.new("ShaderNodeMath")
    mul_c.operation = "MULTIPLY"
    mul_c.inputs[1].default_value = 0.65
    nt.links.new(crack_mask.outputs["Result"], mul_c.inputs[0])
    add_b = nt.nodes.new("ShaderNodeMath")
    add_b.operation = "ADD"
    nt.links.new(mul_c.outputs["Value"], add_b.inputs[0])
    nt.links.new(noise.outputs["Fac"], add_b.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.66
    bump.inputs["Distance"].default_value = 0.024
    nt.links.new(add_b.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_oath_mortar(name="OathMortar"):
    """Dark weathered recessed flagstone mortar & damp mossy grout seams."""
    mat, nt, bsdf = _new_mat(name, roughness=0.92, preview_metallic=0.0)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.20, "#121417"), (0.58, "#1E2226"), (0.88, "#2A3324")],
        scale=16.0,
        detail=6.0,
        roughness=0.75,
        bump_strength=0.45,
        bump_dist=0.014,
    )
    return mat


def mat_forest_moss(name="OathForestMoss"):
    """Lush dark forest moss cushions (#2D3F22 -> #3F542C -> #4D6436) tucked into flagstone crevices."""
    mat, nt, bsdf = _new_mat(name, roughness=0.90, preview_metallic=0.0)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.18, "#24341B"), (0.52, "#2D3F22"), (0.84, "#3F542C")],
        scale=22.0,
        detail=8.0,
        roughness=0.78,
        bump_strength=0.62,
        bump_dist=0.018,
    )
    return mat


def mat_hammered_bronze(name="HammeredBronze", dark="#5C4424", mid="#9B7642", hi="#CEA564"):
    """Weathered burnished metallic riveted Viking bronze-gold."""
    mat, nt, bsdf = _new_mat(name, roughness=0.38, preview_metallic=0.86)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.16, dark), (0.54, mid), (0.88, hi)],
        scale=18.0,
        detail=7.0,
        roughness=0.62,
        scale_vec=(1.4, 1.4, 1.4),
        bump_strength=0.42,
        bump_dist=0.009,
    )
    return mat


def mat_hemp_rope(name="HempRope"):
    """R5 rich weathered braided twisted hemp rope (#7A6344-#A48B66 with deep dark strand valleys)."""
    mat, nt, bsdf = _new_mat(name, roughness=0.86, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "DIAGONAL"
    wave.inputs["Scale"].default_value = 20.0
    wave.inputs["Distortion"].default_value = 3.4
    wave.inputs["Detail"].default_value = 4.5
    nt.links.new(tex.outputs["Object"], wave.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 30.0
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    mix_f = nt.nodes.new("ShaderNodeMath")
    mix_f.operation = "MULTIPLY_ADD"
    mix_f.inputs[1].default_value = 0.68
    nt.links.new(wave.outputs["Fac"], mix_f.inputs[0])
    mul_n = nt.nodes.new("ShaderNodeMath")
    mul_n.operation = "MULTIPLY"
    mul_n.inputs[1].default_value = 0.32
    nt.links.new(noise.outputs["Fac"], mul_n.inputs[0])
    nt.links.new(mul_n.outputs["Value"], mix_f.inputs[2])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.18
    cr.elements[0].color = hex_lin("#473623")
    cr.elements[1].position = 0.54
    cr.elements[1].color = hex_lin("#7A6344")
    el2 = cr.elements.new(0.86)
    el2.color = hex_lin("#A48B66")
    nt.links.new(mix_f.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.90
    bump.inputs["Distance"].default_value = 0.022
    nt.links.new(mix_f.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_dark_leather(name="DarkLeather"):
    """Rich weathered dark brown oiled Viking leather for hanging straps."""
    mat, nt, bsdf = _new_mat(name, roughness=0.66, preview_metallic=0.0)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.20, "#1E120A"), (0.55, "#382214"), (0.86, "#543520")],
        scale=26.0,
        detail=6.0,
        roughness=0.68,
        scale_vec=(1.5, 1.5, 1.5),
        bump_strength=0.32,
        bump_dist=0.008,
    )
    return mat


def mat_dragon_carved_oak(name="DragonCarvedOak", axis="Y", bump_strength=0.96, bump_dist=0.032):
    """
    R7 AAA hand-carved weathered & charred Valheim oak shader for Dragonhead Prows:
      - Deep charred-oak grain (#120B07 -> #26180F -> #3D2819) with worn hand-carved ridge catchlights (#5B3D26)
      - Strong raytraced ShaderNodeAmbientOcclusion crevice darkening inside jaw, eye sockets, under brows,
        behind cheek scale plates, and around iron neck collars
      - Multi-layered anisotropic oak fibers + weathered drying checks + hand-adzed chisel striations in normal map
    """
    mat, nt, bsdf = _new_mat(name, roughness=0.82, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (7.5, 1.15, 7.5) if axis == "Y" else (7.5, 7.5, 1.15)
    nt.links.new(tex.outputs["Object"], mp.inputs["Vector"])

    # Coarse hand-carved oak grain fibers
    grain_n = nt.nodes.new("ShaderNodeTexNoise")
    grain_n.inputs["Scale"].default_value = 6.2
    grain_n.inputs["Detail"].default_value = 10.0
    grain_n.inputs["Roughness"].default_value = 0.74
    grain_n.inputs["Distortion"].default_value = 0.85
    nt.links.new(mp.outputs["Vector"], grain_n.inputs["Vector"])

    # Stretched weathered wood-check cracks & chisel gouge channels
    check_v = nt.nodes.new("ShaderNodeTexVoronoi")
    check_v.feature = "DISTANCE_TO_EDGE"
    check_v.inputs["Scale"].default_value = 5.4
    nt.links.new(mp.outputs["Vector"], check_v.inputs["Vector"])

    check_groove = nt.nodes.new("ShaderNodeMapRange")
    check_groove.inputs["From Min"].default_value = 0.0
    check_groove.inputs["From Max"].default_value = 0.14
    check_groove.clamp = True
    nt.links.new(check_v.outputs["Distance"], check_groove.inputs["Value"])

    # Fine hand-carved adze/grain ripple bands
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X" if axis == "Y" else "Y"
    wave.inputs["Scale"].default_value = 3.8
    wave.inputs["Distortion"].default_value = 5.5
    wave.inputs["Detail"].default_value = 6.0
    wave.inputs["Detail Roughness"].default_value = 0.65
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    # Combine fibrous grain + wave bands + check cracks into charred-oak wood value
    w_comb1 = nt.nodes.new("ShaderNodeMath")
    w_comb1.operation = "MULTIPLY_ADD"
    w_comb1.inputs[1].default_value = 0.64
    nt.links.new(grain_n.outputs["Fac"], w_comb1.inputs[0])
    w_wave_s = nt.nodes.new("ShaderNodeMath")
    w_wave_s.operation = "MULTIPLY"
    w_wave_s.inputs[1].default_value = 0.36
    nt.links.new(wave.outputs["Fac"], w_wave_s.inputs[0])
    nt.links.new(w_wave_s.outputs["Value"], w_comb1.inputs[2])

    w_checked = nt.nodes.new("ShaderNodeMath")
    w_checked.operation = "MULTIPLY"
    w_checked.use_clamp = True
    nt.links.new(w_comb1.outputs["Value"], w_checked.inputs[0])
    check_dark = nt.nodes.new("ShaderNodeMapRange")
    check_dark.inputs["From Min"].default_value = 0.0
    check_dark.inputs["From Max"].default_value = 1.0
    check_dark.inputs["To Min"].default_value = 0.24
    check_dark.inputs["To Max"].default_value = 1.0
    check_dark.clamp = True
    nt.links.new(check_groove.outputs["Result"], check_dark.inputs["Value"])
    nt.links.new(check_dark.outputs["Result"], w_checked.inputs[1])

    # Deep charred Valheim oak ramp (dark smoked grain -> weathered warm-dark oak -> worn chiseled ridge)
    oak_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = oak_ramp.color_ramp
    cr.elements[0].position = 0.14
    cr.elements[0].color = hex_lin("#120B07")
    cr.elements[1].position = 0.44
    cr.elements[1].color = hex_lin("#26180F")
    el2 = cr.elements.new(0.74)
    el2.color = hex_lin("#3F291A")
    el3 = cr.elements.new(0.95)
    el3.color = hex_lin("#5B3D26")
    nt.links.new(w_checked.outputs["Value"], oak_ramp.inputs["Fac"])

    # Highlight sharp carved edges (brow crests, snout bridge, jaw angles, dorsal spines) with worn oak catchlight
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    edge_wear = nt.nodes.new("ShaderNodeMapRange")
    edge_wear.inputs["From Min"].default_value = 0.515
    edge_wear.inputs["From Max"].default_value = 0.610
    edge_wear.inputs["To Min"].default_value = 0.0
    edge_wear.inputs["To Max"].default_value = 0.42
    edge_wear.clamp = True
    nt.links.new(geom.outputs["Pointiness"], edge_wear.inputs["Value"])

    mix_wear = nt.nodes.new("ShaderNodeMix")
    mix_wear.data_type = "RGBA"
    mix_wear.inputs["B"].default_value = hex_lin("#6B492E")
    nt.links.new(edge_wear.outputs["Result"], mix_wear.inputs["Factor"])
    nt.links.new(oak_ramp.outputs["Color"], mix_wear.inputs["A"])

    # Strong raytraced crevice AO inside jaw, eye sockets, under brows, cheek scales, and iron collars!
    ao_node = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_node.samples = 16
    ao_node.only_local = True
    ao_node.inputs["Distance"].default_value = 0.42

    ao_curve = nt.nodes.new("ShaderNodeMapRange")
    ao_curve.inputs["From Min"].default_value = 0.14
    ao_curve.inputs["From Max"].default_value = 0.88
    ao_curve.inputs["To Min"].default_value = 0.10
    ao_curve.inputs["To Max"].default_value = 1.0
    ao_curve.clamp = True
    nt.links.new(ao_node.outputs["AO"], ao_curve.inputs["Value"])

    # Multiply steep crevice AO into weathered oak color (darkens recessed sockets/jaw down to deep charred oak)
    ao_tint = nt.nodes.new("ShaderNodeMix")
    ao_tint.data_type = "RGBA"
    ao_tint.inputs["A"].default_value = hex_lin("#0B0603")
    nt.links.new(ao_curve.outputs["Result"], ao_tint.inputs["Factor"])
    nt.links.new(mix_wear.outputs["Result"], ao_tint.inputs["B"])
    nt.links.new(ao_tint.outputs["Result"], bsdf.inputs["Base Color"])

    # Deep hand-carved normal bump: wood grain + sharp weathered checks + adze bands
    b_comb = nt.nodes.new("ShaderNodeMath")
    b_comb.operation = "MULTIPLY_ADD"
    b_comb.inputs[1].default_value = 0.55
    nt.links.new(w_comb1.outputs["Value"], b_comb.inputs[0])
    b_chk = nt.nodes.new("ShaderNodeMath")
    b_chk.operation = "MULTIPLY"
    b_chk.inputs[1].default_value = 0.65
    nt.links.new(check_groove.outputs["Result"], b_chk.inputs[0])
    nt.links.new(b_chk.outputs["Value"], b_comb.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = bump_dist
    nt.links.new(b_comb.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_dragon_horn(name="DragonHorn"):
    """R7 weathered dark-ringed Viking dragon horn & fang keratin shader with deep root socket AO."""
    mat, nt, bsdf = _new_mat(name, roughness=0.58, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.2, 2.2, 6.5)
    nt.links.new(tex.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 7.5
    noise.inputs["Detail"].default_value = 7.0
    noise.inputs["Roughness"].default_value = 0.64
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 4.2
    wave.inputs["Distortion"].default_value = 3.2
    wave.inputs["Detail"].default_value = 4.0
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    comb = nt.nodes.new("ShaderNodeMath")
    comb.operation = "MULTIPLY_ADD"
    comb.inputs[1].default_value = 0.58
    nt.links.new(noise.outputs["Fac"], comb.inputs[0])
    w_s = nt.nodes.new("ShaderNodeMath")
    w_s.operation = "MULTIPLY"
    w_s.inputs[1].default_value = 0.42
    nt.links.new(wave.outputs["Fac"], w_s.inputs[0])
    nt.links.new(w_s.outputs["Value"], comb.inputs[2])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.20
    cr.elements[0].color = hex_lin("#231B13")
    cr.elements[1].position = 0.56
    cr.elements[1].color = hex_lin("#554634")
    el2 = cr.elements.new(0.88)
    el2.color = hex_lin("#8A785D")
    nt.links.new(comb.outputs["Value"], ramp.inputs["Fac"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.only_local = True
    ao.inputs["Distance"].default_value = 0.30
    ao_r = nt.nodes.new("ShaderNodeMapRange")
    ao_r.inputs["From Min"].default_value = 0.15
    ao_r.inputs["From Max"].default_value = 0.85
    ao_r.inputs["To Min"].default_value = 0.22
    ao_r.inputs["To Max"].default_value = 1.0
    ao_r.clamp = True
    nt.links.new(ao.outputs["AO"], ao_r.inputs["Value"])

    ao_mix = nt.nodes.new("ShaderNodeMix")
    ao_mix.data_type = "RGBA"
    ao_mix.inputs["A"].default_value = hex_lin("#120C07")
    nt.links.new(ao_r.outputs["Result"], ao_mix.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], ao_mix.inputs["B"])
    nt.links.new(ao_mix.outputs["Result"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.58
    bump.inputs["Distance"].default_value = 0.016
    nt.links.new(comb.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_aged_horn(name="AgedHorn"):
    mat, nt, bsdf = _new_mat(name, roughness=0.62, preview_metallic=0.0)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.18, "#332A1F"), (0.54, "#665843"), (0.86, "#94846A")],
        scale=11.0,
        detail=6.0,
        roughness=0.58,
        scale_vec=(1.0, 1.0, 2.5),
        bump_strength=0.32,
        bump_dist=0.01,
    )
    return mat


def mat_charcoal_slate(name="CharcoalSlate", moss_z=0.42, moss_strength=0.75):
    """Weathered charcoal-slate Viking monolith / ashlar plinth stone with mossy crevice patina."""
    mat, nt, bsdf = _new_mat(name, roughness=0.84, preview_metallic=0.0)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    tex = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.5
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.72
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 3.8
    nt.links.new(tex.outputs["Object"], vor.inputs["Vector"])

    # Base stone color ramp
    stone_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = stone_ramp.color_ramp
    cr.elements[0].position = 0.22
    cr.elements[0].color = hex_lin("#22252B")
    cr.elements[1].position = 0.80
    cr.elements[1].color = hex_lin("#484D56")
    nt.links.new(noise.outputs["Fac"], stone_ramp.inputs["Fac"])

    # Moss mask on low Z & upward-facing plinth steps
    map_z = nt.nodes.new("ShaderNodeMapRange")
    map_z.inputs["From Min"].default_value = moss_z
    map_z.inputs["From Max"].default_value = moss_z - 0.36
    map_z.clamp = True
    nt.links.new(sep_p.outputs["Z"], map_z.inputs["Value"])

    up_fac = nt.nodes.new("ShaderNodeMapRange")
    up_fac.inputs["From Min"].default_value = 0.35
    up_fac.inputs["From Max"].default_value = 0.85
    up_fac.clamp = True
    nt.links.new(sep_n.outputs["Z"], up_fac.inputs["Value"])

    m_mul1 = nt.nodes.new("ShaderNodeMath")
    m_mul1.operation = "MULTIPLY"
    nt.links.new(map_z.outputs["Result"], m_mul1.inputs[0])
    nt.links.new(up_fac.outputs["Result"], m_mul1.inputs[1])

    m_mul2 = nt.nodes.new("ShaderNodeMath")
    m_mul2.operation = "MULTIPLY"
    nt.links.new(m_mul1.outputs["Value"], m_mul2.inputs[0])
    nt.links.new(noise.outputs["Fac"], m_mul2.inputs[1])

    m_gain = nt.nodes.new("ShaderNodeMath")
    m_gain.operation = "MULTIPLY"
    m_gain.inputs[1].default_value = moss_strength * 1.45
    m_gain.use_clamp = True
    nt.links.new(m_mul2.outputs["Value"], m_gain.inputs[0])

    mix_moss = nt.nodes.new("ShaderNodeMix")
    mix_moss.data_type = "RGBA"
    mix_moss.inputs["B"].default_value = hex_lin("#3B4D2B")
    nt.links.new(m_gain.outputs["Value"], mix_moss.inputs["Factor"])
    nt.links.new(stone_ramp.outputs["Color"], mix_moss.inputs["A"])
    nt.links.new(mix_moss.outputs["Result"], bsdf.inputs["Base Color"])

    # Combine rock noise + voronoi fracture cracks into bump
    mix_b = nt.nodes.new("ShaderNodeMath")
    mix_b.operation = "ADD"
    nt.links.new(noise.outputs["Fac"], mix_b.inputs[0])
    m_vor = nt.nodes.new("ShaderNodeMath")
    m_vor.operation = "MULTIPLY"
    m_vor.inputs[1].default_value = 0.45
    nt.links.new(vor.outputs["Distance"], m_vor.inputs[0])
    nt.links.new(m_vor.outputs["Value"], mix_b.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.52
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(mix_b.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_oathstone_front(name="OathstoneFront", img_col=None, img_hgt=None, img_emi=None):
    mat, nt, bsdf = _new_mat(name, roughness=0.80, preview_metallic=0.0)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "DetailUV"

    t_col = nt.nodes.new("ShaderNodeTexImage")
    t_col.image = img_col
    nt.links.new(uv.outputs["UV"], t_col.inputs["Vector"])
    nt.links.new(t_col.outputs["Color"], bsdf.inputs["Base Color"])

    t_hgt = nt.nodes.new("ShaderNodeTexImage")
    t_hgt.image = img_hgt
    nt.links.new(uv.outputs["UV"], t_hgt.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.88
    bump.inputs["Distance"].default_value = 0.032
    nt.links.new(t_hgt.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    t_emi = nt.nodes.new("ShaderNodeTexImage")
    t_emi.image = img_emi
    nt.links.new(uv.outputs["UV"], t_emi.inputs["Vector"])
    nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 2.8
    return mat


def mat_oath_ember_coals(name="OathEmberCoals", crack_hex="#FF3B14", strength=1.9):
    """
    R6 AAA chunky dark-charcoal Viking ember coals (#1A1210-#2B1C16 rocky charcoal lumps
    with narrow recessed #FF3B14 glowing ember cracks in emission + deep rocky Voronoi relief).
    """
    mat, nt, bsdf = _new_mat(name, roughness=0.92, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")

    # Gentle organic warp so charcoal chunks look jagged & fractured without collapsing cells
    warp_noise = nt.nodes.new("ShaderNodeTexNoise")
    warp_noise.inputs["Scale"].default_value = 14.0
    warp_noise.inputs["Detail"].default_value = 5.0
    warp_noise.inputs["Roughness"].default_value = 0.70
    nt.links.new(tex.outputs["Object"], warp_noise.inputs["Vector"])

    warp_mix = nt.nodes.new("ShaderNodeMix")
    warp_mix.data_type = "VECTOR"
    warp_mix.inputs["Factor"].default_value = 0.045
    nt.links.new(tex.outputs["Object"], warp_mix.inputs["A"])
    nt.links.new(warp_noise.outputs["Color"], warp_mix.inputs["B"])

    # Chunky 6-8cm charcoal lumps (Scale=14) with narrow recessed Voronoi fissures
    vor_edge = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_edge.feature = "DISTANCE_TO_EDGE"
    vor_edge.inputs["Scale"].default_value = 14.0
    nt.links.new(warp_mix.outputs["Result"], vor_edge.inputs["Vector"])

    # Voronoi F1 gives per-chunk tonal height variation across rocky dark charcoal pieces
    vor_cell = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_cell.feature = "F1"
    vor_cell.inputs["Scale"].default_value = 14.0
    nt.links.new(warp_mix.outputs["Result"], vor_cell.inputs["Vector"])

    # Fine porous charcoal fracture grain
    rock_noise = nt.nodes.new("ShaderNodeTexNoise")
    rock_noise.inputs["Scale"].default_value = 42.0
    rock_noise.inputs["Detail"].default_value = 8.0
    rock_noise.inputs["Roughness"].default_value = 0.78
    nt.links.new(tex.outputs["Object"], rock_noise.inputs["Vector"])

    # Combine fine rock grain with cell variation for authentic dark charcoal #1A1210-#2B1C16 albedo
    coal_mix_fac = nt.nodes.new("ShaderNodeMath")
    coal_mix_fac.operation = "MULTIPLY_ADD"
    coal_mix_fac.inputs[1].default_value = 0.62
    nt.links.new(rock_noise.outputs["Fac"], coal_mix_fac.inputs[0])
    nt.links.new(vor_cell.outputs["Distance"], coal_mix_fac.inputs[2])

    cr_coal = nt.nodes.new("ShaderNodeValToRGB")
    cr_coal.color_ramp.elements[0].position = 0.28
    cr_coal.color_ramp.elements[0].color = hex_lin("#1A1210")
    e_mid = cr_coal.color_ramp.elements.new(0.68)
    e_mid.color = hex_lin("#2B1C16")
    cr_coal.color_ramp.elements[2].position = 0.96
    cr_coal.color_ramp.elements[2].color = hex_lin("#34231B")
    nt.links.new(coal_mix_fac.outputs["Value"], cr_coal.inputs["Fac"])

    # Tight recessed crack mask (~18% deep crevices, ~82% dark chunky charcoal lumps!)
    crack_mask = nt.nodes.new("ShaderNodeMapRange")
    crack_mask.inputs["From Min"].default_value = 0.00
    crack_mask.inputs["From Max"].default_value = 0.038
    crack_mask.inputs["To Min"].default_value = 1.0
    crack_mask.inputs["To Max"].default_value = 0.0
    crack_mask.clamp = True
    nt.links.new(vor_edge.outputs["Distance"], crack_mask.inputs["Value"])

    # Albedo: predominantly dark chunky charcoal (#1A1210-#2B1C16) with deep dark-ember fissures
    mix_albedo = nt.nodes.new("ShaderNodeMix")
    mix_albedo.data_type = "RGBA"
    mix_albedo.inputs["B"].default_value = hex_lin("#7A1D0A")
    nt.links.new(crack_mask.outputs["Result"], mix_albedo.inputs["Factor"])
    nt.links.new(cr_coal.outputs["Color"], mix_albedo.inputs["A"])
    nt.links.new(mix_albedo.outputs["Result"], bsdf.inputs["Base Color"])

    # Recessed glowing #FF3B14 ember fissures ONLY inside narrow cracks (0 on all charcoal lump tops!)
    smolder = nt.nodes.new("ShaderNodeTexNoise")
    smolder.inputs["Scale"].default_value = 7.5
    smolder.inputs["Detail"].default_value = 3.0
    nt.links.new(tex.outputs["Object"], smolder.inputs["Vector"])

    smolder_range = nt.nodes.new("ShaderNodeMapRange")
    smolder_range.inputs["From Min"].default_value = 0.28
    smolder_range.inputs["From Max"].default_value = 0.76
    smolder_range.inputs["To Min"].default_value = 0.25
    smolder_range.inputs["To Max"].default_value = 1.0
    smolder_range.clamp = True
    nt.links.new(smolder.outputs["Fac"], smolder_range.inputs["Value"])

    cr_emi = nt.nodes.new("ShaderNodeValToRGB")
    cr_emi.color_ramp.elements[0].position = 0.000
    cr_emi.color_ramp.elements[0].color = hex_lin(crack_hex)
    e_wall = cr_emi.color_ramp.elements.new(0.018)
    e_wall.color = hex_lin("#9E1C06")
    cr_emi.color_ramp.elements[2].position = 0.042
    cr_emi.color_ramp.elements[2].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(vor_edge.outputs["Distance"], cr_emi.inputs["Fac"])

    emi_mod = nt.nodes.new("ShaderNodeMix")
    emi_mod.data_type = "RGBA"
    emi_mod.blend_type = "MULTIPLY"
    emi_mod.inputs["Factor"].default_value = 1.0
    nt.links.new(cr_emi.outputs["Color"], emi_mod.inputs["A"])
    nt.links.new(smolder_range.outputs["Result"], emi_mod.inputs["B"])
    nt.links.new(emi_mod.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = strength

    # Deep 3D rocky charcoal chunk normal bump (steep craggy rock walls rising out of narrow cracks)
    chunk_h = nt.nodes.new("ShaderNodeMapRange")
    chunk_h.inputs["From Min"].default_value = 0.0
    chunk_h.inputs["From Max"].default_value = 0.14
    chunk_h.inputs["To Min"].default_value = 0.0
    chunk_h.inputs["To Max"].default_value = 0.85
    chunk_h.clamp = True
    nt.links.new(vor_edge.outputs["Distance"], chunk_h.inputs["Value"])

    comb_h = nt.nodes.new("ShaderNodeMath")
    comb_h.operation = "MULTIPLY_ADD"
    comb_h.inputs[1].default_value = 0.25
    nt.links.new(rock_noise.outputs["Fac"], comb_h.inputs[0])
    nt.links.new(chunk_h.outputs["Result"], comb_h.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.96
    bump.inputs["Distance"].default_value = 0.036
    nt.links.new(comb_h.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_ember_coals(name="EmberCoals", glow_hex="#FF3814", strength=3.4):
    mat, nt, bsdf = _new_mat(name, roughness=0.86, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 26.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.75
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    # Charred dark coal albedo with orange cracks
    cr_col = nt.nodes.new("ShaderNodeValToRGB")
    cr_col.color_ramp.elements[0].position = 0.36
    cr_col.color_ramp.elements[0].color = hex_lin("#181414")
    cr_col.color_ramp.elements[1].position = 0.68
    cr_col.color_ramp.elements[1].color = hex_lin("#B82C12")
    nt.links.new(noise.outputs["Fac"], cr_col.inputs["Fac"])
    nt.links.new(cr_col.outputs["Color"], bsdf.inputs["Base Color"])

    # Glowing fissures
    cr_emi = nt.nodes.new("ShaderNodeValToRGB")
    cr_emi.color_ramp.elements[0].position = 0.45
    cr_emi.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr_emi.color_ramp.elements[1].position = 0.76
    cr_emi.color_ramp.elements[1].color = hex_lin(glow_hex)
    nt.links.new(noise.outputs["Fac"], cr_emi.inputs["Fac"])
    nt.links.new(cr_emi.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = strength

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.65
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_glow_eye(name="GlowEye", glow_hex="#FFA628", strength=3.8):
    mat, nt, bsdf = _new_mat(name, roughness=0.25, preview_metallic=0.0)
    bsdf.inputs["Base Color"].default_value = hex_lin(glow_hex)
    bsdf.inputs["Emission Color"].default_value = hex_lin(glow_hex)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def mat_detail_image(name, img_col, img_hgt=None, img_emi=None, roughness=0.80, bump_strength=0.45, emi_strength=2.8, bump_dist=0.015):
    mat, nt, bsdf = _new_mat(name, roughness=roughness, preview_metallic=0.0)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "DetailUV"

    if img_col is not None:
        tc = nt.nodes.new("ShaderNodeTexImage")
        tc.image = img_col
        nt.links.new(uv.outputs["UV"], tc.inputs["Vector"])
        nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])

    if img_hgt is not None:
        th = nt.nodes.new("ShaderNodeTexImage")
        th.image = img_hgt
        nt.links.new(uv.outputs["UV"], th.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = bump_dist
        nt.links.new(th.outputs["Color"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if img_emi is not None:
        te = nt.nodes.new("ShaderNodeTexImage")
        te.image = img_emi
        te.extension = "CLIP"
        nt.links.new(uv.outputs["UV"], te.inputs["Vector"])
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_strength
    return mat


def mat_weathered_blue_granite(name="FrostBlueGranite"):
    """R3 weathered blue-grey granite (#4E5D6B) with crisp frost-dusted bevel highlights (#9AB3C4) — NEVER crushes pitch-black!"""
    mat, nt, bsdf = _new_mat(name, roughness=0.72, preview_metallic=0.0)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    tex = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 7.5
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.68
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 4.2
    nt.links.new(tex.outputs["Object"], vor.inputs["Vector"])

    # Lightened weathered blue-grey granite ramp
    stone_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = stone_ramp.color_ramp
    cr.elements[0].position = 0.18
    cr.elements[0].color = hex_lin("#3E4C59")
    cr.elements[1].position = 0.62
    cr.elements[1].color = hex_lin("#586978")
    el2 = cr.elements.new(0.88)
    el2.color = hex_lin("#7A8FA1")
    nt.links.new(noise.outputs["Fac"], stone_ramp.inputs["Fac"])

    # Frost-dusted bevel highlights (#9AB3C4) on upward/chamfered faces + edge catchlights
    up_fac = nt.nodes.new("ShaderNodeMapRange")
    up_fac.inputs["From Min"].default_value = 0.25
    up_fac.inputs["From Max"].default_value = 0.78
    up_fac.clamp = True
    nt.links.new(sep_n.outputs["Z"], up_fac.inputs["Value"])

    edge_frost = nt.nodes.new("ShaderNodeMath")
    edge_frost.operation = "MULTIPLY_ADD"
    edge_frost.inputs[1].default_value = 0.55
    edge_frost.use_clamp = True
    nt.links.new(up_fac.outputs["Result"], edge_frost.inputs[0])

    n_frost = nt.nodes.new("ShaderNodeMath")
    n_frost.operation = "MULTIPLY"
    n_frost.inputs[1].default_value = 0.28
    nt.links.new(noise.outputs["Fac"], n_frost.inputs[0])
    nt.links.new(n_frost.outputs["Value"], edge_frost.inputs[2])

    mix_frost = nt.nodes.new("ShaderNodeMix")
    mix_frost.data_type = "RGBA"
    mix_frost.inputs["B"].default_value = hex_lin("#9AB3C4")
    nt.links.new(edge_frost.outputs["Value"], mix_frost.inputs["Factor"])
    nt.links.new(stone_ramp.outputs["Color"], mix_frost.inputs["A"])
    nt.links.new(mix_frost.outputs["Result"], bsdf.inputs["Base Color"])

    mix_b = nt.nodes.new("ShaderNodeMath")
    mix_b.operation = "ADD"
    nt.links.new(noise.outputs["Fac"], mix_b.inputs[0])
    m_vor = nt.nodes.new("ShaderNodeMath")
    m_vor.operation = "MULTIPLY"
    m_vor.inputs[1].default_value = 0.42
    nt.links.new(vor.outputs["Distance"], m_vor.inputs[0])
    nt.links.new(m_vor.outputs["Value"], mix_b.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.48
    bump.inputs["Distance"].default_value = 0.018
    nt.links.new(mix_b.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_frost_obelisk_runes(name="FrostObeliskRunes", img_hgt=None, img_emi=None):
    """R3 weathered blue-grey granite (#4E5D6B / #9AB3C4 frost dust) + razor-sharp #58E8FF chiseled runes."""
    mat, nt, bsdf = _new_mat(name, roughness=0.72, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 8.5
    noise.inputs["Detail"].default_value = 8.0
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.20
    cr.elements[0].color = hex_lin("#455462")
    cr.elements[1].position = 0.68
    cr.elements[1].color = hex_lin("#5E7080")
    el2 = cr.elements.new(0.90)
    el2.color = hex_lin("#9AB3C4")
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "DetailUV"
    te = nt.nodes.new("ShaderNodeTexImage")
    te.image = img_emi
    nt.links.new(uv.outputs["UV"], te.inputs["Vector"])

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.inputs["B"].default_value = hex_lin("#58E8FF")
    nt.links.new(te.outputs["Color"], mix_c.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix_c.inputs["A"])
    nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])

    nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 3.4

    th = nt.nodes.new("ShaderNodeTexImage")
    th.image = img_hgt
    nt.links.new(uv.outputs["UV"], th.inputs["Vector"])

    add_h = nt.nodes.new("ShaderNodeMath")
    add_h.operation = "ADD"
    nt.links.new(th.outputs["Color"], add_h.inputs[0])
    mul_n = nt.nodes.new("ShaderNodeMath")
    mul_n.operation = "MULTIPLY"
    mul_n.inputs[1].default_value = 0.22
    nt.links.new(noise.outputs["Fac"], mul_n.inputs[0])
    nt.links.new(mul_n.outputs["Value"], add_h.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.72
    bump.inputs["Distance"].default_value = 0.022
    nt.links.new(add_h.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_loki_rune_belt(name="LokiRuneBelt", img_col=None, img_hgt=None, img_emi=None):
    """R8 hammered forged dark-iron waist band (#1C1F24 -> #4A4F57) with recessed vivid #18FF78 emerald runes."""
    mat, nt, bsdf = _new_mat(name, roughness=0.46, preview_metallic=0.80)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "DetailUV"

    te = nt.nodes.new("ShaderNodeTexImage")
    te.image = img_emi
    nt.links.new(uv.outputs["UV"], te.inputs["Vector"])

    if img_col is not None:
        tc = nt.nodes.new("ShaderNodeTexImage")
        tc.image = img_col
        nt.links.new(uv.outputs["UV"], tc.inputs["Vector"])

        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 16
        ao.only_local = True
        ao.inputs["Distance"].default_value = 0.24
        ao_r = nt.nodes.new("ShaderNodeMapRange")
        ao_r.inputs["From Min"].default_value = 0.14
        ao_r.inputs["From Max"].default_value = 0.88
        ao_r.inputs["To Min"].default_value = 0.35
        ao_r.inputs["To Max"].default_value = 1.0
        ao_r.clamp = True
        nt.links.new(ao.outputs["AO"], ao_r.inputs["Value"])

        ao_mix = nt.nodes.new("ShaderNodeMix")
        ao_mix.data_type = "RGBA"
        ao_mix.inputs["A"].default_value = hex_lin("#101215")
        nt.links.new(ao_r.outputs["Result"], ao_mix.inputs["Factor"])
        nt.links.new(tc.outputs["Color"], ao_mix.inputs["B"])

        # Preserve full brightness of vivid emerald runes over dark AO iron
        mix_c = nt.nodes.new("ShaderNodeMix")
        mix_c.data_type = "RGBA"
        mix_c.inputs["B"].default_value = hex_lin("#18FF78")
        nt.links.new(te.outputs["Color"], mix_c.inputs["Factor"])
        nt.links.new(ao_mix.outputs["Result"], mix_c.inputs["A"])
        nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        mix_c = nt.nodes.new("ShaderNodeMix")
        mix_c.data_type = "RGBA"
        mix_c.inputs["A"].default_value = hex_lin("#262A30")
        mix_c.inputs["B"].default_value = hex_lin("#18FF78")
        nt.links.new(te.outputs["Color"], mix_c.inputs["Factor"])
        nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])

    nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 3.6

    th = nt.nodes.new("ShaderNodeTexImage")
    th.image = img_hgt
    nt.links.new(uv.outputs["UV"], th.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.84
    bump.inputs["Distance"].default_value = 0.022
    nt.links.new(th.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_loki_charred_oak(name="LokiCharredOak", axis="Z", is_cap=False):
    """
    R8 AAA weathered dark charred oak timber (#1B140E -> #2E2218) with deep charred drying checks,
    hand-hewn wood grain striations, worn edge catchlights, and deep raytraced crevice AO.
    Eliminates flat painted barrel / flat orange-brown cap look so bronze Loki emblem & #18FF78 runes pop.
    """
    mat, nt, bsdf = _new_mat(name, roughness=0.84, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    if is_cap:
        mp.inputs["Scale"].default_value = (1.3, 8.0, 5.5)
    elif axis == "Z":
        mp.inputs["Scale"].default_value = (8.5, 8.5, 1.15)
    else:
        mp.inputs["Scale"].default_value = (1.15, 8.5, 8.5)
    nt.links.new(tex.outputs["Object"], mp.inputs["Vector"])

    # Coarse fibrous dark oak grain
    grain_n = nt.nodes.new("ShaderNodeTexNoise")
    grain_n.inputs["Scale"].default_value = 6.8
    grain_n.inputs["Detail"].default_value = 10.0
    grain_n.inputs["Roughness"].default_value = 0.76
    grain_n.inputs["Distortion"].default_value = 0.85
    nt.links.new(mp.outputs["Vector"], grain_n.inputs["Vector"])

    # Deep weathered oak drying checks & plank/stave seams
    check_v = nt.nodes.new("ShaderNodeTexVoronoi")
    check_v.feature = "DISTANCE_TO_EDGE"
    check_v.inputs["Scale"].default_value = 5.2
    nt.links.new(mp.outputs["Vector"], check_v.inputs["Vector"])

    check_groove = nt.nodes.new("ShaderNodeMapRange")
    check_groove.inputs["From Min"].default_value = 0.0
    check_groove.inputs["From Max"].default_value = 0.15
    check_groove.clamp = True
    nt.links.new(check_v.outputs["Distance"], check_groove.inputs["Value"])

    # Hand-adzed annual timber growth ring bands
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y" if is_cap else "X"
    wave.inputs["Scale"].default_value = 4.4
    wave.inputs["Distortion"].default_value = 5.2
    wave.inputs["Detail"].default_value = 6.0
    wave.inputs["Detail Roughness"].default_value = 0.66
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    w_comb = nt.nodes.new("ShaderNodeMath")
    w_comb.operation = "MULTIPLY_ADD"
    w_comb.inputs[1].default_value = 0.62
    nt.links.new(grain_n.outputs["Fac"], w_comb.inputs[0])
    w_wave = nt.nodes.new("ShaderNodeMath")
    w_wave.operation = "MULTIPLY"
    w_wave.inputs[1].default_value = 0.38
    nt.links.new(wave.outputs["Fac"], w_wave.inputs[0])
    nt.links.new(w_wave.outputs["Value"], w_comb.inputs[2])

    w_checked = nt.nodes.new("ShaderNodeMath")
    w_checked.operation = "MULTIPLY"
    w_checked.use_clamp = True
    nt.links.new(w_comb.outputs["Value"], w_checked.inputs[0])
    chk_dark = nt.nodes.new("ShaderNodeMapRange")
    chk_dark.inputs["From Min"].default_value = 0.0
    chk_dark.inputs["From Max"].default_value = 1.0
    chk_dark.inputs["To Min"].default_value = 0.22
    chk_dark.inputs["To Max"].default_value = 1.0
    chk_dark.clamp = True
    nt.links.new(check_groove.outputs["Result"], chk_dark.inputs["Value"])
    nt.links.new(chk_dark.outputs["Result"], w_checked.inputs[1])

    # Rich dark charred oak timber palette (#1B140E -> #2E2218, deeply smoked checks #0E0A07)
    oak_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = oak_ramp.color_ramp
    cr.elements[0].position = 0.14
    cr.elements[0].color = hex_lin("#0F0B07")
    cr.elements[1].position = 0.40
    cr.elements[1].color = hex_lin("#1E1610")
    el2 = cr.elements.new(0.72)
    el2.color = hex_lin("#34261B" if not is_cap else "#302319")
    el3 = cr.elements.new(0.94)
    el3.color = hex_lin("#483627" if not is_cap else "#413123")
    nt.links.new(w_checked.outputs["Value"], oak_ramp.inputs["Fac"])

    # Subtle weathered chamfer edge wear on octagonal bevels & cap rim
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    edge_wear = nt.nodes.new("ShaderNodeMapRange")
    edge_wear.inputs["From Min"].default_value = 0.515
    edge_wear.inputs["From Max"].default_value = 0.615
    edge_wear.inputs["To Min"].default_value = 0.0
    edge_wear.inputs["To Max"].default_value = 0.34
    edge_wear.clamp = True
    nt.links.new(geom.outputs["Pointiness"], edge_wear.inputs["Value"])

    mix_wear = nt.nodes.new("ShaderNodeMix")
    mix_wear.data_type = "RGBA"
    mix_wear.inputs["B"].default_value = hex_lin("#503D2C")
    nt.links.new(edge_wear.outputs["Result"], mix_wear.inputs["Factor"])
    nt.links.new(oak_ramp.outputs["Color"], mix_wear.inputs["A"])

    # Deep raytraced crevice AO beneath iron collars, lever bracket, Loki mask, and plinth steps
    ao_node = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_node.samples = 16
    ao_node.only_local = True
    ao_node.inputs["Distance"].default_value = 0.24

    ao_curve = nt.nodes.new("ShaderNodeMapRange")
    ao_curve.inputs["From Min"].default_value = 0.14
    ao_curve.inputs["From Max"].default_value = 0.80
    ao_curve.inputs["To Min"].default_value = 0.22
    ao_curve.inputs["To Max"].default_value = 1.0
    ao_curve.clamp = True
    nt.links.new(ao_node.outputs["AO"], ao_curve.inputs["Value"])

    ao_tint = nt.nodes.new("ShaderNodeMix")
    ao_tint.data_type = "RGBA"
    ao_tint.inputs["A"].default_value = hex_lin("#080503")
    nt.links.new(ao_curve.outputs["Result"], ao_tint.inputs["Factor"])
    nt.links.new(mix_wear.outputs["Result"], ao_tint.inputs["B"])
    nt.links.new(ao_tint.outputs["Result"], bsdf.inputs["Base Color"])

    # Crisp hand-hewn charred oak grain & check-crack normal bump
    b_comb = nt.nodes.new("ShaderNodeMath")
    b_comb.operation = "MULTIPLY_ADD"
    b_comb.inputs[1].default_value = 0.56
    nt.links.new(w_comb.outputs["Value"], b_comb.inputs[0])
    b_chk = nt.nodes.new("ShaderNodeMath")
    b_chk.operation = "MULTIPLY"
    b_chk.inputs[1].default_value = 0.68
    nt.links.new(check_groove.outputs["Result"], b_chk.inputs[0])
    nt.links.new(b_chk.outputs["Value"], b_comb.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.92
    bump.inputs["Distance"].default_value = 0.028
    nt.links.new(b_comb.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_forged_dark_iron(
    name="ForgedDarkIron",
    dark="#212429",
    mid="#2A2D32",
    hi="#4A4F57",
    edge_col="#585E68",
    edge_gain=0.44,
    roughness=0.42,
    preview_metallic=0.86,
):
    """
    R9 AAA hammered forged dark-iron with Voronoi anvil hammer dimples,
    configurable burnished bevel edge catchlights, and deep raytraced soot crevice AO around rivets & collars.
    """
    mat, nt, bsdf = _new_mat(name, roughness=roughness, preview_metallic=preview_metallic)
    tex = nt.nodes.new("ShaderNodeTexCoord")

    # Hammered anvil dimple pits (Voronoi F1) + forged iron mill-scale noise
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = 26.0
    nt.links.new(tex.outputs["Object"], vor.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.68
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    h_comb = nt.nodes.new("ShaderNodeMath")
    h_comb.operation = "MULTIPLY_ADD"
    h_comb.inputs[1].default_value = 0.52
    nt.links.new(noise.outputs["Fac"], h_comb.inputs[0])
    v_mul = nt.nodes.new("ShaderNodeMath")
    v_mul.operation = "MULTIPLY"
    v_mul.inputs[1].default_value = 0.48
    nt.links.new(vor.outputs["Distance"], v_mul.inputs[0])
    nt.links.new(v_mul.outputs["Value"], h_comb.inputs[2])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.18
    cr.elements[0].color = hex_lin(dark)
    cr.elements[1].position = 0.52
    cr.elements[1].color = hex_lin(mid)
    el2 = cr.elements.new(0.84)
    el2.color = hex_lin(hi)
    nt.links.new(h_comb.outputs["Value"], ramp.inputs["Fac"])

    # Burnished forged edge highlight on rivets, collar chamfers, and lever housing corners
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    edge_hi = nt.nodes.new("ShaderNodeMapRange")
    edge_hi.inputs["From Min"].default_value = 0.512
    edge_hi.inputs["From Max"].default_value = 0.592
    edge_hi.inputs["To Min"].default_value = 0.0
    edge_hi.inputs["To Max"].default_value = edge_gain
    edge_hi.clamp = True
    nt.links.new(geom.outputs["Pointiness"], edge_hi.inputs["Value"])

    mix_edge = nt.nodes.new("ShaderNodeMix")
    mix_edge.data_type = "RGBA"
    mix_edge.inputs["B"].default_value = hex_lin(edge_col)
    nt.links.new(edge_hi.outputs["Result"], mix_edge.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix_edge.inputs["A"])

    # Deep soot crevice AO around rivet bases and collar seams
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.only_local = True
    ao.inputs["Distance"].default_value = 0.24

    ao_r = nt.nodes.new("ShaderNodeMapRange")
    ao_r.inputs["From Min"].default_value = 0.15
    ao_r.inputs["From Max"].default_value = 0.86
    ao_r.inputs["To Min"].default_value = 0.20
    ao_r.inputs["To Max"].default_value = 1.0
    ao_r.clamp = True
    nt.links.new(ao.outputs["AO"], ao_r.inputs["Value"])

    ao_mix = nt.nodes.new("ShaderNodeMix")
    ao_mix.data_type = "RGBA"
    ao_mix.inputs["A"].default_value = hex_lin("#111316")
    nt.links.new(ao_r.outputs["Result"], ao_mix.inputs["Factor"])
    nt.links.new(mix_edge.outputs["Result"], ao_mix.inputs["B"])
    nt.links.new(ao_mix.outputs["Result"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.76
    bump.inputs["Distance"].default_value = 0.016
    nt.links.new(h_comb.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_loki_walnut_inlay_cap(name="LokiWalnutInlayCap"):
    """
    R11 AAA Loki pedestal top cap & lever grip shader (monumental 2.04m proportions):
      - Top cap (Z > 1.930m and r < 0.65m): inlaid warm weathered walnut wood (#3E2412 -> #6F4423 -> #9A6538)
        with marquetry grain & carved inner bevel ring, framed inside a dark hammered forged-iron rim
        (#1E2228 -> #454C57 with burnished rim catchlight #6E7785) around r > 0.317m or chamfer edges!
      - Lever wooden grip handle (Z <= 1.930m or r >= 0.65m): pure rich warm weathered walnut wood!
    """
    mat, nt, bsdf = _new_mat(name, roughness=0.56, preview_metallic=0.18)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    tex = nt.nodes.new("ShaderNodeTexCoord")

    # 1. Warm weathered walnut wood grain (stretched along X on cap / arm)
    mp_w = nt.nodes.new("ShaderNodeMapping")
    mp_w.inputs["Scale"].default_value = (2.0, 12.0, 7.0)
    nt.links.new(tex.outputs["Object"], mp_w.inputs["Vector"])

    w_noise = nt.nodes.new("ShaderNodeTexNoise")
    w_noise.inputs["Scale"].default_value = 6.2
    w_noise.inputs["Detail"].default_value = 9.0
    w_noise.inputs["Roughness"].default_value = 0.68
    w_noise.inputs["Distortion"].default_value = 0.9
    nt.links.new(mp_w.outputs["Vector"], w_noise.inputs["Vector"])

    w_wave = nt.nodes.new("ShaderNodeTexWave")
    w_wave.wave_type = "BANDS"
    w_wave.bands_direction = "Y"
    w_wave.inputs["Scale"].default_value = 5.4
    w_wave.inputs["Distortion"].default_value = 4.6
    w_wave.inputs["Detail"].default_value = 5.0
    nt.links.new(mp_w.outputs["Vector"], w_wave.inputs["Vector"])

    w_fac = nt.nodes.new("ShaderNodeMath")
    w_fac.operation = "MULTIPLY_ADD"
    w_fac.inputs[1].default_value = 0.58
    nt.links.new(w_noise.outputs["Fac"], w_fac.inputs[0])
    w_ws = nt.nodes.new("ShaderNodeMath")
    w_ws.operation = "MULTIPLY"
    w_ws.inputs[1].default_value = 0.42
    nt.links.new(w_wave.outputs["Fac"], w_ws.inputs[0])
    nt.links.new(w_ws.outputs["Value"], w_fac.inputs[2])

    walnut_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr_w = walnut_ramp.color_ramp
    cr_w.elements[0].position = 0.14
    cr_w.elements[0].color = hex_lin("#382010")
    cr_w.elements[1].position = 0.48
    cr_w.elements[1].color = hex_lin("#6B4021")
    ew2 = cr_w.elements.new(0.84)
    ew2.color = hex_lin("#9A6538")
    ew3 = cr_w.elements.new(0.97)
    ew3.color = hex_lin("#B57D4A")
    nt.links.new(w_fac.outputs["Value"], walnut_ramp.inputs["Fac"])

    # 2. Radial forged-iron rim mask on the octagonal top cap (Z > 1.930 and r < 0.65 so lever grip stays pure walnut)
    vec_xy = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep_p.outputs["X"], vec_xy.inputs["X"])
    nt.links.new(sep_p.outputs["Y"], vec_xy.inputs["Y"])
    rad_xy = nt.nodes.new("ShaderNodeVectorMath")
    rad_xy.operation = "LENGTH"
    nt.links.new(vec_xy.outputs["Vector"], rad_xy.inputs[0])

    is_cap_z_raw = nt.nodes.new("ShaderNodeMapRange")
    is_cap_z_raw.inputs["From Min"].default_value = 1.928
    is_cap_z_raw.inputs["From Max"].default_value = 1.942
    is_cap_z_raw.clamp = True
    nt.links.new(sep_p.outputs["Z"], is_cap_z_raw.inputs["Value"])

    is_cap_r = nt.nodes.new("ShaderNodeMapRange")
    is_cap_r.inputs["From Min"].default_value = 0.56
    is_cap_r.inputs["From Max"].default_value = 0.64
    is_cap_r.inputs["To Min"].default_value = 1.0
    is_cap_r.inputs["To Max"].default_value = 0.0
    is_cap_r.clamp = True
    nt.links.new(rad_xy.outputs["Value"], is_cap_r.inputs["Value"])

    is_cap_z = nt.nodes.new("ShaderNodeMath")
    is_cap_z.operation = "MULTIPLY"
    is_cap_z.use_clamp = True
    nt.links.new(is_cap_z_raw.outputs["Result"], is_cap_z.inputs[0])
    nt.links.new(is_cap_r.outputs["Result"], is_cap_z.inputs[1])

    # Outer radial forged-iron rim (r > 0.317) OR chamfered cap edge wall (normal.z < 0.85)
    rad_rim = nt.nodes.new("ShaderNodeMapRange")
    rad_rim.inputs["From Min"].default_value = 0.317
    rad_rim.inputs["From Max"].default_value = 0.341
    rad_rim.clamp = True
    nt.links.new(rad_xy.outputs["Value"], rad_rim.inputs["Value"])

    side_rim = nt.nodes.new("ShaderNodeMapRange")
    side_rim.inputs["From Min"].default_value = 0.90
    side_rim.inputs["From Max"].default_value = 0.68
    side_rim.clamp = True
    nt.links.new(sep_n.outputs["Z"], side_rim.inputs["Value"])

    rim_any = nt.nodes.new("ShaderNodeMath")
    rim_any.operation = "MAXIMUM"
    nt.links.new(rad_rim.outputs["Result"], rim_any.inputs[0])
    nt.links.new(side_rim.outputs["Result"], rim_any.inputs[1])

    iron_mask = nt.nodes.new("ShaderNodeMath")
    iron_mask.operation = "MULTIPLY"
    iron_mask.use_clamp = True
    nt.links.new(rim_any.outputs["Value"], iron_mask.inputs[0])
    nt.links.new(is_cap_z.outputs["Value"], iron_mask.inputs[1])

    # Recessed dark bezel groove right where inlaid walnut meets forged-iron rim (r ~ 0.314)
    groove_sub = nt.nodes.new("ShaderNodeMath")
    groove_sub.operation = "SUBTRACT"
    groove_sub.inputs[1].default_value = 0.314
    nt.links.new(rad_xy.outputs["Value"], groove_sub.inputs[0])
    groove_abs = nt.nodes.new("ShaderNodeMath")
    groove_abs.operation = "ABSOLUTE"
    nt.links.new(groove_sub.outputs["Value"], groove_abs.inputs[0])
    groove_band = nt.nodes.new("ShaderNodeMapRange")
    groove_band.inputs["From Min"].default_value = 0.0
    groove_band.inputs["From Max"].default_value = 0.023
    groove_band.inputs["To Min"].default_value = 1.0
    groove_band.inputs["To Max"].default_value = 0.0
    groove_band.clamp = True
    nt.links.new(groove_abs.outputs["Value"], groove_band.inputs["Value"])

    bezel_groove = nt.nodes.new("ShaderNodeMath")
    bezel_groove.operation = "MULTIPLY"
    bezel_groove.use_clamp = True
    nt.links.new(groove_band.outputs["Result"], bezel_groove.inputs[0])
    nt.links.new(is_cap_z.outputs["Value"], bezel_groove.inputs[1])

    # 3. Hammered forged-iron outer rim color + burnished bevel catchlight
    vor_i = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_i.feature = "F1"
    vor_i.inputs["Scale"].default_value = 30.0
    nt.links.new(tex.outputs["Object"], vor_i.inputs["Vector"])

    iron_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr_i = iron_ramp.color_ramp
    cr_i.elements[0].position = 0.16
    cr_i.elements[0].color = hex_lin("#1D2026")
    cr_i.elements[1].position = 0.56
    cr_i.elements[1].color = hex_lin("#323740")
    ei2 = cr_i.elements.new(0.88)
    ei2.color = hex_lin("#59616E")
    nt.links.new(vor_i.outputs["Distance"], iron_ramp.inputs["Fac"])

    edge_hi = nt.nodes.new("ShaderNodeMapRange")
    edge_hi.inputs["From Min"].default_value = 0.512
    edge_hi.inputs["From Max"].default_value = 0.595
    edge_hi.inputs["To Min"].default_value = 0.0
    edge_hi.inputs["To Max"].default_value = 0.52
    edge_hi.clamp = True
    nt.links.new(geom.outputs["Pointiness"], edge_hi.inputs["Value"])

    iron_burnish = nt.nodes.new("ShaderNodeMix")
    iron_burnish.data_type = "RGBA"
    iron_burnish.inputs["B"].default_value = hex_lin("#768090")
    nt.links.new(edge_hi.outputs["Result"], iron_burnish.inputs["Factor"])
    nt.links.new(iron_ramp.outputs["Color"], iron_burnish.inputs["A"])

    # Combine walnut wood inlay + dark forged-iron outer rim + dark recessed bezel groove
    cap_mix = nt.nodes.new("ShaderNodeMix")
    cap_mix.data_type = "RGBA"
    nt.links.new(iron_mask.outputs["Value"], cap_mix.inputs["Factor"])
    nt.links.new(walnut_ramp.outputs["Color"], cap_mix.inputs["A"])
    nt.links.new(iron_burnish.outputs["Result"], cap_mix.inputs["B"])

    groove_mix = nt.nodes.new("ShaderNodeMix")
    groove_mix.data_type = "RGBA"
    groove_mix.inputs["B"].default_value = hex_lin("#120A05")
    nt.links.new(bezel_groove.outputs["Value"], groove_mix.inputs["Factor"])
    nt.links.new(cap_mix.outputs["Result"], groove_mix.inputs["A"])
    nt.links.new(groove_mix.outputs["Result"], bsdf.inputs["Base Color"])

    # Bump: rich walnut wood grain + raised forged-iron outer rim lip + deep carved bezel seam
    h_mix = nt.nodes.new("ShaderNodeMix")
    h_mix.data_type = "FLOAT"
    nt.links.new(iron_mask.outputs["Value"], h_mix.inputs["Factor"])
    nt.links.new(w_fac.outputs["Value"], h_mix.inputs["A"])
    rim_lift = nt.nodes.new("ShaderNodeMath")
    rim_lift.operation = "MULTIPLY_ADD"
    rim_lift.inputs[1].default_value = 0.45
    rim_lift.inputs[2].default_value = 0.72
    nt.links.new(vor_i.outputs["Distance"], rim_lift.inputs[0])
    nt.links.new(rim_lift.outputs["Value"], h_mix.inputs["B"])

    h_carved = nt.nodes.new("ShaderNodeMath")
    h_carved.operation = "SUBTRACT"
    nt.links.new(h_mix.outputs["Result"], h_carved.inputs[0])
    g_depth = nt.nodes.new("ShaderNodeMath")
    g_depth.operation = "MULTIPLY"
    g_depth.inputs[1].default_value = 0.65
    nt.links.new(bezel_groove.outputs["Value"], g_depth.inputs[0])
    nt.links.new(g_depth.outputs["Value"], h_carved.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.85
    bump.inputs["Distance"].default_value = 0.022
    nt.links.new(h_carved.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_antique_hammered_bronze(
    name="AntiqueHammeredBronze",
    dark="#5C4626",
    mid="#8E6E3B",
    hi="#B59254",
    verdigris="#263932",
    soot="#1A150E",
    verdigris_amt=0.40,
    ao_distance=0.075,
    crev_max=0.62,
    crev_strength=0.72,
    edge_col=None,
    edge_gain=0.36,
):
    """
    R9 AAA weathered antique hammered Norse bronze with Voronoi hammer dimples,
    burnished antique rim catchlights, and deep hand-carved verdigris/soot cavity AO.
    """
    mat, nt, bsdf = _new_mat(name, roughness=0.46, preview_metallic=0.84)
    tex = nt.nodes.new("ShaderNodeTexCoord")

    # Hammered bronze dimples + weathered oxidized metal grain
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = 28.0
    nt.links.new(tex.outputs["Object"], vor.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.66
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    patina_n = nt.nodes.new("ShaderNodeTexNoise")
    patina_n.inputs["Scale"].default_value = 11.0
    patina_n.inputs["Detail"].default_value = 5.0
    patina_n.inputs["Roughness"].default_value = 0.62
    nt.links.new(tex.outputs["Object"], patina_n.inputs["Vector"])

    h_comb = nt.nodes.new("ShaderNodeMath")
    h_comb.operation = "MULTIPLY_ADD"
    h_comb.inputs[1].default_value = 0.54
    nt.links.new(noise.outputs["Fac"], h_comb.inputs[0])
    v_mul = nt.nodes.new("ShaderNodeMath")
    v_mul.operation = "MULTIPLY"
    v_mul.inputs[1].default_value = 0.46
    nt.links.new(vor.outputs["Distance"], v_mul.inputs[0])
    nt.links.new(v_mul.outputs["Value"], h_comb.inputs[2])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.14
    cr.elements[0].color = hex_lin(dark)
    cr.elements[1].position = 0.54
    cr.elements[1].color = hex_lin(mid)
    el2 = cr.elements.new(0.88)
    el2.color = hex_lin(hi)
    nt.links.new(h_comb.outputs["Value"], ramp.inputs["Fac"])

    # Subtle antique burnish on raised collar trim lips, rivets, and mask brow/horn ridges
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    edge_hi = nt.nodes.new("ShaderNodeMapRange")
    edge_hi.inputs["From Min"].default_value = 0.520
    edge_hi.inputs["From Max"].default_value = 0.610
    edge_hi.inputs["To Min"].default_value = 0.0
    edge_hi.inputs["To Max"].default_value = edge_gain
    edge_hi.clamp = True
    nt.links.new(geom.outputs["Pointiness"], edge_hi.inputs["Value"])

    mix_edge = nt.nodes.new("ShaderNodeMix")
    mix_edge.data_type = "RGBA"
    mix_edge.inputs["B"].default_value = hex_lin(edge_col if edge_col is not None else hi)
    nt.links.new(edge_hi.outputs["Result"], mix_edge.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix_edge.inputs["A"])

    # Raytraced cavity AO driving dark soot + aged verdigris into recessed relief pockets
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.only_local = True
    ao.inputs["Distance"].default_value = ao_distance

    # Inverted crevice mask: concentrates dark soot/verdigris into carved cavities & seam roots
    crev_mask = nt.nodes.new("ShaderNodeMapRange")
    crev_mask.inputs["From Min"].default_value = 0.14
    crev_mask.inputs["From Max"].default_value = crev_max
    crev_mask.inputs["To Min"].default_value = crev_strength
    crev_mask.inputs["To Max"].default_value = 0.0
    crev_mask.clamp = True
    nt.links.new(ao.outputs["AO"], crev_mask.inputs["Value"])

    # Blend dark soot & oxidized Norse verdigris inside crevices via patina noise
    pat_mix_fac = nt.nodes.new("ShaderNodeMapRange")
    pat_mix_fac.inputs["From Min"].default_value = 0.32
    pat_mix_fac.inputs["From Max"].default_value = 0.72
    pat_mix_fac.inputs["To Min"].default_value = 0.0
    pat_mix_fac.inputs["To Max"].default_value = verdigris_amt
    pat_mix_fac.clamp = True
    nt.links.new(patina_n.outputs["Fac"], pat_mix_fac.inputs["Value"])

    crev_col = nt.nodes.new("ShaderNodeMix")
    crev_col.data_type = "RGBA"
    crev_col.inputs["A"].default_value = hex_lin(soot)
    crev_col.inputs["B"].default_value = hex_lin(verdigris)
    nt.links.new(pat_mix_fac.outputs["Result"], crev_col.inputs["Factor"])

    final_col = nt.nodes.new("ShaderNodeMix")
    final_col.data_type = "RGBA"
    nt.links.new(crev_mask.outputs["Result"], final_col.inputs["Factor"])
    nt.links.new(mix_edge.outputs["Result"], final_col.inputs["A"])
    nt.links.new(crev_col.outputs["Result"], final_col.inputs["B"])
    nt.links.new(final_col.outputs["Result"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.72
    bump.inputs["Distance"].default_value = 0.016
    nt.links.new(h_comb.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_glacier_ice(name="GlacierIce", seed_shift=0.0):
    """
    R7 AAA 512x512 pale milky-white translucent Arctic glacier ice floe shader (matching mockup_v2_05 right):
    - Light desaturated pale milky-white translucent glacier ice body (#D8EBF2 -> #EAF4F8 -> #F7FBFE)
    - Crisp narrow crystalline turquoise subsurface crack veins (#3E97AE -> #78C2D4) slicing cleanly through pale ice
    - Bright powdery-white frost shoulders (#F8FCFE) & delicate translucent facet planes (#C8E0EA -> #EFF7FA)
    - Translucent crystalline glacial cliff walls (#3E7E95 keel -> #74B5C9 mid -> #CEE5EE upper -> #F8FCFE rim)
    """
    mat, nt, bsdf = _new_mat(name, roughness=0.28, preview_metallic=0.0)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])

    tex = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (seed_shift, seed_shift * 1.7, 0.0)
    nt.links.new(tex.outputs["Object"], mp.inputs["Vector"])

    # Slight organic warp on coordinates so Voronoi fractures look like jagged natural glacial ice cracks
    warp_n = nt.nodes.new("ShaderNodeTexNoise")
    warp_n.inputs["Scale"].default_value = 1.9
    warp_n.inputs["Detail"].default_value = 5.0
    warp_n.inputs["Roughness"].default_value = 0.65
    nt.links.new(mp.outputs["Vector"], warp_n.inputs["Vector"])

    mix_vec = nt.nodes.new("ShaderNodeMix")
    mix_vec.data_type = "VECTOR"
    mix_vec.inputs["Factor"].default_value = 0.13
    nt.links.new(mp.outputs["Vector"], mix_vec.inputs["A"])
    nt.links.new(warp_n.outputs["Color"], mix_vec.inputs["B"])

    # Primary macro glacial stress fractures
    vor_macro = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_macro.feature = "DISTANCE_TO_EDGE"
    vor_macro.inputs["Scale"].default_value = 1.45
    nt.links.new(mix_vec.outputs["Result"], vor_macro.inputs["Vector"])

    # Secondary finer crystalline fissure network
    vor_fine = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_fine.feature = "DISTANCE_TO_EDGE"
    vor_fine.inputs["Scale"].default_value = 3.7
    nt.links.new(mix_vec.outputs["Result"], vor_fine.inputs["Vector"])

    # Crystalline stepped facet cells (F1) for angular glacial cleavage planes
    vor_cell = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_cell.feature = "F1"
    vor_cell.inputs["Scale"].default_value = 2.8
    nt.links.new(mix_vec.outputs["Result"], vor_cell.inputs["Vector"])

    # High-detail wind-swept frost & crystal grain
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.4
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.68
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    # Combine macro & fine fracture distances (min = razor-crisp crystalline turquoise veins!)
    min_crack = nt.nodes.new("ShaderNodeMath")
    min_crack.operation = "MINIMUM"
    nt.links.new(vor_macro.outputs["Distance"], min_crack.inputs[0])
    m_fine_scale = nt.nodes.new("ShaderNodeMath")
    m_fine_scale.operation = "MULTIPLY_ADD"
    m_fine_scale.inputs[1].default_value = 1.35
    m_fine_scale.inputs[2].default_value = 0.022
    nt.links.new(vor_fine.outputs["Distance"], m_fine_scale.inputs[0])
    nt.links.new(m_fine_scale.outputs["Value"], min_crack.inputs[1])

    # Crisp narrow crystalline turquoise crack veins (#3E97AE -> #78C2D4) inside pale milky-white glacier ice (#E6F2F6)!
    crack_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr_c = crack_ramp.color_ramp
    cr_c.elements[0].position = 0.005
    cr_c.elements[0].color = hex_lin("#3E97AE")
    cr_c.elements[1].position = 0.026
    cr_c.elements[1].color = hex_lin("#78C2D4")
    el_c2 = cr_c.elements.new(0.088)
    el_c2.color = hex_lin("#C8E2EC")
    el_c3 = cr_c.elements.new(0.24)
    el_c3.color = hex_lin("#E6F2F6")
    nt.links.new(min_crack.outputs["Value"], crack_ramp.inputs["Fac"])

    # Delicate luminous translucent pale-ice facet variation (low saturation, milky glacier glow)
    facet_ramp = nt.nodes.new("ShaderNodeValToRGB")
    facet_ramp.color_ramp.elements[0].position = 0.15
    facet_ramp.color_ramp.elements[0].color = hex_lin("#C4DFE9")
    facet_ramp.color_ramp.elements[1].position = 0.85
    facet_ramp.color_ramp.elements[1].color = hex_lin("#F1F8FB")
    nt.links.new(vor_cell.outputs["Distance"], facet_ramp.inputs["Fac"])

    ice_core = nt.nodes.new("ShaderNodeMix")
    ice_core.data_type = "RGBA"
    ice_core.inputs["Factor"].default_value = 0.32
    nt.links.new(crack_ramp.outputs["Color"], ice_core.inputs["A"])
    nt.links.new(facet_ramp.outputs["Color"], ice_core.inputs["B"])

    # Bright powdery-white frost highlights (#F8FCFE) hugging beveled outer shoulders + wind-swept snow drifts
    # Rim mask 1: beveled shoulder transition (normal.z between 0.28 and 0.992, near top Z > -0.10)
    nz_lo = nt.nodes.new("ShaderNodeMapRange")
    nz_lo.inputs["From Min"].default_value = 0.28
    nz_lo.inputs["From Max"].default_value = 0.62
    nz_lo.clamp = True
    nt.links.new(sep_n.outputs["Z"], nz_lo.inputs["Value"])

    nz_hi = nt.nodes.new("ShaderNodeMapRange")
    nz_hi.inputs["From Min"].default_value = 0.992
    nz_hi.inputs["From Max"].default_value = 0.82
    nz_hi.clamp = True
    nt.links.new(sep_n.outputs["Z"], nz_hi.inputs["Value"])

    shoulder_band = nt.nodes.new("ShaderNodeMath")
    shoulder_band.operation = "MULTIPLY"
    nt.links.new(nz_lo.outputs["Result"], shoulder_band.inputs[0])
    nt.links.new(nz_hi.outputs["Result"], shoulder_band.inputs[1])

    # Rim mask 2: radial distance from center on top deck (crisp powdery-white frost rim wrapping outer deck!)
    vec_xy = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep_p.outputs["X"], vec_xy.inputs["X"])
    nt.links.new(sep_p.outputs["Y"], vec_xy.inputs["Y"])
    vec_len = nt.nodes.new("ShaderNodeVectorMath")
    vec_len.operation = "LENGTH"
    nt.links.new(vec_xy.outputs["Vector"], vec_len.inputs[0])

    rad_rim = nt.nodes.new("ShaderNodeMapRange")
    rad_rim.inputs["From Min"].default_value = 1.18
    rad_rim.inputs["From Max"].default_value = 1.82
    rad_rim.clamp = True
    nt.links.new(vec_len.outputs["Value"], rad_rim.inputs["Value"])

    z_top_gate = nt.nodes.new("ShaderNodeMapRange")
    z_top_gate.inputs["From Min"].default_value = -0.10
    z_top_gate.inputs["From Max"].default_value = 0.015
    z_top_gate.clamp = True
    nt.links.new(sep_p.outputs["Z"], z_top_gate.inputs["Value"])

    # Modulate outer frost rim with noise so it looks organically wind-sculpted, plus powdery snow drifts
    rim_noisy = nt.nodes.new("ShaderNodeMath")
    rim_noisy.operation = "MULTIPLY_ADD"
    rim_noisy.inputs[1].default_value = 0.90
    nt.links.new(rad_rim.outputs["Result"], rim_noisy.inputs[0])
    drift_n = nt.nodes.new("ShaderNodeMapRange")
    drift_n.inputs["From Min"].default_value = 0.48
    drift_n.inputs["From Max"].default_value = 0.78
    drift_n.clamp = True
    nt.links.new(noise.outputs["Fac"], drift_n.inputs["Value"])
    m_drift = nt.nodes.new("ShaderNodeMath")
    m_drift.operation = "MULTIPLY"
    m_drift.inputs[1].default_value = 0.56
    nt.links.new(drift_n.outputs["Result"], m_drift.inputs[0])
    nt.links.new(m_drift.outputs["Value"], rim_noisy.inputs[2])

    snow_raw = nt.nodes.new("ShaderNodeMath")
    snow_raw.operation = "MAXIMUM"
    nt.links.new(shoulder_band.outputs["Value"], snow_raw.inputs[0])
    nt.links.new(rim_noisy.outputs["Value"], snow_raw.inputs[1])

    snow_mask = nt.nodes.new("ShaderNodeMath")
    snow_mask.operation = "MULTIPLY"
    snow_mask.use_clamp = True
    nt.links.new(snow_raw.outputs["Value"], snow_mask.inputs[0])
    nt.links.new(z_top_gate.outputs["Result"], snow_mask.inputs[1])

    # Keep crisp crystalline turquoise cracks glinting cleanly even near frost rims!
    crack_carve = nt.nodes.new("ShaderNodeMapRange")
    crack_carve.inputs["From Min"].default_value = 0.010
    crack_carve.inputs["From Max"].default_value = 0.052
    crack_carve.clamp = True
    nt.links.new(min_crack.outputs["Value"], crack_carve.inputs["Value"])

    snow_final_fac = nt.nodes.new("ShaderNodeMath")
    snow_final_fac.operation = "MULTIPLY"
    snow_final_fac.use_clamp = True
    nt.links.new(snow_mask.outputs["Value"], snow_final_fac.inputs[0])
    nt.links.new(crack_carve.outputs["Result"], snow_final_fac.inputs[1])

    top_mix = nt.nodes.new("ShaderNodeMix")
    top_mix.data_type = "RGBA"
    top_mix.inputs["B"].default_value = hex_lin("#F8FCFE")
    nt.links.new(snow_final_fac.outputs["Value"], top_mix.inputs["Factor"])
    nt.links.new(ice_core.outputs["Result"], top_mix.inputs["A"])

    # Vertical fractured cliff walls: deep translucent icy blue-aqua sidewalls -> crisp snowy frost top bevel!
    cliff_z = nt.nodes.new("ShaderNodeMapRange")
    cliff_z.inputs["From Min"].default_value = -0.82
    cliff_z.inputs["From Max"].default_value = 0.072
    cliff_z.clamp = True
    nt.links.new(sep_p.outputs["Z"], cliff_z.inputs["Value"])

    cliff_ramp = nt.nodes.new("ShaderNodeValToRGB")
    el0 = cliff_ramp.color_ramp.elements[0]
    el0.position = 0.0
    el0.color = hex_lin("#195975")
    el1 = cliff_ramp.color_ramp.elements[1]
    el1.position = 0.42
    el1.color = hex_lin("#3690AE")
    el2 = cliff_ramp.color_ramp.elements.new(0.80)
    el2.color = hex_lin("#7EC6DA")
    el3 = cliff_ramp.color_ramp.elements.new(0.95)
    el3.color = hex_lin("#F8FCFE")
    nt.links.new(cliff_z.outputs["Result"], cliff_ramp.inputs["Fac"])

    # Blend vertical cliffs with crisp fracture veins so side cliffs also show crystalline turquoise cracks!
    cliff_vein = nt.nodes.new("ShaderNodeMix")
    cliff_vein.data_type = "RGBA"
    cliff_vein.inputs["Factor"].default_value = 0.28
    nt.links.new(cliff_ramp.outputs["Color"], cliff_vein.inputs["A"])
    nt.links.new(crack_ramp.outputs["Color"], cliff_vein.inputs["B"])

    # Crisp transition from sheer translucent icy blue-aqua cliff walls to powdery snowy-frost top deck!
    top_mask = nt.nodes.new("ShaderNodeMapRange")
    top_mask.inputs["From Min"].default_value = 0.54
    top_mask.inputs["From Max"].default_value = 0.80
    top_mask.clamp = True
    nt.links.new(sep_n.outputs["Z"], top_mask.inputs["Value"])

    final_mix = nt.nodes.new("ShaderNodeMix")
    final_mix.data_type = "RGBA"
    nt.links.new(top_mask.outputs["Result"], final_mix.inputs["Factor"])
    nt.links.new(cliff_vein.outputs["Result"], final_mix.inputs["A"])
    nt.links.new(top_mix.outputs["Result"], final_mix.inputs["B"])
    nt.links.new(final_mix.outputs["Result"], bsdf.inputs["Base Color"])

    # Fractured crystalline facet normal bump: razor-crisp V-crack veins + angular Voronoi cleavage facets + frost micro-grain
    crack_h = nt.nodes.new("ShaderNodeMapRange")
    crack_h.inputs["From Min"].default_value = 0.0
    crack_h.inputs["From Max"].default_value = 0.11
    crack_h.clamp = True
    nt.links.new(min_crack.outputs["Value"], crack_h.inputs["Value"])

    b_mul1 = nt.nodes.new("ShaderNodeMath")
    b_mul1.operation = "MULTIPLY"
    b_mul1.inputs[1].default_value = 0.72
    nt.links.new(crack_h.outputs["Result"], b_mul1.inputs[0])

    b_mul2 = nt.nodes.new("ShaderNodeMath")
    b_mul2.operation = "MULTIPLY"
    b_mul2.inputs[1].default_value = 0.44
    nt.links.new(vor_cell.outputs["Distance"], b_mul2.inputs[0])

    b_add1 = nt.nodes.new("ShaderNodeMath")
    b_add1.operation = "ADD"
    nt.links.new(b_mul1.outputs["Value"], b_add1.inputs[0])
    nt.links.new(b_mul2.outputs["Value"], b_add1.inputs[1])

    b_mul3 = nt.nodes.new("ShaderNodeMath")
    b_mul3.operation = "MULTIPLY"
    b_mul3.inputs[1].default_value = 0.26
    nt.links.new(noise.outputs["Fac"], b_mul3.inputs[0])

    b_add2 = nt.nodes.new("ShaderNodeMath")
    b_add2.operation = "ADD"
    nt.links.new(b_add1.outputs["Value"], b_add2.inputs[0])
    nt.links.new(b_mul3.outputs["Value"], b_add2.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.78
    bump.inputs["Distance"].default_value = 0.028
    nt.links.new(b_add2.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


# =============================================================================
# BMesh Sculpting Primitives (Blender RH: X=Right, Y=Forward/+Z_unity, Z=Up/+Y_unity)
# =============================================================================


def _tag_faces(faces, mat_idx):
    for f in faces:
        f.material_index = mat_idx


def bm_add_box(bm, center, size, mat_idx, rot=(0.0, 0.0, 0.0), bevel=0.0):
    """Add an oriented box (optionally chamfer-beveled) in Blender RH coords."""
    sx, sy, sz = size
    mat = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sx, sy, sz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    _tag_faces(faces, mat_idx)
    if bevel > 0.0:
        edges = list({e for v in verts for e in v.link_edges})
        b_ret = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        _tag_faces(b_ret["faces"], mat_idx)
    return verts


def bm_add_cylinder(bm, p0, p1, r0, r1, segs, mat_idx, cap_ends=True, cap_mat_idx=None, rot_phase=0.0):
    """Add a tapered cylinder/cone between two 3D points p0 -> p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    axis = v1 - v0
    length = axis.length
    if length < 1e-6:
        return []
    t = axis / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = t.cross(ref).normalized()
    v = t.cross(u).normalized()

    ring0 = []
    ring1 = []
    for i in range(segs):
        ang = rot_phase + (2.0 * math.pi * i) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        d = u * ca + v * sa
        ring0.append(bm.verts.new(v0 + d * r0))
        ring1.append(bm.verts.new(v1 + d * r1))

    faces = []
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new((ring0[i], ring0[ni], ring1[ni], ring1[i]))
        f.material_index = mat_idx
        faces.append(f)

    cm = mat_idx if cap_mat_idx is None else cap_mat_idx
    if cap_ends:
        if r0 > 1e-5:
            f0 = bm.faces.new(list(reversed(ring0)))
            f0.material_index = cm
            faces.append(f0)
        if r1 > 1e-5:
            f1 = bm.faces.new(ring1)
            f1.material_index = cm
            faces.append(f1)
    return faces


def bm_add_lathe(bm, center, profile_rz, segs, mat_idx, axis="Z", rot_phase=0.0, cap_bottom=True, cap_top=True):
    """
    Revolve a list of (radius, axial_offset) pairs around axis ('Z', 'Y', or 'X').
    Great for barrels, ember bowls, shield bosses, torch baskets, and handles.
    """
    c = Vector(center)
    rings = []
    for r, z in profile_rz:
        ring = []
        for i in range(segs):
            ang = rot_phase + (2.0 * math.pi * i) / segs
            ca, sa = math.cos(ang), math.sin(ang)
            if axis == "Z":
                p = c + Vector((ca * r, sa * r, z))
            elif axis == "Y":
                p = c + Vector((ca * r, z, sa * r))
            else:  # X
                p = c + Vector((z, ca * r, sa * r))
            ring.append(bm.verts.new(p))
        rings.append((r, ring))

    faces = []
    for k in range(len(rings) - 1):
        r_a = rings[k][1]
        r_b = rings[k + 1][1]
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((r_a[i], r_a[ni], r_b[ni], r_b[i]))
            f.material_index = mat_idx
            faces.append(f)

    if cap_bottom and rings[0][0] > 1e-5:
        fb = bm.faces.new(list(reversed(rings[0][1])))
        fb.material_index = mat_idx
        faces.append(fb)
    if cap_top and rings[-1][0] > 1e-5:
        ft = bm.faces.new(rings[-1][1])
        ft.material_index = mat_idx
        faces.append(ft)
    return faces


def bm_add_tube_along_curve(
    bm,
    points,
    radii,
    segs,
    mat_idx,
    cap_start=True,
    cap_end=True,
    aspect_xy=(1.0, 1.0),
    rot_phase=0.0,
    profile_fn=None,
):
    """
    Sweep a closed cross-section along a 3D polyline using Parallel Transport Frames
    so curved dragon necks, horns, tails, ropes, and brackets have zero twist.
    """
    pts = [Vector(p) for p in points]
    n = len(pts)
    assert n >= 2

    # Compute tangents
    tangents = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(t.normalized() if t.length > 1e-8 else Vector((0.0, 0.0, 1.0)))

    # Initial frame
    t0 = tangents[0]
    ref = Vector((1.0, 0.0, 0.0)) if abs(t0.x) < 0.88 else Vector((0.0, 0.0, 1.0))
    u = ref - t0 * ref.dot(t0)
    u.normalize()
    v = t0.cross(u).normalized()

    frames = [(u.copy(), v.copy())]
    for i in range(1, n):
        t_prev = tangents[i - 1]
        t_curr = tangents[i]
        rot_axis = t_prev.cross(t_curr)
        if rot_axis.length > 1e-6:
            rot_axis.normalize()
            ang = math.acos(clamp(t_prev.dot(t_curr), -1.0, 1.0))
            q = Matrix.Rotation(ang, 3, rot_axis)
            u = (q @ u).normalized()
            v = t_curr.cross(u).normalized()
        frames.append((u.copy(), v.copy()))

    rings = []
    ax, ay = aspect_xy
    for i in range(n):
        p = pts[i]
        r = radii[i] if isinstance(radii, (list, tuple)) else radii
        fu, fv = frames[i]
        frac = i / max(1, n - 1)
        ring = []
        for s in range(segs):
            ang = rot_phase + (2.0 * math.pi * s) / segs
            ca, sa = math.cos(ang), math.sin(ang)
            if profile_fn is not None:
                lx, ly = profile_fn(ang, frac, r)
            else:
                lx, ly = ca * r * ax, sa * r * ay
            ring.append(bm.verts.new(p + fu * lx + fv * ly))
        rings.append((r, ring))

    faces = []
    for i in range(n - 1):
        ra = rings[i][1]
        rb = rings[i + 1][1]
        for s in range(segs):
            ns = (s + 1) % segs
            f = bm.faces.new((ra[s], ra[ns], rb[ns], rb[s]))
            f.material_index = mat_idx
            faces.append(f)

    if cap_start and rings[0][0] > 1e-5:
        fs = bm.faces.new(list(reversed(rings[0][1])))
        fs.material_index = mat_idx
        faces.append(fs)
    if cap_end and rings[-1][0] > 1e-5:
        fe = bm.faces.new(rings[-1][1])
        fe.material_index = mat_idx
        faces.append(fe)
    return faces


def bm_add_barrel(bm, center, radius, length, mat_wood, mat_iron, axis="Y", segs=10, compact=False):
    """Stout iron-hooped Viking mead barrel with bulged staves & dark iron hoops."""
    hl = length * 0.5
    if compact:
        prof = [
            (radius * 0.80, -hl),
            (radius * 0.99, 0.0),
            (radius * 0.80, hl),
        ]
        bm_add_lathe(bm, center, prof, segs, mat_wood, axis=axis, cap_bottom=True, cap_top=True)
        for z_frac, r_mul in ((-0.52, 0.93), (0.52, 0.93)):
            hz = z_frac * hl
            hw = length * 0.055
            hr = radius * r_mul + 0.015
            bm_add_lathe(bm, center, [(hr, hz - hw), (hr, hz + hw)], segs, mat_iron, axis=axis, cap_bottom=False, cap_top=False)
    else:
        prof = [
            (radius * 0.80, -hl),
            (radius * 0.94, -hl * 0.58),
            (radius * 1.00, 0.0),
            (radius * 0.94, hl * 0.58),
            (radius * 0.80, hl),
        ]
        bm_add_lathe(bm, center, prof, segs, mat_wood, axis=axis, cap_bottom=True, cap_top=True)
        # 4 forged iron barrel hoops
        for z_frac, r_mul in ((-0.82, 0.87), (-0.34, 0.99), (0.34, 0.99), (0.82, 0.87)):
            hz = z_frac * hl
            hw = length * 0.042
            hr = radius * r_mul + 0.012
            h_prof = [
                (hr - 0.010, hz - hw),
                (hr, hz - hw * 0.8),
                (hr, hz + hw * 0.8),
                (hr - 0.010, hz + hw),
            ]
            bm_add_lathe(bm, center, h_prof, segs, mat_iron, axis=axis, cap_bottom=False, cap_top=False)


def bm_add_rivet(bm, pos, normal, radius, height, mat_idx):
    """Add a crisp 4-sided hammered Viking rivet stud oriented along outward normal (4-6 tris)."""
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = n.cross(ref).normalized()
    v = n.cross(u).normalized()
    c = Vector(pos)
    base = [
        bm.verts.new(c + (u * math.cos(a) + v * math.sin(a)) * radius)
        for a in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5)
    ]
    apex = bm.verts.new(c + n * height)
    faces = []
    for i in range(4):
        ni = (i + 1) % 4
        f = bm.faces.new((base[i], base[ni], apex))
        f.material_index = mat_idx
        faces.append(f)
    fb = bm.faces.new(list(reversed(base)))
    fb.material_index = mat_idx
    faces.append(fb)
    return faces


def bm_add_dragonhead_sculpture(bm, origin, scale, mat_wood, mat_bronze, mat_horn, mat_eye, detail_level="high", mat_iron=None):
    """
    R4 AAA sculpted weathered carved-oak Viking Dragonhead Prow facing +Y (Unity +Z) with Z up (Unity +Y).
    R4 upgrades:
      - Dark riveted hammered-iron (#3C332C) & weathered dark-bronze (#6E5535) neck collars with dark rivets!
      - Sharper carved oak brow crests, chiseled nasal bridge & flared nostril bevels, and fiercer fangs!
      - Sweeping ear/mane fins + serrated dorsal crest spines
      - Recessed amber glowing eyes inside dark iron-rimmed eye sockets!
    """
    ox, oy, oz = origin
    sc = scale
    m_socket = mat_iron if mat_iron is not None else mat_bronze

    def pt(x, y, z):
        return Vector((ox + x * sc, oy + y * sc, oz + z * sc))

    # 1. Broad S-curved sculpted carved-oak neck
    is_hi = detail_level == "high"
    neck_pts = []
    neck_rads = []
    steps = 10 if is_hi else 6
    n_segs = 8 if is_hi else 6
    p0 = pt(0.0, -0.32, 0.00)
    p1 = pt(0.0, 0.16, 0.26)
    p2 = pt(0.0, -0.10, 0.94)
    p3 = pt(0.0, 0.16, 1.40)
    for i in range(steps + 1):
        t = i / steps
        neck_pts.append(eval_cubic_bezier(p0, p1, p2, p3, t))
        neck_rads.append(lerp(0.285, 0.185, t) * sc)

    def neck_profile(ang, frac, r):
        ca, sa = math.cos(ang), math.sin(ang)
        ridge = 1.0 + 0.16 * max(0.0, -sa)
        return (ca * r * 0.88, sa * r * 1.16 * ridge)

    bm_add_tube_along_curve(
        bm, neck_pts, neck_rads, n_segs, mat_wood, cap_start=True, cap_end=True, profile_fn=neck_profile
    )

    # 2. Two dark riveted hammered-iron & weathered dark-bronze neck collars with dark hammered rivets
    rivet_count = 6 if is_hi else 4
    for idx_b, t_band in enumerate((0.39, 0.61)):
        idx_f = t_band * steps
        i0 = min(steps - 1, int(idx_f))
        frac = idx_f - i0
        c_pos = neck_pts[i0].lerp(neck_pts[i0 + 1], frac)
        tang = (neck_pts[i0 + 1] - neck_pts[i0]).normalized()
        r_neck = lerp(neck_rads[i0], neck_rads[i0 + 1], frac) * 1.09
        b_pts = [c_pos - tang * (0.062 * sc), c_pos + tang * (0.062 * sc)]
        b_rads = [r_neck * 1.07, r_neck * 1.07]
        # Main heavy forged collar band in dark hammered iron (#3C332C)
        bm_add_tube_along_curve(
            bm, b_pts, b_rads, n_segs, m_socket, cap_start=True, cap_end=True, aspect_xy=(0.90, 1.20)
        )
        # On hero prow (high detail), add weathered dark-bronze (#6E5535) center trim rib hugging the iron collar
        if is_hi:
            bm_add_tube_along_curve(
                bm,
                [c_pos - tang * (0.018 * sc), c_pos + tang * (0.018 * sc)],
                [r_neck * 1.105, r_neck * 1.105],
                n_segs,
                mat_bronze,
                cap_start=True,
                cap_end=True,
                aspect_xy=(0.90, 1.20),
            )
        ref_r = Vector((1.0, 0.0, 0.0)) if abs(tang.x) < 0.88 else Vector((0.0, 0.0, 1.0))
        ru = (ref_r - tang * ref_r.dot(tang)).normalized()
        rv = tang.cross(ru).normalized()
        for k in range(rivet_count):
            a = (2.0 * math.pi * k) / rivet_count + 0.35
            radial = ru * (math.cos(a) * r_neck * 0.96) + rv * (math.sin(a) * r_neck * 1.25)
            # Alternate dark iron & weathered dark-bronze hammered rivets (never pale yellow!)
            riv_mat = m_socket if (k % 2 == 0 or not is_hi) else mat_bronze
            bm_add_rivet(bm, c_pos + radial, radial.normalized(), 0.023 * sc, 0.019 * sc, riv_mat)

    # 3. Sleek Sculpted Norse Viking Dragon Cranium & Tapered Upper Snout (R9 in-place refinement:
    #    preserves exact vert/tri counts while sculpting away boxy muzzle into a sleek Oseberg carving!)
    head_base = p3 + Vector((0.0, -0.02 * sc, 0.04 * sc))
    snout_pts = [
        head_base + Vector((0.0, -0.16 * sc, 0.04 * sc)),
        head_base + Vector((0.0, 0.06 * sc, 0.165 * sc)),
        head_base + Vector((0.0, 0.33 * sc, 0.155 * sc)),
        head_base + Vector((0.0, 0.56 * sc, 0.105 * sc)),
        head_base + Vector((0.0, 0.75 * sc, 0.195 * sc)),
    ]
    snout_rads = [0.236 * sc, 0.234 * sc, 0.160 * sc, 0.112 * sc, 0.062 * sc]

    def snout_profile(ang, frac, r):
        ca, sa = math.cos(ang), math.sin(ang)
        # Progressive sleek Norse muzzle taper + sculpted gothic dorsal nasal keel (no boxy brick!)
        w_taper = lerp(1.08, 0.70, smoothstep(0.22, 1.0, frac))
        crown_pinch = 1.0 - (0.20 * (sa * sa) if sa > 0.0 else 0.08 * (sa * sa))
        x = ca * r * w_taper * crown_pinch
        crest = 1.0 + 0.22 * (max(0.0, sa) ** 1.6) * (0.35 + 0.65 * frac)
        y = sa * r * (0.94 * crest if sa > 0 else lerp(0.54, 0.40, frac))
        return (x, y)

    bm_add_tube_along_curve(bm, snout_pts, snout_rads, n_segs, mat_wood, profile_fn=snout_profile)

    # Sculpted tapered dorsal nasal bridge crest (in-place vertex taper on beveled box -> ZERO topology change!)
    v_before = len(bm.verts)
    bm_add_box(
        bm,
        head_base + Vector((0.0, 0.45 * sc, 0.195 * sc)),
        (0.115 * sc, 0.36 * sc, 0.068 * sc),
        mat_wood,
        rot=(-0.14, 0.0, 0.0),
        bevel=0.014 * sc if is_hi else 0.0,
    )
    bm.verts.ensure_lookup_table()
    for v in bm.verts[v_before:]:
        ly = (v.co.y - (head_base.y + 0.27 * sc)) / max(1e-5, 0.36 * sc)
        t_tip = clamp01(ly)
        # Taper cleanly toward snout tip & pinch top edge into a sharp carved Norse ridge
        dx = v.co.x - head_base.x
        dz_top = clamp01((v.co.z - (head_base.z + 0.16 * sc)) / max(1e-5, 0.08 * sc))
        v.co.x = head_base.x + dx * lerp(1.00, 0.42, t_tip) * lerp(1.0, 0.68, dz_top)
        v.co.z += (0.018 * math.sin(t_tip * math.pi) + 0.022 * (t_tip ** 2)) * sc

    if is_hi:
        # Sleek swept-back teardrop nostril ridges hugging tapered muzzle tip (no boxy corner cubes!)
        for side in (-1.0, 1.0):
            v_before = len(bm.verts)
            bm_add_box(
                bm,
                head_base + Vector((side * 0.056 * sc, 0.61 * sc, 0.168 * sc)),
                (0.046 * sc, 0.112 * sc, 0.046 * sc),
                mat_wood,
                rot=(-0.22, side * -0.34, side * -0.28),
                bevel=0.010 * sc,
            )
            bm.verts.ensure_lookup_table()
            for v in bm.verts[v_before:]:
                t_n = clamp01((v.co.y - (head_base.y + 0.55 * sc)) / max(1e-5, 0.12 * sc))
                v.co.x = lerp(v.co.x, head_base.x + side * 0.036 * sc, t_n * 0.45)

    # 4. Sleek Tapered Snarling Lower Jaw (angled open downward at +Y with hooked sculpted Viking chin)
    jaw_pts = [
        head_base + Vector((0.0, -0.05 * sc, -0.07 * sc)),
        head_base + Vector((0.0, 0.21 * sc, -0.155 * sc)),
        head_base + Vector((0.0, 0.46 * sc, -0.215 * sc)),
        head_base + Vector((0.0, 0.64 * sc, -0.118 * sc)),
    ]
    jaw_rads = [0.166 * sc, 0.124 * sc, 0.084 * sc, 0.044 * sc]

    def jaw_profile(ang, frac, r):
        ca, sa = math.cos(ang), math.sin(ang)
        w_j = lerp(1.06, 0.72, frac)
        chin_pinch = 1.0 - 0.18 * max(0.0, -sa)
        x = ca * r * w_j * chin_pinch
        y = sa * r * (0.52 if sa > 0 else 0.72)
        return (x, y)

    bm_add_tube_along_curve(bm, jaw_pts, jaw_rads, 6 if is_hi else 5, mat_wood, profile_fn=jaw_profile)

    # 5. Sweeping Curved Horns + Ear/Mane Fins + Sculpted Tapered Brow Crests + Sleek Cheek Scales + Iron-Rimmed Amber Eyes + Sharp Fangs
    horn_segs = 6 if is_hi else 5
    for side in (-1.0, 1.0):
        # R7: Slightly thicker, bolder sweeping curved Viking dragon horns (exact same segs/verts/tris!)
        h_pts = [
            head_base + Vector((side * 0.135 * sc, -0.04 * sc, 0.22 * sc)),
            head_base + Vector((side * 0.285 * sc, -0.19 * sc, 0.40 * sc)),
            head_base + Vector((side * 0.355 * sc, -0.40 * sc, 0.62 * sc)),
            head_base + Vector((side * 0.285 * sc, -0.55 * sc, 0.80 * sc)),
        ]
        h_rads = [0.112 * sc, 0.086 * sc, 0.056 * sc, 0.018 * sc]
        bm_add_tube_along_curve(bm, h_pts, h_rads, horn_segs, mat_horn, cap_start=True, cap_end=True)

        # Swept carved Viking ear fin + lower mane fin
        e_pts = [
            head_base + Vector((side * 0.17 * sc, -0.05 * sc, 0.10 * sc)),
            head_base + Vector((side * 0.29 * sc, -0.24 * sc, 0.18 * sc)),
            head_base + Vector((side * 0.30 * sc, -0.44 * sc, 0.31 * sc)),
        ]
        bm_add_tube_along_curve(bm, e_pts, [0.060 * sc, 0.040 * sc, 0.012 * sc], horn_segs, mat_wood, aspect_xy=(0.65, 1.35))
        if is_hi:
            m_pts = [
                head_base + Vector((side * 0.18 * sc, -0.08 * sc, -0.02 * sc)),
                head_base + Vector((side * 0.28 * sc, -0.26 * sc, 0.00 * sc)),
                head_base + Vector((side * 0.26 * sc, -0.44 * sc, 0.07 * sc)),
            ]
            bm_add_tube_along_curve(bm, m_pts, [0.046 * sc, 0.030 * sc, 0.010 * sc], 5, mat_wood, aspect_xy=(0.65, 1.25))

        # Sculpted tapered angular brow arch sweeping cleanly from nasal ridge back over recessed eye socket
        v_before = len(bm.verts)
        bm_add_box(
            bm,
            head_base + Vector((side * 0.195 * sc, 0.145 * sc, 0.238 * sc)),
            (0.104 * sc, 0.32 * sc, 0.064 * sc),
            mat_wood,
            rot=(0.24, side * -0.40, side * -0.26),
            bevel=0.012 * sc if is_hi else 0.0,
        )
        bm.verts.ensure_lookup_table()
        for v in bm.verts[v_before:]:
            t_fwd = clamp01((v.co.y - (head_base.y - 0.02 * sc)) / max(1e-5, 0.32 * sc))
            # Taper front brow smoothly into nasal bridge while flaring rear brow dramatically outward!
            v.co.x = lerp(v.co.x, head_base.x + side * 0.115 * sc, (t_fwd ** 1.4) * 0.55)
            v.co.z += (0.014 * math.sin(t_fwd * math.pi) - 0.018 * t_fwd) * sc

        # Streamlined carved cheek scale ridges tucked smoothly along tapered jawline
        if is_hi:
            for cs_idx, (cy, cz, rot_z) in enumerate(((0.12, 0.032, -0.18), (-0.02, 0.018, -0.24), (-0.14, 0.004, -0.28))):
                v_before = len(bm.verts)
                bm_add_box(
                    bm,
                    head_base + Vector((side * (0.190 - cs_idx * 0.006) * sc, cy * sc, cz * sc)),
                    (0.066 * sc, 0.132 * sc, 0.054 * sc),
                    mat_wood,
                    rot=(-0.14, side * 0.28, side * rot_z),
                    bevel=0.010 * sc,
                )
                bm.verts.ensure_lookup_table()
                for v in bm.verts[v_before:]:
                    t_c = clamp01((v.co.y - (head_base.y + (cy - 0.07) * sc)) / max(1e-5, 0.14 * sc))
                    v.co.x = lerp(v.co.x, head_base.x + side * 0.135 * sc, t_c * 0.35)
        else:
            v_before = len(bm.verts)
            bm_add_box(
                bm,
                head_base + Vector((side * 0.184 * sc, 0.07 * sc, 0.032 * sc)),
                (0.076 * sc, 0.22 * sc, 0.056 * sc),
                mat_wood,
                rot=(-0.14, side * 0.24, side * -0.22),
                bevel=0.0,
            )
            bm.verts.ensure_lookup_table()
            for v in bm.verts[v_before:]:
                t_c = clamp01((v.co.y - (head_base.y - 0.04 * sc)) / max(1e-5, 0.22 * sc))
                v.co.x = lerp(v.co.x, head_base.x + side * 0.115 * sc, t_c * 0.42)

        # Dark iron-rimmed recessed eye socket + recessed warm-amber glowing eye orb!
        eye_c = head_base + Vector((side * 0.205 * sc, 0.16 * sc, 0.145 * sc))
        sock_prof = [
            (0.060 * sc, -0.020 * sc),
            (0.070 * sc, 0.018 * sc),
            (0.064 * sc, 0.032 * sc),
            (0.046 * sc, 0.028 * sc),
            (0.042 * sc, -0.010 * sc),
        ]
        bm_add_lathe(bm, eye_c, sock_prof, 8 if is_hi else 6, m_socket, axis="X", cap_bottom=False, cap_top=False)
        eye_prof = [
            (0.008 * sc, -0.025 * sc),
            (0.044 * sc, 0.002 * sc),
            (0.033 * sc, 0.022 * sc),
            (0.008 * sc, 0.028 * sc),
        ]
        bm_add_lathe(bm, eye_c, eye_prof, 6 if is_hi else 5, mat_eye, axis="X")

        # Sharper Beveled Upper & Lower Dragon Fangs aligned cleanly inside sleek tapered jaws!
        if is_hi:
            upper_teeth = (
                (0.56, 0.048, -0.108, 0.028, 0.064),
                (0.43, 0.050, -0.066, 0.023, 0.074),
                (0.31, 0.048, -0.046, 0.021, 0.082),
                (0.20, 0.042, -0.036, 0.018, 0.088),
            )
            lower_teeth = (
                (0.50, -0.152, -0.030, 0.024, 0.054),
                (0.37, -0.148, -0.058, 0.020, 0.066),
                (0.25, -0.130, -0.058, 0.017, 0.074),
            )
        else:
            upper_teeth = ((0.52, 0.044, -0.102, 0.026, 0.068), (0.35, 0.042, -0.056, 0.021, 0.080))
            lower_teeth = ((0.47, -0.150, -0.034, 0.022, 0.058),)

        for fy, fz, tip_z, rad, fx in upper_teeth:
            bm_add_cylinder(
                bm,
                head_base + Vector((side * fx * sc, fy * sc, fz * sc)),
                head_base + Vector((side * (fx - 0.005) * sc, (fy + 0.020) * sc, tip_z * sc)),
                rad * sc,
                0.003 * sc,
                4,
                mat_horn,
            )
        for fy, fz, tip_z, rad, fx in lower_teeth:
            bm_add_cylinder(
                bm,
                head_base + Vector((side * fx * sc, fy * sc, fz * sc)),
                head_base + Vector((side * (fx - 0.004) * sc, (fy + 0.018) * sc, tip_z * sc)),
                rad * sc,
                0.003 * sc,
                4,
                mat_horn,
            )

    # 6. Bold Carved Dorsal Mane Crest Spines along back of arched neck
    for k in range(5 if is_hi else 3):
        tk = 0.20 + k * (0.175 if is_hi else 0.22)
        idx_f = tk * steps
        i0 = min(steps - 1, int(idx_f))
        p_spine = neck_pts[i0].lerp(neck_pts[i0 + 1], idx_f - i0)
        bm_add_box(
            bm,
            p_spine + Vector((0.0, -0.25 * sc, 0.03 * sc)),
            (0.068 * sc, 0.20 * sc, 0.16 * sc),
            mat_wood,
            rot=(0.48, 0.0, 0.0),
            bevel=0.012 * sc if is_hi else 0.0,
        )


# =============================================================================
# Scene Reset, Baking, Preview Render & Unity LH Export Engine
# =============================================================================


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def finalize_bmesh_to_object(bm, name, materials, detail_uv_assign_fn=None, sharp_angle_deg=44.0, hero_uv_packer=None):
    """
    Clean normals, remove degenerate slivers, triangulate, build Blender Object,
    assign DetailUV (if provided) and Smart UV Project onto BakeUV.
    Optional hero_uv_packer dedicates generous non-overlapping BakeUV rectangles
    to hero rune/carved faces & sails while packing remaining faces into other_rect!
    """
    # Remove any tiny degenerate faces before recalc
    bad_faces = [f for f in bm.faces if f.calc_area() < 1e-8]
    if bad_faces:
        bmesh.ops.delete(bm, geom=bad_faces, context="FACES")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="BEAUTY")

    # Remove any post-triangulation degenerate faces
    bad_faces = [f for f in bm.faces if f.calc_area() < 1e-8]
    if bad_faces:
        bmesh.ops.delete(bm, geom=bad_faces, context="FACES")

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    # Smooth shading with sharp edge splitting on angles > sharp_angle_deg for crisp Valheim facets
    sharp_rad = math.radians(sharp_angle_deg)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    bm_s = bmesh.new()
    bm_s.from_mesh(mesh)
    bm_s.edges.ensure_lookup_table()
    for e in bm_s.edges:
        if len(e.link_faces) == 2:
            ang = e.calc_face_angle(0.0)
            e.smooth = ang < sharp_rad
        else:
            e.smooth = False
    bm_s.to_mesh(mesh)
    bm_s.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for m in materials:
        obj.data.materials.append(m)

    # Create DetailUV first
    detail_uv = mesh.uv_layers.new(name="DetailUV")
    if detail_uv_assign_fn is not None:
        detail_uv_assign_fn(mesh, detail_uv)

    # Create BakeUV and pack cleanly
    bake_uv = mesh.uv_layers.new(name="BakeUV")
    mesh.uv_layers.active = bake_uv
    bake_uv.active_render = True

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    if hero_uv_packer is not None:
        is_hero_fn = hero_uv_packer["is_hero_face"]
        ou0, ov0, ou1, ov1 = hero_uv_packer["other_rect"]

        # Smart UV Project ONLY the non-hero faces in Edit Mode
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_mode(type="FACE")
        bpy.ops.mesh.select_all(action="DESELECT")
        bm_e = bmesh.from_edit_mesh(obj.data)
        bm_e.faces.ensure_lookup_table()
        for f in bm_e.faces:
            f.select = not is_hero_fn(f)
        bmesh.update_edit_mesh(obj.data)
        bpy.ops.uv.smart_project(
            angle_limit=1.05,
            island_margin=0.018,
            correct_aspect=True,
            scale_to_bounds=False,
        )
        bpy.ops.object.mode_set(mode="OBJECT")

        # Remap non-hero UVs cleanly into other_rect, then assign hero BakeUVs
        mesh = obj.data
        bake_uv = mesh.uv_layers["BakeUV"]
        uv_data = bake_uv.data
        other_loops = []
        for poly in mesh.polygons:
            if not is_hero_fn(poly):
                other_loops.extend(poly.loop_indices)
        if other_loops:
            us = [uv_data[li].uv.x for li in other_loops]
            vs = [uv_data[li].uv.y for li in other_loops]
            umin, umax = min(us), max(us)
            vmin, vmax = min(vs), max(vs)
            span_u = max(1e-5, umax - umin)
            span_v = max(1e-5, vmax - vmin)
            rw = ou1 - ou0
            rh = ov1 - ov0
            for li in other_loops:
                nu = ou0 + ((uv_data[li].uv.x - umin) / span_u) * rw
                nv = ov0 + ((uv_data[li].uv.y - vmin) / span_v) * rh
                uv_data[li].uv = (clamp(nu, ou0, ou1), clamp(nv, ov0, ov1))

        hero_uv_packer["assign_hero_bake_uv"](mesh, bake_uv)
    else:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(
            angle_limit=1.05,
            island_margin=0.02,
            correct_aspect=True,
            scale_to_bounds=False,
        )
        bpy.ops.object.mode_set(mode="OBJECT")

        bake_uv = obj.data.uv_layers["BakeUV"]
        uv_data = bake_uv.data
        if len(uv_data) > 0:
            us = [l.uv.x for l in uv_data]
            vs = [l.uv.y for l in uv_data]
            umin, umax = min(us), max(us)
            vmin, vmax = min(vs), max(vs)
            span_u = max(1e-5, umax - umin)
            span_v = max(1e-5, vmax - vmin)
            scale_u = 0.988 / span_u if (umin < 0.004 or umax > 0.996 or span_u > 1.0) else 1.0
            scale_v = 0.988 / span_v if (vmin < 0.004 or vmax > 0.996 or span_v > 1.0) else 1.0
            sc = min(scale_u, scale_v)
            if sc != 1.0 or umin < 0.004 or vmin < 0.004:
                for l in uv_data:
                    l.uv.x = clamp((l.uv.x - umin) * sc + 0.006, 0.004, 0.996)
                    l.uv.y = clamp((l.uv.y - vmin) * sc + 0.006, 0.004, 0.996)

    return obj


def bake_cycles_textures(obj, model_id, out_dir, ao_floor=0.36, tex_size=TEX_SIZE):
    """
    Bake tex_size x tex_size (512x512 for hero models, 256x256 default) Albedo (Diffuse * Cycles AO),
    Tangent-Space Normal (Unity Desktop DXT5nm: R=255, G=ny, B=255, A=nx),
    and Emission PNGs via Blender Cycles CPU.
    """
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 8 if tex_size >= 512 else 6
    scene.render.bake.use_clear = True

    # Configure World for AO bake (clean white ambient, distance 0.65m)
    world = bpy.data.worlds.new("BakeWorld")
    scene.world = world
    world.light_settings.distance = 0.65
    w_nt = world.node_tree
    bg = w_nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        bg.inputs["Strength"].default_value = 1.0

    # Ensure active BakeUV
    obj.data.uv_layers.active = obj.data.uv_layers["BakeUV"]
    obj.data.uv_layers["BakeUV"].active_render = True
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Create target bake images
    img_diff = bpy.data.images.new(f"{model_id}_diff", tex_size, tex_size, alpha=True)
    img_diff.colorspace_settings.name = "sRGB"

    img_ao = bpy.data.images.new(f"{model_id}_ao", tex_size, tex_size, alpha=True)
    img_ao.colorspace_settings.name = "Non-Color"

    img_norm = bpy.data.images.new(f"{model_id}_norm", tex_size, tex_size, alpha=True)
    img_norm.colorspace_settings.name = "Non-Color"

    img_emit = bpy.data.images.new(f"{model_id}_emit", tex_size, tex_size, alpha=True)
    img_emit.colorspace_settings.name = "sRGB"

    # Attach an active Image Texture bake target node in every material
    bake_nodes = []
    for mat in obj.data.materials:
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Metallic"].default_value = 0.0  # Preserve exact Base Color in DIFFUSE bake
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.name = "__BAKE_TARGET__"
        nt.nodes.active = tn
        bake_nodes.append((nt, tn))

    def set_target(img):
        for nt, tn in bake_nodes:
            tn.image = img
            nt.nodes.active = tn

    # Pass 1: DIFFUSE (color only)
    set_target(img_diff)
    scene.cycles.samples = 8 if tex_size >= 512 else 4
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    scene.render.bake.use_pass_color = True
    bpy.ops.object.bake(type="DIFFUSE")

    # Pass 2: Raytraced Cycles AO
    set_target(img_ao)
    scene.cycles.samples = 24
    bpy.ops.object.bake(type="AO")

    # Pass 3: Tangent-Space Normal
    set_target(img_norm)
    scene.cycles.samples = 8 if tex_size >= 512 else 4
    bpy.ops.object.bake(
        type="NORMAL",
        normal_space="TANGENT",
        normal_r="POS_X",
        normal_g="POS_Y",
        normal_b="POS_Z",
    )

    # Pass 4: Emission
    set_target(img_emit)
    scene.cycles.samples = 8 if tex_size >= 512 else 4
    scene.render.bake.margin = 4 if tex_size >= 512 else 3
    bpy.ops.object.bake(type="EMIT")

    # Remove temporary bake target nodes so preview shaders stay clean
    for nt, tn in bake_nodes:
        nt.nodes.remove(tn)

    # Read buffers (bottom-up in Blender -> flip Y when writing top-down PNG)
    n_floats = tex_size * tex_size * 4
    diff_px = [0.0] * n_floats
    ao_px = [0.0] * n_floats
    norm_px = [0.0] * n_floats
    emit_px = [0.0] * n_floats

    img_diff.pixels.foreach_get(diff_px)
    img_ao.pixels.foreach_get(ao_px)
    img_norm.pixels.foreach_get(norm_px)
    img_emit.pixels.foreach_get(emit_px)

    albedo_out = bytearray(n_floats)
    normal_out = bytearray(n_floats)
    emis_out = bytearray(n_floats)
    emissive_texels = 0

    for py in range(tex_size):
        by = (tex_size - 1) - py  # Top-down PNG row -> bottom-up Blender row
        row_out = py * tex_size * 4
        row_in = by * tex_size * 4
        for px in range(tex_size):
            o = row_out + px * 4
            i = row_in + px * 4

            # Albedo = Diffuse * Raytraced AO crevice darkening (in linear light -> sRGB)
            ao = clamp01(ao_px[i])
            ao_mult = ao_floor + (1.0 - ao_floor) * (ao ** 1.15)
            dr = lin_to_srgb(srgb_to_lin(diff_px[i]) * ao_mult)
            dg = lin_to_srgb(srgb_to_lin(diff_px[i + 1]) * ao_mult)
            db = lin_to_srgb(srgb_to_lin(diff_px[i + 2]) * ao_mult)

            albedo_out[o] = int(clamp(round(dr * 255.0), 0, 255))
            albedo_out[o + 1] = int(clamp(round(dg * 255.0), 0, 255))
            albedo_out[o + 2] = int(clamp(round(db * 255.0), 0, 255))
            albedo_out[o + 3] = 255

            # Tangent-Space Normal -> Unity Desktop DXT5nm: R=255, G=ny, B=255, A=nx
            if norm_px[i + 3] < 0.01:
                nx_u8 = 128
                ny_u8 = 128
            else:
                nx_u8 = int(clamp(round(norm_px[i] * 255.0), 0, 255))
                ny_u8 = int(clamp(round(norm_px[i + 1] * 255.0), 0, 255))
            normal_out[o] = 255
            normal_out[o + 1] = ny_u8
            normal_out[o + 2] = 255
            normal_out[o + 3] = nx_u8

            # Emission (pure 0,0,0 everywhere non-emissive)
            er = int(clamp(round(emit_px[i] * 255.0), 0, 255))
            eg = int(clamp(round(emit_px[i + 1] * 255.0), 0, 255))
            eb = int(clamp(round(emit_px[i + 2] * 255.0), 0, 255))
            if model_id == "midgard_gather_totem":
                # Guarantee ZERO stray bottom-post or cyan/blue emissive bleed outside carved amber Elder Futhark glyphs!
                if py >= int(tex_size * 0.67) or px >= int(tex_size * 0.38) or eb > er:
                    er = eg = eb = 0
            if er < 5 and eg < 5 and eb < 5:
                er = eg = eb = 0
            else:
                emissive_texels += 1
            emis_out[o] = er
            emis_out[o + 1] = eg
            emis_out[o + 2] = eb
            emis_out[o + 3] = 255

    albedo_path = out_dir / f"{model_id}_albedo.png"
    normal_path = out_dir / f"{model_id}_normal.png"
    emis_path = out_dir / f"{model_id}_emission.png"

    write_png_rgba(albedo_path, tex_size, tex_size, albedo_out)
    write_png_rgba(normal_path, tex_size, tex_size, normal_out)
    write_png_rgba(emis_path, tex_size, tex_size, emis_out)

    return {
        "albedo": albedo_path,
        "normal": normal_path,
        "emission": emis_path,
        "emissive_texels": emissive_texels,
        "texture_size": tex_size,
    }


def export_unity_lh_obj_and_audit(obj, model_id, obj_path):
    """
    Export triangulated Blender RH mesh to Unity Y-up LH Wavefront .obj:
      - Vertex: (bx, by, bz) -> (bx, bz, by)
      - Normal: (bnx, bny, bnz) -> normalize((bnx, bnz, bny))
      - Winding: (i0, i2, i1) so Unity LH clockwise faces have cross(v1-v0, v2-v0) . vn > 0.
    Runs strict mathematical assertions on EVERY triangle before saving.
    """
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()

    mesh.calc_loop_triangles()
    uv_layer = mesh.uv_layers["BakeUV"].data

    v_map = {}
    vt_map = {}
    vn_map = {}
    vs = []
    vts = []
    vns = []
    faces = []

    def intern_v(p):
        key = (round(p[0], 5), round(p[1], 5), round(p[2], 5))
        idx = v_map.get(key)
        if idx is None:
            idx = len(vs) + 1
            v_map[key] = idx
            vs.append(key)
        return idx

    def intern_vt(uv):
        key = (round(clamp01(uv[0]), 5), round(clamp01(uv[1]), 5))
        idx = vt_map.get(key)
        if idx is None:
            idx = len(vts) + 1
            vt_map[key] = idx
            vts.append(key)
        return idx

    def intern_vn(n):
        l = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
        if l < 1e-12:
            nn = (0.0, 1.0, 0.0)
        else:
            nn = (n[0] / l, n[1] / l, n[2] / l)
        key = (round(nn[0], 5), round(nn[1], 5), round(nn[2], 5))
        idx = vn_map.get(key)
        if idx is None:
            idx = len(vns) + 1
            vn_map[key] = idx
            vns.append(key)
        return idx

    inverted = 0
    degenerate = 0
    signed_vol6 = 0.0
    xs, ys, zs = [], [], []

    for tri in mesh.loop_triangles:
        l0, l1, l2 = tri.loops[0], tri.loops[1], tri.loops[2]
        # Swap (l0, l2, l1) for Unity LH clockwise outward winding
        ordered_loops = (l0, l2, l1)
        pts = []
        uvs = []
        norms = []
        for li in ordered_loops:
            lp = mesh.loops[li]
            co = mesh.vertices[lp.vertex_index].co
            # Blender (bx, by, bz) -> Unity (bx, bz, by)
            u_co = (float(co.x), float(co.z), float(co.y))
            pts.append(u_co)
            uv_c = uv_layer[li].uv
            uvs.append((float(uv_c.x), float(uv_c.y)))
            # Use loop normal (corner normal) converted to Unity LH
            ln = lp.normal
            u_n = (float(ln.x), float(ln.z), float(ln.y))
            norms.append(u_n)

        p0, p1, p2 = pts
        e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        e2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
        fn = (
            e1[1] * e2[2] - e1[2] * e2[1],
            e1[2] * e2[0] - e1[0] * e2[2],
            e1[0] * e2[1] - e1[1] * e2[0],
        )
        area2 = math.sqrt(fn[0] * fn[0] + fn[1] * fn[1] + fn[2] * fn[2])
        if area2 < 1e-10:
            # Skip microscopic degenerate triangle cleanly
            continue

        f_unit = (fn[0] / area2, fn[1] / area2, fn[2] / area2)
        # Ensure each vertex normal agrees with geometric face normal; if smoothed past 90 deg, snap to face normal
        fixed_norms = []
        for n in norms:
            nl = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
            if nl < 1e-8 or (n[0] * f_unit[0] + n[1] * f_unit[1] + n[2] * f_unit[2]) <= 0.05:
                fixed_norms.append(f_unit)
            else:
                fixed_norms.append((n[0] / nl, n[1] / nl, n[2] / nl))

        avg_n = (
            fixed_norms[0][0] + fixed_norms[1][0] + fixed_norms[2][0],
            fixed_norms[0][1] + fixed_norms[1][1] + fixed_norms[2][1],
            fixed_norms[0][2] + fixed_norms[1][2] + fixed_norms[2][2],
        )
        if fn[0] * avg_n[0] + fn[1] * avg_n[1] + fn[2] * avg_n[2] <= 0.0:
            inverted += 1

        # Signed volume contribution: dot(p0, cross(p1, p2))
        c12 = (
            p1[1] * p2[2] - p1[2] * p2[1],
            p1[2] * p2[0] - p1[0] * p2[2],
            p1[0] * p2[1] - p1[1] * p2[0],
        )
        signed_vol6 += p0[0] * c12[0] + p0[1] * c12[1] + p0[2] * c12[2]

        for p in pts:
            xs.append(p[0])
            ys.append(p[1])
            zs.append(p[2])
        for uv in uvs:
            assert -1e-4 <= uv[0] <= 1.0 + 1e-4 and -1e-4 <= uv[1] <= 1.0 + 1e-4, f"{model_id}: UV out of [0,1]: {uv}"

        faces.append((
            (intern_v(p0), intern_vt(uvs[0]), intern_vn(fixed_norms[0])),
            (intern_v(p1), intern_vt(uvs[1]), intern_vn(fixed_norms[1])),
            (intern_v(p2), intern_vt(uvs[2]), intern_vn(fixed_norms[2])),
        ))

    eval_obj.to_mesh_clear()

    tri_count = len(faces)
    signed_vol = signed_vol6 / 6.0
    assert tri_count > 0, f"{model_id}: empty mesh"
    assert tri_count <= MAX_TRIANGLES, f"{model_id}: {tri_count} triangles exceeds limit {MAX_TRIANGLES}"
    assert inverted == 0, f"{model_id}: {inverted} inverted faces!"
    assert degenerate == 0, f"{model_id}: {degenerate} degenerate faces!"

    bmin = (min(xs), min(ys), min(zs))
    bmax = (max(xs), max(ys), max(zs))
    dims = (bmax[0] - bmin[0], bmax[1] - bmin[1], bmax[2] - bmin[2])

    obj_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Valheim Custom Model: {model_id}",
        "# Crafted via Blender bpy + Cycles AO/Normal Bake (scripts/blender-craft-models.py)",
        "# Coordinate System: Unity Left-Handed (+X Right, +Y Up, +Z Front/Forward)",
        "# Scale: Valheim meters (Y = 0.0 is ground/waterline datum)",
        "# Winding: CLOCKWISE viewed from outside in Unity LH space.",
        "#   Algebraic cross(v1 - v0, v2 - v0) points OUTWARD along vn.",
        "#   C# Unity Mesh loader preserves exact (i0, i1, i2) order verbatim.",
        f"# Stats: {len(vs)} vertices, {len(vts)} UVs, {len(vns)} normals, {tri_count} triangles",
        f"# Bounds: X[{bmin[0]:.3f}, {bmax[0]:.3f}] Y[{bmin[1]:.3f}, {bmax[1]:.3f}] Z[{bmin[2]:.3f}, {bmax[2]:.3f}]",
        f"o {model_id}",
    ]
    for x, y, z in vs:
        lines.append(f"v {x:.5f} {y:.5f} {z:.5f}")
    for u, v in vts:
        lines.append(f"vt {u:.5f} {v:.5f}")
    for x, y, z in vns:
        lines.append(f"vn {x:.5f} {y:.5f} {z:.5f}")
    for f0, f1, f2 in faces:
        lines.append(f"f {f0[0]}/{f0[1]}/{f0[2]} {f1[0]}/{f1[1]}/{f1[2]} {f2[0]}/{f2[1]}/{f2[2]}")

    obj_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Re-parse written OBJ to independently audit every exported triangle
    audit_exported_obj(obj_path, model_id)

    return {
        "unique_vertices": len(vs),
        "unique_uvs": len(vts),
        "unique_normals": len(vns),
        "triangles": tri_count,
        "bounds_min": [round(bmin[0], 4), round(bmin[1], 4), round(bmin[2], 4)],
        "bounds_max": [round(bmax[0], 4), round(bmax[1], 4), round(bmax[2], 4)],
        "dimensions_m": [round(dims[0], 4), round(dims[1], 4), round(dims[2], 4)],
        "signed_volume_m3": round(signed_vol, 5),
        "inverted_faces": inverted,
        "degenerate_faces": degenerate,
    }


def audit_exported_obj(obj_path, model_id):
    """Independent post-write OBJ verifier checking winding, unit normals, UVs, and tri budget."""
    vs, vts, vns = [], [], []
    tris = 0
    inv = 0
    deg = 0
    for line in Path(obj_path).read_text(encoding="utf-8").splitlines():
        if line.startswith("v "):
            p = line.split()
            vs.append((float(p[1]), float(p[2]), float(p[3])))
        elif line.startswith("vt "):
            p = line.split()
            u, v = float(p[1]), float(p[2])
            assert 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0, f"{model_id} OBJ UV out of [0,1]: {u},{v}"
            vts.append((u, v))
        elif line.startswith("vn "):
            p = line.split()
            nx, ny, nz = float(p[1]), float(p[2]), float(p[3])
            nl = math.sqrt(nx * nx + ny * ny + nz * nz)
            assert abs(nl - 1.0) < 0.01, f"{model_id} OBJ non-unit normal len={nl}"
            vns.append((nx, ny, nz))
        elif line.startswith("f "):
            toks = line.split()[1:]
            assert len(toks) == 3, f"{model_id} OBJ non-tri face"
            idx = [tuple(int(x) - 1 for x in tok.split("/")) for tok in toks]
            p0, p1, p2 = vs[idx[0][0]], vs[idx[1][0]], vs[idx[2][0]]
            n0, n1, n2 = vns[idx[0][2]], vns[idx[1][2]], vns[idx[2][2]]
            e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
            e2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
            fn = (
                e1[1] * e2[2] - e1[2] * e2[1],
                e1[2] * e2[0] - e1[0] * e2[2],
                e1[0] * e2[1] - e1[1] * e2[0],
            )
            if math.sqrt(fn[0] ** 2 + fn[1] ** 2 + fn[2] ** 2) < 1e-10:
                deg += 1
            avg_n = (n0[0] + n1[0] + n2[0], n0[1] + n1[1] + n2[1], n0[2] + n1[2] + n2[2])
            if fn[0] * avg_n[0] + fn[1] * avg_n[1] + fn[2] * avg_n[2] <= 0.0:
                inv += 1
            tris += 1
    assert tris <= MAX_TRIANGLES, f"{model_id} OBJ audit: tris={tris} > {MAX_TRIANGLES}"
    assert inv == 0 and deg == 0, f"{model_id} OBJ audit FAILED: inv={inv}, deg={deg}"


def render_cycles_preview(obj, preview_path, cam_azim_deg=34.0, cam_elev_deg=22.0, dist_mult=2.35):
    """
    Render a crisp 640x480 Cycles CPU 3/4 turnaround studio preview PNG.
    Restores realistic Metallic values so iron & bronze gleam!
    """
    for mat in obj.data.materials:
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf and "preview_metallic" in mat:
            bsdf.inputs["Metallic"].default_value = float(mat["preview_metallic"])

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 640
    scene.render.resolution_y = 480
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = 0.25

    # Moody Nordic twilight backdrop
    world = scene.world
    w_nt = world.node_tree
    bg = w_nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.042, 0.056, 0.078, 1.0)
        bg.inputs["Strength"].default_value = 0.65

    # Compute world bounding box & exact FOV-fitted camera distance (never crops tall/slender silhouettes!)
    bbox = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    bmin = Vector((min(v.x for v in bbox), min(v.y for v in bbox), min(v.z for v in bbox)))
    bmax = Vector((max(v.x for v in bbox), max(v.y for v in bbox), max(v.z for v in bbox)))
    center = (bmin + bmax) * 0.5
    ext = bmax - bmin
    radius = max(0.35, ext.length * 0.5)

    # Subtle dark studio ground disc below object
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius * 2.4, depth=0.04, location=(center.x, center.y, bmin.z - 0.02))
    floor = bpy.context.active_object
    f_mat, f_nt, f_bsdf = _new_mat("StudioFloor", roughness=0.92, preview_metallic=0.0)
    f_bsdf.inputs["Base Color"].default_value = hex_lin("#1A1F26")
    floor.data.materials.append(f_mat)

    # Camera looking at center from front (+Y in Blender) rotated by cam_azim_deg toward +X
    az = math.radians(cam_azim_deg)
    el = math.radians(cam_elev_deg)
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 42.0
    # Compute exact distance needed for full vertical & horizontal fit with 25% breathing margin
    sensor_w = cam_data.sensor_width  # 36mm default
    aspect = 640.0 / 480.0
    hfov = 2.0 * math.atan(sensor_w / (2.0 * cam_data.lens))
    vfov = 2.0 * math.atan((sensor_w / aspect) / (2.0 * cam_data.lens))
    horiz_span = math.hypot(ext.x, ext.y)
    vert_span = ext.z * math.cos(el) + horiz_span * math.sin(el) * 0.45
    dist_v = (vert_span * 0.5) / math.tan(vfov * 0.5)
    dist_h = (horiz_span * 0.5) / math.tan(hfov * 0.5)
    dist = max(dist_v, dist_h) * 1.28 + radius * 0.35
    cam_pos = center + Vector((
        dist * math.cos(el) * math.sin(az),
        dist * math.cos(el) * math.cos(az),
        dist * math.sin(el),
    ))
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = cam_pos
    direction = center - cam_pos
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    def add_area_light(name, offset_dir, energy, color_hex, size_mult=1.2):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy * (radius * radius)
        ld.color = hex_lin(color_hex)[:3]
        ld.size = radius * size_mult
        lo = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = center + Vector(offset_dir).normalized() * (radius * 3.0)
        lo.rotation_euler = (center - lo.location).to_track_quat("-Z", "Y").to_euler()

    # Warm Valheim golden-hour key + cool fjord sky fill + crisp rim light
    add_area_light("KeyLight", (0.85, 0.95, 0.95), 42.0, "#FFE2B8", 1.3)
    add_area_light("FillLight", (-1.0, 0.65, 0.55), 16.0, "#8CC2E8", 1.8)
    add_area_light("RimLight", (-0.5, -1.1, 0.75), 24.0, "#C4DCFF", 1.1)

    preview_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(preview_path)
    bpy.ops.render.render(write_still=True)


# =============================================================================
# MODEL 1: ttt_blood_oath_stone (v3 — matches mockup_v2_03)
# =============================================================================


def build_ttt_blood_oath_stone():
    bm = bmesh.new()
    img_col, img_hgt, img_emi = make_oathstone_front_images()
    m_stone = mat_charcoal_slate("OathStoneBody", moss_z=0.58, moss_strength=0.92)
    m_front = mat_oathstone_front("OathStoneFront", img_col, img_hgt, img_emi)
    m_iron = mat_wrought_iron("OathIron")
    m_coals = mat_oath_ember_coals("OathCoals", "#FF3B14", 1.9)
    m_flag = mat_oath_flagstone("OathPlinthFlagstone")
    m_mortar = mat_oath_mortar("OathPlinthMortar")
    m_moss = mat_forest_moss("OathCreviceMoss")
    mats = [m_stone, m_front, m_iron, m_coals, m_flag, m_mortar, m_moss]

    # 1. Weathered cracked 3-tier flagstone plinth with recessed dark mortar seams, beveled irregular stone edges,
    #    and lush patches of dark forest moss (#2D3F22-#3F542C) tucked into step crevices! (matches mockup_v2_03)
    rng_p = random.Random(4099)

    def add_flagstone_tier(z_bot, z_top, span, splits_x, splits_y, bevel_amt, seam_gap):
        """Build a stepped masonry tier from dark recessed mortar core + staggered irregular beveled flagstones."""
        h = z_top - z_bot
        zc = 0.5 * (z_bot + z_top)
        # Dark recessed mortar core underneath/inside seams (prevents any light leaks, creates real 3D mortar grooves!)
        bm_add_box(bm, (0.0, 0.0, zc - 0.008), (span - 0.05, span - 0.05, h - 0.014), 5)

        half = span * 0.5
        xs = [-half] + [s * half for s in splits_x] + [half]
        ys = [-half] + [s * half for s in splits_y] + [half]
        for ix in range(len(xs) - 1):
            for iy in range(len(ys) - 1):
                # Skip interior slabs completely buried under upper tier/monolith to save tris
                is_outer = (ix == 0 or ix == len(xs) - 2 or iy == 0 or iy == len(ys) - 2)
                if not is_outer:
                    continue
                x0, x1 = xs[ix] + seam_gap * 0.5, xs[ix + 1] - seam_gap * 0.5
                y0, y1 = ys[iy] + seam_gap * 0.5, ys[iy + 1] - seam_gap * 0.5
                sx = max(0.10, (x1 - x0) + (rng_p.random() - 0.5) * 0.022)
                sy = max(0.10, (y1 - y0) + (rng_p.random() - 0.5) * 0.022)
                cx = 0.5 * (x0 + x1) + (rng_p.random() - 0.5) * 0.014
                cy = 0.5 * (y0 + y1) + (rng_p.random() - 0.5) * 0.014
                dz = (rng_p.random() - 0.5) * 0.016
                rx = (rng_p.random() - 0.5) * 0.024
                ry = (rng_p.random() - 0.5) * 0.024
                rz = (rng_p.random() - 0.5) * 0.022
                bm_add_box(bm, (cx, cy, zc + dz), (sx, sy, h + abs(dz) * 0.4), 4, rot=(rx, ry, rz), bevel=bevel_amt)

    # Tier 1 (Z = -0.35 -> +0.12, 1.95 x 1.95): 8 perimeter irregular beveled flagstones
    add_flagstone_tier(-0.35, 0.12, 1.95, splits_x=[-0.28, 0.34], splits_y=[-0.32, 0.26], bevel_amt=0.026, seam_gap=0.032)
    # Tier 2 (Z = 0.12 -> +0.26, 1.66 x 1.66): offset joint pattern from Tier 1
    add_flagstone_tier(0.12, 0.26, 1.66, splits_x=[-0.12, 0.42], splits_y=[-0.38, 0.18], bevel_amt=0.022, seam_gap=0.028)
    # Tier 3 (Z = 0.26 -> +0.38, 1.38 x 1.38): rugged top cap slabs hugging monolith base
    add_flagstone_tier(0.26, 0.38, 1.38, splits_x=[0.08], splits_y=[-0.14], bevel_amt=0.020, seam_gap=0.024)

    # Lush sculpted dark forest moss tufts tucked organically into step crevices, flagstone corners & monolith base
    moss_patches = [
        # Tier 1 -> Tier 2 step crevices (front-left, front-right, side joints)
        (-0.82, 0.84, 0.135, (0.28, 0.18, 0.055), 0.22),
        (0.76, 0.85, 0.135, (0.26, 0.16, 0.052), -0.18),
        (-0.26, 0.84, 0.132, (0.20, 0.12, 0.045), 0.10),
        (0.84, -0.30, 0.135, (0.16, 0.28, 0.052), 0.15),
        (-0.84, -0.68, 0.135, (0.22, 0.24, 0.055), -0.25),
        # Tier 2 -> Tier 3 step crevices
        (-0.68, 0.70, 0.270, (0.24, 0.15, 0.048), 0.28),
        (0.64, 0.69, 0.270, (0.22, 0.14, 0.046), -0.20),
        (0.24, 0.71, 0.268, (0.16, 0.11, 0.040), 0.05),
        (-0.70, -0.18, 0.270, (0.14, 0.24, 0.046), -0.12),
        # Monolith base moss cushions tucked against Tier 3
        (-0.56, 0.36, 0.392, (0.22, 0.16, 0.056), 0.32),
        (0.54, 0.38, 0.392, (0.20, 0.15, 0.054), -0.28),
        (-0.58, -0.28, 0.392, (0.20, 0.22, 0.058), 0.18),
        (0.56, -0.24, 0.390, (0.18, 0.20, 0.052), -0.22),
    ]
    for mx, my, mz, (msx, msy, msz), mrot in moss_patches:
        bm_add_box(bm, (mx, my, mz), (msx, msy, msz), 6, rot=(0.06, -0.05, mrot), bevel=0.014)

    # 2. Rugged organically chiseled asymmetric standing monolith (Z = 0.36 -> 2.72)
    # R5 CRITICAL FIX: scale jitter strictly proportionally to (hw, hd) & taper cleanly at the apex rings
    # so Ring 7/8 NEVER self-intersect into a bowtie, AND build quads/caps with explicit OUTWARD Blender RH winding!
    rng = random.Random(4021)
    n_rings = 9
    z_levels = [0.36, 0.62, 0.92, 1.24, 1.56, 1.88, 2.18, 2.46, 2.70]
    w_prof = [0.69, 0.67, 0.64, 0.61, 0.57, 0.52, 0.46, 0.34, 0.18]
    d_prof = [0.33, 0.32, 0.31, 0.29, 0.27, 0.25, 0.21, 0.15, 0.085]
    x_lean = [0.00, 0.01, 0.01, -0.01, -0.02, -0.025, -0.03, -0.04, -0.05]

    # Points 0..3 form the carved front face (+Y in Blender = +Z in Unity)
    perim_xy = [
        (-0.78, 0.96),   # 0 front-left
        (-0.26, 1.00),   # 1 front-mid-left
        (0.26, 1.00),    # 2 front-mid-right
        (0.78, 0.96),    # 3 front-right
        (0.99, 0.52),    # 4 right-fore
        (1.04, -0.08),   # 5 right-mid
        (0.84, -0.78),   # 6 right-back
        (0.32, -1.00),   # 7 back-right
        (-0.32, -1.02),  # 8 back-left
        (-0.86, -0.76),  # 9 left-back
        (-1.04, -0.05),  # 10 left-mid
        (-0.98, 0.55),   # 11 left-fore
    ]
    n_p = len(perim_xy)
    rings = []
    for r_idx, z in enumerate(z_levels):
        hw = w_prof[r_idx]
        hd = d_prof[r_idx]
        xl = x_lean[r_idx]
        top_scale = 1.0 if r_idx <= 5 else (0.55 if r_idx == 6 else (0.28 if r_idx == 7 else 0.12))
        ring = []
        for p_idx, (px, py) in enumerate(perim_xy):
            # Keep front carved panel (0..3) gently flat & clean; chip sides/back ruggedly without EVER folding!
            is_front = p_idx in (0, 1, 2, 3)
            base_amp = 0.014 if is_front else 0.088
            if r_idx == 0:
                base_amp *= 0.35
            jx_amp = min(base_amp * top_scale, hw * 0.20)
            jy_amp = min(base_amp * (0.28 if is_front else 1.0) * top_scale, hd * 0.20)
            jx = (rng.random() - 0.5) * 2.0 * jx_amp
            jy = (rng.random() - 0.5) * 2.0 * jy_amp
            jz = (rng.random() - 0.5) * (0.055 * top_scale) if (r_idx > 0 and r_idx < n_rings - 1) else 0.0
            # Distinct chipped granite shoulder notches on mid silhouette edges (never on narrow apex ring 7/8)
            if not is_front and r_idx in (3, 5) and p_idx in (4, 5, 10, 11):
                jx += (0.042 if px > 0 else -0.042) * (1.0 if r_idx == 5 else -0.80)
            # Clean asymmetric chipped granite top crest (strictly planar-smooth, zero self-intersecting creases!)
            if r_idx == n_rings - 1:
                jz = 0.042 * px + (0.016 if py < 0 else 0.0)
            ring.append(bm.verts.new(Vector((xl + px * hw + jx, py * hd + jy, z + jz))))
        rings.append(ring)

    # Connect rings with EXPLICIT OUTWARD Blender RH winding (perim_xy is CW from +Z, so np_idx -> p_idx -> up = OUTWARD!)
    for r_idx in range(n_rings - 1):
        ra = rings[r_idx]
        rb = rings[r_idx + 1]
        for p_idx in range(n_p):
            np_idx = (p_idx + 1) % n_p
            f = bm.faces.new((ra[np_idx], ra[p_idx], rb[p_idx], rb[np_idx]))
            # Front panel faces (0->1, 1->2, 2->3) on rings 0..6 get carved rune/interlace material
            f.material_index = 1 if (p_idx in (0, 1, 2) and r_idx <= 6) else 0

    # Cap crest (+Z outward = reversed CW = CCW) & base (-Z outward = CW)
    ft = bm.faces.new(list(reversed(rings[-1])))
    ft.material_index = 0
    fb = bm.faces.new(rings[0])
    fb.material_index = 0

    # 3. Compact cantilevered wrought-iron ember bowl on front (+Y) at Z = 0.72, projecting +0.38 in +Y
    bowl_c = (0.0, 0.58, 0.72)
    bowl_prof = [
        (0.06, -0.10),
        (0.16, -0.07),
        (0.23, -0.01),
        (0.25, 0.03),
        (0.22, 0.035),
        (0.18, -0.03),
        (0.06, -0.06),
    ]
    bm_add_lathe(bm, bowl_c, bowl_prof, 12, 2, axis="Z", cap_bottom=True, cap_top=True)

    # Riveted wrought-iron bowl rim hoop
    bm_add_lathe(bm, bowl_c, [(0.245, 0.005), (0.262, 0.015), (0.262, 0.038), (0.245, 0.042)], 12, 2, axis="Z", cap_bottom=False, cap_top=False)

    # Smoldering dark-charcoal 3D rocky ember coal mound inside bowl (exact 2,196 tri topology preserved!)
    coal_prof = [
        (0.19, -0.015),
        (0.18, 0.015),
        (0.12, 0.055),
        (0.04, 0.072),
    ]
    coal_faces = bm_add_lathe(bm, bowl_c, coal_prof, 10, 3, axis="Z", cap_bottom=True, cap_top=True)
    # Deterministic craggy rocky displacement on upper coal mound rings (zero topology change!)
    rng_c = random.Random(4177)
    coal_verts = sorted(
        {v for f in coal_faces for v in f.verts},
        key=lambda v: (round(v.co.z, 4), round(math.atan2(v.co.y - bowl_c[1], v.co.x - bowl_c[0]), 4)),
    )
    for v in coal_verts:
        rel_z = v.co.z - bowl_c[2]
        if rel_z > 0.005:
            dx = v.co.x - bowl_c[0]
            dy = v.co.y - bowl_c[1]
            rad = math.hypot(dx, dy)
            if rel_z > 0.065:
                v.co.z += (rng_c.random() - 0.35) * 0.016
            elif rel_z > 0.035:
                v.co.z += (rng_c.random() - 0.42) * 0.024
                if rad > 1e-4:
                    rj = (rng_c.random() - 0.5) * 0.014
                    v.co.x += (dx / rad) * rj
                    v.co.y += (dy / rad) * rj
            else:
                v.co.z += (rng_c.random() - 0.45) * 0.016

    # 2 wrought-iron wall mounting brackets + wall plates + under-bowl drop bracket
    for sx in (-0.13, 0.13):
        bm_add_box(bm, (sx, 0.31, 0.88), (0.08, 0.04, 0.11), 2, bevel=0.006)
        bm_add_tube_along_curve(
            bm,
            [(sx, 0.32, 0.88), (sx, 0.44, 0.82), (sx * 1.15, 0.50, 0.74)],
            [0.018, 0.016, 0.015],
            6,
            2,
        )
    # Central vertical wall drop brace under the bowl (matching mockup_v2_03)
    bm_add_tube_along_curve(
        bm,
        [(0.0, 0.32, 0.48), (0.0, 0.40, 0.56), (0.0, 0.54, 0.62)],
        [0.024, 0.022, 0.020],
        6,
        2,
    )

    def assign_front_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                # Viewed from +Y (Unity +Z) looking toward -Y, +X is viewer's LEFT -> flip U so runes read left-to-right!
                u = 1.0 - clamp01((co.x + 0.54) / 1.08)
                v = clamp01((co.z - 0.36) / 2.12)
                uv_layer.data[li].uv = (u, v)

    def assign_oathstone_hero_bake_uv(mesh, bake_uv):
        # Dedicate 47.9% of 512x512 atlas (U in [0.008, 0.495], V in [0.008, 0.992]) purely to front carved monolith face!
        detail_uv = mesh.uv_layers["DetailUV"].data
        for poly in mesh.polygons:
            if poly.material_index == 1:
                for li in poly.loop_indices:
                    du, dv = detail_uv[li].uv.x, detail_uv[li].uv.y
                    bake_uv.data[li].uv = (lerp(0.008, 0.495, du), lerp(0.008, 0.992, dv))

    hero_packer = {
        "is_hero_face": lambda f: f.material_index == 1,
        "other_rect": (0.512, 0.008, 0.992, 0.992),
        "assign_hero_bake_uv": assign_oathstone_hero_bake_uv,
    }

    obj = finalize_bmesh_to_object(
        bm,
        "ttt_blood_oath_stone",
        mats,
        detail_uv_assign_fn=assign_front_uv,
        sharp_angle_deg=42.0,
        hero_uv_packer=hero_packer,
    )
    return obj, dict(cam_azim_deg=26.0, cam_elev_deg=18.0, dist_mult=2.35, ao_floor=0.44)


# =============================================================================
# MODEL 2: ttt_iron_torch_brazier (v3 — matches mockup_v2_03 flanking torches)
# =============================================================================


def build_ttt_iron_torch_brazier():
    bm = bmesh.new()
    m_iron = mat_wrought_iron("TorchIron")
    m_coals = mat_ember_coals("TorchCoals", "#FF5218", 4.0)
    mats = [m_iron, m_coals]

    # Slender octagonal hammered-iron shaft (Z = -0.25 buried -> +1.56 basket base)
    bm_add_cylinder(bm, (0.0, 0.0, -0.25), (0.0, 0.0, 1.56), 0.028, 0.024, 8, 0)

    # Subtle forged decorative collar rings along shaft
    for zc in (0.12, 0.78, 1.38):
        bm_add_lathe(bm, (0.0, 0.0, zc), [(0.026, -0.025), (0.038, -0.012), (0.038, 0.012), (0.026, 0.025)], 8, 0)

    # Flared forged iron base cup of the cresset basket (Z = 1.54 -> 1.66)
    bm_add_lathe(
        bm,
        (0.0, 0.0, 1.54),
        [(0.026, 0.0), (0.048, 0.04), (0.088, 0.11), (0.078, 0.12), (0.038, 0.06)],
        8,
        0,
    )

    # 4 curved wrought-iron cresset basket ribs flaring to 0.26m wide (radius 0.13m) at Z = 1.94
    for i in range(4):
        ang = math.pi * 0.25 + i * math.pi * 0.5
        ca, sa = math.cos(ang), math.sin(ang)
        rib_pts = [
            (ca * 0.060, sa * 0.060, 1.62),
            (ca * 0.105, sa * 0.105, 1.72),
            (ca * 0.126, sa * 0.126, 1.84),
            (ca * 0.140, sa * 0.140, 1.95),
        ]
        bm_add_tube_along_curve(bm, rib_pts, [0.014, 0.012, 0.011, 0.010], 5, 0)

    # Mid & upper forged iron basket hoops
    for zh, rh in ((1.74, 0.112), (1.89, 0.132)):
        hoop_pts = []
        for s in range(13):
            a = (2.0 * math.pi * s) / 12.0
            hoop_pts.append((math.cos(a) * rh, math.sin(a) * rh, zh))
        bm_add_tube_along_curve(bm, hoop_pts, 0.012, 5, 0, cap_start=False, cap_end=False)

    # Glowing charred coal bed nested inside the fire basket
    coal_prof = [
        (0.055, 1.64),
        (0.098, 1.73),
        (0.112, 1.82),
        (0.088, 1.89),
        (0.032, 1.92),
    ]
    bm_add_lathe(bm, (0.0, 0.0, 0.0), coal_prof, 8, 1, axis="Z")

    obj = finalize_bmesh_to_object(bm, "ttt_iron_torch_brazier", mats, sharp_angle_deg=44.0)
    return obj, dict(cam_azim_deg=32.0, cam_elev_deg=14.0, dist_mult=2.25)


# =============================================================================
# MODEL 3: flood_viking_barge_hull (v3 — matches mockup_v2_04 foreground)
# =============================================================================


def build_flood_viking_barge_hull():
    bm = bmesh.new()
    end_col, end_hgt = make_log_endgrain_images()
    m_bark = mat_bark_log("BargeBark")
    m_log_end = mat_log_end("BargeLogEnd", end_col, end_hgt)
    m_oak = mat_dark_oak("BargeWarmOak", axis="Y", dark="#342215", mid="#4E3523", hi="#6A4A32", bump_strength=0.68)
    m_deck = mat_dark_oak("BargeDeckPlank", axis="X", dark="#432E1E", mid="#644933", hi="#856548", bump_strength=0.52)
    m_rope = mat_hemp_rope("BargeRope")
    m_iron = mat_wrought_iron("BargeCollarIron", dark="#221D1A", mid="#38302A", hi="#53473F", roughness=0.44, preview_metallic=0.86)
    m_bronze = mat_hammered_bronze("BargeDarkBronze", dark="#3A2A18", mid="#684F30", hi="#8B6C45")
    m_horn = mat_dragon_horn("BargeHorn")
    m_eye = mat_glow_eye("BargeDragonEye", "#FFAA28", 4.0)
    m_dragon_oak = mat_dragon_carved_oak("BargeDragonCharredOak", axis="Y", bump_strength=0.96, bump_dist=0.032)
    mats = [m_bark, m_log_end, m_oak, m_deck, m_rope, m_iron, m_bronze, m_horn, m_eye, m_dragon_oak]

    # 1. Five thick warm cedar-brown bark-striated log pontoons with crisp concentric tree-ring end-grain caps (Y = Unity Z)
    log_xs = [-1.64, -0.82, 0.0, 0.82, 1.64]
    log_lens = [4.72, 4.92, 5.10, 4.92, 4.72]
    for lx, ll in zip(log_xs, log_lens):
        hl = ll * 0.5
        bm_add_cylinder(bm, (lx, -hl + 0.05, -0.02), (lx, hl + 0.05, -0.02), 0.275, 0.265, 8, 0, cap_ends=True, cap_mat_idx=1)

    # Transverse cross-beams resting across the 5 logs
    for cy in (-1.82, -0.68, 0.62, 1.72):
        bm_add_box(bm, (0.0, cy, 0.31), (3.82, 0.16, 0.14), 2)

    # Thicker 3D toroidal/helical braided hemp rope lashings wrapping ALL 5 logs fore & aft!
    for cy in (-1.82, 1.72):
        for lx in (-1.64, 1.64):
            # Helical 2-turn thick braided rope lashing wrapping outer logs & cross-beam
            h_pts = []
            h_steps = 10
            for s in range(h_steps + 1):
                t = s / h_steps
                ang = t * 4.0 * math.pi  # 2 full helical turns
                dy = lerp(-0.10, 0.10, t)
                h_pts.append((lx + math.cos(ang) * 0.328, cy + dy + math.sin(ang) * 0.032, 0.06 + math.sin(ang) * 0.365))
            bm_add_tube_along_curve(bm, h_pts, 0.056, 4, 4, cap_start=True, cap_end=True)
        # Inner 3 logs (-0.82, 0.0, +0.82): thick toroidal lashing wraps binding each log to fore/aft beam
        for lx in (-0.82, 0.0, 0.82):
            r_pts = []
            for s in range(7):
                ang = (2.0 * math.pi * s) / 6.0
                r_pts.append((lx + math.cos(ang) * 0.318, cy + math.sin(ang) * 0.045, 0.06 + math.sin(ang) * 0.355))
            bm_add_tube_along_curve(bm, r_pts, 0.054, 4, 4, cap_start=False, cap_end=False)

    # 2. Four iron-hooped Viking mead barrels tucked cleanly in port/starboard under-deck bilge pockets
    for sx in (-1.44, 1.44):
        for by in (-0.98, 0.88):
            bm_add_barrel(bm, (sx, by, 0.20), radius=0.22, length=0.78, mat_wood=2, mat_iron=5, axis="Y", segs=5, compact=True)

    # 3. Elevated warm-oak plank deck (Z = 0.44 -> 0.537)
    bm_add_box(bm, (0.0, -0.04, 0.46), (3.56, 4.18, 0.11), 3)
    for px in (-1.28, -0.64, 0.0, 0.64, 1.28):
        bm_add_box(bm, (px, -0.04, 0.525), (0.56, 4.08, 0.024), 3)

    # 4. Timber perimeter posts & double gunwale rails (port, starboard, stern)
    post_ys = [-1.96, -0.68, 0.60, 1.88]
    for sx in (-1.68, 1.68):
        for py in post_ys:
            bm_add_box(bm, (sx, py, 0.83), (0.13, 0.13, 0.66), 2)
        bm_add_box(bm, (sx, -0.04, 1.09), (0.11, 4.02, 0.10), 2, bevel=0.010)
        bm_add_box(bm, (sx, -0.04, 0.78), (0.08, 3.96, 0.08), 2)
    bm_add_box(bm, (0.0, -1.96, 1.06), (3.44, 0.11, 0.10), 2, bevel=0.010)
    bm_add_box(bm, (0.0, -1.96, 0.78), (3.36, 0.08, 0.08), 2)

    # 5. Two carved oak supply chests with forged iron bands & bronze latch clasps (seated flush on deck Z=0.532!)
    for cx, cy, rot_z in ((1.02, 1.24, 0.08), (-1.04, -1.10, -0.10)):
        bm_add_box(bm, (cx, cy, 0.712), (0.64, 0.42, 0.36), 2, rot=(0.0, 0.0, rot_z))
        bm_add_box(bm, (cx, cy, 0.902), (0.66, 0.44, 0.08), 2, rot=(0.0, 0.0, rot_z))
        co = math.cos(rot_z)
        si = math.sin(rot_z)
        for ox in (-0.21, 0.21):
            bm_add_box(bm, (cx + ox * co, cy + ox * si, 0.752), (0.045, 0.46, 0.40), 5, rot=(0.0, 0.0, rot_z))
        # Bronze front hasp clasp
        bm_add_box(bm, (cx - 0.22 * si, cy + 0.22 * co, 0.85), (0.075, 0.035, 0.095), 6, rot=(0.0, 0.0, rot_z))

    # 6. Coiled braided hemp rope seated cleanly on foredeck
    for r_ring, zr in ((0.23, 0.560), (0.155, 0.598)):
        c_pts = [(0.52 + math.cos(2 * math.pi * s / 8) * r_ring, 1.32 + math.sin(2 * math.pi * s / 8) * r_ring, zr) for s in range(9)]
        bm_add_tube_along_curve(bm, c_pts, 0.042, 4, 4, cap_start=False, cap_end=False)

    # 7. Stern Viking steering sweep oar mounted on starboard stern rail
    bm_add_cylinder(bm, (1.42, -1.55, 1.15), (1.72, -2.50, 0.10), 0.044, 0.036, 6, 2)
    bm_add_box(bm, (1.80, -2.72, -0.14), (0.048, 0.66, 0.25), 2, rot=(0.82, 0.0, -0.28))

    # 8. Curved charred carved-oak stern dragon tail at -Y (Unity -Z)
    tail_pts = [
        (0.0, -1.92, 0.48),
        (0.0, -2.26, 0.80),
        (0.0, -2.42, 1.24),
        (0.0, -2.30, 1.56),
        (0.0, -2.14, 1.52),
    ]
    bm_add_tube_along_curve(bm, tail_pts, [0.16, 0.13, 0.10, 0.075, 0.05], 5, 9, aspect_xy=(0.75, 1.1))

    # 9. Sculpted charred weathered-oak Viking Dragonhead Prow curving upward at +Y bow (Unity +Z)
    stem_pts = [(0.0, 1.80, 0.24), (0.0, 2.25, 0.42), (0.0, 2.48, 0.72)]
    bm_add_tube_along_curve(bm, stem_pts, [0.25, 0.23, 0.21], 5, 9, aspect_xy=(0.82, 1.15))
    bm_add_dragonhead_sculpture(
        bm,
        origin=(0.0, 2.52, 0.62),
        scale=0.92,
        mat_wood=9,
        mat_bronze=6,
        mat_horn=7,
        mat_eye=8,
        detail_level="med",
        mat_iron=5,
    )

    def assign_barge_detail_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            if poly.material_index == 1:
                cx_nearest = min(log_xs, key=lambda lx: abs(poly.center.x - lx))
                for li in poly.loop_indices:
                    co = mesh.vertices[mesh.loops[li].vertex_index].co
                    u = clamp01((co.x - cx_nearest) / 0.55 + 0.5)
                    v = clamp01((co.z - (-0.02)) / 0.55 + 0.5)
                    uv_layer.data[li].uv = (u, v)

    obj = finalize_bmesh_to_object(
        bm,
        "flood_viking_barge_hull",
        mats,
        detail_uv_assign_fn=assign_barge_detail_uv,
        sharp_angle_deg=44.0,
    )
    return obj, dict(cam_azim_deg=42.0, cam_elev_deg=24.0, dist_mult=2.25, ao_floor=0.38)


# =============================================================================
# MODEL 4: flood_dragon_prow (R7 — deep charred weathered carved oak + strong crevice AO + bolder curved horns)
# =============================================================================


def build_flood_dragon_prow():
    bm = bmesh.new()
    m_oak = mat_dragon_carved_oak("ProwDragonCharredOak", axis="Z", bump_strength=0.98, bump_dist=0.034)
    m_bronze = mat_hammered_bronze("ProwDarkBronze", dark="#3A2A18", mid="#684F30", hi="#8B6C45")
    m_horn = mat_dragon_horn("ProwHorn")
    m_eye = mat_glow_eye("ProwDragonEye", "#FFAA28", 4.2)
    m_iron = mat_wrought_iron("ProwCollarIron", dark="#221D1A", mid="#38302A", hi="#53473F", roughness=0.42, preview_metallic=0.88)
    mats = [m_oak, m_bronze, m_horn, m_eye, m_iron]

    # Chamfered timber mounting keel & mooring post base (Z = -0.15 -> +0.26)
    bm_add_box(bm, (0.0, -0.22, 0.04), (0.36, 0.58, 0.38), 0, bevel=0.025)
    bm_add_box(bm, (0.0, -0.22, 0.24), (0.40, 0.62, 0.06), 4, bevel=0.01)

    # Hero R7 charred weathered carved-oak dragonhead with dark riveted hammered-iron & weathered dark-bronze collars,
    # deep jaw/eye-socket/brow crevice AO, bolder curved horns, and iron-rimmed amber eyes
    bm_add_dragonhead_sculpture(
        bm,
        origin=(0.0, 0.08, 0.16),
        scale=1.02,
        mat_wood=0,
        mat_bronze=1,
        mat_horn=2,
        mat_eye=3,
        detail_level="high",
        mat_iron=4,
    )

    obj = finalize_bmesh_to_object(bm, "flood_dragon_prow", mats, sharp_angle_deg=36.0)
    return obj, dict(cam_azim_deg=52.0, cam_elev_deg=16.0, dist_mult=2.25, ao_floor=0.28)


# =============================================================================
# MODEL 5: flood_viking_square_sail (R3 — 512x512 axis-aligned stripes, multi-rib folds, shrouds <= 1.50m!)
# =============================================================================


def build_flood_viking_square_sail():
    bm = bmesh.new()
    img_col, img_hgt = make_viking_sail_images()
    m_sail = mat_detail_image("VikingSailMat", img_col, img_hgt, roughness=0.86, bump_strength=0.68)
    m_mast = mat_dark_oak("SailMast", axis="Z", dark="#4B2E1A", mid="#6F4B2C", hi="#966C44", bump_strength=0.46)
    m_rope = mat_hemp_rope("SailRope")
    m_bronze = mat_hammered_bronze("SailFinialBronze", dark="#664924", mid="#A87E3E", hi="#D4AA64")
    mats = [m_sail, m_mast, m_rope, m_bronze]

    # 1. Tapered warm-timber central mast: Z (Unity Y) = 0.45m -> 3.87m (+0.45m clear above top yardarm at 3.36m!)
    bm_add_cylinder(bm, (0.0, 0.0, 0.45), (0.0, 0.0, 3.87), 0.100, 0.054, 8, 1)
    bm_add_box(bm, (0.0, 0.0, 0.53), (0.34, 0.40, 0.16), 1, bevel=0.02)
    # Carved bronze-tipped Nordic masthead finial ending cleanly at Z = 4.01m
    bm_add_lathe(bm, (0.0, 0.0, 3.86), [(0.054, 0.0), (0.084, 0.032), (0.050, 0.068), (0.066, 0.095), (0.012, 0.150)], 8, 3)

    # 2. Upper horizontal yardarm (Z = 3.36m, span 4.14m) & lower boom (Z = 1.04m, span 4.02m)
    bm_add_cylinder(bm, (-2.07, 0.12, 3.36), (0.0, 0.12, 3.36), 0.042, 0.064, 7, 1)
    bm_add_cylinder(bm, (0.0, 0.12, 3.36), (2.07, 0.12, 3.36), 0.064, 0.042, 7, 1)

    bm_add_cylinder(bm, (-2.01, 0.16, 1.04), (0.0, 0.16, 1.04), 0.038, 0.052, 7, 1)
    bm_add_cylinder(bm, (0.0, 0.16, 1.04), (2.01, 0.16, 1.04), 0.052, 0.038, 7, 1)

    # Central mast-to-yardarm parrel lashing + 6 hemp lashing rings tying sail head along yardarm!
    bm_add_lathe(bm, (0.0, 0.05, 3.36), [(0.105, -0.08), (0.128, 0.0), (0.105, 0.08)], 8, 2)
    for lx in (-1.62, -1.04, -0.46, 0.46, 1.04, 1.62):
        bm_add_lathe(bm, (lx, 0.12, 3.36), [(0.058, -0.032), (0.072, 0.0), (0.058, 0.032)], 6, 2, axis="X")

    # 3. Gentle multi-rib wind-billowed Viking wool square sail:
    #    15 columns (exact 3 cols per vertical stripe!) x 10 rows so stripe seams land on clean mesh edges!
    cols = 15
    rows = 10
    thick = 0.030
    front_grid = []
    back_grid = []

    def sail_pos(u, v):
        half_w = lerp(1.94, 2.025, v)
        x = (u - 0.5) * 2.0 * half_w
        z = lerp(1.05, 3.35, v)
        su = math.sin(u * math.pi)
        sv = math.sin(v * math.pi)
        # Main wind belly + gentle multi-rib vertical cloth folds billowing smoothly across each stripe panel
        belly = 0.14 + 0.52 * (sv ** 0.85) * (0.42 + 0.58 * su)
        rib_fold = 0.032 * math.sin(u * 5.0 * math.pi) ** 2 * sv
        cross_fold = 0.016 * math.sin(v * 3.0 * math.pi) * su * sv
        return Vector((x, belly + rib_fold + cross_fold, z))

    for r in range(rows + 1):
        vf = r / rows
        fg_row = []
        bg_row = []
        for c in range(cols + 1):
            uf = c / cols
            p = sail_pos(uf, vf)
            fg_row.append(bm.verts.new(p + Vector((0.0, thick * 0.5, 0.0))))
            bg_row.append(bm.verts.new(p - Vector((0.0, thick * 0.5, 0.0))))
        front_grid.append(fg_row)
        back_grid.append(bg_row)

    for r in range(rows):
        for c in range(cols):
            ff = bm.faces.new((front_grid[r][c], front_grid[r + 1][c], front_grid[r + 1][c + 1], front_grid[r][c + 1]))
            ff.material_index = 0
            fb = bm.faces.new((back_grid[r][c], back_grid[r][c + 1], back_grid[r + 1][c + 1], back_grid[r + 1][c]))
            fb.material_index = 0

    for c in range(cols):
        f_top = bm.faces.new((front_grid[rows][c], back_grid[rows][c], back_grid[rows][c + 1], front_grid[rows][c + 1]))
        f_top.material_index = 0
        f_bot = bm.faces.new((front_grid[0][c], front_grid[0][c + 1], back_grid[0][c + 1], back_grid[0][c]))
        f_bot.material_index = 0
    for r in range(rows):
        f_l = bm.faces.new((front_grid[r][0], back_grid[r][0], back_grid[r + 1][0], front_grid[r + 1][0]))
        f_l.material_index = 0
        f_r = bm.faces.new((front_grid[r][cols], front_grid[r + 1][cols], back_grid[r + 1][cols], back_grid[r][cols]))
        f_r.material_index = 0

    # 4. ALL 4 taut rigging shroud lines terminate strictly INSIDE timber railing (|X| <= 1.46m, |Z_unity| <= 1.44m <= 1.50m!)
    stays = [
        ((-1.90, 0.14, 3.35), (-1.46, 1.44, 0.52)),   # Port fore stay (strictly <= 1.50m!)
        ((1.90, 0.14, 3.35), (1.46, 1.44, 0.52)),     # Starboard fore stay (strictly <= 1.50m!)
        ((-1.90, 0.12, 3.35), (-1.46, -1.44, 0.52)),  # Port aft shroud stay (strictly <= 1.50m!)
        ((1.90, 0.12, 3.35), (1.46, -1.44, 0.52)),    # Starboard aft shroud stay (strictly <= 1.50m!)
        ((0.0, 0.04, 3.84), (-1.04, 0.12, 3.36)),     # Port masthead yardarm lift
        ((0.0, 0.04, 3.84), (1.04, 0.12, 3.36)),      # Starboard masthead yardarm lift
    ]
    for a, b in stays:
        bm_add_cylinder(bm, a, b, 0.015, 0.015, 5, 2)
    # Timber cleat anchor blocks strictly inside <= 1.50m railing footprint (max |X|=1.495, max |Z|=1.485)
    for ax, ay in ((-1.46, 1.44), (1.46, 1.44), (-1.46, -1.44), (1.46, -1.44)):
        bm_add_box(bm, (ax, ay, 0.54), (0.065, 0.085, 0.045), 1)

    def assign_sail_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                u = clamp01((co.x + 2.025) / 4.05)
                v = clamp01((co.z - 1.05) / 2.30)
                uv_layer.data[li].uv = (u, v)

    def assign_sail_hero_bake_uv(mesh, bake_uv):
        # Strictly axis-aligned vertical cloth strips on 512x512 atlas -> ZERO jagged stripe transitions!
        detail_uv = mesh.uv_layers["DetailUV"].data
        for poly in mesh.polygons:
            if poly.material_index == 0 and abs(poly.normal.y) > 0.25:
                if poly.normal.y > 0.0:
                    u0, u1 = 0.008, 0.492
                else:
                    u0, u1 = 0.508, 0.992
                for li in poly.loop_indices:
                    du, dv = detail_uv[li].uv.x, detail_uv[li].uv.y
                    bake_uv.data[li].uv = (lerp(u0, u1, du), lerp(0.008, 0.665, dv))

    hero_packer = {
        "is_hero_face": lambda f: f.material_index == 0 and abs(f.normal.y) > 0.25,
        "other_rect": (0.008, 0.682, 0.992, 0.992),
        "assign_hero_bake_uv": assign_sail_hero_bake_uv,
    }

    obj = finalize_bmesh_to_object(
        bm,
        "flood_viking_square_sail",
        mats,
        detail_uv_assign_fn=assign_sail_uv,
        sharp_angle_deg=50.0,
        hero_uv_packer=hero_packer,
    )
    return obj, dict(cam_azim_deg=36.0, cam_elev_deg=14.0, dist_mult=2.25, ao_floor=0.64)


# =============================================================================
# MODEL 6: flood_barrel_pontoon_cluster (NEW — GMod Flood Round 1 barrel raft)
# =============================================================================


def build_flood_barrel_pontoon_cluster():
    bm = bmesh.new()
    m_oak = mat_dark_oak("BarrelOak", axis="Y", dark="#2B1B0F", mid="#4E341F", hi="#724F32")
    m_pine = mat_aged_pine("PontoonPine", axis="X")
    m_iron = mat_wrought_iron("BarrelIron")
    m_rope = mat_hemp_rope("PontoonRope")
    mats = [m_oak, m_pine, m_iron, m_rope]

    # 1. Three stout iron-hooped weathered oak mead barrels laid parallel along Y (Z=0 bottom -> 0.68 top)
    for bx in (-0.64, 0.0, 0.64):
        bm_add_barrel(bm, (bx, 0.0, 0.34), radius=0.33, length=1.74, mat_wood=0, mat_iron=2, axis="Y", segs=10)

    # 2. Two heavy under-deck timber stringers resting atop the 3 barrels
    for sy in (-0.62, 0.62):
        bm_add_box(bm, (0.0, sy, 0.69), (1.92, 0.14, 0.10), 1, bevel=0.012)

    # 3. Heavy 3D hemp rope lashings binding the 3 barrels + stringers together
    for ry in (-0.62, 0.62):
        for bx in (-0.64, 0.64):
            r_pts = []
            for s in range(11):
                a = (2.0 * math.pi * s) / 10.0
                r_pts.append((bx + math.cos(a) * 0.35, ry + math.sin(a) * 0.04, 0.36 + math.sin(a) * 0.38))
            bm_add_tube_along_curve(bm, r_pts, 0.036, 5, 3, cap_start=False, cap_end=False)

    # 4. Six rough chamfered pine cross-planks forming flat walkable deck top at Z = 0.82m
    plank_ys = [-0.82, -0.49, -0.16, 0.16, 0.49, 0.82]
    rng = random.Random(606)
    for py in plank_ys:
        pw = 1.96 + (rng.random() - 0.5) * 0.08
        bm_add_box(bm, ((rng.random() - 0.5) * 0.04, py, 0.78), (pw, 0.28, 0.08), 1, bevel=0.012)

    obj = finalize_bmesh_to_object(bm, "flood_barrel_pontoon_cluster", mats, sharp_angle_deg=44.0)
    return obj, dict(cam_azim_deg=38.0, cam_elev_deg=26.0, dist_mult=2.3)


# =============================================================================
# MODEL 7: flood_painted_gunwale_shield (NEW — faces strictly +X with Y_unity/Z_blender Up!)
# =============================================================================


def build_flood_painted_gunwale_shield():
    bm = bmesh.new()
    img_col, img_hgt = make_viking_shield_images()
    m_face = mat_detail_image("ShieldFaceMat", img_col, img_hgt, roughness=0.72, bump_strength=0.45)
    m_back = mat_dark_oak("ShieldBackWood", axis="Z")
    m_iron = mat_wrought_iron("ShieldIron")
    mats = [m_face, m_back, m_iron]

    # Shield radius = 0.43m (0.86m diameter), front face oriented strictly along +X!
    # Built as a gently domed 16-sided round wooden shield
    segs = 16
    r_outer = 0.42
    r_mid = 0.26
    r_inner = 0.11

    # Front convex dome (+X) & back concave face (-X)
    f_center = bm.verts.new(Vector((0.055, 0.0, 0.0)))
    b_center = bm.verts.new(Vector((-0.025, 0.0, 0.0)))

    def make_ring(rad, x_pos):
        ring = []
        for i in range(segs):
            a = (2.0 * math.pi * i) / segs
            ring.append(bm.verts.new(Vector((x_pos, math.cos(a) * rad, math.sin(a) * rad))))
        return ring

    f_in = make_ring(r_inner, 0.052)
    f_mid = make_ring(r_mid, 0.038)
    f_out = make_ring(r_outer, 0.014)
    b_out = make_ring(r_outer, -0.022)
    b_mid = make_ring(r_mid, -0.018)

    for i in range(segs):
        ni = (i + 1) % segs
        # Front painted dome faces (+X) -> material 0
        for verts in (
            (f_center, f_in[i], f_in[ni]),
            (f_in[i], f_mid[i], f_mid[ni], f_in[ni]),
            (f_mid[i], f_out[i], f_out[ni], f_mid[ni]),
        ):
            f = bm.faces.new(verts)
            f.material_index = 0
        # Edge & back faces -> material 1
        fe = bm.faces.new((f_out[i], b_out[i], b_out[ni], f_out[ni]))
        fe.material_index = 2
        fb1 = bm.faces.new((b_out[i], b_mid[i], b_mid[ni], b_out[ni]))
        fb1.material_index = 1
        fb2 = bm.faces.new((b_mid[i], b_center, b_mid[ni]))
        fb2.material_index = 1

    # Riveted forged iron/leather outer rim ring (radius 0.43m)
    rim_pts = [(0.0, math.cos(2 * math.pi * s / segs) * 0.425, math.sin(2 * math.pi * s / segs) * 0.425) for s in range(segs + 1)]
    bm_add_tube_along_curve(bm, rim_pts, 0.024, 6, 2, cap_start=False, cap_end=False)

    # Central hemispherical forged iron shield boss (umbo) projecting in +X
    boss_prof = [
        (0.118, 0.044),
        (0.118, 0.058),
        (0.088, 0.062),
        (0.076, 0.098),
        (0.046, 0.124),
        (0.012, 0.132),
    ]
    bm_add_lathe(bm, (0.0, 0.0, 0.0), boss_prof, 12, 2, axis="X", cap_bottom=True, cap_top=True)

    # 8 forged rim rivets on +X face
    for i in range(8):
        a = (2.0 * math.pi * i) / 8.0
        bm_add_box(bm, (0.024, math.cos(a) * 0.395, math.sin(a) * 0.395), (0.016, 0.022, 0.022), 2)

    # Rear oak cross-grip bar on -X side
    bm_add_box(bm, (-0.045, 0.0, 0.0), (0.036, 0.055, 0.62), 1, bevel=0.008)

    def assign_shield_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                u = clamp01((co.y + 0.43) / 0.86)
                v = clamp01((co.z + 0.43) / 0.86)
                uv_layer.data[li].uv = (u, v)

    obj = finalize_bmesh_to_object(bm, "flood_painted_gunwale_shield", mats, detail_uv_assign_fn=assign_shield_uv, sharp_angle_deg=45.0)
    # Camera placed at +X front-3/4 (cam_azim_deg=72) so we see the painted +X shield face clearly!
    return obj, dict(cam_azim_deg=74.0, cam_elev_deg=14.0, dist_mult=2.4)


# =============================================================================
# MODEL 8: flood_deck_ballista (v3 — matches mockup_v2_04 background)
# =============================================================================


def build_flood_deck_ballista():
    bm = bmesh.new()
    m_oak = mat_dark_oak("BallistaOak", axis="Y", dark="#26180E", mid="#442C1A", hi="#66452B")
    m_iron = mat_wrought_iron("BallistaIron")
    m_rope = mat_hemp_rope("BallistaRope")
    m_bronze = mat_hammered_bronze("BallistaBronze")
    mats = [m_oak, m_iron, m_rope, m_bronze]

    # 1. Heavy chamfered cruciform timber pedestal base (Z = 0.0 -> 0.14)
    bm_add_box(bm, (0.0, 0.0, 0.06), (0.96, 0.22, 0.12), 0, bevel=0.015)
    bm_add_box(bm, (0.0, 0.0, 0.06), (0.22, 0.96, 0.12), 0, bevel=0.015)

    # Central swivel stanchion post + 4 angled oak brace struts
    bm_add_cylinder(bm, (0.0, 0.0, 0.10), (0.0, 0.0, 0.64), 0.11, 0.095, 8, 0)
    bm_add_lathe(bm, (0.0, 0.0, 0.56), [(0.115, -0.04), (0.125, 0.0), (0.115, 0.04)], 8, 1)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        bm_add_cylinder(bm, (dx * 0.36, dy * 0.36, 0.10), (dx * 0.08, dy * 0.08, 0.44), 0.048, 0.042, 6, 0)

    # 2. Grooved oak main tiller/stock (Y = -0.76 -> +0.74, Z = 0.64 -> 0.78)
    bm_add_box(bm, (0.0, -0.02, 0.69), (0.20, 1.48, 0.13), 0, bevel=0.016)
    # Side guide rails creating the central bolt groove
    for sx in (-0.075, 0.075):
        bm_add_box(bm, (sx, 0.04, 0.78), (0.048, 1.32, 0.055), 0, bevel=0.008)
    # Rear iron ratchet windlass & bronze gear wheel
    bm_add_box(bm, (0.0, -0.68, 0.76), (0.26, 0.14, 0.16), 1, bevel=0.01)
    bm_add_cylinder(bm, (-0.22, -0.68, 0.76), (0.22, -0.68, 0.76), 0.025, 0.025, 6, 1)
    for sx in (-0.20, 0.20):
        bm_add_cylinder(bm, (sx, -0.68, 0.76), (sx, -0.68, 0.94), 0.022, 0.018, 6, 3)

    # 3. Front cross-frame & twin vertical torsion spring boxes (Y = +0.34, X = ±0.30)
    bm_add_box(bm, (0.0, 0.34, 0.60), (0.84, 0.24, 0.08), 0, bevel=0.012)
    bm_add_box(bm, (0.0, 0.34, 1.00), (0.84, 0.24, 0.08), 0, bevel=0.012)
    for sx in (-0.38, -0.18, 0.18, 0.38):
        bm_add_box(bm, (sx, 0.34, 0.80), (0.065, 0.20, 0.36), 1, bevel=0.008)

    # Wound hemp torsion rope coils inside the two spring boxes
    for sx in (-0.28, 0.28):
        bm_add_cylinder(bm, (sx, 0.34, 0.62), (sx, 0.34, 0.98), 0.082, 0.082, 8, 2)
        bm_add_lathe(bm, (sx, 0.34, 1.04), [(0.085, 0.0), (0.095, 0.04), (0.075, 0.07)], 8, 3)

    # 4. Laminated recurve oak bow arms sweeping outward to X = ±0.78 + taut bowstring
    for sx in (-1.0, 1.0):
        arm_pts = [
            (sx * 0.28, 0.34, 0.80),
            (sx * 0.54, 0.28, 0.81),
            (sx * 0.72, 0.16, 0.82),
            (sx * 0.78, 0.04, 0.83),
        ]
        bm_add_tube_along_curve(bm, arm_pts, [0.052, 0.044, 0.036, 0.026], 6, 0, aspect_xy=(0.75, 1.25))
        # Iron bow tip nock
        bm_add_box(bm, (sx * 0.78, 0.03, 0.83), (0.045, 0.055, 0.065), 1, bevel=0.006)
        # Taut 3D bowstring pulled back to rear trigger catch
        bm_add_cylinder(bm, (sx * 0.77, 0.03, 0.83), (0.0, -0.52, 0.82), 0.012, 0.012, 5, 2)

    # 5. Loaded iron-tipped Viking harpoon bolt pointing straight +Y (+Z in Unity)
    bm_add_cylinder(bm, (0.0, -0.50, 0.82), (0.0, 0.74, 0.82), 0.024, 0.024, 6, 0)
    # Forged barbed iron broadhead spear point extending to Y = +0.92
    head_pts = [(0.0, 0.72, 0.82), (0.0, 0.79, 0.82), (0.0, 0.94, 0.82)]
    bm_add_tube_along_curve(bm, head_pts, [0.030, 0.062, 0.004], 4, 1, aspect_xy=(1.2, 0.45))
    # Rear wooden bolt fletching vanes
    for rot_y in (0.0, math.pi * 0.5):
        bm_add_box(bm, (0.0, -0.36, 0.82), (0.010, 0.22, 0.085), 3, rot=(0.0, rot_y, 0.0))

    obj = finalize_bmesh_to_object(bm, "flood_deck_ballista", mats, sharp_angle_deg=44.0)
    return obj, dict(cam_azim_deg=38.0, cam_elev_deg=24.0, dist_mult=2.25)


# =============================================================================
# MODELS 9-13: 5 DISTINCT Organic Voronoi-Fractured Sea-Ice Floe Slabs
# (deathrun_glacier_floe_tile, _02, _03, _04, _05 — matches mockup_v2_05 right panel!)
# =============================================================================


FLOE_CONFIGS = {
    "deathrun_glacier_floe_tile": dict(seed=101, sides=9, rx=2.05, ry=1.88, asym=0.22, rot=0.15),
    "deathrun_glacier_floe_02":   dict(seed=202, sides=7, rx=2.24, ry=1.74, asym=0.26, rot=0.62),
    "deathrun_glacier_floe_03":   dict(seed=303, sides=10, rx=1.86, ry=2.28, asym=0.24, rot=-0.40),
    "deathrun_glacier_floe_04":   dict(seed=404, sides=8, rx=2.18, ry=1.96, asym=0.28, rot=1.05),
    "deathrun_glacier_floe_05":   dict(seed=505, sides=11, rx=1.92, ry=2.12, asym=0.25, rot=-0.85),
}


def build_glacier_floe_variant(model_id):
    cfg = FLOE_CONFIGS[model_id]
    rng = random.Random(cfg["seed"])
    bm = bmesh.new()
    m_ice = mat_glacier_ice(f"Ice_{model_id}", seed_shift=cfg["seed"] * 0.13)
    mats = [m_ice]

    n = cfg["sides"]
    rx = cfg["rx"]
    ry = cfg["ry"]
    asym = cfg["asym"]
    rot0 = cfg["rot"]

    # Generate distinct non-uniform angular spacing + irregular organic Voronoi polygon radii
    raw_steps = [0.68 + rng.random() * 0.64 for _ in range(n)]
    tot = sum(raw_steps)
    angles = []
    acc = rot0
    for st in raw_steps:
        angles.append(acc)
        acc += (st / tot) * 2.0 * math.pi

    base_pts = []
    for i, a in enumerate(angles):
        # Low-frequency organic harmonic + per-corner fracture irregularity
        r_var = (
            1.0
            + asym * 0.55 * math.sin(a * 2.0 + cfg["seed"])
            + asym * 0.45 * math.cos(a * 3.0 - cfg["seed"] * 0.7)
            + (rng.random() - 0.5) * asym * 0.9
        )
        r_var = clamp(r_var, 0.72, 1.24)
        base_pts.append((math.cos(a) * rx * r_var, math.sin(a) * ry * r_var))

    # R9 thick, heavy floating 3D glacier block profile (+40% heavier vertical ice slab volume & sheer
    # icy blue-aqua cliff sidewalls, strictly preserving MaxY in [0.01, 0.08] and MinY in [-0.85, -0.65]!):
    #   Top flat walkable inner ring: Z = +0.072
    #   Top crisp snow-frost bevel:   Z = +0.068 (r = 0.96)
    #   Sheer upper ice cliff rim:    Z = -0.025 (r = 1.01)
    #   Deep vertical mid cliff wall: Z = -0.440 (r = 1.03 + jitter)
    #   Full-width lower cliff slab:  Z = -0.710 (r = 1.01 + jitter)
    #   Heavy submerged keel base:    Z = -0.815 (r = 0.86)
    tiers = [
        (0.64, 0.072, 0.000, 0.000),  # 0 inner top deck (perfectly flat for walking!)
        (0.96, 0.068, 0.004, 0.002),  # 1 crisp snowy frost top bevel shoulder
        (1.01, -0.025, 0.028, 0.016), # 2 sheer upper ice cliff crest
        (1.03, -0.440, 0.068, 0.040), # 3 deep vertical mid fracture cliff wall
        (1.01, -0.710, 0.058, 0.032), # 4 heavy full-width lower glacier wall
        (0.86, -0.815, 0.038, 0.015), # 5 solid submerged glacier keel base
    ]

    rings = []
    for t_idx, (r_mul, z_base, r_jit, z_jit) in enumerate(tiers):
        ring = []
        for i, (px, py) in enumerate(base_pts):
            rm = r_mul + (rng.random() - 0.5) * 2.0 * r_jit
            zm = z_base + (rng.random() - 0.5) * 2.0 * z_jit
            ring.append(bm.verts.new(Vector((px * rm, py * rm, zm))))
        rings.append(ring)

    # Top walkable center hub at Z = +0.072, solid keel center at Z = -0.820
    top_center = bm.verts.new(Vector((0.0, 0.0, 0.072)))
    bot_center = bm.verts.new(Vector((0.0, 0.0, -0.820)))

    for i in range(n):
        ni = (i + 1) % n
        # Top center fan
        f_top = bm.faces.new((top_center, rings[0][i], rings[0][ni]))
        f_top.material_index = 0
        # Connect vertical rings downward
        for t_idx in range(len(rings) - 1):
            ra = rings[t_idx]
            rb = rings[t_idx + 1]
            f = bm.faces.new((ra[i], rb[i], rb[ni], ra[ni]))
            f.material_index = 0
        # Bottom keel cap
        f_bot = bm.faces.new((bot_center, rings[-1][ni], rings[-1][i]))
        f_bot.material_index = 0

    obj = finalize_bmesh_to_object(bm, model_id, mats, sharp_angle_deg=28.0)
    return obj, dict(cam_azim_deg=36.0, cam_elev_deg=34.0, dist_mult=2.25, ao_floor=0.68)


# =============================================================================
# MODEL 14: deathrun_frost_obelisk (R8 — weathered antique hammered bronze collars matching mockup_v2_05 right)
# =============================================================================


def build_deathrun_frost_obelisk():
    bm = bmesh.new()
    img_hgt, img_emi = make_frost_obelisk_rune_images()
    m_stone = mat_weathered_blue_granite("ObeliskBlueGranite")
    m_runes = mat_frost_obelisk_runes("ObeliskRunes", img_hgt, img_emi)
    m_bronze = mat_antique_hammered_bronze(
        "ObeliskAntiqueBronze",
        dark="#5C4626",
        mid="#8E6E3B",
        hi="#B59254",
        verdigris="#284239",
        soot="#1D1710",
        verdigris_amt=0.48,
    )
    mats = [m_stone, m_runes, m_bronze]

    # 1. Flared square weathered blue-grey granite plinth base (Z = -0.20 buried -> +0.28)
    bm_add_box(bm, (0.0, 0.0, -0.02), (0.88, 0.88, 0.36), 0, bevel=0.032)
    bm_add_box(bm, (0.0, 0.0, 0.22), (0.72, 0.72, 0.14), 0, bevel=0.026)

    # 2. Chamfered square granite obelisk shaft (Z = 0.28 -> 2.45)
    def make_chamfered_sq_ring(z, half_w, ch):
        return [
            bm.verts.new(Vector((-half_w + ch, -half_w, z))),
            bm.verts.new(Vector((half_w - ch, -half_w, z))),
            bm.verts.new(Vector((half_w, -half_w + ch, z))),
            bm.verts.new(Vector((half_w, half_w - ch, z))),
            bm.verts.new(Vector((half_w - ch, half_w, z))),
            bm.verts.new(Vector((-half_w + ch, half_w, z))),
            bm.verts.new(Vector((-half_w, half_w - ch, z))),
            bm.verts.new(Vector((-half_w, -half_w + ch, z))),
        ]

    r0 = make_chamfered_sq_ring(0.28, 0.31, 0.045)
    r1 = make_chamfered_sq_ring(0.80, 0.27, 0.040)
    r2 = make_chamfered_sq_ring(1.98, 0.175, 0.028)
    apex = bm.verts.new(Vector((0.0, 0.0, 2.45)))

    for i in range(8):
        ni = (i + 1) % 8
        f_lo = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
        f_lo.material_index = 0
        f_hi = bm.faces.new((r1[i], r1[ni], r2[ni], r2[i]))
        f_hi.material_index = 1 if (i % 2 == 0) else 0
        f_ap = bm.faces.new((r2[i], r2[ni], apex))
        f_ap.material_index = 0

    fb = bm.faces.new(list(reversed(r0)))
    fb.material_index = 0

    # 3. Two prominent, wider burnished bronze-gold (#C29248) riveted collar bands around obelisk base-neck!
    for zb, hw in ((0.40, 0.358), (0.66, 0.338)):
        bm_add_box(bm, (0.0, 0.0, zb), (hw * 2.0, hw * 2.0, 0.140), 2, bevel=0.022)
        # Raised top & bottom collar trim lips
        bm_add_box(bm, (0.0, 0.0, zb + 0.056), (hw * 2.04, hw * 2.04, 0.028), 2, bevel=0.008)
        bm_add_box(bm, (0.0, 0.0, zb - 0.056), (hw * 2.04, hw * 2.04, 0.028), 2, bevel=0.008)
        # 3D hammered bronze rivets on all 4 sides
        for side in (-1.0, 1.0):
            for offset in (-hw * 0.56, 0.0, hw * 0.56):
                bm_add_rivet(bm, (offset, side * (hw + 0.002), zb), (0.0, side, 0.0), 0.022, 0.018, 2)
                bm_add_rivet(bm, (side * (hw + 0.002), offset, zb), (side, 0.0, 0.0), 0.022, 0.018, 2)

    def assign_obelisk_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            n = poly.normal
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                if abs(n.y) >= abs(n.x):
                    horiz = -co.x if n.y > 0 else co.x
                else:
                    horiz = co.y if n.x > 0 else -co.y
                half_w = lerp(0.24, 0.15, clamp01((co.z - 0.80) / 1.18))
                u = clamp01((horiz + half_w) / (2.0 * half_w))
                v = clamp01((co.z - 0.80) / 1.18)
                uv_layer.data[li].uv = (u, v)

    def assign_obelisk_hero_bake_uv(mesh, bake_uv):
        # 4 non-overlapping crisp vertical rune strips occupying 55.1% of 512x512 atlas!
        detail_uv = mesh.uv_layers["DetailUV"].data
        strip_bounds = [
            (0.008, 0.138),  # +Y face
            (0.150, 0.280),  # -Y face
            (0.292, 0.422),  # +X face
            (0.434, 0.564),  # -X face
        ]
        for poly in mesh.polygons:
            if poly.material_index == 1:
                n = poly.normal
                if abs(n.y) >= abs(n.x):
                    s_idx = 0 if n.y > 0 else 1
                else:
                    s_idx = 2 if n.x > 0 else 3
                u0, u1 = strip_bounds[s_idx]
                for li in poly.loop_indices:
                    du, dv = detail_uv[li].uv.x, detail_uv[li].uv.y
                    bake_uv.data[li].uv = (lerp(u0, u1, du), lerp(0.008, 0.992, dv))

    hero_packer = {
        "is_hero_face": lambda f: f.material_index == 1,
        "other_rect": (0.580, 0.008, 0.992, 0.992),
        "assign_hero_bake_uv": assign_obelisk_hero_bake_uv,
    }

    obj = finalize_bmesh_to_object(
        bm,
        "deathrun_frost_obelisk",
        mats,
        detail_uv_assign_fn=assign_obelisk_uv,
        sharp_angle_deg=38.0,
        hero_uv_packer=hero_packer,
    )
    return obj, dict(cam_azim_deg=32.0, cam_elev_deg=16.0, dist_mult=2.25, ao_floor=0.48)


# =============================================================================
# MODEL 15: deathrun_loki_pedestal (R8 — dark charred oak + forged dark iron + antique bronze Loki + #18FF78 runes)
# =============================================================================


def build_deathrun_loki_pedestal():
    bm = bmesh.new()
    img_col, img_hgt, img_emi = make_loki_rune_belt_images()
    m_base = mat_charcoal_slate("LokiBaseSlate", moss_z=-1.0, moss_strength=0.0)
    m_oak = mat_loki_charred_oak("LokiCharredOakCol", axis="Z", is_cap=False)
    m_cap = mat_loki_walnut_inlay_cap("LokiWalnutInlayCap")
    m_iron = mat_forged_dark_iron("LokiForgedIron", edge_col="#727B8A", edge_gain=0.52)
    m_bronze = mat_antique_hammered_bronze(
        "LokiAntiqueBronze",
        dark="#362411",
        mid="#6E5128",
        hi="#A88246",
        verdigris="#1E2C24",
        soot="#0E0905",
        verdigris_amt=0.22,
        ao_distance=0.18,
        crev_max=0.86,
        crev_strength=0.88,
        edge_col="#C29B58",
        edge_gain=0.42,
    )
    m_belt = mat_loki_rune_belt("LokiRuneBelt", img_col, img_hgt, img_emi)
    m_lever_iron = mat_forged_dark_iron(
        "LokiLeverWarmIron",
        dark="#282625",
        mid="#3E3B39",
        hi="#645D56",
        edge_col="#B8A48E",
        edge_gain=0.68,
        roughness=0.34,
        preview_metallic=0.90,
    )
    mats = [m_base, m_oak, m_cap, m_iron, m_bronze, m_belt, m_lever_iron]

    rot8 = math.pi / 8.0

    # 1. Monumental 3-step octagonal plinth (Z_blender = -0.32 buried -> +0.46m; flat-to-flat ~1.33m)
    bm_add_cylinder(bm, (0.0, 0.0, -0.32), (0.0, 0.0, 0.10), 0.72, 0.70, 8, 0, rot_phase=rot8)
    bm_add_cylinder(bm, (0.0, 0.0, 0.10), (0.0, 0.0, 0.28), 0.60, 0.58, 8, 0, rot_phase=rot8)
    bm_add_cylinder(bm, (0.0, 0.0, 0.28), (0.0, 0.0, 0.46), 0.50, 0.48, 8, 1, rot_phase=rot8)

    # 2. Chamfered charred-oak octagonal column + recessed #18FF78 emerald Elder Futhark rune waist belt
    bm_add_cylinder(bm, (0.0, 0.0, 0.46), (0.0, 0.0, 0.82), 0.42, 0.41, 8, 1, rot_phase=rot8)
    bm_add_cylinder(bm, (0.0, 0.0, 0.82), (0.0, 0.0, 1.08), 0.392, 0.392, 8, 5, rot_phase=rot8)
    for zr in (0.81, 1.09):
        bm_add_cylinder(bm, (0.0, 0.0, zr - 0.026), (0.0, 0.0, zr + 0.026), 0.435, 0.435, 8, 3, rot_phase=rot8)
    bm_add_cylinder(bm, (0.0, 0.0, 1.10), (0.0, 0.0, 1.79), 0.41, 0.416, 8, 1, rot_phase=rot8)

    # 3. Upper forged-iron riveted rim + inlaid warm walnut cap (Z_blender = 1.78 -> 2.04m)
    bm_add_cylinder(bm, (0.0, 0.0, 1.78), (0.0, 0.0, 1.94), 0.452, 0.458, 8, 3, rot_phase=rot8)
    for i in range(8):
        a = i * (2.0 * math.pi / 8.0)
        # Octagon flat face at Z=1.86 sits at r*cos(pi/8)=0.4204; embed base 2mm at r=0.418 so zero air gap
        bm_add_rivet(bm, (math.cos(a) * 0.418, math.sin(a) * 0.418, 1.86), (math.cos(a), math.sin(a), 0.0), 0.028, 0.028, 3)
    bm_add_lathe(
        bm,
        (0.0, 0.0, 1.935),
        [(0.454, 0.0), (0.465, 0.056), (0.412, 0.105)],
        8,
        2,
        rot_phase=rot8,
    )

    # 4. Eye-Level Deep-Carved Antique-Bronze Horned Loki Mask (+Y_blender = +Z_unity, Z = 1.24..1.88m)
    # Recessed dark-iron backing medallion seated flush against upper oak +Y flat face (y=0.382)
    bm_add_box(bm, (0.0, 0.402, 1.445), (0.292, 0.048, 0.388), 3, bevel=0.015)
    # Faceted angular bronze mask face plate + tapered chin (~1.58x monumental scale)
    bm_add_box(bm, (0.0, 0.427, 1.461), (0.234, 0.070, 0.261), 4, bevel=0.024)
    bm_add_box(bm, (0.0, 0.434, 1.303), (0.145, 0.070, 0.107), 4, bevel=0.020)
    # Sharp V-angled Norse Loki brow crest + sly cheekbone ridges + recessed dark-iron eye slits
    for sx in (-1.0, 1.0):
        bm_add_box(bm, (sx * 0.073, 0.468, 1.532), (0.117, 0.057, 0.047), 4, rot=(0.0, sx * -0.26, 0.0), bevel=0.009)
        bm_add_box(bm, (sx * 0.076, 0.459, 1.413), (0.088, 0.051, 0.054), 4, rot=(0.0, sx * 0.20, 0.0), bevel=0.009)
        bm_add_box(bm, (sx * 0.057, 0.456, 1.478), (0.060, 0.035, 0.025), 3, rot=(0.0, sx * -0.22, 0.0))
    # Sharp vertical nasal ridge & helm crown band
    bm_add_box(bm, (0.0, 0.475, 1.456), (0.044, 0.063, 0.166), 4, bevel=0.009)
    bm_add_box(bm, (0.0, 0.443, 1.582), (0.256, 0.066, 0.054), 4, bevel=0.012)
    # Swept sharp tapered curved bronze Loki helm horns clearing the upper iron collar cleanly
    for sx in (-1.0, 1.0):
        h_pts = [
            (sx * 0.082, 0.438, 1.571),
            (sx * 0.186, 0.468, 1.666),
            (sx * 0.208, 0.465, 1.795),
            (sx * 0.146, 0.464, 1.880),
        ]
        bm_add_tube_along_curve(bm, h_pts, [0.044, 0.033, 0.022, 0.008], 6, 4)

    # 5. Shoulder-height side lever housing + cleanly separable articulated pull lever arm (+X)
    # Pivot center: (X=0.580, Y_blender=0.0, Z_blender=1.440) -> Unity (0.580, 1.440, 0.0)
    # Unity runtime lever-split predicate: cx > 0.595 && |cz| < 0.095 && cy > 1.38
    # Housing backing plate (max X = 0.490 << 0.595)
    bm_add_box(bm, (0.425, 0.0, 1.48), (0.13, 0.38, 0.48), 6, bevel=0.018)
    # Twin cheek brackets (|Y_blender| >= 0.111m > 0.095m so zero triangles match |cz| < 0.095)
    for sy in (-0.145, 0.145):
        bm_add_box(bm, (0.555, sy, 1.48), (0.26, 0.068, 0.38), 6, bevel=0.018)
    # Bronze horizontal pivot axle:
    # - Outer pivot caps at exact (0.580, ±0.105..±0.205, 1.440) stay strictly outside |cz| < 0.095
    # - Inner axle bridge spans between cheeks with max X = 0.556 + 0.040*cos(pi/8) = 0.593 < 0.595
    bm_add_cylinder(bm, (0.580, -0.205, 1.440), (0.580, -0.105, 1.440), 0.046, 0.046, 8, 4)
    bm_add_cylinder(bm, (0.580, 0.105, 1.440), (0.580, 0.205, 1.440), 0.046, 0.046, 8, 4)
    bm_add_cylinder(bm, (0.556, -0.120, 1.440), (0.556, 0.120, 1.440), 0.040, 0.040, 8, 4, rot_phase=rot8)

    # Articulated pull lever arm: every triangle satisfies cx > 0.600, |cz| <= 0.068 < 0.095, cy > 1.41
    arm_dir = Vector((math.cos(math.radians(36.0)), 0.0, math.sin(math.radians(36.0))))
    p_piv = Vector((0.614, 0.0, 1.450))
    p_mid = p_piv + arm_dir * 0.46
    p_end = p_piv + arm_dir * 0.72
    bm_add_cylinder(bm, p_piv, p_mid, 0.044, 0.036, 8, 6)
    bm_add_cylinder(bm, p_mid - arm_dir * 0.03, p_mid + arm_dir * 0.015, 0.048, 0.064, 8, 6)
    bm_add_cylinder(bm, p_mid - arm_dir * 0.01, p_end, 0.068, 0.056, 10, 2)
    bm_add_cylinder(bm, p_end, p_end + arm_dir * 0.048, 0.058, 0.036, 10, 6)

    def assign_loki_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            c_ang = math.atan2(poly.center.y, poly.center.x)
            # Align the 8 octagonal flat facets [rot8 + k*pi/4 .. rot8 + (k+1)*pi/4] cleanly onto [k/8 .. (k+1)/8]
            c_shifted = (c_ang - rot8) % (2.0 * math.pi)
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                ang = math.atan2(co.y, co.x)
                da = ang - c_ang
                while da > math.pi:
                    da -= 2.0 * math.pi
                while da < -math.pi:
                    da += 2.0 * math.pi
                u = (c_shifted + da) / (2.0 * math.pi)
                v = clamp01((co.z - 0.82) / 0.26)
                uv_layer.data[li].uv = (u, v)

    def assign_loki_hero_bake_uv(mesh, bake_uv):
        # Dedicate full-width 504x121px bottom strip purely to the 8-facet glowing emerald rune belt!
        for poly in mesh.polygons:
            if poly.material_index == 5:
                c_ang = math.atan2(poly.center.y, poly.center.x)
                # Snap octagon face into its own exact 1/8th sector [0..7] with tiny margin so zero seam wrap!
                sector = int(math.floor((((c_ang - rot8) / (2.0 * math.pi)) % 1.0) * 8.0)) % 8
                s_ang0 = rot8 + sector * (2.0 * math.pi / 8.0)
                su0 = lerp(0.008, 0.992, sector / 8.0) + 0.003
                su1 = lerp(0.008, 0.992, (sector + 1) / 8.0) - 0.003
                for li in poly.loop_indices:
                    co = mesh.vertices[mesh.loops[li].vertex_index].co
                    ang = math.atan2(co.y, co.x)
                    da = (ang - s_ang0) % (2.0 * math.pi)
                    if da > math.pi:
                        da -= 2.0 * math.pi
                    local_u = clamp01(da / (2.0 * math.pi / 8.0))
                    local_v = clamp01((co.z - 0.82) / 0.26)
                    bake_uv.data[li].uv = (lerp(su0, su1, local_u), lerp(0.008, 0.245, local_v))

    hero_packer = {
        "is_hero_face": lambda f: f.material_index == 5,
        "other_rect": (0.008, 0.262, 0.992, 0.992),
        "assign_hero_bake_uv": assign_loki_hero_bake_uv,
    }

    obj = finalize_bmesh_to_object(
        bm,
        "deathrun_loki_pedestal",
        mats,
        detail_uv_assign_fn=assign_loki_uv,
        sharp_angle_deg=42.0,
        hero_uv_packer=hero_packer,
    )
    return obj, dict(cam_azim_deg=36.0, cam_elev_deg=20.0, dist_mult=2.25, ao_floor=0.36)


# =============================================================================
# MODEL 16: midgard_gather_totem (R3 — 512x512 crisp runes, smooth ivory horn, fine filigree, visible straps)
# =============================================================================


def build_midgard_gather_totem():
    """
    R4 AAA midgard_gather_totem:
      - Deeply sculpted interlaced Norse diamond-plait knotwork braided relief panels at top & bottom
        (with 3D chamfered oak panel frame moldings + baked normal/AO cavity depth — NO OOOO donuts!)
      - Dedicated 35% front-face UV region on 512x512 atlas for deeply V-carved warm ember-amber (#FF9C2E) runes
      - Riveted forged-iron bands with crisp metallic sheen & dark iron rivets
      - Downward/diagonal naturally hanging Gjallarhorn with engraved hammered-bronze bell filigree
        and weathered dark-banded ivory-bone texture suspended by dark leather straps from both oak hooks
      - Strictly <= 2,500 triangles, 0 inverted/degenerate faces, buried base skirt Z = -0.35m!
    """
    bm = bmesh.new()
    f_col, f_hgt, f_emi, s_col, s_hgt = make_totem_post_images()
    h_col, h_hgt = make_gjallarhorn_images()
    c_col, c_hgt = make_horn_collar_images()

    m_front = mat_detail_image("TotemFront", f_col, f_hgt, f_emi, roughness=0.78, bump_strength=1.0, emi_strength=3.7, bump_dist=0.044)
    m_side = mat_detail_image("TotemSide", s_col, s_hgt, None, roughness=0.78, bump_strength=0.98, bump_dist=0.042)
    m_oak_arm = mat_dark_oak("TotemArmOak", axis="X", dark="#22160E", mid="#3A2619", hi="#563B26", bump_strength=0.72)
    m_iron = mat_forged_dark_iron(
        "TotemIron",
        dark="#1C2026",
        mid="#363D47",
        hi="#626D7D",
        edge_col="#9AA7BA",
        edge_gain=0.68,
        roughness=0.34,
        preview_metallic=0.90,
    )
    m_leather = mat_dark_leather("TotemLeather")
    m_horn = mat_detail_image("TotemHornIvory", h_col, h_hgt, None, roughness=0.48, bump_strength=0.46)
    m_collar = mat_detail_image("TotemHornCollar", c_col, c_hgt, None, roughness=0.36, bump_strength=0.68)
    m_collar["preview_metallic"] = 0.88
    m_bronze = mat_hammered_bronze("TotemBronze", dark="#563C1A", mid="#9E7438", hi="#D8B064")
    mats = [m_front, m_side, m_oak_arm, m_iron, m_leather, m_horn, m_collar, m_bronze]

    def make_post_ring(z, hw, ch):
        return [
            bm.verts.new(Vector((-hw + ch, hw, z))),
            bm.verts.new(Vector((hw - ch, hw, z))),
            bm.verts.new(Vector((hw, hw - ch, z))),
            bm.verts.new(Vector((hw, -hw + ch, z))),
            bm.verts.new(Vector((hw - ch, -hw, z))),
            bm.verts.new(Vector((-hw + ch, -hw, z))),
            bm.verts.new(Vector((-hw, -hw + ch, z))),
            bm.verts.new(Vector((-hw, hw - ch, z))),
        ]

    z_rings = [
        (-0.35, 0.245, 0.022),
        (0.36, 0.240, 0.022),
        (0.66, 0.240, 0.022),
        (2.37, 0.240, 0.022),
        (2.68, 0.240, 0.022),
        (2.74, 0.240, 0.022),
        (2.90, 0.175, 0.018),
    ]
    p_rings = [make_post_ring(z, hw, ch) for z, hw, ch in z_rings]

    for r_idx in range(len(p_rings) - 1):
        ra = p_rings[r_idx]
        rb = p_rings[r_idx + 1]
        for i in range(8):
            ni = (i + 1) % 8
            f = bm.faces.new((ra[ni], ra[i], rb[i], rb[ni]))
            f.material_index = 0 if (i == 0 and r_idx < 5) else 1

    ft = bm.faces.new(list(reversed(p_rings[-1])))
    ft.material_index = 1
    fb = bm.faces.new(p_rings[0])
    fb.material_index = 1

    # 3D sculpted chamfered oak relief trim ledges framing top & bottom Norse knotwork braided panels
    for tz in (0.37, 0.65, 2.38, 2.66):
        bm_add_box(bm, (0.0, 0.0, tz), (0.498, 0.498, 0.028), 2, bevel=0.006)

    # 2. Four thickened (+35%+ relief depth!) riveted forged-iron reinforcing collars with burnished rim catchlights
    band_zs = (0.30, 0.74, 1.87, 2.31)
    hw_band = 0.262
    for bz in band_zs:
        bm_add_box(bm, (0.0, 0.0, bz), (hw_band * 2.0, hw_band * 2.0, 0.088), 3, bevel=0.013)
        for rx in (-0.15, 0.0, 0.15):
            bm_add_rivet(bm, (rx, hw_band + 0.001, bz), (0.0, 1.0, 0.0), 0.022, 0.023, 3)
            bm_add_rivet(bm, (rx, -(hw_band + 0.001), bz), (0.0, -1.0, 0.0), 0.022, 0.023, 3)
        for ry in (-0.12, 0.12):
            bm_add_rivet(bm, (hw_band + 0.001, ry, bz), (1.0, 0.0, 0.0), 0.022, 0.023, 3)
            bm_add_rivet(bm, (-(hw_band + 0.001), ry, bz), (-1.0, 0.0, 0.0), 0.022, 0.023, 3)

    # 3. Two thick curved weathered-oak side bracket hooks (±X) angled upward (~42 deg)
    for sx in (-1.0, 1.0):
        arm_pts = [
            (sx * 0.21, 0.0, 2.04),
            (sx * 0.34, 0.0, 2.09),
            (sx * 0.48, 0.0, 2.24),
            (sx * 0.62, 0.0, 2.44),
        ]
        bm_add_tube_along_curve(
            bm,
            arm_pts,
            [0.088, 0.080, 0.074, 0.064],
            4,
            2,
            cap_start=True,
            cap_end=True,
            aspect_xy=(0.95, 1.05),
            rot_phase=math.pi * 0.25,
        )
        bm_add_box(bm, (sx * 0.27, 0.0, 1.97), (0.09, 0.11, 0.11), 2, rot=(0.0, sx * -0.45, 0.0))

    # 4. Hero Gjallarhorn shifted +0.11m forward (+Y = +Z_unity) & draped cleanly inside the open gap
    #    between Rune 4 (Z >= 1.24m) and Rune 5 (Z <= 0.94m) so it NEVER clips across the 4th glowing rune!
    h_p0 = Vector((0.50, 0.57, 1.07))
    h_p1 = Vector((0.15, 0.55, 0.95))
    h_p2 = Vector((-0.26, 0.52, 1.13))
    h_p3 = Vector((-0.56, 0.48, 1.50))

    h_steps = 12
    h_segs = 10
    horn_pts = []
    horn_rads = []
    for i in range(h_steps + 1):
        t = i / h_steps
        horn_pts.append(eval_cubic_bezier(h_p0, h_p1, h_p2, h_p3, t))
        r = lerp(0.145, 0.028, t ** 0.88)
        if t < 0.08:
            r += 0.012 * (1.0 - t / 0.08)
        horn_rads.append(r)

    # Zone A (0..3): Engraved hammered-bronze filigree bell collar (material 6)
    # Zone B (3..10): Weathered dark-banded ivory-bone horn body (material 5)
    # Zone C (10..12): Burnished bronze mouthpiece ferrule (material 7)
    bm_add_tube_along_curve(bm, horn_pts[0:4], horn_rads[0:4], h_segs, 6, cap_start=False, cap_end=False)
    bm_add_tube_along_curve(bm, horn_pts[3:11], horn_rads[3:11], h_segs, 5, cap_start=False, cap_end=False)
    bm_add_tube_along_curve(bm, horn_pts[10:13], horn_rads[10:13], h_segs, 7, cap_start=False, cap_end=True)

    # Hollow concave bell opening on +X mouth
    bell_tang = (horn_pts[1] - horn_pts[0]).normalized()
    bm_add_tube_along_curve(
        bm,
        [horn_pts[0], horn_pts[0] + bell_tang * 0.03, horn_pts[0] + bell_tang * 0.15],
        [horn_rads[0], horn_rads[0] * 0.84, horn_rads[0] * 0.45],
        h_segs,
        7,
        cap_start=False,
        cap_end=True,
    )

    tip_tang = (horn_pts[-1] - horn_pts[-2]).normalized()
    bm_add_tube_along_curve(
        bm,
        [horn_pts[-1] - tip_tang * 0.015, horn_pts[-1] + tip_tang * 0.025],
        [0.036, 0.042],
        8,
        7,
        cap_start=True,
        cap_end=True,
    )

    # Raised hammered-bronze filigree molding rings & 2 bronze strap suspension collars
    strap_anchors = []
    for idx_c, mat_c, half_w in ((0, 7, 0.022), (3, 7, 0.026), (9, 7, 0.024)):
        c_p = horn_pts[idx_c]
        t_c = (horn_pts[min(h_steps, idx_c + 1)] - horn_pts[max(0, idx_c - 1)]).normalized()
        r_c = horn_rads[idx_c] * 1.10
        bm_add_tube_along_curve(
            bm,
            [c_p - t_c * half_w, c_p + t_c * half_w],
            [r_c, r_c],
            h_segs,
            mat_c,
            cap_start=True,
            cap_end=True,
        )
        if idx_c in (3, 9):
            lug_p = c_p + Vector((0.0, 0.0, r_c + 0.018))
            bm_add_box(bm, lug_p, (0.046, 0.048, 0.052), 7)
            strap_anchors.append(lug_p + Vector((0.0, 0.0, 0.015)))

    # 5. Sculpted dark leather suspension straps looping snugly over BOTH diagonal oak hooks
    #    and hanging naturally down to the diagonal Gjallarhorn bronze lugs!
    strap_specs = [
        (1.0, Vector((0.43, 0.0, 2.20)), Vector((0.68, 0.0, 0.73)).normalized(), strap_anchors[0]),
        (-1.0, Vector((-0.43, 0.0, 2.20)), Vector((-0.68, 0.0, 0.73)).normalized(), strap_anchors[1]),
    ]
    for sx, arm_c, arm_dir, lug_top in strap_specs:
        arm_up = Vector((-sx * arm_dir.z, 0.0, sx * arm_dir.x))
        if arm_up.z < 0.0:
            arm_up = -arm_up
        arm_y = Vector((0.0, 1.0, 0.0))

        loop_pts = []
        for s in range(9):
            ang = (2.0 * math.pi * s) / 8.0
            p_loop = arm_c + arm_y * (math.cos(ang) * 0.105) + arm_up * (math.sin(ang) * 0.108)
            loop_pts.append(p_loop)
        bm_add_tube_along_curve(bm, loop_pts, 0.028, 4, 4, aspect_xy=(1.55, 0.65), cap_start=False, cap_end=False)

        drop_start = arm_c + arm_y * 0.088 + arm_up * 0.055
        drop_pts = [
            drop_start,
            Vector((lerp(drop_start.x, lug_top.x, 0.25), lerp(drop_start.y, lug_top.y, 0.44), lerp(drop_start.z, lug_top.z, 0.28))),
            Vector((lerp(drop_start.x, lug_top.x, 0.65), lerp(drop_start.y, lug_top.y, 0.84), lerp(drop_start.z, lug_top.z, 0.68))),
            lug_top + Vector((0.0, 0.0, -0.015)),
        ]
        bm_add_tube_along_curve(bm, drop_pts, [0.030, 0.029, 0.028, 0.025], 4, 4, aspect_xy=(1.65, 0.56))
        bm_add_box(bm, lug_top + Vector((0.0, 0.016, 0.058)), (0.048, 0.036, 0.044), 7, bevel=0.005)

    def _horn_center_at_x(x_val):
        t_est = clamp01((h_p0.x - x_val) / max(1e-4, h_p0.x - h_p3.x))
        return eval_cubic_bezier(h_p0, h_p1, h_p2, h_p3, t_est)

    def assign_totem_detail_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            mi = poly.material_index
            n = poly.normal
            if mi == 0:
                for li in poly.loop_indices:
                    co = mesh.vertices[mesh.loops[li].vertex_index].co
                    u = 1.0 - clamp01((co.x + 0.24) / 0.48)
                    v = clamp01((co.z - (-0.35)) / 3.25)
                    uv_layer.data[li].uv = (u, v)
            elif mi == 1:
                for li in poly.loop_indices:
                    co = mesh.vertices[mesh.loops[li].vertex_index].co
                    if abs(n.x) >= abs(n.y):
                        u = clamp01((co.y + 0.24) / 0.48)
                    else:
                        u = clamp01((co.x + 0.24) / 0.48)
                    v = clamp01((co.z - (-0.35)) / 3.25)
                    uv_layer.data[li].uv = (u, v)
            elif mi in (5, 6):
                hc_poly = _horn_center_at_x(poly.center.x)
                c_ang = math.atan2(poly.center.z - hc_poly.z, poly.center.y - hc_poly.y)
                for li in poly.loop_indices:
                    co = mesh.vertices[mesh.loops[li].vertex_index].co
                    hc_v = _horn_center_at_x(co.x)
                    ang = math.atan2(co.z - hc_v.z, co.y - hc_v.y)
                    da = ang - c_ang
                    while da > math.pi:
                        da -= 2.0 * math.pi
                    while da < -math.pi:
                        da += 2.0 * math.pi
                    v = ((c_ang + da) / (2.0 * math.pi)) + 0.5
                    if mi == 6:
                        u = clamp01((h_p0.x - co.x) / 0.28)
                    else:
                        u = clamp01((0.26 - co.x) / 0.78)
                    uv_layer.data[li].uv = (u, v)

    def assign_totem_hero_bake_uv(mesh, bake_uv):
        # Dedicate generous 35.1% (183x504px) of 512x512 atlas purely to the front oak rune face!
        detail_uv = mesh.uv_layers["DetailUV"].data
        for poly in mesh.polygons:
            if poly.material_index == 0:
                for li in poly.loop_indices:
                    du, dv = detail_uv[li].uv.x, detail_uv[li].uv.y
                    bake_uv.data[li].uv = (lerp(0.008, 0.365, du), lerp(0.008, 0.992, dv))

    hero_packer = {
        "is_hero_face": lambda f: f.material_index == 0,
        "other_rect": (0.382, 0.008, 0.992, 0.992),
        "assign_hero_bake_uv": assign_totem_hero_bake_uv,
    }

    obj = finalize_bmesh_to_object(
        bm,
        "midgard_gather_totem",
        mats,
        detail_uv_assign_fn=assign_totem_detail_uv,
        sharp_angle_deg=44.0,
        hero_uv_packer=hero_packer,
    )
    return obj, dict(cam_azim_deg=26.0, cam_elev_deg=14.0, dist_mult=2.25, ao_floor=0.34)


# =============================================================================
# Registry & Main Pipeline
# =============================================================================


MODEL_BUILDERS = {
    "ttt_blood_oath_stone": build_ttt_blood_oath_stone,
    "ttt_iron_torch_brazier": build_ttt_iron_torch_brazier,
    "flood_viking_barge_hull": build_flood_viking_barge_hull,
    "flood_dragon_prow": build_flood_dragon_prow,
    "flood_viking_square_sail": build_flood_viking_square_sail,
    "flood_barrel_pontoon_cluster": build_flood_barrel_pontoon_cluster,
    "flood_painted_gunwale_shield": build_flood_painted_gunwale_shield,
    "flood_deck_ballista": build_flood_deck_ballista,
    "deathrun_glacier_floe_tile": lambda: build_glacier_floe_variant("deathrun_glacier_floe_tile"),
    "deathrun_glacier_floe_02": lambda: build_glacier_floe_variant("deathrun_glacier_floe_02"),
    "deathrun_glacier_floe_03": lambda: build_glacier_floe_variant("deathrun_glacier_floe_03"),
    "deathrun_glacier_floe_04": lambda: build_glacier_floe_variant("deathrun_glacier_floe_04"),
    "deathrun_glacier_floe_05": lambda: build_glacier_floe_variant("deathrun_glacier_floe_05"),
    "deathrun_frost_obelisk": build_deathrun_frost_obelisk,
    "deathrun_loki_pedestal": build_deathrun_loki_pedestal,
    "midgard_gather_totem": build_midgard_gather_totem,
}


def update_manifest(updated_entries):
    """Merge our crafted model entries into manifest.json while strictly preserving untouched models."""
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    else:
        manifest = {
            "generator": "scripts/blender-craft-models.py",
            "coordinate_system": "Unity Left-Handed (+X Right, +Y Up, +Z Front/Forward, meters, Y=0 ground)",
            "winding": "Clockwise viewed from outside in Unity LH space; algebraic cross(v1-v0, v2-v0) points outward along vn",
            "normal_encoding": "Unity Desktop DXT5nm (R=255, G=ny, B=255, A=nx)",
            "texture_size": TEX_SIZE,
            "models": {},
        }
    models_dict = manifest.setdefault("models", {})
    for model_id, entry in updated_entries.items():
        models_dict[model_id] = entry
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser(description="Blender bpy Valheim 1.0 Hero Model Crafter")
    p.add_argument("--models", type=str, default="", help="Comma-separated subset of model IDs to build")
    p.add_argument("--skip-preview", action="store_true", help="Skip 640x480 preview render")
    return p.parse_args(argv)


def main():
    args = parse_args()
    if args.models:
        target_ids = [m.strip() for m in args.models.split(",") if m.strip()]
        for tid in target_ids:
            assert tid in MODEL_BUILDERS, f"Unknown model ID: {tid}"
    else:
        target_ids = list(MODEL_BUILDERS.keys())

    t_all = time.time()
    updated_entries = {}
    print(f"[blender-craft] Building {len(target_ids)} models via Blender {bpy.app.version_string}...")

    for model_id in target_ids:
        t0 = time.time()
        clear_scene()

        obj, cam_opts = MODEL_BUILDERS[model_id]()
        ao_floor = cam_opts.pop("ao_floor", 0.36)
        out_dir = MODELS_OUT_DIR / model_id
        out_dir.mkdir(parents=True, exist_ok=True)
        obj_path = out_dir / f"{model_id}.obj"
        preview_path = PREVIEW_OUT_DIR / f"preview_{model_id}.png"

        # 1. Bake Cycles AO + Diffuse + DXT5nm Normal + Emission (512x512 for hero models, 256x256 default)
        tex_size = HERO_TEX_SIZE if model_id in HERO_MODEL_IDS else TEX_SIZE
        tex_info = bake_cycles_textures(obj, model_id, out_dir, ao_floor=ao_floor, tex_size=tex_size)

        # 2. Export & mathematically audit Unity LH .obj
        mesh_stats = export_unity_lh_obj_and_audit(obj, model_id, obj_path)

        # 3. Render 640x480 Cycles 3/4 turnaround preview PNG
        if not args.skip_preview:
            render_cycles_preview(obj, preview_path, **cam_opts)

        dt = time.time() - t0
        entry = {
            "generator": "scripts/blender-craft-models.py",
            "texture_size": tex_size,
            "unique_vertices": mesh_stats["unique_vertices"],
            "unique_uvs": mesh_stats["unique_uvs"],
            "unique_normals": mesh_stats["unique_normals"],
            "triangles": mesh_stats["triangles"],
            "bounds_min": mesh_stats["bounds_min"],
            "bounds_max": mesh_stats["bounds_max"],
            "dimensions_m": mesh_stats["dimensions_m"],
            "signed_volume_m3": mesh_stats["signed_volume_m3"],
            "inverted_faces": mesh_stats["inverted_faces"],
            "degenerate_faces": mesh_stats["degenerate_faces"],
            "emissive_texels": tex_info["emissive_texels"],
            "files": {
                "obj": f"assets/custom-models/{model_id}/{model_id}.obj",
                "albedo": f"assets/custom-models/{model_id}/{model_id}_albedo.png",
                "normal": f"assets/custom-models/{model_id}/{model_id}_normal.png",
                "emission": f"assets/custom-models/{model_id}/{model_id}_emission.png",
                "preview": str(preview_path),
            },
        }
        updated_entries[model_id] = entry
        dims = mesh_stats["dimensions_m"]
        print(
            f"[OK] {model_id:30s} | {tex_size}px | tris={mesh_stats['triangles']:4d} | "
            f"dims=({dims[0]:.2f}x{dims[1]:.2f}x{dims[2]:.2f}m) | "
            f"inv={mesh_stats['inverted_faces']} deg={mesh_stats['degenerate_faces']} | "
            f"emis_px={tex_info['emissive_texels']:5d} | {dt:.1f}s"
        )

    update_manifest(updated_entries)
    print(f"[blender-craft] Completed {len(target_ids)} models in {time.time() - t_all:.1f}s. Manifest updated.")


if __name__ == "__main__":
    main()
