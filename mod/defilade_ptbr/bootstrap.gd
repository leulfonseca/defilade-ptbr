extends Node
## Defilade PT-BR Autoload entry point.
## - Always mounts the runtime overlay so live language switching works without restarting.
## - Registers the PT-BR Translation when active (default pt_BR; switchable via Options).
## - Injects the Brazilian flag "PORTUGUÊS" button in Options (LanguageRow).
## - Runs universal Control auto-fit and immediate-mode HUD auto-layout callbacks.

const _TRANSLATOR_SCRIPT := preload("translator.gd")
const _PATCHER_SCRIPT := preload("patcher.gd")
const _CREDIT_SCRIPT := preload("credit.gd")
const _LAYOUT_SCRIPT := preload("ui_layout.gd")
const _PICKER_SCRIPT := preload("lang_picker.gd")
const _VOICE_SCRIPT := preload("voice_loader.gd")

var _base_dir: String = ""
var _lang: String = "pt_BR"
var _dub_enabled: bool = true
var _log_missing: bool = false
var _translator: Translation = null
var _tr_active: bool = false
var _layout: RefCounted = null
var _picker: RefCounted = null
var _voice: RefCounted = null
var _miss_timer: float = 0.0
var _released: bool = false
var _locale_pending := false


func _resolve_base_dir() -> String:
	var sp: String = get_script().resource_path
	if sp != "":
		return sp.get_base_dir()
	return OS.get_executable_path().get_base_dir().path_join("defilade_ptbr")


func _load_config() -> void:
	var cfg := ConfigFile.new()
	var cfg_path := _base_dir.path_join("config.cfg")
	var raw_lang := "pt_BR"
	var raw_dub := true
	if cfg.load(cfg_path) == OK:
		raw_lang = String(cfg.get_value("defilade_ptbr", "lang", "pt_BR")).strip_edges()
		raw_dub = bool(cfg.get_value("defilade_ptbr", "dub", true))
		_log_missing = bool(cfg.get_value("defilade_ptbr", "log_missing", false))

	var env_lang := OS.get_environment("DEFILADE_PTBR_LANG").strip_edges()
	if env_lang != "":
		raw_lang = env_lang

	var env_dub := OS.get_environment("DEFILADE_PTBR_DUB").strip_edges().to_lower()
	if env_dub in ["0", "false", "off", "no"]:
		raw_dub = false
	elif env_dub in ["1", "true", "on", "yes"]:
		raw_dub = true

	_lang = _normalize_lang(raw_lang)
	_dub_enabled = raw_dub


static func _normalize_lang(raw: String) -> String:
	var lower := raw.to_lower().replace("-", "_")
	if lower == "en" or lower == "off" or lower == "disabled":
		return "en"
	if lower == "zh_cn" or lower == "zh":
		return "zh_CN"
	return "pt_BR"


func _save_lang(new_lang: String) -> void:
	var cfg := ConfigFile.new()
	var cfg_path := _base_dir.path_join("config.cfg")
	cfg.load(cfg_path)
	cfg.set_value("defilade_ptbr", "lang", new_lang)
	cfg.save(cfg_path)


func _save_dub(enabled: bool) -> void:
	var cfg := ConfigFile.new()
	var cfg_path := _base_dir.path_join("config.cfg")
	cfg.load(cfg_path)
	cfg.set_value("defilade_ptbr", "dub", enabled)
	cfg.save(cfg_path)


func has_voice_pack() -> bool:
	return _voice != null and bool(_voice.call("has_pack"))


func is_dub_enabled() -> bool:
	return _dub_enabled


func _voice_lang() -> String:
	return "pt_BR" if (_lang == "pt_BR" and _dub_enabled) else "en"


func set_dub_enabled(enabled: bool) -> void:
	_dub_enabled = enabled
	_save_dub(enabled)
	if _voice != null:
		_voice.call("clear_cache")
	if _picker != null:
		_picker.call("refresh_dub", self)


func toggle_dubbing() -> void:
	set_dub_enabled(not _dub_enabled)


