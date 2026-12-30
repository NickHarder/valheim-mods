#!/usr/bin/env python3
"""
Generate all 6 cohesive 256x256 8-bit RGBA PNG Thunderstore crests for the
Valheim Party Mods Suite using pure Python 3 stdlib (zero third-party deps).

Renders each icon with 4x-SSAA (16 analytical SDF subsamples per output pixel,
equivalent to 1024x1024 -> 256x256 4x4 box downsampling) and writes:
  1. valheim-prop-hunt/packaging/icon.png
  2. valheim-ttt/packaging/icon.png
  3. valheim-flood/packaging/icon.png
  4. valheim-deathrun/packaging/icon.png
  5. valheim-party-hub/packaging/icon.png
  6. assets/icon-all-in-one.png
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import math
import os
import struct
import sys
import time
import zlib
from pathlib import Path
from typing import Callable, Dict, List, Tuple

SIZE = 256
SSAA = 4
Color = Tuple[float, float, float]


# ---------------------------------------------------------------------------
# Low-level math & analytical 2D SDF primitives
# ---------------------------------------------------------------------------

def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = (x - e0) / (e1 - e0)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix3(c0: Color, c1: Color, t: float) -> Color:
    return (
        c0[0] + (c1[0] - c0[0]) * t,
        c0[1] + (c1[1] - c0[1]) * t,
        c0[2] + (c1[2] - c0[2]) * t,
    )


def blend(dst: Color, src: Color, alpha: float) -> Color:
    if alpha <= 0.0:
        return dst
    if alpha >= 1.0:
        return src
    inv = 1.0 - alpha
    return (
        dst[0] * inv + src[0] * alpha,
        dst[1] * inv + src[1] * alpha,
        dst[2] * inv + src[2] * alpha,
    )


def add_glow(dst: Color, glow: Color, strength: float) -> Color:
    if strength <= 0.0:
        return dst
    return (
        min(1.0, dst[0] + glow[0] * strength),
        min(1.0, dst[1] + glow[1] * strength),
        min(1.0, dst[2] + glow[2] * strength),
    )


def cov(d: float, aa: float = 0.0045) -> float:
    """Crisp analytical anti-aliased coverage from signed distance."""
    v = 0.5 - d / aa
    if v <= 0.0:
        return 0.0
    if v >= 1.0:
        return 1.0
    return v


def smin(a: float, b: float, k: float) -> float:
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


def smax(a: float, b: float, k: float) -> float:
    h = max(k - abs(a - b), 0.0) / k
    return max(a, b) + h * h * k * 0.25


def sd_circle(x: float, y: float, cx: float, cy: float, r: float) -> float:
    return math.hypot(x - cx, y - cy) - r


def sd_ellipse_approx(x: float, y: float, cx: float, cy: float, rx: float, ry: float) -> float:
    dx = (x - cx) / rx
    dy = (y - cy) / ry
    k0 = math.hypot(dx, dy)
    if k0 < 1e-6:
        return -min(rx, ry)
    k1 = math.hypot(dx / rx, dy / ry)
    return k0 * (k0 - 1.0) / k1


def sd_box(x: float, y: float, cx: float, cy: float, hx: float, hy: float, r: float = 0.0) -> float:
    dx = abs(x - cx) - (hx - r)
    dy = abs(y - cy) - (hy - r)
    ox = dx if dx > 0.0 else 0.0
    oy = dy if dy > 0.0 else 0.0
    inside = min(max(dx, dy), 0.0)
    return math.hypot(ox, oy) + inside - r


def sd_segment_t(x: float, y: float, ax: float, ay: float, bx: float, by: float) -> Tuple[float, float, float]:
    """Return (unsigned_dist, t in [0,1], signed_perp_dist)."""
    pax = x - ax
    pay = y - ay
    bax = bx - ax
    bay = by - ay
    l2 = bax * bax + bay * bay
    if l2 < 1e-12:
        return (math.hypot(pax, pay), 0.0, 0.0)
    t = (pax * bax + pay * bay) / l2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    dx = pax - bax * t
    dy = pay - bay * t
    inv_l = 1.0 / math.sqrt(l2)
    perp = (pax * (-bay) + pay * bax) * inv_l
    return (math.hypot(dx, dy), t, perp)


def sd_capsule(x: float, y: float, ax: float, ay: float, bx: float, by: float, r: float) -> float:
    d, _, _ = sd_segment_t(x, y, ax, ay, bx, by)
    return d - r


def sd_tapered_capsule(x: float, y: float, ax: float, ay: float, bx: float, by: float, r0: float, r1: float) -> float:
    d, t, _ = sd_segment_t(x, y, ax, ay, bx, by)
    return d - (r0 + (r1 - r0) * t)


def sd_triangle(
    x: float, y: float,
    x0: float, y0: float,
    x1: float, y1: float,
    x2: float, y2: float,
) -> float:
    e0x, e0y = x1 - x0, y1 - y0
    e1x, e1y = x2 - x1, y2 - y1
    e2x, e2y = x0 - x2, y0 - y2
    v0x, v0y = x - x0, y - y0
    v1x, v1y = x - x1, y - y1
    v2x, v2y = x - x2, y - y2

    t0 = clamp((v0x * e0x + v0y * e0y) / (e0x * e0x + e0y * e0y + 1e-12))
    t1 = clamp((v1x * e1x + v1y * e1y) / (e1x * e1x + e1y * e1y + 1e-12))
    t2 = clamp((v2x * e2x + v2y * e2y) / (e2x * e2x + e2y * e2y + 1e-12))

    pq0x, pq0y = v0x - e0x * t0, v0y - e0y * t0
    pq1x, pq1y = v1x - e1x * t1, v1y - e1y * t1
    pq2x, pq2y = v2x - e2x * t2, v2y - e2y * t2

    s = 1.0 if (e0x * e2y - e0y * e2x) >= 0.0 else -1.0
    d0 = pq0x * pq0x + pq0y * pq0y
    d1 = pq1x * pq1x + pq1y * pq1y
    d2 = pq2x * pq2x + pq2y * pq2y
    c0 = s * (v0x * e0y - v0y * e0x)
    c1 = s * (v1x * e1y - v1y * e1x)
    c2 = s * (v2x * e2y - v2y * e2x)

    d_min = min(d0, d1, d2)
    c_min = min(c0, c1, c2)
    return -math.sqrt(d_min) if c_min > 0.0 else math.sqrt(d_min)


def sd_polygon(x: float, y: float, pts: Tuple[Tuple[float, float], ...]) -> float:
    """Exact signed distance to any simple polygon (winding-agnostic)."""
    n = len(pts)
    x0, y0 = pts[0]
    d2 = (x - x0) * (x - x0) + (y - y0) * (y - y0)
    sign = 1.0
    j = n - 1
    for i in range(n):
        ix, iy = pts[i]
        jx, jy = pts[j]
        ex = jx - ix
        ey = jy - iy
        wx = x - ix
        wy = y - iy
        denom = ex * ex + ey * ey
        t = clamp((wx * ex + wy * ey) / denom) if denom > 1e-12 else 0.0
        bx = wx - ex * t
        by = wy - ey * t
        cur = bx * bx + by * by
        if cur < d2:
            d2 = cur
        c1 = y >= iy
        c2 = y < jy
        c3 = ex * wy > ey * wx
        if (c1 and c2 and c3) or ((not c1) and (not c2) and (not c3)):
            sign = -sign
        j = i
    return sign * math.sqrt(d2)


def sd_diamond(x: float, y: float, cx: float, cy: float, rx: float, ry: float) -> float:
    dx = abs(x - cx)
    dy = abs(y - cy)
    # Exact distance to convex rhombus via 1-quadrant line segment
    ex, ey = -rx, ry
    wx, wy = dx - rx, dy
    t = clamp((wx * ex + wy * ey) / (ex * ex + ey * ey))
    px = wx - ex * t
    py = wy - ey * t
    dist = math.hypot(px, py)
    return -dist if (dx / rx + dy / ry) < 1.0 else dist


def sd_star4(x: float, y: float, cx: float, cy: float, r_outer: float, r_inner: float) -> float:
    dx = abs(x - cx)
    dy = abs(y - cy)
    if dy > dx:
        dx, dy = dy, dx
    # Segment from (r_outer, 0) to (r_inner*0.707, r_inner*0.707)
    ax, ay = r_outer, 0.0
    bx, by = r_inner * 0.70710678, r_inner * 0.70710678
    d, _, perp = sd_segment_t(dx, dy, ax, ay, bx, by)
    # Cross check for inside/outside
    side = (dx - ax) * (by - ay) - (dy - ay) * (bx - ax)
    return -d if side < 0.0 else d


def sd_star8(x: float, y: float, cx: float, cy: float, r_card: float, r_diag: float, r_in: float) -> float:
    """Crisp 8-pointed compass star with alternating cardinal & diagonal rays."""
    dx = abs(x - cx)
    dy = abs(y - cy)
    if dy > dx:
        dx, dy = dy, dx
    # Now in 0..45 deg sector:
    # Cardinal tip at (r_card, 0), valley at angle 22.5 deg (r_in), diagonal tip at 45 deg (r_diag)
    c22 = 0.9238795325 * r_in
    s22 = 0.3826834324 * r_in
    c45 = 0.7071067812 * r_diag
    d1, _, _ = sd_segment_t(dx, dy, r_card, 0.0, c22, s22)
    d2, _, _ = sd_segment_t(dx, dy, c22, s22, c45, c45)
    # Determine inside via angular ray check
    ang = math.atan2(dy, dx)
    if ang <= 0.3926990817:  # <= 22.5 deg
        side = (dx - r_card) * (s22 - 0.0) - (dy - 0.0) * (c22 - r_card)
    else:
        side = (dx - c22) * (c45 - s22) - (dy - s22) * (c45 - c22)
    d = d1 if d1 < d2 else d2
    return -d if side < 0.0 else d


# ---------------------------------------------------------------------------
# Suite Shield Geometries & Shared Metallic / Gem Shaders
# ---------------------------------------------------------------------------

# Heater shield constants (strictly within x in [-0.795, 0.795], y in [-0.815, 0.825]
# -> >22px clear margin on all 4 sides of the 256x256 canvas!)
_HS_W = 0.715
_HS_Y_ARC = -0.32
_HS_Y_BOT = 0.75
_HS_H = _HS_Y_BOT - _HS_Y_ARC  # 1.07
_HS_CX = (_HS_H * _HS_H - _HS_W * _HS_W) / (2.0 * _HS_W)  # 0.44305
_HS_R_SIDE = _HS_CX + _HS_W  # 1.15805
_HS_TOP_CY = 2.40
_HS_TOP_R = 3.135  # at x=0 => y = -0.735; at x=0.715 => y = -0.652


def sd_heater_shield(x: float, y: float) -> float:
    """Smooth C1-continuous Nordic pointed heater shield SDF (field interior <= 0)."""
    ax = abs(x)
    # Lower curved sides (mirror of circle centered at (-_HS_CX, _HS_Y_ARC))
    if y >= _HS_Y_ARC:
        d_side = math.hypot(ax + _HS_CX, y - _HS_Y_ARC) - _HS_R_SIDE
    else:
        # Gently flared straight upper wall
        d_side = ax - _HS_W
    # Royal arched top edge (negative inside the circle below the top arch, positive above)
    d_top = math.hypot(x, y - _HS_TOP_CY) - _HS_TOP_R
    # Smoothly round the upper-left / upper-right corners
    return smax(d_side, d_top, 0.045)


def sd_round_shield(x: float, y: float, r: float = 0.695) -> float:
    return math.hypot(x, y) - r


def shade_gold(x: float, y: float, bevel: float = 0.0) -> Color:
    """Rich burnished Viking gold metallic shader with directional specular."""
    # Directional light from top-left (-0.55, -0.72)
    diag = -0.58 * x - 0.72 * y
    spec_wave = math.sin((x * 3.1 - y * 2.4) + bevel * 3.2) * 0.14
    t = clamp(0.54 + diag * 0.42 + bevel * 0.48 + spec_wave, 0.0, 1.0)
    if t < 0.35:
        return mix3((0.34, 0.20, 0.05), (0.76, 0.52, 0.13), t / 0.35)
    elif t < 0.76:
        return mix3((0.76, 0.52, 0.13), (0.98, 0.80, 0.30), (t - 0.35) / 0.41)
    else:
        return mix3((0.98, 0.80, 0.30), (1.00, 0.96, 0.78), (t - 0.76) / 0.24)


def shade_steel(x: float, y: float, ridge: float = 0.0) -> Color:
    """Forged Nordic steel / iron metallic shader."""
    t = clamp(0.50 - 0.45 * x - 0.55 * y + ridge * 0.45, 0.0, 1.0)
    if t < 0.4:
        return mix3((0.14, 0.18, 0.25), (0.46, 0.54, 0.64), t / 0.4)
    elif t < 0.82:
        return mix3((0.46, 0.54, 0.64), (0.82, 0.88, 0.95), (t - 0.4) / 0.42)
    else:
        return mix3((0.82, 0.88, 0.95), (0.98, 0.99, 1.00), (t - 0.82) / 0.18)


def shade_dark_iron(x: float, y: float, hi: float = 0.0) -> Color:
    t = clamp(0.45 - 0.35 * x - 0.45 * y + hi * 0.35, 0.0, 1.0)
    return mix3((0.08, 0.10, 0.14), (0.28, 0.33, 0.41), t)


def draw_rivet(col: Color, x: float, y: float, rx: float, ry: float, rad: float = 0.029) -> Color:
    """Render a beveled metallic gold dome rivet with shadow collar."""
    dx = x - rx
    dy = y - ry
    d2 = dx * dx + dy * dy
    outer_r = rad + 0.015
    if d2 > outer_r * outer_r:
        return col
    dist = math.sqrt(d2)
    # Dark socket shadow
    s_cov = cov(dist - (rad + 0.008), 0.006)
    col = blend(col, (0.08, 0.06, 0.04), s_cov * 0.72)
    # Gold dome
    r_cov = cov(dist - rad, 0.0045)
    if r_cov > 0.0:
        nx = dx / rad
        ny = dy / rad
        nz = math.sqrt(max(0.0, 1.0 - nx * nx - ny * ny))
        ndotl = clamp(-0.55 * nx - 0.65 * ny + 0.52 * nz, 0.0, 1.0)
        spec = pow(clamp(-0.35 * nx - 0.45 * ny + 0.82 * nz, 0.0, 1.0), 10.0)
        base = mix3((0.42, 0.25, 0.06), (0.98, 0.82, 0.34), ndotl)
        base = add_glow(base, (1.0, 0.97, 0.85), spec * 0.75)
        col = blend(col, base, r_cov)
    return col


def draw_gem(
    col: Color, x: float, y: float, cx: float, cy: float, rad: float,
    dark_c: Color, mid_c: Color, bright_c: Color, bezel: bool = True
) -> Color:
    """Render a luminous cabochon gem with optional gold bezel & specular glint."""
    dx = x - cx
    dy = y - cy
    d2 = dx * dx + dy * dy
    max_r = rad + (0.032 if bezel else 0.012)
    if d2 > max_r * max_r:
        return col
    dist = math.sqrt(d2)
    if bezel:
        # Outer shadow
        col = blend(col, (0.05, 0.04, 0.03), cov(dist - (rad + 0.024), 0.008) * 0.65)
        # Beveled gold bezel
        b_cov = cov(dist - (rad + 0.018), 0.0045)
        if b_cov > 0.0:
            bevel = clamp((dist - rad) / 0.018, 0.0, 1.0)
            b_col = shade_gold(x, y, 0.35 - abs(bevel - 0.5) * 1.4)
            col = blend(col, b_col, b_cov)
    g_cov = cov(dist - rad, 0.0045)
    if g_cov > 0.0:
        nx = dx / rad
        ny = dy / rad
        r_norm = min(1.0, dist / rad)
        # Deep outer rim -> vivid core -> lower-right caustic glow
        caustic = smoothstep(0.1, 0.9, (nx * 0.55 + ny * 0.65 + 0.35))
        g_col = mix3(mid_c, dark_c, r_norm * r_norm * 0.72)
        g_col = mix3(g_col, bright_c, caustic * 0.65)
        # Crisp top-left specular crescent
        sp_d = math.hypot((nx + 0.36) * 1.25, (ny + 0.38) * 1.25)
        sp = smoothstep(0.42, 0.05, sp_d)
        g_col = add_glow(g_col, (1.0, 1.0, 1.0), sp * 0.88)
        col = blend(col, g_col, g_cov)
    return col


def apply_shield_rim(
    col: Color, x: float, y: float, d_field: float,
    rim_w: float = 0.072,
    glow_c: Color = (0.95, 0.74, 0.25),
    glow_strength: float = 0.14,
    rune_ticks: bool = True,
) -> Color:
    """Apply drop shadow, forged-gold beveled rim, iron channel, and rune ticks."""
    d_outer = d_field - rim_w
    # Soft outer drop shadow & subtle luminous aura
    if d_outer > 0.0:
        shadow = math.exp(-d_outer * 14.0) * 0.62
        col = blend(col, (0.02, 0.02, 0.04), shadow)
        aura = math.exp(-d_outer * 9.5) * glow_strength
        col = add_glow(col, glow_c, aura)
        return col

    # Inner cast shadow of rim onto shield field
    if d_field < 0.0 and d_field > -0.055:
        in_sh = smoothstep(-0.055, 0.0, d_field) * 0.55
        col = blend(col, (0.03, 0.03, 0.05), in_sh)

    # Rim band: d_field in [0, rim_w]
    d_band = max(-d_field, d_outer)
    band_cov = cov(d_band, 0.0045)
    if band_cov > 0.0:
        u = clamp(d_field / rim_w, 0.0, 1.0)  # 0 at inner edge, 1 at outer edge
        # Sculpted profile: inner gold bead -> dark forged channel -> raised outer gold bevel
        if u < 0.22:
            bev = 0.45 - abs(u - 0.11) * 4.5
            r_col = shade_gold(x, y, bev)
        elif u < 0.54:
            # Recessed dark iron channel with subtle Nordic tick filigree
            r_col = shade_dark_iron(x, y, -0.15)
            if rune_ticks:
                ang = math.atan2(y, x)
                tick = abs(math.sin(ang * 24.0))
                if tick > 0.86:
                    r_col = mix3(r_col, shade_gold(x, y, 0.2), smoothstep(0.86, 0.96, tick) * 0.72)
        else:
            # Raised outer burnished gold ridge
            ridge = 1.0 - abs((u - 0.76) / 0.24)
            r_col = shade_gold(x, y, ridge * 0.65 - 0.15)
        col = blend(col, r_col, band_cov)
    return col


def draw_heater_rivets(col: Color, x: float, y: float) -> Color:
    """6 symmetrical Norse rim rivets positioned cleanly along the heater shield rim."""
    rivets = (
        (0.0, -0.770),
        (-0.698, -0.665),
        (0.698, -0.665),
        (-0.735, -0.180),
        (0.735, -0.180),
        (0.0, 0.785),
    )
    for rx, ry in rivets:
        col = draw_rivet(col, x, y, rx, ry, 0.029)
    return col


def draw_round_rivets(col: Color, x: float, y: float, r_ring: float = 0.732) -> Color:
    """8 symmetrical Norse rim rivets on the circular Viking shield."""
    for i in range(8):
        ang = i * (math.pi * 0.25)
        col = draw_rivet(col, x, y, math.cos(ang) * r_ring, math.sin(ang) * r_ring, 0.028)
    return col


# ---------------------------------------------------------------------------
# ICON 1: PropHunt — Emerald & Gold Round Shield + Mead Barrel + Amber Spyglass
# ---------------------------------------------------------------------------

def eval_prophunt(x: float, y: float) -> Color:
    r = math.hypot(x, y)
    # Obsidian backdrop with subtle deep emerald radial aurora
    bg = mix3((0.035, 0.055, 0.065), (0.075, 0.17, 0.13), math.exp(-r * r * 1.4))
    col = bg

    d_field = sd_round_shield(x, y, 0.695)
    field_cov = cov(d_field, 0.0045)

    if field_cov > 0.0:
        # Deep emerald forest shield face with subtle vertical wood plank seams
        light_r = math.hypot(x + 0.18, y + 0.22)
        em = mix3((0.14, 0.50, 0.36), (0.04, 0.18, 0.13), clamp(light_r * 0.95, 0.0, 1.0))
        plank = abs(((x + 0.75) * 6.0) % 1.0 - 0.5)
        if plank > 0.47:
            em = mix3(em, (0.02, 0.09, 0.07), smoothstep(0.47, 0.50, plank) * 0.55)
        # Inner golden rune ring filigree
        d_ring = abs(r - 0.605) - 0.011
        ring_c = cov(d_ring, 0.0045)
        if ring_c > 0.0:
            ang = math.atan2(y, x)
            dash = 0.65 + 0.35 * math.sin(ang * 16.0)
            em = blend(em, shade_gold(x, y, 0.15), ring_c * 0.68 * dash)
        # Subtle radial emerald glow behind barrel/spyglass
        em = add_glow(em, (0.18, 0.68, 0.42), math.exp(-((x + 0.04) ** 2 + (y + 0.02) ** 2) * 3.8) * 0.24)
        col = blend(col, em, field_cov)

    # --- Mead Barrel (centered slightly left: cx=-0.12, cy=+0.03) ---
    bx = x + 0.12
    by = y - 0.03
    if abs(bx) < 0.44 and abs(by) < 0.52:
        half_h = 0.39
        # Classic curved barrel profile
        ny = clamp(by / half_h, -1.0, 1.0)
        barrel_hw = 0.305 - 0.072 * (ny * ny)
        d_barrel_x = abs(bx) - barrel_hw
        d_barrel_y = abs(by) - half_h
        d_barrel = smax(d_barrel_x, d_barrel_y, 0.022)

        # Barrel drop shadow onto shield
        d_sh = smax(abs(bx - 0.035) - barrel_hw, abs(by - 0.04) - half_h, 0.022)
        if d_sh < 0.05:
            col = blend(col, (0.02, 0.05, 0.04), smoothstep(0.05, -0.01, d_sh) * 0.52 * field_cov)

        b_cov = cov(d_barrel, 0.0045)
        if b_cov > 0.0:
            u = clamp(bx / (barrel_hw + 1e-6), -1.0, 1.0)
            # Cylindrical oak lighting (highlight left-of-center)
            cyl = math.sqrt(max(0.0, 1.0 - u * u))
            light = clamp(0.28 + 0.72 * max(0.0, -0.45 * u + 0.89 * cyl), 0.0, 1.0)
            # Subtle wood grain modulation
            grain = math.sin(by * 34.0 + math.sin(u * 11.0) * 1.6) * 0.04
            wood = mix3((0.26, 0.12, 0.04), (0.78, 0.46, 0.17), clamp(light + grain, 0.0, 1.0))
            if light > 0.82:
                wood = mix3(wood, (0.94, 0.68, 0.34), (light - 0.82) / 0.18 * 0.55)

            # Vertical oak stave grooves (curving with barrel u)
            stave_pos = (u * 2.5) % 1.0
            stave_d = min(stave_pos, 1.0 - stave_pos)
            if stave_d < 0.065:
                wood = mix3(wood, (0.14, 0.06, 0.02), smoothstep(0.065, 0.01, stave_d) * 0.72)

            # Top dark wooden lip rim
            if by < -half_h + 0.055:
                wood = mix3(wood, (0.18, 0.08, 0.03), smoothstep(-half_h + 0.055, -half_h + 0.01, by) * 0.75)

            # 3 Forged-iron/bronze barrel hoops (gently curved downward)
            hoop_curve = 0.024 * (1.0 - u * u)
            for hy in (-0.235, 0.005, 0.245):
                dh = abs((by - hoop_curve) - hy) - 0.040
                hc = cov(dh, 0.0045)
                if hc > 0.0:
                    # Slight shadow just below hoop
                    ht = clamp(((by - hoop_curve) - (hy - 0.040)) / 0.080, 0.0, 1.0)
                    h_bevel = 1.0 - abs(ht - 0.42) * 2.0
                    h_col = shade_steel(bx * 0.9, by * 0.5, h_bevel * 0.45 - 0.25)
                    # Warm bronze tint on hoop highlight
                    h_col = mix3(h_col, (0.34, 0.38, 0.44), 0.25)
                    wood = blend(wood, h_col, hc)
                elif (by - hoop_curve) > hy + 0.035 and (by - hoop_curve) < hy + 0.075:
                    sh_t = smoothstep(hy + 0.075, hy + 0.038, by - hoop_curve)
                    wood = blend(wood, (0.08, 0.04, 0.02), sh_t * 0.55)

            # Brass bung stopper on middle stave
            d_bung = sd_circle(bx, by, -0.02, -0.10, 0.038)
            if d_bung < 0.012:
                wood = blend(wood, (0.10, 0.05, 0.02), cov(d_bung - 0.006, 0.005) * 0.65)
                wood = blend(wood, shade_gold(bx, by, 0.3), cov(d_bung, 0.0045))

            # Crisp dark outline around barrel for 32x32 readability
            edge_sh = smoothstep(-0.025, 0.0, d_barrel) * 0.55
            wood = blend(wood, (0.08, 0.04, 0.02), edge_sh)
            col = blend(col, wood, b_cov)

    # --- Glowing Amber Magnifying Glass (overlapping lower-right of barrel) ---
    lx, ly = 0.17, -0.06
    lens_r = 0.255
    glass_r = 0.192
    hx0, hy0 = lx + 0.175, ly + 0.185
    hx1, hy1 = 0.51, 0.36

    # Drop shadow under magnifying glass
    d_mg_sh = min(
        sd_circle(x - 0.03, y - 0.035, lx, ly, lens_r + 0.01),
        sd_capsule(x - 0.03, y - 0.035, hx0, hy0, hx1, hy1, 0.052),
    )
    if d_mg_sh < 0.07:
        col = blend(col, (0.02, 0.04, 0.03), smoothstep(0.07, -0.01, d_mg_sh) * 0.58 * field_cov)

    # Warm amber radiance halo around magnifying lens
    d_lens_outer = sd_circle(x, y, lx, ly, lens_r)
    if d_lens_outer > -0.02 and d_lens_outer < 0.16:
        col = add_glow(col, (1.0, 0.68, 0.18), math.exp(-max(0.0, d_lens_outer) * 18.0) * 0.35)

    # Handle (ferrule + carved dark-oak grip + gold pommel)
    d_hand, ht, hperp = sd_segment_t(x, y, hx0, hy0, hx1, hy1)
    hw = 0.042 + 0.012 * ht
    d_h_cap = d_hand - hw
    h_cov = cov(d_h_cap, 0.0045)
    if h_cov > 0.0:
        cyl_h = clamp(1.0 - abs(hperp) / (hw + 1e-6), 0.0, 1.0)
        if ht < 0.22 or ht > 0.84:
            h_col = shade_gold(x, y, cyl_h * 0.55 - 0.15)
        else:
            h_col = mix3((0.22, 0.10, 0.04), (0.64, 0.34, 0.13), cyl_h * 0.85)
        col = blend(col, h_col, h_cov)

    # Glass lens interior (glowing emerald-amber seeker vision + subtle rune eye)
    d_glass = sd_circle(x, y, lx, ly, glass_r)
    g_cov = cov(d_glass, 0.0045)
    if g_cov > 0.0:
        gx = (x - lx) / glass_r
        gy = (y - ly) / glass_r
        gr = math.hypot(gx, gy)
        # Translucent glowing cyan-amber tinted glass over darkened background
        glass_c = mix3((0.14, 0.58, 0.52), (0.98, 0.72, 0.24), clamp(0.45 - 0.35 * gx - 0.35 * gy, 0.0, 1.0))
        glass_c = mix3(glass_c, (0.06, 0.24, 0.26), gr * gr * 0.65)
        # Stylized glowing seeker rune eye inside lens (instantly reads PropHunt!)
        d_eye_top = sd_circle(gx, gy, 0.0, 0.58, 0.92)
        d_eye_bot = sd_circle(gx, gy, 0.0, -0.58, 0.92)
        d_eye = max(d_eye_top, d_eye_bot)
        eye_ring = cov(abs(d_eye) - 0.075, 0.03)
        glass_c = blend(glass_c, (1.0, 0.92, 0.58), eye_ring * 0.85)
        # Bright emerald-gold iris & vertical cat/seeker pupil
        d_iris = sd_circle(gx, gy, 0.0, 0.0, 0.32)
        glass_c = blend(glass_c, (0.20, 0.92, 0.62), cov(d_iris, 0.03) * 0.85)
        d_pupil = sd_ellipse_approx(gx, gy, 0.0, 0.0, 0.095, 0.24)
        glass_c = blend(glass_c, (0.04, 0.14, 0.12), cov(d_pupil, 0.03) * 0.92)
        # Crisp curved specular lens reflection on top-left (kept clear of center eye)
        d_spec = max(sd_circle(gx, gy, -0.04, -0.04, 0.84), -sd_circle(gx, gy, 0.09, 0.11, 0.72))
        if gx < 0.10 and gy < -0.18:
            glass_c = add_glow(glass_c, (1.0, 0.98, 0.88), cov(d_spec, 0.05) * 0.56)
        col = blend(col, glass_c, g_cov * 0.94)

    # Thick beveled golden magnifying lens frame
    d_bezel = max(d_lens_outer, -d_glass)
    bz_cov = cov(d_bezel, 0.0045)
    if bz_cov > 0.0:
        radial = clamp((math.hypot(x - lx, y - ly) - glass_r) / (lens_r - glass_r), 0.0, 1.0)
        bev = 0.65 - abs(radial - 0.45) * 1.9
        bz_col = shade_gold(x - lx, y - ly, bev)
        col = blend(col, bz_col, bz_cov)

    # Apply shield rim & 8 rivets
    col = apply_shield_rim(col, x, y, d_field, rim_w=0.074, glow_c=(0.30, 0.92, 0.58), glow_strength=0.14)
    col = draw_round_rivets(col, x, y, 0.733)
    return col


# ---------------------------------------------------------------------------
# ICON 2: TTT — Crimson & Obsidian Heater Shield + Crossed Runic Daggers +
#               Golden Scale/Skull Detective Motif & Norse Rim Rivets
# ---------------------------------------------------------------------------

def _draw_runic_dagger(
    col: Color, x: float, y: float, angle: float,
    field_mask: float, is_front: bool
) -> Color:
    """Draw a full Viking runic dagger (blade + fuller + curved guard + wrapped hilt + pommel)."""
    ca = math.cos(-angle)
    sa = math.sin(-angle)
    # Center crossing at (0, 0.02)
    dx = x
    dy = y - 0.02
    lx = dx * ca - dy * sa   # across dagger width
    ly = dx * sa + dy * ca   # along dagger length (-ly = tip up, +ly = pommel down)

    if abs(lx) > 0.25 or ly < -0.62 or ly > 0.62:
        return col

    # Blade: y in [-0.57, +0.23], tapering to sharp point at -0.57
    # Crossguard: y around +0.245 (clearly outside central medallion!)
    # Grip: y in [+0.27, +0.47]
    # Pommel: y around +0.505
    blade_pts = (
        (0.0, -0.57),
        (0.052, -0.37),
        (0.060, 0.23),
        (-0.060, 0.23),
        (-0.052, -0.37),
    )
    d_blade = sd_polygon(lx, ly, blade_pts)

    # Curved Viking crossguard
    guard_curve = -0.028 * (lx / 0.165) ** 2
    d_guard = sd_box(lx, ly - guard_curve, 0.0, 0.242, 0.165, 0.026, 0.014)

    # Wrapped grip hilt
    d_grip = sd_box(lx, ly, 0.0, 0.372, 0.030, 0.112, 0.012)

    # Faceted golden pommel
    d_pommel = sd_diamond(lx, ly, 0.0, 0.505, 0.058, 0.050)

    d_all = min(d_blade, d_guard, d_grip, d_pommel)
    # Subtle drop shadow
    if d_all < 0.055:
        sh = smoothstep(0.055, -0.005, d_all) * (0.48 if is_front else 0.35) * field_mask
        col = blend(col, (0.03, 0.01, 0.02), sh)

    # 1. Double-edged metallic steel blade with sharp central ridge + glowing rune fuller
    bc = cov(d_blade, 0.0045)
    if bc > 0.0:
        # Left/right bevel contrast creates razor-sharp 3D diamond blade look!
        bevel_side = 0.42 if lx < 0.0 else -0.36
        blade_col = shade_steel(x, y, bevel_side + (-ly) * 0.25)
        # Central crimson/gold rune fuller groove
        if ly > -0.36 and ly < 0.18 and abs(lx) < 0.015:
            f_cov = cov(abs(lx) - 0.010, 0.0035)
            rune_pulse = 0.65 + 0.35 * math.sin(ly * 42.0)
            fuller_c = mix3((0.88, 0.22, 0.20), (1.0, 0.80, 0.32), rune_pulse)
            blade_col = blend(blade_col, fuller_c, f_cov * 0.88)
        col = blend(col, blade_col, bc)

    # 2. Leather-wrapped grip hilt
    hc = cov(d_grip, 0.0045)
    if hc > 0.0:
        wrap = 0.5 + 0.5 * math.sin((ly * 115.0) + lx * 35.0)
        cyl = clamp(1.0 - abs(lx) / 0.032, 0.0, 1.0)
        grip_c = mix3((0.14, 0.07, 0.05), (0.46, 0.23, 0.14), cyl * (0.55 + 0.45 * wrap))
        col = blend(col, grip_c, hc)

    # 3. Curved burnished-gold crossguard
    gc = cov(d_guard, 0.0045)
    if gc > 0.0:
        gv = 0.45 - abs((ly - guard_curve) - 0.242) * 26.0
        col = blend(col, shade_gold(x, y, gv), gc)

    # 4. Faceted gold pommel with tiny ruby inset
    pc = cov(d_pommel, 0.0045)
    if pc > 0.0:
        pv = 0.40 - (abs(lx) * 5.0 + abs(ly - 0.505) * 5.0)
        col = blend(col, shade_gold(x, y, pv), pc)
        col = draw_gem(col, lx, ly, 0.0, 0.505, 0.023, (0.45, 0.04, 0.08), (0.92, 0.18, 0.24), (1.0, 0.65, 0.62), bezel=False)

    return col


def eval_ttt(x: float, y: float) -> Color:
    r = math.hypot(x, y)
    # Obsidian backdrop with subtle crimson & detective-azure glow
    bg = mix3((0.04, 0.03, 0.05), (0.16, 0.04, 0.07), math.exp(-((x + 0.18) ** 2 + (y + 0.12) ** 2) * 1.8))
    bg = add_glow(bg, (0.04, 0.10, 0.20), math.exp(-((x - 0.24) ** 2 + (y + 0.28) ** 2) * 2.2) * 0.65)
    col = bg

    d_field = sd_heater_shield(x, y)
    field_cov = cov(d_field, 0.0045)

    if field_cov > 0.0:
        # Dramatic crimson-and-obsidian heraldic field
        diag_t = smoothstep(-0.52, 0.52, x * 0.72 + y * 0.68)
        crimson = mix3((0.68, 0.11, 0.17), (0.36, 0.04, 0.08), clamp(r * 1.05, 0.0, 1.0))
        obsidian = mix3((0.15, 0.14, 0.20), (0.05, 0.05, 0.08), clamp(r * 1.1, 0.0, 1.0))
        base = mix3(crimson, obsidian, diag_t)
        # Subtle detective-azure aura behind upper medallion
        az_glow = math.exp(-((x) ** 2 + (y + 0.14) ** 2) * 5.0)
        base = add_glow(base, (0.16, 0.45, 0.90), az_glow * 0.34)
        # Subtle inner golden border line parallel to heater contour
        d_inner_line = abs(d_field + 0.068) - 0.008
        base = blend(base, shade_gold(x, y, 0.1), cov(d_inner_line, 0.0045) * 0.62)
        col = blend(col, base, field_cov)

    # --- Crossed Runic Viking Daggers (full blades + guards + hilts + pommels) ---
    col = _draw_runic_dagger(col, x, y, -0.74, field_cov, is_front=False)
    col = _draw_runic_dagger(col, x, y, +0.74, field_cov, is_front=True)

    # --- Golden Scale & Detective Skull Crest (centered at (0, -0.06)) ---
    # 1. Golden balance-scale crossbar & twin suspended weighing pans
    by = -0.17
    d_beam = sd_capsule(x, y, -0.40, by, 0.40, by, 0.017)
    d_post = sd_capsule(x, y, 0.0, -0.34, 0.0, 0.34, 0.018)
    d_finial = sd_diamond(x, y, 0.0, -0.37, 0.045, 0.055)
    d_scale_frame = min(d_beam, d_post, d_finial)
    if d_scale_frame < 0.045:
        col = blend(col, (0.04, 0.02, 0.03), smoothstep(0.045, 0.0, d_scale_frame) * 0.45 * field_cov)
    col = blend(col, shade_gold(x, y, 0.32), cov(d_scale_frame, 0.0045))

    # Left & right suspended scale chains + golden pans
    for sx_pan in (-0.38, 0.38):
        if abs(x - sx_pan) < 0.18 and y > -0.20 and y < 0.20:
            # 2 fine chain strings down to pan
            d_ch = min(
                sd_capsule(x, y, sx_pan, by, sx_pan - 0.095, 0.055, 0.0085),
                sd_capsule(x, y, sx_pan, by, sx_pan + 0.095, 0.055, 0.0085),
            )
            col = blend(col, shade_gold(x, y, 0.22), cov(d_ch, 0.0045))
            # Shallow curved golden pan bowl
            d_bowl = max(sd_circle(x, y, sx_pan, 0.015, 0.115), -(y - 0.052))
            d_rim_pan = sd_capsule(x, y, sx_pan - 0.105, 0.055, sx_pan + 0.105, 0.055, 0.014)
            d_pan = min(d_bowl, d_rim_pan)
            if d_pan < 0.035:
                col = blend(col, (0.04, 0.02, 0.03), smoothstep(0.035, 0.0, d_pan) * 0.45)
            col = blend(col, shade_gold(x, y, 0.25 - (y - 0.05) * 4.0), cov(d_pan, 0.0045))

    # 2. Central Golden Detective Medallion Ring behind skull
    scx, scy = 0.0, -0.02
    d_halo = abs(sd_circle(x, y, scx, scy, 0.195)) - 0.021
    if d_halo < 0.04:
        col = blend(col, (0.03, 0.02, 0.03), smoothstep(0.04, 0.0, d_halo) * 0.5)
    col = blend(col, shade_gold(x, y, 0.36), cov(d_halo, 0.0045))
    # Dark obsidian disk backing inside halo so skull pops cleanly at 32x32
    d_med = sd_circle(x, y, scx, scy, 0.176)
    col = blend(col, (0.07, 0.07, 0.12), cov(d_med, 0.0045) * 0.94)

    # 3. Stylized Golden-Ivory Viking Detective Skull (centered at (0, -0.025))
    kx, ky = x * 1.12, (y + 0.025) * 1.12
    if abs(kx) < 0.22 and abs(ky) < 0.24:
        d_cranium = sd_ellipse_approx(kx, ky, 0.0, -0.035, 0.135, 0.125)
        d_jaw = sd_box(kx, ky, 0.0, 0.095, 0.078, 0.068, 0.022)
        d_cheeks = sd_ellipse_approx(abs(kx), ky, 0.088, 0.035, 0.048, 0.040)
        d_skull = smin(smin(d_cranium, d_jaw, 0.032), d_cheeks, 0.025)
        sk_cov = cov(d_skull, 0.0045)
        if sk_cov > 0.0:
            # Rich warm ivory-gold bone shading
            sk_n = clamp(0.55 - kx * 1.4 - ky * 1.6, 0.0, 1.0)
            sk_col = mix3((0.68, 0.48, 0.16), (1.00, 0.92, 0.66), sk_n)
            # Subtle brow ridge highlight
            if ky < -0.02 and ky > -0.10:
                sk_col = add_glow(sk_col, (1.0, 0.95, 0.78), 0.15)
            # Tooth separation slots on lower jaw
            if ky > 0.095:
                for tx in (-0.042, 0.0, 0.042):
                    d_tooth = sd_capsule(kx, ky, tx, 0.11, tx, 0.165, 0.009)
                    sk_col = blend(sk_col, (0.14, 0.08, 0.05), cov(d_tooth, 0.004))
            # Dark nasal cavity triangle
            d_nose = sd_triangle(kx, ky, 0.0, 0.022, -0.022, 0.068, 0.022, 0.068)
            sk_col = blend(sk_col, (0.08, 0.04, 0.06), cov(d_nose, 0.004))
            # Eye sockets: left glowing crimson (Traitor), right glowing azure (Detective)!
            d_el = sd_ellipse_approx(kx, ky, -0.052, -0.012, 0.036, 0.030)
            d_er = sd_ellipse_approx(kx, ky, +0.052, -0.012, 0.036, 0.030)
            sk_col = blend(sk_col, (0.08, 0.03, 0.05), cov(d_el, 0.004))
            sk_col = blend(sk_col, (0.04, 0.08, 0.14), cov(d_er, 0.004))
            # Luminous eye pupils!
            sk_col = blend(sk_col, (1.0, 0.28, 0.30), cov(sd_circle(kx, ky, -0.052, -0.012, 0.019), 0.004))
            sk_col = blend(sk_col, (0.28, 0.84, 1.0), cov(sd_circle(kx, ky, +0.052, -0.012, 0.019), 0.004))
            col = blend(col, sk_col, sk_cov)

    # Apply heater shield rim & 6 Norse rivets
    col = apply_shield_rim(col, x, y, d_field, rim_w=0.072, glow_c=(0.90, 0.24, 0.28), glow_strength=0.14)
    col = draw_heater_rivets(col, x, y)
    return col


# ---------------------------------------------------------------------------
# ICON 3: Flood — Storm-Blue Round Shield + Golden Drakkar Prow +
#                 Glowing Cyan Storm Waves + Moon & Lightning Rune
# ---------------------------------------------------------------------------

def eval_flood(x: float, y: float) -> Color:
    r = math.hypot(x, y)
    # Deep storm obsidian with fjord-cyan aurora
    bg = mix3((0.03, 0.05, 0.09), (0.06, 0.18, 0.28), math.exp(-r * r * 1.4))
    col = bg

    d_field = sd_round_shield(x, y, 0.695)
    field_cov = cov(d_field, 0.0045)

    if field_cov > 0.0:
        # Stormy Nordic midnight-blue fjord sky gradient
        sky_t = clamp((y + 0.68) / 1.10, 0.0, 1.0)
        sky = mix3((0.04, 0.12, 0.24), (0.10, 0.34, 0.56), sky_t)
        # Subtle storm cloud bands
        cloud = math.sin(x * 4.5 + y * 2.0) * math.cos(y * 7.5 - x * 2.0)
        sky = mix3(sky, (0.16, 0.44, 0.68), smoothstep(0.2, 0.9, cloud) * 0.22 * (1.0 - sky_t))

        # --- Golden Crescent Moon (upper left sky, cleanly separated from sail & prow!) ---
        mx, my = -0.35, -0.40
        d_moon_outer = sd_circle(x, y, mx, my, 0.128)
        # Soft golden lunar halo
        if d_moon_outer < 0.24:
            sky = add_glow(sky, (1.0, 0.84, 0.42), math.exp(-max(0.0, d_moon_outer) * 11.0) * 0.34)
        d_moon = max(d_moon_outer, -sd_circle(x, y, mx + 0.058, my - 0.032, 0.108))
        m_cov = cov(d_moon, 0.0045)
        if m_cov > 0.0:
            mt = clamp(0.65 - (x - mx) * 1.5 - (y - my) * 1.5, 0.0, 1.0)
            m_col = mix3((0.96, 0.68, 0.18), (1.0, 0.96, 0.72), mt)
            sky = blend(sky, m_col, m_cov)

        # --- Crackling Cyan Lightning Rune (upper center-right sky, crisp & unobstructed!) ---
        if x > -0.15 and x < 0.32 and y < -0.05:
            d_b1 = sd_tapered_capsule(x, y, 0.16, -0.57, 0.03, -0.38, 0.023, 0.020)
            d_b2 = sd_tapered_capsule(x, y, 0.03, -0.38, 0.15, -0.36, 0.019, 0.018)
            d_b3 = sd_tapered_capsule(x, y, 0.15, -0.36, 0.02, -0.16, 0.018, 0.006)
            d_bolt = min(d_b1, d_b2, d_b3)
            if d_bolt < 0.14:
                sky = add_glow(sky, (0.24, 0.88, 1.0), math.exp(-max(0.0, d_bolt) * 24.0) * 0.62)
            sky = blend(sky, (0.90, 0.99, 1.0), cov(d_bolt, 0.0045))

        # --- Back Ocean Swell (behind ship) ---
        w_back_y = 0.11 + 0.045 * math.sin(x * 5.2 + 0.8) + 0.02 * math.cos(x * 9.5)
        if y > w_back_y - 0.03:
            wb_cov = cov(w_back_y - y, 0.006)
            wb_col = mix3((0.08, 0.34, 0.54), (0.04, 0.17, 0.32), clamp((y - w_back_y) * 2.5, 0.0, 1.0))
            sky = blend(sky, wb_col, wb_cov)

        # --- Dramatic Golden Drakkar Longship (hull + billowing sail + dragon prow) ---
        # Shifted slightly lower so upper sky frames moon & lightning cleanly!
        # 1. Mast & Billowing Red-and-Cream Striped Viking Sail
        if -0.44 < x < 0.10 and -0.36 < y < 0.18:
            # Mast pole
            d_mast = sd_capsule(x, y, -0.18, -0.31, -0.18, 0.13, 0.016)
            sky = blend(sky, (0.36, 0.20, 0.08), cov(d_mast, 0.0045))
            # Billowing square sail curving forward (+x)
            sy_norm = (y + 0.085) / 0.185
            if abs(sy_norm) < 1.15:
                billow = 0.062 * (1.0 - sy_norm * sy_norm)
                sail_left = -0.36 + billow * 0.45
                sail_right = 0.005 + billow
                d_sail = max(
                    abs(y + 0.085) - 0.182,
                    max(sail_left - x, x - sail_right),
                )
                s_cov = cov(d_sail, 0.0045)
                if s_cov > 0.0:
                    su = (x - sail_left) / (sail_right - sail_left + 1e-6)
                    stripe_idx = int(math.floor(su * 5.0))
                    is_red = (stripe_idx % 2 == 0)
                    shade = 0.72 + 0.28 * math.sin(su * math.pi)
                    sail_c = (0.86 * shade, 0.19 * shade, 0.17 * shade) if is_red else (0.96 * shade, 0.90 * shade, 0.74 * shade)
                    # Golden yardarm trim along top
                    if abs(y + 0.267) < 0.017:
                        sail_c = shade_gold(x, y, 0.25)
                    sky = blend(sky, sail_c, s_cov)

        # 2. Curved Golden & Oak Drakkar Hull + Sculpted Dragon-Head Prow!
        if -0.58 < x < 0.58 and -0.34 < y < 0.34:
            hull_pts = (
                (-0.48, 0.02),
                (-0.36, 0.10),
                (0.16, 0.10),
                (0.32, -0.02),
                (0.38, -0.16),
                (0.29, -0.18),
                (0.22, 0.01),
                (0.14, 0.23),
                (-0.34, 0.24),
                (-0.46, 0.13),
            )
            d_hull = sd_polygon(x, y, hull_pts)
            # Sweeping dragon neck curve + head + open roaring jaws + Viking crest horns
            d_neck = sd_tapered_capsule(x, y, 0.22, 0.11, 0.37, -0.15, 0.068, 0.042)
            d_head = sd_ellipse_approx(x, y, 0.405, -0.175, 0.078, 0.046)
            d_ujaw = sd_tapered_capsule(x, y, 0.40, -0.195, 0.525, -0.172, 0.027, 0.010)
            d_ljaw = sd_tapered_capsule(x, y, 0.39, -0.145, 0.495, -0.105, 0.022, 0.008)
            d_crest1 = sd_tapered_capsule(x, y, 0.355, -0.205, 0.245, -0.295, 0.024, 0.006)
            d_crest2 = sd_tapered_capsule(x, y, 0.335, -0.150, 0.235, -0.205, 0.020, 0.006)
            d_mane = sd_tapered_capsule(x, y, 0.31, -0.095, 0.235, -0.135, 0.018, 0.006)
            # Stern tail curl on far left
            d_stern = sd_tapered_capsule(x, y, -0.44, 0.10, -0.49, -0.06, 0.036, 0.013)

            d_ship = smin(d_hull, d_neck, 0.03)
            d_ship = min(d_ship, d_head, d_ujaw, d_ljaw, d_crest1, d_crest2, d_mane, d_stern)
            sh_cov = cov(d_ship, 0.0045)
            if sh_cov > 0.0:
                prow_t = smoothstep(0.06, 0.29, x)
                oak = mix3((0.36, 0.17, 0.06), (0.68, 0.38, 0.13), clamp(0.65 - y * 2.0, 0.0, 1.0))
                plank_line = abs(((y + 0.5) * 20.0) % 1.0 - 0.5)
                if plank_line > 0.43 and prow_t < 0.7:
                    oak = mix3(oak, (0.16, 0.07, 0.03), 0.55)
                gold_prow = shade_gold(x, y, 0.32 - abs(y + 0.12) * 1.1)
                ship_c = mix3(oak, gold_prow, prow_t)
                if abs(y - 0.095) < 0.022 and -0.40 < x < 0.24:
                    ship_c = shade_gold(x, y, 0.28)
                # Glowing fierce cyan-white dragon eye!
                d_deye = sd_circle(x, y, 0.41, -0.186, 0.016)
                ship_c = blend(ship_c, (0.10, 0.04, 0.02), cov(d_deye - 0.005, 0.003))
                ship_c = blend(ship_c, (0.35, 0.96, 1.0), cov(d_deye, 0.0035))
                sky = blend(sky, ship_c, sh_cov)

            # Row of 4 miniature colorful Viking shields along the Drakkar gunwale
            for idx, sh_x in enumerate((-0.29, -0.15, -0.01, 0.13)):
                d_ms = sd_circle(x, y, sh_x, 0.125, 0.049)
                ms_cov = cov(d_ms, 0.0045)
                if ms_cov > 0.0:
                    ms_c = (0.86, 0.20, 0.18) if (idx % 2 == 0) else (0.16, 0.62, 0.88)
                    if d_ms > -0.014:
                        ms_c = shade_gold(x, y, 0.25)
                    elif d_ms < -0.035:
                        ms_c = shade_gold(x, y, 0.45)
                    sky = blend(sky, ms_c, ms_cov)

        # --- Layered Glowing Cyan Storm Waves + Boiling Magma Trough ---
        # Wave 1 (dramatic curling cyan surge crashing past prow)
        w1_y = 0.21 - 0.085 * math.sin(x * 4.8 - 0.5) - 0.035 * math.cos(x * 8.2 + 0.4)
        # Extra curling tsunami crest on right
        crest_bump = 0.11 * math.exp(-((x - 0.46) ** 2) * 18.0)
        w1_y -= crest_bump
        if y > w1_y - 0.04:
            w1_cov = cov(w1_y - y, 0.0055)
            depth1 = clamp((y - w1_y) * 2.2, 0.0, 1.0)
            w1_c = mix3((0.18, 0.78, 0.96), (0.06, 0.30, 0.52), depth1)
            # Crisp glowing seafoam crest ribbon
            foam1 = smoothstep(0.055, 0.0, abs(y - w1_y))
            w1_c = blend(w1_c, (0.86, 0.98, 1.0), foam1 * 0.92)
            sky = blend(sky, w1_c, w1_cov)

        # Wave 2 (foreground dynamic wave with luminous cyan edge + boiling amber glow at bottom!)
        w2_y = 0.39 + 0.068 * math.sin(x * 5.6 + 1.3) + 0.025 * math.sin(x * 11.0)
        if y > w2_y - 0.04:
            w2_cov = cov(w2_y - y, 0.0055)
            depth2 = clamp((y - w2_y) * 3.0, 0.0, 1.0)
            w2_c = mix3((0.10, 0.58, 0.84), (0.04, 0.18, 0.34), depth2)
            # Subtle boiling-tide magma-gold radiance rising from the deep bottom trough
            boil = smoothstep(0.46, 0.68, y) * (0.65 + 0.35 * math.sin(x * 12.0))
            w2_c = add_glow(w2_c, (1.0, 0.52, 0.14), boil * 0.48)
            foam2 = smoothstep(0.048, 0.0, abs(y - w2_y))
            w2_c = blend(w2_c, (0.76, 0.97, 1.0), foam2 * 0.92)
            sky = blend(sky, w2_c, w2_cov)

        col = blend(col, sky, field_cov)

    # Matching circular Viking shield rim & 8 rivets
    col = apply_shield_rim(col, x, y, d_field, rim_w=0.074, glow_c=(0.24, 0.84, 1.0), glow_strength=0.16)
    col = draw_round_rivets(col, x, y, 0.733)
    return col


# ---------------------------------------------------------------------------
# ICON 4: Deathrun — Volcanic-Ember & Frost-Cyan Heater Shield + Loki's
#                    Horned/Lightning Gauntlet Rune + Crossed Axes & Chains
# ---------------------------------------------------------------------------

def _draw_viking_axe(
    col: Color, x: float, y: float, angle: float,
    edge_glow: Color, field_mask: float
) -> Color:
    """Draw a diagonal forged-iron Viking battleaxe with bearded blade & haft."""
    ca = math.cos(-angle)
    sa = math.sin(-angle)
    dx = x
    dy = y - 0.04
    lx = dx * ca - dy * sa
    ly = dx * sa + dy * ca
    if abs(lx) > 0.34 or ly < -0.56 or ly > 0.56:
        return col

    # Wooden/iron haft
    d_haft = sd_capsule(lx, ly, 0.0, -0.46, 0.0, 0.48, 0.025)
    # Bearded crescent Viking axe head on outward side (flip side based on angle sign)
    sx = lx if angle > 0.0 else -lx
    # Outer blade arc minus inner beard cutout
    d_blade_outer = max(
        sd_circle(sx, ly, 0.04, -0.24, 0.255),
        -sd_circle(sx, ly, -0.02, -0.06, 0.165),
    )
    d_blade = max(d_blade_outer, max(-sx + 0.015, abs(ly + 0.24) - 0.22))
    # Rear spike / poll
    d_poll = sd_triangle(sx, ly, 0.0, -0.29, 0.0, -0.21, -0.105, -0.25)
    d_head = min(d_blade, d_poll)
    d_all = min(d_haft, d_head)

    if d_all < 0.05:
        col = blend(col, (0.03, 0.02, 0.03), smoothstep(0.05, 0.0, d_all) * 0.45 * field_mask)

    # Haft
    hc = cov(d_haft, 0.0045)
    if hc > 0.0:
        cyl = clamp(1.0 - abs(lx) / 0.028, 0.0, 1.0)
        h_c = mix3((0.18, 0.10, 0.07), (0.48, 0.29, 0.18), cyl)
        if ly > 0.38 or abs(ly + 0.25) < 0.06:
            h_c = shade_gold(x, y, cyl * 0.4)
        col = blend(col, h_c, hc)

    # Forged axe blade with luminous sharpened edge
    bc = cov(d_head, 0.0045)
    if bc > 0.0:
        b_c = shade_steel(x, y, 0.15 - sx * 0.6)
        # Luminous heated/frosted cutting edge on outer arc
        if d_blade_outer > -0.032 and sx > 0.12:
            edge_t = smoothstep(-0.032, -0.004, d_blade_outer)
            b_c = mix3(b_c, edge_glow, edge_t * 0.85)
        col = blend(col, b_c, bc)
    return col


def eval_deathrun(x: float, y: float) -> Color:
    r = math.hypot(x, y)
    # Obsidian backdrop with volcanic-ember (SW) and frost-cyan (NE) dual aura
    bg = (0.04, 0.035, 0.055)
    bg = add_glow(bg, (0.28, 0.08, 0.03), math.exp(-((x + 0.28) ** 2 + (y - 0.28) ** 2) * 1.9))
    bg = add_glow(bg, (0.04, 0.20, 0.30), math.exp(-((x - 0.28) ** 2 + (y + 0.28) ** 2) * 1.9))
    col = bg

    d_field = sd_heater_shield(x, y)
    field_cov = cov(d_field, 0.0045)

    if field_cov > 0.0:
        # Dramatic diagonal split: Frost-Cyan (upper-right) vs Volcanic-Ember (lower-left)
        split = smoothstep(-0.36, 0.36, x * 0.65 - y * 0.76)
        ember = mix3((0.78, 0.24, 0.07), (0.22, 0.05, 0.04), clamp(r * 0.95, 0.0, 1.0))
        frost = mix3((0.14, 0.62, 0.86), (0.05, 0.14, 0.28), clamp(r * 0.95, 0.0, 1.0))
        base = mix3(ember, frost, split)
        # Dark obsidian vignette core so central luminous rune explodes with contrast
        base = mix3(base, (0.06, 0.07, 0.11), math.exp(-r * r * 2.2) * 0.58)
        # Glowing luminous Nordic inner border
        d_in_b = abs(d_field + 0.062) - 0.009
        in_glow = mix3((1.0, 0.50, 0.16), (0.28, 0.88, 1.0), split)
        base = blend(base, in_glow, cov(d_in_b, 0.0045) * 0.82)
        col = blend(col, base, field_cov)

    # --- Iron Chain Links draped across lower-sides ---
    for sign in (-1.0, 1.0):
        for i in range(4):
            t = i / 3.0
            cx_l = sign * (0.24 + t * 0.29)
            cy_l = 0.28 - t * 0.16 + 0.06 * math.sin(t * math.pi)
            ang = sign * (0.45 if i % 2 == 0 else -0.35)
            ca, sa = math.cos(ang), math.sin(ang)
            dx, dy = x - cx_l, y - cy_l
            lx = dx * ca - dy * sa
            ly = dx * sa + dy * ca
            d_link = abs(sd_box(lx, ly, 0.0, 0.0, 0.055, 0.032, 0.026)) - 0.011
            lc = cov(d_link, 0.0045)
            if lc > 0.0:
                col = blend(col, shade_steel(x, y, 0.1), lc * field_cov)

    # --- Crossed Viking Battleaxes ---
    col = _draw_viking_axe(col, x, y, -0.72, (1.0, 0.55, 0.18), field_cov)
    col = _draw_viking_axe(col, x, y, +0.72, (0.30, 0.90, 1.0), field_cov)

    # --- Loki's Iconic Sweeping Horned Crest + Gauntlet/Lightning Rune ---
    # 1. Twin curved golden Viking/Loki horns arching majestically upward!
    ax = abs(x)
    # Curved horn centerline: starts at (0.08, -0.08) -> arcs out to (0.36, -0.22) -> curves up-inward to (0.29, -0.50)
    d_h1 = sd_tapered_capsule(ax, y, 0.08, -0.08, 0.28, -0.17, 0.060, 0.044)
    d_h2 = sd_tapered_capsule(ax, y, 0.28, -0.17, 0.37, -0.34, 0.044, 0.028)
    d_h3 = sd_tapered_capsule(ax, y, 0.37, -0.34, 0.27, -0.51, 0.028, 0.008)
    d_horns = smin(smin(d_h1, d_h2, 0.03), d_h3, 0.03)
    # Central Loki helm brow / diamond keystone
    d_brow = sd_diamond(x, y, 0.0, -0.08, 0.16, 0.13)
    d_loki = smin(d_horns, d_brow, 0.025)

    if d_loki < 0.055:
        col = blend(col, (0.03, 0.02, 0.04), smoothstep(0.055, 0.0, d_loki) * 0.62 * field_cov)

    l_cov = cov(d_loki, 0.0045)
    if l_cov > 0.0:
        ridge = 0.45 - abs(d_loki) * 4.0
        l_col = shade_gold(x, y, ridge)
        # Subtle horn ridge rings
        if ax > 0.16:
            band = 0.5 + 0.5 * math.sin((ax * 28.0 - y * 24.0))
            l_col = mix3(l_col, (0.58, 0.36, 0.09), band * 0.22)
        col = blend(col, l_col, l_cov)

    # 2. Blazing Jagged Bifrost-Cyan & Ember-Gold Thor/Loki Lightning Bolt cutting down center!
    # Polyline: (0.06, -0.45) -> (-0.12, -0.10) -> (0.08, -0.08) -> (-0.14, 0.22) -> (0.05, 0.22) -> (-0.06, 0.52)
    b1 = sd_tapered_capsule(x, y, 0.08, -0.45, -0.13, -0.08, 0.042, 0.048)
    b2 = sd_tapered_capsule(x, y, -0.13, -0.08, 0.11, -0.06, 0.046, 0.046)
    b3 = sd_tapered_capsule(x, y, 0.11, -0.06, -0.13, 0.24, 0.046, 0.038)
    b4 = sd_tapered_capsule(x, y, -0.13, 0.24, 0.05, 0.24, 0.036, 0.034)
    b5 = sd_tapered_capsule(x, y, 0.05, 0.24, -0.05, 0.53, 0.034, 0.010)
    d_bolt = min(b1, b2, b3, b4, b5)

    # Vibrant cyan-to-magma electrical outer glow!
    bolt_t = clamp((y + 0.45) / 0.98, 0.0, 1.0)
    bolt_glow_c = mix3((0.24, 0.90, 1.0), (1.0, 0.48, 0.12), bolt_t)
    if d_bolt < 0.18:
        col = add_glow(col, bolt_glow_c, math.exp(-max(0.0, d_bolt) * 16.0) * 0.65)

    # Dark outline for razor clarity + blazing white-gold/cyan core
    col = blend(col, (0.05, 0.04, 0.07), cov(d_bolt - 0.015, 0.0045) * 0.75)
    bolt_cov = cov(d_bolt, 0.0045)
    if bolt_cov > 0.0:
        core_t = clamp(-d_bolt / 0.035, 0.0, 1.0)
        b_edge = mix3((0.28, 0.90, 1.0), (1.0, 0.58, 0.16), bolt_t)
        b_col = mix3(b_edge, (1.0, 0.99, 0.90), core_t * 0.85)
        col = blend(col, b_col, bolt_cov)

    # Luminous Nordic heater rim & 6 rivets
    col = apply_shield_rim(col, x, y, d_field, rim_w=0.072, glow_c=mix3((1.0, 0.45, 0.15), (0.25, 0.88, 1.0), smoothstep(-0.5, 0.5, x - y)), glow_strength=0.18)
    col = draw_heater_rivets(col, x, y)
    return col


# ---------------------------------------------------------------------------
# ICON 5: PartyHub — Royal Midnight & Gold Heater Shield + Bifrost Rainbow Arc
#                    + 5-Point Jeweled Golden Viking Crown (ZERO Edge Clipping!)
# ---------------------------------------------------------------------------

def eval_partyhub(x: float, y: float) -> Color:
    r = math.hypot(x, y)
    # Royal midnight obsidian backdrop with warm gold/indigo aurora
    bg = mix3((0.03, 0.04, 0.09), (0.10, 0.13, 0.28), math.exp(-r * r * 1.45))
    col = bg

    d_field = sd_heater_shield(x, y)
    field_cov = cov(d_field, 0.0045)

    if field_cov > 0.0:
        # Royal midnight indigo starry field
        sky = mix3((0.15, 0.19, 0.42), (0.06, 0.08, 0.20), clamp(math.hypot(x, y + 0.15) * 1.08, 0.0, 1.0))

        # --- Twinkling 4-point Golden Nordic Stars in upper sky ---
        stars = (
            (0.0, -0.57, 0.056),
            (-0.46, -0.49, 0.044),
            (0.46, -0.49, 0.044),
            (-0.55, -0.18, 0.034),
            (0.55, -0.18, 0.034),
            (-0.27, -0.55, 0.032),
            (0.27, -0.55, 0.032),
        )
        for sx, sy, sr in stars:
            d_st = sd_star4(x, y, sx, sy, sr, sr * 0.28)
            if d_st < 0.08:
                sky = add_glow(sky, (1.0, 0.90, 0.55), math.exp(-max(0.0, d_st) * 32.0) * 0.35)
            sky = blend(sky, (1.0, 0.95, 0.72), cov(d_st, 0.0045))

        # --- Luminous 6-Band Bifrost Rainbow Arc (lower half, merges seamlessly into shield sides!) ---
        rc_y = 0.52
        rr = math.hypot(x, y - rc_y)
        r_outer = 0.60
        r_inner = 0.315
        if y < rc_y + 0.24 and rr > r_inner - 0.03 and rr < r_outer + 0.04:
            # Soft Bifrost glow
            arc_d = max(rr - r_outer, r_inner - rr)
            if arc_d < 0.06:
                sky = add_glow(sky, (0.45, 0.78, 1.0), math.exp(-max(0.0, arc_d) * 28.0) * 0.22)
            # 6 vibrant Bifrost bands from outer to inner
            bands: Tuple[Color, ...] = (
                (0.95, 0.27, 0.27),  # Ruby Red
                (0.98, 0.58, 0.17),  # Solar Orange
                (0.99, 0.85, 0.24),  # Bifrost Gold
                (0.23, 0.83, 0.44),  # Emerald
                (0.20, 0.74, 0.97),  # Frost Cyan
                (0.62, 0.36, 0.96),  # Royal Violet
            )
            band_w = (r_outer - r_inner) / 6.0
            # Continuous smooth band blending (zero hard seam aliasing!)
            if rr >= r_inner - 0.01 and rr <= r_outer + 0.01:
                pos = (r_outer - rr) / band_w  # 0 at outer red -> 6 at inner violet
                idx = int(math.floor(pos))
                frac = pos - idx
                c_idx = clamp(idx, 0, 5)
                b_col = bands[int(c_idx)]
                # Smooth crossfade right at band borders
                if frac < 0.12 and idx > 0 and idx <= 5:
                    b_col = mix3(bands[idx - 1], bands[idx], (frac + 0.12) / 0.24)
                elif frac > 0.88 and idx >= 0 and idx < 5:
                    b_col = mix3(bands[idx], bands[idx + 1], (frac - 0.88) / 0.24)
                # Gentle arch shading (brighter at top apex)
                arch_shade = 0.84 + 0.16 * clamp((rc_y - y) / r_outer, 0.0, 1.0)
                b_col = (b_col[0] * arch_shade, b_col[1] * arch_shade, b_col[2] * arch_shade)
                arc_cov = cov(max(rr - r_outer, r_inner - rr), 0.0045)
                sky = blend(sky, b_col, arc_cov)

            # Crisp thin silver-gold edging on Bifrost arch
            for r_edge in (r_outer, r_inner):
                de = abs(rr - r_edge) - 0.0085
                sky = blend(sky, (0.94, 0.90, 0.74), cov(de, 0.0045) * 0.78)

        # --- Glowing Bifrost Diamond Rune in lower shield apex (0, +0.47) ---
        d_diam_out = sd_diamond(x, y, 0.0, 0.47, 0.105, 0.145)
        if d_diam_out < 0.08:
            sky = add_glow(sky, (0.28, 0.84, 1.0), math.exp(-max(0.0, d_diam_out) * 22.0) * 0.35)
        sky = blend(sky, shade_gold(x, y, 0.38), cov(d_diam_out, 0.0045))
        d_diam_in = sd_diamond(x, y, 0.0, 0.47, 0.072, 0.104)
        di_cov = cov(d_diam_in, 0.0045)
        if di_cov > 0.0:
            dc = mix3((0.16, 0.74, 0.98), (0.82, 0.98, 1.0), clamp(0.65 - x * 3.0 - (y - 0.47) * 2.5, 0.0, 1.0))
            sky = blend(sky, dc, di_cov)

        # --- 5-Point Jeweled Golden Viking Crown (generous inner margin inside shield!) ---
        # Strictly within x in [-0.46, +0.46], y in [-0.43, +0.10]
        if abs(x) < 0.54 and y > -0.50 and y < 0.18:
            crown_pts = (
                (-0.37, 0.06),     # bottom-left band
                (-0.44, -0.26),    # outer-left point
                (-0.27, -0.11),    # valley 1
                (-0.19, -0.34),    # mid-left point
                (-0.10, -0.14),    # valley 2
                (0.00, -0.41),     # tall central Viking point!
                (0.10, -0.14),     # valley 3
                (0.19, -0.34),     # mid-right point
                (0.27, -0.11),     # valley 4
                (0.44, -0.26),     # outer-right point
                (0.37, 0.06),      # bottom-right band
            )
            d_crown_body = sd_polygon(x, y, crown_pts)
            d_band = sd_box(x, y, 0.0, 0.045, 0.378, 0.056, 0.018)
            d_crown = min(d_crown_body, d_band)

            # Soft drop shadow behind crown onto Bifrost & sky
            d_cr_sh = min(
                sd_polygon(x - 0.02, y - 0.03, crown_pts),
                sd_box(x - 0.02, y - 0.03, 0.0, 0.045, 0.378, 0.056, 0.018),
            )
            if d_cr_sh < 0.06:
                sky = blend(sky, (0.03, 0.03, 0.08), smoothstep(0.06, -0.01, d_cr_sh) * 0.58)

            cr_cov = cov(d_crown, 0.0045)
            if cr_cov > 0.0:
                # Faceted 3D metallic gold shading (darker near outer edges, bright center facet!)
                facet = 0.35 - abs(x) * 0.85 - (y + 0.15) * 0.45
                if x < 0.0:
                    facet += 0.18
                cr_col = shade_gold(x, y, facet)
                # Horizontal embossed gold trim ridge across top of crown band
                d_ridge = abs(y + 0.012) - 0.012
                cr_col = blend(cr_col, (1.0, 0.96, 0.76), cov(d_ridge, 0.0045) * 0.82)
                # Lower band recessed bronze tone for jewel contrast
                if y > 0.002:
                    cr_col = mix3(cr_col, (0.58, 0.36, 0.08), 0.38)
                # Crisp dark bronze outline
                cr_col = blend(cr_col, (0.28, 0.15, 0.03), smoothstep(-0.016, 0.0, d_crown) * 0.65)
                sky = blend(sky, cr_col, cr_cov)

            # 5 Gleaming Golden Pearl Finials atop the 5 crown points!
            finials = (
                (-0.44, -0.275, 0.030),
                (-0.19, -0.358, 0.033),
                (0.00, -0.428, 0.038),
                (0.19, -0.358, 0.033),
                (0.44, -0.275, 0.030),
            )
            for fx, fy, fr in finials:
                sky = draw_rivet(sky, x, y, fx, fy, fr)

            # 3 Radiant Cabochon Jewels along the crown band (Ruby, Cyan, Emerald)
            sky = draw_gem(sky, x, y, -0.21, 0.048, 0.038, (0.48, 0.04, 0.08), (0.94, 0.20, 0.26), (1.0, 0.66, 0.68))
            sky = draw_gem(sky, x, y, 0.00, 0.048, 0.044, (0.04, 0.32, 0.58), (0.18, 0.82, 1.0), (0.82, 0.98, 1.0))
            sky = draw_gem(sky, x, y, +0.21, 0.048, 0.038, (0.05, 0.36, 0.18), (0.20, 0.84, 0.46), (0.72, 1.0, 0.80))

        col = blend(col, sky, field_cov)

    # Regal gold heater shield rim & 6 Norse rivets — ZERO horizontal crossbar, ZERO edge clipping!
    col = apply_shield_rim(col, x, y, d_field, rim_w=0.072, glow_c=(0.98, 0.80, 0.30), glow_strength=0.18)
    col = draw_heater_rivets(col, x, y)
    return col


# ---------------------------------------------------------------------------
# ICON 6: AllInOne — 5-Gem Bifrost Suite Crest: 4-Quadrant Compass Shield
#                    (NW Ocean Flood, NE Emerald PropHunt, SW Crimson TTT,
#                     SE Ember-Cyan Deathrun) + Central Radiant Gold Star/Crown
# ---------------------------------------------------------------------------

def eval_all_in_one(x: float, y: float) -> Color:
    r = math.hypot(x, y)
    ang = math.atan2(y, x)

    # Cosmic midnight backdrop with subtle multi-hue Bifrost aurora
    bg = (0.032, 0.038, 0.075)
    # Subtle quadrant-matched ambient nebula glow outside medallion
    bg = add_glow(bg, (0.05, 0.16, 0.26), math.exp(-((x + 0.35) ** 2 + (y + 0.35) ** 2) * 2.0))
    bg = add_glow(bg, (0.05, 0.20, 0.14), math.exp(-((x - 0.35) ** 2 + (y + 0.35) ** 2) * 2.0))
    bg = add_glow(bg, (0.22, 0.05, 0.08), math.exp(-((x + 0.35) ** 2 + (y - 0.35) ** 2) * 2.0))
    bg = add_glow(bg, (0.22, 0.10, 0.05), math.exp(-((x - 0.35) ** 2 + (y - 0.35) ** 2) * 2.0))
    col = bg

    # --- 4 Sculpted Golden Cardinal Compass Spikes (N, S, E, W, strictly <= 0.805 -> ~25px margin!) ---
    d_n = sd_triangle(x, y, 0.0, -0.805, -0.110, -0.66, 0.110, -0.66)
    d_s = sd_triangle(x, y, 0.0, +0.805, 0.110, +0.66, -0.110, +0.66)
    d_e = sd_triangle(x, y, +0.805, 0.0, +0.66, -0.110, +0.66, +0.110)
    d_w = sd_triangle(x, y, -0.805, 0.0, -0.66, +0.110, -0.66, -0.110)
    d_spikes = min(d_n, d_s, d_e, d_w)
    if d_spikes < 0.06:
        col = add_glow(col, (1.0, 0.82, 0.34), math.exp(-max(0.0, d_spikes) * 28.0) * 0.22)
    sp_cov = cov(d_spikes, 0.0045)
    if sp_cov > 0.0:
        # Crisp center facet ridge on each compass point
        facet = 0.42 if (x < 0.0 if abs(y) > abs(x) else y < 0.0) else -0.18
        col = blend(col, shade_gold(x, y, facet), sp_cov)

    # --- Main Circular Compass Shield Field (r <= 0.625) ---
    r_field = 0.625
    d_field = r - r_field
    field_cov = cov(d_field, 0.0045)

    if field_cov > 0.0:
        # 4 Distinct Heraldic Quadrants:
        # NW (x<0, y<0): Ocean Storm Blue (Flood)
        # NE (x>=0, y<0): Deep Emerald (PropHunt)
        # SW (x<0, y>=0): Blood Crimson (TTT)
        # SE (x>=0, y>=0): Volcanic Ember & Frost Cyan (Deathrun)
        rad_t = clamp(r / r_field, 0.0, 1.0)
        if x < 0.0 and y < 0.0:
            # NW — Ocean Blue (Flood) with glowing cyan wave arc
            q_col = mix3((0.14, 0.64, 0.90), (0.05, 0.24, 0.46), rad_t * 0.85)
            wave_d = abs((y + 0.25) - 0.05 * math.sin(x * 11.0)) - 0.018
            q_col = blend(q_col, (0.72, 0.96, 1.0), cov(wave_d, 0.005) * 0.52)
            wave_d2 = abs((y + 0.37) - 0.04 * math.sin(x * 11.0 + 1.5)) - 0.014
            q_col = blend(q_col, (0.50, 0.90, 1.0), cov(wave_d2, 0.005) * 0.35)
        elif x >= 0.0 and y < 0.0:
            # NE — Deep Emerald (PropHunt) with subtle golden rune glint
            q_col = mix3((0.18, 0.72, 0.48), (0.05, 0.26, 0.19), rad_t * 0.85)
            # Subtle amber-gold magnifying spyglass watermark in NE
            d_wm = min(
                abs(sd_circle(x, y, 0.27, -0.31, 0.10)) - 0.016,
                sd_capsule(x, y, 0.34, -0.24, 0.42, -0.16, 0.018),
            )
            q_col = blend(q_col, (0.98, 0.80, 0.32), cov(d_wm, 0.005) * 0.48)
        elif x < 0.0 and y >= 0.0:
            # SW — Crimson (TTT) with crossed silver dagger glint
            q_col = mix3((0.84, 0.18, 0.24), (0.34, 0.05, 0.09), rad_t * 0.85)
            d_x1 = sd_capsule(x, y, -0.40, 0.19, -0.17, 0.42, 0.015)
            d_x2 = sd_capsule(x, y, -0.17, 0.19, -0.40, 0.42, 0.015)
            q_col = blend(q_col, (0.92, 0.94, 0.98), cov(min(d_x1, d_x2), 0.005) * 0.45)
        else:
            # SE — Volcanic Ember & Frost Cyan (Deathrun) with lightning spark
            se_split = smoothstep(-0.22, 0.22, (x - 0.28) - (y - 0.28))
            q_ember = mix3((0.92, 0.34, 0.10), (0.42, 0.10, 0.05), rad_t * 0.85)
            q_frost = mix3((0.18, 0.78, 0.98), (0.06, 0.26, 0.46), rad_t * 0.85)
            q_col = mix3(q_ember, q_frost, se_split)
            d_sp = min(
                sd_capsule(x, y, 0.34, 0.16, 0.24, 0.30, 0.014),
                sd_capsule(x, y, 0.24, 0.30, 0.35, 0.30, 0.014),
                sd_capsule(x, y, 0.35, 0.30, 0.23, 0.44, 0.014),
            )
            q_col = blend(q_col, (1.0, 0.96, 0.78), cov(d_sp, 0.005) * 0.58)

        # Crisp Golden Nordic Compass Crossbars dividing the 4 quadrants
        d_cross = min(abs(x) - 0.036, abs(y) - 0.036)
        if d_cross < 0.03:
            q_col = blend(q_col, (0.04, 0.03, 0.05), smoothstep(0.03, 0.0, d_cross) * 0.48)
        cr_cov = cov(d_cross, 0.0045)
        if cr_cov > 0.0:
            bev = 0.45 - min(abs(x), abs(y)) * 11.0
            q_col = blend(q_col, shade_gold(x, y, bev), cr_cov)

        col = blend(col, q_col, field_cov)

    # --- Bifrost Rainbow Inlay Ring + Double Forged-Gold Medallion Rim (r in [0.625, 0.745]) ---
    rim_outer = 0.745
    d_rim_band = max(r_field - r, r - rim_outer)
    if r > rim_outer:
        col = blend(col, (0.02, 0.02, 0.04), math.exp(-(r - rim_outer) * 14.0) * 0.58)
        col = add_glow(col, (0.98, 0.80, 0.34), math.exp(-(r - rim_outer) * 10.0) * 0.16)
    rb_cov = cov(d_rim_band, 0.0045)
    if rb_cov > 0.0:
        u = clamp((r - r_field) / (rim_outer - r_field), 0.0, 1.0)
        if u < 0.28:
            r_col = shade_gold(x, y, 0.45 - abs(u - 0.14) * 3.5)
        elif u < 0.70:
            # Shimmering continuous angular Bifrost rainbow inlay channel!
            hue = ((ang / (2.0 * math.pi)) + 1.125) % 1.0
            # Smooth HSV-like rainbow with rich saturation
            h6 = hue * 6.0
            c_r = clamp(abs(h6 - 3.0) - 1.0, 0.0, 1.0)
            c_g = clamp(2.0 - abs(h6 - 2.0), 0.0, 1.0)
            c_b = clamp(2.0 - abs(h6 - 4.0), 0.0, 1.0)
            rainbow = (0.18 + 0.80 * c_r, 0.18 + 0.80 * c_g, 0.20 + 0.78 * c_b)
            # Subtle inner shadow along channel edges
            ch_bev = 1.0 - abs((u - 0.49) / 0.21) ** 2 * 0.42
            r_col = (rainbow[0] * ch_bev, rainbow[1] * ch_bev, rainbow[2] * ch_bev)
        else:
            r_col = shade_gold(x, y, 0.55 - abs(u - 0.85) * 3.5)
        col = blend(col, r_col, rb_cov)

    # --- 4 Outer Suite Gems mounted on ornate gold diagonal stations (45, 135, 225, 315 deg) ---
    g_rad_pos = 0.665 * 0.70710678  # 0.470
    # NW: Flood Ocean Sapphire
    col = draw_gem(col, x, y, -g_rad_pos, -g_rad_pos, 0.072, (0.04, 0.26, 0.54), (0.18, 0.76, 1.0), (0.80, 0.98, 1.0))
    # NE: PropHunt Forest Emerald
    col = draw_gem(col, x, y, +g_rad_pos, -g_rad_pos, 0.072, (0.04, 0.34, 0.18), (0.18, 0.86, 0.48), (0.76, 1.0, 0.84))
    # SW: TTT Traitor Ruby
    col = draw_gem(col, x, y, -g_rad_pos, +g_rad_pos, 0.072, (0.48, 0.04, 0.08), (0.94, 0.20, 0.26), (1.0, 0.68, 0.68))
    # SE: Deathrun Magma Amber
    col = draw_gem(col, x, y, +g_rad_pos, +g_rad_pos, 0.072, (0.52, 0.16, 0.04), (1.0, 0.52, 0.12), (1.0, 0.90, 0.56))

    # --- Central Radiant 8-Point Golden Bifrost Star & Crown Medallion + 5th Gold-Bifrost Gem! ---
    d_star = sd_star8(x, y, 0.0, 0.0, 0.41, 0.31, 0.155)
    if d_star < 0.12:
        col = add_glow(col, (1.0, 0.88, 0.42), math.exp(-max(0.0, d_star) * 18.0) * 0.42)
    if d_star < 0.05:
        col = blend(col, (0.03, 0.03, 0.06), smoothstep(0.05, -0.01, d_star) * 0.58)
    st_cov = cov(d_star, 0.0045)
    if st_cov > 0.0:
        # Faceted compass star rays (alternating bright/warm gold per half-ray!)
        sector = ((ang + math.pi) / (math.pi * 0.125)) % 2.0
        ray_f = 0.48 if sector < 1.0 else -0.14
        col = blend(col, shade_gold(x, y, ray_f), st_cov)

    # Compact 3-point Royal Viking Crown perched atop the central star medallion!
    if abs(x) < 0.24 and y > -0.42 and y < -0.08:
        mini_crown = (
            (-0.14, -0.15),
            (-0.18, -0.29),
            (-0.08, -0.21),
            (0.00, -0.35),
            (0.08, -0.21),
            (0.18, -0.29),
            (0.14, -0.15),
        )
        d_mc = sd_polygon(x, y, mini_crown)
        if d_mc < 0.045:
            col = blend(col, (0.04, 0.03, 0.06), smoothstep(0.045, 0.0, d_mc) * 0.68)
        col = blend(col, shade_gold(x, y, 0.42 - abs(x) * 1.4), cov(d_mc, 0.0045))
        for fx, fy in ((-0.18, -0.302), (0.0, -0.365), (0.18, -0.302)):
            col = draw_rivet(col, x, y, fx, fy, 0.020)

    # Center Royal Medallion Ring & 5th Larger Radiant Bifrost Gold-Diamond Gem!
    d_cring = sd_circle(x, y, 0.0, 0.0, 0.190)
    col = blend(col, (0.05, 0.06, 0.12), cov(d_cring, 0.0045))
    col = blend(col, shade_gold(x, y, 0.42), cov(abs(d_cring) - 0.020, 0.0045))
    # 5th Larger Central Gem: Radiant Solar Gold / Bifrost Sunstone
    col = draw_gem(
        col, x, y, 0.0, 0.0, 0.132,
        (0.58, 0.34, 0.04),
        (1.00, 0.80, 0.22),
        (1.00, 0.99, 0.86),
        bezel=True,
    )
    # Crisp 4-point starlight sparkle right inside the 5th gem!
    d_glint = sd_star4(x, y, -0.025, -0.028, 0.075, 0.014)
    col = add_glow(col, (1.0, 1.0, 0.96), cov(d_glint, 0.0045) * 0.78)

    return col


# ---------------------------------------------------------------------------
# Pure-stdlib PNG Encoder (8-bit RGBA, color_type=6) & 4x-SSAA Rasterizer
# ---------------------------------------------------------------------------

def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type)
    crc = zlib.crc32(data, crc) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def encode_rgba_png(width: int, height: int, rgba_rows: List[bytes]) -> bytes:
    """Encode raw RGBA scanlines (width*4 bytes each) to a valid 8-bit RGBA PNG."""
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    # Use PNG Sub filter (type 1) per row for fast, clean lossless compression
    raw = bytearray()
    for row in rgba_rows:
        raw.append(0)  # Filter type 0 (None) — zero bugs, universally compatible
        raw.extend(row)
    compressed = zlib.compress(bytes(raw), level=9)
    return (
        sig
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )


def render_icon_ssaa(eval_fn: Callable[[float, float], Color], size: int = SIZE, ssaa: int = SSAA) -> bytes:
    """Render icon using true ssaa x ssaa supersampling (1024x1024 -> 256x256)."""
    inv_samples = 1.0 / (ssaa * ssaa)
    inv_grid = 2.0 / (size * ssaa)
    rows: List[bytes] = []
    sub_offsets = tuple(s + 0.5 for s in range(ssaa))

    for py in range(size):
        row = bytearray(size * 4)
        base_y = py * ssaa
        ys = tuple((base_y + sy) * inv_grid - 1.0 for sy in sub_offsets)
        idx = 0
        for px in range(size):
            base_x = px * ssaa
            xs = tuple((base_x + sx) * inv_grid - 1.0 for sx in sub_offsets)
            sr = 0.0
            sg = 0.0
            sb = 0.0
            for y in ys:
                for x in xs:
                    cr, cg, cb = eval_fn(x, y)
                    sr += cr
                    sg += cg
                    sb += cb
            r8 = int(clamp(sr * inv_samples) * 255.0 + 0.5)
            g8 = int(clamp(sg * inv_samples) * 255.0 + 0.5)
            b8 = int(clamp(sb * inv_samples) * 255.0 + 0.5)
            row[idx] = r8
            row[idx + 1] = g8
            row[idx + 2] = b8
            row[idx + 3] = 255
            idx += 4
        rows.append(bytes(row))
    return encode_rgba_png(size, size, rows)


ICON_SPECS: Dict[str, Tuple[str, Callable[[float, float], Color]]] = {
    "PropHunt": ("valheim-prop-hunt/packaging/icon.png", eval_prophunt),
    "TTT": ("valheim-ttt/packaging/icon.png", eval_ttt),
    "Flood": ("valheim-flood/packaging/icon.png", eval_flood),
    "Deathrun": ("valheim-deathrun/packaging/icon.png", eval_deathrun),
    "PartyHub": ("valheim-party-hub/packaging/icon.png", eval_partyhub),
    "AllInOne": ("assets/icon-all-in-one.png", eval_all_in_one),
}


def _worker_render(args: Tuple[str, str, str, int, int]) -> Tuple[str, str, int, str, float]:
    name, rel_path, root_str, size, ssaa = args
    t0 = time.monotonic()
    _, fn = ICON_SPECS[name]
    png_bytes = render_icon_ssaa(fn, size=size, ssaa=ssaa)
    out_path = Path(root_str) / rel_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(png_bytes)
    sha = hashlib.sha256(png_bytes).hexdigest()
    elapsed = time.monotonic() - t0
    return (name, str(out_path), len(png_bytes), sha, elapsed)


def verify_png_file(path: Path) -> Tuple[int, int, int, int, str]:
    """Validate PNG signature, IHDR (width, height, bit_depth, color_type), and return SHA-256."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: invalid PNG signature")
    if data[12:16] != b"IHDR":
        raise ValueError(f"{path}: missing IHDR chunk")
    width, height, bit_depth, color_type = struct.unpack(">IIBB", data[16:26])
    if (width, height, bit_depth, color_type) != (SIZE, SIZE, 8, 6):
        raise ValueError(
            f"{path}: expected 256x256 8-bit RGBA (color_type=6), "
            f"got {width}x{height} bit_depth={bit_depth} color_type={color_type}"
        )
    if b"IEND" not in data[-16:]:
        raise ValueError(f"{path}: missing IEND chunk")
    return (width, height, bit_depth, color_type, hashlib.sha256(data).hexdigest())


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate all 6 Valheim Party Suite 256x256 RGBA PNG icons.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory (defaults to parent of scripts/).",
    )
    parser.add_argument(
        "--only",
        nargs="+",
        choices=list(ICON_SPECS.keys()),
        help="Optional subset of icon names to generate.",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=min(6, os.cpu_count() or 1),
        help="Parallel worker processes (default: up to 6).",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    names = args.only or list(ICON_SPECS.keys())
    tasks = [(name, ICON_SPECS[name][0], str(root), SIZE, SSAA) for name in names]

    t_start = time.monotonic()
    results: List[Tuple[str, str, int, str, float]] = []

    if args.jobs > 1 and len(tasks) > 1:
        try:
            with concurrent.futures.ProcessPoolExecutor(max_workers=args.jobs) as pool:
                results = list(pool.map(_worker_render, tasks))
        except (OSError, PermissionError):
            results = [_worker_render(t) for t in tasks]
    else:
        results = [_worker_render(t) for t in tasks]

    seen_hashes: Dict[str, str] = {}
    for name, out_str, byte_len, sha, elapsed in results:
        out_path = Path(out_str)
        w, h, bd, ct, verified_sha = verify_png_file(out_path)
        assert verified_sha == sha
        if sha in seen_hashes:
            raise RuntimeError(f"Duplicate SHA-256 between {name} and {seen_hashes[sha]}!")
        seen_hashes[sha] = name
        print(
            f"[OK] {name:<10s} {w}x{h} RGBA(ct={ct},bd={bd}) "
            f"{byte_len:6d} B  sha256={sha[:16]}  ({elapsed:.2f}s)  -> {out_path.relative_to(root)}"
        )

    print(f"Generated and verified {len(results)} distinct icons in {time.monotonic() - t_start:.2f}s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
