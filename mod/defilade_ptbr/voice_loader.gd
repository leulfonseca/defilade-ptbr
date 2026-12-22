extends RefCounted
## Optional PT-BR dubbed voice loader for Tutorial narration and HQ radio voices.
## Looks for `<base_dir>/audio_pt_BR/` at runtime; if the pack is not installed
## or any clip is missing, every hook falls back cleanly to original English audio
## with zero errors or warnings.

const _VOICE_META := &"_defilade_ptbr_voice"
const _HQ_PREFIX := "res://Assets/Audio/hq/"
const _AUDIO_PREFIX := "res://Assets/Audio/"
const _TUT_PREFIX := "res://Assets/Audio/tutorial/"
const _WEST_DIR := "res://Assets/Audio/hq/west/"
const _FX_DIR := "res://Assets/Audio/hq/fx/"

var _audio_dir: String = ""
var _has_pack: bool = false
var _cache: Dictionary = {}  # rel_subpath -> AudioStream or null
var _radio_index: Dictionary = {}  # phrase_key -> "clips/r_XXXX.ogg"
var _radio_index_loaded: bool = false
var _hq_script_ref: Script = null
var _sound_levels_ref: Script = null


func _init(base_dir: String = "") -> void:
	if base_dir != "":
		setup(base_dir)


func setup(base_dir: String) -> void:
	_audio_dir = ProjectSettings.globalize_path(base_dir).path_join("audio_pt_BR")
	_has_pack = _audio_dir != "" and DirAccess.dir_exists_absolute(_audio_dir)


func has_pack() -> bool:
	return _has_pack


func clear_cache() -> void:
	_cache.clear()
	_radio_index.clear()
	_radio_index_loaded = false
	if _audio_dir != "":
		_has_pack = DirAccess.dir_exists_absolute(_audio_dir)


func _ensure_radio_index() -> void:
	if _radio_index_loaded:
		return
	_radio_index_loaded = true
	if not _has_pack:
		return
	var idx_path := _audio_dir.path_join("radio/index.json")
	if not FileAccess.file_exists(idx_path):
		return
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(idx_path))
	if parsed is Dictionary and (parsed as Dictionary).get("map") is Dictionary:
		_radio_index = (parsed as Dictionary)["map"]


func radio_take(x: Variant, active_lang: String) -> Dictionary:
	if x is Dictionary:
		var d: Dictionary = x
		if not d.has("stream") or d["stream"] == null:
			return {}
		if active_lang == "pt_BR" and _has_pack:
			_ensure_radio_index()
			var ph := String(d.get("phrase", ""))
			if ph != "" and _radio_index.has(ph):
				var pt_stream := load_ogg("radio/" + String(_radio_index[ph]))
				if pt_stream != null:
					var out := d.duplicate()
					out["stream"] = pt_stream
					out["from"] = 0.0
					out["dur"] = pt_stream.get_length()
					return out
		return d
	if x is AudioStream:
		return {"stream": x, "from": 0.0, "dur": (x as AudioStream).get_length()}
	return {}


