#!/usr/bin/env python3
"""
Pure Linear Martial-Arts Thrust (刺击动作) Reconstruction for player_sheng (武生) 8-Dir 6-Frame Attacks.

Replaces any overhead windup or circular slash with an authentic, razor-sharp Beijing Opera
linear jian thrust (收腰藏剑 · 箭步直刺 · 游龙贯阵):
  F0 收腰平剑 (Waist-level horizontal thrust chamber, blade pointing directly at target)
  F1 蓄劲压身 (Deep spring-coil pull-back along thrust line, front boot lifts, tip glint!)
  F2 箭步疾刺 (Explosive bow-stance linear lunge thrust @ 170ms hit frame + piercing cone)
  F3 透阵极刺 (Peak committed linear extension, tip star-flash, billowing war-skirt)
  F4 直线抽剑 (Pure straight-line withdrawal along thrust axis — ZERO downward slash!)
  F5 收步归架 (Poised grounded guard return bridging seamlessly into idle/move)

Guarantees:
- 100% pure thrust silhouette across ALL 8 directions (no overhead chop, no circular slash arc)
- 0 duplicate/ghost hanging arms, broad Cel-Ink pauldrons, chunky armored sleeves, bent-elbow 剑指
- Continuous reverse-mapped waist rotation & silky-smooth pheasant plumes (雉鸡翎)
- Full 30px cold-steel jian with zero border clipping, 0 vermilion, exact mirror symmetry, 0ms hit lock.
"""

import json
import math

from optimize_character_animations import (
    add_step_dust,
    blit_cell,
    clean_speckles,
    crop_cell,
    flip_h,
    read_png_rgba,
    set_px,
    write_png_rgba,
)
from redesign_sheng_animations import (
    ARMOR_CREVICE,
    ARMOR_LIGHT,
    ARMOR_MID,
    ARMOR_PLATE_BEVEL,
    ARMOR_SHADOW,
    ARMOR_TRIM,
    ARMOR_TRIM_HI,
    CH,
    CW,
    GROUND_Y,
    OUTLINE,
    STEEL_CORE,
    STEEL_DARK,
    STEEL_MID,
    WAIST_SPEC,
    add_1px_ink_outline,
    add_2px_ink_outline,
    clear_px,
    composite_layer,
    draw_peeking_opera_boot,
    draw_unified_opera_battle_robe,
    put_px,
)

# Zero-Vermilion restrained antique brass & silver-silk tassel accents
BRASS_DARK = (118, 96, 54, 255)
BRASS_MID = (168, 140, 82, 255)
BRASS_HI = (218, 194, 130, 255)
JIANZHI_BASE = (186, 194, 206, 255)
JIANZHI_HI = (228, 234, 242, 255)
TASSEL_DARK = (98, 108, 124, 255)
TASSEL_MID = (162, 172, 188, 255)
TASSEL_HI = (218, 226, 238, 255)

# Tight cuirass torso X-corridors for clean armless upper-body isolation
TORSO_CORRIDOR = {
    "e":  (42, 58, 44, 40, 41, 59),
    "se": (41, 59, 44, 40, 40, 60),
    "s":  (40, 60, 44, 40, 39, 61),
    "ne": (37, 54, 44, 40, 37, 55),
    "n":  (37, 55, 44, 40, 36, 56),
}

# Exact 6-frame durations locking F2 (1-indexed F3) dead-on at 170ms (hitTime=0.17s)
TARGET_DURATIONS = [64.0, 62.0, 62.0, 76.0, 90.0, 106.0]


def clamp_px(x, y):
    return max(2, min(CW - 3, int(round(x)))), max(2, min(CH - 3, int(round(y))))


def extract_clean_armless_upper_body(idle_buf, direction):
    """Isolate helmet, face, plumes, cuirass chest, and waist belt; remove old arms, sword, & pauldron bumps."""
    _, _, _, belt_bot_y, _, _ = WAIST_SPEC[direction]
    x_min, x_max, y_arm, y_sh_top, sh_l, sh_r = TORSO_CORRIDOR[direction]
    out = bytearray(idle_buf)

    for y in range(belt_bot_y + 1, CH):
        for x in range(CW):
            clear_px(out, x, y)

    for y in range(y_arm, belt_bot_y + 1):
        for x in range(CW):
            if x < x_min or x > x_max:
                clear_px(out, x, y)

    for y in range(y_sh_top, y_arm):
        for x in range(CW):
            if x < sh_l or x > sh_r:
                clear_px(out, x, y)

    flank_outline = []
    for y in range(y_sh_top, belt_bot_y + 1):
        xs = [x for x in range(sh_l, sh_r + 1) if out[(y * CW + x) * 4 + 3] > 120]
        if not xs:
            continue
        lx, rx = xs[0], xs[-1]
        if lx - 1 >= 2:
            flank_outline.append((lx - 1, y))
        if rx + 1 < CW - 2:
            flank_outline.append((rx + 1, y))
    for fx, fy in flank_outline:
        put_px(out, fx, fy, OUTLINE)

    return clean_speckles(out, CW, CH, min_comp_size=10)


def transform_upper_body(upper_buf, pivot_x, pivot_y, dx, dy, angle_deg, plume_dx, plume_dy):
    """Single-pass reverse-mapped waist rotation + continuous whip-inertia pheasant plume bend."""
    rad = math.radians(angle_deg)
    cos_a = math.cos(-rad)
    sin_a = math.sin(-rad)
    out = bytearray(CW * CH * 4)
    feather_cut_y = 35.0

    for y in range(2, CH - 2):
        ry = (y - dy) - pivot_y
        for x in range(2, CW - 2):
            rx = (x - dx) - pivot_x
            ux = pivot_x + rx * cos_a - ry * sin_a
            uy = pivot_y + rx * sin_a + ry * cos_a

            if uy < feather_cut_y:
                t = max(0.0, (feather_cut_y - uy) / feather_cut_y) ** 1.35
                ux -= plume_dx * t
                uy -= plume_dy * t

            sx = int(round(ux))
            sy = int(round(uy))
            if 0 <= sx < CW and 0 <= sy < CH:
                so = (sy * CW + sx) * 4
                if upper_buf[so + 3] > 20:
                    do = (y * CW + x) * 4
                    out[do : do + 4] = upper_buf[so : so + 4]
    return out


def rot_pt(x, y, px, py, dx, dy, angle_deg):
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    rx, ry = x - px, y - py
    return (px + rx * c - ry * s + dx, py + rx * s + ry * c + dy)


