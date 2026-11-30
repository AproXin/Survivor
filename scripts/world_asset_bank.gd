extends RefCounted
class_name InkWorldAssetBank

const WORLD_MANIFEST_PATH := "res://assets/world/world_manifest.json"
const ANIMATED_WORLD_MANIFEST_PATH := "res://assets/world/animated_world_manifest.json"
const ITEMS_MANIFEST_PATH := "res://assets/items/items_manifest.json"
const ANIMATED_PICKUPS_MANIFEST_PATH := "res://assets/items/animated_pickups_manifest.json"
const PIXELFX_MANIFEST_PATH := "res://assets/vfx/pixelfx_manifest.json"
const SYSTEM_VFX_MANIFEST_PATH := "res://assets/vfx/system_vfx_manifest.json"
const UI_MANIFEST_PATH := "res://assets/ui/ui_manifest.json"

var tiles: Dictionary = {}
var buildings: Dictionary = {}
var props: Dictionary = {}
var landmarks: Dictionary = {}
var items: Dictionary = {}
var animated_world: Dictionary = {}
var animated_pickups: Dictionary = {}
var pixelfx_vfx: Dictionary = {}
var system_vfx: Dictionary = {}
var ui_portraits: Dictionary = {}
var ui_hud: Dictionary = {}
var world_meta: Dictionary = {}
var items_meta: Dictionary = {}

func load_all() -> void:
	tiles.clear()
	buildings.clear()
	props.clear()
	landmarks.clear()
	items.clear()
	animated_world.clear()
	animated_pickups.clear()
	pixelfx_vfx.clear()
	system_vfx.clear()
	ui_portraits.clear()
	ui_hud.clear()
	_load_world_manifest()
	_load_animated_manifest(ANIMATED_WORLD_MANIFEST_PATH, "items", animated_world)
	_load_items_manifest()
	_load_animated_manifest(ANIMATED_PICKUPS_MANIFEST_PATH, "items", animated_pickups)
	_load_vfx_manifest(PIXELFX_MANIFEST_PATH, pixelfx_vfx)
	_load_vfx_manifest(SYSTEM_VFX_MANIFEST_PATH, system_vfx)
	_load_ui_manifest()

