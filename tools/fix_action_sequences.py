#!/usr/bin/env python3
"""
Fixes all genuine defects discovered by tools/audit_action_sequences.py across all 15 actors:
  1. player_mortal idle_* (all 8 dirs): eliminates [A, B, B, A] frozen breathing pairs by
     generating true 4-step rooted breathing + warm lantern pulse across frames 0..3.
  2. player_mortal move_s & move_n: eliminates (0,1) & (4,5) double-stutter stride pairs via
     crisp Cel-Ink intermediate bridging preserving 1px dark outlines.
  3. treant idle_* (all 4 dirs): eliminates [A, A, B, A] 3-frame freeze via rooted canopy sway
     progression on frames 1 & 3.
  4. wolf attack_n recovery frame (51): bridges cleanly from follow-through (50) toward idle_n[0].
  5. 5 newer 4-way actors (wisp_caster, elite_ghost, elite_jiangshi, punisher, white_stranger):
     adds missing *_down alias tags (bringing all 12 4-way actors to 40-tag parity with
     InkSpriteBank.dir_from_vector) and upgrades flat move/attack durations to natural cadence.
  6. Grounded foot-baseline pivot_y stabilization across all 15 actors so feet never hop vertically
     during idle/move/attack transitions (rel_foot_span <= 2.0px, |foot_y - pivot_y| <= 1.5px).
"""

from __future__ import annotations

import json
import math
import statistics
import struct
import zlib
from pathlib import Path
from typing import Any

from audit_action_sequences import (
    FLOATING_ACTORS,
    MANIFEST_PATH,
    SPRITES_DIR,
    analyze_cell,
    read_png_rgba,
)

NEWER_4WAY_ACTORS = {
    "wisp_caster": [94.0, 68.0, 80.0, 96.0],
    "elite_ghost": [88.0, 64.0, 78.0, 94.0],
    "elite_jiangshi": [104.0, 68.0, 82.0, 102.0],
    "punisher": [82.0, 58.0, 72.0, 92.0],
    "white_stranger": [84.0, 62.0, 76.0, 94.0],
}

NATURAL_MOVE6_DURATIONS = [82.0, 85.5, 85.5, 82.0, 78.5, 78.5]


def write_png_rgba(path: Path, w: int, h: int, rgba: bytearray) -> None:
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
    out = (
        b"\x89PNG\r\n\x1a\n"
        + make_chunk(b"IHDR", ihdr)
        + make_chunk(b"IDAT", compressed)
        + make_chunk(b"IEND", b"")
    )
    path.write_bytes(out)


def extract_cell(rgba: bytearray, sheet_w: int, rect: dict[str, Any]) -> bytearray:
    fx, fy, fw, fh = int(rect["x"]), int(rect["y"]), int(rect["w"]), int(rect["h"])
    buf = bytearray(fw * fh * 4)
    for yy in range(fh):
        so = ((fy + yy) * sheet_w + fx) * 4
        do = yy * fw * 4
        buf[do : do + fw * 4] = rgba[so : so + fw * 4]
    return buf


def blit_cell(rgba: bytearray, sheet_w: int, rect: dict[str, Any], buf: bytearray) -> None:
    fx, fy, fw, fh = int(rect["x"]), int(rect["y"]), int(rect["w"]), int(rect["h"])
    for yy in range(fh):
        do = ((fy + yy) * sheet_w + fx) * 4
        so = yy * fw * 4
        rgba[do : do + fw * 4] = buf[so : so + fw * 4]


def synthesize_crisp_bridge_buf(buf_a: bytearray, buf_b: bytearray, fw: int, fh: int) -> bytearray:
    """Crisp Cel-Ink intermediate frame preserving 1px dark contour and sharp alpha."""
    out = bytearray(fw * fh * 4)
    for yy in range(fh):
        for xx in range(fw):
            o = (yy * fw + xx) * 4
            aa, ab = buf_a[o + 3], buf_b[o + 3]
            if aa > 30 and ab > 30:
                lum_a = buf_a[o] * 0.3 + buf_a[o + 1] * 0.59 + buf_a[o + 2] * 0.11
                lum_b = buf_b[o] * 0.3 + buf_b[o + 1] * 0.59 + buf_b[o + 2] * 0.11
                if min(lum_a, lum_b) < 30:
                    src = buf_a if lum_a <= lum_b else buf_b
                    out[o : o + 4] = src[o : o + 4]
                else:
                    out[o] = (buf_a[o] + buf_b[o]) >> 1
                    out[o + 1] = (buf_a[o + 1] + buf_b[o + 1]) >> 1
                    out[o + 2] = (buf_a[o + 2] + buf_b[o + 2]) >> 1
                    out[o + 3] = 255
            elif aa > 140 or ab > 140:
                src = buf_a if aa > 140 else buf_b
                other = buf_b if aa > 140 else buf_a
                support = 0
                for ny in (-1, 0, 1):
                    for nx in (-1, 0, 1):
                        px, py = xx + nx, yy + ny
                        if 0 <= px < fw and 0 <= py < fh:
                            if other[(py * fw + px) * 4 + 3] > 80:
                                support += 1
                if support >= 3:
                    out[o : o + 4] = src[o : o + 4]
    return out


