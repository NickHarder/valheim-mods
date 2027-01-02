#!/usr/bin/env python3
"""
blender-craft-ui-skin.py
------------------------
Self-contained headless Blender 4/5 script generating:

Part A: 8 high-craft 9-sliced dark-timber & riveted-iron uGUI skin PNGs
        (rendered via 2x supersampled 2.5D heightfield/normal/PBR-shaded NumPy pipeline
        with pure-Python zlib RGBA PNG encoding — zero external pip dependencies):
        -> assets/custom-models/ui-skin/
           1. hub_window_frame.png   (512x512, 9-slice border 64,64,64,64)
           2. hub_card_frame.png     (256x256, 9-slice border 36,36,36,36)
           3. hub_tab_active.png     (256x64,  9-slice border 18,18,18,18)
           4. hub_tab_inactive.png   (256x64,  9-slice border 18,18,18,18)
           5. hub_btn_wood.png       (256x64,  9-slice border 16,16,16,16)
           6. hub_btn_gold_cta.png   (384x72,  9-slice border 22,22,22,22)
           7. hub_header_flourish.png(256x32,  ornamental golden Norse rule)
           8. hub_celtic_roundel.png (64x64,   carved antique-bronze Celtic seal)

Part B: 4 Cycles CPU rendered 3D bas-relief hammered-bronze medallions (256x256 RGBA):
        -> assets/custom-models/ui-crests/
           1. crest_prophunt.png
           2. crest_ttt.png
           3. crest_flood.png
           4. crest_deathrun.png

Usage:
    /Applications/Blender.app/Contents/MacOS/Blender --background --python scripts/blender-craft-ui-skin.py
"""

import math
import os
import struct
import sys
import zlib
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector


# ==============================================================================
# Paths & Constants
# ==============================================================================

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
UI_SKIN_DIR = REPO_ROOT / "assets" / "custom-models" / "ui-skin"
UI_CRESTS_DIR = REPO_ROOT / "assets" / "custom-models" / "ui-crests"


# ==============================================================================
# Pure-Python RGBA PNG Writer (Zero Pillow / External Deps)
# ==============================================================================

def write_rgba_png(filepath: Path, rgba_u8: np.ndarray) -> None:
    """Write an (H, W, 4) uint8 RGBA array to an 8-bit RGBA PNG using stdlib zlib/struct."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    h, w, c = rgba_u8.shape
    assert c == 4 and rgba_u8.dtype == np.uint8

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type)
        crc = zlib.crc32(data, crc) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    # Prepend filter byte 0 (None) to each scanline
    raw = np.empty((h, w * 4 + 1), dtype=np.uint8)
    raw[:, 0] = 0
    raw[:, 1:] = rgba_u8.reshape(h, w * 4)
    compressed = zlib.compress(raw.tobytes(), level=9)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", compressed)
        + _chunk(b"IEND", b"")
    )
    filepath.write_bytes(png_bytes)


# ==============================================================================
# Part A Helpers: Vectorized 2D Noise, SDFs, Wood Grain, Height->Normal PBR Shading
# ==============================================================================

def _hash2(ix: np.ndarray, iy: np.ndarray, seed: int = 0) -> np.ndarray:
    n = (ix.astype(np.int64) * 374761393
         + iy.astype(np.int64) * 668265263
         + np.int64(seed) * 1442695041) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return (n & 0xFFFFFF).astype(np.float32) / float(0xFFFFFF)


def value_noise(x: np.ndarray, y: np.ndarray, seed: int = 0) -> np.ndarray:
    ix = np.floor(x).astype(np.int64)
    iy = np.floor(y).astype(np.int64)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)

    a = _hash2(ix, iy, seed)
    b = _hash2(ix + 1, iy, seed)
    c = _hash2(ix, iy + 1, seed)
    d = _hash2(ix + 1, iy + 1, seed)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def fbm_noise(x: np.ndarray, y: np.ndarray, octaves: int = 4, seed: int = 0) -> np.ndarray:
    val = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for i in range(octaves):
        val += amp * value_noise(x * freq, y * freq, seed + i * 31)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return val / norm


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def sdf_rounded_rect(x: np.ndarray, y: np.ndarray, cx: float, cy: float,
                     hx: float, hy: float, r: float) -> np.ndarray:
    qx = np.abs(x - cx) - (hx - r)
    qy = np.abs(y - cy) - (hy - r)
    out = np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2)
    inside = np.minimum(np.maximum(qx, qy), 0.0)
    return out + inside - r


def sdf_segment(px: np.ndarray, py: np.ndarray,
                ax: float, ay: float, bx: float, by: float) -> np.ndarray:
    pax = px - ax
    pay = py - ay
    bax = bx - ax
    bay = by - ay
    denom = bax * bax + bay * bay + 1e-8
    h = np.clip((pax * bax + pay * bay) / denom, 0.0, 1.0)
    dx = pax - bax * h
    dy = pay - bay * h
    return np.sqrt(dx * dx + dy * dy)


def hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32) / 255.0


def downsample_2x(rgba_f32: np.ndarray) -> np.ndarray:
    """2x2 premultiplied-alpha box filter downsample -> uint8 RGBA."""
    h, w, _ = rgba_f32.shape
    a = np.clip(rgba_f32[..., 3:4], 0.0, 1.0)
    rgb_pre = np.clip(rgba_f32[..., :3], 0.0, 1.0) * a
    pre = np.concatenate([rgb_pre, a], axis=-1)
    pre = pre.reshape(h // 2, 2, w // 2, 2, 4).mean(axis=(1, 3))
    out_a = pre[..., 3:4]
    out_rgb = np.where(out_a > 1e-5, pre[..., :3] / np.maximum(out_a, 1e-5), 0.0)
    out = np.concatenate([np.clip(out_rgb, 0.0, 1.0), np.clip(out_a, 0.0, 1.0)], axis=-1)
    return np.round(out * 255.0).astype(np.uint8)


def shade_surface(
    albedo: np.ndarray,
    height: np.ndarray,
    metallic: np.ndarray,
    roughness: np.ndarray,
    ao: np.ndarray,
    bump_scale: float = 1.6,
    emissive: np.ndarray | None = None,
) -> np.ndarray:
    """Compute crisp 2.5D PBR-inspired studio lighting from heightfield + material maps."""
    # Sobel gradient for smooth accurate normals
    pad = np.pad(height, 1, mode="edge")
    gx = (
        (pad[0:-2, 2:] + 2.0 * pad[1:-1, 2:] + pad[2:, 2:])
        - (pad[0:-2, 0:-2] + 2.0 * pad[1:-1, 0:-2] + pad[2:, 0:-2])
    ) * 0.25 * bump_scale
    gy = (
        (pad[2:, 0:-2] + 2.0 * pad[2:, 1:-1] + pad[2:, 2:])
        - (pad[0:-2, 0:-2] + 2.0 * pad[0:-2, 1:-1] + pad[0:-2, 2:])
    ) * 0.25 * bump_scale

    nx = -gx
    ny = -gy
    nz = np.ones_like(height)
    nlen = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    nx /= nlen
    ny /= nlen
    nz /= nlen

    # Key light (top-left warm Norse torch/sunlight)
    lx1, ly1, lz1 = -0.42, -0.58, 0.70
    llen1 = math.sqrt(lx1 * lx1 + ly1 * ly1 + lz1 * lz1)
    lx1, ly1, lz1 = lx1 / llen1, ly1 / llen1, lz1 / llen1

    # Fill light (bottom-right subtle cool sky)
    lx2, ly2, lz2 = 0.55, 0.45, 0.70
    llen2 = math.sqrt(lx2 * lx2 + ly2 * ly2 + lz2 * lz2)
    lx2, ly2, lz2 = lx2 / llen2, ly2 / llen2, lz2 / llen2

    # View vector (orthographic straight-on +Z)
    vx, vy, vz = 0.0, 0.0, 1.0

    ndotl1 = np.clip(nx * lx1 + ny * ly1 + nz * lz1, 0.0, 1.0)
    ndotl2 = np.clip(nx * lx2 + ny * ly2 + nz * lz2, 0.0, 1.0)

    # Blinn-Phong half-vector specular
    hx1, hy1, hz1 = lx1 + vx, ly1 + vy, lz1 + vz
    hlen1 = math.sqrt(hx1 * hx1 + hy1 * hy1 + hz1 * hz1)
    hx1, hy1, hz1 = hx1 / hlen1, hy1 / hlen1, hz1 / hlen1
    ndoth1 = np.clip(nx * hx1 + ny * hy1 + nz * hz1, 0.0, 1.0)

    hx2, hy2, hz2 = lx2 + vx, ly2 + vy, lz2 + vz
    hlen2 = math.sqrt(hx2 * hx2 + hy2 * hy2 + hz2 * hz2)
    hx2, hy2, hz2 = hx2 / hlen2, hy2 / hlen2, hz2 / hlen2
    ndoth2 = np.clip(nx * hx2 + ny * hy2 + nz * hz2, 0.0, 1.0)

    shininess = np.clip(2.0 / (np.maximum(roughness, 0.08) ** 2.2), 6.0, 180.0)
    spec1 = (ndoth1 ** shininess) * (0.28 + 1.35 * metallic) * (1.15 - 0.75 * roughness)
    spec2 = (ndoth2 ** (shininess * 0.6)) * (0.10 + 0.35 * metallic) * (1.0 - 0.7 * roughness)

    # Diffuse + ambient + tinted metallic specular
    key_col = np.array([1.08, 0.99, 0.87], dtype=np.float32)
    fill_col = np.array([0.74, 0.82, 0.94], dtype=np.float32)
    amb_col = np.array([0.46, 0.42, 0.38], dtype=np.float32)

    diff_weight = (1.0 - 0.52 * metallic)[..., None]
    diffuse = albedo * diff_weight * (
        amb_col * ao[..., None]
        + key_col * (ndotl1 * (0.35 + 0.65 * ao))[..., None] * 0.92
        + fill_col * (ndotl2 * ao)[..., None] * 0.24
    )

    spec_tint = (1.0 - metallic)[..., None] * np.array([1.0, 0.96, 0.90], dtype=np.float32) + metallic[..., None] * np.clip(albedo * 1.45 + 0.14, 0.0, 1.0)
    specular = spec_tint * (
        key_col * spec1[..., None] * 0.82
        + fill_col * spec2[..., None] * 0.30
    ) * (0.35 + 0.65 * ao[..., None])

    # Subtle top-down sheen on metals for classic Valheim UI warmth
    metal_env = albedo * metallic[..., None] * (0.22 + 0.28 * np.clip(-ny * 0.6 + nz * 0.8, 0.0, 1.0))[..., None] * ao[..., None]

    rgb = diffuse + specular + metal_env
    if emissive is not None:
        rgb = rgb + emissive
    return np.clip(rgb, 0.0, 1.0)


def generate_wood_planks(
    x: np.ndarray,
    y: np.ndarray,
    dark_hex: str,
    light_hex: str,
    plank_spacing: float,
    seam_offset: float = 0.0,
    seed: int = 11,
    has_seams: bool = True,
    seam_width: float = 3.2,
    tile_x_period: float | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate authentic dark walnut/oak horizontal planks with fibers & plank seams.
    Returns (albedo RGB, height, ao).
    """
    c_dark = hex_rgb(dark_hex)
    c_light = hex_rgb(light_hex)

    # Plank index for subtle per-plank tone & grain offset
    if has_seams and plank_spacing > 0:
        py_rel = y - seam_offset
        plank_id = np.floor(py_rel / plank_spacing)
        plank_hash = _hash2(plank_id, np.zeros_like(plank_id), seed + 77)
        plank_x_shift = plank_hash * 91.7
    else:
        plank_hash = np.full_like(y, 0.5)
        plank_x_shift = np.zeros_like(y)

    # Stretched horizontal wood grain fibers (fine + medium + subtle organic wave)
    # Using low horizontal frequency so horizontal 9-slice stretching stays super smooth!
    wave = fbm_noise((x + plank_x_shift) * 0.0085, y * 0.045, octaves=3, seed=seed + 3) * 6.5
    grain_coarse = fbm_noise((x + plank_x_shift) * 0.011, (y + wave) * 0.14, octaves=4, seed=seed)
    grain_fine = value_noise((x + plank_x_shift) * 0.025, (y + wave * 0.6) * 0.52, seed=seed + 19)
    fiber = np.sin((y + wave * 1.4) * 0.55 + grain_coarse * 5.2) * 0.5 + 0.5

    t = np.clip(0.50 * grain_coarse + 0.25 * fiber + 0.25 * grain_fine, 0.0, 1.0)
    # Per-plank slight variation (±10%)
    t = np.clip(t * 0.85 + (plank_hash - 0.5) * 0.22 + 0.08, 0.0, 1.0)

    albedo = c_dark * (1.0 - t[..., None]) + c_light * t[..., None]
    height = 0.45 + 0.07 * (grain_coarse - 0.5) + 0.04 * (grain_fine - 0.5) + 0.03 * (fiber - 0.5)
    ao = np.ones_like(x, dtype=np.float32)

    if has_seams and plank_spacing > 0:
        mod_y = np.mod(y - seam_offset, plank_spacing)
        dist_seam = np.minimum(mod_y, plank_spacing - mod_y)
        # Carved V-groove seam
        groove = 1.0 - smoothstep(0.0, seam_width, dist_seam)
        height -= groove * 0.24
        ao *= (1.0 - 0.68 * groove)
        # Subtle beveled lip right below each seam catches key light
        bevel_lip = smoothstep(seam_width * 0.7, seam_width * 2.2, mod_y) * (1.0 - smoothstep(seam_width * 2.2, seam_width * 5.0, mod_y))
        height += bevel_lip * 0.045
        albedo *= (1.0 - 0.35 * groove)[..., None]

    return albedo, height, ao


def stamp_rivet(
    x: np.ndarray,
    y: np.ndarray,
    cx: float,
    cy: float,
    radius: float,
    albedo: np.ndarray,
    height: np.ndarray,
    metallic: np.ndarray,
    roughness: np.ndarray,
    ao: np.ndarray,
    rivet_col: np.ndarray,
    base_h: float = 0.78,
    dome_h: float = 0.26,
) -> None:
    """Stamp a crisp 3D hemisphere metallic rivet dome with dark recessed collar."""
    d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    # Dark collar AO ring around rivet
    collar = smoothstep(radius * 0.85, radius * 1.15, d) * (1.0 - smoothstep(radius * 1.15, radius * 1.65, d))
    ao *= (1.0 - 0.45 * collar)

    # Hemisphere profile
    mask = 1.0 - smoothstep(radius - 1.2, radius + 0.6, d)
    norm_r = np.clip(d / max(radius, 1e-4), 0.0, 1.0)
    dome = np.sqrt(np.maximum(0.0, 1.0 - norm_r * norm_r))

    # Micro hammered irregularity
    hammer = (value_noise(x * 0.45, y * 0.45, seed=int(cx * 3 + cy * 7) & 255) - 0.5) * 0.025
    rivet_h = base_h + dome * dome_h + hammer

    m = mask
    albedo[:] = albedo * (1.0 - m[..., None]) + rivet_col * m[..., None]
    height[:] = height * (1.0 - m) + rivet_h * m
    metallic[:] = metallic * (1.0 - m) + 0.90 * m
    roughness[:] = roughness * (1.0 - m) + 0.24 * m
    ao[:] = ao * (1.0 - m) + (0.72 + 0.28 * dome) * m