def draw_shaded_capsule(layer, p0, p1, r0, r1, is_near=True, cuff_trim=False):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = max(0.001, math.hypot(dx, dy))
    nx, ny = -dy / length, dx / length
    if ny > 0.25:
        nx, ny = -nx, -ny

    min_x = max(2, int(math.floor(min(x0, x1) - max(r0, r1) - 1)))
    max_x = min(CW - 3, int(math.ceil(max(x0, x1) + max(r0, r1) + 1)))
    min_y = max(2, int(math.floor(min(y0, y1) - max(r0, r1) - 1)))
    max_y = min(CH - 3, int(math.ceil(max(y0, y1) + max(r0, r1) + 1)))

    c_hi = ARMOR_PLATE_BEVEL if is_near else ARMOR_LIGHT
    c_mid = ARMOR_LIGHT if is_near else ARMOR_MID
    c_sh = ARMOR_SHADOW if is_near else ARMOR_CREVICE

    for y in range(min_y, max_y + 1):
        for x in range(min_x, max_x + 1):
            t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (length * length)))
            cx = x0 + dx * t
            cy = y0 + dy * t
            r = r0 + (r1 - r0) * t
            if math.hypot(x - cx, y - cy) <= r:
                side = (x - cx) * nx + (y - cy) * ny
                if cuff_trim and 0.72 <= t <= 0.90:
                    col = ARMOR_TRIM if is_near else ARMOR_PLATE_BEVEL
                elif side >= r * 0.22:
                    col = c_hi
                elif side <= -r * 0.35:
                    col = c_sh
                else:
                    col = c_mid
                put_px(layer, x, y, col)


def draw_pauldron_cap(layer, cx, cy, rx=4.7, ry=3.7, is_near=True):
    icx, icy = int(round(cx)), int(round(cy))
    rmax = int(math.ceil(max(rx, ry))) + 1
    for dy in range(-rmax, rmax + 1):
        for dx in range(-rmax, rmax + 1):
            if math.hypot(dx / rx, dy / ry) <= 1.0:
                if dy <= -ry * 0.25 and abs(dx) <= rx * 0.78:
                    col = ARMOR_TRIM_HI if is_near else ARMOR_TRIM
                elif dy <= ry * 0.18:
                    col = ARMOR_TRIM if is_near else ARMOR_PLATE_BEVEL
                elif dy <= ry * 0.58:
                    col = ARMOR_MID if is_near else ARMOR_SHADOW
                else:
                    col = ARMOR_SHADOW if is_near else ARMOR_CREVICE
                px, py = clamp_px(icx + dx, icy + dy)
                put_px(layer, px, py, col)


def draw_armored_arm_layer(sh, el, hand, mode="grip", is_near=True, jianzhi_dir=None):
    raw = bytearray(CW * CH * 4)
    r_sh = 3.1 if is_near else 2.6
    r_el = 2.6 if is_near else 2.2
    r_wr = 2.2 if is_near else 1.9
    draw_shaded_capsule(raw, sh, el, r_sh, r_el, is_near=is_near, cuff_trim=False)
    draw_shaded_capsule(raw, el, hand, r_el, r_wr, is_near=is_near, cuff_trim=True)

    ex, ey = clamp_px(el[0], el[1])
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            if ox * ox + oy * oy <= 1:
                col = ARMOR_TRIM if (oy <= 0 and is_near) else ARMOR_MID
                px, py = clamp_px(ex + ox, ey + oy)
                put_px(raw, px, py, col)

    draw_pauldron_cap(
        raw,
        sh[0],
        sh[1] - 0.6,
        rx=4.8 if is_near else 3.8,
        ry=3.8 if is_near else 3.1,
        is_near=is_near,
    )

    hx, hy = hand
    if mode == "grip":
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                if dx * dx + dy * dy <= 4.8:
                    col = ARMOR_TRIM if dy <= -1 else (ARMOR_MID if is_near else ARMOR_SHADOW)
                    px, py = clamp_px(hx + dx, hy + dy)
                    put_px(raw, px, py, col)
    elif mode == "jianzhi":
        vx, vy = (hx - el[0], hy - el[1]) if jianzhi_dir is None else jianzhi_dir
        vlen = max(0.001, math.hypot(vx, vy))
        ux, uy = vx / vlen, vy / vlen
        for dy in range(-2, 2):
            for dx in range(-2, 2):
                if dx * dx + dy * dy <= 3.0:
                    px, py = clamp_px(hx + dx, hy + dy)
                    put_px(raw, px, py, ARMOR_MID if is_near else ARMOR_SHADOW)
        for step in range(1, 6):
            fx, fy = clamp_px(hx + ux * step, hy + uy * step)
            col = JIANZHI_HI if (is_near and step >= 2) else JIANZHI_BASE
            put_px(raw, fx, fy, col)
            if step <= 3:
                px2, py2 = clamp_px(hx + ux * step - uy * 0.8, hy + uy * step + ux * 0.8)
                put_px(raw, px2, py2, ARMOR_LIGHT if is_near else ARMOR_MID)

    return add_1px_ink_outline(raw)


def draw_sword_layer(hilt, tip, blade_w=2.0, tassel_vec=None, pommel_len=4.5):
    """Render heroic double-edged cold-steel jian + brass crossguard + fluttering silver-silk tassel."""
    raw = bytearray(CW * CH * 4)
    hx, hy = hilt
    tx, ty = tip
    dx, dy = tx - hx, ty - hy
    blen = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / blen, dy / blen
    nx, ny = -uy, ux

    # 1. Grip & Brass Pommel
    for s in range(1, int(round(pommel_len)) + 1):
        gx, gy = hx - ux * s, hy - uy * s
        col = BRASS_HI if s >= int(round(pommel_len)) else ARMOR_SHADOW
        px, py = clamp_px(gx, gy)
        put_px(raw, px, py, col)
        if s >= int(round(pommel_len)):
            for ox, oy in ((nx, ny), (-nx, -ny)):
                px2, py2 = clamp_px(gx + ox * 0.9, gy + oy * 0.9)
                put_px(raw, px2, py2, BRASS_MID)

    # 2. Fluttering Cold-Silver Silk Sword Tassel (Zero Vermilion)
    if tassel_vec is not None:
        px0 = hx - ux * (pommel_len + 0.5)
        py0 = hy - uy * (pommel_len + 0.5)
        tvx, tvy = tassel_vec
        tlen = max(1.0, math.hypot(tvx, tvy))
        steps = max(5, int(round(tlen * 1.4)))
        for i in range(steps + 1):
            tt = i / float(steps)
            wave = math.sin(tt * math.pi * 1.35) * 1.8
            sx = px0 + tvx * tt - (tvy / tlen) * wave
            sy = py0 + tvy * tt + (tvx / tlen) * wave
            col = TASSEL_HI if tt < 0.35 else (TASSEL_MID if tt < 0.72 else TASSEL_DARK)
            px, py = clamp_px(sx, sy)
            put_px(raw, px, py, col)
            if tt > 0.30:
                px2, py2 = clamp_px(sx, sy + 1)
                put_px(raw, px2, py2, TASSEL_DARK)

    # 3. Razor-Straight Double-Edged Cold-Steel Blade
    samples = int(math.ceil(blen * 2.5))
    for i in range(1, samples + 1):
        t = i / float(samples)
        bx = hx + dx * t
        by = hy + dy * t
        w = blade_w * (1.0 - max(0.0, (t - 0.70) / 0.30))
        w = max(0.45, w)
        steps_w = int(math.ceil(w + 0.5))
        for wi in range(-steps_w, steps_w + 1):
            if abs(wi) > w + 0.2:
                continue
            sx, sy = clamp_px(bx + nx * wi, by + ny * wi)
            if abs(wi) <= 0.55:
                col = STEEL_CORE
            elif wi < 0:
                col = STEEL_MID if t < 0.85 else STEEL_CORE
            else:
                col = STEEL_DARK if t < 0.78 else STEEL_MID
            put_px(raw, sx, sy, col)

    # 4. Antique Brass Crossguard (剑格)
    for gi in range(-3, 4):
        gx, gy = clamp_px(hx + ux * 0.9 + nx * gi, hy + uy * 0.9 + ny * gi)
        col = BRASS_HI if abs(gi) <= 1 else (BRASS_MID if abs(gi) <= 2 else BRASS_DARK)
        put_px(raw, gx, gy, col)

    return add_1px_ink_outline(raw)


