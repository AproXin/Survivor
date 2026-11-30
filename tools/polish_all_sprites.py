#!/usr/bin/env python3
"""
Batch Studio-Grade Cel-Ink Sprite Refinement for Ink Night Lamp Bearer (墨夜点灯人).

Reads strictly from immutable backups in `.playwright-cli/orig_audit_backup/` and refines:
  1. boss_magistrate : Unifies E/W identity to canonical bearded wide-hat magistrate holding giant vermilion brush;
                       removes beardless front-facing doll, removes foot ovals, exact E<->W mirror.
  2. player_dan      : Clean connected water-sleeve attacks without foot ovals or border clipping;
                       fixes E<->W / SE<->SW / NE<->NW attack mirror bug (0px mismatch).
  3. player_mortal   : Preserves approved unified long-robe pixel art; normalizes integer frameTag indices.
  4. jiangshi        : Strips baked grey ground-shadow pancake from all 76 frames; rebuilds clean stiff-hop
                       attacks without white sticks or foot ovals; exact E<->W mirror; Zero-Vermilion.
  5. enemy_wolf      : Fixes move_s frames 2-3 blob collapse, strips stray idle white dots, clean pounce attacks,
                       exact E<->W mirror; Zero-Vermilion.
  6. enemy_boar      : Strips stray idle white dots, clean lowered-tusk charge attacks without checkerboard halos,
                       exact E<->W mirror; Zero-Vermilion.
  7. enemy_treant    : Fixes 45%-squash & 26px clipping in attacks, strips foot oval, enhances root-step walk sway,
                       exact E<->W mirror; Zero-Vermilion.
  8. enemy_shanxiao  : Fixes move_s frame 2 narrow squeeze, clean roaring-leap-slam attacks (red eye gleam only,
                       zero forehead star / foot pentagram / right-edge clipping), exact E<->W mirror.
  9. ghost           : Clean surging wail attacks without baked hollow white belly circle, exact E<->W mirror;
                       Zero-Vermilion.
 10. cel_manifest    : Fixes jiangshi.allow_vermilion=false and updates accurate measured effective_height_px.
"""
import json
import math
import os
import sys
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from optimize_character_animations import (
    read_png_rgba,
    write_png_rgba,
    crop_cell,
    flip_h,
    get_bbox,
    set_px,
    draw_disc,
    clean_speckles,
    add_step_dust,
)


def paste_cell(dst_rgba, sw, fx, fy, cw, ch, cell):
    for y in range(ch):
        src_off = y * cw * 4
        dst_off = ((fy + y) * sw + fx) * 4
        dst_rgba[dst_off : dst_off + cw * 4] = cell[src_off : src_off + cw * 4]

BACKUP_DIR = ".playwright-cli/orig_audit_backup"
OUT_DIR = "assets/sprites"
BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)
INK_DARK = (10, 14, 20, 255)


def clear_px(buf, w, h, x, y):
    ix, iy = int(x), int(y)
    if 0 <= ix < w and 0 <= iy < h:
        o = (iy * w + ix) * 4
        buf[o] = buf[o + 1] = buf[o + 2] = buf[o + 3] = 0


def composite_layer(dst, src, w, h):
    for i in range(0, w * h * 4, 4):
        sa = src[i + 3]
        if sa <= 4:
            continue
        if sa >= 245 or dst[i + 3] <= 4:
            dst[i : i + 4] = src[i : i + 4]
        else:
            a = sa / 255.0
            inv = 1.0 - a
            dst[i] = int(src[i] * a + dst[i] * inv)
            dst[i + 1] = int(src[i + 1] * a + dst[i + 1] * inv)
            dst[i + 2] = int(src[i + 2] * a + dst[i + 2] * inv)
            dst[i + 3] = min(255, int(sa + dst[i + 3] * inv))


def add_1px_outline(layer, w, h, outline_col=INK_DARK):
    out = bytearray(layer)
    for y in range(h):
        for x in range(w):
            o = (y * w + x) * 4
            if layer[o + 3] > 24:
                continue
            touch = False
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + ox, y + oy
                if 0 <= nx < w and 0 <= ny < h and layer[(ny * w + nx) * 4 + 3] > 60:
                    touch = True
                    break
            if touch:
                out[o : o + 4] = bytes(outline_col)
    return out


def warp_sprite(src, w, h, dx=0.0, dy=0.0, sx=1.0, sy=1.0, shear_x=0.0, anchor_x=None, anchor_y=None):
    """Crisp nearest-neighbor affine transform anchored at foot center so sprites never blur or drift."""
    minx, miny, maxx, maxy, cx, cy = get_bbox(src, w, h)
    if maxy <= miny:
        return bytearray(src)
    ax = float(cx if anchor_x is None else anchor_x)
    ay = float(maxy if anchor_y is None else anchor_y)
    out = bytearray(w * h * 4)
    inv_sx = 1.0 / max(0.25, sx)
    inv_sy = 1.0 / max(0.25, sy)
    for ny in range(h):
        rel_y = (ny - (ay + dy)) * inv_sy
        sy_f = ay + rel_y
        isy = int(round(sy_f))
        if not (0 <= isy < h):
            continue
        # shear_x leans top of sprite forward/backward around feet (rel_y < 0 above feet)
        sh = shear_x * (-rel_y / max(12.0, ay - miny))
        for nx in range(w):
            rel_x = (nx - (ax + dx) - sh) * inv_sx
            isx = int(round(ax + rel_x))
            if 0 <= isx < w:
                so = (isy * w + isx) * 4
                if src[so + 3] > 20:
                    do = (ny * w + nx) * 4
                    out[do : do + 4] = src[so : so + 4]
    return out


def clamp_sprite_inside_margin(buf, w, h, margin=2):
    """If a sprite touches the extreme border, shift minimally inward so edge clipping is 0."""
    minx, miny, maxx, maxy, _, _ = get_bbox(buf, w, h)
    if maxy <= miny:
        return buf
    shift_x = 0
    shift_y = 0
    if minx < margin:
        shift_x = margin - minx
    elif maxx > w - 1 - margin:
        shift_x = (w - 1 - margin) - maxx
    if miny < margin:
        shift_y = margin - miny
    elif maxy > h - 1 - margin:
        shift_y = (h - 1 - margin) - maxy
    if shift_x == 0 and shift_y == 0:
        return buf
    return warp_sprite(buf, w, h, dx=shift_x, dy=shift_y)


def remove_floating_speckles(buf, w, h, max_comp_size=14, only_above_y=None):
    """Remove tiny disconnected stray pixels (e.g. white dots floating above wolf/boar back)."""
    out = bytearray(buf)
    visited = set()
    for y in range(h):
        for x in range(w):
            if (x, y) in visited or out[(y * w + x) * 4 + 3] <= 20:
                continue
            q = deque([(x, y)])
            visited.add((x, y))
            comp = []
            max_cy = -1
            while q:
                px, py = q.popleft()
                comp.append((px, py))
                if py > max_cy:
                    max_cy = py
                for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = px + ox, py + oy
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in visited:
                        if out[(ny * w + nx) * 4 + 3] > 20:
                            visited.add((nx, ny))
                            q.append((nx, ny))
            if len(comp) <= max_comp_size:
                if only_above_y is None or max_cy < only_above_y:
                    for px, py in comp:
                        clear_px(out, w, h, px, py)
    return out


