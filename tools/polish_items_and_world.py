#!/usr/bin/env python3
"""
Phase 2: Surgical quality polish of all 28 item icons + 26 world buildings/props/landmarks
AND generation of 4 glowing 4-frame levitation pickup strips (assets/items/animated/).

Preserves all rich hand-painted pixel-art shading while fixing real audited defects:
  1. night_bell: repairs jagged dark cutout notch in the middle of the bronze bell body.
  2. lantern_fire & ancestral_furnace: feathers hard-cut circular bubble halo around flames.
  3. xp_gem_large, stone_bridge, ghost_market_stall, spirit_gate, bamboo_grove, incense_burner,
     ancestral_furnace: removes stray 1-5px floating noise speckles (FLT=0).
  4. mugwort_cake & ancestral_ember: sharpens crisp 1px dark ink outline / trims muddy fringe.
  5. bamboo_grove & spirit_gate: gently lifts night-floor rim highlights for clear readability.
  6. Generates 4 crisp 4-frame glowing levitation loops (256x64) for key combat pickups:
     xp_gem_small, xp_gem_large, oil_drop_vial, magistrate_chest + animated_pickups_manifest.json.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from optimize_character_animations import (
    read_png_rgba,
    write_png_rgba,
    get_bbox,
    draw_disc,
    set_px,
)
from polish_all_sprites import (
    INK_DARK,
    paste_cell,
    clamp_sprite_inside_margin,
    remove_floating_speckles,
    enforce_zero_vermilion,
    add_1px_outline,
)


def feather_flame_bubble(px, w, h, cx, cy, r_inner, r_outer):
    """Smoothly feather an artificial hard-cut circular glow halo around a flame into a natural
    radial falloff without harming opaque metal/stone/flame pixels inside r_inner."""
    out = bytearray(px)
    for y in range(h):
        for x in range(w):
            o = (y * w + x) * 4
            a = out[o + 3]
            if a == 0:
                continue
            r, g, b = out[o], out[o + 1], out[o + 2]
            dist = math.hypot(x - cx, y - cy)
            # Only affect translucent or warm-glow halo pixels in the upper circular bubble zone
            if r_inner < dist <= r_outer + 4 and y < cy + r_inner * 0.55:
                # Identify semi-transparent or soft warm-grey/beige bubble fringe (not dark ink outline!)
                is_warm_halo = (a < 245) or (r > 130 and g > 100 and b > 50 and r - b < 115)
                if is_warm_halo:
                    t = max(0.0, min(1.0, (dist - r_inner) / max(1.0, r_outer - r_inner)))
                    fall = (1.0 - t) ** 2.2
                    new_a = int(a * fall)
                    out[o + 3] = 0 if new_a < 18 else new_a
    return out


def repair_night_bell(px, w, h):
    """Repair the jagged dark cutout hole in the lower-middle of night_bell.png by smoothly
    inpainting antique bronze shading from left/right bell columns."""
    out = bytearray(px)
    # Inspect central bronze body band (x: 24..39, y: 24..46)
    for y in range(22, 48):
        for x in range(25, 39):
            o = (y * w + x) * 4
            r, g, b, a = out[o], out[o + 1], out[o + 2], out[o + 3]
            # Detect the dark/transparent artifact hole inside the bronze bell surface
            if a < 180 or (r < 32 and g < 36 and b < 36):
                # Sample nearest valid bronze pixels horizontally on the same scanline
                left_c = None
                right_c = None
                for dx in range(1, 14):
                    if x - dx >= 18:
                        lo = (y * w + (x - dx)) * 4
                        if out[lo + 3] > 220 and out[lo] >= 40:
                            left_c = (out[lo], out[lo + 1], out[lo + 2], dx)
                            break
                for dx in range(1, 14):
                    if x + dx <= 46:
                        ro = (y * w + (x + dx)) * 4
                        if out[ro + 3] > 220 and out[ro] >= 40:
                            right_c = (out[ro], out[ro + 1], out[ro + 2], dx)
                            break
                if left_c and right_c:
                    tot = left_c[3] + right_c[3]
                    wl = right_c[3] / float(tot)
                    wr = left_c[3] / float(tot)
                    nr = int(left_c[0] * wl + right_c[0] * wr)
                    ng = int(left_c[1] * wl + right_c[1] * wr)
                    nb = int(left_c[2] * wl + right_c[2] * wr)
                    # Subtle bronze cylindrical highlight in the middle
                    out[o] = min(255, int(nr * 1.04))
                    out[o + 1] = min(255, int(ng * 1.04))
                    out[o + 2] = min(255, int(nb * 1.02))
                    out[o + 3] = 255
    return out


def crisp_alpha_fringe(px, w, h, alpha_cutoff=28):
    """Remove barely-visible fuzzy smudge fringes without touching crisp art."""
    out = bytearray(px)
    for i in range(0, len(out), 4):
        if 0 < out[i + 3] < alpha_cutoff:
            out[i] = out[i + 1] = out[i + 2] = out[i + 3] = 0
    return out


def ensure_dark_ink_outline(px, w, h, only_missing=True):
    """Ensure a crisp 1px dark ink silhouette outline around icons that look soft against dark UI."""
    out = bytearray(px)
    to_outline = []
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            o = (y * w + x) * 4
            if out[o + 3] >= 40:
                continue
            has_bright_neighbor = False
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                no = ((y + dy) * w + (x + dx)) * 4
                if out[no + 3] >= 160:
                    nr, ng, nb = out[no], out[no + 1], out[no + 2]
                    if not only_missing or (nr + ng + nb) > 105:
                        has_bright_neighbor = True
                        break
            if has_bright_neighbor:
                to_outline.append((x, y))
    for x, y in to_outline:
        o = (y * w + x) * 4
        out[o : o + 4] = bytes((10, 14, 18, 255))
    return out


def remove_stray_components(px, w, h, max_size=8, alpha_thresh=24):
    """Remove isolated floating dust/speckle components up to max_size pixels."""
    out = bytearray(px)
    visited = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if visited[y][x] or out[(y * w + x) * 4 + 3] <= alpha_thresh:
                continue
            comp = []
            stack = [(x, y)]
            visited[y][x] = True
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                        if out[(ny * w + nx) * 4 + 3] > alpha_thresh:
                            visited[ny][nx] = True
                            stack.append((nx, ny))
            if len(comp) <= max_size:
                for cx, cy in comp:
                    o = (cy * w + cx) * 4
                    out[o] = out[o + 1] = out[o + 2] = out[o + 3] = 0
    return out


def lift_night_readability(px, w, h, tint_rgb, boost=1.24, min_lum=28):
    """Gently lift dark midtones on ultra-dark night landmarks (bamboo_grove, spirit_gate)
    while keeping their 1px outer ink outline deep black."""
    out = bytearray(px)
    for y in range(h):
        for x in range(w):
            o = (y * w + x) * 4
            a = out[o + 3]
            if a < 120:
                continue
            r, g, b = out[o], out[o + 1], out[o + 2]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if lum < min_lum:
                continue
            # Check if top/left edge pixel (moonlight rim!)
            is_top_rim = y > 0 and out[((y - 1) * w + x) * 4 + 3] < 40
            k = boost + (0.28 if is_top_rim else 0.0)
            nr = min(235, int(r * k + tint_rgb[0] * (0.22 if is_top_rim else 0.10)))
            ng = min(240, int(g * k + tint_rgb[1] * (0.24 if is_top_rim else 0.12)))
            nb = min(235, int(b * k + tint_rgb[2] * (0.22 if is_top_rim else 0.10)))
            out[o], out[o + 1], out[o + 2] = nr, ng, nb
    return out


def draw_pixel_sparkle(buf, w, h, cx, cy, arm, col_glow, col_core):
    for d in range(-arm, arm + 1):
        a = int(255 * max(0.35, 1.0 - abs(d) / float(arm + 1)))
        for px_x, px_y in ((cx + d, cy), (cx, cy + d)):
            if 1 <= px_x < w - 1 and 1 <= px_y < h - 1:
                o = (px_y * w + px_x) * 4
                if buf[o + 3] < 200:
                    buf[o] = col_glow[0]
                    buf[o + 1] = col_glow[1]
                    buf[o + 2] = col_glow[2]
                    buf[o + 3] = max(buf[o + 3], a)
    if 1 <= cx < w - 1 and 1 <= cy < h - 1:
        o = (cy * w + cx) * 4
        buf[o : o + 4] = bytes((col_core[0], col_core[1], col_core[2], 255))


def draw_ground_aura_ring(buf, w, h, cx, cy, rx, ry, col, alpha=160):
    steps = 48
    for i in range(steps):
        ang = (i / float(steps)) * math.tau
        px_x = int(round(cx + math.cos(ang) * rx))
        px_y = int(round(cy + math.sin(ang) * ry))
        if 2 <= px_x < w - 2 and 2 <= px_y < h - 2:
            o = (px_y * w + px_x) * 4
            if buf[o + 3] < 80:
                buf[o : o + 4] = bytes((col[0], col[1], col[2], alpha))


def composite_over(dst, src, w, h, dx=0, dy=0):
    out = bytearray(dst)
    for y in range(h):
        sy = y - dy
        if not (0 <= sy < h):
            continue
        for x in range(w):
            sx = x - dx
            if not (0 <= sx < w):
                continue
            so = (sy * w + sx) * 4
            sa = src[so + 3]
            if sa == 0:
                continue
            do = (y * w + x) * 4
            if sa == 255 or out[do + 3] == 0:
                out[do : do + 4] = src[so : so + 4]
            else:
                fa = sa / 255.0
                ba = out[do + 3] / 255.0
                oa = fa + ba * (1.0 - fa)
                if oa > 0:
                    out[do] = int((src[so] * fa + out[do] * ba * (1.0 - fa)) / oa)
                    out[do + 1] = int((src[so + 1] * fa + out[do + 1] * ba * (1.0 - fa)) / oa)
                    out[do + 2] = int((src[so + 2] * fa + out[do + 2] * ba * (1.0 - fa)) / oa)
                    out[do + 3] = min(255, int(oa * 255))
    return out


def build_animated_pickups():
    """Generate 4 crisp 4-frame glowing levitation loops (256x64) for key combat pickups."""
    out_dir = "assets/items/animated"
    os.makedirs(out_dir, exist_ok=True)
    specs = [
        {
            "id": "xp_gem_small_anim",
            "source_id": "xp_gem_small",
            "name": "墨魄碎晶（浮光循环）",
            "desc": "击杀普通敌人掉落的基础墨魄碎晶，4 帧幽青微光悬浮呼吸与星芒闪烁（零朱砂）",
            "glow": (136, 226, 202),
            "core": (250, 246, 234),
            "ring": (70, 150, 138),
            "bob": [0, -2, -3, -1],
            "fps": 7,
            "allow_vermilion": False,
        },
        {
            "id": "xp_gem_large_anim",
            "source_id": "xp_gem_large",
            "name": "凝墨大魄（聚灵晶簇）",
            "desc": "精英与 Boss 掉落的高纯度聚合墨魄，4 帧双星旋光与苍玉地环脉动（零朱砂）",
            "glow": (136, 226, 202),
            "core": (250, 246, 234),
            "ring": (136, 226, 202),
            "bob": [0, -2, -3, -1],
            "fps": 8,
            "allow_vermilion": False,
        },
        {
            "id": "oil_drop_vial_anim",
            "source_id": "oil_drop_vial",
            "name": "灯油滴瓶（暖光涟漪）",
            "desc": "战场续火关键掉落，4 帧琥珀暖金地环与提灯星辉浮光（零朱砂）",
            "glow": (245, 217, 138),
            "core": (250, 246, 234),
            "ring": (232, 179, 74),
            "bob": [0, -1, -2, -1],
            "fps": 7,
            "allow_vermilion": False,
        },
        {
            "id": "magistrate_chest_anim",
            "source_id": "magistrate_chest",
            "name": "判官朱印匣（敕令金朱）",
            "desc": "击破纸扎判官后显现的封印宝箱，4 帧朱金敕令光圈脉动与封印星芒（Boss 掉落）",
            "glow": (228, 101, 74),
            "core": (245, 217, 138),
            "ring": (200, 64, 42),
            "bob": [0, -1, -2, -1],
            "fps": 7,
            "allow_vermilion": True,
        },
    ]

    entries = []
    cell = 64
    frames = 4
    for sp in specs:
        src_path = f"assets/items/{sp['source_id']}.png"
        w, h, base_px = read_png_rgba(src_path)
        # Slightly scale base inside 52x52 safety zone so bobbing + glints never clip 64x64 borders!
        base_safe = clamp_sprite_inside_margin(base_px, cell, cell, 6)
        sheet = bytearray((cell * frames) * cell * 4)

        for fi in range(frames):
            frame_buf = bytearray(cell * cell * 4)
            pulse = math.sin((fi / float(frames)) * math.tau)
            # 1. Ground aura ring (behind pickup)
            rx = 15 + fi * 2.2
            ry = 5.5 + fi * 0.8
            ring_alpha = int(170 - fi * 28)
            draw_ground_aura_ring(frame_buf, cell, cell, 32, 56, rx, ry, sp["ring"], max(70, ring_alpha))
            draw_ground_aura_ring(frame_buf, cell, cell, 32, 56, 11 + pulse * 1.8, 4.0, sp["glow"], 140)

            # 2. Levitating pickup sprite with subtle frame-pulsed rim shimmer
            dy = sp["bob"][fi]
            # Subtle brightness lift on peak frame (fi == 2)
            cur_sprite = bytearray(base_safe)
            if fi == 2:
                for i in range(0, len(cur_sprite), 4):
                    if cur_sprite[i + 3] > 200:
                        r, g, b = cur_sprite[i], cur_sprite[i + 1], cur_sprite[i + 2]
                        if r + g + b > 180:
                            cur_sprite[i] = min(255, int(r * 1.08 + 6))
                            cur_sprite[i + 1] = min(255, int(g * 1.08 + 6))
                            cur_sprite[i + 2] = min(255, int(b * 1.06 + 4))
            frame_buf = composite_over(frame_buf, cur_sprite, cell, cell, dx=0, dy=dy)

            # 3. Orbiting 4-point pixel starburst glints (never clipping border)
            spark_specs = [
                (14 + fi * 2, 16 - (fi % 2) * 3, 4 if fi in (0, 2) else 2),
                (50 - fi * 2, 22 + ((fi + 1) % 2) * 4, 4 if fi in (1, 3) else 2),
                (20 + ((fi * 7) % 24), 10 + (fi % 3) * 2, 3 if fi == 2 else 1),
            ]
            for sx, sy, arm in spark_specs:
                draw_pixel_sparkle(frame_buf, cell, cell, sx, sy, arm, sp["glow"], sp["core"])

            if not sp["allow_vermilion"]:
                enforce_zero_vermilion(frame_buf, cell, cell)
            paste_cell(sheet, cell * frames, fi * cell, 0, cell, cell, frame_buf)

        out_file = f"{sp['id']}.png"
        write_png_rgba(os.path.join(out_dir, out_file), cell * frames, cell, sheet)
        entries.append({
            "id": sp["id"],
            "source_id": sp["source_id"],
            "name": sp["name"],
            "file": f"items/animated/{out_file}",
            "res_path": f"res://assets/items/animated/{out_file}",
            "frame_w": cell,
            "frame_h": cell,
            "frames": frames,
            "fps": sp["fps"],
            "allow_vermilion": sp["allow_vermilion"],
            "desc": sp["desc"],
        })
        print(f"[PICKUP ANIM] {out_file} ({cell * frames}x{cell}, {frames}f @ {sp['fps']}fps)")

    with open("assets/items/animated_pickups_manifest.json", "w", encoding="utf-8") as f:
        json.dump({"version": "1.0", "items": entries}, f, indent=2, ensure_ascii=False)
    print(f"[DONE] Wrote assets/items/animated_pickups_manifest.json ({len(entries)} strips)")


def polish_items():
    doc = json.load(open("assets/items/items_manifest.json", "r", encoding="utf-8"))
    count = 0
    for grp in ("upgrades", "pickups"):
        for it in doc.get(grp, []):
            iid = it["id"]
            path = os.path.join("assets", it["file"])
            w, h, px = read_png_rgba(path)

            if iid == "night_bell":
                px = repair_night_bell(px, w, h)
            elif iid == "lantern_fire":
                px = feather_flame_bubble(px, w, h, cx=32, cy=25, r_inner=9.5, r_outer=21.5)
            elif iid == "ancestral_ember":
                # Clean muddy semi-transparent outer smudge & tighten dark outline
                px = crisp_alpha_fringe(px, w, h, alpha_cutoff=90)
                px = ensure_dark_ink_outline(px, w, h, only_missing=True)
            elif iid == "mugwort_cake":
                px = crisp_alpha_fringe(px, w, h, alpha_cutoff=36)
                px = ensure_dark_ink_outline(px, w, h, only_missing=True)
                # Add delicate warm rising steam pixels above the warm mugwort cake
                for sx, sy, a in ((27, 17, 170), (28, 15, 195), (27, 13, 140), (35, 16, 185), (36, 14, 155), (35, 12, 115)):
                    o = (sy * w + sx) * 4
                    if px[o + 3] == 0:
                        px[o : o + 4] = bytes((230, 236, 224, a))
            else:
                px = crisp_alpha_fringe(px, w, h, alpha_cutoff=24)

            # Universal floating speckle removal (max_size=6)
            px = remove_stray_components(px, w, h, max_size=6, alpha_thresh=24)
            write_png_rgba(path, w, h, px)
            count += 1
    print(f"[ITEMS] Polished {count} item icons -> assets/items/")


def polish_world_sprites():
    doc = json.load(open("assets/world/world_manifest.json", "r", encoding="utf-8"))
    count = 0
    for grp in ("buildings", "props", "landmarks"):
        for it in doc.get(grp, []):
            wid = it["id"]
            path = os.path.join("assets", it["file"])
            w, h, px = read_png_rgba(path)

            if wid == "ancestral_furnace":
                # Feather artificial beige circle bubble around top cauldron flame & clean 36 stray speckles!
                px = feather_flame_bubble(px, w, h, cx=96, cy=56, r_inner=13.5, r_outer=26.5)
                px = remove_stray_components(px, w, h, max_size=12, alpha_thresh=24)
            elif wid == "stone_bridge":
                # Clean disconnected water speckle islands under the right bridge arch
                px = remove_stray_components(px, w, h, max_size=28, alpha_thresh=24)
            elif wid == "bamboo_grove":
                # Lift dark bamboo stalks & sage-jade leaf highlights for crisp readability on night tiles
                px = lift_night_readability(px, w, h, tint_rgb=(82, 148, 124), boost=1.32, min_lum=20)
                px = remove_stray_components(px, w, h, max_size=8, alpha_thresh=24)
            elif wid == "spirit_gate":
                # Subtle cool moonlit rim highlight along dark upper lintel & stone pillars
                px = lift_night_readability(px, w, h, tint_rgb=(128, 152, 162), boost=1.24, min_lum=22)
                px = remove_stray_components(px, w, h, max_size=8, alpha_thresh=24)
            elif wid == "incense_burner":
                # Preserve intentional rising incense smoke wisps, clean only 1-3px stray dots
                px = remove_stray_components(px, w, h, max_size=3, alpha_thresh=24)
            else:
                px = remove_stray_components(px, w, h, max_size=8, alpha_thresh=24)

            px = crisp_alpha_fringe(px, w, h, alpha_cutoff=22)
            write_png_rgba(path, w, h, px)
            count += 1
    print(f"[WORLD] Polished {count} world buildings/props/landmarks -> assets/world/")


def main():
    polish_items()
    build_animated_pickups()
    polish_world_sprites()


if __name__ == "__main__":
    main()
