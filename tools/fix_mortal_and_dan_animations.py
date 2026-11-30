#!/usr/bin/env python3
"""
Audit-driven Pixel-Art Repair for player_mortal (提灯少年) & player_dan (青衣旦).

Fixes:
1. player_mortal (提灯少年):
   - idle_* (8 dirs x 4f): Grounded stationary standing stance (feet firmly planted side-by-side /
     aligned under torso, calm draped scholar robe hem, zero mid-stride running legs), gentle
     upper-body breathing & lantern halo pulse.
   - move_* (8 dirs x 8f): True 8-frame alternating left/right foot gait cycle across ALL 8
     directions (f0..3 left stride, f4..7 right stride) with articulated cloth boots, pale
     traditional cloth-sole trim, distinct near/far leg depth shading, lifted swing foot,
     dynamic robe split, and heel contact dust puffs.
   - attack_* (8 dirs x 6f): Dedicated rooted combat casting stance (wide braced feet planted
     firmly on ground y=90, slight windup coil -> forward lunge-brace on release -> recovery),
     completely eliminating walking legs during attack while preserving all upper-body casting art
     and golden lantern effects.
   - flip_* & hit_*: Refreshed from the cleaned planted idle poses for full consistency.

2. player_dan (青衣旦):
   - Preserves move_e, move_w, move_n (already restrained, clear direction, grounded).
   - Rebuilds move_s, move_se, move_ne, move_nw, move_sw (8f each) with restrained Opera
     Lotus-Glide (圆场步) amplitude matching move_e/move_n: unmistakable directional facing,
     neatly draped softly-rippling water sleeves (no wild 30px left-right flailing), crisp
     alternating embroidered lotus shoes beneath the celadon skirt, and rock-solid ground anchor.
   - Aligns idle_se/idle_sw (45° front-3/4) and idle_e/idle_w (90° side profile) so all 8
     directions form a clean, monotonic 360° directional progression.

Strictly enforces the Ink Night Zero-Vermilion Palette Lock and exact East/West mirror symmetry.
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
    warp_anatomical,
    write_png_rgba,
)

CW = 96
CH = 96
GROUND_Y = 90

# Player Mortal exact Cel-Ink palette (Zero-Vermilion)
OUTLINE = (14, 18, 22, 255)
ROBE_SHADOW = (34, 39, 50, 255)
ROBE_MID = (54, 59, 73, 255)
ROBE_LIGHT = (74, 80, 95, 255)
PANT_NEAR = (62, 70, 84, 255)
PANT_FAR = (20, 24, 32, 255)
SHOE_NEAR_BODY = (46, 54, 66, 255)
SHOE_NEAR_HI = (96, 106, 120, 255)
SOLE_NEAR = (202, 196, 178, 255)  # Traditional off-white cloth sole (千层底) — crisp near-leg read
SHOE_FAR_BODY = (18, 21, 28, 255)
SOLE_FAR = (92, 90, 84, 255)

# Player Dan exact Cel-Ink palette (Zero-Vermilion)
DAN_OUTLINE = (16, 22, 26, 255)
DAN_SKIRT_DARK = (52, 86, 86, 255)
DAN_SKIRT_MID = (86, 134, 128, 255)
DAN_SKIRT_LIGHT = (144, 192, 180, 255)
DAN_HEM_PALE = (188, 220, 208, 255)
DAN_SHOE_BODY = (46, 72, 74, 255)
DAN_SHOE_TIP = (206, 226, 216, 255)
DAN_SHOE_FAR = (30, 48, 52, 255)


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


def draw_filled_capsule(buf, x0, y0, x1, y1, radius, fill_col, hi_col=None):
    """Draw a crisp integer-pixel capsule (thigh/calf segment) without blur."""
    dx = x1 - x0
    dy = y1 - y0
    steps = max(1, int(math.ceil(math.hypot(dx, dy) * 2)))
    for s in range(steps + 1):
        t = s / steps
        cx = x0 + dx * t
        cy = y0 + dy * t
        ir = int(math.ceil(radius))
        for oy in range(-ir, ir + 1):
            for ox in range(-ir, ir + 1):
                if ox * ox + oy * oy <= radius * radius + 0.25:
                    px, py = int(round(cx + ox)), int(round(cy + oy))
                    col = hi_col if (hi_col is not None and ox >= 0 and oy <= 0 and radius >= 1.5) else fill_col
                    put_px(buf, px, py, col)


def add_pixel_outline(layer, outline_col=OUTLINE):
    """Add crisp 1px 4-connected Cel-Ink outline around opaque pixels in layer."""
    out = bytearray(layer)
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            if layer[o + 3] > 20:
                continue
            has_nb = False
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < CW and 0 <= ny < CH:
                    if layer[(ny * CW + nx) * 4 + 3] > 120:
                        has_nb = True
                        break
            if has_nb:
                out[o:o + 4] = bytes(outline_col)
    return out


def composite_layer(dst, src):
    """Opaque/alpha composite src over dst."""
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            a = src[o + 3]
            if a >= 250:
                dst[o:o + 4] = src[o:o + 4]
            elif a > 0:
                set_px(dst, CW, CH, x, y, src[o], src[o + 1], src[o + 2], a)


def extract_mortal_lantern_layer(buf, direction):
    """
    Flood-fill extract the lantern (amber flame + wooden/iron lantern frame + pole tip)
    so lower-body leg reconstruction never clips the lantern in any direction.
    """
    seeds = []
    # Restrict lantern side corridor by direction so warm skin on face (y < 46) is never touched
    for y in range(46, CH):
        for x in range(CW):
            r, g, b, a = get_px(buf, x, y)
            if a > 60 and r >= 115 and (r - b) >= 38:
                seeds.append((x, y))
    if not seeds:
        return bytearray(CW * CH * 4), set()

    # Determine lantern horizontal side relative to torso
    lantern_xs = [p[0] for p in seeds]
    l_minx = min(lantern_xs) - 5
    l_maxx = max(lantern_xs) + 5
    l_miny = min(p[1] for p in seeds) - 6
    l_maxy = min(CH - 1, max(p[1] for p in seeds) + 5)

    # For 's', lantern hangs on left (x <= 39); for se/e/ne/n, lantern hangs on right (x >= 50)
    if direction == "s":
        l_maxx = min(l_maxx, 41)
    else:
        l_minx = max(l_minx, 48)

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
            # Include lantern dark rim, bronze cap, and warm glow within bounding box
            if a > 30:
                is_warm = r >= 75 and (r - b) >= 16
                is_dark_frame = r < 52 and g < 52 and b < 58
                if is_warm or is_dark_frame:
                    mask.add((nx, ny))
                    q.append((nx, ny))

    layer = bytearray(CW * CH * 4)
    for px, py in mask:
        o = (py * CW + px) * 4
        layer[o:o + 4] = buf[o:o + 4]
    return layer, mask


def find_mortal_hip_x(buf, lantern_mask):
    """Locate torso/waist center X from y=52..70 excluding lantern pixels."""
    xs = []
    for y in range(52, 71):
        for x in range(CW):
            if (x, y) in lantern_mask:
                continue
            r, g, b, a = get_px(buf, x, y)
            if a > 80 and not (r > 120 and r - b > 40):
                xs.append(x)
    return float(statistics.median(xs)) if xs else 48.0


def erase_lower_body(buf, hip_x, cut_y, lantern_mask):
    """Cleanly erase old legs/hem from y >= cut_y inside the body corridor while keeping lantern."""
    out = bytearray(buf)
    for y in range(cut_y, CH):
        for x in range(CW):
            if (x, y) in lantern_mask:
                continue
            # Keep glowing ember specks far from body if any, erase everything in body/leg corridor
            if abs(x - hip_x) <= 28:
                clear_px(out, x, y)
    return out


def draw_mortal_leg_and_boot(
    layer,
    hip_x,
    hip_y,
    foot_x,
    foot_y,
    is_near,
    facing_dir,
    lifted=False,
    heel_up=False,
    back_view=False,
):
    """
    Paint one crisp cel-shaded leg + traditional scholar cloth boot (千层底布鞋)
    onto `layer` (outline added afterward).
    """
    pant_col = PANT_NEAR if is_near else PANT_FAR
    shoe_col = SHOE_NEAR_BODY if is_near else SHOE_FAR_BODY
    shoe_hi = SHOE_NEAR_HI if is_near else PANT_FAR
    sole_col = SOLE_NEAR if is_near else SOLE_FAR

    # Knee midpoint with slight forward bend
    dir_sign = 1.0 if facing_dir in ("e", "se", "ne") else 0.0
    knee_x = (hip_x + foot_x) * 0.5 + dir_sign * (1.4 if lifted else 0.7)
    knee_y = (hip_y + foot_y) * 0.5 - (1.0 if lifted else 0.0)

    # Draw upper calf/trouser + lower shin
    draw_filled_capsule(layer, hip_x, hip_y, knee_x, knee_y, 2.2, pant_col)
    draw_filled_capsule(layer, knee_x, knee_y, foot_x, foot_y - 2.0, 1.9, pant_col)

    # Draw cloth boot (shape tailored by facing direction)
    fx = int(round(foot_x))
    fy = int(round(foot_y))

    if facing_dir in ("e", "se", "ne"):
        # Side / 3-4 boot pointing right (+X)
        toe_len = 4 if facing_dir == "e" else 3
        heel_len = 2
        if heel_up:
            # Pushing off behind: toe down, heel tilted slightly up
            for ox in range(-heel_len, toe_len + 1):
                tilt = -1 if ox <= -1 else 0
                for oy in (-2, -1):
                    put_px(layer, fx + ox, fy + oy + tilt, shoe_hi if (oy == -2 and ox >= 1) else shoe_col)
                put_px(layer, fx + ox, fy + tilt, sole_col)
        else:
            # Planted or forward-reaching boot
            for ox in range(-heel_len, toe_len + 1):
                top_y = -2 if ox <= toe_len - 1 else -1
                for oy in range(top_y, 0):
                    put_px(layer, fx + ox, fy + oy, shoe_hi if (oy == -2 and ox >= 0) else shoe_col)
                put_px(layer, fx + ox, fy, sole_col)
    else:
        # Front ('s') or Back ('n') boot
        half_w = 2
        if lifted and back_view:
            # Back view lifted foot: show unmistakable pale cloth sole facing camera!
            for ox in range(-half_w, half_w + 1):
                put_px(layer, fx + ox, fy - 3, shoe_col)
                put_px(layer, fx + ox, fy - 2, sole_col)
                put_px(layer, fx + ox, fy - 1, sole_col)
                put_px(layer, fx + ox, fy, shoe_col)
        else:
            # Front view or grounded back foot
            for ox in range(-half_w, half_w + 1):
                put_px(layer, fx + ox, fy - 3, shoe_col)
                put_px(layer, fx + ox, fy - 2, shoe_hi if abs(ox) <= 1 else shoe_col)
                put_px(layer, fx + ox, fy - 1, shoe_col)
                put_px(layer, fx + ox, fy, sole_col)


def draw_mortal_robe_skirt(layer, hip_x, top_y, hem_y, half_top, half_bot_l, half_bot_r, direction, split_bias=0.0):
    """
    Paint a seamless cel-shaded scholar robe lower skirt from waist (top_y) to hem (hem_y),
    with subtle center fold / walking stride flare.
    """
    span = max(1, hem_y - top_y)
    for y in range(int(top_y), int(hem_y) + 1):
        t = (y - top_y) / span
        xl = int(round(hip_x - (half_top * (1 - t) + half_bot_l * t)))
        xr = int(round(hip_x + (half_top * (1 - t) + half_bot_r * t)))
        for x in range(xl, xr + 1):
            rel = (x - xl) / max(1, xr - xl)
            # Subtle cel-shaded vertical drape folds matching player_mortal's slate robe
            if direction == "e":
                col = ROBE_LIGHT if rel > 0.62 else (ROBE_SHADOW if rel < 0.28 else ROBE_MID)
            elif direction in ("se", "ne"):
                col = ROBE_LIGHT if 0.55 < rel < 0.88 else (ROBE_SHADOW if rel < 0.25 else ROBE_MID)
            else:
                # Symmetrical front/back pleats
                fold = abs(rel - (0.5 + split_bias * 0.12))
                if fold < 0.08 and t > 0.25:
                    col = ROBE_SHADOW
                elif rel < 0.2 or rel > 0.82:
                    col = ROBE_SHADOW
                elif 0.3 < rel < 0.7:
                    col = ROBE_MID if t < 0.75 else ROBE_LIGHT
                else:
                    col = ROBE_MID
            # Darker hem band at very bottom
            if y == int(hem_y):
                col = ROBE_SHADOW
            put_px(layer, x, y, col)


def compose_mortal_pose(
    base_buf,
    lantern_layer,
    lantern_mask,
    hip_x,
    direction,
    cut_y,
    hem_y,
    far_foot,
    near_foot,
    body_dy=0.0,
    upper_dx=0.0,
    robe_flare_l=9.5,
    robe_flare_r=9.5,
    split_bias=0.0,
    far_lifted=False,
    near_lifted=False,
    far_heel_up=False,
    near_heel_up=False,
):
    """
    Assemble a complete crisp Cel-Ink player_mortal frame:
    1. Upper body (shifted by body_dy, upper_dx)
    2. Far leg/boot (outlined)
    3. Near leg/boot (outlined)
    4. Lower robe skirt draping cleanly over upper legs (outlined)
    5. Lantern layer composited cleanly on top (shifted with upper body)
    """
    upper_clean = erase_lower_body(base_buf, hip_x, cut_y, lantern_mask)
    out = bytearray(CW * CH * 4)

    # 1. Blit upper body with integer pixel shift (zero blur!)
    udx = int(round(upper_dx))
    udy = int(round(body_dy))
    for y in range(CH):
        ny = y + udy
        if not (0 <= ny < CH):
            continue
        for x in range(CW):
            if (x, y) in lantern_mask:
                continue
            nx = x + udx
            if not (0 <= nx < CW):
                continue
            o = (y * CW + x) * 4
            if upper_clean[o + 3] > 20:
                no = (ny * CW + nx) * 4
                out[no:no + 4] = upper_clean[o:o + 4]

    # 2. Far leg + boot
    back_view = direction in ("n", "ne")
    hip_y = cut_y + udy + 2
    far_layer = bytearray(CW * CH * 4)
    draw_mortal_leg_and_boot(
        far_layer,
        hip_x + udx + (far_foot[0] - hip_x) * 0.25,
        hip_y,
        far_foot[0],
        far_foot[1],
        is_near=False,
        facing_dir=direction,
        lifted=far_lifted,
        heel_up=far_heel_up,
        back_view=back_view,
    )
    composite_layer(out, add_pixel_outline(far_layer))

    # 3. Near leg + boot
    near_layer = bytearray(CW * CH * 4)
    draw_mortal_leg_and_boot(
        near_layer,
        hip_x + udx + (near_foot[0] - hip_x) * 0.25,
        hip_y,
        near_foot[0],
        near_foot[1],
        is_near=True,
        facing_dir=direction,
        lifted=near_lifted,
        heel_up=near_heel_up,
        back_view=back_view,
    )
    composite_layer(out, add_pixel_outline(near_layer))

    # 4. Lower robe skirt draping smoothly over upper thighs
    robe_layer = bytearray(CW * CH * 4)
    half_top = 8.5 if direction in ("s", "n") else (7.0 if direction == "e" else 8.0)
    draw_mortal_robe_skirt(
        robe_layer,
        hip_x + udx,
        cut_y + udy - 1,
        hem_y + udy,
        half_top,
        robe_flare_l,
        robe_flare_r,
        direction,
        split_bias=split_bias,
    )
    outlined_robe = add_pixel_outline(robe_layer)
    # Blend robe without overwriting top horizontal seam outline inside torso
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            if outlined_robe[o + 3] > 20:
                if y <= cut_y + udy - 1 and outlined_robe[o:o + 4] == bytes(OUTLINE):
                    continue
                out[o:o + 4] = outlined_robe[o:o + 4]

    # 5. Re-composite protected lantern layer shifted gently with upper body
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
                    set_px(out, CW, CH, nx, ny, lantern_layer[o], lantern_layer[o + 1], lantern_layer[o + 2], lantern_layer[o + 3])

    return out


def add_mortal_lantern_glow(buf, fi, cycle_len=4, side_sign=0.0):
    """Add warm amber-gold lantern halo & subtle firefly embers (Zero-Vermilion)."""
    out = bytearray(buf)
    lantern = find_lantern_center(out, CW, CH)
    if not lantern:
        return out
    lx, ly = lantern
    phase = (fi / max(1, cycle_len)) * math.pi * 2
    r = 6.4 + math.sin(phase) * 1.4
    dither = 0.24 + 0.08 * (0.5 + 0.5 * math.sin(phase))
    glow = bytearray(CW * CH * 4)
    draw_disc(glow, CW, CH, lx, ly, r, (238, 178, 72, 105), dither=dither)
    draw_disc(glow, CW, CH, lx, ly, r * 0.5, (255, 228, 152, 145), dither=dither + 0.14)
    for i in range(0, len(out), 4):
        if out[i + 3] < 40 and glow[i + 3] > 0:
            out[i:i + 4] = glow[i:i + 4]
    # Subtle rising golden embers
    e1_y = ly - 6.5 - (fi % 4) * 2.2
    e1_x = lx - side_sign * 2.5 + math.sin(phase) * 2.0
    set_px(out, CW, CH, e1_x, e1_y, 255, 224, 138, 210)
    if fi % 2 == 1:
        e2_y = ly - 3.5 - ((fi + 2) % 4) * 2.0
        e2_x = lx - side_sign * 3.5 + math.cos(phase) * 1.8
        set_px(out, CW, CH, e2_x, e2_y, 232, 168, 66, 170)
    return out


def rebuild_player_mortal_sheet():
    json_path = "assets/sprites/player_mortal_cel.json"
    png_path = "assets/sprites/player_mortal_cel.png"
    data = json.load(open(json_path, "r", encoding="utf-8"))
    sw, sh, rgba = read_png_rgba(png_path)
    tags = {t["name"]: t for t in data["meta"]["frameTags"]}

    def get_tag_frames(name):
        t = tags[name]
        return [
            crop_cell(rgba, sw, int(data["frames"][i]["frame"]["x"]), int(data["frames"][i]["frame"]["y"]), CW, CH)
            for i in range(int(t["from"]), int(t["to"]) + 1)
        ]

    def put_tag_frames(name, frames):
        t = tags[name]
        for k, idx in enumerate(range(int(t["from"]), int(t["to"]) + 1)):
            fr = data["frames"][idx]["frame"]
            blit_cell(rgba, sw, int(fr["x"]), int(fr["y"]), CW, CH, frames[k])

    canonical_dirs = ["s", "se", "e", "ne", "n"]
    clean_idle_by_dir = {}

    for d in canonical_dirs:
        raw_idle_src = bytearray(get_tag_frames(f"idle_{d}")[0])
        for i in range(0, len(raw_idle_src), 4):
            if raw_idle_src[i + 3] < 180:
                raw_idle_src[i:i + 4] = b"\x00\x00\x00\x00"
        raw_idle0 = clean_speckles(raw_idle_src, CW, CH, min_comp_size=10)
        raw_attacks = [clean_speckles(f, CW, CH, min_comp_size=10) for f in get_tag_frames(f"attack_{d}")]

        lantern_layer, lantern_mask = extract_mortal_lantern_layer(raw_idle0, d)
        hip_x = find_mortal_hip_x(raw_idle0, lantern_mask)
        cut_y = 74
        side_sign = 1.0 if d in ("e", "se", "ne") else 0.0

        # --------------------------------------------------------------------
        # 1. IDLE (4f): Firmly planted stationary boots on y=90, gentle breath
        # --------------------------------------------------------------------
        if d in ("s", "n"):
            idle_far = (hip_x - 4.5, GROUND_Y)
            idle_near = (hip_x + 4.5, GROUND_Y)
            flare_l, flare_r = 9.5, 9.5
        elif d == "e":
            idle_far = (hip_x - 2.0, GROUND_Y)
            idle_near = (hip_x + 2.5, GROUND_Y)
            flare_l, flare_r = 7.5, 7.5
        else:  # se, ne
            idle_far = (hip_x - 3.8, GROUND_Y - 0.5)
            idle_near = (hip_x + 3.5, GROUND_Y)
            flare_l, flare_r = 8.5, 8.5

        breath_dys = [0.0, -1.0, -1.0, 0.0]
        idle_frames = []
        for fi in range(4):
            f = compose_mortal_pose(
                raw_idle0,
                lantern_layer,
                lantern_mask,
                hip_x,
                d,
                cut_y=cut_y,
                hem_y=81,
                far_foot=idle_far,
                near_foot=idle_near,
                body_dy=breath_dys[fi],
                upper_dx=0.0,
                robe_flare_l=flare_l,
                robe_flare_r=flare_r,
            )
            f = add_mortal_lantern_glow(f, fi, cycle_len=4, side_sign=0.0)
            idle_frames.append(f)

        put_tag_frames(f"idle_{d}", idle_frames)
        clean_idle_by_dir[d] = idle_frames[0]

        # --------------------------------------------------------------------
        # 2. MOVE (8f): Crisp 8-frame alternating Left/Right footstep cycle!
        #    f0..f3 = Left/Near step forward; f4..f7 = Right/Far step forward
        # --------------------------------------------------------------------
        walk_bobs = [0.0, 0.0, -2.0, -1.0, 0.0, 0.0, -2.0, -1.0]
        move_frames = []
        for fi in range(8):
            bob = walk_bobs[fi]
            sway_x = math.sin(fi * math.pi / 4.0) * (0.7 if d in ("s", "n") else 0.5)

            if d in ("s", "n"):
                # Front/Back: Left foot (hip_x - 4.8) & Right foot (hip_x + 4.8) clearly alternate!
                # Each foot cycles: planted down (y=90) -> support (y=90) -> push/lift (y=87) -> high swing (y=85) -> reach (y=88)
                left_y_tbl  = [90.0, 90.0, 89.0, 86.5, 85.0, 86.5, 88.5, 89.5]
                right_y_tbl = [85.0, 86.5, 88.5, 89.5, 90.0, 90.0, 89.0, 86.5]
                ly = left_y_tbl[fi]
                ry = right_y_tbl[fi]
                l_lifted = ly <= 88.0
                r_lifted = ry <= 88.0
                # Draw lifted/back foot first (far), planted/advancing foot second (near) for crisp depth!
                if fi < 4:
                    # Left advancing, Right lifted
                    far_ft = (hip_x + 4.8, ry)
                    near_ft = (hip_x - 4.8, ly)
                    f_lift, n_lift = r_lifted, l_lifted
                    fl_l, fl_r = 10.5, 8.8
                    sb = -0.8
                else:
                    # Right advancing, Left lifted
                    far_ft = (hip_x - 4.8, ly)
                    near_ft = (hip_x + 4.8, ry)
                    f_lift, n_lift = l_lifted, r_lifted
                    fl_l, fl_r = 8.8, 10.5
                    sb = 0.8
                f_heel, n_heel = f_lift, n_lift

            elif d == "e":
                # Pure side profile: unmistakable wide scissor alternation with strong near/far contrast!
                near_dx_tbl = [+8.5, +4.5, +0.0, -4.8, -8.5, -4.5, +0.5, +4.8]
                near_y_tbl  = [90.0, 90.0, 90.0, 88.8, 87.2, 84.8, 85.5, 88.2]
                far_dx_tbl  = [-8.5, -4.5, +0.5, +4.8, +8.5, +4.5, +0.0, -4.8]
                far_y_tbl   = [87.2, 84.8, 85.5, 88.2, 90.0, 90.0, 90.0, 88.8]
                near_ft = (hip_x + near_dx_tbl[fi], near_y_tbl[fi])
                far_ft = (hip_x + far_dx_tbl[fi], far_y_tbl[fi])
                n_lift = near_y_tbl[fi] <= 88.0
                f_lift = far_y_tbl[fi] <= 88.0
                n_heel = near_dx_tbl[fi] <= -3.5
                f_heel = far_dx_tbl[fi] <= -3.5
                stride_spread = abs(near_dx_tbl[fi]) * 0.45
                fl_l = 7.8 + stride_spread
                fl_r = 7.8 + stride_spread
                sb = 0.6 if near_dx_tbl[fi] > 0 else -0.6

            else:  # se, ne (45° diagonal 3/4 view)
                # Diagonal stride: clear foreground/background leg alternation along 3/4 axis
                near_dx_tbl = [+7.2, +3.6, -0.4, -4.2, -7.2, -3.6, +0.4, +4.0]
                near_y_tbl  = [90.0, 90.0, 89.2, 87.8, 86.0, 84.8, 86.2, 88.5]
                far_dx_tbl  = [-7.2, -3.6, +0.4, +4.0, +7.2, +3.6, -0.4, -4.2]
                far_y_tbl   = [86.0, 84.8, 86.2, 88.5, 90.0, 90.0, 89.2, 87.8]
                near_ft = (hip_x + near_dx_tbl[fi], near_y_tbl[fi])
                far_ft = (hip_x + far_dx_tbl[fi], far_y_tbl[fi])
                n_lift = near_y_tbl[fi] <= 88.0
                f_lift = far_y_tbl[fi] <= 88.0
                n_heel = near_dx_tbl[fi] <= -3.0
                f_heel = far_dx_tbl[fi] <= -3.0
                stride_spread = abs(near_dx_tbl[fi]) * 0.42
                fl_l = 8.2 + stride_spread
                fl_r = 8.2 + stride_spread
                sb = 0.6 if near_dx_tbl[fi] > 0 else -0.6

            f = compose_mortal_pose(
                raw_idle0,
                lantern_layer,
                lantern_mask,
                hip_x,
                d,
                cut_y=cut_y,
                hem_y=77 if d in ("e", "se", "ne") else 78,  # Tailored walking hem exposes alternating knees & boots clearly!
                far_foot=far_ft,
                near_foot=near_ft,
                body_dy=bob,
                upper_dx=sway_x,
                robe_flare_l=fl_l,
                robe_flare_r=fl_r,
                split_bias=sb,
                far_lifted=f_lift,
                near_lifted=n_lift,
                far_heel_up=f_heel,
                near_heel_up=n_heel,
            )
            f = add_mortal_lantern_glow(f, fi, cycle_len=8, side_sign=side_sign)
            if fi in (0, 4):
                dust_side = side_sign if side_sign else (-1.0 if fi == 0 else 1.0)
                add_step_dust(f, CW, CH, hip_x, GROUND_Y, dust_side, (132, 140, 146, 155))
            move_frames.append(f)

        put_tag_frames(f"move_{d}", move_frames)

        # --------------------------------------------------------------------
        # 3. ATTACK (6f): Rooted combat casting stance (feet planted on y=90!)
        #    Preserves ALL existing upper-body lantern-casting art & sparks!
        # --------------------------------------------------------------------
        # Stance curve across 6 attack frames: windup -> coil -> lunge-brace -> hold -> settle -> recover
        front_push = [0.0, -0.5, +2.5, +2.2, +1.0, 0.0]
        brace_dip  = [0.0, +0.8, +1.0, +0.6, +0.2, 0.0]
        atk_frames = []
        for fi in range(6):
            raw_a = raw_attacks[fi]
            a_lantern, a_mask = extract_mortal_lantern_layer(raw_a, d)
            a_hip_x = find_mortal_hip_x(raw_a, a_mask)
            push = front_push[fi]
            dip = brace_dip[fi]

            if d in ("s", "n"):
                # Wide grounded scholar casting stance (feet apart & locked on y=90!)
                spread = 5.8 + push * 0.45
                far_ft = (a_hip_x - spread, GROUND_Y)
                near_ft = (a_hip_x + spread, GROUND_Y)
                fl_l, fl_r = 11.0, 11.0
            elif d == "e":
                # Rooted martial lunge-brace facing East: rear foot locked back, front foot braced forward on y=90
                far_ft = (a_hip_x - 5.5, GROUND_Y)
                near_ft = (a_hip_x + 5.0 + push, GROUND_Y)
                fl_l = 10.5 + push * 0.4
                fl_r = 9.5 + push * 0.5
            else:  # se, ne
                far_ft = (a_hip_x - 5.2, GROUND_Y - 0.5)
                near_ft = (a_hip_x + 4.8 + push, GROUND_Y)
                fl_l = 10.2 + push * 0.35
                fl_r = 9.8 + push * 0.45

            f = compose_mortal_pose(
                raw_a,
                a_lantern,
                a_mask,
                a_hip_x,
                d,
                cut_y=74,
                hem_y=81,
                far_foot=far_ft,
                near_foot=near_ft,
                body_dy=dip,
                upper_dx=0.0,
                robe_flare_l=fl_l,
                robe_flare_r=fl_r,
                far_lifted=False,
                near_lifted=False,
                far_heel_up=False,
                near_heel_up=False,
            )
            atk_frames.append(f)

        put_tag_frames(f"attack_{d}", atk_frames)

        # --------------------------------------------------------------------
        # 4. HIT (2f): Refresh from cleaned grounded standing pose
        # --------------------------------------------------------------------
        hit_frames = build_hit_frames("player_mortal", idle_frames[0], CW, CH, d, allow_vermilion=False)
        put_tag_frames(f"hit_{d}", hit_frames)

    # Exact horizontal mirrors for w, sw, nw across idle, move, attack, hit
    for src_d, dst_d in (("e", "w"), ("se", "sw"), ("ne", "nw")):
        for act in ("idle", "move", "attack", "hit"):
            mirrored = [flip_h(fr, CW, CH) for fr in get_tag_frames(f"{act}_{src_d}")]
            put_tag_frames(f"{act}_{dst_d}", mirrored)
        clean_idle_by_dir[dst_d] = flip_h(clean_idle_by_dir[src_d], CW, CH)

    # 5. FLIP (6f x 8 dirs): Refresh 360° spin using cleaned grounded idle poses
    for d in ("s", "se", "e", "ne", "n", "nw", "w", "sw"):
        flip_frames = build_hero_flip("player_mortal", clean_idle_by_dir, CW, CH, d)
        put_tag_frames(f"flip_{d}", flip_frames)

    # Update per-frame JSON pivots to match repaired pixels accurately
    update_json_pivots(data, rgba, sw)

    write_png_rgba(png_path, sw, sh, rgba)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"[OK] Repaired {png_path} & {json_path}")


# ============================================================================
# Part B: Player Dan (青衣旦) Restrained Opera Lotus-Glide Walk Repair
# ============================================================================

def draw_dan_lotus_shoe(buf, cx, cy, facing, is_near=True, lifted=False):
    """Draw a tiny, delicate embroidered opera lotus shoe peeking under Dan's celadon skirt."""
    body = DAN_SHOE_BODY if is_near else DAN_SHOE_FAR
    tip = DAN_SHOE_TIP if is_near else DAN_SKIRT_LIGHT
    layer = bytearray(CW * CH * 4)
    fx, fy = int(round(cx)), int(round(cy))
    if facing == "s":
        for ox in (-2, -1, 0, 1, 2):
            put_px(layer, fx + ox, fy - 2, body)
            put_px(layer, fx + ox, fy - 1, tip if abs(ox) <= 1 else body)
            put_px(layer, fx + ox, fy, DAN_OUTLINE)
    elif facing == "se":
        for ox in (-2, -1, 0, 1, 2, 3):
            put_px(layer, fx + ox, fy - 2, body if ox <= 1 else tip)
            put_px(layer, fx + ox, fy - 1, tip if ox >= 1 else body)
            put_px(layer, fx + ox, fy, DAN_OUTLINE)
    else:  # ne (back 3/4 heel peek)
        for ox in (-2, -1, 0, 1, 2):
            if lifted:
                put_px(layer, fx + ox, fy - 2, body)
                put_px(layer, fx + ox, fy - 1, tip)
                put_px(layer, fx + ox, fy, body)
            else:
                put_px(layer, fx + ox, fy - 2, body)
                put_px(layer, fx + ox, fy - 1, body if ox < 1 else tip)
                put_px(layer, fx + ox, fy, DAN_OUTLINE)
    outlined = add_pixel_outline(layer, DAN_OUTLINE)
    composite_layer(buf, outlined)


