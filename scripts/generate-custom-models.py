#!/usr/bin/env python3
"""
Deterministic 100% Pure-Python-3 Valheim Custom Low-Poly 3D Model,
Pixel-Art PBR Texture (256x256 RGBA8 + Unity DXT5nm Normal + Emission),
and Software Z-Buffered 3D Preview Renderer.

ZERO external packages — uses only Python 3 standard library.

Coordinate System & Winding Contract (Unity Left-Handed):
  - Axes: +X Right, +Y Up, +Z Front/Forward, scale in Valheim meters (Y = 0 ground).
  - Triangles: Front-facing is CLOCKWISE viewed from outside in Unity's LH space.
  - Algebraic invariant verified on every triangle:
        dot(cross(v1 - v0, v2 - v0), outward_normal) > 0
  - C# loaders should load (v, vt, vn) and triangle indices (i0, i1, i2) verbatim
    into UnityEngine.Mesh without X-flipping or reversing triangle winding.

Normal Map Encoding (Unity Desktop DXT5nm):
  - R = 255
  - G = clamp(round((ny * 0.5 + 0.5) * 255), 0, 255)
  - B = 255
  - A = clamp(round((nx * 0.5 + 0.5) * 255), 0, 255)
  - Unity UnpackNormal reads normal.xy = packed.wy * 2 - 1 (w=A=nx, y=G=ny).
"""

import argparse
import concurrent.futures
import json
import math
import os
import random
import struct
import time
import zlib
from pathlib import Path

# =============================================================================
# Paths
# =============================================================================

REPO_ROOT = Path(__file__).resolve().parent.parent
MODELS_OUT_DIR = REPO_ROOT / "assets" / "custom-models"
DEFAULT_PREVIEW_OUT_DIR = MODELS_OUT_DIR / "previews"
UI_CRESTS_OUT_DIR = MODELS_OUT_DIR / "ui-crests"

TEX_SIZE = 256


# =============================================================================
# 3D Math Utilities
# =============================================================================

def clamp(val, lo, hi):
    if val < lo:
        return lo
    if val > hi:
        return hi
    return val


def clamp01(val):
    if val < 0.0:
        return 0.0
    if val > 1.0:
        return 1.0
    return val


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(edge0, edge1, x):
    t = clamp01((x - edge0) / (edge1 - edge0)) if edge1 != edge0 else 0.0
    return t * t * (3.0 - 2.0 * t)


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def v_len(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def v_norm(a):
    l = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
    if l < 1e-12:
        return (0.0, 1.0, 0.0)
    inv = 1.0 / l
    return (a[0] * inv, a[1] * inv, a[2] * inv)


def v_lerp(a, b, t):
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


def rot_x(p, ang):
    c = math.cos(ang)
    s = math.sin(ang)
    return (p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c)


def rot_y(p, ang):
    c = math.cos(ang)
    s = math.sin(ang)
    return (p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c)


def rot_z(p, ang):
    c = math.cos(ang)
    s = math.sin(ang)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2])


def rot_euler(p, euler):
    rx, ry, rz = euler
    if rx:
        p = rot_x(p, rx)
    if ry:
        p = rot_y(p, ry)
    if rz:
        p = rot_z(p, rz)
    return p


def eval_cubic_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    u2 = u * u
    t2 = t * t
    w0 = u2 * u
    w1 = 3.0 * u2 * t
    w2 = 3.0 * u * t2
    w3 = t2 * t
    return (
        p0[0] * w0 + p1[0] * w1 + p2[0] * w2 + p3[0] * w3,
        p0[1] * w0 + p1[1] * w1 + p2[1] * w2 + p3[1] * w3,
        p0[2] * w0 + p1[2] * w1 + p2[2] * w2 + p3[2] * w3,
    )


def compute_parallel_transport_frames(points, initial_up=(0.0, 1.0, 0.0)):
    """Twist-free Bishop frames (tangent, right, up) along a 3D polyline."""
    n = len(points)
    tangents = []
    for i in range(n):
        if i == 0:
            t = v_sub(points[1], points[0])
        elif i == n - 1:
            t = v_sub(points[-1], points[-2])
        else:
            t = v_sub(points[i + 1], points[i - 1])
        tangents.append(v_norm(t))

    frames = []
    t0 = tangents[0]
    up0 = initial_up
    if abs(v_dot(t0, up0)) > 0.95:
        up0 = (0.0, 0.0, 1.0) if abs(t0[2]) < 0.9 else (1.0, 0.0, 0.0)
    r0 = v_norm(v_cross(up0, t0))
    u0 = v_norm(v_cross(t0, r0))
    frames.append((t0, r0, u0))

    for i in range(1, n):
        t_prev, r_prev, u_prev = frames[-1]
        t_cur = tangents[i]
        axis = v_cross(t_prev, t_cur)
        sin_a = v_len(axis)
        cos_a = clamp(v_dot(t_prev, t_cur), -1.0, 1.0)
        if sin_a < 1e-6:
            r_cur = r_prev
        else:
            k = v_mul(axis, 1.0 / sin_a)
            # Rodrigues rotation of r_prev around k by atan2(sin_a, cos_a)
            ang = math.atan2(sin_a, cos_a)
            ca = math.cos(ang)
            sa = math.sin(ang)
            kdr = v_dot(k, r_prev)
            kxr = v_cross(k, r_prev)
            r_cur = (
                r_prev[0] * ca + kxr[0] * sa + k[0] * kdr * (1.0 - ca),
                r_prev[1] * ca + kxr[1] * sa + k[1] * kdr * (1.0 - ca),
                r_prev[2] * ca + kxr[2] * sa + k[2] * kdr * (1.0 - ca),
            )
        # Re-orthogonalize
        r_cur = v_norm(v_sub(r_cur, v_mul(t_cur, v_dot(r_cur, t_cur))))
        u_cur = v_norm(v_cross(t_cur, r_cur))
        frames.append((t_cur, r_cur, u_cur))
    return frames


# =============================================================================
# PNG Encoder (Pure Python stdlib zlib + struct)
# =============================================================================

def write_png_rgba(path, width, height, rgba_bytes):
    """Write an 8-bit RGBA PNG file deterministically."""
    assert len(rgba_bytes) == width * height * 4

    def make_chunk(chunk_type, data):
        chunk = chunk_type + data
        crc = zlib.crc32(chunk) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk + struct.pack(">I", crc)

    raw = bytearray((width * 4 + 1) * height)
    stride = width * 4
    for y in range(height):
        dst_off = y * (stride + 1)
        src_off = y * stride
        raw[dst_off] = 0  # filter type 0 (None)
        raw[dst_off + 1 : dst_off + 1 + stride] = rgba_bytes[src_off : src_off + stride]

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)

    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png.extend(make_chunk(b"IHDR", ihdr))
    png.extend(make_chunk(b"IDAT", idat))
    png.extend(make_chunk(b"IEND", b""))

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


# =============================================================================
# Deterministic Hash / Noise Utilities for Pixel-Art PBR Textures
# =============================================================================

def hash2i(x, y, seed):
    h = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return (h & 0xFFFFFF) / 16777215.0


def value_noise(x, y, seed):
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    n00 = hash2i(ix, iy, seed)
    n10 = hash2i(ix + 1, iy, seed)
    n01 = hash2i(ix, iy + 1, seed)
    n11 = hash2i(ix + 1, iy + 1, seed)
    nx0 = n00 + (n10 - n00) * ux
    nx1 = n01 + (n11 - n01) * ux
    return nx0 + (nx1 - nx0) * uy


def fbm2(x, y, seed, octaves=3):
    val = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for o in range(octaves):
        val += value_noise(x * freq, y * freq, seed + o * 97) * amp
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


# =============================================================================
# Authentic Elder Futhark Rune Vector Stroke Definitions
# Coordinates in normalized glyph box [0, 1] x [0, 1] (y=0 top, y=1 bottom)
# =============================================================================

ELDER_FUTHARK = {
    "fehu": [((0.28, 0.92), (0.28, 0.08)), ((0.28, 0.34), (0.78, 0.08)), ((0.28, 0.58), (0.74, 0.34))],
    "uruz": [((0.24, 0.92), (0.24, 0.12)), ((0.24, 0.12), (0.74, 0.36)), ((0.74, 0.36), (0.76, 0.92))],
    "thurisaz": [((0.28, 0.08), (0.28, 0.92)), ((0.28, 0.26), (0.76, 0.50)), ((0.76, 0.50), (0.28, 0.74))],
    "ansuz": [((0.28, 0.08), (0.28, 0.92)), ((0.28, 0.14), (0.78, 0.38)), ((0.28, 0.44), (0.78, 0.68))],
    "raido": [((0.26, 0.08), (0.26, 0.92)), ((0.26, 0.10), (0.74, 0.34)), ((0.74, 0.34), (0.28, 0.54)), ((0.30, 0.54), (0.76, 0.92))],
    "kaunan": [((0.72, 0.14), (0.24, 0.50)), ((0.24, 0.50), (0.72, 0.86))],
    "gebo": [((0.20, 0.12), (0.80, 0.88)), ((0.80, 0.12), (0.20, 0.88))],
    "wunjo": [((0.28, 0.08), (0.28, 0.92)), ((0.28, 0.12), (0.76, 0.34)), ((0.76, 0.34), (0.28, 0.56))],
    "hagalaz": [((0.24, 0.08), (0.24, 0.92)), ((0.76, 0.08), (0.76, 0.92)), ((0.24, 0.30), (0.76, 0.70))],
    "isa": [((0.50, 0.08), (0.50, 0.92)), ((0.34, 0.22), (0.66, 0.22)), ((0.34, 0.78), (0.66, 0.78))],
    "eihwaz": [((0.50, 0.08), (0.50, 0.92)), ((0.50, 0.08), (0.78, 0.28)), ((0.50, 0.92), (0.22, 0.72))],
    "algiz": [((0.50, 0.08), (0.50, 0.92)), ((0.50, 0.44), (0.20, 0.14)), ((0.50, 0.44), (0.80, 0.14))],
    "sowilo": [((0.72, 0.10), (0.26, 0.46)), ((0.26, 0.46), (0.74, 0.56)), ((0.74, 0.56), (0.28, 0.92))],
    "tiwaz": [((0.50, 0.08), (0.50, 0.92)), ((0.50, 0.08), (0.20, 0.36)), ((0.50, 0.08), (0.80, 0.36))],
    "berkanan": [((0.28, 0.08), (0.28, 0.92)), ((0.28, 0.10), (0.74, 0.30)), ((0.74, 0.30), (0.28, 0.50)), ((0.28, 0.50), (0.74, 0.70)), ((0.74, 0.70), (0.28, 0.90))],
    "mannaz": [((0.22, 0.08), (0.22, 0.92)), ((0.78, 0.08), (0.78, 0.92)), ((0.22, 0.12), (0.78, 0.54)), ((0.78, 0.12), (0.22, 0.54))],
    "laguz": [((0.30, 0.08), (0.30, 0.92)), ((0.30, 0.10), (0.76, 0.38))],
    "othala": [((0.50, 0.10), (0.22, 0.42)), ((0.50, 0.10), (0.78, 0.42)), ((0.22, 0.42), (0.78, 0.90)), ((0.78, 0.42), (0.22, 0.90))],
    "dagaz": [((0.20, 0.12), (0.20, 0.88)), ((0.80, 0.12), (0.80, 0.88)), ((0.20, 0.12), (0.80, 0.88)), ((0.80, 0.12), (0.20, 0.88))],
    "ingwaz": [((0.50, 0.14), (0.22, 0.50)), ((0.22, 0.50), (0.50, 0.86)), ((0.50, 0.86), (0.78, 0.50)), ((0.78, 0.50), (0.50, 0.14))],
}


# =============================================================================
# 256x256 Pixel-Art PBR Atlas Canvas (Albedo + Heightfield -> DXT5nm + Emission)
# =============================================================================

class AtlasCanvas:
    """
    Holds 256x256 pixel buffers:
      - albedo: RGB float [0..255]
      - height: float heightfield (used to derive Unity Desktop DXT5nm normals)
      - emission: RGB float [0..255] (black everywhere except glowing rune channels/eyes)
      - zone_id: int zone tag per pixel so normal finite differences never bleed across atlas seams
    """

    def __init__(self, size=TEX_SIZE, seed=1001):
        self.size = size
        self.seed = seed
        n = size * size
        self.albedo_r = [48.0] * n
        self.albedo_g = [40.0] * n
        self.albedo_b = [34.0] * n
        self.height = [0.5] * n
        self.emis_r = [0.0] * n
        self.emis_g = [0.0] * n
        self.emis_b = [0.0] * n
        self.zone = [0] * n
        self._next_zone = 1

    def uv_rect(self, x0, y0, x1, y1, pad=2):
        """
        Convert pixel box [x0, x1) x [y0, y1) (top-left origin) to Unity UV rect
        (u0, v0, u1, v1) with bottom-left UV origin and safe texel padding.
        """
        s = float(self.size)
        u0 = (x0 + pad) / s
        u1 = (x1 - pad) / s
        v1 = 1.0 - (y0 + pad) / s
        v0 = 1.0 - (y1 - pad) / s
        return (u0, v0, u1, v1)

    def _alloc_zone(self):
        z = self._next_zone
        self._next_zone += 1
        return z

    def set_px(self, x, y, r, g, b, h, zone_id, er=0.0, eg=0.0, eb=0.0):
        idx = y * self.size + x
        self.albedo_r[idx] = r
        self.albedo_g[idx] = g
        self.albedo_b[idx] = b
        self.height[idx] = h
        self.zone[idx] = zone_id
        self.emis_r[idx] = er
        self.emis_g[idx] = eg
        self.emis_b[idx] = eb

    def blend_emis(self, x, y, er, eg, eb):
        idx = y * self.size + x
        if er > self.emis_r[idx]:
            self.emis_r[idx] = er
        if eg > self.emis_g[idx]:
            self.emis_g[idx] = eg
        if eb > self.emis_b[idx]:
            self.emis_b[idx] = eb

    def paint_wood_planks(
        self,
        box,
        base_rgb=(98, 66, 40),
        dark_rgb=(42, 26, 16),
        hi_rgb=(136, 98, 62),
        plank_count=4,
        vertical=True,
        seed_offset=0,
    ):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                if vertical:
                    u_along = lx
                    v_along = ly
                    span = w
                else:
                    u_along = ly
                    v_along = lx
                    span = h_box

                plank_w = max(4.0, span / float(plank_count))
                plank_idx = int(u_along / plank_w)
                plank_pos = (u_along % plank_w) / plank_w
                plank_seed = sd + plank_idx * 31

                # Subtle plank-to-plank tint variation
                tint = 0.90 + 0.20 * hash2i(plank_idx, 7, sd)

                # Rich elongated wood grain with subtle wave
                warp = fbm2(u_along * 0.09, v_along * 0.035, plank_seed + 5, 2) * 3.5
                grain_wave = math.sin((u_along * 0.65 + warp) * 1.45) * 0.5 + 0.5
                fine_grain = value_noise(u_along * 0.55, v_along * 0.09, plank_seed + 19)
                grain = grain_wave * 0.58 + fine_grain * 0.42

                # Occasional dark knot rings
                knot_n = value_noise(u_along * 0.06, v_along * 0.06, plank_seed + 83)
                knot_dark = smoothstep(0.76, 0.92, knot_n) * 0.42

                # Plank bevel seam groove
                edge_dist = min(plank_pos, 1.0 - plank_pos) * plank_w
                seam = 1.0 - smoothstep(0.0, 2.2, edge_dist)

                # Subtle horizontal weathering / dirt gradient near ends
                weather = fbm2(lx * 0.06, ly * 0.06, sd + 123, 3)

                # Pixel-art stepped value quantization for crisp Valheim Point-filter charm
                tone = clamp01(grain * 0.72 + weather * 0.28 - knot_dark)
                tone_q = math.floor(tone * 7.0 + 0.35) / 7.0
                tone = tone * 0.45 + tone_q * 0.55

                ao = 1.0 - seam * 0.68 - knot_dark * 0.35
                # Slight edge highlight right beside bevel seam
                bevel_hi = smoothstep(1.5, 2.6, edge_dist) * (1.0 - smoothstep(2.6, 4.5, edge_dist)) * 0.14

                r = lerp(dark_rgb[0], lerp(base_rgb[0], hi_rgb[0], tone), ao) * tint + bevel_hi * 45.0
                g = lerp(dark_rgb[1], lerp(base_rgb[1], hi_rgb[1], tone), ao) * tint + bevel_hi * 36.0
                b = lerp(dark_rgb[2], lerp(base_rgb[2], hi_rgb[2], tone), ao) * tint + bevel_hi * 24.0

                ht = 0.58 + (grain - 0.5) * 0.20 - seam * 0.45 - knot_dark * 0.18 + bevel_hi * 0.15
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_celtic_knotwork(
        self,
        box,
        wood_rgb=(112, 76, 44),
        groove_rgb=(28, 17, 10),
        hi_rgb=(162, 118, 72),
        repeats=3,
        seed_offset=100,
    ):
        """Authentic woven over-under Celtic interlace band with deep carved channels."""
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            v = (y - y0 + 0.5) / float(h_box)
            for x in range(x0, x1):
                u = (x - x0 + 0.5) / float(w)

                # Top and bottom carved border rails
                border_top = abs(v - 0.10)
                border_bot = abs(v - 0.90)
                in_rail = (border_top < 0.055) or (border_bot < 0.055)

                # Interlace phase
                phase = u * repeats * 2.0 * math.pi
                # Two braided ribbons oscillating sinusoidally + center diamond loop
                y_a = 0.50 + 0.26 * math.sin(phase)
                y_b = 0.50 - 0.26 * math.sin(phase)
                y_c = 0.50 + 0.16 * math.sin(phase * 2.0 + math.pi * 0.5)

                da = abs(v - y_a)
                db = abs(v - y_b)
                dc = abs(v - y_c)

                ribbon_half = 0.088
                # Over-under alternation at crossings
                a_over_b = math.cos(phase) >= 0.0
                # Crossing proximity (near sin(phase) == 0)
                cross_t = abs(math.sin(phase))

                ht = 0.22  # recessed dark background cavity
                on_ribbon = False
                ribbon_ridge = 0.0

                if in_rail:
                    bd = min(border_top, border_bot)
                    profile = math.sqrt(max(0.0, 1.0 - (bd / 0.055) ** 2))
                    ht = 0.45 + 0.42 * profile
                    on_ribbon = True
                    ribbon_ridge = profile
                elif v > 0.155 and v < 0.845:
                    # Secondary inner weave first
                    if dc < 0.055:
                        p = math.sqrt(max(0.0, 1.0 - (dc / 0.055) ** 2))
                        ht = max(ht, 0.34 + 0.30 * p)
                        on_ribbon = True
                        ribbon_ridge = max(ribbon_ridge, p * 0.65)

                    # Primary braided strands with true over/under height plunge
                    if da < ribbon_half:
                        p = math.sqrt(max(0.0, 1.0 - (da / ribbon_half) ** 2))
                        under_dip = 0.0 if a_over_b else (1.0 - smoothstep(0.0, 0.48, cross_t)) * 0.34
                        ha = 0.42 + 0.52 * p - under_dip
                        if ha > ht:
                            ht = ha
                            on_ribbon = True
                            ribbon_ridge = p * (1.0 - under_dip * 1.4)

                    if db < ribbon_half:
                        p = math.sqrt(max(0.0, 1.0 - (db / ribbon_half) ** 2))
                        under_dip = 0.0 if (not a_over_b) else (1.0 - smoothstep(0.0, 0.48, cross_t)) * 0.34
                        hb = 0.42 + 0.52 * p - under_dip
                        if hb > ht:
                            ht = hb
                            on_ribbon = True
                            ribbon_ridge = p * (1.0 - under_dip * 1.4)

                # Subtle carved wood texture grain overlaid
                grain = fbm2(x * 0.18, y * 0.06, sd + 17, 2)
                ht = clamp01(ht + (grain - 0.5) * 0.06)

                if on_ribbon:
                    t = clamp01(ribbon_ridge * 0.78 + grain * 0.22)
                    t = math.floor(t * 6.0 + 0.3) / 6.0 * 0.5 + t * 0.5
                    r = lerp(wood_rgb[0], hi_rgb[0], t)
                    g = lerp(wood_rgb[1], hi_rgb[1], t)
                    b = lerp(wood_rgb[2], hi_rgb[2], t)
                    # Cavity darkening where ribbon dives under another strand
                    if ht < 0.55:
                        dip = clamp01((0.55 - ht) / 0.35)
                        r = lerp(r, groove_rgb[0], dip * 0.72)
                        g = lerp(g, groove_rgb[1], dip * 0.72)
                        b = lerp(b, groove_rgb[2], dip * 0.72)
                else:
                    # Deep carved cavity between braids
                    cav = 0.75 + 0.25 * grain
                    r = groove_rgb[0] * cav
                    g = groove_rgb[1] * cav
                    b = groove_rgb[2] * cav

                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_forged_iron(
        self,
        box,
        base_rgb=(66, 70, 76),
        dark_rgb=(28, 31, 36),
        hi_rgb=(132, 140, 150),
        rivets=True,
        rivet_cols=6,
        seed_offset=200,
    ):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            v = (ly + 0.5) / float(h_box)
            for x in range(x0, x1):
                lx = x - x0
                u = (lx + 0.5) / float(w)

                # Hammered iron dimples + subtle brushed forge scale
                hammer = fbm2(lx * 0.17, ly * 0.17, sd + 11, 3)
                micro = hash2i(lx, ly, sd + 43) * 0.12
                # Beveled top/bottom forged band edges
                edge = min(v, 1.0 - v)
                bevel = smoothstep(0.0, 0.14, edge)
                edge_wear = smoothstep(0.06, 0.16, edge) * (1.0 - smoothstep(0.16, 0.26, edge))

                ht = 0.35 + bevel * 0.28 + (hammer - 0.5) * 0.18
                tone = clamp01(hammer * 0.65 + micro + edge_wear * 0.35)

                # Raised forged rivets along centerline
                if rivets:
                    rx_spacing = w / float(rivet_cols)
                    rx_local = ((lx + rx_spacing * 0.5) % rx_spacing) - rx_spacing * 0.5
                    ry_local = ly - h_box * 0.5
                    r_dist = math.hypot(rx_local, ry_local)
                    r_rad = min(rx_spacing * 0.22, h_box * 0.18)
                    if r_dist < r_rad * 1.35:
                        if r_dist < r_rad:
                            dome = math.sqrt(max(0.0, 1.0 - (r_dist / r_rad) ** 2))
                            ht = max(ht, 0.62 + 0.36 * dome)
                            tone = clamp01(tone + 0.32 * dome)
                        else:
                            # Dark collar shadow around rivet base
                            ht -= 0.16
                            tone *= 0.48

                tone_q = math.floor(tone * 6.0 + 0.4) / 6.0
                tone = tone * 0.5 + tone_q * 0.5

                r = lerp(dark_rgb[0], lerp(base_rgb[0], hi_rgb[0], tone), 0.35 + 0.65 * bevel)
                g = lerp(dark_rgb[1], lerp(base_rgb[1], hi_rgb[1], tone), 0.35 + 0.65 * bevel)
                b = lerp(dark_rgb[2], lerp(base_rgb[2], hi_rgb[2], tone), 0.35 + 0.65 * bevel)

                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), clamp01(ht), zid)

        return self.uv_rect(*box)

    def paint_hammered_bronze(
        self,
        box,
        base_rgb=(158, 114, 52),
        dark_rgb=(64, 42, 18),
        hi_rgb=(228, 184, 96),
        patina=True,
        rivets=True,
        seed_offset=300,
    ):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            v = (ly + 0.5) / float(h_box)
            for x in range(x0, x1):
                lx = x - x0
                hammer = fbm2(lx * 0.18, ly * 0.18, sd + 29, 3)
                ring_groove = abs(math.sin(v * math.pi * 4.0))
                bead = smoothstep(0.0, 0.25, ring_groove)
                edge = min(v, 1.0 - v)
                bevel = smoothstep(0.0, 0.12, edge)

                ht = 0.40 + bevel * 0.25 + (hammer - 0.5) * 0.16 + bead * 0.10
                tone = clamp01(hammer * 0.68 + bead * 0.22 + (1.0 - abs(v - 0.5) * 2.0) * 0.12)

                if rivets:
                    rx_sp = w / 6.0
                    rxl = ((lx + rx_sp * 0.5) % rx_sp) - rx_sp * 0.5
                    ryl = ly - h_box * 0.5
                    rd = math.hypot(rxl, ryl)
                    rr = min(rx_sp * 0.20, h_box * 0.16)
                    if rd < rr:
                        dome = math.sqrt(max(0.0, 1.0 - (rd / rr) ** 2))
                        ht = max(ht, 0.65 + 0.33 * dome)
                        tone = clamp01(tone + 0.32 * dome)
                    elif rd < rr * 1.35:
                        ht -= 0.14
                        tone *= 0.55

                r = lerp(dark_rgb[0], lerp(base_rgb[0], hi_rgb[0], tone), 0.35 + 0.65 * bevel)
                g = lerp(dark_rgb[1], lerp(base_rgb[1], hi_rgb[1], tone), 0.35 + 0.65 * bevel)
                b = lerp(dark_rgb[2], lerp(base_rgb[2], hi_rgb[2], tone), 0.35 + 0.65 * bevel)

                if patina:
                    pat_n = fbm2(lx * 0.11, ly * 0.11, sd + 77, 2)
                    pat_m = smoothstep(0.62, 0.85, pat_n) * (1.0 - tone * 0.65)
                    r = lerp(r, 56.0, pat_m * 0.55)
                    g = lerp(g, 118.0, pat_m * 0.55)
                    b = lerp(b, 98.0, pat_m * 0.55)

                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), clamp01(ht), zid)

        return self.uv_rect(*box)

    def paint_aged_ivory_horn(self, box, seed_offset=400):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            v = ly / float(max(1, h_box - 1))
            for x in range(x0, x1):
                lx = x - x0
                u = lx / float(max(1, w - 1))

                # Longitudinal horn striations + transverse organic growth rings
                striation = fbm2(lx * 0.06, ly * 0.42, sd + 7, 3)
                rings = math.sin(u * 26.0 + fbm2(lx * 0.08, ly * 0.08, sd + 31, 2) * 3.0) * 0.5 + 0.5
                # Gradual aging from warm dark tip (u=0) to creamy aged ivory (u=0.65) to warm amber rim (u=1)
                tip_dark = 1.0 - smoothstep(0.0, 0.28, u) * 0.68
                base_col = (
                    lerp(132.0, 224.0, smoothstep(0.05, 0.55, u)),
                    lerp(106.0, 204.0, smoothstep(0.05, 0.55, u)),
                    lerp(72.0, 162.0, smoothstep(0.05, 0.55, u)),
                )
                shade = 0.78 + 0.22 * striation - (1.0 - rings) * 0.11 - tip_dark * 0.14
                r = base_col[0] * shade
                g = base_col[1] * shade
                b = base_col[2] * shade
                ht = clamp01(0.50 + (rings - 0.5) * 0.22 + (striation - 0.5) * 0.14)
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_stitched_leather(self, box, seed_offset=500):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            v = (ly + 0.5) / float(h_box)
            for x in range(x0, x1):
                lx = x - x0
                u = (lx + 0.5) / float(w)
                pebble = fbm2(lx * 0.28, ly * 0.28, sd + 19, 3)
                edge = min(u, 1.0 - u)
                bevel = smoothstep(0.0, 0.12, edge)

                r = lerp(42.0, 96.0, pebble * 0.75 + 0.25) * (0.65 + 0.35 * bevel)
                g = lerp(24.0, 56.0, pebble * 0.75 + 0.25) * (0.65 + 0.35 * bevel)
                b = lerp(14.0, 32.0, pebble * 0.75 + 0.25) * (0.65 + 0.35 * bevel)
                ht = 0.45 + bevel * 0.20 + (pebble - 0.5) * 0.14

                # Saddle stitching lines along edges
                if (abs(u - 0.16) < 0.035 or abs(u - 0.84) < 0.035) and ((ly // 4) % 2 == 0):
                    r, g, b = 178.0, 148.0, 102.0
                    ht = 0.78

                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), clamp01(ht), zid)

        return self.uv_rect(*box)

    def paint_nordic_granite(
        self,
        box,
        base_rgb=(96, 102, 108),
        dark_rgb=(42, 46, 52),
        hi_rgb=(150, 158, 166),
        moss_rgb=None,
        frost_rgb=None,
        chisel_blocks=True,
        seed_offset=600,
        speckle_amp=0.12,
    ):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            v = ly / float(max(1, h_box - 1))
            for x in range(x0, x1):
                lx = x - x0
                u = lx / float(max(1, w - 1))

                macro = fbm2(lx * 0.065, ly * 0.065, sd + 11, 3)
                chisel = fbm2(lx * 0.20, ly * 0.20, sd + 59, 3)
                speckle = hash2i(lx, ly, sd + 91)

                # Rock fracture cracks
                crack_v = abs(fbm2(lx * 0.09, ly * 0.09, sd + 137, 3) - 0.5)
                crack = 1.0 - smoothstep(0.0, 0.045, crack_v)

                seam = 0.0
                if chisel_blocks:
                    row = int(v * 4.0)
                    row_f = (v * 4.0) - row
                    col_shift = 0.5 if (row % 2 == 1) else 0.0
                    col_f = ((u * 2.0 + col_shift) % 1.0)
                    e_dist = min(row_f, 1.0 - row_f, col_f, 1.0 - col_f)
                    seam = (1.0 - smoothstep(0.0, 0.05, e_dist)) * 0.55

                tone = clamp01(
                    macro * (0.50 + (0.12 - speckle_amp) * 0.6)
                    + chisel * (0.38 + (0.12 - speckle_amp) * 0.4)
                    + speckle * speckle_amp
                    - crack * 0.45
                    - seam * 0.32
                )
                tone_q = math.floor(tone * 7.0 + 0.35) / 7.0
                tone = tone * 0.5 + tone_q * 0.5

                r = lerp(dark_rgb[0], lerp(base_rgb[0], hi_rgb[0], tone), 1.0 - crack * 0.65)
                g = lerp(dark_rgb[1], lerp(base_rgb[1], hi_rgb[1], tone), 1.0 - crack * 0.65)
                b = lerp(dark_rgb[2], lerp(base_rgb[2], hi_rgb[2], tone), 1.0 - crack * 0.65)

                if moss_rgb is not None:
                    mn = fbm2(lx * 0.08, ly * 0.08, sd + 211, 2)
                    mm = smoothstep(0.56, 0.78, mn) * smoothstep(0.35, 0.95, v)
                    r = lerp(r, moss_rgb[0], mm * 0.65)
                    g = lerp(g, moss_rgb[1], mm * 0.65)
                    b = lerp(b, moss_rgb[2], mm * 0.65)

                if frost_rgb is not None:
                    fn = fbm2(lx * 0.10, ly * 0.10, sd + 251, 3)
                    fm = smoothstep(0.54, 0.80, fn) * (0.4 + 0.6 * (1.0 - v))
                    r = lerp(r, frost_rgb[0], fm * 0.70)
                    g = lerp(g, frost_rgb[1], fm * 0.70)
                    b = lerp(b, frost_rgb[2], fm * 0.70)

                ht = clamp01(0.52 + (chisel - 0.5) * 0.34 + (macro - 0.5) * 0.18 - crack * 0.42 - seam * 0.25)
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def carve_runes_on_box(
        self,
        box,
        rune_names,
        glow_rgb=(255, 195, 72),
        border_frame=True,
        vertical=True,
        stroke_px=2.2,
    ):
        """
        Carve deep beveled Elder Futhark rune channels into an ALREADY-PAINTED box,
        preserving its background material while adding deep normal grooves, cavity AO,
        and emissive glow strictly inside the carved rune channels!
        """
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        count = len(rune_names)

        # Optional carved rectangular bezel border around the rune tablet
        if border_frame:
            for y in range(y0, y1):
                ly = y - y0
                for x in range(x0, x1):
                    lx = x - x0
                    d_edge = min(lx, w - 1 - lx, ly, h_box - 1 - ly)
                    idx = y * self.size + x
                    if 3 <= d_edge <= 6:
                        self.height[idx] = max(0.05, self.height[idx] - 0.32)
                        self.albedo_r[idx] *= 0.48
                        self.albedo_g[idx] *= 0.48
                        self.albedo_b[idx] *= 0.48
                    elif 7 <= d_edge <= 9:
                        self.height[idx] = min(0.98, self.height[idx] + 0.16)
                        self.albedo_r[idx] = min(255.0, self.albedo_r[idx] * 1.18)
                        self.albedo_g[idx] = min(255.0, self.albedo_g[idx] * 1.18)
                        self.albedo_b[idx] = min(255.0, self.albedo_b[idx] * 1.18)

        pad_x = 12 if border_frame else 6
        pad_y = 11 if border_frame else 6
        inner_w = max(8, w - 2 * pad_x)
        inner_h = max(8, h_box - 2 * pad_y)

        for ri, name in enumerate(rune_names):
            segs = ELDER_FUTHARK[name]
            if vertical:
                cell_h = inner_h / float(count)
                gx0 = x0 + pad_x
                gy0 = y0 + pad_y + ri * cell_h
                gw = float(inner_w)
                gh = cell_h * 0.88
            else:
                cell_w = inner_w / float(count)
                gx0 = x0 + pad_x + ri * cell_w
                gy0 = y0 + pad_y
                gw = cell_w * 0.88
                gh = float(inner_h)

            bx0 = max(x0, int(gx0 - stroke_px * 3))
            by0 = max(y0, int(gy0 - stroke_px * 3))
            bx1 = min(x1, int(gx0 + gw + stroke_px * 3) + 1)
            by1 = min(y1, int(gy0 + gh + stroke_px * 3) + 1)

            px_segs = [
                (gx0 + a[0] * gw, gy0 + a[1] * gh, gx0 + b[0] * gw, gy0 + b[1] * gh)
                for (a, b) in segs
            ]

            for y in range(by0, by1):
                py = y + 0.5
                for x in range(bx0, bx1):
                    px = x + 0.5
                    min_d = 1e9
                    for ax, ay, bx, by in px_segs:
                        d = dist_point_to_seg(px, py, ax, ay, bx, by)
                        if d < min_d:
                            min_d = d
                    if min_d < stroke_px * 2.1:
                        idx = y * self.size + x
                        if min_d < stroke_px:
                            # Deep V-carved emissive rune groove
                            core = 1.0 - (min_d / stroke_px)
                            self.height[idx] = max(0.02, self.height[idx] - 0.55 * (0.4 + 0.6 * core))
                            # Albedo tinted toward warm/glowing rune pigment inside groove
                            self.albedo_r[idx] = lerp(self.albedo_r[idx] * 0.45, glow_rgb[0], 0.55 + 0.45 * core)
                            self.albedo_g[idx] = lerp(self.albedo_g[idx] * 0.45, glow_rgb[1], 0.55 + 0.45 * core)
                            self.albedo_b[idx] = lerp(self.albedo_b[idx] * 0.45, glow_rgb[2], 0.55 + 0.45 * core)
                            # Bright emissive mask strictly inside carved rune channel
                            e_str = 0.55 + 0.45 * core
                            self.blend_emis(x, y, glow_rgb[0] * e_str, glow_rgb[1] * e_str, glow_rgb[2] * e_str)
                        else:
                            # Subtle dark chiseled rim bevel just outside groove
                            rim_t = 1.0 - (min_d - stroke_px) / (stroke_px * 1.1)
                            self.height[idx] = max(0.08, self.height[idx] - 0.14 * rim_t)
                            self.albedo_r[idx] *= 1.0 - 0.42 * rim_t
                            self.albedo_g[idx] *= 1.0 - 0.42 * rim_t
                            self.albedo_b[idx] *= 1.0 - 0.42 * rim_t

    def paint_dragon_scales(
        self,
        box,
        wood_rgb=(82, 54, 34),
        dark_rgb=(30, 18, 11),
        hi_rgb=(128, 88, 54),
        seed_offset=700,
    ):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                # Overlapping scalloped Norse dragon scales
                scale_w = 16.0
                scale_h = 14.0
                row = int(ly / scale_h)
                sx = ((lx + (row % 2) * (scale_w * 0.5)) % scale_w) / scale_w - 0.5
                sy = (ly % scale_h) / scale_h
                dist = math.hypot(sx * 1.85, sy * 1.05)
                ridge = smoothstep(0.95, 0.25, dist)
                rim = smoothstep(0.70, 0.88, dist) * (1.0 - smoothstep(0.88, 1.0, dist))
                grain = fbm2(lx * 0.14, ly * 0.35, sd + 17, 2)

                tone = clamp01(ridge * 0.65 + grain * 0.35 - rim * 0.45)
                r = lerp(dark_rgb[0], lerp(wood_rgb[0], hi_rgb[0], tone), 0.35 + 0.65 * ridge)
                g = lerp(dark_rgb[1], lerp(wood_rgb[1], hi_rgb[1], tone), 0.35 + 0.65 * ridge)
                b = lerp(dark_rgb[2], lerp(wood_rgb[2], hi_rgb[2], tone), 0.35 + 0.65 * ridge)
                ht = clamp01(0.28 + ridge * 0.56 - rim * 0.24 + (grain - 0.5) * 0.10)
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_frost_crystal(self, box, seed_offset=800):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            v = ly / float(max(1, h_box - 1))
            for x in range(x0, x1):
                lx = x - x0
                u = lx / float(max(1, w - 1))
                # Faceted icy internal planes & crystalline shimmer
                f1 = fbm2(lx * 0.08, ly * 0.16, sd + 13, 3)
                f2 = abs(math.sin((u * 6.0 + v * 2.5 + f1 * 0.8) * math.pi))
                vein = 1.0 - smoothstep(0.0, 0.12, abs(fbm2(lx * 0.12, ly * 0.12, sd + 47, 2) - 0.5))
                # Brighter icy cyan toward tip (top of box, v -> 0)
                tip_glow = smoothstep(0.88, 0.08, v)

                r = lerp(42.0, 178.0, tip_glow * 0.62 + vein * 0.28 + f2 * 0.14)
                g = lerp(138.0, 242.0, tip_glow * 0.58 + f1 * 0.25 + vein * 0.25)
                b = lerp(196.0, 255.0, tip_glow * 0.55 + f1 * 0.25 + vein * 0.20)
                ht = clamp01(0.45 + f2 * 0.30 + (f1 - 0.5) * 0.18 + vein * 0.16)

                # Soft frost-cyan internal luminescence along veins and tip
                em = clamp01(tip_glow * 0.42 + vein * 0.48)
                er = 32.0 * em
                eg = 210.0 * em
                eb = 255.0 * em
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid, er, eg, eb)

        return self.uv_rect(*box)

    def paint_ember_coals(self, box, glow_rgb=(255, 58, 34), seed_offset=900):
        x0, y0, x1, y1 = box
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            for x in range(x0, x1):
                lx = x - x0
                ly = y - y0
                n = fbm2(lx * 0.22, ly * 0.22, sd + 19, 3)
                crack = smoothstep(0.50, 0.80, n)
                r = lerp(24.0, glow_rgb[0], crack)
                g = lerp(16.0, glow_rgb[1], crack * 0.85)
                b = lerp(18.0, glow_rgb[2], crack * 0.55)
                ht = clamp01(0.75 - crack * 0.50 + hash2i(lx, ly, sd) * 0.10)
                self.set_px(
                    x, y, r, g, b, ht, zid,
                    glow_rgb[0] * crack * 0.95,
                    glow_rgb[1] * crack * 0.72,
                    glow_rgb[2] * crack * 0.35,
                )
        return self.uv_rect(*box)

    def paint_glow_eye(self, box, glow_rgb=(255, 178, 38), rim_rgb=(54, 34, 18), seed_offset=950):
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        cx = (w - 1) * 0.5
        cy = (h_box - 1) * 0.5
        rad = min(w, h_box) * 0.44

        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                dx = (lx - cx) / max(1.0, rad)
                dy = (ly - cy) / max(1.0, rad)
                d = math.hypot(dx, dy)
                if d < 0.85:
                    # Slit dragon/trickster pupil + radiant iris
                    slit = smoothstep(0.08, 0.22, abs(dx) + abs(dy) * 0.18)
                    core = clamp01(1.0 - d * 0.85) * (0.25 + 0.75 * slit)
                    r = lerp(rim_rgb[0], min(255.0, glow_rgb[0] * 1.1), core)
                    g = lerp(rim_rgb[1], min(255.0, glow_rgb[1] * 1.1), core)
                    b = lerp(rim_rgb[2], min(255.0, glow_rgb[2] * 1.1), core)
                    ht = 0.55 + math.sqrt(max(0.0, 1.0 - min(1.0, d) ** 2)) * 0.38
                    self.set_px(
                        x, y, r, g, b, ht, zid,
                        glow_rgb[0] * core,
                        glow_rgb[1] * core,
                        glow_rgb[2] * core,
                    )
                else:
                    n = hash2i(lx, ly, self.seed + seed_offset) * 16.0
                    self.set_px(x, y, rim_rgb[0] + n, rim_rgb[1] + n * 0.8, rim_rgb[2] + n * 0.6, 0.42, zid)
        return self.uv_rect(*box)

    def paint_loki_dial(self, box, glow_rgb=(44, 255, 126), seed_offset=980):
        """Circular carved bronze & dark-stone trickster rune dial with glowing emerald glyphs."""
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset
        cx = (w - 1) * 0.5
        cy = (h_box - 1) * 0.5
        rad = min(w, h_box) * 0.46

        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                dx = (lx - cx) / rad
                dy = (ly - cy) / rad
                d = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                n = fbm2(lx * 0.16, ly * 0.16, sd + 17, 2)

                # Base dark slate / iron dial plate
                r = 38.0 + n * 24.0
                g = 42.0 + n * 26.0
                b = 44.0 + n * 24.0
                ht = 0.52 + (n - 0.5) * 0.10
                er = eg = eb = 0.0

                # Outer hammered bronze bezel ring
                if 0.84 < d <= 1.02:
                    t = 1.0 - abs(d - 0.93) / 0.09
                    r = lerp(82.0, 186.0, t * 0.7 + n * 0.3)
                    g = lerp(60.0, 140.0, t * 0.7 + n * 0.3)
                    b = lerp(30.0, 68.0, t * 0.7 + n * 0.3)
                    ht = 0.72 + 0.22 * t
                # Glowing concentric emerald rune rings + 8 radial trickster spokes
                elif abs(d - 0.74) < 0.045 or abs(d - 0.42) < 0.040 or d < 0.16:
                    glow = 0.88
                    r = lerp(r, glow_rgb[0], 0.85)
                    g = lerp(g, glow_rgb[1], 0.85)
                    b = lerp(b, glow_rgb[2], 0.85)
                    ht = 0.20
                    er, eg, eb = glow_rgb[0] * glow, glow_rgb[1] * glow, glow_rgb[2] * glow
                elif 0.42 < d < 0.74:
                    # 8 radial rune notches around the dial
                    spoke = abs(math.sin(ang * 4.0))
                    tick = abs(math.sin(ang * 8.0 + d * 7.0))
                    if spoke < 0.16 or (tick < 0.18 and 0.50 < d < 0.66):
                        r = lerp(r, glow_rgb[0], 0.80)
                        g = lerp(g, glow_rgb[1], 0.80)
                        b = lerp(b, glow_rgb[2], 0.80)
                        ht = 0.18
                        er, eg, eb = glow_rgb[0] * 0.92, glow_rgb[1] * 0.92, glow_rgb[2] * 0.92
                elif 0.16 <= d <= 0.42:
                    # Inner triangular Loki serpent sigil
                    tri_v = abs(math.sin(ang * 3.0))
                    if tri_v < 0.15:
                        r = lerp(r, glow_rgb[0], 0.75)
                        g = lerp(g, glow_rgb[1], 0.75)
                        b = lerp(b, glow_rgb[2], 0.75)
                        ht = 0.22
                        er, eg, eb = glow_rgb[0] * 0.85, glow_rgb[1] * 0.85, glow_rgb[2] * 0.85

                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid, er, eg, eb)

        return self.uv_rect(*box)

    def paint_serpent_border_stone(self, box, base_rgb=(84, 88, 94), glow_rgb=(220, 32, 32), seed_offset=650):
        """Carved Nordic granite interlace serpent border with subtle blood-stained crevices."""
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            v = (y - y0 + 0.5) / float(h_box)
            for x in range(x0, x1):
                u = (x - x0 + 0.5) / float(w)
                chisel = fbm2(x * 0.18, y * 0.18, sd + 19, 3)

                # Braided serpent body running along u
                p = u * 4.0 * math.pi
                s1 = abs(v - (0.5 + 0.22 * math.sin(p)))
                s2 = abs(v - (0.5 - 0.22 * math.sin(p)))
                band = min(s1, s2)
                if band < 0.11:
                    prof = math.sqrt(max(0.0, 1.0 - (band / 0.11) ** 2))
                    # Scale cross-hatching on serpent body
                    scale = 0.85 + 0.15 * math.sin(u * 48.0 + v * 16.0)
                    ht = 0.45 + 0.45 * prof * scale
                    t = clamp01(0.45 + 0.40 * prof + (chisel - 0.5) * 0.25)
                    r = base_rgb[0] * (0.6 + 0.75 * t)
                    g = base_rgb[1] * (0.6 + 0.75 * t)
                    b = base_rgb[2] * (0.6 + 0.75 * t)
                    er = eg = eb = 0.0
                else:
                    ht = 0.20 + chisel * 0.10
                    r = base_rgb[0] * 0.36
                    g = base_rgb[1] * 0.32
                    b = base_rgb[2] * 0.34
                    er = eg = eb = 0.0
                    # Subtle blood-crimson oath stain in deep serpent channel
                    if band < 0.145:
                        r = lerp(r, glow_rgb[0] * 0.45, 0.45)
                        g = lerp(g, glow_rgb[1] * 0.25, 0.45)
                        b = lerp(b, glow_rgb[2] * 0.25, 0.45)

                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), clamp01(ht), zid, er, eg, eb)

        return self.uv_rect(*box)

    def paint_rope_coils(self, box, base_rgb=(162, 134, 86), dark_rgb=(74, 56, 32), hi_rgb=(208, 178, 122), seed_offset=1020):
        """Twisted braided hemp Viking mooring & lashing rope texture."""
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                # Diagonal twisted strands
                twist = math.sin((lx * 0.68 + ly * 0.42) * 1.15) * 0.5 + 0.5
                coil = math.sin(ly * 0.55) * 0.5 + 0.5
                fiber = fbm2(lx * 0.32, ly * 0.16, sd + 17, 2)
                ridge = clamp01(twist * 0.52 + coil * 0.32 + fiber * 0.16)
                r = lerp(dark_rgb[0], lerp(base_rgb[0], hi_rgb[0], ridge), 0.38 + 0.62 * ridge)
                g = lerp(dark_rgb[1], lerp(base_rgb[1], hi_rgb[1], ridge), 0.38 + 0.62 * ridge)
                b = lerp(dark_rgb[2], lerp(base_rgb[2], hi_rgb[2], ridge), 0.38 + 0.62 * ridge)
                ht = clamp01(0.24 + twist * 0.42 + coil * 0.24 + (fiber - 0.5) * 0.10)
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_striped_sail_cloth(self, box, stripes=7, red_rgb=(162, 34, 28), cream_rgb=(218, 206, 178), seed_offset=1060):
        """Weathered vertical red-and-white striped woven Viking wool square sail."""
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            v = ly / float(max(1, h_box - 1))
            for x in range(x0, x1):
                lx = x - x0
                u = lx / float(max(1, w - 1))
                # Vertical stripes (odd = weathered Viking crimson, even = warm unbleached wool)
                s_pos = u * stripes
                s_idx = int(min(stripes - 1, s_pos))
                s_frac = s_pos - s_idx
                is_red = (s_idx % 2 == 0)

                # Woven wool linen grid + wind crease folds
                weave = 0.88 + 0.12 * (math.sin(lx * 2.1) * math.cos(ly * 2.1) * 0.5 + 0.5)
                weather = fbm2(lx * 0.08, ly * 0.08, sd + 23, 3)
                fold = math.sin(v * math.pi * 5.0 + weather * 2.4) * 0.5 + 0.5
                seam = 1.0 - smoothstep(0.0, 0.055, min(s_frac, 1.0 - s_frac))
                # Rope hem border along top/bottom/sides
                edge = min(u, 1.0 - u, v, 1.0 - v)
                is_hem = edge < 0.045

                if is_hem:
                    r, g, b = 128.0 + weather * 28.0, 102.0 + weather * 24.0, 66.0 + weather * 18.0
                    ht = 0.72 + (weave - 0.88) * 0.5
                else:
                    base = red_rgb if is_red else cream_rgb
                    salt_fade = 0.82 + 0.24 * weather + (fold - 0.5) * 0.10 - seam * 0.26
                    r = base[0] * salt_fade * weave
                    g = base[1] * salt_fade * weave
                    b = base[2] * salt_fade * weave
                    ht = clamp01(0.48 + (fold - 0.5) * 0.22 + (weave - 0.94) * 0.45 - seam * 0.26)

                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_painted_shield(
        self,
        box,
        col_a=(156, 36, 32),
        col_b=(212, 198, 168),
        seed_offset=1100,
    ):
        """Circular quartered painted Viking wooden round shield face with iron rim & boss."""
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset
        cx = (w - 1) * 0.5
        cy = (h_box - 1) * 0.5
        rad = min(w, h_box) * 0.47

        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                dx = (lx - cx) / max(1.0, rad)
                dy = (ly - cy) / max(1.0, rad)
                d = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                n = fbm2(lx * 0.16, ly * 0.16, sd + 19, 3)

                if d < 0.24:
                    # Raised hammered iron shield boss dome
                    dome = math.sqrt(max(0.0, 1.0 - (d / 0.24) ** 2))
                    tone = clamp01(0.35 + 0.55 * dome + (n - 0.5) * 0.16)
                    r = lerp(34.0, 152.0, tone)
                    g = lerp(38.0, 158.0, tone)
                    b = lerp(44.0, 168.0, tone)
                    ht = 0.62 + 0.36 * dome
                elif d > 0.86:
                    # Riveted iron rim band
                    rim_t = 1.0 - abs(d - 0.93) / 0.09
                    tone = clamp01(0.32 + 0.48 * rim_t + (n - 0.5) * 0.18)
                    r = lerp(30.0, 118.0, tone)
                    g = lerp(33.0, 124.0, tone)
                    b = lerp(38.0, 134.0, tone)
                    ht = 0.64 + 0.24 * clamp01(rim_t)
                else:
                    # Swirled / quartered Viking painted wood planks
                    swirl = ang + d * 0.65
                    sector = int(math.floor((swirl + math.pi) / (math.pi * 0.5))) % 2
                    base = col_a if sector == 0 else col_b
                    plank = abs((lx % 10) - 5.0) / 5.0
                    seam = 1.0 - smoothstep(0.0, 0.18, 1.0 - plank)
                    wear = 0.78 + 0.30 * n - seam * 0.28
                    # Subtle painted battle scratches
                    sc = smoothstep(0.76, 0.90, fbm2(lx * 0.25, ly * 0.08, sd + 61, 2))
                    r = lerp(base[0] * wear, 92.0, sc * 0.45)
                    g = lerp(base[1] * wear, 68.0, sc * 0.45)
                    b = lerp(base[2] * wear, 46.0, sc * 0.45)
                    ht = clamp01(0.50 + (n - 0.5) * 0.16 - seam * 0.26 - sc * 0.12)

                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_glacier_snow(self, box, seed_offset=1140):
        """Snow-crusted arctic ice-floe plateau with subtle cyan frost fractures."""
        x0, y0, x1, y1 = box
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                drift = fbm2(lx * 0.07, ly * 0.07, sd + 11, 3)
                sparkle = fbm2(lx * 0.24, ly * 0.24, sd + 41, 2)
                crack_v = abs(fbm2(lx * 0.085, ly * 0.085, sd + 83, 3) - 0.5)
                crack = 1.0 - smoothstep(0.0, 0.045, crack_v)
                snow_t = clamp01(drift * 0.65 + sparkle * 0.35)
                r = lerp(186.0, 238.0, snow_t)
                g = lerp(218.0, 248.0, snow_t)
                b = lerp(234.0, 255.0, snow_t)
                # Turquoise-blue frost cracks peeking under snow crust
                r = lerp(r, 76.0, crack * 0.72)
                g = lerp(g, 178.0, crack * 0.65)
                b = lerp(b, 214.0, crack * 0.50)
                ht = clamp01(0.58 + (drift - 0.5) * 0.24 - crack * 0.38)
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_glacier_ice_cliff(self, box, seed_offset=1180):
        """Faceted translucent-looking turquoise-blue glacial ice cliff sides."""
        x0, y0, x1, y1 = box
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            v = ly / float(max(1, h_box - 1))  # 0 = top snow rim, 1 = deep submerged arctic ice
            for x in range(x0, x1):
                lx = x - x0
                facet = fbm2(lx * 0.12, ly * 0.18, sd + 17, 3)
                vein = 1.0 - smoothstep(0.0, 0.09, abs(fbm2(lx * 0.10, ly * 0.14, sd + 59, 2) - 0.5))
                snow_lip = 1.0 - smoothstep(0.04, 0.22, v + (facet - 0.5) * 0.12)
                # Deep turquoise at top -> rich arctic cobalt-teal below waterline
                r = lerp(74.0, 18.0, v) + facet * 32.0 + vein * 42.0
                g = lerp(196.0, 88.0, v) + facet * 36.0 + vein * 38.0
                b = lerp(224.0, 146.0, v) + facet * 28.0 + vein * 26.0
                r = lerp(r, 224.0, snow_lip)
                g = lerp(g, 242.0, snow_lip)
                b = lerp(b, 252.0, snow_lip)
                ht = clamp01(0.42 + facet * 0.34 + vein * 0.16 + snow_lip * 0.12)
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_copper_coil(self, box, seed_offset=1220):
        """Ribbed Dvergr wound copper induction coil texture."""
        x0, y0, x1, y1 = box
        zid = self._alloc_zone()
        sd = self.seed + seed_offset

        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                rib = math.sin(ly * 0.85) * 0.5 + 0.5
                sheen = fbm2(lx * 0.18, ly * 0.18, sd + 13, 2)
                t = clamp01(rib * 0.72 + sheen * 0.28)
                r = lerp(78.0, 226.0, t)
                g = lerp(38.0, 128.0, t)
                b = lerp(22.0, 74.0, t)
                ht = clamp01(0.22 + rib * 0.68)
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)

        return self.uv_rect(*box)

    def paint_roast_and_bread(self, box, mode="roast", seed_offset=1260):
        """Warm glazed feast roast meat or golden-brown crusty Viking bread."""
        x0, y0, x1, y1 = box
        zid = self._alloc_zone()
        sd = self.seed + seed_offset
        for y in range(y0, y1):
            ly = y - y0
            for x in range(x0, x1):
                lx = x - x0
                n = fbm2(lx * 0.14, ly * 0.14, sd + 29, 3)
                char = fbm2(lx * 0.26, ly * 0.26, sd + 67, 2)
                t = clamp01(n * 0.65 + char * 0.35)
                if mode == "roast":
                    r = lerp(82.0, 178.0, t)
                    g = lerp(34.0, 88.0, t)
                    b = lerp(20.0, 44.0, t)
                else:
                    r = lerp(136.0, 214.0, t)
                    g = lerp(88.0, 158.0, t)
                    b = lerp(40.0, 84.0, t)
                ht = clamp01(0.45 + (n - 0.5) * 0.32 + (char - 0.5) * 0.16)
                self.set_px(x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid)
        return self.uv_rect(*box)

    def paint_runic_crystal(self, box, core_rgb=(54, 210, 255), deep_rgb=(18, 86, 156), emis_gain=0.85, seed_offset=1300):
        """Faceted glowing runic crystal (azure, crimson, emerald, or gold)."""
        x0, y0, x1, y1 = box
        w = x1 - x0
        h_box = y1 - y0
        zid = self._alloc_zone()
        sd = self.seed + seed_offset
        for y in range(y0, y1):
            ly = y - y0
            v = ly / float(max(1, h_box - 1))
            for x in range(x0, x1):
                lx = x - x0
                u = lx / float(max(1, w - 1))
                f1 = fbm2(lx * 0.12, ly * 0.16, sd + 19, 3)
                f2 = abs(math.sin((u * 5.0 + v * 3.0 + f1 * 0.6) * math.pi))
                vein = 1.0 - smoothstep(0.0, 0.13, abs(fbm2(lx * 0.14, ly * 0.14, sd + 53, 2) - 0.5))
                center_glow = 1.0 - abs(v - 0.45) * 0.8
                t = clamp01(center_glow * 0.52 + vein * 0.32 + f2 * 0.16)
                r = lerp(deep_rgb[0], min(255.0, core_rgb[0] * 1.08), t)
                g = lerp(deep_rgb[1], min(255.0, core_rgb[1] * 1.08), t)
                b = lerp(deep_rgb[2], min(255.0, core_rgb[2] * 1.08), t)
                ht = clamp01(0.45 + f2 * 0.32 + vein * 0.18)
                em = clamp01((0.40 + 0.60 * t) * emis_gain)
                self.set_px(
                    x, y, clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), ht, zid,
                    core_rgb[0] * em, core_rgb[1] * em, core_rgb[2] * em,
                )
        return self.uv_rect(*box)

    def paint_axe_rune_steel(
        self,
        box,
        rune_names,
        glow_rgb=(42, 255, 124),
        vertical=False,
        seed_offset=1340,
    ):
        """Forged dark Viking weapon steel with brightened bevel edge & glowing rune inlay."""
        uv = self.paint_forged_iron(
            box,
            base_rgb=(74, 80, 88),
            dark_rgb=(28, 32, 38),
            hi_rgb=(162, 172, 184),
            rivets=False,
            seed_offset=seed_offset,
        )
        self.carve_runes_on_box(
            box,
            rune_names,
            glow_rgb=glow_rgb,
            border_frame=False,
            vertical=vertical,
            stroke_px=2.2,
        )
        return uv

    def build_rgba_buffers(self, normal_strength=4.2):
        """
        Return (albedo_bytes, normal_dxt5nm_bytes, emission_bytes) as RGBA8 bytearrays.
        Unity Desktop DXT5nm layout:
            R = 255, G = ny_u8, B = 255, A = nx_u8
        """
        s = self.size
        n = s * s
        albedo = bytearray(n * 4)
        normal = bytearray(n * 4)
        emis = bytearray(n * 4)

        ar, ag, ab = self.albedo_r, self.albedo_g, self.albedo_b
        er, eg, eb = self.emis_r, self.emis_g, self.emis_b
        H = self.height
        Z = self.zone

        for y in range(s):
            ym = y - 1 if y > 0 else 0
            yp = y + 1 if y < s - 1 else s - 1
            row = y * s
            row_m = ym * s
            row_p = yp * s
            for x in range(s):
                idx = row + x
                o = idx * 4

                albedo[o] = int(clamp(round(ar[idx]), 0, 255))
                albedo[o + 1] = int(clamp(round(ag[idx]), 0, 255))
                albedo[o + 2] = int(clamp(round(ab[idx]), 0, 255))
                albedo[o + 3] = 255

                emis[o] = int(clamp(round(er[idx]), 0, 255))
                emis[o + 1] = int(clamp(round(eg[idx]), 0, 255))
                emis[o + 2] = int(clamp(round(eb[idx]), 0, 255))
                emis[o + 3] = 255

                # Zone-clamped finite differences prevent false seams between UV tiles
                zc = Z[idx]
                hc = H[idx]
                xm = x - 1 if x > 0 else 0
                xp = x + 1 if x < s - 1 else s - 1

                h_l = H[row + xm] if Z[row + xm] == zc else hc
                h_r = H[row + xp] if Z[row + xp] == zc else hc
                h_u = H[row_m + x] if Z[row_m + x] == zc else hc  # +V is UP (y - 1)
                h_d = H[row_p + x] if Z[row_p + x] == zc else hc  # -V is DOWN (y + 1)

                dh_du = (h_r - h_l) * 0.5
                dh_dv = (h_u - h_d) * 0.5

                nx = -dh_du * normal_strength
                ny = -dh_dv * normal_strength
                nz = 1.0
                inv_l = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
                nx *= inv_l
                ny *= inv_l

                # Unity Desktop DXT5nm: R=255, G=ny, B=255, A=nx
                normal[o] = 255
                normal[o + 1] = int(clamp(round((ny * 0.5 + 0.5) * 255.0), 0, 255))
                normal[o + 2] = 255
                normal[o + 3] = int(clamp(round((nx * 0.5 + 0.5) * 255.0), 0, 255))

        return albedo, normal, emis