func _init() -> void:
	Engine.set_meta(&"defilade_ptbr", self)
	_layout = _LAYOUT_SCRIPT.new()
	_picker = _PICKER_SCRIPT.new()
	_base_dir = _resolve_base_dir()
	_voice = _VOICE_SCRIPT.new(_base_dir)
	_load_config()
	if OS.get_environment("DEFILADE_PTBR_MODE") == "probe" and _lang == "en":
		return
	var msg_path := _base_dir.path_join("messages_pt_BR.json")
	_PATCHER_SCRIPT.ensure_and_mount("pt_BR", msg_path)


func _ready() -> void:
	if OS.get_environment("DEFILADE_PTBR_MODE") == "probe":
		_run_probe.call_deferred()

	var ver := FileAccess.get_file_as_string(_base_dir.path_join("VERSION")).strip_edges()
	get_tree().node_added.connect(_on_node_added.bind(ver))

	# Preload PT-BR translator bundle so live switching is instantaneous
	var tr: Translation = _TRANSLATOR_SCRIPT.new()
	tr.locale = "pt_BR"
	tr.log_missing = _log_missing
	var msg_path := _base_dir.path_join("messages_pt_BR.json")
	var pat_path := _base_dir.path_join("patterns_pt_BR.json")
	if tr.load_bundle(msg_path, pat_path):
		_translator = tr
	else:
		push_warning("[Defilade_ptbr] Falha ao carregar pacote de tradução: " + msg_path)

	if _lang == "pt_BR" and _translator != null:
		TranslationServer.add_translation(_translator)
		_tr_active = true
		_restore_locale()
		print("[Defilade_ptbr] Tradução PT-BR carregada (%s)" % [ver if ver != "" else "dev"])
	elif _lang == "zh_CN":
		_apply_native_lang("zh_CN")
	else:
		_apply_native_lang("en")

	set_process(_log_missing)


func _on_node_added(n: Node, ver: String) -> void:
	_CREDIT_SCRIPT.watch(n, ver)
	_picker.call("watch", n, self)
	_layout.call("watch", n)


func switch_language(new_lang: String) -> void:
	var target := _normalize_lang(new_lang)
	_lang = target
	_save_lang(target)

	if target == "pt_BR":
		if _translator != null and not _tr_active:
			TranslationServer.add_translation(_translator)
			_tr_active = true
		_apply_native_lang("en", true)
		TranslationServer.set_locale("pt_BR")
	elif target == "zh_CN":
		if _translator != null and _tr_active:
			TranslationServer.remove_translation(_translator)
			_tr_active = false
		_apply_native_lang("zh_CN", true)
	else:
		if _translator != null and _tr_active:
			TranslationServer.remove_translation(_translator)
			_tr_active = false
		_apply_native_lang("en", true)
		TranslationServer.set_locale("en")

	if _voice != null:
		_voice.call("clear_cache")

	_picker.call("refresh_all", _lang)
	_picker.call("refresh_dub", self)
	if get_tree() != null and get_tree().root != null:
		_layout.call("refresh_all", get_tree().root)


func _apply_native_lang(id: String, persist: bool = false) -> void:
	const NATIVE := "res://scripts/ui/language.gd"
	if ResourceLoader.exists(NATIVE):
		var native := load(NATIVE)
		if native is Script:
			var cur: Variant = native.get("current")
			if String(cur) != id:
				var fn := "choose" if persist and Callable(native, "choose").is_valid() else "use"
				if Callable(native, fn).is_valid():
					Callable(native, fn).call(id)


func _process(delta: float) -> void:
	if not _log_missing or _translator == null:
		return
	_miss_timer += delta
	if _miss_timer >= 15.0:
		_miss_timer = 0.0
		_translator.call("flush_misses", "user://defilade_ptbr/misses_pt_BR.tsv")


func _queue_locale_check() -> void:
	if _locale_pending or _released or _lang != "pt_BR" or not _tr_active:
		return
	_locale_pending = true
	_restore_locale.call_deferred()


func _restore_locale() -> void:
	if _released or _lang != "pt_BR" or not _tr_active:
		_locale_pending = false
		return
	_apply_native_lang("en", true)
	if TranslationServer.get_locale() != "pt_BR":
		TranslationServer.set_locale("pt_BR")
	_locale_pending = false


