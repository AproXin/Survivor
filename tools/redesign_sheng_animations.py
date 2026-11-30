#!/usr/bin/env python3
"""
Unified Cel-Ink Redesign of player_sheng (武生 — Ink-Armored Beijing Opera Swordsman).

Always reads untouched original pixel art from `.playwright-cli/orig_sheng/player_sheng_cel.png` + `.json`.

Eliminates ALL exposed stick-legs and waist/lower-body splicing completely (mirroring the proven
unified architecture of player_mortal while tailored to 武生's iconic armored opera silhouette):
1. Corrupted Phantom Back-Flags on NE/NW:
   - Completely removes both the left back-flag wing AND the upright chimney flag behind NE's helmet,
     grafting `idle_n`'s sleek rounded back-view dark-iron helmet + backward-swept twin pheasant tail
     feathers (雉鸡尾) seamlessly onto NE's 3/4 armored torso & sword.
2. Unified Waist-to-Ankle Armored Opera Battle-Robe (长靠战袍 / 下甲长裙):
   - Preserves 100% of original upper armor, silver pauldrons, waist belt + silver buckle (`y <= belt_bot_y`),
     sword + hilt hand, and hanging gauntlets/fists untouched.
   - Replaces the cut-off mid-thigh skirt and awkward exposed legs below the waist belt with ONE
     continuous, unbroken, 2px-outlined full-length dark-iron lamellar battle-robe flowing DIRECTLY
     out from underneath the waist belt (`y=66..67`) down to ankle level (`y=83.5`, 2px ink outline
     ending cleanly at `y=85.5`) — complete with upper lamellar waist-tasset banding, iconic Beijing
     Opera central front/back armored apron (`靠肚`), and cold-silver hem/trim accents.
   - Zero mid-skirt splice, zero frozen cutout torso, zero exposed skinny legs!
3. Peeking Thick White-Soled Opera Boots (厚底武生靴):
   - Beneath the rounded 2px-outlined battle-robe hem, ONLY plump, rounded thick white-soled opera
     martial boots (`y=86..90`, tucked solidly up INSIDE the hem with zero gap) peek out cleanly.
   - Across all 8 directions of `move_*`, the full battle-robe dynamically flares, shifts its central
     `靠肚` pleats & folds (`fold_bias`, `bot_xl`, `bot_xr`, `hem_wave`, `arch_x`), ripples twin
     pheasant feathers (`翎子功`), and reveals crisp alternating left/right white-soled boot steps.
4. Grounded Idle, Cohesive Directed Attacks, Flip, Hit & Death across all 232 frames:
   - Exact horizontal mirror symmetry (`e↔w`, `se↔sw`, `ne↔nw`, 0 mismatches).
   - Strict Ink Night Zero-Vermilion Palette Lock (`0` vermilion pixels).
   - Calibrated per-frame `pivot_x` & `pivot_y` written to `assets/sprites/player_sheng_cel.json`.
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
    flip_h,
    get_bbox,
    read_png_rgba,
    set_px,
    write_png_rgba,
)

CW = 96
CH = 96
GROUND_Y = 90

# Exact Cel-Ink Dark-Iron & Gleaming-Silver Armor Palette matching 武生's original pauldrons & cuirass (Zero-Vermilion)
OUTLINE = (8, 10, 16, 255)
ARMOR_CREVICE = (20, 24, 32, 255)
ARMOR_SHADOW = (40, 46, 56, 255)
ARMOR_MID = (60, 68, 80, 255)
ARMOR_LIGHT = (86, 94, 108, 255)
ARMOR_PLATE_BEVEL = (114, 124, 138, 255)  # Restrained dark-iron plate bevel matching cuirass shading
ARMOR_TRIM = (136, 146, 160, 255)         # Cold-iron silver plate border & hem trim
ARMOR_TRIM_HI = (184, 194, 208, 255)      # Selective gleaming silver accent matching shoulder pauldrons

# Iconic Thick White-Soled Beijing Opera Martial Boots (厚底武生靴)
BOOT_NEAR_BODY = (26, 30, 38, 255)
BOOT_NEAR_HI = (68, 74, 86, 255)
SOLE_NEAR_TOP = (224, 228, 234, 255)
SOLE_NEAR_BOT = (170, 176, 186, 255)

BOOT_FAR_BODY = (16, 19, 25, 255)
SOLE_FAR_TOP = (138, 144, 154, 255)
SOLE_FAR_BOT = (96, 102, 112, 255)

STEEL_CORE = (238, 244, 250, 255)
STEEL_MID = (168, 178, 192, 255)
STEEL_DARK = (92, 100, 114, 255)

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
    """Authentic 2px rounded Cel-Ink black outline matching original player_sheng armor weight."""
    out = bytearray(layer)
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
    """Crisp 1px 8-connected rounded outline for compact peeking opera boots."""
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


def clean_ne_phantom_flags(buf, idle_n_ref=None):
    """
    Remove 100% of the corrupted giant phantom back-flag (both left wing AND upright chimney banner)
    on NE/NW, then graft `idle_n`'s sleek rounded back-view dark-iron helmet + backward-swept twin
    pheasant tail feathers seamlessly onto NE's 3/4 armored torso & sword.
    """
    out = bytearray(buf)
    for y in range(0, 47):
        for x in range(0, CW):
            clear_px(out, x, y)
    for y in range(47, 56):
        for x in range(0, 36):
            clear_px(out, x, y)

    if idle_n_ref is not None:
        head_layer = bytearray(CW * CH * 4)
        for y in range(0, 45):
            t = max(0.0, (32.0 - y) / 32.0) ** 1.25
            sweep_x = int(round(-3.5 * t))
            for x in range(CW):
                o = (y * CW + x) * 4
                if idle_n_ref[o + 3] > 20:
                    if y >= 41 and (x < 35 or x > 59):
                        continue
                    nx = x + 1 + sweep_x
                    ny = y + 3
                    if 0 <= nx < CW and 0 <= ny < CH:
                        no = (ny * CW + nx) * 4
                        head_layer[no:no + 4] = idle_n_ref[o:o + 4]
        composite_layer(out, head_layer)

    pauldron = bytearray(CW * CH * 4)
    for y in range(47, 56):
        t = (y - 47) / 8.0
        xl = int(round(34 - 2.4 * math.sin(t * math.pi)))
        xr = 40
        for x in range(xl, xr + 1):
            if y <= 49:
                col = (182, 188, 196, 255) if x <= 37 else (112, 118, 128, 255)
            elif y <= 52:
                col = (74, 80, 90, 255)
            else:
                col = (44, 48, 56, 255)
            put_px(pauldron, x, y, col)
    for y in range(45, 49):
        for x in range(40, 58):
            col = (56, 60, 70, 255) if y <= 46 else (38, 42, 50, 255)
            put_px(pauldron, x, y, col)
    outlined_p = add_1px_ink_outline(pauldron)
    for y in range(44, 58):
        for x in range(30, 59):
            o = (y * CW + x) * 4
            if outlined_p[o + 3] > 20 and out[o + 3] < 120:
                out[o:o + 4] = outlined_p[o:o + 4]

    return clean_speckles(out, CW, CH, min_comp_size=14)


def clean_attack_floor_smudge(buf):
    """Remove isolated translucent/checkerboard floor dust speckles on original attack frames."""
    out = bytearray(buf)
    for y in range(84, 94):
        for x in range(CW):
            o = (y * CW + x) * 4
            if 0 < out[o + 3] < 210:
                clear_px(out, x, y)
    to_clear = []
    for y in range(84, 94):
        for x in range(1, CW - 1):
            o = (y * CW + x) * 4
            if out[o + 3] > 20:
                n4 = sum(
                    1
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                    if 0 <= y + dy < CH and out[((y + dy) * CW + (x + dx)) * 4 + 3] > 20
                )
                if n4 <= 1:
                    to_clear.append((x, y))
    for x, y in to_clear:
        clear_px(out, x, y)
    # 3. Strip tiny disconnected floor-smudge blobs (<22px) sitting strictly in y=84..94
    visited = set()
    for y in range(84, 94):
        for x in range(CW):
            if (x, y) in visited or out[(y * CW + x) * 4 + 3] <= 20:
                continue
            comp = []
            q = deque([(x, y)])
            visited.add((x, y))
            touches_body = False
            while q:
                px, py = q.popleft()
                comp.append((px, py))
                if py < 83:
                    touches_body = True
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = px + dx, py + dy
                    if 0 <= nx < CW and 0 <= ny < CH and (nx, ny) not in visited:
                        if out[(ny * CW + nx) * 4 + 3] > 20:
                            visited.add((nx, ny))
                            q.append((nx, ny))
            if not touches_body and len(comp) < 22:
                for px, py in comp:
                    clear_px(out, px, py)
    return clean_speckles(out, CW, CH, min_comp_size=10)


def clean_ne_attack_phantom_flags(buf, fi, idle_n_ref=None):
    out = bytearray(buf)
    if fi in (0, 5):
        return clean_ne_phantom_flags(out, idle_n_ref=idle_n_ref)
    for y in range(42, 71):
        for x in range(6, 29):
            clear_px(out, x, y)
    out = clean_attack_floor_smudge(out)
    return clean_speckles(out, CW, CH, min_comp_size=12)


ELEVATE_Y = -6  # Aligns 武生's eyes, shoulders & waist belt (y=60) heroically with 提灯少年 & 青衣旦!

# Wide, sweeping A-line Armored War-Skirt (宽大甲裙 / 大靠战裙) proportions balancing 武生's broad silver pauldrons!
WAIST_SPEC = {
    # dir: (belt_cx, belt_xl, belt_xr, belt_bot_y, base_half_l, base_half_r)
    "s":  (50.5, 41.0, 60.0, 60, 13.6, 13.6),   # ~27px wide bell flare matching broad shoulder pauldrons
    "se": (51.0, 42.5, 59.0, 60, 11.4, 11.6),   # ~23px wide commanding 3/4 armored war-skirt
    "e":  (50.0, 42.5, 57.5, 60, 10.6, 10.2),   # ~21px wide sweeping side war-skirt (zero pencil-tube look!)
    "ne": (45.5, 37.0, 54.0, 59, 11.6, 11.4),   # ~23px wide back-3/4 armored war-skirt
    "n":  (45.5, 36.0, 55.0, 59, 13.6, 13.6),   # ~27px wide heroic back war-skirt
}


def elevate_sheng_upper_body(buf, elevate_y=ELEVATE_Y, crown_y=24):
    """
    Raise 武生's entire head/helmet/shoulders/chest/arms/sword/waist-belt straight UP by `elevate_y` (-6px)
    losslessly (zero blur on face or armor!) while gently compressing ONLY the twin arching pheasant
    tail feathers strictly above `crown_y` so they arch heroically within y>=4 with zero top clipping!
    """
    out = bytearray(CW * CH * 4)
    new_crown_y = crown_y + elevate_y  # 24 - 6 = 18

    # Find current top of pheasant feathers so we preserve clean 4px headroom for walk bob & breath
    feather_min_y = crown_y
    for y in range(0, crown_y):
        row = y * CW * 4
        if any(buf[row + x * 4 + 3] > 20 for x in range(CW)):
            feather_min_y = y
            break
    target_min_y = max(4, feather_min_y - 1)

    # 1. Lossless integer shift for helmet dome, face, pauldrons, chest, arms, sword & waist belt (y >= crown_y)
    for y in range(crown_y, CH):
        ny = y + elevate_y
        if 0 <= ny < CH:
            src_row = y * CW * 4
            dst_row = ny * CW * 4
            out[dst_row : dst_row + CW * 4] = buf[src_row : src_row + CW * 4]

    # 2. Reverse-mapped nearest-neighbor remap for arching pheasant feathers strictly above crown_y
    #    Guarantees zero gaps/holes and crisp pixel-art strokes!
    dst_span = max(1, new_crown_y - target_min_y)
    src_span = max(1, crown_y - feather_min_y)
    for ny in range(target_min_y, new_crown_y):
        t = (ny - target_min_y) / float(dst_span)
        sy = int(round(feather_min_y + t * src_span))
        sy = max(0, min(crown_y - 1, sy))
        src_row = sy * CW * 4
        dst_row = ny * CW * 4
        for x in range(CW):
            so = src_row + x * 4
            if buf[so + 3] > 20:
                do = dst_row + x * 4
                out[do:do + 4] = buf[so:so + 4]

    return out


def extract_sword_and_arms_below_waist(buf, direction, belt_xl, belt_xr, belt_bot_y):
    """
    Protect 武生's longsword blade, sword-hand hilt, and any hanging armored gauntlet/fist
    outside the waist corridor so they layer cleanly OVER/BESIDE the unified full-length battle-robe!
    """
    mask = set()
    layer = bytearray(CW * CH * 4)

    for y in range(max(0, belt_bot_y - 3), CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            if buf[o + 3] <= 20:
                continue
            keep = False
            if direction == "s":
                if x <= 38 and y <= belt_bot_y + 24:
                    if x <= 34 or (y <= belt_bot_y + 7 and x <= 38):
                        keep = True
                if x >= 64 and y <= belt_bot_y + 6:
                    keep = True
            elif direction == "se":
                if x <= 37:
                    keep = True
                elif x <= 39 and y <= belt_bot_y + 5:
                    keep = True
            elif direction == "e":
                if x <= 39:
                    keep = True
                elif x <= 40 and y <= belt_bot_y + 7:
                    keep = True
            elif direction == "ne":
                if x >= 57:
                    keep = True
                if x <= 33 and y <= belt_bot_y + 6:
                    keep = True
            elif direction == "n":
                if x >= 57:
                    keep = True
                if x <= 33 and y <= belt_bot_y + 7:
                    keep = True

            if keep:
                mask.add((x, y))
                layer[o:o + 4] = buf[o:o + 4]

    return layer, mask


def erase_below_waist_belt(buf, belt_cx, belt_bot_y, protected_mask):
    """
    Cleanly erase ALL old mid-thigh armor scraps & skinny legs strictly below the waist belt
    (`y > belt_bot_y`), leaving the entire upper armor, silver pauldrons, waist belt + silver
    buckle, sword, and hanging gauntlets 100% untouched!
    """
    out = bytearray(buf)
    for y in range(belt_bot_y + 1, CH):
        for x in range(CW):
            if (x, y) in protected_mask:
                continue
            if abs(x - belt_cx) <= 28:
                clear_px(out, x, y)
    return out


def animate_pheasant_feathers(buf, wave_dx, wave_dy, feather_cut_y=36):
    """Gracefully ripple 武生's iconic twin pheasant tail feathers (翎子功) above helmet crown."""
    if abs(wave_dx) < 0.25 and abs(wave_dy) < 0.25:
        return bytearray(buf)
    out = bytearray(CW * CH * 4)
    for y in range(feather_cut_y, CH):
        row0 = y * CW * 4
        out[row0 : row0 + CW * 4] = buf[row0 : row0 + CW * 4]
    for y in range(0, feather_cut_y):
        t = ((feather_cut_y - y) / float(feather_cut_y)) ** 1.35
        dx = int(round(wave_dx * t))
        dy = int(round(wave_dy * t))
        ny = y + dy
        if not (0 <= ny < feather_cut_y):
            continue
        for x in range(CW):
            o = (y * CW + x) * 4
            if buf[o + 3] > 20:
                nx = x + dx
                if 0 <= nx < CW:
                    no = (ny * CW + nx) * 4
                    out[no:no + 4] = buf[o:o + 4]
    return out


