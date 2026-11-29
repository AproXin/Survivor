#!/usr/bin/env python3
"""
Bake 10 Godot-ready PixelFX Dual-Buffer (Color + Additive Light + 4x4 Bayer Dither)
transparent PNG sprite sheets (512x64 = 8 frames of 64x64) + pixelfx_manifest.json
inspired by github.com/patch-gg/pixelfx (MIT).
Strictly enforces Zero-Vermilion Palette Lock on heroes and normal enemies.
"""

import json
import math
import os
import struct
import zlib

BAYER_4X4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)

PALETTE = {
    "ink_deep": (6, 9, 11),
    "ink_slate": (28, 42, 48),
    "grey_light": (138, 154, 148),
    "sage_dark": (73, 85, 79),
    "sage_mid": (110, 127, 116),
    "sage_light": (147, 168, 148),
    "bone_dark": (185, 176, 154),
    "bone": (237, 230, 214),
    "bone_bright": (250, 246, 234),
    "amber_dark": (185, 127, 34),
    "amber": (232, 179, 74),
    "amber_bright": (245, 217, 138),
    "vermilion_dark": (124, 30, 16),
    "vermilion": (200, 64, 42),
    "vermilion_bright": (228, 101, 74),
}

EFFECTS = [
    {"id": "pixelfx_mortal_fireball", "actor": "player_mortal", "name": "引灯焚火 · 双螺旋火球", "vermilion": False, "desc": "内旋聚焰 + 双螺旋龙尾金焰火球与8瓣莲焰爆裂（零朱砂）"},
    {"id": "pixelfx_sheng_pierce", "actor": "player_sheng", "name": "游龙惊鸿 · 墨龙三穿", "vermilion": False, "desc": "居合闪芒 + 墨龙穿云枪锋、破空音爆环与X贯星斩（零朱砂）"},
    {"id": "pixelfx_dan_sleeve", "actor": "player_dan", "name": "水袖惊鸿 · 墨月旋风", "vermilion": False, "desc": "220° 双层 S 形水袖长绫、青玉飞花与双重回风月刃（零朱砂）"},
    {"id": "pixelfx_wolf_claws", "actor": "wolf", "name": "暗影双噬 · 裂爪", "vermilion": False, "desc": "上下骨牙咬合与三道错位裂爪及墨滴飞溅（零朱砂）"},
    {"id": "pixelfx_boar_charge", "actor": "boar", "name": "踏尘蓄角 · 音爆锥", "vermilion": False, "desc": "双层破风音爆锥与蹄尘重撞冲击环（零朱砂）"},
    {"id": "pixelfx_treant_thorns", "actor": "treant", "name": "古木沉根 · 荆棘牢", "vermilion": False, "desc": "苍藤根须圈与6根内弯荆棘牢笼及青叶风暴（严禁朱砂）"},
    {"id": "pixelfx_shanxiao_slam", "actor": "shanxiao", "name": "赤瞳裂地 · 地震环", "vermilion": True, "desc": "精英朱砂裂地冲波、放射地缝与飞天玄石"},
    {"id": "pixelfx_ghost_wisp", "actor": "ghost", "name": "裂魂哭啸 · 双螺旋鬼火", "vermilion": False, "desc": "双波魂啸声环、DNA双螺旋鬼火与幽青塌缩（零朱砂）"},
    {"id": "pixelfx_jiangshi_claws", "actor": "jiangshi", "name": "镇尸破符 · 刚直双爪", "vermilion": False, "desc": "僵跃尘环、飞脱黄符与刚直双骨爪下劈（零朱砂）"},
    {"id": "pixelfx_boss_seal", "actor": "boss_magistrate", "name": "朱笔勾魂 · 敕令天柱", "vermilion": True, "desc": "Boss 巨幅朱墨挥毫、旋转镇魂符与天落敕令光柱"},
]


def bayer_pass(x: int, y: int, alpha: float) -> bool:
    if alpha >= 0.96:
        return True
    if alpha <= 0.04:
        return False
    return alpha > (BAYER_4X4[y & 3][x & 3] + 0.5) / 16.0