func _notification(what: int) -> void:
	if what == NOTIFICATION_TRANSLATION_CHANGED:
		_queue_locale_check()
		if _layout != null and get_tree() != null and get_tree().root != null:
			_layout.call_deferred("refresh_all", get_tree().root)
	elif what == NOTIFICATION_WM_CLOSE_REQUEST:
		if _log_missing and _translator != null:
			_translator.call("flush_misses", "user://defilade_ptbr/misses_pt_BR.tsv")
	elif what == NOTIFICATION_PREDELETE:
		_release()


func _exit_tree() -> void:
	_release()


func _release() -> void:
	if _released:
		return
	_released = true
	if Engine.has_meta(&"defilade_ptbr"):
		Engine.remove_meta(&"defilade_ptbr")
	if _translator != null:
		if _log_missing:
			_translator.call("flush_misses", "user://defilade_ptbr/misses_pt_BR.tsv")
		if _tr_active:
			TranslationServer.remove_translation(_translator)
			_tr_active = false
		_translator = null


# ==============================================================================
# Callbacks invoked from patched .gdc UI scripts (via Engine.get_meta("defilade_ptbr"))
# ==============================================================================

func ui_fix_squad_deck(deck: Variant) -> void:
	if _layout != null and deck is Control:
		_layout.call("fix_squad_deck", deck)


func ui_fix_rparts(node: Variant) -> void:
	if _layout != null and node is Object:
		_layout.call("fix_rparts_owner", node)


func ui_fix_parts(node: Variant) -> void:
	if _layout != null and node is Object:
		_layout.call("fix_parts_owner", node)


func ui_rebalance_parts(parts: Variant) -> void:
	if _layout != null:
		_layout.call("rebalance_parts", parts)


func ui_word_for(id: int, room: float) -> Array:
	if _layout != null:
		return _layout.call("word_for", id, room)
	return ["", 9]


func ui_ammo_chip_rects(x0: float, x1: float, y: float) -> Array:
	if _layout != null:
		return _layout.call("ammo_chip_rects", x0, x1, y)
	var eq := floorf((x1 - x0 - 8.0) * 0.5)
	return [Rect2(x0, y, eq, 22.0), Rect2(x1 - eq, y, eq, 22.0)]


func ui_direct_parts(strip: Variant) -> Array:
	if _layout != null:
		return _layout.call("direct_parts", strip)
	return []


func ui_on_option_value(row: Variant) -> void:
	if _layout != null:
		_layout.call("on_option_value", row)


func voice_tutorial_prepare(tut: Variant, i: int) -> void:
	if _voice != null and tut is Object:
		_voice.call("tutorial_prepare", tut, i, _voice_lang())


func voice_hq_stream(hq: Variant, path: String) -> AudioStream:
	if _voice != null:
		var s: Variant = _voice.call("hq_stream", hq, path, _voice_lang())
		return s as AudioStream if s is AudioStream else null
	if ResourceLoader.exists(path):
		var loaded: Variant = load(path)
		return loaded as AudioStream if loaded is AudioStream else null
	return null


func voice_hq_preview(host: Variant) -> void:
	if _voice != null and host is Node:
		_voice.call("hq_preview", host, _voice_lang())


func voice_radio_take(x: Variant) -> Dictionary:
	if _voice != null:
		var r: Variant = _voice.call("radio_take", x, _voice_lang())
		if r is Dictionary:
			return r as Dictionary
	if x is Dictionary:
		var d: Dictionary = x
		return d if d.has("stream") and d["stream"] != null else {}
	if x is AudioStream:
		return {"stream": x, "from": 0.0, "dur": (x as AudioStream).get_length()}
	return {}


func voice_shout_arm(bs: Variant, slot: int, gen: int, dry: Variant, wet: Variant, from: float) -> void:
	if _voice != null and bs is Object:
		_voice.call("shout_arm", bs, slot, gen, dry as AudioStream, wet as AudioStream, from, _voice_lang())


func voice_shout_preview(bs: Variant) -> void:
	if _voice != null and bs is Object:
		_voice.call("shout_preview", bs, _voice_lang())


func _run_probe() -> void:
	await get_tree().process_frame
	var path := OS.get_environment("DEFILADE_PTBR_PROBE")
	var s: Variant = load(path) if path != "" else null
	if s is GDScript:
		await s.new().run(self)
	else:
		push_warning("[Defilade_ptbr] Probe script not found: " + path)
	get_tree().quit()
