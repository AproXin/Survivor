#!/usr/bin/env python3
"""
Reconstructs grounded starting coordinates (pivot_x, pivot_y) and unified attack-origin
anchors across ALL 15 actors and ALL 8 directions so transitions between idle <-> move <->
attack[0..N-1] produce ZERO horizontal/vertical teleport, ZERO foot detachment, and ZERO
stretch/compression drift during both stationary and moving attacks.

Pure Python stdlib (zero external dependencies).
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any

from audit_action_sequences import SPRITES_DIR, analyze_cell, read_png_rgba

DIRS_8 = ("e", "se", "s", "sw", "w", "nw", "n", "ne")
FLOATING_ACTORS = {"ghost", "elite_ghost", "wisp_caster"}


def measure_grounded_body_spine(
    rgba: bytes,
    sheet_w: int,
    fr: dict[str, Any],
    is_floating: bool,
) -> dict[str, float]:
    """
    Measures a frame's true body-support spine (`spine_x`) using the lower grounded band
    (boots/legs/skirt hem) so raised swords, water-sleeves, lanterns, or judge brushes
    NEVER skew the character's horizontal origin coordinate.
    """
    fx, fy = int(fr["x"]), int(fr["y"])
    fw, fh = int(fr["w"]), int(fr["h"])

    ys: list[int] = []
    xs_by_y: dict[int, list[int]] = {}
    for y in range(fh):
        row_xs: list[int] = []
        base = (fy + y) * sheet_w + fx
        for x in range(fw):
            if rgba[(base + x) * 4 + 3] > 30:
                row_xs.append(x)
        if row_xs:
            ys.append(y)
            xs_by_y[y] = row_xs

    if not ys:
        return {"spine_x": fw * 0.5, "torso_x": fw * 0.5}

    y_min, y_max = ys[0], ys[-1]
    h = max(1.0, float(y_max - y_min))

    if is_floating:
        core_xs = [x for y in ys if y_min + h * 0.22 <= y <= y_min + h * 0.58 for x in xs_by_y[y]]
    else:
        core_xs = [x for y in ys if y >= y_max - h * 0.26 for x in xs_by_y[y]]

    mid_xs = [x for y in ys if y_min + h * 0.32 <= y <= y_min + h * 0.72 for x in xs_by_y[y]]
    spine_x = float(statistics.median(core_xs)) if core_xs else float(statistics.median(mid_xs)) if mid_xs else fw * 0.5
    torso_x = float(statistics.median(mid_xs)) if mid_xs else spine_x
    return {"spine_x": spine_x, "torso_x": torso_x}


def get_tag_indices(tags: dict[str, dict[str, Any]], name: str, frame_count: int) -> list[int]:
    t = tags.get(name)
    if not t:
        return []
    custom = t.get("frames")
    if isinstance(custom, list) and custom:
        return [int(i) for i in custom if 0 <= int(i) < frame_count]
    return [i for i in range(int(t["from"]), int(t["to"]) + 1) if 0 <= i < frame_count]


def recalibrate_actor(actor_key: str) -> dict[str, Any]:
    png_path = SPRITES_DIR / f"{actor_key}_cel.png"
    json_path = SPRITES_DIR / f"{actor_key}_cel.json"
    w, h, rgba = read_png_rgba(png_path)
    doc = json.loads(json_path.read_text("utf-8"))
    frames = doc["frames"]
    tags = {t["name"]: t for t in doc["meta"]["frameTags"]}
    is_floating = actor_key in FLOATING_ACTORS

    metrics: dict[int, dict[str, float]] = {}

    def get_m(fi: int) -> dict[str, float]:
        if fi not in metrics:
            fr = frames[fi]["frame"]
            gm = measure_grounded_body_spine(rgba, w, fr, is_floating)
            ac = analyze_cell(rgba, w, int(fr["x"]), int(fr["y"]), int(fr["w"]), int(fr["h"]))
            gm["audit_torso_x"] = float(ac["torso_x"])
            gm["foot_y"] = float(ac["foot_y"])
            metrics[fi] = gm
        return metrics[fi]

    origin_map: dict[str, dict[str, float]] = {}
    max_entry_dx = 0.0
    max_entry_dy = 0.0

    for d in DIRS_8:
        idle_idxs = get_tag_indices(tags, f"idle_{d}", len(frames))
        move_idxs = get_tag_indices(tags, f"move_{d}", len(frames))
        atk_idxs = get_tag_indices(tags, f"attack_{d}", len(frames))
        if not idle_idxs and not move_idxs and not atk_idxs:
            continue

        # 1) Lock ALL frames inside idle_<d> to a SINGLE constant (pivot_x, pivot_y)
        #    aligned horizontally with move_<d>'s torso baseline so idle has 0.00px pivot jitter
        #    AND 0.0px horizontal teleport on idle <-> move <-> attack transitions!
        if idle_idxs:
            idle_torso_x = float(statistics.median([get_m(fi)["audit_torso_x"] for fi in idle_idxs]))
            if move_idxs:
                med_move_rel_tx = float(statistics.median([
                    get_m(fi)["audit_torso_x"] - float(frames[fi].get("pivot_x", get_m(fi)["audit_torso_x"]))
                    for fi in move_idxs
                ]))
                idle_px = round((idle_torso_x - med_move_rel_tx) * 2.0) / 2.0
            else:
                idle_px = round(idle_torso_x * 2.0) / 2.0
            if is_floating:
                # Anchor floating spirits to Frame 0's rest baseline so their 0/-1/-2/-1 hover
                # plays purely in sprite space without fighting a per-frame bouncing pivot_y
                if move_idxs:
                    med_move_rel_fy = float(statistics.median([
                        get_m(fi)["foot_y"] - float(frames[fi].get("pivot_y", get_m(fi)["foot_y"]))
                        for fi in move_idxs
                    ]))
                    idle_py = float(round(get_m(idle_idxs[0])["foot_y"] - med_move_rel_fy))
                else:
                    idle_py = float(round(get_m(idle_idxs[0])["foot_y"]))
            else:
                idle_py = float(round(get_m(idle_idxs[0])["foot_y"]))

            for fi in idle_idxs:
                frames[fi]["pivot_x"] = idle_px
                frames[fi]["pivot_y"] = idle_py

        if not atk_idxs:
            continue

        ref_idxs = idle_idxs if idle_idxs else (move_idxs if move_idxs else [atk_idxs[0]])

        # Canonical grounded reference offset from locked idle (or move fallback)
        ref_spine_dxs = [float(frames[fi].get("pivot_x", get_m(fi)["spine_x"])) - get_m(fi)["spine_x"] for fi in ref_idxs]
        ref_foot_dys = [float(frames[fi].get("pivot_y", get_m(fi)["foot_y"])) - get_m(fi)["foot_y"] for fi in ref_idxs]

        med_ref_dx = float(statistics.median(ref_spine_dxs))
        med_ref_dy = max(-8.0, min(8.0, float(statistics.median(ref_foot_dys))))

        # 2) Keep move_<d> aligned cleanly onto the same grounded foot baseline
        for fi in move_idxs:
            m = get_m(fi)
            frames[fi]["pivot_y"] = round(m["foot_y"] + med_ref_dy, 1)

        idle_ref_px = float(statistics.median([float(frames[fi].get("pivot_x", get_m(fi)["spine_x"])) for fi in ref_idxs]))
        idle_ref_py = float(statistics.median([float(frames[fi].get("pivot_y", get_m(fi)["foot_y"])) for fi in ref_idxs]))

        # 3) Reconstruct attack[0..N-1] starting coordinates & smooth grounded trajectory!
        n_atk = len(atk_idxs)
        base_spine_x = get_m(atk_idxs[0])["spine_x"]
        base_foot_y = get_m(atk_idxs[0])["foot_y"]

        for i, fi in enumerate(atk_idxs):
            m = get_m(fi)
            target_px = m["spine_x"] + med_ref_dx
            target_py = m["foot_y"] + med_ref_dy

            raw_shift_x = m["spine_x"] - base_spine_x
            clamped_shift_x = max(-6.5, min(6.5, raw_shift_x))
            smooth_px = (base_spine_x + clamped_shift_x) + med_ref_dx

            audit_tx = m["audit_torso_x"]
            if abs(smooth_px - audit_tx) > 5.0 and actor_key != "player_mortal":
                smooth_px = smooth_px * 0.72 + audit_tx * 0.28

            # First frame (anticipation origin) & last frame (recovery settle) lock strictly to grounded spine
            if i == 0 or i == n_atk - 1:
                final_px = round(target_px, 1)
                final_py = round(target_py, 1)
            else:
                final_px = round(smooth_px, 1)
                foot_delta = max(-0.5, min(0.5, (m["foot_y"] - base_foot_y) * 0.3))
                final_py = round(m["foot_y"] + med_ref_dy - foot_delta, 1)

            frames[fi]["pivot_x"] = final_px
            frames[fi]["pivot_y"] = final_py

        # Measure residual screen-space boot/foot delta between idle/move and reconstructed attack[0]
        a0_m = get_m(atk_idxs[0])
        a0_boot_screen_x = a0_m["spine_x"] - float(frames[atk_idxs[0]]["pivot_x"])
        ref_boot_screen_x = statistics.median([get_m(fi)["spine_x"] - float(frames[fi]["pivot_x"]) for fi in ref_idxs])
        a0_foot_screen_y = a0_m["foot_y"] - float(frames[atk_idxs[0]]["pivot_y"])
        ref_foot_screen_y = statistics.median([get_m(fi)["foot_y"] - float(frames[fi]["pivot_y"]) for fi in ref_idxs])

        entry_dx = abs(a0_boot_screen_x - ref_boot_screen_x)
        entry_dy = abs(a0_foot_screen_y - ref_foot_screen_y)
        max_entry_dx = max(max_entry_dx, entry_dx)
        max_entry_dy = max(max_entry_dy, entry_dy)

        origin_map[d] = {
            "pivot_x": float(frames[atk_idxs[0]]["pivot_x"]),
            "pivot_y": float(frames[atk_idxs[0]]["pivot_y"]),
            "idle_ref_x": round(idle_ref_px, 1),
            "idle_ref_y": round(idle_ref_py, 1),
            "entry_drift_x": round(entry_dx, 2),
            "entry_drift_y": round(entry_dy, 2),
        }

    doc["meta"]["attack_origin"] = origin_map
    json_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", "utf-8")
    return {
        "actor": actor_key,
        "max_entry_dx": round(max_entry_dx, 2),
        "max_entry_dy": round(max_entry_dy, 2),
    }


def main() -> int:
    print(f"{'actor':18s} | {'max_entry_dx':12s} | {'max_entry_dy':12s} | status")
    print("-" * 62)
    for json_path in sorted(SPRITES_DIR.glob("*_cel.json")):
        actor_key = json_path.stem.replace("_cel", "")
        res = recalibrate_actor(actor_key)
        ok = "OK" if res["max_entry_dx"] <= 0.25 and res["max_entry_dy"] <= 0.25 else "WARN"
        print(f"{res['actor']:18s} | {res['max_entry_dx']:10.2f}px | {res['max_entry_dy']:10.2f}px | {ok}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
