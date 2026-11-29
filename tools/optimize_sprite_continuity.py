#!/usr/bin/env python3
"""
Audit & optimize unit proportions, per-frame pivot_x/pivot_y stabilization,
and single-frame silhouette outlier repair across all 10 Cel-Ink sprite sheets.
Zero external dependencies (pure Python stdlib PNG reader/writer).
"""

import json
import math
import os
import statistics
import struct
import zlib

# Balanced 45-deg top-down visual size hierarchy (Hero baseline ~81-82px)
CALIBRATED_SCALES = {
    "player_mortal": {"scale": 1.00, "offset_y": -18},
    "player_sheng": {"scale": 0.98, "offset_y": -18},
    "player_dan": {"scale": 1.00, "offset_y": -18},
    "wolf": {"scale": 1.14, "offset_y": -13},
    "boar": {"scale": 1.28, "offset_y": -15},
    "treant": {"scale": 1.62, "offset_y": -22},
    "shanxiao": {"scale": 1.22, "offset_y": -23},
    "ghost": {"scale": 1.24, "offset_y": -12},
    "jiangshi": {"scale": 1.38, "offset_y": -18},
    "boss_magistrate": {"scale": 1.38, "offset_y": -28},
}


def read_png_rgba(path: str):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    idat = bytearray()
    w = h = bit_depth = color_type = 0
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bit_depth, color_type = struct.unpack(">IIBB", chunk[:10])
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    assert bit_depth == 8 and color_type == 6, f"Expected RGBA8 PNG, got {bit_depth}/{color_type}"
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
            elif ftype == 4:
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
        raw.append(0)  # Filter None (fast & lossless)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(raw), level=6)
    out = b"\x89PNG\r\n\x1a\n" + make_chunk(b"IHDR", ihdr) + make_chunk(b"IDAT", compressed) + make_chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(out)


def analyze_frame(rgba: bytearray, sheet_w: int, fx: int, fy: int, fw: int, fh: int):
    minx, maxx, miny, maxy = fw, -1, fh, -1
    mask = set()
    all_xs = []
    for yy in range(fh):
        row_off = ((fy + yy) * sheet_w + fx) * 4
        for xx in range(fw):
            if rgba[row_off + xx * 4 + 3] > 24:
                if xx < minx:
                    minx = xx
                if xx > maxx:
                    maxx = xx
                if yy < miny:
                    miny = yy
                if yy > maxy:
                    maxy = yy
                mask.add((xx, yy))
                all_xs.append((yy, xx))
    if not mask:
        return {"mask": mask, "minx": 0, "maxx": 0, "miny": 0, "maxy": fh - 1, "torso_x": fw * 0.5, "w": 0, "h": 0}
    # Compute robust torso center X from the core 25%..78% vertical band (ignores extended lanterns/swords/sleeves)
    vis_h = max(1, maxy - miny + 1)
    y_lo = miny + int(vis_h * 0.25)
    y_hi = miny + int(vis_h * 0.78)
    torso_xs = [xx for yy, xx in all_xs if y_lo <= yy <= y_hi]
    if not torso_xs:
        torso_xs = [xx for _, xx in all_xs]
    torso_x = float(statistics.median(torso_xs))
    return {
        "mask": mask,
        "minx": minx,
        "maxx": maxx,
        "miny": miny,
        "maxy": maxy,
        "torso_x": torso_x,
        "w": maxx - minx + 1,
        "h": vis_h,
    }


def mask_iou(m1: set, m2: set) -> float:
    if not m1 and not m2:
        return 1.0
    u = len(m1 | m2)
    return len(m1 & m2) / u if u else 0.0