def trim_stray_ribbon_wings(buf, center_x, max_half_w=20):
    """Trim overly wide splayed ribbon tips beyond +-max_half_w so NE/NW stays sleek like N/E."""
    out = bytearray(buf)
    for y in range(44, CH):
        for x in range(CW):
            if abs(x - center_x) > max_half_w:
                clear_px(out, x, y)
    return clean_speckles(out, CW, CH, min_comp_size=14)


def shift_integer_cell(buf, dx=0, dy=0):
    """Lossless integer pixel shift."""
    out = bytearray(CW * CH * 4)
    idx, idy = int(round(dx)), int(round(dy))
    for y in range(CH):
        ny = y + idy
        if not (0 <= ny < CH):
            continue
        for x in range(CW):
            nx = x + idx
            if not (0 <= nx < CW):
                continue
            si = (y * CW + x) * 4
            if buf[si + 3] > 0:
                di = (ny * CW + nx) * 4
                out[di:di + 4] = buf[si:si + 4]
    return out


def build_dan_restrained_walk(base_pose, direction):
    """
    Build a restrained, direction-clear 8-frame Opera Lotus-Glide (圆场步) walk cycle
    matching the exact visual discipline of move_e & move_n:
      - Unmistakable locked facing direction (head & shoulders never flip/spin)
      - Controlled sleeve ripple (+-1.5px, never whipping wide)
      - Crisp alternating left/right lotus shoes peeking beneath the celadon skirt hem
      - Grounded foot baseline (y=89) with gentle 1..2px glide bob
    """
    clean_base = clean_speckles(base_pose, CW, CH, min_comp_size=12)
    minx, miny, maxx, maxy, cx, _ = get_bbox(clean_base, CW, CH)
    # Trim any wide splayed ribbon ears on NE so silhouette width stays <= 42px like N & E
    if direction == "ne":
        clean_base = trim_stray_ribbon_wings(clean_base, cx, max_half_w=18)
        minx, miny, maxx, maxy, cx, _ = get_bbox(clean_base, CW, CH)

    # Align base ground contact cleanly to y=89
    ground_target = 89
    base_dy = ground_target - maxy
    if base_dy != 0:
        clean_base = shift_integer_cell(clean_base, 0, base_dy)
        minx, miny, maxx, maxy, cx, _ = get_bbox(clean_base, CW, CH)

    # Compute exact torso spine X
    col_w = [0] * CW
    for y in range(miny, maxy + 1):
        for x in range(CW):
            if clean_base[(y * CW + x) * 4 + 3] > 24:
                col_w[x] += 1
    wsum = sum(c * c for c in col_w)
    spine_x = sum((x + 0.5) * c * c for x, c in enumerate(col_w)) / wsum if wsum else 48.0

    # Gentle restrained 8-frame Opera Lotus-Glide kinematics (matching move_e & move_n)
    bobs = [0.0, -1.0, -2.0, -1.0, 0.0, -1.0, -2.0, -1.0]
    frames = []

    for fi in range(8):
        phase = fi * (math.pi / 4.0)
        # Very restrained water-sleeve & hem silk ripple (+-1.4px max, NO flailing!)
        sleeve_sway = math.sin(phase) * (1.45 if direction == "se" else 1.25)
        hem_shear = math.sin(phase) * (1.55 if direction == "se" else 1.15)
        lean = 0.7 if direction == "se" else (0.45 if direction == "ne" else 0.0)

        # Warp base pose gently while keeping head & facing rock-solid
        warped = warp_anatomical(
            clean_base,
            CW,
            CH,
            body_dy=bobs[fi] * 0.75,
            mid_sway=sleeve_sway,
            top_sway=-sleeve_sway * 0.15,
            body_lean=lean,
            leg_shear=hem_shear,
        )

        # Subtle skirt hem step-lift + seamlessly tucked alternating lotus shoes (only stepping shoe peeks out!)
        shoe_layer = bytearray(warped)
        sub = fi % 4
        show_peek = sub in (0, 1, 3)  # Leading foot peeks cleanly on contact/reach; tucks under hem on passing apex
        if direction == "s":
            # Left foot peeks on f0..f3; Right foot peeks on f4..f7 (clean alternating lotus steps!)
            lead_x = (spine_x - 4.5) if fi < 4 else (spine_x + 4.5)
            lead_y = [89.0, 88.8, 87.8, 88.5][sub]
            if show_peek:
                draw_dan_lotus_shoe(shoe_layer, lead_x, lead_y, "s", is_near=True, lifted=False)

        elif direction == "se":
            # Alternating SE lotus step: leading foot peeks cleanly forward-right, trailing hem sweeps softly back
            if fi < 4:
                lead_x = spine_x + [3.8, 2.2, 0.5, -1.2][sub]
                lead_y = [89.0, 88.8, 88.0, 88.5][sub]
                if show_peek:
                    draw_dan_lotus_shoe(shoe_layer, lead_x, lead_y, "se", is_near=True, lifted=False)
            else:
                lead_x = spine_x + [2.2, 0.8, -1.0, -2.5][sub]
                lead_y = [89.0, 88.8, 88.0, 88.5][sub]
                if show_peek:
                    draw_dan_lotus_shoe(shoe_layer, lead_x, lead_y, "se", is_near=False, lifted=False)

        else:  # ne (back-3/4 North-East)
            # Alternating back-view heel peeks under the celadon hem
            heel_x = (spine_x - 3.6) if fi < 4 else (spine_x + 3.6)
            heel_y = [88.5, 87.8, 87.2, 88.2][sub]
            if sub in (1, 2, 3):
                draw_dan_lotus_shoe(shoe_layer, heel_x, heel_y, "ne", is_near=(fi < 4), lifted=(sub == 2))

        # Subtle jade-pearl glide mote matching move_e & move_n
        if fi % 2 == 1:
            side = 1.0 if direction in ("se", "ne") else (1.0 if fi < 4 else -1.0)
            mx = spine_x - side * 9.0
            my = 81.0 - (fi % 4) * 1.5
            set_px(shoe_layer, CW, CH, mx, my, 212, 240, 232, 175)
            set_px(shoe_layer, CW, CH, mx - 1, my + 1, 146, 206, 192, 120)

        frames.append(shoe_layer)

    return frames


