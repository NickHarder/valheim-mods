#!/usr/bin/env python3
"""
Deterministic pure-Python stdlib cinematic Norse trailer score & foley synthesizer
for the Valheim Party Mods trailers.

Generates 13 stereo 48kHz 16-bit PCM WAV files in `trailers/public/audio/`:
  5 custom Norse modal trailer scores (D-minor / D-Dorian)
  8 discrete trailer foley / impact SFX stems

Uses strictly Python stdlib (array, concurrent.futures, math, os, pathlib, random,
struct, time, wave).
"""

from __future__ import annotations

import array
from concurrent.futures import ProcessPoolExecutor
import math
import os
from pathlib import Path
import random
import time
import wave

# ---------------------------------------------------------------------------
# Global audio constants
# ---------------------------------------------------------------------------
SR = 48000
TWO_PI = 2.0 * math.pi
TABLE_SIZE = 4096
TABLE_MASK = TABLE_SIZE - 1
TARGET_PEAK = 10.0 ** (-1.5 / 20.0)  # -1.5 dBFS (~0.841395)

# Note frequency table (A4 = 440 Hz, D-minor / D-Dorian Nordic modal palette)
NOTE = {
    "D1": 36.7081,
    "G1": 48.9994,
    "A1": 55.0000,
    "Bb1": 58.2705,
    "C2": 65.4064,
    "D2": 73.4162,
    "Eb2": 77.7817,
    "E2": 82.4069,
    "F2": 87.3071,
    "G2": 97.9989,
    "Ab2": 103.8262,
    "A2": 110.0000,
    "Bb2": 116.5409,
    "B2": 123.4708,
    "C3": 130.8128,
    "D3": 146.8324,
    "Eb3": 155.5635,
    "E3": 164.8138,
    "F3": 174.6141,
    "G3": 195.9977,
    "Ab3": 207.6523,
    "A3": 220.0000,
    "Bb3": 233.0819,
    "B3": 246.9417,
    "C4": 261.6256,
    "D4": 293.6648,
    "Eb4": 311.1270,
    "E4": 329.6276,
    "F4": 349.2282,
    "G4": 391.9954,
    "Ab4": 415.3047,
    "A4": 440.0000,
    "Bb4": 466.1638,
    "B4": 493.8833,
    "C5": 523.2511,
    "D5": 587.3295,
    "E5": 659.2551,
    "F5": 698.4565,
    "G5": 783.9909,
    "A5": 880.0000,
    "B5": 987.7666,
    "C6": 1046.5023,
    "D6": 1174.6591,
    "E6": 1318.5102,
    "A6": 1760.0000,
    "B6": 1975.5332,
}


# ---------------------------------------------------------------------------
# Precomputed Harmonic Wavetables
# ---------------------------------------------------------------------------
def _build_wavetable(harmonics: list[tuple[int, float, float]]) -> list[float]:
    """Build a normalized 4096-sample single-cycle wavetable."""
    tab = [0.0] * TABLE_SIZE
    inv_n = TWO_PI / TABLE_SIZE
    for i in range(TABLE_SIZE):
        theta = i * inv_n
        v = 0.0
        for h, amp, ph in harmonics:
            v += amp * math.sin(h * theta + ph)
        tab[i] = v
    peak = max(abs(x) for x in tab) or 1.0
    inv_p = 1.0 / peak
    return [x * inv_p for x in tab]


TAB_SINE = _build_wavetable([(1, 1.0, 0.0)])

# Warm dark cello / tagelharpa bow body
TAB_BOW_DARK = _build_wavetable([
    (1, 1.00, 0.00),
    (2, 0.62, 0.25),
    (3, 0.42, 0.60),
    (4, 0.24, 1.05),
    (5, 0.14, 0.35),
    (6, 0.08, 1.40),
    (7, 0.04, 0.80),
])

# Bright bowed tagelharpa / horsehair bite
TAB_BOW_BRIGHT = _build_wavetable([
    (1, 1.00, 0.00),
    (2, 0.78, 0.18),
    (3, 0.64, 0.52),
    (4, 0.46, 0.90),
    (5, 0.36, 0.22),
    (6, 0.26, 1.35),
    (7, 0.19, 0.70),
    (8, 0.14, 2.05),
    (9, 0.10, 0.45),
    (10, 0.07, 1.60),
    (11, 0.05, 0.95),
    (12, 0.035, 2.30),
])

# Warm mellow horn (low pressure)
TAB_HORN_DARK = _build_wavetable([
    (1, 1.00, 0.00),
    (2, 0.72, 0.12),
    (3, 0.48, 0.28),
    (4, 0.25, 0.45),
    (5, 0.12, 0.70),
    (6, 0.06, 0.95),
])

# Brassy resonant Gjallarhorn / trailer braam (high pressure, formant bloom 2..7)
TAB_HORN_BRASS = _build_wavetable([
    (1, 0.90, 0.00),
    (2, 1.00, 0.15),
    (3, 0.92, 0.35),
    (4, 0.78, 0.62),
    (5, 0.64, 0.90),
    (6, 0.50, 1.25),
    (7, 0.38, 0.45),
    (8, 0.28, 1.70),
    (9, 0.20, 0.85),
    (10, 0.14, 2.10),
    (11, 0.09, 1.15),
    (12, 0.06, 2.45),
    (13, 0.04, 0.60),
])

# Warm golden bell / Bifrost harmonic table
TAB_BELL = _build_wavetable([
    (1, 1.00, 0.00),
    (2, 0.55, 0.10),
    (3, 0.34, 0.40),
    (4, 0.18, 0.80),
    (6, 0.11, 1.20),
    (8, 0.05, 1.60),
])


# ---------------------------------------------------------------------------
# Buffer & Mixing Utilities
# ---------------------------------------------------------------------------
def make_stereo(duration_s: float) -> tuple[list[float], list[float]]:
    n = int(round(duration_s * SR))
    return [0.0] * n, [0.0] * n


def pan_gains(pan: float) -> tuple[float, float]:
    """Equal-power stereo pan in [-1.0, +1.0]."""
    p = max(-1.0, min(1.0, pan))
    angle = (p + 1.0) * (math.pi * 0.25)
    return math.cos(angle), math.sin(angle)


def stamp_mono(
    buf_l: list[float],
    buf_r: list[float],
    src: list[float],
    start_s: float,
    gain: float = 1.0,
    pan: float = 0.0,
) -> None:
    """Mix a mono sample buffer into stereo timeline buffers at start_s."""
    idx0 = int(start_s * SR)
    n_dst = len(buf_l)
    n_src = len(src)
    if idx0 >= n_dst or idx0 + n_src <= 0:
        return
    src_off = 0
    if idx0 < 0:
        src_off = -idx0
        idx0 = 0
    count = min(n_src - src_off, n_dst - idx0)
    if count <= 0:
        return
    gl, gr = pan_gains(pan)
    gl *= gain
    gr *= gain
    for i in range(count):
        v = src[src_off + i]
        j = idx0 + i
        buf_l[j] += v * gl
        buf_r[j] += v * gr


def stamp_stereo(
    buf_l: list[float],
    buf_r: list[float],
    src_l: list[float],
    src_r: list[float],
    start_s: float,
    gain: float = 1.0,
) -> None:
    """Mix a stereo sample buffer into stereo timeline buffers at start_s."""
    idx0 = int(start_s * SR)
    n_dst = len(buf_l)
    n_src = len(src_l)
    if idx0 >= n_dst or idx0 + n_src <= 0:
        return
    src_off = 0
    if idx0 < 0:
        src_off = -idx0
        idx0 = 0
    count = min(n_src - src_off, n_dst - idx0)
    if count <= 0:
        return
    for i in range(count):
        j = idx0 + i
        k = src_off + i
        buf_l[j] += src_l[k] * gain
        buf_r[j] += src_r[k] * gain


def apply_silence_drop(
    buf_l: list[float],
    buf_r: list[float],
    drop_start_s: float,
    drop_end_s: float,
    fade_down_s: float = 0.055,
    fade_up_s: float = 0.015,
    floor_gain: float = 0.0025,
) -> None:
    """Smooth dramatic silence drop with zero clicks right before climax slam."""
    n = len(buf_l)
    i_start = max(0, int((drop_start_s - fade_down_s) * SR))
    i_silent = max(i_start, int(drop_start_s * SR))
    i_resume = min(n, int(drop_end_s * SR))
    i_full = min(n, int((drop_end_s + fade_up_s) * SR))

    d_down = max(1, i_silent - i_start)
    for i in range(i_start, min(n, i_silent)):
        t = (i - i_start) / d_down
        g = floor_gain + (1.0 - floor_gain) * 0.5 * (1.0 + math.cos(math.pi * t))
        buf_l[i] *= g
        buf_r[i] *= g

    # Gentle residual tail decay inside silence drop
    d_mid = max(1, i_resume - i_silent)
    for i in range(i_silent, i_resume):
        t = (i - i_silent) / d_mid
        g = floor_gain * (1.0 - 0.85 * t)
        buf_l[i] *= g
        buf_r[i] *= g

    d_up = max(1, i_full - i_resume)
    for i in range(i_resume, i_full):
        t = (i - i_resume) / d_up
        g = floor_gain * 0.15 + (1.0 - floor_gain * 0.15) * 0.5 * (1.0 - math.cos(math.pi * t))
        buf_l[i] *= g
        buf_r[i] *= g


# ---------------------------------------------------------------------------
# Continuous Instrument Synthesizers (Wavetable + Block-Rate Envelopes)
# ---------------------------------------------------------------------------
def add_bowed_swell(
    buf_l: list[float],
    buf_r: list[float],
    start_s: float,
    dur_s: float,
    freq: float,
    amp: float = 0.25,
    attack_s: float = 0.35,
    release_s: float = 0.55,
    brightness: float = 0.45,
    detune_pct: float = 0.0024,
    vib_rate: float = 4.6,
    vib_depth: float = 0.0032,
    pan: float = 0.0,
    bow_noise: float = 0.015,
    rng: random.Random | None = None,
) -> None:
    """Rich stereo bowed cello / tagelharpa note or drone with breathing LFO."""
    n_dst = len(buf_l)
    i0 = max(0, int(start_s * SR))
    i1 = min(n_dst, int((start_s + dur_s) * SR))
    total = i1 - i0
    if total <= 16:
        return

    dark = TAB_BOW_DARK
    bright = TAB_BOW_BRIGHT
    mask = TABLE_MASK
    ts_sr = TABLE_SIZE / SR

    gl, gr = pan_gains(pan)
    # Slight stereo spread even when centered
    gl_a = gl * 0.72 + gr * 0.28
    gr_a = gr * 0.72 + gl * 0.28
    gl_b = gl * 0.28 + gr * 0.72
    gr_b = gr * 0.28 + gl * 0.72

    atk_n = max(1, int(attack_s * SR))
    rel_n = max(1, int(release_s * SR))
    if atk_n + rel_n > total:
        scale = total / (atk_n + rel_n)
        atk_n = max(1, int(atk_n * scale))
        rel_n = max(1, int(rel_n * scale))
    rel_start = total - rel_n

    ph_a = (rng.random() if rng else 0.13) * TABLE_SIZE
    ph_b = (rng.random() if rng else 0.67) * TABLE_SIZE
    f_a = freq * (1.0 - detune_pct)
    f_b = freq * (1.0 + detune_pct)

    # Lowpass filter state for subtle bow rosin breath
    ns_lp = 0.0
    ns_alpha = min(0.35, (freq * 3.5) / SR)
    use_noise = bow_noise > 0.0 and rng is not None
    rand_fn = rng.random if rng is not None else None

    block = 64
    inv_sr = 1.0 / SR
    lfo_ph = (rng.random() if rng else 0.2) * TWO_PI

    for blk_start in range(0, total, block):
        blk_end = min(total, blk_start + block)
        t_mid = (blk_start + (blk_end - blk_start) * 0.5) * inv_sr

        # Smooth half-cosine attack / sustain / release
        pos = blk_start + 32
        if pos < atk_n:
            env = 0.5 * (1.0 - math.cos(math.pi * (pos / atk_n)))
        elif pos >= rel_start:
            env = 0.5 * (1.0 + math.cos(math.pi * min(1.0, (pos - rel_start) / rel_n)))
        else:
            env = 1.0

        # Breathing slow modulation + subtle vibrato
        breath = 0.88 + 0.12 * math.sin(TWO_PI * 0.23 * t_mid + lfo_ph)
        vib = 1.0 + vib_depth * math.sin(TWO_PI * vib_rate * t_mid) * min(1.0, t_mid * 1.4)
        br = max(0.0, min(1.0, brightness * (0.65 + 0.35 * env) * breath))
        dk = 1.0 - br

        inc_a = f_a * vib * ts_sr
        inc_b = f_b * (2.0 - vib) * ts_sr  # counter-phase vibrato for lush width
        g_blk = amp * env * breath

        for k in range(blk_start, blk_end):
            ia = int(ph_a) & mask
            ib = int(ph_b) & mask
            va = dark[ia] * dk + bright[ia] * br
            vb = dark[ib] * dk + bright[ib] * br
            if use_noise:
                raw_n = (rand_fn() * 2.0 - 1.0)
                ns_lp += ns_alpha * (raw_n - ns_lp)
                n_val = ns_lp * bow_noise
                va += n_val
                vb -= n_val * 0.8
            ph_a += inc_a
            ph_b += inc_b
            j = i0 + k
            buf_l[j] += (va * gl_a + vb * gl_b) * g_blk
            buf_r[j] += (va * gr_a + vb * gr_b) * g_blk