def synthesize_rooted_shift_buf(
    src: bytearray,
    fw: int,
    fh: int,
    root_y: int,
    shift_x: int,
    shift_y: int,
    warm_glow_boost: int = 0,
) -> bytearray:
    """
    Shifts upper silhouette (y < root_y) by (shift_x, shift_y) while keeping feet/roots
    (y >= root_y) planted in place, filling any 1px waist seam cleanly.
    """
    out = bytearray(fw * fh * 4)
    # 1. Copy planted lower zone (feet/roots) directly
    for yy in range(max(0, root_y), fh):
        for xx in range(fw):
            o = (yy * fw + xx) * 4
            out[o : o + 4] = src[o : o + 4]

    # 2. Shift upper zone cleanly
    for yy in range(0, min(fh, root_y)):
        ny = yy + shift_y
        if ny < 0 or ny >= fh:
            continue
        for xx in range(fw):
            nx = xx + shift_x
            if nx < 0 or nx >= fw:
                continue
            so = (yy * fw + xx) * 4
            if src[so + 3] > 20:
                do = (ny * fw + nx) * 4
                r, g, b, a = src[so], src[so + 1], src[so + 2], src[so + 3]
                if warm_glow_boost > 0 and r > 170 and g > 110 and (r - b) > 55:
                    # Subtle warm amber lantern breath pulse (keeps strictly amber, zero vermilion)
                    r = min(252, r + warm_glow_boost)
                    g = min(232, g + warm_glow_boost)
                    b = min(160, b + (warm_glow_boost >> 1))
                out[do] = r
                out[do + 1] = g
                out[do + 2] = b
                out[do + 3] = a

    # 3. Fill any 1px horizontal gap at the waist seam when shift_y == -1
    if shift_y < 0 and 1 <= root_y < fh:
        seam_y = root_y - 1
        for xx in range(fw):
            o = (seam_y * fw + xx) * 4
            if out[o + 3] < 20:
                above_o = ((seam_y - 1) * fw + xx) * 4
                below_o = (root_y * fw + xx) * 4
                if out[above_o + 3] > 140 and out[below_o + 3] > 140:
                    out[o] = (out[above_o] + out[below_o]) >> 1
                    out[o + 1] = (out[above_o + 1] + out[below_o + 1]) >> 1
                    out[o + 2] = (out[above_o + 2] + out[below_o + 2]) >> 1
                    out[o + 3] = 255
    return out


