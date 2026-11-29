#!/usr/bin/env python3
"""
Comprehensive Character Frame Animation Optimizer for Ink Night (墨夜点灯人).

Polishes & repairs all non-attack animations across all 10 units while preserving
the newly redesigned v3 attack_* animations and strictly enforcing the Ink Night
Zero-Vermilion Palette Lock:
  - Heroes (player_mortal, player_sheng, player_dan):
      * idle_*  (8 dirs x 4f): clean speckles, anatomical breathing, lantern halo/embers,
                               pheasant feather sway + blade glint, silk-sleeve ripple.
      * move_*  (8 dirs x 8f): fix glitched frames, backwards-facing frames, & vanishing
                               swords; add smooth gait bounce, secondary motion, & foot dust.
      * flip_*  (8 dirs x 6f): replace homogenized dotted cyan oval with direction-aware
                               360° opera spin & bespoke hero aura ribbons (gold ember veil,
                               silver-ink blade vortex, celadon-pearl water-sleeve spiral).
      * hit_*   (8 dirs x 2f): real knockback lean/squash recoil + crisp rim highlight + impact spark.
      * death_* (8 dirs x 3f): knee-drop collapse -> slumped ink unravel -> grounded ink pool
                               with bespoke rising embers / ink feathers / jade petals.
  - Enemies & Boss (7 units, 4 dirs):
      * boss_magistrate move_e/move_w: fix disappearing vermilion brush on frames 1,2,3,5.
      * All 7 enemies/Boss hit_* & death_*: replace flat white/blue flash & TV-static death
        with expressive recoil kinematics and poetic ink-wash collapse & dissolution.
"""

import json
import math
import os
import struct
import zlib
from collections import defaultdict, deque

# ============================================================================
# Pure-Python PNG I/O
# ============================================================================

def read_png_rgba(path):
    with open(path, "rb") as f:
        data = f.read()
    pos = 8
    w = h = 0
    idat = bytearray()
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if ctype == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", chunk[:10])
            assert bd == 8 and ct == 6, f"{path}: expected 8-bit RGBA"
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    raw = zlib.decompress(bytes(idat))
    stride = w * 4
    out = bytearray(h * stride)
    for y in range(h):
        ft = raw[y * (stride + 1)]
        row = raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)]
        dst = y * stride
        for x in range(stride):
            a = out[dst + x - 4] if x >= 4 else 0
            b = out[dst - stride + x] if y > 0 else 0
            c = out[dst - stride + x - 4] if (y > 0 and x >= 4) else 0
            v = row[x]
            if ft == 0:
                p = v
            elif ft == 1:
                p = (v + a) & 0xFF
            elif ft == 2:
                p = (v + b) & 0xFF
            elif ft == 3:
                p = (v + ((a + b) >> 1)) & 0xFF
            elif ft == 4:
                pa = abs(b - c)
                pb = abs(a - c)
                pc = abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                p = (v + pr) & 0xFF
            else:
                raise ValueError(f"Unknown PNG filter {ft}")
            out[dst + x] = p
    return w, h, out


def write_png_rgba(path, w, h, rgba):
    def make_chunk(ct, data):
        return (
            struct.pack(">I", len(data))
            + ct
            + data
            + struct.pack(">I", zlib.crc32(ct + data) & 0xFFFFFFFF)
        )
    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y * stride:(y + 1) * stride])
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(make_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(make_chunk(b"IDAT", zlib.compress(bytes(raw), 6)))
        f.write(make_chunk(b"IEND", b""))


# ============================================================================
# Cell Buffer & Pixel-Art Primitives
# ============================================================================

BAYER4 = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]


def crop_cell(sheet, sw, x, y, cw, ch):
    buf = bytearray(cw * ch * 4)
    for row in range(ch):
        src = ((y + row) * sw + x) * 4
        dst = row * cw * 4
        buf[dst:dst + cw * 4] = sheet[src:src + cw * 4]
    return buf


def blit_cell(sheet, sw, x, y, cw, ch, buf):
    for row in range(ch):
        dst = ((y + row) * sw + x) * 4
        src = row * cw * 4
        sheet[dst:dst + cw * 4] = buf[src:src + cw * 4]


def flip_h(buf, cw, ch):
    out = bytearray(cw * ch * 4)
    for y in range(ch):
        for x in range(cw):
            si = (y * cw + (cw - 1 - x)) * 4
            di = (y * cw + x) * 4
            out[di:di + 4] = buf[si:si + 4]
    return out


def get_bbox(buf, cw, ch, alpha_min=20):
    minx, miny, maxx, maxy = cw, ch, -1, -1
    cx_sum = 0
    cnt = 0
    for y in range(ch):
        for x in range(cw):
            if buf[(y * cw + x) * 4 + 3] >= alpha_min:
                cnt += 1
                cx_sum += x
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
    if cnt == 0:
        return (cw // 2, ch // 2, cw // 2, ch - 6, cw // 2, 0)
    return (minx, miny, maxx, maxy, cx_sum / cnt, cnt)


def clean_speckles(buf, cw, ch, min_comp_size=12):
    """Remove isolated tiny floating 1..11px dust specks disconnected from body."""
    out = bytearray(buf)
    visited = bytearray(cw * ch)
    for y in range(ch):
        for x in range(cw):
            idx = y * cw + x
            if visited[idx] or out[idx * 4 + 3] < 20:
                continue
            comp = []
            q = deque([(x, y)])
            visited[idx] = 1
            while q:
                px, py = q.popleft()
                comp.append((px, py))
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)):
                    nx, ny = px + dx, py + dy
                    if 0 <= nx < cw and 0 <= ny < ch:
                        nidx = ny * cw + nx
                        if not visited[nidx] and out[nidx * 4 + 3] >= 20:
                            visited[nidx] = 1
                            q.append((nx, ny))
            if len(comp) < min_comp_size:
                for px, py in comp:
                    di = (py * cw + px) * 4
                    out[di:di + 4] = b"\x00\x00\x00\x00"
    return out


def set_px(buf, cw, ch, x, y, r, g, b, a=255):
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < cw and 0 <= iy < ch and a > 0:
        di = (iy * cw + ix) * 4
        if a >= 255 or buf[di + 3] == 0:
            buf[di] = max(0, min(255, int(r)))
            buf[di + 1] = max(0, min(255, int(g)))
            buf[di + 2] = max(0, min(255, int(b)))
            buf[di + 3] = max(0, min(255, int(a)))
        else:
            fa = a / 255.0
            ba = buf[di + 3] / 255.0
            oa = fa + ba * (1.0 - fa)
            if oa > 0:
                buf[di] = int((r * fa + buf[di] * ba * (1.0 - fa)) / oa)
                buf[di + 1] = int((g * fa + buf[di + 1] * ba * (1.0 - fa)) / oa)
                buf[di + 2] = int((b * fa + buf[di + 2] * ba * (1.0 - fa)) / oa)
                buf[di + 3] = int(min(255, oa * 255))


def blend_over(dst, src, cw, ch, ox=0, oy=0):
    """Alpha-composite src onto dst at integer offset (ox, oy)."""
    for y in range(ch):
        dy = y + oy
        if dy < 0 or dy >= ch:
            continue
        for x in range(cw):
            dx = x + ox
            if dx < 0 or dx >= cw:
                continue
            si = (y * cw + x) * 4
            sa = src[si + 3]
            if sa == 0:
                continue
            set_px(dst, cw, ch, dx, dy, src[si], src[si + 1], src[si + 2], sa)


def draw_disc(buf, cw, ch, cx, cy, rad, col, dither=1.0):
    r, g, b, a = col
    ir = int(math.ceil(rad))
    for dy in range(-ir, ir + 1):
        for dx in range(-ir, ir + 1):
            if dx * dx + dy * dy <= rad * rad + 0.15:
                px, py = int(round(cx + dx)), int(round(cy + dy))
                if 0 <= px < cw and 0 <= py < ch:
                    if dither >= 0.99 or (BAYER4[py & 3][px & 3] / 16.0) < dither:
                        set_px(buf, cw, ch, px, py, r, g, b, a)


