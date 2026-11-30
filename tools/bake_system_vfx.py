#!/usr/bin/env python3
"""
Phase 3: Bake 6 Godot-ready Core Gameplay System PixelFX strips (512x64 = 8 frames of 64x64)
+ assets/vfx/system_vfx_manifest.json using the Dual-Buffer Color+Light Bayer architecture.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bake_pixelfx_sheets import DualPixelFrame, PALETTE, write_png_rgba

SYSTEM_EFFECTS = [
    {"id": "sys_flip_yang_sheng", "key": "flip_yang_sheng", "name": "阳面翻面 · 太极墨闪", "vermilion": False, "desc": "黑白太极双弧对旋与银白拔剑十字闪芒（零朱砂）"},
    {"id": "sys_flip_yin_dan", "key": "flip_yin_dan", "name": "阴面翻面 · 青莲月旋", "vermilion": False, "desc": "碧玉水镜青莲旋阵与飘飞月华花瓣（零朱砂）"},
    {"id": "sys_realm_shift", "key": "realm_shift", "name": "双界切换 · 水墨翻卷", "vermilion": False, "desc": "斜向墨浪卷轴与幽青界缝纸灰飘落（零朱砂）"},
    {"id": "sys_lantern_refill", "key": "lantern_refill", "name": "添油续火 · 祖火庇护", "vermilion": False, "desc": "三螺旋升腾琥珀暖焰与同心祖火结界（零朱砂）"},
    {"id": "sys_taboo_warning", "key": "taboo_warning", "name": "禁忌触犯 · 判官赤印", "vermilion": True, "desc": "八角朱砂敕令禁印高频脉动与四角锁魂赤纹"},
    {"id": "sys_levelup_pickup", "key": "levelup_pickup", "name": "渡魂升阶 · 聚灵光柱", "vermilion": False, "desc": "四方魂玉聚拢与双螺旋青金通天升阶光柱（零朱砂）"},
]


def render_sys_frame(eff_id: str, u: float) -> DualPixelFrame:
    f = DualPixelFrame(64)
    eu = 1.0 - (1.0 - u) ** 3
    fade = max(0.0, min(1.0, 1.0 - max(0.0, u - 0.38) / 0.62))

    if eff_id == "sys_flip_yang_sheng":
        r = 10 + eu * 18
        f.ring("color", 32, 32, r, r, 4.2 * fade + 1.2, PALETTE["ink_deep"], 0.92 * fade, u * 4, u * 4 + math.pi * 1.1)
        f.ring("light", 32, 32, r, r, 2.8 * fade + 1.0, PALETTE["bone_bright"], 0.98 * fade, u * 4 + math.pi, u * 4 + math.tau * 1.05)
        f.line("light", 10, 32, 54, 32, 2.6 * fade + 0.8, PALETTE["bone_bright"], 0.95 * fade)
        f.cross_spark(32, 32, int(14 * fade) + 2, PALETTE["bone"], PALETTE["bone_bright"], fade)

    elif eff_id == "sys_flip_yin_dan":
        r = 10 + eu * 19
        f.ring("color", 32, 34, r, r * 0.72, 4.2 * fade + 1.2, PALETTE["jade_mid"], 0.9 * fade)
        f.ring("light", 32, 34, r * 0.92, r * 0.66, 2.4 * fade + 0.9, PALETTE["jade_bright"], 0.96 * fade)
        for k in range(6):
            a = k * (math.tau / 6.0) + u * 3.5
            px = 32 + math.cos(a) * (10 + eu * 16)
            py = 32 + math.sin(a) * (8 + eu * 14) - u * 6
            f.disc("light", px, py, 2.4 * fade + 0.8, PALETTE["moon_cyan"], 0.94 * fade)
        f.cross_spark(32, 32, int(11 * fade) + 2, PALETTE["moon_cyan"], PALETTE["bone_bright"], fade)

    elif eff_id == "sys_realm_shift":
        fx = 6 + eu * 52
        f.line("color", fx + 8, 4, fx - 8, 60, 12 * fade + 3, PALETTE["ink_deep"], 0.86 * fade)
        f.line("color", fx + 6, 4, fx - 6, 60, 6 * fade + 1.5, PALETTE["jade_deep"], 0.92 * fade)
        f.line("light", fx + 6, 4, fx - 6, 60, 3.0 * fade + 1.0, PALETTE["jade_bright"], 0.98 * fade)
        for k in range(6):
            px = max(4, fx - 8 - k * 4)
            py = (10 + k * 9 + int(u * 16)) % 58 + 3
            f.disc("light", px, py, 1.8, PALETTE["bone_bright"], 0.88 * fade)

    elif eff_id == "sys_lantern_refill":
        r = 9 + eu * 18
        f.ring("color", 32, 46, r, r * 0.45, 3.6 * fade + 1.0, PALETTE["amber_dark"], 0.9 * fade)
        f.ring("light", 32, 46, r * 0.9, r * 0.4, 2.2 * fade + 0.8, PALETTE["amber_bright"], 0.96 * fade)
        for s in range(10):
            t = s / 9.0
            sx = 32 + math.sin(t * 6 + u * 8) * (12 * (1 - t * 0.5))
            sy = 48 - t * (14 + eu * 28)
            f.disc("light", sx, sy, 2.4 * fade + 0.8, PALETTE["amber_bright"] if s % 2 else PALETTE["bone_bright"], 0.94 * fade)
        f.cross_spark(32, 28, int(10 * fade) + 2, PALETTE["amber_bright"], PALETTE["bone_bright"], fade)

    elif eff_id == "sys_taboo_warning":
        r = 12 + eu * 16
        f.ring("color", 32, 32, r, r, 4.4 * fade + 1.2, PALETTE["ink_deep"], 0.94 * fade)
        f.ring("light", 32, 32, r, r, 2.6 * fade + 0.9, PALETTE["vermilion_bright"], 0.98 * fade)
        f.ring("light", 32, 32, r * 0.68, r * 0.68, 1.8, PALETTE["amber_bright"], 0.86 * fade)
        for k in range(4):
            a = k * (math.pi / 2.0) + math.pi / 4.0 + u * 1.2
            f.line("light", 32 + math.cos(a) * r, 32 + math.sin(a) * r, 32 - math.cos(a) * r, 32 - math.sin(a) * r, 1.8, PALETTE["vermilion"], 0.85 * fade)
        f.cross_spark(32, 32, int(13 * fade) + 2, PALETTE["vermilion_bright"], PALETTE["bone_bright"], fade)

    elif eff_id == "sys_levelup_pickup":
        r = 8 + eu * 18
        f.ring("color", 32, 50, r, r * 0.42, 3.6 * fade + 1.0, PALETTE["jade_mid"], 0.9 * fade)
        f.ring("light", 32, 50, r * 0.88, r * 0.38, 2.2 * fade + 0.8, PALETTE["amber_bright"], 0.96 * fade)
        f.line("color", 32, 8, 32, 52, 10 * fade + 2, PALETTE["jade_deep"], 0.72 * fade)
        f.line("light", 32, 8, 32, 52, 5.5 * fade + 1.4, PALETTE["jade_bright"], 0.94 * fade)
        f.line("light", 32, 8, 32, 52, 2.4 * fade + 0.8, PALETTE["bone_bright"], 1.0 * fade)
        f.cross_spark(32, 24, int(13 * fade) + 2, PALETTE["amber_bright"], PALETTE["bone_bright"], fade)

    return f


def main():
    os.makedirs("assets/vfx", exist_ok=True)
    frame_size = 64
    frame_count = 8
    sheet_w = frame_size * frame_count
    sheet_h = frame_size
    entries = []

    for eff in SYSTEM_EFFECTS:
        sheet = bytearray(sheet_w * sheet_h * 4)
        for fi in range(frame_count):
            u = (fi + 0.15) / float(frame_count)
            comp = render_sys_frame(eff["id"], u).composite_rgba()
            for y in range(frame_size):
                src_off = y * frame_size * 4
                dst_off = (y * sheet_w + fi * frame_size) * 4
                sheet[dst_off : dst_off + frame_size * 4] = comp[src_off : src_off + frame_size * 4]
        out_file = f"{eff['id']}.png"
        write_png_rgba(os.path.join("assets/vfx", out_file), sheet_w, sheet_h, sheet)
        entries.append({
            "id": eff["id"],
            "actor": eff["key"],
            "name": eff["name"],
            "file": f"vfx/{out_file}",
            "res_path": f"res://assets/vfx/{out_file}",
            "frame_size": frame_size,
            "frames": frame_count,
            "fps": 12,
            "allow_vermilion": eff["vermilion"],
            "desc": eff["desc"],
        })

    with open("assets/vfx/system_vfx_manifest.json", "w", encoding="utf-8") as mf:
        json.dump({
            "version": "1.0",
            "inspired_by": "github.com/patch-gg/pixelfx (MIT Dual-Buffer Color+Light Architecture)",
            "effects": entries,
        }, mf, indent=2, ensure_ascii=False)
    print(f"BAKED {len(entries)} System PixelFX PNG strips -> assets/vfx/")


if __name__ == "__main__":
    main()
