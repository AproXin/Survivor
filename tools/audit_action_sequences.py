#!/usr/bin/env python3
"""
Comprehensive 15-Actor Action Frame Sequence Auditor for Ink Night (墨夜点灯人).
Pure Python stdlib (zero external dependencies: zlib + struct PNG decoder).

Audits every actor in assets/sprites/cel_manifest.json across every tag & direction:
  1. Structural completeness: PNG/JSON existence, frame dimensions, tag ranges, direction coverage
  2. Per-frame pivot_x/pivot_y presence & rendered anchor alignment (foot_y - pivot_y, torso_x - pivot_x)
  3. Blank/empty frames & border-clipped silhouettes
  4. Adjacent duplicate/frozen frames inside dynamic actions (move/walk/attack/hit/death/flip)
  5. Cyclic move/idle seam & silhouette IoU continuity (detecting abrupt outlier frames)
  6. Cross-action alignment (idle <-> move <-> attack foot baseline, torso X anchor, height scale)
  7. Frame duration validity & attack duration structure
  8. Zero-Vermilion palette lock on all 10 non-boss/non-elite actors
"""

from __future__ import annotations

import json
import statistics
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SPRITES_DIR = ROOT / "assets" / "sprites"
MANIFEST_PATH = SPRITES_DIR / "cel_manifest.json"

VERMILION_ALLOWED_ACTORS = {
    "elite_ghost",
    "elite_jiangshi",
    "punisher",
    "shanxiao",
    "boss_magistrate",
}

FLOATING_ACTORS = {"ghost", "elite_ghost", "wisp_caster"}
DYNAMIC_ACTIONS = {"idle", "move", "walk", "attack", "flip", "hit", "death"}
LEGACY_DIR_ALIASES = {"", "down", "side", "up"}


def is_true_vermilion(r: int, g: int, b: int) -> bool:
    """True Ink-Night crimson/vermilion (#C8402A, #E4654A, #B2281E) — excludes warm amber/ochre firelight."""
    return r >= 165 and g <= 96 and b <= 86 and (r - g) >= 78 and (r - b) >= 85


