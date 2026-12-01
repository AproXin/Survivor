extends RefCounted
class_name InkCombatVfx

# All-character layered ink-wash attack VFX renderer for Godot 4.7.2 (GL Compatibility).
# Palette discipline:
#   - Playable heroes (mortal / sheng / dan) and normal enemies (wolf / boar / treant / ghost / jiangshi / wisp_caster)
#     NEVER use vermilion; they use amber, bone, sage, grey, and deep ink.
#   - Vermilion is reserved exclusively for Boss (boss_magistrate), Elites (shanxiao / elite_*), Punisher, and Taboos.

static func _ease_out_cubic(t: float) -> float:
	var c: float = clampf(t, 0.0, 1.0)
	var inv: float = 1.0 - c
	return 1.0 - inv * inv * inv

static func _ease_out_quad(t: float) -> float:
	var c: float = clampf(t, 0.0, 1.0)
	return 1.0 - (1.0 - c) * (1.0 - c)

static func _draw_tapered_ribbon(canvas: CanvasItem, spine: PackedVector2Array, half_widths: PackedFloat32Array, fill_col: Color, outline_col: Color = Color(0, 0, 0, 0), outline_w: float = 1.2) -> void:
	var n: int = spine.size()
	if n < 2 or half_widths.size() < n:
		return
	var left_pts: PackedVector2Array = PackedVector2Array()
	var right_pts: PackedVector2Array = PackedVector2Array()
	for i in range(n):
		var tangent: Vector2
		if i == 0:
			tangent = spine[1] - spine[0]
		elif i == n - 1:
			tangent = spine[n - 1] - spine[n - 2]
		else:
			tangent = spine[i + 1] - spine[i - 1]
		if tangent.length_squared() <= 0.0001:
			tangent = Vector2.RIGHT
		else:
			tangent = tangent.normalized()
		var normal: Vector2 = Vector2(-tangent.y, tangent.x)
		var hw: float = maxf(0.25, half_widths[i])
		left_pts.append(spine[i] + normal * hw)
		right_pts.append(spine[i] - normal * hw)
	var poly: PackedVector2Array = PackedVector2Array()
	for i in range(n):
		poly.append(left_pts[i])
	for i in range(n - 1, -1, -1):
		poly.append(right_pts[i])
	if poly.size() >= 3:
		canvas.draw_colored_polygon(poly, fill_col)
		if outline_col.a > 0.01:
			var closed: PackedVector2Array = PackedVector2Array(poly)
			closed.append(poly[0])
			canvas.draw_polyline(closed, outline_col, outline_w, true)

static func _draw_cross_spark(canvas: CanvasItem, center: Vector2, radius: float, rot: float, col: Color, core_col: Color) -> void:
	var arm_long: float = radius
	var arm_short: float = radius * 0.24
	var poly: PackedVector2Array = PackedVector2Array()
	for i in range(8):
		var a: float = rot + float(i) * (PI * 0.25)
		var r: float = arm_long if (i % 2 == 0) else arm_short
		poly.append(center + Vector2(cos(a), sin(a)) * r)
	canvas.draw_colored_polygon(poly, col)
	canvas.draw_circle(center, maxf(1.5, radius * 0.20), core_col)

static func _draw_brush_arc(canvas: CanvasItem, center: Vector2, radius: float, a0: float, a1: float, thickness: float, fill_col: Color, outline_col: Color = Color(0, 0, 0, 0), steps: int = 18, wobble_amp: float = 0.0, wobble_phase: float = 0.0) -> void:
	if steps < 4 or radius <= 1.0:
		return
	var spine: PackedVector2Array = PackedVector2Array()
	var widths: PackedFloat32Array = PackedFloat32Array()
	for i in range(steps + 1):
		var frac: float = float(i) / float(steps)
		var ang: float = lerpf(a0, a1, frac)
		var r_mod: float = radius + sin(frac * PI * 3.0 + wobble_phase) * wobble_amp
		spine.append(center + Vector2(cos(ang), sin(ang)) * r_mod)
		var taper: float = sin(frac * PI)
		widths.append(thickness * 0.5 * (0.18 + 0.82 * pow(taper, 0.75)))
	_draw_tapered_ribbon(canvas, spine, widths, fill_col, outline_col, 1.3)

# --- Character Attack Body-Motion Helper (Strict Uniform 1:1 Scale · Zero Stretch/Squash Drift) ---
static func compute_attack_body_motion(anim_remaining: float, anim_duration: float, aim_dir: Vector2, style: String, is_moving: bool = false) -> Dictionary:
	if anim_remaining <= 0.0 or anim_duration <= 0.001:
		return {"offset": Vector2.ZERO, "scale": Vector2.ONE}
	var progress: float = clampf(1.0 - anim_remaining / anim_duration, 0.0, 1.0)
	var dir_n: Vector2 = aim_dir.normalized() if aim_dir.length_squared() > 0.001 else Vector2.RIGHT
	# Multi-directional Cel-Ink sprites already contain hand-drawn attack silhouettes;
	# lock scale strictly to Vector2.ONE and damp positional nudge while moving to prevent anchor drift.
	var move_damp: float = 0.35 if is_moving else 1.0
	var lunge_px: float = 0.0
	if style == "sheng":
		if progress < 0.16:
			var k: float = progress / 0.16
			lunge_px = -1.8 * k
		elif progress < 0.46:
			var k2: float = _ease_out_cubic((progress - 0.16) / 0.30)
			lunge_px = lerpf(-1.8, 4.6, k2)
		else:
			var k3: float = _ease_out_quad((progress - 0.46) / 0.54)
			lunge_px = lerpf(4.6, 0.0, k3)
	elif style == "dan":
		var arc_wave: float = sin(progress * PI)
		lunge_px = arc_wave * 3.2
	elif style == "lantern_fireball" or style == "lantern_cone":
		if progress < 0.22:
			var k: float = progress / 0.22
			lunge_px = -1.5 * k
		else:
			var k2: float = (progress - 0.22) / 0.78
			lunge_px = sin(k2 * PI) * 3.6
	else:
		var p: float = sin(progress * PI)
		lunge_px = p * 4.5
	return {"offset": dir_n * (lunge_px * move_damp), "scale": Vector2.ONE}