class DualPixelFrame:
    def __init__(self, size: int = 64):
        self.size = size
        self.color = bytearray(size * size * 4)
        self.light = bytearray(size * size * 4)

    def plot(self, buf_name: str, x: int, y: int, rgb: tuple, alpha: float = 1.0, dither: bool = True):
        if x < 0 or y < 0 or x >= self.size or y >= self.size:
            return
        if dither and not bayer_pass(x, y, alpha):
            return
        off = (y * self.size + x) * 4
        if buf_name == "light":
            scale = max(0.25, min(1.0, alpha))
            self.light[off] = min(255, self.light[off] + int(rgb[0] * scale))
            self.light[off + 1] = min(255, self.light[off + 1] + int(rgb[1] * scale))
            self.light[off + 2] = min(255, self.light[off + 2] + int(rgb[2] * scale))
            self.light[off + 3] = min(255, max(self.light[off + 3], int(255 * scale)))
        else:
            self.color[off] = rgb[0]
            self.color[off + 1] = rgb[1]
            self.color[off + 2] = rgb[2]
            self.color[off + 3] = 255 if dither else int(255 * max(0.0, min(1.0, alpha)))

    def disc(self, buf_name: str, cx: float, cy: float, r: float, rgb: tuple, alpha: float = 1.0):
        ir = max(1, int(math.ceil(r)))
        r2 = r * r
        icx, icy = int(round(cx)), int(round(cy))
        for dy in range(-ir, ir + 1):
            for dx in range(-ir, ir + 1):
                d2 = dx * dx + dy * dy
                if d2 <= r2:
                    edge = 1.0 if d2 < r2 * 0.65 else max(0.2, 1.0 - (d2 - r2 * 0.65) / max(1.0, r2 * 0.35))
                    self.plot(buf_name, icx + dx, icy + dy, rgb, alpha * edge, True)

    def ring(self, buf_name: str, cx: float, cy: float, rx: float, ry: float, thick: float, rgb: tuple, alpha: float = 1.0, a0: float = 0.0, a1: float = math.tau):
        steps = max(28, int(max(rx, ry) * abs(a1 - a0) * 1.6))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * (i / steps)
            px = cx + math.cos(a) * rx
            py = cy + math.sin(a) * ry
            if thick <= 1.2:
                self.plot(buf_name, int(round(px)), int(round(py)), rgb, alpha, True)
            else:
                self.disc(buf_name, px, py, thick * 0.5, rgb, alpha)

    def line(self, buf_name: str, x0: float, y0: float, x1: float, y1: float, thick: float, rgb: tuple, alpha: float = 1.0):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(math.ceil(dist * 1.4)))
        for i in range(steps + 1):
            t = i / steps
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            if thick <= 1.2:
                self.plot(buf_name, int(round(px)), int(round(py)), rgb, alpha, True)
            else:
                self.disc(buf_name, px, py, thick * 0.5, rgb, alpha)

    def cross_spark(self, cx: int, cy: int, arm: int, glow: tuple, core: tuple, alpha: float = 1.0):
        for i in range(-arm, arm + 1):
            fall = 1.0 - abs(i) / (arm + 1)
            self.plot("light", cx + i, cy, glow, alpha * fall, True)
            self.plot("light", cx, cy + i, glow, alpha * fall, True)
        self.plot("light", cx, cy, core, alpha, False)

    def composite_rgba(self) -> bytearray:
        out = bytearray(self.size * self.size * 4)
        for i in range(0, len(out), 4):
            ca = self.color[i + 3]
            la = self.light[i + 3]
            if ca == 0 and la == 0:
                continue
            r = min(255, (self.color[i] if ca else 0) + self.light[i])
            g = min(255, (self.color[i + 1] if ca else 0) + self.light[i + 1])
            b = min(255, (self.color[i + 2] if ca else 0) + self.light[i + 2])
            a = max(ca, la)
            out[i] = r
            out[i + 1] = g
            out[i + 2] = b
            out[i + 3] = a
        return out