def draw_peeking_opera_boot(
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
    Paint ONE plump, rounded thick white-soled Beijing Opera martial boot (厚底武生靴, 5px tall
    from fy-4..fy) tucked solidly up INSIDE the 2px-outlined battle-robe hem (y=84..85) with ZERO
    gap and ZERO exposed skinny legs!
    """
    body = BOOT_NEAR_BODY if is_near else BOOT_FAR_BODY
    deep = ARMOR_CREVICE if is_near else BOOT_FAR_BODY
    hi = BOOT_NEAR_HI if is_near else BOOT_FAR_BODY
    sole_top = SOLE_NEAR_TOP if is_near else SOLE_FAR_TOP
    sole_bot = SOLE_NEAR_BOT if is_near else SOLE_FAR_BOT

    fx = int(round(foot_x))
    fy = int(round(foot_y))

    if facing_dir in ("e", "se", "ne"):
        toe_len = 3 if facing_dir == "e" else 2
        heel_len = 2
        if heel_up:
            # Trailing opera boot pushing off behind the battle-robe hem: bold tilted thick white sole!
            for ox in range(-heel_len, toe_len + 1):
                tilt = -1 if ox <= -1 else 0
                if -heel_len + 1 <= ox <= toe_len - 1:
                    put_px(layer, fx + ox, fy - 4 + tilt, deep)
                put_px(layer, fx + ox, fy - 3 + tilt, body)
                put_px(layer, fx + ox, fy - 2 + tilt, hi if ox >= 1 else body)
                put_px(layer, fx + ox, fy - 1 + tilt, sole_top)
                put_px(layer, fx + ox, fy + tilt, sole_bot)
        elif lifted and back_view:
            for ox in range(-heel_len, toe_len + 1):
                if -heel_len + 1 <= ox <= toe_len - 1:
                    put_px(layer, fx + ox, fy - 4, deep)
                put_px(layer, fx + ox, fy - 3, body)
                put_px(layer, fx + ox, fy - 2, sole_top)
                put_px(layer, fx + ox, fy - 1, sole_top)
                put_px(layer, fx + ox, fy, sole_bot)
        else:
            # Plump thick-soled opera boot peeking cleanly forward under the armored battle-robe hem
            for ox in range(-heel_len, toe_len + 1):
                if -heel_len + 1 <= ox <= toe_len - 2:
                    put_px(layer, fx + ox, fy - 4, deep)
                if -heel_len <= ox <= toe_len - 1:
                    put_px(layer, fx + ox, fy - 3, hi if ox >= 0 else body)
                put_px(layer, fx + ox, fy - 2, hi if ox >= toe_len - 1 else body)
                put_px(layer, fx + ox, fy - 1, sole_top)
                put_px(layer, fx + ox, fy, sole_bot)
    else:
        half_w = 2
        if lifted and back_view:
            # Back view lifted heel: bold unmistakable thick white opera boot sole facing viewer!
            for ox in range(-half_w, half_w + 1):
                if abs(ox) <= 1:
                    put_px(layer, fx + ox, fy - 4, deep)
                put_px(layer, fx + ox, fy - 3, body)
                put_px(layer, fx + ox, fy - 2, sole_top)
                put_px(layer, fx + ox, fy - 1, sole_top)
                put_px(layer, fx + ox, fy, sole_bot)
        elif lifted and not back_view:
            for ox in range(-half_w + 1, half_w):
                put_px(layer, fx + ox, fy - 4, deep)
                put_px(layer, fx + ox, fy - 3, body)
                put_px(layer, fx + ox, fy - 2, body)
                put_px(layer, fx + ox, fy - 1, sole_top)
                put_px(layer, fx + ox, fy, sole_bot)
        else:
            # Plump rounded front/back thick white-soled opera boot tucked snugly under hem
            for ox in range(-half_w, half_w + 1):
                if abs(ox) <= 1:
                    put_px(layer, fx + ox, fy - 4, deep)
                put_px(layer, fx + ox, fy - 3, hi if abs(ox) <= 1 else body)
                put_px(layer, fx + ox, fy - 2, body)
                put_px(layer, fx + ox, fy - 1, sole_top)
                put_px(layer, fx + ox, fy, sole_bot)


def draw_unified_opera_battle_robe(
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
    Paint ONE wide, majestic, 3-layer Beijing Opera Armored War-Skirt (宽大甲裙 / 大靠战裙) flowing
    DIRECTLY out from underneath 武生's silver-buckled waist belt (`top_y = belt_bot_y + 1`) down to
    ankle level (`hem_y = 83.0..83.5`, 2px ink outline ending cleanly at `y=85..85.5`)!

    Craft synthesized from open-source LPC layered plate-tasset sprites, Tang/Ming 甲裙 (Piyi),
    and Beijing Opera 大靠 (靠腿 + 靠肚 + 战裙):
    1. **Wide A-Line Sweeping Silhouette**: Generously flares outward from the waist into a commanding
       armored bell-skirt balancing 武生's wide silver shoulder pauldrons in ALL 8 directions
       (eliminating the narrow flat cloth-cylinder clash in side profile!).
    2. **Layered Outer Hip-Tasset Plates (左右宽大靠腿甲片, t = 0.08..0.56)**:
       Two overlapping tiers of dark-iron & gleaming-silver-rimmed lamellar armor plates fanning out
       over the hips — echoing the exact material, specular silver highlight, and plate rhythm of
       武生's shoulder pauldrons & chestplate!
    3. **Central Armored Opera Apron (靠肚 / 蔽膝) + Pleated Wide War-Skirt Hem (银边战裙摆)**:
       Iconic silver-bordered center apron hanging straight from the silver waist buckle, flanked by
       deep-ink pleated battle-skirt folds and a crisp cold-silver armored bottom trim with subtle
       scalloped tasset notches & silver rivets.
    """
    span_y = max(1.0, hem_y - top_y)
    max_y_int = int(math.ceil(hem_y + 1.8))

    for y in range(int(top_y), max_y_int + 1):
        t = max(0.0, min(1.0, (y - top_y) / span_y))

        # Wide sweeping armored war-skirt curve:
        # Smooth hip swell through upper tassets -> commanding wide A-line bell flare -> crisp beveled hem corners
        if t < 0.86:
            # Slight convex-to-flared armor curve (t^0.82 gives generous hip volume matching armored torso!)
            curve = (t / 0.86) ** 0.82
            xl_f = top_xl + (bot_xl - top_xl) * curve
            xr_f = top_xr + (bot_xr - top_xr) * curve
        else:
            rt = (t - 0.86) / 0.14
            round_in = 1.4 * (rt * rt)
            xl_f = bot_xl + round_in
            xr_f = bot_xr - round_in

        xl = int(round(xl_f))
        xr = int(round(xr_f))
        if xr <= xl:
            continue

        for x in range(xl, xr + 1):
            rel = (x - xl) / max(1.0, xr - xl)

            # Sculpted armored war-skirt bottom contour: subtle 3-panel opera hem arch + dynamic cloth wave
            edge_round = -0.9 * ((2.0 * rel - 1.0) ** 4)
            # Subtle central tasset-split notch so the multi-panel war-skirt silhouette reads unmistakably!
            if direction in ("s", "n"):
                panel_notch = -0.8 if (abs(rel - 0.30) < 0.04 or abs(rel - 0.70) < 0.04) else 0.0
            elif direction == "e":
                slit_p = 0.46 + fold_bias * 0.12
                panel_notch = -1.0 if abs(rel - slit_p) < 0.05 else 0.0
            else:
                panel_notch = -0.8 if abs(rel - (0.48 + fold_bias * 0.10)) < 0.045 else 0.0

            wave_off = math.sin((rel - 0.5) * math.pi) * hem_wave
            boot_arch = 0.0
            if arch_x is not None:
                dist = abs(x - arch_x)
                if dist < 4.8:
                    boot_arch = -1.0 * (1.0 - dist / 4.8)
            local_hem = hem_y + edge_round + panel_notch + wave_off + boot_arch

            if y > local_hem:
                continue

            dist_from_top = y - top_y
            dist_from_hem = local_hem - y

            # ----------------------------------------------------------------
            # 1. Waist-belt cast shadow (locks war-skirt seamlessly under silver belt!)
            # ----------------------------------------------------------------
            if dist_from_top <= 1.2:
                col = ARMOR_CREVICE if dist_from_top <= 0.4 else ARMOR_SHADOW

            # ----------------------------------------------------------------
            # 2. Heavy armored war-skirt bottom trim (dark iron lip + bright silver border piping!)
            # ----------------------------------------------------------------
            elif dist_from_hem <= 0.9:
                col = ARMOR_CREVICE if (rel < 0.12 or rel > 0.88) else ARMOR_SHADOW
            elif dist_from_hem <= 2.0:
                if rel < 0.10 or rel > 0.90:
                    col = ARMOR_SHADOW
                elif abs(rel - 0.5) < 0.14 and direction in ("s", "se"):
                    col = ARMOR_TRIM
                else:
                    col = ARMOR_PLATE_BEVEL

            # ----------------------------------------------------------------
            # 3. Layered Lamellar Hip-Tassets (左右靠腿甲片) + Central Apron (靠肚)
            #    Matches the exact dark-iron & gleaming-silver language of the pauldrons!
            # ----------------------------------------------------------------
            elif direction == "s":
                apron_c = 0.50 + fold_bias * 0.09
                apron_half = 0.165
                d_apron = abs(rel - apron_c)

                if abs(d_apron - apron_half) < 0.038:
                    col = ARMOR_CREVICE
                elif d_apron < apron_half:
                    if d_apron > apron_half - 0.042:
                        col = ARMOR_PLATE_BEVEL
                    elif abs(rel - apron_c) < 0.036 and (0.20 < t < 0.76):
                        col = ARMOR_TRIM_HI if (0.28 < t < 0.48) else ARMOR_TRIM
                    elif abs(t - 0.34) < 0.03 or abs(t - 0.62) < 0.03:
                        col = ARMOR_SHADOW
                    else:
                        col = ARMOR_LIGHT if t < 0.62 else ARMOR_MID
                else:
                    in_tasset_tier = t < 0.54
                    is_plate_edge = (abs(t - 0.22) < 0.028) or (abs(t - 0.40) < 0.028) or (abs(t - 0.54) < 0.030)
                    is_plate_glint = (0.23 <= t <= 0.27) or (0.41 <= t <= 0.45)
                    side_pleat = abs(rel - 0.16) < 0.032 or abs(rel - 0.84) < 0.032

                    if is_plate_edge:
                        col = ARMOR_CREVICE
                    elif rel < 0.09 or rel > 0.91:
                        col = ARMOR_SHADOW
                    elif in_tasset_tier and is_plate_glint and (0.16 < rel < 0.84):
                        col = ARMOR_TRIM if (0.20 < rel < 0.29 or 0.71 < rel < 0.80) else ARMOR_PLATE_BEVEL
                    elif side_pleat and t >= 0.54:
                        col = ARMOR_CREVICE
                    elif in_tasset_tier:
                        col = ARMOR_LIGHT if (rel < 0.28 or rel > 0.72) else ARMOR_MID
                    else:
                        lit_side = (rel < apron_c - apron_half and fold_bias <= 0.25) or (rel > apron_c + apron_half and fold_bias >= -0.25)
                        col = ARMOR_LIGHT if (lit_side and 0.16 < rel < 0.84) else ARMOR_MID

            elif direction == "n":
                apron_c = 0.50 + fold_bias * 0.08
                apron_half = 0.18
                d_apron = abs(rel - apron_c)

                if abs(d_apron - apron_half) < 0.036:
                    col = ARMOR_CREVICE
                elif d_apron < apron_half:
                    if abs(t - 0.22) < 0.028 or abs(t - 0.44) < 0.028:
                        col = ARMOR_CREVICE
                    elif d_apron > apron_half - 0.038:
                        col = ARMOR_PLATE_BEVEL
                    else:
                        col = ARMOR_LIGHT if t < 0.52 else ARMOR_MID
                else:
                    in_tasset_tier = t < 0.52
                    is_plate_edge = (abs(t - 0.22) < 0.028) or (abs(t - 0.40) < 0.028) or (abs(t - 0.52) < 0.030)
                    is_plate_glint = (0.23 <= t <= 0.27) or (0.41 <= t <= 0.45)
                    if is_plate_edge:
                        col = ARMOR_CREVICE
                    elif rel < 0.10 or rel > 0.90:
                        col = ARMOR_SHADOW
                    elif in_tasset_tier and is_plate_glint and (0.16 < rel < 0.84):
                        col = ARMOR_PLATE_BEVEL
                    elif (abs(rel - 0.17) < 0.03 or abs(rel - 0.83) < 0.03) and t >= 0.52:
                        col = ARMOR_CREVICE
                    else:
                        col = ARMOR_LIGHT if (in_tasset_tier and 0.16 < rel < 0.84) else ARMOR_MID

            elif direction == "e":
                slit = 0.46 + fold_bias * 0.13
                in_tasset_tier = t < 0.54
                is_plate_edge = (abs(t - 0.22) < 0.028) or (abs(t - 0.40) < 0.028) or (abs(t - 0.54) < 0.030)
                is_plate_glint = (0.23 <= t <= 0.27) or (0.41 <= t <= 0.45)

                if abs(rel - slit) < 0.044:
                    col = ARMOR_CREVICE
                elif is_plate_edge and (0.12 < rel < 0.90):
                    col = ARMOR_CREVICE
                elif rel < 0.14 or rel > 0.92:
                    col = ARMOR_SHADOW
                elif 0.82 < rel <= 0.92:
                    col = ARMOR_TRIM if t < 0.54 else ARMOR_PLATE_BEVEL
                elif in_tasset_tier and is_plate_glint:
                    col = ARMOR_TRIM if rel > slit else ARMOR_PLATE_BEVEL
                elif in_tasset_tier:
                    col = ARMOR_LIGHT if rel > slit else ARMOR_MID
                else:
                    rear_pleat = abs(rel - 0.26) < 0.035
                    front_pleat = abs(rel - 0.68) < 0.032
                    if rear_pleat or front_pleat:
                        col = ARMOR_SHADOW
                    elif rel > slit + 0.05:
                        col = ARMOR_LIGHT
                    elif rel < slit - 0.05 and fold_bias < -0.2:
                        col = ARMOR_LIGHT
                    else:
                        col = ARMOR_MID

            else:  # 'se', 'ne'
                slit_l = 0.34 + fold_bias * 0.11
                slit_r = 0.66 + fold_bias * 0.09
                in_tasset_tier = t < 0.54
                is_plate_edge = (abs(t - 0.22) < 0.028) or (abs(t - 0.40) < 0.028) or (abs(t - 0.54) < 0.030)
                is_plate_glint = (0.23 <= t <= 0.27) or (0.41 <= t <= 0.45)

                if abs(rel - slit_l) < 0.038 or abs(rel - slit_r) < 0.038:
                    col = ARMOR_CREVICE
                elif slit_l < rel < slit_r:
                    c_mid = 0.5 * (slit_l + slit_r)
                    if abs(rel - c_mid) < 0.036 and (0.20 < t < 0.76):
                        col = ARMOR_TRIM_HI if (direction == "se" and 0.28 < t < 0.48) else ARMOR_TRIM
                    elif abs(rel - slit_l) < 0.070 or abs(rel - slit_r) < 0.070:
                        col = ARMOR_PLATE_BEVEL
                    elif is_plate_edge:
                        col = ARMOR_SHADOW
                    else:
                        col = ARMOR_LIGHT if t < 0.60 else ARMOR_MID
                elif is_plate_edge:
                    col = ARMOR_CREVICE
                elif rel < 0.12 or rel > 0.90:
                    col = ARMOR_SHADOW
                elif in_tasset_tier and is_plate_glint:
                    col = ARMOR_TRIM if rel > slit_r else ARMOR_PLATE_BEVEL
                elif in_tasset_tier:
                    col = ARMOR_LIGHT if rel > slit_r else ARMOR_MID
                else:
                    if rel > slit_r + 0.04:
                        col = ARMOR_LIGHT if fold_bias >= -0.25 else ARMOR_MID
                    elif rel < slit_l - 0.04 and fold_bias < 0.2:
                        col = ARMOR_LIGHT if (0.16 < rel < slit_l - 0.06) else ARMOR_MID
                    else:
                        col = ARMOR_MID

            put_px(layer, x, y, col)


def compose_seamless_battle_robe(
    clean_base,
    arm_sword_layer,
    protected_mask,
    direction,
    hem_y,
    bot_xl,
    bot_xr,
    boots,
    body_dy=0.0,
    upper_dx=0.0,
    feather_dx=0.0,
    feather_dy=0.0,
    fold_bias=0.0,
    arch_x=None,
    hem_wave=0.0,
):
    """
    Assemble ONE completely seamless, 2px-outlined Cel-Ink player_sheng frame:
    1. Untouched original upper armor + helmet + dynamic pheasant feathers + waist belt (y <= belt_bot_y)
    2. Compact peeking thick white-soled Beijing Opera boots underneath (1px outline, y=86..90)
    3. Unified 2px-outlined full-length Armored Opera Battle-Robe flowing DIRECTLY from belt_bot_y to hem_y
    4. Protected sword, hilt hand, and hanging armored gauntlets layered cleanly ON TOP!
    """
    belt_cx, belt_xl, belt_xr, belt_bot_y, _, _ = WAIST_SPEC[direction]
    upper_clean = erase_below_waist_belt(clean_base, belt_cx, belt_bot_y, protected_mask)
    upper_clean = animate_pheasant_feathers(upper_clean, feather_dx, feather_dy, feather_cut_y=29)

    out = bytearray(CW * CH * 4)
    udx = int(round(upper_dx))
    udy = int(round(body_dy))

    # 1. Blit untouched original upper armor + waist belt
    for y in range(CH):
        ny = y + udy
        if not (0 <= ny < CH):
            continue
        for x in range(CW):
            if (x, y) in protected_mask:
                continue
            nx = x + udx
            if not (0 <= nx < CW):
                continue
            o = (y * CW + x) * 4
            if upper_clean[o + 3] > 20:
                no = (ny * CW + nx) * 4
                out[no:no + 4] = upper_clean[o:o + 4]

    # 2. Paint compact peeking thick white-soled opera boots tucked solidly under robe hem
    back_view = direction in ("n", "ne")
    for bt in boots:
        if bt is None:
            continue
        boot_layer = bytearray(CW * CH * 4)
        draw_peeking_opera_boot(
            boot_layer,
            bt["x"],
            bt["y"],
            direction,
            is_near=bt.get("near", True),
            heel_up=bt.get("heel_up", False),
            lifted=bt.get("lifted", False),
            back_view=back_view,
        )
        composite_layer(out, add_1px_ink_outline(boot_layer))

    # 3. Paint unified 2px-outlined Armored Opera Battle-Robe flowing DIRECTLY from waist belt!
    robe_layer = bytearray(CW * CH * 4)
    top_y = belt_bot_y + udy + 1
    top_pad_l = 0.4 if direction == "e" else -0.4
    top_pad_r = -0.2 if direction == "e" else 0.4
    draw_unified_opera_battle_robe(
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

    # Preserve untouched waist belt + silver buckle strictly above belt_bot_y + udy!
    belt_guard_y = belt_bot_y + udy
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            if outlined_robe[o + 3] > 20:
                if y <= belt_guard_y and out[o + 3] > 140:
                    continue
                out[o:o + 4] = outlined_robe[o:o + 4]

    # 4. Re-composite protected sword, hilt hand, and hanging armored gauntlets cleanly ON TOP
    for y in range(CH):
        ny = y + udy
        if not (0 <= ny < CH):
            continue
        for x in range(CW):
            nx = x + udx
            if not (0 <= nx < CW):
                continue
            o = (y * CW + x) * 4
            if arm_sword_layer[o + 3] > 20:
                no = (ny * CW + nx) * 4
                if arm_sword_layer[o + 3] >= 240:
                    out[no:no + 4] = arm_sword_layer[o:o + 4]
                else:
                    set_px(
                        out,
                        CW,
                        CH,
                        nx,
                        ny,
                        arm_sword_layer[o],
                        arm_sword_layer[o + 1],
                        arm_sword_layer[o + 2],
                        arm_sword_layer[o + 3],
                    )

    return out


def draw_steel_slash_arc(buf, cx, cy, r, a0, a1, thickness=2.2):
    """Paint a crisp cold-steel silver-white sword crescent slash (strictly Zero-Vermilion)."""
    steps = max(16, int(abs(a1 - a0) * r * 3))
    for s in range(steps + 1):
        t = s / steps
        ang = a0 + (a1 - a0) * t
        tap = math.sin(t * math.pi)
        w = thickness * (0.3 + 0.7 * tap)
        px = cx + math.cos(ang) * r
        py = cy + math.sin(ang) * r
        ir = int(math.ceil(w))
        for oy in range(-ir, ir + 1):
            for ox in range(-ir, ir + 1):
                d = math.hypot(ox, oy)
                if d <= w:
                    col = STEEL_CORE if d <= w * 0.48 else (STEEL_MID if d <= w * 0.8 else STEEL_DARK)
                    set_px(buf, CW, CH, px + ox, py + oy, *col)


def build_sheng_grounded_vertical_attack(clean_base, arm_sword_layer, protected_mask, direction):
    """
    Build a crisp 6-frame grounded martial sword strike for `attack_s` (South downward cleave)
    and `attack_n` (North upward thrust) with the unified full-length armored battle-robe!
    """
    belt_cx, _, _, _, base_hl, base_hr = WAIST_SPEC[direction]
    frames = []
    dips = [0.0, 2.0, 2.5, 1.5, 0.5, 0.0]
    flares = [0.0, 1.6, 2.8, 2.2, 1.0, 0.0]
    boot_spreads = [4.6, 5.8, 6.8, 6.4, 5.2, 4.6]
    feather_dxs = [0.0, -2.0, 3.0, 2.5, 1.0, 0.0]
    feather_dys = [0.0, 1.5, -1.5, -1.0, 0.0, 0.0]
    fold_biases = [0.0, -0.5, 0.7, 0.4, 0.1, 0.0]

    for fi in range(6):
        sp = boot_spreads[fi]
        fl = flares[fi]
        boots = [
            {"x": belt_cx - sp, "y": GROUND_Y, "near": False},
            {"x": belt_cx + sp, "y": GROUND_Y, "near": True},
        ]
        f = compose_seamless_battle_robe(
            clean_base,
            arm_sword_layer,
            protected_mask,
            direction,
            hem_y=83.8,
            bot_xl=belt_cx - (base_hl + fl),
            bot_xr=belt_cx + (base_hr + fl),
            boots=boots,
            body_dy=dips[fi],
            upper_dx=0.0,
            feather_dx=feather_dxs[fi],
            feather_dy=feather_dys[fi],
            fold_bias=fold_biases[fi],
        )
        if direction == "s":
            if fi == 1:
                gx, gy = int(round(belt_cx - 16)), 62
                for d in range(-4, 5):
                    a = 235 if abs(d) <= 1 else (175 if abs(d) <= 2 else 110)
                    col = (244, 249, 255, a) if abs(d) <= 1 else (188, 206, 224, a)
                    set_px(f, CW, CH, gx + d, gy, *col)
                    set_px(f, CW, CH, gx, gy + d, *col)
                for ox, oy in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
                    set_px(f, CW, CH, gx + ox, gy + oy, 214, 228, 242, 165)
                set_px(f, CW, CH, gx, gy, 252, 254, 255, 255)
            elif fi == 2:
                draw_steel_slash_arc(f, belt_cx, 62, 22, math.radians(15), math.radians(155), thickness=2.6)
                draw_steel_slash_arc(f, belt_cx, 64, 17, math.radians(25), math.radians(145), thickness=1.4)
                add_step_dust(f, CW, CH, belt_cx - sp, GROUND_Y, -1.0, (148, 156, 166, 165))
                add_step_dust(f, CW, CH, belt_cx + sp, GROUND_Y, 1.0, (148, 156, 166, 165))
            elif fi == 3:
                draw_steel_slash_arc(f, belt_cx, 64, 23, math.radians(40), math.radians(168), thickness=2.0)
                for dy in range(-12, 13):
                    set_px(f, CW, CH, belt_cx + 4, 74 + dy, 238, 246, 255, 230)
                for dx in range(-7, 8):
                    set_px(f, CW, CH, belt_cx + 4 + dx, 74, 224, 236, 248, 220)
            elif fi == 4:
                for ox, oy in [(-12, 78), (-4, 82), (10, 80), (16, 74)]:
                    set_px(f, CW, CH, belt_cx + ox, oy, 200, 212, 226, 185)
        else:  # 'n'
            if fi == 1:
                gx, gy = int(round(belt_cx + 15)), 60
                for d in range(-4, 5):
                    a = 235 if abs(d) <= 1 else (175 if abs(d) <= 2 else 110)
                    col = (244, 249, 255, a) if abs(d) <= 1 else (188, 206, 224, a)
                    set_px(f, CW, CH, gx + d, gy, *col)
                    set_px(f, CW, CH, gx, gy + d, *col)
                for ox, oy in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
                    set_px(f, CW, CH, gx + ox, gy + oy, 214, 228, 242, 165)
                set_px(f, CW, CH, gx, gy, 252, 254, 255, 255)
            elif fi == 2:
                for dy in range(0, 34):
                    w = 2 if dy < 16 else 1
                    for ox in range(-w, w + 1):
                        col = STEEL_CORE if ox == 0 else STEEL_MID
                        set_px(f, CW, CH, belt_cx + 12 + ox, 48 - dy, *col)
                draw_steel_slash_arc(f, belt_cx, 42, 22, math.radians(-155), math.radians(-20), thickness=2.2)
                add_step_dust(f, CW, CH, belt_cx - sp, GROUND_Y, -1.0, (148, 156, 166, 165))
                add_step_dust(f, CW, CH, belt_cx + sp, GROUND_Y, 1.0, (148, 156, 166, 165))
            elif fi == 3:
                for dy in range(0, 36):
                    set_px(f, CW, CH, belt_cx + 12, 44 - dy, 242, 248, 255, 245)
                    if dy < 24:
                        set_px(f, CW, CH, belt_cx + 11, 44 - dy, 168, 180, 196, 195)
                        set_px(f, CW, CH, belt_cx + 13, 44 - dy, 168, 180, 196, 195)
                for dx in range(-6, 7):
                    set_px(f, CW, CH, belt_cx + 12 + dx, 18, 232, 240, 250, 220)
            elif fi == 4:
                for ox, oy in [(8, 18), (14, 14), (11, 24), (16, 30)]:
                    set_px(f, CW, CH, belt_cx + ox, oy, 200, 212, 226, 180)
        frames.append(f)
    return frames


def draw_outlined_thrust_sword(buf, x0, y0, x1, y1, blade_w=1.8):
    """Draw a crisp 2px-outlined cold-steel Beijing Opera straight longsword thrust (Zero-Vermilion)."""
    dx = x1 - x0
    dy = y1 - y0
    length = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux

    sword_layer = bytearray(CW * CH * 4)
    # Crossguard (护手) near hilt
    for s in range(-4, 5):
        gx = x0 + ux * 1.5 + nx * s
        gy = y0 + uy * 1.5 + ny * s
        col = ARMOR_TRIM if abs(s) <= 2 else ARMOR_MID
        set_px(sword_layer, CW, CH, gx, gy, *col)
        set_px(sword_layer, CW, CH, gx - ux, gy - uy, *ARMOR_SHADOW)

    # Tapering double-edged straight steel blade (龙泉直剑)
    steps = int(length * 2.5)
    for i in range(steps + 1):
        t = i / float(steps)
        px = x0 + dx * t
        py = y0 + dy * t
        half_w = blade_w * (1.0 - 0.72 * (t ** 2.2))
        ir = int(math.ceil(half_w + 0.5))
        for oy in range(-ir, ir + 1):
            for ox in range(-ir, ir + 1):
                # Distance perpendicular to blade spine
                perp = abs(ox * nx + oy * ny)
                if perp <= half_w:
                    if perp <= 0.55 or t > 0.84:
                        col = STEEL_CORE
                    elif perp <= half_w * 0.72:
                        col = STEEL_MID
                    else:
                        col = STEEL_DARK
                    set_px(sword_layer, CW, CH, px + ox, py + oy, *col)

    outlined = add_1px_ink_outline(sword_layer)
    composite_layer(buf, outlined)


def build_sheng_directed_wide_skirt_attack(clean_base, arm_sword_layer, protected_mask, direction):
    """
    Build a cohesive 6-frame grounded wide-war-skirt martial piercing lunge for `e`, `se`, and `ne`.
    Preserves 武生's exact elevated upper armor, pheasant feathers & wide 3-layer armored war-skirt
    across EVERY attack frame (zero crouching skinny legs, zero height collapse, zero edge clipping!).
    """
    belt_cx, _, _, belt_bot_y, base_hl, base_hr = WAIST_SPEC[direction]

    # For active thrust frames (fi=2,3), hide the trailing resting blade so 武生 doesn't hold 2 swords
    # while still keeping any gauntlet pixels tightly beside the waist belt.
    gauntlet_only = bytearray(CW * CH * 4)
    for y in range(max(0, belt_bot_y - 3), min(CH, belt_bot_y + 8)):
        for x in range(CW):
            if abs(x - belt_cx) <= 13:
                o = (y * CW + x) * 4
                if arm_sword_layer[o + 3] > 20:
                    gauntlet_only[o:o + 4] = arm_sword_layer[o:o + 4]

    # 6-frame martial lunge choreography:
    # 0: ready | 1: coil/draw back | 2: explosive lunge thrust | 3: full pierce | 4: recover | 5: guard
    upper_dxs = [-1.0, -4.5, +4.5, +5.5, +2.0, 0.0]
    body_dys  = [ 0.0,  2.0,  2.5,  1.8,  0.8, 0.0]
    rear_dxs  = [-4.8, -8.0, -9.2, -8.5, -6.0, -4.8]
    front_dxs = [+4.8, +4.2, +9.8, +10.2, +6.6, +4.8]
    flare_ls  = [ 0.4,  2.6,  3.6,  3.2,  1.4,  0.4]
    flare_rs  = [ 0.4,  0.8,  3.8,  3.5,  1.4,  0.4]
    f_dxs     = [-0.6, -4.2, -6.8, -5.2, -2.2,  0.0]
    f_dys     = [ 0.0,  1.2, -1.6, -1.0, -0.4,  0.0]
    fold_bs   = [ 0.0, -0.8,  1.1,  0.9,  0.3,  0.0]

    frames = []
    for fi in range(6):
        is_thrust = fi in (2, 3)
        boots = [
            {
                "x": belt_cx + rear_dxs[fi],
                "y": GROUND_Y - (0.6 if is_thrust else 0.0),
                "near": False,
                "heel_up": fi in (1, 2, 3),
                "lifted": False,
            },
            {
                "x": belt_cx + front_dxs[fi],
                "y": GROUND_Y,
                "near": True,
                "heel_up": False,
                "lifted": False,
            },
        ]
        f = compose_seamless_battle_robe(
            clean_base,
            gauntlet_only if is_thrust else arm_sword_layer,
            protected_mask,
            direction,
            hem_y=83.4,
            bot_xl=belt_cx - (base_hl + flare_ls[fi]),
            bot_xr=belt_cx + (base_hr + flare_rs[fi]),
            boots=boots,
            body_dy=body_dys[fi],
            upper_dx=upper_dxs[fi],
            feather_dx=f_dxs[fi],
            feather_dy=f_dys[fi],
            fold_bias=fold_bs[fi],
            arch_x=(belt_cx + front_dxs[fi]) if is_thrust else None,
            hem_wave=(1.0 if is_thrust else (-0.6 if fi == 1 else 0.0)),
        )

        # Crisp cold-steel martial weapon & sword-qi accents strictly within safe canvas margins [5..91]
        if fi == 1:
            # Crisp 4-point cold-steel glint near hilt before lunge (zero Bayer checkerboard disc!)
            gx = belt_cx - 10 if direction != "ne" else belt_cx + 10
            gy = 57
            for ox in range(-3, 4):
                set_px(f, CW, CH, gx + ox, gy, 224, 238, 250, 220 if abs(ox) <= 1 else 150)
            for oy in range(-3, 4):
                set_px(f, CW, CH, gx, gy + oy, 224, 238, 250, 220 if abs(oy) <= 1 else 150)
            set_px(f, CW, CH, gx, gy, 250, 253, 255, 255)
        elif fi in (2, 3):
            ext = 0.0 if fi == 2 else 3.0
            if direction == "e":
                sx0, sy0 = belt_cx + 10.0, 54.0
                sx1, sy1 = min(90.0, belt_cx + 36.0 + ext), 52.0
                draw_outlined_thrust_sword(f, sx0, sy0, sx1, sy1, blade_w=1.85)
                if fi == 2:
                    draw_steel_slash_arc(f, belt_cx + 18, 53, 20, math.radians(-58), math.radians(52), thickness=2.1)
                    add_step_dust(f, CW, CH, belt_cx + rear_dxs[fi], GROUND_Y, -1.0, (148, 156, 166, 175))
                else:
                    draw_steel_slash_arc(f, belt_cx + 22, 52, 18, math.radians(-42), math.radians(38), thickness=1.5)
                    # Crisp piercing cross-glint at blade tip
                    for d_ox in range(-6, 7):
                        set_px(f, CW, CH, sx1 - 1 + d_ox, sy1, 236, 246, 255, 235)
                    for d_oy in range(-5, 6):
                        set_px(f, CW, CH, sx1 - 1, sy1 + d_oy, 236, 246, 255, 235)
            elif direction == "se":
                sx0, sy0 = belt_cx + 9.0, 56.0
                sx1, sy1 = min(89.0, belt_cx + 34.0 + ext), min(82.0, 73.0 + ext * 0.6)
                draw_outlined_thrust_sword(f, sx0, sy0, sx1, sy1, blade_w=1.85)
                if fi == 2:
                    draw_steel_slash_arc(f, belt_cx + 16, 61, 20, math.radians(-22), math.radians(82), thickness=2.1)
                    add_step_dust(f, CW, CH, belt_cx + rear_dxs[fi], GROUND_Y, -1.0, (148, 156, 166, 175))
                else:
                    draw_steel_slash_arc(f, belt_cx + 20, 64, 18, math.radians(-8), math.radians(70), thickness=1.5)
                    for d_ox in range(-5, 6):
                        set_px(f, CW, CH, sx1 - 1 + d_ox, sy1, 236, 246, 255, 235)
                    for d_oy in range(-5, 6):
                        set_px(f, CW, CH, sx1 - 1, sy1 + d_oy, 236, 246, 255, 235)
            else:  # 'ne'
                sx0, sy0 = belt_cx + 9.0, 51.0
                sx1, sy1 = min(89.0, belt_cx + 35.0 + ext), max(16.0, 32.0 - ext * 0.6)
                draw_outlined_thrust_sword(f, sx0, sy0, sx1, sy1, blade_w=1.85)
                if fi == 2:
                    draw_steel_slash_arc(f, belt_cx + 16, 46, 20, math.radians(-92), math.radians(12), thickness=2.1)
                    add_step_dust(f, CW, CH, belt_cx + rear_dxs[fi], GROUND_Y, -1.0, (148, 156, 166, 175))
                else:
                    draw_steel_slash_arc(f, belt_cx + 20, 42, 18, math.radians(-78), math.radians(-2), thickness=1.5)
                    for d_ox in range(-5, 6):
                        set_px(f, CW, CH, sx1 - 1 + d_ox, sy1, 236, 246, 255, 235)
                    for d_oy in range(-5, 6):
                        set_px(f, CW, CH, sx1 - 1, sy1 + d_oy, 236, 246, 255, 235)
        elif fi == 4:
            # Subtle cold-steel dissipating flecks
            fx_base = belt_cx + 22
            fy_base = 52 if direction == "e" else (64 if direction == "se" else 40)
            for ox, oy in [(0, -4), (6, 2), (12, -2), (4, 6)]:
                set_px(f, CW, CH, fx_base + ox, fy_base + oy, 206, 218, 232, 185)

        frames.append(f)
    return frames


def build_sheng_death(idle0, direction):
    """Cohesive 3-frame Ink-Mist dissolution death from the unified battle-robe 武生 pose."""
    minx, miny, maxx, maxy, cx, cy = get_bbox(idle0, CW, CH)
    tilt = 1.0 if direction in ("e", "se", "ne") else -1.0

    f0 = bytearray(CW * CH * 4)
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            a = idle0[o + 3]
            if a < 40:
                continue
            t = max(0.0, min(1.0, (GROUND_Y - y) / max(1.0, GROUND_Y - miny)))
            nx = int(round(x - tilt * t * 2.4))
            ny = int(round(y + 2.2 + t * 1.0))
            if 0 <= nx < CW and 0 <= ny < CH:
                r, g, b = int(idle0[o] * 0.84), int(idle0[o + 1] * 0.86), int(idle0[o + 2] * 0.90)
                no = (ny * CW + nx) * 4
                f0[no:no + 4] = bytes((r, g, b, a))

    f1 = bytearray(CW * CH * 4)
    for y in range(CH):
        for x in range(CW):
            o = (y * CW + x) * 4
            a = f0[o + 3]
            if a < 40:
                continue
            if BAYER4[y & 3][x & 3] < 7:
                dx = int(round(((x - cx) * 0.15) - tilt * 2.8))
                dy = int(round(2.5 - (y - miny) * 0.03))
                nx, ny = x + dx, y + dy
                if 0 <= nx < CW and 0 <= ny < CH:
                    no = (ny * CW + nx) * 4
                    f1[no:no + 4] = bytes((int(f0[o] * 0.78), int(f0[o + 1] * 0.80), int(f0[o + 2] * 0.86), 190))

    f2 = bytearray(CW * CH * 4)
    for ox, oy in [(-10, -14), (-3, -20), (5, -16), (-6, -8), (2, -10), (9, -6), (-1, -4)]:
        set_px(f2, CW, CH, cx + ox, GROUND_Y + oy, 224, 232, 242, 225)
        set_px(f2, CW, CH, cx + ox + 1, GROUND_Y + oy - 1, 152, 164, 178, 175)
    for ox in range(-10, 11, 2):
        set_px(f2, CW, CH, cx + ox, GROUND_Y, 44, 50, 60, 130)

    return [f0, f1, f2]


def update_json_pivots(data, rgba, sw):
    """Compute exact per-frame spine/foot pivot_x & pivot_y so turning & movement never drift."""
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


def redesign_player_sheng():
    orig_json_path = ".playwright-cli/orig_sheng/player_sheng_cel.json"
    orig_png_path = ".playwright-cli/orig_sheng/player_sheng_cel.png"
    out_json_path = "assets/sprites/player_sheng_cel.json"
    out_png_path = "assets/sprites/player_sheng_cel.png"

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

    raw_idle_n_ref = clean_speckles(get_orig_tag("idle_n")[0], CW, CH, min_comp_size=10)

    for d in canonical_dirs:
        raw_idle0 = clean_speckles(get_orig_tag(f"idle_{d}")[0], CW, CH, min_comp_size=10)
        if d == "ne":
            raw_idle0 = clean_ne_phantom_flags(raw_idle0, idle_n_ref=raw_idle_n_ref)
        # Elevate upper armor & waist belt by -6px so lower battle-robe spans 24px (heroic 1.7:1 ratio!)
        raw_idle0 = elevate_sheng_upper_body(raw_idle0, elevate_y=ELEVATE_Y, crown_y=24)

        belt_cx, belt_xl, belt_xr, belt_bot_y, base_hl, base_hr = WAIST_SPEC[d]
        arm_sword_layer, protected_mask = extract_sword_and_arms_below_waist(
            raw_idle0, d, belt_xl, belt_xr, belt_bot_y
        )
        side_sign = 1.0 if d in ("e", "se", "ne") else 0.0

        # ====================================================================
        # 1. IDLE (4f): Tall, heroic full-length Armored Opera Battle-Robe (y=60 -> y=83.5, 2px outline to y=85.5)
        #    ONLY plump thick white-soled opera martial boots peek cleanly underneath (y=86..90)!
        # ====================================================================
        if d in ("s", "n"):
            idle_boots = [
                {"x": belt_cx - 4.6, "y": GROUND_Y, "near": False},
                {"x": belt_cx + 4.6, "y": GROUND_Y, "near": True},
            ]
        elif d == "e":
            idle_boots = [
                {"x": belt_cx - 2.2, "y": GROUND_Y, "near": False},
                {"x": belt_cx + 2.6, "y": GROUND_Y, "near": True},
            ]
        else:  # se, ne
            idle_boots = [
                {"x": belt_cx - 3.6, "y": GROUND_Y - 0.5, "near": False},
                {"x": belt_cx + 3.4, "y": GROUND_Y, "near": True},
            ]

        breath_dys = [0.0, -1.0, -1.0, 0.0]
        feather_sways = [0.0, 1.2, 0.4, -1.0]
        idle_frames = []
        for fi in range(4):
            f = compose_seamless_battle_robe(
                raw_idle0,
                arm_sword_layer,
                protected_mask,
                d,
                hem_y=83.5,
                bot_xl=belt_cx - base_hl,
                bot_xr=belt_cx + base_hr,
                boots=idle_boots,
                body_dy=breath_dys[fi],
                upper_dx=0.0,
                feather_dx=feather_sways[fi],
                feather_dy=-breath_dys[fi] * 0.5,
                fold_bias=0.0,
            )
            if fi in (1, 2):
                gx = (belt_cx - 24 - fi * 3) if d in ("s", "se", "e") else (belt_cx + 24 + fi * 3)
                gy = 72 + fi * 2
                set_px(f, CW, CH, gx, gy, 240, 246, 255, 225)
            idle_frames.append(f)

        put_out_tag(f"idle_{d}", idle_frames)
        clean_idle_by_dir[d] = idle_frames[0]

        # ====================================================================
        # 2. MOVE (8f): Flowing waist-to-ankle Armored Opera Battle-Robe + crisp alternating
        #    peeking thick white-soled opera boots (ZERO exposed skinny legs, ZERO waist split!)
        #    f0..f3 = Left/Near step forward; f4..f7 = Right/Far step forward
        # ====================================================================
        walk_bobs = [0.0, 0.0, -1.5, -1.0, 0.0, 0.0, -1.5, -1.0]
        move_frames = []
        for fi in range(8):
            bob = walk_bobs[fi]
            phase = fi * (math.pi / 4.0)
            sway_x = math.sin(phase) * (0.65 if d in ("s", "n") else 0.45)
            f_dx = -math.sin(phase) * 2.2 - side_sign * 1.2
            f_dy = -bob * 0.65

            if d == "s":
                l_y_tbl = [90.0, 90.0, 89.2, 87.8, 87.2, 87.8, 89.0, 89.6]
                r_y_tbl = [87.2, 87.8, 89.0, 89.6, 90.0, 90.0, 89.2, 87.8]
                ly, ry = l_y_tbl[fi], r_y_tbl[fi]
                if fi < 4:
                    boots = [
                        {"x": belt_cx + 4.8, "y": ry, "near": False, "lifted": ry <= 88.2} if ry >= 87.5 else None,
                        {"x": belt_cx - 4.8, "y": ly, "near": True, "lifted": ly <= 88.2},
                    ]
                    arch_x = belt_cx - 4.8 if fi in (0, 1) else None
                    bot_xl = belt_cx - (base_hl + (1.4 if fi in (0, 1) else 0.4))
                    bot_xr = belt_cx + (base_hr - 0.5)
                    fb = -0.85 if fi in (0, 1) else -0.35
                    hw = -0.7
                else:
                    boots = [
                        {"x": belt_cx - 4.8, "y": ly, "near": False, "lifted": ly <= 88.2} if ly >= 87.5 else None,
                        {"x": belt_cx + 4.8, "y": ry, "near": True, "lifted": ry <= 88.2},
                    ]
                    arch_x = belt_cx + 4.8 if fi in (4, 5) else None
                    bot_xl = belt_cx - (base_hl - 0.5)
                    bot_xr = belt_cx + (base_hr + (1.4 if fi in (4, 5) else 0.4))
                    fb = 0.85 if fi in (4, 5) else 0.35
                    hw = 0.7

            elif d == "n":
                l_y_tbl = [90.0, 90.0, 89.5, 88.0, 87.0, 87.5, 88.8, 89.6]
                r_y_tbl = [87.0, 87.5, 88.8, 89.6, 90.0, 90.0, 89.5, 88.0]
                ly, ry = l_y_tbl[fi], r_y_tbl[fi]
                if fi < 4:
                    boots = [
                        {"x": belt_cx - 4.8, "y": ly, "near": False, "lifted": False},
                        {"x": belt_cx + 4.8, "y": ry, "near": True, "lifted": ry <= 88.5},
                    ]
                    arch_x = belt_cx + 4.8 if fi in (0, 1) else None
                    bot_xl = belt_cx - (base_hl + 0.9)
                    bot_xr = belt_cx + (base_hr - 0.4)
                    fb = -0.75 if fi in (0, 1) else -0.3
                    hw = -0.6
                else:
                    boots = [
                        {"x": belt_cx + 4.8, "y": ry, "near": False, "lifted": False},
                        {"x": belt_cx - 4.8, "y": ly, "near": True, "lifted": ly <= 88.5},
                    ]
                    arch_x = belt_cx - 4.8 if fi in (4, 5) else None
                    bot_xl = belt_cx - (base_hl - 0.4)
                    bot_xr = belt_cx + (base_hr + 0.9)
                    fb = 0.75 if fi in (4, 5) else 0.3
                    hw = 0.6

            elif d == "e":
                # Pure side profile: wide sweeping armored war-skirt flaring over bold alternating opera boots!
                near_dx = [+8.2, +4.4, +0.2, -3.8, -7.4, -3.8, +0.2, +4.6][fi]
                near_y  = [90.0, 90.0, 90.0, 89.4, 88.6, 87.6, 87.6, 89.2][fi]
                far_dx  = [-7.4, -3.8, +0.2, +4.6, +8.2, +4.4, +0.2, -3.8][fi]
                far_y   = [88.6, 87.6, 87.6, 89.2, 90.0, 90.0, 90.0, 89.4][fi]
                n_vis = not (fi == 6)
                f_vis = not (fi == 2)
                boots = [
                    {
                        "x": belt_cx + far_dx,
                        "y": far_y,
                        "near": False,
                        "heel_up": far_dx <= -3.0,
                        "lifted": far_y <= 88.2,
                    } if f_vis else None,
                    {
                        "x": belt_cx + near_dx,
                        "y": near_y,
                        "near": True,
                        "heel_up": near_dx <= -3.0,
                        "lifted": near_y <= 88.2,
                    } if n_vis else None,
                ]
                lead_dx = max(near_dx if n_vis else -9, far_dx if f_vis else -9)
                trail_dx = min(near_dx if n_vis else 9, far_dx if f_vis else 9)
                stride_flare = max(0.0, (lead_dx - trail_dx) * 0.18)
                # 1-frame secondary cloth inertia lag: trailing skirt swells backward on contact+pass!
                lag_back = 1.6 if fi in (1, 2, 5, 6) else 0.5
                bot_xl = belt_cx - (base_hl + stride_flare * 0.90 + lag_back)
                bot_xr = belt_cx + (base_hr + stride_flare * 0.85)
                arch_x = belt_cx + lead_dx if lead_dx >= 3.5 else None
                fb = 0.85 if fi in (0, 1, 7) else (-0.85 if fi in (3, 4, 5) else 0.0)
                hw = 0.8 if fi in (0, 1) else (-0.8 if fi in (4, 5) else 0.0)

            else:  # se, ne (45° diagonal 3/4 view — locked facing, ZERO morphing!)
                near_dx = [+6.4, +3.4, +0.0, -3.2, -5.8, -3.0, +0.0, +3.6][fi]
                near_y  = [90.0, 90.0, 89.5, 88.6, 87.6, 87.4, 88.2, 89.2][fi]
                far_dx  = [-5.8, -3.0, +0.0, +3.6, +6.4, +3.4, +0.0, -3.2][fi]
                far_y   = [87.6, 87.4, 88.2, 89.2, 90.0, 90.0, 89.5, 88.6][fi]
                n_vis = not (fi == 6)
                f_vis = not (fi == 2)
                boots = [
                    {
                        "x": belt_cx + far_dx,
                        "y": far_y,
                        "near": False,
                        "heel_up": far_dx <= -2.8,
                        "lifted": far_y <= 88.2,
                    } if f_vis else None,
                    {
                        "x": belt_cx + near_dx,
                        "y": near_y,
                        "near": True,
                        "heel_up": near_dx <= -2.8,
                        "lifted": near_y <= 88.2,
                    } if n_vis else None,
                ]
                lead_dx = max(near_dx if n_vis else -9, far_dx if f_vis else -9)
                trail_dx = min(near_dx if n_vis else 9, far_dx if f_vis else 9)
                stride_flare = max(0.0, (lead_dx - trail_dx) * 0.16)
                lag_back = 1.2 if fi in (1, 2, 5, 6) else 0.4
                bot_xl = belt_cx - (base_hl + stride_flare * 0.82 + lag_back)
                bot_xr = belt_cx + (base_hr + stride_flare * 0.85)
                arch_x = belt_cx + lead_dx if lead_dx >= 3.0 else None
                fb = 0.8 if fi in (0, 1, 7) else (-0.8 if fi in (3, 4, 5) else 0.0)
                hw = 0.7 if fi in (0, 1) else (-0.7 if fi in (4, 5) else 0.0)

            f = compose_seamless_battle_robe(
                raw_idle0,
                arm_sword_layer,
                protected_mask,
                d,
                hem_y=83.0,
                bot_xl=bot_xl,
                bot_xr=bot_xr,
                boots=boots,
                body_dy=bob,
                upper_dx=sway_x,
                feather_dx=f_dx,
                feather_dy=f_dy,
                fold_bias=fb,
                arch_x=arch_x,
                hem_wave=hw,
            )
            if fi in (0, 4):
                dust_side = side_sign if side_sign else (-1.0 if fi == 0 else 1.0)
                add_step_dust(f, CW, CH, belt_cx, GROUND_Y, dust_side, (142, 150, 160, 165))
            move_frames.append(f)

        put_out_tag(f"move_{d}", move_frames)

        # ====================================================================
        # 3. ATTACK (6f): Cohesive grounded wide-war-skirt martial strikes across ALL directions!
        # ====================================================================
        if d in ("s", "n"):
            atk_frames = build_sheng_grounded_vertical_attack(raw_idle0, arm_sword_layer, protected_mask, d)
        else:
            atk_frames = build_sheng_directed_wide_skirt_attack(raw_idle0, arm_sword_layer, protected_mask, d)
        put_out_tag(f"attack_{d}", atk_frames)

        # ====================================================================
        # 4. HIT (2f) & 5. DEATH (3f): Clean silhouette stagger (NO legacy '+' cross!)
        # ====================================================================
        def shift_cell(cell, dx, dy):
            out = bytearray(CW * CH * 4)
            for y in range(CH):
                ny = y + dy
                if 0 <= ny < CH:
                    row_src = y * CW * 4
                    row_dst = ny * CW * 4
                    for x in range(CW):
                        nx = x + dx
                        if 0 <= nx < CW:
                            si = row_src + x * 4
                            if cell[si + 3]:
                                di = row_dst + nx * 4
                                out[di:di + 4] = cell[si:si + 4]
            return out

        kick_dx = -3.0 if d in ("e", "se", "ne") else 0.0
        kick_dy = -1.5 if d == "s" else (1.5 if d == "n" else -1.0)
        h0 = shift_cell(idle_frames[0], int(round(kick_dx)), int(round(kick_dy)))
        for pi in range(0, CW * CH * 4, 4):
            if h0[pi + 3] > 40:
                h0[pi] = min(250, int(h0[pi] * 0.58 + 245 * 0.42))
                h0[pi + 1] = min(248, int(h0[pi + 1] * 0.58 + 242 * 0.42))
                h0[pi + 2] = min(240, int(h0[pi + 2] * 0.58 + 230 * 0.42))
        h1 = shift_cell(idle_frames[0], int(round(kick_dx * 0.5)), 1)
        put_out_tag(f"hit_{d}", [h0, h1])

        death_frames = build_sheng_death(idle_frames[0], d)
        put_out_tag(f"death_{d}", death_frames)

    # Gently pull any pheasant-feather/blade pixel touching border [0 or 95] inward by 1px so clip=0!
    def clamp_margin_1(cell):
        minx, miny, maxx, maxy, _, _ = get_bbox(cell, CW, CH)
        if maxy < miny:
            return cell
        sx = (1 - minx) if minx < 1 else ((CW - 2 - maxx) if maxx > CW - 2 else 0)
        sy = (1 - miny) if miny < 1 else ((CH - 2 - maxy) if maxy > CH - 2 else 0)
        if sx == 0 and sy == 0:
            return cell
        out = bytearray(CW * CH * 4)
        for y in range(CH):
            ny = y + sy
            if 0 <= ny < CH:
                for x in range(CW):
                    nx = x + sx
                    if 0 <= nx < CW:
                        si = (y * CW + x) * 4
                        if cell[si + 3]:
                            di = (ny * CW + nx) * 4
                            out[di:di + 4] = cell[si:si + 4]
        return out

    for d in ("s", "se", "e", "ne", "n"):
        for act in ("idle", "move", "attack", "hit", "death"):
            t = tags[f"{act}_{d}"]
            frs = [
                clamp_margin_1(crop_cell(out_rgba, sw, int(data["frames"][i]["frame"]["x"]), int(data["frames"][i]["frame"]["y"]), CW, CH))
                for i in range(int(t["from"]), int(t["to"]) + 1)
            ]
            put_out_tag(f"{act}_{d}", frs)
        clean_idle_by_dir[d] = clamp_margin_1(clean_idle_by_dir[d])

    # Exact horizontal mirrors for w, sw, nw across ALL actions (idle, move, attack, hit, death)
    for src_d, dst_d in (("e", "w"), ("se", "sw"), ("ne", "nw")):
        for act in ("idle", "move", "attack", "hit", "death"):
            t = tags[f"{act}_{src_d}"]
            src_frs = [
                crop_cell(out_rgba, sw, int(data["frames"][i]["frame"]["x"]), int(data["frames"][i]["frame"]["y"]), CW, CH)
                for i in range(int(t["from"]), int(t["to"]) + 1)
            ]
            put_out_tag(f"{act}_{dst_d}", [flip_h(fr, CW, CH) for fr in src_frs])
        clean_idle_by_dir[dst_d] = flip_h(clean_idle_by_dir[src_d], CW, CH)

    # 6. FLIP (6f x 8 dirs): Clean 360° sword spin with exact E<->W / SE<->SW / NE<->NW mirror & 0 clipping!
    for d in ("s", "se", "e", "ne", "n"):
        flip_frames = [clamp_margin_1(fr) for fr in build_hero_flip("player_sheng", clean_idle_by_dir, CW, CH, d)]
        put_out_tag(f"flip_{d}", flip_frames)
    for src_d, dst_d in (("e", "w"), ("se", "sw"), ("ne", "nw")):
        t = tags[f"flip_{src_d}"]
        src_frs = [
            crop_cell(out_rgba, sw, int(data["frames"][i]["frame"]["x"]), int(data["frames"][i]["frame"]["y"]), CW, CH)
            for i in range(int(t["from"]), int(t["to"]) + 1)
        ]
        put_out_tag(f"flip_{dst_d}", [flip_h(fr, CW, CH) for fr in src_frs])

    # Normalize all frameTag indices to strict integers (never floats like 12.0)
    for t in data["meta"]["frameTags"]:
        t["from"] = int(round(t["from"]))
        t["to"] = int(round(t["to"]))
    update_json_pivots(data, out_rgba, sw)
    write_png_rgba(out_png_path, sw, sh, out_rgba)
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"[OK] Redesigned all 232 frames of {out_png_path} & {out_json_path} with unified Armored Opera Battle-Robe!")


if __name__ == "__main__":
    redesign_player_sheng()