def draw_celtic_triquetra_corner(
    x: np.ndarray,
    y: np.ndarray,
    corner_x: float,
    corner_y: float,
    dir_x: float,
    dir_y: float,
    size: float,
    albedo: np.ndarray,
    height: np.ndarray,
    metallic: np.ndarray,
    roughness: np.ndarray,
    ao: np.ndarray,
) -> None:
    """Carve a bold warm-gold triangular Celtic triquetra/knotwork inlay tucked inside a title header corner."""
    # Transform to local [0..1] corner coords where (0,0) is corner apex pointing inward (+u,+v)
    u = (x - corner_x) * dir_x / size
    v = (y - corner_y) * dir_y / size

    # Triangular inlay boundary: u >= 0.03, v >= 0.03, u + v <= 0.99
    d_tri = np.maximum.reduce([0.03 - u, 0.03 - v, (u + v - 0.99) * 0.7071])
    tri_in = 1.0 - smoothstep(-0.018, 0.020, d_tri)

    # Deeply recessed charred-oak inlay bed inside triangle so gold knotwork pops hard!
    bed = 1.0 - smoothstep(-0.055, -0.008, d_tri)
    albedo[:] = albedo * (1.0 - 0.46 * bed[..., None]) + hex_rgb("#160C05") * (0.46 * bed[..., None])
    ao[:] *= (1.0 - 0.56 * bed)
    height[:] -= 0.09 * bed

    # Bold outer triangular warm-gold filigree frame
    tri_rim = (1.0 - smoothstep(0.036, 0.062, np.abs(d_tri + 0.032))) * tri_in
    tri_rim_prof = np.clip(1.0 - np.abs(d_tri + 0.032) / 0.052, 0.0, 1.0) * tri_in

    # Bold interlaced Celtic triquetra & trefoil knotwork inside triangle
    # 3 primary interlocking arcs + central inscribed ring + diagonal corner curl
    c1 = np.abs(np.sqrt((u - 0.25) ** 2 + (v - 0.25) ** 2) - 0.23)
    c2 = np.abs(np.sqrt((u - 0.58) ** 2 + (v - 0.21) ** 2) - 0.25)
    c3 = np.abs(np.sqrt((u - 0.21) ** 2 + (v - 0.58) ** 2) - 0.25)
    c4 = np.abs(np.sqrt((u - 0.37) ** 2 + (v - 0.37) ** 2) - 0.145)
    # Corner knot spine accent
    c5 = sdf_segment(u, v, 0.14, 0.14, 0.50, 0.50)

    d_knot = np.minimum.reduce([c1, c2, c3, c4, c5])
    # Mask knot strictly inside triangle interior with bold carved stroke width
    knot_band = (1.0 - smoothstep(0.028, 0.052, d_knot)) * bed
    # High-relief rounded bevel profile on the gold ribbons
    band_profile = np.sqrt(np.clip(1.0 - (d_knot / 0.048) ** 2, 0.0, 1.0)) * bed

    # Subtle over/under weave modulation along the arcs
    weave_mod = 0.84 + 0.16 * np.sin((u - v) * 26.0) * np.cos((u + v) * 18.0)

    gold_mask = np.clip(np.maximum(tri_rim, knot_band), 0.0, 1.0)
    relief = np.maximum(band_profile * weave_mod, tri_rim_prof)

    gold_dark = hex_rgb("#7A5218")
    gold_mid = hex_rgb("#D8A43E")
    gold_hi = hex_rgb("#FFE18A")
    t1 = np.clip(relief * 2.0, 0.0, 1.0)[..., None]
    t2 = np.clip((relief - 0.5) * 2.0, 0.0, 1.0)[..., None]
    col = np.where(
        relief[..., None] < 0.5,
        gold_dark * (1.0 - t1) + gold_mid * t1,
        gold_mid * (1.0 - t2) + gold_hi * t2,
    )

    albedo[:] = albedo * (1.0 - gold_mask[..., None]) + col * gold_mask[..., None]
    height[:] = height * (1.0 - gold_mask) + (0.60 + 0.22 * relief) * gold_mask
    metallic[:] = metallic * (1.0 - gold_mask) + 0.90 * gold_mask
    roughness[:] = roughness * (1.0 - gold_mask) + 0.24 * gold_mask
    ao[:] = ao * (1.0 - gold_mask) + (0.82 + 0.18 * relief) * gold_mask


# ==============================================================================
# Part A Generators: 8 9-Sliced Dark-Timber & Riveted-Iron uGUI Skin PNGs
# ==============================================================================

def craft_hub_window_frame() -> None:
    """1. hub_window_frame.png (512x512 RGBA, 9-slice border 64,64,64,64)."""
    W, H = 1024, 1024  # 2x SSAA -> 512x512
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # Outer shape (rounded corners r=24 in 2x space -> 12px at 512)
    d_outer = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 4.0, H * 0.5 - 4.0, 24.0)
    alpha = 1.0 - smoothstep(-1.5, 1.5, d_outer)

    # 1. Deepened dark-walnut -> rich charred-oak horizontal planks with +30% deeper bevel shadows & contrast!
    # Seams at 128, 256, 384, 512, 640, 768, 896 — aligns seamlessly with 64px 9-slice border!
    albedo, height, ao = generate_wood_planks(
        xx, yy, "#1D1008", "#472B19", plank_spacing=128.0, seam_offset=0.0, seed=17, seam_width=7.4
    )
    # Pronounced 3D chamfered plank bevel profile (top sunlit oak lip + grounded lower plank shadow)
    plank_id = np.floor(yy / 128.0)
    plank_v = np.mod(yy, 128.0) / 128.0
    plank_top_lip = smoothstep(0.04, 0.12, plank_v) * (1.0 - smoothstep(0.12, 0.24, plank_v))
    plank_bot_sh = smoothstep(0.76, 0.95, plank_v)
    plank_tone = 0.88 + 0.24 * _hash2(plank_id, np.ones_like(plank_id), 193)
    char_fiber = np.sin(yy * 0.58 + fbm_noise(xx * 0.010, yy * 0.09, octaves=3, seed=23) * 5.8) * 0.5 + 0.5
    albedo = np.clip(albedo * plank_tone[..., None] * (0.85 + 0.28 * char_fiber[..., None]), 0.0, 1.0)
    height += (char_fiber - 0.5) * 0.058 + plank_top_lip * 0.085 - plank_bot_sh * 0.065
    ao *= (1.0 - 0.24 * plank_bot_sh)
    metallic = np.full((H, W), 0.05, dtype=np.float32)
    roughness = np.full((H, W), 0.62, dtype=np.float32)

    # Deepened recessed inner-frame drop shadow strictly inside 64px border (=128px in 2x) so center [128..896] stretches cleanly!
    d_inner_panel = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 44.0, H * 0.5 - 44.0, 12.0)
    in_panel = 1.0 - smoothstep(-2.0, 2.0, d_inner_panel)
    inner_shadow = smoothstep(-82.0, 0.0, d_inner_panel) * in_panel
    inner_lip_trench = smoothstep(-18.0, 0.0, d_inner_panel) * in_panel
    top_cast = (1.0 - smoothstep(42.0, 118.0, yy)) * in_panel
    left_cast = (1.0 - smoothstep(42.0, 108.0, xx)) * in_panel
    ao *= (1.0 - 0.54 * inner_shadow - 0.24 * inner_lip_trench - 0.18 * top_cast - 0.14 * left_cast)
    ao = np.clip(ao, 0.16, 1.0)
    albedo *= (1.0 - 0.20 * inner_shadow)[..., None]
    height -= 0.09 * inner_lip_trench

    # 2. Chunky Hammered Forged-Iron + Engraved Antique-Bronze Perimeter Frame (~40px in 2x = 20px at 512, +30% bevel contrast!)
    in_frame = (1.0 - smoothstep(-1.5, 1.5, d_outer)) * smoothstep(-2.0, 2.0, d_inner_panel)
    frame_dist_out = np.clip(-d_outer, 0.0, 48.0)
    frame_dist_in = np.clip(d_inner_panel, 0.0, 48.0)

    hammer_n = fbm_noise(xx * 0.10, yy * 0.10, octaves=3, seed=41)
    hammer_fine = value_noise(xx * 0.24, yy * 0.24, seed=47)
    iron_col = hex_rgb("#1B1817") * (0.80 + 0.44 * hammer_n[..., None])
    bronze_track_col = hex_rgb("#5A3B20") * (0.80 + 0.44 * hammer_n[..., None])
    gold_molding_col = hex_rgb("#D6A24C") * (0.86 + 0.28 * hammer_n[..., None])

    # Deep carved Norse crosshatch diamond engraving along bronze mid-track (frame_dist_out in 14..32)
    in_engrave = smoothstep(12.5, 15.5, frame_dist_out) * (1.0 - smoothstep(29.5, 32.5, frame_dist_out))
    diag1 = np.abs(np.sin((xx + yy) * 0.22))
    diag2 = np.abs(np.sin((xx - yy) * 0.22))
    crosshatch = (1.0 - smoothstep(0.0, 0.38, np.minimum(diag1, diag2))) * in_engrave

    is_iron_rim = (1.0 - smoothstep(10.5, 13.5, frame_dist_out)) * in_frame
    iron_rim_prof = np.sin(np.clip(frame_dist_out / 12.5, 0.0, 1.0) * math.pi)
    is_gold_hairline = (1.0 - smoothstep(6.0, 9.5, frame_dist_in)) * in_frame
    gold_bead_prof = np.sin(np.clip(frame_dist_in / 8.0, 0.0, 1.0) * math.pi)
    is_mid_track = np.clip(in_frame - is_iron_rim - is_gold_hairline, 0.0, 1.0)

    # Crisp dark recessed bevel channels separating outer forged-iron rim, mid bronze track & inner gold bead!
    trench_out = (1.0 - smoothstep(0.0, 3.6, np.abs(frame_dist_out - 12.5))) * in_frame
    trench_in = (1.0 - smoothstep(0.0, 3.2, np.abs(frame_dist_in - 8.2))) * in_frame

    frame_h = (
        (0.76 + 0.16 * iron_rim_prof) * is_iron_rim
        + (0.68 - 0.14 * crosshatch) * is_mid_track
        + (0.76 + 0.16 * gold_bead_prof) * is_gold_hairline
        - 0.14 * np.maximum(trench_out, trench_in)
        + (0.045 * (hammer_n - 0.5) + 0.025 * (hammer_fine - 0.5)) * in_frame
    )
    frame_col = (
        (iron_col * (0.85 + 0.42 * iron_rim_prof[..., None])) * is_iron_rim[..., None]
        + (bronze_track_col * (1.0 - 0.25 * crosshatch[..., None])) * is_mid_track[..., None]
        + gold_molding_col * is_gold_hairline[..., None]
    )
    frame_met = 0.90 * is_iron_rim + 0.52 * is_mid_track + 0.90 * is_gold_hairline
    frame_rough = 0.30 * is_iron_rim + 0.44 * is_mid_track + 0.22 * is_gold_hairline
    frame_ao = np.clip(1.0 - 0.48 * crosshatch - 0.46 * trench_out - 0.40 * trench_in, 0.20, 1.0)

    albedo = albedo * (1.0 - in_frame[..., None]) + frame_col * in_frame[..., None]
    height = height * (1.0 - in_frame) + frame_h * in_frame
    metallic = metallic * (1.0 - in_frame) + frame_met * in_frame
    roughness = roughness * (1.0 - in_frame) + frame_rough * in_frame
    ao = ao * (1.0 - in_frame) + frame_ao * in_frame

    # 3. Bold Carved Warm-Gold Celtic Triquetra/Knotwork Inlays in TOP-LEFT and TOP-RIGHT title header corners
    # Strictly inside the 64px border (128px in 2x): anchored at (40, 40) with size 87 -> ends at 127px!
    draw_celtic_triquetra_corner(xx, yy, 40.0, 40.0, 1.0, 1.0, 87.0, albedo, height, metallic, roughness, ao)
    draw_celtic_triquetra_corner(xx, yy, W - 40.0, 40.0, -1.0, 1.0, 87.0, albedo, height, metallic, roughness, ao)

    # 4. Crisp Chunky Hammered-Iron Corner L-Brackets with Bold Metallic Rivets at all 4 corners
    # Strictly inside 126px (=63px at 512, cleanly within 64px 9-slice border!)
    bracket_iron = hex_rgb("#35312F")
    rivet_iron = hex_rgb("#9B958E")
    arm_len = 124.0
    arm_thick = 42.0

    for cx, cy, sx, sy in [
        (4.0, 4.0, 1.0, 1.0),
        (W - 4.0, 4.0, -1.0, 1.0),
        (4.0, H - 4.0, 1.0, -1.0),
        (W - 4.0, H - 4.0, -1.0, -1.0),
    ]:
        lx = (xx - cx) * sx
        ly = (yy - cy) * sy
        # Keep top corners' inner gusset compact so the bold golden Celtic triquetra inlays show clearly!
        gusset_mult = 1.18 if sy > 0 else 1.44
        d_h_arm = sdf_rounded_rect(lx, ly, arm_len * 0.5, arm_thick * 0.5, arm_len * 0.5, arm_thick * 0.5, 7.0)
        d_v_arm = sdf_rounded_rect(lx, ly, arm_thick * 0.5, arm_len * 0.5, arm_thick * 0.5, arm_len * 0.5, 7.0)
        d_gusset = np.maximum.reduce([-lx, -ly, (lx + ly - arm_thick * gusset_mult) * 0.7071])
        d_br = np.minimum(np.minimum(d_h_arm, d_v_arm), d_gusset)
        d_br = np.maximum(d_br, d_outer)

        # Deepened crisp drop shadow under bracket onto wood/frame
        sh_mask = (1.0 - smoothstep(0.0, 14.0, d_br)) * smoothstep(-1.0, 2.0, d_br)
        ao *= (1.0 - 0.72 * sh_mask)

        br_mask = 1.0 - smoothstep(-1.5, 1.5, d_br)
        br_bevel = smoothstep(0.0, 9.5, -d_br)
        br_h = 0.88 + 0.16 * br_bevel + 0.048 * (hammer_n - 0.5)
        br_col = bracket_iron * (0.82 + 0.42 * hammer_n[..., None]) * (0.78 + 0.36 * br_bevel[..., None])

        albedo = albedo * (1.0 - br_mask[..., None]) + br_col * br_mask[..., None]
        height = height * (1.0 - br_mask) + br_h * br_mask
        metallic = metallic * (1.0 - br_mask) + 0.94 * br_mask
        roughness = roughness * (1.0 - br_mask) + 0.24 * br_mask
        ao = ao * (1.0 - br_mask) + (0.80 + 0.20 * br_bevel) * br_mask

        # 3 Bold Metallic Dome Rivets per corner bracket (apex + horizontal arm + vertical arm)
        for rx_l, ry_l, rr in [(21.0, 21.0, 11.4), (96.0, 21.0, 9.8), (21.0, 96.0, 9.8)]:
            stamp_rivet(
                xx, yy, cx + sx * rx_l, cy + sy * ry_l, rr,
                albedo, height, metallic, roughness, ao, rivet_iron, base_h=0.96, dome_h=0.42
            )

    rgb = shade_surface(albedo, height, metallic, roughness, ao, bump_scale=2.65)
    rgba = np.concatenate([rgb, alpha[..., None]], axis=-1)
    write_rgba_png(UI_SKIN_DIR / "hub_window_frame.png", downsample_2x(rgba))


