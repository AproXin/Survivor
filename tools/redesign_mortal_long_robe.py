#!/usr/bin/env python3
"""
Unified Cel-Ink Redesign of player_mortal (提灯少年) from Untouched Original Sprite.

Eliminates all waist/lower-body splicing completely:
- Always reads immutable original upper-body art, sage-jade waist sash (青碧腰带), hanging hands,
  lantern, and attack VFX from `.playwright-cli/orig_mortal/player_mortal_cel.png` + `.json`.
- Detects the exact sage-jade waist sash boundary (belt_xl, belt_xr, belt_bot_y) on EVERY frame
  (including leaning/crouching attack frames) so the ankle-length scholar long robe (长袍) flows
  DIRECTLY out from underneath the waist belt with ZERO mid-skirt cut or seam!
- Uses the exact original 2px deep-ink outline ((8, 10, 14)) and exact 5-tone slate Cel-Ink cloth
  ramp sampled from original `idle_s[0]` & `idle_n[0]`, with hanging hands/cuffs layered naturally
  OVER the upper robe hips.
- Beneath the rounded 2px-outlined bottom hem (y=84..85), ONLY crisp traditional cloth shoes
  (千层底布鞋, y=86..90) peek out cleanly — zero exposed calves/legs!
- Rebuilds all 232 frames across all 6 actions (idle, move, attack, hit, flip, death) x 8 directions
  with exact E/W, SE/SW, NE/NW mirror symmetry and strict Ink Night Zero-Vermilion compliance.
"""

import json
import math
import os
import statistics
from collections import deque

from optimize_character_animations import (
    add_step_dust,
    blit_cell,
    build_hero_flip,
    build_hit_frames,
    clean_speckles,
    crop_cell,
    draw_disc,
    find_lantern_center,
    flip_h,
    get_bbox,
    read_png_rgba,
    set_px,
    write_png_rgba,
)

CW = 96
CH = 96
GROUND_Y = 90

# Exact Cel-Ink Palette sampled from original player_mortal_cel.png (idle_s[0] / idle_n[0])
OUTLINE = (8, 10, 14, 255)
ROBE_CREVICE = (24, 27, 37, 255)
ROBE_SHADOW = (37, 41, 53, 255)
ROBE_MID = (54, 59, 73, 255)
ROBE_LIGHT = (73, 79, 96, 255)

# Traditional Scholar Cloth Shoes (千层底布鞋) matching original idle_s[0] / idle_n[0]
SHOE_NEAR_BODY = (40, 46, 58, 255)
SHOE_NEAR_HI = (84, 92, 108, 255)
SOLE_NEAR = (212, 206, 188, 255)
SHOE_FAR_BODY = (22, 26, 34, 255)
SOLE_FAR = (128, 126, 118, 255)

BAYER4 = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]


def get_px(buf, x, y):
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < CW and 0 <= iy < CH:
        o = (iy * CW + ix) * 4
        return (buf[o], buf[o + 1], buf[o + 2], buf[o + 3])
    return (0, 0, 0, 0)


def put_px(buf, x, y, col):
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < CW and 0 <= iy < CH:
        o = (iy * CW + ix) * 4
        buf[o] = col[0]
        buf[o + 1] = col[1]
        buf[o + 2] = col[2]
        buf[o + 3] = col[3]


def clear_px(buf, x, y):
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < CW and 0 <= iy < CH:
        o = (iy * CW + ix) * 4
        buf[o:o + 4] = b"\x00\x00\x00\x00"


def add_2px_ink_outline(layer, outline_col=OUTLINE):
    """
    Add authentic 2px rounded Cel-Ink black outline matching the exact hand-drawn lineweight
    of original player_mortal_cel.png (eliminates 1px vs 2px outline mismatch!).
    """
    out = bytearray(layer)
    # 2px rounded disk offsets (Chebyshev<=2 excluding far corners -> classic pixel-art 2px stroke)
    offsets = [
        (dx, dy)
        for dy in range(-2, 3)
        for dx in range(-2, 3)
        if (dx != 0 or dy != 0) and (dx * dx + dy * dy <= 5)
    ]
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            if layer[o + 3] > 20:
                continue
            for dx, dy in offsets:
                nx, ny = x + dx, y + dy
                if 0 <= nx < CW and 0 <= ny < CH:
                    if layer[(ny * CW + nx) * 4 + 3] > 120:
                        out[o:o + 4] = bytes(outline_col)
                        break
    return out


def add_1px_ink_outline(layer, outline_col=OUTLINE):
    """Crisp 1px 8-connected rounded outline for compact peeking cloth shoes."""
    out = bytearray(layer)
    offsets = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)]
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            if layer[o + 3] > 20:
                continue
            for dx, dy in offsets:
                nx, ny = x + dx, y + dy
                if 0 <= nx < CW and 0 <= ny < CH:
                    if layer[(ny * CW + nx) * 4 + 3] > 120:
                        out[o:o + 4] = bytes(outline_col)
                        break
    return out


def composite_layer(dst, src):
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            a = src[o + 3]
            if a >= 250:
                dst[o:o + 4] = src[o:o + 4]
            elif a > 0:
                set_px(dst, CW, CH, x, y, src[o], src[o + 1], src[o + 2], a)


def extract_lantern_and_vfx(buf, direction, is_attack=False):
    """
    Protect lantern + amber flame + iron frame + attack golden spark bursts so lower-robe
    reconstruction never clips the lantern or casting VFX.
    """
    seeds = []
    for y in range(44, CH):
        for x in range(CW):
            r, g, b, a = get_px(buf, x, y)
            if a > 40 and r >= 115 and (r - b) >= 34:
                # Ignore skin on hanging hands near torso! Only lantern side corridor!
                if direction == "s" and x > 41:
                    continue
                if direction != "s" and x < 48:
                    continue
                seeds.append((x, y))
    if not seeds:
        return bytearray(CW * CH * 4), set()

    if is_attack:
        l_minx = 0 if direction == "s" else 44
        l_maxx = 44 if direction == "s" else CW - 1
    else:
        l_minx = max(0, min(p[0] for p in seeds) - 5)
        l_maxx = min(CW - 1, max(p[0] for p in seeds) + 5)
        if direction == "s":
            l_maxx = min(l_maxx, 41)
        else:
            l_minx = max(l_minx, 49)

    l_miny = max(44, min(p[1] for p in seeds) - 6)
    l_maxy = min(CH - 1, max(p[1] for p in seeds) + 6)

    mask = set()
    q = deque()
    for sx, sy in seeds:
        if l_minx <= sx <= l_maxx and l_miny <= sy <= l_maxy:
            mask.add((sx, sy))
            q.append((sx, sy))

    while q:
        px, py = q.popleft()
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = px + dx, py + dy
            if (nx, ny) in mask or not (l_minx <= nx <= l_maxx and l_miny <= ny <= l_maxy):
                continue
            r, g, b, a = get_px(buf, nx, ny)
            if a > 25:
                is_warm = r >= 75 and (r - b) >= 14
                is_dark_frame = r < 52 and g < 52 and b < 58
                if is_warm or (is_dark_frame and not is_attack):
                    mask.add((nx, ny))
                    q.append((nx, ny))
                elif is_attack and is_dark_frame:
                    if any(
                        get_px(buf, nx + ox, ny + oy)[0] >= 100
                        and (get_px(buf, nx + ox, ny + oy)[0] - get_px(buf, nx + ox, ny + oy)[2]) >= 28
                        for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-2, 0), (2, 0), (0, -2), (0, 2))
                    ):
                        mask.add((nx, ny))
                        q.append((nx, ny))

    layer = bytearray(CW * CH * 4)
    for px, py in mask:
        o = (py * CW + px) * 4
        layer[o:o + 4] = buf[o:o + 4]
    return layer, mask