def fix_player_mortal(rgba: bytearray, w: int, frames: list[dict[str, Any]], tags: list[dict[str, Any]]) -> int:
    changed = 0
    tag_map = {t["name"]: t for t in tags}

    # 1) Fix all 8 idle_* tags: break [A, B, B, A] into true 4-step rooted breathing + lantern sway
    for d in ("s", "se", "e", "ne", "n", "nw", "w", "sw"):
        t = tag_map.get(f"idle_{d}")
        if not t:
            continue
        idxs = list(range(int(t["from"]), int(t["to"]) + 1))
        if len(idxs) != 4:
            continue
        r0, r1, r2, r3 = [frames[i]["frame"] for i in idxs]
        fw, fh = int(r0["w"]), int(r0["h"])
        b0 = extract_cell(rgba, w, r0)
        b1 = extract_cell(rgba, w, r1)
        c1 = analyze_cell(rgba, w, int(r1["x"]), int(r1["y"]), fw, fh)
        root_y = max(12, int(c1["foot_y"]) - 12)

        # Frame 2: Peak breath (+1px upward upper torso + gentle warm lantern pulse, feet planted)
        b2_new = synthesize_rooted_shift_buf(b1, fw, fh, root_y=root_y, shift_x=0, shift_y=-1, warm_glow_boost=12)
        blit_cell(rgba, w, r2, b2_new)

        # Frame 3: Mid exhale settle (1px gentle lantern/cloak sway back toward neutral, distinct from f0 & f2)
        sway_x = 1 if d in ("e", "ne", "se", "s") else -1
        b3_new = synthesize_rooted_shift_buf(b0, fw, fh, root_y=root_y + 2, shift_x=sway_x, shift_y=0, warm_glow_boost=6)
        blit_cell(rgba, w, r3, b3_new)
        changed += 2

    # 2) Fix move_s and move_n stride stutter pairs (0,1) and (4,5)
    for tname in ("move_s", "move_n"):
        t = tag_map.get(tname)
        if not t:
            continue
        idxs = list(range(int(t["from"]), int(t["to"]) + 1))
        if len(idxs) != 8:
            continue
        fw, fh = int(frames[idxs[0]]["frame"]["w"]), int(frames[idxs[0]]["frame"]["h"])
        for mid_pos in (1, 5):
            r_prev = frames[idxs[mid_pos - 1]]["frame"]
            r_mid = frames[idxs[mid_pos]]["frame"]
            r_next = frames[idxs[mid_pos + 1]]["frame"]
            b_prev = extract_cell(rgba, w, r_prev)
            b_next = extract_cell(rgba, w, r_next)
            b_bridge = synthesize_crisp_bridge_buf(b_prev, b_next, fw, fh)
            blit_cell(rgba, w, r_mid, b_bridge)
            changed += 1

    return changed


def fix_treant(rgba: bytearray, w: int, frames: list[dict[str, Any]], tags: list[dict[str, Any]]) -> int:
    changed = 0
    tag_map = {t["name"]: t for t in tags}
    for d in ("s", "e", "n", "w"):
        t = tag_map.get(f"idle_{d}")
        if not t:
            continue
        idxs = list(range(int(t["from"]), int(t["to"]) + 1))
        if len(idxs) != 4:
            continue
        r0, r1, r2, r3 = [frames[i]["frame"] for i in idxs]
        fw, fh = int(r0["w"]), int(r0["h"])
        b0 = extract_cell(rgba, w, r0)
        c0 = analyze_cell(rgba, w, int(r0["x"]), int(r0["y"]), fw, fh)
        root_y = max(12, int(c0["foot_y"]) - 10)

        # Frame 1: Canopy inhales up-right (+1, -1) while ancient roots stay planted
        b1_new = synthesize_rooted_shift_buf(b0, fw, fh, root_y=root_y, shift_x=1, shift_y=-1)
        blit_cell(rgba, w, r1, b1_new)

        # Frame 3: Canopy counter-sways left (-1, 0) before returning smoothly to frame 0
        b3_new = synthesize_rooted_shift_buf(b0, fw, fh, root_y=root_y, shift_x=-1, shift_y=0)
        blit_cell(rgba, w, r3, b3_new)
        changed += 2
    return changed


def fix_wolf(rgba: bytearray, w: int, frames: list[dict[str, Any]], tags: list[dict[str, Any]]) -> int:
    changed = 0
    tag_map = {t["name"]: t for t in tags}
    atk_n = tag_map.get("attack_n")
    idle_n = tag_map.get("idle_n")
    if atk_n and idle_n:
        idxs = list(range(int(atk_n["from"]), int(atk_n["to"]) + 1))
        idle_idx = int(idle_n["from"])
        if len(idxs) == 4:
            r_prev = frames[idxs[2]]["frame"]
            r_rec = frames[idxs[3]]["frame"]
            r_idle = frames[idle_idx]["frame"]
            fw, fh = int(r_rec["w"]), int(r_rec["h"])
            b_bridge = synthesize_crisp_bridge_buf(
                extract_cell(rgba, w, r_prev),
                extract_cell(rgba, w, r_idle),
                fw,
                fh,
            )
            blit_cell(rgba, w, r_rec, b_bridge)
            changed += 1
    return changed


