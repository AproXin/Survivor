extends SceneTree

var passed: int = 0
var failed: int = 0

func _check(cond: bool, msg: String) -> void:
	if cond:
		passed += 1
	else:
		failed += 1
		printerr("FAIL: " + msg)

func _new_main() -> InkMain:
	var packed: PackedScene = load("res://scenes/main.tscn")
	var inst: InkMain = packed.instantiate()
	root.add_child(inst)
	return inst

func _initialize() -> void:
	await process_frame

	# 1. InkSpriteBank Aseprite JSON Tag + Legacy Compatibility (all 7 Cel-Ink actors)
	var bank: InkSpriteBank = InkSpriteBank.new()
	bank.load_manifest()
	for hero_key in ["player_mortal", "player_sheng", "player_dan"]:
		_check(bank.has_sheet(hero_key), hero_key + " sheet must load")
		for tag_name in ["idle", "move", "attack", "flip", "hit", "death"]:
			_check(bank.has_tag(hero_key, tag_name), hero_key + " must expose Aseprite tag: " + tag_name)
	for enemy_key in ["wolf", "boar", "treant", "shanxiao"]:
		_check(bank.has_sheet(enemy_key), enemy_key + " Cel-Ink sheet must load")
		for tag_name in ["idle", "move", "attack", "hit", "death"]:
			_check(bank.has_tag(enemy_key, tag_name), enemy_key + " must expose Aseprite tag: " + tag_name)
	var r_idle: Rect2 = bank.get_frame_region("player_mortal", "idle", 0.0)
	var r_move: Rect2 = bank.get_frame_region("player_mortal", "move", 0.0)
	var r_atk: Rect2 = bank.get_frame_region("player_mortal", "attack", 0.0)
	_check(r_idle.position.x != r_move.position.x, "idle and move tags must map to distinct frames")
	_check(r_move.position.x != r_atk.position.x, "move and attack tags must map to distinct frames")
	_check(bank.has_sheet("ghost") and bank.has_tag("ghost", "move_down"), "upgraded 4-dir ghost sheet must expose directional tags")
	_check(bank.has_sheet("wisp_caster") and bank.has_tag("wisp_caster", "idle"), "upgraded wisp_caster Cel-Ink sheet must expose Aseprite tags")

	# 2. Three-Form Combat Baseline (Mortal 120 deg slow / Sheng 3-pierce / Dan 220 deg knockback)
	var sim: InkMain = _new_main()
	await process_frame
	sim.start_run()
	sim.player.pos = Vector2.ZERO
	var baseline: Dictionary = InkData.combat_baseline()
	var mortal_b: Dictionary = baseline.get("mortal", {})
	var sheng_b: Dictionary = baseline.get("sheng", {})
	var dan_b: Dictionary = baseline.get("dan", {})
	_check(is_equal_approx(float(mortal_b.get("damage", 0.0)), 24.0), "mortal baseline dmg must be 24")
	_check(is_equal_approx(float(sheng_b.get("damage", 0.0)), 13.0), "sheng baseline dmg must be 13")
	_check(is_equal_approx(float(dan_b.get("damage", 0.0)), 28.0), "dan baseline dmg must be 28")

	# Test mortal single-target flying fireball & 15% slow (must hit ONLY 1 enemy)
	sim.enemies.clear()
	sim.projectiles.clear()
	sim.spawn_enemy("jiangshi", Vector2(70.0, 0.0))
	sim.spawn_enemy("jiangshi", Vector2(120.0, 42.0))
	sim.attack_timer = 0.0
	sim.flip_freeze = 0.0
	sim.update_combat(0.016)
	_check(sim.projectiles.size() == 1 and str(sim.projectiles[0].get("kind", "")) == "lantern_fireball", "mortal attack must launch 1 single-target lantern_fireball projectile")
	for _step in range(18):
		sim.update_effects(0.02)
	var mortal_hit_cnt: int = 0
	for e_m in sim.enemies:
		if float(e_m.hp) < 48.0:
			mortal_hit_cnt += 1
	_check(mortal_hit_cnt == 1 and float(sim.enemies[0].hp) < 48.0 and is_equal_approx(float(sim.enemies[1].hp), 48.0), "mortal fireball must strictly damage only 1 target")
	_check(float(sim.enemies[0].get("slow_timer", 0.0)) > 0.0, "mortal fireball hit must apply 0.6s slow to that single target")

	# Test sheng straight line pierce (up to 3 enemies)
	sim.enemies.clear()
	sim.realm = "spectral"
	sim.face = "sheng"
	sim.spawn_enemy("jiangshi", Vector2(40.0, 0.0))
	sim.spawn_enemy("jiangshi", Vector2(75.0, 0.0))
	sim.spawn_enemy("jiangshi", Vector2(110.0, 0.0))
	sim.spawn_enemy("jiangshi", Vector2(130.0, 0.0))
	sim.attack_timer = 0.0
	sim.flip_freeze = 0.0
	sim.update_combat(0.016)
	var sheng_hit_count: int = 0
	for e in sim.enemies:
		if float(e.hp) < 48.0:
			sheng_hit_count += 1
	_check(sheng_hit_count == 3, "sheng straight sword must pierce up to 3 aligned enemies")

	# Test dan 220° sweeping arc + knockback
	sim.enemies.clear()
	sim.face = "dan"
	sim.spawn_enemy("jiangshi", Vector2(80.0, 10.0))
	sim.attack_timer = 0.0
	sim.flip_freeze = 0.0
	sim.update_combat(0.016)
	_check(float(sim.enemies[0].hp) <= 20.0, "dan sleeve sweep must deal 28 base damage")
	_check(Vector2(sim.enemies[0].knockback).length() >= 180.0, "dan sleeve sweep must apply strong outward knockback")

	# Test 0.6s switch animation without blocking movement
	sim.switch_cooldown = 0.0
	sim.toggle_face()
	_check(sim.face == "sheng", "toggle_face must switch dan back to sheng")
	_check(is_equal_approx(sim.switch_anim_timer, 0.60), "switch_anim_timer must be 0.60s")
	sim.queue_free()

	# 3. Day/Night Ecology & Same-Site Dual-Realm Landmarks
	var eco: InkMain = _new_main()
	await process_frame
	eco.start_full_vigil()
	_check(eco.day_phase == "day" and is_equal_approx(eco.daylight_blend, 1.0), "full_vigil must start in daytime phase")
	eco.time_sec = 26.0
	eco.step(0.05)
	_check(eco.day_phase == "dusk", "full_vigil must transition to dusk after 24s")
	eco.time_sec = 38.0
	eco.step(0.05)
	_check(eco.day_phase == "night", "full_vigil must enter night after 36s")
	for kind in ["wolf", "boar", "treant", "shanxiao"]:
		var idx: int = eco.spawn_enemy(kind, Vector2(140.0, 40.0))
		_check(idx >= 0 and str(eco.enemies[idx].kind) == kind, "daytime enemy must spawn: " + kind)
	eco.update_enemies(0.05)
	eco.player.pos = Vector2(440.0, 340.0)
	var lm: Dictionary = eco.get_active_dual_landmark()
	_check(str(lm.get("id", "")) == "bridge", "dual-realm bridge landmark must resolve at stone bridge coords")
	eco.realm = "spectral"
	eco.funeral_procession["timer"] = 0.01
	eco._update_funeral_procession(0.05)
	_check(bool(eco.funeral_procession.get("active", false)), "spectral funeral procession must activate when timer expires")
	eco.queue_free()

	# 4. 4-Way / 8-Way Direction Mapping, Per-Frame Pivot Alignment & Bad-Frame Filtering
	var d_up: Dictionary = InkSpriteBank.dir_from_vector(Vector2(0.0, -1.0), false)
	var d_down: Dictionary = InkSpriteBank.dir_from_vector(Vector2(0.0, 1.0), false)
	var d_left: Dictionary = InkSpriteBank.dir_from_vector(Vector2(-1.0, 0.0), false)
	var d_ne: Dictionary = InkSpriteBank.dir_from_vector(Vector2(1.0, -1.0), true)
	_check(str(d_up.dir) == "up" and not bool(d_up.flip_x), "4-way up vector must map to up without flip")
	_check(str(d_down.dir) == "down" and not bool(d_down.flip_x), "4-way down vector must map to down without flip")
	_check(str(d_left.dir) == "side" and bool(d_left.flip_x), "4-way left vector must map to side with flip_x")
	_check(str(d_ne.dir) == "ne", "8-way diagonal vector must map to ne")
	var dan_move_sheet: Dictionary = bank.get_sheet("player_dan")
	_check(int(dan_move_sheet.get("walk_count", 0)) >= 6 and bank.has_tag("player_dan", "move_s") and bank.has_tag("player_dan", "move_n"), "player_dan 8-dir sheet must expose directional move tags")
	var dan_f05: Dictionary = bank.get_frame_data("player_dan", "move", 0.12, "e")
	_check(float(dan_f05.get("pivot_x", 0.0)) > 30.0 and float(dan_f05.get("pivot_x", 0.0)) < 66.0, "player_dan side-walk frame must expose calibrated head pivot_x")
	# Fallback check: querying move_up on 1-dir sheet must gracefully fall back to move
	var fb_rect: Rect2 = bank.get_frame_region("player_dan", "move", 0.0, "up")
	_check(fb_rect.size.x == 96.0, "directional query on 1-dir sheet must gracefully fall back to base state")

	# 5. All-Character Attack VFX & Body Motion Contracts
	var vfx_sim: InkMain = _new_main()
	await process_frame
	vfx_sim.start_full_vigil()
	vfx_sim.player.pos = Vector2.ZERO
	vfx_sim.enemies.clear()
	# Hero Mortal single-target fireball -> lantern_cast slash + lantern_fireball projectile -> lantern hit impact on collision
	vfx_sim.spawn_enemy("jiangshi", Vector2(72.0, 0.0))
	vfx_sim.attack_timer = 0.0
	vfx_sim.flip_freeze = 0.0
	vfx_sim.update_combat(0.016)
	_check(vfx_sim.projectiles.size() == 1 and str(vfx_sim.projectiles[0].get("kind", "")) == "lantern_fireball", "mortal attack must emit single lantern_fireball projectile")
	var saw_lantern_impact := false
	for _fstep in range(18):
		vfx_sim.update_effects(0.02)
		if vfx_sim.hit_impacts.size() >= 1 and str(vfx_sim.hit_impacts[0].get("kind", "")) == "lantern":
			saw_lantern_impact = true
	_check(saw_lantern_impact, "mortal fireball impact must emit lantern hit impact")
	# Hero Sheng thrust -> pierce_points + afterimage + sheng hit impact
	vfx_sim.realm = "spectral"
	vfx_sim.face = "sheng"
	vfx_sim.slashes.clear()
	vfx_sim.hit_impacts.clear()
	vfx_sim.afterimages.clear()
	vfx_sim.enemies.clear()
	vfx_sim.spawn_enemy("jiangshi", Vector2(55.0, 0.0))
	vfx_sim.spawn_enemy("jiangshi", Vector2(95.0, 0.0))
	vfx_sim.attack_timer = 0.0
	vfx_sim.update_combat(0.016)
	_check(vfx_sim.slashes.size() >= 1 and (vfx_sim.slashes[0].get("pierce_points", []) as Array).size() == 2, "sheng thrust slash must record pierce_points")
	_check(vfx_sim.afterimages.size() >= 1, "sheng thrust must spawn forward lunge afterimage")
	# Hero Dan sweep -> alternating sweep_sign + dan hit impact
	vfx_sim.face = "dan"
	vfx_sim.slashes.clear()
	vfx_sim.hit_impacts.clear()
	vfx_sim.attack_timer = 0.0
	var prev_sign: float = vfx_sim.dan_sweep_sign
	vfx_sim.update_combat(0.016)
	_check(vfx_sim.dan_sweep_sign == -prev_sign and vfx_sim.slashes.size() >= 1 and vfx_sim.slashes[0].has("sweep_sign"), "dan sleeve sweep must alternate sweep_sign")
	# Enemy kind-aware AoEs (treant_roots vs shanxiao_slam vs boss_seal) & Boss brush slash
	vfx_sim.enemies.clear()
	vfx_sim.boss_aoes.clear()
	vfx_sim.enemy_bullets.clear()
	vfx_sim.slashes.clear()
	var t_idx: int = vfx_sim.spawn_enemy("treant", Vector2(120.0, 0.0))
	vfx_sim.enemies[t_idx]["cast_timer"] = 0.0
	var s_idx: int = vfx_sim.spawn_enemy("shanxiao", Vector2(160.0, 0.0))
	vfx_sim.enemies[s_idx]["aoe_timer"] = 0.0
	var w_idx: int = vfx_sim.spawn_enemy("wisp_caster", Vector2(200.0, 0.0))
	vfx_sim.enemies[w_idx]["cast_timer"] = 0.0
	var b_idx: int = vfx_sim.spawn_enemy("boss_magistrate", Vector2(220.0, 0.0))
	vfx_sim.enemies[b_idx]["cast_timer"] = 0.0
	vfx_sim.enemies[b_idx]["aoe_timer"] = 0.0
	vfx_sim.update_enemies(0.05)
	var seen_aoe_kinds: Array[String] = []
	for aoe_item in vfx_sim.boss_aoes:
		seen_aoe_kinds.append(str(aoe_item.get("kind", "")))
	_check(seen_aoe_kinds.has("treant_roots"), "treant must emit treant_roots AoE (non-vermilion)")
	_check(seen_aoe_kinds.has("shanxiao_slam"), "shanxiao must emit shanxiao_slam AoE")
	_check(seen_aoe_kinds.has("boss_seal"), "boss must emit boss_seal AoE")
	var seen_bullet_kinds: Array[String] = []
	for eb_item in vfx_sim.enemy_bullets:
		seen_bullet_kinds.append(str(eb_item.get("kind", "")))
	_check(seen_bullet_kinds.has("wisp_orb") and seen_bullet_kinds.has("boss_ink_orb"), "enemy bullets must be tagged wisp_orb / boss_ink_orb")
	var has_boss_brush: bool = false
	for sl_item in vfx_sim.slashes:
		if str(sl_item.get("face", "")) == "boss_brush":
			has_boss_brush = true
	_check(has_boss_brush, "boss barrage must emit boss_brush calligraphy sweep")
	# Body motion curve helper sanity check
	var bm: Dictionary = InkCombatVfx.compute_attack_body_motion(0.24, 0.36, Vector2.RIGHT, "sheng")
	var bm_off: Vector2 = bm.get("offset", Vector2.ZERO)
	_check(bm_off.x > 0.5, "sheng attack body motion must lunge forward during strike phase")
	vfx_sim.queue_free()

	print("COMBAT_AND_ECOLOGY PASS: %d / %d" % [passed, passed + failed])
	quit(0 if failed == 0 else 1)