def add_warhorn(
    buf_l: list[float],
    buf_r: list[float],
    start_s: float,
    dur_s: float,
    freq: float,
    amp: float = 0.45,
    scoop_ratio: float = 0.90,
    scoop_s: float = 0.20,
    attack_s: float = 0.16,
    release_s: float = 0.65,
    brightness: float = 0.88,
    grit: float = 1.55,
    pan: float = 0.0,
    add_sub: bool = True,
    rng: random.Random | None = None,
) -> None:
    """Epic resonant Norse Gjallarhorn / low-brass trailer swell."""
    n_dst = len(buf_l)
    i0 = max(0, int(start_s * SR))
    i1 = min(n_dst, int((start_s + dur_s) * SR))
    total = i1 - i0
    if total <= 16:
        return

    dark = TAB_HORN_DARK
    brass = TAB_HORN_BRASS
    sine = TAB_SINE
    mask = TABLE_MASK
    ts_sr = TABLE_SIZE / SR
    inv_sr = 1.0 / SR
    gl, gr = pan_gains(pan)

    atk_n = max(1, int(attack_s * SR))
    rel_n = max(1, int(release_s * SR))
    if atk_n + rel_n > total:
        sc = total / (atk_n + rel_n)
        atk_n = max(1, int(atk_n * sc))
        rel_n = max(1, int(rel_n * sc))
    rel_start = total - rel_n

    ph1 = 0.0
    ph2 = 1024.0
    ph_sub = 0.0
    ph_fifth = 512.0
    ns_lp = 0.0
    rand_fn = rng.random if rng is not None else None
    inv_tanh_grit = 1.0 / math.tanh(grit) if grit > 0.05 else 1.0

    block = 64
    for blk_start in range(0, total, block):
        blk_end = min(total, blk_start + block)
        pos = blk_start + 32
        t = pos * inv_sr

        if pos < atk_n:
            env = 0.5 * (1.0 - math.cos(math.pi * (pos / atk_n)))
        elif pos >= rel_start:
            env = 0.5 * (1.0 + math.cos(math.pi * min(1.0, (pos - rel_start) / rel_n)))
        else:
            env = 1.0

        # Pitch scoop into resonant lock + slow monumental breath vibrato
        if t < scoop_s and scoop_s > 0.0:
            u = t / scoop_s
            pitch_mult = scoop_ratio + (1.0 - scoop_ratio) * (1.0 - (1.0 - u) ** 2.6)
        else:
            pitch_mult = 1.0 + 0.0028 * math.sin(TWO_PI * 3.8 * (t - scoop_s)) * min(1.0, (t - scoop_s) * 1.5)

        br = max(0.0, min(1.0, brightness * (env ** 1.25)))
        dk = 1.0 - br
        breath_amp = 0.06 * math.exp(-t * 3.2)

        f_now = freq * pitch_mult
        inc1 = f_now * 0.9978 * ts_sr
        inc2 = f_now * 1.0022 * ts_sr
        inc_sub = (f_now * 0.5) * ts_sr
        inc_5 = (f_now * 1.4985) * ts_sr
        g_blk = amp * env

        for k in range(blk_start, blk_end):
            i1_t = int(ph1) & mask
            i2_t = int(ph2) & mask
            v1 = dark[i1_t] * dk + brass[i1_t] * br
            v2 = dark[i2_t] * dk + brass[i2_t] * br
            v5 = dark[int(ph_fifth) & mask] * 0.22 * br
            vs = sine[int(ph_sub) & mask] * 0.36 if add_sub else 0.0

            b_ns = 0.0
            if rand_fn is not None:
                ns_lp += 0.14 * ((rand_fn() * 2.0 - 1.0) - ns_lp)
                b_ns = ns_lp * breath_amp

            raw_l = v1 * 0.72 + v2 * 0.28 + v5 + vs + b_ns
            raw_r = v2 * 0.72 + v1 * 0.28 + v5 + vs - b_ns * 0.7

            if grit > 0.05:
                raw_l = math.tanh(raw_l * grit) * inv_tanh_grit
                raw_r = math.tanh(raw_r * grit) * inv_tanh_grit

            ph1 += inc1
            ph2 += inc2
            ph_sub += inc_sub
            ph_fifth += inc_5

            j = i0 + k
            buf_l[j] += raw_l * g_blk * gl
            buf_r[j] += raw_r * g_blk * gr


def add_filtered_noise_bed(
    buf_l: list[float],
    buf_r: list[float],
    start_s: float,
    dur_s: float,
    amp: float,
    cutoff_fn,
    q: float = 0.7,
    mode: str = "lp",
    pan_fn=None,
    env_fn=None,
    rng: random.Random | None = None,
) -> None:
    """State-variable filtered stereo noise texture (ocean surf, wind, risers, fire)."""
    n_dst = len(buf_l)
    i0 = max(0, int(start_s * SR))
    i1 = min(n_dst, int((start_s + dur_s) * SR))
    total = i1 - i0
    if total <= 16:
        return
    if rng is None:
        rng = random.Random(101)
    rand_fn = rng.random
    inv_sr = 1.0 / SR
    inv_dur = 1.0 / max(1e-6, dur_s)

    lp_l = bp_l = 0.0
    lp_r = bp_r = 0.0
    damp = 1.0 / max(0.5, q)
    block = 64

    for blk_start in range(0, total, block):
        blk_end = min(total, blk_start + block)
        t_local = (blk_start + 32) * inv_sr
        u = min(1.0, max(0.0, t_local * inv_dur))
        fc = max(35.0, min(11500.0, float(cutoff_fn(t_local, u))))
        f = 2.0 * math.sin(math.pi * fc * inv_sr)
        if f > 1.25:
            f = 1.25

        e = float(env_fn(t_local, u)) if env_fn is not None else (
            min(1.0, t_local / 0.12) * min(1.0, (dur_s - t_local) / 0.12)
        )
        p = float(pan_fn(t_local, u)) if pan_fn is not None else 0.0
        gl, gr = pan_gains(p)
        gl *= amp * e
        gr *= amp * e

        for k in range(blk_start, blk_end):
            in_l = rand_fn() * 2.0 - 1.0
            in_r = rand_fn() * 2.0 - 1.0

            hp_l = in_l - lp_l - damp * bp_l
            bp_l += f * hp_l
            lp_l += f * bp_l

            hp_r = in_r - lp_r - damp * bp_r
            bp_r += f * hp_r
            lp_r += f * bp_r

            if mode == "lp":
                ol, or_ = lp_l, lp_r
            elif mode == "bp":
                ol, or_ = bp_l, bp_r
            else:
                ol, or_ = hp_l, hp_r

            j = i0 + k
            buf_l[j] += ol * gl
            buf_r[j] += or_ * gr


# ---------------------------------------------------------------------------
# Cached Percussive, Plucked, & Bell Voice Generators
# ---------------------------------------------------------------------------
def synth_taiko(
    f_start: float = 118.0,
    f_end: float = 46.0,
    dur_s: float = 0.72,
    punch: float = 1.45,
    rng: random.Random | None = None,
) -> list[float]:
    """Deep Viking war-drum / taiko hit with membrane drop + wooden beater transient."""
    n = int(dur_s * SR)
    out = [0.0] * n
    r = rng or random.Random(7)
    ph1 = 0.0
    ph2 = 0.0
    ns_lp = 0.0
    inv_sr = 1.0 / SR
    inv_tanh = 1.0 / math.tanh(punch)
    atk_n = max(1, int(0.0022 * SR))

    for i in range(n):
        t = i * inv_sr
        # Membrane pitch glide
        f_now = f_end + (f_start - f_end) * math.exp(-t * 28.0)
        ph1 += TWO_PI * f_now * inv_sr
        ph2 += TWO_PI * (f_now * 1.59) * inv_sr

        body = math.sin(ph1) * math.exp(-t * 5.2)
        overtone = 0.34 * math.sin(ph2) * math.exp(-t * 14.0)

        # Wooden beater transient
        raw = r.random() * 2.0 - 1.0
        ns_lp += 0.24 * (raw - ns_lp)
        beater = ns_lp * 0.65 * math.exp(-t * 95.0)

        v = math.tanh((body + overtone + beater) * punch) * inv_tanh
        if i < atk_n:
            v *= i / atk_n
        elif i > n - 480:
            v *= (n - i) / 480.0
        out[i] = v
    return out


def synth_frame_drum(
    f_start: float = 162.0,
    f_end: float = 84.0,
    dur_s: float = 0.36,
    rng: random.Random | None = None,
) -> list[float]:
    """Warm Norse frame drum / bodhran hand hit."""
    n = int(dur_s * SR)
    out = [0.0] * n
    r = rng or random.Random(11)
    ph1 = 0.0
    ph2 = 0.0
    ns_lp = 0.0
    inv_sr = 1.0 / SR
    atk_n = max(1, int(0.002 * SR))

    for i in range(n):
        t = i * inv_sr
        f_now = f_end + (f_start - f_end) * math.exp(-t * 38.0)
        ph1 += TWO_PI * f_now * inv_sr
        ph2 += TWO_PI * (f_now * 2.13) * inv_sr
        raw = r.random() * 2.0 - 1.0
        ns_lp += 0.32 * (raw - ns_lp)
        skin = ns_lp * 0.42 * math.exp(-t * 68.0)
        v = (math.sin(ph1) * math.exp(-t * 10.5) + 0.25 * math.sin(ph2) * math.exp(-t * 22.0) + skin)
        v = math.tanh(v * 1.2)
        if i < atk_n:
            v *= i / atk_n
        elif i > n - 320:
            v *= (n - i) / 320.0
        out[i] = v
    return out


def synth_tom(
    freq: float = 110.0,
    dur_s: float = 0.28,
    rng: random.Random | None = None,
) -> list[float]:
    """Tight adrenaline sprint tom drum."""
    n = int(dur_s * SR)
    out = [0.0] * n
    r = rng or random.Random(17)
    ph1 = 0.0
    ph2 = 0.0
    ns_lp = 0.0
    inv_sr = 1.0 / SR
    atk_n = max(1, int(0.0018 * SR))

    for i in range(n):
        t = i * inv_sr
        f_now = freq * (1.0 + 0.65 * math.exp(-t * 48.0))
        ph1 += TWO_PI * f_now * inv_sr
        ph2 += TWO_PI * (f_now * 1.62) * inv_sr
        raw = r.random() * 2.0 - 1.0
        ns_lp += 0.38 * (raw - ns_lp)
        click = ns_lp * 0.50 * math.exp(-t * 130.0)
        v = math.tanh((math.sin(ph1) * math.exp(-t * 13.0) + 0.28 * math.sin(ph2) * math.exp(-t * 26.0) + click) * 1.3)
        if i < atk_n:
            v *= i / atk_n
        elif i > n - 240:
            v *= (n - i) / 240.0
        out[i] = v
    return out


def synth_rim_clack(freq: float = 680.0, dur_s: float = 0.11, rng: random.Random | None = None) -> list[float]:
    """Crisp wooden rim / timber hammer knock."""
    n = int(dur_s * SR)
    out = [0.0] * n
    r = rng or random.Random(23)
    inv_sr = 1.0 / SR
    ns_bp = 0.0
    atk_n = max(1, int(0.001 * SR))
    for i in range(n):
        t = i * inv_sr
        raw = r.random() * 2.0 - 1.0
        ns_bp = 0.65 * ns_bp + 0.35 * raw
        wood = (
            math.sin(TWO_PI * freq * t) * math.exp(-t * 48.0)
            + 0.55 * math.sin(TWO_PI * freq * 1.87 * t) * math.exp(-t * 72.0)
            + 0.45 * ns_bp * math.exp(-t * 110.0)
        )
        v = math.tanh(wood * 1.2)
        if i < atk_n:
            v *= i / atk_n
        elif i > n - 120:
            v *= (n - i) / 120.0
        out[i] = v
    return out


def synth_iron_clank(base_freq: float = 520.0, dur_s: float = 0.32, rng: random.Random | None = None) -> list[float]:
    """Heavy metallic hammer / iron trap gear clank."""
    n = int(dur_s * SR)
    out = [0.0] * n
    r = rng or random.Random(29)
    inv_sr = 1.0 / SR
    ratios = (1.0, 1.89, 2.76, 4.13, 5.68, 7.21)
    decays = (16.0, 22.0, 28.0, 38.0, 52.0, 68.0)
    amps = (0.55, 0.45, 0.38, 0.28, 0.18, 0.12)
    atk_n = max(1, int(0.0012 * SR))
    for i in range(n):
        t = i * inv_sr
        s = 0.0
        for ratio, dec, a in zip(ratios, decays, amps):
            s += a * math.sin(TWO_PI * base_freq * ratio * t) * math.exp(-t * dec)
        s += (r.random() * 2.0 - 1.0) * 0.45 * math.exp(-t * 160.0)
        v = math.tanh(s * 1.35)
        if i < atk_n:
            v *= i / atk_n
        elif i > n - 240:
            v *= (n - i) / 240.0
        out[i] = v
    return out