def detect_waist_sash(buf, lantern_mask, direction):
    """
    Detect the exact sage-jade waist sash (青碧腰带) of player_mortal on this frame.
    Returns (torso_cx, belt_xl, belt_xr, belt_top_y, belt_bot_y, belt_col_bot_y_map).
    """
    # Estimate upper torso horizontal center from chest/shoulders (y=44..58)
    chest_xs = []
    for y in range(44, 59):
        for x in range(CW):
            if (x, y) in lantern_mask:
                continue
            r, g, b, a = get_px(buf, x, y)
            if a > 160 and not (r > 120 and r - b > 38):
                chest_xs.append(x)
    torso_cx = float(statistics.median(chest_xs)) if chest_xs else 48.0

    # Find sage-jade waist sash pixels within +-16px of torso_cx
    belt_pts = []
    for y in range(53, 72):
        for x in range(int(torso_cx - 17), int(torso_cx + 18)):
            if not (0 <= x < CW) or (x, y) in lantern_mask:
                continue
            r, g, b, a = get_px(buf, x, y)
            if a > 180 and g >= r + 4 and g >= 68 and b >= 62 and r <= 125 and (r - b) <= 8:
                belt_pts.append((x, y))

    if belt_pts:
        med_y = statistics.median(p[1] for p in belt_pts)
        # Keep tight vertical band around median belt Y
        band = [p for p in belt_pts if abs(p[1] - med_y) <= 3.5]
        # Keep largest connected horizontal group (drops any stray lantern-pole pixel)
        band_xs = sorted(set(p[0] for p in band))
        groups = []
        cur = [band_xs[0]]
        for x in band_xs[1:]:
            if x - cur[-1] <= 3:
                cur.append(x)
            else:
                groups.append(cur)
                cur = [x]
        groups.append(cur)
        best_xs = set(max(groups, key=len))
        band = [p for p in band if p[0] in best_xs]

        belt_xl = min(p[0] for p in band)
        belt_xr = max(p[0] for p in band)
        belt_top_y = min(p[1] for p in band)
        belt_bot_y = max(p[1] for p in band)
        belt_cx = 0.5 * (belt_xl + belt_xr)
    else:
        belt_cx = torso_cx
        half = 7 if direction == "e" else 9
        belt_xl, belt_xr = int(torso_cx - half), int(torso_cx + half)
        belt_top_y, belt_bot_y = 60, 63

    # Expand belt_xl/belt_xr slightly if belt is narrow in 3/4 or side view to match torso hip outline
    min_w = 13 if direction == "e" else (16 if direction in ("se", "ne") else 18)
    if belt_xr - belt_xl + 1 < min_w:
        pad = (min_w - (belt_xr - belt_xl + 1)) * 0.5
        belt_xl = int(round(belt_xl - pad))
        belt_xr = int(round(belt_xr + pad))

    # Build smooth per-column bottom-of-belt Y (plus 1px for the belt's black bottom rim)
    col_bot = {}
    for x in range(belt_xl - 4, belt_xr + 5):
        ys = [p[1] for p in belt_pts if abs(p[0] - x) <= 1 and abs(p[1] - belt_bot_y) <= 3]
        col_bot[x] = (max(ys) if ys else belt_bot_y) + 1

    return belt_cx, float(belt_xl), float(belt_xr), belt_top_y, belt_bot_y, col_bot


def extract_hanging_hand_layer(buf, belt_xl, belt_xr, belt_bot_y, lantern_mask, direction):
    """
    Protect any hanging scholar hand & sleeve cuff below belt_bot_y (e.g., right hand on 's',
    left hand on 'se'/'n'/'ne') so it drapes naturally ON TOP of the new continuous long robe!
    """
    if direction == "e":
        # In pure East profile, both arms reach forward holding the lantern pole (no hanging hand below belt)
        return bytearray(CW * CH * 4), set()

    seeds = []
    for y in range(belt_bot_y, min(CH, belt_bot_y + 10)):
        for x in range(CW):
            if (x, y) in lantern_mask:
                continue
            # Hanging hand sits outside the inner waist belt core
            if belt_xl + 2 <= x <= belt_xr - 2:
                continue
            r, g, b, a = get_px(buf, x, y)
            # Warm skin tones of scholar's hand (r > 130, r - b >= 28)
            if a > 160 and r >= 130 and g >= 90 and (r - b) >= 26:
                seeds.append((x, y))

    if not seeds:
        return bytearray(CW * CH * 4), set()

    h_minx = max(0, min(p[0] for p in seeds) - 3)
    h_maxx = min(CW - 1, max(p[0] for p in seeds) + 3)
    h_miny = max(belt_bot_y - 3, min(p[1] for p in seeds) - 4)
    h_maxy = min(CH - 1, max(p[1] for p in seeds) + 3)

    mask = set()
    q = deque()
    for sx, sy in seeds:
        mask.add((sx, sy))
        q.append((sx, sy))

    while q:
        px, py = q.popleft()
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = px + dx, py + dy
            if (nx, ny) in mask or not (h_minx <= nx <= h_maxx and h_miny <= ny <= h_maxy):
                continue
            if (nx, ny) in lantern_mask:
                continue
            # Don't bleed into center robe body
            if belt_xl + 2 <= nx <= belt_xr - 2 and ny > belt_bot_y + 1:
                continue
            r, g, b, a = get_px(buf, nx, ny)
            if a > 120:
                is_skin = r >= 115 and (r - b) >= 20
                is_rim = r < 45 and g < 48 and b < 58
                if is_skin or is_rim:
                    mask.add((nx, ny))
                    q.append((nx, ny))

    layer = bytearray(CW * CH * 4)
    for px, py in mask:
        o = (py * CW + px) * 4
        layer[o:o + 4] = buf[o:o + 4]
    return layer, mask


def erase_below_belt(buf, belt_cx, belt_bot_y, col_bot, lantern_mask, hand_mask):
    """
    Erase 100% of the old skirt & running legs cleanly right below the sage-jade waist sash
    (leaving the entire upper tunic, sleeves, sage waist sash + its bottom black rim, hanging
    hands, and lantern 100% untouched!).
    """
    out = bytearray(buf)
    for y in range(belt_bot_y, CH):
        for x in range(CW):
            if (x, y) in lantern_mask or (x, y) in hand_mask:
                continue
            if abs(x - belt_cx) > 32:
                continue
            cut_here = col_bot.get(x, belt_bot_y + 1)
            # Outside the waist sash width (old flared back leg / coat tails below waist), start erasing at belt_bot_y + 1
            if y > cut_here:
                clear_px(out, x, y)
    return out


