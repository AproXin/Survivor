#!/usr/bin/env python3
"""
Phase 2: World Tile Seam Polish + 6 Animated 4-Frame Environmental Sprite Sheets.
  1. Applies gentle toroidal periodic border blending across all 12 64x64 ground tiles
     so every tile achieves seamless LR < 5.0 and TB < 5.0 when tiled in Godot TileMapLayer.
  2. Generates 6 crisp 4-frame animated environmental strips in assets/world/animated/
     plus assets/world/animated_world_manifest.json.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from optimize_character_animations import read_png_rgba, write_png_rgba, get_bbox
from polish_all_sprites import paste_cell


def measure_tile_seam(rgba, w, h):
    lr_diff = 0.0
    for y in range(h):
        o0 = (y * w + 0) * 4
        o1 = (y * w + (w - 1)) * 4
        lr_diff += (abs(rgba[o0] - rgba[o1]) + abs(rgba[o0 + 1] - rgba[o1 + 1]) + abs(rgba[o0 + 2] - rgba[o1 + 2])) / 3.0
    tb_diff = 0.0
    for x in range(w):
        o0 = (0 * w + x) * 4
        o1 = ((h - 1) * w + x) * 4
        tb_diff += (abs(rgba[o0] - rgba[o1]) + abs(rgba[o0 + 1] - rgba[o1 + 1]) + abs(rgba[o0 + 2] - rgba[o1 + 2])) / 3.0
    return lr_diff / h, tb_diff / w


def make_tile_seamless(rgba, w, h, border=4):
    """Smoothly blend the periodic wrap edges over `border` pixels so opposite edges match cleanly
    without blurring interior pixel-art stonework/grass details."""
    cur = bytearray(rgba)
    # Horizontal wrap pass
    nxt = bytearray(cur)
    for y in range(h):
        for k in range(border):
            # k=0 is extreme edge (weight 0.50 -> exact match!), tapering smoothly to 0.12 at k=border-1
            t = 0.5 * (1.0 - k / float(border))
            xl = k
            xr = w - 1 - k
            ol = (y * w + xl) * 4
            or_ = (y * w + xr) * 4
            for c in range(3):
                vl = cur[ol + c]
                vr = cur[or_ + c]
                nxt[ol + c] = int(round(vl * (1.0 - t) + vr * t))
                nxt[or_ + c] = int(round(vr * (1.0 - t) + vl * t))
    cur = nxt
    # Vertical wrap pass
    nxt = bytearray(cur)
    for x in range(w):
        for k in range(border):
            t = 0.5 * (1.0 - k / float(border))
            yt = k
            yb = h - 1 - k
            ot = (yt * w + x) * 4
            ob = (yb * w + x) * 4
            for c in range(3):
                vt = cur[ot + c]
                vb = cur[ob + c]
                nxt[ot + c] = int(round(vt * (1.0 - t) + vb * t))
                nxt[ob + c] = int(round(vb * (1.0 - t) + vt * t))
    return nxt


def add_glow_disc(buf, w, h, cx, cy, r, rgb, strength):
    ir = int(math.ceil(r))
    r2 = r * r
    icx, icy = int(round(cx)), int(round(cy))
    for dy in range(-ir, ir + 1):
        py = icy + dy
        if not (0 <= py < h):
            continue
        for dx in range(-ir, ir + 1):
            px = icx + dx
            if not (0 <= px < w):
                continue
            d2 = dx * dx + dy * dy
            if d2 > r2:
                continue
            fall = (1.0 - math.sqrt(d2) / max(1.0, r)) * strength
            o = (py * w + px) * 4
            if buf[o + 3] < 20:
                buf[o] = rgb[0]
                buf[o + 1] = rgb[1]
                buf[o + 2] = rgb[2]
                buf[o + 3] = min(255, int(fall * 210))
            else:
                buf[o] = min(255, int(buf[o] + rgb[0] * fall))
                buf[o + 1] = min(255, int(buf[o + 1] + rgb[1] * fall))
                buf[o + 2] = min(255, int(buf[o + 2] + rgb[2] * fall))


def set_solid_px(buf, w, h, x, y, rgba_col):
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < w and 0 <= iy < h:
        o = (iy * w + ix) * 4
        buf[o : o + 4] = bytes(rgba_col)


def sway_upper_rows(src, w, h, start_y, end_y, max_dx, phase):
    """Crisp nearest-neighbor wind sway on upper foliage/banners/lanterns while keeping base anchored."""
    out = bytearray(src)
    span = max(1.0, float(end_y - start_y))
    for y in range(start_y, end_y):
        # 1.0 at top (start_y), 0.0 at anchor (end_y)
        weight = (end_y - y) / span
        shift = int(round(math.sin(phase + weight * 1.4) * max_dx * weight))
        if shift == 0:
            continue
        row = bytearray(w * 4)
        for x in range(w):
            sx = x - shift
            if 0 <= sx < w:
                so = (y * w + sx) * 4
                do = x * 4
                row[do : do + 4] = src[so : so + 4]
        out[y * w * 4 : (y + 1) * w * 4] = row
    return out


def animate_water_tile(src, w, h, frame_idx, ripple_rgb, foam_rgb, dir_sign=1):
    """Seamless periodic water current scroll + crisp horizontal pixel wave shimmer."""
    out = bytearray(w * h * 4)
    shift_x = (frame_idx * (w // 4) * dir_sign) % w
    for y in range(h):
        row_jitter = int(round(math.sin((y / 6.0) + frame_idx * (math.tau / 4.0)) * 1.3))
        for x in range(w):
            sx = (x - shift_x - row_jitter) % w
            so = (y * w + sx) * 4
            do = (y * w + x) * 4
            out[do : do + 4] = src[so : so + 4]

    # Add 5 crisp pixel specular wave crests cycling seamlessly across the 4 frames
    for k in range(5):
        wy = (8 + k * 12 + (frame_idx % 2)) % h
        wx0 = (6 + k * 13 + frame_idx * 16 * dir_sign) % w
        length = 6 + (k % 3) * 3
        for dx in range(length):
            px = (wx0 + dx) % w
            o = (wy * w + px) * 4
            mix = 0.55 if (0 < dx < length - 1) else 0.30
            col = foam_rgb if (dx == length // 2 and (k + frame_idx) % 2 == 0) else ripple_rgb
            out[o] = min(255, int(out[o] * (1 - mix) + col[0] * mix))
            out[o + 1] = min(255, int(out[o + 1] * (1 - mix) + col[1] * mix))
            out[o + 2] = min(255, int(out[o + 2] * (1 - mix) + col[2] * mix))
    return out


def build_animated_strip(frames, fw, fh, out_path):
    n = len(frames)
    sw = fw * n
    strip = bytearray(sw * fh * 4)
    for i, fr in enumerate(frames):
        paste_cell(strip, sw, i * fw, 0, fw, fh, fr)
    write_png_rgba(out_path, sw, fh, strip)


def main():
    # 1. Seam-polish all 12 ground tiles
    with open("assets/world/world_manifest.json", "r", encoding="utf-8") as f:
        world = json.load(f)

    print("=== Phase 2A: Tile Seam Audit & Polish ===")
    for tile in world["tiles"]:
        path = os.path.join("assets", tile["file"])
        w, h, px = read_png_rgba(path)
        lr0, tb0 = measure_tile_seam(px, w, h)
        if lr0 > 5.0 or tb0 > 5.0:
            px = make_tile_seamless(px, w, h, border=4)
            write_png_rgba(path, w, h, px)
        lr1, tb1 = measure_tile_seam(px, w, h)
        print(f"  {tile['id']:22s} | before LR={lr0:5.1f} TB={tb0:5.1f} -> after LR={lr1:4.1f} TB={tb1:4.1f}")

    # 2. Generate 6 Animated 4-Frame Environmental Sprite Sheets
    print("\n=== Phase 2B: Generating 6 Animated Environment Sheets ===")
    anim_dir = "assets/world/animated"
    os.makedirs(anim_dir, exist_ok=True)
    anim_manifest = []

    # (1) Ancestral Furnace (祖火坛): pulsing golden hearth fire + rising sparks
    fw, fh, base = read_png_rgba("assets/world/buildings/ancestral_furnace.png")
    frames = []
    # Find bright amber/fire region centroid automatically
    fx_sum = fy_sum = fcnt = 0
    for y in range(fh):
        for x in range(fw):
            o = (y * fw + x) * 4
            if base[o + 3] > 180 and base[o] > 205 and base[o + 1] > 130 and base[o + 2] < 140:
                fx_sum += x; fy_sum += y; fcnt += 1
    fcx = fx_sum / fcnt if fcnt else fw * 0.5
    fcy = fy_sum / fcnt if fcnt else fh * 0.48
    for i in range(4):
        fr = bytearray(base)
        pulse = [0.42, 0.62, 0.50, 0.34][i]
        # Flicker flame tongue pixels + warm golden halo
        add_glow_disc(fr, fw, fh, fcx, fcy - i * 1.5, 22 + pulse * 10, (232, 179, 74), pulse * 0.55)
        add_glow_disc(fr, fw, fh, fcx + math.sin(i * 1.6) * 2.5, fcy - 4 - (i % 2) * 3, 11, (250, 236, 170), pulse * 0.72)
        # Rising ember motes
        for m in range(5):
            ex = fcx + math.sin(m * 2.3 + i * 1.5) * 14
            ey = fcy - 10 - ((i * 7 + m * 11) % 28)
            col = (250, 246, 234, 255) if m % 2 == 0 else (245, 217, 138, 255)
            set_solid_px(fr, fw, fh, ex, ey, col)
            set_solid_px(fr, fw, fh, ex + 1, ey, (232, 179, 74, 220))
        frames.append(fr)
    build_animated_strip(frames, fw, fh, os.path.join(anim_dir, "ancestral_furnace_anim.png"))
    anim_manifest.append({
        "id": "ancestral_furnace_anim",
        "name": "祖火坛 · 圣火脉动",
        "zone": "渡墨镇核心",
        "file": "world/animated/ancestral_furnace_anim.png",
        "res_path": "res://assets/world/animated/ancestral_furnace_anim.png",
        "frame_w": fw, "frame_h": fh, "frames": 4, "fps": 6,
        "desc": "4帧无缝循环：祖火坛中心金焰呼吸脉动与5缕上升余烬（零朱砂）",
    })

    # (2) Street Lamp Post (渡墨街灯): gentle breeze sway + warm lantern halo pulse
    fw, fh, base = read_png_rgba("assets/world/props/street_lamp_post.png")
    lx_sum = ly_sum = lcnt = 0
    for y in range(fh):
        for x in range(fw):
            o = (y * fw + x) * 4
            if base[o + 3] > 180 and base[o] > 200 and base[o + 1] > 140 and base[o + 2] < 160:
                lx_sum += x; ly_sum += y; lcnt += 1
    lcx = lx_sum / lcnt if lcnt else fw * 0.52
    lcy = ly_sum / lcnt if lcnt else fh * 0.34
    frames = []
    for i in range(4):
        phase = i * (math.tau / 4.0)
        fr = sway_upper_rows(base, fw, fh, 0, int(fh * 0.56), 1.4, phase)
        pulse = [0.35, 0.58, 0.44, 0.28][i]
        dx = math.sin(phase) * 1.4
        add_glow_disc(fr, fw, fh, lcx + dx, lcy, 15 + pulse * 6, (232, 179, 74), pulse * 0.55)
        add_glow_disc(fr, fw, fh, lcx + dx, lcy, 6.5, (250, 240, 190), pulse * 0.65)
        frames.append(fr)
    build_animated_strip(frames, fw, fh, os.path.join(anim_dir, "street_lamp_post_anim.png"))
    anim_manifest.append({
        "id": "street_lamp_post_anim",
        "name": "渡墨街灯 · 提灯摇曳",
        "zone": "渡墨镇街道",
        "file": "world/animated/street_lamp_post_anim.png",
        "res_path": "res://assets/world/animated/street_lamp_post_anim.png",
        "frame_w": fw, "frame_h": fh, "frames": 4, "fps": 6,
        "desc": "4帧无缝循环：夜风拂动灯笼轻摇与琥珀灯晕柔和呼吸",
    })

    # (3) Wild Dark Pond (暗潭幽水): seamless periodic wave flow + pale jade shimmer
    fw, fh, base = read_png_rgba("assets/world/tiles/wild_dark_pond.png")
    frames = [animate_water_tile(base, fw, fh, i, (96, 146, 134), (176, 224, 210), dir_sign=1) for i in range(4)]
    build_animated_strip(frames, fw, fh, os.path.join(anim_dir, "wild_dark_pond_anim.png"))
    anim_manifest.append({
        "id": "wild_dark_pond_anim",
        "name": "暗潭幽水 · 碧波流动",
        "zone": "荒野湿地",
        "file": "world/animated/wild_dark_pond_anim.png",
        "res_path": "res://assets/world/animated/wild_dark_pond_anim.png",
        "frame_w": fw, "frame_h": fh, "frames": 4, "fps": 5,
        "desc": "4帧四方连续循环：暗潭碧墨水波平移与冷月反光鳞纹",
    })

    # (4) Spectral Styx Water (冥河阴水): seamless periodic ghost-river flow + bone-cyan ripples
    fw, fh, base = read_png_rgba("assets/world/tiles/spectral_styx_water.png")
    frames = [animate_water_tile(base, fw, fh, i, (130, 198, 184), (220, 246, 238), dir_sign=-1) for i in range(4)]
    build_animated_strip(frames, fw, fh, os.path.join(anim_dir, "spectral_styx_water_anim.png"))
    anim_manifest.append({
        "id": "spectral_styx_water_anim",
        "name": "冥河阴水 · 冥雾涌流",
        "zone": "诡界冥河",
        "file": "world/animated/spectral_styx_water_anim.png",
        "res_path": "res://assets/world/animated/spectral_styx_water_anim.png",
        "frame_w": fw, "frame_h": fh, "frames": 4, "fps": 5,
        "desc": "4帧四方连续循环：诡界冥河惨白阴流与幽青浮沫涌动",
    })

    # (5) Ghost Market Stall (鬼市摊铺): swaying paper banners + flickering jade ghost lanterns
    fw, fh, base = read_png_rgba("assets/world/landmarks/ghost_market_stall.png")
    frames = []
    for i in range(4):
        phase = i * (math.tau / 4.0)
        fr = sway_upper_rows(base, fw, fh, 0, int(fh * 0.45), 1.6, phase)
        pulse = [0.32, 0.56, 0.46, 0.28][i]
        # Subtle flickering pale-jade ghost lantern glow at left & right eaves
        add_glow_disc(fr, fw, fh, fw * 0.27, fh * 0.42, 14 + pulse * 5, (124, 214, 190), pulse * 0.52)
        add_glow_disc(fr, fw, fh, fw * 0.73, fh * 0.42, 14 + pulse * 5, (124, 214, 190), pulse * 0.52)
        for m in range(4):
            wx = fw * 0.22 + m * (fw * 0.18) + math.sin(phase + m) * 4
            wy = fh * 0.30 - ((i * 5 + m * 7) % 16)
            set_solid_px(fr, fw, fh, wx, wy, (200, 247, 232, 230))
        frames.append(fr)
    build_animated_strip(frames, fw, fh, os.path.join(anim_dir, "ghost_market_stall_anim.png"))
    anim_manifest.append({
        "id": "ghost_market_stall_anim",
        "name": "鬼市摊铺 · 纸幡幽灯",
        "zone": "诡界鬼市",
        "file": "world/animated/ghost_market_stall_anim.png",
        "res_path": "res://assets/world/animated/ghost_market_stall_anim.png",
        "frame_w": fw, "frame_h": fh, "frames": 4, "fps": 6,
        "desc": "4帧无缝循环：鬼市檐幡随阴风摆动与两侧幽青纸灯明灭",
    })

    # (6) Bamboo Grove (幽篁竹林): smooth canopy breeze sway + drifting falling leaves
    fw, fh, base = read_png_rgba("assets/world/landmarks/bamboo_grove.png")
    frames = []
    for i in range(4):
        phase = i * (math.tau / 4.0)
        fr = sway_upper_rows(base, fw, fh, 0, int(fh * 0.72), 2.4, phase)
        # 5 gentle falling ink-jade bamboo leaves
        for m in range(5):
            lx = fw * 0.22 + ((m * 23 + i * 7) % int(fw * 0.58))
            ly = fh * 0.18 + ((m * 19 + i * 11) % int(fh * 0.56))
            set_solid_px(fr, fw, fh, lx, ly, (132, 168, 142, 245))
            set_solid_px(fr, fw, fh, lx + 1, ly + 1, (86, 118, 98, 235))
        frames.append(fr)
    build_animated_strip(frames, fw, fh, os.path.join(anim_dir, "bamboo_grove_anim.png"))
    anim_manifest.append({
        "id": "bamboo_grove_anim",
        "name": "幽篁竹林 · 夜风拂叶",
        "zone": "荒野竹径",
        "file": "world/animated/bamboo_grove_anim.png",
        "res_path": "res://assets/world/animated/bamboo_grove_anim.png",
        "frame_w": fw, "frame_h": fh, "frames": 4, "fps": 5,
        "desc": "4帧无缝循环：竹梢随风轻摆（竹根稳固不漂移）与青叶飘落",
    })

    with open("assets/world/animated_world_manifest.json", "w", encoding="utf-8") as mf:
        json.dump({"version": "1.0", "items": anim_manifest}, mf, indent=2, ensure_ascii=False)
    print(f"[DONE] Wrote {len(anim_manifest)} animated environment strips -> assets/world/animated/")


if __name__ == "__main__":
    main()