def craft_hub_card_frame() -> None:
    """2. hub_card_frame.png (256x256 RGBA, 9-slice border 36,36,36,36)."""
    W, H = 512, 512  # 2x SSAA -> 256x256
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    d_outer = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 2.0, H * 0.5 - 2.0, 14.0)
    alpha = 1.0 - smoothstep(-1.2, 1.2, d_outer)

    # Recessed darker smoked-oak planks; 4 even planks in center [72..440] -> spacing = 92px in 2x
    albedo, height, ao = generate_wood_planks(
        xx, yy, "#1A100A", "#301F13", plank_spacing=92.0, seam_offset=72.0, seed=29, seam_width=3.4
    )
    metallic = np.full((H, W), 0.04, dtype=np.float32)
    roughness = np.full((H, W), 0.74, dtype=np.float32)

    # Recessed inner drop shadow along top/left (stronger) and bottom/right (softer), strictly within 72px border!
    d_inner = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 18.0, H * 0.5 - 18.0, 6.0)
    recess_all = smoothstep(-34.0, 0.0, d_inner) * (1.0 - smoothstep(-1.0, 1.5, d_inner))
    top_sh = (1.0 - smoothstep(16.0, 64.0, yy)) * (1.0 - smoothstep(-1.0, 1.5, d_inner))
    left_sh = (1.0 - smoothstep(16.0, 56.0, xx)) * (1.0 - smoothstep(-1.0, 1.5, d_inner))
    ao *= (1.0 - 0.34 * recess_all - 0.24 * top_sh - 0.16 * left_sh)
    ao = np.clip(ao, 0.22, 1.0)

    # Dark wrought-iron & aged-bronze perimeter trim (~16px in 2x = 8px at 256)
    in_trim = (1.0 - smoothstep(-1.2, 1.2, d_outer)) * smoothstep(-1.5, 1.5, d_inner)
    hammer_n = fbm_noise(xx * 0.12, yy * 0.12, octaves=3, seed=53)
    trim_dist_in = np.clip(d_inner, 0.0, 20.0)
    is_inner_bevel = (1.0 - smoothstep(2.5, 5.5, trim_dist_in)) * in_trim

    iron_trim_col = hex_rgb("#2E2621") * (0.85 + 0.30 * hammer_n[..., None])
    bronze_edge_col = hex_rgb("#785B38") * (0.88 + 0.24 * hammer_n[..., None])
    trim_col = iron_trim_col * (1.0 - is_inner_bevel[..., None]) + bronze_edge_col * is_inner_bevel[..., None]
    trim_h = (0.70 + 0.05 * is_inner_bevel + 0.03 * (hammer_n - 0.5)) * in_trim

    albedo = albedo * (1.0 - in_trim[..., None]) + trim_col * in_trim[..., None]
    height = height * (1.0 - in_trim) + trim_h * in_trim
    metallic = metallic * (1.0 - in_trim) + (0.78 + 0.10 * is_inner_bevel) * in_trim
    roughness = roughness * (1.0 - in_trim) + (0.40 - 0.08 * is_inner_bevel) * in_trim
    ao = ao * (1.0 - in_trim) + (0.86 + 0.14 * is_inner_bevel) * in_trim

    # 4 Riveted Wrought-Iron Corner L-Gussets strictly inside 36px (=72px in 2x) border!
    gusset_col = hex_rgb("#393533")
    rivet_col = hex_rgb("#706B67")
    arm_len = 66.0
    arm_thick = 20.0

    for cx, cy, sx, sy in [
        (2.0, 2.0, 1.0, 1.0),
        (W - 2.0, 2.0, -1.0, 1.0),
        (2.0, H - 2.0, 1.0, -1.0),
        (W - 2.0, H - 2.0, -1.0, -1.0),
    ]:
        lx = (xx - cx) * sx
        ly = (yy - cy) * sy
        d_h = sdf_rounded_rect(lx, ly, arm_len * 0.5, arm_thick * 0.5, arm_len * 0.5, arm_thick * 0.5, 4.0)
        d_v = sdf_rounded_rect(lx, ly, arm_thick * 0.5, arm_len * 0.5, arm_thick * 0.5, arm_len * 0.5, 4.0)
        d_g = np.maximum.reduce([-lx, -ly, (lx + ly - arm_thick * 1.55) * 0.7071])
        d_br = np.maximum(np.minimum(np.minimum(d_h, d_v), d_g), d_outer)

        sh = (1.0 - smoothstep(0.0, 7.0, d_br)) * smoothstep(-1.0, 1.5, d_br)
        ao *= (1.0 - 0.50 * sh)

        m = 1.0 - smoothstep(-1.2, 1.2, d_br)
        bev = smoothstep(0.0, 5.0, -d_br)
        albedo = albedo * (1.0 - m[..., None]) + (gusset_col * (0.85 + 0.30 * hammer_n[..., None])) * m[..., None]
        height = height * (1.0 - m) + (0.78 + 0.06 * bev) * m
        metallic = metallic * (1.0 - m) + 0.88 * m
        roughness = roughness * (1.0 - m) + 0.34 * m
        ao = ao * (1.0 - m) + (0.85 + 0.15 * bev) * m

        for rx_l, ry_l, rr in [(13.0, 13.0, 5.8), (50.0, 10.5, 4.8), (10.5, 50.0, 4.8)]:
            stamp_rivet(
                xx, yy, cx + sx * rx_l, cy + sy * ry_l, rr,
                albedo, height, metallic, roughness, ao, rivet_col, base_h=0.83, dome_h=0.22
            )

    rgb = shade_surface(albedo, height, metallic, roughness, ao, bump_scale=1.8)
    rgba = np.concatenate([rgb, alpha[..., None]], axis=-1)
    write_rgba_png(UI_SKIN_DIR / "hub_card_frame.png", downsample_2x(rgba))


def craft_hub_tab_active() -> None:
    """3. hub_tab_active.png (256x64 RGBA, 9-slice border 18,18,18,18)."""
    W, H = 512, 128  # 2x SSAA -> 256x64
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # Leave 6px outer margin in 2x (3px at 256) for genuine golden outer glow halo!
    d_body = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 7.0, H * 0.5 - 7.0, 14.0)
    body_alpha = 1.0 - smoothstep(-1.2, 1.2, d_body)

    # Warm amber-oak wood fill (deep rich walnut-amber so cream/white tab text has crisp contrast)
    albedo, height, ao = generate_wood_planks(
        xx, yy, "#42250C", "#6B3F15", plank_spacing=0.0, seed=61, has_seams=False
    )
    # Warm vertical/center sheen inside wood
    v_glow = 1.0 - np.abs((yy / H) - 0.44) * 1.15
    albedo = np.clip(albedo * (0.84 + 0.28 * np.clip(v_glow, 0.0, 1.0)[..., None]), 0.0, 1.0)
    metallic = np.full((H, W), 0.12, dtype=np.float32)
    roughness = np.full((H, W), 0.56, dtype=np.float32)

    # Crisp burnished gold beveled outer & inner glowing rim (#E6A238 -> #FFD878)
    d_inner = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 15.0, H * 0.5 - 15.0, 9.0)
    in_rim = body_alpha * smoothstep(-1.5, 1.5, d_inner)
    rim_profile = np.sin(np.clip(-d_body / 8.0, 0.0, 1.0) * math.pi)

    gold_mid = hex_rgb("#C98324")
    gold_hi = hex_rgb("#F7CC6B")
    rim_col = gold_mid * (1.0 - rim_profile[..., None]) + gold_hi * rim_profile[..., None]

    albedo = albedo * (1.0 - in_rim[..., None]) + rim_col * in_rim[..., None]
    height = height * (1.0 - in_rim) + (0.72 + 0.14 * rim_profile) * in_rim
    metallic = metallic * (1.0 - in_rim) + 0.88 * in_rim
    roughness = roughness * (1.0 - in_rim) + 0.24 * in_rim

    # Inner glowing golden hairline & soft inner warm glow
    in_glow_line = (1.0 - smoothstep(0.0, 3.5, np.abs(d_inner + 3.0))) * (1.0 - smoothstep(-1.0, 1.0, d_inner))
    emissive = np.zeros((H, W, 3), dtype=np.float32)
    emissive += hex_rgb("#E89B2E") * (0.14 * in_rim + 0.14 * in_glow_line)[..., None]

    # Subtle corner bronze-iron rivets strictly inside 18px (=36px in 2x) border
    rivet_col = hex_rgb("#B8863E")
    for rx, ry in [(21.0, 21.0), (W - 21.0, 21.0), (21.0, H - 21.0), (W - 21.0, H - 21.0)]:
        stamp_rivet(xx, yy, rx, ry, 4.0, albedo, height, metallic, roughness, ao, rivet_col, base_h=0.76, dome_h=0.18)

    rgb = shade_surface(albedo, height, metallic, roughness, ao, bump_scale=1.6, emissive=emissive)

    # Outer golden glow halo outside d_body > 0
    halo = np.exp(-np.maximum(d_body, 0.0) * 0.42) * (1.0 - body_alpha) * 0.62
    halo = np.where(d_body > 7.5, 0.0, halo)
    halo_col = hex_rgb("#E89E32")

    out_a = np.clip(body_alpha + halo, 0.0, 1.0)
    out_rgb = np.where(
        out_a[..., None] > 1e-4,
        (rgb * body_alpha[..., None] + halo_col * halo[..., None]) / np.maximum(out_a[..., None], 1e-4),
        0.0,
    )
    rgba = np.concatenate([np.clip(out_rgb, 0.0, 1.0), out_a[..., None]], axis=-1)
    write_rgba_png(UI_SKIN_DIR / "hub_tab_active.png", downsample_2x(rgba))


def craft_hub_tab_inactive() -> None:
    """4. hub_tab_inactive.png (256x64 RGBA, 9-slice border 18,18,18,18)."""
    W, H = 512, 128  # 2x SSAA -> 256x64
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # Match active tab body bounds so tabs align pixel-perfectly side-by-side!
    d_body = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 7.0, H * 0.5 - 7.0, 14.0)
    alpha = 1.0 - smoothstep(-1.2, 1.2, d_body)

    albedo, height, ao = generate_wood_planks(
        xx, yy, "#281A10", "#422C1C", plank_spacing=0.0, seed=73, has_seams=False
    )
    # Enhance subtle horizontal oak grain fiber relief
    oak_fiber = np.sin(yy * 0.65 + fbm_noise(xx * 0.015, yy * 0.10, octaves=3, seed=77) * 5.0) * 0.5 + 0.5
    height += (oak_fiber - 0.5) * 0.055
    albedo = np.clip(albedo * (0.92 + 0.16 * oak_fiber[..., None]), 0.0, 1.0)
    metallic = np.full((H, W), 0.06, dtype=np.float32)
    roughness = np.full((H, W), 0.70, dtype=np.float32)

    # Recessed top inner shadow
    d_inner = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 17.0, H * 0.5 - 17.0, 8.0)
    top_sh = (1.0 - smoothstep(16.0, 44.0, yy)) * (1.0 - smoothstep(-1.0, 1.5, d_inner))
    ao *= (1.0 - 0.30 * top_sh)

    # Dark-bronze hammered double-beveled trim
    in_rim = alpha * smoothstep(-1.5, 1.5, d_inner)
    hammer_n = fbm_noise(xx * 0.14, yy * 0.14, octaves=3, seed=81)
    rim_profile = np.sin(np.clip(-d_body / 10.0, 0.0, 1.0) * math.pi)
    rim_col = (hex_rgb("#35271C") * (1.0 - rim_profile[..., None]) + hex_rgb("#785C3C") * rim_profile[..., None]) * (0.86 + 0.28 * hammer_n[..., None])

    albedo = albedo * (1.0 - in_rim[..., None]) + rim_col * in_rim[..., None]
    height = height * (1.0 - in_rim) + (0.70 + 0.12 * rim_profile) * in_rim
    metallic = metallic * (1.0 - in_rim) + 0.82 * in_rim
    roughness = roughness * (1.0 - in_rim) + 0.36 * in_rim

    # Crisp dark-bronze corner rivets inside 18px border
    rivet_col = hex_rgb("#7E6445")
    for rx, ry in [(22.0, 22.0), (W - 22.0, 22.0), (22.0, H - 22.0), (W - 22.0, H - 22.0)]:
        stamp_rivet(xx, yy, rx, ry, 4.6, albedo, height, metallic, roughness, ao, rivet_col, base_h=0.76, dome_h=0.20)

    rgb = shade_surface(albedo, height, metallic, roughness, ao, bump_scale=1.6)
    rgba = np.concatenate([rgb, alpha[..., None]], axis=-1)
    write_rgba_png(UI_SKIN_DIR / "hub_tab_inactive.png", downsample_2x(rgba))


def craft_hub_btn_wood() -> None:
    """5. hub_btn_wood.png (256x64 RGBA, 9-slice border 16,16,16,16)."""
    W, H = 512, 128  # 2x SSAA -> 256x64
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    d_outer = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 2.0, H * 0.5 - 2.0, 12.0)
    alpha = 1.0 - smoothstep(-1.2, 1.2, d_outer)

    # Richer dark-oak carved timber fill (#2F1B0D -> #5B371E) with pronounced horizontal oak grain
    # & +30% deeper bevel contrast so buttons have chunky, tactile depth!
    albedo, height, ao = generate_wood_planks(
        xx, yy, "#2F1B0D", "#5B371E", plank_spacing=0.0, seed=91, has_seams=False
    )
    oak_fiber = np.sin(yy * 0.74 + fbm_noise(xx * 0.015, yy * 0.12, octaves=3, seed=95) * 5.6) * 0.5 + 0.5
    oak_fine = value_noise(xx * 0.032, yy * 0.58, seed=99)
    height += (oak_fiber - 0.5) * 0.10 + (oak_fine - 0.5) * 0.038
    albedo = np.clip(albedo * (0.84 + 0.28 * oak_fiber[..., None] + 0.08 * (oak_fine - 0.5)[..., None]), 0.0, 1.0)
    metallic = np.full((H, W), 0.05, dtype=np.float32)
    roughness = np.full((H, W), 0.58, dtype=np.float32)

    # Chunky carved wood top specular bevel, deep recessed rim AO shadow, & grounded bottom shadow
    d_inner = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 14.0, H * 0.5 - 14.0, 6.5)
    in_wood = 1.0 - smoothstep(-1.2, 1.2, d_inner)
    wood_bevel = smoothstep(0.0, 16.0, -d_inner) * in_wood
    recess_edge = (1.0 - smoothstep(0.0, 12.5, -d_inner)) * in_wood
    top_cast = (1.0 - smoothstep(13.0, 30.0, yy)) * in_wood
    height += wood_bevel * 0.24 - recess_edge * 0.08
    v_grad = 1.0 - (yy / H)
    albedo = np.clip(albedo * (0.70 + 0.42 * v_grad[..., None]), 0.0, 1.0)
    ao *= (0.64 + 0.36 * smoothstep(0.0, 22.0, H - yy)) * (1.0 - 0.48 * recess_edge - 0.20 * top_cast)
    ao = np.clip(ao, 0.18, 1.0)

    # Chunky hammered forged-iron & burnished antique-bronze perimeter trim (~12px in 2x = 6px at 256)
    in_frame = alpha * smoothstep(-1.2, 1.2, d_inner)
    hammer_n = fbm_noise(xx * 0.16, yy * 0.16, octaves=3, seed=97)
    rim_prof = np.sin(np.clip(-d_outer / 12.0, 0.0, 1.0) * math.pi)
    inner_bronze = (1.0 - smoothstep(0.0, 4.2, np.clip(d_inner, 0.0, 12.0))) * in_frame
    iron_dark = hex_rgb("#181616")
    iron_edge = hex_rgb("#58524D")
    bronze_accent = hex_rgb("#966E3A")
    iron_base = (iron_dark * (1.0 - rim_prof[..., None]) + iron_edge * rim_prof[..., None]) * (0.82 + 0.38 * hammer_n[..., None])
    frame_col = iron_base * (1.0 - 0.72 * inner_bronze[..., None]) + (bronze_accent * (0.86 + 0.28 * hammer_n[..., None])) * (0.72 * inner_bronze[..., None])

    albedo = albedo * (1.0 - in_frame[..., None]) + frame_col * in_frame[..., None]
    height = height * (1.0 - in_frame) + (0.78 + 0.20 * rim_prof + 0.04 * (hammer_n - 0.5)) * in_frame
    metallic = metallic * (1.0 - in_frame) + 0.90 * in_frame
    roughness = roughness * (1.0 - in_frame) + 0.26 * in_frame
    ao = ao * (1.0 - in_frame) + (0.78 + 0.22 * rim_prof) * in_frame

    # 4 crisp bold forged-iron corner dome rivets strictly inside 16px (=32px in 2x) border
    rivet_col = hex_rgb("#8B857F")
    for rx, ry in [(19.0, 19.0), (W - 19.0, 19.0), (19.0, H - 19.0), (W - 19.0, H - 19.0)]:
        stamp_rivet(xx, yy, rx, ry, 5.2, albedo, height, metallic, roughness, ao, rivet_col, base_h=0.88, dome_h=0.34)

    rgb = shade_surface(albedo, height, metallic, roughness, ao, bump_scale=2.45)
    rgba = np.concatenate([rgb, alpha[..., None]], axis=-1)
    write_rgba_png(UI_SKIN_DIR / "hub_btn_wood.png", downsample_2x(rgba))