def draw_peeking_cloth_shoe(
    layer,
    foot_x,
    foot_y,
    facing_dir,
    is_near=True,
    heel_up=False,
    lifted=False,
    back_view=False,
):
    """
    Paint a plump, rounded traditional scholar cloth shoe (千层底布鞋, 5px tall from fy-4..fy)
    so the dark cloth upper ALWAYS tucks solidly INSIDE the robe hem (y=84..85) with ZERO gap,
    matching the exact tactile rounded shoes of original idle_s[0] & idle_n[0]!
    """
    body = SHOE_NEAR_BODY if is_near else SHOE_FAR_BODY
    deep = ROBE_CREVICE if is_near else SHOE_FAR_BODY
    hi = SHOE_NEAR_HI if is_near else SHOE_FAR_BODY
    sole = SOLE_NEAR if is_near else SOLE_FAR
    fx = int(round(foot_x))
    fy = int(round(foot_y))

    if facing_dir in ("e", "se", "ne"):
        toe_len = 3 if facing_dir == "e" else 2
        heel_len = 2
        if heel_up:
            # Trailing shoe pushing off behind the hem: dark instep tucked into hem, tilted heel flashes pale sole
            for ox in range(-heel_len, toe_len + 1):
                tilt = -1 if ox <= -1 else 0
                if -heel_len + 1 <= ox <= toe_len - 1:
                    put_px(layer, fx + ox, fy - 4 + tilt, deep)
                    put_px(layer, fx + ox, fy - 3 + tilt, body)
                put_px(layer, fx + ox, fy - 2 + tilt, body)
                put_px(layer, fx + ox, fy - 1 + tilt, hi if ox >= 1 else body)
                put_px(layer, fx + ox, fy + tilt, sole)
        elif lifted and back_view:
            for ox in range(-heel_len, toe_len + 1):
                if -heel_len + 1 <= ox <= toe_len - 1:
                    put_px(layer, fx + ox, fy - 4, deep)
                    put_px(layer, fx + ox, fy - 3, body)
                put_px(layer, fx + ox, fy - 2, body)
                put_px(layer, fx + ox, fy - 1, sole)
                put_px(layer, fx + ox, fy, sole)
        else:
            # Plump rounded scholar shoe peeking cleanly forward under hem (no gap!)
            for ox in range(-heel_len, toe_len + 1):
                if -heel_len + 1 <= ox <= toe_len - 2:
                    put_px(layer, fx + ox, fy - 4, deep)
                if -heel_len <= ox <= toe_len - 1:
                    put_px(layer, fx + ox, fy - 3, body)
                if ox < toe_len:
                    put_px(layer, fx + ox, fy - 2, hi if ox >= 0 else body)
                put_px(layer, fx + ox, fy - 1, hi if ox >= toe_len - 1 else body)
                put_px(layer, fx + ox, fy, sole)
    else:
        half_w = 2
        if lifted and back_view:
            # Back view lifted heel: plump dark ankle tucked under hem + unmistakable pale cloth sole
            for ox in range(-half_w, half_w + 1):
                if abs(ox) <= 1:
                    put_px(layer, fx + ox, fy - 4, deep)
                put_px(layer, fx + ox, fy - 3, body)
                put_px(layer, fx + ox, fy - 2, body)
                put_px(layer, fx + ox, fy - 1, sole)
                put_px(layer, fx + ox, fy, sole)
        elif lifted and not back_view:
            for ox in range(-half_w + 1, half_w):
                put_px(layer, fx + ox, fy - 4, deep)
                put_px(layer, fx + ox, fy - 3, body)
                put_px(layer, fx + ox, fy - 2, body)
                put_px(layer, fx + ox, fy - 1, body)
                put_px(layer, fx + ox, fy, sole)
        else:
            # Plump rounded front/back cloth shoe matching original idle_s[0] & idle_n[0]
            for ox in range(-half_w, half_w + 1):
                if abs(ox) <= 1:
                    put_px(layer, fx + ox, fy - 4, deep)
                put_px(layer, fx + ox, fy - 3, body)
                put_px(layer, fx + ox, fy - 2, hi if abs(ox) <= 1 else body)
                put_px(layer, fx + ox, fy - 1, body)
                put_px(layer, fx + ox, fy, sole)