def draw_curved_ribbon(buf, w, h, pts, widths, core_col, edge_col, outline_col=None):
    """Paint a crisp tapered pixel-art curve (silk ribbon, claw arc, brush stroke)."""
    layer = bytearray(w * h * 4)
    n = len(pts)
    for i in range(n - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        w0 = widths[i]
        w1 = widths[i + 1]
        steps = max(4, int(math.hypot(x1 - x0, y1 - y0) * 2.5))
        for s in range(steps + 1):
            t = s / float(steps)
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            rad = max(0.4, (w0 + (w1 - w0) * t) * 0.5)
            ir = int(math.ceil(rad))
            for oy in range(-ir, ir + 1):
                for ox in range(-ir, ir + 1):
                    d = math.hypot(ox, oy)
                    if d <= rad:
                        col = core_col if d <= rad * 0.52 else edge_col
                        set_px(layer, w, h, px + ox, py + oy, *col)
    if outline_col is not None:
        layer = add_1px_outline(layer, w, h, outline_col)
    composite_layer(buf, layer, w, h)


def enforce_zero_vermilion(buf, w, h):
    """Guarantee strictly 0 vermilion pixels on non-elite / hero sheets."""
    for i in range(0, w * h * 4, 4):
        if buf[i + 3] <= 20:
            continue
        r, g, b = buf[i], buf[i + 1], buf[i + 2]
        if r >= 135 and (r - g) >= 48 and (r - b) >= 48 and g <= 105:
            # Desaturate stray warm-red pixel into warm bone/amber-grey safely
            avg = int((r * 0.45 + g * 0.35 + b * 0.20))
            buf[i] = min(230, avg + 18)
            buf[i + 1] = min(220, avg + 10)
            buf[i + 2] = min(210, avg)


def build_clean_hit_frames(idle0, w, h, direction, allow_vermilion=False):
    """2-frame crisp hit stagger + cool bone flash (NO ugly white '+' debug cross!)."""
    kick_dx = -3.0 if direction in ("e", "se", "ne") else (3.0 if direction in ("w", "sw", "nw") else 0.0)
    kick_dy = -1.5 if direction == "s" else (1.5 if direction == "n" else -1.0)
    f0 = warp_sprite(idle0, w, h, dx=kick_dx, dy=kick_dy, sx=0.96, sy=1.03, shear_x=-kick_dx * 0.7)
    # Crisp bright bone-white hit highlight tint on frame 0
    for i in range(0, w * h * 4, 4):
        if f0[i + 3] > 40:
            f0[i] = min(250, int(f0[i] * 0.58 + 245 * 0.42))
            f0[i + 1] = min(248, int(f0[i + 1] * 0.58 + 242 * 0.42))
            f0[i + 2] = min(240, int(f0[i + 2] * 0.58 + 230 * 0.42))
    f1 = warp_sprite(idle0, w, h, dx=kick_dx * 0.45, dy=0.5, sx=1.02, sy=0.98, shear_x=-kick_dx * 0.25)
    f0 = clamp_sprite_inside_margin(f0, w, h, 2)
    f1 = clamp_sprite_inside_margin(f1, w, h, 2)
    if not allow_vermilion:
        enforce_zero_vermilion(f0, w, h)
        enforce_zero_vermilion(f1, w, h)
    return [f0, f1]


def build_clean_death_frames(idle0, w, h, direction, allow_vermilion=False):
    """3-frame cohesive Ink-Night collapse & dithered mist dissolution preserving exact character identity."""
    minx, miny, maxx, maxy, cx, cy = get_bbox(idle0, w, h)
    tilt = -1.0 if direction in ("e", "se", "ne") else 1.0
    ground_y = min(h - 3, maxy)

    # Frame 0: Stagger & lean back darkening
    f0 = warp_sprite(idle0, w, h, dx=tilt * 2.5, dy=1.5, sx=1.04, sy=0.92, shear_x=tilt * 4.0)
    for i in range(0, w * h * 4, 4):
        if f0[i + 3] > 30:
            f0[i] = int(f0[i] * 0.82)
            f0[i + 1] = int(f0[i + 1] * 0.84)
            f0[i + 2] = int(f0[i + 2] * 0.88)

    # Frame 1: Crumple downward & Bayer-dither into rising ink wisps
    crumpled = warp_sprite(idle0, w, h, dx=tilt * 4.0, dy=3.0, sx=1.10, sy=0.72, shear_x=tilt * 6.5)
    f1 = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            o = (y * w + x) * 4
            a = crumpled[o + 3]
            if a < 30:
                continue
            if BAYER4[y & 3][x & 3] < 8:
                f1[o] = int(crumpled[o] * 0.72)
                f1[o + 1] = int(crumpled[o + 1] * 0.75)
                f1[o + 2] = int(crumpled[o + 2] * 0.80)
                f1[o + 3] = 200

    # Frame 2: Lingering ink puddle + floating spirit embers/ash
    f2 = bytearray(w * h * 4)
    span = max(8, int((maxx - minx) * 0.34))
    for ox in range(-span, span + 1, 2):
        set_px(f2, w, h, cx + ox, ground_y, 26, 32, 38, 165)
        if abs(ox) < span * 0.7:
            set_px(f2, w, h, cx + ox, ground_y - 1, 42, 50, 58, 140)
    accent = (212, 74, 52, 220) if allow_vermilion else (210, 222, 224, 215)
    for ox, oy in [(-8, -10), (-2, -16), (6, -12), (-4, -6), (4, -5)]:
        set_px(f2, w, h, cx + ox, ground_y + oy, *accent)
        set_px(f2, w, h, cx + ox + 1, ground_y + oy - 1, 130, 144, 148, 160)

    f0 = clamp_sprite_inside_margin(f0, w, h, 2)
    f1 = clamp_sprite_inside_margin(f1, w, h, 2)
    if not allow_vermilion:
        enforce_zero_vermilion(f0, w, h)
        enforce_zero_vermilion(f1, w, h)
        enforce_zero_vermilion(f2, w, h)
    return [f0, f1, f2]


def load_backup_sheet(name):
    with open(os.path.join(BACKUP_DIR, f"{name}_cel.json"), "r", encoding="utf-8") as f:
        data = json.load(f)
    sw, sh, rgba = read_png_rgba(os.path.join(BACKUP_DIR, f"{name}_cel.png"))
    cw = int(data["frames"][0]["frame"]["w"])
    ch = int(data["frames"][0]["frame"]["h"])
    tags = {t["name"]: (int(round(t["from"])), int(round(t["to"]))) for t in data["meta"]["frameTags"]}
    return data, sw, sh, rgba, cw, ch, tags


def get_tag_frames(rgba, sw, data, tags, tag_name, cw, ch):
    a, b = tags[tag_name]
    out = []
    for idx in range(a, b + 1):
        fr = data["frames"][idx]["frame"]
        out.append(crop_cell(rgba, sw, int(fr["x"]), int(fr["y"]), cw, ch))
    return out


def put_tag_frames(out_rgba, sw, data, tags, tag_name, frames, cw, ch):
    a, b = tags[tag_name]
    assert len(frames) == (b - a + 1), f"{tag_name}: expected {b - a + 1} frames, got {len(frames)}"
    for i, fr_buf in enumerate(frames):
        fr = data["frames"][a + i]["frame"]
        paste_cell(out_rgba, sw, int(fr["x"]), int(fr["y"]), cw, ch, fr_buf)


def update_pivots_and_save(name, data, out_rgba, sw, sh):
    # Normalize frameTags to strict integers
    for t in data["meta"]["frameTags"]:
        t["from"] = int(round(t["from"]))
        t["to"] = int(round(t["to"]))

    # Compute stable spine/foot pivots per frame
    for entry in data["frames"]:
        f = entry["frame"]
        fx, fy, fw, fh = int(f["x"]), int(f["y"]), int(f["w"]), int(f["h"])
        col_counts = [0] * fw
        col_miny = [fh] * fw
        col_maxy = [-1] * fw
        miny, maxy = fh, -1
        for yy in range(fh):
            row_off = ((fy + yy) * sw + fx) * 4
            for xx in range(fw):
                if out_rgba[row_off + xx * 4 + 3] > 24:
                    col_counts[xx] += 1
                    if yy < col_miny[xx]:
                        col_miny[xx] = yy
                    if yy > col_maxy[xx]:
                        col_maxy[xx] = yy
                    if yy < miny:
                        miny = yy
                    if yy > maxy:
                        maxy = yy
        if maxy < 0:
            continue
        vis_h = max(1, maxy - miny + 1)
        wsum, wxsum = 0.0, 0.0
        for xx in range(fw):
            if col_counts[xx] > 0:
                span = col_maxy[xx] - col_miny[xx] + 1
                wt = (col_counts[xx] ** 2) * (span / vis_h)
                wsum += wt
                wxsum += (xx + 0.5) * wt
        entry["pivot_x"] = round(wxsum / wsum, 2) if wsum > 0 else round(fw * 0.5, 2)
        entry["pivot_y"] = round(float(maxy + 1), 2)

    out_png = os.path.join(OUT_DIR, f"{name}_cel.png")
    out_json = os.path.join(OUT_DIR, f"{name}_cel.json")
    write_png_rgba(out_png, sw, sh, out_rgba)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"[OK] Refined {name}: {len(data['frames'])} frames -> {out_png}")


# ============================================================================
# 1. PLAYER_MORTAL (Preserve pristine long-robe art; clean legacy '+' hit & mirror flip_*)
# ============================================================================
def polish_player_mortal():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("player_mortal")
    out_rgba = bytearray(rgba)

    # Rebuild hit_* cleanly from approved idle0 (removes old orange '+' spark; preserves warm lantern!)
    for d in ("s", "se", "e", "ne", "n"):
        idle0 = get_tag_frames(rgba, sw, data, tags, f"idle_{d}", cw, ch)[0]
        hit_frs = build_clean_hit_frames(idle0, cw, ch, d, allow_vermilion=True)
        put_tag_frames(out_rgba, sw, data, tags, f"hit_{d}", hit_frs, cw, ch)

    # Enforce 100% exact horizontal mirror across hit & flip (idle/move/attack/death already exact!)
    for src_d, dst_d in (("e", "w"), ("se", "sw"), ("ne", "nw")):
        for act in ("hit", "flip"):
            src_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_{src_d}", cw, ch)
            put_tag_frames(out_rgba, sw, data, tags, f"{act}_{dst_d}", [flip_h(f, cw, ch) for f in src_frs], cw, ch)

    update_pivots_and_save("player_mortal", data, out_rgba, sw, sh)