def read_png_rgba(path: Path) -> tuple[int, int, bytearray]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG file: {path}")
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
    if bit_depth != 8 or color_type != 6:
        raise ValueError(f"Expected RGBA8 PNG in {path.name}, got {bit_depth}/{color_type}")
    raw = zlib.decompress(bytes(idat))
    bpp = 4
    stride = w * bpp
    out = bytearray(h * stride)
    for y in range(h):
        ftype = raw[y * (stride + 1)]
        row = raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)]
        prev = out[(y - 1) * stride : y * stride] if y > 0 else bytes(stride)
        cur = bytearray(stride)
        if ftype == 0:
            cur[:] = row
        elif ftype == 1:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                cur[i] = (row[i] + a) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                cur[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                cur[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (row[i] + pr) & 0xFF
        else:
            raise ValueError(f"Unknown PNG filter {ftype}")
        out[y * stride : (y + 1) * stride] = cur
    return w, h, out


def analyze_cell(rgba: bytearray, sheet_w: int, fx: int, fy: int, fw: int, fh: int) -> dict[str, Any]:
    minx, maxx, miny, maxy = fw, -1, fh, -1
    mask: set[int] = set()
    all_pts: list[tuple[int, int]] = []
    vermilion_pixels = 0
    cell_bytes = bytearray(fw * fh * 4)

    for yy in range(fh):
        row_off = ((fy + yy) * sheet_w + fx) * 4
        dst_off = yy * fw * 4
        row_slice = rgba[row_off : row_off + fw * 4]
        cell_bytes[dst_off : dst_off + fw * 4] = row_slice
        for xx in range(fw):
            o = xx * 4
            a = row_slice[o + 3]
            if a > 20:
                if xx < minx:
                    minx = xx
                if xx > maxx:
                    maxx = xx
                if yy < miny:
                    miny = yy
                if yy > maxy:
                    maxy = yy
                mask.add(yy * fw + xx)
                all_pts.append((yy, xx))
                r, g, b = row_slice[o], row_slice[o + 1], row_slice[o + 2]
                if is_true_vermilion(r, g, b):
                    vermilion_pixels += 1

    if not mask:
        return {
            "empty": True,
            "pixels": 0,
            "mask": mask,
            "bytes": cell_bytes,
            "clipped": [],
            "minx": 0,
            "maxx": 0,
            "miny": 0,
            "maxy": 0,
            "width": 0,
            "height": 0,
            "torso_x": fw * 0.5,
            "foot_y": fh * 0.88,
            "vermilion_pixels": 0,
        }

    clipped = []
    if minx == 0:
        clipped.append("L")
    if maxx == fw - 1:
        clipped.append("R")
    if miny == 0:
        clipped.append("T")
    if maxy == fh - 1:
        clipped.append("B")

    vis_h = max(1, maxy - miny + 1)
    y_lo = miny + int(vis_h * 0.25)
    y_hi = miny + int(vis_h * 0.78)
    torso_xs = [xx for yy, xx in all_pts if y_lo <= yy <= y_hi]
    if not torso_xs:
        torso_xs = [xx for _, xx in all_pts]
    torso_x = float(statistics.median(torso_xs))

    # Foot Y = 98th percentile Y (matches foot baseline cleanly without single-pixel stray noise)
    ys_sorted = sorted(yy for yy, _ in all_pts)
    foot_y = float(ys_sorted[min(len(ys_sorted) - 1, int(len(ys_sorted) * 0.98))])

    return {
        "empty": False,
        "pixels": len(mask),
        "mask": mask,
        "bytes": cell_bytes,
        "clipped": clipped,
        "minx": minx,
        "maxx": maxx,
        "miny": miny,
        "maxy": maxy,
        "width": maxx - minx + 1,
        "height": vis_h,
        "torso_x": round(torso_x, 2),
        "foot_y": round(foot_y, 2),
        "vermilion_pixels": vermilion_pixels,
    }


def mask_iou(m1: set[int], m2: set[int]) -> float:
    if not m1 and not m2:
        return 1.0
    u = len(m1 | m2)
    return len(m1 & m2) / u if u else 0.0


def cell_diff_ratio(b1: bytearray, b2: bytearray, m1: set[int], m2: set[int]) -> float:
    union = m1 | m2
    if not union:
        return 0.0
    changed = 0
    for idx in union:
        o = idx * 4
        if (
            abs(b1[o] - b2[o]) > 8
            or abs(b1[o + 1] - b2[o + 1]) > 8
            or abs(b1[o + 2] - b2[o + 2]) > 8
            or abs(b1[o + 3] - b2[o + 3]) > 8
        ):
            changed += 1
    return changed / len(union)


def parse_tag_name(tname: str) -> tuple[str, str]:
    if "_" not in tname:
        return tname, ""
    i = tname.rfind("_")
    return tname[:i], tname[i + 1 :]


def audit_actor(actor: dict[str, Any]) -> dict[str, Any]:
    key = actor["key"]
    png_path = SPRITES_DIR / actor["file"]
    json_path = SPRITES_DIR / actor["json_file"]
    frame_size = int(actor.get("size", 64))
    expected_dirs = set(actor.get("directions", []))

    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    if not png_path.is_file() or not json_path.is_file():
        return {
            "key": key,
            "status": "FAIL",
            "issues": [{"type": "missing_file", "detail": f"Missing {png_path.name} or {json_path.name}"}],
            "warnings": [],
            "sample_e": {},
        }

    sheet_w, sheet_h, rgba = read_png_rgba(png_path)
    doc = json.loads(json_path.read_text("utf-8"))
    frames = doc.get("frames", [])
    meta = doc.get("meta", {})
    tags = meta.get("frameTags", [])

    anchor = meta.get("anchor", {})
    raw_ax = anchor.get("x")
    raw_ay = anchor.get("y")
    fallback_px = (raw_ax if raw_ax > 1 else raw_ax * frame_size) if raw_ax is not None else frame_size * 0.5
    fallback_py = (raw_ay if raw_ay > 1 else raw_ay * frame_size) if raw_ay is not None else frame_size * 0.88

    cells: list[dict[str, Any]] = []
    total_vermilion = 0
    missing_pivot_count = 0

    for idx, fr in enumerate(frames):
        rect = fr.get("frame", {})
        fx, fy, fw, fh = int(rect["x"]), int(rect["y"]), int(rect["w"]), int(rect["h"])
        if fw != frame_size or fh != frame_size:
            issues.append({
                "type": "frame_size_mismatch",
                "detail": f"frame {idx}: {fw}x{fh} != manifest {frame_size}x{frame_size}",
            })
        if fx + fw > sheet_w or fy + fh > sheet_h:
            issues.append({
                "type": "frame_oob",
                "detail": f"frame {idx}: rect ({fx},{fy},{fw},{fh}) exceeds sheet {sheet_w}x{sheet_h}",
            })
            continue
        cell = analyze_cell(rgba, sheet_w, fx, fy, fw, fh)
        dur = float(fr.get("duration", 0))
        cell["duration"] = dur
        has_piv = "pivot_x" in fr and "pivot_y" in fr
        if not has_piv:
            missing_pivot_count += 1
        cell["pivot_x"] = float(fr.get("pivot_x", fallback_px))
        cell["pivot_y"] = float(fr.get("pivot_y", fallback_py))
        # Rendered positions relative to pivot (0,0)
        cell["rel_torso_x"] = round(cell["torso_x"] - cell["pivot_x"], 2)
        cell["rel_foot_y"] = round(cell["foot_y"] - cell["pivot_y"], 2)
        cell["rel_maxy"] = round(cell["maxy"] - cell["pivot_y"], 2)
        cells.append(cell)
        total_vermilion += cell["vermilion_pixels"]

        if cell["empty"]:
            issues.append({"type": "blank_frame", "detail": f"frame {idx} is blank"})
        if dur <= 0 or dur > 1000:
            issues.append({"type": "invalid_duration", "detail": f"frame {idx} duration={dur}ms"})

    if missing_pivot_count > 0:
        issues.append({
            "type": "missing_per_frame_pivot",
            "detail": f"{missing_pivot_count}/{len(frames)} frames missing explicit per-frame pivot_x/pivot_y stabilization",
        })

    if key not in VERMILION_ALLOWED_ACTORS and total_vermilion > 0:
        issues.append({
            "type": "vermilion_violation",
            "detail": f"Non-boss/non-elite actor has {total_vermilion} vermilion pixels",
        })

    seen_actions: dict[str, set[str]] = {}
    tag_stats: dict[tuple[str, str], dict[str, Any]] = {}

    for tag in tags:
        tname = tag["name"]
        f_from, f_to = int(tag["from"]), int(tag["to"])
        if f_from < 0 or f_to >= len(cells) or f_from > f_to:
            issues.append({"type": "invalid_tag_range", "detail": f"{tname}: [{f_from},{f_to}]"})
            continue

        action, direction = parse_tag_name(tname)
        seen_actions.setdefault(action, set()).add(direction)
        idxs = list(range(f_from, f_to + 1))
        tcells = [cells[i] for i in idxs if not cells[i]["empty"]]
        if not tcells:
            continue

        rel_foots = [c["rel_foot_y"] for c in tcells]
        rel_txs = [c["rel_torso_x"] for c in tcells]
        heights = [c["height"] for c in tcells]
        widths = [c["width"] for c in tcells]
        durs = [c["duration"] for c in tcells]

        rel_foot_span = max(rel_foots) - min(rel_foots)
        rel_tx_span = max(rel_txs) - min(rel_txs)
        med_rel_foot = float(statistics.median(rel_foots))
        med_rel_tx = float(statistics.median(rel_txs))
        med_h = float(statistics.median(heights))
        med_w = float(statistics.median(widths))
        total_dur_ms = round(sum(durs), 1)

        # Adjacent frame diffs & IoU
        adj_diffs = []
        adj_ious = []
        dup_pairs = []
        for a_i, b_i in zip(idxs[:-1], idxs[1:]):
            d = cell_diff_ratio(cells[a_i]["bytes"], cells[b_i]["bytes"], cells[a_i]["mask"], cells[b_i]["mask"])
            iou = mask_iou(cells[a_i]["mask"], cells[b_i]["mask"])
            adj_diffs.append(d)
            adj_ious.append(iou)
            if d < 0.008 and action in DYNAMIC_ACTIONS:
                dup_pairs.append((a_i, b_i, round(d, 4)))

        if dup_pairs:
            if action == "death" and all(b == idxs[-1] for _, b, _ in dup_pairs):
                warnings.append({"type": "death_hold_frame", "detail": f"{tname}: {dup_pairs}"})
            else:
                issues.append({"type": "frozen_adjacent_frames", "detail": f"{tname}: {dup_pairs}"})

        # Single-frame outlier check inside cyclic move/walk
        outlier_frames = []
        if action in ("move", "walk") and len(idxs) >= 4:
            n = len(idxs)
            for i in range(n):
                prev_c = cells[idxs[(i - 1) % n]]
                cur_c = cells[idxs[i]]
                next_c = cells[idxs[(i + 1) % n]]
                iou_p = mask_iou(cur_c["mask"], prev_c["mask"])
                iou_n = mask_iou(cur_c["mask"], next_c["mask"])
                iou_b = mask_iou(prev_c["mask"], next_c["mask"])
                if iou_p < 0.50 and iou_n < 0.50 and iou_b >= max(iou_p, iou_n) + 0.06:
                    outlier_frames.append((idxs[i], round(iou_p, 2), round(iou_n, 2), round(iou_b, 2)))
        if outlier_frames:
            issues.append({"type": "move_outlier_frame", "detail": f"{tname}: {outlier_frames}"})

        # Border clipping check
        clipped_list = [(i, "".join(cells[i]["clipped"])) for i in idxs if cells[i]["clipped"]]
        if clipped_list:
            # Flag T/B clipping as issue; L/R edge touches during wide swings as warning unless idle/move
            is_severe = any("T" in c or "B" in c for _, c in clipped_list) or action in ("idle", "move", "walk")
            target = issues if is_severe else warnings
            target.append({"type": "border_clipping", "detail": f"{tname}: {clipped_list}"})

        # Strict Zero Idle Pixel Drift gate (applies to ALL 15 actors)
        if action == "idle" and len(tcells) >= 2:
            piv_xs = [c["pivot_x"] for c in tcells]
            piv_ys = [c["pivot_y"] for c in tcells]
            piv_x_span = max(piv_xs) - min(piv_xs)
            piv_y_span = max(piv_ys) - min(piv_ys)
            if piv_x_span > 0.01 or piv_y_span > 0.01:
                issues.append({
                    "type": "idle_pivot_jitter",
                    "detail": f"{tname}: idle pivot must be constant across frames (dx={piv_x_span:.2f}px, dy={piv_y_span:.2f}px)",
                })
            if key not in FLOATING_ACTORS:
                maxys = [c["maxy"] for c in tcells]
                maxy_span = max(maxys) - min(maxys)
                if maxy_span > 0:
                    issues.append({
                        "type": "idle_foot_floor_drift",
                        "detail": f"{tname}: grounded idle foot maxy drifted by {maxy_span}px ({maxys})",
                    })
                if rel_tx_span > 1.0:
                    issues.append({
                        "type": "idle_horizontal_wobble",
                        "detail": f"{tname}: idle torso_x-pivot_x wobbled {rel_tx_span:.2f}px (limit 1.0px)",
                    })
                # Verify planted bottom 25% of silhouette stays pixel-locked to frame 0
                c0 = tcells[0]
                fw_c = int(frames[idxs[0]]["frame"]["w"])
                fh_c = int(frames[idxs[0]]["frame"]["h"])
                bot_y_start = c0["maxy"] - max(2, int(c0["height"] * 0.24))
                worst_bot_diff = 0.0
                for ci in tcells[1:]:
                    b0, b1 = c0["bytes"], ci["bytes"]
                    d_cnt = tot_cnt = 0
                    for yy in range(max(0, bot_y_start), fh_c):
                        row_o = yy * fw_c
                        for xx in range(fw_c):
                            o = (row_o + xx) * 4
                            if b0[o + 3] > 20 or b1[o + 3] > 20:
                                tot_cnt += 1
                                if (
                                    abs(b0[o] - b1[o]) > 8
                                    or abs(b0[o + 1] - b1[o + 1]) > 8
                                    or abs(b0[o + 2] - b1[o + 2]) > 8
                                    or abs(b0[o + 3] - b1[o + 3]) > 8
                                ):
                                    d_cnt += 1
                    worst_bot_diff = max(worst_bot_diff, d_cnt / max(1, tot_cnt))
                if worst_bot_diff > 0.015:
                    issues.append({
                        "type": "idle_lower_body_drift",
                        "detail": f"{tname}: grounded lower-body (bottom 24%) pixel drift={worst_bot_diff:.3f} (limit 0.015)",
                    })

        # Rendered foot baseline stability (using actual pivot_y!)
        if action in ("idle", "move", "walk") and key not in FLOATING_ACTORS:
            if rel_foot_span > 3.5:
                issues.append({
                    "type": "rendered_foot_jitter",
                    "detail": f"{tname}: rendered foot_y-pivot_y span={rel_foot_span:.1f}px (med={med_rel_foot:.1f}px)",
                })
            if abs(med_rel_foot) > 4.5:
                issues.append({
                    "type": "pivot_foot_offset",
                    "detail": f"{tname}: median (foot_y - pivot_y)={med_rel_foot:.1f}px",
                })
            if rel_tx_span > 5.0:
                issues.append({
                    "type": "rendered_torso_x_drift",
                    "detail": f"{tname}: rendered torso_x-pivot_x span={rel_tx_span:.1f}px",
                })

        if action == "attack" and key not in FLOATING_ACTORS:
            if rel_foot_span > 5.5:
                warnings.append({
                    "type": "attack_rendered_foot_shift",
                    "detail": f"{tname}: rendered foot_y-pivot_y span={rel_foot_span:.1f}px",
                })

        # Intra-tag height stretch on idle/move
        h_ratio = max(heights) / max(1, min(heights))
        if action in ("idle", "move", "walk") and h_ratio > 1.22:
            issues.append({
                "type": "intra_height_stretch",
                "detail": f"{tname}: height ratio {h_ratio:.2f} ({min(heights)}..{max(heights)}px)",
            })

        tag_stats[(action, direction)] = {
            "count": len(idxs),
            "total_dur_ms": total_dur_ms,
            "durations": durs,
            "med_rel_foot": round(med_rel_foot, 2),
            "rel_foot_span": round(rel_foot_span, 2),
            "med_rel_tx": round(med_rel_tx, 2),
            "rel_tx_span": round(rel_tx_span, 2),
            "med_h": round(med_h, 1),
            "med_w": round(med_w, 1),
            "min_adj_diff": round(min(adj_diffs), 3) if adj_diffs else 0.0,
            "min_adj_iou": round(min(adj_ious), 2) if adj_ious else 1.0,
            "clipped": len(clipped_list),
        }

    # Direction coverage (ignoring intentional legacy aliases "", "down", "side", "up")
    is_four_way = len(expected_dirs) == 4
    for action, dirs in seen_actions.items():
        canonical_dirs = dirs - LEGACY_DIR_ALIASES
        if expected_dirs and canonical_dirs != expected_dirs:
            missing = sorted(expected_dirs - canonical_dirs)
            extra = sorted(canonical_dirs - expected_dirs)
            if missing or extra:
                issues.append({
                    "type": "direction_coverage_mismatch",
                    "detail": f"action={action} missing={missing} extra={extra}",
                })
        if is_four_way and action in ("idle", "move", "attack", "hit", "death"):
            missing_legacy = sorted({"down", "side", "up"} - dirs)
            if missing_legacy:
                issues.append({
                    "type": "missing_godot_dir_alias",
                    "detail": f"4-way action={action} missing Godot alias tags {missing_legacy}",
                })

    # Cross-action rendered anchor & height continuity (idle <-> move <-> attack)
    move_act = "move" if "move" in seen_actions else ("walk" if "walk" in seen_actions else None)
    for d in sorted(expected_dirs):
        idle_s = tag_stats.get(("idle", d))
        move_s = tag_stats.get((move_act, d)) if move_act else None
        atk_s = tag_stats.get(("attack", d))

        if idle_s and move_s:
            fd = abs(move_s["med_rel_foot"] - idle_s["med_rel_foot"])
            txd = abs(move_s["med_rel_tx"] - idle_s["med_rel_tx"])
            hr = move_s["med_h"] / max(1.0, idle_s["med_h"])
            if fd > 3.5 and key not in FLOATING_ACTORS:
                issues.append({
                    "type": "idle_to_move_foot_jump",
                    "detail": f"{d}: rel_foot {idle_s['med_rel_foot']} -> {move_s['med_rel_foot']} ({fd:.1f}px)",
                })
            if txd > 4.5:
                issues.append({
                    "type": "idle_to_move_tx_jump",
                    "detail": f"{d}: rel_torso_x {idle_s['med_rel_tx']} -> {move_s['med_rel_tx']} ({txd:.1f}px)",
                })
            if hr < 0.85 or hr > 1.18:
                issues.append({
                    "type": "idle_to_move_height_shift",
                    "detail": f"{d}: height ratio {hr:.2f} ({idle_s['med_h']} -> {move_s['med_h']})",
                })

        if move_s and atk_s:
            fd = abs(atk_s["med_rel_foot"] - move_s["med_rel_foot"])
            txd = abs(atk_s["med_rel_tx"] - move_s["med_rel_tx"])
            hr = atk_s["med_h"] / max(1.0, move_s["med_h"])
            if fd > 4.5 and key not in FLOATING_ACTORS:
                issues.append({
                    "type": "move_to_attack_foot_jump",
                    "detail": f"{d}: rel_foot {move_s['med_rel_foot']} -> {atk_s['med_rel_foot']} ({fd:.1f}px)",
                })
            if txd > 6.0:
                warnings.append({
                    "type": "move_to_attack_tx_shift",
                    "detail": f"{d}: rel_torso_x {move_s['med_rel_tx']} -> {atk_s['med_rel_tx']} ({txd:.1f}px)",
                })
            if hr < 0.80 or hr > 1.26:
                issues.append({
                    "type": "move_to_attack_height_shift",
                    "detail": f"{d}: height ratio {hr:.2f} ({move_s['med_h']} -> {atk_s['med_h']})",
                })

    status = "FAIL" if issues else ("WARN" if warnings else "PASS")
    return {
        "key": key,
        "name": actor.get("name", key),
        "status": status,
        "frame_size": f"{frame_size}x{frame_size}",
        "total_frames": len(frames),
        "total_tags": len(tags),
        "missing_pivots": missing_pivot_count,
        "vermilion_pixels": total_vermilion,
        "issues": issues,
        "warnings": warnings,
        "sample_e": {
            act: tag_stats[(act, "e")]
            for act in ("idle", "move", "walk", "attack", "hit", "death", "flip")
            if (act, "e") in tag_stats
        },
    }


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text("utf-8"))
    actors = manifest.get("actors", [])
    results = [audit_actor(a) for a in actors]

    total_issues = sum(len(r["issues"]) for r in results)
    total_warnings = sum(len(r["warnings"]) for r in results)

    print("=" * 84)
    print(f"INK NIGHT — 15-ACTOR ACTION FRAME SEQUENCE AUDIT ({len(results)} actors)")
    print("=" * 84)
    for r in results:
        print(
            f"[{r['status']:4s}] {r['key']:16s} | {r['frame_size']:5s} | "
            f"{r['total_frames']:3d}f | {r['total_tags']:2d} tags | "
            f"missPiv={r['missing_pivots']:3d} | verm={r['vermilion_pixels']:5d} | "
            f"issues={len(r['issues']):2d} warn={len(r['warnings']):2d}"
        )
        for act, st in r["sample_e"].items():
            print(
                f"       e/{act:6s}: n={st['count']} dur={st['total_dur_ms']:5.0f}ms "
                f"relFoot={st['med_rel_foot']:+5.1f}(±{st['rel_foot_span']:4.1f}) "
                f"relTx={st['med_rel_tx']:+5.1f}(±{st['rel_tx_span']:4.1f}) "
                f"h={st['med_h']:4.1f} w={st['med_w']:4.1f} "
                f"minDiff={st['min_adj_diff']:.3f} minIoU={st['min_adj_iou']:.2f} clip={st['clipped']}"
            )
        for iss in r["issues"]:
            print(f"   [ISSUE] {iss['type']}: {iss['detail']}")
        for w in r["warnings"][:6]:
            print(f"   [WARN ] {w['type']}: {w['detail']}")
        if len(r["warnings"]) > 6:
            print(f"   [WARN ] ... and {len(r['warnings']) - 6} more warnings")

    print("-" * 84)
    print(f"SUMMARY: {len(results)} actors | {total_issues} issues | {total_warnings} warnings")

    out_path = SPRITES_DIR / "action_sequence_audit.json"
    out_path.write_text(
        json.dumps(
            {
                "actor_count": len(results),
                "total_issues": total_issues,
                "total_warnings": total_warnings,
                "actors": results,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    print(f"Report saved to {out_path.relative_to(ROOT)}")
    return 1 if total_issues > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
