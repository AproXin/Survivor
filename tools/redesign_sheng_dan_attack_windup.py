#!/usr/bin/env python3
"""
Redesigns & upgrades the 6-frame attack animations (all 8 directions) of
武生 (player_sheng) and 青衣旦 (player_dan) to feature unmistakable, authentic
Peking Opera arm-raise windup (抬手起势), VFX-aligned peak strike extension,
and fluid recovery poses — strictly Zero-Vermilion and 100% grounded.

Pure Python stdlib (zero external dependencies).
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any

from audit_action_sequences import MANIFEST_PATH, SPRITES_DIR, analyze_cell, read_png_rgba
from fix_action_sequences import blit_cell, extract_cell, write_png_rgba

CW = 96
CH = 96

# --- Strictly Zero-Vermilion Ink-Night Palettes ---
INK = (10, 13, 18, 255)
INK_SOFT = (18, 22, 30, 255)

# 武生 Cold-Steel Armor & Blade Palette
SHENG_ARMOR_DARK = (26, 31, 40, 255)
SHENG_ARMOR_MID = (58, 66, 78, 255)
SHENG_ARMOR_LIGHT = (106, 116, 132, 255)
SHENG_STEEL_SHADOW = (130, 142, 158, 255)
SHENG_STEEL_MID = (188, 200, 214, 255)
SHENG_STEEL_BRIGHT = (242, 248, 255, 255)
SHENG_GUARD_GOLD = (212, 198, 158, 255)
SHENG_GUARD_DARK = (128, 114, 82, 255)

# 青衣旦 Celadon-Jade & Pearlescent Ivory Water-Sleeve Palette
DAN_JADE_DEEP = (24, 58, 66, 255)
DAN_JADE_MID = (52, 102, 106, 255)
DAN_JADE_LIGHT = (112, 174, 164, 255)
DAN_SILK_SHADOW = (164, 202, 194, 255)
DAN_SILK_MID = (216, 236, 230, 255)
DAN_SILK_BRIGHT = (246, 251, 248, 255)
DAN_HAND_SKIN = (232, 214, 204, 255)
DAN_HAND_SHADOW = (188, 166, 156, 255)


def set_px(buf: bytearray, x: int, y: int, col: tuple[int, int, int, int]) -> None:
    if 0 <= x < CW and 0 <= y < CH:
        o = (y * CW + x) * 4
        a = col[3]
        if a >= 250 or buf[o + 3] < 10:
            buf[o : o + 4] = bytes(col)
        else:
            af = a / 255.0
            buf[o] = int(col[0] * af + buf[o] * (1.0 - af))
            buf[o + 1] = int(col[1] * af + buf[o + 1] * (1.0 - af))
            buf[o + 2] = int(col[2] * af + buf[o + 2] * (1.0 - af))
            buf[o + 3] = min(255, int(a + buf[o + 3] * (1.0 - af)))


def draw_disc(buf: bytearray, cx: float, cy: float, r: float, col: tuple[int, int, int, int]) -> None:
    ir = int(math.ceil(r + 0.5))
    icx, icy = int(round(cx)), int(round(cy))
    r2 = r * r
    for dy in range(-ir, ir + 1):
        for dx in range(-ir, ir + 1):
            px, py = icx + dx, icy + dy
            if (px - cx) ** 2 + (py - cy) ** 2 <= r2:
                set_px(buf, px, py, col)


def draw_capsule(
    buf: bytearray,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    r0: float,
    r1: float,
    col: tuple[int, int, int, int],
) -> None:
    dist = max(1.0, math.hypot(x1 - x0, y1 - y0))
    steps = max(4, int(dist * 2.2))
    for i in range(steps + 1):
        u = i / steps
        x = x0 + (x1 - x0) * u
        y = y0 + (y1 - y0) * u
        r = r0 + (r1 - r0) * u
        draw_disc(buf, x, y, r, col)


def add_1px_ink_outline(layer: bytearray, outline_col: tuple[int, int, int, int] = INK) -> bytearray:
    out = bytearray(layer)
    for y in range(1, CH - 1):
        for x in range(1, CW - 1):
            o = (y * CW + x) * 4
            if layer[o + 3] > 20:
                continue
            # 4-connected ink border
            if (
                layer[((y - 1) * CW + x) * 4 + 3] > 120
                or layer[((y + 1) * CW + x) * 4 + 3] > 120
                or layer[(y * CW + (x - 1)) * 4 + 3] > 120
                or layer[(y * CW + (x + 1)) * 4 + 3] > 120
            ):
                out[o : o + 4] = bytes(outline_col)
    return out


def composite_over(dst: bytearray, src: bytearray) -> None:
    for i in range(0, CW * CH * 4, 4):
        sa = src[i + 3]
        if sa == 0:
            continue
        if sa >= 250 or dst[i + 3] == 0:
            dst[i : i + 4] = src[i : i + 4]
        else:
            af = sa / 255.0
            dst[i] = int(src[i] * af + dst[i] * (1.0 - af))
            dst[i + 1] = int(src[i + 1] * af + dst[i + 1] * (1.0 - af))
            dst[i + 2] = int(src[i + 2] * af + dst[i + 2] * (1.0 - af))
            dst[i + 3] = min(255, int(sa + dst[i + 3] * (1.0 - af)))


def flip_h(buf: bytearray) -> bytearray:
    out = bytearray(CW * CH * 4)
    for y in range(CH):
        for x in range(CW):
            so = (y * CW + x) * 4
            do = (y * CW + (CW - 1 - x)) * 4
            out[do : do + 4] = buf[so : so + 4]
    return out


def deform_grounded_body(
    src: bytearray,
    foot_y: float,
    upper_dx: float,
    body_dy: float,
    lean_shear: float,
    head_follow_dx: float = 0.0,
) -> bytearray:
    """
    Smoothly shifts/leans the upper body while keeping boots firmly planted at foot_y
    (zero vertical stretching or foot-detachment).
    """
    out = bytearray(CW * CH * 4)
    # Inverse-mapped nearest-pixel sampling for crisp zero-hole pixel art
    for ny in range(CH):
        # Smooth height weight t: 0 at feet -> 1 at shoulders/head
        t = max(0.0, min(1.0, (foot_y - ny) / max(1.0, foot_y - 26.0)))
        t_smooth = t * t * (3.0 - 2.0 * t)
        head_t = max(0.0, min(1.0, (44.0 - ny) / 26.0))
        dx = upper_dx * t_smooth + lean_shear * t + head_follow_dx * head_t
        dy = body_dy * t_smooth
        sy = int(round(ny - dy))
        if not (0 <= sy < CH):
            continue
        for nx in range(CW):
            sx = int(round(nx - dx))
            if 0 <= sx < CW:
                so = (sy * CW + sx) * 4
                if src[so + 3] > 20:
                    do = (ny * CW + nx) * 4
                    out[do : do + 4] = src[so : so + 4]
    return out


def draw_crisp_star_glint(
    buf: bytearray,
    cx: float,
    cy: float,
    arm_len: int,
    core_col: tuple[int, int, int, int],
    edge_col: tuple[int, int, int, int],
) -> None:
    icx, icy = int(round(cx)), int(round(cy))
    for d in range(-arm_len, arm_len + 1):
        fade = max(90, int(255 * (1.0 - abs(d) / (arm_len + 1.2))))
        c = core_col if abs(d) <= 1 else (edge_col[0], edge_col[1], edge_col[2], fade)
        set_px(buf, icx + d, icy, c)
        set_px(buf, icx, icy + d, c)
    for d in (-2, -1, 1, 2):
        c2 = (edge_col[0], edge_col[1], edge_col[2], 170)
        set_px(buf, icx + d, icy + d, c2)
        set_px(buf, icx + d, icy - d, c2)
    set_px(buf, icx, icy, core_col)


def draw_bezier_ribbon(
    layer: bytearray,
    pts: list[tuple[float, float]],
    widths: list[float],
    col_outer: tuple[int, int, int, int],
    col_mid: tuple[int, int, int, int],
    col_inner: tuple[int, int, int, int],
) -> None:
    """Draws a smooth, multi-toned Cel-Ink water-sleeve ribbon along Catmull/polyline points."""
    if len(pts) < 2:
        return
    # Densify polyline smoothly
    dense_pts: list[tuple[float, float, float]] = []
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        w0, w1 = widths[i], widths[i + 1]
        seg_steps = max(4, int(math.hypot(x1 - x0, y1 - y0) * 2.0))
        for s in range(seg_steps):
            u = s / seg_steps
            dense_pts.append((x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, w0 + (w1 - w0) * u))
    dense_pts.append((pts[-1][0], pts[-1][1], widths[-1]))

    # Layer 1: Celadon shadow base
    for x, y, w in dense_pts:
        draw_disc(layer, x, y + 0.6, max(1.0, w), col_outer)
    # Layer 2: Pearlescent silk body
    for x, y, w in dense_pts:
        draw_disc(layer, x, y, max(0.8, w * 0.78), col_mid)
    # Layer 3: Moonlit top silk ridge
    for x, y, w in dense_pts:
        draw_disc(layer, x, y - max(0.4, w * 0.22), max(0.6, w * 0.44), col_inner)


# ============================================================================
# Part 1: 武生 (player_sheng) 8-Direction Attack Windup & Thrust Redesign
# ============================================================================

def remove_sheng_resting_sword(buf: bytearray, direction: str, torso_cx: float) -> bytearray:
    """
    Cleanly removes 武生's resting back-hip sword from idle frames so he never holds
    two swords when raising his blade into Peking Opera draw-guard & lunge thrust!
    """
    out = bytearray(buf)
    for y in range(48, 88):
        for x in range(CW):
            # Resting blade protrudes on left side for e/se/s, right-back for ne/n
            is_blade_zone = False
            if direction in ("e", "se", "s"):
                if x < torso_cx - 12 and y >= 54:
                    is_blade_zone = True
                elif x < torso_cx - 9 and y >= 62 and (torso_cx - x) + (y - 60) * 0.5 > 13:
                    is_blade_zone = True
            elif direction in ("ne", "n"):
                if x > torso_cx + 12 and y >= 50:
                    is_blade_zone = True
                elif x > torso_cx + 10 and y >= 58:
                    is_blade_zone = True
            if is_blade_zone:
                o = (y * CW + x) * 4
                if out[o + 3] > 10:
                    # Only clear metallic blade/hilt/outline pixels outside the robe silhouette
                    # (robe & feathers stay completely untouched!)
                    out[o : o + 4] = b"\x00\x00\x00\x00"
    return out


def draw_sheng_arm_and_sword(
    buf: bytearray,
    shoulder: tuple[float, float],
    elbow: tuple[float, float],
    hand: tuple[float, float],
    tip: tuple[float, float],
    blade_w: float = 2.0,
    draw_behind_body: bool = False,
    hilt_glint: bool = False,
    tip_glint: bool = False,
    draw_rear_arm: tuple[tuple[float, float], tuple[float, float]] | None = None,
) -> None:
    """
    Renders 武生's articulated armored arm (pauldron -> upper arm -> forearm gauntlet ->
    crossguard hilt -> tapered cold-steel jian blade) with crisp 1px dark Cel-Ink outline.
    """
    layer = bytearray(CW * CH * 4)

    # Optional counterbalance rear martial arm
    if draw_rear_arm is not None:
        rs, rh = draw_rear_arm
        draw_capsule(layer, rs[0], rs[1], rh[0], rh[1], 2.4, 2.0, SHENG_ARMOR_DARK)
        draw_capsule(layer, rs[0], rs[1] - 0.5, rh[0], rh[1] - 0.5, 1.4, 1.2, SHENG_ARMOR_MID)
        draw_disc(layer, rh[0], rh[1], 2.1, SHENG_ARMOR_LIGHT)

    # Blade vector & perpendicular
    hx, hy = hand
    tx, ty = tip
    dx, dy = tx - hx, ty - hy
    blen = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / blen, dy / blen
    px, py = -uy, ux

    # 1. Pommel & grip behind hand
    draw_capsule(layer, hx - ux * 5.0, hy - uy * 5.0, hx, hy, 1.3, 1.5, SHENG_GUARD_DARK)
    draw_disc(layer, hx - ux * 5.5, hy - uy * 5.5, 1.6, SHENG_GUARD_GOLD)

    # 2. Tapered cold-steel sword blade (dark steel underside -> silver core -> white ridge)
    blade_steps = max(8, int(blen * 2.2))
    for i in range(blade_steps + 1):
        u = i / blade_steps
        bx = hx + ux * (2.5 + u * (blen - 2.5))
        by = hy + uy * (2.5 + u * (blen - 2.5))
        # Taper cleanly to needle point in final 28%
        taper = 1.0 if u < 0.72 else max(0.32, 1.0 - (u - 0.72) / 0.28 * 0.68)
        w_cur = blade_w * taper
        draw_disc(layer, bx, by, w_cur, SHENG_STEEL_SHADOW)
        draw_disc(layer, bx + px * 0.35, by + py * 0.35, w_cur * 0.76, SHENG_STEEL_MID)
        if u < 0.92:
            draw_disc(layer, bx + px * 0.55, by + py * 0.55, max(0.55, w_cur * 0.42), SHENG_STEEL_BRIGHT)

    # 3. Ornate Peking Opera crossguard (剑格)
    gx, gy = hx + ux * 2.2, hy + uy * 2.2
    draw_capsule(layer, gx - px * 4.2, gy - py * 4.2, gx + px * 4.2, gy + py * 4.2, 1.35, 1.35, SHENG_GUARD_DARK)
    draw_capsule(layer, gx - px * 3.4, gy - py * 3.4, gx + px * 3.4, gy + py * 3.4, 0.95, 0.95, SHENG_GUARD_GOLD)

    # 4. Articulated armored upper arm -> elbow -> forearm gauntlet
    sx, sy = shoulder
    ex, ey = elbow
    draw_capsule(layer, sx, sy, ex, ey, 3.0, 2.5, SHENG_ARMOR_DARK)
    draw_capsule(layer, sx, sy - 0.6, ex, ey - 0.6, 1.8, 1.5, SHENG_ARMOR_MID)
    draw_capsule(layer, ex, ey, hx, hy, 2.5, 2.2, SHENG_ARMOR_DARK)
    draw_capsule(layer, ex, ey - 0.5, hx, hy - 0.5, 1.6, 1.5, SHENG_ARMOR_MID)
    # Bright steel bracer cuff & gauntlet fist
    draw_disc(layer, hx, hy, 2.4, SHENG_ARMOR_MID)
    draw_disc(layer, hx + px * 0.4, hy - 0.6, 1.4, SHENG_ARMOR_LIGHT)
    # Shoulder pauldron cap
    draw_disc(layer, sx, sy, 3.3, SHENG_ARMOR_MID)
    draw_disc(layer, sx, sy - 1.0, 2.1, SHENG_ARMOR_LIGHT)

    outlined = add_1px_ink_outline(layer, INK)

    if draw_behind_body:
        under = bytearray(outlined)
        composite_over(under, buf)
        buf[:] = under
    else:
        composite_over(buf, outlined)

    # Crisp cold-steel optical glints on top (bounded cleanly away from cell edges)
    if hilt_glint:
        draw_crisp_star_glint(buf, max(6.0, min(89.0, gx)), max(6.0, min(89.0, gy)), 4, SHENG_STEEL_BRIGHT, SHENG_STEEL_MID)
    if tip_glint:
        draw_crisp_star_glint(buf, max(6.0, min(88.0, tx - ux * 1.5)), max(6.0, min(88.0, ty - uy * 1.5)), 4, SHENG_STEEL_BRIGHT, SHENG_STEEL_MID)


def build_sheng_redesigned_attack_dir(idle0: bytearray, direction: str) -> list[bytearray]:
    """
    Builds 6 cohesive Cel-Ink attack frames for 武生 in direction (`e`, `se`, `ne`, `s`, `n`):
      F0: 提剑蓄势 (Coiled low ready + arm visibly lifting sword up to shoulder guard)
      F1: 抬手亮剑 (High raised iaijutsu draw-guard + cold-steel hilt flash)
      F2: 惊鸿直刺 (Explosive forward arm thrust aligned 1:1 with PixelFX lance axis)
      F3: 贯云穿阵 (Full-reach lunge follow-through + gleaming blade tip star)
      F4: 回锋收势 (Smooth diagonal braking sweep — bridges F3 to F5 without teleporting)
      F5: 归位亮架 (Poised martial guard return — bridges F4 into idle seamlessly)
    """
    info = analyze_cell(idle0, CW, 0, 0, CW, CH)
    cx = info["torso_x"]
    foot_y = info["foot_y"]
    clean_base = remove_sheng_resting_sword(idle0, direction, cx)

    frames: list[bytearray] = []

    if direction == "e":
        # Facing Right (East) — primary AttackVfxStage showcase direction!
        poses = [
            # (upper_dx, body_dy, lean_shear, shoulder, elbow, hand, tip, rear_arm, hilt_glint, tip_glint, behind)
            # F0: Coiled raise — arm visibly lifts sword up & back behind shoulder (face 100% clear!)
            (-2.0, 1.2, -1.8, (cx - 2, 47), (cx - 10, 44), (cx - 12, 36), (cx - 28, 22), ((cx + 5, 48), (cx + 12, 52)), False, False, False),
            # F1: Peak Peking Opera High Sword-Raise (高举亮剑) — arm raised high above shoulder/crown, blade angled boldly in clear sky!
            (-3.2, 1.8, -2.4, (cx - 3, 47), (cx - 10, 40), (cx - 10, 29), (cx + 10, 12), ((cx + 6, 49), (cx + 14, 47)), True, False, False),
            # F2: Explosive forward thrust — extended arm punches straight into PixelFX lance (y≈50, tip safely <=88)!
            (+4.0, 2.2, +3.0, (cx + 7, 49), (cx + 15, 50), (cx + 22, 50), (min(88.0, cx + 41), 50), ((cx - 2, 50), (cx - 12, 55)), False, False, False),
            # F3: Full-reach piercing hold — maximum arm extension + crisp blade tip star (safely <=88)!
            (+4.8, 1.8, +3.4, (cx + 8, 49), (cx + 16, 50), (cx + 24, 50), (min(88.0, cx + 42), 50), ((cx - 3, 50), (cx - 14, 54)), False, True, False),
            # F4: Sweeping recovery recoil — blade arcs cleanly diagonally across chest/hip!
            (+2.0, 0.8, +1.0, (cx + 4, 48), (cx + 10, 53), (cx + 13, 58), (min(86.0, cx + 29), 68), ((cx - 2, 49), (cx - 9, 54)), False, False, False),
            # F5: Poised low guard settling back cleanly toward idle
            (0.0, 0.2, 0.0, (cx + 1, 48), (cx - 2, 55), (cx - 6, 61), (cx - 23, 73), None, False, False, False),
        ]
    elif direction == "se":
        poses = [
            (-1.8, 1.2, -1.5, (cx - 2, 48), (cx - 9, 43), (cx - 10, 35), (cx - 25, 21), ((cx + 6, 49), (cx + 12, 54)), False, False, False),
            (-2.8, 1.8, -2.0, (cx - 3, 47), (cx - 9, 39), (cx - 8, 29), (cx + 11, 14), ((cx + 7, 50), (cx + 13, 51)), True, False, False),
            (+3.6, 2.2, +2.4, (cx + 6, 50), (cx + 14, 54), (cx + 21, 58), (min(87.0, cx + 38), 72), ((cx - 3, 50), (cx - 12, 54)), False, False, False),
            (+4.2, 1.8, +2.8, (cx + 7, 50), (cx + 15, 55), (cx + 22, 60), (min(88.0, cx + 39), 75), ((cx - 4, 50), (cx - 14, 53)), False, True, False),
            (+1.8, 0.8, +0.8, (cx + 3, 49), (cx + 8, 56), (cx + 9, 62), (min(86.0, cx + 22), 77), None, False, False, False),
            (0.0, 0.2, 0.0, (cx, 49), (cx - 4, 56), (cx - 8, 62), (cx - 24, 74), None, False, False, False),
        ]
    elif direction == "ne":
        poses = [
            (-1.8, 1.0, -1.5, (cx + 2, 47), (cx - 4, 44), (cx - 6, 38), (cx - 20, 26), None, False, False, True),
            (-3.0, 1.8, -2.0, (cx + 1, 47), (cx - 3, 40), (cx + 4, 34), (cx + 22, 24), None, True, False, True),
            (+3.6, 1.6, +2.4, (cx + 7, 47), (cx + 15, 43), (cx + 22, 38), (min(90.0, cx + 39), 22), ((cx - 4, 49), (cx - 12, 54)), False, False, True),
            (+4.4, 1.2, +2.8, (cx + 8, 46), (cx + 16, 42), (cx + 24, 36), (min(91.0, cx + 41), 19), ((cx - 5, 49), (cx - 13, 53)), False, True, True),
            (+1.8, 0.6, +0.8, (cx + 5, 47), (cx + 11, 47), (cx + 16, 45), (cx + 31, 35), None, False, False, True),
            (0.0, 0.2, 0.0, (cx + 4, 48), (cx + 8, 54), (cx + 11, 59), (cx + 25, 69), None, False, False, True),
        ]
    elif direction == "s":
        # Facing Front (South): Overhead raised shoulder windup -> sweeping downward cleave -> poised return!
        poses = [
            (0.0, 1.0, -0.8, (cx - 10, 48), (cx - 14, 41), (cx - 12, 33), (cx - 24, 16), ((cx + 10, 49), (cx + 14, 56)), False, False, False),
            (0.0, 1.8, -1.2, (cx - 9, 48), (cx - 12, 39), (cx - 5, 30), (cx + 12, 18), ((cx + 10, 49), (cx + 15, 53)), True, False, False),
            (0.0, 2.5, +1.0, (cx - 6, 51), (cx - 4, 59), (cx + 1, 66), (cx + 14, 83), ((cx + 11, 50), (cx + 16, 46)), False, False, False),
            (0.0, 2.0, +1.2, (cx - 5, 51), (cx + 1, 60), (cx + 7, 66), (cx + 22, 81), ((cx + 11, 50), (cx + 16, 45)), False, True, False),
            (0.0, 1.0, +0.4, (cx - 8, 49), (cx - 7, 58), (cx - 2, 65), (cx + 12, 76), None, False, False, False),
            (0.0, 0.2, 0.0, (cx - 9, 49), (cx - 12, 56), (cx - 13, 62), (cx - 28, 74), None, False, False, False),
        ]
    else:  # 'n' (Facing Back / North)
        poses = [
            (0.0, 1.0, 0.8, (cx + 10, 47), (cx + 15, 42), (cx + 14, 34), (cx + 26, 20), None, False, False, True),
            (0.0, 1.8, 1.0, (cx + 9, 47), (cx + 13, 38), (cx + 7, 29), (cx + 20, 14), None, True, False, True),
            (0.0, 1.5, -0.8, (cx + 7, 46), (cx + 6, 36), (cx + 2, 26), (cx - 3, 8), None, False, False, True),
            (0.0, 1.2, -1.0, (cx + 6, 45), (cx + 4, 34), (cx, 24), (cx - 5, 7), None, False, True, True),
            (0.0, 0.6, -0.4, (cx + 8, 47), (cx + 11, 41), (cx + 13, 36), (cx + 24, 24), None, False, False, True),
            (0.0, 0.2, 0.0, (cx + 9, 48), (cx + 12, 55), (cx + 14, 60), (cx + 27, 71), None, False, False, True),
        ]

    for upper_dx, body_dy, lean, sh, el, ha, tip, rear, hg, tg, behind in poses:
        body = deform_grounded_body(clean_base, foot_y, upper_dx, body_dy, lean, head_follow_dx=upper_dx * 0.25)
        draw_sheng_arm_and_sword(
            body,
            shoulder=sh,
            elbow=el,
            hand=ha,
            tip=tip,
            blade_w=1.9,
            draw_behind_body=behind,
            hilt_glint=hg,
            tip_glint=tg,
            draw_rear_arm=rear,
        )
        frames.append(body)

    return frames


# ============================================================================
# Part 2: 青衣旦 (player_dan) 8-Direction Peking Opera Water-Sleeve Redesign
# ============================================================================

def clean_dan_hanging_sleeve(buf: bytearray, direction: str, cx: float) -> bytearray:
    """
    Recolors/removes 青衣旦's rigidly downward-hanging white sleeves when her arms lift up
    for her Peking Opera water-sleeve strike, preventing phantom hanging sleeves in any view.
    """
    out = bytearray(buf)
    if direction == "n":
        # Back view has two long hanging white sleeves running cleanly down the outer flanks!
        # Erase protruding outer hanging sleeves (abs(x - cx) >= 9) and recolor inner overlaps to deep celadon.
        for y in range(44, 83):
            for x in range(CW):
                o = (y * CW + x) * 4
                if out[o + 3] < 25:
                    continue
                dist_x = abs(x - cx)
                r, g, b = out[o], out[o + 1], out[o + 2]
                is_light_sleeve = (r > 135 and g > 145 and b > 140)
                if dist_x >= 10 and y <= 81:
                    # Outer hanging arms & outline in back view -> cleanly clear to transparent
                    out[o : o + 4] = b"\x00\x00\x00\x00"
                elif dist_x >= 8 and is_light_sleeve and y <= 78:
                    out[o : o + 4] = bytes(DAN_JADE_DEEP)
        return out

    for y in range(44, 76):
        for x in range(CW):
            o = (y * CW + x) * 4
            if out[o + 3] < 30:
                continue
            r, g, b = out[o], out[o + 1], out[o + 2]
            is_white_cuff = r > 170 and g > 180 and b > 170
            if not is_white_cuff:
                continue
            in_zone = False
            if direction in ("e", "se", "ne"):
                if cx - 8 <= x <= cx + 10 and 46 <= y <= 73:
                    in_zone = True
            elif direction == "s":
                if cx - 16 <= x <= cx + 16 and 46 <= y <= 75:
                    in_zone = True
            if in_zone:
                shade = 1.0 - abs(x - cx) / 18.0
                if y >= 68:
                    out[o : o + 4] = bytes(DAN_JADE_LIGHT if shade > 0.45 else DAN_JADE_MID)
                else:
                    out[o : o + 4] = bytes(DAN_JADE_MID if shade > 0.5 else DAN_JADE_DEEP)
    return out


def draw_dan_raised_arm_and_sleeve(
    buf: bytearray,
    shoulder: tuple[float, float],
    elbow: tuple[float, float],
    wrist: tuple[float, float],
    ribbon_pts: list[tuple[float, float]],
    ribbon_widths: list[float],
    secondary_ribbon: tuple[list[tuple[float, float]], list[float]] | None = None,
    draw_behind_body: bool = False,
    petals: list[tuple[float, float]] | None = None,
    wrist_glint: bool = False,
) -> None:
    """
    Renders 青衣旦's raised celadon-jade forearm, delicate Peking Opera hand (兰花指),
    and smooth calligraphic S-curve ivory-and-jade water-sleeve with crisp 1px dark outline.
    """
    layer = bytearray(CW * CH * 4)

    # 1. Optional secondary trailing silk crest (underneath primary sleeve)
    if secondary_ribbon is not None:
        spts, sws = secondary_ribbon
        draw_bezier_ribbon(layer, spts, sws, DAN_JADE_MID, DAN_SILK_SHADOW, DAN_SILK_MID)

    # 2. Primary flowing ivory-jade water-sleeve unfurling straight from her raised wrist!
    if ribbon_pts:
        draw_bezier_ribbon(layer, ribbon_pts, ribbon_widths, DAN_JADE_LIGHT, DAN_SILK_MID, DAN_SILK_BRIGHT)

    # 3. Raised celadon-jade opera sleeve arm (shoulder -> elbow -> wide jade cuff -> wrist)
    sx, sy = shoulder
    ex, ey = elbow
    wx, wy = wrist
    draw_capsule(layer, sx, sy, ex, ey, 3.0, 3.2, DAN_JADE_DEEP)
    draw_capsule(layer, sx, sy - 0.6, ex, ey - 0.6, 2.0, 2.2, DAN_JADE_MID)
    draw_capsule(layer, ex, ey, wx, wy, 3.4, 3.8, DAN_JADE_MID)
    draw_capsule(layer, ex, ey - 0.8, wx, wy - 0.8, 2.2, 2.6, DAN_JADE_LIGHT)
    # Pearlescent white silk cuff collar wrapping the raised wrist
    draw_disc(layer, wx, wy, 3.0, DAN_SILK_MID)
    draw_disc(layer, wx, wy - 0.7, 2.0, DAN_SILK_BRIGHT)
    # Delicate opera orchid-finger hand peeking gracefully at wrist edge
    dx, dy = wx - ex, wy - ey
    alen = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / alen, dy / alen
    draw_disc(layer, wx + ux * 2.4, wy + uy * 2.4, 1.55, DAN_HAND_SHADOW)
    draw_disc(layer, wx + ux * 2.8, wy + uy * 2.2 - 0.4, 1.2, DAN_HAND_SKIN)

    outlined = add_1px_ink_outline(layer, INK)

    if draw_behind_body:
        under = bytearray(outlined)
        composite_over(under, buf)
        buf[:] = under
    else:
        composite_over(buf, outlined)

    if wrist_glint:
        draw_crisp_star_glint(buf, wx + ux * 2.5, wy + uy * 2.5, 4, DAN_SILK_BRIGHT, DAN_JADE_LIGHT)

    if petals:
        for px, py in petals:
            ipx, ipy = int(round(px)), int(round(py))
            set_px(buf, ipx, ipy, DAN_SILK_BRIGHT)
            set_px(buf, ipx + 1, ipy, DAN_JADE_LIGHT)
            set_px(buf, ipx, ipy + 1, DAN_SILK_MID)


def build_dan_redesigned_attack_dir(idle0: bytearray, direction: str) -> list[bytearray]:
    """
    Builds 6 authentic Peking Opera water-sleeve frames for 青衣旦 in direction (`e`, `se`, `ne`, `s`, `n`):
      F0: 敛袖提腕 (Graceful poise + arm visibly lifting silk sleeve up toward chest)
      F1: 扬腕高举 (High Peking Opera arm-raise above shoulder + billowing silk gather)
      F2: 拂袖惊鸿 (Explosive forward sweep launching calligraphic S-curve water-sleeve)
      F3: 青莲月斩 (Full graceful billowing extension + twin silk crests & lotus petals)
      F4: 回腕盘袖 (Fluid circular counter-twirl return curling sleeve smoothly inward)
      F5: 敛姿归位 (Poised lowering back toward neutral standing posture)
    """
    info = analyze_cell(idle0, CW, 0, 0, CW, CH)
    cx = info["torso_x"]
    foot_y = info["foot_y"]
    lifted_base = clean_dan_hanging_sleeve(idle0, direction, cx)

    frames: list[bytearray] = []

    if direction == "e":
        # Facing East — primary AttackVfxStage showcase direction!
        configs = [
            # F0: Coiled wrist-lift gather (arm raised cleanly to chest level, silk folded gracefully)
            (
                -1.5, 0.8, -1.2, False,
                (cx - 1, 45), (cx + 3, 47), (cx + 7, 42),
                [(cx + 7, 42), (cx + 3, 47), (cx - 4, 51), (cx - 10, 50)],
                [3.4, 3.8, 3.0, 1.6],
                None, None, False,
            ),
            # F1: Peak Peking Opera High Arm-Raise! Arm lifts gracefully above shoulder/cheek with coiled crane-wing silk!
            (
                -2.6, -0.8, -2.0, False,
                (cx - 2, 44), (cx - 6, 39), (cx - 2, 32),
                [(cx - 2, 32), (cx - 11, 29), (cx - 19, 34), (cx - 22, 43), (cx - 17, 49)],
                [3.6, 4.4, 4.2, 3.0, 1.5],
                None,
                [(cx - 14, 27), (cx - 21, 39)],
                True,
            ),
            # F2: Explosive Forward Water-Sleeve Sweep — flowing calligraphic S-curve banner (wrist at ox+26, oy-28!)
            (
                +3.0, -1.6, +2.6, False,
                (cx + 3, 44), (cx + 11, 43), (cx + 18, 42),
                [(cx + 18, 42), (cx + 26, 36), (cx + 35, 38), (min(88.0, cx + 41), 33)],
                [3.8, 4.7, 3.6, 1.5],
                ([(cx + 15, 45), (cx + 21, 51), (cx + 28, 50), (cx + 33, 47)], [2.6, 3.0, 2.2, 1.1]),
                [(cx + 31, 31), (cx + 38, 42)],
                False,
            ),
            # F3: Peak Billowing Extension — soaring silk wave crest + trailing jade fold & drifting lotus petals!
            (
                +3.6, -1.2, +2.8, False,
                (cx + 4, 44), (cx + 12, 44), (cx + 20, 43),
                [(cx + 20, 43), (cx + 28, 37), (cx + 36, 40), (min(89.0, cx + 42), 34)],
                [3.6, 4.6, 3.8, 1.6],
                ([(cx + 16, 46), (cx + 23, 53), (cx + 30, 52), (cx + 35, 48)], [2.6, 3.1, 2.2, 1.1]),
                [(cx + 33, 30), (cx + 40, 43), (cx + 27, 56)],
                True,
            ),
            # F4: Graceful Counter-Twirl Recovery — arm sweeps downward & inward in circular opera return!
            (
                +1.4, -0.2, +0.8, False,
                (cx + 2, 45), (cx + 8, 50), (cx + 12, 54),
                [(cx + 12, 54), (cx + 19, 57), (cx + 24, 54), (cx + 27, 49)],
                [3.4, 3.8, 3.0, 1.5],
                None,
                [(cx + 24, 58)],
                False,
            ),
            # F5: Poised Stance Return — arm glides softly back down toward neutral idle
            (
                0.0, 0.2, 0.0, False,
                (cx + 1, 46), (cx + 4, 53), (cx + 5, 59),
                [(cx + 5, 59), (cx + 9, 63), (cx + 12, 62)],
                [3.0, 2.6, 1.5],
                None, None, False,
            ),
        ]
        for idx_f, (udx, bdy, lean, behind, sh, el, wr, rpts, rws, sec, pets, wg) in enumerate(configs):
            base = idle0 if idx_f == 5 else lifted_base
            body = deform_grounded_body(base, foot_y, udx, bdy, lean, head_follow_dx=udx * 0.22)
            draw_dan_raised_arm_and_sleeve(body, sh, el, wr, rpts, rws, sec, behind, pets, wg)
            frames.append(body)

    elif direction == "se":
        configs = [
            (-1.2, 0.8, -1.0, False, (cx, 45), (cx + 3, 47), (cx + 7, 42), [(cx + 7, 42), (cx + 2, 48), (cx - 6, 51)], [3.4, 3.6, 1.8], None, None, False),
            (-2.2, -0.6, -1.8, False, (cx - 1, 44), (cx - 5, 39), (cx - 1, 33), [(cx - 1, 33), (cx - 10, 31), (cx - 17, 37), (cx - 18, 45)], [3.5, 4.2, 3.6, 1.6], None, [(cx - 13, 29)], True),
            (+2.6, -1.2, +2.0, False, (cx + 3, 45), (cx + 10, 48), (cx + 17, 51), [(cx + 17, 51), (cx + 25, 52), (cx + 33, 58), (min(89.0, cx + 38), 63)], [3.8, 4.4, 3.8, 1.8], ([(cx + 15, 53), (cx + 22, 60), (cx + 30, 65)], [2.6, 3.0, 1.5]), [(cx + 32, 52)], False),
            (+3.2, -0.8, +2.2, False, (cx + 4, 45), (cx + 11, 49), (cx + 19, 53), [(cx + 19, 53), (cx + 27, 55), (cx + 35, 61), (min(90.0, cx + 40), 66)], [3.5, 4.2, 3.8, 2.0], ([(cx + 17, 55), (cx + 24, 63), (cx + 32, 69)], [2.6, 3.2, 1.5]), [(cx + 36, 55), (cx + 28, 68)], True),
            (+1.2, -0.2, +0.6, False, (cx + 2, 46), (cx + 7, 52), (cx + 11, 57), [(cx + 11, 57), (cx + 18, 61), (cx + 23, 58)], [3.2, 3.4, 1.5], None, None, False),
            (0.0, 0.2, 0.0, False, (cx + 1, 46), (cx + 4, 54), (cx + 5, 60), [(cx + 5, 60), (cx + 8, 64)], [2.8, 1.6], None, None, False),
        ]
        for idx_f, (udx, bdy, lean, behind, sh, el, wr, rpts, rws, sec, pets, wg) in enumerate(configs):
            base = idle0 if idx_f == 5 else lifted_base
            body = deform_grounded_body(base, foot_y, udx, bdy, lean, head_follow_dx=udx * 0.2)
            draw_dan_raised_arm_and_sleeve(body, sh, el, wr, rpts, rws, sec, behind, pets, wg)
            frames.append(body)

    elif direction == "ne":
        configs = [
            (-1.2, 0.6, -1.0, True, (cx + 2, 45), (cx + 5, 42), (cx + 6, 36), [(cx + 6, 36), (cx - 1, 37), (cx - 8, 41)], [3.2, 3.4, 1.6], None, None, False),
            (-2.0, -0.8, -1.6, True, (cx + 1, 44), (cx - 2, 38), (cx + 2, 30), [(cx + 2, 30), (cx - 7, 27), (cx - 15, 32), (cx - 17, 40)], [3.4, 4.0, 3.4, 1.5], None, [(cx - 10, 25)], True),
            (+2.6, -1.4, +2.0, True, (cx + 4, 44), (cx + 12, 39), (cx + 19, 34), [(cx + 19, 34), (cx + 27, 28), (cx + 34, 29), (min(90.0, cx + 39), 23)], [3.6, 4.2, 3.6, 1.8], ([(cx + 18, 36), (cx + 26, 39), (cx + 35, 35)], [2.6, 3.0, 1.4]), [(cx + 32, 22)], False),
            (+3.2, -1.0, +2.2, True, (cx + 5, 44), (cx + 13, 38), (cx + 21, 33), [(cx + 21, 33), (cx + 29, 27), (cx + 36, 28), (min(91.0, cx + 41), 22)], [3.4, 4.0, 3.6, 1.8], ([(cx + 19, 36), (cx + 27, 41), (cx + 36, 37)], [2.6, 3.0, 1.4]), [(cx + 35, 20), (cx + 38, 34)], True),
            (+1.2, -0.2, +0.6, True, (cx + 3, 45), (cx + 9, 44), (cx + 14, 43), [(cx + 14, 43), (cx + 21, 41), (cx + 25, 36)], [3.0, 3.2, 1.4], None, None, False),
            (0.0, 0.2, 0.0, True, (cx + 2, 46), (cx + 6, 51), (cx + 8, 56), [(cx + 8, 56), (cx + 12, 58)], [2.6, 1.4], None, None, False),
        ]
        for idx_f, (udx, bdy, lean, behind, sh, el, wr, rpts, rws, sec, pets, wg) in enumerate(configs):
            base = idle0 if idx_f == 5 else lifted_base
            body = deform_grounded_body(base, foot_y, udx, bdy, lean, head_follow_dx=udx * 0.2)
            draw_dan_raised_arm_and_sleeve(body, sh, el, wr, rpts, rws, sec, behind, pets, wg)
            frames.append(body)

    else:
        # 's' (Front view) and 'n' (Back view): Iconic SYMMETRIC Twin Water-Sleeve Raise & Grand Arc!
        is_back = direction == "n"
        # 6 symmetric twin-sleeve poses:
        # F0: Both wrists lift inward to chest | F1: Both arms raise high to cheeks/shoulders!
        # F2: Wide explosive twin S-sleeve sweep outward | F3: Full crescent unfurl + petals
        # F4: Graceful inward circular gather across waist | F5: Poised settle to neutral
        sym_configs = [
            # (body_dy, sh_dx, sh_y, el_dx, el_y, wr_dx, wr_y, rib_offsets, rib_ws, glint, petals)
            (0.8, 7, 45, 11, 47, 8, 41, [(8, 41), (14, 46), (16, 52)], [3.2, 3.4, 1.6], False, False),
            (-1.0, 7, 44, 14, 39, 12, 31, [(12, 31), (20, 28), (26, 34), (25, 42)], [3.5, 4.2, 3.8, 1.6], True, True),
            (-1.8, 8, 44, 17, 46, 24, 51, [(24, 51), (32, 55), (36, 62), (29, 69)], [3.8, 4.6, 4.2, 2.0], False, True),
            (-1.2, 8, 44, 18, 48, 25, 54, [(25, 54), (34, 59), (36, 67), (26, 73)], [3.5, 4.4, 4.0, 2.0], True, True),
            (-0.2, 7, 45, 13, 52, 14, 59, [(14, 59), (21, 64), (17, 68)], [3.2, 3.4, 1.6], False, False),
            (0.2, 7, 46, 10, 54, 9, 61, [(9, 61), (12, 65)], [2.8, 1.5], False, False),
        ]
        for idx_f, (bdy, sdx, sy, edx, ey, wdx, wy, roffs, rws, wg, has_p) in enumerate(sym_configs):
            base = idle0 if idx_f == 5 else lifted_base
            body = deform_grounded_body(base, foot_y, 0.0, bdy, 0.0)
            for side in (-1.0, 1.0):
                sh = (cx + side * sdx, sy)
                el = (cx + side * edx, ey)
                wr = (cx + side * wdx, wy)
                rpts = [(max(4.0, min(91.0, cx + side * ox)), oy) for ox, oy in roffs]
                pets = [(max(5.0, min(90.0, cx + side * (wdx + 8))), wy - 5)] if has_p else None
                draw_dan_raised_arm_and_sleeve(
                    body,
                    sh,
                    el,
                    wr,
                    rpts,
                    rws,
                    secondary_ribbon=None,
                    draw_behind_body=is_back and idx_f in (0, 1, 5),
                    petals=pets,
                    wrist_glint=wg and side > 0,
                )
            frames.append(body)

    return frames


def update_actor_attack_sheet(
    key: str,
    builder_fn,
    attack_durations: list[float],
) -> None:
    png_path = SPRITES_DIR / f"{key}_cel.png"
    json_path = SPRITES_DIR / f"{key}_cel.json"
    w, h, rgba = read_png_rgba(png_path)
    doc = json.loads(json_path.read_text("utf-8"))
    frames = doc["frames"]
    tags = {t["name"]: t for t in doc["meta"]["frameTags"]}

    built_by_dir: dict[str, list[bytearray]] = {}
    for d in ("e", "se", "ne", "s", "n"):
        idle_tag = tags[f"idle_{d}"]
        idle0 = extract_cell(rgba, w, frames[int(idle_tag["from"])]["frame"])
        built_by_dir[d] = builder_fn(idle0, d)

    # Exact horizontal mirrors for w, sw, nw
    built_by_dir["w"] = [flip_h(f) for f in built_by_dir["e"]]
    built_by_dir["sw"] = [flip_h(f) for f in built_by_dir["se"]]
    built_by_dir["nw"] = [flip_h(f) for f in built_by_dir["ne"]]

    # Blit all 8 directional attack sequences and recalibrate per-frame pivots & durations
    for d, seq in built_by_dir.items():
        atk_tag = tags[f"attack_{d}"]
        idxs = list(range(int(atk_tag["from"]), int(atk_tag["to"]) + 1))
        assert len(idxs) == 6, f"Expected 6 attack frames for {key} attack_{d}"
        for i, fi in enumerate(idxs):
            blit_cell(rgba, w, frames[fi]["frame"], seq[i])

        # Compute idle reference torso_x & foot_y so attack stays rock-solid with idle/move!
        idle_tag = tags[f"idle_{d}"]
        idle_fi = int(idle_tag["from"])
        idle_px = float(frames[idle_fi].get("pivot_x", 48.0))

        cells = [
            analyze_cell(
                rgba,
                w,
                int(frames[fi]["frame"]["x"]),
                int(frames[fi]["frame"]["y"]),
                int(frames[fi]["frame"]["w"]),
                int(frames[fi]["frame"]["h"]),
            )
            for fi in idxs
        ]
        med_tx = float(statistics.median([c["torso_x"] for c in cells]))
        med_foot = float(statistics.median([c["foot_y"] for c in cells]))

        for i, (fi, c) in enumerate(zip(idxs, cells)):
            # Smooth torso-locked pivot_x (gentle +-1.8px natural lean without teleporting!)
            tx_delta = max(-1.8, min(1.8, (c["torso_x"] - med_tx) * 0.35))
            # Keep anchored cleanly near idle_px so idle -> attack transition has 0 horizontal pop!
            anchor_tx = med_tx * 0.65 + idle_px * 0.35
            frames[fi]["pivot_x"] = round(anchor_tx + tx_delta, 1)
            # Grounded foot_y lock (allows subtle +-0.8px weight dip while feet stay planted)
            fy_delta = max(-0.8, min(0.8, (c["foot_y"] - med_foot) * 0.35))
            frames[fi]["pivot_y"] = round(float(c["foot_y"] - fy_delta), 1)
            frames[fi]["duration"] = attack_durations[i]

    write_png_rgba(png_path, w, h, rgba)
    json_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(f"[REDESIGNED] {key:16s}: 8 dirs x 6 frames rebuilt, pivots & durations calibrated ({attack_durations})")


def main() -> int:
    # 武生: F0-F1 anticipation = (64+62)/460 * 0.62s = 0.1698s -> F2 thrust lands at exact hitTime 170ms!
    update_actor_attack_sheet("player_sheng", build_sheng_redesigned_attack_dir, [64.0, 62.0, 62.0, 76.0, 90.0, 106.0])
    # 青衣旦: F0-F1 anticipation = (82+80)/516 * 0.86s = 0.2700s -> F2 sleeve sweep lands at exact hitTime 270ms!
    update_actor_attack_sheet("player_dan", build_dan_redesigned_attack_dir, [82.0, 80.0, 72.0, 86.0, 96.0, 100.0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