def craft_hub_btn_gold_cta() -> None:
    """6. hub_btn_gold_cta.png (384x72 RGBA, 9-slice border 22,22,22,22)."""
    W, H = 768, 144  # 2x SSAA -> 384x72
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # 6px outer aura margin in 2x (3px at 384)
    d_body = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 8.0, H * 0.5 - 8.0, 14.0)
    body_alpha = 1.0 - smoothstep(-1.2, 1.2, d_body)

    # Rich deepened hammered-bronze-gold hero fill (-10% luminance vs R2 so white-gold serif text POPS!)
    albedo, height, ao = generate_wood_planks(
        xx, yy, "#472909", "#744711", plank_spacing=0.0, seed=107, has_seams=False
    )
    hammer_n = fbm_noise(xx * 0.12, yy * 0.12, octaves=3, seed=113)
    v_sheen = np.exp(-(((yy / H) - 0.36) / 0.38) ** 2)
    albedo = np.clip(albedo * (0.76 + 0.24 * v_sheen[..., None]) + hex_rgb("#9E6818") * 0.05 * v_sheen[..., None], 0.0, 1.0)
    height += (hammer_n - 0.5) * 0.06
    metallic = np.full((H, W), 0.48, dtype=np.float32)
    roughness = np.full((H, W), 0.38, dtype=np.float32)

    # Crisp metallic beveled double border (#C48724 -> #F7CE6E) with sharp inner recess shadow
    d_inner = sdf_rounded_rect(xx, yy, W * 0.5, H * 0.5, W * 0.5 - 20.0, H * 0.5 - 20.0, 8.0)
    in_recess = (1.0 - smoothstep(-1.0, 1.5, d_inner)) * smoothstep(-14.0, -1.0, d_inner)
    ao *= (1.0 - 0.28 * in_recess)
    in_border = body_alpha * smoothstep(-1.5, 1.5, d_inner)
    border_t = np.clip(-d_body / 12.0, 0.0, 1.0)
    ridge = np.abs(np.sin(border_t * math.pi * 1.5))
    groove = np.exp(-((border_t - 0.55) / 0.10) ** 2)

    gold_bright = hex_rgb("#F7CE6E")
    gold_rich = hex_rgb("#A66F1B")
    border_col = gold_rich * (1.0 - ridge[..., None]) + gold_bright * ridge[..., None]
    border_col *= (1.0 - 0.62 * groove)[..., None]

    albedo = albedo * (1.0 - in_border[..., None]) + border_col * in_border[..., None]
    height = height * (1.0 - in_border) + (0.74 + 0.18 * ridge - 0.16 * groove) * in_border
    metallic = metallic * (1.0 - in_border) + 0.92 * in_border
    roughness = roughness * (1.0 - in_border) + 0.22 * in_border
    ao = ao * (1.0 - in_border) + (1.0 - 0.48 * groove) * in_border

    # Wrought-iron left & right diamond end-cap studs (strictly within 22px = 44px in 2x!)
    iron_dark = hex_rgb("#35302C")
    iron_stud = hex_rgb("#887E74")
    for dx_c in [22.0, W - 22.0]:
        dy_c = H * 0.5
        # Diamond plate rotated 45 deg
        d_diam = (np.abs(xx - dx_c) + np.abs(yy - dy_c)) * 0.7071 - 15.5
        sh = (1.0 - smoothstep(0.0, 5.0, d_diam)) * smoothstep(-1.0, 1.5, d_diam)
        ao *= (1.0 - 0.48 * sh)
        dm = 1.0 - smoothstep(-1.2, 1.2, d_diam)
        dbev = smoothstep(0.0, 5.0, -d_diam)
        albedo = albedo * (1.0 - dm[..., None]) + (iron_dark * (0.85 + 0.30 * dbev[..., None])) * dm[..., None]
        height = height * (1.0 - dm) + (0.84 + 0.12 * dbev) * dm
        metallic = metallic * (1.0 - dm) + 0.90 * dm
        roughness = roughness * (1.0 - dm) + 0.30 * dm
        stamp_rivet(xx, yy, dx_c, dy_c, 6.2, albedo, height, metallic, roughness, ao, iron_stud, base_h=0.90, dome_h=0.22)

    # Tiny gold-iron corner rivets strictly within 22px (=44px in 2x)
    for rx, ry in [(26.0, 24.0), (W - 26.0, 24.0), (26.0, H - 24.0), (W - 26.0, H - 24.0)]:
        stamp_rivet(xx, yy, rx, ry, 4.2, albedo, height, metallic, roughness, ao, hex_rgb("#C99640"), base_h=0.80, dome_h=0.18)

    emissive = hex_rgb("#E59B2C") * (0.10 * in_border * (1.0 - groove))[..., None]
    rgb = shade_surface(albedo, height, metallic, roughness, ao, bump_scale=1.7, emissive=emissive)

    # Soft warm golden outer aura
    halo = np.exp(-np.maximum(d_body, 0.0) * 0.40) * (1.0 - body_alpha) * 0.56
    halo = np.where(d_body > 8.0, 0.0, halo)
    halo_col = hex_rgb("#E59E32")

    out_a = np.clip(body_alpha + halo, 0.0, 1.0)
    out_rgb = np.where(
        out_a[..., None] > 1e-4,
        (rgb * body_alpha[..., None] + halo_col * halo[..., None]) / np.maximum(out_a[..., None], 1e-4),
        0.0,
    )
    rgba = np.concatenate([np.clip(out_rgb, 0.0, 1.0), out_a[..., None]], axis=-1)
    write_rgba_png(UI_SKIN_DIR / "hub_btn_gold_cta.png", downsample_2x(rgba))


def craft_hub_header_flourish() -> None:
    """7. hub_header_flourish.png (256x32 RGBA) — Golden Norse spearhead & diamond rule (───◇)."""
    W, H = 512, 64  # 2x SSAA -> 256x32
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cy = H * 0.5

    # Tapered horizontal spearhead rule from x=18 to x=394
    t_line = np.clip((xx - 18.0) / (394.0 - 18.0), 0.0, 1.0)
    half_thick = 1.6 + 3.6 * smoothstep(0.0, 0.25, t_line) * (1.0 - 0.35 * smoothstep(0.75, 1.0, t_line))
    d_line = np.where((xx >= 18.0) & (xx <= 394.0), np.abs(yy - cy) - half_thick, 999.0)
    # Tapered left spearhead tip
    d_tip = np.abs(yy - cy) + np.maximum(0.0, 22.0 - xx) * 0.35 - 3.5
    d_tip = np.where(xx <= 26.0, d_tip, 999.0)
    d_rule = np.minimum(d_line, d_tip)

    # Small bead collar before diamond at x=402
    d_bead = np.sqrt(((xx - 402.0) * 1.3) ** 2 + (yy - cy) ** 2) - 6.0

    # Primary carved hollow Norse diamond (◇) centered at x=446, cy
    dx_d = np.abs(xx - 446.0) * 0.72
    dy_d = np.abs(yy - cy) * 1.05
    d_diam_outer = (dx_d + dy_d) - 21.0
    d_diam_inner = 10.5 - (dx_d + dy_d)
    d_diam_ring = np.maximum(d_diam_outer, d_diam_inner)

    # Center jewel diamond inside ◇
    d_jewel = (dx_d + dy_d) - 5.2

    # Flanking outer finial diamond dot on right (x=488) and small upper/lower flourishes at x=420
    d_end_dot = (np.abs(xx - 488.0) * 0.8 + np.abs(yy - cy)) - 6.2
    d_curl_u = np.sqrt((xx - 418.0) ** 2 + (yy - (cy - 13.0)) ** 2) - 4.2
    d_curl_d = np.sqrt((xx - 418.0) ** 2 + (yy - (cy + 13.0)) ** 2) - 4.2

    d_all = np.minimum.reduce([d_rule, d_bead, d_diam_ring, d_jewel, d_end_dot, d_curl_u, d_curl_d])
    alpha = 1.0 - smoothstep(-1.2, 1.2, d_all)

    # Beveled height from negative SDF
    bevel = np.clip(-d_all / 6.0, 0.0, 1.0)
    height = np.sqrt(bevel) * 0.85
    grain = fbm_noise(xx * 0.14, yy * 0.14, octaves=3, seed=131)
    height += (grain - 0.5) * 0.06

    gold_dark = hex_rgb("#9B6E2A")
    gold_light = hex_rgb("#F7D47B")
    albedo = gold_dark * (1.0 - bevel[..., None]) + gold_light * bevel[..., None]
    metallic = np.full((H, W), 0.92, dtype=np.float32)
    roughness = np.full((H, W), 0.24, dtype=np.float32)
    ao = 0.72 + 0.28 * bevel

    rgb = shade_surface(albedo, height, metallic, roughness, ao, bump_scale=2.1)
    rgba = np.concatenate([rgb, alpha[..., None]], axis=-1)
    write_rgba_png(UI_SKIN_DIR / "hub_header_flourish.png", downsample_2x(rgba))


def craft_hub_celtic_roundel() -> None:
    """8. hub_celtic_roundel.png (64x64 RGBA) — Carved antique-bronze circular Celtic knotwork seal."""
    W, H = 128, 128  # 2x SSAA -> 64x64
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W * 0.5, H * 0.5
    dx, dy = xx - cx, yy - cy
    r = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)

    # Circular medallion silhouette
    d_disc = r - 58.0
    alpha = 1.0 - smoothstep(-1.4, 1.4, d_disc)

    # Recessed dark smoked-oak backing inside the seal
    albedo = np.broadcast_to(hex_rgb("#26170D"), (H, W, 3)).copy()
    height = np.full((H, W), 0.25, dtype=np.float32)
    metallic = np.full((H, W), 0.10, dtype=np.float32)
    roughness = np.full((H, W), 0.68, dtype=np.float32)
    ao = np.full((H, W), 0.72, dtype=np.float32)

    # Outer double-beveled bronze ring
    d_ring_out = np.abs(r - 53.0) - 4.8
    d_ring_in = np.abs(r - 41.5) - 2.6

    # Interwoven 3-fold Celtic triquetra + inner circle knotwork
    knot_d = np.full((H, W), 999.0, dtype=np.float32)
    for k in range(3):
        theta = k * (2.0 * math.pi / 3.0) - math.pi * 0.5
        px = cx + math.cos(theta) * 20.5
        py = cy + math.sin(theta) * 20.5
        d_arc = np.abs(np.sqrt((xx - px) ** 2 + (yy - py) ** 2) - 21.0) - 3.6
        knot_d = np.minimum(knot_d, d_arc)
    # Clip knot loops inside outer ring
    knot_d = np.maximum(knot_d, r - 48.0)

    # Interlacing central ring
    d_mid_ring = np.abs(r - 22.0) - 3.3
    d_metal = np.minimum.reduce([d_ring_out, d_ring_in, knot_d, d_mid_ring])

    m_mask = 1.0 - smoothstep(-1.2, 1.2, d_metal)
    bevel = np.clip(-d_metal / 4.2, 0.0, 1.0)
    # Subtle weave over-under modulation around 6 crossing points
    weave_mod = 0.5 + 0.5 * np.sin(ang * 6.0)
    h_metal = 0.58 + 0.28 * np.sqrt(bevel) + 0.05 * weave_mod * (1.0 - smoothstep(10.0, 44.0, r))

    bronze_lo = hex_rgb("#805A28")
    bronze_hi = hex_rgb("#E3B864")
    m_col = bronze_lo * (1.0 - bevel[..., None]) + bronze_hi * bevel[..., None]

    # Soft shadow under metal bands onto dark backing
    band_sh = (1.0 - smoothstep(0.0, 4.5, d_metal)) * smoothstep(-0.5, 1.2, d_metal)
    ao *= (1.0 - 0.50 * band_sh)

    albedo = albedo * (1.0 - m_mask[..., None]) + m_col * m_mask[..., None]
    height = height * (1.0 - m_mask) + h_metal * m_mask
    metallic = metallic * (1.0 - m_mask) + 0.88 * m_mask
    roughness = roughness * (1.0 - m_mask) + 0.28 * m_mask
    ao = ao * (1.0 - m_mask) + (0.76 + 0.24 * bevel) * m_mask

    rgb = shade_surface(albedo, height, metallic, roughness, ao, bump_scale=2.2)
    rgba = np.concatenate([rgb, alpha[..., None]], axis=-1)
    write_rgba_png(UI_SKIN_DIR / "hub_celtic_roundel.png", downsample_2x(rgba))


def build_all_ui_skin_pngs() -> None:
    UI_SKIN_DIR.mkdir(parents=True, exist_ok=True)
    print("[Part A] Crafting 8 9-sliced uGUI skin PNGs...")
    craft_hub_window_frame()
    craft_hub_card_frame()
    craft_hub_tab_active()
    craft_hub_tab_inactive()
    craft_hub_btn_wood()
    craft_hub_btn_gold_cta()
    craft_hub_header_flourish()
    craft_hub_celtic_roundel()
    print("[Part A] Done ->", UI_SKIN_DIR)


# ==============================================================================
# Part B: Blender Cycles CPU 3D Bas-Relief Hammered-Bronze Medallions (256x256)
# ==============================================================================

def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_bsdf_input(bsdf, name: str, value) -> None:
    if name in bsdf.inputs:
        bsdf.inputs[name].default_value = value