# --- Ground Telegraphs & AoE Formations (Kind-Aware!) ---
static func draw_ground_aoe(canvas: CanvasItem, aoe: Dictionary, palette: Dictionary, visual_time: float, title_font: Font) -> void:
	var ap: Vector2 = aoe.get("pos", Vector2.ZERO)
	var ar: float = float(aoe.get("radius", 70.0))
	var max_c: float = maxf(0.01, float(aoe.get("max_charge", 1.0)))
	var charge: float = float(aoe.get("charge", 0.0))
	var u: float = 1.0 - clampf(charge / max_c, 0.0, 1.0)
	var kind: String = str(aoe.get("kind", "boss_seal"))

	if kind == "treant_roots":
		# Daytime Treant root eruption: organic sage-green & dark ink ONLY (ZERO vermilion!)
		var sage_dark: Color = palette.get("sage_dark", Color("#49554F"))
		var sage_mid: Color = palette.get("sage_mid", Color("#6E7F74"))
		var sage_light: Color = palette.get("sage_light", Color("#93A894"))
		var ink_deep: Color = palette.get("ink_deep", Color("#06090B"))
		var bone_dark: Color = palette.get("bone_dark", Color("#B9B09A"))
		canvas.draw_circle(ap, ar * (0.35 + u * 0.65), Color(sage_dark, 0.18 + u * 0.22))
		canvas.draw_arc(ap, ar, 0.0, TAU, 36, Color(sage_light, 0.45 + u * 0.45), 2.0 + u * 1.5, true)
		canvas.draw_arc(ap, ar * maxf(0.12, u), 0.0, TAU, 28, Color(bone_dark, 0.35 + u * 0.45), 1.6, true)
		# 8 creeping thorny root tendrils growing from rim toward center
		for k in range(8):
			var base_a: float = float(k) * (TAU / 8.0) + sin(visual_time * 2.4 + float(k)) * 0.08
			var dir_v: Vector2 = Vector2(cos(base_a), sin(base_a))
			var perp_v: Vector2 = Vector2(-dir_v.y, dir_v.x)
			var root_len: float = ar * (0.28 + u * 0.68)
			var p0: Vector2 = ap + dir_v * ar
			var p1: Vector2 = ap + dir_v * (ar - root_len * 0.48) + perp_v * (sin(float(k) * 2.1 + visual_time * 6.0) * 8.0)
			var p2: Vector2 = ap + dir_v * (ar - root_len)
			var spine: PackedVector2Array = PackedVector2Array([p0, p1, p2])
			var widths: PackedFloat32Array = PackedFloat32Array([3.8, 2.4, 0.8])
			_draw_tapered_ribbon(canvas, spine, widths, Color(sage_mid, 0.65 + u * 0.30), Color(ink_deep, 0.70), 1.0)
			# Small thorn tick
			var thorn_tip: Vector2 = p1 + perp_v * (7.0 if (k % 2 == 0) else -7.0)
			canvas.draw_line(p1, thorn_tip, Color(sage_light, 0.60 + u * 0.35), 1.5)
	elif kind == "shanxiao_slam":
		# Forest Elite Shanxiao leaping ground slam: dark ink fissures + vermilion elite perimeter
		var vermilion: Color = palette.get("vermilion", Color("#C8402A"))
		var vermilion_bright: Color = palette.get("vermilion_bright", Color("#E4654A"))
		var ink_deep: Color = palette.get("ink_deep", Color("#06090B"))
		var bone: Color = palette.get("bone", Color("#EDE6D6"))
		canvas.draw_circle(ap, ar * (0.25 + u * 0.75), Color(ink_deep, 0.32 + u * 0.25))
		canvas.draw_circle(ap, ar * u, Color(vermilion, 0.14 + u * 0.22))
		canvas.draw_arc(ap, ar, 0.0, TAU, 40, Color(vermilion_bright, 0.55 + u * 0.40), 2.6, true)
		# Shrinking airborne shadow ring indicating impact timing
		var drop_r: float = ar * (1.25 - u * 0.92)
		canvas.draw_arc(ap, maxf(8.0, drop_r), 0.0, TAU, 32, Color(bone, 0.45 + u * 0.45), 2.0, true)
		# Radial fracture cracks growing outward
		for k in range(6):
			var ang: float = float(k) * (TAU / 6.0) + 0.32
			var d_vec: Vector2 = Vector2(cos(ang), sin(ang))
			var p_vec: Vector2 = Vector2(-d_vec.y, d_vec.x)
			var reach: float = ar * (0.25 + u * 0.72)
			var mid_p: Vector2 = ap + d_vec * (reach * 0.52) + p_vec * (6.0 if (k % 2 == 0) else -6.0)
			var end_p: Vector2 = ap + d_vec * reach
			canvas.draw_line(ap, mid_p, Color(ink_deep, 0.85), 3.0)
			canvas.draw_line(mid_p, end_p, Color(vermilion, 0.55 + u * 0.40), 1.8)
	else:
		# Boss Paper Judge "朱笔点卯" Vermilion Seal Formation
		var vermilion: Color = palette.get("vermilion", Color("#C8402A"))
		var vermilion_bright: Color = palette.get("vermilion_bright", Color("#E4654A"))
		var vermilion_dark: Color = palette.get("vermilion_dark", Color("#7C1E10"))
		var bone_bright: Color = palette.get("bone_bright", Color("#FAF6EA"))
		canvas.draw_circle(ap, ar * u, Color(vermilion, 0.16 + u * 0.26))
		canvas.draw_arc(ap, ar, 0.0, TAU, 44, Color(vermilion_bright, 0.85), 2.6, true)
		canvas.draw_arc(ap, ar * 0.84, 0.0, TAU, 36, Color(vermilion_dark, 0.65), 1.6, true)
		# Rotating 8-segment outer calligraphy rune ticks
		var rot: float = visual_time * 1.45 + u * 2.2
		for k in range(8):
			var seg_a: float = rot + float(k) * (TAU / 8.0)
			var p_in: Vector2 = ap + Vector2(cos(seg_a), sin(seg_a)) * (ar * 0.84)
			var p_out: Vector2 = ap + Vector2(cos(seg_a), sin(seg_a)) * (ar * 1.06)
			canvas.draw_line(p_in, p_out, Color(vermilion_bright, 0.75 + u * 0.25), 2.2)
		# Sweeping charging progress arc
		canvas.draw_arc(ap, ar * 0.92, -PI * 0.5, -PI * 0.5 + TAU * u, 36, Color(bone_bright, 0.70 * u), 2.2, true)
		# Falling vermilion brush-stroke telegraph during final 35% of charge
		if u > 0.65:
			var drop_u: float = (u - 0.65) / 0.35
			var drop_y: float = lerpf(-95.0, -8.0, _ease_out_cubic(drop_u))
			canvas.draw_line(ap + Vector2(0.0, drop_y - 34.0), ap + Vector2(0.0, drop_y), Color(vermilion_bright, 0.88), 5.0 * (1.0 - drop_u * 0.35))
			canvas.draw_circle(ap + Vector2(0.0, drop_y), 5.0, bone_bright)
		var glyph_scale: float = 0.85 + u * 0.30
		canvas.draw_string(title_font, ap + Vector2(-13.0, 10.0), "敕", HORIZONTAL_ALIGNMENT_LEFT, -1, int(28.0 * glyph_scale), Color(vermilion_bright, 0.68 + u * 0.32))