def draw_unified_scholar_robe(
    layer,
    top_xl,
    top_xr,
    top_y,
    hem_y,
    bot_xl,
    bot_xr,
    direction,
    fold_bias=0.0,
    arch_x=None,
    hem_wave=0.0,
):
    """
    Paint ONE continuous, unbroken ankle-length scholar long robe (长袍) flowing directly out
    from underneath the sage-jade waist sash (top_y = belt_bot_y + 1) all the way down to
    hem_y (~83..84, so its 2px black outline finishes cleanly at y=85..86, matching original idle_s[0]!).

    Visual craft matches original `idle_s[0]` & `idle_n[0]` pixel-for-pixel:
    - Organic bell-shaped hip-to-ankle contour (gently rounds in 1.5px at bottom corners so it
      never looks like a stiff trapezoid!)
    - 2px cast shadow directly beneath the waist sash overhang (anchors garment seamlessly to belt!)
    - Smooth Cel-Ink lower-bell specular highlight pads (ROBE_LIGHT across t=0.45..0.88)
    - Crisp vertical cloth fold & 1.5px shadow hem band right above the 2px black bottom outline
    """
    span_y = max(1.0, hem_y - top_y)
    max_y_int = int(math.ceil(hem_y + 1.5))

    for y in range(int(top_y), max_y_int + 1):
        t = max(0.0, min(1.0, (y - top_y) / span_y))
        # Natural tailored scholar robe curve: sleek hip transition (zero bulge shelf!) -> soft oval bottom rounding
        if t < 0.78:
            curve = (t / 0.78) ** 1.05
            xl_f = top_xl + (bot_xl - top_xl) * curve
            xr_f = top_xr + (bot_xr - top_xr) * curve
        else:
            rt = (t - 0.78) / 0.22
            round_in = 2.3 * (rt * rt)
            xl_f = bot_xl + round_in
            xr_f = bot_xr - round_in

        xl = int(round(xl_f))
        xr = int(round(xr_f))
        if xr <= xl:
            continue

        for x in range(xl, xr + 1):
            rel = (x - xl) / max(1.0, xr - xl)
            # Soft oval curved bottom hem (matching original idle_s[0] & idle_n[0]!)
            edge_round = -1.2 * ((2.0 * rel - 1.0) ** 4)
            wave_off = math.sin((rel - 0.5) * math.pi) * hem_wave
            shoe_tuck = 0.0
            if arch_x is not None:
                dist = abs(x - arch_x)
                if dist < 4.5:
                    shoe_tuck = -1.0 * (1.0 - dist / 4.5)
            local_hem = hem_y + edge_round + wave_off + shoe_tuck

            if y > local_hem:
                continue

            dist_from_top = y - top_y
            dist_from_hem = local_hem - y

            # Authentic original Cel-Ink shading grammar (matching idle_s[0] & idle_n[0])
            if dist_from_top <= 1.2:
                # Direct overhang shadow cast by the sage-jade waist sash -> seamless 3D join!
                col = ROBE_SHADOW
            elif dist_from_hem <= 1.1:
                # Bottom hem shadow band right above the 2px black bottom outline (like idle_s[0] row 83!)
                col = ROBE_SHADOW
            elif direction == "e":
                # Side profile: front lit slate edge, graceful inner vertical fold, shadowed rear drape
                slit_pos = 0.50 + fold_bias * 0.14
                if abs(rel - slit_pos) < 0.055 and t > 0.25 and dist_from_hem > 1.5:
                    col = ROBE_CREVICE
                elif rel < 0.24:
                    col = ROBE_SHADOW
                elif t > 0.42 and ((rel > 0.62 and rel < 0.90) or (0.30 < rel < 0.44 and fold_bias < -0.3)):
                    col = ROBE_LIGHT
                elif rel > 0.88:
                    col = ROBE_SHADOW
                else:
                    col = ROBE_MID
            elif direction in ("se", "ne"):
                pleat = 0.48 + fold_bias * 0.14
                if abs(rel - pleat) < 0.055 and t > 0.24 and dist_from_hem > 1.5:
                    col = ROBE_CREVICE
                elif rel < 0.20 or rel > 0.88:
                    col = ROBE_SHADOW
                elif t > 0.40 and 0.54 < rel < 0.84:
                    col = ROBE_LIGHT
                elif t > 0.48 and 0.24 < rel < 0.42:
                    col = ROBE_LIGHT if fold_bias < 0.2 else ROBE_MID
                else:
                    col = ROBE_MID
            elif direction == "s":
                # Front scholar robe: exact match to original idle_s[0] dual lower-bell highlight pads!
                seam = 0.50 + fold_bias * 0.12
                if abs(rel - seam) < 0.045 and t > 0.30 and dist_from_hem > 1.8:
                    col = ROBE_CREVICE
                elif rel < 0.15 or rel > 0.85:
                    col = ROBE_SHADOW
                elif t > 0.44 and 0.20 < rel < seam - 0.07:
                    col = ROBE_LIGHT if fold_bias <= 0.2 else ROBE_MID
                elif t > 0.44 and seam + 0.07 < rel < 0.80:
                    col = ROBE_LIGHT if fold_bias >= -0.2 else ROBE_MID
                else:
                    col = ROBE_MID
            else:  # 'n' (Back view: exact match to original idle_n[0] broad smooth highlight drape!)
                seam = 0.50 + fold_bias * 0.10
                if abs(rel - seam) < 0.04 and t > 0.35 and dist_from_hem > 2.0:
                    col = ROBE_SHADOW
                elif rel < 0.17 or rel > 0.83:
                    col = ROBE_SHADOW
                elif t > 0.26 and 0.22 < rel < 0.78:
                    col = ROBE_LIGHT
                else:
                    col = ROBE_MID

            put_px(layer, x, y, col)


def compose_seamless_long_robe(
    orig_buf,
    lantern_layer,
    lantern_mask,
    hand_layer,
    hand_mask,
    belt_cx,
    belt_xl,
    belt_xr,
    belt_bot_y,
    col_bot,
    direction,
    hem_y,
    bot_xl,
    bot_xr,
    shoes,
    body_dy=0.0,
    upper_dx=0.0,
    fold_bias=0.0,
    arch_x=None,
    hem_wave=0.0,
):
    """
    Assemble ONE completely seamless, 2px-outlined Cel-Ink player_mortal frame:
    1. Upper body + sage-jade waist sash (untouched original art, lossless integer shift)
    2. Compact peeking cloth shoes underneath (1px dark outline + bright white soles, y=86..90)
    3. Unified 2px-outlined ankle-length scholar robe flowing DIRECTLY from belt_bot_y down to hem_y
    4. Hanging hand / sleeve cuff layered cleanly OVER the upper robe hip
    5. Protected lantern & attack VFX layered cleanly on top
    """
    upper_clean = erase_below_belt(orig_buf, belt_cx, belt_bot_y, col_bot, lantern_mask, hand_mask)
    out = bytearray(CW * CH * 4)

    udx = int(round(upper_dx))
    udy = int(round(body_dy))

    # 1. Blit untouched original upper body + sage waist sash
    for y in range(CH):
        ny = y + udy
        if not (0 <= ny < CH):
            continue
        for x in range(CW):
            if (x, y) in lantern_mask or (x, y) in hand_mask:
                continue
            nx = x + udx
            if not (0 <= nx < CW):
                continue
            o = (y * CW + x) * 4
            if upper_clean[o + 3] > 20:
                no = (ny * CW + nx) * 4
                out[no:no + 4] = upper_clean[o:o + 4]

    # 2. Paint peeking cloth shoes beneath the robe hem
    back_view = direction in ("n", "ne")
    for sh in shoes:
        if sh is None:
            continue
        shoe_layer = bytearray(CW * CH * 4)
        draw_peeking_cloth_shoe(
            shoe_layer,
            sh["x"],
            sh["y"],
            direction,
            is_near=sh.get("near", True),
            heel_up=sh.get("heel_up", False),
            lifted=sh.get("lifted", False),
            back_view=back_view,
        )
        composite_layer(out, add_1px_ink_outline(shoe_layer))

    # 3. Paint unified 2px-outlined scholar long robe flowing DIRECTLY from the bottom of the sage sash!
    robe_layer = bytearray(CW * CH * 4)
    top_y = belt_bot_y + udy + 1
    # Flush waist alignment: on pure East profile ('e'), keep top_xl strictly flush with belt back edge (zero hip shelf!)
    top_pad_l = 0.5 if direction == "e" else -0.5
    top_pad_r = 0.0 if direction == "e" else 0.5
    draw_unified_scholar_robe(
        robe_layer,
        belt_xl + udx + top_pad_l,
        belt_xr + udx + top_pad_r,
        top_y,
        hem_y + udy * 0.45,
        bot_xl + udx * 0.45,
        bot_xr + udx * 0.45,
        direction,
        fold_bias=fold_bias,
        arch_x=arch_x,
        hem_wave=hem_wave,
    )
    outlined_robe = add_2px_ink_outline(robe_layer)

    # Composite robe: preserve the untouched sage waist sash & upper torso pixels strictly above belt_bot_y + udy!
    sash_guard_y = belt_bot_y + udy
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            if outlined_robe[o + 3] > 20:
                # Never overwrite the sage-jade waist sash or upper torso above sash_guard_y
                if y <= sash_guard_y and out[o + 3] > 140:
                    continue
                out[o:o + 4] = outlined_robe[o:o + 4]

    # 4. Re-composite protected hanging hand & sleeve cuff naturally ON TOP of the upper robe hip
    for y in range(CH):
        ny = y + udy
        if not (0 <= ny < CH):
            continue
        for x in range(CW):
            nx = x + udx
            if not (0 <= nx < CW):
                continue
            o = (y * CW + x) * 4
            if hand_layer[o + 3] > 20:
                no = (ny * CW + nx) * 4
                out[no:no + 4] = hand_layer[o:o + 4]

    # 5. Re-composite protected lantern & attack VFX cleanly on top
    for y in range(CH):
        ny = y + udy
        if not (0 <= ny < CH):
            continue
        for x in range(CW):
            nx = x + udx
            if not (0 <= nx < CW):
                continue
            o = (y * CW + x) * 4
            if lantern_layer[o + 3] > 20:
                no = (ny * CW + nx) * 4
                if lantern_layer[o + 3] >= 240:
                    out[no:no + 4] = lantern_layer[o:o + 4]
                else:
                    set_px(
                        out,
                        CW,
                        CH,
                        nx,
                        ny,
                        lantern_layer[o],
                        lantern_layer[o + 1],
                        lantern_layer[o + 2],
                        lantern_layer[o + 3],
                    )

    return out