def draw_ellipse_fill(buf, cw, ch, cx, cy, rx, ry, col, dither=1.0):
    r, g, b, a = col
    irx = int(math.ceil(rx))
    iry = int(math.ceil(ry))
    for dy in range(-iry, iry + 1):
        for dx in range(-irx, irx + 1):
            nx = dx / max(rx, 0.5)
            ny = dy / max(ry, 0.5)
            d2 = nx * nx + ny * ny
            if d2 <= 1.0:
                px, py = int(round(cx + dx)), int(round(cy + dy))
                if 0 <= px < cw and 0 <= py < ch:
                    falloff = dither * (1.0 - 0.35 * d2)
                    if falloff >= 0.98 or (BAYER4[py & 3][px & 3] / 16.0) < falloff:
                        set_px(buf, cw, ch, px, py, r, g, b, a)


def draw_line(buf, cw, ch, x0, y0, x1, y1, col, width=1.0, dither=1.0):
    dist = max(abs(x1 - x0), abs(y1 - y0))
    steps = max(1, int(math.ceil(dist * 2.0)))
    rad = max(0.0, (width - 1.0) * 0.5)
    for i in range(steps + 1):
        t = i / steps
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t
        if rad <= 0.1:
            px, py = int(round(x)), int(round(y))
            if 0 <= px < cw and 0 <= py < ch:
                if dither >= 0.99 or (BAYER4[py & 3][px & 3] / 16.0) < dither:
                    set_px(buf, cw, ch, px, py, col[0], col[1], col[2], col[3])
        else:
            draw_disc(buf, cw, ch, x, y, rad, col, dither)


def draw_arc_ribbon(buf, cw, ch, cx, cy, rx, ry, a0, a1, col_outer, col_core, width=2.2, steps=36, tilt=0.0):
    """Draw a smooth calligraphic pixel ribbon arc with tapered ends."""
    ct, st = math.cos(tilt), math.sin(tilt)
    pts = []
    for i in range(steps + 1):
        u = i / steps
        ang = a0 + (a1 - a0) * u
        lx = math.cos(ang) * rx
        ly = math.sin(ang) * ry
        px = cx + lx * ct - ly * st
        py = cy + lx * st + ly * ct
        pts.append((px, py, u))
    for i in range(len(pts) - 1):
        x0, y0, u0 = pts[i]
        x1, y1, u1 = pts[i + 1]
        taper = math.sin(math.pi * max(0.05, min(0.95, (u0 + u1) * 0.5)))
        w_out = max(1.0, width * (0.35 + 0.85 * taper))
        draw_line(buf, cw, ch, x0, y0, x1, y1, col_outer, width=w_out, dither=0.55 + 0.45 * taper)
    for i in range(len(pts) - 1):
        x0, y0, u0 = pts[i]
        x1, y1, u1 = pts[i + 1]
        taper = math.sin(math.pi * max(0.05, min(0.95, (u0 + u1) * 0.5)))
        if taper > 0.35:
            draw_line(buf, cw, ch, x0, y0, x1, y1, col_core, width=max(1.0, width * 0.45 * taper), dither=0.75 + 0.25 * taper)


def draw_star4(buf, cw, ch, cx, cy, rad, col_core, col_glow):
    draw_line(buf, cw, ch, cx - rad, cy, cx + rad, cy, col_glow, width=1.2)
    draw_line(buf, cw, ch, cx, cy - rad, cx, cy + rad, col_glow, width=1.2)
    r2 = max(1.0, rad * 0.55)
    draw_line(buf, cw, ch, cx - r2, cy, cx + r2, cy, col_core, width=1.0)
    draw_line(buf, cw, ch, cx, cy - r2, cx, cy + r2, col_core, width=1.0)
    set_px(buf, cw, ch, cx, cy, col_core[0], col_core[1], col_core[2], col_core[3])


def draw_petal(buf, cw, ch, x, y, ang, col_main, col_hi):
    dx = math.cos(ang) * 1.4
    dy = math.sin(ang) * 1.4
    set_px(buf, cw, ch, x, y, col_hi[0], col_hi[1], col_hi[2], col_hi[3])
    set_px(buf, cw, ch, x + dx, y + dy, col_main[0], col_main[1], col_main[2], col_main[3])
    set_px(buf, cw, ch, x - dx, y - dy, col_main[0], col_main[1], col_main[2], col_main[3])


# ============================================================================
# Anatomical Pixel-Art Warpers (Crisp Nearest-Neighbor, Foot-Anchored)
# ============================================================================