def draw_piercing_cone(dst, p_start, p_end, half_w=5.2, alpha_peak=185, with_ring=True):
    """
    Pure linear piercing thrust aura (破空直刺锥 + 刺芒气环):
    - Needle-sharp cold-steel thrust chevron hugging the blade
    - Optional compact perpendicular piercing sonic ring along the thrust axis
    - ZERO circular slash arc!
    """
    x0, y0 = p_start
    x1, y1 = p_end
    dx, dy = x1 - x0, y1 - y0
    blen = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / blen, dy / blen
    nx, ny = -uy, ux

    steps = int(math.ceil(blen * 1.9))
    for i in range(steps + 1):
        t = i / float(steps)
        bx = x0 + dx * t
        by = y0 + dy * t
        # Spear-like cone widening smoothly behind the needle tip
        env = math.sin(t * math.pi) ** 0.7
        spread = half_w * env * (1.0 - 0.52 * t)
        for sgn in (-1, 1):
            px = int(round(bx + nx * sgn * (1.4 + spread)))
            py = int(round(by + ny * sgn * (1.4 + spread)))
            a = int(alpha_peak * env * (0.35 + 0.65 * t))
            if 2 <= px < CW - 2 and 2 <= py < CH - 2:
                col = STEEL_CORE if t > 0.45 else STEEL_MID
                set_px(dst, CW, CH, px, py, col[0], col[1], col[2], a)
            px2 = int(round(bx + nx * sgn * (0.8 + spread * 0.45)))
            py2 = int(round(by + ny * sgn * (0.8 + spread * 0.45)))
            if 2 <= px2 < CW - 2 and 2 <= py2 < CH - 2:
                set_px(dst, CW, CH, px2, py2, STEEL_CORE[0], STEEL_CORE[1], STEEL_CORE[2], int(a * 0.72))

    # Crisp perpendicular sonic piercing ring (破空环) mid-blade
    if with_ring:
        rcx = x0 + dx * 0.48
        rcy = y0 + dy * 0.48
        rx = 2.6
        ry = half_w + 3.2
        for k in range(24):
            ang = (k / 24.0) * math.tau
            lx = math.cos(ang) * rx
            ly = math.sin(ang) * ry
            px = int(round(rcx + ux * lx + nx * ly))
            py = int(round(rcy + uy * lx + ny * ly))
            if 2 <= px < CW - 2 and 2 <= py < CH - 2:
                a_r = int(alpha_peak * (0.55 + 0.45 * max(0.0, math.cos(ang))))
                col = STEEL_CORE if math.cos(ang) > 0 else STEEL_MID
                set_px(dst, CW, CH, px, py, col[0], col[1], col[2], a_r)


def draw_retract_streaks(dst, p_start, p_end, alpha_peak=110):
    """Subtle straight linear withdrawal speed-lines along the exact thrust axis (NO slash arc)."""
    x0, y0 = p_start
    x1, y1 = p_end
    dx, dy = x1 - x0, y1 - y0
    blen = max(1.0, math.hypot(dx, dy))
    nx, ny = -dy / blen, dx / blen
    steps = int(math.ceil(blen * 1.4))
    for off in (-3.2, 3.2):
        for i in range(steps + 1):
            t = i / float(steps)
            env = math.sin(t * math.pi)
            px = int(round(x0 + dx * t + nx * off))
            py = int(round(y0 + dy * t + ny * off))
            if 2 <= px < CW - 2 and 2 <= py < CH - 2:
                set_px(dst, CW, CH, px, py, STEEL_MID[0], STEEL_MID[1], STEEL_MID[2], int(alpha_peak * env))


def draw_star_glint(dst, x, y, radius=4, alpha=235):
    ix, iy = clamp_px(x, y)
    set_px(dst, CW, CH, ix, iy, STEEL_CORE[0], STEEL_CORE[1], STEEL_CORE[2], alpha)
    for d in range(1, radius + 1):
        a = int(alpha * (1.0 - (d / float(radius + 1)) ** 1.1))
        col = STEEL_CORE if d <= 2 else STEEL_MID
        for ox, oy in ((d, 0), (-d, 0), (0, d), (0, -d)):
            px, py = ix + ox, iy + oy
            if 2 <= px < CW - 2 and 2 <= py < CH - 2:
                set_px(dst, CW, CH, px, py, col[0], col[1], col[2], a)
    for ox, oy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        px, py = ix + ox, iy + oy
        if 2 <= px < CW - 2 and 2 <= py < CH - 2:
            set_px(dst, CW, CH, px, py, STEEL_MID[0], STEEL_MID[1], STEEL_MID[2], int(alpha * 0.65))