func shout_arm(bs: Object, slot: int, gen: int, dry: AudioStream, wet: AudioStream, from: float, active_lang: String) -> void:
	if bs == null or not is_instance_valid(bs):
		return
	var gen_arr: Variant = bs.get("_gen")
	if not (gen_arr is PackedInt32Array or gen_arr is Array) or slot < 0 or slot >= gen_arr.size():
		return
	if int(gen_arr[slot]) != gen:
		return

	var tw_arr: Variant = bs.get("_tw")
	if tw_arr is Array and slot < (tw_arr as Array).size():
		(tw_arr as Array)[slot] = null
	var fresh_arr: Variant = bs.get("_fresh")
	if fresh_arr is PackedByteArray:
		var fb: PackedByteArray = fresh_arr
		fb[slot] = 1
		bs.set("_fresh", fb)
	elif fresh_arr is PackedInt32Array:
		var fa: PackedInt32Array = fresh_arr
		fa[slot] = 1
		bs.set("_fresh", fa)
	elif fresh_arr is Array:
		(fresh_arr as Array)[slot] = 1
	bs.call("_place", slot, 0.0)

	var use_dry := dry
	var use_wet := wet
	var use_from := from

	if active_lang == "pt_BR" and _has_pack:
		var line_arr: Variant = bs.get("_line")
		var who_arr: Variant = bs.get("_who")
		var line_id := ""
		if (line_arr is PackedStringArray or line_arr is Array) and slot < line_arr.size():
			line_id = String(line_arr[slot])
		if line_id != "" and line_id.begins_with("BS"):
			var side := "west"
			if who_arr is Array and slot < (who_arr as Array).size() and (who_arr as Array)[slot] != null:
				var vname := String(bs.call("_voice_of", (who_arr as Array)[slot]))
				if vname.begins_with("east"):
					side = "east"
			var pt_dry := load_ogg("shouts/%s/%s_dry.ogg" % [side, line_id])
			if pt_dry != null:
				var pt_wet := load_ogg("shouts/%s/%s_wet.ogg" % [side, line_id])
				use_dry = pt_dry
				use_wet = pt_wet
				use_from = 0.0
				var now_t := float(bs.get("_t"))
				var said_len := pt_dry.get_length()
				var ring_len := pt_wet.get_length() if pt_wet != null else said_len + 0.22
				var wet_on := bool(bs.get("wet_on"))
				var is_flat := bool(bs.get("flat"))
				var said_end_v: Variant = bs.get("_said_end")
				if said_end_v is PackedFloat64Array:
					var se: PackedFloat64Array = said_end_v
					se[slot] = now_t + said_len
					bs.set("_said_end", se)
				elif said_end_v is Array:
					(said_end_v as Array)[slot] = now_t + said_len
				var stop_dry_v: Variant = bs.get("_stop_dry")
				if stop_dry_v is PackedFloat64Array:
					var sd: PackedFloat64Array = stop_dry_v
					sd[slot] = now_t + said_len + 0.22
					bs.set("_stop_dry", sd)
				elif stop_dry_v is Array:
					(stop_dry_v as Array)[slot] = now_t + said_len + 0.22
				var ends_v: Variant = bs.get("_ends")
				var end_t := now_t + (ring_len if wet_on and not is_flat and pt_wet != null else said_len + 0.22)
				if ends_v is PackedFloat64Array:
					var ea: PackedFloat64Array = ends_v
					ea[slot] = end_t
					bs.set("_ends", ea)
				elif ends_v is Array:
					(ends_v as Array)[slot] = end_t

	var eq_rest: Variant = bs.get("_eq_rest")
	var said_end_now: Variant = bs.get("_said_end")
	if eq_rest != null and (said_end_now is PackedFloat64Array or said_end_now is Array):
		eq_rest.call("wake", slot, float(said_end_now[slot]) - float(bs.get("_t")))

	var dry_arr: Variant = bs.get("_dry")
	if dry_arr is Array and slot < (dry_arr as Array).size():
		var d := (dry_arr as Array)[slot] as AudioStreamPlayer3D
		if d != null:
			d.stream = use_dry
			d.play(use_from)
	var wet_arr: Variant = bs.get("_wet")
	if wet_arr is Array and slot < (wet_arr as Array).size():
		var w := (wet_arr as Array)[slot] as AudioStreamPlayer
		if w != null:
			if bool(bs.get("wet_on")) and not bool(bs.get("flat")) and use_wet != null:
				w.stream = use_wet
				w.play(use_from)
			else:
				w.stop()