def warp_pose(buf, cw, ch, anchor_x, anchor_y, dx=0.0, dy=0.0, sx=1.0, sy=1.0,
              shear_x=0.0, tilt_deg=0.0, margin=2):
    """Transform sprite around (anchor_x, anchor_y) with auto-clamping inside cell."""
    minx, miny, maxx, maxy, _, cnt = get_bbox(buf, cw, ch)
    if cnt == 0:
        return bytearray(buf)
    rad = math.radians(tilt_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def fwd(x, y):
        lx = (x - anchor_x) * sx + (y - anchor_y) * shear_x
        ly = (y - anchor_y) * sy
        rx = lx * ca - ly * sa
        ry = lx * sa + ly * ca
        return (anchor_x + rx + dx, anchor_y + ry + dy)

    corners = [fwd(minx, miny), fwd(maxx, miny), fwd(minx, maxy), fwd(maxx, maxy)]
    cminx = min(c[0] for c in corners)
    cmaxx = max(c[0] for c in corners)
    cminy = min(c[1] for c in corners)
    cmaxy = max(c[1] for c in corners)

    adj_dx = dx
    adj_dy = dy
    if cminx < margin:
        adj_dx += (margin - cminx)
    elif cmaxx > cw - 1 - margin:
        adj_dx -= (cmaxx - (cw - 1 - margin))
    if cminy < margin:
        adj_dy += (margin - cminy)
    elif cmaxy > ch - 1 - margin:
        adj_dy -= (cmaxy - (ch - 1 - margin))

    out = bytearray(cw * ch * 4)
    inv_ca, inv_sa = math.cos(-rad), math.sin(-rad)
    inv_sx = 1.0 / max(abs(sx), 0.1) * (1.0 if sx >= 0 else -1.0)
    inv_sy = 1.0 / max(abs(sy), 0.1) * (1.0 if sy >= 0 else -1.0)

    for y in range(ch):
        ry = y - anchor_y - adj_dy
        for x in range(cw):
            rx = x - anchor_x - adj_dx
            lx = rx * inv_ca - ry * inv_sa
            ly = rx * inv_sa + ry * inv_ca
            sy_pos = ly * inv_sy
            sx_pos = (lx - sy_pos * shear_x) * inv_sx
            src_x = int(round(anchor_x + sx_pos))
            src_y = int(round(anchor_y + sy_pos))
            if 0 <= src_x < cw and 0 <= src_y < ch:
                si = (src_y * cw + src_x) * 4
                if buf[si + 3] >= 20:
                    di = (y * cw + x) * 4
                    out[di:di + 4] = buf[si:si + 4]
    return out


def warp_anatomical(buf, cw, ch, breath_dy=0.0, top_sway=0.0, mid_sway=0.0,
                    leg_shear=0.0, body_dy=0.0, body_lean=0.0):
    """
    Zone-aware pixel-art deformer:
      - Bottom 14% (feet): anchored firmly unless leg_shear / body_dy moves stride
      - Mid 14%..68% (skirt/sleeves/torso): gentle breath & silk ripple
      - Top 68%..100% (head/pheasant feathers): gentle wind sway & breathing rise
    """
    minx, miny, maxx, maxy, cx, cnt = get_bbox(buf, cw, ch)
    if cnt == 0:
        return bytearray(buf)
    h = max(1.0, float(maxy - miny))
    out = bytearray(cw * ch * 4)

    for y in range(ch):
        # normalized height from feet (0) to crown (1)
        u = (maxy - (y - body_dy)) / h
        if u < -0.15 or u > 1.15:
            continue
        # compute source displacement
        dy_off = body_dy
        dx_off = 0.0
        if u > 0.14:
            # smooth breath above ankles
            bu = min(1.0, (u - 0.14) / 0.55)
            dy_off += breath_dy * bu
            dx_off += body_lean * bu
        if u > 0.68 and abs(top_sway) > 0.01:
            tu = min(1.0, (u - 0.68) / 0.32)
            dx_off += top_sway * (tu * tu)
        if 0.10 <= u <= 0.65 and abs(mid_sway) > 0.01:
            mu = math.sin(math.pi * (u - 0.10) / 0.55)
            dx_off += mid_sway * mu
        if u <= 0.30 and abs(leg_shear) > 0.01:
            lu = 1.0 - (u / 0.30)
            # alternate left/right leg stride relative to center cx
            for x in range(cw):
                side = 1.0 if x >= cx else -1.0
                sx = int(round(x - dx_off - leg_shear * lu * side))
                sy = int(round(y - dy_off - abs(leg_shear) * 0.25 * lu * (1.0 if side * leg_shear > 0 else 0.0)))
                if 0 <= sx < cw and 0 <= sy < ch:
                    si = (sy * cw + sx) * 4
                    if buf[si + 3] >= 20:
                        di = (y * cw + x) * 4
                        out[di:di + 4] = buf[si:si + 4]
            continue

        sy = int(round(y - dy_off))
        if sy < 0 or sy >= ch:
            continue
        for x in range(cw):
            sx = int(round(x - dx_off))
            if 0 <= sx < cw:
                si = (sy * cw + sx) * 4
                if buf[si + 3] >= 20:
                    di = (y * cw + x) * 4
                    out[di:di + 4] = buf[si:si + 4]
    return out


# ============================================================================
# Auto-Feature Detectors (Lantern, Sword Blade, Boss Vermilion Brush)
# ============================================================================

def find_lantern_center(buf, cw, ch):
    sx = sy = cnt = 0
    for y in range(ch):
        for x in range(cw):
            i = (y * cw + x) * 4
            r, g, b, a = buf[i], buf[i + 1], buf[i + 2], buf[i + 3]
            if a > 120 and r >= 185 and g >= 115 and b <= 95 and (r - b) >= 100:
                sx += x
                sy += y
                cnt += 1
    if cnt < 8:
        return None
    return (sx / cnt, sy / cnt)


def extract_sheng_sword(buf, cw, ch, direction):
    """
    Extract player_sheng's silver sword blade pixels that protrude outside his armor torso.
    Returns an RGBA cell containing ONLY the clean sword + outline so we can graft it onto
    any walk frame where the sword vanished.
    """
    minx, miny, maxx, maxy, cx, _ = get_bbox(buf, cw, ch)
    sword = bytearray(cw * ch * 4)
    # In s / se / e, the sword protrudes toward bottom-left (x < cx - 10, y > miny + 44)
    # Identify connected silver/bright-steel + adjacent dark outline pixels in that region.
    seeds = []
    for y in range(miny + 40, min(ch, maxy + 1)):
        for x in range(max(0, minx), cw):
            if direction in ("s", "se", "e") and x > cx - 7:
                continue
            i = (y * cw + x) * 4
            r, g, b, a = buf[i], buf[i + 1], buf[i + 2], buf[i + 3]
            if a > 120 and r >= 135 and g >= 135 and b >= 140 and abs(r - b) <= 28:
                seeds.append((x, y))
    if len(seeds) < 8:
        return None
    # Dilate seeds by 1px to capture the sword's crisp 1px dark ink outline!
    mask = set(seeds)
    # Also flood-fill nearby bright steel pixels slightly closer to hilt
    q = deque(seeds)
    while q:
        px, py = q.popleft()
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = px + dx, py + dy
            if (nx, ny) in mask or not (0 <= nx < cw and 0 <= ny < ch):
                continue
            if direction in ("s", "se", "e") and nx > cx - 4:
                continue
            if ny < miny + 42:
                continue
            i = (ny * cw + nx) * 4
            r, g, b, a = buf[i], buf[i + 1], buf[i + 2], buf[i + 3]
            if a > 120 and r >= 115 and g >= 115 and b >= 120 and abs(r - b) <= 30:
                mask.add((nx, ny))
                q.append((nx, ny))
    outline = set(mask)
    for px, py in mask:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = px + dx, py + dy
            if 0 <= nx < cw and 0 <= ny < ch:
                i = (ny * cw + nx) * 4
                if buf[i + 3] > 80 and buf[i] < 65 and buf[i + 1] < 65 and buf[i + 2] < 75:
                    outline.add((nx, ny))
    for px, py in outline:
        i = (py * cw + px) * 4
        sword[i:i + 4] = buf[i:i + 4]
    return sword


def find_sheng_blade_pixels(buf, cw, ch):
    """Find bright silver sword pixels for idle steel-glint sweep."""
    minx, miny, maxx, maxy, cx, _ = get_bbox(buf, cw, ch)
    pts = []
    for y in range(miny + 40, min(ch, maxy + 1)):
        for x in range(minx, maxx + 1):
            if abs(x - cx) < 12:
                continue
            i = (y * cw + x) * 4
            r, g, b, a = buf[i], buf[i + 1], buf[i + 2], buf[i + 3]
            if a > 150 and r >= 145 and g >= 145 and b >= 150 and abs(r - b) <= 24:
                pts.append((x, y))
    pts.sort(key=lambda p: p[0] + p[1])
    return pts


def extract_boss_brush(buf, cw, ch):
    """Extract boss_magistrate's vermilion-tipped giant brush from move_e[0]."""
    minx, miny, maxx, maxy, cx, _ = get_bbox(buf, cw, ch)
    # Seed from vermilion pixels on the left/lower-left side
    seeds = []
    for y in range(miny + 30, min(ch, maxy + 1)):
        for x in range(0, int(cx) - 4):
            i = (y * cw + x) * 4
            r, g, b, a = buf[i], buf[i + 1], buf[i + 2], buf[i + 3]
            if a > 120 and r >= 145 and (r - g) >= 50:
                seeds.append((x, y))
    if len(seeds) < 10:
        return None
    # Flood fill contiguous brush tuft (white/warm/red/brown/outline) staying strictly left of robe (x < cx - 10)
    mask = set(seeds)
    q = deque(seeds)
    while q:
        px, py = q.popleft()
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            nx, ny = px + dx, py + dy
            if (nx, ny) in mask or not (0 <= nx < cw and 0 <= ny < ch):
                continue
            if nx > int(cx) - 10 or ny < miny + 38:
                continue
            i = (ny * cw + nx) * 4
            if buf[i + 3] >= 60:
                mask.add((nx, ny))
                q.append((nx, ny))
    brush = bytearray(cw * ch * 4)
    for px, py in mask:
        i = (py * cw + px) * 4
        brush[i:i + 4] = buf[i:i + 4]
    return brush


# ============================================================================
# Bespoke Animation Builders
# ============================================================================

def build_hero_idle(uid, base_idle0, cw, ch, direction):
    """Synthesize 4 fluid, breathing, alive idle frames from clean idle[0]."""
    clean0 = clean_speckles(base_idle0, cw, ch, min_comp_size=10)
    frames = []
    # Smooth 4-frame breath cycle: rest -> inhale-mid -> peak -> exhale-mid
    breath_dys = [0.0, -0.75, -1.35, -0.65]
    lantern = find_lantern_center(clean0, cw, ch) if uid == "player_mortal" else None
    blade_pts = find_sheng_blade_pixels(clean0, cw, ch) if uid == "player_sheng" else []
    minx, miny, maxx, maxy, cx, _ = get_bbox(clean0, cw, ch)

    for fi in range(4):
        bdy = breath_dys[fi]
        if uid == "player_mortal":
            f = warp_anatomical(clean0, cw, ch, breath_dy=bdy, mid_sway=[0.0, 0.4, 0.0, -0.4][fi])
            if lantern:
                lx, ly = lantern
                ly_cur = ly + bdy * 0.7
                # Soft breathing lantern halo behind/around bulb (strictly warm amber-gold)
                halo_r = [6.5, 8.0, 9.2, 7.8][fi]
                halo_d = [0.22, 0.30, 0.38, 0.28][fi]
                glow = bytearray(cw * ch * 4)
                draw_disc(glow, cw, ch, lx, ly_cur, halo_r, (238, 178, 72, 110), dither=halo_d)
                draw_disc(glow, cw, ch, lx, ly_cur, halo_r * 0.52, (255, 228, 152, 150), dither=halo_d + 0.15)
                # Composite glow underneath opaque sprite pixels, softly over transparent space
                for i in range(0, len(f), 4):
                    if f[i + 3] < 40 and glow[i + 3] > 0:
                        f[i:i + 4] = glow[i:i + 4]
                # 2 gentle rising golden firefly embers around the lantern
                e1_y = ly_cur - 7 - fi * 2.4
                e1_x = lx + math.sin(fi * 1.6) * 2.5
                e2_y = ly_cur - 3 - ((fi + 2) % 4) * 2.2
                e2_x = lx - 3.0 + math.cos(fi * 1.4) * 2.0
                set_px(f, cw, ch, e1_x, e1_y, 255, 224, 138, 220)
                set_px(f, cw, ch, e2_x, e2_y, 232, 168, 66, 175)
        elif uid == "player_sheng":
            fsway = [0.0, 1.35, 0.45, -1.25][fi]
            f = warp_anatomical(clean0, cw, ch, breath_dy=bdy, top_sway=fsway)
            # Crisp cold-steel glint travelling along sword blade
            if len(blade_pts) >= 6:
                t = fi / 4.0
                idx = int(t * (len(blade_pts) - 1))
                gx, gy = blade_pts[idx]
                gy_cur = gy + bdy * 0.5
                set_px(f, cw, ch, gx, gy_cur, 252, 254, 255, 240)
                set_px(f, cw, ch, gx + 1, gy_cur, 224, 234, 242, 180)
                set_px(f, cw, ch, gx, gy_cur - 1, 224, 234, 242, 180)
        elif uid == "player_dan":
            ssway = [0.0, 1.25, 0.25, -1.15][fi]
            f = warp_anatomical(clean0, cw, ch, breath_dy=bdy * 1.15, mid_sway=ssway, top_sway=-ssway * 0.35)
            # 2 delicate floating pearl-jade aura motes near sleeves
            m1_x = cx + 14 + math.sin(fi * 1.57) * 2.0
            m1_y = maxy - 22 - fi * 2.2
            m2_x = cx - 13 + math.cos(fi * 1.57) * 2.0
            m2_y = maxy - 16 - ((fi + 2) % 4) * 2.0
            set_px(f, cw, ch, m1_x, m1_y, 232, 248, 242, 210)
            set_px(f, cw, ch, m2_x, m2_y, 146, 206, 192, 175)
        else:
            f = warp_anatomical(clean0, cw, ch, breath_dy=bdy)
        frames.append(f)
    return frames


def add_step_dust(buf, cw, ch, cx, bot_y, side_sign, col):
    """Add crisp subtle 2-3px pixel footstep dust puffs near heel."""
    dx = -side_sign * 5
    set_px(buf, cw, ch, cx + dx, bot_y - 1, col[0], col[1], col[2], col[3])
    set_px(buf, cw, ch, cx + dx - side_sign * 2, bot_y - 2, col[0], col[1], col[2], int(col[3] * 0.7))
    set_px(buf, cw, ch, cx + dx - side_sign * 3, bot_y, col[0], col[1], col[2], int(col[3] * 0.55))


def build_hero_move(uid, raw_move_frames, clean_idle0, cw, ch, direction):
    """
    Repair & polish 8-frame hero walk cycle for canonical directions (s, se, e, ne, n).
    Eliminates glitched scanline frames, backwards-facing frames, and vanishing swords,
    while adding lively vertical bounce, secondary feather/sleeve/lantern motion, & step dust.
    """
    cleaned = [clean_speckles(fr, cw, ch, min_comp_size=10) for fr in raw_move_frames]
    bounces = [0.0, -1.0, -2.0, -1.0, 0.0, -1.0, -2.0, -1.0]
    side_sign = 1.0 if direction in ("e", "se", "ne") else 0.0
    out = []

    if uid == "player_mortal":
        if direction == "e":
            # Fix glitched idx=3 and backwards-facing idx=5 using clean East-facing poses
            # Clean pool: 0, 1, 2, 4, 6, 7
            seq = [
                cleaned[0],
                cleaned[1],
                cleaned[2],
                warp_anatomical(cleaned[2], cw, ch, leg_shear=-1.5, body_lean=0.6, breath_dy=-0.4),
                cleaned[4],
                warp_anatomical(cleaned[1], cw, ch, leg_shear=1.8, body_lean=0.8, breath_dy=-0.6),
                cleaned[6],
                cleaned[7],
            ]
        else:
            seq = cleaned

        for fi in range(8):
            fr = seq[fi]
            # subtle lantern swing & smooth stride bounce
            f = warp_anatomical(fr, cw, ch, body_dy=bounces[fi] * 0.55, mid_sway=math.sin(fi * math.pi / 4.0) * 0.55)
            lantern = find_lantern_center(f, cw, ch)
            if lantern:
                lx, ly = lantern
                r = 6.2 + math.sin(fi * math.pi / 2.0) * 1.4
                glow = bytearray(cw * ch * 4)
                draw_disc(glow, cw, ch, lx, ly, r, (238, 178, 72, 105), dither=0.25)
                for i in range(0, len(f), 4):
                    if f[i + 3] < 40 and glow[i + 3] > 0:
                        f[i:i + 4] = glow[i:i + 4]
                # trailing ember
                if fi in (1, 3, 5, 7):
                    set_px(f, cw, ch, lx - side_sign * 4, ly - 5 - (fi % 3), 252, 214, 118, 200)
            _, _, _, maxy, cx, _ = get_bbox(f, cw, ch)
            if fi in (0, 4):
                add_step_dust(f, cw, ch, cx, min(ch - 2, maxy), side_sign if side_sign else 1.0, (132, 140, 146, 155))
            out.append(f)

    elif uid == "player_sheng":
        if direction in ("ne", "n"):
            # Corrupted black-blob frames in raw move_ne/move_n -> synthesize rock-solid 8f martial stride
            base = clean_speckles(clean_idle0, cw, ch, min_comp_size=12)
            leg_shears = [2.6, 1.4, -0.5, -2.2, -2.6, -1.4, 0.5, 2.2]
            for fi in range(8):
                fsway = math.sin(fi * math.pi / 4.0) * 2.1
                lean = 1.2 + math.sin(fi * math.pi / 2.0) * 0.6 if direction == "ne" else 0.0
                f = warp_anatomical(
                    base, cw, ch,
                    body_dy=bounces[fi],
                    leg_shear=leg_shears[fi],
                    top_sway=fsway,
                    body_lean=lean,
                    breath_dy=-0.4 if fi in (2, 6) else 0.0,
                )
                _, _, _, maxy, cx, _ = get_bbox(f, cw, ch)
                if fi in (0, 4):
                    add_step_dust(f, cw, ch, cx, min(ch - 2, maxy), side_sign if side_sign else 1.0, (148, 158, 168, 160))
                out.append(f)
        else:
            # s, se, e: keep real leg strides, graft pristine sword onto any frame that dropped it!
            sword = extract_sheng_sword(cleaned[0], cw, ch, direction)
            missing_set = {1, 5} if direction == "s" else {1, 2, 3, 5, 6, 7}
            for fi in range(8):
                base = bytearray(cleaned[fi])
                fsway = math.sin(fi * math.pi / 4.0) * 1.9
                f = warp_anatomical(base, cw, ch, body_dy=bounces[fi] * 0.5, top_sway=fsway)
                if sword is not None and fi in missing_set:
                    # natural arm swing offset for grafted sword
                    sox = int(round(math.sin(fi * math.pi / 4.0) * 1.2))
                    soy = int(round(bounces[fi] * 0.8))
                    # composite sword cleanly (underneath foreground armor only where empty, or cleanly over edge)
                    for y in range(ch):
                        dy = y + soy
                        if dy < 0 or dy >= ch:
                            continue
                        for x in range(cw):
                            dx = x + sox
                            if dx < 0 or dx >= cw:
                                continue
                            si = (y * cw + x) * 4
                            if sword[si + 3] >= 80:
                                di = (dy * cw + dx) * 4
                                if f[di + 3] < 40:
                                    f[di:di + 4] = sword[si:si + 4]
                _, _, _, maxy, cx, _ = get_bbox(f, cw, ch)
                if fi in (0, 4):
                    add_step_dust(f, cw, ch, cx, min(ch - 2, maxy), side_sign if side_sign else 1.0, (148, 158, 168, 160))
                out.append(f)

    elif uid == "player_dan":
        if direction in ("s", "se"):
            # idx=1 & idx=5 were backwards-facing glitches! Derive smooth passing poses from her
            # spread-sleeve dancing poses (cleaned[0] & cleaned[2]) so her sleeves never pop closed.
            pass_pose = warp_anatomical(cleaned[0], cw, ch,
                                        mid_sway=2.4, body_dy=-1.4, leg_shear=1.6, top_sway=-0.6)
            pass_pose2 = warp_anatomical(cleaned[2], cw, ch,
                                         mid_sway=-2.4, body_dy=-1.4, leg_shear=-1.6, top_sway=0.6)
            seq = [
                cleaned[0], pass_pose, cleaned[2], cleaned[3],
                cleaned[4], pass_pose2, cleaned[6], cleaned[7],
            ]
        elif direction == "n":
            # idx=3 & idx=7 snapped sideways! Replace with clean back-facing stride.
            back_stride = warp_anatomical(cleaned[1], cw, ch, mid_sway=-1.6, leg_shear=-1.5, body_dy=-1.0)
            seq = [
                cleaned[0], cleaned[1], cleaned[2], back_stride,
                cleaned[4], cleaned[5], cleaned[6], back_stride,
            ]
        else:
            # direction == "e": elevate stiff profile into graceful 8f Opera Lotus-Glide
            seq = cleaned

        for fi in range(8):
            fr = seq[fi]
            # Graceful gliding float & flowing water-sleeve wave
            glide_y = -1.1 - math.sin(fi * math.pi / 4.0) * 1.1
            sleeve_wave = math.sin(fi * math.pi / 4.0) * (2.6 if direction == "e" else 1.5)
            lean = 1.1 if direction == "e" else 0.0
            leg_sh = math.sin(fi * math.pi / 4.0) * (2.2 if direction == "e" else 0.6)
            f = warp_anatomical(fr, cw, ch, body_dy=glide_y, mid_sway=sleeve_wave,
                                top_sway=-sleeve_wave * 0.25, body_lean=lean, leg_shear=leg_sh)
            _, _, _, maxy, cx, _ = get_bbox(f, cw, ch)
            # Soft drifting jade-pearl glide mote every other frame
            if fi % 2 == 1:
                mx = cx - (side_sign * 10 if side_sign else (4 if fi < 4 else -4))
                my = maxy - 10 - (fi % 4) * 2
                set_px(f, cw, ch, mx, my, 212, 240, 232, 185)
                set_px(f, cw, ch, mx - 1, my + 1, 146, 206, 192, 130)
            out.append(f)

    return out


def build_hero_flip(uid, clean_idles_by_dir, cw, ch, start_dir):
    """
    Build bespoke 6-frame 360° opera mask-flip / dodge-spin starting from start_dir.
    COMPLETELY replaces the old homogenized dotted pale-cyan ring!
    Zero-Vermilion compliant across all 3 heroes.
    """
    dir_ring = ["s", "se", "e", "ne", "n", "nw", "w", "sw"]
    si = dir_ring.index(start_dir)
    # 6-step rotational progression wrapping cleanly back toward start_dir
    spin_offsets = [0, 1, 3, 4, 6, 7]
    lift_dys = [0.0, -3.0, -5.5, -4.5, -2.0, 0.0]
    frames = []

    for fi in range(6):
        cur_d = dir_ring[(si + spin_offsets[fi]) % 8]
        pose = clean_idles_by_dir[cur_d]
        minx, miny, maxx, maxy, cx, _ = get_bbox(pose, cw, ch)
        bot_y = min(ch - 5, maxy)
        mid_y = (miny + maxy) * 0.52 + lift_dys[fi]

        # Back aura layer (behind character)
        back = bytearray(cw * ch * 4)
        # Front aura layer (in front of character)
        front = bytearray(cw * ch * 4)

        phase = fi * (math.pi / 3.0)

        if uid == "player_mortal":
            # 提灯旋影: Warm amber-gold flame-veil ribbon + floor lantern glow + rising embers
            draw_ellipse_fill(back, cw, ch, cx, bot_y - 1, 20, 6.5, (218, 156, 56, 95), dither=0.35)
            draw_arc_ribbon(back, cw, ch, cx, mid_y, 24, 9.5, math.pi + 0.15 + phase * 0.3, 2 * math.pi - 0.15 + phase * 0.3,
                            (218, 148, 46, 210), (255, 224, 138, 235), width=2.4, tilt=-0.12)
            draw_arc_ribbon(front, cw, ch, cx, mid_y + 2, 26, 10.5, 0.1 + phase * 0.25, math.pi - 0.1 + phase * 0.25,
                            (236, 174, 66, 230), (255, 240, 186, 255), width=2.8, tilt=-0.12)
            # Orbiting golden embers
            for k in range(4):
                ang = phase + k * (math.pi / 2.0)
                ex = cx + math.cos(ang) * 24
                ey = mid_y + math.sin(ang) * 10 - k * 2.0
                if math.sin(ang) >= 0:
                    draw_disc(front, cw, ch, ex, ey, 1.2, (255, 230, 148, 240))
                else:
                    draw_disc(back, cw, ch, ex, ey, 1.0, (226, 162, 58, 195))

        elif uid == "player_sheng":
            # 惊鸿身法: Ink-slate & cold-silver crescent wind-blade + speed streaks + floor ink ring
            draw_ellipse_fill(back, cw, ch, cx, bot_y - 1, 22, 6.5, (42, 52, 66, 145), dither=0.45)
            draw_arc_ribbon(back, cw, ch, cx, mid_y - 2, 26, 9.0, math.pi + 0.2, 2 * math.pi - 0.2,
                            (64, 78, 94, 215), (176, 194, 210, 220), width=2.4, tilt=0.18)
            draw_arc_ribbon(front, cw, ch, cx, mid_y + 1, 28, 10.0, -0.15 + fi * 0.12, math.pi + 0.15 + fi * 0.12,
                            (156, 176, 196, 235), (244, 250, 255, 255), width=3.0, tilt=0.18)
            # Crisp razor wind streaks & starburst peak on mid frames
            if fi in (1, 2, 3, 4):
                draw_line(front, cw, ch, cx - 26, mid_y - 8 + fi * 2, cx - 12, mid_y - 10 + fi * 2, (220, 234, 246, 200), width=1.2)
                draw_line(front, cw, ch, cx + 12, mid_y + 8 - fi * 2, cx + 27, mid_y + 6 - fi * 2, (220, 234, 246, 200), width=1.2)
            if fi in (2, 3):
                draw_star4(front, cw, ch, cx + (18 if fi == 2 else -18), mid_y - 3, 4.5, (255, 255, 255, 255), (174, 196, 214, 210))

        elif uid == "player_dan":
            # 水袖回旋: Twin pearl-white & celadon-jade silk water-sleeve ribbons + floating petals + lotus ring
            draw_ellipse_fill(back, cw, ch, cx, bot_y - 1, 22, 7.0, (124, 184, 172, 110), dither=0.38)
            # Back ribbon
            draw_arc_ribbon(back, cw, ch, cx, mid_y - 4, 25, 10.5, math.pi + 0.05, 2 * math.pi - 0.05,
                            (118, 178, 166, 215), (222, 244, 238, 235), width=3.0, tilt=-0.22)
            # Twin front flowing silk sleeves
            draw_arc_ribbon(front, cw, ch, cx, mid_y + 2, 27, 11.5, -0.05, math.pi + 0.05,
                            (138, 198, 186, 230), (242, 252, 248, 255), width=3.2, tilt=-0.22)
            draw_arc_ribbon(front, cw, ch, cx, mid_y - 7, 21, 8.0, 0.25, math.pi - 0.25,
                            (162, 216, 204, 190), (246, 254, 252, 230), width=2.0, tilt=0.16)
            # Drifting jade-pearl petals
            for k in range(5):
                ang = phase + k * (2 * math.pi / 5.0)
                px = cx + math.cos(ang) * 26
                py = mid_y + math.sin(ang) * 12 - 3
                target = front if math.sin(ang) >= 0 else back
                draw_petal(target, cw, ch, px, py, ang + 0.5, (142, 204, 190, 235), (244, 254, 250, 255))

        # Lift & slightly squash/stretch hero body for energetic aerial spin
        body = warp_pose(
            pose, cw, ch, cx, bot_y,
            dy=lift_dys[fi],
            sx=0.92 if fi in (2, 3) else 1.0,
            sy=1.04 if fi in (2, 3) else 1.0,
            tilt_deg=[0, -4, -6, 6, 4, 0][fi],
        )
        # Composite: back -> body -> front
        out = bytearray(back)
        blend_over(out, body, cw, ch)
        blend_over(out, front, cw, ch)
        frames.append(out)

    return frames


def build_hit_frames(uid, base_idle0, cw, ch, direction, allow_vermilion=False):
    """
    Build expressive 2-frame hit recoil for any unit (heroes + enemies + Boss):
      - Frame 0: Physical knockback lean/squash + crisp silhouette rim-flash + impact starburst
      - Frame 1: Forward-catch stagger + subtle cool-ink shock shading + heel skid dust
    """
    clean0 = clean_speckles(base_idle0, cw, ch, min_comp_size=8)
    minx, miny, maxx, maxy, cx, _ = get_bbox(clean0, cw, ch)
    bot_y = min(ch - 3, maxy)
    mid_y = (miny + maxy) * 0.48
    # Knockback pushes opposite facing direction
    if direction in ("e", "se", "ne"):
        kb_dir = -1.0
    elif direction in ("w", "sw", "nw"):
        kb_dir = 1.0
    else:
        kb_dir = -1.0

    # Palette-locked impact accent (Zero-Vermilion enforced!)
    # Crisp moonlit-silver/bone hit-flash rim preserves high contrast on dark robes (never muddy tan)
    if allow_vermilion:
        rim_col = (252, 232, 214)
        body_flash = (242, 206, 192)
        spark_core = (255, 242, 204, 255)
        spark_glow = (218, 68, 48, 240)
    elif uid == "player_mortal":
        rim_col = (255, 242, 202)
        body_flash = (246, 234, 206)
        spark_core = (255, 248, 218, 255)
        spark_glow = (238, 178, 72, 235)
    elif uid == "player_dan":
        rim_col = (236, 252, 248)
        body_flash = (224, 244, 240)
        spark_core = (248, 255, 253, 255)
        spark_glow = (146, 210, 196, 235)
    else:
        rim_col = (242, 248, 254)
        body_flash = (228, 236, 246)
        spark_core = (252, 254, 255, 255)
        spark_glow = (172, 192, 210, 235)

    # Frame 0: Knockback crunch + high-contrast flash + crisp rim + impact spark
    f0 = warp_pose(
        clean0, cw, ch, cx, bot_y,
        dx=kb_dir * 4.5,
        dy=1.0,
        sx=0.95,
        sy=0.92,
        shear_x=-kb_dir * 0.14,
        tilt_deg=kb_dir * 11.0,
    )
    # Apply readable crisp hit-flash (brightens highlights + crisp rim, keeps ink anatomy sharp!)
    f0_lit = bytearray(f0)
    for y in range(ch):
        for x in range(cw):
            i = (y * cw + x) * 4
            if f0[i + 3] < 20:
                continue
            is_edge = False
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + ox, y + oy
                if not (0 <= nx < cw and 0 <= ny < ch) or f0[(ny * cw + nx) * 4 + 3] < 20:
                    is_edge = True
                    break
            if is_edge:
                f0_lit[i] = min(255, int(f0[i] * 0.20 + rim_col[0] * 0.80))
                f0_lit[i + 1] = min(255, int(f0[i + 1] * 0.20 + rim_col[1] * 0.80))
                f0_lit[i + 2] = min(255, int(f0[i + 2] * 0.20 + rim_col[2] * 0.80))
            else:
                f0_lit[i] = min(255, int(f0[i] * 0.66 + body_flash[0] * 0.34))
                f0_lit[i + 1] = min(255, int(f0[i + 1] * 0.66 + body_flash[1] * 0.34))
                f0_lit[i + 2] = min(255, int(f0[i + 2] * 0.66 + body_flash[2] * 0.34))

    # Impact starburst at front chest
    imp_x = cx - kb_dir * (cw * 0.12)
    imp_y = mid_y - 2
    draw_star4(f0_lit, cw, ch, imp_x, imp_y, 5.5 if cw >= 96 else 4.0, spark_core, spark_glow)
    # 2 kinetic impact chips flying outward
    draw_line(f0_lit, cw, ch, imp_x + kb_dir * 4, imp_y - 5, imp_x + kb_dir * 9, imp_y - 9, spark_glow, width=1.1)
    draw_line(f0_lit, cw, ch, imp_x + kb_dir * 5, imp_y + 4, imp_x + kb_dir * 10, imp_y + 7, spark_glow, width=1.1)

    # Frame 1: Stagger recovery + subtle cool-ink shadow + heel skid dust
    f1 = warp_pose(
        clean0, cw, ch, cx, bot_y,
        dx=kb_dir * 2.0,
        dy=0.5,
        sx=1.02,
        sy=0.96,
        shear_x=-kb_dir * 0.05,
        tilt_deg=kb_dir * 4.0,
    )
    for i in range(0, len(f1), 4):
        if f1[i + 3] >= 20:
            # Subtle cool-slate shock tint while keeping dark ink outlines crisp
            f1[i] = int(f1[i] * 0.78 + 18)
            f1[i + 1] = int(f1[i + 1] * 0.80 + 22)
            f1[i + 2] = min(255, int(f1[i + 2] * 0.86 + 34))
    add_step_dust(f1, cw, ch, cx + kb_dir * 4, bot_y, -kb_dir, (142, 152, 162, 175))
    return [f0_lit, f1]


def build_death_frames(uid, base_idle0, cw, ch, direction, allow_vermilion=False):
    """
    Build poetic 3-frame Ink-Night Collapse & Ink Dissolution (ZERO TV-static noise!):
      - Frame 0: Dramatic defeat knee-drop & pitch + initial rising ink wisps
      - Frame 1: Deep ground slump + curved ink-smoke unravel + bespoke particles
      - Frame 2: Grounded ink-wash puddle at botY + lingering rising embers/petals/wisps
    """
    clean0 = clean_speckles(base_idle0, cw, ch, min_comp_size=8)
    minx, miny, maxx, maxy, cx, _ = get_bbox(clean0, cw, ch)
    bot_y = min(ch - 4, maxy)
    h = max(16.0, float(maxy - miny))
    fall_dir = -1.0 if direction in ("e", "se", "ne") else 1.0
    scale_f = cw / 96.0

    # Bespoke residue palette (strictly Zero-Vermilion locked!)
    if allow_vermilion:
        p_main = (208, 66, 48, 230)
        p_hi = (248, 198, 128, 250)
        ink_mid = (36, 26, 30, 215)
        ink_pool = (24, 18, 22, 200)
    elif uid == "player_mortal":
        p_main = (232, 168, 62, 235)
        p_hi = (255, 232, 154, 255)
        ink_mid = (30, 34, 42, 210)
        ink_pool = (20, 24, 32, 195)
    elif uid == "player_dan":
        p_main = (132, 196, 182, 235)
        p_hi = (238, 252, 248, 255)
        ink_mid = (32, 46, 48, 205)
        ink_pool = (22, 34, 38, 195)
    elif uid == "enemy_treant":
        p_main = (118, 162, 108, 230)
        p_hi = (182, 214, 162, 245)
        ink_mid = (28, 38, 30, 210)
        ink_pool = (20, 28, 22, 195)
    elif uid == "ghost":
        p_main = (136, 194, 192, 225)
        p_hi = (226, 248, 246, 245)
        ink_mid = (28, 42, 48, 200)
        ink_pool = (18, 30, 36, 185)
    elif uid == "jiangshi":
        p_main = (212, 168, 72, 230)
        p_hi = (244, 222, 148, 245)
        ink_mid = (30, 36, 44, 210)
        ink_pool = (20, 26, 34, 195)
    else:
        # player_sheng, wolf, boar
        p_main = (164, 182, 198, 230)
        p_hi = (238, 246, 252, 250)
        ink_mid = (28, 34, 44, 215)
        ink_pool = (18, 24, 32, 200)

    # ---- Frame 0: Knee-drop / heavy defeat pitch + initial rising ink wisps ----
    f0 = warp_pose(
        clean0, cw, ch, cx, bot_y,
        dx=fall_dir * 3.0 * scale_f,
        dy=2.5 * scale_f,
        sx=1.04,
        sy=0.84,
        shear_x=fall_dir * 0.14,
        tilt_deg=fall_dir * 18.0,
    )
    # Darken slightly into dramatic ink tone & gently erode top 15% into rising wisps
    for y in range(ch):
        for x in range(cw):
            i = (y * cw + x) * 4
            if f0[i + 3] < 20:
                continue
            f0[i] = int(f0[i] * 0.72 + 8)
            f0[i + 1] = int(f0[i + 1] * 0.73 + 10)
            f0[i + 2] = int(f0[i + 2] * 0.76 + 14)
    # Add 3 rising calligraphic ink curls & 4 signature embers/petals
    for k in range(3):
        wx = cx + (k - 1) * 11 * scale_f
        wy = bot_y - h * 0.55 - k * 5 * scale_f
        draw_line(f0, cw, ch, wx, wy + 7 * scale_f, wx + fall_dir * 4 * scale_f, wy - 5 * scale_f, ink_mid, width=1.6 * scale_f, dither=0.75)
        draw_disc(f0, cw, ch, wx + fall_dir * 4 * scale_f, wy - 7 * scale_f, 1.3 * scale_f, p_hi)
    draw_ellipse_fill(f0, cw, ch, cx, bot_y, 14 * scale_f, 3.8 * scale_f, ink_pool, dither=0.45)

    # ---- Frame 1: Deep slumped kneel/collapse + organic ink-mist unravel ----
    f1 = warp_pose(
        clean0, cw, ch, cx, bot_y,
        dx=fall_dir * 4.5 * scale_f,
        dy=5.5 * scale_f,
        sx=1.08,
        sy=0.66,
        shear_x=0.0,
        tilt_deg=fall_dir * 28.0,
    )
    # Smooth gradient Bayer-dithered ink dissolution from top down (NO ugly TV static!)
    _, f1_miny, _, f1_maxy, f1_cx, _ = get_bbox(f1, cw, ch)
    f1_h = max(8.0, float(f1_maxy - f1_miny))
    for y in range(ch):
        v = (y - f1_miny) / f1_h  # 0 at top of slumped body, 1 at floor
        for x in range(cw):
            i = (y * cw + x) * 4
            if f1[i + 3] < 20:
                continue
            # Keep solid readable dark ink silhouette near floor, gently dissolve crown via Bayer
            keep_prob = 0.34 + 0.80 * max(0.0, min(1.0, v))
            if (BAYER4[y & 3][x & 3] / 16.0) > keep_prob:
                f1[i:i + 4] = b"\x00\x00\x00\x00"
            else:
                f1[i] = int(f1[i] * 0.50 + ink_mid[0] * 0.50)
                f1[i + 1] = int(f1[i + 1] * 0.50 + ink_mid[1] * 0.50)
                f1[i + 2] = int(f1[i + 2] * 0.52 + ink_mid[2] * 0.48)

    # Expanding ground ink pool + billowing ink-mist puffs behind slumped figure
    bg1 = bytearray(cw * ch * 4)
    draw_ellipse_fill(bg1, cw, ch, cx + fall_dir * 3 * scale_f, bot_y - 1, 22 * scale_f, 5.8 * scale_f, ink_pool, dither=0.75)
    draw_ellipse_fill(bg1, cw, ch, cx + fall_dir * 5 * scale_f, bot_y - 14 * scale_f, 14 * scale_f, 9 * scale_f, ink_mid, dither=0.35)
    blend_over(bg1, f1, cw, ch)
    f1 = bg1
    # Rising signature embers / petals / wisps peeling off the slumped silhouette
    for k in range(6):
        px = cx + (k - 2.5) * 6.5 * scale_f + fall_dir * 3 * scale_f
        py = bot_y - (14 + (k % 3) * 8 + k * 2) * scale_f
        if uid == "player_dan":
            draw_petal(f1, cw, ch, px, py, k * 0.65, p_main, p_hi)
        else:
            draw_disc(f1, cw, ch, px, py, 1.5 * scale_f, p_main)
            set_px(f1, cw, ch, px, py, p_hi[0], p_hi[1], p_hi[2], 255)

    # ---- Frame 2: Grounded ink-wash pool + organic billowing ink mist + poetic residue ----
    f2 = bytearray(cw * ch * 4)
    pool_cx = cx + fall_dir * 2.5 * scale_f
    # Lush layered ink-wash puddle on ground
    draw_ellipse_fill(f2, cw, ch, pool_cx, bot_y - 1, 25 * scale_f, 6.8 * scale_f, ink_pool, dither=0.68)
    draw_ellipse_fill(f2, cw, ch, pool_cx, bot_y - 1, 16 * scale_f, 4.2 * scale_f, (12, 16, 24, 225), dither=0.88)
    # Organic billowing ink-cloud lobes fading smoothly upward (zero stiff grass-blade lines!)
    draw_ellipse_fill(f2, cw, ch, pool_cx - 7 * scale_f, bot_y - 8 * scale_f, 9.5 * scale_f, 6.2 * scale_f, ink_mid, dither=0.45)
    draw_ellipse_fill(f2, cw, ch, pool_cx + 6 * scale_f, bot_y - 11 * scale_f, 10.5 * scale_f, 7.0 * scale_f, ink_mid, dither=0.40)
    draw_ellipse_fill(f2, cw, ch, pool_cx - 1 * scale_f, bot_y - 19 * scale_f, 8.5 * scale_f, 6.5 * scale_f, (ink_mid[0] + 18, ink_mid[1] + 20, ink_mid[2] + 24, 165), dither=0.30)
    draw_ellipse_fill(f2, cw, ch, pool_cx + 3 * scale_f, bot_y - 28 * scale_f, 5.5 * scale_f, 4.5 * scale_f, (ink_mid[0] + 26, ink_mid[1] + 28, ink_mid[2] + 34, 130), dither=0.24)
    # Signature lingering glowing residue floating above the ink pool
    for k in range(8):
        rx = pool_cx + math.sin(k * 1.85) * 15 * scale_f
        ry = bot_y - (7 + k * 4.4) * scale_f
        if uid == "player_dan":
            draw_petal(f2, cw, ch, rx, ry, k * 0.75, p_main, p_hi)
        elif uid == "player_mortal":
            if k < 2:
                draw_disc(f2, cw, ch, pool_cx + (k * 7 - 3.5) * scale_f, bot_y - 2, 2.4 * scale_f, p_main, dither=0.80)
                set_px(f2, cw, ch, pool_cx + (k * 7 - 3.5) * scale_f, bot_y - 2, p_hi[0], p_hi[1], p_hi[2], 255)
            else:
                draw_disc(f2, cw, ch, rx, ry, 1.4 * scale_f, p_main)
                set_px(f2, cw, ch, rx, ry, p_hi[0], p_hi[1], p_hi[2], 255)
        elif uid == "player_sheng":
            draw_line(f2, cw, ch, rx - 2.2, ry + 1.2, rx + 2.2, ry - 1.8, p_main, width=1.2)
            set_px(f2, cw, ch, rx, ry, p_hi[0], p_hi[1], p_hi[2], 250)
        else:
            draw_disc(f2, cw, ch, rx, ry, 1.4 * scale_f, p_main, dither=0.88)
            set_px(f2, cw, ch, rx, ry, p_hi[0], p_hi[1], p_hi[2], 250)

    return [f0, f1, f2]


# ============================================================================
# Main Runner
# ============================================================================

def group_anims(meta):
    groups = defaultdict(list)
    for idx, fr in enumerate(meta["frames"]):
        fn = fr["filename"].replace(".png", "")
        an = fn.rsplit("_", 1)[0]
        groups[an].append(idx)
    return groups


def recalibrate_pivots(sheet, sw, meta, target_idxs):
    """Recalibrate pivot_x / pivot_y on modified frames for rock-solid floor anchoring."""
    for fi in target_idxs:
        fr = meta["frames"][fi]
        r = fr["frame"]
        x, y, cw, ch = int(r["x"]), int(r["y"]), int(r["w"]), int(r["h"])
        buf = crop_cell(sheet, sw, x, y, cw, ch)
        minx, miny, maxx, maxy, cx, cnt = get_bbox(buf, cw, ch)
        if cnt > 0:
            fr["pivot_x"] = round(float(cw) * 0.5, 1)
            fr["pivot_y"] = round(float(min(ch - 2, max(maxy, ch - 8))), 1)


def optimize_hero(uid):
    json_path = f"assets/sprites/{uid}_cel.json"
    png_path = f"assets/sprites/{uid}_cel.png"
    meta = json.load(open(json_path, "r", encoding="utf-8"))
    sw, sh, sheet = read_png_rgba(png_path)
    groups = group_anims(meta)

    sample_r = meta["frames"][0]["frame"]
    cw, ch = int(sample_r["w"]), int(sample_r["h"])
    modified = set()

    # 1. Clean canonical idles across all 8 directions
    canon_dirs = ["s", "se", "e", "ne", "n"]
    mirror_map = {"sw": "se", "w": "e", "nw": "ne"}
    clean_idles_by_dir = {}

    for d in canon_dirs:
        idxs = groups[f"idle_{d}"]
        r0 = meta["frames"][idxs[0]]["frame"]
        base0 = crop_cell(sheet, sw, int(r0["x"]), int(r0["y"]), cw, ch)
        clean_idles_by_dir[d] = clean_speckles(base0, cw, ch, min_comp_size=10)
        new_frames = build_hero_idle(uid, base0, cw, ch, d)
        durs = [170.0, 155.0, 170.0, 155.0]
        for fi, buf in zip(idxs, new_frames):
            r = meta["frames"][fi]["frame"]
            blit_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch, buf)
            meta["frames"][fi]["duration"] = durs[idxs.index(fi)]
            modified.add(fi)

    for md, cd in mirror_map.items():
        clean_idles_by_dir[md] = flip_h(clean_idles_by_dir[cd], cw, ch)
        c_idxs = groups[f"idle_{cd}"]
        m_idxs = groups[f"idle_{md}"]
        for ci, mi in zip(c_idxs, m_idxs):
            rc = meta["frames"][ci]["frame"]
            rm = meta["frames"][mi]["frame"]
            buf = flip_h(crop_cell(sheet, sw, int(rc["x"]), int(rc["y"]), cw, ch), cw, ch)
            blit_cell(sheet, sw, int(rm["x"]), int(rm["y"]), cw, ch, buf)
            meta["frames"][mi]["duration"] = meta["frames"][ci]["duration"]
            modified.add(mi)

    # 2. Repair & elevate 8-direction move_*
    move_durs = [80.0, 76.0, 74.0, 78.0, 80.0, 76.0, 74.0, 78.0]
    for d in canon_dirs:
        idxs = groups[f"move_{d}"]
        raw_frames = []
        for fi in idxs:
            r = meta["frames"][fi]["frame"]
            raw_frames.append(crop_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch))
        new_moves = build_hero_move(uid, raw_frames, clean_idles_by_dir[d], cw, ch, d)
        for k, (fi, buf) in enumerate(zip(idxs, new_moves)):
            r = meta["frames"][fi]["frame"]
            blit_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch, buf)
            meta["frames"][fi]["duration"] = move_durs[k]
            modified.add(fi)

    for md, cd in mirror_map.items():
        c_idxs = groups[f"move_{cd}"]
        m_idxs = groups[f"move_{md}"]
        for ci, mi in zip(c_idxs, m_idxs):
            rc = meta["frames"][ci]["frame"]
            rm = meta["frames"][mi]["frame"]
            buf = flip_h(crop_cell(sheet, sw, int(rc["x"]), int(rc["y"]), cw, ch), cw, ch)
            blit_cell(sheet, sw, int(rm["x"]), int(rm["y"]), cw, ch, buf)
            meta["frames"][mi]["duration"] = meta["frames"][ci]["duration"]
            modified.add(mi)

    # 3. Replace homogenized flip_* across all 8 directions with bespoke hero spins
    flip_durs = [72.0, 62.0, 58.0, 62.0, 72.0, 84.0]
    for d in ["s", "se", "e", "ne", "n", "nw", "w", "sw"]:
        idxs = groups[f"flip_{d}"]
        new_flips = build_hero_flip(uid, clean_idles_by_dir, cw, ch, d)
        for k, (fi, buf) in enumerate(zip(idxs, new_flips)):
            r = meta["frames"][fi]["frame"]
            blit_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch, buf)
            meta["frames"][fi]["duration"] = flip_durs[k]
            modified.add(fi)

    # 4. Upgrade hit_* & death_* across all 8 directions
    hit_durs = [78.0, 112.0]
    death_durs = [115.0, 135.0, 185.0]
    for d in ["s", "se", "e", "ne", "n", "nw", "w", "sw"]:
        h_idxs = groups[f"hit_{d}"]
        new_hits = build_hit_frames(uid, clean_idles_by_dir[d], cw, ch, d, allow_vermilion=False)
        for k, (fi, buf) in enumerate(zip(h_idxs, new_hits)):
            r = meta["frames"][fi]["frame"]
            blit_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch, buf)
            meta["frames"][fi]["duration"] = hit_durs[k]
            modified.add(fi)

        d_idxs = groups[f"death_{d}"]
        new_deaths = build_death_frames(uid, clean_idles_by_dir[d], cw, ch, d, allow_vermilion=False)
        for k, (fi, buf) in enumerate(zip(d_idxs, new_deaths)):
            r = meta["frames"][fi]["frame"]
            blit_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch, buf)
            meta["frames"][fi]["duration"] = death_durs[k]
            modified.add(fi)

    recalibrate_pivots(sheet, sw, meta, modified)
    write_png_rgba(png_path, sw, sh, sheet)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(f"Optimized HERO  {uid:16s}: updated {len(modified):3d} frames (idle/move/flip/hit/death x 8 dirs)")