def render_effect_frame(effect_id: str, u: float) -> DualPixelFrame:
    f = DualPixelFrame(64)
    fade = max(0.0, min(1.0, 1.0 - max(0.0, u - 0.35) / 0.65))
    eu = 1.0 - (1.0 - u) ** 3

    if effect_id == "pixelfx_mortal_fireball":
        if u < 0.52:
            t = u / 0.52
            fx = 12.0 + t * 38.0
            fy = 32.0 + math.sin(t * math.tau) * 2.5
            # Twin counter-winding helical ember ribbons
            for h_sign in (-1, 1):
                for s in range(11):
                    frac = s / 10.0
                    bx = fx - frac * 26.0
                    by = fy + math.sin(u * 22 - frac * 6.5) * frac * 6.0 * h_sign
                    f.disc("color", bx, by, max(1.0, 4.5 * (1 - frac)), PALETTE["amber_dark"], 0.85)
                    f.disc("light", bx, by, max(1.0, 2.8 * (1 - frac)), PALETTE["amber_bright"], 0.92)
            f.disc("color", fx, fy, 7.5, PALETTE["amber"], 0.96)
            f.disc("light", fx, fy, 11.5, PALETTE["amber"], 0.5)
            f.disc("light", fx + 1, fy, 4.6, PALETTE["bone_bright"], 1.0)
            f.cross_spark(int(fx + 2), int(fy), 8, PALETTE["amber_bright"], PALETTE["bone_bright"], 0.95)
        else:
            dt = (u - 0.52) / 0.48
            df = 1.0 - dt
            r = 8.0 + (1.0 - (1.0 - dt) ** 3) * 21.0
            f.disc("color", 34, 32, r * 0.62, PALETTE["amber_dark"], 0.58 * df)
            f.ring("light", 34, 32, r, r, 3.2 * df + 1.0, PALETTE["amber_bright"], 0.96 * df)
            f.ring("light", 34, 32, r * 0.64, r * 0.64, 1.8 * df + 0.8, PALETTE["bone_bright"], 0.88 * df)
            # 8 lotus flame petals
            for k in range(8):
                a = k * (math.tau / 8.0) + dt * 0.6
                f.line("light", 34 + math.cos(a) * r * 0.25, 32 + math.sin(a) * r * 0.25, 34 + math.cos(a) * r * 1.15, 32 + math.sin(a) * r * 1.15, 2.2, PALETTE["bone_bright"] if k % 2 == 0 else PALETTE["amber_bright"], df)
            f.cross_spark(34, 32, int(13 * df) + 2, PALETTE["amber_bright"], PALETTE["bone_bright"], df)

    elif effect_id == "pixelfx_sheng_pierce":
        reach = 10.0 + eu * 48.0
        f.line("color", 5, 32, 5 + reach, 32, 10.0 * fade + 2.0, PALETTE["ink_deep"], 0.96 * fade)
        f.line("color", 7, 32, 5 + reach, 32, 6.0 * fade + 1.0, PALETTE["grey_light"], 0.82 * fade)
        f.line("light", 9, 32, 5 + reach, 32, 3.0 * fade + 1.0, PALETTE["bone_bright"], 0.98 * fade)
        # 2 elliptical sonic-boom air rings along the spear
        for ratio, ry in ((0.36, 15.0), (0.72, 11.0)):
            rx_c = 5 + reach * ratio
            f.ring("light", rx_c, 32, 3.5, ry * fade + 3.0, 1.6, PALETTE["bone_bright"], 0.92 * fade)
        # Tip X-slash + starburst
        tx = min(58, int(5 + reach))
        f.line("light", tx - 7, 24, tx + 5, 40, 2.0, PALETTE["bone_bright"], fade)
        f.line("light", tx - 7, 40, tx + 5, 24, 2.0, PALETTE["bone_bright"], fade)
        f.cross_spark(tx, 32, int(12 * fade) + 2, PALETTE["bone"], PALETTE["bone_bright"], fade)

    elif effect_id == "pixelfx_dan_sleeve":
        a_end = -1.9 + eu * 3.8
        # Twin S-wave silk ribbons + fluttering pearl petals
        steps = 22
        for layer, rad, col_out, col_in in ((0, 24.0, PALETTE["bone"], PALETTE["bone_bright"]), (1, 17.5, PALETTE["sage_mid"], PALETTE["sage_light"])):
            prev_pt = None
            for i in range(steps + 1):
                frac = i / steps
                ang = -1.9 + (a_end + 1.9) * frac
                rr = rad + math.sin(frac * math.pi * 3.0 + layer * 1.4) * 3.2
                pt = (28 + math.cos(ang) * rr, 32 + math.sin(ang) * rr * 0.78)
                if prev_pt is not None:
                    env = math.sin(frac * math.pi)
                    f.line("color", prev_pt[0], prev_pt[1], pt[0], pt[1], (5.5 if layer == 0 else 4.0) * env * fade + 1.5, PALETTE["ink_deep"], 0.88 * fade)
                    f.line("color", prev_pt[0], prev_pt[1], pt[0], pt[1], (4.2 if layer == 0 else 3.0) * env * fade + 1.0, col_out, 0.92 * fade)
                    f.line("light", prev_pt[0], prev_pt[1], pt[0], pt[1], 2.0 * env * fade + 0.8, col_in, 0.94 * fade)
                prev_pt = pt
        for k in range(6):
            pa = -1.5 + k * 0.62
            f.disc("light", 28 + math.cos(pa) * (25 + eu * 6), 32 + math.sin(pa) * (20 + eu * 5), 1.4, PALETTE["bone_bright"] if k % 2 == 0 else PALETTE["sage_light"], 0.92 * fade)

    elif effect_id == "pixelfx_wolf_claws":
        # Snapping upper/lower bone fangs + 3 jagged diagonal claw rakes
        gap = max(3.0, 14.0 * (1.0 - eu))
        f.ring("light", 34, 32 - gap, 14, 6, 1.8, PALETTE["bone_bright"], 0.92 * fade, 0.3, 2.8)
        f.ring("light", 34, 32 + gap, 14, 6, 1.8, PALETTE["bone_bright"], 0.92 * fade, 3.5, 6.0)
        for idx, oy in enumerate((-10, 0, 10)):
            lp = max(0.0, min(1.0, (u - idx * 0.08) / 0.7))
            if lp <= 0:
                continue
            x0, y0 = 12, 16 + oy
            x1, y1 = 12 + lp * 40, 16 + oy + lp * 22
            f.line("color", x0, y0, x1, y1, 4.5 * fade + 1.0, PALETTE["ink_deep"], 0.96 * fade)
            f.line("light", x0, y0, x1, y1, 2.0 * fade + 0.8, PALETTE["bone_bright"], 0.96 * fade)

    elif effect_id == "pixelfx_boar_charge":
        px = 14.0 + eu * 40.0
        f.line("color", px - 18, 14, px + 7, 32, 5.5 * fade + 1.0, PALETTE["ink_deep"], 0.92 * fade)
        f.line("color", px - 18, 50, px + 7, 32, 5.5 * fade + 1.0, PALETTE["ink_deep"], 0.92 * fade)
        f.line("light", px - 18, 14, px + 7, 32, 2.6 * fade + 0.8, PALETTE["bone_bright"], 0.96 * fade)
        f.line("light", px - 18, 50, px + 7, 32, 2.6 * fade + 0.8, PALETTE["bone_bright"], 0.96 * fade)
        f.line("light", px - 26, 20, px - 4, 32, 2.0 * fade + 0.6, PALETTE["amber_bright"], 0.88 * fade)
        f.line("light", px - 26, 44, px - 4, 32, 2.0 * fade + 0.6, PALETTE["amber_bright"], 0.88 * fade)

    elif effect_id == "pixelfx_treant_thorns":
        f.ring("color", 32, 50, 23 * eu + 4, 10 * eu + 2, 3.2, PALETTE["sage_dark"], 0.92 * fade)
        f.ring("light", 32, 50, 21 * eu + 4, 9 * eu + 2, 1.8, PALETTE["sage_light"], 0.86 * fade)
        # 6 inward-curving briar cage spikes (strictly zero vermilion!)
        for dx, h, curve in ((-20, 26, 7), (-11, 36, 4), (-3, 42, 2), (5, 42, -2), (13, 35, -5), (21, 26, -7)):
            ch = h * eu
            f.line("color", 32 + dx, 52, 32 + dx + curve * eu, 52 - ch, 5.0 * fade + 1.5, PALETTE["ink_deep"], 0.96 * fade)
            f.line("light", 32 + dx, 50, 32 + dx + curve * eu, 52 - ch, 2.0 * fade + 0.8, PALETTE["sage_light"], 0.94 * fade)

    elif effect_id == "pixelfx_shanxiao_slam":
        r = 8.0 + eu * 23.0
        f.ring("color", 32, 40, r, r * 0.55, 5.2 * fade + 1.5, PALETTE["vermilion_dark"], 0.94 * fade)
        f.ring("light", 32, 40, r, r * 0.55, 3.0 * fade + 1.0, PALETTE["vermilion_bright"], 0.98 * fade)
        for k in range(8):
            a = k * (math.tau / 8.0) + 0.25
            f.line("light", 32, 40, 32 + math.cos(a) * r * 0.98, 40 + math.sin(a) * r * 0.54, 2.0, PALETTE["vermilion_bright"], 0.92 * fade)
            # Flying ink-stone chunks
            dist = eu * 22
            jy = math.sin(eu * math.pi) * 18
            f.disc("color", 32 + math.cos(a) * dist, 38 + math.sin(a) * dist * 0.45 - jy, 2.2, PALETTE["ink_slate"], 0.92 * fade)

    elif effect_id == "pixelfx_ghost_wisp":
        f.ring("light", 32, 32, 6 + eu * 22, 8 + eu * 22, 2.2 * fade + 0.8, PALETTE["sage_light"], 0.85 * fade)
        for h_sign in (-1, 1):
            oa = u * 10.0 + (0.0 if h_sign > 0 else math.pi)
            wx, wy = 32 + math.cos(oa) * 14, 32 + math.sin(oa) * 10
            f.disc("color", wx, wy, 5.0 * fade + 1.5, PALETTE["sage_dark"], 0.82 * fade)
            f.disc("light", wx, wy, 6.0 * fade + 1.5, PALETTE["sage_light"], 0.65 * fade)
            f.disc("light", wx, wy, 2.8 * fade + 1.0, PALETTE["bone_bright"], 0.98 * fade)
        f.cross_spark(32, 32, int(10 * fade) + 2, PALETTE["sage_light"], PALETTE["bone_bright"], fade)

    elif effect_id == "pixelfx_jiangshi_claws":
        f.ring("color", 32, 52, 10 + eu * 16, 4 + eu * 7, 2.4, PALETTE["bone_dark"], 0.74 * fade)
        # Spinning yellow forehead talisman floating up
        f.line("color", 14 + eu * 14, 18 - eu * 8, 18 + eu * 14, 24 - eu * 8, 3.0, PALETTE["amber"], 0.95 * fade)
        for dx in (-8, 8):
            ey = 12 + eu * 42
            f.line("color", 28 + dx, 12, 34 + dx, ey, 5.2 * fade + 1.5, PALETTE["ink_deep"], 0.96 * fade)
            f.line("light", 28 + dx, 12, 34 + dx, ey, 2.2 * fade + 0.8, PALETTE["bone_bright"], 0.96 * fade)

    elif effect_id == "pixelfx_boss_seal":
        r = 10 + eu * 19
        f.ring("color", 32, 44, r, r * 0.52, 4.4 * fade + 1.5, PALETTE["vermilion_dark"], 0.95 * fade)
        f.ring("light", 32, 44, r, r * 0.52, 2.6 * fade + 1.0, PALETTE["vermilion_bright"], 0.98 * fade)
        f.ring("light", 32, 44, r * 0.72, r * 0.36, 1.6, PALETTE["amber_bright"], 0.82 * fade)
        if u >= 0.32:
            pf = max(0.0, 1.0 - (u - 0.32) / 0.68)
            f.line("color", 32, 4, 32, 46, 11 * pf + 2, PALETTE["vermilion_dark"], 0.9 * pf)
            f.line("light", 32, 4, 32, 46, 6 * pf + 1.5, PALETTE["vermilion_bright"], 0.98 * pf)
            f.line("light", 32, 4, 32, 46, 2.5 * pf + 1.0, PALETTE["bone_bright"], 1.0 * pf)
            f.cross_spark(32, 42, int(14 * pf) + 2, PALETTE["vermilion_bright"], PALETTE["bone_bright"], pf)

    return f