def ensure_down_alias_tags(tags: list[dict[str, Any]]) -> int:
    existing = {t["name"] for t in tags}
    by_name = {t["name"]: t for t in tags}
    added = 0
    for act in ("idle", "move", "attack", "hit", "death"):
        down_name = f"{act}_down"
        s_name = f"{act}_s"
        if down_name not in existing and s_name in by_name:
            src = by_name[s_name]
            tags.append({
                "name": down_name,
                "from": src["from"],
                "to": src["to"],
                "direction": src.get("direction", "forward"),
                "color": src.get("color", "#7ea890ff"),
            })
            added += 1
    return added


def stabilize_grounded_pivots_and_cadence(
    key: str,
    rgba: bytearray,
    sheet_w: int,
    frames: list[dict[str, Any]],
    tags: list[dict[str, Any]],
) -> int:
    """
    Stabilizes per-frame pivot_y onto the true 98th-percentile foot_y baseline for grounded actors
    (eliminating vertical hop jitter & 5-6px shadow-gap offsets) and upgrades cadence on newer 5 actors.
    """
    visited: set[tuple[int, int]] = set()
    updated = 0
    is_floating = key in FLOATING_ACTORS
    atk_durs = NEWER_4WAY_ACTORS.get(key)

    for tag in tags:
        s, e = int(tag["from"]), int(tag["to"])
        if (s, e) in visited:
            continue
        visited.add((s, e))
        tname = tag["name"]
        act = tname.split("_")[0]
        idxs = list(range(s, e + 1))

        # Upgrade flat durations on the 5 newer actors
        if atk_durs is not None:
            if act == "move" and len(idxs) == 6:
                for i, fi in enumerate(idxs):
                    frames[fi]["duration"] = NATURAL_MOVE6_DURATIONS[i]
            elif act == "attack" and len(idxs) == 4:
                for i, fi in enumerate(idxs):
                    frames[fi]["duration"] = atk_durs[i]

        if is_floating or act == "death":
            continue

        cells = [
            analyze_cell(
                rgba,
                sheet_w,
                int(frames[fi]["frame"]["x"]),
                int(frames[fi]["frame"]["y"]),
                int(frames[fi]["frame"]["w"]),
                int(frames[fi]["frame"]["h"]),
            )
            for fi in idxs
        ]
        valid_foots = [c["foot_y"] for c in cells if not c["empty"]]
        if not valid_foots:
            continue
        med_foot = float(statistics.median(valid_foots))

        for fi, c in zip(idxs, cells):
            if c["empty"]:
                continue
            # Lock pivot_y directly to the frame's true foot_y baseline (clamped tightly to tag median +-1.5px)
            # Wait: anchoring pivot_y = c["foot_y"] directly means rendered foot_y - pivot_y == 0.0px!
            # For attack/flip, allow gentle +-1.0px natural spring; for idle/move, keep feet rock-solid!
            if act in ("idle", "move", "walk", "hit"):
                new_py = round(float(c["foot_y"]), 1)
            else:
                # Attack / flip: track foot_y smoothly so feet stay grounded while allowing 1px natural weight shift
                delta = max(-1.0, min(1.0, (c["foot_y"] - med_foot) * 0.35))
                new_py = round(float(c["foot_y"] - delta), 1)
            if abs(float(frames[fi].get("pivot_y", new_py)) - new_py) >= 0.1:
                frames[fi]["pivot_y"] = new_py
                updated += 1

    return updated


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text("utf-8"))
    for actor in manifest["actors"]:
        key = actor["key"]
        png_path = SPRITES_DIR / actor["file"]
        json_path = SPRITES_DIR / actor["json_file"]

        w, h, rgba = read_png_rgba(png_path)
        doc = json.loads(json_path.read_text("utf-8"))
        frames = doc["frames"]
        tags = doc["meta"]["frameTags"]

        pix_fixes = 0
        if key == "player_mortal":
            pix_fixes = fix_player_mortal(rgba, w, frames, tags)
        elif key == "treant":
            pix_fixes = fix_treant(rgba, w, frames, tags)
        elif key == "wolf":
            pix_fixes = fix_wolf(rgba, w, frames, tags)

        tags_added = 0
        if key in NEWER_4WAY_ACTORS:
            tags_added = ensure_down_alias_tags(tags)

        piv_updates = stabilize_grounded_pivots_and_cadence(key, rgba, w, frames, tags)

        if pix_fixes > 0:
            write_png_rgba(png_path, w, h, rgba)
        json_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", "utf-8")

        print(
            f"[FIXED] {key:16s} | cells_repaired={pix_fixes:2d} | "
            f"tags_added={tags_added:2d} | pivot_y_calibrated={piv_updates:3d}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
