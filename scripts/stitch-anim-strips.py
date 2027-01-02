#!/usr/bin/env python3
"""
Stitch live Valheim 1.0 multi-frame animation captures (anim_NN_{a,b,c}.png)
into crisp 3-panel Nordic comparison strips (strip_NN_<slug>.png) and a full
contact sheet (anim_strips_overview.png).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
except ImportError:
    if os.environ.get("_STITCH_ANIM_REEXEC") != "1":
        for _alt_py in (
            "/usr/local/bin/python3-intel64",
            "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3-intel64",
        ):
            if os.path.isfile(_alt_py) and os.access(_alt_py, os.X_OK):
                os.environ["_STITCH_ANIM_REEXEC"] = "1"
                os.execv(_alt_py, [_alt_py, *sys.argv])
    raise

DEFAULT_ANIM_DIR = (
    "/Users/nharder/.gemini/antigravity-cli/brain/"
    "51749724-5de4-483b-ab28-87a4518f9adb/scratch/anim_strips"
)

CANONICAL_SEQUENCES: List[Dict[str, Any]] = [
    {
        "index": 1,
        "slug": "01_loki_lever_throw",
        "title": "Loki Pedestal Lever Throw",
        "mod": "ValheimDeathrun",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.18s)", "Frame 3 (Follow-through +0.65s)"],
    },
    {
        "index": 2,
        "slug": "02_pendulum_blade_swing",
        "title": "Pendulum Guillotine Blade Swing",
        "mod": "ValheimDeathrun",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.35s)", "Frame 3 (Follow-through +0.70s)"],
    },
    {
        "index": 3,
        "slug": "03_spleef_floe_crumble",
        "title": "Runic Spleef Glacier Floe Crumble",
        "mod": "ValheimDeathrun",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.30s)", "Frame 3 (Follow-through +0.75s)"],
    },
    {
        "index": 4,
        "slug": "04_prophunt_morph_taunt",
        "title": "Prop Hunt Morph & Jump-Pirouette Taunt",
        "mod": "ValheimPropHunt",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.24s)", "Frame 3 (Follow-through +0.60s)"],
    },
    {
        "index": 5,
        "slug": "05_guesswho_villager_motion",
        "title": "Guess Who Great Hall Villager Motion",
        "mod": "ValheimPropHunt",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.35s)", "Frame 3 (Follow-through +0.75s)"],
    },
    {
        "index": 6,
        "slug": "06_ttt_astrolabe_raven",
        "title": "TTT Detective Astrolabe & Crime-Scene Raven",
        "mod": "ValheimTTT",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.25s)", "Frame 3 (Follow-through +0.55s)"],
    },
    {
        "index": 7,
        "slug": "07_ttt_bot_corpse_kneel",
        "title": "TTT Bot Corpse Inspection & Kneel",
        "mod": "ValheimTTT",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.35s)", "Frame 3 (Follow-through +0.85s)"],
    },
    {
        "index": 8,
        "slug": "08_flood_ballista_recoil",
        "title": "Flood Deck Ballista Fire & Recoil",
        "mod": "ValheimFlood",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.15s)", "Frame 3 (Follow-through +0.55s)"],
    },
    {
        "index": 9,
        "slug": "09_flood_sail_rudder_repair",
        "title": "Flood Barge Sail, Steering Oar & Repair",
        "mod": "ValheimFlood",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.30s)", "Frame 3 (Follow-through +0.70s)"],
    },
    {
        "index": 10,
        "slug": "10_flood_ship_capsize_sink",
        "title": "Flood Barge Capsize & Plunge",
        "mod": "ValheimFlood",
        "frameLabels": ["Frame 1 (t0)", "Frame 2 (Peak +0.55s)", "Frame 3 (Follow-through +1.25s)"],
    },
]

# Nordic dark-slate & forged-gold palette
BG_CANVAS = (14, 18, 24)
BG_HEADER = (22, 29, 39)
BORDER_GOLD = (205, 164, 78)
BORDER_PANEL = (54, 68, 86)
TEXT_GOLD = (242, 206, 120)
TEXT_LIGHT = (232, 238, 245)
TEXT_MUTED = (154, 168, 186)
BADGE_BG = (14, 19, 27, 218)
BADGE_PEAK_BORDER = (235, 188, 82)
BADGE_STD_BORDER = (118, 140, 168)

MOD_PILL_COLORS: Dict[str, Tuple[int, int, int]] = {
    "ValheimDeathrun": (52, 134, 96),
    "ValheimPropHunt": (152, 108, 46),
    "ValheimTTT": (156, 56, 62),
    "ValheimFlood": (44, 110, 152),
}


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/Library/Fonts/Arial Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/Library/Fonts/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def load_manifest(out_dir: Path) -> Dict[int, Dict[str, Any]]:
    manifest_path = out_dir / "anim_manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        by_idx: Dict[int, Dict[str, Any]] = {}
        for entry in data.get("sequences", []):
            idx = int(entry.get("index", 0))
            if idx > 0:
                by_idx[idx] = entry
        return by_idx
    except Exception as exc:
        print(f"[stitch-anim-strips][WARN] Could not parse {manifest_path}: {exc}", file=sys.stderr)
        return {}


def compute_mean_rgb_delta(img_a: Optional[Image.Image], img_b: Optional[Image.Image]) -> Optional[float]:
    if img_a is None or img_b is None:
        return None
    if img_a.size != img_b.size:
        img_b = img_b.resize(img_a.size, Image.Resampling.BILINEAR)
    diff = ImageChops.difference(img_a.convert("RGB"), img_b.convert("RGB"))
    stat = ImageStat.Stat(diff)
    return float(sum(stat.mean) / 3.0)


def fit_panel(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    src = img.convert("RGB")
    src_w, src_h = src.size
    if src_w == target_w and src_h == target_h:
        return src
    scale = max(target_w / src_w, target_h / src_h)
    resized = src.resize((int(round(src_w * scale)), int(round(src_h * scale))), Image.Resampling.LANCZOS)
    left = max(0, (resized.width - target_w) // 2)
    top = max(0, (resized.height - target_h) // 2)
    return resized.crop((left, top, left + target_w, top + target_h))


def make_missing_panel(target_w: int, target_h: int, filename: str) -> Image.Image:
    panel = Image.new("RGB", (target_w, target_h), (24, 28, 36))
    draw = ImageDraw.Draw(panel)
    font = load_font(22, bold=True)
    msg = f"MISSING FRAME: {filename}"
    bbox = draw.textbbox((0, 0), msg, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((target_w - tw) // 2, (target_h - th) // 2), msg, fill=(210, 100, 100), font=font)
    return panel


def draw_badge(
    base_rgba: Image.Image,
    x: int,
    y: int,
    text: str,
    font: ImageFont.ImageFont,
    border_rgb: Tuple[int, int, int],
) -> None:
    overlay = Image.new("RGBA", base_rgba.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    bbox = odraw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 12, 6
    rect = (x, y, x + tw + pad_x * 2, y + th + pad_y * 2)
    odraw.rounded_rectangle(rect, radius=6, fill=BADGE_BG, outline=border_rgb + (240,), width=2)
    odraw.text((x + pad_x, y + pad_y - 1), text, fill=TEXT_LIGHT + (255,), font=font)
    base_rgba.alpha_composite(overlay)


def stitch_single_strip(
    out_dir: Path,
    spec: Dict[str, Any],
    manifest_entry: Optional[Dict[str, Any]],
    strip_width: int = 2400,
) -> Optional[Tuple[Path, float, float]]:
    idx = int(spec["index"])
    slug = str(spec["slug"])
    title = str((manifest_entry or {}).get("title") or spec["title"])
    mod_name = str((manifest_entry or {}).get("mod") or spec["mod"])
    diagnostics = str((manifest_entry or {}).get("diagnostics") or "").strip()
    err_text = str((manifest_entry or {}).get("error") or "").strip()

    frame_names = [f"anim_{idx:02d}_a.png", f"anim_{idx:02d}_b.png", f"anim_{idx:02d}_c.png"]
    frame_paths = [out_dir / fn for fn in frame_names]
    if not any(p.is_file() for p in frame_paths):
        return None

    margin_x = 18
    gutter_x = 16
    header_h = 74
    margin_bottom = 16
    panel_w = (strip_width - (margin_x * 2) - (gutter_x * 2)) // 3
    panel_h = int(round(panel_w * 9.0 / 16.0))
    strip_h = header_h + panel_h + margin_bottom

    raw_imgs: List[Optional[Image.Image]] = []
    for p in frame_paths:
        if p.is_file():
            try:
                raw_imgs.append(Image.open(p).convert("RGB"))
            except Exception as exc:
                print(f"[stitch-anim-strips][WARN] Failed reading {p}: {exc}", file=sys.stderr)
                raw_imgs.append(None)
        else:
            raw_imgs.append(None)

    delta_ab = compute_mean_rgb_delta(raw_imgs[0], raw_imgs[1])
    delta_bc = compute_mean_rgb_delta(raw_imgs[1], raw_imgs[2])

    canvas = Image.new("RGBA", (strip_width, strip_h), BG_CANVAS + (255,))
    draw = ImageDraw.Draw(canvas)

    # Dark Nordic header bar
    draw.rectangle((0, 0, strip_width, header_h - 2), fill=BG_HEADER + (255,))
    draw.line((0, header_h - 2, strip_width, header_h - 2), fill=BORDER_GOLD + (255,), width=2)

    font_title = load_font(26, bold=True)
    font_pill = load_font(16, bold=True)
    font_diag = load_font(16, bold=False)
    font_badge = load_font(18, bold=True)

    # Sequence index + title
    heading = f"{idx:02d}. {title}"
    draw.text((margin_x, 12), heading, fill=TEXT_GOLD + (255,), font=font_title)

    # Mod pill badge next to title
    tbox = draw.textbbox((margin_x, 12), heading, font=font_title)
    pill_x = tbox[2] + 18
    pill_rgb = MOD_PILL_COLORS.get(mod_name, (74, 92, 114))
    pbox = draw.textbbox((0, 0), mod_name, font=font_pill)
    pw, ph = pbox[2] - pbox[0], pbox[3] - pbox[1]
    draw.rounded_rectangle(
        (pill_x, 15, pill_x + pw + 20, 15 + ph + 10),
        radius=5,
        fill=pill_rgb + (255,),
    )
    draw.text((pill_x + 10, 19), mod_name, fill=(250, 250, 252, 255), font=font_pill)

    # Subtitle line: slug + pixel deltas + diagnostics/error
    delta_parts = []
    if delta_ab is not None:
        delta_parts.append(f"dRGB(A->B)={delta_ab:.2f}")
    if delta_bc is not None:
        delta_parts.append(f"dRGB(B->C)={delta_bc:.2f}")
    sub_bits = [slug]
    if delta_parts:
        sub_bits.append("  |  ".join(delta_parts))
    if diagnostics:
        sub_bits.append(diagnostics)
    if err_text:
        sub_bits.append(f"ERROR: {err_text}")
    subtitle = "   ·   ".join(sub_bits)
    draw.text((margin_x, 46), subtitle, fill=(235, 130, 130, 255) if err_text else TEXT_MUTED + (255,), font=font_diag)

    # Labels for each frame
    labels = list((manifest_entry or {}).get("frameLabels") or spec["frameLabels"])
    while len(labels) < 3:
        labels.append(f"Frame {len(labels) + 1}")

    for i in range(3):
        px = margin_x + i * (panel_w + gutter_x)
        py = header_h + 6
        panel_img = (
            fit_panel(raw_imgs[i], panel_w, panel_h)
            if raw_imgs[i] is not None
            else make_missing_panel(panel_w, panel_h, frame_names[i])
        )
        canvas.paste(panel_img.convert("RGBA"), (px, py))

        border_col = BADGE_PEAK_BORDER if i == 1 else BORDER_PANEL
        draw.rectangle(
            (px - 1, py - 1, px + panel_w, py + panel_h),
            outline=border_col + (255,),
            width=2,
        )
        badge_border = BADGE_PEAK_BORDER if i == 1 else BADGE_STD_BORDER
        draw_badge(canvas, px + 10, py + 10, labels[i], font_badge, badge_border)

    out_path = out_dir / f"strip_{slug}.png"
    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path, float(delta_ab or 0.0), float(delta_bc or 0.0)


def build_overview_sheet(out_dir: Path, strip_paths: List[Path], target_width: int = 2000) -> Optional[Path]:
    if not strip_paths:
        return None

    loaded: List[Image.Image] = []
    for sp in strip_paths:
        im = Image.open(sp).convert("RGB")
        scale = target_width / float(im.width)
        loaded.append(im.resize((target_width, int(round(im.height * scale))), Image.Resampling.LANCZOS))

    banner_h = 84
    gap = 14
    total_h = banner_h + sum(im.height for im in loaded) + gap * (len(loaded) + 1)

    sheet = Image.new("RGB", (target_width + 28, total_h), BG_CANVAS)
    draw = ImageDraw.Draw(sheet)
    draw.rectangle((0, 0, sheet.width, banner_h - 2), fill=BG_HEADER)
    draw.line((0, banner_h - 2, sheet.width, banner_h - 2), fill=BORDER_GOLD, width=3)

    font_h1 = load_font(30, bold=True)
    font_h2 = load_font(17, bold=False)
    draw.text((20, 14), "VALHEIM PARTY MODS — LIVE 3-KEYFRAME ANIMATION VERIFICATION", fill=TEXT_GOLD, font=font_h1)
    draw.text(
        (20, 52),
        f"{len(loaded)} live runtime animation strips  |  Silent Valheim 1.0 capture  |  Frame 1 (t0) -> Frame 2 (Peak) -> Frame 3 (Follow-through)",
        fill=TEXT_MUTED,
        font=font_h2,
    )

    y = banner_h + gap
    for im in loaded:
        sheet.paste(im, (14, y))
        y += im.height + gap

    overview_path = out_dir / "anim_strips_overview.png"
    sheet.save(overview_path, format="PNG", optimize=True)
    return overview_path


def parse_only_filter(raw: Optional[str]) -> Optional[set[int]]:
    if not raw:
        return None
    out: set[int] = set()
    for tok in raw.replace(";", ",").split(","):
        t = tok.strip()
        if not t:
            continue
        if t.isdigit():
            out.add(int(t))
        else:
            for spec in CANONICAL_SEQUENCES:
                if t.lower() in spec["slug"].lower():
                    out.add(int(spec["index"]))
    return out or None


def main() -> int:
    parser = argparse.ArgumentParser(description="Stitch Valheim 3-keyframe live animation strips.")
    parser.add_argument("--dir", dest="out_dir", default=DEFAULT_ANIM_DIR, help="Directory with anim_NN_{a,b,c}.png")
    parser.add_argument("--only", dest="only", default=None, help="Optional CSV of sequence indices or slugs")
    parser.add_argument("--strip-width", dest="strip_width", type=int, default=2400, help="Output strip width in pixels")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if not out_dir.is_dir():
        print(f"[stitch-anim-strips][ERROR] Output directory not found: {out_dir}", file=sys.stderr)
        return 1

    manifest_by_idx = load_manifest(out_dir)
    only_set = parse_only_filter(args.only)

    generated: List[Path] = []
    for spec in CANONICAL_SEQUENCES:
        idx = int(spec["index"])
        if only_set is not None and idx not in only_set:
            continue
        result = stitch_single_strip(out_dir, spec, manifest_by_idx.get(idx), strip_width=args.strip_width)
        if result is not None:
            strip_path, dab, dbc = result
            generated.append(strip_path)
            print(f"[stitch-anim-strips] Wrote {strip_path.name}  (dRGB A->B={dab:.2f}, B->C={dbc:.2f})")

    if not generated:
        print(f"[stitch-anim-strips][WARN] No anim_NN_{{a,b,c}}.png frames found in {out_dir}.")
        return 0

    overview = build_overview_sheet(out_dir, generated)
    if overview is not None:
        print(f"[stitch-anim-strips] Wrote overview contact sheet -> {overview}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