def synthesize_crisp_bridge_cell(rgba: bytearray, sheet_w: int, src_a: dict, src_b: dict, dst: dict):
    """
    Synthesizes a crisp Cel-Ink intermediate frame cell by pixel-aligned blending of
    clean neighboring cells A and B with sharp alpha thresholding + dark outline preservation.
    """
    ax, ay, fw, fh = int(src_a["x"]), int(src_a["y"]), int(src_a["w"]), int(src_a["h"])
    bx, by = int(src_b["x"]), int(src_b["y"])
    dx, dy = int(dst["x"]), int(dst["y"])

    # Shift each neighbor slightly toward average foot/centroid if needed
    for yy in range(fh):
        for xx in range(fw):
            oa = ((ay + yy) * sheet_w + (ax + xx)) * 4
            ob = ((by + yy) * sheet_w + (bx + xx)) * 4
            od = ((dy + yy) * sheet_w + (dx + xx)) * 4
            aa, ab = rgba[oa + 3], rgba[ob + 3]
            if aa > 30 and ab > 30:
                # Both neighbors opaque: weighted blend (slightly crisp bias toward darker outline when outline overlaps)
                lum_a = rgba[oa] * 0.3 + rgba[oa + 1] * 0.59 + rgba[oa + 2] * 0.11
                lum_b = rgba[ob] * 0.3 + rgba[ob + 1] * 0.59 + rgba[ob + 2] * 0.11
                if min(lum_a, lum_b) < 28:
                    # Preserve crisp 1px Cel-Ink dark contour
                    src_o = oa if lum_a <= lum_b else ob
                    rgba[od : od + 4] = rgba[src_o : src_o + 4]
                else:
                    rgba[od] = (rgba[oa] + rgba[ob]) >> 1
                    rgba[od + 1] = (rgba[oa + 1] + rgba[ob + 1]) >> 1
                    rgba[od + 2] = (rgba[oa + 2] + rgba[ob + 2]) >> 1
                    rgba[od + 3] = 255
            elif aa > 140 or ab > 140:
                # One neighbor solid: include pixel if 4-neighborhood in the other frame also has support (smooth silhouette bridge)
                support = 0
                other_x, other_y = (bx, by) if aa > 140 else (ax, ay)
                for ny in (-1, 0, 1):
                    for nx in (-1, 0, 1):
                        px, py = xx + nx, yy + ny
                        if 0 <= px < fw and 0 <= py < fh:
                            oo = ((other_y + py) * sheet_w + (other_x + px)) * 4
                            if rgba[oo + 3] > 80:
                                support += 1
                if support >= 3:
                    src_o = oa if aa > 140 else ob
                    rgba[od : od + 4] = rgba[src_o : src_o + 4]
                else:
                    rgba[od : od + 4] = b"\x00\x00\x00\x00"
            else:
                rgba[od : od + 4] = b"\x00\x00\x00\x00"


def calibrate_frame_durations(action: str, count: int) -> list:
    if action == "idle":
        return [160.0] * count
    if action == "move":
        # Subtle natural stride pacing (~80-86ms)
        return [round(82.0 + 4.0 * math.sin(i / max(1, count) * math.pi * 2), 1) for i in range(count)]
    if action == "attack":
        if count == 6:
            # Anticipation -> snappy strike -> crisp hold -> smooth recovery
            return [75.0, 58.0, 62.0, 72.0, 88.0, 96.0]
        if count == 4:
            return [82.0, 60.0, 78.0, 96.0]
        return [78.0] * count
    if action == "hit":
        return [85.0, 105.0][:count] + [95.0] * max(0, count - 2)
    if action == "death":
        return [110.0, 125.0, 165.0][:count] + [140.0] * max(0, count - 3)
    return [90.0] * count