# ============================================================================
# 2. PLAYER_DAN (Clean connected water-sleeve attacks + exact E<->W/SE<->SW/NE<->NW mirror!)
# ============================================================================
def build_dan_clean_attack(idle0, d, cw, ch):
    """
    6-frame graceful Beijing Opera Water-Sleeve (青衣旦水袖) sweep built directly from her
    clean directional pose. Connected jade-white silk sleeves within safe margins [4..91],
    zero ugly foot oval, zero clipping!
    """
    minx, miny, maxx, maxy, cx, cy = get_bbox(idle0, cw, ch)
    foot_y = min(90, maxy)
    # 6 frames: 0 ready -> 1 graceful coil -> 2 wide sleeve whip -> 3 full silk flourish -> 4 trailing curl -> 5 return
    dxs   = [ 0.0, -2.5, +2.5, +3.5, +1.5,  0.0] if d in ("e", "se", "ne") else [0.0, -1.5, 1.5, 1.0, 0.5, 0.0]
    dys   = [ 0.0,  1.0, -1.5, -1.0,  0.0,  0.0]
    shears = [0.0, -2.5, +3.8, +3.0, +1.2,  0.0] if d in ("e", "se", "ne") else [0.0, -2.0, +2.2, +1.5, +0.5, 0.0]

    SILK_CORE = (246, 250, 246, 245)
    SILK_JADE = (176, 212, 198, 225)
    SILK_DARK = (96, 134, 124, 195)
    SILK_EDGE = (44, 64, 62, 165)

    frames = []
    for fi in range(6):
        fr = warp_sprite(
            idle0, cw, ch,
            dx=dxs[fi],
            dy=dys[fi],
            sx=1.0 + (0.03 if fi in (2, 3) else 0.0),
            sy=1.0 - (0.02 if fi == 1 else 0.0),
            shear_x=shears[fi],
            anchor_x=cx,
            anchor_y=foot_y,
        )
        # Graceful undulating Beijing Opera S-curve silk water-sleeves (轻盈水袖, zero claw-hook look!)
        if d == "e":
            wx, wy = cx + 7 + dxs[fi], 54 + dys[fi]
            if fi == 1:
                pts = [(wx - 4, wy), (wx - 12, wy - 5), (wx - 20, wy - 1), (wx - 25, wy + 5)]
                draw_curved_ribbon(fr, cw, ch, pts, [4.6, 4.2, 3.0, 1.4], SILK_CORE, SILK_JADE, SILK_EDGE)
            elif fi == 2:
                # Flowing upper S-wave silk streamer + delicate lower trailing sleeve fold
                pts = [(wx, wy), (wx + 8, wy - 8), (wx + 18, wy - 11), (wx + 28, wy - 4), (wx + 34, wy - 9)]
                draw_curved_ribbon(fr, cw, ch, pts, [5.6, 6.2, 5.2, 3.6, 1.5], SILK_CORE, SILK_JADE, SILK_EDGE)
                pts2 = [(wx - 1, wy + 4), (wx + 10, wy + 9), (wx + 22, wy + 6), (wx + 29, wy + 12)]
                draw_curved_ribbon(fr, cw, ch, pts2, [4.2, 4.4, 3.2, 1.4], SILK_JADE, SILK_DARK, None)
            elif fi == 3:
                pts = [(wx + 1, wy - 1), (wx + 11, wy - 6), (wx + 23, wy - 2), (wx + 32, wy - 8), (wx + 36, wy - 3)]
                draw_curved_ribbon(fr, cw, ch, pts, [5.0, 5.4, 4.4, 3.0, 1.4], SILK_CORE, SILK_JADE, SILK_EDGE)
                pts2 = [(wx, wy + 5), (wx + 12, wy + 10), (wx + 24, wy + 13)]
                draw_curved_ribbon(fr, cw, ch, pts2, [3.6, 3.2, 1.4], SILK_JADE, SILK_DARK, None)
                for ox, oy in [(28, -13), (35, 3), (20, 16)]:
                    set_px(fr, cw, ch, wx + ox, wy + oy, 234, 248, 242, 220)
            elif fi == 4:
                pts = [(wx, wy + 2), (wx + 10, wy + 5), (wx + 19, wy + 2), (wx + 25, wy + 8)]
                draw_curved_ribbon(fr, cw, ch, pts, [4.0, 3.4, 2.4, 1.2], SILK_CORE, SILK_JADE, None)

        elif d == "se":
            wx, wy = cx + 6 + dxs[fi], 56 + dys[fi]
            if fi == 1:
                pts = [(wx - 4, wy - 2), (wx - 13, wy - 6), (wx - 21, wy - 1)]
                draw_curved_ribbon(fr, cw, ch, pts, [4.2, 3.6, 1.6], SILK_CORE, SILK_JADE, SILK_EDGE)
            elif fi == 2:
                pts = [(wx, wy), (wx + 10, wy + 2), (wx + 20, wy + 11), (wx + 29, wy + 9), (wx + 33, wy + 16)]
                draw_curved_ribbon(fr, cw, ch, pts, [5.4, 5.8, 4.8, 3.2, 1.4], SILK_CORE, SILK_JADE, SILK_EDGE)
                pts2 = [(wx - 2, wy + 5), (wx + 8, wy + 14), (wx + 19, wy + 19)]
                draw_curved_ribbon(fr, cw, ch, pts2, [3.8, 3.2, 1.4], SILK_JADE, SILK_DARK, None)
            elif fi == 3:
                pts = [(wx + 1, wy + 1), (wx + 12, wy + 6), (wx + 23, wy + 15), (wx + 31, wy + 13)]
                draw_curved_ribbon(fr, cw, ch, pts, [4.8, 5.0, 3.8, 1.6], SILK_CORE, SILK_JADE, SILK_EDGE)
                for ox, oy in [(26, 4), (30, 19), (14, 23)]:
                    set_px(fr, cw, ch, wx + ox, wy + oy, 234, 248, 242, 220)
            elif fi == 4:
                pts = [(wx, wy + 2), (wx + 10, wy + 9), (wx + 19, wy + 12)]
                draw_curved_ribbon(fr, cw, ch, pts, [3.8, 2.8, 1.3], SILK_CORE, SILK_JADE, None)

        elif d == "ne":
            wx, wy = cx + 6 + dxs[fi], 50 + dys[fi]
            if fi == 1:
                pts = [(wx - 4, wy + 2), (wx - 13, wy + 4), (wx - 20, wy - 3)]
                draw_curved_ribbon(fr, cw, ch, pts, [4.2, 3.4, 1.5], SILK_CORE, SILK_JADE, SILK_EDGE)
            elif fi == 2:
                pts = [(wx, wy), (wx + 10, wy - 8), (wx + 20, wy - 13), (wx + 29, wy - 9), (wx + 33, wy - 15)]
                draw_curved_ribbon(fr, cw, ch, pts, [5.2, 5.6, 4.6, 3.0, 1.4], SILK_CORE, SILK_JADE, SILK_EDGE)
            elif fi == 3:
                pts = [(wx + 1, wy - 1), (wx + 12, wy - 10), (wx + 24, wy - 12), (wx + 31, wy - 7)]
                draw_curved_ribbon(fr, cw, ch, pts, [4.6, 4.8, 3.6, 1.5], SILK_CORE, SILK_JADE, SILK_EDGE)
                for ox, oy in [(26, -17), (32, -4), (16, -19)]:
                    set_px(fr, cw, ch, wx + ox, wy + oy, 234, 248, 242, 220)
            elif fi == 4:
                pts = [(wx, wy - 1), (wx + 11, wy - 6), (wx + 19, wy - 4)]
                draw_curved_ribbon(fr, cw, ch, pts, [3.6, 2.6, 1.3], SILK_CORE, SILK_JADE, None)

        elif d == "s":
            lx, rx, wy = cx - 10, cx + 10, 56 + dys[fi]
            if fi == 1:
                draw_curved_ribbon(fr, cw, ch, [(lx, wy), (lx - 10, wy - 5), (lx - 16, wy + 2)], [4.2, 3.4, 1.5], SILK_CORE, SILK_JADE, SILK_EDGE)
                draw_curved_ribbon(fr, cw, ch, [(rx, wy), (rx + 10, wy - 5), (rx + 16, wy + 2)], [4.2, 3.4, 1.5], SILK_CORE, SILK_JADE, SILK_EDGE)
            elif fi == 2:
                pts = [(lx - 3, wy + 2), (lx - 16, wy + 11), (cx - 8, wy + 22), (cx + 10, wy + 22), (rx + 16, wy + 11), (rx + 5, wy + 2)]
                draw_curved_ribbon(fr, cw, ch, pts, [4.2, 5.2, 5.6, 5.6, 5.0, 3.8], SILK_CORE, SILK_JADE, SILK_EDGE)
            elif fi == 3:
                pts = [(lx - 2, wy + 4), (lx - 15, wy + 14), (cx, wy + 24), (rx + 15, wy + 14), (rx + 6, wy + 2)]
                draw_curved_ribbon(fr, cw, ch, pts, [3.6, 4.6, 5.0, 4.4, 3.2], SILK_CORE, SILK_JADE, SILK_EDGE)
                for ox, oy in [(-18, 16), (0, 27), (18, 16)]:
                    set_px(fr, cw, ch, cx + ox, wy + oy, 234, 248, 242, 220)
            elif fi == 4:
                draw_curved_ribbon(fr, cw, ch, [(lx - 2, wy + 4), (lx - 10, wy + 12), (cx - 6, wy + 16)], [3.4, 2.4, 1.2], SILK_CORE, SILK_JADE, None)
                draw_curved_ribbon(fr, cw, ch, [(rx + 2, wy + 4), (rx + 10, wy + 12), (cx + 6, wy + 16)], [3.4, 2.4, 1.2], SILK_CORE, SILK_JADE, None)

        else:  # 'n'
            lx, rx, wy = cx - 10, cx + 10, 48 + dys[fi]
            if fi == 1:
                draw_curved_ribbon(fr, cw, ch, [(lx, wy), (lx - 10, wy + 4), (lx - 15, wy - 5)], [4.2, 3.2, 1.5], SILK_CORE, SILK_JADE, SILK_EDGE)
                draw_curved_ribbon(fr, cw, ch, [(rx, wy), (rx + 10, wy + 4), (rx + 15, wy - 5)], [4.2, 3.2, 1.5], SILK_CORE, SILK_JADE, SILK_EDGE)
            elif fi == 2:
                pts = [(lx - 3, wy), (lx - 16, wy - 10), (cx - 10, wy - 19), (cx + 10, wy - 19), (rx + 16, wy - 10), (rx + 5, wy)]
                draw_curved_ribbon(fr, cw, ch, pts, [4.2, 5.2, 5.4, 5.4, 5.0, 3.8], SILK_CORE, SILK_JADE, SILK_EDGE)
            elif fi == 3:
                pts = [(lx - 2, wy - 2), (lx - 15, wy - 12), (cx, wy - 21), (rx + 15, wy - 12), (rx + 5, wy - 2)]
                draw_curved_ribbon(fr, cw, ch, pts, [3.6, 4.6, 4.8, 4.4, 3.2], SILK_CORE, SILK_JADE, SILK_EDGE)
                for ox, oy in [(-18, -14), (0, -23), (18, -14)]:
                    set_px(fr, cw, ch, cx + ox, wy + oy, 234, 248, 242, 220)
            elif fi == 4:
                draw_curved_ribbon(fr, cw, ch, [(lx - 2, wy - 2), (lx - 10, wy - 10), (cx - 6, wy - 14)], [3.2, 2.4, 1.2], SILK_CORE, SILK_JADE, None)
                draw_curved_ribbon(fr, cw, ch, [(rx + 2, wy - 2), (rx + 10, wy - 10), (cx + 6, wy - 14)], [3.2, 2.4, 1.2], SILK_CORE, SILK_JADE, None)

        fr = clamp_sprite_inside_margin(fr, cw, ch, 3)
        enforce_zero_vermilion(fr, cw, ch)
        frames.append(fr)
    return frames