# =============================================================================
# Unity-Verified Low-Poly Mesh Builder
# =============================================================================

class MeshBuilder:
    """
    Constructs clean triangulated low-poly meshes in Unity Left-Handed coordinates
    (+X right, +Y up, +Z front/forward, meters, Y=0 ground plane).
    Every triangle (p0, p1, p2) satisfies dot(cross(p1 - p0, p2 - p0), vn) > 0.
    """

    def __init__(self, name):
        self.name = name
        # Each triangle stores: (p0, p1, p2, uv0, uv1, uv2, n0, n1, n2)
        self.tris = []

    def add_tri(self, p0, p1, p2, uv0, uv1, uv2, outward_hint=None, normals=None):
        e1 = v_sub(p1, p0)
        e2 = v_sub(p2, p0)
        fn = v_cross(e1, e2)
        area2 = v_len(fn)
        if area2 < 1e-10:
            return  # Skip degenerate sliver
        fn = v_mul(fn, 1.0 / area2)

        if outward_hint is not None:
            if v_dot(fn, outward_hint) < 0.0:
                p1, p2 = p2, p1
                uv1, uv2 = uv2, uv1
                fn = (-fn[0], -fn[1], -fn[2])
                if normals is not None:
                    normals = (normals[0], normals[2], normals[1])

        if normals is None:
            n0 = n1 = n2 = fn
        else:
            # Ensure smooth vertex normals agree with face winding
            n0, n1, n2 = (v_norm(normals[0]), v_norm(normals[1]), v_norm(normals[2]))
            if v_dot(fn, v_add(v_add(n0, n1), n2)) < 0.0:
                p1, p2 = p2, p1
                uv1, uv2 = uv2, uv1
                n1, n2 = n2, n1

        self.tris.append((p0, p1, p2, uv0, uv1, uv2, n0, n1, n2))

    def add_quad(self, p0, p1, p2, p3, uv0, uv1, uv2, uv3, outward_hint=None, normals=None):
        """Add quad (p0, p1, p2, p3) in perimeter order, split into 2 outward tris."""
        if outward_hint is None:
            # Compute combined face normal
            c1 = v_cross(v_sub(p1, p0), v_sub(p2, p0))
            c2 = v_cross(v_sub(p2, p0), v_sub(p3, p0))
            outward_hint = v_add(c1, c2)
        if normals is not None:
            n0, n1, n2, n3 = normals
            self.add_tri(p0, p1, p2, uv0, uv1, uv2, outward_hint, (n0, n1, n2))
            self.add_tri(p0, p2, p3, uv0, uv2, uv3, outward_hint, (n0, n2, n3))
        else:
            self.add_tri(p0, p1, p2, uv0, uv1, uv2, outward_hint)
            self.add_tri(p0, p2, p3, uv0, uv2, uv3, outward_hint)

    def add_polygon_cap(self, ring, uv_rect, outward_hint, reverse_center=None):
        """Fan-triangulate a convex/star-shaped ring cap with outward_hint."""
        n = len(ring)
        if n < 3:
            return
        cx = sum(p[0] for p in ring) / n
        cy = sum(p[1] for p in ring) / n
        cz = sum(p[2] for p in ring) / n
        center = reverse_center if reverse_center is not None else (cx, cy, cz)

        u0, v0, u1, v1 = uv_rect
        uc = (u0 + u1) * 0.5
        vc = (v0 + v1) * 0.5
        ur = (u1 - u0) * 0.46
        vr = (v1 - v0) * 0.46

        for i in range(n):
            j = (i + 1) % n
            a0 = (2.0 * math.pi * i) / n
            a1 = (2.0 * math.pi * j) / n
            uv_a = (uc + math.cos(a0) * ur, vc + math.sin(a0) * vr)
            uv_b = (uc + math.cos(a1) * ur, vc + math.sin(a1) * vr)
            self.add_tri(center, ring[i], ring[j], (uc, vc), uv_a, uv_b, outward_hint=outward_hint)

    def add_loft(
        self,
        rings,
        uv_rects,
        cap_start=True,
        cap_end=True,
        cap_start_uv=None,
        cap_end_uv=None,
        smooth=False,
        per_face_uv_fn=None,
        u_repeats=1.0,
    ):
        """
        Loft a closed multi-ring shell.
        rings: list of M rings, each a list of N 3D points ordered around the perimeter.
        uv_rects: either a single (u0, v0, u1, v1) or a list of (M-1) uv rects (one per band).
        per_face_uv_fn: optional callable(band_idx, face_idx, n_sides) -> (u0, v0, u1, v1)
        """
        m = len(rings)
        assert m >= 2
        n = len(rings[0])
        if isinstance(uv_rects, tuple):
            band_uvs = [uv_rects] * (m - 1)
        else:
            band_uvs = uv_rects

        # Precompute ring centroids for unambiguous outward normal hints
        centroids = []
        for ring in rings:
            centroids.append((
                sum(p[0] for p in ring) / n,
                sum(p[1] for p in ring) / n,
                sum(p[2] for p in ring) / n,
            ))

        # Optional smooth radial vertex normals
        v_norms = None
        if smooth:
            v_norms = []
            for r_i, ring in enumerate(rings):
                c = centroids[r_i]
                rn = [v_norm(v_sub(p, c)) for p in ring]
                v_norms.append(rn)

        for b in range(m - 1):
            rA = rings[b]
            rB = rings[b + 1]
            cMid = v_lerp(centroids[b], centroids[b + 1], 0.5)
            u0_b, v0_b, u1_b, v1_b = band_uvs[b]

            for i in range(n):
                j = (i + 1) % n
                p0 = rA[i]
                p1 = rA[j]
                p2 = rB[j]
                p3 = rB[i]
                face_mid = (
                    (p0[0] + p1[0] + p2[0] + p3[0]) * 0.25,
                    (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25,
                    (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25,
                )
                out_hint = v_sub(face_mid, cMid)
                if v_len(out_hint) < 1e-6:
                    out_hint = v_cross(v_sub(p1, p0), v_sub(p3, p0))

                if per_face_uv_fn is not None:
                    fu0, fv0, fu1, fv1 = per_face_uv_fn(b, i, n)
                    uv0 = (fu0, fv0)
                    uv1 = (fu1, fv0)
                    uv2 = (fu1, fv1)
                    uv3 = (fu0, fv1)
                else:
                    # Map u across perimeter, v from v0_b (bottom ring) to v1_b (top ring)
                    t0 = (i / float(n)) * u_repeats
                    t1 = ((i + 1) / float(n)) * u_repeats
                    # Keep within tile [u0_b, u1_b] via triangle ping-pong if u_repeats > 1
                    def map_u(t):
                        frac = t % 1.0
                        if t > 0 and frac == 0.0:
                            frac = 1.0
                        return lerp(u0_b, u1_b, frac)

                    if u_repeats <= 1.0:
                        ua = lerp(u0_b, u1_b, i / float(n))
                        ub = lerp(u0_b, u1_b, (i + 1) / float(n))
                    else:
                        # Clean per-face tile subdivision without wrap-around jump
                        seg_t0 = (i * u_repeats) % 1.0
                        seg_span = u_repeats / float(n)
                        if seg_t0 + seg_span <= 1.0001:
                            ua = lerp(u0_b, u1_b, seg_t0)
                            ub = lerp(u0_b, u1_b, min(1.0, seg_t0 + seg_span))
                        else:
                            ua = lerp(u0_b, u1_b, 0.0)
                            ub = lerp(u0_b, u1_b, min(1.0, seg_span))
                    uv0 = (ua, v0_b)
                    uv1 = (ub, v0_b)
                    uv2 = (ub, v1_b)
                    uv3 = (ua, v1_b)

                norms = None
                if smooth:
                    norms = (v_norms[b][i], v_norms[b][j], v_norms[b + 1][j], v_norms[b + 1][i])

                self.add_quad(p0, p1, p2, p3, uv0, uv1, uv2, uv3, outward_hint=out_hint, normals=norms)

        if cap_start:
            # Outward direction at start points away from centroids[1]
            start_out = v_norm(v_sub(centroids[0], centroids[1]))
            self.add_polygon_cap(rings[0], cap_start_uv or band_uvs[0], start_out)
        if cap_end:
            end_out = v_norm(v_sub(centroids[-1], centroids[-2]))
            self.add_polygon_cap(rings[-1], cap_end_uv or band_uvs[-1], end_out)

    def add_box(self, center, size, uv_rect, euler=(0.0, 0.0, 0.0)):
        """Add an oriented box centered at `center` with full dimensions `size=(sx, sy, sz)`."""
        hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
        local_verts = [
            (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
            (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
        ]
        verts = [v_add(rot_euler(p, euler), center) for p in local_verts]
        u0, v0, u1, v1 = uv_rect
        uvs = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))

        faces = [
            ((4, 5, 6, 7), (0, 0, 1)),   # +Z front
            ((1, 0, 3, 2), (0, 0, -1)),  # -Z back
            ((5, 1, 2, 6), (1, 0, 0)),   # +X right
            ((0, 4, 7, 3), (-1, 0, 0)),  # -X left
            ((7, 6, 2, 3), (0, 1, 0)),   # +Y top
            ((0, 1, 5, 4), (0, -1, 0)),  # -Y bottom
        ]
        for (a, b, c, d), ln in faces:
            wn = rot_euler(ln, euler)
            self.add_quad(verts[a], verts[b], verts[c], verts[d], uvs[0], uvs[1], uvs[2], uvs[3], outward_hint=wn)

    def add_rivet(self, pos, normal, radius, height, uv_rect):
        """Add a crisp 4-sided pyramidal forged bolt-head stud protruding along `normal`."""
        n = v_norm(normal)
        ref = (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (1.0, 0.0, 0.0)
        t = v_norm(v_cross(ref, n))
        b = v_norm(v_cross(n, t))

        base_pts = []
        for k in range(4):
            ang = k * math.pi * 0.5 + math.pi * 0.25
            offset = v_add(v_mul(t, math.cos(ang) * radius), v_mul(b, math.sin(ang) * radius))
            # Slightly embed base inside surface (-0.004m) for zero gaps
            base_pts.append(v_add(v_add(pos, offset), v_mul(n, -0.003)))

        tip = v_add(pos, v_mul(n, height))
        u0, v0, u1, v1 = uv_rect
        uc, vc = (u0 + u1) * 0.5, (v0 + v1) * 0.5
        uv_corners = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))

        for k in range(4):
            k2 = (k + 1) % 4
            mid = v_lerp(base_pts[k], base_pts[k2], 0.5)
            out_h = v_add(v_sub(mid, pos), v_mul(n, height * 0.5))
            self.add_tri(base_pts[k], base_pts[k2], tip, uv_corners[k], uv_corners[k2], (uc, vc), outward_hint=out_h)

        # Back cap so sub-shell is strictly closed positive volume
        self.add_polygon_cap(base_pts, uv_rect, v_mul(n, -1.0))

    def add_tube_along_curve(
        self,
        points,
        radii,
        sides,
        uv_rects,
        cap_start=True,
        cap_end=True,
        end_hollow_depth=0.0,
        end_hollow_uv=None,
        smooth=False,
        ring_scale_ru=(1.0, 1.0),
        initial_up=(0.0, 1.0, 0.0),
    ):
        """
        Sweep an N-sided circular/elliptical tube along a 3D curve using parallel-transport frames.
        Supports optional recessed hollow mouth/bell at the end (e.g. Gjallarhorn bell!).
        """
        frames = compute_parallel_transport_frames(points, initial_up=initial_up)
        rings = []
        sr, su = ring_scale_ru
        for i, pt in enumerate(points):
            _, right, up = frames[i]
            rad = radii[i]
            ring = []
            for k in range(sides):
                ang = (2.0 * math.pi * k) / sides
                off = v_add(v_mul(right, math.cos(ang) * rad * sr), v_mul(up, math.sin(ang) * rad * su))
                ring.append(v_add(pt, off))
            rings.append(ring)

        if end_hollow_depth > 0.0:
            # Build outer tube without flat end cap, then fold rim inward into hollow throat!
            self.add_loft(rings, uv_rects, cap_start=cap_start, cap_end=False, smooth=smooth)
            t_end, r_end, u_end = frames[-1]
            p_end = points[-1]
            r_outer = radii[-1]
            r_lip = r_outer * 0.84
            r_throat = r_outer * 0.36

            rim_inner = []
            throat_ring = []
            p_lip = v_sub(p_end, v_mul(t_end, 0.012))
            p_throat = v_sub(p_end, v_mul(t_end, end_hollow_depth))
            for k in range(sides):
                ang = (2.0 * math.pi * k) / sides
                rim_inner.append(v_add(p_lip, v_add(v_mul(r_end, math.cos(ang) * r_lip * sr), v_mul(u_end, math.sin(ang) * r_lip * su))))
                throat_ring.append(v_add(p_throat, v_add(v_mul(r_end, math.cos(ang) * r_throat * sr), v_mul(u_end, math.sin(ang) * r_throat * su))))

            h_uv = end_hollow_uv or (uv_rects[-1] if isinstance(uv_rects, list) else uv_rects)
            u0, v0, u1, v1 = h_uv

            # Lip bevel ring (facing forward along +t_end)
            for k in range(sides):
                k2 = (k + 1) % sides
                ua = lerp(u0, u1, k / float(sides))
                ub = lerp(u0, u1, (k + 1) / float(sides))
                self.add_quad(
                    rings[-1][k], rings[-1][k2], rim_inner[k2], rim_inner[k],
                    (ua, v0), (ub, v0), (ub, v1), (ua, v1),
                    outward_hint=t_end,
                )
            # Inner bell wall (normals point INWARD toward bell centerline!)
            for k in range(sides):
                k2 = (k + 1) % sides
                ua = lerp(u0, u1, k / float(sides))
                ub = lerp(u0, u1, (k + 1) / float(sides))
                mid = v_lerp(v_lerp(rim_inner[k], rim_inner[k2], 0.5), v_lerp(throat_ring[k], throat_ring[k2], 0.5), 0.5)
                center_mid = v_lerp(p_lip, p_throat, 0.5)
                inward_hint = v_sub(center_mid, mid)
                self.add_quad(
                    rim_inner[k], rim_inner[k2], throat_ring[k2], throat_ring[k],
                    (ua, v0), (ub, v0), (ub, v1), (ua, v1),
                    outward_hint=inward_hint,
                )
            # Dark throat plug facing outward along +t_end
            self.add_polygon_cap(throat_ring, h_uv, t_end)
        else:
            self.add_loft(rings, uv_rects, cap_start=cap_start, cap_end=cap_end, smooth=smooth)

        return frames

    def add_ribbon_along_curve(self, points, width, thickness, uv_rect, initial_up=(0.0, 0.0, 1.0)):
        """Sweep a rectangular leather/iron strap along a 3D curve."""
        frames = compute_parallel_transport_frames(points, initial_up=initial_up)
        hw = width * 0.5
        ht = thickness * 0.5
        rings = []
        for i, pt in enumerate(points):
            _, right, up = frames[i]
            ring = [
                v_add(pt, v_add(v_mul(right, -hw), v_mul(up, -ht))),
                v_add(pt, v_add(v_mul(right, hw), v_mul(up, -ht))),
                v_add(pt, v_add(v_mul(right, hw), v_mul(up, ht))),
                v_add(pt, v_add(v_mul(right, -hw), v_mul(up, ht))),
            ]
            rings.append(ring)
        self.add_loft(rings, uv_rect, cap_start=True, cap_end=True, smooth=False)

    def add_torus(
        self,
        center,
        major_r,
        minor_r,
        major_segs,
        minor_segs,
        uv_rect,
        euler=(0.0, 0.0, 0.0),
        minor_scale_y=1.0,
    ):
        """Add a closed 3D torus ring (default lying in XZ plane around +Y axis, then rotated by euler)."""
        u0, v0, u1, v1 = uv_rect
        rings = []
        for i in range(major_segs):
            a = (2.0 * math.pi * i) / major_segs
            ca, sa = math.cos(a), math.sin(a)
            ring = []
            for j in range(minor_segs):
                b = (2.0 * math.pi * j) / minor_segs
                cb, sb = math.cos(b), math.sin(b)
                rr = major_r + cb * minor_r
                lp = (ca * rr, sb * minor_r * minor_scale_y, sa * rr)
                ring.append(v_add(rot_euler(lp, euler), center))
            rings.append(ring)

        for i in range(major_segs):
            i2 = (i + 1) % major_segs
            a_mid = (2.0 * math.pi * (i + 0.5)) / major_segs
            tube_c_local = (math.cos(a_mid) * major_r, 0.0, math.sin(a_mid) * major_r)
            tube_c = v_add(rot_euler(tube_c_local, euler), center)
            ua = lerp(u0, u1, (i % 4) / 4.0)
            ub = lerp(u0, u1, ((i % 4) + 1) / 4.0)
            for j in range(minor_segs):
                j2 = (j + 1) % minor_segs
                p0 = rings[i][j]
                p1 = rings[i2][j]
                p2 = rings[i2][j2]
                p3 = rings[i][j2]
                fmid = (
                    (p0[0] + p1[0] + p2[0] + p3[0]) * 0.25,
                    (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25,
                    (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25,
                )
                out_h = v_sub(fmid, tube_c)
                va = lerp(v0, v1, j / float(minor_segs))
                vb = lerp(v0, v1, (j + 1) / float(minor_segs))
                self.add_quad(p0, p1, p2, p3, (ua, va), (ub, va), (ub, vb), (ua, vb), outward_hint=out_h)

    def add_crystal(self, center, radius, half_h, sides, uv_rect, euler=(0.0, 0.0, 0.0)):
        """Add a crisp faceted bipyramidal runic crystal."""
        def xform(lp):
            return v_add(rot_euler(lp, euler), center)

        r_bot = [xform((math.cos(2 * math.pi * k / sides) * radius * 0.14, -half_h, math.sin(2 * math.pi * k / sides) * radius * 0.14)) for k in range(sides)]
        r_lo = [xform((math.cos(2 * math.pi * k / sides) * radius * 0.88, -half_h * 0.32, math.sin(2 * math.pi * k / sides) * radius * 0.88)) for k in range(sides)]
        r_hi = [xform((math.cos(2 * math.pi * k / sides) * radius, half_h * 0.22, math.sin(2 * math.pi * k / sides) * radius)) for k in range(sides)]
        r_top = [xform((math.cos(2 * math.pi * k / sides) * radius * 0.10, half_h, math.sin(2 * math.pi * k / sides) * radius * 0.10)) for k in range(sides)]
        self.add_loft([r_bot, r_lo, r_hi, r_top], uv_rect, cap_start=True, cap_end=True)

    def add_shield_disc(self, center, radius, thickness, uv_face, uv_rim, euler=(0.0, 0.0, 0.0), sides=12):
        """Add a Viking round wooden shield facing local +Z with iron rim and central domed boss."""
        def xform(lp):
            return v_add(rot_euler(lp, euler), center)

        hz = thickness * 0.5
        r_back = [xform((math.cos(2 * math.pi * k / sides) * radius, math.sin(2 * math.pi * k / sides) * radius, -hz)) for k in range(sides)]
        r_front = [xform((math.cos(2 * math.pi * k / sides) * radius, math.sin(2 * math.pi * k / sides) * radius, hz)) for k in range(sides)]
        self.add_loft(
            [r_back, r_front],
            uv_rim,
            cap_start=True,
            cap_end=True,
            cap_start_uv=uv_face,
            cap_end_uv=uv_face,
        )
        # Central protruding hammered-iron shield boss dome on +Z face
        boss_r0 = [xform((math.cos(2 * math.pi * k / 8) * radius * 0.26, math.sin(2 * math.pi * k / 8) * radius * 0.26, hz - 0.004)) for k in range(8)]
        boss_r1 = [xform((math.cos(2 * math.pi * k / 8) * radius * 0.20, math.sin(2 * math.pi * k / 8) * radius * 0.20, hz + 0.048)) for k in range(8)]
        boss_r2 = [xform((math.cos(2 * math.pi * k / 8) * radius * 0.07, math.sin(2 * math.pi * k / 8) * radius * 0.07, hz + 0.072)) for k in range(8)]
        self.add_loft([boss_r0, boss_r1, boss_r2], uv_rim, cap_start=True, cap_end=True)

    def add_curved_sail_sheet(self, x_min, x_max, y_min, y_max, cols, rows, billow_fn, thickness, uv_rect):
        """
        Build a closed double-sided thin curved sail mesh (front + back + sealed perimeter)
        so both faces render solid in Unity with strictly positive signed volume and 0 inverted tris.
        """
        u0, v0, u1, v1 = uv_rect
        front = []
        back = []
        for r in range(rows + 1):
            tv = r / float(rows)
            y = lerp(y_min, y_max, tv)
            f_row = []
            b_row = []
            for c in range(cols + 1):
                tu = c / float(cols)
                x = lerp(x_min, x_max, tu)
                z = billow_fn(tu, tv)
                f_row.append((x, y, z + thickness * 0.5))
                b_row.append((x, y, z - thickness * 0.5))
            front.append(f_row)
            back.append(b_row)

        for r in range(rows):
            va = lerp(v0, v1, r / float(rows))
            vb = lerp(v0, v1, (r + 1) / float(rows))
            for c in range(cols):
                ua = lerp(u0, u1, c / float(cols))
                ub = lerp(u0, u1, (c + 1) / float(cols))
                # Front surface (+Z outward)
                self.add_quad(
                    front[r][c], front[r][c + 1], front[r + 1][c + 1], front[r + 1][c],
                    (ua, va), (ub, va), (ub, vb), (ua, vb),
                    outward_hint=(0.0, 0.0, 1.0),
                )
                # Back surface (-Z outward)
                self.add_quad(
                    back[r][c + 1], back[r][c], back[r + 1][c], back[r + 1][c + 1],
                    (ub, va), (ua, va), (ua, vb), (ub, vb),
                    outward_hint=(0.0, 0.0, -1.0),
                )

        # Seal top (+Y) and bottom (-Y) edges
        for c in range(cols):
            ua = lerp(u0, u1, c / float(cols))
            ub = lerp(u0, u1, (c + 1) / float(cols))
            self.add_quad(front[rows][c], front[rows][c + 1], back[rows][c + 1], back[rows][c], (ua, v1), (ub, v1), (ub, v1), (ua, v1), outward_hint=(0.0, 1.0, 0.0))
            self.add_quad(back[0][c], back[0][c + 1], front[0][c + 1], front[0][c], (ua, v0), (ub, v0), (ub, v0), (ua, v0), outward_hint=(0.0, -1.0, 0.0))

        # Seal left (-X) and right (+X) edges
        for r in range(rows):
            va = lerp(v0, v1, r / float(rows))
            vb = lerp(v0, v1, (r + 1) / float(rows))
            self.add_quad(back[r][0], front[r][0], front[r + 1][0], back[r + 1][0], (u0, va), (u0, va), (u0, vb), (u0, vb), outward_hint=(-1.0, 0.0, 0.0))
            self.add_quad(front[r][cols], back[r][cols], back[r + 1][cols], front[r + 1][cols], (u1, va), (u1, va), (u1, vb), (u1, vb), outward_hint=(1.0, 0.0, 0.0))

    def bounds(self):
        xs = [p[0] for t in self.tris for p in t[:3]]
        ys = [p[1] for t in self.tris for p in t[:3]]
        zs = [p[2] for t in self.tris for p in t[:3]]
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def verify(self):
        """Run strict mathematical verification of winding, normals, UVs, and signed volume."""
        assert len(self.tris) > 0, f"{self.name}: empty mesh"
        inverted = 0
        degenerate = 0
        signed_vol6 = 0.0

        for idx, (p0, p1, p2, uv0, uv1, uv2, n0, n1, n2) in enumerate(self.tris):
            for p in (p0, p1, p2):
                for c in p:
                    assert math.isfinite(c), f"{self.name}: NaN/Inf vertex at tri {idx}"
            for uv in (uv0, uv1, uv2):
                assert -1e-5 <= uv[0] <= 1.0 + 1e-5 and -1e-5 <= uv[1] <= 1.0 + 1e-5, (
                    f"{self.name}: UV out of [0,1] at tri {idx}: {uv}"
                )
            fn = v_cross(v_sub(p1, p0), v_sub(p2, p0))
            area2 = v_len(fn)
            if area2 < 1e-10:
                degenerate += 1
                continue
            avg_n = v_add(v_add(n0, n1), n2)
            if v_dot(fn, avg_n) <= 0.0:
                inverted += 1
            signed_vol6 += v_dot(p0, v_cross(p1, p2))

        signed_vol = signed_vol6 / 6.0
        assert degenerate == 0, f"{self.name}: {degenerate} degenerate triangles"
        assert inverted == 0, f"{self.name}: {inverted} inverted triangles (winding != normal)"
        assert signed_vol > 0.0, f"{self.name}: negative signed volume ({signed_vol:.6f}) — mesh inside-out!"
        return {
            "triangles": len(self.tris),
            "signed_volume_m3": round(signed_vol, 5),
            "inverted_faces": inverted,
            "degenerate_faces": degenerate,
        }

    def export_obj(self, path):
        """Export deduplicated Wavefront .obj with explicit Unity LH winding header."""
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
            nn = v_norm(n)
            key = (round(nn[0], 5), round(nn[1], 5), round(nn[2], 5))
            idx = vn_map.get(key)
            if idx is None:
                idx = len(vns) + 1
                vn_map[key] = idx
                vns.append(key)
            return idx

        for (p0, p1, p2, uv0, uv1, uv2, n0, n1, n2) in self.tris:
            faces.append((
                (intern_v(p0), intern_vt(uv0), intern_vn(n0)),
                (intern_v(p1), intern_vt(uv1), intern_vn(n1)),
                (intern_v(p2), intern_vt(uv2), intern_vn(n2)),
            ))

        bmin, bmax = self.bounds()
        lines = [
            f"# Valheim Custom Model: {self.name}",
            "# Generated deterministically by scripts/generate-custom-models.py",
            "# Coordinate System: Unity Left-Handed (+X Right, +Y Up, +Z Front/Forward)",
            "# Scale: Valheim meters (Y = 0.0 is ground level; buried skirts extend below Y = 0)",
            "# Winding: CLOCKWISE viewed from outside in Unity LH space.",
            "#   Algebraic cross(v1 - v0, v2 - v0) points OUTWARD along vn.",
            "#   C# Unity Mesh loader MUST preserve exact (i0, i1, i2) order verbatim (NO X-flip, NO winding swap).",
            f"# Stats: {len(vs)} vertices, {len(vts)} UVs, {len(vns)} normals, {len(faces)} triangles",
            f"# Bounds: X[{bmin[0]:.3f}, {bmax[0]:.3f}] Y[{bmin[1]:.3f}, {bmax[1]:.3f}] Z[{bmin[2]:.3f}, {bmax[2]:.3f}]",
            f"o {self.name}",
        ]
        for x, y, z in vs:
            lines.append(f"v {x:.5f} {y:.5f} {z:.5f}")
        for u, v in vts:
            lines.append(f"vt {u:.5f} {v:.5f}")
        for x, y, z in vns:
            lines.append(f"vn {x:.5f} {y:.5f} {z:.5f}")
        for f0, f1, f2 in faces:
            lines.append(
                f"f {f0[0]}/{f0[1]}/{f0[2]} {f1[0]}/{f1[1]}/{f1[2]} {f2[0]}/{f2[1]}/{f2[2]}"
            )

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {
            "unique_vertices": len(vs),
            "unique_uvs": len(vts),
            "unique_normals": len(vns),
            "triangles": len(faces),
            "bounds_min": [round(c, 4) for c in bmin],
            "bounds_max": [round(c, 4) for c in bmax],
            "dimensions_m": [round(bmax[i] - bmin[i], 4) for i in range(3)],
        }


# =============================================================================
# Cross-Section Helpers
# =============================================================================

def chamfered_square_ring(y, half_w, half_d=None, chamfer=0.22, cx=0.0, cz=0.0):
    """
    8-vertex chamfered square ring at height y.
    Ordered so face 0 is front (+Z), face 2 is right (+X), face 4 is back (-Z), face 6 is left (-X).
    """
    if half_d is None:
        half_d = half_w
    cw = half_w * (1.0 - chamfer)
    cd = half_d * (1.0 - chamfer)
    pts = [
        (cx - cw, y, cz + half_d),   # 0: Front-Left
        (cx + cw, y, cz + half_d),   # 1: Front-Right  -> face 0..1 is +Z front!
        (cx + half_w, y, cz + cd),   # 2: Right-Front
        (cx + half_w, y, cz - cd),   # 3: Right-Back   -> face 2..3 is +X right!
        (cx + cw, y, cz - half_d),   # 4: Back-Right
        (cx - cw, y, cz - half_d),   # 5: Back-Left    -> face 4..5 is -Z back!
        (cx - half_w, y, cz - cd),   # 6: Left-Back
        (cx - half_w, y, cz + cd),   # 7: Left-Front   -> face 6..7 is -X left!
    ]
    return pts


def regular_polygon_ring(y, rx, sides, rz=None, phase=0.0, cx=0.0, cz=0.0, jitter_fn=None):
    if rz is None:
        rz = rx
    pts = []
    for k in range(sides):
        ang = phase + (2.0 * math.pi * k) / sides
        x = cx + math.cos(ang) * rx
        z = cz + math.sin(ang) * rz
        yy = y
        if jitter_fn is not None:
            dx, dy, dz = jitter_fn(k, ang)
            x += dx
            yy += dy
            z += dz
        pts.append((x, yy, z))
    return pts


# =============================================================================
# MODEL 1: midgard_gather_totem (Target: 1,000–2,200 tris)
# =============================================================================

def build_midgard_gather_totem():
    atlas = AtlasCanvas(TEX_SIZE, seed=101)
    # Atlas Zones:
    # (0..64, 0..128)     : Weathered Dark-Oak Timber Shaft
    # (64..128, 0..128)   : Dark-Oak Recessed Rune Panel + Glowing Golden-Amber Elder Futhark Runes
    # (128..256, 0..128)  : Carved Celtic Interlace Knotwork Collar Moldings
    # (0..128, 128..192)  : Forged Riveted Iron Binding Bands
    # (0..128, 192..256)  : Hammered Antique Bronze / Brass Bell & Collars
    # (128..256, 128..192): Aged Ivory Gjallarhorn Body
    # (128..256, 192..256): Stitched Dark Saddle Leather Straps
    uv_wood = atlas.paint_wood_planks(
        (0, 0, 64, 128),
        base_rgb=(94, 62, 38),
        dark_rgb=(36, 22, 13),
        hi_rgb=(138, 96, 60),
        plank_count=3,
        vertical=True,
        seed_offset=11,
    )
    uv_rune_panel = atlas.paint_wood_planks(
        (64, 0, 128, 128),
        base_rgb=(74, 48, 28),
        dark_rgb=(28, 16, 10),
        hi_rgb=(112, 76, 46),
        plank_count=2,
        vertical=True,
        seed_offset=23,
    )
    atlas.carve_runes_on_box(
        (64, 0, 128, 128),
        ["ansuz", "raido", "algiz", "sowilo", "othala"],
        glow_rgb=(255, 196, 74),
        border_frame=True,
        vertical=True,
        stroke_px=2.3,
    )
    uv_celtic = atlas.paint_celtic_knotwork(
        (128, 0, 256, 128),
        wood_rgb=(114, 76, 44),
        groove_rgb=(26, 16, 9),
        hi_rgb=(172, 124, 74),
        repeats=3,
        seed_offset=37,
    )
    uv_iron = atlas.paint_forged_iron(
        (0, 128, 128, 192),
        base_rgb=(64, 68, 74),
        dark_rgb=(24, 27, 32),
        hi_rgb=(136, 144, 156),
        rivets=True,
        rivet_cols=6,
        seed_offset=49,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (0, 192, 128, 256),
        base_rgb=(174, 126, 54),
        dark_rgb=(68, 44, 18),
        hi_rgb=(240, 198, 106),
        patina=True,
        rivets=False,
        seed_offset=61,
    )
    uv_ivory = atlas.paint_aged_ivory_horn((128, 128, 256, 192), seed_offset=73)
    uv_leather = atlas.paint_stitched_leather((128, 192, 256, 256), seed_offset=89)

    mesh = MeshBuilder("midgard_gather_totem")

    # 1. Main Chamfered Octagonal/Square Tapered Dark-Oak Shaft (Y = -0.35 to 2.92m)
    # Width 0.48m buried -> 0.46m at Y=0 -> 0.40m at Y=2.92m
    def shaft_hw(y):
        t = clamp01((y + 0.35) / (2.92 + 0.35))
        return lerp(0.242, 0.198, t)

    shaft_ys = [-0.35, 0.05, 0.55, 0.72, 1.52, 2.32, 2.45, 2.92]
    shaft_rings = [chamfered_square_ring(y, shaft_hw(y), chamfer=0.22) for y in shaft_ys]

    def shaft_uv_fn(band, face_idx, n_sides):
        # Bands 3 and 4 span Y = 0.72..2.32 (rune panel zone on the 4 main faces: 0, 2, 4, 6)
        # Flip U (u1 -> u0) because ring perimeter runs clockwise from outside (+Z face goes -X -> +X = right -> left)
        if band in (3, 4) and (face_idx % 2 == 0):
            u0, v0, u1, v1 = uv_rune_panel
            vm = (v0 + v1) * 0.5
            return (u1, v0, u0, vm) if band == 3 else (u1, vm, u0, v1)
        return uv_wood

    mesh.add_loft(
        shaft_rings,
        uv_wood,
        cap_start=True,
        cap_end=True,
        cap_start_uv=uv_wood,
        cap_end_uv=uv_wood,
        per_face_uv_fn=shaft_uv_fn,
    )

    # 2. Recessed 3D Framed Rune Bezel Trim around all 4 main faces (Y = 0.72..2.32m)
    # Subtle beveled vertical stiles & horizontal rails framing the rune column for real 3D relief
    for side_idx in range(4):
        ang = side_idx * math.pi * 0.5
        mid_hw = shaft_hw(1.52)
        # Left & right vertical bezel stiles
        for sx in (-0.138, 0.138):
            local_c = (sx, 1.52, mid_hw + 0.008)
            wc = rot_y(local_c, ang)
            mesh.add_box(wc, (0.032, 1.58, 0.024), uv_wood, euler=(0.0, ang, 0.0))
        # Top & bottom horizontal bezel rails
        for ry in (0.74, 2.30):
            rhw = shaft_hw(ry)
            wc = rot_y((0.0, ry, rhw + 0.008), ang)
            mesh.add_box(wc, (0.295, 0.038, 0.026), uv_wood, euler=(0.0, ang, 0.0))

    # 3. Protruding Carved Celtic Knotwork Collar Moldings (Base: 0.05..0.55m, Crown: 2.45..2.92m)
    def add_celtic_collar(y0, y1, bulge=0.056):
        bev = 0.055
        ys = [y0, y0 + bev, y1 - bev, y1]
        bulges = [0.005, bulge, bulge, 0.005]
        rings = [chamfered_square_ring(ys[i], shaft_hw(ys[i]) + bulges[i], chamfer=0.23) for i in range(4)]

        def collar_uv_fn(band, face_idx, n_sides):
            if band == 1:
                # Middle carved Celtic interlace band
                return uv_celtic
            return uv_wood

        mesh.add_loft(rings, uv_wood, cap_start=True, cap_end=True, per_face_uv_fn=collar_uv_fn)

    add_celtic_collar(0.05, 0.55, bulge=0.058)
    add_celtic_collar(2.45, 2.92, bulge=0.052)

    # 4. Beveled Low-Poly Norse Crown Cap (Y = 2.92..3.10m)
    cap_rings = [
        chamfered_square_ring(2.91, 0.248, chamfer=0.24),
        chamfered_square_ring(2.97, 0.220, chamfer=0.24),
        chamfered_square_ring(3.04, 0.135, chamfer=0.26),
        chamfered_square_ring(3.10, 0.048, chamfer=0.28),
    ]
    mesh.add_loft(
        cap_rings,
        [uv_wood, uv_celtic, uv_bronze],
        cap_start=True,
        cap_end=True,
        cap_start_uv=uv_wood,
        cap_end_uv=uv_bronze,
    )

    # 5. Two Forged Riveted Iron Binding Bands (Y = 0.65m and Y = 2.38m) + Raised Bolt Studs
    for band_y in (0.65, 2.38):
        hw = shaft_hw(band_y)
        h_half = 0.044
        band_rings = [
            chamfered_square_ring(band_y - h_half, hw + 0.008, chamfer=0.22),
            chamfered_square_ring(band_y - h_half * 0.62, hw + 0.028, chamfer=0.22),
            chamfered_square_ring(band_y + h_half * 0.62, hw + 0.028, chamfer=0.22),
            chamfered_square_ring(band_y + h_half, hw + 0.008, chamfer=0.22),
        ]
        mesh.add_loft(band_rings, uv_iron, cap_start=True, cap_end=True, u_repeats=2.0)

        # 8 raised pyramidal iron bolt-head studs (2 per main face)
        for side_idx in range(4):
            ang = side_idx * math.pi * 0.5
            nrm = rot_y((0.0, 0.0, 1.0), ang)
            for rx in (-0.092, 0.092):
                pos = rot_y((rx, band_y, hw + 0.027), ang)
                mesh.add_rivet(pos, nrm, radius=0.017, height=0.018, uv_rect=uv_iron)

    # 6. Twin 42° Upward-Angled Mortised Timber Horn-Peg Arms (Y = 1.98..2.52m, X = ±0.20..±0.64m)
    for side in (-1.0, 1.0):
        # Forged iron mortise collar socket at the shaft side
        socket_hw = shaft_hw(2.02)
        mesh.add_box(
            (side * (socket_hw + 0.015), 2.02, 0.0),
            (0.055, 0.145, 0.145),
            uv_iron,
        )

        # 42° upward-angled chamfered timber arm with leather-strap notch & upturned peg tip
        arm_pts = [
            (side * 0.17, 1.98, 0.0),
            (side * 0.32, 2.13, 0.0),
            (side * 0.44, 2.26, 0.0),
            (side * 0.49, 2.31, 0.0),  # strap notch dip
            (side * 0.56, 2.40, 0.0),
            (side * 0.64, 2.52, 0.0),  # carved peg tip
        ]
        arm_rads = [0.052, 0.048, 0.044, 0.036, 0.045, 0.028]
        mesh.add_tube_along_curve(
            arm_pts,
            arm_rads,
            sides=8,
            uv_rects=[uv_wood, uv_wood, uv_celtic, uv_wood, uv_wood],
            cap_start=True,
            cap_end=True,
            smooth=False,
            initial_up=(0.0, 0.0, 1.0),
        )
        # Bronze end-cap collar near peg tip
        mesh.add_tube_along_curve(
            [(side * 0.555, 2.395, 0.0), (side * 0.595, 2.455, 0.0)],
            [0.049, 0.044],
            sides=8,
            uv_rects=uv_bronze,
            cap_start=True,
            cap_end=True,
            initial_up=(0.0, 0.0, 1.0),
        )

    # 7. Hanging 3D Curved Gjallarhorn across front (Z ≈ +0.34m, Y = 1.48..1.88m, X = -0.54..+0.52m)
    # In Unity LH when viewing the front (+Z face) from +Z looking toward -Z:
    #   viewer's LEFT is +X (narrow brass mouthpiece), viewer's RIGHT is -X (wide flared hammered-bronze bell)!
    h_p0 = (0.52, 1.84, 0.30)   # Narrow brass mouthpiece on viewer's left
    h_p1 = (0.22, 1.42, 0.38)   # Left-lower curve control
    h_p2 = (-0.20, 1.41, 0.39)  # Right-lower curve control
    h_p3 = (-0.54, 1.86, 0.33)  # Wide flared hammered-bronze bell on viewer's right

    n_horn_segs = 20
    horn_pts = []
    horn_rads = []
    horn_band_uvs = []
    for i in range(n_horn_segs + 1):
        t = i / float(n_horn_segs)
        pt = eval_cubic_bezier(h_p0, h_p1, h_p2, h_p3, t)
        horn_pts.append(pt)
        # Mouthpiece lip flare -> narrow neck -> organic curved horn body -> dramatic bell flare!
        if t < 0.06:
            rad = lerp(0.030, 0.023, t / 0.06)
        elif t < 0.80:
            u = (t - 0.06) / 0.74
            rad = 0.023 + 0.082 * (u ** 1.45)
        else:
            u = (t - 0.80) / 0.20
            rad = 0.105 + 0.056 * (u ** 1.85)
        horn_rads.append(rad)

    for i in range(n_horn_segs):
        t_mid = (i + 0.5) / float(n_horn_segs)
        if t_mid < 0.12 or t_mid > 0.82:
            horn_band_uvs.append(uv_bronze)
        else:
            horn_band_uvs.append(uv_ivory)

    horn_frames = mesh.add_tube_along_curve(
        horn_pts,
        horn_rads,
        sides=12,
        uv_rects=horn_band_uvs,
        cap_start=True,
        cap_end=True,
        end_hollow_depth=0.14,
        end_hollow_uv=uv_bronze,
        smooth=True,
        initial_up=(0.0, 1.0, 0.0),
    )

    # 3 Raised Hammered-Bronze Collar Rings along the Gjallarhorn
    for seg_i in (4, 10, 16):
        pt = horn_pts[seg_i]
        tang = horn_frames[seg_i][0]
        r_base = horn_rads[seg_i]
        collar_pts = [
            v_sub(pt, v_mul(tang, 0.022)),
            v_sub(pt, v_mul(tang, 0.012)),
            v_add(pt, v_mul(tang, 0.012)),
            v_add(pt, v_mul(tang, 0.022)),
        ]
        collar_rads = [r_base + 0.002, r_base + 0.013, r_base + 0.013, r_base + 0.002]
        mesh.add_tube_along_curve(
            collar_pts,
            collar_rads,
            sides=12,
            uv_rects=uv_bronze,
            cap_start=True,
            cap_end=True,
            smooth=False,
        )

    # 8. Two Angled Stitched Leather Suspension Straps (Horn Collars -> Timber Horn-Peg Arms)
    strap_configs = [
        # Viewer-left strap (+X): from horn collar #4 up to +X arm notch (+0.47, 2.30, 0.0)
        (4, (0.47, 2.30, 0.00), 1.0),
        # Viewer-right strap (-X): from horn collar #16 up to -X arm notch (-0.47, 2.30, 0.0)
        (16, (-0.47, 2.30, 0.00), -1.0),
    ]
    for seg_i, peg_pt, side_sign in strap_configs:
        hp = horn_pts[seg_i]
        hr = horn_rads[seg_i] + 0.012
        # Front strap run from top of horn collar up over the timber peg
        s0 = (hp[0], hp[1] + hr * 0.85, hp[2] + 0.010)
        s1 = (lerp(hp[0], peg_pt[0], 0.35), lerp(hp[1] + hr, peg_pt[1], 0.38), lerp(hp[2], 0.06, 0.35))
        s2 = (lerp(hp[0], peg_pt[0], 0.72), lerp(hp[1] + hr, peg_pt[1], 0.76), lerp(hp[2], 0.05, 0.72))
        s3 = (peg_pt[0], peg_pt[1] + 0.046, 0.028)
        s4 = (peg_pt[0], peg_pt[1] + 0.042, -0.038)
        s5 = (peg_pt[0], peg_pt[1] - 0.018, -0.046)
        mesh.add_ribbon_along_curve(
            [s0, s1, s2, s3, s4, s5],
            width=0.040,
            thickness=0.014,
            uv_rect=uv_leather,
            initial_up=(0.0, 0.0, 1.0),
        )
        # Brass buckle clasp where leather strap meets horn collar
        mesh.add_box((hp[0], hp[1] + hr + 0.016, hp[2] + 0.006), (0.046, 0.038, 0.028), uv_bronze)

    return mesh, atlas


# =============================================================================
# MODEL 2: ttt_blood_oath_stone (v2 Polish, Target: 600–1,400 tris)
# =============================================================================

def build_ttt_blood_oath_stone():
    atlas = AtlasCanvas(TEX_SIZE, seed=202)
    # Atlas Zones:
    # (0..128, 0..128)    : Deep Weathered Charcoal/Slate Viking Basalt-Granite (plain sides/back)
    # (128..256, 0..128)  : Deep Charcoal Front Oath Face + Crisp Vertical Glowing Blood-Crimson Runes (NO box frame!)
    # (0..128, 128..192)  : Deep Carved Dark-Bronze & Crimson Interlace Serpent Border Relief
    # (128..256, 128..192): Forged Blackened Wrought-Iron Brazier & Bracket
    # (0..128, 192..256)  : Mossy Dark Basalt 3-Tier Stepped Altar Plinth Stone
    # (128..256, 192..256): Glowing Blood-Crimson Ember Coals
    uv_granite = atlas.paint_nordic_granite(
        (0, 0, 128, 128),
        base_rgb=(68, 71, 76),
        dark_rgb=(36, 38, 42),
        hi_rgb=(96, 100, 106),
        moss_rgb=(42, 60, 34),
        chisel_blocks=False,
        seed_offset=13,
        speckle_amp=0.03,
    )
    uv_rune_stone = atlas.paint_nordic_granite(
        (128, 0, 256, 128),
        base_rgb=(62, 65, 70),
        dark_rgb=(32, 34, 38),
        hi_rgb=(90, 94, 100),
        chisel_blocks=False,
        seed_offset=29,
        speckle_amp=0.03,
    )
    atlas.carve_runes_on_box(
        (128, 0, 256, 128),
        ["thurisaz", "tiwaz", "hagalaz", "eihwaz", "othala"],
        glow_rgb=(255, 38, 42),
        border_frame=False,
        vertical=True,
        stroke_px=2.6,
    )
    uv_serpent = atlas.paint_serpent_border_stone(
        (0, 128, 128, 192),
        base_rgb=(104, 72, 46),
        glow_rgb=(235, 28, 32),
        seed_offset=41,
    )
    uv_iron = atlas.paint_forged_iron(
        (128, 128, 256, 192),
        base_rgb=(48, 50, 56),
        dark_rgb=(18, 20, 24),
        hi_rgb=(110, 116, 126),
        rivets=True,
        rivet_cols=5,
        seed_offset=53,
    )
    uv_plinth = atlas.paint_nordic_granite(
        (0, 192, 128, 256),
        base_rgb=(60, 64, 68),
        dark_rgb=(28, 30, 34),
        hi_rgb=(92, 96, 102),
        moss_rgb=(44, 68, 36),
        chisel_blocks=True,
        seed_offset=67,
        speckle_amp=0.03,
    )
    uv_embers = atlas.paint_ember_coals((128, 192, 256, 256), glow_rgb=(255, 56, 28), seed_offset=79)

    mesh = MeshBuilder("ttt_blood_oath_stone")

    # 1. Mossy 3-Tier Stepped Stone Altar Plinth (Y = -0.35..+0.35m)
    tier_specs = [
        # Tier 1 (lowest wide altar slab, buried skirt down to -0.35m)
        (-0.35, 0.78, 0.56, 0.12, 0.76, 0.54),
        # Tier 2 (middle stepped altar plinth)
        (0.10, 0.65, 0.45, 0.24, 0.63, 0.43),
        # Tier 3 (upper altar dais under monolith)
        (0.22, 0.54, 0.35, 0.35, 0.51, 0.32),
    ]
    for y0, hw0, hd0, y1, hw1, hd1 in tier_specs:
        t_rings = [
            chamfered_square_ring(y0, hw0, hd0, chamfer=0.22),
            chamfered_square_ring(y1 - 0.025, hw1, hd1, chamfer=0.22),
            chamfered_square_ring(y1, hw1 - 0.025, hd1 - 0.020, chamfer=0.24),
        ]
        mesh.add_loft(t_rings, uv_plinth, cap_start=True, cap_end=True, u_repeats=2.0)

    # 2. Weathered Dark Basalt-Granite Standing Monolith (Y = 0.32..2.60m)
    stone_tiers = [
        (0.32, 0.44, 0.21, 0.00, 0.00, 0.22),
        (0.68, 0.47, 0.22, -0.01, 0.00, 0.22),
        (1.12, 0.49, 0.21, -0.01, 0.01, 0.24),
        (1.58, 0.45, 0.19, 0.02, 0.00, 0.25),
        (2.04, 0.37, 0.16, 0.04, -0.01, 0.27),
        (2.38, 0.23, 0.12, 0.06, -0.01, 0.30),
        (2.60, 0.06, 0.055, 0.07, -0.01, 0.32),
    ]
    stone_rings = []
    for ti, (y, hw, hd, cx, cz, ch) in enumerate(stone_tiers):
        ring = chamfered_square_ring(y, hw, hd, chamfer=ch, cx=cx, cz=cz)
        out_ring = []
        for ki, p in enumerate(ring):
            if ti in (1, 2, 3, 4) and ki in (0, 1):
                out_ring.append(p)
            else:
                jx = (hash2i(ti, ki, 307) - 0.5) * 0.020
                jy = (hash2i(ti + 7, ki, 311) - 0.5) * 0.016 if 0 < ti < len(stone_tiers) - 1 else 0.0
                jz = (hash2i(ti, ki + 5, 313) - 0.5) * 0.014
                out_ring.append((p[0] + jx, p[1] + jy, p[2] + jz))
        stone_rings.append(out_ring)

    def stone_uv_fn(band, face_idx, n_sides):
        # Runes ONLY on the carved front face (+Z, face_idx == 0), bands 2..4 cleanly above offering bowl!
        # Sides and back remain plain chiseled dark granite (NO side/back rune stamps!).
        if face_idx == 0 and band in (2, 3, 4):
            u0, v0, u1, v1 = uv_rune_stone
            t0 = (band - 2) / 3.0
            t1 = (band - 1) / 3.0
            return (u1, lerp(v0, v1, t0), u0, lerp(v0, v1, t1))
        return uv_granite

    mesh.add_loft(
        stone_rings,
        uv_granite,
        cap_start=True,
        cap_end=True,
        cap_start_uv=uv_granite,
        cap_end_uv=uv_granite,
        per_face_uv_fn=stone_uv_fn,
    )

    # 3. Deeper Carved Dark-Bronze/Crimson Interlace Serpent Border Arch framing Front Face (+Z)
    arch_pts = [
        (-0.33, 0.44, 0.215),
        (-0.35, 0.76, 0.222),
        (-0.35, 1.12, 0.222),
        (-0.33, 1.50, 0.205),
        (-0.26, 1.94, 0.178),
        (-0.09, 2.25, 0.148),
        (0.07, 2.35, 0.138),
        (0.23, 2.21, 0.150),
        (0.33, 1.90, 0.180),
        (0.36, 1.48, 0.206),
        (0.35, 1.12, 0.222),
        (0.35, 0.76, 0.222),
        (0.33, 0.44, 0.215),
    ]
    arch_rads = [0.044, 0.048, 0.050, 0.050, 0.050, 0.052, 0.058, 0.052, 0.050, 0.050, 0.050, 0.048, 0.044]
    mesh.add_tube_along_curve(
        arch_pts,
        arch_rads,
        sides=8,
        uv_rects=uv_serpent,
        cap_start=True,
        cap_end=True,
        ring_scale_ru=(1.0, 0.72),
        initial_up=(0.0, 0.0, 1.0),
    )
    # Carved bronze-serpent crest clasp at apex & twin base coils
    mesh.add_box((0.07, 2.36, 0.160), (0.15, 0.12, 0.085), uv_serpent, euler=(0.15, 0.0, 0.0))
    for sx in (-0.33, 0.33):
        mesh.add_box((sx, 0.41, 0.228), (0.12, 0.10, 0.085), uv_serpent)

    # 4. Front Cantilevered Wrought-Iron Ember Offering Bowl cleanly below runes (Y = 0.85..1.10m, Z = +0.52m)
    mesh.add_box((0.0, 0.80, 0.222), (0.16, 0.34, 0.036), uv_iron)
    for ry in (0.68, 0.92):
        mesh.add_rivet((0.0, ry, 0.240), (0.0, 0.0, 1.0), radius=0.019, height=0.020, uv_rect=uv_iron)

    arm_curve = [
        (0.0, 0.67, 0.22),
        (0.0, 0.73, 0.36),
        (0.0, 0.83, 0.48),
        (0.0, 0.91, 0.52),
    ]
    mesh.add_ribbon_along_curve(arm_curve, width=0.056, thickness=0.028, uv_rect=uv_iron, initial_up=(0.0, 1.0, 0.0))

    for sx in (-0.06, 0.06):
        mesh.add_ribbon_along_curve(
            [(sx * 0.8, 0.95, 0.23), (sx * 1.5, 0.97, 0.38), (sx * 2.1, 0.98, 0.50)],
            width=0.028,
            thickness=0.018,
            uv_rect=uv_iron,
            initial_up=(0.0, 1.0, 0.0),
        )

    bz = 0.52
    bowl_rings = [
        regular_polygon_ring(0.87, 0.050, 10, phase=math.pi / 10, cz=bz),
        regular_polygon_ring(0.93, 0.132, 10, phase=math.pi / 10, cz=bz),
        regular_polygon_ring(1.03, 0.178, 10, phase=math.pi / 10, cz=bz),
        regular_polygon_ring(1.08, 0.194, 10, phase=math.pi / 10, cz=bz),
    ]
    mesh.add_loft(bowl_rings, uv_iron, cap_start=True, cap_end=False, u_repeats=2.0)

    for k in range(6):
        ang = k * (2.0 * math.pi / 6.0) + math.pi / 6.0
        sx = math.cos(ang) * 0.180
        sz = bz + math.sin(ang) * 0.180
        mesh.add_rivet((sx, 1.08, sz), (math.cos(ang) * 0.22, 1.0, math.sin(ang) * 0.22), 0.022, 0.050, uv_iron)

    coal_rings = [
        regular_polygon_ring(1.01, 0.165, 10, phase=math.pi / 10, cz=bz),
        regular_polygon_ring(1.07, 0.156, 10, phase=math.pi / 10, cz=bz),
        regular_polygon_ring(1.11, 0.095, 10, phase=math.pi / 10, cz=bz),
        regular_polygon_ring(1.13, 0.028, 10, phase=math.pi / 10, cz=bz),
    ]
    mesh.add_loft(coal_rings, uv_embers, cap_start=True, cap_end=True, cap_end_uv=uv_embers)

    return mesh, atlas


# =============================================================================
# MODEL 3: flood_dragon_prow (Target: 800–1,800 tris)
# =============================================================================

def build_flood_dragon_prow():
    atlas = AtlasCanvas(TEX_SIZE, seed=303)
    # Atlas Zones:
    # (0..128, 0..128)    : Tarred Dark-Oak Carved Norse Dragon Scales
    # (128..256, 0..128)  : Rich Longship Dark Oak Timber & Carving
    # (0..128, 128..192)  : Hammered Bronze Mounting Collar Bands & Rivets
    # (128..256, 128..192): Aged Ivory Dragon Fangs & Grooved Swept Horns
    # (0..128, 192..256)  : Warm Amber Glowing Dragon Rune Eyes
    # (128..256, 192..256): Dark Oak Snout with Glowing Amber Norse Accent Runes
    uv_scales = atlas.paint_dragon_scales(
        (0, 0, 128, 128),
        wood_rgb=(80, 52, 32),
        dark_rgb=(26, 16, 10),
        hi_rgb=(132, 92, 56),
        seed_offset=17,
    )
    uv_oak = atlas.paint_wood_planks(
        (128, 0, 256, 128),
        base_rgb=(86, 56, 34),
        dark_rgb=(30, 18, 11),
        hi_rgb=(132, 92, 58),
        plank_count=4,
        vertical=True,
        seed_offset=31,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (0, 128, 128, 192),
        base_rgb=(168, 122, 52),
        dark_rgb=(62, 40, 16),
        hi_rgb=(236, 192, 100),
        patina=True,
        rivets=True,
        seed_offset=47,
    )
    uv_ivory = atlas.paint_aged_ivory_horn((128, 128, 256, 192), seed_offset=61)
    uv_eye = atlas.paint_glow_eye((0, 192, 128, 256), glow_rgb=(255, 176, 32), rim_rgb=(44, 26, 14), seed_offset=73)
    uv_snout_rune = atlas.paint_wood_planks(
        (128, 192, 256, 256),
        base_rgb=(76, 48, 30),
        dark_rgb=(26, 16, 10),
        hi_rgb=(116, 78, 48),
        plank_count=2,
        vertical=False,
        seed_offset=89,
    )
    atlas.carve_runes_on_box(
        (128, 192, 256, 256),
        ["sowilo", "raido", "tiwaz"],
        glow_rgb=(255, 172, 36),
        border_frame=False,
        vertical=False,
        stroke_px=2.2,
    )

    mesh = MeshBuilder("flood_dragon_prow")

    # 1. Ship-Prow Keel Stem Base + Twin Hammered-Bronze Mounting Collars (Y = -0.15..0.38m)
    base_rings = [
        chamfered_square_ring(-0.15, 0.25, 0.34, chamfer=0.28, cz=-0.02),
        chamfered_square_ring(0.05, 0.23, 0.31, chamfer=0.28, cz=-0.02),
        chamfered_square_ring(0.28, 0.19, 0.25, chamfer=0.28, cz=-0.03),
        chamfered_square_ring(0.38, 0.17, 0.22, chamfer=0.28, cz=-0.04),
    ]
    mesh.add_loft(base_rings, uv_oak, cap_start=True, cap_end=True)

    for cy, hw, hd in ((0.10, 0.246, 0.326), (0.30, 0.208, 0.268)):
        c_rings = [
            chamfered_square_ring(cy - 0.042, hw - 0.008, hd - 0.008, chamfer=0.28, cz=-0.025),
            chamfered_square_ring(cy - 0.026, hw + 0.014, hd + 0.014, chamfer=0.28, cz=-0.025),
            chamfered_square_ring(cy + 0.026, hw + 0.014, hd + 0.014, chamfer=0.28, cz=-0.025),
            chamfered_square_ring(cy + 0.042, hw - 0.008, hd - 0.008, chamfer=0.28, cz=-0.025),
        ]
        mesh.add_loft(c_rings, uv_bronze, cap_start=True, cap_end=True, u_repeats=2.0)

    # 2. Proud S-Curved Faceted Dark-Oak Dragon Neck (Y = 0.34..1.58m)
    # Sweeps boldly backward then arches proudly forward toward +Z
    n_p0 = (0.0, 0.34, -0.04)
    n_p1 = (0.0, 0.78, -0.34)
    n_p2 = (0.0, 1.32, -0.26)
    n_p3 = (0.0, 1.56, 0.12)

    n_neck = 12
    neck_pts = [eval_cubic_bezier(n_p0, n_p1, n_p2, n_p3, i / float(n_neck)) for i in range(n_neck + 1)]
    neck_rads = [lerp(0.185, 0.132, i / float(n_neck)) for i in range(n_neck + 1)]
    neck_frames = mesh.add_tube_along_curve(
        neck_pts,
        neck_rads,
        sides=8,
        uv_rects=uv_scales,
        cap_start=True,
        cap_end=True,
        smooth=False,
        ring_scale_ru=(0.76, 1.18),  # Narrower laterally, deeper front-to-back like a proud carved prow!
        initial_up=(0.0, 0.0, 1.0),
    )

    # Hammered-bronze neck collar ring right below the dragon skull junction
    mesh.add_tube_along_curve(
        [neck_pts[10], neck_pts[11]],
        [neck_rads[10] + 0.018, neck_rads[11] + 0.018],
        sides=8,
        uv_rects=uv_bronze,
        cap_start=True,
        cap_end=True,
        ring_scale_ru=(0.80, 1.20),
        initial_up=(0.0, 0.0, 1.0),
    )

    # 3. Dorsal Neck Fin Crest (6 sharp swept-back Norse spine fins along rear of S-curved neck)
    for fi in range(1, 11, 2):
        pt = neck_pts[fi]
        tang, right, up = neck_frames[fi]
        # Rearward direction is roughly -Z / -up; find actual back normal (lowest Z)
        back_dir = v_norm((-0.0, 0.25, -1.0))
        # Ensure dorsal fin protrudes on the -Z side of the neck
        fin_root = v_add(pt, v_mul(back_dir, neck_rads[fi] * 0.85))
        fin_base_a = v_sub(fin_root, v_mul(tang, 0.075))
        fin_base_b = v_add(fin_root, v_mul(tang, 0.075))
        fin_len = lerp(0.19, 0.25, fi / 10.0)
        fin_tip = v_add(fin_root, v_add(v_mul(back_dir, fin_len), v_mul(tang, -0.06)))
        # Triangular-prism fin with crisp thickness (0.040m)
        hw_f = 0.020
        f_ring0 = [
            (fin_base_a[0] - hw_f, fin_base_a[1], fin_base_a[2]),
            (fin_base_a[0] + hw_f, fin_base_a[1], fin_base_a[2]),
            (fin_base_b[0] + hw_f, fin_base_b[1], fin_base_b[2]),
            (fin_base_b[0] - hw_f, fin_base_b[1], fin_base_b[2]),
        ]
        f_ring1 = [
            (fin_tip[0] - 0.004, fin_tip[1] - 0.015, fin_tip[2]),
            (fin_tip[0] + 0.004, fin_tip[1] - 0.015, fin_tip[2]),
            (fin_tip[0] + 0.004, fin_tip[1] + 0.015, fin_tip[2]),
            (fin_tip[0] - 0.004, fin_tip[1] + 0.015, fin_tip[2]),
        ]
        mesh.add_loft([f_ring0, f_ring1], uv_oak, cap_start=True, cap_end=True)

    # 4. Sculpted Horned Viking Dragon Skull (Y = 1.38..1.85m, Z = +0.02..+0.78m)
    # Upper Cranium & Fierce Snout lofted along +Z
    head_sections = [
        # (z, y_center, half_w, half_h, chamfer)
        (0.02, 1.58, 0.145, 0.145, 0.25),  # Back of skull
        (0.16, 1.63, 0.185, 0.162, 0.26),  # Broad cheek & brow flare
        (0.32, 1.64, 0.155, 0.132, 0.28),  # Eye bridge
        (0.50, 1.61, 0.118, 0.095, 0.26),  # Mid snout
        (0.68, 1.62, 0.098, 0.088, 0.24),  # Raised nostril ridge flare!
        (0.77, 1.65, 0.064, 0.064, 0.28),  # Curled Viking snout tip
    ]
    skull_rings = []
    for z, yc, hw, hh, ch in head_sections:
        cw = hw * (1.0 - ch)
        chh = hh * (1.0 - ch)
        # 8-vertex cross-section in X-Y plane at constant Z
        ring = [
            (-cw, yc + hh, z),
            (cw, yc + hh, z),
            (hw, yc + chh, z),
            (hw, yc - chh, z),
            (cw, yc - hh, z),
            (-cw, yc - hh, z),
            (-hw, yc - chh, z),
            (-hw, yc + chh, z),
        ]
        skull_rings.append(ring)

    def skull_uv_fn(band, face_idx, n_sides):
        # Snout top ridge gets glowing amber Norse accent runes
        if band in (2, 3) and face_idx == 0:
            return uv_snout_rune
        return uv_oak if band >= 2 else uv_scales

    mesh.add_loft(
        skull_rings,
        uv_oak,
        cap_start=True,
        cap_end=True,
        cap_start_uv=uv_scales,
        cap_end_uv=uv_oak,
        per_face_uv_fn=skull_uv_fn,
    )

    # Raised Angular Brow Ridges & Glowing Warm Amber Rune Eyes (Left & Right)
    for side in (-1.0, 1.0):
        # Sculpted brow ridge shelf
        mesh.add_box(
            (side * 0.155, 1.725, 0.25),
            (0.068, 0.055, 0.22),
            uv_oak,
            euler=(0.18, side * 0.22, -side * 0.25),
        )
        # Glowing warm amber rune eye orb embedded beneath brow
        eye_rings = []
        eye_c = (side * 0.158, 1.655, 0.265)
        for ei, (off, r) in enumerate(((-0.015, 0.030), (0.0, 0.044), (0.022, 0.034), (0.034, 0.014))):
            ring = []
            for k in range(8):
                a = 2.0 * math.pi * k / 8.0
                ring.append((
                    eye_c[0] + side * off,
                    eye_c[1] + math.sin(a) * r,
                    eye_c[2] + math.cos(a) * r,
                ))
            eye_rings.append(ring)
        mesh.add_loft(eye_rings, uv_eye, cap_start=True, cap_end=True, cap_end_uv=uv_eye)

        # Cheek barb / ear flare plate
        mesh.add_box(
            (side * 0.185, 1.56, 0.12),
            (0.045, 0.095, 0.18),
            uv_bronze,
            euler=(-0.22, side * 0.35, 0.0),
        )

    # Curled Viking Nostril Scroll Crest at Snout Tip
    mesh.add_box((0.0, 1.705, 0.69), (0.062, 0.088, 0.085), uv_bronze, euler=(-0.35, 0.0, 0.0))

    # 5. Fierce Open Lower Jaw (hinged open ~28° downward, Z = +0.12..+0.68m)
    jaw_sections = [
        (0.14, 1.46, 0.135, 0.058),
        (0.32, 1.38, 0.118, 0.052),
        (0.50, 1.30, 0.092, 0.044),
        (0.66, 1.25, 0.062, 0.036),
    ]
    jaw_rings = []
    for z, yc, hw, hh in jaw_sections:
        ch = 0.24
        cw, chh = hw * (1.0 - ch), hh * (1.0 - ch)
        jaw_rings.append([
            (-cw, yc + hh, z), (cw, yc + hh, z),
            (hw, yc + chh, z), (hw, yc - chh, z),
            (cw, yc - hh, z), (-cw, yc - hh, z),
            (-hw, yc - chh, z), (-hw, yc + chh, z),
        ])
    mesh.add_loft(jaw_rings, uv_oak, cap_start=True, cap_end=True)

    # Chin goatee beard-scroll under lower jaw tip (classic Norse woodcarving)
    mesh.add_box((0.0, 1.195, 0.60), (0.055, 0.085, 0.095), uv_bronze, euler=(0.45, 0.0, 0.0))

    # Carved Inner Dragon Tongue Ridge
    mesh.add_box((0.0, 1.40, 0.42), (0.068, 0.036, 0.28), uv_snout_rune, euler=(0.35, 0.0, 0.0))

    # 6. Carved Ivory Fang Teeth (4 bold upper, 4 lower)
    upper_fangs = [
        (-0.072, 1.545, 0.65, 0.026, 0.095),  # Front canine L
        (0.072, 1.545, 0.65, 0.026, 0.095),   # Front canine R
        (-0.094, 1.535, 0.47, 0.022, 0.068),  # Mid fang L
        (0.094, 1.535, 0.47, 0.022, 0.068),   # Mid fang R
    ]
    for fx, fy, fz, rad, fh in upper_fangs:
        mesh.add_rivet((fx, fy, fz), (0.0, -1.0, 0.14), radius=rad, height=fh, uv_rect=uv_ivory)

    lower_fangs = [
        (-0.052, 1.295, 0.60, 0.024, 0.084),  # Front lower canine L
        (0.052, 1.295, 0.60, 0.024, 0.084),   # Front lower canine R
        (-0.078, 1.355, 0.45, 0.020, 0.062),  # Mid lower fang L
        (0.078, 1.355, 0.45, 0.020, 0.062),   # Mid lower fang R
    ]
    for fx, fy, fz, rad, fh in lower_fangs:
        mesh.add_rivet((fx, fy, fz), (0.0, 1.0, 0.12), radius=rad, height=fh, uv_rect=uv_ivory)

    # 7. Swept Twin Viking Dragon Horns (rising smoothly to Y = 2.00m!)
    for side in (-1.0, 1.0):
        hp0 = (side * 0.105, 1.72, 0.14)
        hp1 = (side * 0.22, 1.84, -0.02)
        hp2 = (side * 0.29, 1.94, -0.22)
        hp3 = (side * 0.24, 2.00, -0.40)
        h_segs = 8
        h_pts = [eval_cubic_bezier(hp0, hp1, hp2, hp3, i / float(h_segs)) for i in range(h_segs + 1)]
        h_rads = [lerp(0.054, 0.010, (i / float(h_segs)) ** 1.15) for i in range(h_segs + 1)]
        mesh.add_tube_along_curve(
            h_pts,
            h_rads,
            sides=8,
            uv_rects=uv_ivory,
            cap_start=True,
            cap_end=True,
            smooth=True,
        )
        # Bronze horn-root collar
        mesh.add_tube_along_curve(
            [h_pts[0], h_pts[1]],
            [0.062, 0.056],
            sides=8,
            uv_rects=uv_bronze,
            cap_start=True,
            cap_end=True,
        )

    return mesh, atlas


# =============================================================================
# MODEL 4: deathrun_loki_pedestal (v2 Polish, Target: 600–1,400 tris, 1.45m tall)
# =============================================================================

def build_deathrun_loki_pedestal():
    atlas = AtlasCanvas(TEX_SIZE, seed=404)
    # Atlas Zones:
    # (0..128, 0..128)    : Glowing Emerald Loki Trickster Rune Top Dial
    # (128..256, 0..64)   : Dark-Oak Barrel Staves & Lever Handle Grip
    # (128..256, 64..128) : Waist Glowing Emerald Elder Futhark Rune Band
    # (0..128, 128..192)  : Stepped Dark Basalt/Granite Octagonal Base
    # (128..256, 128..192): Forged Riveted Iron Barrel Bands & Lever Arm
    # (0..128, 192..256)  : Hammered Bronze Horned Loki/Serpent Emblem
    # (128..256, 192..256): Glowing Emerald Loki Emblem Eyes
    uv_dial = atlas.paint_loki_dial((0, 0, 128, 128), glow_rgb=(42, 255, 124), seed_offset=11)
    uv_wood = atlas.paint_wood_planks(
        (128, 0, 256, 64),
        base_rgb=(84, 54, 34),
        dark_rgb=(30, 18, 11),
        hi_rgb=(126, 86, 54),
        plank_count=5,
        vertical=True,
        seed_offset=23,
    )
    uv_rune_band = atlas.paint_wood_planks(
        (128, 64, 256, 128),
        base_rgb=(54, 42, 32),
        dark_rgb=(20, 16, 12),
        hi_rgb=(84, 66, 48),
        plank_count=4,
        vertical=True,
        seed_offset=29,
    )
    atlas.carve_runes_on_box(
        (128, 64, 256, 128),
        ["ansuz", "kaunan", "hagalaz", "sowilo", "laguz"],
        glow_rgb=(44, 255, 126),
        border_frame=False,
        vertical=False,
        stroke_px=2.3,
    )
    uv_stone = atlas.paint_nordic_granite(
        (0, 128, 128, 192),
        base_rgb=(64, 68, 74),
        dark_rgb=(28, 30, 34),
        hi_rgb=(98, 102, 110),
        chisel_blocks=True,
        seed_offset=37,
        speckle_amp=0.04,
    )
    uv_iron = atlas.paint_forged_iron(
        (128, 128, 256, 192),
        base_rgb=(56, 60, 66),
        dark_rgb=(20, 22, 26),
        hi_rgb=(124, 132, 142),
        rivets=True,
        rivet_cols=6,
        seed_offset=51,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (0, 192, 128, 256),
        base_rgb=(156, 116, 52),
        dark_rgb=(58, 40, 18),
        hi_rgb=(222, 182, 96),
        patina=True,
        rivets=False,
        seed_offset=67,
    )
    uv_eye = atlas.paint_glow_eye((128, 192, 256, 256), glow_rgb=(44, 255, 128), rim_rgb=(42, 34, 22), seed_offset=79)

    mesh = MeshBuilder("deathrun_loki_pedestal")

    # 1. Stepped Octagonal Dark-Granite Stone Base (Y = -0.25..+0.26m)
    base_rings = [
        chamfered_square_ring(-0.25, 0.45, chamfer=0.29),
        chamfered_square_ring(0.05, 0.43, chamfer=0.29),
        chamfered_square_ring(0.12, 0.37, chamfer=0.29),
        chamfered_square_ring(0.20, 0.35, chamfer=0.29),
        chamfered_square_ring(0.26, 0.29, chamfer=0.29),
    ]
    mesh.add_loft(base_rings, uv_stone, cap_start=True, cap_end=True, u_repeats=2.0)

    # 2. Barrel-Bellied Octagonal Dark-Oak Trap Pedestal Body (Y = 0.25..0.98m)
    # Waist band (Y = 0.50..0.70m) carries glowing emerald Elder Futhark runes wrapping all 8 sides!
    col_rings = [
        chamfered_square_ring(0.25, 0.265, chamfer=0.29),
        chamfered_square_ring(0.36, 0.285, chamfer=0.29),
        chamfered_square_ring(0.50, 0.302, chamfer=0.29),  # waist bottom
        chamfered_square_ring(0.70, 0.302, chamfer=0.29),  # waist top
        chamfered_square_ring(0.86, 0.282, chamfer=0.29),
        chamfered_square_ring(0.98, 0.270, chamfer=0.29),
    ]

    def barrel_uv_fn(band, face_idx, n_sides):
        if band == 2:
            # Flip U so runes read left-to-right from outside
            u0, v0, u1, v1 = uv_rune_band
            return (u1, v0, u0, v1)
        return uv_wood

    mesh.add_loft(col_rings, uv_wood, cap_start=True, cap_end=True, per_face_uv_fn=barrel_uv_fn)

    # 3. Four Riveted Forged-Iron Barrel Hoops (Y = 0.31, 0.50, 0.70, 0.92m) + Raised Rivets
    for hy, hw in ((0.31, 0.276), (0.50, 0.304), (0.70, 0.304), (0.92, 0.276)):
        hrings = [
            chamfered_square_ring(hy - 0.028, hw, chamfer=0.29),
            chamfered_square_ring(hy - 0.016, hw + 0.018, chamfer=0.29),
            chamfered_square_ring(hy + 0.016, hw + 0.018, chamfer=0.29),
            chamfered_square_ring(hy + 0.028, hw, chamfer=0.29),
        ]
        mesh.add_loft(hrings, uv_iron, cap_start=True, cap_end=True, u_repeats=2.0)

    for k in range(4):
        ang = k * math.pi * 0.5 + math.pi * 0.25
        for ry, rw in ((0.31, 0.300), (0.50, 0.326), (0.70, 0.326), (0.92, 0.300)):
            rp = rot_y((0.0, ry, rw), ang)
            rn = rot_y((0.0, 0.0, 1.0), ang)
            mesh.add_rivet(rp, rn, 0.015, 0.016, uv_iron)

    # 4. Sculpted 3D Angled Wrought-Iron Lever Arm jutting out of Side Slot (+X side, tilted 35° upward!)
    # Recessed forged-iron side slot housing box on +X face (X = +0.29..+0.36m, Y = 0.48..0.78m)
    mesh.add_box((0.315, 0.62, 0.0), (0.075, 0.28, 0.135), uv_iron)
    # Dark inner slot lip trim & brass fulcrum axle pin
    mesh.add_box((0.345, 0.62, 0.055), (0.045, 0.24, 0.026), uv_iron)
    mesh.add_box((0.345, 0.62, -0.055), (0.045, 0.24, 0.026), uv_iron)
    mesh.add_box((0.342, 0.60, 0.0), (0.048, 0.048, 0.155), uv_bronze)

    # Angled wrought-iron lever shaft tilted 35° upward from horizontal (+X, +Y)
    lever_ang = math.radians(35.0)
    ca, sa = math.cos(lever_ang), math.sin(lever_ang)
    p_pivot = (0.33, 0.60, 0.0)
    shaft_len = 0.34
    p_grip_start = (p_pivot[0] + ca * shaft_len, p_pivot[1] + sa * shaft_len, 0.0)
    grip_len = 0.16
    p_grip_end = (p_grip_start[0] + ca * grip_len, p_grip_start[1] + sa * grip_len, 0.0)

    # Flat forged wrought-iron lever arm bar
    mesh.add_ribbon_along_curve(
        [p_pivot, v_lerp(p_pivot, p_grip_start, 0.5), p_grip_start],
        width=0.042,
        thickness=0.022,
        uv_rect=uv_iron,
        initial_up=(0.0, 0.0, 1.0),
    )
    # Brass ferrule collar between iron lever and oak handle grip
    p_ferr = (p_grip_start[0] + ca * 0.028, p_grip_start[1] + sa * 0.028, 0.0)
    mesh.add_tube_along_curve([p_grip_start, p_ferr], [0.028, 0.032], sides=8, uv_rects=uv_bronze, cap_start=True, cap_end=True)
    # Turned wooden oak handle grip at outer end of lever arm
    grip_pts = [
        p_ferr,
        v_lerp(p_ferr, p_grip_end, 0.35),
        v_lerp(p_ferr, p_grip_end, 0.72),
        p_grip_end,
    ]
    grip_rads = [0.030, 0.038, 0.036, 0.022]
    mesh.add_tube_along_curve(grip_pts, grip_rads, sides=8, uv_rects=uv_wood, cap_start=True, cap_end=True)
    # Bronze pommel stud on grip end
    mesh.add_rivet(p_grip_end, (ca, sa, 0.0), 0.020, 0.022, uv_bronze)

    # 5. Beveled Octagonal Top Cap + Glowing Emerald Rune Dial (Y = 0.96..1.20m)
    tilt = math.radians(14.0)
    lectern_center = (0.0, 1.06, 0.005)

    def tilt_pt(lx, ly, lz):
        return v_add(rot_x((lx, ly, lz), tilt), lectern_center)

    l_seat = chamfered_square_ring(0.95, 0.275, chamfer=0.29)
    l_bot = [tilt_pt(p[0], -0.045, p[2]) for p in chamfered_square_ring(0.0, 0.315, chamfer=0.29)]
    l_mid = [tilt_pt(p[0], 0.015, p[2]) for p in chamfered_square_ring(0.0, 0.345, chamfer=0.29)]
    l_top = [tilt_pt(p[0], 0.045, p[2]) for p in chamfered_square_ring(0.0, 0.320, chamfer=0.29)]
    mesh.add_loft(
        [l_seat, l_bot, l_mid, l_top],
        [uv_wood, uv_iron, uv_wood],
        cap_start=True,
        cap_end=True,
        cap_start_uv=uv_wood,
        cap_end_uv=uv_wood,
    )

    dial_r0 = [tilt_pt(math.cos(a) * 0.250, 0.043, math.sin(a) * 0.250) for a in (2 * math.pi * k / 12 for k in range(12))]
    dial_r1 = [tilt_pt(math.cos(a) * 0.236, 0.062, math.sin(a) * 0.236) for a in (2 * math.pi * k / 12 for k in range(12))]
    mesh.add_loft([dial_r0, dial_r1], uv_bronze, cap_start=True, cap_end=True, cap_start_uv=uv_bronze, cap_end_uv=uv_dial)

    knob_r0 = [tilt_pt(math.cos(a) * 0.048, 0.060, math.sin(a) * 0.048) for a in (2 * math.pi * k / 6 for k in range(6))]
    knob_r1 = [tilt_pt(math.cos(a) * 0.022, 0.135, math.sin(a) * 0.022) for a in (2 * math.pi * k / 6 for k in range(6))]
    mesh.add_loft([knob_r0, knob_r1], uv_bronze, cap_start=True, cap_end=True)

    # 6. Carved Horned Bronze Serpent / Loki Emblem mounted on Front Face (+Z, Y = 0.42..0.88m)
    mask_rings = [
        [(-0.042, 0.44, 0.302), (0.042, 0.44, 0.302), (0.032, 0.44, 0.345), (-0.032, 0.44, 0.345)],
        [(-0.100, 0.55, 0.302), (0.100, 0.55, 0.302), (0.074, 0.55, 0.365), (-0.074, 0.55, 0.365)],
        [(-0.120, 0.66, 0.300), (0.120, 0.66, 0.300), (0.088, 0.66, 0.372), (-0.088, 0.66, 0.372)],
        [(-0.086, 0.74, 0.296), (0.086, 0.74, 0.296), (0.058, 0.74, 0.352), (-0.058, 0.74, 0.352)],
    ]
    mesh.add_loft(mask_rings, uv_bronze, cap_start=True, cap_end=True)
    mesh.add_box((0.0, 0.605, 0.368), (0.036, 0.115, 0.040), uv_bronze, euler=(0.15, 0.0, 0.0))

    for side in (-1.0, 1.0):
        mesh.add_box(
            (side * 0.048, 0.645, 0.364),
            (0.044, 0.028, 0.026),
            uv_eye,
            euler=(0.0, side * 0.15, side * 0.22),
        )
        lh0 = (side * 0.080, 0.705, 0.335)
        lh1 = (side * 0.160, 0.755, 0.340)
        lh2 = (side * 0.200, 0.830, 0.315)
        lh3 = (side * 0.148, 0.905, 0.295)
        l_pts = [eval_cubic_bezier(lh0, lh1, lh2, lh3, i / 6.0) for i in range(7)]
        l_rads = [lerp(0.028, 0.008, i / 6.0) for i in range(7)]
        mesh.add_tube_along_curve(l_pts, l_rads, sides=6, uv_rects=uv_bronze, cap_start=True, cap_end=True)

    return mesh, atlas


# =============================================================================
# MODEL 5: deathrun_frost_obelisk (v2 Polish, Target: 500–1,200 tris, 2.45m tall)
# =============================================================================

def build_deathrun_frost_obelisk():
    atlas = AtlasCanvas(TEX_SIZE, seed=505)
    # Atlas Zones:
    # (0..128, 0..128)    : Dark Slate-Granite Tapered Obelisk Face + Crisp Vertical Glowing Ice-Cyan Runes
    # (128..256, 0..128)  : Frosted Dark Granite Pyramidal Apex & Chiseled Shaft Trim
    # (0..128, 128..192)  : Stepped Dark Basalt-Granite Plinth
    # (128..256, 128..192): Double Riveted Hammered-Bronze Collar Bands
    # (0..256, 192..256)  : Dark Frosted Granite Capstone / Bevel Surfaces
    uv_obelisk_rune = atlas.paint_nordic_granite(
        (0, 0, 128, 128),
        base_rgb=(54, 62, 72),
        dark_rgb=(24, 28, 36),
        hi_rgb=(92, 106, 122),
        frost_rgb=(176, 224, 248),
        chisel_blocks=False,
        seed_offset=19,
        speckle_amp=0.03,
    )
    atlas.carve_runes_on_box(
        (0, 0, 128, 128),
        ["isa", "hagalaz", "algiz", "laguz", "ingwaz"],
        glow_rgb=(54, 238, 255),
        border_frame=False,
        vertical=True,
        stroke_px=2.5,
    )
    uv_apex = atlas.paint_nordic_granite(
        (128, 0, 256, 128),
        base_rgb=(58, 68, 80),
        dark_rgb=(26, 32, 42),
        hi_rgb=(104, 120, 138),
        frost_rgb=(188, 232, 252),
        chisel_blocks=False,
        seed_offset=37,
        speckle_amp=0.03,
    )
    uv_plinth = atlas.paint_nordic_granite(
        (0, 128, 128, 192),
        base_rgb=(52, 58, 68),
        dark_rgb=(22, 26, 32),
        hi_rgb=(88, 96, 110),
        frost_rgb=(168, 214, 238),
        chisel_blocks=True,
        seed_offset=53,
        speckle_amp=0.03,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (128, 128, 256, 192),
        base_rgb=(162, 120, 56),
        dark_rgb=(60, 42, 18),
        hi_rgb=(232, 190, 108),
        patina=True,
        rivets=True,
        seed_offset=71,
    )
    uv_stone_trim = atlas.paint_nordic_granite(
        (0, 192, 256, 256),
        base_rgb=(62, 72, 84),
        dark_rgb=(26, 32, 40),
        hi_rgb=(106, 122, 140),
        frost_rgb=(192, 234, 252),
        chisel_blocks=False,
        seed_offset=89,
        speckle_amp=0.03,
    )

    mesh = MeshBuilder("deathrun_frost_obelisk")

    # 1. Stepped 4-Sided Dark-Granite Plinth (Y = -0.20..+0.34m)
    plinth_tiers = [
        (-0.20, 0.44, 0.08, 0.42),
        (0.06, 0.37, 0.21, 0.35),
        (0.19, 0.31, 0.34, 0.28),
    ]
    for y0, hw0, y1, hw1 in plinth_tiers:
        prings = [
            chamfered_square_ring(y0, hw0, chamfer=0.14),
            chamfered_square_ring(y1 - 0.02, hw1, chamfer=0.14),
            chamfered_square_ring(y1, hw1 - 0.02, chamfer=0.15),
        ]
        mesh.add_loft(prings, uv_plinth, cap_start=True, cap_end=True, u_repeats=2.0)

    # 2. Monumental 4-Sided Tapered Dark-Granite Viking Obelisk Shaft + Sharp Pyramidal Apex (Y = 0.32..2.25m)
    # Tightly chamfered 4-sided obelisk (chamfer=0.10) so all 4 tapered faces are broad, sleek, and monumental!
    shaft_rings = [
        chamfered_square_ring(0.32, 0.258, chamfer=0.10),
        chamfered_square_ring(0.56, 0.244, chamfer=0.10),
        chamfered_square_ring(1.20, 0.206, chamfer=0.10),
        chamfered_square_ring(1.86, 0.164, chamfer=0.10),  # Pyramid shoulder
        chamfered_square_ring(2.08, 0.088, chamfer=0.10),  # Mid pyramid slope
        chamfered_square_ring(2.25, 0.009, chamfer=0.12),  # Sharp chiseled pyramidal granite apex!
    ]

    def obelisk_uv_fn(band, face_idx, n_sides):
        # Bands 1 and 2 (Y = 0.56..1.86m) carry crisp vertical glowing ice-cyan runes on all 4 main faces (0, 2, 4, 6)!
        if band in (1, 2) and (face_idx % 2 == 0):
            u0, v0, u1, v1 = uv_obelisk_rune
            vm = (v0 + v1) * 0.5
            return (u1, v0, u0, vm) if band == 1 else (u1, vm, u0, v1)
        if band >= 3:
            return uv_apex
        return uv_stone_trim

    mesh.add_loft(
        shaft_rings,
        uv_stone_trim,
        cap_start=True,
        cap_end=True,
        cap_start_uv=uv_stone_trim,
        cap_end_uv=uv_apex,
        per_face_uv_fn=obelisk_uv_fn,
    )

    # 3. Double Riveted Hammered-Bronze Collar Band near Base (Y = 0.36..0.54m) + Upper Shoulder Bronze Fillet
    for cy, hw, half_h in ((0.40, 0.258, 0.032), (0.50, 0.252, 0.032)):
        c_rings = [
            chamfered_square_ring(cy - half_h, hw, chamfer=0.10),
            chamfered_square_ring(cy - half_h * 0.58, hw + 0.022, chamfer=0.10),
            chamfered_square_ring(cy + half_h * 0.58, hw + 0.022, chamfer=0.10),
            chamfered_square_ring(cy + half_h, hw, chamfer=0.10),
        ]
        mesh.add_loft(c_rings, uv_bronze, cap_start=True, cap_end=True, u_repeats=2.0)

        # Riveted bronze studs along all 4 faces
        for side_idx in range(4):
            ang = side_idx * math.pi * 0.5
            nrm = rot_y((0.0, 0.0, 1.0), ang)
            for rx in (-0.125, 0.0, 0.125):
                pos = rot_y((rx, cy, hw + 0.021), ang)
                mesh.add_rivet(pos, nrm, radius=0.015, height=0.016, uv_rect=uv_bronze)

    # Subtle bronze collar trim right below the pyramidal granite apex (Y = 1.85m)
    s_rings = [
        chamfered_square_ring(1.835, 0.168, chamfer=0.10),
        chamfered_square_ring(1.850, 0.180, chamfer=0.10),
        chamfered_square_ring(1.868, 0.180, chamfer=0.10),
        chamfered_square_ring(1.880, 0.164, chamfer=0.10),
    ]
    mesh.add_loft(s_rings, uv_bronze, cap_start=True, cap_end=True, u_repeats=2.0)

    return mesh, atlas


# =============================================================================
# MODEL 6: ttt_iron_torch_brazier (Target: 550–850 tris, 2.05m tall, Y = -0.25..+1.80m)
# =============================================================================

def build_ttt_iron_torch_brazier():
    atlas = AtlasCanvas(TEX_SIZE, seed=606)
    uv_iron = atlas.paint_forged_iron(
        (0, 0, 128, 128),
        base_rgb=(54, 58, 64),
        dark_rgb=(18, 20, 24),
        hi_rgb=(122, 130, 140),
        rivets=True,
        rivet_cols=6,
        seed_offset=11,
    )
    uv_iron_plain = atlas.paint_forged_iron(
        (128, 0, 256, 128),
        base_rgb=(46, 50, 56),
        dark_rgb=(16, 18, 22),
        hi_rgb=(104, 112, 122),
        rivets=False,
        seed_offset=23,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (0, 128, 128, 256),
        base_rgb=(156, 112, 48),
        dark_rgb=(58, 38, 16),
        hi_rgb=(224, 178, 92),
        patina=True,
        rivets=False,
        seed_offset=37,
    )
    uv_embers = atlas.paint_ember_coals((128, 128, 256, 256), glow_rgb=(255, 118, 26), seed_offset=51)

    mesh = MeshBuilder("ttt_iron_torch_brazier")

    # 1. Buried Iron Anchor Spike + Flared 3-Leg Forged Iron Tripod Base (Y = -0.25..+0.44m)
    anchor_rings = [
        regular_polygon_ring(-0.25, 0.024, 6),
        regular_polygon_ring(0.02, 0.058, 6),
        regular_polygon_ring(0.28, 0.064, 6),
    ]
    mesh.add_loft(anchor_rings, uv_iron_plain, cap_start=True, cap_end=True)

    for leg_i in range(3):
        ang = leg_i * (2.0 * math.pi / 3.0) + math.pi / 6.0
        ca, sa = math.cos(ang), math.sin(ang)
        leg_pts = [
            (ca * 0.055, 0.36, sa * 0.055),
            (ca * 0.21, 0.19, sa * 0.21),
            (ca * 0.36, 0.01, sa * 0.36),
        ]
        mesh.add_ribbon_along_curve(leg_pts, width=0.044, thickness=0.028, uv_rect=uv_iron_plain, initial_up=(0.0, 1.0, 0.0))
        # Scrolled foot pad
        mesh.add_box((ca * 0.375, 0.015, sa * 0.375), (0.070, 0.032, 0.070), uv_iron, euler=(0.0, -ang, 0.0))

    # Central tripod binding collar at Y = 0.36m
    c0_rings = [
        regular_polygon_ring(0.30, 0.088, 6),
        regular_polygon_ring(0.34, 0.102, 6),
        regular_polygon_ring(0.40, 0.102, 6),
        regular_polygon_ring(0.44, 0.072, 6),
    ]
    mesh.add_loft(c0_rings, uv_iron, cap_start=True, cap_end=True, u_repeats=2.0)

    # 2. Twisted Wrought-Iron Shaft (Y = 0.42..1.40m) — 4-sided bar with genuine helical twist!
    twist_steps = 6
    shaft_rings = []
    for i in range(twist_steps + 1):
        t = i / float(twist_steps)
        y = lerp(0.42, 1.40, t)
        rad = lerp(0.052, 0.044, t)
        phase = t * 2.5 * math.pi
        shaft_rings.append(regular_polygon_ring(y, rad, 4, phase=phase))
    mesh.add_loft(shaft_rings, uv_iron_plain, cap_start=True, cap_end=True)

    # Decorative hammered-bronze neck collar below fire-basket (Y = 1.32..1.40m)
    neck_rings = [
        regular_polygon_ring(1.31, 0.068, 6),
        regular_polygon_ring(1.35, 0.084, 6),
        regular_polygon_ring(1.42, 0.068, 6),
    ]
    mesh.add_loft(neck_rings, uv_bronze, cap_start=True, cap_end=True)

    # 3. Solid Forged-Iron Ash-Pan Base Cup (Y = 1.40..1.53m)
    pan_rings = [
        regular_polygon_ring(1.40, 0.065, 6),
        regular_polygon_ring(1.46, 0.145, 6),
        regular_polygon_ring(1.52, 0.175, 6),
    ]
    mesh.add_loft(pan_rings, uv_iron_plain, cap_start=True, cap_end=True)

    # 4. Riveted Open-Bar Iron Fire-Basket (Y = 1.50..1.80m): 2 hoop rings + 6 bowed iron ribs!
    for hy, hr in ((1.54, 0.185), (1.74, 0.242)):
        mesh.add_torus((0.0, hy, 0.0), hr, 0.018, major_segs=8, minor_segs=4, uv_rect=uv_iron, minor_scale_y=1.45)

    for ri in range(6):
        ang = ri * (2.0 * math.pi / 6.0)
        ca, sa = math.cos(ang), math.sin(ang)
        rib_pts = [
            (ca * 0.125, 1.45, sa * 0.125),
            (ca * 0.215, 1.61, sa * 0.215),
            (ca * 0.258, 1.80, sa * 0.258),
        ]
        mesh.add_ribbon_along_curve(rib_pts, width=0.026, thickness=0.016, uv_rect=uv_iron_plain, initial_up=(0.0, 1.0, 0.0))
        # Raised rivet on upper hoop
        mesh.add_rivet((ca * 0.256, 1.74, sa * 0.256), (ca, 0.0, sa), 0.014, 0.016, uv_bronze)

    # 5. Glowing Orange Ember Coals Mounded inside the Open Iron Basket (Y = 1.50..1.74m)
    coal_rings = [
        regular_polygon_ring(1.50, 0.160, 6),
        regular_polygon_ring(1.62, 0.195, 6),
        regular_polygon_ring(1.74, 0.045, 6),
    ]
    mesh.add_loft(coal_rings, uv_embers, cap_start=True, cap_end=True, cap_end_uv=uv_embers)

    return mesh, atlas


# =============================================================================
# MODEL 7: ttt_traitor_rune_bomb (Target: 500–850 tris, 0.56m wide, Y = 0..0.42m)
# =============================================================================

def build_ttt_traitor_rune_bomb():
    atlas = AtlasCanvas(TEX_SIZE, seed=707)
    uv_iron = atlas.paint_forged_iron(
        (0, 0, 128, 128),
        base_rgb=(54, 58, 64),
        dark_rgb=(18, 20, 24),
        hi_rgb=(124, 132, 144),
        rivets=True,
        rivet_cols=4,
        seed_offset=13,
    )
    uv_brass = atlas.paint_hammered_bronze(
        (128, 0, 256, 128),
        base_rgb=(176, 128, 52),
        dark_rgb=(66, 44, 18),
        hi_rgb=(242, 198, 104),
        patina=True,
        rivets=True,
        seed_offset=29,
    )
    uv_copper = atlas.paint_copper_coil((0, 128, 128, 192), seed_offset=41)
    uv_rune_panel = atlas.paint_forged_iron(
        (128, 128, 256, 192),
        base_rgb=(42, 40, 46),
        dark_rgb=(16, 16, 20),
        hi_rgb=(88, 86, 94),
        rivets=False,
        seed_offset=53,
    )
    atlas.carve_runes_on_box(
        (128, 128, 256, 192),
        ["thurisaz", "kaunan", "sowilo"],
        glow_rgb=(255, 34, 46),
        border_frame=False,
        vertical=False,
        stroke_px=2.4,
    )
    uv_core = atlas.paint_runic_crystal(
        (0, 192, 256, 256),
        core_rgb=(255, 38, 52),
        deep_rgb=(110, 12, 22),
        emis_gain=0.95,
        seed_offset=67,
    )

    mesh = MeshBuilder("ttt_traitor_rune_bomb")

    # 1. Octagonal Riveted-Iron & Hammered-Brass Dvergr Charge Casing (Y = 0.0..0.30m)
    casing_rings = [
        regular_polygon_ring(0.00, 0.225, 8, phase=math.pi / 8),
        regular_polygon_ring(0.04, 0.238, 8, phase=math.pi / 8),
        regular_polygon_ring(0.18, 0.238, 8, phase=math.pi / 8),
        regular_polygon_ring(0.24, 0.215, 8, phase=math.pi / 8),
        regular_polygon_ring(0.29, 0.175, 8, phase=math.pi / 8),
    ]

    def bomb_uv_fn(band, face_idx, n_sides):
        if band == 1 and (face_idx % 2 == 0):
            return uv_rune_panel
        if band >= 2:
            return uv_brass
        return uv_iron

    mesh.add_loft(
        casing_rings,
        uv_iron,
        cap_start=True,
        cap_end=True,
        cap_start_uv=uv_iron,
        cap_end_uv=uv_brass,
        per_face_uv_fn=bomb_uv_fn,
    )

    # Mid hammered-brass riveted waist band + 8 corner rivets
    band_rings = [
        regular_polygon_ring(0.175, 0.240, 8, phase=math.pi / 8),
        regular_polygon_ring(0.190, 0.252, 8, phase=math.pi / 8),
        regular_polygon_ring(0.215, 0.252, 8, phase=math.pi / 8),
        regular_polygon_ring(0.230, 0.236, 8, phase=math.pi / 8),
    ]
    mesh.add_loft(band_rings, uv_brass, cap_start=True, cap_end=True, u_repeats=2.0)

    for k in range(8):
        ang = math.pi / 8 + (2.0 * math.pi * k) / 8.0
        ca, sa = math.cos(ang), math.sin(ang)
        mesh.add_rivet((ca * 0.250, 0.202, sa * 0.250), (ca, 0.0, sa), 0.015, 0.016, uv_iron)

    # 2. Twin Wound Copper Induction Coils mounted on -X and +X sides (outer width = 0.56m!)
    for side in (-1.0, 1.0):
        # Upper & lower iron coil mounting brackets
        for by in (0.075, 0.215):
            mesh.add_box((side * 0.235, by, 0.0), (0.088, 0.028, 0.076), uv_iron)
        # Vertical copper coil drum spanning between brackets (X = ±0.245, R = 0.036 -> outer edge ±0.281m = 0.56m!)
        coil_rings = [
            regular_polygon_ring(0.088, 0.034, 8, cx=side * 0.245),
            regular_polygon_ring(0.120, 0.038, 8, cx=side * 0.245),
            regular_polygon_ring(0.172, 0.038, 8, cx=side * 0.245),
            regular_polygon_ring(0.204, 0.034, 8, cx=side * 0.245),
        ]
        mesh.add_loft(coil_rings, uv_copper, cap_start=True, cap_end=True)

    # 3. Glowing Crimson Pulsing Rune Core recessed in Top Crown (Y = 0.27..0.35m)
    bezel_rings = [
        regular_polygon_ring(0.285, 0.132, 8, phase=math.pi / 8),
        regular_polygon_ring(0.312, 0.122, 8, phase=math.pi / 8),
    ]
    mesh.add_loft(bezel_rings, uv_iron, cap_start=True, cap_end=True)

    core_rings = [
        regular_polygon_ring(0.305, 0.098, 8, phase=math.pi / 8),
        regular_polygon_ring(0.335, 0.082, 8, phase=math.pi / 8),
        regular_polygon_ring(0.352, 0.036, 8, phase=math.pi / 8),
    ]
    mesh.add_loft(core_rings, uv_core, cap_start=True, cap_end=True, cap_end_uv=uv_core)

    # 4. Arched Forged-Iron Carry-Ring over Top (Y = 0.28..0.42m)
    for sx in (-0.128, 0.128):
        mesh.add_box((sx, 0.305, 0.0), (0.032, 0.044, 0.036), uv_brass)
    arch_pts = []
    for i in range(9):
        t = i / 8.0
        ang = lerp(math.pi, 0.0, t)
        arch_pts.append((math.cos(ang) * 0.128, 0.305 + math.sin(ang) * 0.105, 0.0))
    mesh.add_tube_along_curve(arch_pts, [0.014] * len(arch_pts), sides=6, uv_rects=uv_iron, cap_start=True, cap_end=True)

    return mesh, atlas


# =============================================================================
# MODEL 8: ttt_detective_astrolabe (Target: 650–1,000 tris, 1.32m tall, Y = -0.15..+1.17m)
# =============================================================================

def build_ttt_detective_astrolabe():
    atlas = AtlasCanvas(TEX_SIZE, seed=808)
    uv_oak = atlas.paint_wood_planks(
        (0, 0, 128, 128),
        base_rgb=(78, 50, 32),
        dark_rgb=(28, 16, 10),
        hi_rgb=(118, 80, 50),
        plank_count=4,
        vertical=True,
        seed_offset=17,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (128, 0, 256, 128),
        base_rgb=(168, 122, 52),
        dark_rgb=(60, 40, 16),
        hi_rgb=(236, 194, 102),
        patina=True,
        rivets=True,
        seed_offset=31,
    )
    uv_rune_ring = atlas.paint_hammered_bronze(
        (0, 128, 128, 256),
        base_rgb=(142, 104, 46),
        dark_rgb=(48, 32, 14),
        hi_rgb=(204, 164, 86),
        patina=False,
        rivets=False,
        seed_offset=47,
    )
    atlas.carve_runes_on_box(
        (0, 128, 128, 256),
        ["ansuz", "othala", "algiz", "tiwaz"],
        glow_rgb=(56, 206, 255),
        border_frame=False,
        vertical=False,
        stroke_px=2.2,
    )
    uv_crystal = atlas.paint_runic_crystal(
        (128, 128, 256, 256),
        core_rgb=(64, 212, 255),
        deep_rgb=(20, 78, 148),
        emis_gain=0.92,
        seed_offset=61,
    )

    mesh = MeshBuilder("ttt_detective_astrolabe")

    # 1. Fluted Dark-Oak Tripod Pedestal (Y = -0.15..+0.72m)
    # 3 gracefully splayed dark-oak legs with bronze claw-feet
    for i in range(3):
        ang = i * (2.0 * math.pi / 3.0) + math.pi / 6.0
        ca, sa = math.cos(ang), math.sin(ang)
        leg_pts = [
            (ca * 0.06, 0.24, sa * 0.06),
            (ca * 0.16, 0.18, sa * 0.16),
            (ca * 0.27, 0.08, sa * 0.27),
            (ca * 0.31, -0.02, sa * 0.31),
        ]
        mesh.add_tube_along_curve(leg_pts, [0.044, 0.040, 0.036, 0.032], sides=6, uv_rects=uv_oak, cap_start=True, cap_end=True)
        # Bronze claw shoe
        mesh.add_box((ca * 0.32, 0.015, sa * 0.32), (0.068, 0.042, 0.068), uv_bronze, euler=(0.0, -ang, 0.0))

    # Central buried anchor post + fluted octagonal dark-oak column
    col_rings = [
        regular_polygon_ring(-0.15, 0.048, 8),
        regular_polygon_ring(0.16, 0.115, 8),
        regular_polygon_ring(0.24, 0.095, 8),
        regular_polygon_ring(0.56, 0.082, 8),
        regular_polygon_ring(0.65, 0.110, 8),
        regular_polygon_ring(0.71, 0.135, 8),
    ]
    mesh.add_loft(col_rings, uv_oak, cap_start=True, cap_end=True)

    # Twin engraved hammered-bronze column collars (Y = 0.24m & Y = 0.68m)
    for cy, rad in ((0.24, 0.104), (0.68, 0.138)):
        mesh.add_loft(
            [
                regular_polygon_ring(cy - 0.026, rad, 8),
                regular_polygon_ring(cy, rad + 0.014, 8),
                regular_polygon_ring(cy + 0.026, rad, 8),
            ],
            uv_bronze,
            cap_start=True,
            cap_end=True,
        )

    # 2. Sculpted Hammered-Bronze U-Cradle Fork (Y = 0.70..0.95m)
    for side in (-1.0, 1.0):
        fork_pts = [
            (side * 0.03, 0.70, 0.0),
            (side * 0.16, 0.73, 0.0),
            (side * 0.255, 0.82, 0.0),
            (side * 0.265, 0.94, 0.0),
        ]
        mesh.add_ribbon_along_curve(fork_pts, width=0.030, thickness=0.020, uv_rect=uv_bronze, initial_up=(0.0, 0.0, 1.0))
        # Pivot knob where outer ring mounts
        mesh.add_box((side * 0.260, 0.94, 0.0), (0.042, 0.032, 0.032), uv_bronze)

    # 3. Twin Intersecting Engraved Bronze Astrolabe Rings centered at (0, 0.94, 0) (top at Y = 1.17m!)
    center = (0.0, 0.94, 0.0)
    # Outer vertical engraved meridian ring (R = 0.215m, reaching Y = 1.17m)
    mesh.add_torus(center, 0.212, 0.018, major_segs=18, minor_segs=5, uv_rect=uv_rune_ring, euler=(math.pi * 0.5, 0.0, 0.0), minor_scale_y=1.35)
    # Inner tilted ecliptic astrolabe ring (R = 0.168m, intersecting at 52°/34° angles)
    mesh.add_torus(center, 0.166, 0.015, major_segs=16, minor_segs=5, uv_rect=uv_bronze, euler=(math.radians(52.0), math.radians(34.0), 0.0), minor_scale_y=1.30)
    # Third slim equatorial horizon ring (R = 0.190m)
    mesh.add_torus(center, 0.190, 0.012, major_segs=16, minor_segs=4, uv_rect=uv_rune_ring, euler=(math.radians(18.0), 0.0, math.radians(-22.0)))

    # 4. Floating Glowing Azure Rune Crystal suspended inside the intersecting rings!
    mesh.add_crystal(center, radius=0.068, half_h=0.105, sides=6, uv_rect=uv_crystal, euler=(0.0, math.pi / 6.0, 0.0))

    return mesh, atlas


# =============================================================================
# MODEL 9: flood_viking_barge_hull (Target: 1,500–2,300 tris, 4.3m W x 5.4m L, Y = -0.35..+2.35m)
# =============================================================================

def build_flood_viking_barge_hull():
    atlas = AtlasCanvas(TEX_SIZE, seed=909)
    # Atlas Zones:
    # (0..128, 0..64)     : Dark-Pine Log Pontoon Timber
    # (128..256, 0..64)   : Seasoned Dark-Oak Plank Deck & Gunwales
    # (0..128, 64..128)   : Carved Norse Dragon Scales (Prow & Tail)
    # (128..256, 64..128) : Twisted Hemp Rope Lashings & Mooring Coil
    # (0..128, 128..192)  : Hammered Bronze Prow Collars & Chest Lock
    # (128..256, 128..192): Forged Iron Chest Straps & Bulwark Cleats
    # (0..128, 192..256)  : Aged Ivory Dragon Horns & Fangs
    # (128..256, 192..256): Glowing Amber Dragon Rune Eyes
    uv_pine = atlas.paint_wood_planks(
        (0, 0, 128, 64),
        base_rgb=(78, 52, 34),
        dark_rgb=(28, 18, 11),
        hi_rgb=(116, 80, 52),
        plank_count=3,
        vertical=False,
        seed_offset=11,
    )
    uv_oak = atlas.paint_wood_planks(
        (128, 0, 256, 64),
        base_rgb=(98, 68, 42),
        dark_rgb=(36, 22, 14),
        hi_rgb=(142, 102, 64),
        plank_count=5,
        vertical=True,
        seed_offset=23,
    )
    uv_scales = atlas.paint_dragon_scales(
        (0, 64, 128, 128),
        wood_rgb=(76, 48, 30),
        dark_rgb=(24, 14, 9),
        hi_rgb=(126, 86, 52),
        seed_offset=37,
    )
    uv_rope = atlas.paint_rope_coils((128, 64, 256, 128), seed_offset=49)
    uv_bronze = atlas.paint_hammered_bronze(
        (0, 128, 128, 192),
        base_rgb=(168, 122, 52),
        dark_rgb=(60, 38, 16),
        hi_rgb=(236, 192, 98),
        patina=True,
        rivets=True,
        seed_offset=61,
    )
    uv_iron = atlas.paint_forged_iron(
        (128, 128, 256, 192),
        base_rgb=(54, 58, 64),
        dark_rgb=(20, 22, 26),
        hi_rgb=(118, 126, 136),
        rivets=True,
        rivet_cols=5,
        seed_offset=73,
    )
    uv_ivory = atlas.paint_aged_ivory_horn((0, 192, 128, 256), seed_offset=89)
    uv_eye = atlas.paint_glow_eye((128, 192, 256, 256), glow_rgb=(255, 176, 34), rim_rgb=(40, 24, 12), seed_offset=97)

    mesh = MeshBuilder("flood_viking_barge_hull")

    # 1. Five Thick Dark-Pine Chamfered Log Pontoons (Y = -0.35..+0.28m, +Z = bow!)
    # Outer pontoons reach X = ±2.15m -> exact 4.30m width!
    pontoon_xs = (-1.84, -0.92, 0.0, 0.92, 1.84)
    for idx, px in enumerate(pontoon_xs):
        is_center = (idx == 2)
        z_aft = -2.35 if is_center else -2.18
        z_bow = 2.32 if is_center else 2.15
        log_pts = [
            (px, -0.02, z_aft - 0.16),
            (px, -0.04, z_aft + 0.25),
            (px, -0.04, 0.0),
            (px, -0.04, z_bow - 0.25),
            (px, 0.02, z_bow + 0.16),
        ]
        log_rads = [0.14, 0.305, 0.310, 0.305, 0.14]
        mesh.add_tube_along_curve(log_pts, log_rads, sides=6, uv_rects=uv_pine, cap_start=True, cap_end=True, initial_up=(0.0, 1.0, 0.0))

    # 2. Four Transverse Deck Cross-Beams (Y = 0.24..0.35m) + Thick Rope Lashing Coils Fore & Aft!
    for bz in (-1.75, -0.60, 0.60, 1.75):
        mesh.add_box((0.0, 0.295, bz), (4.05, 0.11, 0.16), uv_pine)

    # Thick rope binding coils wrapping each pontoon junction at fore (Z=+1.75) & aft (Z=-1.75)
    for bz in (-1.75, 1.75):
        for px in pontoon_xs:
            mesh.add_torus((px, 0.02, bz), 0.315, 0.046, major_segs=6, minor_segs=4, uv_rect=uv_rope, euler=(math.pi * 0.5, 0.0, 0.0))

    # 3. Elevated Seasoned Dark-Oak Plank Deck (Y = +0.34..+0.44m, 3.6m W x 4.2m L)
    # 5 wide deck planks with subtle bevelled separation for crisp silhouette
    plank_w = 3.60 / 5.0
    for pi in range(5):
        px = -1.80 + (pi + 0.5) * plank_w
        mesh.add_box((px, 0.39, 0.0), (plank_w - 0.015, 0.10, 4.20), uv_oak)

    # 4. Raised Timber Post-and-Rail Gunwale Bulwarks along Port & Starboard (X = ±1.75m, Y = 0.44..1.02m)
    for side in (-1.0, 1.0):
        gx = side * 1.75
        # 4 corner & mid timber stanchion posts per side
        for sz in (-1.92, -0.64, 0.64, 1.92):
            mesh.add_box((gx, 0.74, sz), (0.13, 0.62, 0.13), uv_oak)
            # Iron post cap collar
            mesh.add_box((gx, 1.03, sz), (0.15, 0.045, 0.15), uv_iron)
        # Top cap rail (Y = 0.98m) & lower bulwark rail (Y = 0.68m)
        mesh.add_box((gx, 0.97, 0.0), (0.14, 0.09, 4.02), uv_oak)
        mesh.add_box((gx, 0.66, 0.0), (0.10, 0.16, 3.92), uv_oak)
        # Side iron gunwale straps
        for sz in (-1.28, 0.0, 1.28):
            mesh.add_box((gx + side * 0.065, 0.82, sz), (0.025, 0.36, 0.08), uv_iron)

    # Low fore & aft transom coaming beams
    mesh.add_box((0.0, 0.56, 2.02), (3.44, 0.24, 0.12), uv_oak)
    mesh.add_box((0.0, 0.56, -2.02), (3.44, 0.24, 0.12), uv_oak)

    # 5. Stowed Iron-Bound Oak Sea-Chest (X = -0.95m, Z = +0.65m, Y = 0.44..0.88m)
    cx, cz = -0.95, 0.65
    mesh.add_box((cx, 0.60, cz), (0.72, 0.32, 0.46), uv_oak)
    # Domed chest lid
    lid_rings = [
        chamfered_square_ring(0.75, 0.37, 0.24, chamfer=0.14, cx=cx, cz=cz),
        chamfered_square_ring(0.84, 0.35, 0.19, chamfer=0.18, cx=cx, cz=cz),
        chamfered_square_ring(0.88, 0.32, 0.10, chamfer=0.22, cx=cx, cz=cz),
    ]
    mesh.add_loft(lid_rings, uv_oak, cap_start=True, cap_end=True)
    # Iron chest straps & brass lock hasp
    for sx in (-0.24, 0.24):
        mesh.add_box((cx + sx, 0.66, cz), (0.055, 0.44, 0.49), uv_iron)
    mesh.add_box((cx, 0.72, cz + 0.245), (0.09, 0.11, 0.035), uv_bronze)

    # 6. Coiled Mooring Rope on Deck (X = +1.05m, Z = +1.15m)
    rx, rz = 1.05, 1.15
    for ri, (maj, y_c) in enumerate(((0.24, 0.475), (0.16, 0.510))):
        mesh.add_torus((rx, y_c, rz), maj, 0.040, major_segs=8, minor_segs=4, uv_rect=uv_rope)

    # 7. Sweeping 2.35m Forward-Projecting Carved Viking Dragonhead Prow (Z = +2.05..+3.05m, Y = 0.25..2.35m)
    # Keel stem rising organically from bow center pontoon
    p_n0 = (0.0, 0.28, 2.02)
    p_n1 = (0.0, 0.88, 2.48)
    p_n2 = (0.0, 1.56, 2.18)
    p_n3 = (0.0, 1.92, 2.58)
    n_seg = 9
    prow_pts = [eval_cubic_bezier(p_n0, p_n1, p_n2, p_n3, i / float(n_seg)) for i in range(n_seg + 1)]
    prow_rads = [lerp(0.22, 0.145, i / float(n_seg)) for i in range(n_seg + 1)]
    mesh.add_tube_along_curve(
        prow_pts, prow_rads, sides=6, uv_rects=uv_scales, cap_start=True, cap_end=True,
        ring_scale_ru=(0.76, 1.18), initial_up=(0.0, 0.0, 1.0),
    )
    # Bronze neck collar bands
    for ci in (2, 7):
        mesh.add_tube_along_curve(
            [prow_pts[ci], prow_pts[ci + 1]],
            [prow_rads[ci] + 0.022, prow_rads[ci + 1] + 0.022],
            sides=6, uv_rects=uv_bronze, cap_start=True, cap_end=True,
            ring_scale_ru=(0.80, 1.20), initial_up=(0.0, 0.0, 1.0),
        )

    # Fierce Dragon Head projecting boldly forward over the water (Z = 2.46..3.05m, Y = 1.72..2.22m)
    head_tiers = [
        (2.48, 1.94, 0.155, 0.145),
        (2.68, 1.98, 0.175, 0.152),
        (2.88, 1.96, 0.115, 0.098),
        (3.05, 1.99, 0.072, 0.070),
    ]
    h_rings = []
    for z, yc, hw, hh in head_tiers:
        h_rings.append([
            (-hw * 0.72, yc + hh, z), (hw * 0.72, yc + hh, z),
            (hw, yc + hh * 0.55, z), (hw, yc - hh * 0.55, z),
            (hw * 0.72, yc - hh, z), (-hw * 0.72, yc - hh, z),
            (-hw, yc - hh * 0.55, z), (-hw, yc + hh * 0.55, z),
        ])
    mesh.add_loft(h_rings, uv_scales, cap_start=True, cap_end=True)

    # Snarling Open Lower Jaw (Z = 2.55..2.98m)
    jaw_tiers = [
        (2.56, 1.80, 0.13, 0.052),
        (2.78, 1.71, 0.10, 0.044),
        (2.98, 1.66, 0.062, 0.036),
    ]
    j_rings = []
    for z, yc, hw, hh in jaw_tiers:
        j_rings.append([
            (-hw, yc + hh, z), (hw, yc + hh, z),
            (hw, yc - hh, z), (-hw, yc - hh, z),
        ])
    mesh.add_loft(j_rings, uv_scales, cap_start=True, cap_end=True)

    # Upper & lower ivory fangs + Glowing Amber Rune Eyes + Swept Horns reaching Y = 2.35m!
    for side in (-1.0, 1.0):
        mesh.add_rivet((side * 0.065, 1.90, 2.96), (0.0, -1.0, 0.15), 0.024, 0.088, uv_ivory)
        mesh.add_rivet((side * 0.052, 1.70, 2.92), (0.0, 1.0, 0.15), 0.020, 0.075, uv_ivory)
        # Glowing amber rune eye
        mesh.add_box((side * 0.165, 2.02, 2.70), (0.045, 0.058, 0.072), uv_eye, euler=(0.0, side * 0.18, 0.0))
        # Swept ivory horn peaking cleanly at Y = 2.35m!
        hp0 = (side * 0.11, 2.06, 2.58)
        hp1 = (side * 0.24, 2.22, 2.36)
        hp2 = (side * 0.26, 2.35, 2.10)
        h_pts = [eval_cubic_bezier(hp0, hp1, hp2, hp2, i / 5.0) for i in range(6)]
        h_rads = [lerp(0.052, 0.012, i / 5.0) for i in range(6)]
        mesh.add_tube_along_curve(h_pts, h_rads, sides=6, uv_rects=uv_ivory, cap_start=True, cap_end=True)

    # 8. Curled Carved Dragon-Tail Sternpost at Z = -2.35m (Y = 0.25..1.45m)
    t_p0 = (0.0, 0.28, -2.02)
    t_p1 = (0.0, 0.85, -2.42)
    t_p2 = (0.0, 1.48, -2.26)
    t_p3 = (0.0, 1.32, -1.94)
    tail_pts = [eval_cubic_bezier(t_p0, t_p1, t_p2, t_p3, i / 8.0) for i in range(9)]
    tail_rads = [lerp(0.18, 0.042, i / 8.0) for i in range(9)]
    mesh.add_tube_along_curve(
        tail_pts, tail_rads, sides=6, uv_rects=uv_scales, cap_start=True, cap_end=True,
        ring_scale_ru=(0.74, 1.15), initial_up=(0.0, 0.0, 1.0),
    )
    # Bronze tail collar & spade finial
    mesh.add_tube_along_curve([tail_pts[3], tail_pts[4]], [0.145, 0.130], sides=6, uv_rects=uv_bronze, cap_start=True, cap_end=True)
    mesh.add_box((0.0, 1.24, -1.88), (0.06, 0.20, 0.18), uv_bronze, euler=(0.55, 0.0, 0.0))

    return mesh, atlas


# =============================================================================
# MODEL 10: flood_viking_square_sail (Target: 500–900 tris, 3.6m W x 3.2m H, Y = 1.45..4.45m)
# =============================================================================

def build_flood_viking_square_sail():
    atlas = AtlasCanvas(TEX_SIZE, seed=1010)
    # Atlas Zones:
    # (0..256, 0..160)   : Weathered Red-and-White Vertical-Striped Viking Wool Square Sail
    # (0..128, 160..256) : Tapered Dark-Oak Yardarm & Boom Spars
    # (128..192, 160..256): Hemp Rope Lashings & Rigging Stays
    # (192..256, 160..256): Forged Iron Mast-Collar Hardware
    uv_sail = atlas.paint_striped_sail_cloth((0, 0, 256, 160), stripes=7, red_rgb=(168, 34, 28), cream_rgb=(220, 208, 178), seed_offset=11)
    uv_oak = atlas.paint_wood_planks(
        (0, 160, 128, 256),
        base_rgb=(88, 58, 36),
        dark_rgb=(32, 20, 12),
        hi_rgb=(132, 92, 58),
        plank_count=3,
        vertical=False,
        seed_offset=23,
    )
    uv_rope = atlas.paint_rope_coils((128, 160, 192, 256), seed_offset=37)
    uv_iron = atlas.paint_forged_iron((192, 160, 256, 256), rivets=True, rivet_cols=3, seed_offset=49)

    mesh = MeshBuilder("flood_viking_square_sail")

    # 1. Wind-Filled Curved Double-Sided Viking Wool Square Sail (X = -1.80..+1.80m, Y = 1.48..4.42m)
    # Billowing forward toward +Z!
    def billow_fn(tu, tv):
        # Smooth wind belly peaking in center (tu=0.5, tv=0.45) at Z = +0.58m, pinned near Z=0.06 at spars
        sx = math.sin(tu * math.pi)
        sy = math.sin(tv * math.pi)
        return 0.06 + (0.44 * sy + 0.14 * sy * sy) * (0.35 + 0.65 * sx)

    mesh.add_curved_sail_sheet(
        x_min=-1.78,
        x_max=1.78,
        y_min=1.48,
        y_max=4.42,
        cols=6,
        rows=4,
        billow_fn=billow_fn,
        thickness=0.032,
        uv_rect=uv_sail,
    )

    # 2. Tapered Dark-Oak Horizontal Yardarm Spar across Top (Y = 4.45m, X = -1.92..+1.92m)
    yard_xs = (-1.92, -1.15, 0.0, 1.15, 1.92)
    yard_pts = [(x, 4.45, 0.04) for x in yard_xs]
    yard_rads = [0.042, 0.064, 0.078, 0.064, 0.042]
    mesh.add_tube_along_curve(yard_pts, yard_rads, sides=6, uv_rects=uv_oak, cap_start=True, cap_end=True, initial_up=(0.0, 1.0, 0.0))

    # 3. Tapered Dark-Oak Lower Boom Spar across Bottom (Y = 1.45m, X = -1.84..+1.84m)
    boom_xs = (-1.84, -1.05, 0.0, 1.05, 1.84)
    boom_pts = [(x, 1.45, 0.05) for x in boom_xs]
    boom_rads = [0.036, 0.052, 0.062, 0.052, 0.036]
    mesh.add_tube_along_curve(boom_pts, boom_rads, sides=6, uv_rects=uv_oak, cap_start=True, cap_end=True, initial_up=(0.0, 1.0, 0.0))

    # 4. Iron Mast-Collar Parrel Brackets centered at (0, 4.45, 0) and (0, 1.45, 0)
    mesh.add_torus((0.0, 4.45, -0.02), 0.115, 0.024, major_segs=8, minor_segs=4, uv_rect=uv_iron)
    mesh.add_torus((0.0, 1.45, -0.02), 0.105, 0.022, major_segs=8, minor_segs=4, uv_rect=uv_iron)

    # 5. Rope Lashing Rings tying Sail Head to Yardarm & Foot to Boom
    for lx in (-1.35, -0.48, 0.48, 1.35):
        mesh.add_torus((lx, 4.45, 0.04), 0.072, 0.015, major_segs=6, minor_segs=4, uv_rect=uv_rope, euler=(0.0, 0.0, math.pi * 0.5))
    for lx in (-1.20, 1.20):
        mesh.add_torus((lx, 1.45, 0.05), 0.058, 0.014, major_segs=6, minor_segs=4, uv_rect=uv_rope, euler=(0.0, 0.0, math.pi * 0.5))

    # 6. Angled Diagonal Rigging Stays / Braces connecting Yardarm & Boom to Mast Hub
    for side in (-1.0, 1.0):
        # Upper diagonal lift stays from yardarm ends down to lower mast hub
        mesh.add_tube_along_curve(
            [(side * 1.80, 4.45, 0.03), (side * 0.08, 1.55, -0.06)],
            [0.016, 0.016], sides=4, uv_rects=uv_rope, cap_start=True, cap_end=True,
        )
        # Side leech rope bolt-ropes framing port & starboard sail edges
        mesh.add_tube_along_curve(
            [(side * 1.79, 4.42, 0.06), (side * 1.79, 2.95, 0.24), (side * 1.79, 1.48, 0.06)],
            [0.015, 0.015, 0.015], sides=4, uv_rects=uv_rope, cap_start=True, cap_end=True,
        )

    return mesh, atlas


# =============================================================================
# MODEL 11: flood_deck_ballista (Target: 800–1,300 tris, 1.65m L x 1.15m H, facing +Z)
# =============================================================================

def build_flood_deck_ballista():
    atlas = AtlasCanvas(TEX_SIZE, seed=1111)
    uv_oak = atlas.paint_wood_planks(
        (0, 0, 128, 128),
        base_rgb=(92, 62, 38),
        dark_rgb=(32, 20, 12),
        hi_rgb=(138, 98, 60),
        plank_count=4,
        vertical=True,
        seed_offset=13,
    )
    uv_iron = atlas.paint_forged_iron(
        (128, 0, 256, 128),
        base_rgb=(56, 60, 66),
        dark_rgb=(20, 22, 26),
        hi_rgb=(128, 136, 148),
        rivets=True,
        rivet_cols=5,
        seed_offset=29,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (0, 128, 128, 256),
        base_rgb=(168, 124, 52),
        dark_rgb=(62, 42, 18),
        hi_rgb=(236, 194, 104),
        patina=True,
        rivets=True,
        seed_offset=41,
    )
    uv_rope = atlas.paint_rope_coils((128, 128, 256, 256), seed_offset=53)

    mesh = MeshBuilder("flood_deck_ballista")

    # 1. Heavy Cross-Braced Timber Pedestal Base & Swivel Yoke (Y = 0.0..0.72m)
    # Crossed timber base skids with iron corner plates
    mesh.add_box((0.0, 0.06, 0.0), (0.86, 0.12, 0.18), uv_oak)
    mesh.add_box((0.0, 0.06, 0.0), (0.18, 0.12, 0.92), uv_oak)
    for sx in (-0.36, 0.36):
        mesh.add_box((sx, 0.125, 0.0), (0.10, 0.025, 0.19), uv_iron)
    # Central stout chamfered oak pedestal post
    post_rings = [
        chamfered_square_ring(0.08, 0.13, chamfer=0.22),
        chamfered_square_ring(0.58, 0.105, chamfer=0.22),
        chamfered_square_ring(0.66, 0.125, chamfer=0.22),
    ]
    mesh.add_loft(post_rings, uv_oak, cap_start=True, cap_end=True)
    # 4 diagonal timber knee braces supporting pedestal post
    for ang in (0.0, math.pi * 0.5, math.pi, 1.5 * math.pi):
        p0 = rot_y((0.0, 0.11, 0.34), ang)
        p1 = rot_y((0.0, 0.44, 0.09), ang)
        mesh.add_ribbon_along_curve([p0, p1], width=0.075, thickness=0.065, uv_rect=uv_oak, initial_up=(0.0, 1.0, 0.0))

    # Iron swivel collar & U-yoke cradle
    mesh.add_box((0.0, 0.68, 0.0), (0.28, 0.06, 0.24), uv_iron)
    for sx in (-0.11, 0.11):
        mesh.add_box((sx, 0.78, 0.0), (0.048, 0.20, 0.16), uv_iron)

    # 2. Angled Slotted Oak Stock Trough (pitched ~10° upward toward +Z, Z = -0.76..+0.78m)
    pitch = math.radians(-10.0)  # +Z rises in +Y under rot_x(-10°)
    pivot = (0.0, 0.84, 0.02)

    def stock_pt(lx, ly, lz):
        return v_add(rot_x((lx, ly, lz), pitch), pivot)

    # Main heavy oak stock beam + raised twin iron guide rails forming central bolt trough
    mesh.add_box(stock_pt(0.0, 0.0, -0.02), (0.18, 0.12, 1.46), uv_oak, euler=(pitch, 0.0, 0.0))
    for sx in (-0.068, 0.068):
        mesh.add_box(stock_pt(sx, 0.085, 0.04), (0.044, 0.065, 1.32), uv_oak, euler=(pitch, 0.0, 0.0))
        mesh.add_box(stock_pt(sx, 0.122, 0.04), (0.032, 0.022, 1.30), uv_iron, euler=(pitch, 0.0, 0.0))

    # 3. Heavy Bow Torsion Frame & Twin Bronze Torsion Spring Drums (at local Z = +0.52m)
    # Upper & lower crossbars of the torsion frame
    mesh.add_box(stock_pt(0.0, 0.165, 0.52), (0.76, 0.075, 0.16), uv_oak, euler=(pitch, 0.0, 0.0))
    mesh.add_box(stock_pt(0.0, -0.085, 0.52), (0.76, 0.075, 0.16), uv_oak, euler=(pitch, 0.0, 0.0))
    # Outer vertical iron frame posts + twin bronze torsion drums filled with sinew coils
    for side in (-1.0, 1.0):
        mesh.add_box(stock_pt(side * 0.36, 0.04, 0.52), (0.055, 0.30, 0.14), uv_iron, euler=(pitch, 0.0, 0.0))
        # Torsion sinew coil core + top/bottom bronze tension caps
        c_bot = stock_pt(side * 0.24, -0.05, 0.52)
        c_top = stock_pt(side * 0.24, 0.13, 0.52)
        mesh.add_tube_along_curve([c_bot, c_top], [0.068, 0.068], sides=8, uv_rects=uv_rope, cap_start=True, cap_end=True)
        # Bronze ratchet caps top & bottom (reaches Y ~ 1.15m!)
        for cy_off in (-0.095, 0.185):
            cb0 = stock_pt(side * 0.24, cy_off - 0.025, 0.52)
            cb1 = stock_pt(side * 0.24, cy_off + 0.025, 0.52)
            mesh.add_tube_along_curve([cb0, cb1], [0.082, 0.078], sides=8, uv_rects=uv_bronze, cap_start=True, cap_end=True)

        # Curved Wrought-Iron Prod Arm sweeping outward & backward to X = ±0.78m!
        prod_pts = [
            stock_pt(side * 0.24, 0.055, 0.52),
            stock_pt(side * 0.48, 0.060, 0.46),
            stock_pt(side * 0.68, 0.065, 0.32),
            stock_pt(side * 0.80, 0.070, 0.12),
        ]
        mesh.add_tube_along_curve(prod_pts, [0.040, 0.035, 0.028, 0.018], sides=6, uv_rects=uv_iron, cap_start=True, cap_end=True)
        # Bronze string-nock tip
        mesh.add_box(stock_pt(side * 0.81, 0.070, 0.11), (0.040, 0.040, 0.040), uv_bronze)

    # 4. Taut Bowstring drawn back to Trigger Latch (local Z = -0.34m)
    tip_l = stock_pt(-0.80, 0.070, 0.12)
    tip_r = stock_pt(0.80, 0.070, 0.12)
    latch = stock_pt(0.0, 0.090, -0.34)
    mesh.add_tube_along_curve([tip_l, latch], [0.012, 0.012], sides=5, uv_rects=uv_rope, cap_start=True, cap_end=True)
    mesh.add_tube_along_curve([tip_r, latch], [0.012, 0.012], sides=5, uv_rects=uv_rope, cap_start=True, cap_end=True)
    # Iron trigger latch block
    mesh.add_box(stock_pt(0.0, 0.095, -0.37), (0.12, 0.075, 0.095), uv_iron, euler=(pitch, 0.0, 0.0))

    # 5. Rear Brass Ratchet Winch Wheel & Crank Handles (local Z = -0.68m)
    winch_c = stock_pt(0.0, 0.03, -0.68)
    mesh.add_tube_along_curve(
        [stock_pt(-0.19, 0.03, -0.68), stock_pt(0.19, 0.03, -0.68)],
        [0.026, 0.026], sides=6, uv_rects=uv_iron, cap_start=True, cap_end=True,
    )
    for side in (-1.0, 1.0):
        wc = stock_pt(side * 0.15, 0.03, -0.68)
        mesh.add_torus(wc, 0.115, 0.020, major_segs=10, minor_segs=4, uv_rect=uv_bronze, euler=(0.0, 0.0, math.pi * 0.5))
        # Crank handle peg
        mesh.add_box(stock_pt(side * 0.22, 0.11, -0.68), (0.09, 0.028, 0.028), uv_oak, euler=(pitch, 0.0, 0.0))

    # 6. Loaded Iron-Tipped Viking Spear Bolt sitting in the Stock Trough!
    bolt_tail = stock_pt(0.0, 0.095, -0.33)
    bolt_head_base = stock_pt(0.0, 0.095, 0.72)
    bolt_tip = stock_pt(0.0, 0.095, 0.92)
    mesh.add_tube_along_curve([bolt_tail, bolt_head_base], [0.020, 0.022], sides=6, uv_rects=uv_oak, cap_start=True, cap_end=True)
    # Forged broadhead iron spear point
    mesh.add_tube_along_curve(
        [bolt_head_base, stock_pt(0.0, 0.095, 0.78), bolt_tip],
        [0.026, 0.048, 0.006], sides=4, uv_rects=uv_iron, cap_start=True, cap_end=True,
        ring_scale_ru=(1.25, 0.55),
    )
    # Twin tail fletching vanes
    for ang_v in (0.0, math.pi * 0.5):
        mesh.add_box(stock_pt(0.0, 0.095, -0.22), (0.11 if ang_v == 0 else 0.016, 0.016 if ang_v == 0 else 0.11, 0.18), uv_bronze, euler=(pitch, 0.0, 0.0))

    return mesh, atlas


# =============================================================================
# MODEL 12: flood_runic_ward_pylon (Target: 650–1,000 tris, 1.48m tall, Y = 0..1.48m)
# =============================================================================

def build_flood_runic_ward_pylon():
    atlas = AtlasCanvas(TEX_SIZE, seed=1212)
    uv_granite = atlas.paint_nordic_granite(
        (0, 0, 128, 128),
        base_rgb=(64, 70, 78),
        dark_rgb=(26, 30, 36),
        hi_rgb=(104, 114, 126),
        chisel_blocks=True,
        seed_offset=13,
        speckle_amp=0.04,
    )
    uv_rune_stone = atlas.paint_nordic_granite(
        (128, 0, 256, 128),
        base_rgb=(54, 62, 74),
        dark_rgb=(22, 26, 34),
        hi_rgb=(92, 104, 120),
        chisel_blocks=False,
        seed_offset=29,
        speckle_amp=0.03,
    )
    atlas.carve_runes_on_box(
        (128, 0, 256, 128),
        ["algiz", "laguz", "othala"],
        glow_rgb=(52, 208, 255),
        border_frame=False,
        vertical=True,
        stroke_px=2.5,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (0, 128, 128, 256),
        base_rgb=(166, 120, 52),
        dark_rgb=(58, 40, 16),
        hi_rgb=(236, 194, 102),
        patina=True,
        rivets=True,
        seed_offset=41,
    )
    uv_crystal = atlas.paint_runic_crystal(
        (128, 128, 256, 256),
        core_rgb=(56, 214, 255),
        deep_rgb=(18, 76, 152),
        emis_gain=0.95,
        seed_offset=59,
    )

    mesh = MeshBuilder("flood_runic_ward_pylon")

    # 1. Stepped Octagonal Carved-Granite & Bronze Pedestal (Y = 0.0..0.84m)
    base_rings = [
        regular_polygon_ring(0.00, 0.39, 8, phase=math.pi / 8),
        regular_polygon_ring(0.10, 0.37, 8, phase=math.pi / 8),
        regular_polygon_ring(0.17, 0.31, 8, phase=math.pi / 8),
        regular_polygon_ring(0.24, 0.28, 8, phase=math.pi / 8),
        regular_polygon_ring(0.72, 0.23, 8, phase=math.pi / 8),
        regular_polygon_ring(0.80, 0.28, 8, phase=math.pi / 8),
        regular_polygon_ring(0.84, 0.25, 8, phase=math.pi / 8),
    ]

    def pylon_uv_fn(band, face_idx, n_sides):
        if band == 3 and (face_idx % 2 == 0):
            u0, v0, u1, v1 = uv_rune_stone
            return (u1, v0, u0, v1)
        return uv_granite

    mesh.add_loft(base_rings, uv_granite, cap_start=True, cap_end=True, per_face_uv_fn=pylon_uv_fn)

    # Twin riveted hammered-bronze pedestal collars (Y = 0.24m and Y = 0.78m)
    for cy, rad in ((0.24, 0.295), (0.78, 0.290)):
        c_rings = [
            regular_polygon_ring(cy - 0.032, rad - 0.01, 8, phase=math.pi / 8),
            regular_polygon_ring(cy - 0.016, rad + 0.016, 8, phase=math.pi / 8),
            regular_polygon_ring(cy + 0.016, rad + 0.016, 8, phase=math.pi / 8),
            regular_polygon_ring(cy + 0.032, rad - 0.01, 8, phase=math.pi / 8),
        ]
        mesh.add_loft(c_rings, uv_bronze, cap_start=True, cap_end=True, u_repeats=2.0)

    # Central hammered-bronze crystal Emitter Socket on top of pedestal (Y = 0.83..0.92m)
    sock_rings = [
        regular_polygon_ring(0.83, 0.16, 8, phase=math.pi / 8),
        regular_polygon_ring(0.90, 0.11, 8, phase=math.pi / 8),
    ]
    mesh.add_loft(sock_rings, uv_bronze, cap_start=True, cap_end=True)

    # 2. Four Sweeping Curved Hammered-Bronze Focus Claws cradling the Core (Y = 0.74..1.48m!)
    for ci in range(4):
        ang = ci * math.pi * 0.5 + math.pi * 0.25
        ca, sa = math.cos(ang), math.sin(ang)
        p0 = (ca * 0.255, 0.74, sa * 0.255)
        p1 = (ca * 0.340, 0.98, sa * 0.340)
        p2 = (ca * 0.260, 1.32, sa * 0.260)
        p3 = (ca * 0.125, 1.48, sa * 0.125)
        claw_pts = [eval_cubic_bezier(p0, p1, p2, p3, i / 7.0) for i in range(8)]
        claw_rads = [0.040, 0.038, 0.035, 0.032, 0.028, 0.023, 0.016, 0.008]
        mesh.add_tube_along_curve(claw_pts, claw_rads, sides=6, uv_rects=uv_bronze, cap_start=True, cap_end=True, ring_scale_ru=(0.70, 1.25))
        # Bronze rivet stud on claw elbow
        mesh.add_rivet((ca * 0.315, 0.99, sa * 0.315), (ca, 0.0, sa), 0.020, 0.022, uv_bronze)

    # 3. Glowing Faceted Azure Runic Crystal Core floating inside the 4 Focus Claws (Y = 0.94..1.40m)
    mesh.add_crystal((0.0, 1.17, 0.0), radius=0.125, half_h=0.225, sides=6, uv_rect=uv_crystal)
    # Small orbital hammered-bronze rune ring encircling crystal waist
    mesh.add_torus((0.0, 1.15, 0.0), 0.185, 0.014, major_segs=14, minor_segs=4, uv_rect=uv_bronze, euler=(math.radians(14.0), 0.0, math.radians(-10.0)))

    return mesh, atlas


# =============================================================================
# MODEL 13: ph_iron_chandelier (Target: 800–1,300 tris, 1.70m wide, Y = -1.75..0.0m)
# =============================================================================

def build_ph_iron_chandelier():
    atlas = AtlasCanvas(TEX_SIZE, seed=1313)
    uv_iron = atlas.paint_forged_iron(
        (0, 0, 128, 128),
        base_rgb=(54, 58, 64),
        dark_rgb=(18, 20, 24),
        hi_rgb=(124, 132, 142),
        rivets=True,
        rivet_cols=6,
        seed_offset=11,
    )
    uv_iron_plain = atlas.paint_forged_iron(
        (128, 0, 256, 128),
        base_rgb=(44, 48, 54),
        dark_rgb=(15, 17, 20),
        hi_rgb=(100, 108, 118),
        rivets=False,
        seed_offset=23,
    )
    uv_bronze = atlas.paint_hammered_bronze(
        (0, 128, 128, 256),
        base_rgb=(154, 112, 48),
        dark_rgb=(56, 38, 16),
        hi_rgb=(220, 176, 92),
        patina=True,
        rivets=False,
        seed_offset=37,
    )
    uv_embers = atlas.paint_ember_coals((128, 128, 256, 256), glow_rgb=(255, 118, 26), seed_offset=51)

    mesh = MeshBuilder("ph_iron_chandelier")

    # 1. Ceiling Mount Rosette Plate, Forged Hook & Upper Drop Stem (Y = -0.45..0.0m)
    rosette = [
        regular_polygon_ring(0.00, 0.145, 8),
        regular_polygon_ring(-0.035, 0.132, 8),
        regular_polygon_ring(-0.065, 0.065, 8),
    ]
    mesh.add_loft(rosette, uv_iron, cap_start=True, cap_end=True)

    # Forged ceiling hook loop + central iron chain rod descending to junction ring (Y = -0.46m)
    mesh.add_torus((0.0, -0.105, 0.0), 0.048, 0.015, major_segs=8, minor_segs=4, uv_rect=uv_iron_plain, euler=(math.pi * 0.5, 0.0, 0.0))
    mesh.add_tube_along_curve([(0.0, -0.14, 0.0), (0.0, -0.46, 0.0)], [0.022, 0.026], sides=6, uv_rects=uv_iron_plain, cap_start=True, cap_end=True)
    # Central bronze & iron suspension crown hub at Y = -0.46m
    mesh.add_torus((0.0, -0.46, 0.0), 0.085, 0.022, major_segs=10, minor_segs=4, uv_rect=uv_bronze)

    # 2. Four Angled Forged-Iron Suspension Chains descending to Main Wheel Ring (Y = -0.46..-1.46m)
    for ci in range(4):
        ang = ci * math.pi * 0.5 + math.pi * 0.25
        ca, sa = math.cos(ang), math.sin(ang)
        p_top = (ca * 0.085, -0.46, sa * 0.085)
        p_bot = (ca * 0.785, -1.46, sa * 0.785)
        mesh.add_tube_along_curve([p_top, p_bot], [0.018, 0.018], sides=5, uv_rects=uv_iron_plain, cap_start=True, cap_end=True)
        # Decorative chain link bosses along the angled suspension chain
        for frac in (0.28, 0.55, 0.82):
            mp = v_lerp(p_top, p_bot, frac)
            mesh.add_box(mp, (0.042, 0.042, 0.042), uv_iron, euler=(0.0, -ang, 0.45))

    # 3. Wide Riveted Wrought-Iron Chandelier Wheel Ring (R = 0.76m, outer span w/ cups = 1.72m, Y = -1.56..-1.42m)
    mesh.add_torus((0.0, -1.49, 0.0), 0.74, 0.028, major_segs=12, minor_segs=4, uv_rect=uv_iron, minor_scale_y=2.6)
    # Inner decorative wrought-iron knotwork sub-ring (R = 0.48m)
    mesh.add_torus((0.0, -1.50, 0.0), 0.48, 0.018, major_segs=8, minor_segs=4, uv_rect=uv_iron_plain, minor_scale_y=1.6)

    # 4 Forged cross-spokes joining center finial hub to wheel ring
    for ci in range(4):
        ang = ci * math.pi * 0.5
        ca, sa = math.cos(ang), math.sin(ang)
        mesh.add_ribbon_along_curve(
            [(0.0, -1.52, 0.0), (ca * 0.74, -1.49, sa * 0.74)],
            width=0.036, thickness=0.024, uv_rect=uv_iron_plain, initial_up=(0.0, 1.0, 0.0),
        )
    # Central decorative iron pendant finial hanging under hub down to Y = -1.75m!
    fin_rings = [
        regular_polygon_ring(-1.46, 0.085, 6),
        regular_polygon_ring(-1.56, 0.095, 6),
        regular_polygon_ring(-1.75, 0.012, 6),
    ]
    mesh.add_loft(fin_rings, uv_bronze, cap_start=True, cap_end=True)

    # 4. Six Hammered-Iron Fire-Cups spaced evenly around the Wheel (outer span = 1.72m!) + Glowing Ember Coals!
    for fi in range(6):
        ang = fi * (2.0 * math.pi / 6.0)
        ca, sa = math.cos(ang), math.sin(ang)
        cx, cz = ca * 0.75, sa * 0.75
        cup_rings = [
            regular_polygon_ring(-1.54, 0.042, 6, cx=cx, cz=cz),
            regular_polygon_ring(-1.44, 0.092, 6, cx=cx, cz=cz),
            regular_polygon_ring(-1.31, 0.120, 6, cx=cx, cz=cz),
        ]
        mesh.add_loft(cup_rings, uv_iron, cap_start=True, cap_end=False)
        mesh.add_box((ca * 0.72, -1.57, sa * 0.72), (0.042, 0.095, 0.072), uv_bronze, euler=(0.0, -ang, 0.0))
        coal_rings = [
            regular_polygon_ring(-1.35, 0.100, 6, cx=cx, cz=cz),
            regular_polygon_ring(-1.26, 0.036, 6, cx=cx, cz=cz),
        ]
        mesh.add_loft(coal_rings, uv_embers, cap_start=True, cap_end=True, cap_end_uv=uv_embers)

    return mesh, atlas


# =============================================================================
# MODEL 14: ph_feast_table_set (Target: 900–1,500 tris, 1.25m W x 3.40m L x 1.05m H)
# =============================================================================

def build_ph_feast_table_set():
    atlas = AtlasCanvas(TEX_SIZE, seed=1414)
    # Atlas Zones:
    # (0..128, 0..128)    : Heavy Carved Dark-Oak Feast Tabletop & Trestle Timbers
    # (128..256, 0..64)   : Forged Iron Cleats & Tankard Hoops
    # (128..256, 64..128) : Hammered Bronze Horn Rims & Tankard Trim
    # (0..128, 128..192)  : Aged Ivory Drinking Horns & Roast Bone
    # (128..256, 128..192): Glazed Roast Boar Haunch
    # (0..128, 192..256)  : Crusty Golden-Brown Viking Bread Loaves
    # (128..256, 192..256): Lighter Seasoned Birch Wooden Platters & Tankard Staves
    uv_oak = atlas.paint_wood_planks(
        (0, 0, 128, 128),
        base_rgb=(88, 56, 34),
        dark_rgb=(30, 18, 11),
        hi_rgb=(132, 90, 56),
        plank_count=5,
        vertical=True,
        seed_offset=11,
    )
    uv_iron = atlas.paint_forged_iron((128, 0, 256, 64), rivets=True, rivet_cols=5, seed_offset=23)
    uv_bronze = atlas.paint_hammered_bronze((128, 64, 256, 128), patina=False, rivets=False, seed_offset=37)
    uv_ivory = atlas.paint_aged_ivory_horn((0, 128, 128, 192), seed_offset=49)
    uv_roast = atlas.paint_roast_and_bread((128, 128, 256, 192), mode="roast", seed_offset=61)
    uv_bread = atlas.paint_roast_and_bread((0, 192, 128, 256), mode="bread", seed_offset=73)
    uv_birch = atlas.paint_wood_planks(
        (128, 192, 256, 256),
        base_rgb=(132, 96, 60),
        dark_rgb=(62, 42, 24),
        hi_rgb=(176, 134, 88),
        plank_count=4,
        vertical=True,
        seed_offset=89,
    )

    mesh = MeshBuilder("ph_feast_table_set")

    # 1. Heavy Carved Dark-Oak Tabletop (1.25m W x 3.40m L, Y = 0.74..0.82m)
    top_rings = [
        chamfered_square_ring(0.74, 0.610, 1.685, chamfer=0.05),
        chamfered_square_ring(0.76, 0.625, 1.700, chamfer=0.05),
        chamfered_square_ring(0.805, 0.625, 1.700, chamfer=0.05),
        chamfered_square_ring(0.820, 0.612, 1.688, chamfer=0.05),
    ]
    mesh.add_loft(top_rings, uv_oak, cap_start=True, cap_end=True, cap_end_uv=uv_oak)

    # Under-table apron rails & 4 forged iron corner bracket cleats
    mesh.add_box((0.0, 0.69, 0.0), (0.96, 0.10, 2.86), uv_oak)
    for sx in (-0.61, 0.61):
        for sz in (-1.66, 1.66):
            mesh.add_box((sx, 0.785, sz), (0.045, 0.092, 0.14), uv_iron)

    # 2. Crossed X-Trestle Timber Legs at Z = ±1.12m (Y = 0.0..0.74m) + Floor Stretcher Beam!
    for sz in (-1.12, 1.12):
        # Heavy floor sled runner & upper bolster
        mesh.add_box((0.0, 0.06, sz), (1.14, 0.12, 0.16), uv_oak)
        mesh.add_box((0.0, 0.69, sz), (1.08, 0.10, 0.15), uv_oak)
        # Crossed X-trestle diagonal timbers
        mesh.add_ribbon_along_curve([(-0.44, 0.09, sz), (0.42, 0.68, sz)], width=0.11, thickness=0.10, uv_rect=uv_oak, initial_up=(0.0, 0.0, 1.0))
        mesh.add_ribbon_along_curve([(0.44, 0.09, sz), (-0.42, 0.68, sz)], width=0.11, thickness=0.10, uv_rect=uv_oak, initial_up=(0.0, 0.0, 1.0))
        # Iron hub bolt plate at X-intersection
        mesh.add_box((0.0, 0.385, sz), (0.16, 0.16, 0.145), uv_iron)

    # Long mortised oak & iron floor stretcher beam joining both X-trestles (Y = 0.24m)
    mesh.add_box((0.0, 0.24, 0.0), (0.11, 0.13, 2.72), uv_oak)
    for sz in (-1.28, 1.28):
        mesh.add_box((0.0, 0.24, sz), (0.14, 0.20, 0.055), uv_iron)

    # 3. Carved Wooden Platters (2 platters on tabletop Y = 0.82..0.86m)
    for pz, rx, rz in ((-0.42, 0.28, 0.42), (0.58, 0.24, 0.34)):
        platter = [
            regular_polygon_ring(0.82, rx * 0.86, 10, rz=rz * 0.86, cz=pz),
            regular_polygon_ring(0.855, rx, 10, rz=rz, cz=pz),
            regular_polygon_ring(0.860, rx * 0.90, 10, rz=rz * 0.90, cz=pz),
        ]
        mesh.add_loft(platter, uv_birch, cap_start=True, cap_end=True, cap_end_uv=uv_birch)

    # 4. Glazed Roast Joint / Boar Haunch with protruding Bone on Central Platter (Z = -0.42m, top Y = 1.05m!)
    roast_pts = [
        (0.0, 0.93, -0.70),
        (0.0, 0.95, -0.52),
        (0.0, 0.95, -0.32),
        (0.0, 0.93, -0.14),
    ]
    mesh.add_tube_along_curve(roast_pts, [0.065, 0.118, 0.105, 0.052], sides=8, uv_rects=uv_roast, cap_start=True, cap_end=True, ring_scale_ru=(1.20, 0.90), initial_up=(0.0, 1.0, 0.0))
    # Protruding carved roast bone shank
    mesh.add_tube_along_curve([(0.0, 0.93, -0.14), (0.0, 0.95, 0.02)], [0.024, 0.032], sides=6, uv_rects=uv_ivory, cap_start=True, cap_end=True)

    # 5. Two Golden-Brown Crusty Bread Loaves on Second Platter (Z = +0.58m)
    for lx, lz, ry in ((-0.07, 0.48, 0.15), (0.08, 0.68, -0.25)):
        loaf = [
            regular_polygon_ring(0.855, 0.105, 8, rz=0.145, cx=lx, cz=lz, phase=ry),
            regular_polygon_ring(0.915, 0.112, 8, rz=0.152, cx=lx, cz=lz, phase=ry),
            regular_polygon_ring(0.960, 0.072, 8, rz=0.100, cx=lx, cz=lz, phase=ry),
            regular_polygon_ring(0.975, 0.020, 8, rz=0.032, cx=lx, cz=lz, phase=ry),
        ]
        mesh.add_loft(loaf, uv_bread, cap_start=True, cap_end=True)

    # 6. Four Iron-Banded Oak Viking Tankards with Handles placed along Table Sides!
    tankard_locs = [(-0.38, -1.18, 0.4), (0.36, -0.82, -2.5), (-0.36, 0.92, 0.8), (0.38, 1.25, -2.1)]
    for tx, tz, tang in tankard_locs:
        t_rings = [
            regular_polygon_ring(0.82, 0.064, 8, cx=tx, cz=tz),
            regular_polygon_ring(0.91, 0.060, 8, cx=tx, cz=tz),
            regular_polygon_ring(0.99, 0.056, 8, cx=tx, cz=tz),
        ]
        mesh.add_loft(t_rings, uv_birch, cap_start=True, cap_end=True)
        # Twin iron tankard hoops
        for hy, hr in ((0.855, 0.066), (0.955, 0.060)):
            mesh.add_loft(
                [regular_polygon_ring(hy - 0.012, hr, 8, cx=tx, cz=tz), regular_polygon_ring(hy + 0.012, hr, 8, cx=tx, cz=tz)],
                uv_iron, cap_start=True, cap_end=True,
            )
        # Tankard handle loop
        hx, hz = math.cos(tang), math.sin(tang)
        mesh.add_ribbon_along_curve(
            [(tx + hx * 0.056, 0.95, tz + hz * 0.056), (tx + hx * 0.105, 0.91, tz + hz * 0.105), (tx + hx * 0.058, 0.86, tz + hz * 0.058)],
            width=0.020, thickness=0.016, uv_rect=uv_iron, initial_up=(0.0, 1.0, 0.0),
        )

    # 7. Two Curved Ivory Drinking Horns with Hammered-Bronze Rims resting on Table!
    horn_configs = [
        ((-0.34, 0.88, 0.06), 0.35),
        ((0.32, 0.88, 0.18), math.pi + 0.40),
    ]
    for (hx, hy, hz), yaw in horn_configs:
        local_pts = [
            (-0.19, 0.08, 0.0),
            (-0.08, -0.02, 0.03),
            (0.06, -0.02, 0.02),
            (0.18, 0.07, -0.02),
        ]
        w_pts = [v_add(rot_y(p, yaw), (hx, hy, hz)) for p in local_pts]
        mesh.add_tube_along_curve(w_pts, [0.012, 0.034, 0.052, 0.064], sides=8, uv_rects=[uv_ivory, uv_ivory, uv_bronze], cap_start=True, cap_end=True)

    return mesh, atlas


# =============================================================================
# MODEL 15: ph_mead_barrel_rack (Target: 750–1,200 tris, 1.55m W x 0.95m D x 1.65m H)
# =============================================================================

def build_ph_mead_barrel_rack():
    atlas = AtlasCanvas(TEX_SIZE, seed=1515)
    uv_rack = atlas.paint_wood_planks(
        (0, 0, 128, 128),
        base_rgb=(76, 48, 30),
        dark_rgb=(26, 16, 10),
        hi_rgb=(116, 78, 48),
        plank_count=3,
        vertical=True,
        seed_offset=13,
    )
    uv_cask = atlas.paint_wood_planks(
        (128, 0, 256, 128),
        base_rgb=(112, 76, 44),
        dark_rgb=(42, 26, 15),
        hi_rgb=(156, 112, 68),
        plank_count=6,
        vertical=False,
        seed_offset=29,
    )
    uv_iron = atlas.paint_forged_iron((0, 128, 128, 256), rivets=True, rivet_cols=6, seed_offset=41)
    uv_brass = atlas.paint_hammered_bronze((128, 128, 256, 256), patina=False, rivets=False, seed_offset=53)

    mesh = MeshBuilder("ph_mead_barrel_rack")

    # 1. Heavy Dark-Oak Timber Cradle Frame (1.55m W x 0.95m D, Y = 0.0..1.18m)
    # Front & rear horizontal floor sill timbers + cross ties
    for sz in (-0.34, 0.34):
        mesh.add_box((0.0, 0.08, sz), (1.55, 0.16, 0.14), uv_rack)
        # Upper tier horizontal support cradle beam (Y = 0.92m)
        mesh.add_box((0.0, 0.92, sz), (1.42, 0.12, 0.12), uv_rack)
    for sx in (-0.70, 0.0, 0.70):
        mesh.add_box((sx, 0.08, 0.0), (0.14, 0.14, 0.84), uv_rack)
    # 4 heavy corner vertical oak upright posts + iron gusset caps
    for sx in (-0.70, 0.70):
        for sz in (-0.34, 0.34):
            mesh.add_box((sx, 0.62, sz), (0.13, 1.08, 0.13), uv_rack)
            mesh.add_box((sx, 1.16, sz), (0.145, 0.055, 0.145), uv_iron)
    # Angled wooden chock wedges cradling lower & upper barrels
    for sx in (-0.64, -0.14, 0.14, 0.64):
        for sz in (-0.34, 0.34):
            mesh.add_box((sx, 0.21, sz), (0.10, 0.12, 0.12), uv_rack, euler=(0.0, 0.0, 0.35 if sx < 0 else -0.35))
    for sx in (-0.28, 0.28):
        for sz in (-0.34, 0.34):
            mesh.add_box((sx, 1.02, sz), (0.12, 0.12, 0.12), uv_rack, euler=(0.0, 0.0, 0.42 if sx < 0 else -0.42))

    # 2. Three Stacked Faceted Oak Viking Mead Casks (2 bottom + 1 top centered -> H = 1.65m!)
    def add_mead_cask(cx, cy):
        # Horizontal barrel along Z: Z = -0.42..+0.42m (total D with spigot = 0.95m!)
        z_stops = (-0.42, -0.16, 0.16, 0.42)
        r_stops = (0.280, 0.352, 0.352, 0.280)
        sides = 8
        rings = []
        for z, r in zip(z_stops, r_stops):
            ring = []
            for k in range(sides):
                ang = (2.0 * math.pi * k) / sides + math.pi / sides
                ring.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r, z))
            rings.append(ring)
        # Main oak stave body (open ends so we build recessed cask heads!)
        mesh.add_loft(rings, uv_cask, cap_start=False, cap_end=False)

        # Recessed solid oak cask heads fore (+Z) & aft (-Z) with exact outward-facing normals!
        u0_c, v0_c, u1_c, v1_c = uv_cask
        u0_r, v0_r, u1_r, v1_r = uv_rack
        for sign, end_ring, z_end in ((-1.0, rings[0], -0.42), (1.0, rings[-1], 0.42)):
            z_in = z_end - sign * 0.048
            rim_in = [(cx + math.cos(2 * math.pi * k / sides + math.pi / sides) * 0.242, cy + math.sin(2 * math.pi * k / sides + math.pi / sides) * 0.242, z_end) for k in range(sides)]
            head_in = [(cx + math.cos(2 * math.pi * k / sides + math.pi / sides) * 0.242, cy + math.sin(2 * math.pi * k / sides + math.pi / sides) * 0.242, z_in) for k in range(sides)]
            for k in range(sides):
                k2 = (k + 1) % sides
                ua = lerp(u0_c, u1_c, k / float(sides))
                ub = lerp(u0_c, u1_c, (k + 1) / float(sides))
                # Chime rim face pointing outward along (0, 0, sign)
                mesh.add_quad(
                    end_ring[k], end_ring[k2], rim_in[k2], rim_in[k],
                    (ua, v0_c), (ub, v0_c), (ub, v1_c), (ua, v1_c),
                    outward_hint=(0.0, 0.0, sign),
                )
                # Inner chime wall pointing INWARD toward barrel centerline (cx, cy)
                mid = v_lerp(v_lerp(rim_in[k], rim_in[k2], 0.5), v_lerp(head_in[k], head_in[k2], 0.5), 0.5)
                inward_h = (cx - mid[0], cy - mid[1], 0.0)
                mesh.add_quad(
                    rim_in[k], rim_in[k2], head_in[k2], head_in[k],
                    (u0_r, v0_r), (u1_r, v0_r), (u1_r, v1_r), (u0_r, v1_r),
                    outward_hint=inward_h,
                )
            # Recessed wooden cask head disc facing OUTWARD along (0, 0, sign)!
            mesh.add_polygon_cap(head_in, uv_cask, outward_hint=(0.0, 0.0, sign))

        # Twin Bold Hollow Forged-Iron Barrel Hoops aligned flush to the 8-sided cask staves!
        for hz, hr in ((-0.26, 0.340), (0.26, 0.340)):
            mesh.add_torus((cx, cy, hz), hr, 0.020, major_segs=8, minor_segs=3, uv_rect=uv_iron, euler=(math.pi * 0.5, 0.0, math.pi / sides))

        # Protruding Hammered-Brass Spigot Tap on Front (+Z) Cask Head!
        sp_y = cy - 0.11
        mesh.add_tube_along_curve(
            [(cx, sp_y, 0.37), (cx, sp_y, 0.49)],
            [0.026, 0.018], sides=5, uv_rects=uv_brass, cap_start=True, cap_end=True,
        )
        mesh.add_box((cx, sp_y - 0.024, 0.48), (0.026, 0.044, 0.026), uv_brass)
        mesh.add_box((cx, sp_y + 0.036, 0.455), (0.068, 0.018, 0.018), uv_brass)

    add_mead_cask(-0.37, 0.53)
    add_mead_cask(0.37, 0.53)
    add_mead_cask(0.00, 1.30)  # Top of upper cask reaches Y = 1.65m!

    return mesh, atlas


# =============================================================================
# MODEL 16: deathrun_glacier_floe_tile (Target: 200–420 tris, 3.45m x 3.45m, Y = -0.58..+0.04m)
# =============================================================================

def build_deathrun_glacier_floe_tile():
    atlas = AtlasCanvas(TEX_SIZE, seed=1616)
    uv_snow = atlas.paint_glacier_snow((0, 0, 256, 128), seed_offset=17)
    uv_ice = atlas.paint_glacier_ice_cliff((0, 128, 256, 256), seed_offset=31)

    mesh = MeshBuilder("deathrun_glacier_floe_tile")

    # Irregular chiseled 8-sided Arctic Glacier Ice-Floe Slab (3.45m x 3.45m footprint!)
    base_angles = [k * (2.0 * math.pi / 8.0) + math.pi / 8.0 for k in range(8)]
    rad_scale = [1.02, 0.95, 1.01, 0.96, 1.02, 0.94, 1.00, 0.97]
    R_top = 1.84

    def floe_ring(y_base, r_mult, y_jit_amp=0.0, seed_i=0):
        pts = []
        for k, ang in enumerate(base_angles):
            r = R_top * rad_scale[k] * r_mult * (0.97 + 0.06 * hash2i(k, seed_i, 1601))
            dy = (hash2i(k + 5, seed_i, 1607) - 0.5) * y_jit_amp
            pts.append((math.cos(ang) * r, y_base + dy, math.sin(ang) * r))
        return pts

    # 6 vertical rings: deep submerged keel -> jagged ice ledges -> undercut cliff -> snow rim -> flat plateau
    r_keel = floe_ring(-0.58, 0.36, 0.02, 0)
    r_sub2 = floe_ring(-0.42, 0.68, 0.04, 1)
    r_sub1 = floe_ring(-0.24, 0.92, 0.04, 2)
    r_water = floe_ring(-0.10, 1.00, 0.025, 3)
    r_rim = floe_ring(0.00, 0.97, 0.012, 4)
    r_top_inner = floe_ring(0.032, 0.68, 0.010, 5)

    mesh.add_loft(
        [r_keel, r_sub2, r_sub1, r_water, r_rim, r_top_inner],
        [uv_ice, uv_ice, uv_ice, uv_ice, uv_snow],
        cap_start=True,
        cap_end=True,
        cap_start_uv=uv_ice,
        cap_end_uv=uv_snow,
        u_repeats=2.0,
    )

    # 4 faceted turquoise glacial ice buttress crags jutting out below the snow rim
    for ci, (ang, dist_r, rad, y_bot) in enumerate(((0.4, 1.32, 0.42, -0.52), (1.9, 1.28, 0.38, -0.48), (3.5, 1.34, 0.44, -0.54), (5.0, 1.26, 0.36, -0.46))):
        cx, cz = math.cos(ang) * dist_r, math.sin(ang) * dist_r
        crag = [
            regular_polygon_ring(y_bot, rad * 0.35, 6, cx=cx, cz=cz, phase=ci),
            regular_polygon_ring(-0.18, rad, 6, cx=cx, cz=cz, phase=ci + 0.3),
            regular_polygon_ring(-0.02, rad * 0.85, 6, cx=cx, cz=cz, phase=ci + 0.5),
        ]
        mesh.add_loft(crag, uv_ice, cap_start=True, cap_end=True)

    # 3 subtle low snow-drift ice-crust ridges on the walkable plateau (<= Y=+0.04m!)
    for dx, dz, rx, rz in ((-0.72, 0.48, 0.45, 0.28), (0.64, -0.54, 0.40, 0.26), (0.12, 0.78, 0.34, 0.22)):
        d_rings = [
            regular_polygon_ring(-0.01, rx, 6, rz=rz, cx=dx, cz=dz),
            regular_polygon_ring(0.040, rx * 0.45, 6, rz=rz * 0.45, cx=dx, cz=dz),
        ]
        mesh.add_loft(d_rings, uv_snow, cap_start=True, cap_end=True)

    return mesh, atlas


# =============================================================================
# MODEL 17: deathrun_pendulum_axe_arch (Target: 800–1,350 tris, 4.6m W x 4.3m H, Y = -0.25..+4.05m)
# =============================================================================

def build_deathrun_pendulum_axe_arch():
    atlas = AtlasCanvas(TEX_SIZE, seed=1717)
    uv_stone = atlas.paint_nordic_granite(
        (0, 0, 128, 128),
        base_rgb=(70, 74, 80),
        dark_rgb=(30, 32, 36),
        hi_rgb=(112, 118, 126),
        moss_rgb=(44, 64, 36),
        chisel_blocks=True,
        seed_offset=13,
        speckle_amp=0.04,
    )
    uv_oak = atlas.paint_wood_planks(
        (128, 0, 256, 128),
        base_rgb=(82, 54, 34),
        dark_rgb=(28, 18, 11),
        hi_rgb=(124, 84, 52),
        plank_count=4,
        vertical=False,
        seed_offset=29,
    )
    uv_iron = atlas.paint_forged_iron(
        (0, 128, 128, 192),
        base_rgb=(54, 58, 64),
        dark_rgb=(18, 20, 24),
        hi_rgb=(126, 134, 144),
        rivets=True,
        rivet_cols=6,
        seed_offset=41,
    )
    uv_bronze = atlas.paint_hammered_bronze((128, 128, 256, 192), patina=True, rivets=True, seed_offset=53)
    uv_axe_blade = atlas.paint_axe_rune_steel(
        (0, 192, 256, 256),
        ["thurisaz", "tiwaz", "hagalaz", "sowilo"],
        glow_rgb=(42, 255, 124),
        vertical=False,
        seed_offset=67,
    )

    mesh = MeshBuilder("deathrun_pendulum_axe_arch")

    # 1. Twin Weathered Stone Bridge Piers at X = ±1.92m (outer span X = -2.30..+2.30m = 4.60m, Y = -0.25..+3.55m)
    for side in (-1.0, 1.0):
        px = side * 1.92
        # Stepped stone plinth & tapered masonry pier with corbel capital
        pier_rings = [
            chamfered_square_ring(-0.25, 0.38, 0.42, chamfer=0.18, cx=px),
            chamfered_square_ring(0.28, 0.36, 0.40, chamfer=0.18, cx=px),
            chamfered_square_ring(0.42, 0.30, 0.34, chamfer=0.18, cx=px),
            chamfered_square_ring(3.22, 0.27, 0.31, chamfer=0.18, cx=px),
            chamfered_square_ring(3.48, 0.34, 0.38, chamfer=0.18, cx=px),
            chamfered_square_ring(3.55, 0.36, 0.40, chamfer=0.18, cx=px),
        ]
        mesh.add_loft(pier_rings, uv_stone, cap_start=True, cap_end=True, u_repeats=2.0)

        # Two iron masonry tie-collars wrapping each stone pier
        for cy in (1.20, 2.65):
            mesh.add_box((px, cy, 0.0), (0.61, 0.11, 0.69), uv_iron)

        # Diagonal oak corbel knee-brace supporting overhead lintel beam
        mesh.add_ribbon_along_curve(
            [(px - side * 0.24, 2.75, 0.0), (px - side * 0.78, 3.52, 0.0)],
            width=0.18, thickness=0.22, uv_rect=uv_oak, initial_up=(0.0, 0.0, 1.0),
        )

    # 2. Heavy Iron-Strapped Dark-Oak Overhead Lintel Beam (Y = 3.50..3.94m, X = -2.30..+2.30m)
    mesh.add_box((0.0, 3.72, 0.0), (4.60, 0.42, 0.50), uv_oak)
    # Beveled pitched timber weather-cap atop lintel (reaching Y = 4.05m!)
    cap_rings = [
        chamfered_square_ring(3.92, 2.30, 0.28, chamfer=0.06),
        chamfered_square_ring(4.05, 2.24, 0.14, chamfer=0.06),
    ]
    mesh.add_loft(cap_rings, uv_oak, cap_start=True, cap_end=True)

    # Forged iron binding straps across the lintel beam + raised bronze rivets
    for sx in (-2.05, -1.10, 1.10, 2.05):
        mesh.add_box((sx, 3.72, 0.0), (0.14, 0.46, 0.54), uv_iron)
        for sz in (-0.27, 0.27):
            nrm = (0.0, 0.0, 1.0 if sz > 0 else -1.0)
            for ry in (3.60, 3.84):
                mesh.add_rivet((sx, ry, sz), nrm, 0.022, 0.022, uv_bronze)

    # Carved bronze-capped timber finials flanking the archway lintel ends
    for side in (-1.0, 1.0):
        f_rings = [
            chamfered_square_ring(3.92, 0.26, 0.26, chamfer=0.22, cx=side * 1.92),
            chamfered_square_ring(4.02, 0.20, 0.20, chamfer=0.22, cx=side * 1.92),
            chamfered_square_ring(4.05, 0.10, 0.10, chamfer=0.22, cx=side * 1.92),
        ]
        mesh.add_loft(f_rings, uv_bronze, cap_start=True, cap_end=True)

    # Central Forged-Iron & Bronze Pendulum Pivot Housing at (0, 3.62, 0)
    mesh.add_box((0.0, 3.62, 0.0), (0.42, 0.34, 0.60), uv_iron)
    mesh.add_tube_along_curve([(0.0, 3.62, -0.36), (0.0, 3.62, 0.36)], [0.095, 0.095], sides=8, uv_rects=uv_bronze, cap_start=True, cap_end=True)

    # 3. Massive Double-Bitted Riveted Iron Viking Pendulum War-Axe hanging down into Archway!
    # Tilted 13° in the X-Y swing plane for dramatic dynamic silhouette
    swing_ang = math.radians(13.0)
    pivot_c = (0.0, 3.62, 0.0)

    def pend_pt(lx, ly, lz):
        return v_add(rot_z((lx, ly, lz), swing_ang), pivot_c)

    # Heavy iron-bound pendulum haft shaft descending 2.48m from pivot (Y ≈ 3.62 -> 1.14m)
    haft_pts = [pend_pt(0.0, -0.05, 0.0), pend_pt(0.0, -1.25, 0.0), pend_pt(0.0, -2.52, 0.0)]
    mesh.add_tube_along_curve(haft_pts, [0.072, 0.064, 0.058], sides=8, uv_rects=uv_iron, cap_start=True, cap_end=True)

    # Decorative bronze collar bands & riveted central axe-head eye socket
    for hy in (-0.80, -1.65):
        mesh.add_tube_along_curve([pend_pt(0.0, hy - 0.06, 0.0), pend_pt(0.0, hy + 0.06, 0.0)], [0.084, 0.084], sides=8, uv_rects=uv_bronze, cap_start=True, cap_end=True)
    mesh.add_box(pend_pt(0.0, -2.18, 0.0), (0.24, 0.42, 0.16), uv_iron, euler=(0.0, 0.0, swing_ang))
    # Lower finial spike below axe socket
    mesh.add_tube_along_curve([pend_pt(0.0, -2.42, 0.0), pend_pt(0.0, -2.66, 0.0)], [0.056, 0.008], sides=6, uv_rects=uv_bronze, cap_start=True, cap_end=True)

    # Massive Twin Sweeping Crescent Double-Bitted Iron Axe Blades (left & right of haft, 1.24m span!)
    # Etched with glowing emerald rune inlay along the cheeks!
    for side in (-1.0, 1.0):
        # 5-section loft along local X (0.09 -> 0.62m) flaring into curved crescent cutting bit!
        blade_sec = [
            # (abs_x, y_mid, half_h, half_thick)
            (0.10, -2.18, 0.16, 0.058),
            (0.24, -2.18, 0.24, 0.046),
            (0.40, -2.17, 0.38, 0.032),
            (0.54, -2.16, 0.50, 0.018),
            (0.62, -2.15, 0.54, 0.005),  # Razor forged crescent edge!
        ]
        b_rings = []
        for ax, ym, hh, ht in blade_sec:
            x = side * ax
            ring = [
                pend_pt(x, ym + hh, ht),
                pend_pt(x, ym + hh, -ht),
                pend_pt(x, ym - hh, -ht),
                pend_pt(x, ym - hh, ht),
            ]
            b_rings.append(ring)

        def axe_uv_fn(band, face_idx, n_sides):
            # Front/back blade cheeks get glowing emerald rune inlay steel!
            if band in (1, 2) and face_idx in (1, 3):
                return uv_axe_blade
            return uv_iron

        mesh.add_loft(b_rings, uv_iron, cap_start=True, cap_end=True, per_face_uv_fn=axe_uv_fn)

        # Forged rivets along axe socket cheek
        for ry in (-2.04, -2.18, -2.32):
            for sz in (-0.082, 0.082):
                pos = pend_pt(side * 0.08, ry, sz)
                nrm = (0.0, 0.0, 1.0 if sz > 0 else -1.0)
                mesh.add_rivet(pos, nrm, 0.018, 0.018, uv_bronze)

    return mesh, atlas


# =============================================================================
# MODEL 18: deathrun_siege_aegis_pyre (Target: 850–1,400 tris, 1.95m W x 2.55m H, Y = -0.25..+2.30m)
# =============================================================================

def build_deathrun_siege_aegis_pyre():
    atlas = AtlasCanvas(TEX_SIZE, seed=1818)
    # Atlas Zones:
    # (0..128, 0..128)    : Carved Dark Basalt-Stone Stepped Altar Basin
    # (128..256, 0..128)  : Painted Viking Round Shield (Crimson & Ivory Quartered + Iron Rim & Boss)
    # (0..128, 128..192)  : Roaring Glowing Orange Ember Coals
    # (128..256, 128..192): Forged Wrought-Iron & Bronze Spear Standard
    # (0..128, 192..256)  : Valkyrie Spearhead Steel with Glowing Azure Protective Runes
    # (128..256, 192..256): Hammered Bronze Trim & Wing Guards
    uv_basalt = atlas.paint_nordic_granite(
        (0, 0, 128, 128),
        base_rgb=(60, 64, 70),
        dark_rgb=(24, 26, 30),
        hi_rgb=(96, 102, 110),
        moss_rgb=(40, 58, 34),
        chisel_blocks=True,
        seed_offset=11,
        speckle_amp=0.04,
    )
    uv_shield = atlas.paint_painted_shield(
        (128, 0, 256, 128),
        col_a=(162, 34, 30),
        col_b=(216, 204, 174),
        seed_offset=23,
    )
    uv_embers = atlas.paint_ember_coals((0, 128, 128, 192), glow_rgb=(255, 112, 24), seed_offset=37)
    uv_iron = atlas.paint_forged_iron((128, 128, 256, 192), rivets=True, rivet_cols=5, seed_offset=49)
    uv_spear_rune = atlas.paint_axe_rune_steel(
        (0, 192, 128, 256),
        ["algiz", "tiwaz", "othala"],
        glow_rgb=(54, 212, 255),
        vertical=True,
        seed_offset=61,
    )
    uv_bronze = atlas.paint_hammered_bronze((128, 192, 256, 256), patina=True, rivets=True, seed_offset=73)

    mesh = MeshBuilder("deathrun_siege_aegis_pyre")

    # 1. Stepped Carved Basalt-Stone Fire Basin (Y = -0.25..+0.92m)
    basin_rings = [
        regular_polygon_ring(-0.25, 0.94, 8, phase=math.pi / 8),
        regular_polygon_ring(0.12, 0.90, 8, phase=math.pi / 8),
        regular_polygon_ring(0.22, 0.80, 8, phase=math.pi / 8),
        regular_polygon_ring(0.38, 0.78, 8, phase=math.pi / 8),
        regular_polygon_ring(0.50, 0.70, 8, phase=math.pi / 8),
        regular_polygon_ring(0.84, 0.80, 8, phase=math.pi / 8),
        regular_polygon_ring(0.92, 0.78, 8, phase=math.pi / 8),
    ]
    mesh.add_loft(basin_rings, uv_basalt, cap_start=True, cap_end=True, u_repeats=2.0)

    # Riveted hammered-bronze basin girdle band around stone rim (Y = 0.80m)
    mesh.add_loft(
        [
            regular_polygon_ring(0.76, 0.805, 8, phase=math.pi / 8),
            regular_polygon_ring(0.79, 0.830, 8, phase=math.pi / 8),
            regular_polygon_ring(0.85, 0.830, 8, phase=math.pi / 8),
            regular_polygon_ring(0.88, 0.805, 8, phase=math.pi / 8),
        ],
        uv_bronze, cap_start=True, cap_end=True, u_repeats=2.0,
    )

    # 2. Four Painted Viking Round Shields mounted upright around the Stone Rim (+Z, -Z, +X, -X)!
    # Outer boss tip reaches ±0.97m -> 1.95m total width!
    for si in range(4):
        ang = si * math.pi * 0.5
        sx = math.sin(ang) * 0.85
        sz = math.cos(ang) * 0.85
        # Slight proud outward tilt (-8°) on upright shield mounts
        mesh.add_shield_disc(
            (sx, 0.76, sz),
            radius=0.38,
            thickness=0.055,
            uv_face=uv_shield,
            uv_rim=uv_iron,
            euler=(0.0, ang, 0.0),
            sides=12,
        )
        # Iron mounting bracket bolting shield to stone rim
        mesh.add_box((math.sin(ang) * 0.78, 0.76, math.cos(ang) * 0.78), (0.14, 0.16, 0.12), uv_iron, euler=(0.0, ang, 0.0))

    # 3. Roaring Glowing Orange Ember Coal Bed mounded inside the Stone Brazier Bowl (Y = 0.86..1.14m)
    coal_rings = [
        regular_polygon_ring(0.86, 0.68, 10),
        regular_polygon_ring(0.96, 0.62, 10),
        regular_polygon_ring(1.06, 0.42, 10),
        regular_polygon_ring(1.13, 0.16, 10),
    ]
    mesh.add_loft(coal_rings, uv_embers, cap_start=True, cap_end=True, cap_end_uv=uv_embers)

    # 4. Central Tall Wrought-Iron Valkyrie Rune-Spear Standard (Y = 0.80..2.30m!)
    # Twisted iron shaft rising out of the pyre heart
    shaft_rings = []
    for i in range(7):
        t = i / 6.0
        y = lerp(0.84, 1.72, t)
        rad = lerp(0.056, 0.042, t)
        shaft_rings.append(regular_polygon_ring(y, rad, 6, phase=t * math.pi))
    mesh.add_loft(shaft_rings, uv_iron, cap_start=True, cap_end=True)

    # Hammered-bronze Valkyrie collar socket below spearhead (Y = 1.66..1.80m)
    mesh.add_loft(
        [
            regular_polygon_ring(1.66, 0.068, 8),
            regular_polygon_ring(1.73, 0.088, 8),
            regular_polygon_ring(1.80, 0.064, 8),
        ],
        uv_bronze, cap_start=True, cap_end=True,
    )

    # Twin Sweeping Forged Hammered-Bronze Valkyrie Wing-Guards (Y = 1.68..2.02m, X = ±0.06..±0.42m)
    for side in (-1.0, 1.0):
        w_pts = [
            (side * 0.06, 1.73, 0.0),
            (side * 0.18, 1.76, 0.0),
            (side * 0.32, 1.88, 0.0),
            (side * 0.42, 2.04, 0.0),
        ]
        mesh.add_tube_along_curve(w_pts, [0.036, 0.042, 0.030, 0.010], sides=6, uv_rects=uv_bronze, cap_start=True, cap_end=True, ring_scale_ru=(0.55, 1.35))
        # Lower feather barb on each Valkyrie wing
        mesh.add_ribbon_along_curve(
            [(side * 0.14, 1.73, 0.0), (side * 0.28, 1.78, 0.0), (side * 0.35, 1.86, 0.0)],
            width=0.042, thickness=0.020, uv_rect=uv_bronze, initial_up=(0.0, 0.0, 1.0),
        )

    # Broad Faceted Valkyrie Iron Spearhead etched with Glowing Azure Protective Runes (Y = 1.78..2.30m!)
    spear_sec = [
        # (y, half_w, half_thick)
        (1.78, 0.065, 0.036),
        (1.90, 0.145, 0.042),
        (2.06, 0.125, 0.034),
        (2.20, 0.062, 0.022),
        (2.30, 0.008, 0.007),
    ]
    sp_rings = []
    for y, hw, ht in spear_sec:
        sp_rings.append([
            (-hw, y, 0.0),
            (0.0, y, ht),
            (hw, y, 0.0),
            (0.0, y, -ht),
        ])
    mesh.add_loft(sp_rings, uv_spear_rune, cap_start=True, cap_end=True)

    return mesh, atlas


# =============================================================================
# Pure-Python Software Z-Buffered 3D Preview Renderer (640x360, 2 Angles)
# =============================================================================

# Minimal 5x7 crisp bitmap font for HUD labels
FONT_5X7 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10001", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10001", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "/": ["00001", "00010", "00100", "00100", "01000", "10000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text(buf, w, h, x0, y0, text, color=(238, 228, 206)):
    cx = x0
    for ch in text.upper():
        glyph = FONT_5X7.get(ch, FONT_5X7[" "])
        for gy, row in enumerate(glyph):
            py = y0 + gy
            if py < 0 or py >= h:
                continue
            for gx, bit in enumerate(row):
                if bit == "1":
                    px = cx + gx
                    if 0 <= px < w:
                        # Drop shadow
                        if px + 1 < w and py + 1 < h:
                            so = ((py + 1) * w + (px + 1)) * 4
                            buf[so] = buf[so] >> 2
                            buf[so + 1] = buf[so + 1] >> 2
                            buf[so + 2] = buf[so + 2] >> 2
                        o = (py * w + px) * 4
                        buf[o] = color[0]
                        buf[o + 1] = color[1]
                        buf[o + 2] = color[2]
                        buf[o + 3] = 255
        cx += 6


def render_preview_png(mesh, albedo_buf, normal_buf, emis_buf, out_path):
    """
    Render a crisp 640x360 side-by-side 2-angle shaded 3D turnaround preview:
      Left  320x360: Front 3/4 view (azimuth +26° from +Z front, slight elevation)
      Right 320x360: Side/Rear 3/4 view (azimuth +122° from +Z front)
    Samples albedo, DXT5nm normal (unpacked from A=nx, G=ny), and emission!
    """
    W, H = 640, 360
    VP_W = 320
    TS = TEX_SIZE
    buf = bytearray(W * H * 4)
    emis_mask = [0.0] * (W * H * 3)

    # 1. Atmospheric Nordic Twilight Studio Backdrop + Subtle Divider
    for y in range(H):
        t = y / float(H - 1)
        # Deep Valheim fjord slate-blue top fading to warm moody hearth horizon & grounded earth floor
        if t < 0.72:
            gt = t / 0.72
            br = int(lerp(24.0, 52.0, gt))
            bg = int(lerp(32.0, 62.0, gt))
            bb = int(lerp(46.0, 74.0, gt))
        else:
            gt = (t - 0.72) / 0.28
            br = int(lerp(42.0, 22.0, gt))
            bg = int(lerp(44.0, 24.0, gt))
            bb = int(lerp(48.0, 28.0, gt))
        row_off = y * W * 4
        for x in range(W):
            o = row_off + x * 4
            buf[o] = br
            buf[o + 1] = bg
            buf[o + 2] = bb
            buf[o + 3] = 255
        # Crisp center divider line
        o_div = row_off + (VP_W - 1) * 4
        buf[o_div] = 74
        buf[o_div + 1] = 84
        buf[o_div + 2] = 96

    bmin, bmax = mesh.bounds()
    # Focus above ground (Y >= 0) for standing props; for hanging props (chandelier) or
    # shallow water slabs (glacier floe) whose geometry lives below Y=0, frame full vertical span!
    is_subsurface_or_hanging = bmax[1] <= 0.25
    vis_y_min = bmin[1] if is_subsurface_or_hanging else max(0.0, bmin[1])
    vis_y_max = bmax[1]
    center = (
        (bmin[0] + bmax[0]) * 0.5,
        (vis_y_min + vis_y_max) * 0.50,
        (bmin[2] + bmax[2]) * 0.5,
    )
    span_y = max(0.45, vis_y_max - vis_y_min)
    span_xz = max(bmax[0] - bmin[0], bmax[2] - bmin[2], 0.45)
    radius = math.hypot(span_y * 0.55, span_xz * 0.55)
    fov_f = VP_W * 1.18
    cam_dist = max(radius * 2.55, span_y * 1.38, span_xz * 1.25)

    # Precompute per-triangle tangent & bitangent for true tangent-space DXT5nm normal mapping
    tri_data = []
    for (p0, p1, p2, uv0, uv1, uv2, n0, n1, n2) in mesh.tris:
        e1 = v_sub(p1, p0)
        e2 = v_sub(p2, p0)
        du1 = uv1[0] - uv0[0]
        dv1 = uv1[1] - uv0[1]
        du2 = uv2[0] - uv0[0]
        dv2 = uv2[1] - uv0[1]
        det = du1 * dv2 - du2 * dv1
        fn = v_norm(v_cross(e1, e2))
        if abs(det) > 1e-8:
            inv_d = 1.0 / det
            tang = v_norm((
                (e1[0] * dv2 - e2[0] * dv1) * inv_d,
                (e1[1] * dv2 - e2[1] * dv1) * inv_d,
                (e1[2] * dv2 - e2[2] * dv1) * inv_d,
            ))
            # Re-orthogonalize tangent to face normal
            tang = v_norm(v_sub(tang, v_mul(fn, v_dot(tang, fn))))
            bitang = v_norm(v_cross(fn, tang))
            # Align bitangent sign with +V direction
            b_est = (
                (-e1[0] * du2 + e2[0] * du1) * inv_d,
                (-e1[1] * du2 + e2[1] * du1) * inv_d,
                (-e1[2] * du2 + e2[2] * du1) * inv_d,
            )
            if v_dot(bitang, b_est) < 0.0:
                bitang = (-bitang[0], -bitang[1], -bitang[2])
        else:
            ref = (0.0, 1.0, 0.0) if abs(fn[1]) < 0.9 else (1.0, 0.0, 0.0)
            tang = v_norm(v_cross(ref, fn))
            bitang = v_norm(v_cross(fn, tang))
        tri_data.append((p0, p1, p2, uv0, uv1, uv2, n0, n1, n2, tang, bitang))

    # Two turnaround views: Front 3/4 (+26° azimuth) & Side/Rear 3/4 (+122° azimuth)
    views = [
        (0, math.radians(26.0), math.radians(13.0)),
        (VP_W, math.radians(122.0), math.radians(16.0)),
    ]

    for vp_x0, azim, elev in views:
        zbuf = [1e9] * (VP_W * H)

        # Camera position in Unity LH (+Z is front of model!)
        ce = math.cos(elev)
        se = math.sin(elev)
        cam_pos = (
            center[0] + math.sin(azim) * ce * cam_dist,
            center[1] + se * cam_dist,
            center[2] + math.cos(azim) * ce * cam_dist,
        )
        # Unity LH camera basis: Z_cam points INTO screen (cam -> target), X_cam right, Y_cam up
        z_cam = v_norm(v_sub(center, cam_pos))
        x_cam = v_norm(v_cross((0.0, 1.0, 0.0), z_cam))
        y_cam = v_norm(v_cross(z_cam, x_cam))

        # Lighting relative to view: warm golden key light (front-top-right), cool sky fill, rim
        key_dir = v_norm(v_add(v_add(v_mul(x_cam, 0.62), v_mul(y_cam, 0.72)), v_mul(z_cam, -0.58)))
        fill_dir = v_norm(v_add(v_add(v_mul(x_cam, -0.75), v_mul(y_cam, 0.45)), v_mul(z_cam, -0.30)))
        rim_dir = v_norm(v_add(v_mul(y_cam, 0.35), v_mul(z_cam, 0.92)))

        # First rasterize a subtle grounded earth pedestal disc at Y = 0.0 with soft shadow
        # (Skip for hanging ceiling props / glacier ice slabs so their full underside stays clearly visible!)
        if not is_subsurface_or_hanging:
            disc_r = max(0.88, span_xz * 0.96)
            for py in range(int(H * 0.50), H):
                ndc_y = (H * 0.52 - py) / fov_f
                for lx in range(VP_W):
                    ndc_x = (lx - VP_W * 0.5) / fov_f
                    ray_d = v_norm(v_add(z_cam, v_add(v_mul(x_cam, ndc_x), v_mul(y_cam, ndc_y))))
                    if ray_d[1] < -1e-4:
                        t_hit = -cam_pos[1] / ray_d[1]
                        if 0.1 < t_hit < 40.0:
                            hx = cam_pos[0] + ray_d[0] * t_hit
                            hz = cam_pos[2] + ray_d[2] * t_hit
                            dist_c = math.hypot(hx - center[0], hz - center[2])
                            if dist_c < disc_r:
                                cz = v_dot(v_sub((hx, 0.0, hz), cam_pos), z_cam)
                                zbuf[py * VP_W + lx] = cz
                                # Soft contact shadow under model + faint turf/earth tone
                                shadow = smoothstep(0.08, disc_r * 0.68, dist_c)
                                edge_fade = 1.0 - smoothstep(disc_r * 0.72, disc_r, dist_c)
                                g_r = lerp(24.0, 56.0, shadow)
                                g_g = lerp(28.0, 62.0, shadow)
                                g_b = lerp(30.0, 54.0, shadow)
                                o = (py * W + vp_x0 + lx) * 4
                                buf[o] = int(lerp(buf[o], g_r, edge_fade * 0.88))
                                buf[o + 1] = int(lerp(buf[o + 1], g_g, edge_fade * 0.88))
                                buf[o + 2] = int(lerp(buf[o + 2], g_b, edge_fade * 0.88))

        # Rasterize every mesh triangle using EXACT Unity LH backface culling!
        cx_scr = VP_W * 0.5
        cy_scr = H * 0.52

        for (p0, p1, p2, uv0, uv1, uv2, n0, n1, n2, tang, bitang) in tri_data:
            # Project vertices into camera space
            d0 = v_sub(p0, cam_pos)
            d1 = v_sub(p1, cam_pos)
            d2 = v_sub(p2, cam_pos)
            z0 = v_dot(d0, z_cam)
            z1 = v_dot(d1, z_cam)
            z2 = v_dot(d2, z_cam)
            if z0 <= 0.05 or z1 <= 0.05 or z2 <= 0.05:
                continue

            iz0 = 1.0 / z0
            iz1 = 1.0 / z1
            iz2 = 1.0 / z2

            sx0 = v_dot(d0, x_cam) * iz0 * fov_f + cx_scr
            sy0 = -v_dot(d0, y_cam) * iz0 * fov_f + cy_scr
            sx1 = v_dot(d1, x_cam) * iz1 * fov_f + cx_scr
            sy1 = -v_dot(d1, y_cam) * iz1 * fov_f + cy_scr
            sx2 = v_dot(d2, x_cam) * iz2 * fov_f + cx_scr
            sy2 = -v_dot(d2, y_cam) * iz2 * fov_f + cy_scr

            # Unity LH front-face check (clockwise in screen space => area2 > 0)
            area2 = (sx1 - sx0) * (sy2 - sy0) - (sy1 - sy0) * (sx2 - sx0)
            if area2 <= 1e-4:
                continue
            inv_area = 1.0 / area2

            min_x = max(0, int(math.floor(min(sx0, sx1, sx2))))
            max_x = min(VP_W - 1, int(math.ceil(max(sx0, sx1, sx2))))
            min_y = max(0, int(math.floor(min(sy0, sy1, sy2))))
            max_y = min(H - 1, int(math.ceil(max(sy0, sy1, sy2))))
            if min_x > max_x or min_y > max_y:
                continue

            # Perspective-correct UV attributes
            u0z, v0z = uv0[0] * iz0, uv0[1] * iz0
            u1z, v1z = uv1[0] * iz1, uv1[1] * iz1
            u2z, v2z = uv2[0] * iz2, uv2[1] * iz2

            # View direction at triangle centroid for subtle rim & specular
            tri_c = ((p0[0] + p1[0] + p2[0]) / 3.0, (p0[1] + p1[1] + p2[1]) / 3.0, (p0[2] + p1[2] + p2[2]) / 3.0)
            view_dir = v_norm(v_sub(cam_pos, tri_c))
            half_key = v_norm(v_add(key_dir, view_dir))

            for py in range(min_y, max_y + 1):
                fy = py + 0.5
                row_z = py * VP_W
                row_b = py * W
                for px in range(min_x, max_x + 1):
                    fx = px + 0.5
                    w0 = ((sx1 - fx) * (sy2 - fy) - (sy1 - fy) * (sx2 - fx)) * inv_area
                    if w0 < -1e-4:
                        continue
                    w1 = ((sx2 - fx) * (sy0 - fy) - (sy2 - fy) * (sx0 - fx)) * inv_area
                    if w1 < -1e-4:
                        continue
                    w2 = 1.0 - w0 - w1
                    if w2 < -1e-4:
                        continue

                    inv_z = w0 * iz0 + w1 * iz1 + w2 * iz2
                    z_cur = 1.0 / inv_z
                    zi = row_z + px
                    if z_cur >= zbuf[zi]:
                        continue
                    zbuf[zi] = z_cur

                    # Perspective-correct UV sampling (Point filter, matching Valheim!)
                    u = (w0 * u0z + w1 * u1z + w2 * u2z) * z_cur
                    v = (w0 * v0z + w1 * v1z + w2 * v2z) * z_cur
                    tx = int(clamp(u * (TS - 1), 0, TS - 1))
                    ty = int(clamp((1.0 - v) * (TS - 1), 0, TS - 1))
                    to = (ty * TS + tx) * 4

                    ar = albedo_buf[to] / 255.0
                    ag = albedo_buf[to + 1] / 255.0
                    ab = albedo_buf[to + 2] / 255.0

                    # Unpack Unity Desktop DXT5nm normal (A=nx, G=ny)
                    tnx = (normal_buf[to + 3] / 255.0) * 2.0 - 1.0
                    tny = (normal_buf[to + 1] / 255.0) * 2.0 - 1.0
                    tnz = math.sqrt(max(0.0, 1.0 - tnx * tnx - tny * tny))

                    # Interpolated vertex normal + tangent-space perturbation
                    vnx = w0 * n0[0] + w1 * n1[0] + w2 * n2[0]
                    vny = w0 * n0[1] + w1 * n1[1] + w2 * n2[1]
                    vnz = w0 * n0[2] + w1 * n1[2] + w2 * n2[2]
                    wn = v_norm((
                        tang[0] * tnx + bitang[0] * tny + vnx * tnz,
                        tang[1] * tnx + bitang[1] * tny + vny * tnz,
                        tang[2] * tnx + bitang[2] * tny + vnz * tnz,
                    ))

                    # Warm Valheim key + cool sky fill + hemisphere ambient + subtle rim & spec
                    nd_k = max(0.0, v_dot(wn, key_dir))
                    nd_f = max(0.0, v_dot(wn, fill_dir))
                    nd_r = max(0.0, v_dot(wn, rim_dir))
                    hemi = wn[1] * 0.5 + 0.5
                    spec = max(0.0, v_dot(wn, half_key)) ** 18 * 0.24

                    lr = 0.20 + 0.16 * hemi + nd_k * 1.12 + nd_f * 0.24 + nd_r * 0.18
                    lg = 0.22 + 0.20 * hemi + nd_k * 0.98 + nd_f * 0.32 + nd_r * 0.22
                    lb = 0.24 + 0.28 * hemi + nd_k * 0.80 + nd_f * 0.44 + nd_r * 0.28

                    er = emis_buf[to] / 255.0
                    eg = emis_buf[to + 1] / 255.0
                    eb = emis_buf[to + 2] / 255.0

                    cr = ar * lr + spec * 1.05 + er * 1.35
                    cg = ag * lg + spec * 0.96 + eg * 1.35
                    cb = ab * lb + spec * 0.85 + eb * 1.35

                    # Filmic soft highlight roll-off
                    cr = cr / (1.0 + cr * 0.22) * 1.18
                    cg = cg / (1.0 + cg * 0.22) * 1.18
                    cb = cb / (1.0 + cb * 0.22) * 1.18

                    gx = vp_x0 + px
                    o = (row_b + gx) * 4
                    buf[o] = int(clamp(cr * 255.0, 0, 255))
                    buf[o + 1] = int(clamp(cg * 255.0, 0, 255))
                    buf[o + 2] = int(clamp(cb * 255.0, 0, 255))
                    buf[o + 3] = 255

                    if er + eg + eb > 0.05:
                        eo = (row_b + gx) * 3
                        emis_mask[eo] = er
                        emis_mask[eo + 1] = eg
                        emis_mask[eo + 2] = eb

    # 2. Lightweight 2D Additive Emissive Bloom Pass (makes glowing Elder Futhark runes pop!)
    for y in range(2, H - 2):
        row = y * W
        for x in range(2, W - 2):
            eo = (row + x) * 3
            er = emis_mask[eo]
            eg = emis_mask[eo + 1]
            eb = emis_mask[eo + 2]
            if er + eg + eb > 0.08:
                for dy in (-2, -1, 0, 1, 2):
                    ny = y + dy
                    nrow = ny * W
                    for dx in (-2, -1, 0, 1, 2):
                        if dx == 0 and dy == 0:
                            continue
                        d2 = dx * dx + dy * dy
                        if d2 > 5:
                            continue
                        wt = 0.22 / (1.0 + d2 * 0.85)
                        o = (nrow + x + dx) * 4
                        buf[o] = min(255, int(buf[o] + er * 255.0 * wt))
                        buf[o + 1] = min(255, int(buf[o + 1] + eg * 255.0 * wt))
                        buf[o + 2] = min(255, int(buf[o + 2] + eb * 255.0 * wt))

    # 3. Crisp HUD Labels
    height_m = bmax[1] - bmin[1]
    draw_text(buf, W, H, 10, 10, f"{mesh.name}  |  {len(mesh.tris)} TRIS  |  H:{height_m:.2f}M", (245, 224, 178))
    draw_text(buf, W, H, 10, H - 18, "FRONT 3/4 VIEW", (196, 212, 226))
    draw_text(buf, W, H, VP_W + 10, H - 18, "SIDE / REAR 3/4 VIEW", (196, 212, 226))

    write_png_rgba(out_path, W, H, buf)


# =============================================================================
# 4 Circular Hammered-Bronze Painted Norse Trial Crest Icons (128x128 RGBA8, 2x SSAA)
# =============================================================================

def _shade_bronze_medallion_ring(nx, ny, r, ang, seed):
    """Return (r, g, b) for the circular hammered-bronze knotwork medallion border (0.73 <= r <= 0.985)."""
    # Directional top-left studio light across metallic bronze ring
    light = clamp01(0.58 - nx * 0.36 - ny * 0.42)
    hammer = fbm2(nx * 14.0 + 20.0, ny * 14.0 + 20.0, seed + 17, 2)

    if r > 0.945:
        # Dark outer hammered iron-bronze lip
        t = (0.985 - r) / 0.040
        shade = (0.28 + 0.55 * clamp01(t)) * (0.65 + 0.55 * light)
        return (124.0 * shade, 84.0 * shade, 36.0 * shade)
    if r < 0.775:
        # Recessed dark bronze inner shadow bezel framing the painted crest
        t = (r - 0.730) / 0.045
        shade = (0.26 + 0.62 * clamp01(t)) * (0.65 + 0.45 * light)
        return (138.0 * shade, 96.0 * shade, 42.0 * shade)

    # Woven Celtic knotwork braid inside r in [0.775, 0.945]
    rm = (r - 0.860) / 0.085  # [-1, 1] across ring width
    phase = ang * 10.0
    s1 = abs(rm - 0.48 * math.sin(phase))
    s2 = abs(rm + 0.48 * math.sin(phase))
    strand = min(s1, s2)
    rail = min(abs(rm - 0.82), abs(rm + 0.82))

    # 8 raised forged bronze rivets around the medallion ring
    riv_d = 9.0
    for k in range(8):
        ra = k * math.pi * 0.25
        rx, ry = math.cos(ra) * 0.86, math.sin(ra) * 0.86
        d_r = math.hypot(nx - rx, ny - ry)
        if d_r < riv_d:
            riv_d = d_r

    if riv_d < 0.044:
        dome = math.sqrt(max(0.0, 1.0 - (riv_d / 0.044) ** 2))
        s = (0.55 + 0.65 * dome) * (0.72 + 0.48 * light)
        return (min(255.0, 218.0 * s), min(255.0, 168.0 * s), min(255.0, 82.0 * s))
    if riv_d < 0.056:
        return (44.0, 28.0, 14.0)

    if rail < 0.14:
        prof = math.sqrt(max(0.0, 1.0 - (rail / 0.14) ** 2))
        t = clamp01(0.45 + 0.45 * prof + (hammer - 0.5) * 0.2) * (0.68 + 0.52 * light)
        return (206.0 * t, 152.0 * t, 68.0 * t)
    if strand < 0.26:
        prof = math.sqrt(max(0.0, 1.0 - (strand / 0.26) ** 2))
        # Over-under plunge at braid crossings
        dip = 0.72 + 0.28 * abs(math.sin(phase))
        t = clamp01((0.40 + 0.52 * prof) * dip + (hammer - 0.5) * 0.18) * (0.68 + 0.54 * light)
        return (222.0 * t, 164.0 * t, 74.0 * t)

    # Recessed dark bronze knotwork background cavity
    cav = (0.48 + 0.30 * hammer) * (0.70 + 0.40 * light)
    return (88.0 * cav, 58.0 * cav, 26.0 * cav)


def _sample_crest_prophunt(nx, ny, r, seed):
    """Dark-oak iron-hooped Viking barrel mimic with two glowing golden eyes on forest-emerald backdrop."""
    # Deep forest-emerald radial backdrop with subtle mist
    mist = fbm2(nx * 5.0 + 10.0, ny * 5.0 + 10.0, seed + 5, 2)
    bg_t = clamp01(1.0 - r * 1.15)
    col_r = lerp(10.0, 26.0, bg_t) + mist * 8.0
    col_g = lerp(34.0, 92.0, bg_t) + mist * 18.0
    col_b = lerp(24.0, 58.0, bg_t) + mist * 10.0

    # Curved barrel mimic silhouette
    bulge = 1.0 - 0.26 * (ny / 0.52) ** 2
    half_w = 0.41 * max(0.0, bulge)
    in_barrel = (abs(ny) < 0.50) and (abs(nx) < half_w)

    if in_barrel:
        # Subtle dark drop shadow outline
        edge_x = half_w - abs(nx)
        edge_y = 0.50 - abs(ny)
        cyl = math.sqrt(max(0.0, 1.0 - (nx / max(0.01, half_w)) ** 2))
        light = 0.36 + 0.64 * cyl * (0.85 - nx * 0.45)

        # Dark-oak vertical staves
        stave_u = (nx / max(0.05, half_w)) * 3.0
        stave_f = abs((stave_u + 3.0) % 1.0 - 0.5)
        seam = smoothstep(0.42, 0.50, stave_f)
        grain = fbm2(nx * 24.0 + 4.0, ny * 6.0 + 4.0, seed + 23, 2)
        oak_r = lerp(42.0, 146.0, clamp01((0.45 + 0.45 * grain) * light)) * (1.0 - seam * 0.58)
        oak_g = lerp(24.0, 94.0, clamp01((0.45 + 0.45 * grain) * light)) * (1.0 - seam * 0.58)
        oak_b = lerp(14.0, 54.0, clamp01((0.45 + 0.45 * grain) * light)) * (1.0 - seam * 0.58)
        col_r, col_g, col_b = oak_r, oak_g, oak_b

        # Two riveted dark wrought-iron barrel hoops
        if (-0.33 < ny < -0.22) or (0.21 < ny < 0.32):
            hc = -0.275 if ny < 0 else 0.265
            hb = 1.0 - abs(ny - hc) / 0.055
            ir = (0.45 + 0.45 * hb) * light
            col_r, col_g, col_b = 78.0 * ir, 84.0 * ir, 94.0 * ir
            # Rivets along iron hoop
            for rx_off in (-0.26, -0.09, 0.09, 0.26):
                if math.hypot(nx - rx_off, ny - hc) < 0.028:
                    col_r, col_g, col_b = 172.0 * light, 178.0 * light, 190.0 * light

        # Shadowed mimic eye-slit opening across upper-mid barrel (-0.15 < ny < 0.05)
        slit_h = 0.088 * math.sqrt(max(0.0, 1.0 - (nx / 0.31) ** 2)) if abs(nx) < 0.31 else 0.0
        if abs(ny + 0.04) < slit_h:
            col_r, col_g, col_b = 14.0, 10.0, 10.0
            # Two glowing golden mimic eyes peeking menacingly out!
            for ex in (-0.125, 0.125):
                dx = (nx - ex) / 0.075
                dy = (ny + 0.04) / 0.048
                ed = math.hypot(dx, dy)
                if ed < 1.0:
                    # Sharp mischievous vertical cat-slit pupil
                    pupil = smoothstep(0.14, 0.30, abs(dx))
                    glow = (1.0 - ed * 0.55) * (0.22 + 0.78 * pupil)
                    col_r = lerp(28.0, 255.0, glow)
                    col_g = lerp(18.0, 214.0, glow)
                    col_b = lerp(6.0, 52.0, glow * 0.85)
        # Subtle warm golden spill around eyes
        for ex in (-0.125, 0.125):
            gd = math.hypot(nx - ex, (ny + 0.04) * 1.4)
            if gd < 0.17:
                gt = (1.0 - gd / 0.17) ** 2 * 0.42
                col_r = min(255.0, col_r + 255.0 * gt)
                col_g = min(255.0, col_g + 185.0 * gt)
                col_b = min(255.0, col_b + 30.0 * gt)

        if min(edge_x, edge_y) < 0.018:
            col_r *= 0.45
            col_g *= 0.45
            col_b *= 0.45

    return col_r, col_g, col_b


def _sample_crest_ttt(nx, ny, r, seed):
    """Crossed silver Viking daggers over a dark raven silhouette & glowing crimson rune drop on twilight-indigo."""
    # Deep twilight-indigo backdrop with eerie lunar sheen
    bg_t = clamp01(1.0 - math.hypot(nx, ny + 0.12) * 1.1)
    n_bg = fbm2(nx * 5.0 + 30.0, ny * 5.0 + 30.0, seed + 7, 2)
    col_r = lerp(14.0, 38.0, bg_t) + n_bg * 10.0
    col_g = lerp(14.0, 34.0, bg_t) + n_bg * 10.0
    col_b = lerp(34.0, 92.0, bg_t) + n_bg * 16.0

    # 1. Dark Odin Raven silhouette with spread arched wings in background
    ax = abs(nx)
    wing_top = -0.34 + 0.32 * (ax / 0.62) ** 1.4 - 0.14 * math.sin(ax * 5.2)
    wing_bot = 0.06 + 0.16 * (ax / 0.62) - 0.06 * math.sin(ax * 18.0)  # scalloped primary feathers
    in_wing = (ax < 0.62) and (wing_top < ny < wing_bot)
    in_body = math.hypot(nx / 0.13, (ny + 0.02) / 0.28) < 1.0
    in_head = math.hypot((nx - 0.01) / 0.085, (ny + 0.30) / 0.095) < 1.0
    # Hooked raven beak pointing right (+X)
    in_beak = (0.06 < nx < 0.19) and (-0.33 + (nx - 0.06) * 0.18 < ny < -0.25 - (nx - 0.06) * 0.32)
    if in_wing or in_body or in_head or in_beak:
        sh = 0.72 + 0.35 * (1.0 - ax) + 0.15 * math.sin(ax * 22.0)
        col_r, col_g, col_b = 18.0 * sh, 20.0 * sh, 32.0 * sh
        # Tiny glint eye on raven head
        if math.hypot(nx - 0.035, ny + 0.31) < 0.018:
            col_r, col_g, col_b = 240.0, 62.0, 62.0

    # 2. Crossed Silver Viking Daggers (symmetric X-cross: tips UP-LEFT & UP-RIGHT, hilts BOTTOM-RIGHT & BOTTOM-LEFT!)
    ca, sa = math.cos(math.radians(42.0)), math.sin(math.radians(42.0))
    for sign in (-1.0, 1.0):
        # Mirror nx for the second dagger so both tips point upward cleanly!
        mx = nx * sign
        u = mx * ca + ny * sa
        v = -mx * sa + ny * ca
        # Double-edged silver blade: u in [-0.52, +0.16]
        if -0.54 < u < 0.16:
            t_b = (u + 0.54) / 0.70  # 0 at tip, 1 at guard
            bw = 0.062 * smoothstep(0.0, 0.22, t_b) * (1.0 - 0.15 * t_b)
            if abs(v) < bw:
                # Faceted center ridge bevel (bright silver left, cool steel right)
                bevel = 1.0 if v < 0 else 0.70
                sheen = 0.78 + 0.22 * (1.0 - abs(v) / max(0.005, bw))
                col_r = 224.0 * bevel * sheen
                col_g = 232.0 * bevel * sheen
                col_b = 246.0 * bevel * sheen
        # Hammered-bronze crossguard at u in [0.14, 0.22]
        if 0.14 < u < 0.22 and abs(v) < 0.145:
            gt = 1.0 - abs(u - 0.18) / 0.04
            col_r, col_g, col_b = 198.0 * (0.6 + 0.4 * gt), 146.0 * (0.6 + 0.4 * gt), 62.0 * (0.6 + 0.4 * gt)
        # Dark leather wrapped hilt: u in [0.22, 0.42]
        if 0.22 <= u < 0.42 and abs(v) < 0.036:
            wrap = 0.78 + 0.22 * math.sin(u * 95.0)
            col_r, col_g, col_b = 96.0 * wrap, 52.0 * wrap, 28.0 * wrap
        # Bronze pommel cap at u in [0.42, 0.50]
        if math.hypot((u - 0.45) / 0.055, v / 0.062) < 1.0:
            col_r, col_g, col_b = 204.0, 152.0, 68.0

    # 3. Glowing Crimson Rune Drop centered below the crossed blades (0, +0.38)
    dy = ny - 0.36
    # Teardrop equation: sharp point at top (dy = -0.18), plump round drop at bottom (dy = +0.16)
    if -0.18 < dy < 0.18:
        dt = (dy + 0.18) / 0.36  # 0 top tip -> 1 bottom
        drop_w = 0.135 * math.sin(dt * math.pi) * (0.42 + 0.88 * dt)
        if abs(nx) < drop_w:
            core = 1.0 - abs(nx) / max(0.01, drop_w)
            col_r = lerp(168.0, 255.0, core)
            col_g = lerp(16.0, 74.0, core ** 1.6)
            col_b = lerp(22.0, 62.0, core ** 1.6)
            # Crisp glowing inner rune vertical slash (Thurisaz-inspired)
            if abs(nx) < 0.018 and -0.06 < dy < 0.10:
                col_r, col_g, col_b = 255.0, 224.0, 196.0
    # Soft crimson aura around rune drop
    dd = math.hypot(nx, ny - 0.38)
    if dd < 0.28:
        gl = (1.0 - dd / 0.28) ** 2 * 0.48
        col_r = min(255.0, col_r + 255.0 * gl)
        col_g = min(255.0, col_g + 28.0 * gl)
        col_b = min(255.0, col_b + 34.0 * gl)

    return col_r, col_g, col_b


def _sample_crest_flood(nx, ny, r, seed):
    """Dragon-prow Viking longship with red-and-white striped sail cresting turquoise ocean waves on fjord sky."""
    # Fjord twilight sky backdrop
    sky_t = clamp01((ny + 0.72) / 1.05)
    col_r = lerp(38.0, 124.0, sky_t)
    col_g = lerp(74.0, 168.0, sky_t)
    col_b = lerp(118.0, 196.0, sky_t)

    # Distant fjord mountain silhouettes on horizon
    mtn_y = 0.06 - 0.14 * abs(math.sin(nx * 3.8 + 0.7)) - 0.06 * abs(math.cos(nx * 7.2))
    if ny > mtn_y and ny < 0.26:
        col_r, col_g, col_b = 44.0, 66.0, 88.0

    # 1. Mast & Yardarm + Billowing Red-and-White Vertical-Striped Viking Square Sail
    if abs(nx + 0.02) < 0.022 and -0.52 < ny < 0.18:
        col_r, col_g, col_b = 76.0, 48.0, 26.0
    if abs(ny + 0.46) < 0.022 and -0.34 < nx < 0.30:
        col_r, col_g, col_b = 88.0, 56.0, 30.0

    # Billowing curved square sail (nx in [-0.30, +0.28], ny in [-0.45, +0.06])
    billow_x = 0.06 * math.sin(clamp01((ny + 0.45) / 0.51) * math.pi)
    sx_lo = -0.30 + billow_x * 0.4
    sx_hi = 0.26 + billow_x
    if -0.45 < ny < 0.06 and sx_lo < nx < sx_hi:
        u = (nx - sx_lo) / max(0.01, sx_hi - sx_lo)
        stripe = int(u * 7.0) % 2
        shade = 0.76 + 0.28 * math.sin(u * math.pi)
        if stripe == 0:
            col_r, col_g, col_b = 196.0 * shade, 36.0 * shade, 32.0 * shade
        else:
            col_r, col_g, col_b = 236.0 * shade, 226.0 * shade, 202.0 * shade

    # 2. Viking Longship Clinker Hull + Sweeping Dragon-Prow (right) & Curled Tail (left)
    hull_top = 0.10 + 0.08 * (1.0 - (nx / 0.46) ** 2)
    hull_bot = 0.30 - 0.08 * (nx / 0.48) ** 2
    in_hull = (abs(nx) < 0.45) and (hull_top < ny < hull_bot)
    # Dragon-prow neck curving proudly up on right (+X)
    prow_d = dist_point_to_seg(nx, ny, 0.40, 0.16, 0.50, -0.10)
    in_prow = (prow_d < 0.048) or (math.hypot((nx - 0.51) / 0.09, (ny + 0.12) / 0.055) < 1.0)
    # Curled tail sternpost on left (-X)
    tail_d = dist_point_to_seg(nx, ny, -0.40, 0.16, -0.49, -0.02)
    in_tail = tail_d < 0.040

    if in_hull or in_prow or in_tail:
        plank = 0.80 + 0.20 * math.sin(ny * 65.0)
        col_r, col_g, col_b = 104.0 * plank, 64.0 * plank, 36.0 * plank
        if math.hypot(nx - 0.515, ny + 0.13) < 0.018:
            col_r, col_g, col_b = 255.0, 192.0, 44.0

    # 4 Painted tiny shields along the longship gunwale
    for si, sh_x in enumerate((-0.24, -0.08, 0.08, 0.24)):
        sd = math.hypot(nx - sh_x, ny - 0.16)
        if sd < 0.052:
            if sd < 0.018:
                col_r, col_g, col_b = 196.0, 154.0, 72.0
            elif si % 2 == 0:
                col_r, col_g, col_b = 188.0, 42.0, 36.0
            else:
                col_r, col_g, col_b = 224.0, 212.0, 180.0

    # 3. Layered Turquoise Ocean Waves with White Sea-Foam Crests (ny > 0.20)
    w1 = 0.24 + 0.055 * math.sin(nx * 9.5 + 0.8)
    w2 = 0.40 + 0.055 * math.sin(nx * 10.5 - 1.1)
    if ny > w1:
        depth = clamp01((ny - w1) / 0.48)
        col_r = lerp(24.0, 12.0, depth)
        col_g = lerp(164.0, 82.0, depth)
        col_b = lerp(182.0, 122.0, depth)
        if ny - w1 < 0.036:
            col_r, col_g, col_b = 226.0, 248.0, 252.0
    if ny > w2:
        depth2 = clamp01((ny - w2) / 0.36)
        col_r = lerp(18.0, 10.0, depth2)
        col_g = lerp(136.0, 62.0, depth2)
        col_b = lerp(166.0, 104.0, depth2)
        if ny - w2 < 0.032:
            col_r, col_g, col_b = 212.0, 242.0, 248.0

    return col_r, col_g, col_b


def _sample_crest_deathrun(nx, ny, r, seed):
    """Swinging spiked iron morningstar flail & painted round wooden Viking shield on fiery obsidian-amber backdrop."""
    # Fiery obsidian-amber backdrop
    fire_t = clamp01(1.0 - math.hypot(nx - 0.06, ny + 0.06) * 1.15)
    n_f = fbm2(nx * 6.0 + 40.0, ny * 6.0 + 40.0, seed + 13, 2)
    col_r = lerp(22.0, 208.0, fire_t ** 1.2) + n_f * 24.0
    col_g = lerp(14.0, 88.0, fire_t ** 1.6) + n_f * 14.0
    col_b = lerp(14.0, 22.0, fire_t ** 2.0)

    # 1. Painted Round Wooden Viking Shield (offset lower-left: cx=-0.12, cy=0.16, R=0.40)
    scx, scy, srad = -0.12, 0.16, 0.40
    sd = math.hypot(nx - scx, ny - scy)
    if sd < srad:
        sang = math.atan2(ny - scy, nx - scx)
        if sd < srad * 0.25:
            # Raised bright iron shield boss
            dome = math.sqrt(max(0.0, 1.0 - (sd / (srad * 0.25)) ** 2))
            s = 0.50 + 0.55 * dome
            col_r, col_g, col_b = 178.0 * s, 184.0 * s, 196.0 * s
        elif sd > srad * 0.85:
            # Riveted dark-iron shield rim
            col_r, col_g, col_b = 76.0, 80.0, 90.0
        else:
            # Quartered crimson & warm-ivory wooden planks
            sec = int(math.floor((sang + math.pi) / (math.pi * 0.5))) % 2
            plank = 0.84 + 0.16 * math.sin((nx - scx) * 52.0)
            if sec == 0:
                col_r, col_g, col_b = 186.0 * plank, 36.0 * plank, 30.0 * plank
            else:
                col_r, col_g, col_b = 216.0 * plank, 196.0 * plank, 158.0 * plank

    # 2. Swinging Spiked Iron Morningstar Flail!
    # Oak flail handle at upper-left (-0.50, -0.22) -> (-0.16, -0.44)
    hd = dist_point_to_seg(nx, ny, -0.50, -0.22, -0.16, -0.44)
    if hd < 0.044:
        ht = 1.0 - hd / 0.044
        col_r, col_g, col_b = 128.0 * (0.55 + 0.45 * ht), 80.0 * (0.55 + 0.45 * ht), 44.0 * (0.55 + 0.45 * ht)

    # Curving forged-iron chain sweeping from handle tip (-0.16, -0.44) -> (0.08, -0.40) -> ball (0.28, -0.06)
    chain_pts = [(-0.16, -0.44), (-0.02, -0.44), (0.12, -0.34), (0.22, -0.20), (0.28, -0.06)]
    for ci in range(len(chain_pts) - 1):
        cd = dist_point_to_seg(nx, ny, chain_pts[ci][0], chain_pts[ci][1], chain_pts[ci + 1][0], chain_pts[ci + 1][1])
        if cd < 0.028:
            col_r, col_g, col_b = 134.0, 140.0, 152.0

    # Massive Spiked Forged-Iron Morningstar Ball at (0.28, -0.06), R=0.17 + 8 radial spikes!
    bx, by, brad = 0.28, -0.06, 0.17
    bd = math.hypot(nx - bx, ny - by)
    bang = math.atan2(ny - by, nx - bx)
    # Check 8 sharp radial iron spikes protruding from the ball
    spike_hit = False
    for k in range(8):
        sa = k * math.pi * 0.25 + 0.20
        sx0, sy0 = bx + math.cos(sa) * (brad * 0.85), by + math.sin(sa) * (brad * 0.85)
        sx1, sy1 = bx + math.cos(sa) * (brad + 0.145), by + math.sin(sa) * (brad + 0.145)
        # Tapered spike cone check
        vx, vy = sx1 - sx0, sy1 - sy0
        seg_l2 = vx * vx + vy * vy
        t_proj = clamp01(((nx - sx0) * vx + (ny - sy0) * vy) / seg_l2)
        px, py = sx0 + vx * t_proj, sy0 + vy * t_proj
        sw = 0.044 * (1.0 - t_proj)
        if math.hypot(nx - px, ny - py) < sw:
            spike_hit = True
            col_r = lerp(110.0, 232.0, t_proj)
            col_g = lerp(116.0, 224.0, t_proj)
            col_b = lerp(128.0, 212.0, t_proj)
            break

    if bd < brad:
        dome = math.sqrt(max(0.0, 1.0 - (bd / brad) ** 2))
        lit = clamp01(0.32 + 0.68 * dome - (nx - bx) * 1.4 - (ny - by) * 1.6)
        # Fiery amber rim highlight on bottom-left edge
        rim = smoothstep(0.65, 1.0, bd / brad) * 0.45
        col_r = clamp(44.0 + 132.0 * lit + 195.0 * rim, 0, 255)
        col_g = clamp(48.0 + 136.0 * lit + 86.0 * rim, 0, 255)
        col_b = clamp(56.0 + 146.0 * lit + 18.0 * rim, 0, 255)
    elif spike_hit:
        pass

    return col_r, col_g, col_b


UI_CREST_SPECS = [
    ("crest_prophunt", _sample_crest_prophunt, 2101),
    ("crest_ttt", _sample_crest_ttt, 2202),
    ("crest_flood", _sample_crest_flood, 2303),
    ("crest_deathrun", _sample_crest_deathrun, 2404),
]


def render_ui_crest_png(crest_id, sampler_fn, seed, out_path, out_size=128):
    """Render a crisp 128x128 RGBA8 circular hammered-bronze medallion icon using 2x2 SSAA."""
    ss = 2
    hi_size = out_size * ss
    hi_rgba = bytearray(hi_size * hi_size * 4)
    half = (hi_size - 1) * 0.5

    for y in range(hi_size):
        ny = (y - half) / half
        row_off = y * hi_size * 4
        for x in range(hi_size):
            nx = (x - half) / half
            r = math.hypot(nx, ny)
            o = row_off + x * 4
            if r > 0.985:
                hi_rgba[o] = 0
                hi_rgba[o + 1] = 0
                hi_rgba[o + 2] = 0
                hi_rgba[o + 3] = 0
                continue
            if r >= 0.730:
                ang = math.atan2(ny, nx)
                cr, cg, cb = _shade_bronze_medallion_ring(nx, ny, r, ang, seed)
            else:
                cr, cg, cb = sampler_fn(nx, ny, r, seed)
            hi_rgba[o] = int(clamp(round(cr), 0, 255))
            hi_rgba[o + 1] = int(clamp(round(cg), 0, 255))
            hi_rgba[o + 2] = int(clamp(round(cb), 0, 255))
            hi_rgba[o + 3] = 255

    # Clean 2x2 box-filter SSAA downsample with premultiplied alpha weighting
    out_buf = bytearray(out_size * out_size * 4)
    for y in range(out_size):
        for x in range(out_size):
            sr = sg = sb = sa = 0
            for dy in range(ss):
                hy = y * ss + dy
                for dx in range(ss):
                    hx = x * ss + dx
                    ho = (hy * hi_size + hx) * 4
                    a = hi_rgba[ho + 3]
                    sa += a
                    sr += hi_rgba[ho] * a
                    sg += hi_rgba[ho + 1] * a
                    sb += hi_rgba[ho + 2] * a
            o = (y * out_size + x) * 4
            if sa == 0:
                out_buf[o] = out_buf[o + 1] = out_buf[o + 2] = out_buf[o + 3] = 0
            else:
                out_buf[o] = int(clamp(round(sr / sa), 0, 255))
                out_buf[o + 1] = int(clamp(round(sg / sa), 0, 255))
                out_buf[o + 2] = int(clamp(round(sb / sa), 0, 255))
                out_buf[o + 3] = int(clamp(round(sa / (ss * ss)), 0, 255))

    write_png_rgba(out_path, out_size, out_size, out_buf)
    return {
        "id": crest_id,
        "size": [out_size, out_size],
        "file": str(Path(out_path).relative_to(REPO_ROOT)),
    }


# =============================================================================
# Main Generation Pipeline (All 18 Custom 3D Models + 4 Circular UI Crests)
# =============================================================================

# Tuple format: (model_id, builder_fn, (min_tris, max_tris), requires_emission)
MODEL_BUILDERS = [
    ("midgard_gather_totem", build_midgard_gather_totem, (1000, 2200), True),
    ("flood_dragon_prow", build_flood_dragon_prow, (800, 1800), True),
    ("ttt_blood_oath_stone", build_ttt_blood_oath_stone, (600, 1400), True),
    ("deathrun_loki_pedestal", build_deathrun_loki_pedestal, (600, 1400), True),
    ("deathrun_frost_obelisk", build_deathrun_frost_obelisk, (500, 1200), True),
    ("ttt_iron_torch_brazier", build_ttt_iron_torch_brazier, (550, 850), True),
    ("ttt_traitor_rune_bomb", build_ttt_traitor_rune_bomb, (500, 850), True),
    ("ttt_detective_astrolabe", build_ttt_detective_astrolabe, (650, 1000), True),
    ("flood_viking_barge_hull", build_flood_viking_barge_hull, (1500, 2300), True),
    ("flood_viking_square_sail", build_flood_viking_square_sail, (500, 900), False),
    ("flood_deck_ballista", build_flood_deck_ballista, (800, 1300), False),
    ("flood_runic_ward_pylon", build_flood_runic_ward_pylon, (650, 1000), True),
    ("ph_iron_chandelier", build_ph_iron_chandelier, (800, 1300), True),
    ("ph_feast_table_set", build_ph_feast_table_set, (900, 1500), False),
    ("ph_mead_barrel_rack", build_ph_mead_barrel_rack, (750, 1200), False),
    ("deathrun_glacier_floe_tile", build_deathrun_glacier_floe_tile, (200, 420), False),
    ("deathrun_pendulum_axe_arch", build_deathrun_pendulum_axe_arch, (800, 1350), True),
    ("deathrun_siege_aegis_pyre", build_deathrun_siege_aegis_pyre, (850, 1400), True),
]


def _generate_single_model_task(args_tuple):
    idx, preview_out_dir_str = args_tuple
    model_id, builder_fn, (min_tris, max_tris), requires_emission = MODEL_BUILDERS[idx]
    preview_out_dir = Path(preview_out_dir_str)
    mt0 = time.time()

    mesh, atlas = builder_fn()
    verify_stats = mesh.verify()
    tri_count = verify_stats["triangles"]
    assert min_tris <= tri_count <= max_tris, (
        f"{model_id}: triangle count {tri_count} outside target budget [{min_tris}, {max_tris}]"
    )

    model_dir = MODELS_OUT_DIR / model_id
    model_dir.mkdir(parents=True, exist_ok=True)

    obj_path = model_dir / f"{model_id}.obj"
    albedo_path = model_dir / f"{model_id}_albedo.png"
    normal_path = model_dir / f"{model_id}_normal.png"
    emis_path = model_dir / f"{model_id}_emission.png"
    preview_path = preview_out_dir / f"preview_{model_id}.png"

    obj_stats = mesh.export_obj(obj_path)
    albedo_buf, normal_buf, emis_buf = atlas.build_rgba_buffers(normal_strength=4.2)

    write_png_rgba(albedo_path, TEX_SIZE, TEX_SIZE, albedo_buf)
    write_png_rgba(normal_path, TEX_SIZE, TEX_SIZE, normal_buf)
    write_png_rgba(emis_path, TEX_SIZE, TEX_SIZE, emis_buf)

    # Verify DXT5nm invariants (R=255, B=255 everywhere) & emission mask when expected
    emis_lit_px = 0
    for i in range(0, len(normal_buf), 4):
        assert normal_buf[i] == 255 and normal_buf[i + 2] == 255, f"{model_id}: invalid DXT5nm R/B channel"
        if emis_buf[i] > 0 or emis_buf[i + 1] > 0 or emis_buf[i + 2] > 0:
            emis_lit_px += 1
    if requires_emission:
        assert emis_lit_px > 40, f"{model_id}: emission mask appears empty ({emis_lit_px} px)"

    render_preview_png(mesh, albedo_buf, normal_buf, emis_buf, preview_path)

    dt = time.time() - mt0
    entry = {
        **obj_stats,
        "signed_volume_m3": verify_stats["signed_volume_m3"],
        "inverted_faces": verify_stats["inverted_faces"],
        "emissive_texels": emis_lit_px,
        "files": {
            "obj": str(obj_path.relative_to(REPO_ROOT)),
            "albedo": str(albedo_path.relative_to(REPO_ROOT)),
            "normal": str(normal_path.relative_to(REPO_ROOT)),
            "emission": str(emis_path.relative_to(REPO_ROOT)),
            "preview": str(preview_path),
        },
    }
    return model_id, entry, (min_tris, max_tris), dt


def _generate_single_crest_task(idx):
    crest_id, sampler_fn, seed = UI_CREST_SPECS[idx]
    ct0 = time.time()
    out_path = UI_CRESTS_OUT_DIR / f"{crest_id}.png"
    info = render_ui_crest_png(crest_id, sampler_fn, seed, out_path, out_size=128)
    return crest_id, info, time.time() - ct0


def main():
    parser = argparse.ArgumentParser(description="Generate Valheim custom 3D models, PBR textures, previews, and UI crests.")
    parser.add_argument(
        "--preview-dir",
        type=Path,
        default=DEFAULT_PREVIEW_OUT_DIR,
        help="Directory where 640x360 preview_<model_id>.png files are written.",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=min(8, os.cpu_count() or 4),
        help="Parallel worker processes (default: up to 8).",
    )
    args = parser.parse_args()
    preview_out_dir = args.preview_dir

    t0 = time.time()
    MODELS_OUT_DIR.mkdir(parents=True, exist_ok=True)
    preview_out_dir.mkdir(parents=True, exist_ok=True)
    UI_CRESTS_OUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest = {
        "generator": "scripts/generate-custom-models.py",
        "coordinate_system": "Unity Left-Handed (+X Right, +Y Up, +Z Front/Forward, meters, Y=0 ground)",
        "winding": "Clockwise viewed from outside in Unity LH space; algebraic cross(v1-v0, v2-v0) points outward along vn",
        "normal_encoding": "Unity Desktop DXT5nm (R=255, G=ny, B=255, A=nx)",
        "texture_size": TEX_SIZE,
        "models": {},
        "ui_crests": {},
    }

    model_tasks = [(i, str(preview_out_dir)) for i in range(len(MODEL_BUILDERS))]
    crest_tasks = list(range(len(UI_CREST_SPECS)))

    if args.jobs <= 1:
        model_results = [_generate_single_model_task(t) for t in model_tasks]
        crest_results = [_generate_single_crest_task(i) for i in crest_tasks]
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.jobs) as ex:
            model_futures = [ex.submit(_generate_single_model_task, t) for t in model_tasks]
            crest_futures = [ex.submit(_generate_single_crest_task, i) for i in crest_tasks]
            model_results = [f.result() for f in model_futures]
            crest_results = [f.result() for f in crest_futures]

    for model_id, entry, (min_tris, max_tris), dt in model_results:
        manifest["models"][model_id] = entry
        dims = entry["dimensions_m"]
        print(
            f"[OK] {model_id:27s} | tris={entry['triangles']:4d} (budget {min_tris:4d}-{max_tris:4d}) "
            f"| verts={entry['unique_vertices']:4d} | size={dims[0]:.2f}x{dims[1]:.2f}x{dims[2]:.2f}m "
            f"| vol={entry['signed_volume_m3']:.3f}m3 | emis_px={entry['emissive_texels']:5d} | {dt:.2f}s"
        )

    for crest_id, info, dt in crest_results:
        manifest["ui_crests"][crest_id] = info
        print(f"[OK] {crest_id:27s} | 128x128 RGBA8 circular bronze crest -> {info['file']} | {dt:.2f}s")

    manifest_path = MODELS_OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(
        f"\nGenerated all {len(model_results)} models ({len(model_results) * 3} PBR textures + {len(model_results)} previews) "
        f"+ {len(crest_results)} UI crests in {time.time() - t0:.2f}s"
    )
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