# --- Boar Charge Telegraph Lane (Drawn on ground before actors) ---
static func draw_enemy_ground_telegraphs(canvas: CanvasItem, enemies: Array, palette: Dictionary, visual_time: float) -> void:
	var amber: Color = palette.get("amber", Color("#E8B34A"))
	var bone: Color = palette.get("bone", Color("#EDE6D6"))
	var ink_deep: Color = palette.get("ink_deep", Color("#06090B"))
	for raw_e in enemies:
		if typeof(raw_e) != TYPE_DICTIONARY:
			continue
		var enemy: Dictionary = raw_e
		var kind: String = str(enemy.get("kind", ""))
		if kind == "boar":
			var windup: float = float(enemy.get("charge_windup", 0.0))
			var c_act: float = float(enemy.get("charge_active", 0.0))
			var pos: Vector2 = enemy.get("pos", Vector2.ZERO)
			var cdir: Vector2 = enemy.get("charge_dir", Vector2.RIGHT)
			if cdir.length_squared() <= 0.001:
				cdir = Vector2.RIGHT
			else:
				cdir = cdir.normalized()
			var perp: Vector2 = Vector2(-cdir.y, cdir.x)
			if windup > 0.0:
				var u: float = 1.0 - clampf(windup / 0.38, 0.0, 1.0)
				var lane_len: float = 165.0 * (0.45 + 0.55 * u)
				var lane_hw: float = 20.0
				var p0: Vector2 = pos + cdir * 16.0
				var p1: Vector2 = pos + cdir * lane_len
				var poly: PackedVector2Array = PackedVector2Array([
					p0 + perp * lane_hw,
					p1 + perp * lane_hw,
					p1 - perp * lane_hw,
					p0 - perp * lane_hw,
				])
				canvas.draw_colored_polygon(poly, Color(amber, 0.10 + u * 0.14))
				canvas.draw_line(p0 + perp * lane_hw, p1 + perp * lane_hw, Color(bone, 0.45 + u * 0.40), 1.8)
				canvas.draw_line(p0 - perp * lane_hw, p1 - perp * lane_hw, Color(bone, 0.45 + u * 0.40), 1.8)
				# Moving directional chevrons along the rush lane (ZERO vermilion!)
				for c_i in range(3):
					var cf: float = fmod(float(c_i) * 0.33 + visual_time * 2.6, 1.0)
					var cp: Vector2 = p0.lerp(p1, cf)
					canvas.draw_line(cp - cdir * 9.0 + perp * 11.0, cp + cdir * 5.0, Color(amber, 0.72 * (1.0 - cf * 0.4)), 2.2)
					canvas.draw_line(cp - cdir * 9.0 - perp * 11.0, cp + cdir * 5.0, Color(amber, 0.72 * (1.0 - cf * 0.4)), 2.2)
			elif c_act > 0.0:
				# High-speed boar ramming wind-prow cone
				var prow: Vector2 = pos + cdir * 26.0
				var wing_l: Vector2 = pos - cdir * 12.0 + perp * 26.0
				var wing_r: Vector2 = pos - cdir * 12.0 - perp * 26.0
				canvas.draw_polyline(PackedVector2Array([wing_l, prow, wing_r]), Color(bone, 0.82), 3.0, true)
				canvas.draw_polyline(PackedVector2Array([wing_l - cdir * 8.0, prow - cdir * 6.0, wing_r - cdir * 8.0]), Color(amber, 0.52), 2.0, true)
				canvas.draw_circle(pos - cdir * 16.0, 8.0, Color(ink_deep, 0.30))

# --- Enemy Projectiles (Kind-Aware: Ghost Wisp Orbs vs Boss Calligraphy Talismans) ---
static func draw_enemy_bullet(canvas: CanvasItem, eb: Dictionary, palette: Dictionary, visual_time: float) -> void:
	var bp: Vector2 = eb.get("pos", Vector2.ZERO)
	var bv: Vector2 = eb.get("vel", Vector2.RIGHT)
	var br: float = float(eb.get("radius", 7.0))
	var kind: String = str(eb.get("kind", ""))
	var bc: Color = eb.get("color", palette.get("sage_light", Color("#93A894")))
	var bone_bright: Color = palette.get("bone_bright", Color("#FAF6EA"))
	var ink_deep: Color = palette.get("ink_deep", Color("#06090B"))
	var dir_n: Vector2 = bv.normalized() if bv.length_squared() > 0.01 else Vector2.RIGHT
	var perp: Vector2 = Vector2(-dir_n.y, dir_n.x)

	if kind == "boss_ink_orb":
		var vermilion: Color = palette.get("vermilion", Color("#C8402A"))
		var vermilion_bright: Color = palette.get("vermilion_bright", Color("#E4654A"))
		# Calligraphic ink-flame tail streaming behind orb
		var spine: PackedVector2Array = PackedVector2Array()
		var widths: PackedFloat32Array = PackedFloat32Array()
		for s in range(6):
			var frac: float = float(s) / 5.0
			var wave: float = sin(visual_time * 16.0 + frac * 5.0 + bp.x * 0.05) * 4.2 * frac
			spine.append(bp - dir_n * (frac * br * 3.6) + perp * wave)
			widths.append(br * (0.95 - frac * 0.80))
		_draw_tapered_ribbon(canvas, spine, widths, Color(vermilion, 0.42))
		# Outer ink halo + rotating talisman diamond core
		canvas.draw_circle(bp, br * 1.9, Color(vermilion, 0.20))
		canvas.draw_circle(bp, br * 1.15, Color(ink_deep, 0.85))
		var rot: float = visual_time * 7.5
		var diamond: PackedVector2Array = PackedVector2Array()
		for k in range(4):
			var a: float = rot + float(k) * (PI * 0.5)
			diamond.append(bp + Vector2(cos(a), sin(a)) * (br * 1.05))
		canvas.draw_colored_polygon(diamond, vermilion_bright)
		canvas.draw_circle(bp, br * 0.42, bone_bright)
	else:
		# Ghostly cold wisp orb (sage-bone, ZERO vermilion!)
		var sage_mid: Color = palette.get("sage_mid", Color("#6E7F74"))
		var spine_w: PackedVector2Array = PackedVector2Array()
		var widths_w: PackedFloat32Array = PackedFloat32Array()
		for s in range(5):
			var frac: float = float(s) / 4.0
			var wave: float = sin(visual_time * 12.0 + frac * 4.5 + bp.y * 0.06) * 3.5 * frac
			spine_w.append(bp - dir_n * (frac * br * 3.2) + perp * wave)
			widths_w.append(br * (0.85 - frac * 0.72))
		_draw_tapered_ribbon(canvas, spine_w, widths_w, Color(sage_mid, 0.46))
		canvas.draw_circle(bp, br * 2.0, Color(bc, 0.18))
		canvas.draw_circle(bp, br, bc)
		canvas.draw_circle(bp, br * 0.48, bone_bright)
		# 2 orbiting mini-wisps
		for k in range(2):
			var oa: float = visual_time * 6.0 + float(k) * PI
			canvas.draw_circle(bp + Vector2(cos(oa), sin(oa)) * (br * 1.35), 2.1, Color(bone_bright, 0.75))