func _load_json_dict(res_path: String) -> Dictionary:
	var target_path: String = res_path
	if not FileAccess.file_exists(target_path):
		target_path = ProjectSettings.globalize_path(res_path)
	if not FileAccess.file_exists(target_path):
		return {}
	var file: FileAccess = FileAccess.open(target_path, FileAccess.READ)
	if file == null:
		return {}
	var parsed: Variant = JSON.parse_string(file.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		return {}
	return parsed

func _load_texture(res_path: String) -> Texture2D:
	if res_path == "":
		return null
	if ResourceLoader.exists(res_path):
		var res: Resource = load(res_path)
		if res is Texture2D:
			return res
	var abs_path: String = ProjectSettings.globalize_path(res_path)
	if FileAccess.file_exists(abs_path):
		var img: Image = Image.new()
		if img.load(abs_path) == OK:
			return ImageTexture.create_from_image(img)
	return null

func _load_category(entries: Array, target: Dictionary) -> void:
	for raw_item in entries:
		if typeof(raw_item) != TYPE_DICTIONARY:
			continue
		var entry: Dictionary = raw_item
		var asset_id: String = str(entry.get("id", ""))
		var res_path: String = str(entry.get("res_path", ""))
		if asset_id == "" or res_path == "":
			continue
		var tex: Texture2D = _load_texture(res_path)
		if tex != null:
			target[asset_id] = tex

func _load_animated_manifest(manifest_path: String, list_key: String, target: Dictionary) -> void:
	var doc: Dictionary = _load_json_dict(manifest_path)
	var entries: Array = doc.get(list_key, [])
	for raw_item in entries:
		if typeof(raw_item) != TYPE_DICTIONARY:
			continue
		var entry: Dictionary = raw_item
		var asset_id: String = str(entry.get("id", ""))
		var res_path: String = str(entry.get("res_path", ""))
		if asset_id == "" or res_path == "":
			continue
		var tex: Texture2D = _load_texture(res_path)
		if tex == null:
			continue
		target[asset_id] = {
			"texture": tex,
			"frame_w": maxi(1, int(entry.get("frame_w", 64))),
			"frame_h": maxi(1, int(entry.get("frame_h", 64))),
			"frames": maxi(1, int(entry.get("frames", 4))),
			"fps": maxf(1.0, float(entry.get("fps", 6.0))),
		}

func _load_vfx_manifest(manifest_path: String, target: Dictionary) -> void:
	var doc: Dictionary = _load_json_dict(manifest_path)
	var entries: Array = doc.get("effects", [])
	for raw_item in entries:
		if typeof(raw_item) != TYPE_DICTIONARY:
			continue
		var entry: Dictionary = raw_item
		var asset_id: String = str(entry.get("id", ""))
		var res_path: String = str(entry.get("res_path", ""))
		if asset_id == "" or res_path == "":
			continue
		var tex: Texture2D = _load_texture(res_path)
		if tex == null:
			continue
		var fsize: int = maxi(1, int(entry.get("frame_size", 64)))
		target[asset_id] = {
			"texture": tex,
			"frame_w": fsize,
			"frame_h": fsize,
			"frames": maxi(1, int(entry.get("frames", 8))),
			"fps": maxf(1.0, float(entry.get("fps", 14.0))),
		}

func _load_ui_manifest() -> void:
	var doc: Dictionary = _load_json_dict(UI_MANIFEST_PATH)
	_load_category(doc.get("portraits", []), ui_portraits)
	_load_category(doc.get("hud_slices", []), ui_hud)

func _load_world_manifest() -> void:
	var doc: Dictionary = _load_json_dict(WORLD_MANIFEST_PATH)
	world_meta = doc
	var tile_entries: Array = doc.get("tiles", [])
	var bldg_entries: Array = doc.get("buildings", [])
	var prop_entries: Array = doc.get("props", [])
	var lm_entries: Array = doc.get("landmarks", [])
	_load_category(tile_entries, tiles)
	_load_category(bldg_entries, buildings)
	_load_category(prop_entries, props)
	_load_category(lm_entries, landmarks)

func _load_items_manifest() -> void:
	var doc: Dictionary = _load_json_dict(ITEMS_MANIFEST_PATH)
	items_meta = doc
	var upg_entries: Array = doc.get("upgrades", [])
	var pick_entries: Array = doc.get("pickups", [])
	_load_category(upg_entries, items)
	_load_category(pick_entries, items)

func _sample_strip_time(bank: Dictionary, id: String, anim_time: float) -> Dictionary:
	if not bank.has(id):
		return {}
	var entry: Dictionary = bank[id]
	var tex: Variant = entry.get("texture", null)
	if not (tex is Texture2D):
		return {}
	var frames: int = maxi(1, int(entry.get("frames", 4)))
	var fps: float = maxf(1.0, float(entry.get("fps", 6.0)))
	var fw: int = maxi(1, int(entry.get("frame_w", 64)))
	var fh: int = maxi(1, int(entry.get("frame_h", 64)))
	var fi: int = int(floor(maxf(0.0, anim_time) * fps)) % frames
	return {
		"texture": tex,
		"region": Rect2(float(fi * fw), 0.0, float(fw), float(fh)),
	}

func _sample_strip_progress(bank: Dictionary, id: String, progress: float) -> Dictionary:
	if not bank.has(id):
		return {}
	var entry: Dictionary = bank[id]
	var tex: Variant = entry.get("texture", null)
	if not (tex is Texture2D):
		return {}
	var frames: int = maxi(1, int(entry.get("frames", 8)))
	var fw: int = maxi(1, int(entry.get("frame_w", 64)))
	var fh: int = maxi(1, int(entry.get("frame_h", 64)))
	var fi: int = clampi(int(floor(clampf(progress, 0.0, 0.9999) * float(frames))), 0, frames - 1)
	return {
		"texture": tex,
		"region": Rect2(float(fi * fw), 0.0, float(fw), float(fh)),
	}

func get_tile(id: String) -> Texture2D:
	var tex: Variant = tiles.get(id, null)
	if tex is Texture2D:
		return tex
	return null

func get_building(id: String) -> Texture2D:
	var tex: Variant = buildings.get(id, null)
	if tex is Texture2D:
		return tex
	return null

func get_prop(id: String) -> Texture2D:
	var tex: Variant = props.get(id, null)
	if tex is Texture2D:
		return tex
	return null

func get_landmark(id: String) -> Texture2D:
	var tex: Variant = landmarks.get(id, null)
	if tex is Texture2D:
		return tex
	return null

func get_item(id: String) -> Texture2D:
	var tex: Variant = items.get(id, null)
	if tex is Texture2D:
		return tex
	return null

func get_animated_world_frame(id: String, anim_time: float) -> Dictionary:
	return _sample_strip_time(animated_world, id, anim_time)

func get_animated_pickup_frame(id: String, anim_time: float) -> Dictionary:
	return _sample_strip_time(animated_pickups, id, anim_time)

func get_pixelfx_frame(id: String, progress: float) -> Dictionary:
	return _sample_strip_progress(pixelfx_vfx, id, progress)

func get_system_vfx_frame(id: String, progress: float) -> Dictionary:
	return _sample_strip_progress(system_vfx, id, progress)

func get_portrait(id: String) -> Texture2D:
	var tex: Variant = ui_portraits.get(id, null)
	if tex is Texture2D:
		return tex
	return null

func get_hud_slice(id: String) -> Texture2D:
	var tex: Variant = ui_hud.get(id, null)
	if tex is Texture2D:
		return tex
	return null

func total_loaded_count() -> int:
	return (
		tiles.size()
		+ buildings.size()
		+ props.size()
		+ landmarks.size()
		+ items.size()
		+ animated_world.size()
		+ animated_pickups.size()
		+ pixelfx_vfx.size()
		+ system_vfx.size()
		+ ui_portraits.size()
		+ ui_hud.size()
	)