def build_pose_specs():
    """
    6-frame PURE LINEAR THRUST (刺击动作) choreography for all 5 base directions (mirrored to 8):
      F0 收腰平剑 (Horizontal hip chamber, blade aimed forward straight at enemy!)
      F1 蓄劲压身 (Deep spring-coil pull-back along thrust line, front boot lifts, tip glint!)
      F2 箭步疾刺 (Explosive bow-stance straight lunge thrust @ 170ms + piercing cone & ring!)
      F3 透阵极刺 (Peak committed linear reach, tip star-flash!)
      F4 直线抽剑 (Pure straight-line withdrawal along thrust line — ZERO downward slash!)
      F5 收步归架 (Poised grounded guard bridging smoothly back to idle/move)
    """
    specs = {}

    # ------------------------------------------------------------------
    # E (Side Profile, facing right -> exact mirror to W)
    # ------------------------------------------------------------------
    specs["e"] = [
        # F0: 收腰平剑 — sword arm tucked back at waist, blade STRICTLY HORIZONTAL pointing RIGHT!
        dict(
            cell_x=-2.0, tdx=-1.0, tdy=1.5, tdeg=-5.0, pdx=2.0, pdy=0.3,
            rear_foot=(-5.5, 0, False, False), front_foot=(4.5, 0, False, False),
            skirt_l=-11.8, skirt_r=11.0, fold=-0.20, wave=0.4, arch=54,
            far_arm=((53, 46), (59, 49), (65, 47), "jianzhi", (1.0, -0.1)),
            near_arm=((46, 46), (37, 54), (43, 56), "grip", None),
            sword=((43, 56), (71, 56), 1.95, (-8, 4)),
            order=("far_arm", "body", "sword", "near_arm"),
        ),
        # F1: 蓄劲压身 — coiled spring pull-back right at hip! Front boot lifts! Blade aims dead-right!
        dict(
            cell_x=-2.0, tdx=-3.5, tdy=2.0, tdeg=-9.0, pdx=4.5, pdy=-0.2,
            rear_foot=(-7.0, 0, False, False), front_foot=(6.0, -3.5, False, True),
            skirt_l=-13.8, skirt_r=12.0, fold=-0.42, wave=1.1, arch=55,
            far_arm=((53, 46), (62, 47), (69, 46), "jianzhi", (1.0, -0.05)),
            near_arm=((46, 46), (31, 54), (38, 55), "grip", None),
            sword=((38, 55), (67, 55), 2.0, (-10, 3)),
            order=("far_arm", "body", "sword", "near_arm"),
            glint=(67, 55, 4),
        ),
        # F2: 箭步疾刺 (HIT FRAME @ 170ms) — EXPLOSIVE BOW-STANCE HORIZONTAL THRUST!
        # Shoulder -> Elbow -> Hand -> 32px Razor Jian = ONE unbroken horizontal piercing line!
        dict(
            cell_x=-10.0, tdx=4.5, tdy=4.0, tdeg=15.0, pdx=-8.0, pdy=1.0,
            rear_foot=(-11.5, 0, True, False), front_foot=(12.5, 0, False, False),
            skirt_l=-17.2, skirt_r=16.5, fold=0.72, wave=2.2, arch=62,
            far_arm=((51, 46), (39, 49), (32, 39), "jianzhi", (-0.85, -0.65)),
            near_arm=((47, 47), (58, 50), (68, 51), "grip", None),
            sword=((68, 51), (100, 51), 2.05, (-12, -3)),
            order=("far_arm", "body", "sword", "near_arm"),
            cone=((70, 51), (101, 51), 5.2, 185, True),
            glint=(99, 51, 5),
            dust=(39, 90, -1),
        ),
        # F3: 透阵极刺 — MAXIMUM LINEAR EXTENSION along horizontal thrust axis!
        dict(
            cell_x=-11.0, tdx=5.5, tdy=4.0, tdeg=17.0, pdx=-9.0, pdy=1.2,
            rear_foot=(-12.5, 0, True, False), front_foot=(13.5, 0, False, False),
            skirt_l=-18.0, skirt_r=17.0, fold=0.80, wave=2.4, arch=64,
            far_arm=((51, 46), (38, 48), (30, 38), "jianzhi", (-0.9, -0.65)),
            near_arm=((47, 47), (59, 50), (70, 50), "grip", None),
            sword=((70, 50), (102, 50), 2.0, (-13, -2)),
            order=("far_arm", "body", "sword", "near_arm"),
            cone=((74, 50), (103, 50), 3.8, 125, False),
            glint=(101, 50, 5),
        ),
        # F4: 直线抽剑 — PURE STRAIGHT HORIZONTAL WITHDRAWAL (NO downward slash arc!)
        dict(
            cell_x=-5.0, tdx=1.5, tdy=1.5, tdeg=4.0, pdx=3.5, pdy=-0.3,
            rear_foot=(-7.5, 0, False, False), front_foot=(8.0, 0, False, False),
            skirt_l=-13.8, skirt_r=13.5, fold=0.30, wave=-1.2, arch=58,
            far_arm=((52, 46), (48, 53), (45, 51), "jianzhi", (-0.5, -0.2)),
            near_arm=((47, 47), (41, 55), (51, 54), "grip", None),
            sword=((51, 54), (80, 54), 1.95, (-9, 4)),
            order=("far_arm", "body", "sword", "near_arm"),
            retract=((58, 54), (85, 54), 115),
        ),
        # F5: 收步归架 — clean poised neutral stance bridging into idle/move
        dict(
            cell_x=0.0, tdx=0.0, tdy=0.0, tdeg=-1.0, pdx=1.5, pdy=0.0,
            rear_foot=(-4.0, 0, False, False), front_foot=(4.5, 0, False, False),
            skirt_l=-10.8, skirt_r=10.4, fold=0.05, wave=-0.4, arch=None,
            far_arm=((53, 46), (55, 54), (56, 61), "jianzhi", (0.2, 1.0)),
            near_arm=((47, 46), (43, 55), (42, 62), "grip", None),
            sword=((42, 62), (20, 74), 1.9, (6, -5)),
            order=("far_arm", "body", "sword", "near_arm"),
        ),
    ]

    # ------------------------------------------------------------------
    # SE (Front-Right 3/4 -> exact mirror to SW)
    # ------------------------------------------------------------------
    specs["se"] = [
        # F0: 收腰斜藏 — sword tucked at left-hip aimed DIAGONALLY DOWN-RIGHT toward SE enemy!
        dict(
            cell_x=-2.0, tdx=-1.0, tdy=1.5, tdeg=-5.0, pdx=2.0, pdy=0.3,
            rear_foot=(-5.5, -1, False, False), front_foot=(5.5, 1, False, False),
            skirt_l=-12.5, skirt_r=12.5, fold=-0.20, wave=0.5, arch=56,
            far_arm=((58, 46), (64, 51), (69, 52), "jianzhi", (0.9, 0.35)),
            near_arm=((43, 46), (36, 54), (44, 57), "grip", None),
            sword=((44, 57), (70, 66), 1.95, (-8, -3)),
            order=("body", "far_arm", "sword", "near_arm"),
        ),
        # F1: 蓄劲压身 — deep spring pull-back along SE diagonal line, front boot lifts, tip glint!
        dict(
            cell_x=-2.0, tdx=-3.0, tdy=2.0, tdeg=-9.0, pdx=4.5, pdy=-0.2,
            rear_foot=(-7.0, -1, False, False), front_foot=(7.0, -3.0, False, True),
            skirt_l=-13.8, skirt_r=13.2, fold=-0.40, wave=1.1, arch=57,
            far_arm=((58, 46), (65, 50), (72, 52), "jianzhi", (0.92, 0.35)),
            near_arm=((43, 46), (32, 53), (40, 56), "grip", None),
            sword=((40, 56), (66, 65), 2.0, (-9, -3)),
            order=("body", "far_arm", "sword", "near_arm"),
            glint=(66, 65, 4),
        ),
        # F2: 箭步斜刺 (HIT FRAME) — EXPLOSIVE SE DIAGONAL BOW-STANCE THRUST!
        dict(
            cell_x=-9.0, tdx=4.0, tdy=4.0, tdeg=13.0, pdx=-7.5, pdy=1.0,
            rear_foot=(-10.5, -1, True, False), front_foot=(11.5, 1, False, False),
            skirt_l=-16.5, skirt_r=16.5, fold=0.65, wave=2.1, arch=62,
            far_arm=((43, 46), (34, 49), (28, 39), "jianzhi", (-0.85, -0.65)),
            near_arm=((56, 47), (63, 53), (70, 57), "grip", None),
            sword=((70, 57), (98, 67), 2.05, (-11, -5)),
            order=("far_arm", "body", "sword", "near_arm"),
            cone=((72, 58), (99, 68), 5.0, 180, True),
            glint=(97, 67, 5),
            dust=(41, 89, -1),
        ),
        # F3: 透阵极刺
        dict(
            cell_x=-10.0, tdx=5.0, tdy=4.0, tdeg=15.0, pdx=-8.5, pdy=1.2,
            rear_foot=(-11.5, -1, True, False), front_foot=(12.5, 1, False, False),
            skirt_l=-17.5, skirt_r=17.5, fold=0.75, wave=2.3, arch=63,
            far_arm=((43, 46), (33, 48), (26, 38), "jianzhi", (-0.9, -0.65)),
            near_arm=((56, 47), (64, 53), (72, 57), "grip", None),
            sword=((72, 57), (101, 67), 2.0, (-12, -4)),
            order=("far_arm", "body", "sword", "near_arm"),
            cone=((75, 58), (102, 68), 3.6, 120, False),
            glint=(100, 67, 5),
        ),
        # F4: 直线抽剑 — straight diagonal retraction back along SE line!
        dict(
            cell_x=-4.0, tdx=1.5, tdy=1.5, tdeg=4.0, pdx=3.0, pdy=-0.3,
            rear_foot=(-7.0, -1, False, False), front_foot=(8.0, 1, False, False),
            skirt_l=-14.0, skirt_r=14.0, fold=0.28, wave=-1.2, arch=58,
            far_arm=((57, 47), (61, 54), (63, 59), "jianzhi", (0.4, 0.8)),
            near_arm=((44, 47), (43, 56), (52, 59), "grip", None),
            sword=((52, 59), (78, 69), 1.95, (-8, -4)),
            order=("body", "far_arm", "sword", "near_arm"),
            retract=((57, 61), (82, 71), 110),
        ),
        # F5: 收步归架
        dict(
            cell_x=0.0, tdx=0.0, tdy=0.0, tdeg=-1.0, pdx=1.5, pdy=0.0,
            rear_foot=(-4.5, 0, False, False), front_foot=(4.5, 0, False, False),
            skirt_l=-11.6, skirt_r=11.8, fold=0.04, wave=-0.3, arch=None,
            far_arm=((58, 46), (60, 55), (61, 62), "jianzhi", (0.2, 1.0)),
            near_arm=((43, 46), (40, 55), (39, 62), "grip", None),
            sword=((39, 62), (21, 76), 1.9, (6, -5)),
            order=("body", "far_arm", "sword", "near_arm"),
        ),
    ]

    # ------------------------------------------------------------------
    # S (Front View facing viewer — PURE FORWARD-DOWNWARD THRUST!)
    # ------------------------------------------------------------------
    specs["s"] = [
        # F0: 收腰藏剑 — sword tucked cleanly at right hip pointing straight down-forward toward viewer
        dict(
            cell_x=0.0, tdx=0.0, tdy=1.5, tdeg=-3.0, pdx=1.5, pdy=0.3,
            rear_foot=(-6.5, -1, False, False), front_foot=(6.5, 0, False, False),
            skirt_l=-14.8, skirt_r=14.8, fold=-0.15, wave=0.5, arch=56,
            far_arm=((59, 46), (65, 52), (63, 58), "jianzhi", (-0.2, 0.95)),
            near_arm=((41, 46), (34, 52), (38, 56), "grip", None),
            sword=((38, 56), (43, 78), 1.95, (-3, -8)),
            order=("body", "far_arm", "sword", "near_arm"),
        ),
        # F1: 蓄劲压身 — coiled hip-chamber draw back, front boot lifts, tip glint aimed straight forward!
        dict(
            cell_x=0.0, tdx=-1.5, tdy=2.0, tdeg=-6.0, pdx=3.5, pdy=-0.2,
            rear_foot=(-7.5, -1, False, False), front_foot=(7.0, -3.5, False, True),
            skirt_l=-15.8, skirt_r=15.5, fold=-0.32, wave=1.0, arch=57,
            far_arm=((59, 46), (66, 50), (65, 57), "jianzhi", (-0.1, 0.95)),
            near_arm=((41, 46), (32, 49), (37, 52), "grip", None),
            sword=((37, 52), (43, 74), 2.0, (-3, -9)),
            order=("body", "far_arm", "sword", "near_arm"),
            glint=(43, 74, 4),
        ),
        # F2: 箭步前刺 (HIT FRAME) — EXPLOSIVE STRAIGHT-DOWNWARD FRONT THRUST TOWARD VIEWER!
        # Bold foreshortened center-forward thrust with piercing ring & tip flash (ZERO circular slash!)
        dict(
            cell_x=0.0, tdx=1.5, tdy=4.0, tdeg=6.0, pdx=-5.0, pdy=1.0,
            rear_foot=(-10.0, -2, False, True), front_foot=(9.0, 2, False, False),
            skirt_l=-18.5, skirt_r=18.5, fold=0.45, wave=2.2, arch=59,
            far_arm=((60, 46), (68, 49), (74, 39), "jianzhi", (0.8, -0.7)),
            near_arm=((41, 47), (44, 55), (48, 62), "grip", None),
            sword=((48, 62), (51, 91), 2.2, (-4, -10)),
            order=("far_arm", "body", "sword", "near_arm"),
            cone=((48, 65), (51, 92), 5.4, 185, True),
            glint=(51, 91, 5),
            dust=(40, 89, -1),
        ),
        # F3: 透阵极刺 — Peak forward piercing extension
        dict(
            cell_x=0.0, tdx=2.0, tdy=4.0, tdeg=7.0, pdx=-6.0, pdy=1.2,
            rear_foot=(-10.5, -2, False, True), front_foot=(9.5, 2, False, False),
            skirt_l=-19.0, skirt_r=19.0, fold=0.52, wave=2.4, arch=60,
            far_arm=((60, 46), (69, 48), (76, 38), "jianzhi", (0.85, -0.7)),
            near_arm=((41, 47), (44, 56), (49, 64), "grip", None),
            sword=((49, 64), (52, 93), 2.15, (-4, -11)),
            order=("far_arm", "body", "sword", "near_arm"),
            cone=((49, 68), (52, 93), 4.0, 125, False),
            glint=(52, 92, 5),
        ),
        # F4: 直线抽剑 — straight vertical pull-back retraction (NO slash!)
        dict(
            cell_x=0.0, tdx=0.5, tdy=1.5, tdeg=2.0, pdx=2.5, pdy=-0.3,
            rear_foot=(-7.5, 0, False, False), front_foot=(7.5, 0, False, False),
            skirt_l=-16.0, skirt_r=16.0, fold=0.18, wave=-1.1, arch=58,
            far_arm=((59, 46), (65, 53), (65, 60), "jianzhi", (0.1, 0.9)),
            near_arm=((41, 47), (37, 54), (42, 58), "grip", None),
            sword=((42, 58), (45, 83), 1.95, (-3, -8)),
            order=("body", "far_arm", "sword", "near_arm"),
            retract=((43, 64), (46, 86), 110),
        ),
        # F5: 收步归架
        dict(
            cell_x=0.0, tdx=0.0, tdy=0.0, tdeg=0.0, pdx=1.0, pdy=0.0,
            rear_foot=(-5.5, 0, False, False), front_foot=(5.5, 0, False, False),
            skirt_l=-13.8, skirt_r=13.8, fold=0.0, wave=-0.2, arch=None,
            far_arm=((59, 46), (62, 55), (62, 62), "jianzhi", (0.0, 1.0)),
            near_arm=((41, 46), (38, 55), (38, 62), "grip", None),
            sword=((38, 62), (23, 79), 1.9, (5, -5)),
            order=("body", "far_arm", "sword", "near_arm"),
        ),
    ]

    # ------------------------------------------------------------------
    # NE (Back-Right 3/4 -> exact mirror to NW)
    # ------------------------------------------------------------------
    specs["ne"] = [
        # F0: 收腰斜藏 — tucked at right hip aimed diagonally UP-RIGHT toward NE enemy!
        dict(
            cell_x=-2.0, tdx=-1.0, tdy=1.5, tdeg=-5.0, pdx=2.0, pdy=0.3,
            rear_foot=(-5.5, 1, False, False), front_foot=(5.5, -1, False, False),
            skirt_l=-12.5, skirt_r=12.5, fold=-0.20, wave=0.4, arch=51,
            far_arm=((37, 46), (31, 52), (28, 55), "jianzhi", (-0.8, 0.3)),
            near_arm=((54, 46), (58, 55), (62, 53), "grip", None),
            sword=((62, 53), (86, 42), 1.9, (-8, 5)),
            order=("sword", "near_arm", "body", "far_arm"),
        ),
        # F1: 蓄劲压身 — deep spring pull-back at right hip, front boot lifts, tip glint aimed NE!
        dict(
            cell_x=-2.0, tdx=-3.0, tdy=2.0, tdeg=-9.0, pdx=4.5, pdy=-0.2,
            rear_foot=(-7.0, 1, False, False), front_foot=(7.0, -4.0, False, True),
            skirt_l=-13.8, skirt_r=13.2, fold=-0.40, wave=1.1, arch=52,
            far_arm=((37, 46), (30, 50), (24, 45), "jianzhi", (-0.85, -0.45)),
            near_arm=((54, 46), (55, 56), (59, 54), "grip", None),
            sword=((59, 54), (83, 43), 1.95, (-9, 6)),
            order=("sword", "near_arm", "body", "far_arm"),
            glint=(83, 43, 4),
        ),
        # F2: 箭步斜刺 (HIT FRAME) — EXPLOSIVE NE DIAGONAL THRUST!
        dict(
            cell_x=-8.0, tdx=4.0, tdy=3.5, tdeg=14.0, pdx=-7.5, pdy=1.0,
            rear_foot=(-11.0, 1, True, False), front_foot=(11.5, -1, False, False),
            skirt_l=-17.0, skirt_r=16.5, fold=0.68, wave=2.1, arch=57,
            far_arm=((37, 46), (29, 50), (22, 40), "jianzhi", (-0.85, -0.65)),
            near_arm=((54, 46), (63, 44), (71, 41), "grip", None),
            sword=((71, 41), (99, 29), 2.0, (-11, 5)),
            order=("sword", "near_arm", "body", "far_arm"),
            cone=((73, 40), (100, 29), 4.8, 180, True),
            glint=(98, 29, 5),
            dust=(35, 90, -1),
        ),
        # F3: 透阵极刺
        dict(
            cell_x=-9.0, tdx=5.0, tdy=3.5, tdeg=16.0, pdx=-8.5, pdy=1.2,
            rear_foot=(-12.0, 1, True, False), front_foot=(12.5, -1, False, False),
            skirt_l=-18.0, skirt_r=17.0, fold=0.76, wave=2.3, arch=58,
            far_arm=((37, 46), (28, 49), (20, 39), "jianzhi", (-0.9, -0.65)),
            near_arm=((54, 46), (64, 44), (73, 40), "grip", None),
            sword=((73, 40), (101, 28), 1.95, (-12, 6)),
            order=("sword", "near_arm", "body", "far_arm"),
            cone=((76, 39), (102, 28), 3.6, 120, False),
            glint=(100, 28, 5),
        ),
        # F4: 直线抽剑 — pure straight diagonal NE retraction!
        dict(
            cell_x=-4.0, tdx=1.5, tdy=1.5, tdeg=4.0, pdx=3.0, pdy=-0.3,
            rear_foot=(-7.5, 1, False, False), front_foot=(8.0, -1, False, False),
            skirt_l=-14.0, skirt_r=14.0, fold=0.28, wave=-1.2, arch=53,
            far_arm=((37, 46), (32, 54), (30, 60), "jianzhi", (-0.4, 0.8)),
            near_arm=((54, 46), (59, 52), (64, 49), "grip", None),
            sword=((64, 49), (89, 38), 1.9, (-8, 5)),
            order=("sword", "near_arm", "body", "far_arm"),
            retract=((69, 47), (93, 36), 110),
        ),
        # F5: 收步归架
        dict(
            cell_x=0.0, tdx=0.0, tdy=0.0, tdeg=-1.0, pdx=1.5, pdy=0.0,
            rear_foot=(-4.5, 0, False, False), front_foot=(4.5, 0, False, False),
            skirt_l=-11.8, skirt_r=11.6, fold=0.04, wave=-0.3, arch=None,
            far_arm=((37, 46), (34, 55), (34, 62), "jianzhi", (-0.1, 1.0)),
            near_arm=((54, 46), (57, 55), (58, 62), "grip", None),
            sword=((58, 62), (78, 73), 1.9, (-6, -4)),
            order=("sword", "near_arm", "body", "far_arm"),
        ),
    ]

    # ------------------------------------------------------------------
    # N (Back View facing away — PURE UPWARD-NORTH THRUST!)
    # ------------------------------------------------------------------
    specs["n"] = [
        # F0: 收腰藏剑 — sword tucked at right hip aimed straight UP-NORTH!
        dict(
            cell_x=0.0, tdx=0.5, tdy=1.5, tdeg=3.0, pdx=-1.5, pdy=0.3,
            rear_foot=(-6.5, 1, False, False), front_foot=(6.5, -1, False, False),
            skirt_l=-14.8, skirt_r=14.8, fold=0.15, wave=0.5, arch=52,
            far_arm=((36, 46), (29, 52), (27, 57), "jianzhi", (-0.5, 0.8)),
            near_arm=((55, 46), (60, 55), (61, 52), "grip", None),
            sword=((61, 52), (68, 28), 1.95, (-3, 9)),
            order=("sword", "near_arm", "body", "far_arm"),
        ),
        # F1: 蓄劲压身 — coiled right-hip chamber pull-back, front boot lifts, tip glint aimed NORTH!
        dict(
            cell_x=0.0, tdx=1.5, tdy=2.0, tdeg=6.0, pdx=-3.5, pdy=-0.2,
            rear_foot=(-7.5, 1, False, False), front_foot=(7.0, -4.0, False, True),
            skirt_l=-15.5, skirt_r=15.8, fold=0.32, wave=1.1, arch=52,
            far_arm=((36, 46), (29, 50), (24, 45), "jianzhi", (-0.8, -0.4)),
            near_arm=((55, 46), (59, 57), (60, 54), "grip", None),
            sword=((60, 54), (67, 30), 2.0, (-3, 10)),
            order=("sword", "near_arm", "body", "far_arm"),
            glint=(67, 30, 4),
        ),
        # F2: 箭步北刺 (HIT FRAME) — EXPLOSIVE STRAIGHT-NORTH THRUST past right shoulder!
        dict(
            cell_x=-2.0, tdx=-1.5, tdy=3.5, tdeg=-7.0, pdx=5.0, pdy=1.0,
            rear_foot=(-10.0, 2, False, True), front_foot=(9.5, -2, False, False),
            skirt_l=-18.5, skirt_r=18.5, fold=-0.52, wave=2.2, arch=55,
            far_arm=((36, 46), (27, 48), (21, 38), "jianzhi", (-0.85, -0.65)),
            near_arm=((55, 46), (62, 41), (66, 34), "grip", None),
            sword=((66, 34), (71, 6), 2.05, (-3, 11)),
            order=("sword", "near_arm", "body", "far_arm"),
            cone=((66, 32), (71, 5), 4.8, 180, True),
            glint=(71, 6, 5),
            dust=(36, 90, -1),
        ),
        # F3: 透阵极刺 — Peak straight-north extension
        dict(
            cell_x=-2.0, tdx=-2.0, tdy=3.5, tdeg=-8.0, pdx=6.0, pdy=1.2,
            rear_foot=(-10.5, 2, False, True), front_foot=(10.5, -2, False, False),
            skirt_l=-19.0, skirt_r=19.0, fold=-0.60, wave=2.4, arch=56,
            far_arm=((36, 46), (26, 47), (19, 37), "jianzhi", (-0.9, -0.65)),
            near_arm=((55, 46), (62, 40), (67, 32), "grip", None),
            sword=((67, 32), (72, 4), 2.0, (-3, 12)),
            order=("sword", "near_arm", "body", "far_arm"),
            cone=((67, 29), (72, 4), 3.6, 120, False),
            glint=(72, 4, 5),
        ),
        # F4: 直线抽剑 — pure straight-line pull-back from North thrust!
        dict(
            cell_x=-1.0, tdx=-0.5, tdy=1.5, tdeg=-2.0, pdx=-2.5, pdy=-0.3,
            rear_foot=(-7.5, 0, False, False), front_foot=(7.5, 0, False, False),
            skirt_l=-16.0, skirt_r=16.0, fold=-0.18, wave=-1.1, arch=52,
            far_arm=((36, 46), (30, 53), (29, 60), "jianzhi", (-0.3, 0.9)),
            near_arm=((55, 46), (60, 52), (63, 47), "grip", None),
            sword=((63, 47), (69, 21), 1.95, (-3, 9)),
            order=("sword", "near_arm", "body", "far_arm"),
            retract=((64, 42), (70, 17), 110),
        ),
        # F5: 收步归架
        dict(
            cell_x=0.0, tdx=0.0, tdy=0.0, tdeg=0.0, pdx=-1.0, pdy=0.0,
            rear_foot=(-5.5, 0, False, False), front_foot=(5.5, 0, False, False),
            skirt_l=-13.8, skirt_r=13.8, fold=0.0, wave=-0.2, arch=None,
            far_arm=((36, 46), (33, 55), (33, 62), "jianzhi", (0.0, 1.0)),
            near_arm=((55, 46), (58, 55), (58, 62), "grip", None),
            sword=((58, 62), (74, 77), 1.9, (-5, -4)),
            order=("sword", "near_arm", "body", "far_arm"),
        ),
    ]

    return specs