def add_mortal_lantern_glow(buf, fi, cycle_len=4, side_sign=0.0):
    """Warm amber-gold lantern halo & subtle firefly embers (Zero-Vermilion)."""
    out = bytearray(buf)
    lantern = find_lantern_center(out, CW, CH)
    if not lantern:
        return out
    lx, ly = lantern
    phase = (fi / max(1, cycle_len)) * math.pi * 2
    r = 6.2 + math.sin(phase) * 1.3
    dither = 0.24 + 0.08 * (0.5 + 0.5 * math.sin(phase))
    glow = bytearray(CW * CH * 4)
    draw_disc(glow, CW, CH, lx, ly, r, (238, 178, 72, 105), dither=dither)
    draw_disc(glow, CW, CH, lx, ly, r * 0.5, (255, 228, 152, 145), dither=dither + 0.14)
    for i in range(0, len(out), 4):
        if out[i + 3] < 40 and glow[i + 3] > 0:
            out[i:i + 4] = glow[i:i + 4]
    e1_y = ly - 6.5 - (fi % 4) * 2.1
    e1_x = lx - side_sign * 2.5 + math.sin(phase) * 1.8
    set_px(out, CW, CH, e1_x, e1_y, 255, 224, 138, 210)
    if fi % 2 == 1:
        e2_y = ly - 3.5 - ((fi + 2) % 4) * 1.9
        e2_x = lx - side_sign * 3.5 + math.cos(phase) * 1.6
        set_px(out, CW, CH, e2_x, e2_y, 232, 168, 66, 170)
    return out


def build_long_robe_death(idle0, direction):
    """Build 3 cohesive Ink-Mist dissolution death frames directly from the unified long-robe pose."""
    clean0 = bytearray(idle0)
    for i in range(0, len(clean0), 4):
        if clean0[i + 3] < 160:
            clean0[i:i + 4] = b"\x00\x00\x00\x00"
    minx, miny, maxx, maxy, cx, cy = get_bbox(clean0, CW, CH)
    lantern = find_lantern_center(clean0, CW, CH) or (cx, cy + 8)
    lx, ly = lantern

    # Frame 0: Slump down +2px, gentle lean, dimming slate robe
    f0 = bytearray(CW * CH * 4)
    tilt = 1.0 if direction in ("e", "se", "ne") else -1.0
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            a = clean0[o + 3]
            if a < 40:
                continue
            t = max(0.0, min(1.0, (GROUND_Y - y) / max(1.0, GROUND_Y - miny)))
            nx = int(round(x - tilt * t * 2.2))
            ny = int(round(y + 2.0 + t * 1.2))
            if 0 <= nx < CW and 0 <= ny < CH:
                r, g, b = clean0[o], clean0[o + 1], clean0[o + 2]
                if not (r > 120 and r - b > 35):
                    r, g, b = int(r * 0.82), int(g * 0.84), int(b * 0.88)
                no = (ny * CW + nx) * 4
                f0[no:no + 4] = bytes((r, g, b, a))
    for k in range(5):
        set_px(f0, CW, CH, cx - 10 + k * 5, miny + 6 + (k % 3) * 7, 54, 62, 76, 170)

    # Frame 1: Bayer-dithered ink-mist dispersal
    f1 = bytearray(CW * CH * 4)
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            a = f0[o + 3]
            if a < 40:
                continue
            thresh = 8 if y > 68 else 6
            if BAYER4[y & 3][x & 3] < thresh:
                drift_x = int(round(((x - cx) * 0.16) - tilt * 2.5))
                drift_y = int(round(-1.5 - ((y - miny) * 0.04) + 3.5))
                nx, ny = x + drift_x, y + drift_y
                if 0 <= nx < CW and 0 <= ny < CH:
                    r, g, b = f0[o], f0[o + 1], f0[o + 2]
                    if not (r > 120 and r - b > 35):
                        r, g, b = int(r * 0.72), int(g * 0.76), int(b * 0.84)
                    no = (ny * CW + nx) * 4
                    f1[no:no + 4] = bytes((r, g, b, 195))
    for k, (dx, dy) in enumerate([(-4, -8), (3, -12), (-1, -16), (6, -5), (-7, -3), (2, -2)]):
        col = (255, 224, 138, 220) if k % 2 == 0 else (232, 168, 66, 190)
        set_px(f1, CW, CH, lx + dx, ly + dy, *col)

    # Frame 2: Crisp glowing amber embers & subtle ink ash trace
    f2 = bytearray(CW * CH * 4)
    for bx in (cx - 2.5, cx + 2.5):
        draw_disc(f2, CW, CH, bx, GROUND_Y - 1, 1.6, (218, 148, 52, 235))
        set_px(f2, CW, CH, bx, GROUND_Y - 1, 255, 234, 158, 255)
    for ex, ey, col in [
        (cx - 5, GROUND_Y - 10, (242, 182, 74, 230)),
        (cx - 4, GROUND_Y - 10, (255, 230, 154, 220)),
        (cx + 4, GROUND_Y - 14, (255, 228, 152, 240)),
        (cx + 5, GROUND_Y - 14, (234, 170, 66, 200)),
        (cx - 1, GROUND_Y - 20, (255, 236, 170, 240)),
        (cx - 1, GROUND_Y - 19, (238, 178, 72, 190)),
        (cx + 7, GROUND_Y - 23, (238, 176, 70, 205)),
        (cx - 8, GROUND_Y - 26, (242, 184, 78, 195)),
        (cx + 1, GROUND_Y - 31, (255, 228, 148, 190)),
        (cx - 4, GROUND_Y - 34, (226, 162, 62, 155)),
    ]:
        set_px(f2, CW, CH, ex, ey, *col)
    for ox in range(-9, 10):
        if abs(ox) % 2 == 0:
            set_px(f2, CW, CH, cx + ox, GROUND_Y, 42, 48, 60, 145)
        elif abs(ox) <= 5:
            set_px(f2, CW, CH, cx + ox, GROUND_Y - 1, 32, 38, 48, 105)

    return [f0, f1, f2]