def synth_heartbeat(dur_s: float = 0.48) -> list[float]:
    """Deep cinematic lub-dub heartbeat."""
    n = int(dur_s * SR)
    out = [0.0] * n
    inv_sr = 1.0 / SR
    for i in range(n):
        t = i * inv_sr
        # Lub at t=0.0
        f1 = 44.0 + 36.0 * math.exp(-t * 28.0)
        e1 = math.exp(-t * 14.0) * min(1.0, t / 0.008)
        v1 = math.sin(TWO_PI * f1 * t) * e1
        # Dub at t=0.175
        v2 = 0.0
        if t >= 0.175:
            td = t - 0.175
            f2 = 38.0 + 28.0 * math.exp(-td * 32.0)
            e2 = math.exp(-td * 16.0) * min(1.0, td / 0.008)
            v2 = 0.72 * math.sin(TWO_PI * f2 * td) * e2
        v = math.tanh((v1 + v2) * 1.3)
        if i > n - 320:
            v *= (n - i) / 320.0
        out[i] = v
    return out


def synth_runic_tick(high: bool = True, rng: random.Random | None = None) -> list[float]:
    """Crisp stone-and-wood runic clock tick/tock with eerie crystalline ring."""
    dur_s = 0.18
    n = int(dur_s * SR)
    out = [0.0] * n
    r = rng or random.Random(31)
    inv_sr = 1.0 / SR
    f_wood = 1120.0 if high else 840.0
    f_rune = 2349.3 if high else 1760.0  # D7 / A6 ghostly ping
    atk_n = max(1, int(0.0008 * SR))
    for i in range(n):
        t = i * inv_sr
        click = (r.random() * 2.0 - 1.0) * 0.55 * math.exp(-t * 220.0)
        wood = 0.75 * math.sin(TWO_PI * f_wood * t) * math.exp(-t * 68.0)
        rune = 0.24 * math.sin(TWO_PI * f_rune * t) * math.exp(-t * 24.0)
        v = math.tanh((click + wood + rune) * 1.1)
        if i < atk_n:
            v *= i / atk_n
        elif i > n - 180:
            v *= (n - i) / 180.0
        out[i] = v
    return out