def make_material(
    name: str,
    base_color=(0.5, 0.5, 0.5, 1.0),
    metallic: float = 0.0,
    roughness: float = 0.45,
    noise_scale: float = 12.0,
    color2=None,
    bump_strength: float = 0.08,
    bump_scale: float = 25.0,
    voronoi_hammer: float = 0.0,
    emission_color=None,
    emission_strength: float = 0.0,
    coat_weight: float = 0.0,
):
    mat = bpy.data.materials.new(name=name)
    # Blender 5.x enables node trees by default or via use_nodes
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    set_bsdf_input(bsdf, "Base Color", base_color)
    set_bsdf_input(bsdf, "Metallic", metallic)
    set_bsdf_input(bsdf, "Roughness", roughness)
    set_bsdf_input(bsdf, "Coat Weight", coat_weight)

    if emission_color is not None and emission_strength > 0.0:
        set_bsdf_input(bsdf, "Emission Color", emission_color)
        set_bsdf_input(bsdf, "Emission Strength", emission_strength)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    if color2 is not None:
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = 6.0
        noise.inputs["Roughness"].default_value = 0.62
        nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[6].default_value = base_color
        mix.inputs[7].default_value = color2
        nt.links.new(noise.outputs["Fac"], mix.inputs["Factor"])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

        # Slight roughness variation from noise
        map_r = nt.nodes.new("ShaderNodeMapRange")
        map_r.inputs["To Min"].default_value = max(0.06, roughness - 0.09)
        map_r.inputs["To Max"].default_value = min(0.96, roughness + 0.10)
        nt.links.new(noise.outputs["Fac"], map_r.inputs["Value"])
        nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    if bump_strength > 0.0:
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.02

        if voronoi_hammer > 0.0:
            vor = nt.nodes.new("ShaderNodeTexVoronoi")
            vor.inputs["Scale"].default_value = bump_scale
            nt.links.new(tex_coord.outputs["Object"], vor.inputs["Vector"])
            n2 = nt.nodes.new("ShaderNodeTexNoise")
            n2.inputs["Scale"].default_value = bump_scale * 2.2
            n2.inputs["Detail"].default_value = 5.0
            nt.links.new(tex_coord.outputs["Object"], n2.inputs["Vector"])

            add_m = nt.nodes.new("ShaderNodeMath")
            add_m.operation = "MULTIPLY_ADD"
            add_m.inputs[1].default_value = voronoi_hammer
            nt.links.new(vor.outputs["Distance"], add_m.inputs[0])
            nt.links.new(n2.outputs["Fac"], add_m.inputs[2])
            nt.links.new(add_m.outputs["Value"], bump.inputs["Height"])
        else:
            b_noise = nt.nodes.new("ShaderNodeTexNoise")
            b_noise.inputs["Scale"].default_value = bump_scale
            b_noise.inputs["Detail"].default_value = 6.0
            nt.links.new(tex_coord.outputs["Object"], b_noise.inputs["Vector"])
            nt.links.new(b_noise.outputs["Fac"], bump.inputs["Height"])

        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_wood_material(name: str, col1, col2, scale_vec=(2.5, 18.0, 2.5), bump_strength=0.14, roughness=0.62):
    mat = bpy.data.materials.new(name=name)
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    set_bsdf_input(bsdf, "Metallic", 0.03)
    set_bsdf_input(bsdf, "Roughness", roughness)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = scale_vec
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.inputs["Scale"].default_value = 3.2
    wave.inputs["Distortion"].default_value = 5.5
    wave.inputs["Detail"].default_value = 5.0
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = col1
    mix.inputs[7].default_value = col2
    nt.links.new(wave.outputs["Fac"], mix.inputs["Factor"])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def link_mesh_obj(name: str, bm: bmesh.types.BMesh, mat=None, smooth: bool = True, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rot
    obj.scale = scale
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def setup_cycles_medallion_stage(samples: int = 48) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 4

    # Enable OpenImageDenoise if available in this Blender build
    denoiser_items = [i.identifier for i in scene.cycles.bl_rna.properties["denoiser"].enum_items]
    if "OPENIMAGEDENOISE" in denoiser_items:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    else:
        scene.cycles.use_denoising = False

    scene.render.resolution_x = 256
    scene.render.resolution_y = 256
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"

    # Vibrant punchy color management
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Punchy"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.25

    # Warm-dark studio world environment so metals always reflect cleanly
    world = bpy.data.worlds.new("NorseStudioWorld")
    scene.world = world
    if hasattr(world, "use_nodes") and not world.use_nodes:
        world.use_nodes = True
    wn = world.node_tree.nodes
    wn.clear()
    w_out = wn.new("ShaderNodeOutputWorld")
    bg = wn.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.14, 0.12, 0.11, 1.0)
    bg.inputs["Strength"].default_value = 0.55
    world.node_tree.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Orthographic camera straight-on +Z
    cam_data = bpy.data.cameras.new("MedallionCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 2.34
    cam_data.clip_start = 0.1
    cam_data.clip_end = 50.0
    cam_obj = bpy.data.objects.new("MedallionCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, 0.0, 5.0)
    cam_obj.rotation_euler = (0.0, 0.0, 0.0)
    scene.camera = cam_obj

    def _add_area_light(name, loc, target, energy, color, size):
        ld = bpy.data.lights.new(name=name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name=name, object_data=ld)
        bpy.context.collection.objects.link(lo)
        lo.location = loc
        direction = Vector(target) - Vector(loc)
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lo

    # 3-Point Warm Norse Studio Lighting + Front Specular Kicker
    _add_area_light("KeyLight", (-2.3, 2.3, 3.6), (0, 0, 0), 210.0, (1.0, 0.92, 0.80), 2.8)
    _add_area_light("FillLight", (2.6, -1.7, 2.8), (0, 0, 0), 75.0, (0.76, 0.86, 1.0), 3.8)
    _add_area_light("RimLight", (0.2, 3.0, 2.0), (0, 0, 0), 115.0, (1.0, 0.82, 0.56), 3.2)
    _add_area_light("FrontKicker", (-0.6, 0.7, 4.4), (0, 0, 0), 38.0, (1.0, 0.96, 0.90), 2.2)


def build_medallion_bezel():
    """Build thick beveled hammered-bronze circular bezel with 8 rivets + subtle dark backing rim."""
    mat_bronze = make_material(
        "HammeredBronze",
        base_color=(0.48, 0.30, 0.12, 1.0),
        color2=(0.24, 0.14, 0.05, 1.0),
        metallic=0.88,
        roughness=0.30,
        noise_scale=9.0,
        bump_strength=0.14,
        bump_scale=24.0,
        voronoi_hammer=0.75,
    )
    mat_dark_iron = make_material(
        "MedallionDarkIron",
        base_color=(0.09, 0.085, 0.08, 1.0),
        color2=(0.18, 0.16, 0.15, 1.0),
        metallic=0.85,
        roughness=0.38,
        noise_scale=14.0,
        bump_strength=0.10,
        bump_scale=30.0,
        voronoi_hammer=0.5,
    )
    mat_rivet = make_material(
        "MedallionRivetSteel",
        base_color=(0.46, 0.43, 0.40, 1.0),
        color2=(0.26, 0.24, 0.22, 1.0),
        metallic=0.94,
        roughness=0.22,
        noise_scale=18.0,
        bump_strength=0.06,
        bump_scale=35.0,
    )

    # 1. Subtle dark outer backing ring (kept cleanly BELOW z=-0.10 so custom medallion backings at z=-0.05 show!)
    bm_out = bmesh.new()
    bmesh.ops.create_cone(
        bm_out, cap_ends=True, cap_tris=False, segments=72,
        radius1=1.07, radius2=1.05, depth=0.08,
        matrix=Matrix.Translation((0, 0, -0.15))
    )
    link_mesh_obj("OuterDarkHaloRing", bm_out, mat_dark_iron, smooth=True)

    # 2. Lathed thick beveled hammered-bronze circular bezel ring
    profile = [
        (0.79, -0.08),
        (0.79, 0.06),
        (0.83, 0.15),
        (0.87, 0.21),
        (0.95, 0.21),
        (0.99, 0.16),
        (1.02, 0.06),
        (1.02, -0.08),
    ]
    segs = 72
    bm = bmesh.new()
    rings = []
    for i in range(segs):
        ang = (i / segs) * 2.0 * math.pi
        ca, sa = math.cos(ang), math.sin(ang)
        ring = [bm.verts.new((r * ca, r * sa, z)) for (r, z) in profile]
        rings.append(ring)
    n_p = len(profile)
    for i in range(segs):
        r0 = rings[i]
        r1 = rings[(i + 1) % segs]
        for j in range(n_p):
            jn = (j + 1) % n_p
            bm.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
    link_mesh_obj("BronzeBezelRing", bm, mat_bronze, smooth=True)

    # Subtle inner dark iron liner ring separating bezel from basin
    bm_in = bmesh.new()
    p_in = [(0.77, -0.08), (0.77, 0.08), (0.805, 0.11), (0.815, -0.08)]
    r_in = []
    for i in range(segs):
        ang = (i / segs) * 2.0 * math.pi
        ca, sa = math.cos(ang), math.sin(ang)
        r_in.append([bm_in.verts.new((r * ca, r * sa, z)) for (r, z) in p_in])
    for i in range(segs):
        a0, a1 = r_in[i], r_in[(i + 1) % segs]
        for j in range(len(p_in)):
            jn = (j + 1) % len(p_in)
            bm_in.faces.new((a0[j], a1[j], a1[jn], a0[jn]))
    link_mesh_obj("InnerIronLiner", bm_in, mat_dark_iron, smooth=True)

    # 3. 8 Dome Rivets around the bezel (4 cardinal diamond-collared bosses + 4 diagonal dome rivets)
    for idx in range(8):
        ang = idx * (math.pi / 4.0)
        is_cardinal = (idx % 2 == 0)
        rad_pos = 0.945 if is_cardinal else 0.910
        rx, ry = math.cos(ang) * rad_pos, math.sin(ang) * rad_pos

        if is_cardinal:
            # Beveled dark-iron diamond boss collar (matches mockup_v2_02 cardinal studs!)
            bm_d = bmesh.new()
            bmesh.ops.create_cone(
                bm_d, cap_ends=True, cap_tris=False, segments=4,
                radius1=0.145, radius2=0.095, depth=0.11,
                matrix=Matrix.Translation((0, 0, 0))
            )
            link_mesh_obj(
                f"CardinalDiamond_{idx}", bm_d, mat_dark_iron, smooth=False,
                loc=(rx, ry, 0.195), rot=(0.0, 0.0, ang)
            )

        # Specular dome rivet head
        bm_r = bmesh.new()
        bmesh.ops.create_uvsphere(bm_r, u_segments=20, v_segments=12, radius=0.056 if is_cardinal else 0.046)
        link_mesh_obj(
            f"BezelRivet_{idx}", bm_r, mat_rivet if is_cardinal else mat_bronze, smooth=True,
            loc=(rx, ry, 0.245 if is_cardinal else 0.215), scale=(1.0, 1.0, 0.65)
        )


def build_wood_plank_backing(dark_col, light_col, vertical=False):
    """Recessed circular wooden plank disc with real 3D plank seam grooves."""
    mat_back = make_wood_material(
        "MedallionWoodBack", dark_col, light_col,
        scale_vec=(14.0, 2.5, 2.5) if vertical else (2.5, 14.0, 2.5),
        bump_strength=0.12, roughness=0.72
    )
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=64,
        radius1=0.80, radius2=0.80, depth=0.08,
        matrix=Matrix.Translation((0, 0, -0.09))
    )
    link_mesh_obj("BackingDisc", bm, mat_back, smooth=True)

    # Recessed plank seam strips across backing
    mat_seam = make_material("PlankSeamDark", base_color=(0.03, 0.018, 0.01, 1.0), roughness=0.92)
    for k in range(-3, 4):
        pos = k * 0.23
        chord = math.sqrt(max(0.01, 0.78 * 0.78 - pos * pos)) * 2.0
        bm_s = bmesh.new()
        bmesh.ops.create_cube(bm_s, size=1.0)
        if vertical:
            link_mesh_obj(f"BackSeam_{k}", bm_s, mat_seam, smooth=False, loc=(pos, 0.0, -0.048), scale=(0.014, chord, 0.008))
        else:
            link_mesh_obj(f"BackSeam_{k}", bm_s, mat_seam, smooth=False, loc=(0.0, pos, -0.048), scale=(chord, 0.014, 0.008))


# ------------------------------------------------------------------------------
# Medallion 1: Prop Hunt — Mimic Mead Barrel with Glowing Amber Eyes
# ------------------------------------------------------------------------------

def render_crest_prophunt() -> None:
    clear_scene()
    setup_cycles_medallion_stage(samples=48)
    build_medallion_bezel()
    build_wood_plank_backing((0.06, 0.032, 0.015, 1.0), (0.14, 0.08, 0.038, 1.0), vertical=False)

    mat_oak = make_wood_material(
        "BarrelOak", (0.28, 0.14, 0.055, 1.0), (0.48, 0.27, 0.11, 1.0),
        scale_vec=(12.0, 2.0, 2.0), bump_strength=0.16, roughness=0.56
    )
    mat_oak_dark = make_wood_material(
        "BarrelOakLid", (0.18, 0.09, 0.038, 1.0), (0.34, 0.19, 0.078, 1.0),
        scale_vec=(2.5, 12.0, 2.5), bump_strength=0.12, roughness=0.64
    )
    mat_iron = make_material(
        "BarrelIronHoop", (0.12, 0.115, 0.11, 1.0), color2=(0.24, 0.23, 0.22, 1.0),
        metallic=0.92, roughness=0.32, noise_scale=12.0, bump_strength=0.12, bump_scale=28.0, voronoi_hammer=0.6
    )
    mat_cavity = make_material("MimicCavityBlack", base_color=(0.005, 0.003, 0.002, 1.0), roughness=0.98)
    mat_eye_glow = make_material(
        "MimicEyeGlow", base_color=(1.0, 0.52, 0.06, 1.0), roughness=0.20,
        emission_color=(1.0, 0.38, 0.02, 1.0), emission_strength=4.2
    )

    # Parent empty so we can tilt the entire barrel slightly forward (~11 deg) to show top lid
    barrel_root = bpy.data.objects.new("BarrelRoot", None)
    bpy.context.collection.objects.link(barrel_root)
    barrel_root.location = (0.0, -0.02, 0.14)
    barrel_root.rotation_euler = (math.radians(12.0), 0.0, 0.0)

    def _barrel_r(y_norm: float) -> float:
        # Classic coopered bulge: wider at middle, narrower at ends
        return 0.36 + 0.125 * math.cos(y_norm * math.pi * 0.5)

    # Dark recessed interior cylinder behind peek slit
    bm_core = bmesh.new()
    bmesh.ops.create_cone(
        bm_core, cap_ends=True, cap_tris=False, segments=32,
        radius1=0.37, radius2=0.37, depth=0.96,
        matrix=Matrix.Rotation(math.pi * 0.5, 4, "X")
    )
    core_obj = link_mesh_obj("BarrelCore", bm_core, mat_cavity, smooth=True)
    core_obj.parent = barrel_root

    # 16 sculpted curved vertical oak staves (leaving front peek slit open in y in [0.10..0.28])
    n_staves = 16
    half_h = 0.56
    y_steps = 12
    for s in range(n_staves):
        ang0 = (s / n_staves) * 2.0 * math.pi
        ang1 = ((s + 0.90) / n_staves) * 2.0 * math.pi  # real 3D groove gap between staves!
        ang_mid = 0.5 * (ang0 + ang1)
        is_front = math.sin(ang_mid) > 0.25  # +Z side facing camera (we map angle so sin->Z, cos->X)

        def _build_stave_segment(y_a: float, y_b: float, name_sfx: str):
            bm = bmesh.new()
            rings = []
            for j in range(y_steps + 1):
                ty = j / y_steps
                yy = y_a + (y_b - y_a) * ty
                yn = yy / half_h
                r_out = _barrel_r(yn)
                r_in = r_out - 0.065
                c0, s0 = math.cos(ang0), math.sin(ang0)
                c1, s1 = math.cos(ang1), math.sin(ang1)
                v0 = bm.verts.new((r_out * c0, yy, r_out * s0))
                v1 = bm.verts.new((r_out * c1, yy, r_out * s1))
                v2 = bm.verts.new((r_in * c1, yy, r_in * s1))
                v3 = bm.verts.new((r_in * c0, yy, r_in * s0))
                rings.append((v0, v1, v2, v3))
            for j in range(y_steps):
                a, b = rings[j], rings[j + 1]
                for k in range(4):
                    kn = (k + 1) % 4
                    bm.faces.new((a[k], a[kn], b[kn], b[k]))
            # Cap ends
            bm.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
            bm.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))
            obj = link_mesh_obj(f"Stave_{s}_{name_sfx}", bm, mat_oak, smooth=False)
            obj.parent = barrel_root

        if is_front:
            # Split front staves around the mimic peek slit!
            _build_stave_segment(-half_h, 0.09, "low")
            _build_stave_segment(0.28, half_h, "high")
        else:
            _build_stave_segment(-half_h, half_h, "full")

    # Recessed top wooden barrel head lid
    bm_lid = bmesh.new()
    bmesh.ops.create_cone(
        bm_lid, cap_ends=True, cap_tris=False, segments=36,
        radius1=0.355, radius2=0.355, depth=0.05,
        matrix=Matrix.Translation((0, half_h - 0.06, 0)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
    )
    lid_obj = link_mesh_obj("BarrelTopLid", bm_lid, mat_oak_dark, smooth=True)
    lid_obj.parent = barrel_root

    # 4 Forged-Iron Horizontal Hoops wrapping around the staves
    hoop_specs = [
        (-0.46, 0.075),
        (-0.14, 0.072),
        (0.08, 0.062),   # frames bottom edge of mimic slit cleanly!
        (0.30, 0.062),   # frames top edge of mimic slit cleanly!
        (0.49, 0.072),
    ]
    for h_idx, (hy, hh) in enumerate(hoop_specs):
        yn = hy / half_h
        r_mid = _barrel_r(yn) + 0.018
        bm_h = bmesh.new()
        r_top = _barrel_r((hy + hh * 0.5) / half_h) + 0.022
        r_bot = _barrel_r((hy - hh * 0.5) / half_h) + 0.022
        segs = 48
        ring_b_out, ring_t_out, ring_b_in, ring_t_in = [], [], [], []
        for i in range(segs):
            a = (i / segs) * 2.0 * math.pi
            ca, sa = math.cos(a), math.sin(a)
            ring_b_out.append(bm_h.verts.new((r_bot * ca, hy - hh * 0.5, r_bot * sa)))
            ring_t_out.append(bm_h.verts.new((r_top * ca, hy + hh * 0.5, r_top * sa)))
            ring_b_in.append(bm_h.verts.new(((r_bot - 0.032) * ca, hy - hh * 0.5, (r_bot - 0.032) * sa)))
            ring_t_in.append(bm_h.verts.new(((r_top - 0.032) * ca, hy + hh * 0.5, (r_top - 0.032) * sa)))
        for i in range(segs):
            inext = (i + 1) % segs
            bm_h.faces.new((ring_b_out[i], ring_b_out[inext], ring_t_out[inext], ring_t_out[i]))
            bm_h.faces.new((ring_t_out[i], ring_t_out[inext], ring_t_in[inext], ring_t_in[i]))
            bm_h.faces.new((ring_b_in[i], ring_b_in[inext], ring_b_out[inext], ring_b_out[i]))
        h_obj = link_mesh_obj(f"BarrelHoop_{h_idx}", bm_h, mat_iron, smooth=True)
        h_obj.parent = barrel_root

        # Tiny iron rivets on front of hoop
        for ang_deg in (-38, 0, 38):
            ra = math.radians(90 + ang_deg)
            bm_rv = bmesh.new()
            bmesh.ops.create_uvsphere(bm_rv, u_segments=12, v_segments=8, radius=0.020)
            rv_obj = link_mesh_obj(
                f"HoopRivet_{h_idx}_{ang_deg}", bm_rv, mat_iron, smooth=True,
                loc=((r_mid + 0.004) * math.cos(ra), hy, (r_mid + 0.004) * math.sin(ra))
            )
            rv_obj.parent = barrel_root

    # TWO Fiercely Glowing Warm-Amber Mimic Eyes inside the dark slit!
    for side in (-1.0, 1.0):
        bm_e = bmesh.new()
        # Sculpted sharp sneaky narrowed almond eye (angled inward like mockup_v2_02)
        pts_2d = [
            (-0.095, -0.008),
            (-0.035, 0.032),
            (0.065, 0.038),
            (0.105, 0.002),
            (0.035, -0.034),
            (-0.055, -0.026),
        ]
        front_v = [bm_e.verts.new((px * side, py, 0.025)) for (px, py) in pts_2d]
        back_v = [bm_e.verts.new((px * side, py, -0.02)) for (px, py) in pts_2d]
        if side > 0:
            bm_e.faces.new(front_v)
            bm_e.faces.new(list(reversed(back_v)))
        else:
            bm_e.faces.new(list(reversed(front_v)))
            bm_e.faces.new(back_v)
        eye_obj = link_mesh_obj(
            f"MimicEye_{'R' if side > 0 else 'L'}", bm_e, mat_eye_glow, smooth=True,
            loc=(side * 0.16, 0.185, 0.375), rot=(0.0, side * math.radians(14.0), side * math.radians(14.0))
        )
        eye_obj.parent = barrel_root

    # Subtle warm point light right inside the slit so the amber eyes genuinely illuminate the wooden lips!
    pl_d = bpy.data.lights.new("MimicSlitGlow", type="POINT")
    pl_d.energy = 2.4
    pl_d.color = (1.0, 0.56, 0.10)
    pl_d.shadow_soft_size = 0.08
    pl_o = bpy.data.objects.new("MimicSlitGlow", pl_d)
    bpy.context.collection.objects.link(pl_o)
    pl_o.location = (0.0, 0.19, 0.44)
    pl_o.parent = barrel_root

    out_path = str(UI_CRESTS_DIR / "crest_prophunt.png")
    bpy.context.scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)