# --- Player Lantern Single-Target Fireball Projectile (ZERO vermilion!) ---
static func draw_lantern_projectile(canvas: CanvasItem, projectile: Dictionary, palette: Dictionary, visual_time: float = 0.0) -> void:
	var amber_dark: Color = palette.get("amber_dark", Color("#B97F22"))
	var amber: Color = palette.get("amber", Color("#E8B34A"))
	var amber_bright: Color = palette.get("amber_bright", Color("#F5D98A"))
	var bone_bright: Color = palette.get("bone_bright", Color("#FAF6EA"))
	var p_kind: String = str(projectile.get("kind", "lantern_fireball"))
	if p_kind == "lantern_fireball":
		var pos: Vector2 = projectile.get("pos", Vector2.ZERO)
		var dir_v: Vector2 = projectile.get("dir", Vector2.RIGHT)
		if dir_v.length_squared() <= 0.001:
			dir_v = Vector2.RIGHT
		else:
			dir_v = dir_v.normalized()
		var perp: Vector2 = Vector2(-dir_v.y, dir_v.x)
		var br: float = float(projectile.get("radius", 11.0))
		var pulse: float = 1.0 + 0.14 * sin(visual_time * 24.0 + pos.x * 0.05)

		# Tapered ink-amber calligraphic flame comet tail
		var trail_arr: Array = projectile.get("trail", [])
		var spine: PackedVector2Array = PackedVector2Array()
		var outer_w: PackedFloat32Array = PackedFloat32Array()
		var inner_w: PackedFloat32Array = PackedFloat32Array()
		if trail_arr.size() >= 2:
			var n: int = trail_arr.size()
			for i in range(n):
				var frac: float = float(i) / float(max(1, n - 1))
				var tp: Vector2 = trail_arr[i]
				var sway: float = sin(visual_time * 18.0 - frac * 5.0) * (1.0 - frac) * 3.8
				spine.append(tp + perp * sway)
				outer_w.append(1.5 + frac * br * 1.18)
				inner_w.append(0.7 + frac * br * 0.56)
		else:
			for s in range(6):
				var frac: float = float(s) / 5.0
				var back_d: float = (1.0 - frac) * (br * 4.2)
				var sway: float = sin(visual_time * 18.0 + frac * 5.0) * (1.0 - frac) * 4.0
				spine.append(pos - dir_v * back_d + perp * sway)
				outer_w.append(1.5 + frac * br * 1.18)
				inner_w.append(0.7 + frac * br * 0.56)
		_draw_tapered_ribbon(canvas, spine, outer_w, Color(amber_dark, 0.58))
		_draw_tapered_ribbon(canvas, spine, inner_w, Color(amber_bright, 0.90))

		# Peeling golden ember sparks along comet wake
		for k in range(3):
			var ek: float = float(k + 1)
			var back_p: Vector2 = pos - dir_v * (br * (1.4 + ek * 1.15)) + perp * (sin(visual_time * 15.0 + ek * 2.4) * (4.0 + ek * 2.2))
			canvas.draw_circle(back_p, maxf(1.4, 3.2 - ek * 0.6), Color(amber_bright, 0.85 - ek * 0.18))

		# Layered blazing fireball core (amber outer glow -> flickering petals -> hot bone center)
		canvas.draw_circle(pos, br * 2.35 * pulse, Color(amber, 0.20))
		canvas.draw_circle(pos, br * 1.48 * pulse, Color(amber_dark, 0.52))
		# 3 trailing flame lick tongues hugging the orb
		for f_i in range(-1, 2):
			var lick_tip: Vector2 = pos - dir_v * (br * 1.85) + perp * (float(f_i) * br * 0.72)
			var lick_poly: PackedVector2Array = PackedVector2Array([
				pos + dir_v * (br * 0.55) + perp * (float(f_i) * br * 0.25),
				pos + perp * (float(f_i) * br * 0.95),
				lick_tip,
				pos - dir_v * (br * 0.4),
			])
			canvas.draw_colored_polygon(lick_poly, Color(amber, 0.72))
		canvas.draw_circle(pos, br * 1.02 * pulse, Color(amber_bright, 0.96))
		canvas.draw_circle(pos + dir_v * (br * 0.16), br * 0.54, Color(bone_bright, 1.0))
		return

	# Legacy curved orb fallback
	var from_p: Vector2 = projectile.get("from", Vector2.ZERO)
	var to_p: Vector2 = projectile.get("to", Vector2.ZERO)
	var max_l: float = maxf(0.01, float(projectile.get("max_life", 0.22)))
	var life: float = float(projectile.get("life", 0.0))
	var t: float = 1.0 - clampf(life / max_l, 0.0, 1.0)
	var alpha: float = clampf(1.0 - t * 0.78, 0.0, 1.0)
	var head_p: Vector2 = from_p.lerp(to_p, _ease_out_quad(minf(1.0, t * 1.35)))
	canvas.draw_circle(head_p, 11.5 * alpha, Color(amber, 0.26 * alpha))
	canvas.draw_circle(head_p, 5.2 * alpha, Color(amber_bright, 0.95 * alpha))
	canvas.draw_circle(head_p, 2.4 * alpha, Color(bone_bright, alpha))

