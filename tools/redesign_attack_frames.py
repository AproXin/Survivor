#!/usr/bin/env python3
"""
Perfected multi-directional attack frame redesign pipeline for all 10 Cel-Ink sprite sheets:
- Uses 100% artifact-free source poses (idxs[4] for player_sheng/player_dan, clean idle/move for player_mortal,
  clean idxs[0]/idxs[1] for enemies) + connected-component safety filter
- Auto-clamps anatomical pose transforms inside cell margins so zero faces/weapons ever clip at cell edges
- Auto-detects exact lantern glow pixels (player_mortal) and red eye pixels (shanxiao) per direction
- Paints 10 completely bespoke, non-homogenized pixel-art combat craft styles respecting strict Zero-Vermilion lock
Zero external dependencies (pure Python stdlib).
"""

import collections
import json
import math
import os
import statistics
import struct
import zlib

# Palette constants (RGB)
INK_DEEP = (10, 15, 19)
INK_DARK = (18, 26, 32)
INK_SLATE = (52, 66, 74)
GREY_STEEL = (128, 146, 152)
BONE_DARK = (176, 166, 146)
BONE = (232, 224, 206)
BONE_BRIGHT = (252, 248, 236)

AMBER_DEEP = (146, 92, 24)
AMBER_MID = (214, 150, 48)
AMBER_BRIGHT = (248, 208, 108)
GOLD_WHITE = (255, 246, 210)

SAGE_DARK = (46, 74, 62)
SAGE_MID = (86, 136, 118)
SAGE_LIGHT = (162, 208, 190)
JADE_PEARL = (228, 246, 238)

VERMILION_DARK = (132, 34, 24)
VERMILION_MID = (204, 64, 42)
VERMILION_BRIGHT = (240, 110, 80)

DIR_VECTORS = {
    "e": (1.0, 0.0),
    "w": (-1.0, 0.0),
    "s": (0.0, 1.0),
    "n": (0.0, -1.0),
    "se": (0.7071, 0.7071),
    "sw": (-0.7071, 0.7071),
    "ne": (0.7071, -0.7071),
    "nw": (-0.7071, -0.7071),
}

BAYER_4X4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def read_png_rgba(path: str):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    idat = bytearray()
    w = h = bd = ct = 0
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", chunk[:10])
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    assert bd == 8 and ct == 6
    raw = zlib.decompress(bytes(idat))
    bpp = 4
    stride = w * bpp
    out = bytearray(h * stride)
    for y in range(h):
        ftype = raw[y * (stride + 1)]
        row = raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)]
        prev = out[(y - 1) * stride : y * stride] if y > 0 else bytes(stride)
        cur = bytearray(stride)
        for i in range(stride):
            a = cur[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            x = row[i]
            if ftype == 0:
                val = x
            elif ftype == 1:
                val = (x + a) & 0xFF
            elif ftype == 2:
                val = (x + b) & 0xFF
            elif ftype == 3:
                val = (x + ((a + b) >> 1)) & 0xFF
            else:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                val = (x + pr) & 0xFF
            cur[i] = val
        out[y * stride : (y + 1) * stride] = cur
    return w, h, out


def write_png_rgba(path: str, w: int, h: int, rgba: bytearray):
    def make_chunk(ctype: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)

    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(raw), level=6)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + make_chunk(b"IHDR", ihdr) + make_chunk(b"IDAT", compressed) + make_chunk(b"IEND", b""))