def polish_player_dan():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("player_dan")
    out_rgba = bytearray(rgba)

    for d in ("s", "se", "e", "ne", "n"):
        idle_frs = get_tag_frames(rgba, sw, data, tags, f"idle_{d}", cw, ch)
        idle0 = idle_frs[0]
        atk_frs = build_dan_clean_attack(idle0, d, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"attack_{d}", atk_frs, cw, ch)
        hit_frs = build_clean_hit_frames(idle0, cw, ch, d, allow_vermilion=False)
        put_tag_frames(out_rgba, sw, data, tags, f"hit_{d}", hit_frs, cw, ch)
        death_frs = get_tag_frames(out_rgba, sw, data, tags, f"death_{d}", cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"death_{d}", [clamp_sprite_inside_margin(f, cw, ch, 2) for f in death_frs], cw, ch)

    # Enforce 100% exact horizontal mirror across ALL 6 actions (including flip!) for w/sw/nw
    for src_d, dst_d in (("e", "w"), ("se", "sw"), ("ne", "nw")):
        for act in ("idle", "move", "attack", "hit", "death", "flip"):
            src_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_{src_d}", cw, ch)
            put_tag_frames(out_rgba, sw, data, tags, f"{act}_{dst_d}", [flip_h(f, cw, ch) for f in src_frs], cw, ch)

    enforce_zero_vermilion(out_rgba, sw, sh)
    update_pivots_and_save("player_dan", data, out_rgba, sw, sh)


# ============================================================================
# 3. BOSS_MAGISTRATE (Unify E/W to Canonical Bearded Wide-Hat Magistrate!)
# ============================================================================
def draw_giant_crimson_brush(buf, w, h, hx, hy, tx, ty, tip_scale=1.0):
    """Draw the Magistrate's sleek lacquered bamboo brush with pointed white-to-vermilion ink bristles."""
    dx, dy = tx - hx, ty - hy
    length = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux

    layer = bytearray(w * h * 4)
    ferrule_t = 0.74
    steps = int(length * 2.5)
    for i in range(steps + 1):
        t = i / float(steps)
        if t > ferrule_t:
            break
        px = hx + dx * t
        py = hy + dy * t
        half_w = 1.45 + 0.45 * t
        ir = int(math.ceil(half_w + 0.5))
        for oy in range(-ir, ir + 1):
            for ox in range(-ir, ir + 1):
                perp = ox * nx + oy * ny
                if abs(perp) <= half_w:
                    if t > ferrule_t - 0.08:
                        col = (196, 178, 148, 255) if perp < 0 else (126, 112, 92, 255)
                    elif perp < -0.35:
                        col = (114, 88, 64, 255)
                    elif perp < 0.65:
                        col = (70, 52, 38, 255)
                    else:
                        col = (38, 28, 22, 255)
                    set_px(layer, w, h, px + ox, py + oy, *col)

    # Graceful calligraphy teardrop bristle tuft (crisp ivory hair base -> curved pointed vermilion tip!)
    bristle_len = length * (1.0 - ferrule_t) + 3.5 * tip_scale
    bx0 = hx + dx * ferrule_t
    by0 = hy + dy * ferrule_t
    bsteps = int(bristle_len * 3)
    for i in range(bsteps + 1):
        u = i / float(bsteps)
        # Subtle calligraphic droop at bristle tip
        droop = (u * u) * 2.2
        px = bx0 + ux * (u * bristle_len)
        py = by0 + uy * (u * bristle_len) + droop
        half_w = (3.4 * tip_scale) * math.sin(min(1.0, u ** 0.70) * math.pi)
        if half_w < 0.35:
            continue
        ir = int(math.ceil(half_w + 0.5))
        for oy in range(-ir, ir + 1):
            for ox in range(-ir, ir + 1):
                perp = ox * nx + oy * ny
                if abs(perp) <= half_w:
                    if u < 0.45:
                        col = (236, 228, 212, 255) if perp < 0.25 else (178, 170, 156, 255)
                    elif u < 0.72:
                        col = (218, 66, 42, 255) if perp < 0.35 else (162, 38, 24, 255)
                    else:
                        col = (238, 92, 60, 255) if perp < 0.2 else (196, 46, 28, 255)
                    set_px(layer, w, h, px + ox, py + oy, *col)

    outlined = add_1px_outline(layer, w, h, (12, 14, 18, 255))
    composite_layer(buf, outlined, w, h)


def synthesize_boss_east_base(idle_s0, cw, ch):
    """
    Create an authentic 3/4-East bearded wide-hat Magistrate directly from canonical `idle_s[0]`
    with ZERO leftover handle stubs and 100% unified hat/face/beard/robe identity!
    """
    base = bytearray(idle_s0)

    # Cleanly erase ALL protruding segments of the old diagonal brush (lower-left tuft + upper-right bamboo handle!)
    for y in range(ch):
        for x in range(cw):
            # Bottom-left brush tuft & shaft outside robe
            if x <= 34 and y >= 48:
                clear_px(base, cw, ch, x, y)
            # Upper-right protruding bamboo shaft & tip stub above right sleeve (hat wing ends at x<=65)
            if (x >= 60 and 28 <= y <= 56) or (x >= 66 and 18 <= y <= 56):
                clear_px(base, cw, ch, x, y)
            o = (y * cw + x) * 4
            if base[o + 3] > 20:
                r, g, b = base[o], base[o + 1], base[o + 2]
                if r > 120 and (r - g) > 40 and y >= 42:
                    clear_px(base, cw, ch, x, y)

    base = clean_speckles(base, cw, ch, min_comp_size=16)

    # 2. Apply subtle 3/4-East perspective turn:
    #    - Slight rightward gaze shift (+2px) on face/eyes/beard region (y=22..40, x=41..61)
    #    - Gentle horizontal compaction on the far-left side so he reads unmistakably as facing East (3/4 profile)
    turned = bytearray(cw * ch * 4)
    pivot_x = 50.0
    for y in range(ch):
        for x in range(cw):
            # Compress far-left slightly (0.86x) and keep near-right full (1.03x) for genuine 3/4 East depth
            dx = x - pivot_x
            if dx < 0:
                sx = pivot_x + dx / 0.86
            else:
                sx = pivot_x + dx / 1.03
            # Turn face/beard features +2px East inside the head corridor
            if 22 <= y <= 40 and 42 <= x <= 60:
                sx -= 2.0
            isx = int(round(sx))
            if 0 <= isx < cw:
                so = (y * cw + isx) * 4
                if base[so + 3] > 20:
                    do = (y * cw + x) * 4
                    turned[do : do + 4] = base[so : so + 4]

    # 3. Thoroughly paint over the diagonal bamboo shaft remnant across the chest & mid-robe
    for y in range(38, 72):
        for x in range(32, 66):
            o = (y * cw + x) * 4
            if turned[o + 3] <= 20:
                continue
            r, g, b = turned[o], turned[o + 1], turned[o + 2]
            # Catch both warm brown shaft pixels and dark warm-brown border speckles (r > b + 4)
            if (r > b + 5 and r > 32) or (r > g + 4 and y >= 42):
                # Smoothly match surrounding dark judicial ink-slate robe shading
                lum = int(r * 0.35 + g * 0.4 + b * 0.25)
                base_tone = max(28, min(58, int(lum * 0.68)))
                turned[o] = base_tone
                turned[o + 1] = min(62, base_tone + 2)
                turned[o + 2] = min(68, base_tone + 7)

    # 4. Re-center slightly left (`dx = -5`) to leave heroic forward space on East for his giant crimson brush!
    turned = warp_sprite(turned, cw, ch, dx=-5.0, dy=0.0)
    return turned