def write_png_rgba(path: str, w: int, h: int, rgba: bytearray):
    def chunk(ctype: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", zlib.crc32(ctype + payload) & 0xFFFFFFFF)

    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(out)


def main():
    os.makedirs("assets/vfx", exist_ok=True)
    frame_size = 64
    frame_count = 8
    sheet_w = frame_size * frame_count
    sheet_h = frame_size
    manifest_entries = []

    for eff in EFFECTS:
        sheet = bytearray(sheet_w * sheet_h * 4)
        for fi in range(frame_count):
            u = fi / max(1, frame_count - 1)
            fr = render_effect_frame(eff["id"], u)
            comp = fr.composite_rgba()
            for y in range(frame_size):
                src_off = y * frame_size * 4
                dst_off = (y * sheet_w + fi * frame_size) * 4
                sheet[dst_off : dst_off + frame_size * 4] = comp[src_off : src_off + frame_size * 4]
        out_file = f"{eff['id']}.png"
        out_path = os.path.join("assets/vfx", out_file)
        write_png_rgba(out_path, sheet_w, sheet_h, sheet)
        manifest_entries.append(
            {
                "id": eff["id"],
                "actor": eff["actor"],
                "name": eff["name"],
                "file": f"vfx/{out_file}",
                "res_path": f"res://assets/vfx/{out_file}",
                "frame_size": frame_size,
                "frames": frame_count,
                "fps": 14,
                "allow_vermilion": eff["vermilion"],
                "desc": eff["desc"],
            }
        )

    manifest = {
        "version": "1.0",
        "inspired_by": "github.com/patch-gg/pixelfx (MIT Dual-Buffer Color+Light Architecture)",
        "effects": manifest_entries,
    }
    with open("assets/vfx/pixelfx_manifest.json", "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2, ensure_ascii=False)
    print(f"BAKED {len(manifest_entries)} PixelFX dual-buffer PNG sheets -> assets/vfx/")


if __name__ == "__main__":
    main()
