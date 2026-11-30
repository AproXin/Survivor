#!/usr/bin/env python3
"""
Phase 1: Upgrade the remaining 5 legacy single-strip sprites into full S-grade
4-direction (s, e, n, w) 76-frame cel sheets (_cel.png + _cel.json) matching the
exact Godot 4.7.2 & Ink Night Lamp Bearer specification:
  - elite_ghost      (噬魂煞鬼 · 诡界精英 · vermilion allowed)
  - elite_jiangshi   (镇煞铜甲僵 · 诡界精英 · vermilion allowed)
  - wisp_caster      (幽灯咒师 · 诡界远程 · STRICT Zero-Vermilion)
  - punisher         (白无常 · 禁忌惩戒 · vermilion allowed)
  - white_stranger   (白衣异客 · 诡界奇人 · STRICT Zero-Vermilion)

Guarantees:
  - 76 frames (19 per direction: idle 4, move 6, attack 4, hit 2, death 3)
  - 0 border clipping (margin >= 2px)
  - Exact E <-> W horizontal mirror (0px mismatch)
  - Strictly integer frameTags & valid pivots
  - Strict Zero-Vermilion on wisp_caster & white_stranger
  - Appends/updates all 5 actors in assets/sprites/cel_manifest.json (15 total)
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from optimize_character_animations import (
    read_png_rgba,
    write_png_rgba,
    crop_cell,
    flip_h,
    get_bbox,
    set_px,
    draw_disc,
    add_step_dust,
)
from polish_all_sprites import (
    INK_DARK,
    paste_cell,
    warp_sprite,
    clamp_sprite_inside_margin,
    remove_floating_speckles,
    draw_curved_ribbon,
    enforce_zero_vermilion,
    build_clean_hit_frames,
    build_clean_death_frames,
    composite_layer,
    add_1px_outline,
)

SPRITES_DIR = "assets/sprites"
CELL = 64

ACTORS_CONFIG = [
    {
        "key": "elite_ghost",
        "name": "噬魂煞鬼（精英）",
        "role": "诡界精英 · 4方向 · 血符啸袭",
        "category": "night_elite",
        "size": 64,
        "scale": 1.44,
        "offset_y": -16,
        "fps": 10,
        "allow_vermilion": True,
        "style": "float_wraith",
        "back_head_col": (182, 188, 184, 255),
        "back_shade_col": (122, 132, 130, 255),
        "back_robe_col": (152, 162, 158, 255),
    },
    {
        "key": "elite_jiangshi",
        "name": "镇煞铜甲僵（精英）",
        "role": "诡界精英 · 4方向 · 官印重跃",
        "category": "night_elite",
        "size": 64,
        "scale": 1.50,
        "offset_y": -20,
        "fps": 9,
        "allow_vermilion": True,
        "style": "hop_armored",
        "back_head_col": (42, 48, 52, 255),
        "back_shade_col": (26, 30, 34, 255),
        "back_robe_col": (56, 66, 70, 255),
    },
    {
        "key": "wisp_caster",
        "name": "幽灯咒师",
        "role": "诡界远程 · 4方向 · 幽火三星弹",
        "category": "night_enemy",
        "size": 64,
        "scale": 1.32,
        "offset_y": -15,
        "fps": 10,
        "allow_vermilion": False,
        "style": "caster_orb",
        "back_head_col": (54, 72, 68, 255),
        "back_shade_col": (34, 48, 46, 255),
        "back_robe_col": (66, 88, 82, 255),
    },
    {
        "key": "punisher",
        "name": "白无常（惩戒者）",
        "role": "禁忌惩戒 · 4方向 · 勾魂赤链",
        "category": "night_elite",
        "size": 64,
        "scale": 1.56,
        "offset_y": -20,
        "fps": 10,
        "allow_vermilion": True,
        "style": "tall_enforcer",
        "back_head_col": (205, 206, 198, 255),
        "back_shade_col": (154, 158, 152, 255),
        "back_robe_col": (184, 188, 182, 255),
    },
    {
        "key": "white_stranger",
        "name": "白衣异客",
        "role": "诡界奇人 · 4方向 · 素袖墨扇",
        "category": "npc",
        "size": 64,
        "scale": 1.34,
        "offset_y": -16,
        "fps": 10,
        "allow_vermilion": False,
        "style": "graceful_hanfu",
        "back_head_col": (22, 26, 32, 255),
        "back_shade_col": (14, 18, 24, 255),
        "back_robe_col": (196, 200, 192, 255),
    },
]


def _lerp_rgb(c0, c1, t):
    t = max(0.0, min(1.0, t))
    return (
        int(round(c0[0] + (c1[0] - c0[0]) * t)),
        int(round(c0[1] + (c1[1] - c0[1]) * t)),
        int(round(c0[2] + (c1[2] - c0[2]) * t)),
        255,
    )


def synthesize_north_from_south(south_buf, cfg):
    """Build an authentic back-facing (North) view preserving silhouette & palette while
    cleanly replacing facial features, front eyes, and front chest emblems with smooth
    silhouette-hugging cylindrical dorsal cel shading (no barcode stripes or hard boxes)."""
    w = h = CELL
    out = bytearray(south_buf)
    minx, miny, maxx, maxy, cx, cy = get_bbox(out, w, h)
    if maxy <= miny:
        return out
    body_h = max(1, maxy - miny)

    bh = cfg["back_head_col"]
    bs = cfg["back_shade_col"]
    br = cfg["back_robe_col"]
    style = cfg["style"]

    # Derive crisp 3-tone cel ramps for head & robe back
    head_hi = _lerp_rgb(bh, (245, 245, 240, 255), 0.14)
    head_mid = bh
    head_sh = bs
    robe_hi = _lerp_rgb(br, (245, 245, 240, 255), 0.12)
    robe_mid = br
    robe_sh = bs
    collar_col = _lerp_rgb(bs, (12, 16, 20, 255), 0.45)

    # Precompute per-row horizontal spans so shading follows the curved silhouette naturally
    row_spans = {}
    for y in range(miny, maxy + 1):
        lx, rx = w, -1
        for x in range(minx, maxx + 1):
            if out[(y * w + x) * 4 + 3] > 30:
                if x < lx:
                    lx = x
                if x > rx:
                    rx = x
        if rx >= lx:
            row_spans[y] = (lx, rx)

    for y in range(miny, maxy + 1):
        span = row_spans.get(y)
        if not span:
            continue
        lx, rx = span
        rw = max(1, rx - lx)
        rcx = (lx + rx) * 0.5
        vy = (y - miny) / float(body_h)

        for x in range(lx, rx + 1):
            o = (y * w + x) * 4
            a = out[o + 3]
            vy = (y - miny) / float(body_h)
            # Fill any tiny interior transparent cavity inside upper hood/torso (e.g., elite_ghost open mouth)
            if a <= 30:
                if 0.08 <= vy <= 0.65 and lx + 3 <= x <= rx - 3:
                    t = (x - lx) / float(rw)
                    dome = math.sin(max(0.0, min(1.0, t)) * math.pi)
                    col = head_hi if (vy <= 0.40 and dome > 0.72) else (head_mid if vy <= 0.40 else robe_mid)
                    out[o : o + 4] = bytes(col)
                continue
            r, g, b = out[o], out[o + 1], out[o + 2]

            # Preserve true outermost 1px dark ink silhouette contour (never interior eye/mouth rings!)
            is_true_perimeter = (x <= lx + 1 or x >= rx - 1 or y <= miny + 1 or y >= maxy - 1)
            if not is_true_perimeter:
                # Check if neighbor is outside span (concave outer edge like between sleeve & torso)
                for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = x + ox, y + oy
                    nspan = row_spans.get(ny)
                    if not nspan or nx < nspan[0] or nx > nspan[1]:
                        is_true_perimeter = True
                        break
            if is_true_perimeter and r < 42 and g < 42 and b < 42:
                continue

            # Keep lower hem / feet subtly shaded from original sprite
            if vy > 0.85:
                out[o] = max(12, int(r * 0.88))
                out[o + 1] = max(14, int(g * 0.88))
                out[o + 2] = max(16, int(b * 0.88))
                continue

            t = (x - lx) / float(rw)  # 0 (left edge) -> 1 (right edge)
            dome = math.sin(max(0.0, min(1.0, t)) * math.pi)
            # Gentle organic fabric fold curvature (NO high-frequency vertical stripes!)
            fold = math.sin((t - 0.5) * math.pi * 2.2 + vy * 2.4) * 0.10
            lum = dome * 0.86 + fold - (vy - 0.35) * 0.12

            def pick_cel(hi, mid, sh, v):
                if v > 0.72:
                    return hi
                if v > 0.38:
                    return mid
                return sh

            if style == "graceful_hanfu":
                # Smooth cascading ink hair dome down upper back over luminous ivory hanfu
                hair_cutoff = 0.44 + 0.14 * (dome ** 1.3)
                if vy <= hair_cutoff and abs(t - 0.5) <= 0.38:
                    # Sleek dark ink hair with soft glossy crown highlight
                    h_lum = dome * 0.9 - abs(vy - 0.20) * 0.8
                    col = head_hi if h_lum > 0.68 else (head_mid if h_lum > 0.34 else head_sh)
                    out[o : o + 4] = bytes(col)
                else:
                    # Flowing ivory-celadon back hanfu with subtle curved waist sash
                    if 0.58 <= vy <= 0.65 and abs(t - 0.5) <= 0.34:
                        col = _lerp_rgb((118, 148, 140, 255), bs, 0.25 if dome > 0.5 else 0.55)
                    else:
                        col = pick_cel(robe_hi, robe_mid, robe_sh, lum)
                    out[o : o + 4] = bytes(col)

            elif style == "tall_enforcer":
                # Tall white conical mourning hat + smooth white back cloak + dark waist sash
                if vy < 0.24:
                    # Keep conical hat silhouette, smooth dorsal cel shading
                    col = pick_cel(head_hi, head_mid, head_sh, dome * 0.92)
                    out[o : o + 4] = bytes(col)
                elif 0.24 <= vy <= 0.34:
                    # Back of hat brim / neck shadow band
                    col = collar_col if vy > 0.30 else head_sh
                    out[o : o + 4] = bytes(col)
                elif 0.56 <= vy <= 0.64 and abs(t - 0.5) <= 0.34:
                    # Dark ink waist sash knot on back
                    col = collar_col if abs(t - 0.5) < 0.12 else _lerp_rgb(collar_col, bs, 0.45)
                    out[o : o + 4] = bytes(col)
                else:
                    col = pick_cel(robe_hi, robe_mid, robe_sh, lum)
                    out[o : o + 4] = bytes(col)

            elif style == "float_wraith":
                # Unified hooded shroud back curving cleanly into draped tattered cloak
                hood_curve = 0.38 + 0.06 * dome
                if vy <= hood_curve:
                    col = pick_cel(head_hi, head_mid, head_sh, dome * 0.92 - vy * 0.25)
                elif abs(vy - hood_curve) < 0.04:
                    col = head_sh
                else:
                    col = pick_cel(robe_hi, robe_mid, robe_sh, lum)
                out[o : o + 4] = bytes(col)

            elif style == "hop_armored":
                # Rounded dark official Qing hat crown + braided queue + armored official back
                if vy <= 0.26:
                    # Official hat crown with subtle red/bronze top finial preserved near top center
                    if vy < 0.11 and abs(x - rcx) <= 2.2:
                        continue
                    col = pick_cel(head_hi, head_mid, head_sh, dome * 0.88)
                    out[o : o + 4] = bytes(col)
                elif 0.26 < vy <= 0.33:
                    # High collar / hat brim shadow
                    col = collar_col
                    out[o : o + 4] = bytes(col)
                elif 0.33 < vy <= 0.58 and abs(x - rcx) <= 1.6:
                    # Dark braided queue down the center back
                    col = collar_col if (y % 3 != 0) else head_mid
                    out[o : o + 4] = bytes(col)
                elif 0.40 <= vy <= 0.54 and 0.30 <= t <= 0.70:
                    # Subtle armored dorsal backplate (bronze-slate tone)
                    plate = _lerp_rgb(robe_hi, (96, 108, 104, 255), 0.35)
                    col = plate if dome > 0.62 else robe_mid
                    out[o : o + 4] = bytes(col)
                else:
                    col = pick_cel(robe_hi, robe_mid, robe_sh, lum)
                    out[o : o + 4] = bytes(col)

            else:  # caster_orb (wisp_caster)
                # Pointed jade-ink hood curving smoothly into draped sage-jade cloak back
                hood_curve = 0.37 + 0.08 * dome
                if vy <= hood_curve:
                    col = pick_cel(head_hi, head_mid, head_sh, dome * 0.92 - vy * 0.2)
                elif abs(vy - hood_curve) < 0.035:
                    col = collar_col
                else:
                    col = pick_cel(robe_hi, robe_mid, robe_sh, lum)
                out[o : o + 4] = bytes(col)

    return out


def synthesize_east_profile(south_buf, shear_extra=0.0, dy_extra=0.0):
    """Synthesize a genuine 3/4 East-facing profile from a front-facing sprite by
    narrowing torso width, leaning forward toward +X, shifting inner facial/chest
    features rightward, and shading the trailing (-X) dorsal edge."""
    w = h = CELL
    warped = warp_sprite(
        south_buf,
        w,
        h,
        dx=1.8,
        dy=dy_extra,
        sx=0.88,
        sy=1.0,
        shear_x=3.2 + shear_extra,
    )
    minx, miny, maxx, maxy, cx, cy = get_bbox(warped, w, h)
    if maxy <= miny:
        return warped
    out = bytearray(warped)
    body_h = max(1, maxy - miny)

    # Shift inner pixels (head & torso, excluding outer border) +2px toward +X so
    # face/talisman/arms read clearly as turning 3/4 East rather than staring front!
    for y in range(miny + 2, maxy - 2):
        lx, rx = w, -1
        for x in range(minx, maxx + 1):
            if warped[(y * w + x) * 4 + 3] > 30:
                if x < lx:
                    lx = x
                if x > rx:
                    rx = x
        if rx - lx < 8:
            continue
        vy = (y - miny) / float(body_h)
        shift = 3 if vy < 0.58 else 2
        for x in range(lx + 1, rx):
            dst_o = (y * w + x) * 4
            if warped[dst_o + 3] <= 30:
                continue
            sx_src = max(lx + 1, x - shift)
            src_o = (y * w + sx_src) * 4
            if warped[src_o + 3] > 30:
                r, g, b, a = warped[src_o], warped[src_o + 1], warped[src_o + 2], warped[src_o + 3]
                t = (x - lx) / float(max(1, rx - lx))
                if t < 0.26:
                    # Subtle back-edge shadow on trailing left side
                    r = max(12, int(r * 0.78))
                    g = max(14, int(g * 0.78))
                    b = max(16, int(b * 0.80))
                elif t > 0.78 and 0.25 <= vy <= 0.65:
                    # Subtle forward rim light on leading East side
                    r = min(255, int(r * 1.08 + 6))
                    g = min(255, int(g * 1.08 + 6))
                    b = min(255, int(b * 1.06 + 5))
                out[dst_o] = r
                out[dst_o + 1] = g
                out[dst_o + 2] = b
                out[dst_o + 3] = a
    return clamp_sprite_inside_margin(out, w, h, 3)


def build_idle_frames(base, style, direction):
    """4 smooth breathing/floating idle frames tailored to character archetype."""
    frames = []
    if style == "float_wraith":
        params = [
            (0.0, 0.0, 1.00, 1.00, 0.0),
            (0.0, -1.6, 0.99, 1.02, 0.5),
            (0.0, -2.5, 1.01, 0.99, 0.0),
            (0.0, -1.2, 1.00, 1.01, -0.5),
        ]
    elif style == "hop_armored":
        params = [
            (0.0, 0.0, 1.00, 1.00, 0.0),
            (0.0, 0.4, 1.02, 0.98, 0.4),
            (0.0, -0.5, 0.99, 1.01, 0.0),
            (0.0, 0.2, 1.01, 0.99, -0.4),
        ]
    elif style == "caster_orb":
        params = [
            (0.0, 0.0, 1.00, 1.00, 0.0),
            (0.0, -1.3, 0.99, 1.02, 0.3),
            (0.0, -2.0, 1.01, 1.00, 0.0),
            (0.0, -0.9, 1.00, 1.01, -0.3),
        ]
    elif style == "tall_enforcer":
        params = [
            (0.0, 0.0, 1.00, 1.00, 0.0),
            (0.0, -0.8, 0.99, 1.01, 0.6),
            (0.0, 0.3, 1.01, 0.99, 0.0),
            (0.0, -0.6, 1.00, 1.01, -0.6),
        ]
    else:  # graceful_hanfu
        params = [
            (0.0, 0.0, 1.00, 1.00, 0.0),
            (0.0, -0.8, 1.00, 1.01, 0.7),
            (0.0, -1.2, 1.01, 0.99, 0.0),
            (0.0, -0.5, 1.00, 1.01, -0.7),
        ]

    for dx, dy, sx, sy, sh in params:
        f = warp_sprite(base, CELL, CELL, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=sh)
        frames.append(clamp_sprite_inside_margin(f, CELL, CELL, 2))
    return frames


def build_move_frames(base, alt_base, style, direction):
    """6 expressive directional locomotion frames."""
    frames = []
    fwd = 1.0 if direction == "e" else 0.0
    if style == "hop_armored":
        specs = [
            (base, 0.0, 1.4, 1.05, 0.93, 0.5 * fwd, False),
            (alt_base, 1.2 * fwd, -3.5, 0.96, 1.06, 2.2 * fwd, False),
            (alt_base, 2.2 * fwd, -6.2, 0.95, 1.07, 2.8 * fwd, False),
            (base, 1.8 * fwd, -4.5, 0.97, 1.04, 1.8 * fwd, False),
            (base, 0.8 * fwd, -1.2, 1.01, 0.99, 0.8 * fwd, False),
            (base, 0.0, 1.6, 1.06, 0.92, -0.4 * fwd, True),
        ]
    elif style == "float_wraith":
        specs = [
            (base, 0.0, -1.0, 1.00, 1.00, 1.6 * fwd, False),
            (alt_base, 1.5 * fwd, -3.2, 1.02, 0.98, 3.2 * fwd, False),
            (alt_base, 2.5 * fwd, -4.4, 1.03, 0.97, 3.8 * fwd, False),
            (base, 1.8 * fwd, -2.8, 1.01, 0.99, 2.6 * fwd, False),
            (base, 0.8 * fwd, -1.5, 0.99, 1.01, 1.8 * fwd, False),
            (alt_base, 0.2 * fwd, -2.2, 1.00, 1.00, 2.2 * fwd, False),
        ]
    elif style == "caster_orb":
        specs = [
            (base, 0.0, -0.8, 1.00, 1.00, 1.2 * fwd, False),
            (alt_base, 1.0 * fwd, -2.4, 0.99, 1.02, 2.2 * fwd, False),
            (alt_base, 1.8 * fwd, -3.2, 1.01, 0.99, 2.6 * fwd, False),
            (base, 1.2 * fwd, -2.0, 1.00, 1.01, 1.8 * fwd, False),
            (base, 0.4 * fwd, -1.0, 0.99, 1.01, 1.0 * fwd, False),
            (alt_base, 0.0, -1.8, 1.00, 1.00, 1.4 * fwd, False),
        ]
    elif style == "tall_enforcer":
        specs = [
            (base, 0.0, 0.0, 1.00, 1.00, 1.5 * fwd, True),
            (alt_base, 1.4 * fwd, -2.0, 0.98, 1.03, 2.8 * fwd, False),
            (alt_base, 2.2 * fwd, -1.0, 1.02, 0.98, 3.2 * fwd, False),
            (base, 1.2 * fwd, 0.4, 1.03, 0.97, 1.8 * fwd, True),
            (alt_base, 0.4 * fwd, -1.8, 0.98, 1.02, 2.2 * fwd, False),
            (base, 0.0, -0.5, 1.01, 0.99, 1.0 * fwd, False),
        ]
    else:  # graceful_hanfu
        specs = [
            (base, 0.0, 0.0, 1.00, 1.00, 1.2 * fwd, False),
            (alt_base, 1.0 * fwd, -1.5, 0.99, 1.02, 2.2 * fwd, False),
            (alt_base, 1.8 * fwd, -2.2, 1.01, 0.99, 2.6 * fwd, False),
            (base, 1.2 * fwd, -0.8, 1.02, 0.98, 1.6 * fwd, False),
            (alt_base, 0.6 * fwd, -1.8, 0.99, 1.02, 1.8 * fwd, False),
            (base, 0.0, -0.4, 1.00, 1.00, 0.8 * fwd, False),
        ]

    for idx, (src, dx, dy, sx, sy, sh, dust) in enumerate(specs):
        f = warp_sprite(src, CELL, CELL, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=sh)
        if dust and style != "float_wraith":
            _, _, _, maxy, cx, _ = get_bbox(f, CELL, CELL)
            add_step_dust(f, CELL, CELL, cx - (4 if direction == "e" else 0), min(CELL - 3, maxy), idx, (96, 108, 104, 150))
        frames.append(clamp_sprite_inside_margin(f, CELL, CELL, 2))
    return frames


def build_attack_frames(base, atk_base, cfg, direction):
    """4 crisp, silhouette-readable cel attack frames with clean directional strike arcs."""
    style = cfg["style"]
    allow_v = cfg["allow_vermilion"]
    frames = []
    if direction == "e":
        fx, fy = 1.0, 0.0
    elif direction == "s":
        fx, fy = 0.0, 1.0
    else:  # n
        fx, fy = 0.0, -1.0

    # Shift body slightly left during East strike so forward weapon arc clears face/body with 0 clipping!
    poses = [
        (base, -3.5 * fx, -1.0 - 1.5 * fy, 0.95, 1.05, -3.5 * fx),
        (atk_base, 1.5 * fx, -2.0 + 2.5 * fy, 1.06, 0.96, 5.0 * fx),
        (atk_base, 0.5 * fx, -0.8 + 1.8 * fy, 1.03, 0.98, 3.2 * fx),
        (base, 0.0, 0.0, 1.00, 1.00, 1.0 * fx),
    ]

    for idx, (src, dx, dy, sx, sy, sh) in enumerate(poses):
        f = warp_sprite(src, CELL, CELL, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=sh)
        f = clamp_sprite_inside_margin(f, CELL, CELL, 3)
        _, fminy, fmaxx, fmaxy, fcx, _ = get_bbox(f, CELL, CELL)
        anchor_y = (fminy + fmaxy) * 0.52

        if idx in (1, 2):
            if style == "float_wraith":
                core = (242, 128, 102, 255)
                edge = (196, 56, 38, 255)
                if direction == "e":
                    rx0 = min(52, fmaxx - 4)
                    pts1 = [(rx0, anchor_y - 8), (min(57, rx0 + 8), anchor_y - 4), (min(60, rx0 + 13), anchor_y + 2)]
                    pts2 = [(rx0 - 1, anchor_y - 1), (min(56, rx0 + 7), anchor_y + 3), (min(59, rx0 + 11), anchor_y + 9)]
                elif direction == "s":
                    pts1 = [(fcx - 12, anchor_y + 4), (fcx - 4, min(58, anchor_y + 14)), (fcx + 8, min(59, anchor_y + 16))]
                    pts2 = [(fcx - 8, anchor_y + 9), (fcx + 2, min(59, anchor_y + 18)), (fcx + 12, min(57, anchor_y + 12))]
                else:
                    pts1 = [(fcx - 10, max(5, fminy + 2)), (fcx, max(3, fminy - 3)), (fcx + 11, max(6, fminy + 3))]
                    pts2 = [(fcx - 6, max(7, fminy + 5)), (fcx + 4, max(4, fminy)), (fcx + 12, max(8, fminy + 6))]
                w_scale = 1.0 if idx == 1 else 0.65
                draw_curved_ribbon(f, CELL, CELL, pts1, [2.6 * w_scale, 3.4 * w_scale, 1.3 * w_scale], core, edge, INK_DARK)
                draw_curved_ribbon(f, CELL, CELL, pts2, [2.0 * w_scale, 2.6 * w_scale, 1.1 * w_scale], core, edge, INK_DARK)

            elif style == "hop_armored":
                core = (245, 198, 106, 255)
                edge = (204, 62, 42, 255)
                if direction == "e":
                    rx0 = min(50, fmaxx - 3)
                    pts = [(rx0, anchor_y - 10), (min(57, rx0 + 8), anchor_y - 1), (min(59, rx0 + 10), anchor_y + 11)]
                elif direction == "s":
                    pts = [(fcx - 13, anchor_y + 4), (fcx, min(58, anchor_y + 16)), (fcx + 13, anchor_y + 5)]
                else:
                    pts = [(fcx - 12, max(6, fminy + 4)), (fcx, max(3, fminy - 3)), (fcx + 12, max(6, fminy + 4))]
                w_scale = 1.0 if idx == 1 else 0.7
                draw_curved_ribbon(f, CELL, CELL, pts, [2.5 * w_scale, 3.9 * w_scale, 1.6 * w_scale], core, edge, INK_DARK)

            elif style == "caster_orb":
                core = (212, 252, 238, 255)
                edge = (82, 184, 158, 255)
                layer = bytearray(CELL * CELL * 4)
                ox = min(56, fcx + 17) if direction == "e" else fcx
                oy = anchor_y - 2 if direction == "e" else (min(56, anchor_y + 14) if direction == "s" else max(7, fminy + 2))
                rad = 5.0 if idx == 1 else 3.5
                draw_disc(layer, CELL, CELL, ox, oy, rad + 1.2, edge)
                draw_disc(layer, CELL, CELL, ox, oy, rad * 0.62, core)
                ang0 = 0.4 if idx == 1 else 1.3
                for k in range(2):
                    a = ang0 + k * math.pi
                    wx = max(4, min(59, ox + math.cos(a) * 8.5))
                    wy = max(4, min(59, oy + math.sin(a) * 6.5))
                    draw_disc(layer, CELL, CELL, wx, wy, 2.1, core)
                layer = add_1px_outline(layer, CELL, CELL, INK_DARK)
                composite_layer(f, layer, CELL, CELL)

            elif style == "tall_enforcer":
                core = (232, 82, 58, 255)
                edge = (74, 84, 90, 255)
                if direction == "e":
                    pts = [(fcx + 6, anchor_y - 1), (fcx + 14, anchor_y - 6), (min(59, fcx + 22), anchor_y + 2)]
                elif direction == "s":
                    pts = [(fcx - 10, anchor_y + 2), (fcx - 2, min(57, anchor_y + 14)), (fcx + 11, min(56, anchor_y + 10))]
                else:
                    pts = [(fcx - 9, max(6, fminy + 6)), (fcx + 1, max(3, fminy - 2)), (fcx + 10, max(6, fminy + 5))]
                w_scale = 1.0 if idx == 1 else 0.72
                draw_curved_ribbon(f, CELL, CELL, pts, [2.2 * w_scale, 3.0 * w_scale, 2.2 * w_scale], core, edge, INK_DARK)

            else:  # graceful_hanfu (white_stranger, ZERO-VERMILION!)
                core = (242, 246, 236, 255)
                edge = (112, 168, 156, 255)
                if direction == "e":
                    pts = [(fcx + 7, anchor_y - 7), (fcx + 16, anchor_y - 2), (min(59, fcx + 22), anchor_y + 7)]
                elif direction == "s":
                    pts = [(fcx - 12, anchor_y + 3), (fcx, min(58, anchor_y + 14)), (fcx + 12, anchor_y + 3)]
                else:
                    pts = [(fcx - 11, max(6, fminy + 5)), (fcx, max(3, fminy - 2)), (fcx + 11, max(6, fminy + 5))]
                w_scale = 1.0 if idx == 1 else 0.7
                draw_curved_ribbon(f, CELL, CELL, pts, [2.4 * w_scale, 3.8 * w_scale, 1.5 * w_scale], core, edge, INK_DARK)

        f = clamp_sprite_inside_margin(f, CELL, CELL, 2)
        if not allow_v:
            enforce_zero_vermilion(f, CELL, CELL)
        frames.append(f)
    return frames


def make_frame_tags_4dir():
    tags = []
    # Match exact ghost_cel.json tag naming + aliases
    dir_specs = [
        ("s", 0, True, ""),
        ("e", 19, True, "_side"),
        ("n", 38, True, "_up"),
        ("w", 57, False, ""),
    ]
    colors = {
        "idle": "#588296ff",
        "move": "#7ea890ff",
        "attack": "#d87a58ff",
        "hit": "#b48a5aff",
        "death": "#6b7880ff",
    }
    spans = [
        ("idle", 0, 3),
        ("move", 4, 9),
        ("attack", 10, 13),
        ("hit", 14, 15),
        ("death", 16, 18),
    ]
    for d, base_idx, has_alias, alias_suf in dir_specs:
        for act, a0, a1 in spans:
            tags.append({
                "name": f"{act}_{d}",
                "from": int(base_idx + a0),
                "to": int(base_idx + a1),
                "direction": "forward",
                "color": colors[act],
            })
            if has_alias:
                alias_name = f"{act}{alias_suf}"
                tags.append({
                    "name": alias_name,
                    "from": int(base_idx + a0),
                    "to": int(base_idx + a1),
                    "direction": "forward",
                    "color": colors[act],
                })
    return tags


def generate_actor(cfg):
    key = cfg["key"]
    allow_v = cfg["allow_vermilion"]
    src_path = os.path.join(SPRITES_DIR, f"{key}.png")
    sw, sh, spx = read_png_rgba(src_path)

    # Extract canonical legacy frames & clean floating speckles
    raw0 = remove_floating_speckles(crop_cell(spx, sw, 0 * CELL, 0, CELL, CELL), CELL, CELL, max_comp_size=10)
    raw1 = remove_floating_speckles(crop_cell(spx, sw, 1 * CELL, 0, CELL, CELL), CELL, CELL, max_comp_size=10)
    raw2 = remove_floating_speckles(crop_cell(spx, sw, 2 * CELL, 0, CELL, CELL), CELL, CELL, max_comp_size=10)
    raw3 = remove_floating_speckles(crop_cell(spx, sw, 3 * CELL, 0, CELL, CELL), CELL, CELL, max_comp_size=10)

    if not allow_v:
        for buf in (raw0, raw1, raw2, raw3):
            enforce_zero_vermilion(buf, CELL, CELL)

    # Center each base cleanly inside 64x64 with >= 3px safe margin
    base_s = clamp_sprite_inside_margin(raw0, CELL, CELL, 3)
    alt_s = clamp_sprite_inside_margin(raw1, CELL, CELL, 3)

    # East base: enforce unified +X East facing & consistent height across all 5 upgraded actors
    _, s_miny, _, s_maxy, _, _ = get_bbox(base_s, CELL, CELL)
    _, e_miny, _, e_maxy, _, _ = get_bbox(raw2, CELL, CELL)
    s_h = max(1, s_maxy - s_miny)
    e_h = max(1, e_maxy - e_miny)

    if key == "white_stranger":
        # Legacy frame 2 faces LEFT (-X); flip horizontally so East faces RIGHT (+X) like all other 14 actors,
        # and derive alt_e cleanly from base_e so move_e & attack_e remain 100% consistent +X East!
        raw2_e = flip_h(raw2, CELL, CELL)
        base_e = clamp_sprite_inside_margin(raw2_e, CELL, CELL, 3)
        alt_e = clamp_sprite_inside_margin(
            warp_sprite(base_e, CELL, CELL, dx=1.0, dy=-1.0, sx=1.02, sy=0.99, shear_x=1.6),
            CELL,
            CELL,
            3,
        )
    elif key == "elite_jiangshi":
        # Legacy frame 2 is front-facing (South); synthesize a genuine 3/4 East turn with rightward torso/head shift!
        base_e = synthesize_east_profile(base_s, shear_extra=0.0, dy_extra=0.0)
        alt_e = synthesize_east_profile(alt_s, shear_extra=0.8, dy_extra=-1.2)
    elif key == "elite_ghost":
        # Legacy frame 2 crouches (46px vs 55px South); gently restore height so East/West matches South/North!
        e_scale_y = min(1.16, max(1.0, (s_h * 0.96) / float(max(1, e_h))))
        base_e = clamp_sprite_inside_margin(warp_sprite(raw2, CELL, CELL, sx=1.02, sy=e_scale_y), CELL, CELL, 3)
        alt_e = clamp_sprite_inside_margin(warp_sprite(raw3, CELL, CELL, sx=1.02, sy=e_scale_y), CELL, CELL, 3)
    elif e_h >= s_h * 0.82:
        base_e = clamp_sprite_inside_margin(raw2, CELL, CELL, 3)
        alt_e = clamp_sprite_inside_margin(raw3, CELL, CELL, 3) if (get_bbox(raw3, CELL, CELL)[3] - get_bbox(raw3, CELL, CELL)[1]) >= s_h * 0.78 else base_e
    else:
        base_e = clamp_sprite_inside_margin(warp_sprite(base_s, CELL, CELL, dx=1.0, sx=0.94, sy=1.0, shear_x=2.2), CELL, CELL, 3)
        alt_e = clamp_sprite_inside_margin(warp_sprite(alt_s, CELL, CELL, dx=1.5, sx=0.95, sy=1.0, shear_x=2.8), CELL, CELL, 3)

    # North base: genuine back-facing synthesis from South
    base_n = clamp_sprite_inside_margin(synthesize_north_from_south(base_s, cfg), CELL, CELL, 3)
    alt_n = clamp_sprite_inside_margin(synthesize_north_from_south(alt_s, cfg), CELL, CELL, 3)

    # Build 19 frames for s, e, n
    dir_frames = {}
    for d, b0, b1 in (("s", base_s, alt_s), ("e", base_e, alt_e), ("n", base_n, alt_n)):
        idle = build_idle_frames(b0, cfg["style"], d)
        move = build_move_frames(b0, b1, cfg["style"], d)
        atk = build_attack_frames(b0, b1, cfg, d)
        hit = build_clean_hit_frames(b0, CELL, CELL, d, allow_vermilion=allow_v)
        death = build_clean_death_frames(b0, CELL, CELL, d, allow_vermilion=allow_v)
        seq = idle + move + atk + hit + death
        assert len(seq) == 19
        dir_frames[d] = seq

    # West = EXACT horizontal mirror of East (0px mirror error guaranteed!)
    dir_frames["w"] = [flip_h(cell, CELL, CELL) for cell in dir_frames["e"]]

    # Assemble 76-frame horizontal strip (4864 x 64)
    all_frames = []
    frame_entries = []
    durations = [160.0] * 4 + [85.0] * 6 + [75.0, 70.0, 80.0, 95.0] + [85.0, 90.0] + [110.0, 125.0, 150.0]
    names = (
        [f"idle_{{d}}_{i:02d}.png" for i in range(1, 5)]
        + [f"move_{{d}}_{i:02d}.png" for i in range(1, 7)]
        + [f"attack_{{d}}_{i:02d}.png" for i in range(1, 5)]
        + [f"hit_{{d}}_{i:02d}.png" for i in range(1, 3)]
        + [f"death_{{d}}_{i:02d}.png" for i in range(1, 4)]
    )

    out_w = 76 * CELL
    out_rgba = bytearray(out_w * CELL * 4)
    idx = 0
    for d in ("s", "e", "n", "w"):
        for local_i, cell in enumerate(dir_frames[d]):
            if not allow_v:
                enforce_zero_vermilion(cell, CELL, CELL)
            paste_cell(out_rgba, out_w, idx * CELL, 0, CELL, CELL, cell)
            _, _, _, maxy, cx, _ = get_bbox(cell, CELL, CELL)
            frame_entries.append({
                "filename": names[local_i].format(d=d),
                "frame": {"x": idx * CELL, "y": 0, "w": CELL, "h": CELL},
                "rotated": False,
                "trimmed": False,
                "spriteSourceSize": {"x": 0, "y": 0, "w": CELL, "h": CELL},
                "sourceSize": {"w": CELL, "h": CELL},
                "pivot_x": round(float(cx), 2),
                "pivot_y": round(float(maxy), 2),
                "duration": durations[local_i],
            })
            all_frames.append(cell)
            idx += 1

    png_file = f"{key}_cel.png"
    json_file = f"{key}_cel.json"
    write_png_rgba(os.path.join(SPRITES_DIR, png_file), out_w, CELL, out_rgba)

    sheet_doc = {
        "frames": frame_entries,
        "meta": {
            "app": "ink-night-cel-pipeline",
            "version": "4.1",
            "image": png_file,
            "format": "RGBA8888",
            "size": {"w": out_w, "h": CELL},
            "scale": "1",
            "anchor": {"x": 32, "y": 60},
            "frameTags": make_frame_tags_4dir(),
        },
    }
    with open(os.path.join(SPRITES_DIR, json_file), "w", encoding="utf-8") as f:
        json.dump(sheet_doc, f, indent=2, ensure_ascii=False)

    # Measure effective height from idle_s[0]
    _, miny, _, maxy, _, _ = get_bbox(dir_frames["s"][0], CELL, CELL)
    eff_h = round((maxy - miny + 1) * cfg["scale"], 1)
    print(f"[OK] {key}: 76 frames ({out_w}x{CELL}), idle_s_h={maxy - miny + 1}px, eff_h={eff_h}px, vermilion={allow_v}")

    return {
        "key": key,
        "name": cfg["name"],
        "role": cfg["role"],
        "category": cfg["category"],
        "size": CELL,
        "scale": cfg["scale"],
        "offset_y": cfg["offset_y"],
        "fps": cfg["fps"],
        "directions": ["s", "e", "n", "w"],
        "direction_count": 4,
        "cel_path": f"res://assets/sprites/{png_file}",
        "aseprite_json": f"res://assets/sprites/{json_file}",
        "qa_json": f"{key}_cel.qa.json",
        "file": png_file,
        "json_file": json_file,
        "allow_vermilion": allow_v,
        "effective_height_px": eff_h,
    }


def main():
    manifest_path = os.path.join(SPRITES_DIR, "cel_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    existing = {a["key"]: a for a in manifest.get("actors", [])}
    order = [a["key"] for a in manifest.get("actors", [])]

    for cfg in ACTORS_CONFIG:
        entry = generate_actor(cfg)
        existing[entry["key"]] = entry
        if entry["key"] not in order:
            order.append(entry["key"])

    # Clean canonical roster order: Heroes -> Day -> Night -> Elites/Enforcers/Boss -> NPC
    canonical_order = [
        "player_mortal",
        "player_sheng",
        "player_dan",
        "wolf",
        "boar",
        "treant",
        "shanxiao",
        "ghost",
        "jiangshi",
        "wisp_caster",
        "elite_ghost",
        "elite_jiangshi",
        "punisher",
        "boss_magistrate",
        "white_stranger",
    ]
    final_actors = [existing[k] for k in canonical_order if k in existing]
    for k in order:
        if k not in canonical_order and k in existing:
            final_actors.append(existing[k])

    manifest["version"] = "4.1"
    manifest["actors"] = final_actors
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"[DONE] Updated cel_manifest.json with {len(final_actors)} actors.")


if __name__ == "__main__":
    main()