# ------------------------------------------------------------------------------
# Medallion 2: Trouble in Valheim (TTT) — Twin Crossed Daggers & Hooded Raven
# ------------------------------------------------------------------------------

def render_crest_ttt() -> None:
    clear_scene()
    setup_cycles_medallion_stage(samples=48)
    build_medallion_bezel()

    # Dark stormy slate-blue circular backing disc
    mat_slate = make_material(
        "StormSlateBacking",
        base_color=(0.11, 0.17, 0.23, 1.0),
        color2=(0.045, 0.075, 0.11, 1.0),
        metallic=0.05,
        roughness=0.72,
        noise_scale=3.8,
        bump_strength=0.06,
        bump_scale=12.0,
    )
    bm_bg = bmesh.new()
    bmesh.ops.create_cone(
        bm_bg, cap_ends=True, cap_tris=False, segments=64,
        radius1=0.80, radius2=0.80, depth=0.08,
        matrix=Matrix.Translation((0, 0, -0.09))
    )
    link_mesh_obj("SlateBacking", bm_bg, mat_slate, smooth=True)

    # Materials for Raven & Daggers
    mat_hood = make_material(
        "RavenHoodCloth", (0.045, 0.052, 0.065, 1.0), color2=(0.095, 0.11, 0.14, 1.0),
        metallic=0.08, roughness=0.70, noise_scale=8.0, bump_strength=0.14, bump_scale=22.0
    )
    mat_raven_beak = make_material(
        "RavenObsidianBeak", (0.14, 0.16, 0.19, 1.0), color2=(0.05, 0.06, 0.08, 1.0),
        metallic=0.35, roughness=0.32, noise_scale=14.0, bump_strength=0.08, bump_scale=30.0
    )
    mat_raven_eye = make_material(
        "RavenGlintEye", (0.85, 0.92, 1.0, 1.0), roughness=0.15,
        emission_color=(0.95, 0.82, 0.45, 1.0), emission_strength=4.5
    )
    mat_steel = make_material(
        "VikingSteelBlade", (0.72, 0.77, 0.82, 1.0), color2=(0.52, 0.57, 0.63, 1.0),
        metallic=0.96, roughness=0.20, noise_scale=16.0, bump_strength=0.04, bump_scale=40.0
    )
    mat_brass = make_material(
        "DaggerBrass", (0.66, 0.46, 0.16, 1.0), color2=(0.42, 0.28, 0.09, 1.0),
        metallic=0.92, roughness=0.26, noise_scale=14.0, bump_strength=0.08, bump_scale=28.0
    )
    mat_leather = make_material(
        "HiltLeather", (0.16, 0.075, 0.032, 1.0), color2=(0.28, 0.14, 0.06, 1.0),
        metallic=0.04, roughness=0.68, noise_scale=18.0, bump_strength=0.15, bump_scale=36.0
    )

    # 1. Sculpted 3D Hooded Viking Raven-Head Silhouette (right-center behind daggers, beak facing right-down unobstructed!)
    raven_root = bpy.data.objects.new("RavenRoot", None)
    bpy.context.collection.objects.link(raven_root)
    raven_root.location = (0.18, 0.04, 0.00)

    # Dramatic pointed hooded cloak silhouette (sharp medieval cowl peak + draped shoulders + dark inner cavity)
    bm_hood = bmesh.new()
    # Sculpted curved hood cowl profile facing right (draped back on left, pointed peak top, open face cavity on right)
    hood_outline = [
        (-0.22, -0.44), (-0.28, -0.14), (-0.24, 0.18), (-0.06, 0.44),
        (0.14, 0.50), (0.30, 0.34), (0.24, 0.16), (0.18, -0.06),
        (0.32, -0.26), (0.26, -0.44), (0.02, -0.46)
    ]
    center_h = bm_hood.verts.new((-0.02, 0.04, 0.11))
    rim_f = [bm_hood.verts.new((px, py, 0.03)) for (px, py) in hood_outline]
    rim_b = [bm_hood.verts.new((px * 1.03, py * 1.03, -0.04)) for (px, py) in hood_outline]
    n_ho = len(hood_outline)
    for i in range(n_ho):
        inext = (i + 1) % n_ho
        bm_hood.faces.new((center_h, rim_f[i], rim_f[inext]))
        bm_hood.faces.new((rim_f[i], rim_b[i], rim_b[inext], rim_f[inext]))
    hood_obj = link_mesh_obj("RavenHood", bm_hood, mat_hood, smooth=True)
    sub_h = hood_obj.modifiers.new("SmoothHood", "SUBSURF")
    sub_h.levels = 1
    sub_h.render_levels = 1
    hood_obj.parent = raven_root

    # Deep dark recessed shadow inside hood opening
    mat_cavity = make_material("HoodInnerShadow", (0.01, 0.012, 0.018, 1.0), roughness=0.95)
    bm_cav = bmesh.new()
    bmesh.ops.create_uvsphere(bm_cav, u_segments=18, v_segments=12, radius=0.19)
    cav_obj = link_mesh_obj("HoodCavity", bm_cav, mat_cavity, smooth=True, loc=(0.06, 0.09, 0.06), scale=(0.95, 1.10, 0.35))
    cav_obj.parent = raven_root

    # Sculpted dark obsidian raven head emerging from inside the hood facing RIGHT
    bm_head = bmesh.new()
    bmesh.ops.create_uvsphere(bm_head, u_segments=24, v_segments=16, radius=0.155)
    head_obj = link_mesh_obj("RavenHead", bm_head, mat_raven_beak, smooth=True, loc=(0.06, 0.12, 0.10), scale=(1.18, 0.92, 0.50))
    head_obj.parent = raven_root

    # Bold hooked upper raven beak pointing cleanly RIGHT-DOWNWARD in unobstructed open silhouette!
    bm_beak = bmesh.new()
    beak_sections = [
        (0.11, 0.15, 0.11, 0.082, 0.052),
        (0.24, 0.14, 0.115, 0.064, 0.044),
        (0.36, 0.08, 0.11, 0.036, 0.030),
        (0.45, -0.04, 0.105, 0.008, 0.008),
    ]
    b_rings = []
    for (bx, by, bz, ry, rz) in beak_sections:
        b_rings.append([
            bm_beak.verts.new((bx, by + ry, bz)),
            bm_beak.verts.new((bx, by, bz + rz)),
            bm_beak.verts.new((bx, by - ry * 0.65, bz)),
            bm_beak.verts.new((bx, by, bz - rz * 0.60)),
        ])
    for i in range(len(b_rings) - 1):
        r0, r1 = b_rings[i], b_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm_beak.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_beak.faces.new(b_rings[-1])
    beak_obj = link_mesh_obj("RavenBeakUpper", bm_beak, mat_raven_beak, smooth=True)
    beak_obj.parent = raven_root

    # Subtle lower raven mandible for fierce open-beak profile
    bm_jaw = bmesh.new()
    jaw_sections = [
        (0.11, 0.05, 0.10, 0.032, 0.030),
        (0.24, 0.02, 0.10, 0.022, 0.022),
        (0.34, -0.05, 0.098, 0.006, 0.008),
    ]
    j_rings = []
    for (bx, by, bz, ry, rz) in jaw_sections:
        j_rings.append([
            bm_jaw.verts.new((bx, by + ry, bz)),
            bm_jaw.verts.new((bx, by, bz + rz)),
            bm_jaw.verts.new((bx, by - ry, bz)),
            bm_jaw.verts.new((bx, by, bz - rz)),
        ])
    for i in range(len(j_rings) - 1):
        r0, r1 = j_rings[i], j_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm_jaw.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_jaw.faces.new(j_rings[-1])
    jaw_obj = link_mesh_obj("RavenBeakLower", bm_jaw, mat_raven_beak, smooth=True)
    jaw_obj.parent = raven_root

    # Sharp piercing raven eye glint tucked under brow facing right
    bm_re = bmesh.new()
    bmesh.ops.create_uvsphere(bm_re, u_segments=14, v_segments=10, radius=0.025)
    re_obj = link_mesh_obj("RavenEye", bm_re, mat_raven_eye, smooth=True, loc=(0.12, 0.16, 0.175), scale=(1.45, 0.65, 0.55), rot=(0, 0, math.radians(-16)))
    re_obj.parent = raven_root

    # 2. Sculpted 3D Twin Crossed Steel Viking Daggers
    def _build_viking_dagger(name: str, angle_deg: float, z_layer: float, offset_xy=(0.0, 0.0)):
        d_root = bpy.data.objects.new(name, None)
        bpy.context.collection.objects.link(d_root)
        d_root.location = (offset_xy[0], offset_xy[1], z_layer)
        d_root.rotation_euler = (0.0, 0.0, math.radians(angle_deg))

        # Fullered diamond-section steel blade (y from 0.0 to 0.72)
        bm_bl = bmesh.new()
        blade_stations = [
            (0.00, 0.115, 0.042, 0.020),
            (0.28, 0.105, 0.038, 0.018),
            (0.52, 0.072, 0.028, 0.016),
            (0.68, 0.026, 0.014, 0.010),
            (0.76, 0.002, 0.003, 0.002),
        ]
        # 6-point cross-section with slight central fuller ridge
        st_rings = []
        for (by, hw, th_ridge, th_fuller) in blade_stations:
            st_rings.append([
                bm_bl.verts.new((-hw, by, 0.0)),
                bm_bl.verts.new((-hw * 0.28, by, th_ridge)),
                bm_bl.verts.new((0.0, by, th_fuller)),
                bm_bl.verts.new((hw * 0.28, by, th_ridge)),
                bm_bl.verts.new((hw, by, 0.0)),
                bm_bl.verts.new((0.0, by, -th_ridge * 0.8)),
            ])
        for i in range(len(st_rings) - 1):
            r0, r1 = st_rings[i], st_rings[i + 1]
            for k in range(6):
                kn = (k + 1) % 6
                bm_bl.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_bl.faces.new(list(reversed(st_rings[0])))
        bm_bl.faces.new(st_rings[-1])
        bl_obj = link_mesh_obj(f"{name}_Blade", bm_bl, mat_steel, smooth=False)
        bl_obj.parent = d_root

        # Curved antique-brass Viking crossguard
        bm_cg = bmesh.new()
        cg_pts = [
            (-0.23, 0.045, 0.028), (-0.12, 0.005, 0.046), (0.0, -0.015, 0.056),
            (0.12, 0.005, 0.046), (0.23, 0.045, 0.028)
        ]
        cg_rings = []
        for (gx, gy, gr) in cg_pts:
            cg_rings.append([
                bm_cg.verts.new((gx, gy + gr * 0.85, 0.0)),
                bm_cg.verts.new((gx, gy, gr)),
                bm_cg.verts.new((gx, gy - gr * 0.85, 0.0)),
                bm_cg.verts.new((gx, gy, -gr)),
            ])
        for i in range(len(cg_rings) - 1):
            r0, r1 = cg_rings[i], cg_rings[i + 1]
            for k in range(4):
                kn = (k + 1) % 4
                bm_cg.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_cg.faces.new(list(reversed(cg_rings[0])))
        bm_cg.faces.new(cg_rings[-1])
        cg_obj = link_mesh_obj(f"{name}_Guard", bm_cg, mat_brass, smooth=True)
        cg_obj.parent = d_root

        # Ribbed leather-wrapped hilt (y from -0.04 to -0.34)
        bm_hi = bmesh.new()
        bmesh.ops.create_cone(
            bm_hi, cap_ends=True, cap_tris=False, segments=20,
            radius1=0.050, radius2=0.058, depth=0.31,
            matrix=Matrix.Translation((0.0, -0.19, 0.0)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
        )
        hi_obj = link_mesh_obj(f"{name}_Hilt", bm_hi, mat_leather, smooth=True)
        hi_obj.parent = d_root

        # Leather wrap ribs
        for r_i in range(5):
            ry = -0.08 - r_i * 0.052
            bm_rb = bmesh.new()
            bmesh.ops.create_cone(
                bm_rb, cap_ends=True, cap_tris=False, segments=18,
                radius1=0.062, radius2=0.062, depth=0.022,
                matrix=Matrix.Translation((0.0, ry, 0.0)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
            )
            rb_obj = link_mesh_obj(f"{name}_Rib_{r_i}", bm_rb, mat_leather, smooth=True)
            rb_obj.parent = d_root

        # Faceted brass Viking pommel
        bm_pm = bmesh.new()
        bmesh.ops.create_uvsphere(bm_pm, u_segments=14, v_segments=10, radius=0.082)
        pm_obj = link_mesh_obj(f"{name}_Pommel", bm_pm, mat_brass, smooth=True, loc=(0.0, -0.37, 0.0), scale=(1.15, 0.85, 0.85))
        pm_obj.parent = d_root

    # Crossed X boldly IN FRONT left-of-center so hooded raven + hooked beak read cleanly on the right!
    _build_viking_dagger("DaggerRight", -40.0, 0.25, (-0.23, -0.14))
    _build_viking_dagger("DaggerLeft", 40.0, 0.33, (-0.03, -0.14))

    out_path = str(UI_CRESTS_DIR / "crest_ttt.png")
    bpy.context.scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)


# ------------------------------------------------------------------------------
# Medallion 3: Flood & Shipwright — Viking Dragonship & Choppy Fjord Waves
# ------------------------------------------------------------------------------

def render_crest_flood() -> None:
    clear_scene()
    setup_cycles_medallion_stage(samples=48)
    build_medallion_bezel()

    # 1. Rich atmospheric twilight-teal/azure Nordic fjord sky circular backing
    # Matches dark-epic lighting weight of crest_prophunt, crest_ttt, and crest_deathrun!
    mat_sky = bpy.data.materials.new("DuskFjordSky")
    if hasattr(mat_sky, "use_nodes") and not mat_sky.use_nodes:
        mat_sky.use_nodes = True
    nt = mat_sky.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    set_bsdf_input(bsdf, "Roughness", 0.88)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    # Atmospheric Nordic storm-cloud wisps across twilight fjord sky
    cloud = nt.nodes.new("ShaderNodeTexNoise")
    cloud.inputs["Scale"].default_value = 3.8
    cloud.inputs["Detail"].default_value = 5.0
    cloud.inputs["Roughness"].default_value = 0.58
    nt.links.new(tc.outputs["Object"], cloud.inputs["Vector"])

    add_y = nt.nodes.new("ShaderNodeMath")
    add_y.operation = "MULTIPLY_ADD"
    add_y.inputs[1].default_value = 0.26
    nt.links.new(cloud.outputs["Fac"], add_y.inputs[0])
    nt.links.new(sep.outputs["Y"], add_y.inputs[2])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.08
    cr.elements[0].color = (0.06, 0.19, 0.25, 1.0)  # deep atmospheric fjord teal horizon
    cr.elements[1].position = 0.88
    cr.elements[1].color = (0.015, 0.048, 0.095, 1.0)  # deep Nordic midnight-azure zenith
    e1 = cr.elements.new(0.46)
    e1.color = (0.038, 0.125, 0.195, 1.0)           # rich twilight azure-teal mid-sky

    map_y = nt.nodes.new("ShaderNodeMapRange")
    map_y.inputs["From Min"].default_value = -0.35
    map_y.inputs["From Max"].default_value = 0.82
    map_y.clamp = True
    nt.links.new(add_y.outputs["Value"], map_y.inputs["Value"])
    nt.links.new(map_y.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])
    set_bsdf_input(bsdf, "Emission Strength", 0.10)

    bm_sky = bmesh.new()
    bmesh.ops.create_cone(
        bm_sky, cap_ends=True, cap_tris=False, segments=64,
        radius1=0.80, radius2=0.80, depth=0.06,
        matrix=Matrix.Translation((0, 0, -0.08))
    )
    link_mesh_obj("FjordSkyBacking", bm_sky, mat_sky, smooth=True)

    # Materials for Dragonship & Waves
    mat_hull = make_wood_material(
        "LongshipOak", (0.24, 0.12, 0.048, 1.0), (0.44, 0.24, 0.095, 1.0),
        scale_vec=(2.5, 14.0, 2.5), bump_strength=0.14, roughness=0.52
    )
    mat_prow_gold = make_material(
        "DragonProwWoodBronze", (0.48, 0.28, 0.10, 1.0), color2=(0.28, 0.15, 0.05, 1.0),
        metallic=0.35, roughness=0.38, noise_scale=12.0, bump_strength=0.10, bump_scale=25.0
    )
    mat_shield_red = make_material("MiniShieldRed", (0.56, 0.14, 0.09, 1.0), roughness=0.55)
    mat_shield_cream = make_material("MiniShieldCream", (0.72, 0.62, 0.44, 1.0), roughness=0.55)
    mat_boss = make_material("MiniShieldBoss", (0.65, 0.66, 0.68, 1.0), metallic=0.92, roughness=0.24)

    # Vertical red-and-white striped billowing square sail shader
    mat_sail = bpy.data.materials.new("VikingStripedSail")
    if hasattr(mat_sail, "use_nodes") and not mat_sail.use_nodes:
        mat_sail.use_nodes = True
    snt = mat_sail.node_tree
    snt.nodes.clear()
    s_out = snt.nodes.new("ShaderNodeOutputMaterial")
    s_bsdf = snt.nodes.new("ShaderNodeBsdfPrincipled")
    snt.links.new(s_bsdf.outputs["BSDF"], s_out.inputs["Surface"])
    set_bsdf_input(s_bsdf, "Roughness", 0.72)

    s_tc = snt.nodes.new("ShaderNodeTexCoord")
    s_sep = snt.nodes.new("ShaderNodeSeparateXYZ")
    snt.links.new(s_tc.outputs["Generated"], s_sep.inputs["Vector"])

    # 5 crisp vertical stripes across Generated X (0..1)
    s_mul = snt.nodes.new("ShaderNodeMath")
    s_mul.operation = "MULTIPLY"
    s_mul.inputs[1].default_value = 5.0 * math.pi
    snt.links.new(s_sep.outputs["X"], s_mul.inputs[0])
    s_sin = snt.nodes.new("ShaderNodeMath")
    s_sin.operation = "SINE"
    snt.links.new(s_mul.outputs["Value"], s_sin.inputs[0])
    s_gt = snt.nodes.new("ShaderNodeMath")
    s_gt.operation = "GREATER_THAN"
    s_gt.inputs[1].default_value = 0.0
    snt.links.new(s_sin.outputs["Value"], s_gt.inputs[0])

    s_mix = snt.nodes.new("ShaderNodeMix")
    s_mix.data_type = "RGBA"
    s_mix.inputs[6].default_value = (0.86, 0.80, 0.68, 1.0)  # warm cream linen
    s_mix.inputs[7].default_value = (0.64, 0.12, 0.09, 1.0)  # Viking crimson red
    snt.links.new(s_gt.outputs["Value"], s_mix.inputs["Factor"])
    snt.links.new(s_mix.outputs[2], s_bsdf.inputs["Base Color"])

    s_bump = snt.nodes.new("ShaderNodeBump")
    s_bump.inputs["Strength"].default_value = 0.08
    s_noise = snt.nodes.new("ShaderNodeTexNoise")
    s_noise.inputs["Scale"].default_value = 48.0
    snt.links.new(s_tc.outputs["Object"], s_noise.inputs["Vector"])
    snt.links.new(s_noise.outputs["Fac"], s_bump.inputs["Height"])
    snt.links.new(s_bump.outputs["Normal"], s_bsdf.inputs["Normal"])

    # Ocean water shader with deep stormy Nordic teal & crisp bright white wave foam contrast
    mat_water = make_material(
        "FjordWaveWater", (0.025, 0.19, 0.26, 1.0), color2=(0.07, 0.34, 0.42, 1.0),
        metallic=0.06, roughness=0.18, noise_scale=8.0, bump_strength=0.16, bump_scale=24.0, coat_weight=0.65
    )
    mat_foam = make_material(
        "WaveCrestFoam", (0.92, 0.97, 0.99, 1.0), color2=(0.74, 0.89, 0.93, 1.0),
        metallic=0.0, roughness=0.34, noise_scale=18.0, bump_strength=0.12, bump_scale=30.0,
        emission_color=(0.82, 0.93, 0.96, 1.0), emission_strength=0.08
    )

    # 2. Sculpted 3D Viking Dragonship
    ship_root = bpy.data.objects.new("DragonshipRoot", None)
    bpy.context.collection.objects.link(ship_root)
    ship_root.location = (-0.02, -0.14, 0.14)
    ship_root.rotation_euler = (0.0, 0.0, math.radians(-3.5))

    # Curved clinker hull (extruded crescent cross-section from stern x=-0.52 to prow x=+0.46)
    bm_hull = bmesh.new()
    hull_stations = [
        (-0.56, 0.24, 0.035, 0.035),
        (-0.46, 0.06, 0.065, 0.060),
        (-0.32, -0.08, 0.125, 0.095),
        (-0.10, -0.15, 0.165, 0.115),
        (0.14, -0.14, 0.155, 0.110),
        (0.32, -0.04, 0.110, 0.085),
        (0.44, 0.14, 0.058, 0.055),
        (0.47, 0.34, 0.042, 0.042),
    ]
    h_rings = []
    for (hx, hy, hh, hz) in hull_stations:
        h_rings.append([
            bm_hull.verts.new((hx, hy + hh * 0.55, hz * 0.75)),
            bm_hull.verts.new((hx, hy, hz)),
            bm_hull.verts.new((hx, hy - hh, 0.0)),
            bm_hull.verts.new((hx, hy, -hz * 0.6)),
            bm_hull.verts.new((hx, hy + hh * 0.55, -hz * 0.5)),
        ])
    for i in range(len(h_rings) - 1):
        r0, r1 = h_rings[i], h_rings[i + 1]
        for k in range(5):
            kn = (k + 1) % 5
            bm_hull.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_hull.faces.new(list(reversed(h_rings[0])))
    bm_hull.faces.new(h_rings[-1])
    hull_obj = link_mesh_obj("VikingHull", bm_hull, mat_hull, smooth=True)
    hull_obj.parent = ship_root

    # Curled Dragonhead Prow on right (x~0.47, y~0.38)
    bm_dr = bmesh.new()
    dr_pts = [
        (0.46, 0.30, 0.042),
        (0.49, 0.44, 0.052),
        (0.43, 0.54, 0.056),
        (0.34, 0.50, 0.044),
        (0.36, 0.42, 0.024),
    ]
    d_rings = []
    for (dx, dy, dr) in dr_pts:
        d_rings.append([
            bm_dr.verts.new((dx, dy + dr, 0.0)),
            bm_dr.verts.new((dx, dy, dr)),
            bm_dr.verts.new((dx, dy - dr, 0.0)),
            bm_dr.verts.new((dx, dy, -dr)),
        ])
    for i in range(len(d_rings) - 1):
        r0, r1 = d_rings[i], d_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm_dr.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_dr.faces.new(d_rings[-1])
    dr_obj = link_mesh_obj("DragonProw", bm_dr, mat_prow_gold, smooth=True)
    dr_obj.parent = ship_root

    # Dragon head crest / horns
    for h_i, (hx, hy, ang) in enumerate([(0.49, 0.55, 25), (0.53, 0.49, 55)]):
        bm_ch = bmesh.new()
        bmesh.ops.create_cone(bm_ch, cap_ends=True, segments=8, radius1=0.025, radius2=0.004, depth=0.11)
        ch_o = link_mesh_obj(f"DragonHorn_{h_i}", bm_ch, mat_prow_gold, smooth=True, loc=(hx, hy, 0.02), rot=(0, 0, math.radians(-ang)))
        ch_o.parent = ship_root

    # Coiled Stern Tail on left (x~-0.55, y~0.30)
    bm_st = bmesh.new()
    st_pts = [
        (-0.55, 0.22, 0.036),
        (-0.57, 0.34, 0.032),
        (-0.51, 0.40, 0.026),
        (-0.46, 0.34, 0.018),
    ]
    s_rings = []
    for (sx, sy, sr) in st_pts:
        s_rings.append([
            bm_st.verts.new((sx, sy + sr, 0.0)),
            bm_st.verts.new((sx, sy, sr)),
            bm_st.verts.new((sx, sy - sr, 0.0)),
            bm_st.verts.new((sx, sy, -sr)),
        ])
    for i in range(len(s_rings) - 1):
        r0, r1 = s_rings[i], s_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm_st.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_st.faces.new(s_rings[-1])
    st_obj = link_mesh_obj("SternCurl", bm_st, mat_prow_gold, smooth=True)
    st_obj.parent = ship_root

    # Row of 5 miniature round Viking shields along the gunwale
    for sh_i in range(5):
        sx = -0.26 + sh_i * 0.135
        sy = -0.105 + 0.12 * (sx * sx)
        bm_sh = bmesh.new()
        bmesh.ops.create_cone(bm_sh, cap_ends=True, segments=18, radius1=0.064, radius2=0.064, depth=0.022)
        sh_obj = link_mesh_obj(
            f"GunwaleShield_{sh_i}", bm_sh, mat_shield_red if sh_i % 2 == 0 else mat_shield_cream,
            smooth=True, loc=(sx, sy, 0.125)
        )
        sh_obj.parent = ship_root
        bm_bs = bmesh.new()
        bmesh.ops.create_uvsphere(bm_bs, u_segments=12, v_segments=8, radius=0.024)
        bs_obj = link_mesh_obj(f"GunwaleBoss_{sh_i}", bm_bs, mat_boss, smooth=True, loc=(sx, sy, 0.142), scale=(1, 1, 0.6))
        bs_obj.parent = ship_root

    # Wooden Mast & Horizontal Yardarm
    bm_mast = bmesh.new()
    bmesh.ops.create_cone(
        bm_mast, cap_ends=True, segments=14, radius1=0.028, radius2=0.018, depth=0.86,
        matrix=Matrix.Translation((-0.04, 0.34, -0.02)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
    )
    mast_obj = link_mesh_obj("ShipMast", bm_mast, mat_hull, smooth=True)
    mast_obj.parent = ship_root

    bm_yard = bmesh.new()
    bmesh.ops.create_cone(
        bm_yard, cap_ends=True, segments=12, radius1=0.018, radius2=0.018, depth=0.66,
        matrix=Matrix.Translation((-0.05, 0.66, 0.02)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
    )
    yard_obj = link_mesh_obj("ShipYardarm", bm_yard, mat_hull, smooth=True)
    yard_obj.parent = ship_root

    # Billowing Sculpted 3D Square Viking Sail
    bm_sail = bmesh.new()
    nx, ny = 14, 12
    grid = []
    for iy in range(ny + 1):
        v = iy / ny  # 0=bottom, 1=top
        row = []
        for ix in range(nx + 1):
            u = ix / nx  # 0=left, 1=right
            # Sail flares slightly wider at bottom and billows boldly forward (+Z) and right
            x_w = 0.62 + 0.08 * (1.0 - v)
            sx = -0.05 + (u - 0.5) * x_w + 0.09 * math.sin(v * math.pi)
            sy = 0.14 + v * 0.52 - 0.04 * math.sin(u * math.pi) * (1.0 - v)
            billow = 0.17 * math.sin(v * math.pi) * (0.45 + 0.55 * math.sin(u * math.pi))
            sz = 0.03 + billow
            row.append(bm_sail.verts.new((sx, sy, sz)))
        grid.append(row)
    for iy in range(ny):
        for ix in range(nx):
            bm_sail.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
    sail_obj = link_mesh_obj("VikingSail", bm_sail, mat_sail, smooth=True)
    sail_obj.parent = ship_root
    # Solidify slightly for crisp shadow thickness
    sol = sail_obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.018

    # 3. Sculpted 3D Choppy Turquoise Fjord Waves (clipped cleanly inside r=0.77 and tucked under bezel lip!)
    def _build_wave_layer(name: str, y_base: float, z_pos: float, amp: float, freq: float, phase: float, foam: bool = False):
        r_clip = 0.775
        # Determine exact horizontal chord range where wave sits cleanly inside the medallion circle
        x_lim = math.sqrt(max(0.04, r_clip * r_clip - (y_base * 0.85) ** 2))
        x_lim = min(x_lim, 0.74)
        bm_w = bmesh.new()
        steps = 48
        top_v = []
        bot_v = []
        for i in range(steps + 1):
            t = i / steps
            wx = -x_lim + t * (2.0 * x_lim)
            max_y = math.sqrt(max(0.005, r_clip * r_clip - wx * wx))
            # Smoothly taper edge height into circle rim so zero sharp corners poke over bezel
            edge_fade = math.sin(t * math.pi)
            crest = amp * (0.65 * math.sin(wx * freq + phase) + 0.35 * math.cos(wx * freq * 1.9 - phase * 0.7)) * (0.35 + 0.65 * edge_fade)
            wy_top = max(-max_y + 0.02, min(max_y - 0.02, y_base + crest))
            wy_bot = -max_y
            # Taper Z depth smoothly under the raised bronze bezel lip near edges
            z_edge_taper = min(1.0, (r_clip - abs(wx)) / 0.12)
            wz_top = 0.04 + (z_pos - 0.04) * z_edge_taper + 0.03 * math.sin(wx * freq + phase) * edge_fade
            top_v.append(bm_w.verts.new((wx, wy_top, wz_top)))
            bot_v.append(bm_w.verts.new((wx, wy_bot, 0.01)))
        for i in range(steps):
            bm_w.faces.new((bot_v[i], bot_v[i + 1], top_v[i + 1], top_v[i]))
        w_obj = link_mesh_obj(name, bm_w, mat_water, smooth=True)
        sol_w = w_obj.modifiers.new("Thick", "SOLIDIFY")
        sol_w.thickness = 0.045
        sol_w.offset = -1.0

        if foam:
            bm_f = bmesh.new()
            f_top, f_bot = [], []
            for i in range(steps + 1):
                t = i / steps
                wx = -x_lim * 0.98 + t * (2.0 * x_lim * 0.98)
                max_y = math.sqrt(max(0.005, r_clip * r_clip - wx * wx))
                edge_fade = math.sin(t * math.pi)
                crest = amp * (0.65 * math.sin(wx * freq + phase) + 0.35 * math.cos(wx * freq * 1.9 - phase * 0.7)) * (0.35 + 0.65 * edge_fade)
                wy_t = max(-max_y + 0.03, min(max_y - 0.02, y_base + crest + 0.014))
                wy_b = max(-max_y + 0.01, wy_t - (0.042 + 0.020 * max(0.0, math.sin(wx * freq + phase))) * edge_fade)
                z_edge_taper = min(1.0, (r_clip - abs(wx)) / 0.12)
                wz_f = 0.05 + (z_pos - 0.03) * z_edge_taper + 0.032 * math.sin(wx * freq + phase) * edge_fade + 0.018
                f_top.append(bm_f.verts.new((wx, wy_t, wz_f)))
                f_bot.append(bm_f.verts.new((wx, wy_b, wz_f - 0.010)))
            for i in range(steps):
                bm_f.faces.new((f_bot[i], f_bot[i + 1], f_top[i + 1], f_top[i]))
            f_obj = link_mesh_obj(f"{name}_Foam", bm_f, mat_foam, smooth=True)
            sol_f = f_obj.modifiers.new("Thick", "SOLIDIFY")
            sol_f.thickness = 0.016
            sol_f.offset = -1.0

    _build_wave_layer("WaveBack", -0.26, 0.08, 0.068, 5.2, 0.4, foam=True)
    _build_wave_layer("WaveMid", -0.38, 0.16, 0.078, 6.4, 2.2, foam=True)
    _build_wave_layer("WaveFront", -0.52, 0.21, 0.062, 7.6, 4.1, foam=True)

    out_path = str(UI_CRESTS_DIR / "crest_flood.png")
    bpy.context.scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)


# ------------------------------------------------------------------------------
# Medallion 4: Deathrun & Siege — Spiked Pendulum Log on Chain & Viking Shield
# ------------------------------------------------------------------------------

def render_crest_deathrun() -> None:
    clear_scene()
    setup_cycles_medallion_stage(samples=48)
    build_medallion_bezel()
    build_wood_plank_backing((0.12, 0.065, 0.028, 1.0), (0.28, 0.16, 0.075, 1.0), vertical=False)

    # Warm central radial torchlight kicker for dramatic siege atmosphere
    pl_d = bpy.data.lights.new("SiegeWarmSpot", type="POINT")
    pl_d.energy = 16.0
    pl_d.color = (1.0, 0.72, 0.36)
    pl_d.shadow_soft_size = 0.35
    pl_o = bpy.data.objects.new("SiegeWarmSpot", pl_d)
    bpy.context.collection.objects.link(pl_o)
    pl_o.location = (0.05, 0.08, 0.95)

    # Materials
    mat_log_oak = make_wood_material(
        "PendulumOak", (0.26, 0.14, 0.055, 1.0), (0.48, 0.28, 0.12, 1.0),
        scale_vec=(12.0, 2.2, 2.2), bump_strength=0.18, roughness=0.58
    )
    mat_log_end = make_wood_material(
        "PendulumLogEnd", (0.36, 0.22, 0.09, 1.0), (0.58, 0.39, 0.19, 1.0),
        scale_vec=(5.0, 5.0, 5.0), bump_strength=0.12, roughness=0.64
    )
    mat_chain_iron = make_material(
        "ForgedChainIron", (0.16, 0.155, 0.15, 1.0), color2=(0.30, 0.29, 0.28, 1.0),
        metallic=0.92, roughness=0.32, noise_scale=14.0, bump_strength=0.12, bump_scale=30.0, voronoi_hammer=0.6
    )
    mat_spike_steel = make_material(
        "IronSpikeSteel", (0.62, 0.65, 0.68, 1.0), color2=(0.24, 0.24, 0.25, 1.0),
        metallic=0.95, roughness=0.22, noise_scale=12.0, bump_strength=0.06, bump_scale=32.0
    )
    mat_shield_wood = make_wood_material(
        "ShieldOakPlanks", (0.22, 0.14, 0.075, 1.0), (0.38, 0.25, 0.14, 1.0),
        scale_vec=(14.0, 2.4, 2.4), bump_strength=0.14, roughness=0.62
    )
    mat_shield_boss = make_material(
        "ShieldIronBoss", (0.52, 0.54, 0.56, 1.0), color2=(0.24, 0.24, 0.25, 1.0),
        metallic=0.94, roughness=0.24, noise_scale=12.0, bump_strength=0.10, bump_scale=28.0, voronoi_hammer=0.55
    )

    # 1. Sculpted 3D Battered Viking Round Shield (right-lower quadrant, slight 3/4 turn)
    shield_root = bpy.data.objects.new("ShieldRoot", None)
    bpy.context.collection.objects.link(shield_root)
    shield_root.location = (0.32, -0.09, 0.16)
    shield_root.rotation_euler = (math.radians(8.0), math.radians(-22.0), math.radians(-8.0))

    # Oak shield disc
    bm_sd = bmesh.new()
    bmesh.ops.create_cone(bm_sd, cap_ends=True, segments=48, radius1=0.38, radius2=0.38, depth=0.055)
    sd_obj = link_mesh_obj("ShieldWoodFace", bm_sd, mat_shield_wood, smooth=True)
    sd_obj.parent = shield_root

    # Subtle vertical plank grooves on shield face
    for pk in (-0.20, -0.07, 0.07, 0.20):
        ch_len = math.sqrt(max(0.01, 0.35 * 0.35 - pk * pk)) * 2.0
        bm_pg = bmesh.new()
        bmesh.ops.create_cube(bm_pg, size=1.0)
        pg_o = link_mesh_obj(f"ShieldPlankGroove_{pk:.2f}", bm_pg, mat_chain_iron, smooth=False, loc=(pk, 0.0, 0.029), scale=(0.010, ch_len, 0.006))
        pg_o.parent = shield_root

    # Thick hammered-iron outer rim band around shield
    bm_sr = bmesh.new()
    r_segs = 48
    sr_prof = [(0.345, -0.032), (0.345, 0.038), (0.395, 0.038), (0.405, 0.0), (0.395, -0.032)]
    sr_rings = []
    for i in range(r_segs):
        a = (i / r_segs) * 2.0 * math.pi
        ca, sa = math.cos(a), math.sin(a)
        sr_rings.append([bm_sr.verts.new((rr * ca, rr * sa, zz)) for (rr, zz) in sr_prof])
    for i in range(r_segs):
        a0, a1 = sr_rings[i], sr_rings[(i + 1) % r_segs]
        for j in range(len(sr_prof)):
            jn = (j + 1) % len(sr_prof)
            bm_sr.faces.new((a0[j], a1[j], a1[jn], a0[jn]))
    sr_obj = link_mesh_obj("ShieldIronRim", bm_sr, mat_chain_iron, smooth=True)
    sr_obj.parent = shield_root

    # 12 tiny rivets around iron shield rim
    for ri in range(12):
        ra = ri * (2.0 * math.pi / 12.0)
        bm_rr = bmesh.new()
        bmesh.ops.create_uvsphere(bm_rr, u_segments=10, v_segments=6, radius=0.018)
        rr_o = link_mesh_obj(f"ShieldRimRivet_{ri}", bm_rr, mat_shield_boss, smooth=True, loc=(0.372 * math.cos(ra), 0.372 * math.sin(ra), 0.042))
        rr_o.parent = shield_root

    # Raised central domed forged-iron shield boss (umbo) + flange ring
    bm_fl = bmesh.new()
    bmesh.ops.create_cone(bm_fl, cap_ends=True, segments=32, radius1=0.165, radius2=0.155, depth=0.024, matrix=Matrix.Translation((0, 0, 0.035)))
    fl_obj = link_mesh_obj("ShieldBossFlange", bm_fl, mat_chain_iron, smooth=True)
    fl_obj.parent = shield_root

    bm_umbo = bmesh.new()
    bmesh.ops.create_uvsphere(bm_umbo, u_segments=28, v_segments=16, radius=0.125)
    umbo_obj = link_mesh_obj("ShieldBossUmbo", bm_umbo, mat_shield_boss, smooth=True, loc=(0, 0, 0.038), scale=(1.0, 1.0, 0.85))
    umbo_obj.parent = shield_root

    # 2. Sculpted 3D Heavy Iron-Spiked Oak Swinging Pendulum Log (left-lower quadrant)
    log_root = bpy.data.objects.new("PendulumLogRoot", None)
    bpy.context.collection.objects.link(log_root)
    log_root.location = (-0.27, -0.14, 0.25)
    # Angled diagonally swinging toward the shield, tilted slightly so we see the sawn log end-cap!
    log_root.rotation_euler = (math.radians(16.0), math.radians(24.0), math.radians(-36.0))

    # Main heavy cylindrical oak log (axis along X from -0.34 to +0.34)
    bm_log = bmesh.new()
    bmesh.ops.create_cone(
        bm_log, cap_ends=True, segments=28, radius1=0.145, radius2=0.155, depth=0.68,
        matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y")
    )
    log_obj = link_mesh_obj("PendulumOakLog", bm_log, mat_log_oak, smooth=True)
    log_obj.parent = log_root

    # Sawn log end-cap discs on +X and -X
    for sgn in (-1.0, 1.0):
        bm_ec = bmesh.new()
        bmesh.ops.create_cone(
            bm_ec, cap_ends=True, segments=24, radius1=0.140, radius2=0.135, depth=0.02,
            matrix=Matrix.Translation((sgn * 0.34, 0, 0)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
        )
        ec_o = link_mesh_obj(f"LogEndCap_{int(sgn)}", bm_ec, mat_log_end, smooth=True)
        ec_o.parent = log_root

    # 3 forged-iron reinforcement bands around log
    for b_idx, bx in enumerate((-0.24, 0.0, 0.24)):
        bm_bd = bmesh.new()
        bmesh.ops.create_cone(
            bm_bd, cap_ends=True, segments=28, radius1=0.162, radius2=0.162, depth=0.055,
            matrix=Matrix.Translation((bx, 0, 0)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
        )
        bd_o = link_mesh_obj(f"LogIronBand_{b_idx}", bm_bd, mat_chain_iron, smooth=True)
        bd_o.parent = log_root

    # 12 sharp sculpted conical forged-iron spikes protruding around the log!
    spike_specs = [
        (-0.14, 0.0), (-0.14, 72.0), (-0.14, 144.0), (-0.14, 216.0), (-0.14, 288.0),
        (0.13, 36.0), (0.13, 108.0), (0.13, 180.0), (0.13, 252.0), (0.13, 324.0),
        (0.0, 55.0), (0.0, 235.0),
    ]
    for sp_i, (sx, ang_deg) in enumerate(spike_specs):
        a = math.radians(ang_deg)
        ny, nz = math.cos(a), math.sin(a)
        bm_sp = bmesh.new()
        bmesh.ops.create_cone(bm_sp, cap_ends=True, segments=10, radius1=0.036, radius2=0.004, depth=0.16)
        # Align cone +Z axis with radial vector (0, ny, nz)
        rot_q = Vector((0.0, ny, nz)).to_track_quat("Z", "X")
        sp_o = link_mesh_obj(
            f"LogSpike_{sp_i}", bm_sp, mat_spike_steel, smooth=True,
            loc=(sx, ny * 0.20, nz * 0.20), rot=rot_q.to_euler()
        )
        sp_o.parent = log_root

    # 3. Sculpted 3D Interlocking Forged-Iron Chain Links from upper-center to log suspension bracket
    def _build_chain_link(name: str, loc, rot_euler):
        bm_lk = bmesh.new()
        # Stadium/oval torus ring in XY plane
        u_segs = 24
        v_segs = 10
        r_tube = 0.022
        rx, ry = 0.044, 0.078
        rings = []
        for i in range(u_segs):
            t = (i / u_segs) * 2.0 * math.pi
            cx, cy = rx * math.cos(t), ry * math.sin(t)
            # Tangent & outward normal in XY
            tx, ty = -rx * math.sin(t), ry * math.cos(t)
            tlen = math.sqrt(tx * tx + ty * ty) + 1e-8
            nx, ny = ty / tlen, -tx / tlen
            ring = []
            for j in range(v_segs):
                p = (j / v_segs) * 2.0 * math.pi
                cp, sp = math.cos(p), math.sin(p)
                vx = cx + r_tube * cp * nx
                vy = cy + r_tube * cp * ny
                vz = r_tube * sp
                ring.append(bm_lk.verts.new((vx, vy, vz)))
            rings.append(ring)
        for i in range(u_segs):
            r0, r1 = rings[i], rings[(i + 1) % u_segs]
            for j in range(v_segs):
                jn = (j + 1) % v_segs
                bm_lk.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
        return link_mesh_obj(name, bm_lk, mat_chain_iron, smooth=True, loc=loc, rot=rot_euler)

    p_start = Vector((0.06, 0.72, 0.11))
    p_end = Vector((-0.24, -0.02, 0.28))
    chain_vec = p_end - p_start
    chain_angle_z = math.atan2(chain_vec.y, chain_vec.x) - math.pi * 0.5
    n_links = 8
    for li in range(n_links):
        t = li / (n_links - 1)
        pos = p_start.lerp(p_end, t)
        twist_y = math.radians(14.0 if li % 2 == 0 else 86.0)
        _build_chain_link(f"ChainLink_{li}", pos, (0.0, twist_y, chain_angle_z))

    out_path = str(UI_CRESTS_DIR / "crest_deathrun.png")
    bpy.context.scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)


def build_all_medallions() -> None:
    UI_CRESTS_DIR.mkdir(parents=True, exist_ok=True)
    print("[Part B] Rendering 4 Cycles 3D bas-relief hammered-bronze medallions (256x256 RGBA)...")
    render_crest_prophunt()
    print("  -> crest_prophunt.png done")
    render_crest_ttt()
    print("  -> crest_ttt.png done")
    render_crest_flood()
    print("  -> crest_flood.png done")
    render_crest_deathrun()
    print("  -> crest_deathrun.png done")
    print("[Part B] Done ->", UI_CRESTS_DIR)


# ==============================================================================
# Entry Point
# ==============================================================================

def main() -> None:
    build_all_ui_skin_pngs()
    build_all_medallions()
    print("[ALL DONE] Generated 8 uGUI skin PNGs + 4 Cycles 3D medallions.")


if __name__ == "__main__":
    main()