class CellCanvas:
    def __init__(self, w: int, h: int, buf: bytearray | None = None):
        self.w = w
        self.h = h
        self.buf = bytearray(buf) if buf is not None else bytearray(w * h * 4)

    def clone(self) -> "CellCanvas":
        return CellCanvas(self.w, self.h, self.buf)

    def get(self, x: int, y: int):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return (0, 0, 0, 0)
        o = (y * self.w + x) * 4
        return (self.buf[o], self.buf[o + 1], self.buf[o + 2], self.buf[o + 3])

    def set(self, x: int, y: int, r: int, g: int, b: int, a: int = 255):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        o = (y * self.w + x) * 4
        self.buf[o] = max(0, min(255, int(r)))
        self.buf[o + 1] = max(0, min(255, int(g)))
        self.buf[o + 2] = max(0, min(255, int(b)))
        self.buf[o + 3] = max(0, min(255, int(a)))

    def blend(self, x: int, y: int, rgb, alpha: float = 1.0, additive: bool = False, dither: bool = False):
        ix, iy = int(round(x)), int(round(y))
        if ix < 0 or iy < 0 or ix >= self.w or iy >= self.h:
            return
        if dither:
            thresh = (BAYER_4X4[iy & 3][ix & 3] + 0.5) / 16.0
            if alpha <= thresh:
                return
            eff_a = 1.0 if not additive else min(1.0, alpha * 1.15)
        else:
            eff_a = max(0.0, min(1.0, alpha))
        if eff_a <= 0.01:
            return
        o = (iy * self.w + ix) * 4
        dr, dg, db, da = self.buf[o], self.buf[o + 1], self.buf[o + 2], self.buf[o + 3]
        sr, sg, sb = rgb
        if additive:
            if da < 20:
                self.buf[o] = int(sr)
                self.buf[o + 1] = int(sg)
                self.buf[o + 2] = int(sb)
                self.buf[o + 3] = int(min(255, eff_a * 255))
            else:
                self.buf[o] = min(255, int(dr + sr * eff_a * 0.85))
                self.buf[o + 1] = min(255, int(dg + sg * eff_a * 0.85))
                self.buf[o + 2] = min(255, int(db + sb * eff_a * 0.85))
                self.buf[o + 3] = max(da, int(min(255, eff_a * 255)))
        else:
            if da == 0:
                self.buf[o] = int(sr)
                self.buf[o + 1] = int(sg)
                self.buf[o + 2] = int(sb)
                self.buf[o + 3] = int(eff_a * 255)
            else:
                inv = 1.0 - eff_a
                self.buf[o] = int(sr * eff_a + dr * inv)
                self.buf[o + 1] = int(sg * eff_a + dg * inv)
                self.buf[o + 2] = int(sb * eff_a + db * inv)
                self.buf[o + 3] = max(da, int(eff_a * 255))

    def disc(self, cx: float, cy: float, radius: float, rgb, alpha: float = 1.0, additive: bool = False, dither: bool = False):
        r_int = max(0, int(math.ceil(radius)))
        r2 = radius * radius + 0.25
        for dy in range(-r_int, r_int + 1):
            for dx in range(-r_int, r_int + 1):
                if dx * dx + dy * dy <= r2:
                    self.blend(cx + dx, cy + dy, rgb, alpha, additive=additive, dither=dither)

    def line(self, x0: float, y0: float, x1: float, y1: float, thickness: float, rgb, alpha: float = 1.0, additive: bool = False, dither: bool = False):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(math.ceil(dist * 1.4)))
        rad = max(0.0, (thickness - 1.0) * 0.5)
        for i in range(steps + 1):
            t = i / steps
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            if rad <= 0.35:
                self.blend(px, py, rgb, alpha, additive=additive, dither=dither)
            else:
                self.disc(px, py, rad, rgb, alpha, additive=additive, dither=dither)

    def tapered_curve(self, pts, widths, rgb, alpha: float = 1.0, additive: bool = False, dither: bool = False):
        if len(pts) < 2:
            return
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            w0, w1 = widths[i], widths[i + 1]
            dist = math.hypot(x1 - x0, y1 - y0)
            steps = max(1, int(math.ceil(dist * 1.5)))
            for s in range(steps + 1):
                t = s / steps
                w = w0 + (w1 - w0) * t
                if w <= 0.3:
                    continue
                px = x0 + (x1 - x0) * t
                py = y0 + (y1 - y0) * t
                if w <= 1.2:
                    self.blend(px, py, rgb, alpha, additive=additive, dither=dither)
                else:
                    self.disc(px, py, w * 0.5, rgb, alpha, additive=additive, dither=dither)

    def ring(self, cx: float, cy: float, rx: float, ry: float, rgb, alpha: float = 1.0, start_a: float = 0.0, end_a: float = math.tau, thickness: float = 1.4, additive: bool = False, dither: bool = False):
        steps = max(18, int(max(rx, ry) * abs(end_a - start_a) * 1.8))
        rad = max(0.0, (thickness - 1.0) * 0.5)
        for i in range(steps + 1):
            a = start_a + (end_a - start_a) * (i / steps)
            px = cx + math.cos(a) * rx
            py = cy + math.sin(a) * ry
            if rad <= 0.35:
                self.blend(px, py, rgb, alpha, additive=additive, dither=dither)
            else:
                self.disc(px, py, rad, rgb, alpha, additive=additive, dither=dither)

    def star(self, cx: float, cy: float, arm: float, outer_rgb, core_rgb=BONE_BRIGHT, alpha: float = 1.0):
        a = max(2, int(round(arm)))
        for i in range(-a, a + 1):
            fall = 1.0 - abs(i) / (a + 1.0)
            self.blend(cx + i, cy, outer_rgb, alpha * fall, additive=True)
            self.blend(cx, cy + i, outer_rgb, alpha * fall, additive=True)
        d = max(1, int(round(arm * 0.45)))
        for i in range(-d, d + 1):
            self.blend(cx + i, cy + i, core_rgb, alpha * 0.82, additive=True)
            self.blend(cx + i, cy - i, core_rgb, alpha * 0.82, additive=True)
        self.blend(cx, cy, core_rgb, alpha, additive=False)

    def bounds(self):
        minx, maxx, miny, maxy = self.w, -1, self.h, -1
        xs = []
        for y in range(self.h):
            for x in range(self.w):
                if self.buf[(y * self.w + x) * 4 + 3] > 24:
                    if x < minx: minx = x
                    if x > maxx: maxx = x
                    if y < miny: miny = y
                    if y > maxy: maxy = y
                    xs.append((y, x))
        if maxx < 0:
            return (self.w // 2, self.h // 2, self.w // 2, self.h - 4, 0, 0, self.w * 0.5)
        vis_h = max(1, maxy - miny + 1)
        torso_xs = [x for y, x in xs if miny + vis_h * 0.25 <= y <= miny + vis_h * 0.78] or [x for _, x in xs]
        return (minx, miny, maxx, maxy, maxx - minx + 1, vis_h, float(statistics.median(torso_xs)))


def extract_cell(rgba: bytearray, sheet_w: int, frame_rect: dict) -> CellCanvas:
    fx, fy, fw, fh = int(frame_rect["x"]), int(frame_rect["y"]), int(frame_rect["w"]), int(frame_rect["h"])
    c = CellCanvas(fw, fh)
    for y in range(fh):
        so = ((fy + y) * sheet_w + fx) * 4
        do = y * fw * 4
        c.buf[do : do + fw * 4] = rgba[so : so + fw * 4]
    return c


def paste_cell(rgba: bytearray, sheet_w: int, frame_rect: dict, cell: CellCanvas):
    fx, fy, fw, fh = int(frame_rect["x"]), int(frame_rect["y"]), int(frame_rect["w"]), int(frame_rect["h"])
    for y in range(fh):
        do = ((fy + y) * sheet_w + fx) * 4
        so = y * fw * 4
        rgba[do : do + fw * 4] = cell.buf[so : so + fw * 4]


def keep_body_components(cell: CellCanvas, min_ratio: float = 0.08) -> CellCanvas:
    """Removes tiny disconnected floating legacy FX islands (e.g. cyan bars/dots) while keeping the entire character."""
    visited = [[False] * cell.w for _ in range(cell.h)]
    comps = []
    for y in range(cell.h):
        for x in range(cell.w):
            if visited[y][x]:
                continue
            if cell.get(x, y)[3] <= 24:
                continue
            q = collections.deque([(x, y)])
            visited[y][x] = True
            pts = []
            while q:
                cx, cy = q.popleft()
                pts.append((cx, cy))
                for ny in (cy - 1, cy, cy + 1):
                    if ny < 0 or ny >= cell.h:
                        continue
                    for nx in (cx - 1, cx, cx + 1):
                        if nx < 0 or nx >= cell.w or visited[ny][nx]:
                            continue
                        if cell.get(nx, ny)[3] > 24:
                            visited[ny][nx] = True
                            q.append((nx, ny))
            comps.append(pts)
    if not comps:
        return cell.clone()
    max_sz = max(len(c) for c in comps)
    out = CellCanvas(cell.w, cell.h)
    for comp in comps:
        if len(comp) >= max_sz * min_ratio:
            for x, y in comp:
                out.set(x, y, *cell.get(x, y))
    return out


def find_lantern_center(cell: CellCanvas, fallback):
    """Detects the actual warm golden lantern pixels inside player_mortal's clean pose."""
    pts = []
    for y in range(cell.h):
        for x in range(cell.w):
            r, g, b, a = cell.get(x, y)
            if a > 120 and r >= 180 and g >= 110 and b <= 95 and (r - b) >= 95:
                pts.append((x, y))
    if len(pts) >= 4:
        return (float(statistics.median(p[0] for p in pts)), float(statistics.median(p[1] for p in pts)))
    return fallback


def find_red_eye_center(cell: CellCanvas, fallback):
    """Detects shanxiao's exact glowing red eye pixels."""
    pts = []
    for y in range(int(cell.h * 0.55)):
        for x in range(cell.w):
            r, g, b, a = cell.get(x, y)
            if a > 120 and r >= 135 and (r - g) >= 45 and (r - b) >= 45:
                pts.append((x, y))
    if pts:
        return (float(statistics.median(p[0] for p in pts)), float(statistics.median(p[1] for p in pts)))
    return fallback


def find_sword_blade_y(cell: CellCanvas, vx: float, fallback_y: float):
    """Finds Wu-Sheng's extended bright steel sword blade Y row on the facing side."""
    _, _, _, _, _, _, tx = cell.bounds()
    pts_y = []
    for y in range(int(cell.h * 0.3), int(cell.h * 0.85)):
        for x in range(cell.w):
            if vx > 0.3 and x < tx + 10:
                continue
            if vx < -0.3 and x > tx - 10:
                continue
            r, g, b, a = cell.get(x, y)
            if a > 160 and r >= 155 and g >= 165 and b >= 170 and abs(r - b) < 35:
                pts_y.append(y)
    if len(pts_y) >= 4:
        return float(statistics.median(pts_y))
    return fallback_y


def transform_pose(
    src: CellCanvas,
    dx: float = 0.0,
    dy: float = 0.0,
    sx: float = 1.0,
    sy: float = 1.0,
    shear_x: float = 0.0,
    foot_y: float | None = None,
    pivot_x: float | None = None,
    margin_x: int = 3,
    margin_y: int = 2,
) -> CellCanvas:
    """
    Nearest-neighbor anatomical pose transform anchored at ground foot & torso center,
    with automatic cell-margin clamping so faces, weapons, and plumes NEVER clip at cell edges!
    """
    minx, miny, maxx, maxy, _, _, torso_x = src.bounds()
    fy = foot_y if foot_y is not None else float(maxy)
    px = pivot_x if pivot_x is not None else torso_x

    # Pre-check transformed bounding box corners and auto-clamp dx/dy inside margins
    corners = [(minx, miny), (maxx, miny), (minx, maxy), (maxx, maxy)]
    tx_vals = []
    ty_vals = []
    for cx, cy in corners:
        ry = (cy - fy) * sy
        lean = shear_x * (-ry)
        tx_vals.append(px + dx + lean + (cx - px) * sx)
        ty_vals.append(fy + dy + ry)
    if min(tx_vals) < margin_x:
        dx += margin_x - min(tx_vals)
    if max(tx_vals) > src.w - 1 - margin_x:
        dx -= max(tx_vals) - (src.w - 1 - margin_x)
    if min(ty_vals) < margin_y:
        dy += margin_y - min(ty_vals)
    if max(ty_vals) > src.h - 1 - margin_y:
        dy -= max(ty_vals) - (src.h - 1 - margin_y)

    dst = CellCanvas(src.w, src.h)
    inv_sx = 1.0 / max(0.35, sx)
    inv_sy = 1.0 / max(0.35, sy)

    for y in range(src.h):
        rel_y = (y - (fy + dy)) * inv_sy
        sy_coord = fy + rel_y
        lean_shift = shear_x * (-rel_y)
        for x in range(src.w):
            rel_x = (x - (px + dx) - lean_shift) * inv_sx
            sx_coord = px + rel_x
            ix, iy = int(round(sx_coord)), int(round(sy_coord))
            if 0 <= ix < src.w and 0 <= iy < src.h:
                r, g, b, a = src.get(ix, iy)
                if a > 24:
                    dst.set(x, y, r, g, b, a)
    return dst


def composite_over(base: CellCanvas, top: CellCanvas) -> CellCanvas:
    out = base.clone()
    for y in range(base.h):
        for x in range(base.w):
            r, g, b, a = top.get(x, y)
            if a <= 20:
                continue
            out.blend(x, y, (r, g, b), a / 255.0)
    return out


def add_silhouette_ghost(base: CellCanvas, pose: CellCanvas, off_x: int, off_y: int, tint_rgb, alpha: float = 0.44):
    out = CellCanvas(base.w, base.h)
    for y in range(base.h):
        for x in range(base.w):
            _, _, _, a = pose.get(x - off_x, y - off_y)
            if a > 40:
                out.blend(x, y, tint_rgb, alpha, dither=True)
    return composite_over(out, base)


# ---------------------------------------------------------------------------
# 10 COMPLETELY BESPOKE ATTACK FRAME BUILDERS
# ---------------------------------------------------------------------------

def build_mortal_attack_frames(clean_stand: CellCanvas, clean_stride: CellCanvas, dir_name: str):
    """
    提灯少年 · 引灯焚火（单体火球 · 6帧 · 零朱砂 · 精确锁定真实灯笼中心且零裁边）
    """
    vx, vy = DIR_VECTORS[dir_name]
    perp_x, perp_y = -vy, vx
    _, miny, _, maxy, bw, bh, tx = clean_stand.bounds()
    fy = float(maxy)
    fallback_l = (tx + vx * (bw * 0.42), (miny + maxy) * 0.56 + vy * (bh * 0.28))

    frames = []
    # F0: Coiled windup pulling lantern back slightly
    p0 = transform_pose(clean_stand, dx=-vx * 4.0, dy=1.0, sx=0.96, sy=0.95, shear_x=-vx * 0.09, foot_y=fy, pivot_x=tx, margin_x=5)
    lx0, ly0 = find_lantern_center(p0, fallback_l)
    p0.disc(lx0, ly0, 2.5, AMBER_BRIGHT, 0.85, additive=True)
    p0.blend(lx0, ly0, GOLD_WHITE, 1.0)
    frames.append(p0)

    # F1: Lift & channel — golden ember vortex swirling INTO the lantern cage!
    p1 = transform_pose(clean_stand, dx=-vx * 3.0, dy=-2.5, sx=0.98, sy=1.03, shear_x=-vx * 0.03, foot_y=fy, pivot_x=tx, margin_x=8)
    lx1, ly1 = find_lantern_center(p1, fallback_l)
    p1.ring(lx1, ly1, 10.5, 10.5, AMBER_MID, 0.78, thickness=1.3, dither=True)
    p1.ring(lx1, ly1, 6.8, 6.8, AMBER_BRIGHT, 0.92, thickness=1.1, additive=True)
    for k in range(4):
        ang = k * math.pi * 0.5 + 0.4
        p1.line(lx1 + math.cos(ang) * 14, ly1 + math.sin(ang) * 14, lx1 + math.cos(ang) * 6.5, ly1 + math.sin(ang) * 6.5, 1.3, AMBER_BRIGHT, 0.92, additive=True)
    p1.disc(lx1, ly1, 3.6, AMBER_BRIGHT, 0.95, additive=True)
    p1.disc(lx1, ly1, 1.8, GOLD_WHITE, 1.0)
    frames.append(p1)

    # F2: Forward lunge + concentrated golden fireball IGNITION right at lantern mouth!
    p2 = transform_pose(clean_stride, dx=-vx * 1.5, dy=-1.0, sx=1.04, sy=0.98, shear_x=vx * 0.10, foot_y=fy, pivot_x=tx, margin_x=11)
    lx2, ly2 = find_lantern_center(p2, fallback_l)
    fx2, fy2 = max(7, min(p2.w - 8, lx2 + vx * 5.0)), max(7, min(p2.h - 8, ly2 + vy * 5.0))
    p2.disc(fx2, fy2, 7.8, AMBER_DEEP, 0.78, dither=True)
    p2.disc(fx2, fy2, 5.6, AMBER_MID, 0.98)
    p2.disc(fx2, fy2, 4.2, AMBER_BRIGHT, 0.96, additive=True)
    p2.disc(fx2, fy2, 2.2, GOLD_WHITE, 1.0)
    p2.star(fx2 + vx * 1.5, fy2 + vy * 1.5, 7.5, AMBER_BRIGHT, GOLD_WHITE, 0.98)
    frames.append(p2)

    # F3: Peak thrust RELEASE — directional brass-gold muzzle shock-ring + departing fireball head!
    p3 = transform_pose(clean_stride, dx=-vx * 2.0, dy=0.5, sx=1.06, sy=0.95, shear_x=vx * 0.12, foot_y=fy, pivot_x=tx, margin_x=14)
    lx3, ly3 = find_lantern_center(p3, fallback_l)
    mx3, my3 = max(8, min(p3.w - 13, lx3 + vx * 4.5)), max(8, min(p3.h - 10, ly3 + vy * 4.5))
    # Muzzle blast ring perpendicular to direction
    for s in range(-9, 10):
        frac = s / 9.0
        rx_p = mx3 + perp_x * s - vx * (abs(frac) * 2.5)
        ry_p = my3 + perp_y * s - vy * (abs(frac) * 2.5)
        p3.blend(rx_p, ry_p, AMBER_MID, 0.88 * (1 - abs(frac) * 0.35))
        p3.blend(rx_p + vx, ry_p + vy, AMBER_BRIGHT, 0.96 * (1 - abs(frac) * 0.25), additive=True)
    fx3, fy3 = max(6, min(p3.w - 6, mx3 + vx * 7.5)), max(6, min(p3.h - 6, my3 + vy * 7.5))
    p3.line(mx3 - vx * 2, my3 - vy * 2, fx3, fy3, 4.0, AMBER_MID, 0.92)
    p3.line(mx3, my3, fx3, fy3, 2.2, GOLD_WHITE, 0.98, additive=True)
    p3.disc(fx3, fy3, 4.8, AMBER_BRIGHT, 0.96, additive=True)
    p3.disc(fx3, fy3, 2.4, GOLD_WHITE, 1.0)
    for ao, bo in [(-4, 5), (-7, -5), (-2, 8), (-6, 2)]:
        p3.blend(mx3 + vx * ao + perp_x * bo, my3 + vy * ao + perp_y * bo, AMBER_BRIGHT, 0.92, additive=True)
    frames.append(p3)

    # F4: Follow-through settle + rising golden embers above lantern
    p4 = transform_pose(clean_stand, dx=vx * 1.0, dy=0.5, sx=1.01, sy=0.98, shear_x=vx * 0.04, foot_y=fy, pivot_x=tx, margin_x=5)
    lx4, ly4 = find_lantern_center(p4, fallback_l)
    p4.disc(lx4, ly4, 3.0, AMBER_MID, 0.55, dither=True)
    for ox_s, oy_s in [(2, -8), (-2, -12), (5, -15), (-1, -5)]:
        p4.blend(lx4 + ox_s, ly4 + oy_s, AMBER_BRIGHT, 0.88, additive=True)
    frames.append(p4)

    # F5: Clean guard recovery
    p5 = transform_pose(clean_stand, dx=0.0, dy=0.0, sx=1.0, sy=1.0, shear_x=0.0, foot_y=fy, pivot_x=tx, margin_x=3)
    frames.append(p5)
    return frames


def build_sheng_attack_frames(clean_stand: CellCanvas, clean_lunge: CellCanvas, dir_name: str):
    """
    武生（阳面）· 游龙惊鸿（零浮条残留 · 居合闪芒 + 墨影残像长刺 + 双音爆环 · 6帧 · 零朱砂）
    """
    vx, vy = DIR_VECTORS[dir_name]
    perp_x, perp_y = -vy, vx
    _, miny, _, maxy, bw, bh, tx = clean_lunge.bounds()
    fy = float(maxy)
    blade_y = find_sword_blade_y(clean_lunge, vx, miny + bh * 0.62)

    frames = []
    # F0: Coiled deep martial stance leaning back
    p0 = transform_pose(clean_stand, dx=-vx * 4.0, dy=2.0, sx=0.96, sy=0.90, shear_x=-vx * 0.12, foot_y=fy, pivot_x=tx, margin_x=4)
    frames.append(p0)

    # F1: Explosive draw + iaido diamond flash right on sword guard!
    p1 = transform_pose(clean_lunge, dx=-vx * 2.5, dy=1.0, sx=0.98, sy=0.95, shear_x=vx * 0.04, foot_y=fy, pivot_x=tx, margin_x=4)
    gx1 = tx + vx * 8
    gy1 = blade_y + vy * 5
    p1.star(gx1, gy1, 9.0, GREY_STEEL, BONE_BRIGHT, 1.0)
    p1.ring(gx1, gy1, 7.5, 7.5, BONE, 0.62, thickness=1.1, additive=True, dither=True)
    frames.append(p1)

    # F2: Supersonic ink-afterimage lunge + razor calligraphic ink-and-silver sword lance aligned directly on real blade!
    p2_body = transform_pose(clean_lunge, dx=vx * 2.5, dy=0.5, sx=1.06, sy=0.93, shear_x=vx * 0.12, foot_y=fy, pivot_x=tx, margin_x=3)
    p2 = add_silhouette_ghost(p2_body, clean_lunge, int(-vx * 7), int(-vy * 4), INK_SLATE, 0.50)
    by2 = find_sword_blade_y(p2_body, vx, blade_y)
    sx2 = tx + vx * 6
    sy2 = by2 + vy * 2
    ex2 = max(5, min(p2.w - 5, tx + vx * 42))
    ey2 = max(5, min(p2.h - 5, by2 + vy * 34))
    pts2 = [(sx2 + (ex2 - sx2) * (i / 8), sy2 + (ey2 - sy2) * (i / 8)) for i in range(9)]
    p2.tapered_curve(pts2, [2.0, 5.2, 7.2, 7.6, 6.4, 5.0, 3.6, 2.2, 1.0], INK_DEEP, 0.96)
    p2.tapered_curve(pts2, [1.2, 3.2, 4.8, 5.0, 4.2, 3.2, 2.2, 1.4, 0.8], GREY_STEEL, 0.90)
    p2.tapered_curve(pts2, [1.0, 2.2, 3.0, 3.2, 2.6, 2.0, 1.4, 1.0, 0.6], BONE_BRIGHT, 1.0, additive=True)
    p2.line(sx2 + perp_x * 6, sy2 + perp_y * 6, sx2 + (ex2 - sx2) * 0.7 + perp_x * 4, sy2 + (ey2 - sy2) * 0.7 + perp_y * 4, 1.0, BONE, 0.80, additive=True)
    p2.line(sx2 - perp_x * 6, sy2 - perp_y * 6, sx2 + (ex2 - sx2) * 0.7 - perp_x * 4, sy2 + (ey2 - sy2) * 0.7 - perp_y * 4, 1.0, GREY_STEEL, 0.74, additive=True)
    frames.append(p2)

    # F3: Peak pierce hold — double air-piercing sonic rings + blinding cross-starburst at sword tip!
    p3_body = transform_pose(clean_lunge, dx=vx * 3.5, dy=0.0, sx=1.08, sy=0.93, shear_x=vx * 0.14, foot_y=fy, pivot_x=tx, margin_x=3)
    p3 = add_silhouette_ghost(p3_body, clean_lunge, int(-vx * 5), int(-vy * 3), INK_DARK, 0.36)
    by3 = find_sword_blade_y(p3_body, vx, blade_y)
    sx3 = tx + vx * 8
    sy3 = by3 + vy * 2
    ex3 = max(5, min(p3.w - 5, tx + vx * 43))
    ey3 = max(5, min(p3.h - 5, by3 + vy * 35))
    pts3 = [(sx3 + (ex3 - sx3) * (i / 8), sy3 + (ey3 - sy3) * (i / 8)) for i in range(9)]
    p3.tapered_curve(pts3, [1.5, 4.0, 5.4, 5.2, 4.0, 2.8, 2.0, 1.4, 0.8], INK_DEEP, 0.92)
    p3.tapered_curve(pts3, [1.0, 2.4, 3.2, 3.0, 2.4, 1.8, 1.2, 0.9, 0.6], BONE_BRIGHT, 1.0, additive=True)
    for ratio, rad in [(0.44, 9.5), (0.74, 6.5)]:
        rx_c = sx3 + (ex3 - sx3) * ratio
        ry_c = sy3 + (ey3 - sy3) * ratio
        p3.line(rx_c - perp_x * rad, ry_c - perp_y * rad, rx_c + perp_x * rad, ry_c + perp_y * rad, 1.6, BONE_BRIGHT, 0.94, additive=True)
        p3.line(rx_c - vx * 2 - perp_x * (rad * 0.8), ry_c - vy * 2 - perp_y * (rad * 0.8), rx_c - vx * 2 + perp_x * (rad * 0.8), ry_c - vy * 2 + perp_y * (rad * 0.8), 1.2, INK_SLATE, 0.82)
    p3.star(ex3, ey3, 9.5, BONE, BONE_BRIGHT, 1.0)
    frames.append(p3)

    # F4: Hard heel-brake Peking Opera finish pose + ink boot dust
    p4 = transform_pose(clean_lunge, dx=vx * 1.0, dy=0.5, sx=1.01, sy=0.98, shear_x=-vx * 0.06, foot_y=fy, pivot_x=tx, margin_x=3)
    for k in range(5):
        p4.disc(tx + vx * (4 + k * 2.5), fy - 2 - (k % 2) * 2, 1.6, GREY_STEEL, 0.68, dither=True)
    frames.append(p4)

    # F5: Upright martial stance recovery
    p5 = transform_pose(clean_stand, dx=0.0, dy=0.0, sx=1.0, sy=1.0, shear_x=0.0, foot_y=fy, pivot_x=tx, margin_x=3)
    frames.append(p5)
    return frames


def build_dan_attack_frames(clean_stand: CellCanvas, clean_dance: CellCanvas, dir_name: str):
    """
    青衣旦（阴面）· 水袖惊鸿（零旧青点弧残留 · 双层S形水袖绫带 + 浮花 · 6帧 · 零朱砂）
    """
    vx, vy = DIR_VECTORS[dir_name]
    _, miny, _, maxy, bw, bh, tx = clean_dance.bounds()
    fy = float(maxy)
    cy = miny + bh * 0.50
    base_ang = math.atan2(vy, vx)

    def draw_silk_ribbon(canvas: CellCanvas, start_a: float, end_a: float, radius: float, amp: float, max_w: float, outer_col, inner_col, alpha: float):
        pts = []
        ws_out = []
        ws_in = []
        steps = 22
        for i in range(steps + 1):
            u = i / steps
            a = start_a + (end_a - start_a) * u
            r = radius + math.sin(u * math.pi * 2.5) * amp
            pts.append((tx + math.cos(a) * r, cy + math.sin(a) * (r * 0.78)))
            env = math.sin(u * math.pi)
            ws_out.append(max(1.2, max_w * env + 1.4))
            ws_in.append(max(0.8, max_w * 0.52 * env + 0.8))
        canvas.tapered_curve(pts, ws_out, INK_DEEP, alpha * 0.85)
        canvas.tapered_curve(pts, [w * 0.78 for w in ws_out], outer_col, alpha * 0.94)
        canvas.tapered_curve(pts, ws_in, inner_col, alpha, additive=True)

    frames = []
    # F0: Inward pirouette gather + lotus water ripple
    p0 = transform_pose(clean_stand, dx=-vx * 2.0, dy=-1.0, sx=0.88, sy=1.03, shear_x=-vx * 0.08, foot_y=fy, pivot_x=tx, margin_x=4)
    p0.ring(tx, fy - 3, 14, 5.5, SAGE_MID, 0.78, thickness=1.3, dither=True)
    p0.ring(tx, fy - 3, 10, 4.0, JADE_PEARL, 0.82, thickness=1.0, additive=True)
    frames.append(p0)

    # F1: Rising spin unfurling first luminous S-curve silk sleeve!
    p1 = transform_pose(clean_dance, dx=vx * 1.0, dy=-3.0, sx=0.96, sy=1.04, shear_x=vx * 0.06, foot_y=fy, pivot_x=tx, margin_x=4)
    draw_silk_ribbon(p1, base_ang - 1.85, base_ang + 0.45, 22.0, 5.0, 5.8, SAGE_LIGHT, BONE_BRIGHT, 0.94)
    frames.append(p1)

    # F2: Levitating Grand Flourish — TWIN billowing S-curve calligraphy water-sleeves + floating jade petals!
    p2 = transform_pose(clean_dance, dx=vx * 2.5, dy=-4.5, sx=1.08, sy=1.02, shear_x=vx * 0.10, foot_y=fy, pivot_x=tx, margin_x=4)
    draw_silk_ribbon(p2, base_ang - 1.85, base_ang + 1.65, 28.0, 5.5, 7.0, SAGE_MID, JADE_PEARL, 0.96)
    draw_silk_ribbon(p2, base_ang - 1.35, base_ang + 1.85, 21.0, -4.8, 5.2, BONE, BONE_BRIGHT, 0.98)
    for k in range(7):
        pa = base_ang - 1.5 + k * 0.52
        pr = 31.5 + (k % 2) * 4.5
        p2.disc(tx + math.cos(pa) * pr, cy + math.sin(pa) * pr * 0.78, 1.5, JADE_PEARL if k % 2 == 0 else SAGE_LIGHT, 0.96, additive=True)
    frames.append(p2)

    # F3: Gust release — sweeping outer crescent wind-wall breaking off!
    p3 = transform_pose(clean_dance, dx=vx * 3.5, dy=-2.5, sx=1.06, sy=0.98, shear_x=vx * 0.09, foot_y=fy, pivot_x=tx, margin_x=4)
    draw_silk_ribbon(p3, base_ang - 1.05, base_ang + 1.45, 31.5, 3.0, 6.0, SAGE_LIGHT, BONE_BRIGHT, 0.94)
    p3.star(max(5, min(p3.w - 5, tx + math.cos(base_ang) * 33)), max(5, min(p3.h - 5, cy + math.sin(base_ang) * 25)), 6.2, SAGE_LIGHT, BONE_BRIGHT, 0.98)
    for k in range(5):
        pa = base_ang - 0.9 + k * 0.45
        p3.blend(tx + math.cos(pa) * 35, cy + math.sin(pa) * 28, BONE_BRIGHT, 0.94, additive=True)
    frames.append(p3)

    # F4: Graceful counter-twirl landing with trailing silk tail
    p4 = transform_pose(clean_dance, dx=vx * 1.5, dy=-1.0, sx=0.93, sy=1.01, shear_x=-vx * 0.05, foot_y=fy, pivot_x=tx, margin_x=4)
    draw_silk_ribbon(p4, base_ang + 0.45, base_ang + 2.35, 19.5, 3.8, 3.8, SAGE_LIGHT, JADE_PEARL, 0.72)
    frames.append(p4)

    # F5: Poised recovery
    p5 = transform_pose(clean_stand, dx=0.0, dy=0.0, sx=1.0, sy=1.0, shear_x=0.0, foot_y=fy, pivot_x=tx, margin_x=3)
    frames.append(p5)
    return frames


def build_enemy_attack_frames(actor_key: str, clean0: CellCanvas, clean1: CellCanvas, dir_name: str):
    """
    Rebuilds all 7 enemies' 4-frame attack animations with auto-clamped cell margins (ZERO clipped faces/snouts!)
    and 7 completely distinct visual signatures.
    """
    vx, vy = DIR_VECTORS[dir_name]
    perp_x, perp_y = -vy, vx
    _, miny, _, maxy, bw, bh, tx = clean1.bounds()
    fy = float(maxy)
    cy = miny + bh * 0.52

    if actor_key == "wolf":
        f0 = transform_pose(clean0, dx=-vx * 3.0, dy=1.5, sx=0.95, sy=0.88, shear_x=-vx * 0.12, foot_y=fy, pivot_x=tx, margin_x=4)
        f1 = transform_pose(clean1, dx=vx * 2.0, dy=-3.5, sx=1.10, sy=0.92, shear_x=vx * 0.12, foot_y=fy, pivot_x=tx, margin_x=6)
        f2_body = transform_pose(clean1, dx=vx * 2.5, dy=-2.0, sx=1.12, sy=0.91, shear_x=vx * 0.14, foot_y=fy, pivot_x=tx, margin_x=9)
        f2 = add_silhouette_ghost(f2_body, clean1, int(-vx * 5), int(-vy * 3), INK_SLATE, 0.44)
        _, _, bmax_x, _, _, _, btx = f2_body.bounds()
        fx_c = max(8, min(f2.w - 8, btx + vx * (bw * 0.36)))
        fy_c = max(8, min(f2.h - 8, cy + vy * (bh * 0.32)))
        for off in (-4.5, 0.0, 4.5):
            cx_k = fx_c + perp_x * off
            cy_k = fy_c + perp_y * off
            f2.line(cx_k - vx * 5 - perp_x * 5, cy_k - vy * 5 - perp_y * 5, cx_k + vx * 7 + perp_x * 5, cy_k + vy * 7 + perp_y * 5, 2.5, INK_DEEP, 0.95)
            f2.line(cx_k - vx * 4 - perp_x * 4, cy_k - vy * 4 - perp_y * 4, cx_k + vx * 7 + perp_x * 5, cy_k + vy * 7 + perp_y * 5, 1.3, BONE_BRIGHT, 0.98, additive=True)
        f2.line(fx_c - perp_x * 6, fy_c - perp_y * 6, fx_c + vx * 6 + perp_x * 4, fy_c + vy * 6 + perp_y * 4, 1.5, BONE_BRIGHT, 0.96, additive=True)
        f3 = transform_pose(clean0, dx=vx * 1.0, dy=0.5, sx=1.02, sy=0.98, shear_x=-vx * 0.05, foot_y=fy, pivot_x=tx, margin_x=4)
        return [f0, f1, f2, f3]

    if actor_key == "boar":
        f0 = transform_pose(clean0, dx=-vx * 3.0, dy=1.5, sx=0.94, sy=0.92, shear_x=-vx * 0.12, foot_y=fy, pivot_x=tx, margin_x=4)
        for k in range(3):
            f0.disc(tx - vx * (6 + k * 3), fy - 1 - k, 1.5, AMBER_BRIGHT, 0.85, additive=True)
        f1 = transform_pose(clean1, dx=vx * 1.5, dy=1.0, sx=1.06, sy=0.91, shear_x=vx * 0.10, foot_y=fy, pivot_x=tx, margin_x=6)
        _, _, _, _, _, _, tx1 = f1.bounds()
        f1.star(max(6, min(f1.w - 6, tx1 + vx * (bw * 0.42))), max(6, min(f1.h - 6, cy + vy * (bh * 0.34))), 4.8, AMBER_BRIGHT, GOLD_WHITE, 0.95)
        f2_body = transform_pose(clean1, dx=vx * 2.5, dy=0.5, sx=1.12, sy=0.89, shear_x=vx * 0.14, foot_y=fy, pivot_x=tx, margin_x=9)
        f2 = add_silhouette_ghost(f2_body, clean1, int(-vx * 5), int(-vy * 3), AMBER_DEEP, 0.40)
        _, _, _, _, _, _, tx2 = f2_body.bounds()
        tip_x = max(7, min(f2.w - 4, tx2 + vx * (bw * 0.46 + 4)))
        tip_y = max(7, min(f2.h - 4, cy + vy * (bh * 0.40 + 3)))
        for sign in (-1, 1):
            bx, by = tip_x - vx * 12 + perp_x * (10 * sign), tip_y - vy * 12 + perp_y * (10 * sign)
            f2.line(bx, by, tip_x, tip_y, 2.8, INK_DEEP, 0.94)
            f2.line(bx, by, tip_x, tip_y, 1.5, BONE_BRIGHT, 0.98, additive=True)
            f2.line(bx - vx * 4, by - vy * 4, tip_x - vx * 4, tip_y - vy * 4, 1.2, AMBER_BRIGHT, 0.88, additive=True)
        for k in range(4):
            f2.disc(tx2 - vx * (6 + k * 3), fy - 2, 2.0, BONE_DARK, 0.72, dither=True)
        f3 = transform_pose(clean0, dx=vx * 1.5, dy=0.5, sx=0.97, sy=1.02, shear_x=-vx * 0.08, foot_y=fy, pivot_x=tx, margin_x=4)
        return [f0, f1, f2, f3]

    if actor_key == "treant":
        # STRICTLY ZERO vermilion!
        f0 = transform_pose(clean0, dx=0.0, dy=-3.0, sx=0.96, sy=1.06, shear_x=-vx * 0.05, foot_y=fy, pivot_x=tx, margin_x=4)
        f1 = transform_pose(clean1, dx=vx * 1.5, dy=2.0, sx=1.08, sy=0.88, shear_x=vx * 0.09, foot_y=fy, pivot_x=tx, margin_x=4)
        f1.ring(tx, fy - 2, 16, 5.5, SAGE_LIGHT, 0.86, thickness=1.4, additive=True)
        f2 = transform_pose(clean1, dx=vx * 2.0, dy=1.5, sx=1.10, sy=0.89, shear_x=vx * 0.10, foot_y=fy, pivot_x=tx, margin_x=7)
        _, _, _, _, _, _, tx2 = f2.bounds()
        sp_base_x = max(9, min(f2.w - 9, tx2 + vx * (bw * 0.36)))
        for sp_dx, sp_h, lean in [(-7, 15, -3), (-1, 21, -1), (5, 22, 2), (10, 16, 3)]:
            bx = max(4, min(f2.w - 4, sp_base_x + perp_x * sp_dx * 0.55 + vx * 2))
            by = fy - 1
            ex = max(3, min(f2.w - 3, bx + lean + vx * 2))
            ey = max(3, by - sp_h)
            f2.tapered_curve([(bx, by), (ex, ey)], [4.0, 1.0], INK_DEEP, 0.96)
            f2.tapered_curve([(bx, by), (ex, ey)], [2.5, 0.8], SAGE_MID, 0.95)
            f2.line(bx, by - 2, ex, ey, 1.0, SAGE_LIGHT, 0.94, additive=True)
        for lx, ly in [(-9, -18), (5, -24), (11, -14), (-3, -27)]:
            f2.disc(max(3, min(f2.w - 3, sp_base_x + lx)), max(3, fy + ly), 1.3, SAGE_LIGHT, 0.92, additive=True)
        f3 = transform_pose(clean0, dx=vx * 1.0, dy=0.5, sx=1.02, sy=0.98, shear_x=0.0, foot_y=fy, pivot_x=tx, margin_x=4)
        return [f0, f1, f2, f3]

    if actor_key == "ghost":
        f0 = transform_pose(clean0, dx=-vx * 2.5, dy=-1.5, sx=0.90, sy=1.05, shear_x=-vx * 0.08, foot_y=fy, pivot_x=tx, margin_x=5)
        f1 = transform_pose(clean1, dx=vx * 1.0, dy=-3.5, sx=1.06, sy=1.04, shear_x=vx * 0.12, foot_y=fy, pivot_x=tx, margin_x=9)
        _, _, _, _, _, _, tx1 = f1.bounds()
        gx1, gy1 = max(9, min(f1.w - 9, tx1 + vx * 12)), max(9, min(f1.h - 9, cy + vy * 10))
        f1.ring(gx1, gy1, 7.0, 9.0, SAGE_LIGHT, 0.85, thickness=1.2, additive=True)
        f2_body = transform_pose(clean1, dx=vx * 1.5, dy=-4.0, sx=1.08, sy=1.03, shear_x=vx * 0.14, foot_y=fy, pivot_x=tx, margin_x=11)
        f2 = add_silhouette_ghost(f2_body, clean1, int(-vx * 5), int(-vy * 3), SAGE_MID, 0.45)
        _, _, _, _, _, _, tx2 = f2_body.bounds()
        gx2, gy2 = max(11, min(f2.w - 11, tx2 + vx * 13)), max(11, min(f2.h - 11, cy + vy * 10))
        f2.ring(gx2, gy2, 9.5, 12.0, SAGE_MID, 0.86, thickness=1.4, dither=True)
        f2.ring(gx2, gy2, 5.8, 7.8, JADE_PEARL, 0.96, thickness=1.2, additive=True)
        for sign in (-1, 1):
            wx = max(4, min(f2.w - 4, gx2 + perp_x * (9 * sign)))
            wy = max(4, min(f2.h - 4, gy2 + perp_y * (9 * sign)))
            f2.disc(wx, wy, 3.0, SAGE_LIGHT, 0.90, additive=True)
            f2.disc(wx, wy, 1.4, BONE_BRIGHT, 1.0)
        f3 = transform_pose(clean0, dx=vx * 0.5, dy=-1.0, sx=0.97, sy=1.02, shear_x=0.0, foot_y=fy, pivot_x=tx, margin_x=4)
        return [f0, f1, f2, f3]

    if actor_key == "jiangshi":
        f0 = transform_pose(clean0, dx=-vx * 1.0, dy=2.0, sx=1.05, sy=0.88, shear_x=0.0, foot_y=fy, pivot_x=tx, margin_x=4)
        f1 = transform_pose(clean1, dx=vx * 1.5, dy=-6.0, sx=0.95, sy=1.08, shear_x=vx * 0.10, foot_y=fy, pivot_x=tx, margin_x=6)
        f1.ring(tx, fy - 1, 11, 4.0, BONE_DARK, 0.74, thickness=1.2, dither=True)
        f2 = transform_pose(clean1, dx=vx * 2.0, dy=1.0, sx=1.06, sy=0.93, shear_x=vx * 0.14, foot_y=fy, pivot_x=tx, margin_x=10)
        _, _, _, _, _, _, tx2 = f2.bounds()
        jx = max(8, min(f2.w - 8, tx2 + vx * 13))
        jy = max(12, min(f2.h - 12, cy + vy * 8))
        for off in (-4.0, 4.0):
            nx0, ny0 = jx + perp_x * off, jy - 11 + perp_y * off * 0.3
            nx1, ny1 = jx + vx * 3 + perp_x * off, jy + 10 + perp_y * off * 0.3
            f2.line(nx0, ny0, nx1, ny1, 2.8, INK_DEEP, 0.96)
            f2.line(nx0, ny0, nx1, ny1, 1.4, BONE_BRIGHT, 0.98, additive=True)
        f2.disc(jx, jy - 11, 2.0, AMBER_BRIGHT, 0.92, additive=True)
        f3 = transform_pose(clean0, dx=vx * 1.0, dy=1.0, sx=1.02, sy=0.96, shear_x=0.0, foot_y=fy, pivot_x=tx, margin_x=4)
        return [f0, f1, f2, f3]

    if actor_key == "shanxiao":
        # Elite Vermilion ALLOWED — auto-locked red eye flare + ZERO snout clipping!
        f0 = transform_pose(clean0, dx=-vx * 3.0, dy=2.0, sx=1.04, sy=0.92, shear_x=-vx * 0.08, foot_y=fy, pivot_x=tx, margin_x=4)
        ex0, ey0 = find_red_eye_center(f0, (tx + vx * 12, miny + bh * 0.24))
        f0.star(ex0, ey0, 6.5, VERMILION_BRIGHT, GOLD_WHITE, 0.98)
        f1 = transform_pose(clean1, dx=vx * 0.5, dy=-5.5, sx=0.96, sy=1.06, shear_x=vx * 0.05, foot_y=fy, pivot_x=tx, margin_x=4)
        ex1, ey1 = find_red_eye_center(f1, (tx + vx * 13, miny + bh * 0.18))
        f1.star(ex1, ey1, 8.2, VERMILION_BRIGHT, BONE_BRIGHT, 1.0)
        f2 = transform_pose(clean1, dx=-vx * 1.0, dy=2.5, sx=1.08, sy=0.89, shear_x=vx * 0.10, foot_y=fy, pivot_x=tx, margin_x=4)
        _, _, _, _, _, _, tx2 = f2.bounds()
        gx = max(22, min(f2.w - 22, tx2 + vx * 16))
        gy = fy - 4
        f2.ring(gx, gy, 20, 8.5, VERMILION_DARK, 0.94, thickness=2.6)
        f2.ring(gx, gy, 19, 8.0, VERMILION_BRIGHT, 0.96, thickness=1.4, additive=True)
        for ang_d in (-2.4, -1.6, -0.7, 0.4, 1.4, 2.5):
            f2.line(gx, gy, gx + math.cos(ang_d) * 21, gy + math.sin(ang_d) * 9, 2.0, INK_DEEP, 0.95)
            f2.line(gx, gy, gx + math.cos(ang_d) * 21, gy + math.sin(ang_d) * 9, 1.1, VERMILION_BRIGHT, 0.92, additive=True)
        for bx, by in [(-11, -20), (7, -26), (15, -15), (-3, -30)]:
            f2.disc(max(4, min(f2.w - 4, gx + bx)), max(4, gy + by), 2.3, INK_SLATE, 0.95)
            f2.blend(max(4, min(f2.w - 4, gx + bx - 1)), max(4, gy + by - 1), BONE, 0.88)
        f3 = transform_pose(clean0, dx=vx * 1.0, dy=0.5, sx=1.02, sy=0.98, shear_x=0.0, foot_y=fy, pivot_x=tx, margin_x=4)
        return [f0, f1, f2, f3]

    # boss_magistrate · 朱笔勾魂 · 敕令天诛（Boss · 允许朱砂）
    f0 = transform_pose(clean0, dx=-vx * 2.5, dy=-2.5, sx=0.96, sy=1.04, shear_x=-vx * 0.06, foot_y=fy, pivot_x=tx, margin_x=4)
    f0.star(tx + vx * 8, miny + bh * 0.28, 7.5, VERMILION_BRIGHT, GOLD_WHITE, 0.98)
    f1 = transform_pose(clean1, dx=vx * 1.5, dy=-1.0, sx=1.04, sy=1.01, shear_x=vx * 0.08, foot_y=fy, pivot_x=tx, margin_x=4)
    base_a = math.atan2(vy, vx)
    pts_b, ws_b = [], []
    for i in range(19):
        u = i / 18
        a = base_a - 1.55 + u * 3.1
        pts_b.append((tx + math.cos(a) * 32, cy + math.sin(a) * 26))
        ws_b.append(max(1.5, 6.2 * math.sin(u * math.pi) + 1.5))
    f1.tapered_curve(pts_b, ws_b, INK_DEEP, 0.94)
    f1.tapered_curve(pts_b, [w * 0.65 for w in ws_b], VERMILION_BRIGHT, 0.96, additive=True)
    f2_body = transform_pose(clean1, dx=vx * 3.0, dy=0.5, sx=1.07, sy=0.96, shear_x=vx * 0.12, foot_y=fy, pivot_x=tx, margin_x=4)
    f2 = add_silhouette_ghost(f2_body, clean1, int(-vx * 5), int(-vy * 3), VERMILION_DARK, 0.40)
    for i_t in (-1, 0, 1):
        ang_t = base_a + i_t * 0.36
        px_t = max(8, min(f2.w - 8, tx + math.cos(ang_t) * 33))
        py_t = max(8, min(f2.h - 8, cy + math.sin(ang_t) * 25))
        f2.line(px_t - vx * 3, py_t - vy * 3 - 4, px_t + vx * 3, py_t + vy * 3 + 4, 4.0, VERMILION_MID, 0.98)
        f2.line(px_t, py_t - 3, px_t, py_t + 3, 1.5, AMBER_BRIGHT, 0.98, additive=True)
        f2.star(px_t, py_t, 5.0, VERMILION_BRIGHT, GOLD_WHITE, 0.96)
    f2.ring(tx, fy - 3, 22, 8.5, VERMILION_BRIGHT, 0.88, thickness=1.5, additive=True)
    f3 = transform_pose(clean0, dx=vx * 1.0, dy=0.0, sx=1.0, sy=1.0, shear_x=-vx * 0.04, foot_y=fy, pivot_x=tx, margin_x=4)
    return [f0, f1, f2, f3]


def main():
    manifest_path = "assets/sprites/cel_manifest.json"
    manifest = json.load(open(manifest_path, encoding="utf-8"))

    HERO_DURATIONS = {
        "player_mortal": [92.0, 82.0, 62.0, 74.0, 86.0, 96.0],
        "player_sheng": [86.0, 56.0, 52.0, 72.0, 84.0, 92.0],
        "player_dan": [88.0, 68.0, 66.0, 76.0, 86.0, 96.0],
    }
    ENEMY_DURATIONS = {
        "wolf": [78.0, 58.0, 68.0, 88.0],
        "boar": [110.0, 72.0, 76.0, 96.0],
        "treant": [115.0, 78.0, 88.0, 105.0],
        "ghost": [92.0, 68.0, 82.0, 98.0],
        "jiangshi": [96.0, 66.0, 78.0, 96.0],
        "shanxiao": [110.0, 74.0, 88.0, 108.0],
        "boss_magistrate": [108.0, 78.0, 92.0, 110.0],
    }

    for actor in manifest["actors"]:
        key = actor["key"]
        png_path = os.path.join("assets/sprites", actor["file"])
        json_path = os.path.join("assets/sprites", actor["json_file"])
        w, h, rgba = read_png_rgba(png_path)
        doc = json.load(open(json_path, encoding="utf-8"))
        frames = doc["frames"]
        tags = {t["name"]: (int(t["from"]), int(t["to"])) for t in doc["meta"]["frameTags"]}

        updated_dirs = 0
        for d in actor["directions"]:
            at_name = f"attack_{d}"
            if at_name not in tags:
                continue
            s, e = tags[at_name]
            idxs = list(range(s, e + 1))

            idle_tag = f"idle_{d}"
            move_tag = f"move_{d}"
            idle_idx = tags[idle_tag][0] if idle_tag in tags else idxs[0]
            move_idx = tags[move_tag][0] if move_tag in tags else idxs[0]

            raw_f0 = extract_cell(rgba, w, frames[idxs[0]]["frame"])
            raw_f1 = extract_cell(rgba, w, frames[idxs[min(1, len(idxs) - 1)]]["frame"])
            raw_f4 = extract_cell(rgba, w, frames[idxs[min(4, len(idxs) - 1)]]["frame"])
            clean_idle = extract_cell(rgba, w, frames[idle_idx]["frame"])
            clean_move = extract_cell(rgba, w, frames[move_idx]["frame"])

            if key == "player_mortal":
                new_cells = build_mortal_attack_frames(clean_idle, clean_move, d)
            elif key == "player_sheng":
                # idxs[4] is the 100% CLEAN crouched sword thrust (ZERO floating cyan bar!)
                clean_lunge = keep_body_components(raw_f4, min_ratio=0.06)
                new_cells = build_sheng_attack_frames(clean_idle, clean_lunge, d)
            elif key == "player_dan":
                # idxs[4] is the 100% CLEAN leaning water-sleeve dance pose (ZERO dotted cyan arc!)
                clean_dance = keep_body_components(raw_f4, min_ratio=0.06)
                new_cells = build_dan_attack_frames(clean_idle, clean_dance, d)
            else:
                new_cells = build_enemy_attack_frames(key, raw_f0, raw_f1, d)

            _, _, _, base_foot, _, _, base_tx = clean_idle.bounds()
            durs = HERO_DURATIONS.get(key) or ENEMY_DURATIONS.get(key) or [85.0] * len(idxs)

            for i, fi in enumerate(idxs):
                cell = new_cells[min(i, len(new_cells) - 1)]
                paste_cell(rgba, w, frames[fi]["frame"], cell)
                frames[fi]["pivot_x"] = round(base_tx, 1)
                frames[fi]["pivot_y"] = round(float(base_foot), 1)
                frames[fi]["duration"] = durs[min(i, len(durs) - 1)]

            updated_dirs += 1

        write_png_rgba(png_path, w, h, rgba)
        with open(json_path, "w", encoding="utf-8") as jf:
            json.dump(doc, jf, indent=2, ensure_ascii=False)
        print(f"Perfected {key:16s}: {updated_dirs} directional attack animations updated")


if __name__ == "__main__":
    main()