def update_json_pivots(data, rgba, sw):
    """Compute exact spine/foot pivot_x & pivot_y from final sheet pixels."""
    for entry in data["frames"]:
        f = entry["frame"]
        fx, fy, fw, fh = int(f["x"]), int(f["y"]), int(f["w"]), int(f["h"])
        col_counts = [0] * fw
        col_miny = [fh] * fw
        col_maxy = [-1] * fw
        miny, maxy = fh, -1
        for yy in range(fh):
            row_off = ((fy + yy) * sw + fx) * 4
            for xx in range(fw):
                if rgba[row_off + xx * 4 + 3] > 24:
                    col_counts[xx] += 1
                    if yy < col_miny[xx]:
                        col_miny[xx] = yy
                    if yy > col_maxy[xx]:
                        col_maxy[xx] = yy
                    if yy < miny:
                        miny = yy
                    if yy > maxy:
                        maxy = yy
        if maxy < 0:
            continue
        vis_h = max(1, maxy - miny + 1)
        wsum, wxsum = 0.0, 0.0
        for xx in range(fw):
            if col_counts[xx] > 0:
                span = col_maxy[xx] - col_miny[xx] + 1
                wt = (col_counts[xx] ** 2) * (span / vis_h)
                wsum += wt
                wxsum += (xx + 0.5) * wt
        spine_x = wxsum / wsum if wsum > 0 else fw * 0.5
        foot_lo = maxy - max(3, int(vis_h * 0.16))
        foot_xs = []
        core_maxy = -1
        for yy in range(foot_lo, maxy + 1):
            row_off = ((fy + yy) * sw + fx) * 4
            for xx in range(fw):
                if abs((xx + 0.5) - spine_x) <= fw * 0.3 and rgba[row_off + xx * 4 + 3] > 24:
                    foot_xs.append(xx + 0.5)
                    if yy > core_maxy:
                        core_maxy = yy
        foot_x = statistics.median(foot_xs) if foot_xs else spine_x
        anchor_x = 0.78 * spine_x + 0.22 * foot_x
        entry["pivot_x"] = round(anchor_x, 1)
        entry["pivot_y"] = float(core_maxy + 1 if core_maxy >= 0 else maxy + 1)