# --- Primary Slash & Skill VFX Dispatcher ---
static func draw_slash(canvas: CanvasItem, slash: Dictionary, palette: Dictionary, visual_time: float) -> void:
	var pos: Vector2 = slash.get("pos", Vector2.ZERO)
	var max_l: float = maxf(0.01, float(slash.get("max_life", 0.26)))
	var life: float = float(slash.get("life", 0.0))
	var u: float = 1.0 - clampf(life / max_l, 0.0, 1.0)
	var alpha: float = clampf(1.0 - u, 0.0, 1.0)
	var face_kind: String = str(slash.get("face", "dan"))

	var ink_deep: Color = palette.get("ink_deep", Color("#06090B"))
	var ink_slate: Color = palette.get("ink_slate", Color("#1C2A30"))
	var grey_mid: Color = palette.get("grey_mid", Color("#5C6B6B"))
	var grey_light: Color = palette.get("grey_light", Color("#8A9A94"))
	var sage_dark: Color = palette.get("sage_dark", Color("#49554F"))
	var sage_mid: Color = palette.get("sage_mid", Color("#6E7F74"))
	var sage_light: Color = palette.get("sage_light", Color("#93A894"))
	var bone: Color = palette.get("bone", Color("#EDE6D6"))
	var bone_bright: Color = palette.get("bone_bright", Color("#FAF6EA"))
	var amber_dark: Color = palette.get("amber_dark", Color("#B97F22"))
	var amber: Color = palette.get("amber", Color("#E8B34A"))
	var amber_bright: Color = palette.get("amber_bright", Color("#F5D98A"))
	var vermilion: Color = palette.get("vermilion", Color("#C8402A"))
	var vermilion_bright: Color = palette.get("vermilion_bright", Color("#E4654A"))

	match face_kind:
		"lantern_cast":
			# 提灯少年 · 提灯火球发射灯口聚焰环与前冲火星（零朱砂）
			var ang_c: float = float(slash.get("angle", 0.0))
			var base_rc: float = float(slash.get("radius", 26.0))
			var eu_c: float = _ease_out_cubic(u)
			var dir_c: Vector2 = Vector2(cos(ang_c), sin(ang_c))
			var r_ring: float = base_rc * (0.35 + eu_c * 0.85)
			canvas.draw_circle(pos, r_ring * 0.72, Color(amber, 0.24 * alpha))
			canvas.draw_arc(pos, r_ring, 0.0, TAU, 24, Color(amber_bright, 0.90 * alpha), 3.2 * alpha + 0.8, true)
			_draw_brush_arc(canvas, pos, r_ring * 1.12, ang_c - 0.82, ang_c + 0.82, 6.5 * alpha + 1.2, Color(amber_bright, 0.92 * alpha), Color(amber_dark, 0.50 * alpha), 12)
			_draw_cross_spark(canvas, pos + dir_c * (6.0 + eu_c * 10.0), 10.0 * alpha + 2.0, ang_c, Color(amber_bright, 0.92 * alpha), Color(bone_bright, alpha))

		"lantern_cone":
			# Legacy lantern cone fallback (warm amber, zero vermilion)
			var ang_l: float = float(slash.get("angle", 0.0))
			var cone_h: float = float(slash.get("cone_rad", deg_to_rad(120.0))) * 0.5
			var base_r: float = float(slash.get("radius", 105.0))
			var r_front: float = base_r * (0.42 + _ease_out_cubic(u) * 0.66)
			_draw_brush_arc(canvas, pos, r_front, ang_l - cone_h, ang_l + cone_h, 12.0 * alpha + 2.0, Color(amber, 0.65 * alpha), Color(amber_dark, 0.45 * alpha), 18)

		"sheng":
			# 武生 · 净面快剑: 3-phase seamless hilt-anchored thrust (0-20% hilt glint -> 8-68% unbroken dragon lance -> 52-100% crisp dissipate)
			var ang_s: float = float(slash.get("angle", 0.0))
			var r_s: float = float(slash.get("radius", 135.0))
			var dir_s: Vector2 = Vector2(cos(ang_s), sin(ang_s))
			var perp_s: Vector2 = Vector2(-dir_s.y, dir_s.x)
			var hand_off: Vector2 = slash.get("hand_offset", Vector2(0.0, -14.0))
			var hilt_pos: Vector2 = pos + hand_off + dir_s * 14.0

			# Phase 1 (0% -> 20%): Iaijutsu hilt gather flash bridging seamlessly into thrust emergence
			if u < 0.22:
				var gp: float = clampf(u / 0.22, 0.0, 1.0)
				var ga: float = sin(gp * PI)
				canvas.draw_arc(hilt_pos, lerpf(19.0, 4.0, gp), 0.0, TAU, 18, Color(bone_bright, 0.82 * ga), 2.2, true)
				_draw_cross_spark(canvas, hilt_pos, 16.0 * ga + 3.0, ang_s, Color(bone, 0.90 * ga), Color(bone_bright, ga))

			# Phase 2 & 3 (8% -> 100%): Unbroken hilt-connected lance -> smooth follow-through sweep
			if u >= 0.08:
				var thrust_u: float = clampf((u - 0.08) / 0.34, 0.0, 1.0)
				var eu_s: float = _ease_out_cubic(thrust_u)
				var enter_a: float = clampf((u - 0.08) / 0.09, 0.0, 1.0)
				var exit_a: float = 1.0 - pow(clampf((u - 0.56) / 0.44, 0.0, 1.0), 1.35)
				var beam_a: float = enter_a * exit_a
				if beam_a > 0.01:
					var head_dist: float = r_s * (0.24 + eu_s * 0.84)
					var tail_u: float = clampf((u - 0.50) / 0.50, 0.0, 1.0)
					var tail_dist: float = head_dist * _ease_out_quad(tail_u) * 0.62
					var start_p: Vector2 = hilt_pos + dir_s * tail_dist
					var mid_p: Vector2 = hilt_pos + dir_s * lerpf(tail_dist, head_dist, 0.58)
					var tip_p: Vector2 = hilt_pos + dir_s * head_dist

					# Sword-hilt collar glow while beam is rooted at sword hand
					if tail_u < 0.45:
						var collar_a: float = beam_a * (1.0 - tail_u / 0.45)
						canvas.draw_circle(hilt_pos + dir_s * 4.0, 7.5 * collar_a + 2.0, Color(bone_bright, 0.72 * collar_a))

					# Wide outer ink-wash dry-brush lance envelope (full width from hilt!)
					var outer_spine: PackedVector2Array = PackedVector2Array([start_p, mid_p, tip_p])
					var outer_w: PackedFloat32Array = PackedFloat32Array([7.5 * beam_a + 1.5, 16.0 * beam_a + 2.4, 1.2])
					_draw_tapered_ribbon(canvas, outer_spine, outer_w, Color(ink_slate, 0.68 * beam_a), Color(grey_light, 0.56 * beam_a), 1.2)
					# Crisp silver-white sword-light beam core
					var core_w: PackedFloat32Array = PackedFloat32Array([3.8 * beam_a + 0.8, 7.2 * beam_a + 1.2, 0.7])
					_draw_tapered_ribbon(canvas, outer_spine, core_w, Color(bone_bright, 0.98 * beam_a))

					# 2 crisp forward-swept supersonic wind-crescent sheaths along the blade axis
					for ring_i in range(2):
						var ratio_r: float = 0.34 if ring_i == 0 else 0.72
						if thrust_u >= ratio_r * 0.65:
							var rg: float = clampf((thrust_u - ratio_r * 0.55) * 2.2, 0.0, 1.0)
							var rc: Vector2 = hilt_pos + dir_s * (head_dist * ratio_r)
							var rad_r: float = 12.0 + rg * (16.0 - float(ring_i) * 3.0)
							_draw_brush_arc(canvas, rc, rad_r, ang_s - 1.05, ang_s + 1.05, 4.2 * beam_a + 1.0, Color(bone_bright, 0.88 * beam_a), Color(ink_deep, 0.62 * beam_a), 10)

					# Twin parallel speed-lines flanking the thrust
					var line_off: float = 10.0 + u * 5.0
					canvas.draw_line(start_p + perp_s * line_off, mid_p + perp_s * (line_off * 0.68), Color(bone, 0.56 * beam_a), 1.6)
					canvas.draw_line(start_p - perp_s * line_off, mid_p - perp_s * (line_off * 0.68), Color(grey_light, 0.50 * beam_a), 1.4)
					# Razor diamond glint at lance tip
					_draw_cross_spark(canvas, tip_p, 15.0 * beam_a + 3.0, ang_s, Color(bone_bright, 0.94 * beam_a), Color(bone_bright, beam_a))

			# Secondary cross-glints at each pierced enemy position
			var pierce_pts: Array = slash.get("pierce_points", [])
			for raw_pp in pierce_pts:
				if typeof(raw_pp) == TYPE_VECTOR2:
					var pp: Vector2 = raw_pp
					_draw_cross_spark(canvas, pp, 16.0 * alpha + 4.0, ang_s + 0.785, Color(bone, 0.85 * alpha), Color(bone_bright, alpha))

		"dan":
			# 青衣旦 · 水袖回风: twin flowing S-curve silk ribbons across 220° + wind-vortex knockback arcs
			var ang_d: float = float(slash.get("angle", 0.0))
			var half_d: float = float(slash.get("cone_rad", deg_to_rad(220.0))) * 0.5
			var base_rd: float = float(slash.get("radius", 125.0))
			var sweep_sign: float = float(slash.get("sweep_sign", 1.0))
			var eu_d: float = _ease_out_cubic(u)
			var sweep_start: float = ang_d - half_d * sweep_sign
			var sweep_end: float = ang_d + half_d * sweep_sign
			# Leading edge unfurls smoothly along the 220° arc while trailing edge follows behind
			var head_frac: float = clampf(eu_d * 1.25, 0.08, 1.0)
			var tail_frac: float = clampf(eu_d * 1.15 - 0.55, 0.0, head_frac - 0.06)
			var r_outer: float = base_rd * (0.80 + eu_d * 0.24)
			var segs_d: int = 24
			var spine_a: PackedVector2Array = PackedVector2Array()
			var widths_a: PackedFloat32Array = PackedFloat32Array()
			var spine_b: PackedVector2Array = PackedVector2Array()
			var widths_b: PackedFloat32Array = PackedFloat32Array()
			for i in range(segs_d + 1):
				var lf: float = float(i) / float(segs_d)
				var arc_f: float = lerpf(tail_frac, head_frac, lf)
				var a_cur: float = lerpf(sweep_start, sweep_end, arc_f)
				var silk_wave: float = sin(lf * PI * 3.0 - u * 7.0) * (10.5 * alpha)
				var ra: float = r_outer + silk_wave
				spine_a.append(pos + Vector2(cos(a_cur), sin(a_cur)) * ra)
				var env_a: float = sin(lf * PI)
				widths_a.append((13.0 * alpha + 2.5) * (0.20 + 0.80 * env_a))
				# Secondary inner counter-ripple silk sleeve
				var rb: float = r_outer * 0.74 - silk_wave * 0.85
				spine_b.append(pos + Vector2(cos(a_cur - 0.14 * sweep_sign), sin(a_cur - 0.14 * sweep_sign)) * rb)
				widths_b.append((8.5 * alpha + 1.5) * (0.18 + 0.82 * env_a))
			# Translucent bone-white silk with calligraphic ink contour
			_draw_tapered_ribbon(canvas, spine_a, widths_a, Color(bone_bright, 0.82 * alpha), Color(grey_mid, 0.72 * alpha), 1.5)
			_draw_tapered_ribbon(canvas, spine_b, widths_b, Color(bone, 0.56 * alpha), Color(ink_slate, 0.45 * alpha), 1.1)
			# Crisp outer wind-vortex knockback crescent streaks
			var head_ang: float = lerpf(sweep_start, sweep_end, head_frac)
			_draw_brush_arc(canvas, pos, r_outer * 1.07, head_ang - 0.65 * sweep_sign, head_ang, 4.5 * alpha + 1.0, Color(grey_light, 0.65 * alpha), Color(0, 0, 0, 0), 10)
			# Silk tip ink-drop flourish
			var tip_d: Vector2 = spine_a[spine_a.size() - 1]
			canvas.draw_circle(tip_d, 5.5 * alpha, Color(bone_bright, 0.90 * alpha))
			canvas.draw_arc(tip_d, 10.5 * (0.4 + u * 0.8), 0.0, TAU, 16, Color(bone, 0.45 * alpha), 1.4, true)

		"flip":
			# 翻界破煞: Yin-Yang dual calligraphy shockwave ring + radial ink spokes
			var r_f: float = float(slash.get("radius", 155.0)) * (0.30 + _ease_out_cubic(u) * 0.88)
			var rot_f: float = u * 2.4
			_draw_brush_arc(canvas, pos, r_f, rot_f, rot_f + PI * 0.92, 12.0 * alpha + 2.0, Color(bone_bright, 0.88 * alpha), Color(ink_deep, 0.55 * alpha), 20)
			_draw_brush_arc(canvas, pos, r_f, rot_f + PI, rot_f + PI * 1.92, 12.0 * alpha + 2.0, Color(amber_bright, 0.88 * alpha), Color(amber_dark, 0.55 * alpha), 20)
			canvas.draw_arc(pos, r_f * 0.72, 0.0, TAU, 36, Color(bone, 0.55 * alpha), 2.5 * alpha + 1.0, true)
			# 12 radial ink-drop spokes
			for k in range(12):
				var sa: float = rot_f * 0.6 + float(k) * (TAU / 12.0)
				var p_in: Vector2 = pos + Vector2(cos(sa), sin(sa)) * (r_f * 0.76)
				var p_out: Vector2 = pos + Vector2(cos(sa), sin(sa)) * (r_f * 1.08)
				canvas.draw_line(p_in, p_out, Color(amber_bright if (k % 2 == 0) else bone_bright, 0.65 * alpha), 2.0 * alpha + 0.6)

		"gonglu":
			# 戏台催阵鼓: concentric acoustic bronze-amber ripples + percussion ticks
			var r_g: float = float(slash.get("radius", 155.0)) * (0.22 + _ease_out_cubic(u) * 0.86)
			canvas.draw_arc(pos, r_g, 0.0, TAU, 44, Color(amber_bright, 0.88 * alpha), 6.0 * alpha + 1.5, true)
			canvas.draw_arc(pos, r_g * 0.78, 0.0, TAU, 36, Color(amber, 0.58 * alpha), 3.2 * alpha + 1.0, true)
			for k in range(8):
				var ga: float = float(k) * (TAU / 8.0) + u * 0.8
				var p0: Vector2 = pos + Vector2(cos(ga), sin(ga)) * (r_g * 0.90)
				var p1: Vector2 = pos + Vector2(cos(ga), sin(ga)) * (r_g * 1.08)
				canvas.draw_line(p0, p1, Color(bone_bright, 0.62 * alpha), 2.0)

		"wolf_claw":
			# 山狼扑击: triple curved crescent claw-slash arcs (bone + grey ink, ZERO vermilion!)
			var ang_w: float = float(slash.get("angle", 0.0))
			var r_w: float = float(slash.get("radius", 48.0)) * (0.68 + _ease_out_cubic(u) * 0.42)
			var dir_w: Vector2 = Vector2(cos(ang_w), sin(ang_w))
			var perp_w: Vector2 = Vector2(-dir_w.y, dir_w.x)
			for k in range(-1, 2):
				var c_off: Vector2 = perp_w * (float(k) * 8.5)
				var thickness_w: float = (5.5 if k == 0 else 3.8) * alpha + 1.0
				_draw_brush_arc(canvas, pos + c_off, r_w, ang_w - 0.72, ang_w + 0.72, thickness_w, Color(bone_bright if k == 0 else bone, 0.88 * alpha), Color(ink_slate, 0.65 * alpha), 12)

		"jiangshi_claw":
			# 行尸 / 精英行尸扑抓: stiff twin downward ink-claw sweeps
			var ang_j: float = float(slash.get("angle", 0.0))
			var r_j: float = float(slash.get("radius", 44.0)) * (0.65 + _ease_out_cubic(u) * 0.40)
			var is_el_j: bool = bool(slash.get("is_elite", false))
			var col_j: Color = vermilion_bright if is_el_j else sage_light
			var edge_j: Color = vermilion if is_el_j else ink_deep
			_draw_brush_arc(canvas, pos, r_j, ang_j - 0.85, ang_j + 0.85, 7.5 * alpha + 1.5, Color(col_j, 0.85 * alpha), Color(edge_j, 0.65 * alpha), 12)
			_draw_brush_arc(canvas, pos, r_j * 0.74, ang_j - 0.62, ang_j + 0.62, 4.5 * alpha + 1.0, Color(bone_bright, 0.72 * alpha), Color(0, 0, 0, 0), 10)

		"ghost_wail":
			# 游魂 / 鬼火灵 / 红眼大幽魂: eerie expanding soul-ripple
			var is_el_g: bool = bool(slash.get("is_elite", false))
			var r_gw: float = float(slash.get("radius", 42.0)) * (0.40 + _ease_out_cubic(u) * 0.78)
			var col_gw: Color = vermilion_bright if is_el_g else sage_light
			canvas.draw_arc(pos, r_gw, 0.0, TAU, 28, Color(col_gw, 0.76 * alpha), 4.0 * alpha + 1.0, true)
			canvas.draw_arc(pos, r_gw * 0.68, 0.0, TAU, 20, Color(bone_bright, 0.45 * alpha), 2.0 * alpha + 0.8, true)

		"treant_roots_burst":
			# 枯木树妖荆棘破土: erupting thorny sage-ink spikes (ZERO vermilion!)
			var r_tr: float = float(slash.get("radius", 62.0))
			var eu_t: float = _ease_out_cubic(u)
			canvas.draw_circle(pos, r_tr * (0.35 + eu_t * 0.65), Color(sage_dark, 0.25 * alpha))
			canvas.draw_arc(pos, r_tr * (0.50 + eu_t * 0.58), 0.0, TAU, 32, Color(sage_light, 0.82 * alpha), 4.5 * alpha + 1.2, true)
			for k in range(8):
				var ta: float = float(k) * (TAU / 8.0) + 0.18
				var td: Vector2 = Vector2(cos(ta), sin(ta))
				var tp: Vector2 = Vector2(-td.y, td.x)
				var base_p: Vector2 = pos + td * (r_tr * 0.24)
				var tip_p: Vector2 = pos + td * (r_tr * (0.45 + eu_t * 0.62)) + Vector2(0.0, -24.0 * alpha)
				var spike: PackedVector2Array = PackedVector2Array([
					base_p + tp * 5.5,
					tip_p,
					base_p - tp * 5.5,
				])
				canvas.draw_colored_polygon(spike, Color(sage_mid if (k % 2 == 0) else sage_dark, 0.88 * alpha))
				canvas.draw_polyline(PackedVector2Array([spike[0], spike[1], spike[2]]), Color(ink_deep, 0.75 * alpha), 1.4, true)

		"shanxiao_slam_burst":
			# 精英山魈震地重击: seismic vermilion-rimmed shockwave + radial cracked earth
			var r_sx: float = float(slash.get("radius", 78.0))
			var eu_sx: float = _ease_out_cubic(u)
			canvas.draw_circle(pos, r_sx * (0.32 + eu_sx * 0.70), Color(vermilion, 0.18 * alpha))
			canvas.draw_arc(pos, r_sx * (0.42 + eu_sx * 0.68), 0.0, TAU, 36, Color(vermilion_bright, 0.90 * alpha), 6.5 * alpha + 1.5, true)
			canvas.draw_arc(pos, r_sx * (0.28 + eu_sx * 0.48), 0.0, TAU, 28, Color(bone_bright, 0.65 * alpha), 3.0 * alpha + 1.0, true)
			for k in range(8):
				var fa: float = float(k) * (TAU / 8.0) + 0.35
				var fd: Vector2 = Vector2(cos(fa), sin(fa))
				var fp: Vector2 = Vector2(-fd.y, fd.x)
				var p1: Vector2 = pos + fd * (r_sx * 0.45) + fp * (8.0 if k % 2 == 0 else -8.0)
				var p2: Vector2 = pos + fd * (r_sx * 0.98)
				canvas.draw_line(pos, p1, Color(ink_deep, 0.85 * alpha), 3.5)
				canvas.draw_line(p1, p2, Color(vermilion_bright, 0.75 * alpha), 2.0)

		"boss_brush":
			# 纸扎判官 · 朱笔横扫: wide sweeping vermilion-and-black calligraphy brush arc
			var ang_b: float = float(slash.get("angle", 0.0))
			var r_b: float = float(slash.get("radius", 96.0)) * (0.62 + _ease_out_cubic(u) * 0.48)
			var half_b: float = float(slash.get("cone_rad", deg_to_rad(150.0))) * 0.5
			_draw_brush_arc(canvas, pos, r_b, ang_b - half_b, ang_b + half_b, 18.0 * alpha + 3.0, Color(ink_deep, 0.78 * alpha), Color(vermilion_bright, 0.90 * alpha), 22, 4.5 * alpha, visual_time * 9.0)
			_draw_brush_arc(canvas, pos, r_b * 0.92, ang_b - half_b * 0.88, ang_b + half_b * 0.88, 9.0 * alpha + 1.8, Color(vermilion_bright, 0.92 * alpha), Color(0, 0, 0, 0), 18, 2.5 * alpha, visual_time * 9.0 + 1.0)
			_draw_brush_arc(canvas, pos, r_b * 0.68, ang_b - half_b * 0.70, ang_b + half_b * 0.70, 5.0 * alpha + 1.0, Color(bone_bright, 0.58 * alpha), Color(0, 0, 0, 0), 14)

		"boss_seal_burst":
			# 纸扎判官 · 朱笔点卯引爆: calligraphy seal shockwave + cross vermilion strokes
			var r_bs: float = float(slash.get("radius", 88.0))
			var eu_bs: float = _ease_out_cubic(u)
			canvas.draw_circle(pos, r_bs * (0.30 + eu_bs * 0.72), Color(vermilion, 0.24 * alpha))
			canvas.draw_arc(pos, r_bs * (0.45 + eu_bs * 0.65), 0.0, TAU, 40, Color(vermilion_bright, 0.95 * alpha), 7.5 * alpha + 2.0, true)
			canvas.draw_arc(pos, r_bs * (0.28 + eu_bs * 0.45), 0.0, TAU, 32, Color(bone_bright, 0.78 * alpha), 3.0 * alpha + 1.0, true)
			_draw_cross_spark(canvas, pos, r_bs * (0.42 + eu_bs * 0.35), u * 0.6, Color(vermilion_bright, 0.85 * alpha), Color(bone_bright, alpha))

		"punisher_lash":
			# 白纸差役 · 拘魂朱墨斩
			var ang_p: float = float(slash.get("angle", 0.0))
			var r_p: float = float(slash.get("radius", 56.0)) * (0.65 + _ease_out_cubic(u) * 0.40)
			_draw_brush_arc(canvas, pos, r_p, ang_p - 0.95, ang_p + 0.95, 9.0 * alpha + 1.5, Color(vermilion, 0.88 * alpha), Color(ink_deep, 0.75 * alpha), 14)
			_draw_cross_spark(canvas, pos + Vector2(cos(ang_p), sin(ang_p)) * r_p, 11.0 * alpha + 2.0, ang_p, Color(bone_bright, 0.85 * alpha), Color(vermilion_bright, alpha))

		_:
			# Fallback sweeping bone arc
			var ang_fb: float = float(slash.get("angle", 0.0))
			var half_fb: float = float(slash.get("cone_rad", deg_to_rad(180.0))) * 0.5
			var r_fb: float = float(slash.get("radius", 90.0)) * (0.80 + u * 0.24)
			_draw_brush_arc(canvas, pos, r_fb, ang_fb - half_fb, ang_fb + half_fb, 10.0 * alpha + 2.0, Color(bone_bright, 0.85 * alpha), Color(grey_mid, 0.55 * alpha), 18)