def synth_pluck(
    freq: float,
    dur_s: float = 0.78,
    damping: float = 0.9935,
    brightness: float = 0.58,
    rng: random.Random | None = None,
) -> list[float]:
    """Karplus-Strong acoustic Nordic lyre / tavern pizzicato string pluck."""
    n = int(dur_s * SR)
    out = [0.0] * n
    r = rng or random.Random(int(freq * 100))
    period = max(4, int(round(SR / freq)))
    # Filtered noise burst initialization for warm woody pluck
    ring = [0.0] * period
    lp = 0.0
    a = max(0.15, min(0.95, brightness))
    for k in range(period):
        lp += a * ((r.random() * 2.0 - 1.0) - lp)
        ring[k] = lp
    # Remove DC from initial delay line
    mean = sum(ring) / period
    for k in range(period):
        ring[k] -= mean

    # Subtle body resonance + smooth Karplus-Strong loop
    idx = 0
    prev = ring[-1]
    body_lp = 0.0
    atk_n = max(1, int(0.002 * SR))
    tail_n = min(n // 3, int(0.05 * SR))
    for i in range(n):
        cur = ring[idx]
        nxt = damping * 0.5 * (cur + prev)
        ring[idx] = nxt
        prev = cur
        idx += 1
        if idx >= period:
            idx = 0
        # Gentle warmth blend
        body_lp += 0.25 * (cur - body_lp)
        v = cur * 0.72 + body_lp * 0.45
        if i < atk_n:
            v *= i / atk_n
        elif i > n - tail_n:
            v *= (n - i) / tail_n
        out[i] = v

    peak = max(abs(x) for x in out) or 1.0
    inv_p = 1.0 / peak
    return [x * inv_p for x in out]


def synth_bell_chime(freq: float, dur_s: float = 1.85) -> list[float]:
    """Shimmering golden Bifrost bell/harp chime."""
    n = int(dur_s * SR)
    out = [0.0] * n
    inv_sr = 1.0 / SR
    partials = (
        (1.000, 0.70, 1.9),
        (2.000, 0.42, 3.1),
        (2.998, 0.28, 4.4),
        (4.006, 0.16, 6.2),
        (5.992, 0.09, 8.8),
        (8.015, 0.04, 12.0),
    )
    atk_n = max(1, int(0.004 * SR))
    tail_n = int(0.18 * SR)
    for i in range(n):
        t = i * inv_sr
        v = 0.0
        for ratio, a, dec in partials:
            v += a * math.sin(TWO_PI * freq * ratio * t) * math.exp(-t * dec)
        # Subtle shimmering amplitude beat
        v *= (0.94 + 0.06 * math.sin(TWO_PI * 5.2 * t))
        if i < atk_n:
            v *= 0.5 * (1.0 - math.cos(math.pi * (i / atk_n)))
        elif i > n - tail_n:
            v *= 0.5 * (1.0 + math.cos(math.pi * ((i - (n - tail_n)) / tail_n)))
        out[i] = v
    peak = max(abs(x) for x in out) or 1.0
    inv_p = 1.0 / peak
    return [x * inv_p for x in out]


def synth_sub_drop(
    f_start: float = 96.0,
    f_end: float = 34.0,
    dur_s: float = 1.6,
    punch: float = 1.6,
) -> list[float]:
    """Cinematic sub-bass trailer impact drop."""
    n = int(dur_s * SR)
    out = [0.0] * n
    inv_sr = 1.0 / SR
    ph = 0.0
    atk_n = max(1, int(0.004 * SR))
    inv_t = 1.0 / math.tanh(punch)
    for i in range(n):
        t = i * inv_sr
        f_now = f_end + (f_start - f_end) * math.exp(-t * 9.5)
        ph += TWO_PI * f_now * inv_sr
        env = math.exp(-t * 2.35)
        v = math.tanh((math.sin(ph) + 0.25 * math.sin(ph * 2.0) * math.exp(-t * 6.0)) * punch) * inv_t * env
        if i < atk_n:
            v *= i / atk_n
        elif i > n - 1200:
            v *= (n - i) / 1200.0
        out[i] = v
    return out


# ---------------------------------------------------------------------------
# Mastering Chain: Stereo Early Reflections / Fjord Reverb, DC Block,
# Smooth Edge Fades, Warm Tanh Soft-Clip, and -1.5 dBFS Normalization
# ---------------------------------------------------------------------------
def apply_fjord_reverb(
    buf_l: list[float],
    buf_r: list[float],
    wet: float = 0.26,
    long_fjord: bool = False,
) -> None:
    """Fast stereo early reflections + warm low-pass damped fjord hall taps."""
    n = len(buf_l)
    # Asymmetric prime-like delay lengths in samples (48kHz)
    if long_fjord:
        taps_l = (
            (int(0.017 * SR), 0.34),
            (int(0.041 * SR), 0.28),
            (int(0.083 * SR), 0.23),
            (int(0.163 * SR), 0.19),
            (int(0.293 * SR), 0.14),
            (int(0.467 * SR), 0.09),
        )
        taps_r = (
            (int(0.023 * SR), 0.34),
            (int(0.053 * SR), 0.28),
            (int(0.097 * SR), 0.23),
            (int(0.191 * SR), 0.19),
            (int(0.331 * SR), 0.14),
            (int(0.521 * SR), 0.09),
        )
    else:
        taps_l = (
            (int(0.013 * SR), 0.42),
            (int(0.029 * SR), 0.33),
            (int(0.059 * SR), 0.24),
            (int(0.107 * SR), 0.17),
            (int(0.181 * SR), 0.11),
        )
        taps_r = (
            (int(0.019 * SR), 0.42),
            (int(0.037 * SR), 0.33),
            (int(0.067 * SR), 0.24),
            (int(0.127 * SR), 0.17),
            (int(0.211 * SR), 0.11),
        )

    # Pre-warm lowpass copies of the dry bus for natural dark stone/fjord reflections
    src_l = [0.0] * n
    src_r = [0.0] * n
    lp_l = 0.0
    lp_r = 0.0
    alpha = 0.28  # ~2.7 kHz dark warm room damping
    for i in range(n):
        lp_l += alpha * (buf_l[i] - lp_l)
        lp_r += alpha * (buf_r[i] - lp_r)
        src_l[i] = lp_l
        src_r[i] = lp_r

    # Add cross-coupled stereo taps
    for d, g in taps_l:
        if d < n:
            gl = g * wet * 0.78
            gr = g * wet * 0.22
            for i in range(d, n):
                v = src_l[i - d]
                buf_l[i] += v * gl
                buf_r[i] += v * gr

    for d, g in taps_r:
        if d < n:
            gr = g * wet * 0.78
            gl = g * wet * 0.22
            for i in range(d, n):
                v = src_r[i - d]
                buf_r[i] += v * gr
                buf_l[i] += v * gl


def master_and_write_wav(
    path: Path,
    buf_l: list[float],
    buf_r: list[float],
    fade_in_s: float = 0.04,
    fade_out_s: float = 0.25,
    reverb_wet: float = 0.24,
    long_fjord: bool = False,
    drive: float = 1.35,
) -> dict[str, float]:
    """Master stereo buffer (reverb, DC block, fades, tanh soft-clip, -1.5 dBFS norm) & write WAV."""
    n = len(buf_l)

    if reverb_wet > 0.0:
        apply_fjord_reverb(buf_l, buf_r, wet=reverb_wet, long_fjord=long_fjord)

    # 1-pole DC blocker (~11 Hz) + gentle analog warmth lowpass (~15 kHz)
    prev_xl = prev_yl = 0.0
    prev_xr = prev_yr = 0.0
    lp_l = lp_r = 0.0
    r_dc = 0.9985
    lp_a = 0.78
    for i in range(n):
        xl = buf_l[i]
        yl = xl - prev_xl + r_dc * prev_yl
        prev_xl = xl
        prev_yl = yl
        lp_l += lp_a * (yl - lp_l)
        buf_l[i] = lp_l

        xr = buf_r[i]
        yr = xr - prev_xr + r_dc * prev_yr
        prev_xr = xr
        prev_yr = yr
        lp_r += lp_a * (yr - lp_r)
        buf_r[i] = lp_r

    # Smooth half-cosine fade-in & fade-out (zero edge clicks)
    fi_n = min(n // 2, max(1, int(fade_in_s * SR)))
    fo_n = min(n // 2, max(1, int(fade_out_s * SR)))
    for i in range(fi_n):
        g = 0.5 * (1.0 - math.cos(math.pi * (i / fi_n)))
        buf_l[i] *= g
        buf_r[i] *= g
    fo_start = n - fo_n
    for i in range(fo_n):
        g = 0.5 * (1.0 + math.cos(math.pi * (i / fo_n)))
        j = fo_start + i
        buf_l[j] *= g
        buf_r[j] *= g

    # Pre-normalize gently before tanh so saturation response is consistent across stems
    raw_peak = 0.0
    for i in range(n):
        al = abs(buf_l[i])
        ar = abs(buf_r[i])
        if al > raw_peak:
            raw_peak = al
        if ar > raw_peak:
            raw_peak = ar
    if raw_peak < 1e-9:
        raw_peak = 1.0

    pre_scale = drive / raw_peak
    tanh_fn = math.tanh
    sat_peak = 0.0
    for i in range(n):
        vl = tanh_fn(buf_l[i] * pre_scale)
        vr = tanh_fn(buf_r[i] * pre_scale)
        buf_l[i] = vl
        buf_r[i] = vr
        al = abs(vl)
        ar = abs(vr)
        if al > sat_peak:
            sat_peak = al
        if ar > sat_peak:
            sat_peak = ar

    # Remove any residual micro DC after soft clipping (symmetric, but safe check)
    mean_l = sum(buf_l) / n
    mean_r = sum(buf_r) / n
    if abs(mean_l) > 1e-6 or abs(mean_r) > 1e-6:
        for i in range(n):
            buf_l[i] -= mean_l
            buf_r[i] -= mean_r
        sat_peak = max(
            max(abs(x) for x in buf_l),
            max(abs(x) for x in buf_r),
        ) or 1.0

    # Peak normalize cleanly to -1.5 dBFS and quantize to 16-bit interleaved PCM
    norm = (TARGET_PEAK / sat_peak) * 32767.0
    pcm = array.array("h", [0]) * (2 * n)
    sum_sq = 0.0
    max_int = 0
    for i in range(n):
        il = int(round(buf_l[i] * norm))
        ir = int(round(buf_r[i] * norm))
        if il > 32767:
            il = 32767
        elif il < -32768:
            il = -32768
        if ir > 32767:
            ir = 32767
        elif ir < -32768:
            ir = -32768
        pcm[2 * i] = il
        pcm[2 * i + 1] = ir
        al = abs(il)
        ar = abs(ir)
        if al > max_int:
            max_int = al
        if ar > max_int:
            max_int = ar
        sum_sq += il * il + ir * ir

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    peak_dbfs = 20.0 * math.log10(max(1, max_int) / 32767.0)
    rms_dbfs = 20.0 * math.log10(math.sqrt(sum_sq / (2 * n)) / 32767.0 + 1e-12)
    return {
        "duration_s": n / SR,
        "peak_dbfs": peak_dbfs,
        "rms_dbfs": rms_dbfs,
        "size_bytes": path.stat().st_size,
    }


# ---------------------------------------------------------------------------
# Helper: Chord / Fifths Pad Stack
# ---------------------------------------------------------------------------
def add_norse_chord(
    buf_l: list[float],
    buf_r: list[float],
    start_s: float,
    dur_s: float,
    notes: list[str],
    amp: float = 0.22,
    attack_s: float = 0.4,
    release_s: float = 0.7,
    brightness: float = 0.52,
    rng: random.Random | None = None,
) -> None:
    count = len(notes)
    per_amp = amp / math.sqrt(max(1, count))
    for idx, n_name in enumerate(notes):
        pan = -0.35 + (0.70 * idx / max(1, count - 1)) if count > 1 else 0.0
        add_bowed_swell(
            buf_l,
            buf_r,
            start_s,
            dur_s,
            NOTE[n_name],
            amp=per_amp,
            attack_s=attack_s,
            release_s=release_s,
            brightness=brightness,
            pan=pan,
            rng=rng,
        )


# ---------------------------------------------------------------------------
# 1. score-suite.wav (49.0s) — Grand Anthology Arc
# ---------------------------------------------------------------------------
def gen_score_suite(out_dir: Path) -> tuple[str, dict[str, float]]:
    rng = random.Random(202601)
    dur = 49.0
    buf_l, buf_r = make_stereo(dur)

    # Pre-render reusable percussion & plucked voices
    taiko_big = synth_taiko(122.0, 44.0, 0.80, punch=1.55, rng=rng)
    taiko_mid = synth_taiko(138.0, 56.0, 0.55, punch=1.35, rng=rng)
    frame_lo = synth_frame_drum(156.0, 82.0, 0.36, rng=rng)
    frame_hi = synth_frame_drum(210.0, 118.0, 0.26, rng=rng)
    tom_d = synth_tom(NOTE["D3"], 0.26, rng=rng)
    tom_a = synth_tom(NOTE["A2"], 0.28, rng=rng)
    tom_g = synth_tom(NOTE["G2"], 0.30, rng=rng)
    rim = synth_rim_clack(710.0, 0.10, rng=rng)
    hb = synth_heartbeat(0.48)
    sub_slam = synth_sub_drop(102.0, 34.0, 1.8, punch=1.65)
    plucks = {k: synth_pluck(NOTE[k], 0.85, 0.9945, 0.55, rng=rng) for k in ("D3", "F3", "G3", "A3", "C4", "D4", "E4", "F4", "A4")}

    # --- 0.0s to 7.0s: Quiet Bonfire Drone & Distant Lyre ---
    # Subtle warm bonfire ambience + crisp occasional hearth crackles
    add_filtered_noise_bed(
        buf_l, buf_r, 0.0, 9.5, amp=0.055,
        cutoff_fn=lambda t, u: 260.0 + 110.0 * math.sin(t * 1.9),
        q=0.9, mode="lp",
        env_fn=lambda t, u: min(1.0, t / 1.2) * (1.0 - max(0.0, (t - 7.0) / 2.5)),
        rng=rng,
    )
    for ct in (0.9, 1.75, 2.4, 3.15, 4.3, 5.1, 6.25):
        stamp_mono(buf_l, buf_r, rim, ct, gain=0.035, pan=rng.uniform(-0.5, 0.5))

    # Deep warm evolving cello / tagelharpa drone D2 / A2 / D3 across 0..38.0s
    add_bowed_swell(buf_l, buf_r, 0.0, 38.0, NOTE["D2"], amp=0.25, attack_s=1.8, release_s=0.3, brightness=0.38, pan=-0.12, bow_noise=0.014, rng=rng)
    add_bowed_swell(buf_l, buf_r, 0.6, 37.4, NOTE["A2"], amp=0.18, attack_s=2.4, release_s=0.3, brightness=0.35, pan=0.16, bow_noise=0.012, rng=rng)
    add_bowed_swell(buf_l, buf_r, 2.0, 36.0, NOTE["D3"], amp=0.14, attack_s=2.5, release_s=0.3, brightness=0.44, pan=-0.05, bow_noise=0.010, rng=rng)

    # Lonely Nordic lyre fifths opening (0.8s..6.8s)
    intro_lyre = [(1.0, "D4", -0.25), (2.1, "A3", 0.2), (3.2, "F4", -0.15), (4.3, "E4", 0.25), (5.4, "D4", 0.0), (6.1, "A3", -0.2)]
    for t_n, note, p in intro_lyre:
        stamp_mono(buf_l, buf_r, plucks[note], t_n, gain=0.22, pan=p)

    # --- 7.0s to 38.0s: 4-Act Driving Nordic Percussion & Harmonic Build ---
    beat = 60.0 / 112.0  # ~0.5357s per beat
    t = 7.0
    step = 0
    while t < 37.85:
        bar_pos = step % 8  # eighth-note grid
        if t < 15.0:
            # Act 1 (7..15s): Frame drum Norse pulse + subtle plucked ostinato
            if bar_pos == 0:
                stamp_mono(buf_l, buf_r, frame_lo, t, gain=0.48, pan=-0.12)
                stamp_mono(buf_l, buf_r, taiko_mid, t, gain=0.30, pan=0.05)
            elif bar_pos in (3, 6):
                stamp_mono(buf_l, buf_r, frame_lo, t, gain=0.36, pan=0.15)
            elif bar_pos in (2, 4, 7):
                stamp_mono(buf_l, buf_r, frame_hi, t, gain=0.24, pan=-0.22 if bar_pos == 2 else 0.22)
            # Playful plucked ostinato
            ost = ("D3", "A3", "F3", "A3", "G3", "A3", "E4", "C4")[bar_pos]
            stamp_mono(buf_l, buf_r, plucks[ost], t, gain=0.16, pan=-0.30 if bar_pos % 2 == 0 else 0.30)
        elif t < 23.0:
            # Act 2 (15..23s): Deeper taiko + tense heartbeat pulse
            if bar_pos == 0:
                stamp_mono(buf_l, buf_r, taiko_big, t, gain=0.58, pan=-0.06)
                stamp_mono(buf_l, buf_r, hb, t, gain=0.45, pan=0.0)
            elif bar_pos == 4:
                stamp_mono(buf_l, buf_r, taiko_mid, t, gain=0.46, pan=0.12)
            elif bar_pos in (3, 6, 7):
                stamp_mono(buf_l, buf_r, frame_lo, t, gain=0.34, pan=-0.20 if bar_pos == 3 else 0.24)
            if bar_pos in (2, 6):
                stamp_mono(buf_l, buf_r, rim, t, gain=0.16, pan=0.32)
        elif t < 30.5:
            # Act 3 (23..30.5s): Naval storm double-time war-drums
            if bar_pos in (0, 4):
                stamp_mono(buf_l, buf_r, taiko_big, t, gain=0.68, pan=-0.08 if bar_pos == 0 else 0.08)
            if bar_pos in (2, 3, 6, 7):
                stamp_mono(buf_l, buf_r, taiko_mid, t, gain=0.46, pan=-0.28 if bar_pos < 4 else 0.28)
            stamp_mono(buf_l, buf_r, frame_hi, t, gain=0.22, pan=0.35 if bar_pos % 2 else -0.35)
        else:
            # Act 4 (30.5..37.85s): Full Viking sprint barrage building to 38.0s drop
            ramp = 0.72 + 0.35 * ((t - 30.5) / 7.5)
            if bar_pos in (0, 4):
                stamp_mono(buf_l, buf_r, taiko_big, t, gain=0.72 * ramp, pan=0.0)
            tom_pick = (tom_d, tom_a, tom_g, tom_a)[bar_pos % 4]
            stamp_mono(buf_l, buf_r, tom_pick, t, gain=0.42 * ramp, pan=-0.38 + 0.25 * (bar_pos % 4))
            # 16th-note subdivisions in the final 3.5s
            if t > 34.3:
                stamp_mono(buf_l, buf_r, tom_a, t + beat * 0.25, gain=0.38 * ramp, pan=0.25 if bar_pos % 2 else -0.25)
                stamp_mono(buf_l, buf_r, rim, t + beat * 0.25, gain=0.18 * ramp, pan=-0.3)

        t += beat * 0.5
        step += 1

    # Harmonic chord progression across Acts 1..4
    act_chords = [
        (7.0, 4.0, ["D3", "A3", "F4"], 0.20, 0.45),
        (11.0, 4.0, ["C3", "G3", "E4"], 0.21, 0.48),
        (15.0, 4.0, ["Bb2", "F3", "D4"], 0.24, 0.54),
        (19.0, 4.0, ["A2", "E3", "C4", "A3"], 0.25, 0.60),
        (23.0, 3.8, ["D3", "A3", "F4"], 0.28, 0.66),
        (26.8, 3.7, ["G2", "D3", "B3", "G3"], 0.30, 0.70),  # Dorian bright lift!
        (30.5, 3.8, ["Bb2", "F3", "D4", "Bb3"], 0.33, 0.76),
        (34.3, 3.65, ["C3", "G3", "E4", "C4"], 0.38, 0.86),
    ]
    for st, dr, notes, a, br in act_chords:
        add_norse_chord(buf_l, buf_r, st, dr, notes, amp=a, attack_s=0.45, release_s=0.45, brightness=br, rng=rng)

    # Low brass swells in Act 3 & Act 4 + surging noise riser into 38.0s
    add_warhorn(buf_l, buf_r, 23.0, 3.5, NOTE["D2"], amp=0.28, brightness=0.72, pan=-0.2, rng=rng)
    add_warhorn(buf_l, buf_r, 30.5, 3.6, NOTE["Bb1"], amp=0.30, brightness=0.76, pan=0.2, rng=rng)
    add_warhorn(buf_l, buf_r, 34.3, 3.65, NOTE["C2"], amp=0.36, brightness=0.88, pan=0.0, rng=rng)
    add_filtered_noise_bed(
        buf_l, buf_r, 34.0, 4.0, amp=0.24,
        cutoff_fn=lambda t, u: 240.0 + 4200.0 * (u ** 2.3),
        q=1.8, mode="bp",
        env_fn=lambda t, u: (u ** 2.0) * (1.0 if u < 0.96 else max(0.0, (1.0 - u) / 0.04)),
        rng=rng,
    )

    # --- 38.0s to 38.6s: Dramatic 0.6s Silence Drop ---
    apply_silence_drop(buf_l, buf_r, drop_start_s=38.0, drop_end_s=38.6, fade_down_s=0.06, fade_up_s=0.015)

    # --- 38.6s to 49.0s: Massive Bifrost Warhorn & War-Drum Finale Swell ---
    stamp_mono(buf_l, buf_r, sub_slam, 38.60, gain=0.92, pan=0.0)
    stamp_mono(buf_l, buf_r, taiko_big, 38.60, gain=0.95, pan=0.0)

    # Massive layered Gjallarhorn call in D2 / A2 / D3
    add_warhorn(buf_l, buf_r, 38.60, 4.8, NOTE["D2"], amp=0.52, scoop_ratio=0.91, scoop_s=0.18, brightness=0.95, grit=1.7, pan=-0.12, rng=rng)
    add_warhorn(buf_l, buf_r, 38.80, 4.6, NOTE["A2"], amp=0.34, scoop_ratio=0.94, scoop_s=0.16, brightness=0.88, grit=1.5, pan=0.18, add_sub=False, rng=rng)
    add_warhorn(buf_l, buf_r, 43.2, 5.2, NOTE["D2"], amp=0.46, scoop_ratio=0.95, scoop_s=0.22, brightness=0.86, grit=1.55, pan=0.0, rng=rng)

    # Heroic Norse fifths chord swell & soaring bowed melody
    add_norse_chord(buf_l, buf_r, 38.60, 3.0, ["D2", "A2", "D3", "A3", "D4"], amp=0.44, attack_s=0.18, release_s=0.55, brightness=0.85, rng=rng)
    add_norse_chord(buf_l, buf_r, 41.40, 2.2, ["Bb2", "F3", "Bb3", "D4"], amp=0.40, attack_s=0.22, release_s=0.50, brightness=0.82, rng=rng)
    add_norse_chord(buf_l, buf_r, 43.40, 1.8, ["C3", "G3", "C4", "E4"], amp=0.42, attack_s=0.20, release_s=0.45, brightness=0.86, rng=rng)
    add_norse_chord(buf_l, buf_r, 45.00, 3.9, ["D2", "A2", "D3", "A3", "D4", "A4"], amp=0.48, attack_s=0.22, release_s=1.8, brightness=0.78, rng=rng)

    # Soaring tagelharpa melody on top
    finale_mel = [
        (38.75, 1.25, "D4"),
        (40.00, 0.70, "F4"),
        (40.70, 0.70, "G4"),
        (41.40, 1.90, "A4"),
        (43.40, 1.50, "C5"),
        (44.95, 3.60, "D5"),
    ]
    for st, dr, nt in finale_mel:
        add_bowed_swell(buf_l, buf_r, st, dr, NOTE[nt], amp=0.20, attack_s=0.12, release_s=0.45, brightness=0.82, pan=0.08, rng=rng)

    # Ceremonial finale war-drum cadence
    finale_hits = [
        (38.60, 0.95, 0.0), (39.15, 0.55, -0.25), (39.68, 0.75, 0.2),
        (40.22, 0.60, -0.2), (40.75, 0.85, 0.0), (41.30, 0.55, 0.25),
        (41.82, 0.80, -0.15), (42.35, 0.62, 0.22), (42.90, 0.88, 0.0),
        (43.42, 0.75, -0.22), (43.95, 0.78, 0.22), (44.48, 0.84, -0.12),
        (45.00, 1.00, 0.0),
    ]
    for ht, g, p in finale_hits:
        stamp_mono(buf_l, buf_r, taiko_big, ht, gain=g * 0.82, pan=p)
    stamp_mono(buf_l, buf_r, sub_slam, 45.00, gain=0.85, pan=0.0)

    # Subtle golden Bifrost chime shimmer on final resolve
    for idx, nt in enumerate(("D5", "A5", "D6")):
        ch = synth_bell_chime(NOTE[nt], 2.4)
        stamp_mono(buf_l, buf_r, ch, 45.05 + idx * 0.12, gain=0.14, pan=-0.3 + 0.3 * idx)

    stats = master_and_write_wav(
        out_dir / "score-suite.wav", buf_l, buf_r,
        fade_in_s=0.25, fade_out_s=1.4, reverb_wet=0.28, long_fjord=True, drive=1.38,
    )
    return "score-suite.wav", stats


# ---------------------------------------------------------------------------
# 2. score-prophunt.wav (35.0s) — Sneaky Tavern -> Stalk -> Chase -> Triumph
# ---------------------------------------------------------------------------
def gen_score_prophunt(out_dir: Path) -> tuple[str, dict[str, float]]:
    rng = random.Random(202602)
    dur = 35.0
    buf_l, buf_r = make_stereo(dur)

    frame_lo = synth_frame_drum(150.0, 80.0, 0.34, rng=rng)
    frame_hi = synth_frame_drum(220.0, 128.0, 0.22, rng=rng)
    rim = synth_rim_clack(760.0, 0.09, rng=rng)
    taiko = synth_taiko(124.0, 48.0, 0.68, punch=1.45, rng=rng)
    hb = synth_heartbeat(0.46)
    sub_slam = synth_sub_drop(94.0, 36.0, 1.4, punch=1.5)

    note_pool = ("D2", "F2", "G2", "A2", "B2", "C3", "D3", "Eb3", "E3", "F3", "G3", "A3", "B3", "C4", "D4", "E4", "F4", "G4", "A4")
    plucks = {k: synth_pluck(NOTE[k], 0.62, 0.9915, 0.64, rng=rng) for k in note_pool}

    beat = 60.0 / 122.0  # brisk cheeky groove (~0.4918s)
    eighth = beat * 0.5

    # --- 0.0s to 10.0s: Sneaky Playful Tavern Pizzicato & Hand-Drum Groove ---
    add_bowed_swell(buf_l, buf_r, 0.0, 10.0, NOTE["D2"], amp=0.14, attack_s=0.6, release_s=0.6, brightness=0.30, pan=0.0, rng=rng)
    sneaky_bass = ["D3", None, "A2", None, "D3", "F3", "G3", "A3", "C3", None, "G2", None, "B2", "C3", "A2", None]
    sneaky_mel = [None, "F4", None, "E4", "D4", None, "B3", "C4", "D4", None, "F4", "G4", "A4", None, "E4", "D4"]
    t = 0.25
    step = 0
    while t < 9.95:
        idx = step % 16
        bn = sneaky_bass[idx]
        if bn:
            stamp_mono(buf_l, buf_r, plucks[bn], t, gain=0.36, pan=-0.22)
        mn = sneaky_mel[idx]
        if mn and t >= 2.2:
            stamp_mono(buf_l, buf_r, plucks[mn], t, gain=0.30, pan=0.26)
        # Bouncy tavern hand-drum
        b8 = step % 8
        if b8 in (0, 3):
            stamp_mono(buf_l, buf_r, frame_lo, t, gain=0.40, pan=-0.12)
        elif b8 in (2, 5, 7):
            stamp_mono(buf_l, buf_r, frame_hi, t, gain=0.24, pan=0.22)
        if b8 == 6:
            stamp_mono(buf_l, buf_r, rim, t, gain=0.22, pan=0.32)
        t += eighth
        step += 1

    # --- 10.0s to 18.0s: Tense Hunter Stalk Heartbeat & Creeping Tiptoe ---
    add_bowed_swell(buf_l, buf_r, 10.0, 8.0, NOTE["D2"], amp=0.24, attack_s=0.6, release_s=0.4, brightness=0.42, pan=-0.15, rng=rng)
    add_bowed_swell(buf_l, buf_r, 12.0, 5.8, NOTE["Eb3"], amp=0.14, attack_s=1.2, release_s=0.5, brightness=0.55, pan=0.25, rng=rng)
    t_hb = 10.1
    while t_hb < 17.7:
        stamp_mono(buf_l, buf_r, hb, t_hb, gain=0.68, pan=0.0)
        t_hb += 0.92 if t_hb < 14.5 else 0.72
    # Sparse creeping tiptoe pizzicato
    tiptoe = [(10.8, "D3"), (11.3, "F3"), (12.4, "Eb3"), (12.9, "D3"), (14.2, "A3"), (14.6, "G3"), (15.7, "F3"), (16.1, "E3"), (16.9, "D3")]
    for tt, nt in tiptoe:
        stamp_mono(buf_l, buf_r, plucks[nt], tt, gain=0.28, pan=-0.35 if int(tt * 2) % 2 == 0 else 0.35)

    # --- 18.0s to 28.0s: Lively Mischievous Chase Percussion & Fiddle ---
    chase_bass = ["D3", "D3", "A2", "D3", "G2", "G2", "B2", "G2", "F2", "C3", "G2", "C3", "A2", "B2", "C3", "A2"]
    chase_mel = ["D4", "F4", "A4", "G4", "F4", "E4", "D4", "B3", "C4", "E4", "G4", "F4", "E4", "D4", "C4", "A3"]
    t = 18.0
    step = 0
    while t < 27.95:
        idx = step % 16
        b8 = step % 8
        stamp_mono(buf_l, buf_r, plucks[chase_bass[idx]], t, gain=0.34, pan=-0.26)
        stamp_mono(buf_l, buf_r, plucks[chase_mel[idx]], t, gain=0.32, pan=0.28)
        if b8 in (0, 4):
            stamp_mono(buf_l, buf_r, taiko, t, gain=0.52, pan=-0.08)
        if b8 in (1, 3, 5, 7):
            stamp_mono(buf_l, buf_r, frame_hi, t, gain=0.34, pan=0.25 if b8 % 4 == 1 else -0.25)
        if b8 in (2, 6):
            stamp_mono(buf_l, buf_r, rim, t, gain=0.32, pan=0.35)
        t += eighth
        step += 1

    # Energetic bowed D-Dorian chord lift during chase
    add_norse_chord(buf_l, buf_r, 18.0, 2.5, ["D3", "A3", "F4"], amp=0.24, attack_s=0.25, release_s=0.3, brightness=0.68, rng=rng)
    add_norse_chord(buf_l, buf_r, 20.5, 2.5, ["G2", "D3", "B3"], amp=0.25, attack_s=0.25, release_s=0.3, brightness=0.72, rng=rng)
    add_norse_chord(buf_l, buf_r, 23.0, 2.5, ["C3", "G3", "E4"], amp=0.27, attack_s=0.25, release_s=0.3, brightness=0.76, rng=rng)
    add_norse_chord(buf_l, buf_r, 25.5, 2.45, ["A2", "E3", "A3", "D4"], amp=0.30, attack_s=0.20, release_s=0.25, brightness=0.82, rng=rng)

    # --- 28.0s to 28.6s: Dramatic 0.6s Silence Drop ---
    apply_silence_drop(buf_l, buf_r, drop_start_s=28.0, drop_end_s=28.6, fade_down_s=0.05, fade_up_s=0.015)

    # --- 28.6s to 35.0s: Triumphant Nordic Tavern-Heroic Finish ---
    stamp_mono(buf_l, buf_r, sub_slam, 28.60, gain=0.82, pan=0.0)
    stamp_mono(buf_l, buf_r, taiko, 28.60, gain=0.90, pan=0.0)
    add_warhorn(buf_l, buf_r, 28.60, 4.2, NOTE["D2"], amp=0.40, scoop_ratio=0.93, brightness=0.86, pan=-0.1, rng=rng)
    add_norse_chord(buf_l, buf_r, 28.60, 2.2, ["D3", "A3", "D4", "F4"], amp=0.36, attack_s=0.15, release_s=0.45, brightness=0.80, rng=rng)
    add_norse_chord(buf_l, buf_r, 30.70, 4.1, ["D2", "A2", "D3", "A3", "D4"], amp=0.42, attack_s=0.18, release_s=1.5, brightness=0.76, rng=rng)

    # Celebratory final drums & lyre arpeggio flourish
    for ht, g in ((29.10, 0.55), (29.60, 0.65), (30.10, 0.72), (30.70, 0.92)):
        stamp_mono(buf_l, buf_r, taiko, ht, gain=g, pan=0.0)
    for idx, nt in enumerate(("D4", "F4", "A4", "D5" if "D5" in plucks else "D4")):
        ch = synth_bell_chime(NOTE["D5" if idx == 3 else nt], 2.0)
        stamp_mono(buf_l, buf_r, ch, 30.75 + idx * 0.11, gain=0.18, pan=-0.35 + idx * 0.23)

    stats = master_and_write_wav(
        out_dir / "score-prophunt.wav", buf_l, buf_r,
        fade_in_s=0.18, fade_out_s=1.1, reverb_wet=0.22, long_fjord=False, drive=1.30,
    )
    return "score-prophunt.wav", stats


# ---------------------------------------------------------------------------
# 3. score-ttt.wav (35.0s) — Brooding Drone, Runic Clock, Heartbeat & Brass Reveal
# ---------------------------------------------------------------------------
def gen_score_ttt(out_dir: Path) -> tuple[str, dict[str, float]]:
    rng = random.Random(202603)
    dur = 35.0
    buf_l, buf_r = make_stereo(dur)

    tick_hi = synth_runic_tick(True, rng=rng)
    tick_lo = synth_runic_tick(False, rng=rng)
    hb = synth_heartbeat(0.48)
    taiko_dark = synth_taiko(105.0, 40.0, 0.85, punch=1.6, rng=rng)
    sub_slam = synth_sub_drop(96.0, 32.0, 1.9, punch=1.7)
    plucks = {k: synth_pluck(NOTE[k], 0.90, 0.995, 0.44, rng=rng) for k in ("D3", "Eb3", "F3", "G3", "Ab3", "A3", "D4")}

    # --- 0.0s to 27.4s: Brooding Eerie Bowed Drone ---
    add_bowed_swell(buf_l, buf_r, 0.0, 27.4, NOTE["D2"], amp=0.26, attack_s=1.4, release_s=0.2, brightness=0.36, pan=-0.10, bow_noise=0.018, rng=rng)
    add_bowed_swell(buf_l, buf_r, 0.8, 26.6, NOTE["A2"], amp=0.16, attack_s=2.0, release_s=0.2, brightness=0.32, pan=0.14, bow_noise=0.015, rng=rng)
    # Eerie shifting dissonant upper swells (Eb3 / Ab3 / F3)
    add_bowed_swell(buf_l, buf_r, 4.0, 6.5, NOTE["Eb3"], amp=0.12, attack_s=1.8, release_s=1.8, brightness=0.52, pan=0.32, rng=rng)
    add_bowed_swell(buf_l, buf_r, 12.5, 6.5, NOTE["Ab3"], amp=0.14, attack_s=1.6, release_s=1.6, brightness=0.60, pan=-0.34, rng=rng)
    add_bowed_swell(buf_l, buf_r, 19.5, 7.9, NOTE["A3"], amp=0.18, attack_s=1.2, release_s=0.2, brightness=0.72, pan=0.24, rng=rng)
    add_bowed_swell(buf_l, buf_r, 21.0, 6.4, NOTE["Bb3"], amp=0.16, attack_s=1.5, release_s=0.2, brightness=0.78, pan=-0.26, rng=rng)

    # Resonant ticking runic clock (0.6s..27.3s, doubling tempo in suspense section)
    t_clk = 0.625
    clk_idx = 0
    while t_clk < 27.32:
        is_hi = (clk_idx % 2 == 0)
        g_clk = 0.28 if t_clk < 20.0 else (0.34 + 0.14 * ((t_clk - 20.0) / 7.4))
        stamp_mono(buf_l, buf_r, tick_hi if is_hi else tick_lo, t_clk, gain=g_clk, pan=-0.28 if is_hi else 0.28)
        t_clk += 0.625 if t_clk < 20.0 else 0.3125
        clk_idx += 1

    # --- 11.0s to 27.3s: Tense Heartbeat & Paranoia Plucks ---
    t_hb = 11.0
    while t_hb < 27.1:
        g_hb = 0.56 + 0.28 * max(0.0, (t_hb - 11.0) / 16.0)
        stamp_mono(buf_l, buf_r, hb, t_hb, gain=g_hb, pan=0.0)
        if t_hb >= 14.0 and int(t_hb) % 2 == 0:
            stamp_mono(buf_l, buf_r, taiko_dark, t_hb, gain=0.28, pan=-0.15)
        t_hb += 1.05 if t_hb < 20.0 else max(0.55, 0.90 - 0.05 * (t_hb - 20.0))

    suspicion_notes = [
        (5.2, "D3", -0.3), (7.7, "Eb3", 0.3), (10.2, "D3", -0.2),
        (13.1, "Ab3", 0.35), (14.4, "G3", -0.3), (16.5, "F3", 0.25),
        (18.2, "Eb3", -0.25), (19.5, "D3", 0.2), (22.0, "Ab3", -0.35),
        (23.5, "A3", 0.35), (25.0, "D4", 0.0),
    ]
    for st, nt, p in suspicion_notes:
        stamp_mono(buf_l, buf_r, plucks[nt], st, gain=0.26, pan=p)

    # --- 20.0s to 27.4s: Sharp Suspense Swell ---
    add_warhorn(buf_l, buf_r, 21.5, 5.85, NOTE["D2"], amp=0.26, scoop_ratio=0.96, attack_s=2.6, release_s=0.15, brightness=0.82, rng=rng)
    add_filtered_noise_bed(
        buf_l, buf_r, 22.0, 5.4, amp=0.26,
        cutoff_fn=lambda t, u: 180.0 + 4800.0 * (u ** 2.4),
        q=2.2, mode="bp",
        env_fn=lambda t, u: (u ** 2.2) * (1.0 if u < 0.96 else max(0.0, (1.0 - u) / 0.04)),
        rng=rng,
    )

    # --- 27.4s to 28.0s: Dramatic 0.6s Silence Drop ---
    apply_silence_drop(buf_l, buf_r, drop_start_s=27.4, drop_end_s=28.0, fade_down_s=0.055, fade_up_s=0.015)

    # --- 28.0s to 35.0s: Dramatic Low Brass Revelation Climax ---
    stamp_mono(buf_l, buf_r, sub_slam, 28.00, gain=0.95, pan=0.0)
    stamp_mono(buf_l, buf_r, taiko_dark, 28.00, gain=0.92, pan=0.0)

    # Huge dark low-brass braam revelation chord (D1/D2 + A2 + F2)
    add_warhorn(buf_l, buf_r, 28.00, 6.2, NOTE["D2"], amp=0.55, scoop_ratio=0.90, scoop_s=0.14, attack_s=0.10, release_s=1.8, brightness=0.95, grit=1.85, pan=0.0, rng=rng)
    add_warhorn(buf_l, buf_r, 28.08, 5.6, NOTE["A2"], amp=0.32, scoop_ratio=0.95, scoop_s=0.14, attack_s=0.14, release_s=1.6, brightness=0.84, grit=1.55, pan=-0.22, add_sub=False, rng=rng)
    add_warhorn(buf_l, buf_r, 28.12, 5.2, NOTE["F2"], amp=0.28, scoop_ratio=0.95, scoop_s=0.14, attack_s=0.16, release_s=1.6, brightness=0.80, grit=1.50, pan=0.24, add_sub=False, rng=rng)

    add_norse_chord(buf_l, buf_r, 28.05, 6.6, ["D3", "F3", "A3", "D4"], amp=0.40, attack_s=0.20, release_s=2.0, brightness=0.76, rng=rng)
    # Slow solemn doom war-drum impacts
    for ht, g in ((29.8, 0.72), (31.6, 0.78), (33.0, 0.55)):
        stamp_mono(buf_l, buf_r, taiko_dark, ht, gain=g, pan=0.0)

    stats = master_and_write_wav(
        out_dir / "score-ttt.wav", buf_l, buf_r,
        fade_in_s=0.25, fade_out_s=1.4, reverb_wet=0.30, long_fjord=True, drive=1.42,
    )
    return "score-ttt.wav", stats


# ---------------------------------------------------------------------------
# 4. score-flood.wav (35.0s) — Raft Hammering, Ocean Surf, Foghorn & Naval Drums
# ---------------------------------------------------------------------------
def gen_score_flood(out_dir: Path) -> tuple[str, dict[str, float]]:
    rng = random.Random(202604)
    dur = 35.0
    buf_l, buf_r = make_stereo(dur)

    timber = synth_rim_clack(540.0, 0.12, rng=rng)
    iron = synth_iron_clank(610.0, 0.24, rng=rng)
    frame = synth_frame_drum(160.0, 86.0, 0.34, rng=rng)
    taiko_big = synth_taiko(116.0, 42.0, 0.82, punch=1.58, rng=rng)
    taiko_mid = synth_taiko(136.0, 58.0, 0.52, punch=1.35, rng=rng)
    sub_slam = synth_sub_drop(100.0, 34.0, 1.85, punch=1.65)

    # Continuous swirling filtered ocean surf rolling wide stereo (0..35s)
    add_filtered_noise_bed(
        buf_l, buf_r, 0.0, 27.4, amp=0.22,
        cutoff_fn=lambda t, u: 260.0 + 480.0 * (0.5 + 0.5 * math.sin(TWO_PI * 0.21 * t)) + 520.0 * u,
        q=0.9, mode="lp",
        pan_fn=lambda t, u: 0.45 * math.sin(TWO_PI * 0.16 * t),
        env_fn=lambda t, u: min(1.0, t / 0.8) * (0.55 + 0.45 * u),
        rng=rng,
    )

    # --- 0.0s to 10.0s: Urgent Raft Hammering Build Percussion + Low Ostinato ---
    add_bowed_swell(buf_l, buf_r, 0.0, 27.4, NOTE["D2"], amp=0.25, attack_s=0.6, release_s=0.2, brightness=0.48, pan=-0.10, rng=rng)
    add_bowed_swell(buf_l, buf_r, 1.0, 26.4, NOTE["A2"], amp=0.17, attack_s=1.0, release_s=0.2, brightness=0.44, pan=0.14, rng=rng)

    beat = 60.0 / 118.0
    eighth = beat * 0.5
    t = 0.25
    step = 0
    while t < 27.32:
        b8 = step % 8
        if t < 10.0:
            # Urgent hammering timber + nails + driving frame drum
            if b8 in (0, 2, 4, 6):
                stamp_mono(buf_l, buf_r, timber, t, gain=0.40, pan=-0.28 if b8 % 4 == 0 else 0.24)
            if b8 in (3, 7):
                stamp_mono(buf_l, buf_r, iron, t, gain=0.24, pan=0.32)
            if b8 in (0, 4):
                stamp_mono(buf_l, buf_r, frame, t, gain=0.46, pan=-0.08)
            elif b8 in (3, 6):
                stamp_mono(buf_l, buf_r, frame, t, gain=0.32, pan=0.18)
        elif t < 18.0:
            # Rising tide: deeper taiko thuds + timber urgency
            if b8 == 0:
                stamp_mono(buf_l, buf_r, taiko_big, t, gain=0.64, pan=-0.06)
            elif b8 == 4:
                stamp_mono(buf_l, buf_r, taiko_mid, t, gain=0.52, pan=0.12)
            elif b8 in (2, 6):
                stamp_mono(buf_l, buf_r, frame, t, gain=0.38, pan=-0.24 if b8 == 2 else 0.24)
            if b8 in (3, 7):
                stamp_mono(buf_l, buf_r, timber, t, gain=0.26, pan=0.30)
        else:
            # 18.0s..27.3s: Driving naval war-drums (rowing cadence)
            ramp = 0.78 + 0.28 * ((t - 18.0) / 9.4)
            if b8 in (0, 4):
                stamp_mono(buf_l, buf_r, taiko_big, t, gain=0.76 * ramp, pan=-0.10 if b8 == 0 else 0.10)
            if b8 in (2, 3, 6, 7):
                stamp_mono(buf_l, buf_r, taiko_mid, t, gain=0.50 * ramp, pan=-0.30 if b8 < 4 else 0.30)
            if b8 in (1, 5):
                stamp_mono(buf_l, buf_r, frame, t, gain=0.32 * ramp, pan=0.22 if b8 == 1 else -0.22)
        t += eighth
        step += 1

    # --- 10.0s to 18.0s: Deep Foghorn Surge ---
    add_warhorn(buf_l, buf_r, 10.2, 4.4, NOTE["D2"], amp=0.42, scoop_ratio=0.88, scoop_s=0.38, attack_s=0.75, release_s=1.1, brightness=0.70, grit=1.65, pan=-0.18, rng=rng)
    add_warhorn(buf_l, buf_r, 14.8, 3.6, NOTE["C2"], amp=0.38, scoop_ratio=0.90, scoop_s=0.30, attack_s=0.55, release_s=0.9, brightness=0.76, grit=1.65, pan=0.20, rng=rng)

    # --- 18.0s to 27.4s: Stormy Brass Swell & Urgent Bowed Chords ---
    add_norse_chord(buf_l, buf_r, 18.0, 2.5, ["D3", "A3", "F4"], amp=0.28, attack_s=0.30, release_s=0.35, brightness=0.72, rng=rng)
    add_norse_chord(buf_l, buf_r, 20.5, 2.4, ["Bb2", "F3", "D4"], amp=0.32, attack_s=0.30, release_s=0.35, brightness=0.78, rng=rng)
    add_norse_chord(buf_l, buf_r, 22.9, 2.3, ["C3", "G3", "E4"], amp=0.35, attack_s=0.25, release_s=0.35, brightness=0.84, rng=rng)
    add_norse_chord(buf_l, buf_r, 25.2, 2.2, ["D3", "A3", "F4", "D4"], amp=0.38, attack_s=0.20, release_s=0.20, brightness=0.90, rng=rng)
    add_warhorn(buf_l, buf_r, 23.0, 4.35, NOTE["D2"], amp=0.36, attack_s=0.8, release_s=0.15, brightness=0.88, grit=1.7, rng=rng)

    # --- 27.4s to 28.0s: Dramatic 0.6s Silence Drop ---
    apply_silence_drop(buf_l, buf_r, drop_start_s=27.4, drop_end_s=28.0, fade_down_s=0.055, fade_up_s=0.015)

    # --- 28.0s to 35.0s: Tidal Crash + Naval Warhorn & Fifths Finale ---
    stamp_mono(buf_l, buf_r, sub_slam, 28.00, gain=0.92, pan=0.0)
    stamp_mono(buf_l, buf_r, taiko_big, 28.00, gain=0.94, pan=0.0)
    # Huge ocean spray crash settling smoothly
    add_filtered_noise_bed(
        buf_l, buf_r, 28.00, 6.6, amp=0.28,
        cutoff_fn=lambda t, u: 2400.0 * math.exp(-t * 0.55) + 220.0,
        q=0.8, mode="lp",
        env_fn=lambda t, u: min(1.0, t / 0.04) * math.exp(-t * 0.42),
        rng=rng,
    )
    add_warhorn(buf_l, buf_r, 28.00, 5.8, NOTE["D2"], amp=0.52, scoop_ratio=0.92, scoop_s=0.18, attack_s=0.14, release_s=1.8, brightness=0.92, grit=1.72, pan=-0.10, rng=rng)
    add_warhorn(buf_l, buf_r, 28.15, 5.4, NOTE["A2"], amp=0.32, scoop_ratio=0.95, scoop_s=0.18, attack_s=0.18, release_s=1.8, brightness=0.85, grit=1.50, pan=0.16, add_sub=False, rng=rng)
    add_norse_chord(buf_l, buf_r, 28.05, 6.6, ["D2", "A2", "D3", "A3", "D4"], amp=0.45, attack_s=0.22, release_s=2.0, brightness=0.80, rng=rng)
    for ht, g in ((29.02, 0.72), (30.04, 0.78), (30.55, 0.62), (31.06, 0.88), (32.08, 0.70)):
        stamp_mono(buf_l, buf_r, taiko_big, ht, gain=g, pan=0.0)

    stats = master_and_write_wav(
        out_dir / "score-flood.wav", buf_l, buf_r,
        fade_in_s=0.20, fade_out_s=1.3, reverb_wet=0.27, long_fjord=True, drive=1.38,
    )
    return "score-flood.wav", stats


# ---------------------------------------------------------------------------
# 5. score-deathrun.wav (35.0s) — Adrenaline Toms, Mechanical Tension & Valhalla Drop
# ---------------------------------------------------------------------------
def gen_score_deathrun(out_dir: Path) -> tuple[str, dict[str, float]]:
    rng = random.Random(202605)
    dur = 35.0
    buf_l, buf_r = make_stereo(dur)

    tom1 = synth_tom(NOTE["D3"], 0.22, rng=rng)
    tom2 = synth_tom(NOTE["C3"], 0.24, rng=rng)
    tom3 = synth_tom(NOTE["A2"], 0.26, rng=rng)
    tom4 = synth_tom(NOTE["G2"], 0.28, rng=rng)
    taiko_big = synth_taiko(126.0, 44.0, 0.76, punch=1.60, rng=rng)
    iron_hi = synth_iron_clank(780.0, 0.22, rng=rng)
    iron_lo = synth_iron_clank(410.0, 0.28, rng=rng)
    rim = synth_rim_clack(860.0, 0.08, rng=rng)
    sub_slam = synth_sub_drop(108.0, 34.0, 1.9, punch=1.7)

    # Fast adrenaline 140 BPM 16th-note sprint rhythm (0..27.35s)
    beat = 60.0 / 140.0  # ~0.4286s
    sixteenth = beat * 0.25
    t = 0.12
    step = 0
    pattern_toms = (tom1, tom3, tom2, tom3, tom4, tom3, tom2, tom1, tom3, tom2, tom4, tom3, tom1, tom2, tom3, tom4)
    pattern_pans = (-0.35, 0.10, 0.32, -0.15, -0.40, 0.20, 0.36, -0.22, 0.0, 0.28, -0.32, 0.15, -0.25, 0.35, -0.10, 0.25)

    while t < 27.32:
        idx = step % 16
        g_tom = 0.44 if idx in (0, 4, 8, 12) else (0.34 if idx % 2 == 0 else 0.22)
        if t > 20.0:
            g_tom *= 1.18
        stamp_mono(buf_l, buf_r, pattern_toms[idx], t, gain=g_tom, pan=pattern_pans[idx])

        if idx in (0, 8):
            stamp_mono(buf_l, buf_r, taiko_big, t, gain=0.62 if t < 18.0 else 0.78, pan=0.0)
        if idx in (4, 12):
            stamp_mono(buf_l, buf_r, rim, t, gain=0.28 if t < 18.0 else 0.42, pan=-0.28 if idx == 4 else 0.28)

        # 11.0s..27.3s: Mechanical trap metallic clanks & ratchets
        if t >= 11.0:
            if idx == 4:
                stamp_mono(buf_l, buf_r, iron_lo, t, gain=0.34, pan=-0.38)
            elif idx in (10, 14):
                stamp_mono(buf_l, buf_r, iron_hi, t, gain=0.26, pan=0.38)
            if t >= 21.0 and idx in (2, 6, 12):
                stamp_mono(buf_l, buf_r, iron_hi, t, gain=0.22, pan=-0.30 if idx == 2 else 0.30)

        t += sixteenth
        step += 1

    # Driving urgent cello & rising modal chords
    add_bowed_swell(buf_l, buf_r, 0.0, 27.35, NOTE["D2"], amp=0.24, attack_s=0.35, release_s=0.18, brightness=0.58, pan=0.0, rng=rng)
    dr_chords = [
        (0.2, 5.4, ["D3", "A3"], 0.20, 0.56),
        (5.6, 5.4, ["C3", "G3", "D4"], 0.23, 0.64),
        (11.0, 4.5, ["Bb2", "F3", "D4"], 0.28, 0.72),
        (15.5, 4.5, ["A2", "E3", "C4", "A3"], 0.31, 0.78),
        (20.0, 3.7, ["G2", "D3", "B3", "G3"], 0.35, 0.84),
        (23.7, 3.65, ["C3", "G3", "C4", "E4"], 0.40, 0.92),
    ]
    for st, dr, nts, a, br in dr_chords:
        add_norse_chord(buf_l, buf_r, st, dr, nts, amp=a, attack_s=0.25, release_s=0.30, brightness=br, rng=rng)

    # Storm/trap adrenaline riser into 27.4s drop
    add_warhorn(buf_l, buf_r, 23.0, 4.35, NOTE["A2"], amp=0.34, attack_s=1.2, release_s=0.12, brightness=0.90, grit=1.65, rng=rng)
    add_filtered_noise_bed(
        buf_l, buf_r, 23.5, 3.9, amp=0.26,
        cutoff_fn=lambda t, u: 320.0 + 5200.0 * (u ** 2.1),
        q=2.0, mode="bp",
        env_fn=lambda t, u: (u ** 1.9) * (1.0 if u < 0.96 else max(0.0, (1.0 - u) / 0.04)),
        rng=rng,
    )

    # --- 27.4s to 28.0s: Dramatic 0.6s Silence Drop ---
    apply_silence_drop(buf_l, buf_r, drop_start_s=27.4, drop_end_s=28.0, fade_down_s=0.05, fade_up_s=0.015)

    # --- 28.0s to 35.0s: Thunderous Drop & Triumphant Valhalla Fifths Swell ---
    stamp_mono(buf_l, buf_r, sub_slam, 28.00, gain=0.96, pan=0.0)
    stamp_mono(buf_l, buf_r, taiko_big, 28.00, gain=0.96, pan=0.0)
    # Crisp Thor thunder crackle on drop
    add_filtered_noise_bed(
        buf_l, buf_r, 28.00, 1.8, amp=0.34,
        cutoff_fn=lambda t, u: 3800.0 * math.exp(-t * 3.2) + 180.0,
        q=1.1, mode="lp",
        env_fn=lambda t, u: min(1.0, t / 0.006) * math.exp(-t * 1.9),
        rng=rng,
    )
    add_warhorn(buf_l, buf_r, 28.00, 6.0, NOTE["D2"], amp=0.54, scoop_ratio=0.91, scoop_s=0.16, attack_s=0.12, release_s=1.8, brightness=0.94, grit=1.72, pan=-0.10, rng=rng)
    add_warhorn(buf_l, buf_r, 28.12, 5.6, NOTE["A2"], amp=0.36, scoop_ratio=0.95, scoop_s=0.15, attack_s=0.14, release_s=1.8, brightness=0.90, grit=1.55, pan=0.16, add_sub=False, rng=rng)
    add_norse_chord(buf_l, buf_r, 28.05, 6.7, ["D2", "A2", "D3", "A3", "D4", "A4"], amp=0.48, attack_s=0.18, release_s=2.0, brightness=0.86, rng=rng)

    # Triumphant Valhalla final drums & shimmering bell fifths
    for ht, g in ((28.86, 0.72), (29.71, 0.80), (30.14, 0.64), (30.57, 0.90), (31.43, 0.72)):
        stamp_mono(buf_l, buf_r, taiko_big, ht, gain=g, pan=0.0)
    for idx, nt in enumerate(("D5", "A5", "D6")):
        ch = synth_bell_chime(NOTE[nt], 2.5)
        stamp_mono(buf_l, buf_r, ch, 28.15 + idx * 0.14, gain=0.16, pan=-0.3 + 0.3 * idx)

    stats = master_and_write_wav(
        out_dir / "score-deathrun.wav", buf_l, buf_r,
        fade_in_s=0.12, fade_out_s=1.3, reverb_wet=0.26, long_fjord=True, drive=1.40,
    )
    return "score-deathrun.wav", stats


# ---------------------------------------------------------------------------
# 6–13. Discrete Trailer Foley / Impact SFX Stems
# ---------------------------------------------------------------------------
def gen_sfx_warhorn(out_dir: Path) -> tuple[str, dict[str, float]]:
    """6. sfx-warhorn.wav (2.8s) — Gjallarhorn call in D2/A2 with fjord echo."""
    rng = random.Random(3001)
    buf_l, buf_r = make_stereo(2.8)
    add_warhorn(
        buf_l, buf_r, 0.04, 1.95, NOTE["D2"], amp=0.72,
        scoop_ratio=0.87, scoop_s=0.24, attack_s=0.16, release_s=0.75,
        brightness=0.95, grit=1.80, pan=-0.06, add_sub=True, rng=rng,
    )
    add_warhorn(
        buf_l, buf_r, 0.24, 1.65, NOTE["A2"], amp=0.34,
        scoop_ratio=0.93, scoop_s=0.18, attack_s=0.22, release_s=0.68,
        brightness=0.85, grit=1.55, pan=0.14, add_sub=False, rng=rng,
    )
    stats = master_and_write_wav(
        out_dir / "sfx-warhorn.wav", buf_l, buf_r,
        fade_in_s=0.015, fade_out_s=0.38, reverb_wet=0.38, long_fjord=True, drive=1.45,
    )
    return "sfx-warhorn.wav", stats


def gen_sfx_braam_hit(out_dir: Path) -> tuple[str, dict[str, float]]:
    """7. sfx-braam-hit.wav (2.2s) — Cinematic sub-bass drop + gritty low-brass hit."""
    rng = random.Random(3002)
    buf_l, buf_r = make_stereo(2.2)
    stamp_mono(buf_l, buf_r, synth_sub_drop(108.0, 32.0, 1.95, punch=1.85), 0.01, gain=0.95, pan=0.0)
    stamp_mono(buf_l, buf_r, synth_taiko(145.0, 44.0, 0.72, punch=1.75, rng=rng), 0.01, gain=0.72, pan=0.0)
    stamp_mono(buf_l, buf_r, synth_iron_clank(340.0, 0.35, rng=rng), 0.012, gain=0.26, pan=0.0)
    add_warhorn(
        buf_l, buf_r, 0.015, 1.75, NOTE["D2"], amp=0.68,
        scoop_ratio=0.96, scoop_s=0.06, attack_s=0.035, release_s=0.95,
        brightness=0.98, grit=2.05, pan=0.0, add_sub=True, rng=rng,
    )
    add_warhorn(
        buf_l, buf_r, 0.02, 1.55, NOTE["A2"], amp=0.32,
        scoop_ratio=0.98, scoop_s=0.05, attack_s=0.04, release_s=0.85,
        brightness=0.92, grit=1.80, pan=0.12, add_sub=False, rng=rng,
    )
    stats = master_and_write_wav(
        out_dir / "sfx-braam-hit.wav", buf_l, buf_r,
        fade_in_s=0.005, fade_out_s=0.35, reverb_wet=0.30, long_fjord=True, drive=1.55,
    )
    return "sfx-braam-hit.wav", stats


def gen_sfx_whoosh_cut(out_dir: Path) -> tuple[str, dict[str, float]]:
    """8. sfx-whoosh-cut.wav (0.8s) — Airy sub-heavy cinematic cut whoosh."""
    rng = random.Random(3003)
    dur = 0.8
    buf_l, buf_r = make_stereo(dur)
    # Airy stereo sweeping bandpass layer
    add_filtered_noise_bed(
        buf_l, buf_r, 0.0, dur, amp=0.72,
        cutoff_fn=lambda t, u: 240.0 + 3600.0 * (math.sin(math.pi * u) ** 1.7),
        q=1.6, mode="bp",
        pan_fn=lambda t, u: -0.65 + 1.30 * u,
        env_fn=lambda t, u: math.sin(math.pi * u) ** 1.35,
        rng=rng,
    )
    # Deep sub-heavy air body sweep
    add_filtered_noise_bed(
        buf_l, buf_r, 0.0, dur, amp=0.55,
        cutoff_fn=lambda t, u: 90.0 + 520.0 * (math.sin(math.pi * u) ** 1.4),
        q=0.85, mode="lp",
        pan_fn=lambda t, u: 0.30 - 0.60 * u,
        env_fn=lambda t, u: math.sin(math.pi * u) ** 1.5,
        rng=rng,
    )
    # Tight sub sine swell peaking right at cut center (0.38s)
    n = len(buf_l)
    ph = 0.0
    inv_sr = 1.0 / SR
    for i in range(n):
        t = i * inv_sr
        u = t / dur
        f_now = 42.0 + 52.0 * (math.sin(math.pi * u) ** 1.6)
        ph += TWO_PI * f_now * inv_sr
        e = (math.sin(math.pi * u) ** 2.0) * 0.58
        v = math.sin(ph) * e
        buf_l[i] += v
        buf_r[i] += v

    stats = master_and_write_wav(
        out_dir / "sfx-whoosh-cut.wav", buf_l, buf_r,
        fade_in_s=0.025, fade_out_s=0.08, reverb_wet=0.14, long_fjord=False, drive=1.32,
    )
    return "sfx-whoosh-cut.wav", stats


def gen_sfx_whistle_poof(out_dir: Path) -> tuple[str, dict[str, float]]:
    """9. sfx-whistle-poof.wav (1.4s) — Cheeky 2-note Nordic prop taunt whistle + crisp smoke poof."""
    rng = random.Random(3004)
    dur = 1.4
    buf_l, buf_r = make_stereo(dur)
    inv_sr = 1.0 / SR

    # Cheeky 2-note whistle: Note 1 (0.04..0.28s rising A5 -> D6), Note 2 (0.33..0.68s D6 -> E6 -> A5 playful scoop)
    def add_whistle(st: float, dr: float, f0: float, f1: float, f2: float, pan: float) -> None:
        i0 = int(st * SR)
        n_w = int(dr * SR)
        ph = 0.0
        ns_lp = 0.0
        gl, gr = pan_gains(pan)
        for k in range(n_w):
            u = k / max(1, n_w - 1)
            if u < 0.45:
                v_u = u / 0.45
                f_now = f0 + (f1 - f0) * (0.5 * (1.0 - math.cos(math.pi * v_u)))
            else:
                v_u = (u - 0.45) / 0.55
                f_now = f1 + (f2 - f1) * (0.5 * (1.0 - math.cos(math.pi * v_u)))
            f_now *= 1.0 + 0.008 * math.sin(TWO_PI * 6.5 * k * inv_sr)
            ph += TWO_PI * f_now * inv_sr
            env = math.sin(math.pi * min(1.0, u / 0.14)) if u < 0.14 else (
                math.sin(math.pi * max(0.0, (1.0 - u) / 0.22)) if u > 0.78 else 1.0
            )
            # Pure airy human whistle (fundamental + tiny 2nd harmonic + gentle breath)
            raw = rng.random() * 2.0 - 1.0
            ns_lp += 0.28 * (raw - ns_lp)
            sig = (math.sin(ph) + 0.08 * math.sin(ph * 2.0) + ns_lp * 0.11) * env * 0.55
            j = i0 + k
            if 0 <= j < len(buf_l):
                buf_l[j] += sig * gl
                buf_r[j] += sig * gr

    add_whistle(0.04, 0.24, NOTE["A5"], NOTE["C6"], NOTE["D6"], pan=-0.12)
    add_whistle(0.32, 0.36, NOTE["D6"], NOTE["E6"], NOTE["A5"], pan=0.12)

    # Crisp soft smoke-decoy poof at 0.78s (soft comical low-mid pop + airy smoke puff)
    pop_i0 = int(0.78 * SR)
    pop_n = int(0.16 * SR)
    ph_p = 0.0
    for k in range(pop_n):
        t = k * inv_sr
        f_p = 62.0 + 185.0 * math.exp(-t * 42.0)
        ph_p += TWO_PI * f_p * inv_sr
        e = min(1.0, t / 0.004) * math.exp(-t * 24.0)
        v = math.sin(ph_p) * e * 0.62
        j = pop_i0 + k
        if j < len(buf_l):
            buf_l[j] += v
            buf_r[j] += v

    add_filtered_noise_bed(
        buf_l, buf_r, 0.77, 0.55, amp=0.65,
        cutoff_fn=lambda t, u: 1650.0 * math.exp(-t * 4.5) + 280.0,
        q=0.95, mode="bp",
        env_fn=lambda t, u: min(1.0, t / 0.012) * math.exp(-t * 6.2),
        rng=rng,
    )

    stats = master_and_write_wav(
        out_dir / "sfx-whistle-poof.wav", buf_l, buf_r,
        fade_in_s=0.01, fade_out_s=0.12, reverb_wet=0.20, long_fjord=False, drive=1.24,
    )
    return "sfx-whistle-poof.wav", stats


def gen_sfx_blade_clue(out_dir: Path) -> tuple[str, dict[str, float]]:
    """10. sfx-blade-clue.wav (1.3s) — Cold steel dagger draw shimmer + crystalline azure rune ping."""
    rng = random.Random(3005)
    dur = 1.3
    buf_l, buf_r = make_stereo(dur)
    inv_sr = 1.0 / SR

    # Cold steel dagger draw (0.02s..0.48s): high metallic scraping + sweeping resonant blade overtones
    add_filtered_noise_bed(
        buf_l, buf_r, 0.02, 0.46, amp=0.42,
        cutoff_fn=lambda t, u: 2400.0 + 4800.0 * u,
        q=3.2, mode="bp",
        pan_fn=lambda t, u: -0.45 + 0.90 * u,
        env_fn=lambda t, u: (math.sin(math.pi * u) ** 0.9) * math.exp(-u * 1.1),
        rng=rng,
    )
    i0 = int(0.02 * SR)
    n_b = int(0.50 * SR)
    ph1 = ph2 = ph3 = 0.0
    for k in range(n_b):
        t = k * inv_sr
        u = t / 0.50
        f1 = 2250.0 + 1650.0 * (u ** 0.8)
        f2 = 3680.0 + 2100.0 * (u ** 0.9)
        f3 = 5420.0 + 1900.0 * u
        ph1 += TWO_PI * f1 * inv_sr
        ph2 += TWO_PI * f2 * inv_sr
        ph3 += TWO_PI * f3 * inv_sr
        e = min(1.0, t / 0.015) * math.exp(-t * 5.8) * 0.24
        v = (math.sin(ph1) + 0.65 * math.sin(ph2) + 0.35 * math.sin(ph3)) * e
        gl, gr = pan_gains(-0.4 + 0.8 * u)
        j = i0 + k
        buf_l[j] += v * gl
        buf_r[j] += v * gr

    # Crystalline azure rune clue ping at 0.38s (shimmering A5 + E6 + B6 icy fifths)
    ping_notes = [(0.38, NOTE["A5"], 0.55, -0.15), (0.40, NOTE["E6"], 0.42, 0.20), (0.44, NOTE["B6"], 0.26, -0.05)]
    for st, fq, g, p in ping_notes:
        ch = synth_bell_chime(fq, 0.90)
        stamp_mono(buf_l, buf_r, ch, st, gain=g, pan=p)

    stats = master_and_write_wav(
        out_dir / "sfx-blade-clue.wav", buf_l, buf_r,
        fade_in_s=0.008, fade_out_s=0.18, reverb_wet=0.28, long_fjord=False, drive=1.22,
    )
    return "sfx-blade-clue.wav", stats


def gen_sfx_ocean_cannon(out_dir: Path) -> tuple[str, dict[str, float]]:
    """11. sfx-ocean-cannon.wav (1.8s) — Heavy timber catapult boom + surging ocean wave crash."""
    rng = random.Random(3006)
    dur = 1.8
    buf_l, buf_r = make_stereo(dur)

    # Heavy timber snap + catapult/cannon boom
    stamp_mono(buf_l, buf_r, synth_rim_clack(420.0, 0.14, rng=rng), 0.015, gain=0.65, pan=-0.10)
    stamp_mono(buf_l, buf_r, synth_taiko(128.0, 38.0, 0.88, punch=1.80, rng=rng), 0.02, gain=0.92, pan=0.0)
    stamp_mono(buf_l, buf_r, synth_sub_drop(112.0, 34.0, 1.15, punch=1.75), 0.02, gain=0.85, pan=0.0)
    # Low cannon blast roar
    add_filtered_noise_bed(
        buf_l, buf_r, 0.018, 0.72, amp=0.62,
        cutoff_fn=lambda t, u: 950.0 * math.exp(-t * 4.5) + 120.0,
        q=0.9, mode="lp",
        env_fn=lambda t, u: min(1.0, t / 0.008) * math.exp(-t * 4.2),
        rng=rng,
    )
    # Surging North Sea wave crash (0.18s..1.78s)
    add_filtered_noise_bed(
        buf_l, buf_r, 0.16, 1.62, amp=0.58,
        cutoff_fn=lambda t, u: 350.0 + 2600.0 * math.sin(math.pi * min(1.0, u * 1.4)) * math.exp(-u * 1.1),
        q=0.85, mode="lp",
        pan_fn=lambda t, u: -0.38 + 0.76 * u,
        env_fn=lambda t, u: min(1.0, t / 0.14) * math.exp(-max(0.0, t - 0.18) * 1.65),
        rng=rng,
    )
    add_filtered_noise_bed(
        buf_l, buf_r, 0.22, 1.50, amp=0.32,
        cutoff_fn=lambda t, u: 1800.0 + 2400.0 * math.exp(-t * 2.2),
        q=1.2, mode="bp",
        pan_fn=lambda t, u: 0.35 - 0.70 * u,
        env_fn=lambda t, u: min(1.0, t / 0.12) * math.exp(-max(0.0, t - 0.15) * 2.1),
        rng=rng,
    )

    stats = master_and_write_wav(
        out_dir / "sfx-ocean-cannon.wav", buf_l, buf_r,
        fade_in_s=0.006, fade_out_s=0.26, reverb_wet=0.24, long_fjord=False, drive=1.48,
    )
    return "sfx-ocean-cannon.wav", stats


def gen_sfx_lever_thunder(out_dir: Path) -> tuple[str, dict[str, float]]:
    """12. sfx-lever-thunder.wav (1.8s) — Heavy iron trap-lever clunk + crackling Thor thunderbolt."""
    rng = random.Random(3007)
    dur = 1.8
    buf_l, buf_r = make_stereo(dur)

    # Heavy two-stage iron lever clunk (0.03s ratchet, 0.19s heavy iron deadbolt lock)
    stamp_mono(buf_l, buf_r, synth_iron_clank(690.0, 0.18, rng=rng), 0.03, gain=0.52, pan=-0.22)
    stamp_mono(buf_l, buf_r, synth_iron_clank(340.0, 0.34, rng=rng), 0.19, gain=0.82, pan=-0.10)
    stamp_mono(buf_l, buf_r, synth_rim_clack(280.0, 0.12, rng=rng), 0.19, gain=0.65, pan=0.08)

    # Crisp crackling Thor thunderbolt at 0.34s
    stamp_mono(buf_l, buf_r, synth_sub_drop(120.0, 32.0, 1.42, punch=1.85), 0.34, gain=0.92, pan=0.0)
    # High-voltage electric lightning snap & crackle pulses
    for dt, g, p in ((0.34, 0.78, 0.0), (0.37, 0.52, -0.35), (0.41, 0.62, 0.32), (0.47, 0.38, -0.25), (0.54, 0.28, 0.22)):
        add_filtered_noise_bed(
            buf_l, buf_r, dt, 0.14, amp=g,
            cutoff_fn=lambda t, u: 4400.0 * math.exp(-t * 14.0) + 900.0,
            q=1.4, mode="bp",
            pan_fn=lambda t, u, pv=p: pv,
            env_fn=lambda t, u: min(1.0, t / 0.002) * math.exp(-t * 28.0),
            rng=rng,
        )
    # Rolling booming thunder body
    add_filtered_noise_bed(
        buf_l, buf_r, 0.34, 1.44, amp=0.68,
        cutoff_fn=lambda t, u: 1400.0 * math.exp(-t * 2.8) + 140.0,
        q=0.85, mode="lp",
        pan_fn=lambda t, u: 0.35 * math.sin(t * 7.5),
        env_fn=lambda t, u: min(1.0, t / 0.010) * (0.75 + 0.25 * math.sin(t * 16.0)) * math.exp(-t * 1.65),
        rng=rng,
    )

    stats = master_and_write_wav(
        out_dir / "sfx-lever-thunder.wav", buf_l, buf_r,
        fade_in_s=0.006, fade_out_s=0.28, reverb_wet=0.30, long_fjord=True, drive=1.50,
    )
    return "sfx-lever-thunder.wav", stats


def gen_sfx_crown_chime(out_dir: Path) -> tuple[str, dict[str, float]]:
    """13. sfx-crown-chime.wav (2.4s) — Shimmering golden Bifrost arpeggiated fifths chime."""
    rng = random.Random(3008)
    dur = 2.4
    buf_l, buf_r = make_stereo(dur)

    # Golden warm pad glow underneath
    add_norse_chord(buf_l, buf_r, 0.06, 2.25, ["D4", "A4", "D5"], amp=0.18, attack_s=0.32, release_s=1.2, brightness=0.55, rng=rng)

    # Arpeggiated fifths sweeping gracefully across stereo L -> R
    arp = [
        (0.03, "D4", 0.42, -0.50),
        (0.125, "A4", 0.46, -0.30),
        (0.220, "D5", 0.52, -0.10),
        (0.315, "E5", 0.44, 0.12),
        (0.410, "A5", 0.55, 0.32),
        (0.510, "D6", 0.58, 0.50),
    ]
    for st, nt, g, p in arp:
        ch = synth_bell_chime(NOTE[nt], min(2.35 - st, 1.95))
        stamp_mono(buf_l, buf_r, ch, st, gain=g, pan=p)
        # Subtle detuned shimmer twin for golden Bifrost halo
        ch_shimmer = synth_bell_chime(NOTE[nt] * 1.0032, min(2.35 - st, 1.85))
        stamp_mono(buf_l, buf_r, ch_shimmer, st + 0.014, gain=g * 0.36, pan=-p * 0.7)

    stats = master_and_write_wav(
        out_dir / "sfx-crown-chime.wav", buf_l, buf_r,
        fade_in_s=0.01, fade_out_s=0.45, reverb_wet=0.36, long_fjord=True, drive=1.18,
    )
    return "sfx-crown-chime.wav", stats


# ---------------------------------------------------------------------------
# Parallel Runner & Verification
# ---------------------------------------------------------------------------
GENERATORS = [
    gen_score_suite,
    gen_score_prophunt,
    gen_score_ttt,
    gen_score_flood,
    gen_score_deathrun,
    gen_sfx_warhorn,
    gen_sfx_braam_hit,
    gen_sfx_whoosh_cut,
    gen_sfx_whistle_poof,
    gen_sfx_blade_clue,
    gen_sfx_ocean_cannon,
    gen_sfx_lever_thunder,
    gen_sfx_crown_chime,
]


def _run_one(idx_and_dir: tuple[int, str]) -> tuple[str, dict[str, float]]:
    idx, out_str = idx_and_dir
    return GENERATORS[idx](Path(out_str))


def main() -> None:
    t0 = time.perf_counter()
    script_dir = Path(__file__).resolve().parent
    out_dir = script_dir.parent / "public" / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)

    max_workers = min(len(GENERATORS), max(1, os.cpu_count() or 4))
    tasks = [(i, str(out_dir)) for i in range(len(GENERATORS))]

    results: list[tuple[str, dict[str, float]]] = []
    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        for res in pool.map(_run_one, tasks):
            results.append(res)

    elapsed = time.perf_counter() - t0
    print(f"Generated {len(results)} stereo 48kHz 16-bit WAV files in {elapsed:.2f}s -> {out_dir}")
    print("-" * 74)
    print(f"{'Filename':<26} {'Dur(s)':>8} {'Peak(dBFS)':>11} {'RMS(dBFS)':>10} {'Size(KB)':>10}")
    print("-" * 74)
    for name, st in results:
        print(
            f"{name:<26} {st['duration_s']:>8.2f} {st['peak_dbfs']:>11.2f} "
            f"{st['rms_dbfs']:>10.2f} {st['size_bytes'] / 1024.0:>10.1f}"
        )


if __name__ == "__main__":
    main()