def render_sheng_attack_frame(armless_upper, direction, pose):
    """Compose one full-body pure-thrust 武生 attack frame."""
    belt_cx, belt_xl, belt_xr, belt_bot_y, _, _ = WAIST_SPEC[direction]
    cx_shift = pose.get("cell_x", 0.0)
    tdx, tdy, tdeg = pose["tdx"], pose["tdy"], pose["tdeg"]
    back_view = direction in ("n", "ne")

    # 1. Dynamic Opera Boots Layer
    boot_far_raw = bytearray(CW * CH * 4)
    rx_off, ry_off, r_heel, r_lift = pose["rear_foot"]
    draw_peeking_opera_boot(
        boot_far_raw,
        belt_cx + cx_shift + rx_off,
        GROUND_Y + ry_off,
        direction,
        is_near=False,
        heel_up=r_heel,
        lifted=r_lift,
        back_view=back_view,
    )
    boot_far = add_1px_ink_outline(boot_far_raw)

    boot_near_raw = bytearray(CW * CH * 4)
    fx_off, fy_off, f_heel, f_lift = pose["front_foot"]
    draw_peeking_opera_boot(
        boot_near_raw,
        belt_cx + cx_shift + fx_off,
        GROUND_Y + fy_off,
        direction,
        is_near=True,
        heel_up=f_heel,
        lifted=f_lift,
        back_view=back_view,
    )
    boot_near = add_1px_ink_outline(boot_near_raw)

    # 2. Wide Billowing Armored Battle-Skirt anchored under waist belt
    robe_raw = bytearray(CW * CH * 4)
    top_xl = belt_xl + cx_shift + tdx - (0.8 if tdeg > 8 else 0.0)
    top_xr = belt_xr + cx_shift + tdx + (0.8 if tdeg > 8 else 0.0)
    top_y = belt_bot_y + 1 + int(round(tdy))
    hem_y = 83.2 + (0.4 if tdy >= 3 else (-0.6 if tdy < 0 else 0.0))
    bot_xl = belt_cx + cx_shift + pose["skirt_l"] + tdx * 0.45
    bot_xr = belt_cx + cx_shift + pose["skirt_r"] + tdx * 0.45
    arch_x = (pose["arch"] + cx_shift) if pose["arch"] is not None else None
    draw_unified_opera_battle_robe(
        robe_raw,
        top_xl,
        top_xr,
        top_y,
        hem_y,
        bot_xl,
        bot_xr,
        direction,
        fold_bias=pose["fold"],
        arch_x=arch_x,
        hem_wave=pose["wave"],
    )
    robe_layer = add_2px_ink_outline(robe_raw)

    # 3. Single-pass Waist-Rotated Upper Torso + Continuous Whip-Inertia Pheasant Plumes
    upper_layer = transform_upper_body(
        armless_upper,
        belt_cx,
        belt_bot_y,
        cx_shift + tdx,
        tdy,
        tdeg,
        pose["pdx"],
        pose["pdy"],
    )

    body_layer = bytearray(CW * CH * 4)
    composite_layer(body_layer, boot_far)
    composite_layer(body_layer, boot_near)
    composite_layer(body_layer, robe_layer)
    composite_layer(body_layer, upper_layer)

    # 4. Chunky Articulated Far Arm (剑指) & Near Arm (Sword Arm) + Full-Length Cold-Steel Jian
    def build_arm(arm_spec, is_near):
        sh0, el0, hand0, mode, jdir = arm_spec
        sh = rot_pt(sh0[0], sh0[1], belt_cx, belt_bot_y, cx_shift + tdx, tdy, tdeg)
        el = (el0[0] + cx_shift + tdx * 0.65, el0[1] + tdy * 0.65)
        hand = (hand0[0] + cx_shift + tdx * 0.45, hand0[1] + tdy * 0.45)
        return draw_armored_arm_layer(sh, el, hand, mode=mode, is_near=is_near, jianzhi_dir=jdir), hand

    far_arm_layer, _ = build_arm(pose["far_arm"], is_near=False)
    near_arm_layer, exact_hand = build_arm(pose["near_arm"], is_near=True)

    sw_hilt0, sw_tip0, bw, tassel = pose["sword"]
    sw_dx = exact_hand[0] - sw_hilt0[0]
    sw_dy = exact_hand[1] - sw_hilt0[1]
    sw_tip = (sw_tip0[0] + sw_dx, sw_tip0[1] + sw_dy)
    sword_layer = draw_sword_layer(exact_hand, sw_tip, blade_w=bw, tassel_vec=tassel)

    layers = {
        "body": body_layer,
        "far_arm": far_arm_layer,
        "near_arm": near_arm_layer,
        "sword": sword_layer,
    }

    canvas = bytearray(CW * CH * 4)
    for key in pose["order"]:
        composite_layer(canvas, layers[key])

    # 5. Pure Linear Piercing Thrust Cone / Sonic Ring, Retraction Streaks, Tip Glint & Step Dust
    if "cone" in pose:
        ws, we, whw, wpk, wring = pose["cone"]
        draw_piercing_cone(
            canvas,
            (ws[0] + sw_dx, ws[1] + sw_dy),
            (we[0] + sw_dx, we[1] + sw_dy),
            half_w=whw,
            alpha_peak=wpk,
            with_ring=wring,
        )
    if "retract" in pose:
        rs, re, rpk = pose["retract"]
        draw_retract_streaks(
            canvas,
            (rs[0] + sw_dx, rs[1] + sw_dy),
            (re[0] + sw_dx, re[1] + sw_dy),
            alpha_peak=rpk,
        )
    if "glint" in pose:
        gx, gy, gr = pose["glint"]
        draw_star_glint(canvas, gx + sw_dx, gy + sw_dy, radius=gr)
    if "dust" in pose:
        dx0, dy0, ddir = pose["dust"]
        add_step_dust(canvas, CW, CH, dx0 + cx_shift, dy0, ddir, (176, 184, 196, 175))

    return clean_speckles(canvas, CW, CH, min_comp_size=6)