func shout_preview(bs: Object, active_lang: String) -> void:
	if bs == null or not is_instance_valid(bs):
		return
	var bs_script := bs.get_script() as Script
	if bs_script == null:
		return
	if not bool(bs_script.get("enabled")):
		return
	var pv_dry := bs.get("_pv_dry") as AudioStreamPlayer
	var pv_wet := bs.get("_pv_wet") as AudioStreamPlayer
	var voices_of: Variant = bs.get("_voices_of")
	if pv_dry == null or not (voices_of is Dictionary):
		return
	var blue_v: Variant = (voices_of as Dictionary).get("BLUE", [])
	if not (blue_v is Array) or (blue_v as Array).is_empty():
		return

	var consts: Dictionary = bs_script.get_script_constant_map()
	var preview_every := float(consts.get("PREVIEW_EVERY", 0.9))
	var now_ms := float(Time.get_ticks_msec())
	var pv_at := float(bs.get("_pv_at"))
	if now_ms - pv_at < preview_every * 1000.0:
		return
	bs.set("_pv_at", now_ms)

	var pv_lines: Array = consts.get("PREVIEW_LINES", ["BS001", "BS012", "BS048", "BS018"])
	if pv_lines.is_empty():
		pv_lines = ["BS001"]
	var pv_n := int(bs.get("_pv_n"))
	var line_id := String(pv_lines[pv_n % pv_lines.size()])
	bs.set("_pv_n", pv_n + 1)

	var dry: AudioStream = null
	var wet: AudioStream = null
	var from := 0.0
	var ring := 1.8

	if active_lang == "pt_BR" and _has_pack and line_id.begins_with("BS"):
		var pt_dry := load_ogg("shouts/west/%s_dry.ogg" % line_id)
		if pt_dry != null:
			dry = pt_dry
			wet = load_ogg("shouts/west/%s_wet.ogg" % line_id)
			from = 0.0
			ring = wet.get_length() if wet != null else pt_dry.get_length() + 0.22

	if dry == null:
		var voice := String((blue_v as Array)[0])
		var by_line: Variant = bs.get("_by_line")
		if not (by_line is Dictionary):
			return
		var takes: Variant = ((by_line as Dictionary).get(voice, {}) as Dictionary).get(line_id, [])
		if not (takes is Array) or (takes as Array).is_empty():
			return
		var take_idx := int((takes as Array)[(pv_n / pv_lines.size()) % (takes as Array).size()])
		var variant := "grass"
		var dry_v: Variant = bs.call("_stream_now", voice, "dry_" + variant)
		var wet_v: Variant = bs.call("_stream_now", voice, "wet_farm_" + variant)
		if not (dry_v is AudioStream):
			return
		dry = dry_v as AudioStream
		wet = wet_v as AudioStream if wet_v is AudioStream else null
		var bank: Dictionary = bs.get("_bank") as Dictionary
		var tk: Dictionary = ((bank["voices"][voice] as Dictionary)["takes"] as Array)[take_idx] as Dictionary
		from = float(tk.get("at", 0.0))
		ring = float(tk.get("ring", 1.8))

	var pv_gen := int(bs.get("_pv_gen")) + 1
	bs.set("_pv_gen", pv_gen)
	var voice_db := float(consts.get("VOICE_DB", 0.0))
	pv_dry.stream = dry
	pv_dry.volume_db = voice_db
	pv_dry.play(from)
	bs.set("previews", int(bs.get("previews")) + 1)

	if pv_wet != null and wet != null and bool(bs.get("wet_on")):
		var wet_dbs: Variant = consts.get("PLACE_WET_DB", [0.0, 0.0, 0.0, -6.0])
		var wdb := float(wet_dbs[3]) if (wet_dbs is Array or wet_dbs is PackedFloat32Array) and wet_dbs.size() > 3 else -6.0
		pv_wet.stream = wet
		pv_wet.volume_db = voice_db + wdb
		pv_wet.play(from)
	elif pv_wet != null:
		pv_wet.stop()

	var tree := (bs as Node).get_tree() if bs is Node else null
	if tree != null:
		tree.create_timer(maxf(ring, 0.2), true).timeout.connect(Callable(bs, "_preview_end").bind(pv_gen))


func load_ogg(rel_subpath: String) -> AudioStream:
	if not _has_pack or rel_subpath == "":
		return null
	if _cache.has(rel_subpath):
		var cached: Variant = _cache[rel_subpath]
		return cached as AudioStream if cached is AudioStream else null
	var abs_path := _audio_dir.path_join(rel_subpath)
	if not FileAccess.file_exists(abs_path):
		_cache[rel_subpath] = null
		return null
	var stream: AudioStream = AudioStreamOggVorbis.load_from_file(abs_path)
	if stream != null:
		stream.set_meta(_VOICE_META, true)
	_cache[rel_subpath] = stream
	return stream


func tutorial_prepare(tut: Object, i: int, active_lang: String) -> void:
	if tut == null or not is_instance_valid(tut):
		return
	var clips_v: Variant = tut.get("_clips")
	var cache_v: Variant = tut.get("_stream_cache")
	if not (clips_v is Array) or not (cache_v is Dictionary):
		return
	var clips: Array = clips_v
	if i < 0 or i >= clips.size() or not (clips[i] is Dictionary):
		return
	var fname := String((clips[i] as Dictionary).get("file", ""))
	if fname == "":
		return
	var res_path := _TUT_PREFIX + fname
	var stream_cache: Dictionary = cache_v
	if active_lang == "pt_BR":
		var pt_stream := load_ogg("tutorial/" + fname)
		if pt_stream != null:
			stream_cache[res_path] = pt_stream
			return
	if stream_cache.has(res_path):
		var existing: Variant = stream_cache[res_path]
		if existing is Object and (existing as Object).has_meta(_VOICE_META):
			stream_cache.erase(res_path)


func hq_stream(hq: Object, path: String, active_lang: String) -> AudioStream:
	if active_lang == "pt_BR" and path.begins_with(_HQ_PREFIX) and path.ends_with(".ogg"):
		var rel := path.trim_prefix(_AUDIO_PREFIX)
		var pt_stream := load_ogg(rel)
		if pt_stream != null:
			return pt_stream
	if hq != null and is_instance_valid(hq):
		var streams_v: Variant = hq.get("_streams")
		if streams_v is Dictionary:
			var streams: Dictionary = streams_v
			if not streams.has(path):
				streams[path] = load(path) if ResourceLoader.exists(path) else null
			var cached: Variant = streams[path]
			return cached as AudioStream if cached is AudioStream else null
	if ResourceLoader.exists(path):
		var loaded: Variant = load(path)
		return loaded as AudioStream if loaded is AudioStream else null
	return null


