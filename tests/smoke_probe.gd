extends RefCounted
## Live verification probe:
## 1. Verifies locale, translator, Brazilian flag icon, dynamic language switching
## 2. Verifies proportional auto-layout on the 4-button row [BREACH, BLOW, DEFEND, BOUND]
## 3. Inventories res://Assets/Audio/ voice files and inspects workshop_page.gd capabilities.


func run(boot: Node) -> void:
	var out_path := OS.get_environment("DEFILADE_PTBR_PROBE_OUT")
	var samples := [
		["", "SINGLE PLAYER"],
		["", "OPTIONS"],
		["", "QUIT"],
		["", "2 MEN LEFT"],
		["", "EARLY ACCESS · v0.1.249  build 17 Dec 19:02 · © 2026 RBGames"],
		["scripts/ui/campaign_base_panel.gdc", "TRAIN"],
		["scripts/ui/command_wheel.gdc", "HOLD"],
		["scripts/weapons/scope_view.gdc", "OVER"],
	]
	var results := {}
	for pair in samples:
		results[pair[0] + "|" + pair[1]] = String(TranslationServer.translate(pair[1], pair[0]))

	# Verify proportional rebalance on the exact 4-button row from SquadDeck (width 338px)
	var ds: Script = load("res://scripts/ui/dossier.gd")
	if ds != null and Callable(ds, "type").is_valid():
		Callable(ds, "type").call()
	var test_parts := [
		[24, Rect2(12.0, 100.0, 112.0, 24.0), 0],
		[25, Rect2(128.0, 100.0, 83.0, 24.0), 0],
		[1, Rect2(215.0, 100.0, 66.0, 24.0), 0],
		[26, Rect2(285.0, 100.0, 65.0, 24.0), 0],
	]
	boot.call("ui_rebalance_parts", test_parts)
	var rebalanced := []
	var word_checks := []
	for e in test_parts:
		var r: Rect2 = e[1]
		rebalanced.append([e[0], r.position.x, r.size.x])
		var wp: Array = boot.call("ui_word_for", int(e[0]), r.size.x - 24.0)
		word_checks.append([e[0], wp[0], wp[1]])

	# Verify Brazilian flag texture generation
	var picker: Variant = boot.get("_picker")
	var flag_size := [0, 0]
	if picker != null:
		var tex: Variant = picker.call("_get_flag_texture")
		if tex is Texture2D:
			flag_size = [(tex as Texture2D).get_width(), (tex as Texture2D).get_height()]

	# Verify dynamic language switch pt_BR -> en -> pt_BR
	boot.call("switch_language", "en")
	var en_opt := String(TranslationServer.translate("OPTIONS", ""))
	boot.call("switch_language", "pt_BR")
	var pt_opt := String(TranslationServer.translate("OPTIONS", ""))

	# Inventory voice/audio assets under res://Assets/Audio/
	var audio_stats := {}
	_scan_audio("res://Assets/Audio", audio_stats)

	# Inspect workshop_page.gd methods/consts
	var ws_info := {}
	if ResourceLoader.exists("res://scripts/ui/workshop_page.gd"):
		var ws: Script = load("res://scripts/ui/workshop_page.gd")
		if ws != null:
			var mlist := []
			for m in ws.get_script_method_list():
				mlist.append(String(m["name"]))
			ws_info["methods"] = mlist
			var clist := {}
			for ck in ws.get_script_constant_map():
				var v: Variant = ws.get_script_constant_map()[ck]
				if v is String or v is int or v is bool:
					clist[String(ck)] = v
			ws_info["consts"] = clist

	var report := {
		"locale": TranslationServer.get_locale(),
		"translator_loaded": boot.get("_translator") != null,
		"flag_size": flag_size,
		"switch_test": {"en": en_opt, "pt_BR": pt_opt},
		"rebalanced_row": rebalanced,
		"word_fit_checks": word_checks,
		"samples": results,
		"audio_folders": audio_stats,
		"workshop": ws_info,
	}
	var txt := JSON.stringify(report, "  ")
	if out_path != "":
		var f := FileAccess.open(out_path, FileAccess.WRITE)
		if f != null:
			f.store_string(txt)
			f.close()


func _scan_audio(dir_path: String, stats: Dictionary) -> void:
	var d := DirAccess.open(dir_path)
	if d == null:
		return
	d.list_dir_begin()
	var n := d.get_next()
	while n != "":
		if not n.begins_with("."):
			var full := dir_path.path_join(n)
			if d.current_is_dir():
				_scan_audio(full, stats)
			else:
				var ext := n.get_extension().to_lower()
				if ext in ["ogg", "wav", "mp3", "json"]:
					var rel := dir_path.trim_prefix("res://Assets/Audio")
					var top := rel.trim_prefix("/").split("/")[0] if rel != "" else "(root)"
					if not stats.has(top):
						stats[top] = {"audio": 0, "json": 0, "bytes": 0}
					if ext == "json":
						stats[top]["json"] = int(stats[top]["json"]) + 1
					else:
						stats[top]["audio"] = int(stats[top]["audio"]) + 1
					var fa := FileAccess.open(full, FileAccess.READ)
					if fa != null:
						stats[top]["bytes"] = int(stats[top]["bytes"]) + fa.get_length()
						fa.close()
		n = d.get_next()
	d.list_dir_end()