# --- Directional Hit-Impact Sparks & Flash Bursts ---
static func draw_hit_impact(canvas: CanvasItem, imp: Dictionary, palette: Dictionary) -> void:
	var pos: Vector2 = imp.get("pos", Vector2.ZERO)
	var max_l: float = maxf(0.01, float(imp.get("max_life", 0.20)))
	var life: float = float(imp.get("life", 0.0))
	var u: float = 1.0 - clampf(life / max_l, 0.0, 1.0)
	var alpha: float = clampf(1.0 - u, 0.0, 1.0)
	var kind: String = str(imp.get("kind", "sheng"))
	var ang: float = float(imp.get("angle", 0.0))
	var scale_v: float = float(imp.get("scale", 1.0))

	var amber: Color = palette.get("amber", Color("#E8B34A"))
	var amber_bright: Color = palette.get("amber_bright", Color("#F5D98A"))
	var bone: Color = palette.get("bone", Color("#EDE6D6"))
	var bone_bright: Color = palette.get("bone_bright", Color("#FAF6EA"))
	var grey_light: Color = palette.get("grey_light", Color("#8A9A94"))
	var vermilion_bright: Color = palette.get("vermilion_bright", Color("#E4654A"))

	if kind == "lantern":
		var r: float = (14.0 + _ease_out_cubic(u) * 26.0) * scale_v
		canvas.draw_circle(pos, r * 0.68, Color(amber, 0.34 * alpha))
		canvas.draw_arc(pos, r, 0.0, TAU, 24, Color(amber_bright, 0.92 * alpha), 3.4 * alpha + 0.8, true)
		canvas.draw_arc(pos, r * 0.62, 0.0, TAU, 18, Color(bone_bright, 0.72 * alpha), 1.8 * alpha + 0.6, true)
		for f_k in range(6):
			var fa: float = ang + float(f_k) * (TAU / 6.0) + u * 0.45
			var f_tip: Vector2 = pos + Vector2(cos(fa), sin(fa)) * (r * 1.08)
			canvas.draw_line(pos + Vector2(cos(fa), sin(fa)) * (r * 0.35), f_tip, Color(amber_bright, 0.88 * alpha), 2.4 * alpha + 0.6)
		_draw_cross_spark(canvas, pos, 14.0 * scale_v * alpha + 2.5, ang, Color(amber_bright, 0.95 * alpha), Color(bone_bright, alpha))
	elif kind == "sheng":
		var r_s: float = (18.0 + _ease_out_cubic(u) * 18.0) * scale_v
		var d: Vector2 = Vector2(cos(ang), sin(ang))
		var p: Vector2 = Vector2(-d.y, d.x)
		# Razor X-slash hit spark aligned with thrust direction
		canvas.draw_line(pos - d * r_s, pos + d * r_s, Color(bone_bright, 0.95 * alpha), 3.2 * alpha + 0.8)
		canvas.draw_line(pos - p * (r_s * 0.62), pos + p * (r_s * 0.62), Color(grey_light, 0.78 * alpha), 2.2 * alpha + 0.6)
		_draw_cross_spark(canvas, pos, 10.0 * scale_v * alpha + 2.0, ang, Color(bone_bright, 0.95 * alpha), Color(bone_bright, alpha))
	elif kind == "dan":
		# Outward knockback shock-crescent
		var r_d: float = (14.0 + _ease_out_cubic(u) * 24.0) * scale_v
		_draw_brush_arc(canvas, pos, r_d, ang - 0.95, ang + 0.95, 6.5 * alpha + 1.2, Color(bone_bright, 0.88 * alpha), Color(grey_light, 0.50 * alpha), 10)
		canvas.draw_arc(pos, r_d * 0.70, ang - 0.75, ang + 0.75, 10, Color(bone, 0.55 * alpha), 1.8, true)
	else:
		# Player hurt / heavy enemy strike impact
		var r_e: float = (14.0 + _ease_out_cubic(u) * 20.0) * scale_v
		canvas.draw_arc(pos, r_e, 0.0, TAU, 20, Color(vermilion_bright, 0.85 * alpha), 3.0 * alpha + 0.8, true)
		_draw_cross_spark(canvas, pos, 12.0 * scale_v * alpha + 2.0, ang, Color(vermilion_bright, 0.88 * alpha), Color(bone_bright, alpha))

# --- Slowed Enemy Rotating Amber Seal Ring ---
static func draw_slow_seal(canvas: CanvasItem, pos: Vector2, radius: float, palette: Dictionary, visual_time: float) -> void:
	var amber: Color = palette.get("amber", Color("#E8B34A"))
	var amber_bright: Color = palette.get("amber_bright", Color("#F5D98A"))
	var r: float = radius + 6.0
	var foot: Vector2 = pos + Vector2(0.0, 12.0)
	canvas.draw_arc(foot, r, 0.0, TAU, 22, Color(amber, 0.52), 1.6, true)
	for k in range(4):
		var a: float = visual_time * 2.8 + float(k) * (PI * 0.5)
		canvas.draw_arc(foot, r + 3.0, a, a + 0.55, 6, Color(amber_bright, 0.82), 2.2, true)