func hq_preview(host: Node, active_lang: String) -> void:
	if host == null or not is_instance_valid(host):
		return
	var hq := _hq_script()
	if hq == null or not bool(hq.get("enabled")):
		return
	var sl := _sound_levels()
	if sl != null and float(sl.get("hq")) <= 0.0:
		return
	hq.call("ensure_buses")

	var p := host.get_node_or_null("HqPreview") as AudioStreamPlayer
	if p == null:
		p = AudioStreamPlayer.new()
		p.name = "HqPreview"
		p.bus = &"HqVoice"
		p.process_mode = Node.PROCESS_MODE_ALWAYS
		host.add_child(p)
	if p.playing:
		return

	var team_v: Variant = host.get("player_team")
	var team := int(team_v) if team_v != null else 0
	var dir := String(hq.call("dir_for", team))
	var fname := "HC060_%d.ogg" % (1 + randi() % 2)
	var path := dir + fname

	var stream: AudioStream = null
	if active_lang == "pt_BR":
		if path.begins_with(_AUDIO_PREFIX):
			stream = load_ogg(path.trim_prefix(_AUDIO_PREFIX))
		if stream == null:
			stream = load_ogg("hq/west/" + fname)
	if stream == null:
		if not ResourceLoader.exists(path):
			path = _WEST_DIR + fname
		if not ResourceLoader.exists(path):
			return
		var loaded: Variant = load(path)
		if loaded is AudioStream:
			stream = loaded as AudioStream
	if stream == null:
		return

	p.stream = stream
	p.play()

	var fx_beds := 3
	var consts: Dictionary = hq.get_script_constant_map()
	var fx_map: Variant = consts.get("FX")
	if fx_map is Dictionary:
		fx_beds = maxi(int((fx_map as Dictionary).get("vx_bed", 3)), 1)
	var bed_path := _FX_DIR + "vx_bed_%d.wav" % (randi() % fx_beds)
	if not ResourceLoader.exists(bed_path):
		return

	var b := host.get_node_or_null("HqPreviewBed") as AudioStreamPlayer
	if b == null:
		b = AudioStreamPlayer.new()
		b.name = "HqPreviewBed"
		b.bus = &"HqSet"
		b.process_mode = Node.PROCESS_MODE_ALWAYS
		host.add_child(b)
	if b.has_meta("fade"):
		var was: Variant = b.get_meta("fade")
		if was is Tween and (was as Tween).is_valid():
			(was as Tween).kill()

	var bed_v: Variant = load(bed_path)
	if not (bed_v is AudioStream):
		return
	var bed: AudioStream = bed_v as AudioStream
	var need: float = p.stream.get_length() + 0.02
	var bed_db := -9.3
	var lv_map: Variant = consts.get("LEVEL")
	var st_map: Variant = consts.get("STYLE")
	if lv_map is Dictionary and st_map is Dictionary:
		var lv_v: Variant = (lv_map as Dictionary).get("bed")
		var st_v: Variant = (st_map as Dictionary).get("HC060")
		if lv_v is Vector2 and st_v is Dictionary and (st_v as Dictionary).get("weak") is Vector2:
			var lv := lv_v as Vector2
			var weak := (st_v as Dictionary).get("weak") as Vector2
			bed_db = lv.x + lv.y * weak.x + float(consts.get("VREF", -13.3)) - float(consts.get("FX_LOUD", -20.0))

	b.stream = bed
	b.volume_db = -60.0
	b.play(randf() * maxf(bed.get_length() - need - 0.01, 0.0))
	var fade := b.create_tween()
	fade.tween_property(b, "volume_db", bed_db, 0.03)
	fade.tween_interval(maxf(need - 0.05, 0.0))
	fade.tween_property(b, "volume_db", -60.0, 0.02)
	fade.tween_callback(b.stop)
	b.set_meta("fade", fade)


func _hq_script() -> Script:
	if _hq_script_ref == null and ResourceLoader.exists("res://scripts/fx/hq_voice.gd"):
		var s: Variant = load("res://scripts/fx/hq_voice.gd")
		if s is Script:
			_hq_script_ref = s as Script
	return _hq_script_ref


func _sound_levels() -> Script:
	if _sound_levels_ref == null:
		for entry in ProjectSettings.get_global_class_list():
			if String(entry.get("class", "")) == "SoundLevels":
				var p := String(entry.get("path", ""))
				if p != "" and ResourceLoader.exists(p):
					var s: Variant = load(p)
					if s is Script:
						_sound_levels_ref = s as Script
				break
	return _sound_levels_ref