def main():
    png_path = "assets/sprites/player_sheng_cel.png"
    json_path = "assets/sprites/player_sheng_cel.json"

    w, h, atlas = read_png_rgba(png_path)
    with open(json_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    by_name = {entry["filename"]: entry for entry in meta["frames"]}

    base_dirs = ("e", "se", "s", "ne", "n")
    armless = {}
    for d in base_dirs:
        fr0 = by_name[f"idle_{d}_01.png"]["frame"]
        idle_cell = crop_cell(atlas, w, int(fr0["x"]), int(fr0["y"]), CW, CH)
        armless[d] = extract_clean_armless_upper_body(idle_cell, d)

    specs = build_pose_specs()
    mirror_map = {"e": "w", "se": "sw", "ne": "nw"}

    for d in base_dirs:
        rendered = []
        for fi in range(6):
            cell = render_sheng_attack_frame(armless[d], d, specs[d][fi])
            rendered.append(cell)
            entry = by_name[f"attack_{d}_{fi + 1:02d}.png"]
            fr = entry["frame"]
            blit_cell(atlas, w, int(fr["x"]), int(fr["y"]), CW, CH, cell)
            entry["duration"] = TARGET_DURATIONS[fi]

        if d in mirror_map:
            md = mirror_map[d]
            for fi in range(6):
                m_cell = flip_h(rendered[fi], CW, CH)
                entry = by_name[f"attack_{md}_{fi + 1:02d}.png"]
                fr = entry["frame"]
                blit_cell(atlas, w, int(fr["x"]), int(fr["y"]), CW, CH, m_cell)
                entry["duration"] = TARGET_DURATIONS[fi]

    write_png_rgba(png_path, w, h, atlas)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print("Reconstructed player_sheng 8-direction 6-frame PURE THRUST (刺击) attack animations cleanly.")


if __name__ == "__main__":
    main()