def shift_upper_breath(cell, dy, split_y=84):
    """Gentle lossless upper-body breathing shift for untouched original idle_s[0] / idle_n[0]."""
    idy = int(round(dy))
    if idy == 0:
        return bytearray(cell)
    out = bytearray(CW * CH * 4)
    # Keep grounded shoes/bottom hem locked on ground (y >= split_y)
    for y in range(split_y, CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            out[o:o + 4] = cell[o:o + 4]
    # Shift upper body + robe by idy, duplicating row split_y-1 into gap if idy < 0
    for y in range(0, split_y):
        ny = y + idy
        if 0 <= ny < CH:
            for x in range(CW):
                o = (y * CW + x) * 4
                if cell[o + 3] > 20:
                    no = (ny * CW + x) * 4
                    out[no:no + 4] = cell[o:o + 4]
    if idy < 0:
        for y in range(split_y + idy, split_y):
            for x in range(CW):
                o = (y * CW + x) * 4
                if out[o + 3] < 40:
                    so = ((split_y - 1) * CW + x) * 4
                    if cell[so + 3] > 20:
                        out[o:o + 4] = cell[so:so + 4]
    return out


def redesign_player_mortal_from_original():
    orig_json_path = ".playwright-cli/orig_mortal/player_mortal_cel.json"
    orig_png_path = ".playwright-cli/orig_mortal/player_mortal_cel.png"
    out_json_path = "assets/sprites/player_mortal_cel.json"
    out_png_path = "assets/sprites/player_mortal_cel.png"

    assert os.path.exists(orig_png_path), f"Missing immutable original backup: {orig_png_path}"
    data = json.load(open(orig_json_path, "r", encoding="utf-8"))
    sw, sh, orig_rgba = read_png_rgba(orig_png_path)
    out_rgba = bytearray(orig_rgba)
    tags = {t["name"]: t for t in data["meta"]["frameTags"]}

    def get_orig_tag(name):
        t = tags[name]
        return [
            crop_cell(orig_rgba, sw, int(data["frames"][i]["frame"]["x"]), int(data["frames"][i]["frame"]["y"]), CW, CH)
            for i in range(int(t["from"]), int(t["to"]) + 1)
        ]

    def put_out_tag(name, frames):
        t = tags[name]
        for k, idx in enumerate(range(int(t["from"]), int(t["to"]) + 1)):
            fr = data["frames"][idx]["frame"]
            blit_cell(out_rgba, sw, int(fr["x"]), int(fr["y"]), CW, CH, frames[k])

    canonical_dirs = ["s", "se", "e", "ne", "n"]
    clean_idle_by_dir = {}

    for d in canonical_dirs:
        raw_idle0 = clean_speckles(get_orig_tag(f"idle_{d}")[0], CW, CH, min_comp_size=10)
        raw_attacks = [clean_speckles(f, CW, CH, min_comp_size=10) for f in get_orig_tag(f"attack_{d}")]

        lantern_layer, lantern_mask = extract_lantern_and_vfx(raw_idle0, d, is_attack=False)
        belt_cx, belt_xl, belt_xr, belt_top_y, belt_bot_y, col_bot = detect_waist_sash(raw_idle0, lantern_mask, d)
        hand_layer, hand_mask = extract_hanging_hand_layer(raw_idle0, belt_xl, belt_xr, belt_bot_y, lantern_mask, d)
        side_sign = 1.0 if d in ("e", "se", "ne") else 0.0

        # Base bottom hem width inside the 2px black outline (sleek tailored East profile, rich bell front/back)
        if d in ("s", "n"):
            base_half_l, base_half_r = 10.5, 10.5
        elif d == "e":
            base_half_l, base_half_r = 7.4, 7.6
        else:  # se, ne
            base_half_l, base_half_r = 9.0, 9.2

        # ====================================================================
        # 1. IDLE (4f): Unified seamless ankle-length scholar long robe (y=83.5 -> 2px outline at y=85.5)
        #    s & n preserve the beloved untouched original long-robe silhouette!
        # ====================================================================
        breath_dys = [0.0, -1.0, -1.0, 0.0]
        idle_frames = []

        if d in ("s", "n"):
            for fi in range(4):
                f = shift_upper_breath(raw_idle0, breath_dys[fi], split_y=84)
                f = add_mortal_lantern_glow(f, fi, cycle_len=4, side_sign=0.0)
                idle_frames.append(f)
        else:
            if d == "e":
                idle_shoes = [
                    {"x": belt_cx - 2.0, "y": GROUND_Y, "near": False},
                    {"x": belt_cx + 2.4, "y": GROUND_Y, "near": True},
                ]
            else:  # se, ne
                idle_shoes = [
                    {"x": belt_cx - 3.6, "y": GROUND_Y - 0.5, "near": False},
                    {"x": belt_cx + 3.4, "y": GROUND_Y, "near": True},
                ]

            for fi in range(4):
                f = compose_seamless_long_robe(
                    raw_idle0,
                    lantern_layer,
                    lantern_mask,
                    hand_layer,
                    hand_mask,
                    belt_cx,
                    belt_xl,
                    belt_xr,
                    belt_bot_y,
                    col_bot,
                    d,
                    hem_y=83.5,
                    bot_xl=belt_cx - base_half_l,
                    bot_xr=belt_cx + base_half_r,
                    shoes=idle_shoes,
                    body_dy=breath_dys[fi],
                    upper_dx=0.0,
                    fold_bias=0.0,
                    arch_x=None,
                    hem_wave=0.0,
                )
                f = add_mortal_lantern_glow(f, fi, cycle_len=4, side_sign=0.0)
                idle_frames.append(f)

        put_out_tag(f"idle_{d}", idle_frames)
        clean_idle_by_dir[d] = idle_frames[0]

        # ====================================================================
        # 2. MOVE (8f): Seamless sage-belted long robe + unmistakable alternating peeking cloth shoes!
        #    f0..f3 = Left/Near step forward; f4..f7 = Right/Far step forward
        # ====================================================================
        walk_bobs = [0.0, 0.0, -1.5, -1.0, 0.0, 0.0, -1.5, -1.0]
        move_frames = []
        for fi in range(8):
            bob = walk_bobs[fi]
            sway_x = math.sin(fi * math.pi / 4.0) * (0.65 if d in ("s", "n") else 0.45)

            if d == "s":
                l_y_tbl = [90.0, 90.0, 89.2, 87.8, 87.2, 87.8, 89.0, 89.6]
                r_y_tbl = [87.2, 87.8, 89.0, 89.6, 90.0, 90.0, 89.2, 87.8]
                ly, ry = l_y_tbl[fi], r_y_tbl[fi]
                if fi < 4:
                    shoes = [
                        {"x": belt_cx + 4.4, "y": ry, "near": False, "lifted": ry <= 88.2} if ry >= 87.5 else None,
                        {"x": belt_cx - 4.4, "y": ly, "near": True, "lifted": ly <= 88.2},
                    ]
                    arch_x = belt_cx - 4.4 if fi in (0, 1) else None
                    bot_xl = belt_cx - (base_half_l + (1.3 if fi in (0, 1) else 0.3))
                    bot_xr = belt_cx + (base_half_r - 0.5)
                    fb = -0.85 if fi in (0, 1) else -0.35
                    hw = -0.7
                else:
                    shoes = [
                        {"x": belt_cx - 4.4, "y": ly, "near": False, "lifted": ly <= 88.2} if ly >= 87.5 else None,
                        {"x": belt_cx + 4.4, "y": ry, "near": True, "lifted": ry <= 88.2},
                    ]
                    arch_x = belt_cx + 4.4 if fi in (4, 5) else None
                    bot_xl = belt_cx - (base_half_l - 0.5)
                    bot_xr = belt_cx + (base_half_r + (1.3 if fi in (4, 5) else 0.3))
                    fb = 0.85 if fi in (4, 5) else 0.35
                    hw = 0.7

            elif d == "n":
                l_y_tbl = [90.0, 90.0, 89.5, 88.0, 87.0, 87.5, 88.8, 89.6]
                r_y_tbl = [87.0, 87.5, 88.8, 89.6, 90.0, 90.0, 89.5, 88.0]
                ly, ry = l_y_tbl[fi], r_y_tbl[fi]
                if fi < 4:
                    shoes = [
                        {"x": belt_cx - 4.4, "y": ly, "near": False, "lifted": False},
                        {"x": belt_cx + 4.4, "y": ry, "near": True, "lifted": ry <= 88.5},
                    ]
                    arch_x = belt_cx + 4.4 if fi in (0, 1) else None
                    bot_xl = belt_cx - (base_half_l + 0.8)
                    bot_xr = belt_cx + (base_half_r - 0.4)
                    fb = -0.75 if fi in (0, 1) else -0.3
                    hw = -0.6
                else:
                    shoes = [
                        {"x": belt_cx + 4.4, "y": ry, "near": False, "lifted": False},
                        {"x": belt_cx - 4.4, "y": ly, "near": True, "lifted": ly <= 88.5},
                    ]
                    arch_x = belt_cx - 4.4 if fi in (4, 5) else None
                    bot_xl = belt_cx - (base_half_l - 0.4)
                    bot_xr = belt_cx + (base_half_r + 0.8)
                    fb = 0.75 if fi in (4, 5) else 0.3
                    hw = 0.6

            elif d == "e":
                near_dx = [+7.4, +4.0, +0.2, -3.5, -6.6, -3.4, +0.2, +4.2]
                near_y  = [90.0, 90.0, 90.0, 89.4, 88.6, 87.6, 87.6, 89.2]
                far_dx  = [-6.6, -3.4, +0.2, +4.2, +7.4, +4.0, +0.2, -3.5]
                far_y   = [88.6, 87.6, 87.6, 89.2, 90.0, 90.0, 90.0, 89.4]

                n_vis = not (fi == 6)
                f_vis = not (fi == 2)
                shoes = [
                    {
                        "x": belt_cx + far_dx[fi],
                        "y": far_y[fi],
                        "near": False,
                        "heel_up": far_dx[fi] <= -3.0,
                        "lifted": far_y[fi] <= 88.2,
                    }
                    if f_vis
                    else None,
                    {
                        "x": belt_cx + near_dx[fi],
                        "y": near_y[fi],
                        "near": True,
                        "heel_up": near_dx[fi] <= -3.0,
                        "lifted": near_y[fi] <= 88.2,
                    }
                    if n_vis
                    else None,
                ]
                stride_amp = abs(near_dx[fi]) / 7.4
                bot_xl = belt_cx - (base_half_l + 2.0 * stride_amp)
                bot_xr = belt_cx + (base_half_r + 1.5 * stride_amp)
                lead_x = belt_cx + (near_dx[fi] if near_dx[fi] >= far_dx[fi] else far_dx[fi])
                arch_x = lead_x if stride_amp > 0.4 else None
                fb = 0.9 if near_dx[fi] > 1.5 else (-0.9 if near_dx[fi] < -1.5 else 0.0)
                hw = 0.85 * (1.0 if fi < 4 else -1.0) * stride_amp

            else:  # se, ne
                near_dx = [+6.2, +3.2, -0.2, -3.2, -5.8, -2.8, +0.2, +3.4]
                near_y  = [90.0, 90.0, 89.6, 88.8, 88.0, 87.4, 87.8, 89.2]
                far_dx  = [-5.8, -2.8, +0.2, +3.4, +6.2, +3.2, -0.2, -3.2]
                far_y   = [88.0, 87.4, 87.8, 89.2, 90.0, 90.0, 89.6, 88.8]

                n_vis = not (fi == 6)
                f_vis = not (fi == 2)
                shoes = [
                    {
                        "x": belt_cx + far_dx[fi],
                        "y": far_y[fi],
                        "near": False,
                        "heel_up": far_dx[fi] <= -2.5,
                        "lifted": far_y[fi] <= 88.2,
                    }
                    if f_vis
                    else None,
                    {
                        "x": belt_cx + near_dx[fi],
                        "y": near_y[fi],
                        "near": True,
                        "heel_up": near_dx[fi] <= -2.5,
                        "lifted": near_y[fi] <= 88.2,
                    }
                    if n_vis
                    else None,
                ]
                stride_amp = abs(near_dx[fi]) / 6.2
                bot_xl = belt_cx - (base_half_l + 1.8 * stride_amp)
                bot_xr = belt_cx + (base_half_r + 1.4 * stride_amp)
                lead_x = belt_cx + (near_dx[fi] if near_dx[fi] >= far_dx[fi] else far_dx[fi])
                arch_x = lead_x if stride_amp > 0.4 else None
                fb = 0.85 if near_dx[fi] > 1.2 else (-0.85 if near_dx[fi] < -1.2 else 0.0)
                hw = 0.75 * (1.0 if fi < 4 else -1.0) * stride_amp

            f = compose_seamless_long_robe(
                raw_idle0,
                lantern_layer,
                lantern_mask,
                hand_layer,
                hand_mask,
                belt_cx,
                belt_xl,
                belt_xr,
                belt_bot_y,
                col_bot,
                d,
                hem_y=84.2,
                bot_xl=bot_xl,
                bot_xr=bot_xr,
                shoes=shoes,
                body_dy=bob,
                upper_dx=sway_x,
                fold_bias=fb,
                arch_x=arch_x,
                hem_wave=hw,
            )
            f = add_mortal_lantern_glow(f, fi, cycle_len=8, side_sign=side_sign)
            if fi in (0, 4):
                dust_side = side_sign if side_sign else (-1.0 if fi == 0 else 1.0)
                add_step_dust(f, CW, CH, belt_cx, GROUND_Y, dust_side, (132, 140, 146, 155))
            move_frames.append(f)

        put_out_tag(f"move_{d}", move_frames)

        # ====================================================================
        # 3. ATTACK (6f): Seamless long robe flowing directly from each attack frame's
        #    leaning sage waist sash into a grounded wide casting stance on y=90!
        # ====================================================================
        front_push = [0.0, -0.4, +2.6, +2.2, +0.9, 0.0]
        billow_tbl = [0.3, 0.8, 2.2, 1.9, 0.9, 0.2]
        atk_frames = []

        for fi in range(6):
            raw_a = raw_attacks[fi]
            a_lantern, a_mask = extract_lantern_and_vfx(raw_a, d, is_attack=True)
            a_cx, a_bxl, a_bxr, a_bty, a_bby, a_col_bot = detect_waist_sash(raw_a, a_mask, d)
            a_hand, a_hmask = extract_hanging_hand_layer(raw_a, a_bxl, a_bxr, a_bby, a_mask, d)
            push = front_push[fi]
            billow = billow_tbl[fi]

            if d in ("s", "n"):
                spread = 5.2 + push * 0.45
                shoes = [
                    {"x": a_cx - spread, "y": GROUND_Y, "near": True},
                    {"x": a_cx + spread, "y": GROUND_Y, "near": True},
                ]
                bot_xl = a_cx - (base_half_l + 1.4 + billow * 0.45)
                bot_xr = a_cx + (base_half_r + 1.4 + billow * 0.45)
                fb = 0.0
                hw = 0.45 if fi in (2, 3) else 0.0
            elif d == "e":
                shoes = [
                    {"x": a_cx - 5.2, "y": GROUND_Y, "near": False},
                    {"x": a_cx + 5.2 + push, "y": GROUND_Y, "near": True},
                ]
                bot_xl = a_cx - (base_half_l + 1.5 + billow)
                bot_xr = a_cx + (base_half_r + 1.3 + push * 0.5)
                fb = 0.85
                hw = -0.8 if fi in (2, 3) else -0.3
            else:  # se, ne
                shoes = [
                    {"x": a_cx - 4.8, "y": GROUND_Y - 0.5, "near": False},
                    {"x": a_cx + 4.8 + push, "y": GROUND_Y, "near": True},
                ]
                bot_xl = a_cx - (base_half_l + 1.4 + billow * 0.75)
                bot_xr = a_cx + (base_half_r + 1.3 + push * 0.45)
                fb = 0.75
                hw = -0.65 if fi in (2, 3) else -0.2

            f = compose_seamless_long_robe(
                raw_a,
                a_lantern,
                a_mask,
                a_hand,
                a_hmask,
                a_cx,
                a_bxl,
                a_bxr,
                a_bby,
                a_col_bot,
                d,
                hem_y=83.8,
                bot_xl=bot_xl,
                bot_xr=bot_xr,
                shoes=shoes,
                body_dy=0.0,  # Original attack frames ALREADY carry the exact torso windup/lunge vertical motion!
                upper_dx=0.0,
                fold_bias=fb,
                arch_x=None,
                hem_wave=hw,
            )
            atk_frames.append(f)

        put_out_tag(f"attack_{d}", atk_frames)

        # ====================================================================
        # 4. HIT (2f) & 5. DEATH (3f): Built cleanly from unified long-robe pose
        # ====================================================================
        hit_frames = build_hit_frames("player_mortal", idle_frames[0], CW, CH, d, allow_vermilion=False)
        put_out_tag(f"hit_{d}", hit_frames)

        death_frames = build_long_robe_death(idle_frames[0], d)
        put_out_tag(f"death_{d}", death_frames)

    # Exact horizontal mirrors for w, sw, nw across ALL actions
    for src_d, dst_d in (("e", "w"), ("se", "sw"), ("ne", "nw")):
        for act in ("idle", "move", "attack", "hit", "death"):
            t = tags[f"{act}_{src_d}"]
            src_frs = [
                crop_cell(out_rgba, sw, int(data["frames"][i]["frame"]["x"]), int(data["frames"][i]["frame"]["y"]), CW, CH)
                for i in range(int(t["from"]), int(t["to"]) + 1)
            ]
            put_out_tag(f"{act}_{dst_d}", [flip_h(fr, CW, CH) for fr in src_frs])
        clean_idle_by_dir[dst_d] = flip_h(clean_idle_by_dir[src_d], CW, CH)

    # 6. FLIP (6f x 8 dirs): 360° lantern spin built from the 8 new unified long-robe poses
    for d in ("s", "se", "e", "ne", "n", "nw", "w", "sw"):
        flip_frames = build_hero_flip("player_mortal", clean_idle_by_dir, CW, CH, d)
        put_out_tag(f"flip_{d}", flip_frames)

    update_json_pivots(data, out_rgba, sw)
    write_png_rgba(out_png_path, sw, sh, out_rgba)
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"[OK] Seamlessly redesigned all 232 frames of {out_png_path} from untouched original!")


if __name__ == "__main__":
    redesign_player_mortal_from_original()