def optimize_enemy(uid):
    json_path = f"assets/sprites/{uid}_cel.json"
    png_path = f"assets/sprites/{uid}_cel.png"
    meta = json.load(open(json_path, "r", encoding="utf-8"))
    sw, sh, sheet = read_png_rgba(png_path)
    groups = group_anims(meta)

    sample_r = meta["frames"][0]["frame"]
    cw, ch = int(sample_r["w"]), int(sample_r["h"])
    allow_vermilion = uid in ("enemy_shanxiao", "boss_magistrate")
    modified = set()

    # 1. Fix boss_magistrate disappearing vermilion brush in move_e & move_w
    if uid == "boss_magistrate":
        e_idxs = groups["move_e"]
        w_idxs = groups["move_w"]
        r0 = meta["frames"][e_idxs[0]]["frame"]
        m0 = crop_cell(sheet, sw, int(r0["x"]), int(r0["y"]), cw, ch)
        brush = extract_boss_brush(m0, cw, ch)
        if brush is not None:
            bounces = [0, -1, 0, 1, 0, -1]
            for k in (1, 2, 3, 5):
                fi = e_idxs[k]
                r = meta["frames"][fi]["frame"]
                cell = crop_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch)
                soy = bounces[k]
                for y in range(ch):
                    dy = y + soy
                    if dy < 0 or dy >= ch:
                        continue
                    for x in range(cw):
                        si = (y * cw + x) * 4
                        if brush[si + 3] >= 60:
                            di = (dy * cw + x) * 4
                            if cell[di + 3] < 40:
                                cell[di:di + 4] = brush[si:si + 4]
                blit_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch, cell)
                modified.add(fi)
                # Mirror to move_w
                wi = w_idxs[k]
                rw = meta["frames"][wi]["frame"]
                blit_cell(sheet, sw, int(rw["x"]), int(rw["y"]), cw, ch, flip_h(cell, cw, ch))
                modified.add(wi)

    # 2. Clean speckles on idle_* and upgrade hit_* & death_* across all 4 directions
    hit_durs = [78.0, 112.0]
    death_durs = [115.0, 135.0, 185.0]
    for d in ["s", "e", "w", "n"]:
        i_idxs = groups[f"idle_{d}"]
        r0 = meta["frames"][i_idxs[0]]["frame"]
        idle0 = clean_speckles(crop_cell(sheet, sw, int(r0["x"]), int(r0["y"]), cw, ch), cw, ch, min_comp_size=8)

        h_idxs = groups[f"hit_{d}"]
        new_hits = build_hit_frames(uid, idle0, cw, ch, d, allow_vermilion=allow_vermilion)
        for k, (fi, buf) in enumerate(zip(h_idxs, new_hits)):
            r = meta["frames"][fi]["frame"]
            blit_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch, buf)
            meta["frames"][fi]["duration"] = hit_durs[k]
            modified.add(fi)

        d_idxs = groups[f"death_{d}"]
        new_deaths = build_death_frames(uid, idle0, cw, ch, d, allow_vermilion=allow_vermilion)
        for k, (fi, buf) in enumerate(zip(d_idxs, new_deaths)):
            r = meta["frames"][fi]["frame"]
            blit_cell(sheet, sw, int(r["x"]), int(r["y"]), cw, ch, buf)
            meta["frames"][fi]["duration"] = death_durs[k]
            modified.add(fi)

    recalibrate_pivots(sheet, sw, meta, modified)
    write_png_rgba(png_path, sw, sh, sheet)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(f"Optimized ENEMY {uid:16s}: updated {len(modified):3d} frames (hit/death x 4 dirs" + (" + brush fix)" if uid == "boss_magistrate" else ")"))


if __name__ == "__main__":
    for h in ["player_mortal", "player_sheng", "player_dan"]:
        optimize_hero(h)
    for e in ["enemy_wolf", "enemy_boar", "enemy_treant", "enemy_shanxiao", "ghost", "jiangshi", "boss_magistrate"]:
        optimize_enemy(e)
    print("ALL 10 UNITS CHARACTER FRAME ANIMATIONS OPTIMIZED!")
