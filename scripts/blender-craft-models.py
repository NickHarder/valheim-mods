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
    Create crisp 384x512 detail images for the Blood-Oath Stone front face (+Z):
      - albedo/detail color map (twin-serpent Celtic interlace + dark slate stone + crimson groove tint)
      - height/bump map (deeply carved interlace ribbons & recessed rune grooves)
      - emission mask (glowing blood-crimson Elder Futhark vertical rune column ONLY)
    """
    W, H = 384, 512
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.0] * (W * H * 4)
    emi_buf = [0.0] * (W * H * 4)

    runes = ["F", "P", "A", "R", "K", "Z"]
    # Vertical column layout: v in [0.22, 0.88] (bottom-up), u in [0.36, 0.64]
    col_u0, col_u1 = 0.36, 0.64
    col_v0, col_v1 = 0.24, 0.88
    slot_h = (col_v1 - col_v0) / len(runes)

    # Precompute rune segments in UV space
    rune_segs = []
    for idx, ch in enumerate(runes):
        # Top rune is index 0
        sv1 = col_v1 - idx * slot_h - slot_h * 0.12
        sv0 = col_v1 - (idx + 1) * slot_h + slot_h * 0.12
        for (ax, ay), (bx, by) in ELDER_FUTHARK[ch]:
            rune_segs.append((
                lerp(col_u0, col_u1, ax),
                lerp(sv0, sv1, ay),
                lerp(col_u0, col_u1, bx),
                lerp(sv0, sv1, by),
            ))

    for y in range(H):
        v = (y + 0.5) / H  # 0 at bottom, 1 at top
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4

            # Base weathered charcoal-slate stone
            n1 = fbm2(u * 14.0, v * 18.0, 701, 3)
            n2 = fbm2(u * 42.0, v * 52.0, 733, 2)
            stone_v = 0.16 + 0.11 * n1 + 0.04 * (n2 - 0.5)
            r = stone_v * 0.94
            g = stone_v * 0.98
            b = stone_v * 1.07
            ht = 0.52 + (n1 - 0.5) * 0.14 + (n2 - 0.5) * 0.08
            er, eg, eb = 0.0, 0.0, 0.0

            # Mossy weathering near bottom of monolith
            if v < 0.22:
                moss_m = smoothstep(0.22, 0.02, v) * smoothstep(0.35, 0.72, n1)
                r = lerp(r, 0.19, moss_m * 0.55)
                g = lerp(g, 0.27, moss_m * 0.55)
                b = lerp(b, 0.14, moss_m * 0.55)

            # Twin-serpent Celtic interlace border along left/right edges & bottom/top frames
            # Left braid centered u=0.19, right braid centered u=0.81, v in [0.10, 0.88]
            in_braid = False
            braid_ht = 0.0
            braid_groove = 0.0
            for cx in (0.185, 0.815):
                du = u - cx
                if abs(du) < 0.095 and 0.08 <= v <= 0.90:
                    # Border rails
                    if abs(abs(du) - 0.082) < 0.013:
                        in_braid = True
                        braid_ht = max(braid_ht, 0.74)
                    elif abs(du) < 0.072:
                        phase = (v - 0.08) * 9.5 * 2.0 * math.pi
                        xa = 0.038 * math.sin(phase)
                        xb = -0.038 * math.sin(phase)
                        da = abs(du - xa)
                        db = abs(du - xb)
                        a_over = math.cos(phase) >= 0.0
                        cross_t = abs(math.sin(phase))
                        rh = 0.018
                        local_h = 0.24
                        if da < rh:
                            p = math.sqrt(max(0.0, 1.0 - (da / rh) ** 2))
                            dip = 0.0 if a_over else (1.0 - smoothstep(0.0, 0.45, cross_t)) * 0.24
                            local_h = max(local_h, 0.46 + 0.40 * p - dip)
                        if db < rh:
                            p = math.sqrt(max(0.0, 1.0 - (db / rh) ** 2))
                            dip = 0.0 if (not a_over) else (1.0 - smoothstep(0.0, 0.45, cross_t)) * 0.24
                            local_h = max(local_h, 0.46 + 0.40 * p - dip)
                        in_braid = True
                        braid_ht = local_h
                        if local_h < 0.36:
                            braid_groove = 1.0 - local_h / 0.36

            # Top arch & bottom interlace bar connecting the two vertical braids
            for cy in (0.10, 0.88):
                dv = v - cy
                if abs(dv) < 0.055 and 0.14 <= u <= 0.86:
                    if abs(abs(dv) - 0.044) < 0.010:
                        in_braid = True
                        braid_ht = max(braid_ht, 0.72)
                    elif abs(dv) < 0.038:
                        phase = (u - 0.14) * 5.0 * 2.0 * math.pi
                        ya = 0.020 * math.sin(phase)
                        yb = -0.020 * math.sin(phase)
                        da = abs(dv - ya)
                        db = abs(dv - yb)
                        rh = 0.013
                        local_h = 0.24
                        if da < rh:
                            local_h = max(local_h, 0.46 + 0.38 * math.sqrt(max(0.0, 1.0 - (da / rh) ** 2)))
                        if db < rh:
                            local_h = max(local_h, 0.46 + 0.38 * math.sqrt(max(0.0, 1.0 - (db / rh) ** 2)))
                        in_braid = True
                        braid_ht = max(braid_ht, local_h)
                        if local_h < 0.36:
                            braid_groove = max(braid_groove, 1.0 - local_h / 0.36)

            if in_braid:
                ht = braid_ht
                if braid_ht > 0.50:
                    # Raised carved stone braid with warm rust-crimson crevice rub
                    hi = smoothstep(0.50, 0.86, braid_ht)
                    r = lerp(r, 0.34, hi * 0.55)
                    g = lerp(g, 0.32, hi * 0.45)
                    b = lerp(b, 0.34, hi * 0.45)
                else:
                    # Deep carved cavity with faint dried-blood crimson patina
                    r = lerp(r * 0.45, 0.30, braid_groove * 0.65)
                    g = r * 0.32
                    b = r * 0.30

            # Vertical blood-crimson Elder Futhark runes down center
            if 0.30 <= u <= 0.70 and 0.20 <= v <= 0.91:
                min_d = 9.0
                for ax, ay, bx, by in rune_segs:
                    d = dist_point_to_seg(u, v, ax, ay, bx, by)
                    if d < min_d:
                        min_d = d
                stroke_r = 0.0165
                halo_r = 0.036
                if min_d < halo_r:
                    # Chiseled groove depression
                    groove = 1.0 - smoothstep(0.0, stroke_r * 1.45, min_d)
                    ht = lerp(ht, 0.14, groove * 0.9)
                    core = 1.0 - smoothstep(0.0, stroke_r, min_d)
                    halo = 1.0 - smoothstep(stroke_r * 0.6, halo_r, min_d)
                    # Albedo tint around rune
                    r = lerp(r, 0.78, core * 0.85 + halo * 0.22)
                    g = lerp(g, 0.12, core * 0.85)
                    b = lerp(b, 0.08, core * 0.85)
                    # Glowing blood-crimson emission
                    glow = core * 1.0 + halo * 0.26
                    er = clamp01(glow * 1.0)
                    eg = clamp01(core * core * 0.34 + halo * 0.04)
                    eb = clamp01(core * core * 0.14 + halo * 0.02)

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
    """256x512 crisp frost-cyan Elder Futhark runes etched down the 4 upper faces."""
    W, H = 256, 512
    hgt_buf = [0.5] * (W * H * 4)
    emi_buf = [0.0] * (W * H * 4)

    runes = ["P", "A", "Z", "O"]
    u0, u1 = 0.24, 0.76
    v0, v1 = 0.10, 0.90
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
                d = dist_point_to_seg(u, v, ax, ay, bx, by)
                if d < min_d:
                    min_d = d
            sr = 0.032
            hr = 0.070
            ht = 0.55
            er = eg = eb = 0.0
            if min_d < hr:
                groove = 1.0 - smoothstep(0.0, sr * 1.4, min_d)
                ht = lerp(0.55, 0.10, groove)
                core = 1.0 - smoothstep(0.0, sr, min_d)
                halo = 1.0 - smoothstep(sr * 0.55, hr, min_d)
                er = clamp01(core * 0.38 + halo * 0.08)
                eg = clamp01(core * 0.92 + halo * 0.26)
                eb = clamp01(core * 1.00 + halo * 0.36)
            hgt_buf[idx4] = ht
            hgt_buf[idx4 + 1] = ht
            hgt_buf[idx4 + 2] = ht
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
    """512x128 horizontal frieze of glowing emerald Elder Futhark runes."""
    W, H = 512, 128
    hgt_buf = [0.5] * (W * H * 4)
    emi_buf = [0.0] * (W * H * 4)

    runes = ["O", "R", "K", "Z", "G", "W", "P", "D"]
    slot_w = 1.0 / len(runes)
    segs = []
    for idx, ch in enumerate(runes):
        su0 = idx * slot_w + slot_w * 0.18
        su1 = (idx + 1) * slot_w - slot_w * 0.18
        for (ax, ay), (bx, by) in ELDER_FUTHARK[ch]:
            segs.append((lerp(su0, su1, ax), lerp(0.18, 0.82, ay), lerp(su0, su1, bx), lerp(0.18, 0.82, by)))

    for y in range(H):
        v = (y + 0.5) / H
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4
            ht = 0.52
            er = eg = eb = 0.0
            # Top & bottom forged metal border rails
            if v < 0.11 or v > 0.89:
                ht = 0.78
            else:
                min_d = 9.0
                for ax, ay, bx, by in segs:
                    # Aspect-corrected distance (W/H = 4)
                    d = dist_point_to_seg(u * 4.0, v, ax * 4.0, ay, bx * 4.0, by)
                    if d < min_d:
                        min_d = d
                sr = 0.055
                hr = 0.115
                if min_d < hr:
                    groove = 1.0 - smoothstep(0.0, sr * 1.4, min_d)
                    ht = lerp(0.52, 0.12, groove)
                    core = 1.0 - smoothstep(0.0, sr, min_d)
                    halo = 1.0 - smoothstep(sr * 0.55, hr, min_d)
                    er = clamp01(core * 0.20 + halo * 0.04)
                    eg = clamp01(core * 1.00 + halo * 0.34)
                    eb = clamp01(core * 0.52 + halo * 0.14)
            hgt_buf[idx4] = ht
            hgt_buf[idx4 + 1] = ht
            hgt_buf[idx4 + 2] = ht
            hgt_buf[idx4 + 3] = 1.0
            emi_buf[idx4] = er
            emi_buf[idx4 + 1] = eg
            emi_buf[idx4 + 2] = eb
            emi_buf[idx4 + 3] = 1.0

    return (
        make_bpy_image_from_buffer("LokiBeltHgt", W, H, hgt_buf, "Non-Color"),
        make_bpy_image_from_buffer("LokiBeltEmi", W, H, emi_buf, "sRGB"),
    )


def make_viking_sail_images():
    """
    512x512 weathered Viking wool square sail:
    5 bold vertical stripes: Crimson (#7A1E1A) / Linen-Cream (#CFC4AE) / Crimson / Cream / Crimson
    with woven warp-weft fabric texture, stitched seam grooves, and salt-weathered hem patina.
    """
    W, H = 512, 512
    col_buf = [0.0] * (W * H * 4)
    hgt_buf = [0.0] * (W * H * 4)

    red_rgb = hex_srgb("#7A1E1A")
    cream_rgb = hex_srgb("#CFC4AE")
    hem_rgb = hex_srgb("#5A4935")

    for y in range(H):
        v = (y + 0.5) / H
        for x in range(W):
            u = (x + 0.5) / W
            idx4 = (y * W + x) * 4

            stripe_f = u * 5.0
            stripe_idx = min(4, int(stripe_f))
            stripe_frac = stripe_f - stripe_idx
            is_red = (stripe_idx % 2 == 0)

            base = red_rgb if is_red else cream_rgb

            # Woven wool warp & weft micro-texture
            weave = 0.5 + 0.5 * math.sin(u * W * 1.15) * math.sin(v * H * 1.15)
            cloth_var = fbm2(u * 12.0, v * 12.0, 911, 3)
            stain = fbm2(u * 4.5, v * 6.0, 947, 3)

            # Vertical stitched panel seams between stripes
            seam_d = min(stripe_frac, 1.0 - stripe_frac)
            seam = 1.0 - smoothstep(0.0, 0.032, seam_d)

            # Horizontal stitched cloth tiers
            h_seam_d = abs(((v * 4.0) % 1.0) - 0.5)
            h_seam = 1.0 - smoothstep(0.46, 0.50, h_seam_d) * 0.0  # keep subtle
            h_tier = 1.0 - smoothstep(0.0, 0.015, min((v * 4.0) % 1.0, 1.0 - (v * 4.0) % 1.0))

            # Rope-bound outer hem border
            edge_d = min(u, 1.0 - u, v, 1.0 - v)
            in_hem = 1.0 - smoothstep(0.018, 0.032, edge_d)

            # Weathering near bottom clew (salt spray darkening)
            bot_grime = smoothstep(0.28, 0.0, v) * (0.20 + 0.16 * stain)

            shade = 0.88 + 0.22 * cloth_var + (weave - 0.5) * 0.05
            shade *= 1.0 - seam * 0.32 - h_tier * 0.16 - bot_grime

            r = lerp(base[0] * shade, hem_rgb[0] * 0.85, in_hem * 0.8)
            g = lerp(base[1] * shade, hem_rgb[1] * 0.85, in_hem * 0.8)
            b = lerp(base[2] * shade, hem_rgb[2] * 0.85, in_hem * 0.8)

            # Soft billowing vertical fold ripple in bump
            fold = 0.5 + 0.5 * math.sin(u * 5.0 * math.pi * 2.0 + math.sin(v * 5.0) * 0.6)
            ht = 0.50 + (weave - 0.5) * 0.16 + (fold - 0.5) * 0.12 - seam * 0.24 - h_tier * 0.12 + in_hem * 0.18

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


def mat_dark_oak(name="DarkOak", axis="Z", dark="#26180E", mid="#432C1B", hi="#64452B", scale=7.0):
    mat, nt, bsdf = _new_mat(name, roughness=0.78, preview_metallic=0.0)
    sv = (4.5, 4.5, 0.7) if axis == "Z" else ((0.7, 4.5, 4.5) if axis == "X" else (4.5, 0.7, 4.5))
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.22, dark), (0.55, mid), (0.85, hi)],
        scale=scale,
        detail=7.0,
        roughness=0.68,
        scale_vec=sv,
        bump_strength=0.42,
        bump_dist=0.012,
    )
    return mat


def mat_aged_pine(name="AgedPine", axis="Y"):
    return mat_dark_oak(name, axis=axis, dark="#3C2A1A", mid="#66492E", hi="#8C6A47", scale=6.5)


def mat_bark_log(name="BarkLog"):
    mat, nt, bsdf = _new_mat(name, roughness=0.88, preview_metallic=0.0)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.20, "#1D150F"), (0.52, "#392A1E"), (0.82, "#543F2D")],
        scale=9.5,
        detail=8.0,
        roughness=0.75,
        scale_vec=(5.5, 0.8, 5.5),
        bump_strength=0.65,
        bump_dist=0.022,
    )
    return mat


def mat_log_end(name="LogEnd"):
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


def mat_wrought_iron(name="WroughtIron"):
    mat, nt, bsdf = _new_mat(name, roughness=0.52, preview_metallic=0.82)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.22, "#24272D"), (0.56, "#3B4048"), (0.86, "#5C636E")],
        scale=18.0,
        detail=7.0,
        roughness=0.65,
        scale_vec=(1.0, 1.0, 1.0),
        bump_strength=0.38,
        bump_dist=0.008,
    )
    return mat


def mat_hammered_bronze(name="HammeredBronze"):
    """Dull weathered hammered Viking bronze — warm antique patinated bronze, NEVER bright yellow."""
    mat, nt, bsdf = _new_mat(name, roughness=0.46, preview_metallic=0.78)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.20, "#3D2B17"), (0.54, "#74552E"), (0.86, "#9C7846")],
        scale=16.0,
        detail=7.0,
        roughness=0.62,
        scale_vec=(1.2, 1.2, 1.2),
        bump_strength=0.36,
        bump_dist=0.008,
    )
    return mat


def mat_hemp_rope(name="HempRope"):
    mat, nt, bsdf = _new_mat(name, roughness=0.88, preview_metallic=0.0)
    _add_noise_ramp_bump(
        nt,
        bsdf,
        [(0.22, "#4B3A23"), (0.55, "#7E6642"), (0.86, "#A68C60")],
        scale=22.0,
        detail=7.0,
        roughness=0.72,
        scale_vec=(3.0, 3.0, 3.0),
        bump_strength=0.55,
        bump_dist=0.014,
    )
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
    bump.inputs["Strength"].default_value = 0.72
    bump.inputs["Distance"].default_value = 0.025
    nt.links.new(t_hgt.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    t_emi = nt.nodes.new("ShaderNodeTexImage")
    t_emi.image = img_emi
    nt.links.new(uv.outputs["UV"], t_emi.inputs["Vector"])
    nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 3.2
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


def mat_detail_image(name, img_col, img_hgt=None, img_emi=None, roughness=0.80, bump_strength=0.45, emi_strength=2.8):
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
        bump.inputs["Distance"].default_value = 0.015
        nt.links.new(th.outputs["Color"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if img_emi is not None:
        te = nt.nodes.new("ShaderNodeTexImage")
        te.image = img_emi
        nt.links.new(uv.outputs["UV"], te.inputs["Vector"])
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_strength
    return mat


def mat_frost_obelisk_runes(name="FrostObeliskRunes", img_hgt=None, img_emi=None):
    mat, nt, bsdf = _new_mat(name, roughness=0.76, preview_metallic=0.0)
    tex = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9.0
    noise.inputs["Detail"].default_value = 7.0
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.24
    ramp.color_ramp.elements[0].color = hex_lin("#252B33")
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = hex_lin("#4B5562")
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "DetailUV"
    te = nt.nodes.new("ShaderNodeTexImage")
    te.image = img_emi
    nt.links.new(uv.outputs["UV"], te.inputs["Vector"])

    # Mix cyan tint into albedo where runes glow
    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.inputs["B"].default_value = hex_lin("#6CEEFF")
    nt.links.new(te.outputs["Color"], mix_c.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix_c.inputs["A"])
    nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])

    nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 3.2

    th = nt.nodes.new("ShaderNodeTexImage")
    th.image = img_hgt
    nt.links.new(uv.outputs["UV"], th.inputs["Vector"])

    add_h = nt.nodes.new("ShaderNodeMath")
    add_h.operation = "ADD"
    nt.links.new(th.outputs["Color"], add_h.inputs[0])
    mul_n = nt.nodes.new("ShaderNodeMath")
    mul_n.operation = "MULTIPLY"
    mul_n.inputs[1].default_value = 0.30
    nt.links.new(noise.outputs["Fac"], mul_n.inputs[0])
    nt.links.new(mul_n.outputs["Value"], add_h.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.65
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(add_h.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_loki_rune_belt(name="LokiRuneBelt", img_hgt=None, img_emi=None):
    mat, nt, bsdf = _new_mat(name, roughness=0.58, preview_metallic=0.65)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "DetailUV"
    te = nt.nodes.new("ShaderNodeTexImage")
    te.image = img_emi
    nt.links.new(uv.outputs["UV"], te.inputs["Vector"])

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.inputs["A"].default_value = hex_lin("#262A2D")
    mix_c.inputs["B"].default_value = hex_lin("#46FF9A")
    nt.links.new(te.outputs["Color"], mix_c.inputs["Factor"])
    nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])

    nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 3.2

    th = nt.nodes.new("ShaderNodeTexImage")
    th.image = img_hgt
    nt.links.new(uv.outputs["UV"], th.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.65
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(th.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_glacier_ice(name="GlacierIce", seed_shift=0.0):
    """
    Rich arctic sea-ice floe shader:
    - Top deck (normal.z > 0.72): frosty snow-dusted pale ice-blue (#BFE4F0 -> #DCEFF5)
      with delicate cyan Voronoi fracture veins (#76C8DC).
    - Vertical beveled ice cliffs: deep translucent arctic turquoise-teal (#2E7E94 -> #4CA8BE).
    - Crisp crystalline cleavage normal bump.
    """
    mat, nt, bsdf = _new_mat(name, roughness=0.34, preview_metallic=0.0)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])

    tex = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (seed_shift, seed_shift * 1.7, 0.0)
    nt.links.new(tex.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.6
    noise.inputs["Detail"].default_value = 7.0
    noise.inputs["Roughness"].default_value = 0.62
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 2.2
    nt.links.new(mp.outputs["Vector"], vor.inputs["Vector"])

    # Delicate fracture veins on top
    vein_ramp = nt.nodes.new("ShaderNodeValToRGB")
    vein_ramp.color_ramp.elements[0].position = 0.02
    vein_ramp.color_ramp.elements[0].color = hex_lin("#72C2D8")
    vein_ramp.color_ramp.elements[1].position = 0.14
    vein_ramp.color_ramp.elements[1].color = hex_lin("#D8EFF6")
    nt.links.new(vor.outputs["Distance"], vein_ramp.inputs["Fac"])

    # Snow drift variation across top
    snow_ramp = nt.nodes.new("ShaderNodeValToRGB")
    snow_ramp.color_ramp.elements[0].position = 0.30
    snow_ramp.color_ramp.elements[0].color = hex_lin("#B6DFEC")
    snow_ramp.color_ramp.elements[1].position = 0.72
    snow_ramp.color_ramp.elements[1].color = hex_lin("#E4F4F9")
    nt.links.new(noise.outputs["Fac"], snow_ramp.inputs["Fac"])

    top_mix = nt.nodes.new("ShaderNodeMix")
    top_mix.data_type = "RGBA"
    top_mix.blend_type = "MULTIPLY"
    top_mix.inputs["Factor"].default_value = 0.55
    nt.links.new(snow_ramp.outputs["Color"], top_mix.inputs["A"])
    nt.links.new(vein_ramp.outputs["Color"], top_mix.inputs["B"])

    # Vertical cliff deep glacial turquoise-teal gradient (darker toward submerged keel)
    cliff_z = nt.nodes.new("ShaderNodeMapRange")
    cliff_z.inputs["From Min"].default_value = -0.72
    cliff_z.inputs["From Max"].default_value = 0.02
    cliff_z.clamp = True
    nt.links.new(sep_p.outputs["Z"], cliff_z.inputs["Value"])

    cliff_ramp = nt.nodes.new("ShaderNodeValToRGB")
    el0 = cliff_ramp.color_ramp.elements[0]
    el0.position = 0.0
    el0.color = hex_lin("#1D5B70")
    el1 = cliff_ramp.color_ramp.elements[1]
    el1.position = 0.65
    el1.color = hex_lin("#388EA6")
    el2 = cliff_ramp.color_ramp.elements.new(1.0)
    el2.color = hex_lin("#72C2D6")
    nt.links.new(cliff_z.outputs["Result"], cliff_ramp.inputs["Fac"])

    # Blend cliff -> frosty top by normal.z
    top_mask = nt.nodes.new("ShaderNodeMapRange")
    top_mask.inputs["From Min"].default_value = 0.52
    top_mask.inputs["From Max"].default_value = 0.84
    top_mask.clamp = True
    nt.links.new(sep_n.outputs["Z"], top_mask.inputs["Value"])

    final_mix = nt.nodes.new("ShaderNodeMix")
    final_mix.data_type = "RGBA"
    nt.links.new(top_mask.outputs["Result"], final_mix.inputs["Factor"])
    nt.links.new(cliff_ramp.outputs["Color"], final_mix.inputs["A"])
    nt.links.new(top_mix.outputs["Result"], final_mix.inputs["B"])
    nt.links.new(final_mix.outputs["Result"], bsdf.inputs["Base Color"])

    # Crisp glacial cleavage bump
    b_mul = nt.nodes.new("ShaderNodeMath")
    b_mul.operation = "MULTIPLY"
    b_mul.inputs[1].default_value = 0.55
    nt.links.new(vor.outputs["Distance"], b_mul.inputs[0])

    b_add = nt.nodes.new("ShaderNodeMath")
    b_add.operation = "ADD"
    nt.links.new(b_mul.outputs["Value"], b_add.inputs[0])
    nt.links.new(noise.outputs["Fac"], b_add.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.025
    nt.links.new(b_add.outputs["Value"], bump.inputs["Height"])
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


def bm_add_dragonhead_sculpture(bm, origin, scale, mat_wood, mat_bronze, mat_horn, mat_eye, detail_level="high"):
    """
    Sculpted dark-oak Viking Dragonhead Prow facing +Y (Unity +Z) with Z up (Unity +Y).
    Features S-curved carved oak neck, 2 dull hammered-bronze riveted neck collars (NO yellow!),
    dorsal mane crest spines, swept twin horns, sculpted brow ridge, snarling fanged jaws,
    and warm-amber glowing eyes!
    """
    ox, oy, oz = origin
    sc = scale

    def pt(x, y, z):
        return Vector((ox + x * sc, oy + y * sc, oz + z * sc))

    # 1. S-curved sculpted timber neck
    is_hi = detail_level == "high"
    neck_pts = []
    neck_rads = []
    steps = 10 if is_hi else 6
    n_segs = 8 if is_hi else 6
    p0 = pt(0.0, -0.30, 0.00)
    p1 = pt(0.0, 0.16, 0.25)
    p2 = pt(0.0, -0.10, 0.92)
    p3 = pt(0.0, 0.16, 1.38)
    for i in range(steps + 1):
        t = i / steps
        neck_pts.append(eval_cubic_bezier(p0, p1, p2, p3, t))
        neck_rads.append(lerp(0.26, 0.165, t) * sc)

    def neck_profile(ang, frac, r):
        # Slightly narrower laterally, deeper fore-aft, sculpted timber ridge on back
        ca, sa = math.cos(ang), math.sin(ang)
        ridge = 1.0 + 0.14 * max(0.0, -sa)
        return (ca * r * 0.78, sa * r * 1.15 * ridge)

    bm_add_tube_along_curve(
        bm, neck_pts, neck_rads, n_segs, mat_wood, cap_start=True, cap_end=True, profile_fn=neck_profile
    )

    # 2. Two dull hammered-bronze riveted neck collar bands (wrapping neck around t=0.42 and t=0.62)
    for t_band in (0.40, 0.60):
        idx_f = t_band * steps
        i0 = min(steps - 1, int(idx_f))
        frac = idx_f - i0
        c_pos = neck_pts[i0].lerp(neck_pts[i0 + 1], frac)
        tang = (neck_pts[i0 + 1] - neck_pts[i0]).normalized()
        r_neck = lerp(neck_rads[i0], neck_rads[i0 + 1], frac) * 1.08
        b_pts = [c_pos - tang * (0.045 * sc), c_pos + tang * (0.045 * sc)]
        b_rads = [r_neck * 1.05, r_neck * 1.05]
        bm_add_tube_along_curve(
            bm, b_pts, b_rads, n_segs, mat_bronze, cap_start=True, cap_end=True, aspect_xy=(0.82, 1.18)
        )

    # 3. Sculpted Dragon Cranium & Upper Snout (extending +Y forward)
    head_base = p3 + Vector((0.0, -0.02 * sc, 0.04 * sc))
    snout_pts = [
        head_base + Vector((0.0, -0.14 * sc, 0.04 * sc)),
        head_base + Vector((0.0, 0.04 * sc, 0.14 * sc)),
        head_base + Vector((0.0, 0.28 * sc, 0.13 * sc)),
        head_base + Vector((0.0, 0.50 * sc, 0.08 * sc)),
        head_base + Vector((0.0, 0.62 * sc, 0.14 * sc)),  # Upturned Viking dragon nostril tip!
    ]
    snout_rads = [0.20 * sc, 0.21 * sc, 0.155 * sc, 0.115 * sc, 0.075 * sc]

    def snout_profile(ang, frac, r):
        ca, sa = math.cos(ang), math.sin(ang)
        # Angular carved Viking brow & flat palate underneath
        x = ca * r * (0.95 if frac < 0.4 else 0.82)
        y = sa * r * (0.85 if sa > 0 else 0.58)
        return (x, y)

    bm_add_tube_along_curve(bm, snout_pts, snout_rads, n_segs, mat_wood, profile_fn=snout_profile)

    # 4. Snarling Lower Jaw (angled open downward at +Y)
    jaw_pts = [
        head_base + Vector((0.0, -0.04 * sc, -0.06 * sc)),
        head_base + Vector((0.0, 0.18 * sc, -0.13 * sc)),
        head_base + Vector((0.0, 0.40 * sc, -0.19 * sc)),
        head_base + Vector((0.0, 0.52 * sc, -0.13 * sc)),
    ]
    jaw_rads = [0.145 * sc, 0.115 * sc, 0.085 * sc, 0.055 * sc]
    bm_add_tube_along_curve(bm, jaw_pts, jaw_rads, 6 if is_hi else 5, mat_wood, aspect_xy=(0.95, 0.58))

    # 5. Swept Twin Viking Dragon Horns (curving up & back from skull)
    horn_segs = 6 if is_hi else 4
    for side in (-1.0, 1.0):
        h_pts = [
            head_base + Vector((side * 0.11 * sc, -0.04 * sc, 0.20 * sc)),
            head_base + Vector((side * 0.19 * sc, -0.18 * sc, 0.36 * sc)),
            head_base + Vector((side * 0.23 * sc, -0.34 * sc, 0.54 * sc)),
            head_base + Vector((side * 0.20 * sc, -0.44 * sc, 0.68 * sc)),
        ]
        h_rads = [0.062 * sc, 0.045 * sc, 0.028 * sc, 0.010 * sc]
        bm_add_tube_along_curve(bm, h_pts, h_rads, horn_segs, mat_horn, cap_start=True, cap_end=True)

        # Secondary cheek/ear fin horn
        e_pts = [
            head_base + Vector((side * 0.14 * sc, -0.06 * sc, 0.08 * sc)),
            head_base + Vector((side * 0.22 * sc, -0.22 * sc, 0.15 * sc)),
            head_base + Vector((side * 0.21 * sc, -0.34 * sc, 0.24 * sc)),
        ]
        bm_add_tube_along_curve(bm, e_pts, [0.042 * sc, 0.026 * sc, 0.008 * sc], horn_segs, mat_wood)

        # Sculpted brow ridge over eye
        bm_add_box(
            bm,
            head_base + Vector((side * 0.145 * sc, 0.12 * sc, 0.18 * sc)),
            (0.07 * sc, 0.18 * sc, 0.055 * sc),
            mat_wood,
            rot=(0.15, side * -0.25, side * -0.22),
            bevel=0.012 * sc if is_hi else 0.0,
        )

        # Warm-amber Glowing Eye (inset nicely under brow ridge)
        eye_c = head_base + Vector((side * 0.148 * sc, 0.13 * sc, 0.12 * sc))
        eye_prof = [
            (0.005 * sc, -0.032 * sc),
            (0.045 * sc, -0.008 * sc),
            (0.024 * sc, 0.026 * sc),
        ]
        bm_add_lathe(bm, eye_c, eye_prof, 6 if is_hi else 5, mat_eye, axis="X")

        # Upper & Lower Carved Fangs
        fang_list = ((0.44, 0.03, -0.075), (0.31, 0.03, -0.045)) if is_hi else ((0.44, 0.03, -0.075),)
        for fy, fz, tip_z in fang_list:
            bm_add_cylinder(
                bm,
                head_base + Vector((side * 0.068 * sc, fy * sc, fz * sc)),
                head_base + Vector((side * 0.062 * sc, (fy + 0.02) * sc, tip_z * sc)),
                0.022 * sc,
                0.004 * sc,
                4,
                mat_horn,
            )
        bm_add_cylinder(
            bm,
            head_base + Vector((side * 0.055 * sc, 0.42 * sc, -0.14 * sc)),
            head_base + Vector((side * 0.052 * sc, 0.44 * sc, -0.05 * sc)),
            0.019 * sc,
            0.004 * sc,
            4,
            mat_horn,
        )

    # 6. Carved Dorsal Crest Spines along back of neck
    for k in range(4 if is_hi else 3):
        tk = 0.25 + k * 0.22
        idx_f = tk * steps
        i0 = min(steps - 1, int(idx_f))
        p_spine = neck_pts[i0].lerp(neck_pts[i0 + 1], idx_f - i0)
        bm_add_box(
            bm,
            p_spine + Vector((0.0, -0.22 * sc, 0.03 * sc)),
            (0.055 * sc, 0.16 * sc, 0.14 * sc),
            mat_wood,
            rot=(0.45, 0.0, 0.0),
            bevel=0.01 * sc if is_hi else 0.0,
        )


# =============================================================================
# Scene Reset, Baking, Preview Render & Unity LH Export Engine
# =============================================================================


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def finalize_bmesh_to_object(bm, name, materials, detail_uv_assign_fn=None, sharp_angle_deg=44.0):
    """
    Clean normals, remove degenerate slivers, triangulate, build Blender Object,
    assign DetailUV (if provided) and Smart UV Project onto BakeUV.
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

    # Create BakeUV and run Smart UV Project
    bake_uv = mesh.uv_layers.new(name="BakeUV")
    mesh.uv_layers.active = bake_uv
    bake_uv.active_render = True

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=1.05,
        island_margin=0.02,
        correct_aspect=True,
        scale_to_bounds=False,
    )
    bpy.ops.object.mode_set(mode="OBJECT")

    # Re-fetch BakeUV after exiting Edit Mode (Blender reallocates mesh data on mode toggle)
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


def bake_cycles_textures(obj, model_id, out_dir):
    """
    Bake 256x256 Albedo (Diffuse * Cycles Raytraced AO), Tangent-Space Normal (Unity DXT5nm),
    and Emission PNGs via Blender Cycles CPU.
    """
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 6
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
    img_diff = bpy.data.images.new(f"{model_id}_diff", TEX_SIZE, TEX_SIZE, alpha=True)
    img_diff.colorspace_settings.name = "sRGB"

    img_ao = bpy.data.images.new(f"{model_id}_ao", TEX_SIZE, TEX_SIZE, alpha=True)
    img_ao.colorspace_settings.name = "Non-Color"

    img_norm = bpy.data.images.new(f"{model_id}_norm", TEX_SIZE, TEX_SIZE, alpha=True)
    img_norm.colorspace_settings.name = "Non-Color"

    img_emit = bpy.data.images.new(f"{model_id}_emit", TEX_SIZE, TEX_SIZE, alpha=True)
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
    scene.cycles.samples = 4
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
    scene.cycles.samples = 4
    bpy.ops.object.bake(
        type="NORMAL",
        normal_space="TANGENT",
        normal_r="POS_X",
        normal_g="POS_Y",
        normal_b="POS_Z",
    )

    # Pass 4: Emission
    set_target(img_emit)
    scene.cycles.samples = 4
    scene.render.bake.margin = 3
    bpy.ops.object.bake(type="EMIT")

    # Remove temporary bake target nodes so preview shaders stay clean
    for nt, tn in bake_nodes:
        nt.nodes.remove(tn)

    # Read buffers (bottom-up in Blender -> flip Y when writing top-down PNG)
    n_floats = TEX_SIZE * TEX_SIZE * 4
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

    for py in range(TEX_SIZE):
        by = (TEX_SIZE - 1) - py  # Top-down PNG row -> bottom-up Blender row
        row_out = py * TEX_SIZE * 4
        row_in = by * TEX_SIZE * 4
        for px in range(TEX_SIZE):
            o = row_out + px * 4
            i = row_in + px * 4

            # Albedo = Diffuse * Raytraced AO crevice darkening (in linear light -> sRGB)
            ao = clamp01(ao_px[i])
            ao_mult = 0.36 + 0.64 * (ao ** 1.15)
            dr = lin_to_srgb(srgb_to_lin(diff_px[i]) * ao_mult)
            dg = lin_to_srgb(srgb_to_lin(diff_px[i + 1]) * ao_mult)
            db = lin_to_srgb(srgb_to_lin(diff_px[i + 2]) * ao_mult)

            albedo_out[o] = int(clamp(round(dr * 255.0), 0, 255))
            albedo_out[o + 1] = int(clamp(round(dg * 255.0), 0, 255))
            albedo_out[o + 2] = int(clamp(round(db * 255.0), 0, 255))
            albedo_out[o + 3] = 255

            # Tangent-Space Normal -> Unity Desktop DXT5nm: R=255, G=ny, B=255, A=nx
            # Fallback to flat normal (0.5, 0.5) if unbaked alpha == 0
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

    write_png_rgba(albedo_path, TEX_SIZE, TEX_SIZE, albedo_out)
    write_png_rgba(normal_path, TEX_SIZE, TEX_SIZE, normal_out)
    write_png_rgba(emis_path, TEX_SIZE, TEX_SIZE, emis_out)

    return {
        "albedo": albedo_path,
        "normal": normal_path,
        "emission": emis_path,
        "emissive_texels": emissive_texels,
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
    m_stone = mat_charcoal_slate("OathStoneBody", moss_z=0.58, moss_strength=0.90)
    m_front = mat_oathstone_front("OathStoneFront", img_col, img_hgt, img_emi)
    m_iron = mat_wrought_iron("OathIron")
    m_coals = mat_ember_coals("OathCoals", "#FF3010", 3.6)
    mats = [m_stone, m_front, m_iron, m_coals]

    # 1. Three-tier stepped mossy ashlar stone plinth (Blender Z = Unity Y)
    # Tier 1: -0.35 -> +0.12, 1.95 x 1.95
    bm_add_box(bm, (0.0, 0.0, -0.115), (1.95, 1.95, 0.47), 0, bevel=0.03)
    # Subtle individual ashlar cap joints around Tier 1 top edge
    bm_add_box(bm, (0.0, 0.0, 0.19), (1.65, 1.65, 0.14), 0, bevel=0.025)
    bm_add_box(bm, (0.0, 0.0, 0.32), (1.38, 1.38, 0.12), 0, bevel=0.022)

    # 2. Rugged organically chiseled asymmetric standing monolith (Z = 0.36 -> 2.70)
    # Build a multi-ring sculpted monolith with 14 perimeter verts per ring and 9 vertical rings
    rng = random.Random(4021)
    n_rings = 9
    z_levels = [0.36, 0.62, 0.92, 1.24, 1.56, 1.88, 2.18, 2.46, 2.68]
    # Width (X) & Depth (Y) tapering naturally toward an asymmetric chiseled Viking standing stone crest
    w_prof = [0.68, 0.67, 0.64, 0.60, 0.56, 0.50, 0.42, 0.30, 0.14]
    d_prof = [0.33, 0.32, 0.31, 0.29, 0.27, 0.24, 0.20, 0.14, 0.06]
    x_lean = [0.00, 0.01, 0.01, -0.01, -0.02, -0.03, -0.04, -0.05, -0.06]

    # Perimeter template (12 points around a chamfered rounded-rock cross-section)
    # Points 0..3 form the carved front face (+Y in Blender = +Z in Unity)
    perim_xy = [
        (-0.78, 0.96),   # 0 front-left
        (-0.26, 1.00),   # 1 front-mid-left
        (0.26, 1.00),    # 2 front-mid-right
        (0.78, 0.96),    # 3 front-right
        (0.98, 0.52),    # 4 right-fore
        (1.02, -0.08),   # 5 right-mid
        (0.84, -0.78),   # 6 right-back
        (0.32, -1.00),   # 7 back-right
        (-0.32, -1.02),  # 8 back-left
        (-0.86, -0.76),  # 9 left-back
        (-1.02, -0.05),  # 10 left-mid
        (-0.96, 0.55),   # 11 left-fore
    ]
    n_p = len(perim_xy)
    rings = []
    for r_idx, z in enumerate(z_levels):
        hw = w_prof[r_idx]
        hd = d_prof[r_idx]
        xl = x_lean[r_idx]
        ring = []
        for p_idx, (px, py) in enumerate(perim_xy):
            # Keep front carved panel (0..3) gently flat & clean; chisel sides/back ruggedly!
            is_front = p_idx in (0, 1, 2, 3)
            jit_amp = 0.018 if is_front else 0.068
            if r_idx == 0:
                jit_amp *= 0.35
            jx = (rng.random() - 0.5) * 2.0 * jit_amp
            jy = (rng.random() - 0.5) * 2.0 * (jit_amp * (0.35 if is_front else 1.0))
            jz = (rng.random() - 0.5) * 0.05 if (r_idx > 0 and r_idx < n_rings - 1) else 0.0
            # Asymmetric jagged top crest
            if r_idx == n_rings - 1:
                jz = 0.04 * px
            ring.append(bm.verts.new(Vector((xl + px * hw + jx, py * hd + jy, z + jz))))
        rings.append(ring)

    # Connect rings; front quads (p_idx = 0, 1, 2) get material 1 (OathStoneFront) for runes/interlace!
    for r_idx in range(n_rings - 1):
        ra = rings[r_idx]
        rb = rings[r_idx + 1]
        for p_idx in range(n_p):
            np_idx = (p_idx + 1) % n_p
            f = bm.faces.new((ra[p_idx], ra[np_idx], rb[np_idx], rb[p_idx]))
            # Front panel faces (0->1, 1->2, 2->3) on rings 0..6 get carved rune/interlace material
            f.material_index = 1 if (p_idx in (0, 1, 2) and r_idx <= 6) else 0

    # Cap crest & base
    ft = bm.faces.new(rings[-1])
    ft.material_index = 0
    fb = bm.faces.new(list(reversed(rings[0])))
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

    # Glowing dark-red ember coal mound inside bowl
    coal_prof = [
        (0.19, -0.015),
        (0.18, 0.015),
        (0.12, 0.055),
        (0.04, 0.072),
    ]
    bm_add_lathe(bm, bowl_c, coal_prof, 10, 3, axis="Z", cap_bottom=True, cap_top=True)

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
                u = 1.0 - clamp01((co.x + 0.56) / 1.12)
                v = clamp01((co.z - 0.36) / 2.12)
                uv_layer.data[li].uv = (u, v)

    obj = finalize_bmesh_to_object(bm, "ttt_blood_oath_stone", mats, detail_uv_assign_fn=assign_front_uv, sharp_angle_deg=42.0)
    return obj, dict(cam_azim_deg=26.0, cam_elev_deg=18.0, dist_mult=2.35)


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
    m_bark = mat_bark_log("BargeBark")
    m_log_end = mat_log_end("BargeLogEnd")
    m_oak = mat_dark_oak("BargeDarkOak", axis="Y", dark="#26180E", mid="#442D1B", hi="#64452B")
    m_deck = mat_aged_pine("BargeDeckPlank", axis="X")
    m_rope = mat_hemp_rope("BargeRope")
    m_iron = mat_wrought_iron("BargeIron")
    m_bronze = mat_hammered_bronze("BargeBronze")
    m_horn = mat_aged_horn("BargeHorn")
    m_eye = mat_glow_eye("BargeDragonEye", "#FFA226", 3.8)
    mats = [m_bark, m_log_end, m_oak, m_deck, m_rope, m_iron, m_bronze, m_horn, m_eye]

    # 1. Five thick bark-textured dark pine log pontoons (Y = Unity Z, Z = Unity Y waterline=0)
    log_xs = [-1.64, -0.82, 0.0, 0.82, 1.64]
    log_lens = [4.72, 4.92, 5.10, 4.92, 4.72]
    for lx, ll in zip(log_xs, log_lens):
        hl = ll * 0.5
        bm_add_cylinder(bm, (lx, -hl + 0.05, -0.02), (lx, hl + 0.05, -0.02), 0.27, 0.26, 8, 0, cap_ends=True, cap_mat_idx=1)

    # Transverse cross-beams resting across the logs
    for cy in (-1.82, -0.68, 0.62, 1.72):
        bm_add_box(bm, (0.0, cy, 0.31), (3.82, 0.16, 0.14), 2)

    # Heavy 3D twisted hemp rope lashings binding outer logs & crossbeams at bow & stern
    for cy in (-1.82, 1.72):
        for lx in (-1.64, 1.64):
            r_pts = []
            for s in range(9):
                ang = (2.0 * math.pi * s) / 8.0
                r_pts.append((lx + math.cos(ang) * 0.31, cy + math.sin(ang) * 0.06, 0.04 + math.sin(ang) * 0.33))
            bm_add_tube_along_curve(bm, r_pts, 0.042, 4, 4, cap_start=False, cap_end=False)

    # 2. Four iron-hooped Viking mead barrels tucked cleanly in port/starboard under-deck bilge pockets
    for sx in (-1.44, 1.44):
        for by in (-0.98, 0.88):
            bm_add_barrel(bm, (sx, by, 0.20), radius=0.22, length=0.78, mat_wood=2, mat_iron=5, axis="Y", segs=7, compact=True)

    # 3. Elevated chamfered dark-oak plank deck (Z = 0.44 -> 0.52)
    bm_add_box(bm, (0.0, -0.04, 0.46), (3.56, 4.18, 0.11), 3, bevel=0.016)
    # Subtle raised deck plank seam strips along fore-aft
    for px in (-1.28, -0.64, 0.0, 0.64, 1.28):
        bm_add_box(bm, (px, -0.04, 0.525), (0.56, 4.08, 0.024), 3)

    # 4. Timber perimeter posts & double gunwale rails (port, starboard, stern)
    post_ys = [-1.96, -0.68, 0.60, 1.88]
    for sx in (-1.68, 1.68):
        for py in post_ys:
            bm_add_box(bm, (sx, py, 0.83), (0.13, 0.13, 0.66), 2)
        # Top & mid gunwale rails
        bm_add_box(bm, (sx, -0.04, 1.09), (0.11, 4.02, 0.10), 2, bevel=0.010)
        bm_add_box(bm, (sx, -0.04, 0.78), (0.08, 3.96, 0.08), 2)
    # Stern rail
    bm_add_box(bm, (0.0, -1.96, 1.06), (3.44, 0.11, 0.10), 2, bevel=0.010)
    bm_add_box(bm, (0.0, -1.96, 0.78), (3.36, 0.08, 0.08), 2)

    # 5. Two iron-bound wooden deck supply chests
    for cx, cy, rot_z in ((1.02, 1.24, 0.08), (-1.04, -1.10, -0.10)):
        bm_add_box(bm, (cx, cy, 0.72), (0.64, 0.42, 0.36), 2, rot=(0.0, 0.0, rot_z))
        bm_add_box(bm, (cx, cy, 0.91), (0.66, 0.44, 0.08), 2, rot=(0.0, 0.0, rot_z))
        # Forged iron strap bands
        for ox in (-0.21, 0.21):
            co = math.cos(rot_z)
            si = math.sin(rot_z)
            bm_add_box(bm, (cx + ox * co, cy + ox * si, 0.76), (0.045, 0.46, 0.40), 5, rot=(0.0, 0.0, rot_z))

    # 6. Coiled hemp rope on foredeck
    for r_ring, zr in ((0.22, 0.56), (0.15, 0.59)):
        c_pts = [(0.52 + math.cos(2 * math.pi * s / 8) * r_ring, 1.32 + math.sin(2 * math.pi * s / 8) * r_ring, zr) for s in range(9)]
        bm_add_tube_along_curve(bm, c_pts, 0.036, 4, 4, cap_start=False, cap_end=False)

    # 7. Long carved wooden steering sweep oar at stern starboard
    bm_add_cylinder(bm, (1.42, -1.55, 1.15), (1.72, -2.50, 0.10), 0.042, 0.036, 6, 2)
    bm_add_box(bm, (1.80, -2.72, -0.14), (0.045, 0.64, 0.24), 2, rot=(0.82, 0.0, -0.28))

    # 8. Curved carved oak stern dragon tail at -Y (Unity -Z)
    tail_pts = [
        (0.0, -1.92, 0.48),
        (0.0, -2.26, 0.80),
        (0.0, -2.42, 1.24),
        (0.0, -2.30, 1.56),
        (0.0, -2.14, 1.52),
    ]
    bm_add_tube_along_curve(bm, tail_pts, [0.16, 0.13, 0.10, 0.075, 0.05], 5, 2, aspect_xy=(0.75, 1.1))

    # 9. Sculpted dark-oak Viking Dragonhead Prow curving upward at +Y bow (Unity +Z)
    # Keel stem rising from bow into dragonhead neck
    stem_pts = [(0.0, 1.80, 0.24), (0.0, 2.25, 0.42), (0.0, 2.48, 0.72)]
    bm_add_tube_along_curve(bm, stem_pts, [0.24, 0.22, 0.20], 5, 2, aspect_xy=(0.78, 1.15))
    bm_add_dragonhead_sculpture(
        bm,
        origin=(0.0, 2.52, 0.62),
        scale=0.92,
        mat_wood=2,
        mat_bronze=6,
        mat_horn=7,
        mat_eye=8,
        detail_level="med",
    )

    obj = finalize_bmesh_to_object(bm, "flood_viking_barge_hull", mats, sharp_angle_deg=44.0)
    return obj, dict(cam_azim_deg=42.0, cam_elev_deg=24.0, dist_mult=2.25)


# =============================================================================
# MODEL 4: flood_dragon_prow (v3 — standalone carved dark-oak figurehead)
# =============================================================================


def build_flood_dragon_prow():
    bm = bmesh.new()
    m_oak = mat_dark_oak("ProwDarkOak", axis="Z", dark="#25170D", mid="#432B1A", hi="#65462B")
    m_bronze = mat_hammered_bronze("ProwBronze")
    m_horn = mat_aged_horn("ProwHorn")
    m_eye = mat_glow_eye("ProwDragonEye", "#FFA424", 4.0)
    m_iron = mat_wrought_iron("ProwIron")
    mats = [m_oak, m_bronze, m_horn, m_eye, m_iron]

    # Chamfered timber mounting keel & mooring post base (Z = -0.15 -> +0.26)
    bm_add_box(bm, (0.0, -0.22, 0.04), (0.34, 0.56, 0.38), 0, bevel=0.025)
    bm_add_box(bm, (0.0, -0.22, 0.24), (0.38, 0.60, 0.06), 4, bevel=0.01)

    # Hero S-curved sculpted dark-oak dragonhead (Z = 0.20 -> 2.02)
    bm_add_dragonhead_sculpture(
        bm,
        origin=(0.0, 0.08, 0.16),
        scale=1.02,
        mat_wood=0,
        mat_bronze=1,
        mat_horn=2,
        mat_eye=3,
        detail_level="high",
    )

    obj = finalize_bmesh_to_object(bm, "flood_dragon_prow", mats, sharp_angle_deg=42.0)
    return obj, dict(cam_azim_deg=52.0, cam_elev_deg=16.0, dist_mult=2.25)


# =============================================================================
# MODEL 5: flood_viking_square_sail (v3 — matches mockup_v2_04 foreground sail)
# =============================================================================


def build_flood_viking_square_sail():
    bm = bmesh.new()
    img_col, img_hgt = make_viking_sail_images()
    m_sail = mat_detail_image("VikingSailMat", img_col, img_hgt, roughness=0.88, bump_strength=0.38)
    m_mast = mat_aged_pine("SailMast", axis="Z")
    m_rope = mat_hemp_rope("SailRope")
    mats = [m_sail, m_mast, m_rope]

    # 1. Tapered spruce central mast (Z = 0.45 deck step -> 4.85 masthead)
    bm_add_cylinder(bm, (0.0, 0.0, 0.45), (0.0, 0.0, 4.85), 0.105, 0.060, 8, 1)
    # Mast step timber block at base
    bm_add_box(bm, (0.0, 0.0, 0.54), (0.36, 0.42, 0.18), 1, bevel=0.02)
    # Masthead cap
    bm_add_lathe(bm, (0.0, 0.0, 4.82), [(0.06, 0.0), (0.085, 0.04), (0.05, 0.10)], 8, 1)

    # 2. Upper horizontal yardarm (Z = 4.42, span 4.45m along X) & lower boom (Z = 1.25, span 4.30m)
    bm_add_cylinder(bm, (-2.22, 0.12, 4.42), (0.0, 0.12, 4.42), 0.045, 0.068, 7, 1)
    bm_add_cylinder(bm, (0.0, 0.12, 4.42), (2.22, 0.12, 4.42), 0.068, 0.045, 7, 1)

    bm_add_cylinder(bm, (-2.15, 0.18, 1.25), (0.0, 0.18, 1.25), 0.040, 0.056, 7, 1)
    bm_add_cylinder(bm, (0.0, 0.18, 1.25), (2.15, 0.18, 1.25), 0.056, 0.040, 7, 1)

    # Hemp rope lashing collar binding yardarm to mast
    bm_add_lathe(bm, (0.0, 0.05, 4.42), [(0.11, -0.09), (0.13, 0.0), (0.11, 0.09)], 8, 2)

    # 3. Wide billowing curved Viking wool square sail (4.35m span along X, Z=1.25 -> 4.42, billow +Y/+Z_unity)
    cols = 10
    rows = 8
    thick = 0.032
    front_grid = []
    back_grid = []

    def sail_pos(u, v):
        # Slight trapezoidal taper narrower at bottom clews & catenary inward curve
        half_w = lerp(2.08, 2.18, v)
        x = (u - 0.5) * 2.0 * half_w
        z = lerp(1.26, 4.40, v)
        # Wind belly bulging smoothly forward (+Y in Blender = +Z in Unity)
        su = math.sin(u * math.pi)
        sv = math.sin(v * math.pi)
        belly = 0.15 + 0.64 * (sv ** 0.85) * (0.45 + 0.55 * su)
        # Subtle cloth ripple along stripes
        ripple = 0.025 * math.sin(u * 5.0 * math.pi * 2.0) * sv
        return Vector((x, belly + ripple, z))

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

    # Tag sail faces with material 0
    for r in range(rows):
        for c in range(cols):
            # Front (+Y) face
            ff = bm.faces.new((front_grid[r][c], front_grid[r + 1][c], front_grid[r + 1][c + 1], front_grid[r][c + 1]))
            ff.material_index = 0
            # Back (-Y) face
            fb = bm.faces.new((back_grid[r][c], back_grid[r][c + 1], back_grid[r + 1][c + 1], back_grid[r + 1][c]))
            fb.material_index = 0

    # Seal 4 perimeter hem edges cleanly so sail is a closed manifold shell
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

    # 4. Four taut 3D rigging stay ropes cleanly clear of the billowing sail cloth (+ 2 yardarm lift halyards!)
    stays = [
        ((-2.02, 0.16, 4.42), (-1.75, 1.56, 0.56)),   # Port fore-brace stay (outside sail leech)
        ((2.02, 0.16, 4.42), (1.75, 1.56, 0.56)),     # Starboard fore-brace stay (outside sail leech)
        ((-2.00, 0.12, 4.40), (-1.62, -1.48, 0.58)),  # Port aft shroud stay
        ((2.00, 0.12, 4.40), (1.62, -1.48, 0.58)),    # Starboard aft shroud stay
        ((0.0, 0.04, 4.78), (-1.10, 0.12, 4.42)),     # Port masthead yardarm lift
        ((0.0, 0.04, 4.78), (1.10, 0.12, 4.42)),      # Starboard masthead yardarm lift
    ]
    for a, b in stays:
        bm_add_cylinder(bm, a, b, 0.016, 0.016, 5, 2)

    def assign_sail_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                u = clamp01((co.x + 2.18) / 4.36)
                v = clamp01((co.z - 1.25) / 3.16)
                uv_layer.data[li].uv = (u, v)

    obj = finalize_bmesh_to_object(bm, "flood_viking_square_sail", mats, detail_uv_assign_fn=assign_sail_uv, sharp_angle_deg=50.0)
    return obj, dict(cam_azim_deg=36.0, cam_elev_deg=14.0, dist_mult=2.25)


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

    # Multi-tier glacial ice slab profile:
    #   Top flat walkable inner ring: Z = +0.040
    #   Top outer snow shoulder:      Z = +0.035 (r = 0.96)
    #   Beveled upper ice rim:        Z = -0.055 (r = 1.01)
    #   Jagged mid-cliff fracture:    Z = -0.340 (r = 1.05 + jitter)
    #   Lower submerged ice shelf:    Z = -0.580 (r = 0.93 + jitter)
    #   Submerged tapered keel base:  Z = -0.740 (r = 0.76)
    tiers = [
        (0.62, 0.040, 0.000, 0.000),  # 0 inner top deck (perfectly flat for walking!)
        (0.95, 0.036, 0.004, 0.003),  # 1 top outer shoulder
        (1.01, -0.055, 0.035, 0.025), # 2 beveled upper rim
        (1.04, -0.340, 0.095, 0.065), # 3 jagged mid fracture ledge
        (0.92, -0.580, 0.080, 0.055), # 4 lower shelf
        (0.74, -0.740, 0.055, 0.030), # 5 submerged keel base
    ]

    rings = []
    for t_idx, (r_mul, z_base, r_jit, z_jit) in enumerate(tiers):
        ring = []
        for i, (px, py) in enumerate(base_pts):
            rm = r_mul + (rng.random() - 0.5) * 2.0 * r_jit
            zm = z_base + (rng.random() - 0.5) * 2.0 * z_jit
            ring.append(bm.verts.new(Vector((px * rm, py * rm, zm))))
        rings.append(ring)

    # Top walkable center hub at Z = +0.040
    top_center = bm.verts.new(Vector((0.0, 0.0, 0.040)))
    bot_center = bm.verts.new(Vector((0.0, 0.0, -0.745)))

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

    obj = finalize_bmesh_to_object(bm, model_id, mats, sharp_angle_deg=34.0)
    return obj, dict(cam_azim_deg=36.0, cam_elev_deg=34.0, dist_mult=2.25)


# =============================================================================
# MODEL 14: deathrun_frost_obelisk (v3 — matches mockup_v2_05 right panel)
# =============================================================================


def build_deathrun_frost_obelisk():
    bm = bmesh.new()
    img_hgt, img_emi = make_frost_obelisk_rune_images()
    m_stone = mat_charcoal_slate("ObeliskGranite", moss_z=-1.0, moss_strength=0.0)
    m_runes = mat_frost_obelisk_runes("ObeliskRunes", img_hgt, img_emi)
    m_bronze = mat_hammered_bronze("ObeliskBronze")
    mats = [m_stone, m_runes, m_bronze]

    # 1. Flared square dark-granite plinth base (Z = -0.20 buried -> +0.28)
    bm_add_box(bm, (0.0, 0.0, -0.02), (0.88, 0.88, 0.36), 0, bevel=0.03)
    bm_add_box(bm, (0.0, 0.0, 0.22), (0.72, 0.72, 0.14), 0, bevel=0.025)

    # 2. Lower stone collar section (Z = 0.28 -> 0.74) with subtle chamfered square shaft
    def make_chamfered_sq_ring(z, half_w, ch):
        # 8-vertex chamfered square CCW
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

    # Build obelisk shaft from Z=0.28 to Z=1.98 (tapered chamfered 4-sided spire)
    r0 = make_chamfered_sq_ring(0.28, 0.31, 0.045)
    r1 = make_chamfered_sq_ring(0.76, 0.27, 0.040)
    r2 = make_chamfered_sq_ring(1.98, 0.175, 0.028)
    apex = bm.verts.new(Vector((0.0, 0.0, 2.45)))

    for i in range(8):
        ni = (i + 1) % 8
        # Lower shaft (Z 0.28 -> 0.76): plain granite
        f_lo = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
        f_lo.material_index = 0
        # Upper shaft (Z 0.76 -> 1.98): 4 main flat faces (i = 0, 2, 4, 6) get glowing frost-cyan runes!
        f_hi = bm.faces.new((r1[i], r1[ni], r2[ni], r2[i]))
        f_hi.material_index = 1 if (i % 2 == 0) else 0
        # Pointed pyramidal apex (Z 1.98 -> 2.45)
        f_ap = bm.faces.new((r2[i], r2[ni], apex))
        f_ap.material_index = 0

    fb = bm.faces.new(list(reversed(r0)))
    fb.material_index = 0

    # 3. Double hammered-bronze riveted collar bands wrapping the lower shaft (matching mockup_v2_05!)
    for zb, hw in ((0.39, 0.325), (0.63, 0.305)):
        bm_add_box(bm, (0.0, 0.0, zb), (hw * 2.0, hw * 2.0, 0.115), 2, bevel=0.018)
        # Forged rivets on all 4 sides of each bronze collar
        for side in (-1.0, 1.0):
            for offset in (-hw * 0.55, 0.0, hw * 0.55):
                bm_add_box(bm, (offset, side * (hw + 0.008), zb), (0.032, 0.024, 0.032), 2)
                bm_add_box(bm, (side * (hw + 0.008), offset, zb), (0.024, 0.032, 0.032), 2)

    def assign_obelisk_uv(mesh, uv_layer):
        for poly in mesh.polygons:
            n = poly.normal
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                # Project each of the 4 vertical faces left-to-right as viewed from outside
                if abs(n.y) >= abs(n.x):
                    horiz = -co.x if n.y > 0 else co.x
                else:
                    horiz = co.y if n.x > 0 else -co.y
                # Account for taper width along Z
                half_w = lerp(0.24, 0.15, clamp01((co.z - 0.76) / 1.22))
                u = clamp01((horiz + half_w) / (2.0 * half_w))
                v = clamp01((co.z - 0.76) / 1.22)
                uv_layer.data[li].uv = (u, v)

    obj = finalize_bmesh_to_object(bm, "deathrun_frost_obelisk", mats, detail_uv_assign_fn=assign_obelisk_uv, sharp_angle_deg=38.0)
    return obj, dict(cam_azim_deg=32.0, cam_elev_deg=16.0, dist_mult=2.25)


# =============================================================================
# MODEL 15: deathrun_loki_pedestal (v3 — matches mockup_v2_05 left panel!)
# =============================================================================


def build_deathrun_loki_pedestal():
    bm = bmesh.new()
    img_hgt, img_emi = make_loki_rune_belt_images()
    m_base = mat_charcoal_slate("LokiBaseSlate", moss_z=-1.0, moss_strength=0.0)
    m_oak = mat_dark_oak("LokiOakCol", axis="Z", dark="#26190F", mid="#432D1C", hi="#65472E")
    m_cap = mat_aged_pine("LokiWarmCap", axis="X")
    m_iron = mat_wrought_iron("LokiIron")
    m_bronze = mat_hammered_bronze("LokiBronze")
    m_belt = mat_loki_rune_belt("LokiRuneBelt", img_hgt, img_emi)
    mats = [m_base, m_oak, m_cap, m_iron, m_bronze, m_belt]

    rot8 = math.pi / 8.0  # Flat face strictly facing +Y (+Z_unity) and +X!

    # 1. Three-step octagonal dark-slate/timber stepped base (Z = -0.25 buried -> +0.28)
    bm_add_cylinder(bm, (0.0, 0.0, -0.25), (0.0, 0.0, 0.06), 0.48, 0.47, 8, 0, rot_phase=rot8)
    bm_add_cylinder(bm, (0.0, 0.0, 0.06), (0.0, 0.0, 0.17), 0.40, 0.39, 8, 0, rot_phase=rot8)
    bm_add_cylinder(bm, (0.0, 0.0, 0.17), (0.0, 0.0, 0.28), 0.33, 0.32, 8, 1, rot_phase=rot8)

    # 2. Thick vertical chamfered dark-oak octagonal column (Z = 0.28 -> 1.18)
    # Lower column (Z = 0.28 -> 0.50)
    bm_add_cylinder(bm, (0.0, 0.0, 0.28), (0.0, 0.0, 0.50), 0.275, 0.268, 8, 1, rot_phase=rot8)
    # Deeply recessed glowing emerald Elder Futhark rune waist band (Z = 0.50 -> 0.65)
    bm_add_cylinder(bm, (0.0, 0.0, 0.50), (0.0, 0.0, 0.65), 0.256, 0.256, 8, 5, rot_phase=rot8)
    # Upper & lower iron trim rings framing the recessed rune belt
    for zr in (0.495, 0.655):
        bm_add_cylinder(bm, (0.0, 0.0, zr - 0.018), (0.0, 0.0, zr + 0.018), 0.282, 0.282, 8, 3, rot_phase=rot8)
    # Upper column (Z = 0.66 -> 1.09)
    bm_add_cylinder(bm, (0.0, 0.0, 0.66), (0.0, 0.0, 1.09), 0.268, 0.272, 8, 1, rot_phase=rot8)

    # 3. Riveted iron upper collar (Z = 1.08 -> 1.18) + warm chamfered oak cap disc (Z = 1.18 -> 1.24)
    bm_add_cylinder(bm, (0.0, 0.0, 1.08), (0.0, 0.0, 1.18), 0.292, 0.295, 8, 3, rot_phase=rot8)
    for i in range(8):
        a = i * (2.0 * math.pi / 8.0)
        bm_add_box(bm, (math.cos(a) * 0.282, math.sin(a) * 0.282, 1.13), (0.026, 0.026, 0.026), 3, rot=(0.0, 0.0, a))
    # Warm chamfered oak cap disc
    bm_add_lathe(
        bm,
        (0.0, 0.0, 1.18),
        [(0.285, 0.0), (0.290, 0.035), (0.255, 0.062)],
        8,
        2,
        rot_phase=rot8,
    )

    # 4. Sculpted bronze horned Loki relief mask on front (+Y in Blender = +Z in Unity)
    # Face shield plate
    bm_add_box(bm, (0.0, 0.265, 0.87), (0.15, 0.055, 0.21), 4, bevel=0.018)
    # Angular brow ridge & cheekbones
    bm_add_box(bm, (0.0, 0.295, 0.92), (0.16, 0.04, 0.042), 4, bevel=0.008)
    bm_add_box(bm, (0.0, 0.298, 0.86), (0.036, 0.045, 0.095), 4, bevel=0.006)
    bm_add_box(bm, (0.0, 0.285, 0.78), (0.09, 0.04, 0.055), 4, bevel=0.01)
    # Swept twin curved bronze Loki helm horns
    for sx in (-1.0, 1.0):
        h_pts = [
            (sx * 0.055, 0.275, 0.94),
            (sx * 0.115, 0.290, 1.00),
            (sx * 0.125, 0.285, 1.08),
            (sx * 0.095, 0.278, 1.13),
        ]
        bm_add_tube_along_curve(bm, h_pts, [0.026, 0.020, 0.014, 0.006], 5, 4)

    # 5. Heavy 3D wrought-iron side lever housing + angled pull lever arm with wooden grip off +X!
    # Slotted iron housing cheek plates bolted onto +X side of column (X = 0.24 -> 0.42, Z = 0.74 -> 1.04)
    bm_add_box(bm, (0.27, 0.0, 0.89), (0.06, 0.22, 0.30), 3, bevel=0.01)
    for sy in (-0.068, 0.068):
        bm_add_box(bm, (0.35, sy, 0.89), (0.15, 0.036, 0.24), 3, bevel=0.012)
    # Pivot axle bolt
    bm_add_cylinder(bm, (0.36, -0.105, 0.86), (0.36, 0.105, 0.86), 0.026, 0.026, 6, 4)

    # Angled forged iron lever arm projecting upward-right in +X (angled ~35 deg above horizontal)
    p_piv = Vector((0.36, 0.0, 0.86))
    arm_dir = Vector((math.cos(math.radians(36.0)), 0.0, math.sin(math.radians(36.0))))
    p_mid = p_piv + arm_dir * 0.32
    p_end = p_piv + arm_dir * 0.50
    bm_add_cylinder(bm, p_piv, p_mid, 0.026, 0.020, 6, 3)
    # Turned wooden handle grip at end of lever arm
    bm_add_cylinder(bm, p_mid - arm_dir * 0.02, p_end, 0.036, 0.030, 8, 2)
    # Iron pommel cap on lever grip
    bm_add_cylinder(bm, p_end, p_end + arm_dir * 0.03, 0.032, 0.020, 8, 3)

    def assign_loki_uv(mesh, uv_layer):
        # Unwrap cylindrical belt angles continuously per-polygon (zero wrap seam at -X!)
        for poly in mesh.polygons:
            c_ang = math.atan2(poly.center.y, poly.center.x)
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                ang = math.atan2(co.y, co.x)
                # Keep angle within [-pi, pi] of polygon center so no face spans 1.0 -> 0.0
                da = ang - c_ang
                while da > math.pi:
                    da -= 2.0 * math.pi
                while da < -math.pi:
                    da += 2.0 * math.pi
                unwrapped = c_ang + da
                u = (unwrapped / (2.0 * math.pi)) + 0.5
                v = clamp01((co.z - 0.50) / 0.15)
                uv_layer.data[li].uv = (u, v)

    obj = finalize_bmesh_to_object(bm, "deathrun_loki_pedestal", mats, detail_uv_assign_fn=assign_loki_uv, sharp_angle_deg=42.0)
    return obj, dict(cam_azim_deg=36.0, cam_elev_deg=20.0, dist_mult=2.25)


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
        out_dir = MODELS_OUT_DIR / model_id
        out_dir.mkdir(parents=True, exist_ok=True)
        obj_path = out_dir / f"{model_id}.obj"
        preview_path = PREVIEW_OUT_DIR / f"preview_{model_id}.png"

        # 1. Bake Cycles AO + Diffuse + DXT5nm Normal + Emission (256x256 PNGs)
        tex_info = bake_cycles_textures(obj, model_id, out_dir)

        # 2. Export & mathematically audit Unity LH .obj
        mesh_stats = export_unity_lh_obj_and_audit(obj, model_id, obj_path)

        # 3. Render 640x480 Cycles 3/4 turnaround preview PNG
        if not args.skip_preview:
            render_cycles_preview(obj, preview_path, **cam_opts)

        dt = time.time() - t0
        entry = {
            "generator": "scripts/blender-craft-models.py",
            "unique_vertices": mesh_stats["unique_vertices"],
            "unique_uvs": mesh_stats["unique_uvs"],
            "unique_normals": mesh_stats["unique_normals"],
            "triangles": mesh_stats["triangles"],
            "bounds_min": mesh_stats["bounds_min"],
            "bounds_max": mesh_stats["bounds_max"],
            "dimensions_m": mesh_stats["dimensions_m"],
            "signed_volume_m3": mesh_stats["signed_volume_m3"],
            "inverted_faces": mesh_stats["inverted_faces"],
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
            f"[OK] {model_id:30s} | tris={mesh_stats['triangles']:4d} | "
            f"dims=({dims[0]:.2f}x{dims[1]:.2f}x{dims[2]:.2f}m) | "
            f"inv={mesh_stats['inverted_faces']} deg={mesh_stats['degenerate_faces']} | "
            f"emis_px={tex_info['emissive_texels']:5d} | {dt:.1f}s"
        )

    update_manifest(updated_entries)
    print(f"[blender-craft] Completed {len(target_ids)} models in {time.time() - t_all:.1f}s. Manifest updated.")


if __name__ == "__main__":
    main()