def polish_boss_magistrate():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("boss_magistrate")
    out_rgba = bytearray(rgba)

    idle_s = get_tag_frames(rgba, sw, data, tags, "idle_s", cw, ch)
    idle_n = get_tag_frames(rgba, sw, data, tags, "idle_n", cw, ch)
    idle_s0 = idle_s[0]
    idle_n0 = idle_n[0]

    # Build canonical 3/4-East bearded Magistrate base (body without brush so we animate brush cleanly!)
    east_body = synthesize_boss_east_base(idle_s0, cw, ch)

    # 1. IDLE_E (4f): Dignified floating breath + giant crimson-tipped brush poised forward-East
    idle_e = []
    breath_dys = [0.0, -1.0, 0.5, -0.5]
    tip_dxs = [0.0, 1.5, 0.5, -1.0]
    tip_dys = [0.0, -2.0, 1.0, -1.0]
    for fi in range(4):
        fr = warp_sprite(east_body, cw, ch, dy=breath_dys[fi])
        draw_giant_crimson_brush(
            fr, cw, ch,
            hx=35, hy=62 + breath_dys[fi],
            tx=78 + tip_dxs[fi], ty=38 + tip_dys[fi],
            tip_scale=1.05,
        )
        idle_e.append(clamp_sprite_inside_margin(fr, cw, ch, 2))
    put_tag_frames(out_rgba, sw, data, tags, "idle_e", idle_e, cw, ch)

    # 2. MOVE_E (6f): Sinister gliding stride with robe sway & forward-sweeping giant crimson brush
    move_e = []
    m_dys = [0.0, -1.5, -2.5, -1.5, 0.0, -1.0]
    m_shs = [1.2, 2.2, 3.0, 2.2, 1.0, 1.8]
    m_tip = [(78, 40), (81, 37), (83, 35), (80, 38), (77, 41), (79, 39)]
    for fi in range(6):
        fr = warp_sprite(east_body, cw, ch, dy=m_dys[fi], shear_x=m_shs[fi])
        tx, ty = m_tip[fi]
        draw_giant_crimson_brush(fr, cw, ch, hx=34, hy=61 + m_dys[fi], tx=tx, ty=ty, tip_scale=1.05)
        if fi in (0, 3):
            add_step_dust(fr, cw, ch, 45, 90, -1.0, (112, 118, 126, 150))
        move_e.append(clamp_sprite_inside_margin(fr, cw, ch, 2))
    put_tag_frames(out_rgba, sw, data, tags, "move_e", move_e, cw, ch)

    # 3. ATTACK_E (4f): Grand Imperial Vermilion Brush Flourish (coil -> dramatic crimson sweep -> judgment cast -> poise)
    VERM_CORE = (244, 110, 74, 255)
    VERM_MID  = (204, 52, 34, 245)
    INK_EDGE  = (16, 18, 24, 245)
    attack_e = []
    # f0: Raise giant brush high behind shoulder (anticipation)
    f0 = warp_sprite(east_body, cw, ch, dx=-3.0, dy=-1.0, shear_x=-3.5)
    draw_giant_crimson_brush(f0, cw, ch, hx=34, hy=56, tx=58, ty=16, tip_scale=1.1)
    attack_e.append(clamp_sprite_inside_margin(f0, cw, ch, 2))

    # f1: Sweeping downward-East crimson-ink arc (peak impact 1)
    f1 = warp_sprite(east_body, cw, ch, dx=3.5, dy=1.5, shear_x=5.0)
    draw_giant_crimson_brush(f1, cw, ch, hx=40, hy=54, tx=85, ty=58, tip_scale=1.18)
    arc1 = [(66, 18), (82, 32), (88, 52), (82, 72), (66, 82)]
    draw_curved_ribbon(f1, cw, ch, arc1, [3.0, 5.5, 6.2, 4.8, 2.2], VERM_CORE, VERM_MID, INK_EDGE)
    attack_e.append(clamp_sprite_inside_margin(f1, cw, ch, 2))

    # f2: Full follow-through calligraphy slash + flung crimson ink droplets (peak 2)
    f2 = warp_sprite(east_body, cw, ch, dx=4.0, dy=1.0, shear_x=4.0)
    draw_giant_crimson_brush(f2, cw, ch, hx=42, hy=58, tx=86, ty=70, tip_scale=1.12)
    arc2 = [(72, 26), (86, 44), (88, 66), (76, 82)]
    draw_curved_ribbon(f2, cw, ch, arc2, [2.2, 4.2, 4.6, 2.0], VERM_CORE, VERM_MID, None)
    for dx_p, dy_p in [(89, 34), (91, 54), (84, 78), (74, 86)]:
        set_px(f2, cw, ch, dx_p, dy_p, 224, 66, 44, 240)
    attack_e.append(clamp_sprite_inside_margin(f2, cw, ch, 2))

    # f3: Dignified recovery back toward poised stance
    f3 = warp_sprite(east_body, cw, ch, dx=1.0, dy=0.0, shear_x=1.2)
    draw_giant_crimson_brush(f3, cw, ch, hx=36, hy=61, tx=80, ty=44, tip_scale=1.05)
    attack_e.append(clamp_sprite_inside_margin(f3, cw, ch, 2))
    put_tag_frames(out_rgba, sw, data, tags, "attack_e", attack_e, cw, ch)

    # 4. ATTACK_S (4f) & ATTACK_N (4f): Clean grounded brush strikes from canonical bearded idle_s0 / idle_n0
    atk_s = []
    for fi, (dy, shx) in enumerate([(-1.0, -3.0), (2.0, 4.0), (1.5, 3.0), (0.0, 0.5)]):
        fr = warp_sprite(idle_s0, cw, ch, dy=dy, shear_x=shx)
        if fi == 1:
            pts = [(18, 68), (34, 80), (56, 84), (76, 76), (84, 62)]
            draw_curved_ribbon(fr, cw, ch, pts, [2.8, 5.2, 6.0, 5.0, 2.4], VERM_CORE, VERM_MID, INK_EDGE)
        elif fi == 2:
            pts = [(26, 74), (48, 84), (72, 80), (86, 66)]
            draw_curved_ribbon(fr, cw, ch, pts, [2.2, 4.4, 4.4, 2.0], VERM_CORE, VERM_MID, None)
            for dx_p, dy_p in [(20, 76), (52, 88), (84, 72)]:
                set_px(fr, cw, ch, dx_p, dy_p, 224, 66, 44, 235)
        atk_s.append(clamp_sprite_inside_margin(fr, cw, ch, 2))
    put_tag_frames(out_rgba, sw, data, tags, "attack_s", atk_s, cw, ch)

    atk_n = []
    for fi, (dy, shx) in enumerate([(-1.0, 3.0), (1.5, -4.0), (1.0, -2.5), (0.0, -0.5)]):
        fr = warp_sprite(idle_n0, cw, ch, dy=dy, shear_x=shx)
        if fi == 1:
            pts = [(16, 42), (32, 24), (54, 18), (76, 26), (86, 42)]
            draw_curved_ribbon(fr, cw, ch, pts, [2.6, 5.0, 5.6, 4.8, 2.4], VERM_CORE, VERM_MID, INK_EDGE)
        elif fi == 2:
            pts = [(24, 34), (48, 20), (74, 24), (86, 38)]
            draw_curved_ribbon(fr, cw, ch, pts, [2.2, 4.2, 4.0, 2.0], VERM_CORE, VERM_MID, None)
        atk_n.append(clamp_sprite_inside_margin(fr, cw, ch, 2))
    put_tag_frames(out_rgba, sw, data, tags, "attack_n", atk_n, cw, ch)

    # 5. HIT & DEATH for S, E, N built strictly from the canonical bearded magistrate!
    put_tag_frames(out_rgba, sw, data, tags, "hit_s", build_clean_hit_frames(idle_s0, cw, ch, "s", True), cw, ch)
    put_tag_frames(out_rgba, sw, data, tags, "hit_e", build_clean_hit_frames(idle_e[0], cw, ch, "e", True), cw, ch)
    put_tag_frames(out_rgba, sw, data, tags, "hit_n", build_clean_hit_frames(idle_n0, cw, ch, "n", True), cw, ch)

    put_tag_frames(out_rgba, sw, data, tags, "death_s", build_clean_death_frames(idle_s0, cw, ch, "s", True), cw, ch)
    put_tag_frames(out_rgba, sw, data, tags, "death_e", build_clean_death_frames(idle_e[0], cw, ch, "e", True), cw, ch)
    put_tag_frames(out_rgba, sw, data, tags, "death_n", build_clean_death_frames(idle_n0, cw, ch, "n", True), cw, ch)

    # 6. Exact horizontal mirror W = flip_h(E) across ALL 5 actions!
    for act in ("idle", "move", "attack", "hit", "death"):
        e_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_e", cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"{act}_w", [flip_h(f, cw, ch) for f in e_frs], cw, ch)

    update_pivots_and_save("boss_magistrate", data, out_rgba, sw, sh)


# ============================================================================
# 4. JIANGSHI (Strip baked grey shadow disc + clean stiff-hop attacks + exact W mirror)
# ============================================================================
def strip_jiangshi_baked_shadow(buf, cw, ch):
    """Remove the baked flat grey ground-shadow oval under jiangshi's boots without touching dark boots."""
    out = bytearray(buf)
    for y in range(44, ch):
        for x in range(cw):
            o = (y * cw + x) * 4
            a = out[o + 3]
            if a <= 20:
                continue
            r, g, b = out[o], out[o + 1], out[o + 2]
            # The baked shadow disc has flat mid-slate-grey RGB around (56..98, 60..104, 66..114)
            spread = max(r, g, b) - min(r, g, b)
            if 52 <= r <= 104 and 56 <= g <= 108 and 62 <= b <= 116 and spread <= 24:
                clear_px(out, cw, ch, x, y)
    out = clean_speckles(out, cw, ch, min_comp_size=6)
    return out