def main():
    manifest_path = "assets/sprites/cel_manifest.json"
    manifest = json.load(open(manifest_path, encoding="utf-8"))

    total_repaired_cells = 0
    total_stabilized_tags = 0

    print(f"{'KEY':16} {'NEW_SCL':>7} {'EFF_H':>6} {'REPAIRED':>8} {'MAX_PIVS':>8} {'MOVE_IOU':>8}")

    for actor in manifest["actors"]:
        key = actor["key"]
        cal = CALIBRATED_SCALES[key]
        actor["scale"] = cal["scale"]
        actor["offset_y"] = cal["offset_y"]

        png_path = os.path.join("assets/sprites", actor["file"])
        json_path = os.path.join("assets/sprites", actor["json_file"])
        w, h, rgba = read_png_rgba(png_path)
        doc = json.load(open(json_path, encoding="utf-8"))
        frames = doc["frames"]
        tags = doc["meta"]["frameTags"]

        png_dirty = False
        repaired_here = 0

        # Pass 1: Detect & repair single-frame silhouette outliers in cyclic move_* tags
        visited_ranges = set()
        for tag in tags:
            tname = tag["name"]
            s, e = int(tag["from"]), int(tag["to"])
            if (s, e) in visited_ranges:
                continue
            visited_ranges.add((s, e))

            action = tname.split("_")[0]
            idxs = list(range(s, e + 1))
            n = len(idxs)
            if action == "move" and n >= 4:
                infos = [
                    analyze_frame(
                        rgba,
                        w,
                        int(frames[idx]["frame"]["x"]),
                        int(frames[idx]["frame"]["y"]),
                        int(frames[idx]["frame"]["w"]),
                        int(frames[idx]["frame"]["h"]),
                    )
                    for idx in idxs
                ]
                med_w = statistics.median([inf["w"] for inf in infos])
                for i in range(n):
                    prev_i = (i - 1) % n
                    next_i = (i + 1) % n
                    iou_prev = mask_iou(infos[i]["mask"], infos[prev_i]["mask"])
                    iou_next = mask_iou(infos[i]["mask"], infos[next_i]["mask"])
                    iou_bridge = mask_iou(infos[prev_i]["mask"], infos[next_i]["mask"])
                    w_ratio = infos[i]["w"] / max(1.0, med_w)
                    # Outlier: drops sharply against BOTH neighbors while neighbors agree well, OR width spikes/collapses > 22%
                    if (iou_prev < 0.54 and iou_next < 0.54 and iou_bridge >= max(iou_prev, iou_next) + 0.05) or (
                        (w_ratio < 0.76 or w_ratio > 1.26) and iou_prev < 0.58 and iou_next < 0.58
                    ):
                        synthesize_crisp_bridge_cell(
                            rgba,
                            w,
                            frames[idxs[prev_i]]["frame"],
                            frames[idxs[next_i]]["frame"],
                            frames[idxs[i]]["frame"],
                        )
                        repaired_here += 1
                        total_repaired_cells += 1
                        png_dirty = True

        # Pass 2: Stabilize per-frame pivot_x, pivot_y (foot anchor), and smooth durations across all tags
        visited_ranges.clear()
        max_piv_span = 0.0
        min_move_iou = 1.0
        idle_hs = []

        for tag in tags:
            tname = tag["name"]
            s, e = int(tag["from"]), int(tag["to"])
            if (s, e) in visited_ranges:
                continue
            visited_ranges.add((s, e))
            action = tname.split("_")[0]
            idxs = list(range(s, e + 1))
            n = len(idxs)
            infos = [
                analyze_frame(
                    rgba,
                    w,
                    int(frames[idx]["frame"]["x"]),
                    int(frames[idx]["frame"]["y"]),
                    int(frames[idx]["frame"]["w"]),
                    int(frames[idx]["frame"]["h"]),
                )
                for idx in idxs
            ]
            if action == "idle":
                idle_hs.extend([inf["h"] for inf in infos if inf["h"] > 0])

            # Compute smoothed torso pivot_x bounded within +-1.2px of tag median (zero horizontal snap!)
            med_tx = statistics.median([inf["torso_x"] for inf in infos])
            med_foot = statistics.median([inf["maxy"] for inf in infos])
            durs = calibrate_frame_durations(action, n)

            tag_pivs = []
            for i, idx in enumerate(idxs):
                raw_tx = infos[i]["torso_x"]
                # Gentle clamped tracking around tag median so limbs swing naturally without body teleporting
                delta_x = max(-1.1, min(1.1, (raw_tx - med_tx) * 0.28))
                stab_x = round(med_tx + delta_x, 1)
                frames[idx]["pivot_x"] = stab_x
                # Lock ground foot anchor (except death collapse frames where body lowers to ground)
                if action != "death":
                    frames[idx]["pivot_y"] = round(float(infos[i]["maxy"]), 1)
                else:
                    frames[idx]["pivot_y"] = round(float(med_foot), 1)
                frames[idx]["duration"] = durs[i]
                tag_pivs.append(stab_x)

            if tag_pivs:
                max_piv_span = max(max_piv_span, max(tag_pivs) - min(tag_pivs))
                total_stabilized_tags += 1

            if action == "move" and n >= 2:
                for i in range(n - 1):
                    min_move_iou = min(min_move_iou, mask_iou(infos[i]["mask"], infos[i + 1]["mask"]))

        if png_dirty:
            write_png_rgba(png_path, w, h, rgba)

        # Save calibrated JSON
        with open(json_path, "w", encoding="utf-8") as jf:
            json.dump(doc, jf, indent=2, ensure_ascii=False)

        avg_h = statistics.mean(idle_hs) if idle_hs else float(actor["size"]) * 0.8
        eff_h = round(avg_h * actor["scale"], 1)
        actor["effective_height_px"] = eff_h
        print(f"{key:16} {actor['scale']:7.2f} {eff_h:6.1f} {repaired_here:8d} {max_piv_span:8.1f} {min_move_iou:8.2f}")

    with open(manifest_path, "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2, ensure_ascii=False)

    print(f"\nDONE: repaired {total_repaired_cells} outlier walk cells, stabilized {total_stabilized_tags} animation tags across 10 actors.")


if __name__ == "__main__":
    main()
