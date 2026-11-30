#!/usr/bin/env python3
"""
Phase 4: Generate Ink-Night Pixel HUD Kit & 4 Framed 64x64 Character Portraits
into assets/ui/ + assets/ui/ui_manifest.json.

Portraits (64x64):
  - portrait_mortal.png      (提灯少年 · 琥珀暖灯八角墨框)
  - portrait_sheng.png       (武生阳面 · 霜银墨甲八角墨框)
  - portrait_dan.png         (青衣旦阴面 · 碧玉青莲八角墨框)
  - portrait_magistrate.png  (纸扎判官Boss · 朱砂敕令八角墨框)

HUD Slices:
  - hud_lantern_gauge.png    (192x40 铜盏油槽与灯芯火苗条框)
  - hud_yinyang_compass.png  (72x72 阴阳双面太极切换罗盘)
  - hud_boss_bar.png         (280x36 纸扎判官朱墨血条框)
  - hud_upgrade_card.png     (144x192 局内三选一宣纸水墨铭牌卡框)
  - hud_taboo_seal.png       (72x72 禁忌触犯「禁」字八角朱印)
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from optimize_character_animations import read_png_rgba, write_png_rgba, crop_cell, get_bbox

UI_DIR = "assets/ui"

INK_DEEP = (8, 12, 16, 255)
INK_BG = (16, 24, 30, 255)
INK_SLATE = (34, 48, 56, 255)
BONE_DARK = (168, 158, 138, 255)
BONE = (237, 230, 214, 255)
BONE_BRIGHT = (250, 246, 234, 255)
AMBER_DARK = (164, 108, 30, 255)
AMBER = (232, 179, 74, 255)
AMBER_BRIGHT = (248, 224, 148, 255)
JADE_DEEP = (24, 62, 64, 255)
JADE_MID = (68, 150, 138, 255)
JADE_BRIGHT = (136, 226, 202, 255)
VERM_DARK = (118, 28, 16, 255)
VERM = (200, 64, 42, 255)
VERM_BRIGHT = (234, 104, 78, 255)


def set_px(buf, w, h, x, y, col):
    ix, iy = int(x), int(y)
    if 0 <= ix < w and 0 <= iy < h:
        o = (iy * w + ix) * 4
        a = col[3]
        if a >= 250 or buf[o + 3] == 0:
            buf[o : o + 4] = bytes(col)
        else:
            fa = a / 255.0
            inv = 1.0 - fa
            buf[o] = int(col[0] * fa + buf[o] * inv)
            buf[o + 1] = int(col[1] * fa + buf[o + 1] * inv)
            buf[o + 2] = int(col[2] * fa + buf[o + 2] * inv)
            buf[o + 3] = min(255, int(a + buf[o + 3] * inv))


def fill_rect(buf, w, h, x0, y0, rw, rh, col):
    for y in range(max(0, y0), min(h, y0 + rh)):
        for x in range(max(0, x0), min(w, x0 + rw)):
            set_px(buf, w, h, x, y, col)


def stroke_rect(buf, w, h, x0, y0, rw, rh, col, thick=1):
    for t in range(thick):
        for x in range(x0 + t, x0 + rw - t):
            set_px(buf, w, h, x, y0 + t, col)
            set_px(buf, w, h, x, y0 + rh - 1 - t, col)
        for y in range(y0 + t, y0 + rh - t):
            set_px(buf, w, h, x0 + t, y, col)
            set_px(buf, w, h, x0 + rw - 1 - t, y, col)


def oct_dist(dx, dy):
    ax, ay = abs(dx), abs(dy)
    return max(ax, ay, (ax + ay) * 0.7071)


def build_portrait(sprite_file, cell_size, accent_dark, accent_mid, accent_bright, zoom=1.28, y_bias=0.0):
    """Derive a crisp 64x64 octagonal pixel-ink bust portrait from the finalized idle_s[0] cel sprite."""
    W = H = 64
    buf = bytearray(W * H * 4)
    cx = cy = 31.5

    # 1. Octagonal ink medallion backdrop + subtle radial aura
    for y in range(H):
        for x in range(W):
            d = oct_dist(x - cx, y - cy)
            if d > 30.2:
                continue
            if d > 28.4:
                set_px(buf, W, H, x, y, INK_DEEP)
            elif d > 26.8:
                set_px(buf, W, H, x, y, accent_mid if ((x + y) % 5 != 0) else accent_bright)
            elif d > 25.4:
                set_px(buf, W, H, x, y, accent_dark)
            elif d > 24.4:
                set_px(buf, W, H, x, y, INK_DEEP)
            else:
                # Subtle radial twilight ink backdrop with faint rim halo
                r_norm = math.hypot(x - cx, y - cy) / 25.0
                glow = max(0.0, 1.0 - r_norm * 1.15) * 0.34
                r = min(255, int(14 + accent_dark[0] * glow))
                g = min(255, int(20 + accent_dark[1] * glow))
                b = min(255, int(26 + accent_dark[2] * glow))
                set_px(buf, W, H, x, y, (r, g, b, 255))

    # 2. Sample crisp nearest-neighbor upper bust from idle_s[0]
    sw, sh, spx = read_png_rgba(os.path.join("assets/sprites", sprite_file))
    cell = crop_cell(spx, sw, 0, 0, cell_size, cell_size)
    minx, miny, maxx, maxy, scx, _ = get_bbox(cell, cell_size, cell_size)
    body_h = max(16, maxy - miny + 1)
    # Focus tightly on head + shoulders (top ~56% of sprite)
    src_center_y = miny + body_h * (0.31 + y_bias)
    scale = (44.0 / (body_h * 0.62)) * zoom

    for y in range(H):
        for x in range(W):
            if oct_dist(x - cx, y - cy) > 24.2:
                continue
            sx = int(round(scx + (x - cx) / scale))
            sy = int(round(src_center_y + (y - (cy + 2)) / scale))
            if 0 <= sx < cell_size and 0 <= sy < cell_size:
                so = (sy * cell_size + sx) * 4
                if cell[so + 3] > 40:
                    set_px(buf, W, H, x, y, tuple(cell[so : so + 4]))

    # 3. Decorative corner rivets on octagonal bezel
    for rx, ry in ((14, 5), (49, 5), (58, 14), (58, 49), (49, 58), (14, 58), (5, 49), (5, 14)):
        set_px(buf, W, H, rx, ry, accent_bright)
        set_px(buf, W, H, rx + 1, ry, accent_dark)

    return buf


def build_lantern_gauge():
    """192x40 pixel-art brass & ink lantern oil gauge with ornate flame finial."""
    W, H = 192, 40
    buf = bytearray(W * H * 4)
    # Left brass lantern housing (octagonal 36x36 badge)
    cx, cy = 20, 20
    for y in range(H):
        for x in range(40):
            d = oct_dist(x - cx, y - cy)
            if d <= 18:
                if d > 16.4:
                    col = INK_DEEP
                elif d > 14.4:
                    col = AMBER
                elif d > 12.8:
                    col = AMBER_DARK
                else:
                    col = INK_BG
                set_px(buf, W, H, x, y, col)
    # Miniature glowing lantern flame icon inside left housing
    for dy in range(-8, 9):
        for dx in range(-6, 7):
            rad = (dx * dx) / 26.0 + ((dy - 1) * (dy - 1)) / 52.0
            if dy < -2:
                rad *= 1.35
            if rad <= 1.0:
                col = BONE_BRIGHT if rad < 0.28 else (AMBER_BRIGHT if rad < 0.62 else AMBER)
                set_px(buf, W, H, cx + dx, cy + dy, col)

    # Bar frame right of lantern badge (transparent inner slot for live TextureProgressBar fill!)
    bx, by, bw, bh = 36, 10, 150, 20
    fill_rect(buf, W, H, bx, by, bw, bh, INK_DEEP)
    stroke_rect(buf, W, H, bx + 1, by + 1, bw - 2, bh - 2, AMBER_DARK, 1)
    stroke_rect(buf, W, H, bx + 2, by + 2, bw - 4, bh - 4, INK_SLATE, 1)
    for y in range(by + 4, by + bh - 4):
        for x in range(bx + 4, bx + bw - 4):
            o = (y * W + x) * 4
            buf[o] = buf[o + 1] = buf[o + 2] = buf[o + 3] = 0
    # Subtle brass graduation ticks along oil bar
    for tx in range(bx + 24, bx + bw - 12, 24):
        set_px(buf, W, H, tx, by + 2, AMBER)
        set_px(buf, W, H, tx, by + bh - 3, AMBER)
    # Right brass end-cap diamond
    for dy in range(-5, 6):
        span = 5 - abs(dy)
        for dx in range(-span, span + 1):
            col = AMBER_BRIGHT if abs(dx) + abs(dy) <= 2 else (AMBER if abs(dx) + abs(dy) <= 4 else INK_DEEP)
            set_px(buf, W, H, bx + bw - 2 + dx, 20 + dy, col)
    return buf


def build_yinyang_compass():
    """72x72 pixel-art Yin-Yang Dual-Form Compass (Yang Bone-Silver vs Yin Celadon-Jade)."""
    W = H = 72
    buf = bytearray(W * H * 4)
    cx = cy = 35.5
    for y in range(H):
        for x in range(W):
            dx, dy = x - cx, y - cy
            r = math.hypot(dx, dy)
            if r > 33.5:
                continue
            if r > 31.8:
                set_px(buf, W, H, x, y, INK_DEEP)
            elif r > 29.5:
                # Brass compass bezel with 8 cardinal ticks
                ang = math.atan2(dy, dx)
                tick = abs((ang % (math.pi / 4.0)) - math.pi / 8.0) > 0.34
                set_px(buf, W, H, x, y, AMBER_BRIGHT if tick else AMBER_DARK)
            elif r > 27.6:
                set_px(buf, W, H, x, y, INK_DEEP)
            else:
                # Classic Taiji S-curve: left/top = Yang (warm ivory-bone), right/bottom = Yin (deep jade)
                r_top = math.hypot(dx, dy + 13.5)
                r_bot = math.hypot(dx, dy - 13.5)
                is_yang = (dx < 0)
                if r_top < 13.5:
                    is_yang = True
                elif r_bot < 13.5:
                    is_yang = False
                # Small opposite eyes
                if r_top < 4.0:
                    is_yang = False
                elif r_bot < 4.0:
                    is_yang = True

                if is_yang:
                    col = BONE_BRIGHT if r < 22 else BONE
                else:
                    col = JADE_BRIGHT if r_top < 4.0 else (JADE_MID if r < 23 else JADE_DEEP)
                set_px(buf, W, H, x, y, col)
    return buf


def build_boss_bar():
    """280x36 pixel-art Boss Magistrate vermilion-and-gold decree health bar frame."""
    W, H = 280, 36
    buf = bytearray(W * H * 4)
    # Ornate pointed ends + double crimson-gold decree frame (transparent inner slot for live Boss HP fill!)
    fill_rect(buf, W, H, 10, 6, W - 20, 24, INK_DEEP)
    stroke_rect(buf, W, H, 11, 7, W - 22, 22, VERM, 1)
    stroke_rect(buf, W, H, 13, 9, W - 26, 18, AMBER_DARK, 1)
    for y in range(11, 25):
        for x in range(15, W - 15):
            o = (y * W + x) * 4
            buf[o] = buf[o + 1] = buf[o + 2] = buf[o + 3] = 0
    # Decorative gold-vermilion end spearheads
    for side_x, sgn in ((10, -1), (W - 11, 1)):
        for step in range(9):
            half = max(0, 10 - step)
            for dy in range(-half, half + 1):
                col = INK_DEEP if abs(dy) == half else (AMBER_BRIGHT if step < 3 and abs(dy) < 3 else VERM)
                set_px(buf, W, H, side_x + sgn * step, 18 + dy, col)
    # Phase divider notches at 33% and 66%
    for frac in (0.33, 0.66):
        nx = int(15 + (W - 30) * frac)
        for y in range(7, 29):
            set_px(buf, W, H, nx, y, AMBER_BRIGHT if y in (8, 27) else VERM_DARK)
    return buf


def build_upgrade_card():
    """144x192 pixel-art rice-paper & ink roguelite upgrade card frame."""
    W, H = 144, 192
    buf = bytearray(W * H * 4)
    fill_rect(buf, W, H, 2, 2, W - 4, H - 4, INK_DEEP)
    fill_rect(buf, W, H, 5, 5, W - 10, H - 10, (18, 26, 32, 255))
    stroke_rect(buf, W, H, 4, 4, W - 8, H - 8, AMBER_DARK, 1)
    stroke_rect(buf, W, H, 7, 7, W - 14, H - 14, INK_SLATE, 1)
    # Inner icon pedestal box (upper half)
    fill_rect(buf, W, H, 22, 24, 100, 76, (10, 15, 20, 255))
    stroke_rect(buf, W, H, 22, 24, 100, 76, JADE_MID, 1)
    # Decorative corner fretwork (回纹)
    for cx, cy in ((10, 10), (W - 17, 10), (10, H - 17), (W - 17, H - 17)):
        stroke_rect(buf, W, H, cx, cy, 7, 7, AMBER, 1)
        set_px(buf, W, H, cx + 3, cy + 3, AMBER_BRIGHT)
    # Bottom calligraphy divider rule
    fill_rect(buf, W, H, 20, 114, W - 40, 2, AMBER_DARK)
    set_px(buf, W, H, W // 2, 114, AMBER_BRIGHT)
    set_px(buf, W, H, W // 2, 115, AMBER_BRIGHT)
    return buf


def build_taboo_seal():
    """72x72 octagonal crimson Taboo Warning seal icon (vermilion allowed for taboo danger)."""
    W = H = 72
    buf = bytearray(W * H * 4)
    cx = cy = 35.5
    for y in range(H):
        for x in range(W):
            d = oct_dist(x - cx, y - cy)
            if d > 33:
                continue
            if d > 31:
                set_px(buf, W, H, x, y, INK_DEEP)
            elif d > 28:
                set_px(buf, W, H, x, y, VERM_BRIGHT)
            elif d > 25.5:
                set_px(buf, W, H, x, y, VERM_DARK)
            elif d > 24:
                set_px(buf, W, H, x, y, AMBER)
            else:
                set_px(buf, W, H, x, y, (28, 12, 12, 255))

    # Crisp pixel-art seal-script "禁" / taboo decree glyph inside the octagon
    # Upper twin "木" strokes
    for mx in (26, 45):
        fill_rect(buf, W, H, mx - 6, 20, 13, 3, VERM_BRIGHT)
        fill_rect(buf, W, H, mx - 1, 15, 3, 16, VERM_BRIGHT)
        fill_rect(buf, W, H, mx - 5, 25, 4, 3, VERM)
        fill_rect(buf, W, H, mx + 2, 25, 4, 3, VERM)
    # Lower "示" altar glyph
    fill_rect(buf, W, H, 24, 36, 24, 3, AMBER_BRIGHT)
    fill_rect(buf, W, H, 19, 43, 34, 3, VERM_BRIGHT)
    fill_rect(buf, W, H, 34, 43, 4, 14, VERM_BRIGHT)
    fill_rect(buf, W, H, 23, 49, 5, 4, VERM)
    fill_rect(buf, W, H, 44, 49, 5, 4, VERM)
    return buf


def main():
    os.makedirs(UI_DIR, exist_ok=True)
    portraits = [
        {
            "id": "portrait_mortal",
            "name": "提灯少年 · 头像",
            "sprite": "player_mortal_cel.png",
            "cell": 96,
            "cols": (AMBER_DARK, AMBER, AMBER_BRIGHT),
            "desc": "凡界主角 64×64 像素水墨八角头像（琥珀暖灯框 · 零朱砂）",
        },
        {
            "id": "portrait_sheng",
            "name": "武生（阳面）· 头像",
            "sprite": "player_sheng_cel.png",
            "cell": 96,
            "cols": (INK_SLATE, BONE, BONE_BRIGHT),
            "desc": "诡界阳面主角 64×64 像素水墨八角头像（霜银刀锋框 · 零朱砂）",
        },
        {
            "id": "portrait_dan",
            "name": "青衣旦（阴面）· 头像",
            "sprite": "player_dan_cel.png",
            "cell": 96,
            "cols": (JADE_DEEP, JADE_MID, JADE_BRIGHT),
            "desc": "诡界阴面主角 64×64 像素水墨八角头像（碧玉青莲框 · 零朱砂）",
        },
        {
            "id": "portrait_magistrate",
            "name": "纸扎判官（Boss）· 头像",
            "sprite": "boss_magistrate_cel.png",
            "cell": 96,
            "cols": (VERM_DARK, VERM, VERM_BRIGHT),
            "desc": "诡界 Boss 64×64 像素水墨八角头像（朱砂敕令框）",
        },
    ]

    portrait_entries = []
    for p in portraits:
        buf = build_portrait(p["sprite"], p["cell"], *p["cols"])
        out_name = f"{p['id']}.png"
        write_png_rgba(os.path.join(UI_DIR, out_name), 64, 64, buf)
        portrait_entries.append({
            "id": p["id"],
            "name": p["name"],
            "kind": "portrait",
            "file": f"ui/{out_name}",
            "res_path": f"res://assets/ui/{out_name}",
            "width": 64,
            "height": 64,
            "desc": p["desc"],
        })

    hud_specs = [
        ("hud_lantern_gauge", "提灯油槽框架", 192, 40, build_lantern_gauge, "铜盏灯芯与灯油刻度槽框架（支持 Godot TextureProgressBar）"),
        ("hud_yinyang_compass", "阴阳双面罗盘", 72, 72, build_yinyang_compass, "武生阳面 ↔ 青衣旦阴面翻面切换太极罗盘（零朱砂）"),
        ("hud_boss_bar", "判官朱墨血条", 280, 36, build_boss_bar, "诡界头目阶段分段血条框（含 33% / 66% 狂暴刻度）"),
        ("hud_upgrade_card", "局内名物卡框", 144, 192, build_upgrade_card, "三选一宣纸回纹铭牌卡框（可作 Godot NinePatchRect）"),
        ("hud_taboo_seal", "禁忌赤印徽章", 72, 72, build_taboo_seal, "夜幕禁忌触犯「禁」字八角朱砂敕印"),
    ]
    hud_entries = []
    for hid, name, w, h, fn, desc in hud_specs:
        buf = fn()
        out_name = f"{hid}.png"
        write_png_rgba(os.path.join(UI_DIR, out_name), w, h, buf)
        hud_entries.append({
            "id": hid,
            "name": name,
            "kind": "hud",
            "file": f"ui/{out_name}",
            "res_path": f"res://assets/ui/{out_name}",
            "width": w,
            "height": h,
            "desc": desc,
        })

    with open(os.path.join(UI_DIR, "ui_manifest.json"), "w", encoding="utf-8") as mf:
        json.dump({
            "version": "1.0",
            "portraits": portrait_entries,
            "hud_slices": hud_entries,
        }, mf, indent=2, ensure_ascii=False)
    print(f"[DONE] Generated {len(portrait_entries)} portraits + {len(hud_entries)} HUD slices -> assets/ui/")


if __name__ == "__main__":
    main()