def polish_jiangshi():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("jiangshi")
    out_rgba = bytearray(rgba)

    # First strip baked grey ground shadow from all idle & move frames (s, e, n) and re-seat boots cleanly
    for d in ("s", "e", "n"):
        idle_frs = [strip_jiangshi_baked_shadow(f, cw, ch) for f in get_tag_frames(rgba, sw, data, tags, f"idle_{d}", cw, ch)]
        # Re-ground cleanly to y=59 if shadow removal raised maxy
        _, _, _, maxy0, _, _ = get_bbox(idle_frs[0], cw, ch)
        dy_ground = max(0, 59 - maxy0)
        if dy_ground > 0:
            idle_frs = [warp_sprite(f, cw, ch, dy=dy_ground) for f in idle_frs]
        for f in idle_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"idle_{d}", idle_frs, cw, ch)

        move_frs = [strip_jiangshi_baked_shadow(f, cw, ch) for f in get_tag_frames(rgba, sw, data, tags, f"move_{d}", cw, ch)]
        if dy_ground > 0:
            move_frs = [warp_sprite(f, cw, ch, dy=dy_ground) for f in move_frs]
        for f in move_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"move_{d}", move_frs, cw, ch)

        idle0 = idle_frs[0]
        # Clean 4-frame stiff-armed hopping claw lunge (ZERO baked white sticks, ZERO foot oval!)
        CLAW_CORE = (240, 244, 234, 255)
        CLAW_EDGE = (132, 162, 148, 240)
        CLAW_OUT  = (14, 20, 26, 240)
        atk_frs = []
        if d == "e":
            # f0: knee-coil crouch | f1: high stiff-armed hop forward | f2: downward twin-claw rake | f3: land settle
            specs = [
                (-2.0,  2.0, 1.03, 0.94, -2.0),
                (+2.5, -5.0, 0.98, 1.04, +3.5),
                (+4.5,  1.0, 1.04, 0.97, +5.5),
                (+1.0,  0.0, 1.00, 1.00, +1.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 1:
                    # Subtle fluttering yellow talisman highlight near forehead
                    set_px(fr, cw, ch, 45, 11, 244, 204, 92, 240)
                    set_px(fr, cw, ch, 46, 10, 250, 232, 154, 220)
                elif fi == 2:
                    # Crisp curved downward twin claws right in front of outstretched hands (x=48..59)
                    draw_curved_ribbon(fr, cw, ch, [(49, 20), (56, 30), (58, 43), (53, 52)], [1.8, 3.0, 2.6, 1.2], CLAW_CORE, CLAW_EDGE, CLAW_OUT)
                    draw_curved_ribbon(fr, cw, ch, [(44, 24), (50, 34), (52, 46), (48, 53)], [1.5, 2.4, 2.0, 1.0], CLAW_CORE, CLAW_EDGE, None)
                    add_step_dust(fr, cw, ch, 30, 59, -1.0, (124, 134, 140, 155))
                fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)
        elif d == "s":
            specs = [
                (0.0,  2.0, 1.04, 0.94, 0.0),
                (0.0, -4.5, 0.98, 1.04, 0.0),
                (0.0,  1.5, 1.05, 0.96, 0.0),
                (0.0,  0.0, 1.00, 1.00, 0.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 2:
                    draw_curved_ribbon(fr, cw, ch, [(20, 32), (17, 43), (22, 54)], [1.6, 2.6, 1.2], CLAW_CORE, CLAW_EDGE, CLAW_OUT)
                    draw_curved_ribbon(fr, cw, ch, [(44, 32), (47, 43), (42, 54)], [1.6, 2.6, 1.2], CLAW_CORE, CLAW_EDGE, CLAW_OUT)
                fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)
        else:  # 'n'
            specs = [
                (0.0,  2.0, 1.04, 0.94, 0.0),
                (0.0, -4.5, 0.98, 1.04, 0.0),
                (0.0,  1.0, 1.04, 0.97, 0.0),
                (0.0,  0.0, 1.00, 1.00, 0.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 2:
                    draw_curved_ribbon(fr, cw, ch, [(20, 28), (18, 18), (24, 10)], [1.6, 2.5, 1.2], CLAW_CORE, CLAW_EDGE, CLAW_OUT)
                    draw_curved_ribbon(fr, cw, ch, [(44, 28), (46, 18), (40, 10)], [1.6, 2.5, 1.2], CLAW_CORE, CLAW_EDGE, CLAW_OUT)
                fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)

        put_tag_frames(out_rgba, sw, data, tags, f"attack_{d}", atk_frs, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"hit_{d}", build_clean_hit_frames(idle0, cw, ch, d, False), cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"death_{d}", build_clean_death_frames(idle0, cw, ch, d, False), cw, ch)

    for act in ("idle", "move", "attack", "hit", "death"):
        e_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_e", cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"{act}_w", [flip_h(f, cw, ch) for f in e_frs], cw, ch)

    update_pivots_and_save("jiangshi", data, out_rgba, sw, sh)


# ============================================================================
# 5. ENEMY_WOLF (Fix move_s blob collapse, strip stray dots, clean pounce attacks)
# ============================================================================
def polish_wolf():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("enemy_wolf")
    out_rgba = bytearray(rgba)

    for d in ("s", "e", "n"):
        idle_frs = get_tag_frames(rgba, sw, data, tags, f"idle_{d}", cw, ch)
        if d == "e":
            # Strip stray white floating dots above wolf back (y < 31)
            idle_frs = [remove_floating_speckles(f, cw, ch, max_comp_size=14, only_above_y=32) for f in idle_frs]
        idle_frs = [clamp_sprite_inside_margin(f, cw, ch, 2) for f in idle_frs]
        for f in idle_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"idle_{d}", idle_frs, cw, ch)

        move_frs = get_tag_frames(rgba, sw, data, tags, f"move_{d}", cw, ch)
        if d == "s":
            # Replace collapsed dark-blob frames 2 & 3 cleanly from crisp stride frames 1 & 4 with natural trotting bob!
            clean1 = move_frs[1]
            clean4 = move_frs[4]
            move_frs[2] = warp_sprite(clean1, cw, ch, dx=-1.0, dy=-2.0, sx=0.98, sy=1.03)
            move_frs[3] = warp_sprite(clean4, cw, ch, dx=1.0, dy=-1.5, sx=1.02, sy=1.01)
        elif d == "e":
            move_frs = [remove_floating_speckles(f, cw, ch, max_comp_size=14, only_above_y=31) for f in move_frs]
        move_frs = [clamp_sprite_inside_margin(f, cw, ch, 2) for f in move_frs]
        for f in move_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"move_{d}", move_frs, cw, ch)

        idle0 = idle_frs[0]
        # Clean predatory pounce attack (4f, sleek organic curved slash, ZERO angular '>' boomerang, ZERO clipping)
        CLAW_CORE = (244, 242, 234, 240)
        CLAW_EDGE = (146, 162, 170, 220)
        CLAW_OUT  = (14, 18, 24, 230)
        atk_frs = []
        if d == "e":
            specs = [
                (-3.0,  2.0, 0.94, 0.94, -2.5),
                (+2.0, -4.0, 1.06, 0.96, +4.0),
                (+3.5, -1.0, 1.04, 0.98, +3.0),
                ( 0.0,  0.0, 1.00, 1.00,  0.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 1:
                    # Smooth organic upper-to-lower curved claw sweep (not sharp angular '>')
                    draw_curved_ribbon(fr, cw, ch, [(48, 25), (56, 30), (60, 39), (58, 48), (52, 53)], [1.4, 2.6, 2.8, 2.0, 1.0], CLAW_CORE, CLAW_EDGE, CLAW_OUT)
                elif fi == 2:
                    draw_curved_ribbon(fr, cw, ch, [(50, 29), (57, 36), (59, 44), (54, 51)], [1.2, 2.2, 2.0, 0.9], CLAW_CORE, CLAW_EDGE, None)
                    add_step_dust(fr, cw, ch, 14, 58, -1.0, (124, 132, 138, 150))
                fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)
        elif d == "s":
            specs = [
                (0.0,  2.5, 1.04, 0.92, 0.0),
                (0.0, -3.0, 1.06, 1.02, 0.0),
                (0.0,  1.0, 1.04, 0.96, 0.0),
                (0.0,  0.0, 1.00, 1.00, 0.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 1:
                    draw_curved_ribbon(fr, cw, ch, [(18, 42), (30, 52), (46, 46)], [1.6, 2.8, 1.4], CLAW_CORE, CLAW_EDGE, CLAW_OUT)
                elif fi == 2:
                    draw_curved_ribbon(fr, cw, ch, [(46, 42), (34, 53), (18, 47)], [1.4, 2.4, 1.2], CLAW_CORE, CLAW_EDGE, None)
                fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)
        else:  # 'n'
            specs = [
                (0.0,  2.0, 1.04, 0.93, 0.0),
                (0.0, -3.5, 1.04, 1.03, 0.0),
                (0.0, -0.5, 1.02, 0.98, 0.0),
                (0.0,  0.0, 1.00, 1.00, 0.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 1:
                    draw_curved_ribbon(fr, cw, ch, [(18, 22), (32, 12), (46, 20)], [1.6, 2.6, 1.4], CLAW_CORE, CLAW_EDGE, CLAW_OUT)
                fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)

        put_tag_frames(out_rgba, sw, data, tags, f"attack_{d}", atk_frs, cw, ch)
        hit_frs = [clamp_sprite_inside_margin(f, cw, ch, 1) for f in build_clean_hit_frames(idle0, cw, ch, d, False)]
        death_frs = [clamp_sprite_inside_margin(f, cw, ch, 2) for f in build_clean_death_frames(idle0, cw, ch, d, False)]
        put_tag_frames(out_rgba, sw, data, tags, f"hit_{d}", hit_frs, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"death_{d}", death_frs, cw, ch)

    for act in ("idle", "move", "attack", "hit", "death"):
        e_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_e", cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"{act}_w", [flip_h(f, cw, ch) for f in e_frs], cw, ch)

    update_pivots_and_save("enemy_wolf", data, out_rgba, sw, sh)


# ============================================================================
# 6. ENEMY_BOAR (Strip stray dots, clean lowered-tusk ram without checkerboard halo)
# ============================================================================
def polish_boar():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("enemy_boar")
    out_rgba = bytearray(rgba)

    for d in ("s", "e", "n"):
        idle_frs = get_tag_frames(rgba, sw, data, tags, f"idle_{d}", cw, ch)
        if d == "e":
            idle_frs = [remove_floating_speckles(f, cw, ch, max_comp_size=14, only_above_y=25) for f in idle_frs]
        idle_frs = [clamp_sprite_inside_margin(f, cw, ch, 1) for f in idle_frs]
        for f in idle_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"idle_{d}", idle_frs, cw, ch)

        move_frs = get_tag_frames(rgba, sw, data, tags, f"move_{d}", cw, ch)
        if d == "e":
            move_frs = [remove_floating_speckles(f, cw, ch, max_comp_size=14, only_above_y=24) for f in move_frs]
        move_frs = [clamp_sprite_inside_margin(f, cw, ch, 1) for f in move_frs]
        for f in move_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"move_{d}", move_frs, cw, ch)

        idle0 = idle_frs[0]
        WIND_CORE = (242, 236, 222, 245)
        WIND_EDGE = (182, 166, 134, 215)
        atk_frs = []
        if d == "e":
            # f0: paw ground & lower tusks | f1: explosive forward ram | f2: upward tusk gore | f3: settle
            specs = [
                (-2.5,  2.5, 0.94, 0.93, -2.5),
                (+2.5,  0.5, 1.05, 0.96, +4.5),
                (+3.0, -2.0, 1.03, 1.02, +3.0),
                ( 0.0,  0.0, 1.00, 1.00,  0.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 0:
                    add_step_dust(fr, cw, ch, 14, 59, -1.0, (164, 152, 130, 175))
                elif fi == 1:
                    # Crisp bone-wind gore streak ahead of tusks (NO checkerboard orange blob!)
                    draw_curved_ribbon(fr, cw, ch, [(50, 50), (59, 44), (61, 35)], [1.6, 2.8, 1.2], WIND_CORE, WIND_EDGE, None)
                    add_step_dust(fr, cw, ch, 10, 59, -1.0, (172, 160, 138, 185))
                elif fi == 2:
                    draw_curved_ribbon(fr, cw, ch, [(52, 46), (60, 36), (57, 26)], [1.4, 2.4, 1.0], WIND_CORE, WIND_EDGE, None)
                fr = clamp_sprite_inside_margin(fr, cw, ch, 1)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)
        elif d == "s":
            specs = [
                (0.0,  2.5, 1.05, 0.92, 0.0),
                (0.0,  1.0, 1.06, 0.96, 0.0),
                (0.0, -2.0, 1.02, 1.03, 0.0),
                (0.0,  0.0, 1.00, 1.00, 0.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 1:
                    draw_curved_ribbon(fr, cw, ch, [(18, 52), (32, 58), (46, 52)], [1.5, 2.8, 1.5], WIND_CORE, WIND_EDGE, None)
                fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)
        else:  # 'n'
            specs = [
                (0.0,  2.0, 1.04, 0.93, 0.0),
                (0.0, -2.5, 1.04, 1.02, 0.0),
                (0.0, -1.0, 1.02, 1.00, 0.0),
                (0.0,  0.0, 1.00, 1.00, 0.0),
            ]
            for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
                fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
                if fi == 1:
                    draw_curved_ribbon(fr, cw, ch, [(18, 22), (32, 14), (46, 22)], [1.4, 2.4, 1.4], WIND_CORE, WIND_EDGE, None)
                fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
                enforce_zero_vermilion(fr, cw, ch)
                atk_frs.append(fr)

        put_tag_frames(out_rgba, sw, data, tags, f"attack_{d}", atk_frs, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"hit_{d}", build_clean_hit_frames(idle0, cw, ch, d, False), cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"death_{d}", build_clean_death_frames(idle0, cw, ch, d, False), cw, ch)

    for act in ("idle", "move", "attack", "hit", "death"):
        e_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_e", cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"{act}_w", [flip_h(f, cw, ch) for f in e_frs], cw, ch)

    update_pivots_and_save("enemy_boar", data, out_rgba, sw, sh)


# ============================================================================
# 7. ENEMY_TREANT (Fix 45% squash & clipping in attack, enrich lumbering walk sway)
# ============================================================================
def polish_treant():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("enemy_treant")
    out_rgba = bytearray(rgba)

    SAGE_HI = (176, 206, 174, 245)
    SAGE_MD = (104, 136, 110, 235)
    OUTLINE = (16, 24, 20, 235)

    for d in ("s", "e", "n"):
        idle_frs = [clamp_sprite_inside_margin(f, cw, ch, 2) for f in get_tag_frames(rgba, sw, data, tags, f"idle_{d}", cw, ch)]
        for f in idle_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"idle_{d}", idle_frs, cw, ch)

        idle0 = idle_frs[0]
        # Richer lumbering root-step walk (6f): visible left/right trunk sway + heavy step squash!
        orig_move = get_tag_frames(rgba, sw, data, tags, f"move_{d}", cw, ch)
        sway_sh = [-2.2, -1.2, 0.0, 2.2, 1.2, 0.0]
        sway_dy = [0.0, -1.5, -2.0, 0.0, -1.5, -1.0]
        sway_sx = [1.02, 0.99, 0.98, 1.02, 0.99, 1.00]
        move_frs = []
        for fi in range(6):
            fr = warp_sprite(orig_move[fi], cw, ch, dy=sway_dy[fi], sx=sway_sx[fi], shear_x=sway_sh[fi])
            if fi in (0, 3):
                add_step_dust(fr, cw, ch, 32 + (-6 if fi == 0 else 6), 59, -1.0 if fi == 0 else 1.0, (118, 134, 116, 150))
            fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
            enforce_zero_vermilion(fr, cw, ch)
            move_frs.append(fr)
        put_tag_frames(out_rgba, sw, data, tags, f"move_{d}", move_frs, cw, ch)

        # Expressive rooted ground-slam attack (4f: bold canopy rear-back -> heavy slam + gnarled twin roots!)
        BARK_MD = (58, 72, 60, 248)
        atk_frs = []
        sh_dir = 1.0 if d == "e" else 0.0
        specs = [
            (-2.5 * sh_dir, -4.0, 0.94, 1.06, -4.8 * sh_dir),  # bold rear-back, canopy lifted high
            (+3.5 * sh_dir,  2.5, 1.08, 0.92, +6.0 * sh_dir),  # heavy rooted ground-slam with gnarled roots
            (+2.0 * sh_dir,  1.2, 1.04, 0.95, +3.5 * sh_dir),  # tremor & drifting leaves hold
            ( 0.0,           0.0, 1.00, 1.00,  0.0),           # settle
        ]
        for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
            fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
            if fi == 1:
                # Thick dark-bark-outlined gnarled roots bursting upward + falling canopy leaves within [3..60]
                if d == "e":
                    draw_curved_ribbon(fr, cw, ch, [(40, 58), (49, 49), (56, 36), (59, 27)], [3.8, 3.0, 2.2, 1.2], SAGE_MD, BARK_MD, OUTLINE)
                    draw_curved_ribbon(fr, cw, ch, [(45, 59), (54, 54), (60, 46)], [3.0, 2.2, 1.2], SAGE_HI, SAGE_MD, OUTLINE)
                    for lx, ly in [(52, 20), (58, 30), (46, 13), (56, 40)]:
                        set_px(fr, cw, ch, lx, ly, *SAGE_HI)
                        set_px(fr, cw, ch, lx + 1, ly, *SAGE_MD)
                else:
                    draw_curved_ribbon(fr, cw, ch, [(13, 58), (7, 46), (11, 34)], [3.4, 2.6, 1.3], SAGE_MD, BARK_MD, OUTLINE)
                    draw_curved_ribbon(fr, cw, ch, [(51, 58), (57, 46), (53, 34)], [3.4, 2.6, 1.3], SAGE_MD, BARK_MD, OUTLINE)
                add_step_dust(fr, cw, ch, 20, 59, -1.0, (124, 142, 120, 175))
                add_step_dust(fr, cw, ch, 44, 59,  1.0, (124, 142, 120, 175))
            elif fi == 2:
                if d == "e":
                    draw_curved_ribbon(fr, cw, ch, [(44, 58), (53, 50), (58, 40)], [2.8, 2.0, 1.0], SAGE_HI, SAGE_MD, OUTLINE)
                for lx, ly in [(16, 16), (48, 18), (32, 9), (54, 26)]:
                    set_px(fr, cw, ch, lx, ly, *SAGE_HI)
            fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
            enforce_zero_vermilion(fr, cw, ch)
            atk_frs.append(fr)

        put_tag_frames(out_rgba, sw, data, tags, f"attack_{d}", atk_frs, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"hit_{d}", build_clean_hit_frames(idle0, cw, ch, d, False), cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"death_{d}", build_clean_death_frames(idle0, cw, ch, d, False), cw, ch)

    for act in ("idle", "move", "attack", "hit", "death"):
        e_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_e", cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"{act}_w", [flip_h(f, cw, ch) for f in e_frs], cw, ch)

    update_pivots_and_save("enemy_treant", data, out_rgba, sw, sh)


# ============================================================================
# 8. ENEMY_SHANXIAO (Fix move_s frame 2 squeeze, clean roaring-leap attacks w/ eye gleam only)
# ============================================================================
def polish_shanxiao():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("enemy_shanxiao")
    out_rgba = bytearray(rgba)

    VERM_EYE = (242, 86, 58, 255)
    VERM_GLOW = (196, 46, 30, 215)

    for d in ("s", "e", "n"):
        idle_frs = [clamp_sprite_inside_margin(f, cw, ch, 2) for f in get_tag_frames(rgba, sw, data, tags, f"idle_{d}", cw, ch)]
        put_tag_frames(out_rgba, sw, data, tags, f"idle_{d}", idle_frs, cw, ch)

        move_frs = get_tag_frames(rgba, sw, data, tags, f"move_{d}", cw, ch)
        if d == "s":
            # Replace narrow accordion-squeezed frame 2 cleanly from broad-shouldered frame 1 with gorilla hop lift!
            move_frs[2] = warp_sprite(move_frs[1], cw, ch, dx=-1.5, dy=-2.5, sx=1.01, sy=1.02)
        move_frs = [clamp_sprite_inside_margin(f, cw, ch, 2) for f in move_frs]
        put_tag_frames(out_rgba, sw, data, tags, f"move_{d}", move_frs, cw, ch)

        idle0 = idle_frs[0]
        # Clean 4-frame roaring-leap ground-slam (authentic red eye gleam only, NO forehead '*' or foot pentagram!)
        atk_frs = []
        sh_dir = 1.0 if d == "e" else 0.0
        specs = [
            (-3.0 * sh_dir,  3.0, 1.04, 0.92, -3.0 * sh_dir),  # deep knuckle crouch coil
            (+2.0 * sh_dir, -6.5, 0.97, 1.04, +3.0 * sh_dir),  # fierce roaring leap raise
            (+4.5 * sh_dir,  2.5, 1.05, 0.93, +5.5 * sh_dir),  # crushing slam impact
            (+1.0 * sh_dir,  0.0, 1.00, 1.00, +1.0 * sh_dir),  # return to broad stance
        ]
        for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
            fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
            if fi in (1, 2):
                # Brighten ONLY Shanxiao's EXISTING authentic crimson eye pixels (never floating dots on neck/forehead!)
                for y in range(18, 46):
                    for x in range(28, 80):
                        o = (y * cw + x) * 4
                        if fr[o + 3] > 40:
                            r, g, b = fr[o], fr[o + 1], fr[o + 2]
                            if r >= 110 and (r - g) >= 35 and (r - b) >= 35:
                                fr[o] = 250
                                fr[o + 1] = min(110, g + 30)
                                fr[o + 2] = min(80, b + 18)
            if fi == 2:
                # Subtle dark-stone & crimson dust shock puffs at knuckles/feet within [4..91]
                add_step_dust(fr, cw, ch, 30, 89, -1.0, (148, 128, 122, 175))
                add_step_dust(fr, cw, ch, 66, 89,  1.0, (148, 128, 122, 175))
            atk_frs.append(clamp_sprite_inside_margin(fr, cw, ch, 3))

        put_tag_frames(out_rgba, sw, data, tags, f"attack_{d}", atk_frs, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"hit_{d}", build_clean_hit_frames(idle0, cw, ch, d, True), cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"death_{d}", build_clean_death_frames(idle0, cw, ch, d, True), cw, ch)

    for act in ("idle", "move", "attack", "hit", "death"):
        e_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_e", cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"{act}_w", [flip_h(f, cw, ch) for f in e_frs], cw, ch)

    update_pivots_and_save("enemy_shanxiao", data, out_rgba, sw, sh)


# ============================================================================
# 9. GHOST (Clean surging wail attacks without baked hollow white circle 'O')
# ============================================================================
def polish_ghost():
    data, sw, sh, rgba, cw, ch, tags = load_backup_sheet("ghost")
    out_rgba = bytearray(rgba)

    WISP_CORE = (232, 248, 242, 245)
    WISP_JADE = (132, 178, 166, 220)

    for d in ("s", "e", "n"):
        idle_frs = [clamp_sprite_inside_margin(f, cw, ch, 2) for f in get_tag_frames(rgba, sw, data, tags, f"idle_{d}", cw, ch)]
        for f in idle_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"idle_{d}", idle_frs, cw, ch)

        move_frs = [clamp_sprite_inside_margin(f, cw, ch, 2) for f in get_tag_frames(rgba, sw, data, tags, f"move_{d}", cw, ch)]
        for f in move_frs:
            enforce_zero_vermilion(f, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"move_{d}", move_frs, cw, ch)

        idle0 = idle_frs[0]
        # Expressive 4-frame eerie spectral wail & billowing lunge (ZERO baked white 'O' belly circle!)
        atk_frs = []
        sh_dir = 1.0 if d == "e" else 0.0
        specs = [
            (-3.0 * sh_dir, -2.0, 0.94, 1.04, -3.5 * sh_dir),
            (+4.5 * sh_dir, -3.8, 1.06, 0.95, +6.2 * sh_dir),
            (+5.0 * sh_dir, -2.5, 1.06, 0.95, +5.5 * sh_dir),
            (+1.0 * sh_dir, -0.5, 1.00, 1.00, +1.0 * sh_dir),
        ]
        for fi, (dx, dy, sx, sy, shx) in enumerate(specs):
            fr = warp_sprite(idle0, cw, ch, dx=dx, dy=dy, sx=sx, sy=sy, shear_x=shx)
            if fi in (1, 2):
                # Expressive drifting pale-jade wail arcs & trailing wisps
                if d == "e":
                    draw_curved_ribbon(fr, cw, ch, [(44, 22), (54, 24), (59, 32), (55, 42)], [1.4, 2.5, 2.4, 1.1], WISP_CORE, WISP_JADE, None)
                    draw_curved_ribbon(fr, cw, ch, [(46, 30), (54, 34), (53, 44)], [1.2, 2.0, 1.0], WISP_CORE, WISP_JADE, None)
                    if fi == 2:
                        for wx, wy in [(12, 24), (8, 34), (58, 20), (60, 42)]:
                            set_px(fr, cw, ch, wx, wy, *WISP_CORE)
                elif d == "s":
                    draw_curved_ribbon(fr, cw, ch, [(15, 34), (9, 43), (15, 53)], [1.6, 2.6, 1.2], WISP_CORE, WISP_JADE, None)
                    draw_curved_ribbon(fr, cw, ch, [(49, 34), (55, 43), (49, 53)], [1.6, 2.6, 1.2], WISP_CORE, WISP_JADE, None)
                else:
                    draw_curved_ribbon(fr, cw, ch, [(15, 26), (10, 17), (16, 10)], [1.5, 2.4, 1.1], WISP_CORE, WISP_JADE, None)
                    draw_curved_ribbon(fr, cw, ch, [(49, 26), (54, 17), (48, 10)], [1.5, 2.4, 1.1], WISP_CORE, WISP_JADE, None)
            fr = clamp_sprite_inside_margin(fr, cw, ch, 2)
            enforce_zero_vermilion(fr, cw, ch)
            atk_frs.append(fr)

        put_tag_frames(out_rgba, sw, data, tags, f"attack_{d}", atk_frs, cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"hit_{d}", build_clean_hit_frames(idle0, cw, ch, d, False), cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"death_{d}", build_clean_death_frames(idle0, cw, ch, d, False), cw, ch)

    for act in ("idle", "move", "attack", "hit", "death"):
        e_frs = get_tag_frames(out_rgba, sw, data, tags, f"{act}_e", cw, ch)
        put_tag_frames(out_rgba, sw, data, tags, f"{act}_w", [flip_h(f, cw, ch) for f in e_frs], cw, ch)

    update_pivots_and_save("ghost", data, out_rgba, sw, sh)


# ============================================================================
# 10. CEL_MANIFEST METADATA SYNC (jiangshi allow_vermilion=false + measured effective_height_px)
# ============================================================================
def update_cel_manifest():
    manifest_path = os.path.join(OUT_DIR, "cel_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    for actor in manifest["actors"]:
        key = actor["key"]
        # Strict Ink Night Zero-Vermilion Palette Lock: ONLY shanxiao & boss_magistrate allow vermilion!
        actor["allow_vermilion"] = key in ("shanxiao", "boss_magistrate")

        # Measure real idle_s height * scale accurately
        png_path = os.path.join(OUT_DIR, actor["file"])
        json_path = os.path.join(OUT_DIR, actor["json_file"])
        with open(json_path, "r", encoding="utf-8") as jf:
            doc = json.load(jf)
        sw, sh, rgba = read_png_rgba(png_path)
        cw = int(doc["frames"][0]["frame"]["w"])
        ch = int(doc["frames"][0]["frame"]["h"])
        idle_s_tag = next((t for t in doc["meta"]["frameTags"] if t["name"] == "idle_s"), doc["meta"]["frameTags"][0])
        fr = doc["frames"][int(idle_s_tag["from"])]["frame"]
        cell = crop_cell(rgba, sw, int(fr["x"]), int(fr["y"]), cw, ch)
        _, miny, _, maxy, _, _ = get_bbox(cell, cw, ch)
        vis_h = max(1, maxy - miny + 1)
        actor["effective_height_px"] = round(vis_h * float(actor.get("scale", 1.0)), 1)

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"[OK] Synced {manifest_path} (Zero-Vermilion lock + accurate effective_height_px)")


def main():
    polish_player_mortal()
    polish_player_dan()
    polish_boss_magistrate()
    polish_jiangshi()
    polish_wolf()
    polish_boar()
    polish_treant()
    polish_shanxiao()
    polish_ghost()
    update_cel_manifest()
    print("\n=== ALL 10 CHARACTERS POLISHED SUCCESSFULLY ===")


if __name__ == "__main__":
    main()
