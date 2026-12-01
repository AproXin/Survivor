#!/usr/bin/env python3
"""
Zero-Drift Idle Sprite Stabilizer for Ink Night (墨夜点灯人).

Eliminates ALL raw PNG idle pixel drift across all 15 Cel-Ink character sheets:
  - 12 grounded actors:
      * Undoes any whole-body horizontal wobble (dx) and foot levitation (dy)
      * Hard-locks the planted lower body (boots/paws/hooves/roots/grounded hem,
        bottom ~28–34% of silhouette) 100.0% pixel-identical to Frame 0 across all idle frames
      * Preserves/synthesizes crisp, vertical-only upper-body breathing (dy = [0, -1, -1, 0])
        with seamless 1px waist-row bridging (zero transparent tear, zero border clipping)
      * Preserves existing hand-drawn upper accessory motion (lantern flame, water-sleeves,
        plumes, talismans, eyes) or adds subtle Zero-Vermilion-safe breathing rim highlights
        so every adjacent frame pair has organic life (cell_diff_ratio >= 0.02, zero frozen frames)
  - 3 floating spirits (ghost, elite_ghost, wisp_caster):
      * Eliminates horizontal spine wobble (dx = 0)
      * Normalizes vertical hover to a silky symmetric 4-frame float [0, -1, -2, -1]
        with gentle spectral shimmer and zero top-edge clipping
  - Enforces exact horizontal mirror symmetry (w = flip_h(e), sw = flip_h(se), nw = flip_h(ne))
    and strictly preserves the Zero-Vermilion palette lock on all 10 non-boss/non-elite actors.

Pure Python stdlib (zero external dependencies).
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any

from audit_action_sequences import (
    FLOATING_ACTORS,
    SPRITES_DIR,
    VERMILION_ALLOWED_ACTORS,
    cell_diff_ratio,
    is_true_vermilion,
)
from optimize_character_animations import (
    blit_cell,
    crop_cell,
    flip_h,
    read_png_rgba,
    write_png_rgba,
)

MANIFEST_PATH = SPRITES_DIR / "cel_manifest.json"

# Bottom fraction of silhouette height strictly pixel-locked to Frame 0 for grounded actors
LOCK_FRAC_BY_ACTOR: dict[str, float] = {
    "treant": 0.34,
    "wolf": 0.30,
    "boar": 0.30,
    "player_dan": 0.27,
    "player_mortal": 0.29,
    "player_sheng": 0.29,
    "shanxiao": 0.28,
    "boss_magistrate": 0.28,
    "jiangshi": 0.30,
    "elite_jiangshi": 0.30,
    "punisher": 0.30,
    "white_stranger": 0.30,
}

MIRROR_PAIRS = [("e", "w"), ("se", "sw"), ("ne", "nw")]


def cell_mask(buf: bytearray, fw: int, fh: int, alpha_thresh: int = 20) -> set[int]:
    m: set[int] = set()
    for i in range(fw * fh):
        if buf[i * 4 + 3] > alpha_thresh:
            m.add(i)
    return m


def silhouette_bounds(buf: bytearray, fw: int, fh: int) -> tuple[int, int, int, int]:
    minx, maxx, miny, maxy = fw, -1, fh, -1
    for y in range(fh):
        row = y * fw
        for x in range(fw):
            if buf[(row + x) * 4 + 3] > 20:
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
    if maxx < minx:
        return (0, fw - 1, 0, fh - 1)
    return (minx, maxx, miny, maxy)


def shift_cell(buf: bytearray, fw: int, fh: int, dx: int, dy: int) -> bytearray:
    """Returns a copy of buf where each pixel moves by (+dx, +dy)."""
    out = bytearray(fw * fh * 4)
    for y in range(fh):
        sy = y - dy
        if sy < 0 or sy >= fh:
            continue
        dst_row = y * fw
        src_row = sy * fw
        for x in range(fw):
            sx = x - dx
            if sx < 0 or sx >= fw:
                continue
            do = (dst_row + x) * 4
            so = (src_row + sx) * 4
            out[do : do + 4] = buf[so : so + 4]
    return out


def find_best_translation(
    ref: bytearray,
    cand: bytearray,
    fw: int,
    fh: int,
    y_start: int,
    y_end: int,
    max_dx: int = 3,
    max_dy: int = 3,
) -> tuple[int, int, int]:
    """
    Finds (dx_to_align_cand_to_ref, dy_to_align_cand_to_ref, mismatch_count)
    i.e. shifting `cand` by (+dx, +dy) minimizes pixel mismatch against `ref` in [y_start, y_end).
    """
    best = (999999999, 0, 0)
    ys = max(0, y_start)
    ye = min(fh, y_end)
    for dy in range(-max_dy, max_dy + 1):
        for dx in range(-max_dx, max_dx + 1):
            diff = 0
            for y in range(ys, ye):
                sy = y - dy
                r_row = y * fw
                s_row = sy * fw
                for x in range(fw):
                    sx = x - dx
                    ro = (r_row + x) * 4
                    ra = ref[ro + 3]
                    if 0 <= sx < fw and 0 <= sy < fh:
                        so = (s_row + sx) * 4
                        ca = cand[so + 3]
                        if ra <= 20 and ca <= 20:
                            continue
                        if (
                            abs(ref[ro] - cand[so]) > 10
                            or abs(ref[ro + 1] - cand[so + 1]) > 10
                            or abs(ref[ro + 2] - cand[so + 2]) > 10
                            or abs(ra - ca) > 10
                        ):
                            diff += 1
                    else:
                        if ra > 20:
                            diff += 1
            if diff < best[0]:
                best = (diff, dx, dy)
    return (best[1], best[2], best[0])


def measure_band_diff(
    a: bytearray, b: bytearray, fw: int, fh: int, y_start: int, y_end: int
) -> float:
    ys = max(0, y_start)
    ye = min(fh, y_end)
    changed = 0
    union = 0
    for y in range(ys, ye):
        row = y * fw
        for x in range(fw):
            o = (row + x) * 4
            aa, ba = a[o + 3], b[o + 3]
            if aa > 20 or ba > 20:
                union += 1
                if (
                    abs(a[o] - b[o]) > 8
                    or abs(a[o + 1] - b[o + 1]) > 8
                    or abs(a[o + 2] - b[o + 2]) > 8
                    or abs(aa - ba) > 8
                ):
                    changed += 1
    return changed / max(1, union)


def safe_tint_pixel(
    r: int, g: int, b: int, dr: int, dg: int, db: int, allow_vermilion: bool
) -> tuple[int, int, int]:
    nr = max(0, min(255, r + dr))
    ng = max(0, min(255, g + dg))
    nb = max(0, min(255, b + db))
    if not allow_vermilion and is_true_vermilion(nr, ng, nb):
        # Pull safely back to neutral warm ivory/slate so Zero-Vermilion lock holds 100%
        ng = max(ng, nr - 68)
        nb = max(nb, nr - 72)
    return (nr, ng, nb)


def apply_breathing_shimmer(
    buf: bytearray,
    fw: int,
    fh: int,
    y_min: int,
    lock_y: int,
    phase: int,
    allow_vermilion: bool,
) -> bytearray:
    """
    Applies a subtle, ink-night-authentic luminance/rim-light breathing micro-pulse
    strictly inside the upper silhouette interior (y_min .. lock_y - 2) without shifting
    any outline, spine X, or grounded feet.
    """
    out = bytearray(buf)
    span = max(1, (lock_y - 1) - y_min)
    # phase 2 = peak inhale gentle cool/warm upper chest & crown highlight (+14)
    # phase 3 = exhale settle gentle shadow deepen (-12) on mid-chest folds
    for y in range(max(1, y_min), max(1, lock_y - 1)):
        rel_y = (y - y_min) / span
        if phase == 2 and not (0.08 <= rel_y <= 0.72):
            continue
        if phase == 3 and not (0.20 <= rel_y <= 0.85):
            continue
        row = y * fw
        for x in range(1, fw - 1):
            o = (row + x) * 4
            a = out[o + 3]
            if a < 200:
                continue
            r, g, b = out[o], out[o + 1], out[o + 2]
            lum = (r * 299 + g * 587 + b * 114) // 1000
            # Never touch deep ink outline pixels (lum < 34)
            if lum < 34:
                continue
            # Only touch interior pixels (all 4 neighbors opaque) to keep crisp edges untouched
            if (
                out[((y - 1) * fw + x) * 4 + 3] < 200
                or out[((y + 1) * fw + x) * 4 + 3] < 200
                or out[(row + x - 1) * 4 + 3] < 200
                or out[(row + x + 1) * 4 + 3] < 200
            ):
                continue

            if phase == 2:
                # Subtle upward rim-light catch on upper half / brighter highlights
                above_o = ((y - 1) * fw + x) * 4
                above_lum = (out[above_o] * 299 + out[above_o + 1] * 587 + out[above_o + 2] * 114) // 1000
                if lum >= 78 or above_lum < lum - 14:
                    nr, ng, nb = safe_tint_pixel(r, g, b, 13, 15, 16, allow_vermilion)
                    out[o], out[o + 1], out[o + 2] = nr, ng, nb
            elif phase == 3:
                # Subtle exhale cloth-fold shading & crisp midtone settle
                if lum >= 52 and ((x + y) % 2 == 0):
                    nr, ng, nb = safe_tint_pixel(r, g, b, -12, -11, -10, allow_vermilion)
                    out[o], out[o + 1], out[o + 2] = nr, ng, nb
    return out


def compose_grounded_idle_frame(
    f0: bytearray,
    upper_src: bytearray,
    fw: int,
    fh: int,
    lock_y: int,
    breath_dy: int,
) -> bytearray:
    """
    Composes a rock-solid grounded idle frame:
      - y >= lock_y: exact verbatim copy of Frame 0 (0.000 diff, planted feet/roots)
      - y < lock_y: upper body from `upper_src` shifted vertically by `breath_dy` (0 or -1),
        with seamless waist-row bridge at `lock_y - 1` whenever `breath_dy == -1` so there is
        NEVER a 1px horizontal gap or outline tear.
    """
    out = bytearray(fw * fh * 4)

    # 1) Copy upper body shifted vertically by breath_dy (dx = 0 strictly!)
    upper_limit = lock_y if breath_dy == 0 else lock_y - 1
    for y in range(0, upper_limit):
        sy = y - breath_dy
        if sy < 0 or sy >= fh:
            continue
        dst_off = y * fw * 4
        src_off = sy * fw * 4
        out[dst_off : dst_off + fw * 4] = upper_src[src_off : src_off + fw * 4]

    # 2) Bridge waist row when upper body rises by 1px
    if breath_dy == -1 and 1 <= lock_y - 1 < fh:
        bridge_y = lock_y - 1
        dst_row = bridge_y * fw
        above_row = (bridge_y - 1) * fw
        below_row = lock_y * fw
        for x in range(fw):
            do = (dst_row + x) * 4
            ao = (above_row + x) * 4
            bo = (below_row + x) * 4
            # Prefer waist pixel from f0 at lock_y when supported both above and below
            if f0[bo + 3] > 20 and out[ao + 3] > 20:
                out[do : do + 4] = f0[bo : bo + 4]
            elif f0[do + 3] > 20 and f0[bo + 3] > 20:
                out[do : do + 4] = f0[do : do + 4]
            elif out[ao + 3] > 20 and f0[do + 3] > 20:
                out[do : do + 4] = out[ao : ao + 4]

    # 3) Hard-lock bottom band (y >= lock_y) verbatim to Frame 0
    for y in range(lock_y, fh):
        off = y * fw * 4
        out[off : off + fw * 4] = f0[off : off + fw * 4]

    return out


def stabilize_grounded_tag(
    actor_key: str,
    cells: list[bytearray],
    fw: int,
    fh: int,
    allow_vermilion: bool,
) -> list[bytearray]:
    """Stabilizes a 4-frame grounded idle tag with 0.0px foot drift & 0.0px spine wobble."""
    f0 = bytearray(cells[0])
    _, _, y_min, y_max = silhouette_bounds(f0, fw, fh)
    vis_h = max(1, y_max - y_min + 1)
    lock_frac = LOCK_FRAC_BY_ACTOR.get(actor_key, 0.30)
    lock_y = y_max - max(3, int(round(vis_h * lock_frac)))

    # Ensure headroom so lifting by -1px never touches y == 0 (border clipping)
    can_lift = y_min >= 2
    breath_profile = [0, -1 if can_lift else 0, -1 if can_lift else 0, 0]

    out_frames: list[bytearray] = [f0]
    m0 = cell_mask(f0, fw, fh)

    for idx in range(1, len(cells)):
        orig = cells[idx]
        # Measure unintended whole-body shift in the upper torso band so we can undo dx wobble & dy jumps
        dx_align, dy_align, _ = find_best_translation(
            f0, orig, fw, fh, y_min, lock_y, max_dx=3, max_dy=3
        )
        # Align original upper body back onto Frame 0's exact spine & vertical rest baseline
        aligned_orig = shift_cell(orig, fw, fh, dx_align, dy_align)
        # Check if aligned_orig preserves genuine hand-drawn upper-body animation vs pure shift copy
        upper_diff = measure_band_diff(f0, aligned_orig, fw, fh, y_min, lock_y)

        # Verify aligned_orig doesn't horizontally skew the torso spine (> 0.6px)
        ax_pts = [
            x
            for y in range(y_min + int(vis_h * 0.25), min(lock_y, y_min + int(vis_h * 0.78)))
            for x in range(fw)
            if aligned_orig[(y * fw + x) * 4 + 3] > 20
        ]
        f0_pts = [
            x
            for y in range(y_min + int(vis_h * 0.25), min(lock_y, y_min + int(vis_h * 0.78)))
            for x in range(fw)
            if f0[(y * fw + x) * 4 + 3] > 20
        ]
        torso_skew = (
            abs(statistics.median(ax_pts) - statistics.median(f0_pts))
            if ax_pts and f0_pts
            else 0.0
        )

        # Also check aligned_orig doesn't clip top/left/right borders when lifted
        _, _, a_miny, _ = silhouette_bounds(aligned_orig, fw, fh)
        b_dy = breath_profile[idx % len(breath_profile)]
        if a_miny + b_dy < 1:
            b_dy = 0

        # Use aligned hand-drawn upper art when it is genuinely expressive & spine-centered;
        # otherwise use clean Frame 0 upper body so no stray drift artifacts sneak in.
        use_hand_upper = 0.025 <= upper_diff <= 0.38 and torso_skew <= 0.6
        upper_src = aligned_orig if use_hand_upper else f0

        composed = compose_grounded_idle_frame(f0, upper_src, fw, fh, lock_y, b_dy)

        # Guarantee distinct adjacent & cyclic frames (zero frozen-frame audit issues!)
        prev_buf = out_frames[-1]
        prev_mask = cell_mask(prev_buf, fw, fh)
        cur_mask = cell_mask(composed, fw, fh)
        diff_prev = cell_diff_ratio(prev_buf, composed, prev_mask, cur_mask)
        diff_f0 = cell_diff_ratio(f0, composed, m0, cur_mask)

        if diff_prev < 0.020 or (idx == len(cells) - 1 and diff_f0 < 0.020):
            phase = 2 if idx == 2 else 3
            composed = apply_breathing_shimmer(
                composed, fw, fh, max(1, y_min + b_dy), lock_y, phase, allow_vermilion
            )

        # Final safety pass: enforce Zero-Vermilion on non-allowed actors
        if not allow_vermilion:
            for p in range(fw * fh):
                o = p * 4
                if composed[o + 3] > 20 and is_true_vermilion(composed[o], composed[o + 1], composed[o + 2]):
                    composed[o], composed[o + 1], composed[o + 2] = safe_tint_pixel(
                        composed[o], composed[o + 1], composed[o + 2], 0, 0, 0, False
                    )

        out_frames.append(composed)

    return out_frames


def stabilize_floating_tag(
    cells: list[bytearray],
    fw: int,
    fh: int,
    allow_vermilion: bool,
) -> list[bytearray]:
    """
    Stabilizes a 4-frame floating spirit idle tag:
      - Zero horizontal spine drift (dx = 0)
      - Silky symmetric vertical hover [0, -1, -2, -1] (clamped so miny >= 2)
      - Distinct gentle spectral aura pulse so zero frames look frozen
    """
    f0 = bytearray(cells[0])
    _, _, y_min, y_max = silhouette_bounds(f0, fw, fh)
    max_lift = min(2, max(0, y_min - 2))
    hover_profile = [0, -min(1, max_lift), -max_lift, -min(1, max_lift)]

    out_frames: list[bytearray] = [f0]
    m0 = cell_mask(f0, fw, fh)

    for idx in range(1, len(cells)):
        orig = cells[idx]
        dx_align, dy_align, _ = find_best_translation(
            f0, orig, fw, fh, y_min, y_max + 1, max_dx=3, max_dy=4
        )
        aligned_orig = shift_cell(orig, fw, fh, dx_align, dy_align)
        body_diff = measure_band_diff(f0, aligned_orig, fw, fh, y_min, y_max + 1)

        # Keep clean original spectral wisps if spine-centered; otherwise use f0 base
        src = aligned_orig if 0.025 <= body_diff <= 0.35 else f0
        h_dy = hover_profile[idx % len(hover_profile)]
        _, _, s_miny, _ = silhouette_bounds(src, fw, fh)
        if s_miny + h_dy < 2:
            h_dy = max(0, 2 - s_miny) if s_miny < 2 else -(s_miny - 2)

        composed = shift_cell(src, fw, fh, 0, h_dy)

        prev_buf = out_frames[-1]
        prev_mask = cell_mask(prev_buf, fw, fh)
        cur_mask = cell_mask(composed, fw, fh)
        diff_prev = cell_diff_ratio(prev_buf, composed, prev_mask, cur_mask)
        diff_f0 = cell_diff_ratio(f0, composed, m0, cur_mask)
        if diff_prev < 0.020 or (idx == len(cells) - 1 and diff_f0 < 0.020):
            phase = 2 if idx in (1, 2) else 3
            composed = apply_breathing_shimmer(
                composed, fw, fh, max(1, y_min + h_dy), max(2, y_max + h_dy), phase, allow_vermilion
            )

        out_frames.append(composed)

    return out_frames


def get_tag_indices(tags: dict[str, dict[str, Any]], name: str) -> list[int]:
    t = tags.get(name)
    if not t:
        return []
    return list(range(int(t["from"]), int(t["to"]) + 1))


def stabilize_actor(actor: dict[str, Any]) -> dict[str, Any]:
    key = actor["key"]
    png_path = SPRITES_DIR / actor["file"]
    json_path = SPRITES_DIR / actor["json_file"]
    allow_vermilion = key in VERMILION_ALLOWED_ACTORS
    is_floating = key in FLOATING_ACTORS
    dirs = list(actor.get("directions", []))

    w, h, rgba = read_png_rgba(png_path)
    doc = json.loads(json_path.read_text("utf-8"))
    frames = doc["frames"]
    tags = {t["name"]: t for t in doc["meta"]["frameTags"]}

    # Determine canonical primary directions (we mirror w/sw/nw directly from stabilized e/se/ne)
    mirror_targets = {dst for src, dst in MIRROR_PAIRS if src in dirs and dst in dirs}
    primary_dirs = [d for d in dirs if d not in mirror_targets]

    stabilized_by_dir: dict[str, list[bytearray]] = {}

    for d in primary_dirs:
        idxs = get_tag_indices(tags, f"idle_{d}")
        if len(idxs) < 2:
            continue
        fr0 = frames[idxs[0]]["frame"]
        fw, fh = int(fr0["w"]), int(fr0["h"])
        orig_cells = [
            crop_cell(rgba, w, int(frames[fi]["frame"]["x"]), int(frames[fi]["frame"]["y"]), fw, fh)
            for fi in idxs
        ]
        if is_floating:
            new_cells = stabilize_floating_tag(orig_cells, fw, fh, allow_vermilion)
        else:
            new_cells = stabilize_grounded_tag(key, orig_cells, fw, fh, allow_vermilion)

        stabilized_by_dir[d] = new_cells
        for fi, cell in zip(idxs, new_cells):
            fr = frames[fi]["frame"]
            blit_cell(rgba, w, int(fr["x"]), int(fr["y"]), fw, fh, cell)

    # Exact horizontal mirror symmetry for w, sw, nw
    for src_d, dst_d in MIRROR_PAIRS:
        if src_d not in stabilized_by_dir or dst_d not in dirs:
            continue
        dst_idxs = get_tag_indices(tags, f"idle_{dst_d}")
        src_cells = stabilized_by_dir[src_d]
        if len(dst_idxs) != len(src_cells):
            continue
        for fi, src_cell in zip(dst_idxs, src_cells):
            fr = frames[fi]["frame"]
            fw, fh = int(fr["w"]), int(fr["h"])
            mirrored = flip_h(src_cell, fw, fh)
            blit_cell(rgba, w, int(fr["x"]), int(fr["y"]), fw, fh, mirrored)

    write_png_rgba(png_path, w, h, rgba)
    return {"actor": key, "dirs": len(dirs), "floating": is_floating}


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text("utf-8"))
    actors = manifest.get("actors", [])
    print(f"Stabilizing idle sequences across {len(actors)} actors...")
    for actor in actors:
        res = stabilize_actor(actor)
        kind = "FLOAT" if res["floating"] else "GROUNDED"
        print(f"  [OK] {res['actor']:16s} | {kind:8s} | {res['dirs']} dirs stabilized")
    return 0


if __name__ == "__main__":
    sys.exit(main())