def build_dan_idle_from_pose(base_pose):
    """Generate 4 serene breathing idle frames from a clean base pose."""
    clean0 = clean_speckles(base_pose, CW, CH, min_comp_size=12)
    minx, miny, maxx, maxy, cx, _ = get_bbox(clean0, CW, CH)
    breath_dys = [0.0, -0.75, -1.35, -0.65]
    frames = []
    for fi in range(4):
        ssway = [0.0, 1.0, 0.2, -0.95][fi]
        f = warp_anatomical(clean0, CW, CH, breath_dy=breath_dys[fi], mid_sway=ssway, top_sway=-ssway * 0.3)
        m1_x = cx + 13 + math.sin(fi * 1.57) * 1.8
        m1_y = maxy - 22 - fi * 2.0
        m2_x = cx - 12 + math.cos(fi * 1.57) * 1.8
        m2_y = maxy - 16 - ((fi + 2) % 4) * 1.8
        set_px(f, CW, CH, m1_x, m1_y, 232, 248, 242, 200)
        set_px(f, CW, CH, m2_x, m2_y, 146, 206, 192, 165)
        frames.append(f)
    return frames


def rebuild_player_dan_sheet():
    json_path = "assets/sprites/player_dan_cel.json"
    png_path = "assets/sprites/player_dan_cel.png"
    data = json.load(open(json_path, "r", encoding="utf-8"))
    sw, sh, rgba = read_png_rgba(png_path)
    tags = {t["name"]: t for t in data["meta"]["frameTags"]}

    def get_tag_frames(name):
        t = tags[name]
        return [
            crop_cell(rgba, sw, int(data["frames"][i]["frame"]["x"]), int(data["frames"][i]["frame"]["y"]), CW, CH)
            for i in range(int(t["from"]), int(t["to"]) + 1)
        ]

    def put_tag_frames(name, frames):
        t = tags[name]
        for k, idx in enumerate(range(int(t["from"]), int(t["to"]) + 1)):
            fr = data["frames"][idx]["frame"]
            blit_cell(rgba, sw, int(fr["x"]), int(fr["y"]), CW, CH, frames[k])

    # Clean directional base poses already present in the sheet:
    # - idle_s[0]: crystal-clear straight South (front)
    # - idle_se[0]: crystal-clear 45° South-East front-3/4!
    # - move_e[0]: crystal-clear 90° East side profile (KEEP move_e, move_w, move_n UNTOUCHED!)
    # - idle_ne[0]: crystal-clear 45° North-East back-3/4!
    base_s = get_tag_frames("idle_s")[0]
    base_se = get_tag_frames("idle_se")[0]
    base_e_profile = get_tag_frames("move_e")[0]
    base_ne = get_tag_frames("idle_ne")[0]

    # Rebuild the 5 problematic walk directions (s, se, ne, nw, sw) — leave e, w, n untouched!
    move_s = build_dan_restrained_walk(base_s, "s")
    move_se = build_dan_restrained_walk(base_se, "se")
    move_ne = build_dan_restrained_walk(base_ne, "ne")
    move_sw = [flip_h(fr, CW, CH) for fr in move_se]
    move_nw = [flip_h(fr, CW, CH) for fr in move_ne]

    put_tag_frames("move_s", move_s)
    put_tag_frames("move_se", move_se)
    put_tag_frames("move_ne", move_ne)
    put_tag_frames("move_sw", move_sw)
    put_tag_frames("move_nw", move_nw)

    # Also keep idle_se/sw (45° front-3/4) and idle_e/w (90° side profile) consistent with move_*!
    idle_se = build_dan_idle_from_pose(base_se)
    idle_e = build_dan_idle_from_pose(base_e_profile)
    put_tag_frames("idle_se", idle_se)
    put_tag_frames("idle_sw", [flip_h(fr, CW, CH) for fr in idle_se])
    put_tag_frames("idle_e", idle_e)
    put_tag_frames("idle_w", [flip_h(fr, CW, CH) for fr in idle_e])

    update_json_pivots(data, rgba, sw)

    write_png_rgba(png_path, sw, sh, rgba)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"[OK] Repaired {png_path} & {json_path}")


def update_json_pivots(data, rgba, sw):
    """Compute exact spine/foot pixel pivot_x & pivot_y for every frame in the sheet."""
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
        wsum = 0.0
        wxsum = 0.0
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


if __name__ == "__main__":
    rebuild_player_mortal_sheet()
    rebuild_player_dan_sheet()
