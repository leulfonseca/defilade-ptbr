extends Translation
## Custom PT-BR Translation: exact lookup -> regex patterns -> missing-string log.
## Cached by (context, source) to keep per-frame overhead negligible.

const MAX_CACHE := 8192
const MAX_MISSES := 4096
const WRAP_SUFFIX := "#w"

var exact_default: Dictionary = {}       # msgid -> msgstr (ui)
var exact_ctx: Dictionary = {}           # "ctx\u0004msgid" -> msgstr (script & per-file)
var patterns: Array = []                 # [{regex, replace, prefix, contains}]
var log_missing: bool = false
var calls := 0
var resolve_usec := 0

var _pat_by_key: Dictionary = {}
var _pat_rest: Array = []
var _cache: Dictionary = {}
var _cache_size := 0
var _misses: Dictionary = {}
var _outputs: Dictionary = {}            # translated outputs (avoid false missing logs)
var _skip_rx: RegEx = null
var _word_rx: RegEx = null
var _seg_rx: RegEx = null


func _init() -> void:
	_skip_rx = RegEx.new()
	_skip_rx.compile("^([0-9\\s.,:/%+-]+|v[0-9]+\\.[0-9]+.*|.*\\bFPS\\b.*)$")
	_word_rx = RegEx.new()
	_word_rx.compile("[A-Za-z][A-Za-z']*")
	_seg_rx = RegEx.new()
	_seg_rx.compile("[.!?;:][ \\t\\n\\r\\f\\v]+")


func load_bundle(messages_path: String, patterns_path: String) -> bool:
	exact_default.clear()
	exact_ctx.clear()
	patterns.clear()
	_pat_by_key.clear()
	_pat_rest.clear()
	_cache.clear()
	_cache_size = 0
	_misses.clear()
	_outputs.clear()

	if not FileAccess.file_exists(messages_path):
		push_warning("[Defilade_ptbr] Arquivo de tradução não encontrado: " + messages_path)
		return false
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(messages_path))
	if not (parsed is Dictionary):
		push_warning("[Defilade_ptbr] Formato inválido em: " + messages_path)
		return false
	var ui_dict: Variant = parsed.get("ui", {})
	if ui_dict is Dictionary:
		for k in ui_dict:
			var v: String = String(ui_dict[k])
			if v == "":
				continue
			var ks := String(k)
			if ks.contains("\u0004"):
				exact_ctx[ks] = v
			else:
				exact_default[ks] = v
			_outputs[v] = true

	if FileAccess.file_exists(patterns_path):
		var p_parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(patterns_path))
		if p_parsed is Array:
			for item in p_parsed:
				if not (item is Dictionary):
					continue
				var rx_src := String(item.get("regex", ""))
				var repl := String(item.get("replace", ""))
				if rx_src == "" or repl == "":
					continue
				var rx := RegEx.new()
				if rx.compile(rx_src) != OK:
					push_warning("[Defilade_ptbr] Ignorando padrão inválido: " + rx_src)
					continue
				var pat := {
					"regex": rx,
					"replace": repl,
					"prefix": String(item.get("prefix", "")),
					"contains": String(item.get("contains", "")),
				}
				var idx := patterns.size()
				patterns.append(pat)
				var key := String(item.get("key", ""))
				if key == "":
					_pat_rest.append(idx)
				else:
					if not _pat_by_key.has(key):
						_pat_by_key[key] = []
					_pat_by_key[key].append(idx)
	return true


func _get_message(src_message: StringName, context: StringName) -> StringName:
	calls += 1
	var sub: Variant = _cache.get(context)
	if sub != null:
		var hit: Variant = sub.get(src_message)
		if hit != null:
			return hit
	var t0 := Time.get_ticks_usec()
	var res := _resolve(String(src_message), String(context))
	resolve_usec += Time.get_ticks_usec() - t0
	if sub == null or _cache_size >= MAX_CACHE:
		if _cache_size >= MAX_CACHE:
			_cache.clear()
			_cache_size = 0
		sub = {}
		_cache[context] = sub
	sub[src_message] = res
	_cache_size += 1
	return res


func _get_plural_message(
	src_message: StringName,
	src_plural_message: StringName,
	n: int,
	context: StringName
) -> StringName:
	var hit := _get_message(src_message if n == 1 else src_plural_message, context)
	if hit != &"":
		return hit
	return _get_message(src_message, context)


func _resolve(src: String, ctx: String) -> StringName:
	if src == "":
		return &""
	if ctx != "" and not ctx.begins_with("scripts/") and ctx != "script" and not ctx.ends_with(WRAP_SUFFIX):
		return StringName(exact_ctx.get(ctx + "\u0004" + src, ""))
	if ctx == "scripts/ui/chat_box.gdc":
		for suffix in [" left", " joined"]:
			if src.ends_with(suffix) and src.length() > suffix.length():
				var line := _exact("%s" + suffix, ctx)
				if line != "":
					return StringName(line.replace("%s", src.trim_suffix(suffix)))
	if ctx == "" and src.begins_with("ON THE SCREEN NOW:  "):
		var sides := src.trim_prefix("ON THE SCREEN NOW:  ").split("  against  ")
		for i in sides.size():
			var cut := sides[i].rfind(" ")
			while cut > 0:
				var team := sides[i].left(cut)
				var side := _exact(team, ctx)
				if side == "" and team.begins_with("SQUAD ") and team.substr(6).is_valid_int():
					side = _translate_text(team, ctx, 1)
				if side != "":
					var officer := sides[i].substr(cut + 1)
					var title := _exact(officer, ctx) if officer.begins_with("THE ") else ""
					sides[i] = side + " " + (title if title != "" else officer)
					break
				cut = sides[i].rfind(" ", cut - 1)
		var hdr := _exact("ON THE SCREEN NOW:  ", ctx)
		return StringName((hdr if hdr != "" else "NA TELA AGORA:  ") + "  VS  ".join(sides))
	if ctx == "" and src.begins_with("to "):
		const BACK := "      reading back, PAGE DOWN for the newest"
		var audience := src.trim_suffix(BACK)
		var hint := _exact(audience, ctx)
		if hint == "":
			var tmpl := _exact("to %s", ctx)
			if tmpl != "":
				hint = tmpl.replace("%s", audience.trim_prefix("to "))
		if hint != "":
			var back_tr := _exact(BACK, ctx)
			return StringName(hint + ((back_tr if back_tr != "" else BACK) if audience != src else ""))
	var file_ctx := ctx.trim_suffix(WRAP_SUFFIX) if ctx.ends_with(WRAP_SUFFIX) else ctx
	var out := _translate_text(src, file_ctx, 0)
	if out == "" and (file_ctx == "scripts/ui/speech_bubbles.gdc" or file_ctx == "scripts/ui/bubble_glass.gdc"):
		var up := src.to_upper()
		if up != src:
			var up_tr := _translate_text(up, file_ctx, 0)
			if up_tr != "":
				out = _sentence_case(up_tr)
	if out == "" and ctx == "scripts/ui/after_action.gdc" and (
		src.begins_with("The attack on ") or src.begins_with("Take point ") or src.begins_with("Push ")
	):
		out = _translate_text(src.to_upper(), file_ctx, 0)
	if out == "" and log_missing:
		_record_miss(src, file_ctx)
	return StringName(out)


static func _sentence_case(s: String) -> String:
	var low := s.to_lower()
	var chars := PackedStringArray()
	var cap_next := true
	for i in low.length():
		var ch := low.substr(i, 1)
		if cap_next and ch != " " and ch != "(" and ch != "\"" and ch != "'":
			chars.append(ch.to_upper())
			cap_next = false
		else:
			chars.append(ch)
			if ch == "." or ch == "!" or ch == "?":
				cap_next = true
	var res := "".join(chars)
	for acr: String in ["Rpg", "rpg", "Cqb", "cqb", "Qg", "qg", "Bmp", "bmp", "Btr", "btr"]:
		var up_a := acr.to_upper()
		res = res.replace(" " + acr + " ", " " + up_a + " ")
		if res.begins_with(acr + " ") or res.begins_with(acr + "!") or res.begins_with(acr + "?"):
			res = up_a + res.substr(acr.length())
	return res


func _exact(src: String, ctx: String) -> String:
	if ctx == "":
		var v: Variant = exact_default.get(src)
		if v != null:
			return v
		return String(exact_ctx.get("script\u0004" + src, ""))
	var w: Variant = exact_ctx.get(ctx + "\u0004" + src)
	if w != null:
		return w
	if ctx.begins_with("scripts/"):
		w = exact_ctx.get("script\u0004" + src)
		if w != null:
			return w
	return String(exact_default.get(src, ""))


func _translate_text(src: String, ctx: String, depth: int, segment := false) -> String:
	var hit := _exact(src, ctx)
	if hit != "" or depth > 2 or patterns.is_empty():
		return hit
	if depth <= 1 and src.ends_with(" left") and src.contains(" left       "):
		var teams := src.split("       ")
		for i in teams.size():
			var line := _translate_text(teams[i], ctx, depth)
			if line != "":
				teams[i] = line
		return "       ".join(teams)
	if depth <= 1 and not src.contains("\n") and src.contains(" "):
		var parts := _translate_sentences(src, ctx)
		if parts != "":
			return parts
	var idx: Dictionary = {}
	for k in _pat_rest:
		idx[k] = true
	for wm in _word_rx.search_all(src):
		var cands: Variant = _pat_by_key.get(wm.get_string())
		if cands != null:
			for k in cands:
				idx[k] = true
	var order: Array = idx.keys()
	order.sort()
	for k in order:
		var out := _apply_pattern(patterns[k], src, ctx, depth, segment)
		if out != "":
			return out
	if depth <= 1 and src.contains(" · "):
		const sep := " · "
		var fields := src.split(sep)
		var changed := false
		for i in fields.size():
			var part := fields[i].strip_edges()
			var val := _translate_text(part, ctx, depth + 1) if part != "" else ""
			if val != "":
				fields[i] = fields[i].replace(part, val)
				changed = true
			elif part.length() > 1 and _word_rx.search(part) != null:
				changed = false
				break
		if changed:
			return sep.join(fields)
	if depth == 0 and src.contains("\n"):
		return _translate_lines(src, ctx)
	return ""


func _translate_sentences(src: String, ctx: String) -> String:
	var cuts: Array[int] = [0]
	for m in _seg_rx.search_all(src):
		cuts.append(m.get_end())
	if cuts[-1] != src.length():
		cuts.append(src.length())
	if cuts.size() < 3:
		return ""
	var best: Dictionary = {0: ""}
	for j in range(1, cuts.size()):
		for i in range(j - 1, -1, -1):
			if not best.has(i) or (i == 0 and j == cuts.size() - 1):
				continue
			var seg := src.substr(cuts[i], cuts[j] - cuts[i])
			var t := _translate_text(seg, ctx, 2, true)
			var core := seg.rstrip(" \t\n\r\f\v")
			if t == "" and core != seg:
				t = _translate_text(core, ctx, 2, true)
				if t != "":
					t += seg.substr(core.length())
			if t != "":
				best[j] = best[i] + t
				break
	return best.get(cuts.size() - 1, "")


func _translate_lines(src: String, ctx: String) -> String:
	var lines := src.split("\n")
	var missed: PackedStringArray = []
	for i in lines.size():
		var ln := lines[i]
		if ln == "":
			continue
		var t := _translate_text(ln + "\n", ctx, 1).trim_suffix("\n")
		if t == "":
			t = _translate_text(ln, ctx, 1)
		if t != "":
			lines[i] = t
		else:
			missed.append(ln)
	if missed.size() == lines.size() - lines.count(""):
		return ""
	if log_missing:
		for ln in missed:
			_record_miss(ln, ctx)
	return "\n".join(lines)


func _apply_pattern(pat: Dictionary, src: String, ctx: String, depth: int, segment: bool) -> String:
	var pref: String = pat["prefix"]
	if pref != "" and not src.begins_with(pref):
		return ""
	var cont: String = pat["contains"]
	if cont != "" and not src.contains(cont):
		return ""
	var m: RegExMatch = (pat["regex"] as RegEx).search(src)
	if m == null:
		return ""
	var out: String = pat["replace"]
	for i in range(m.get_group_count(), 0, -1):
		var grp := m.get_string(i)
		var tk := "$t%d" % i
		if out.contains(tk):
			var t := _translate_text(grp, ctx, depth + 1)
			if segment and grp != "" and t == "":
				return ""
			if t == "" and log_missing:
				_record_miss(grp, ctx)
			out = out.replace(tk, t if t != "" else grp)
		var rk := "$T%d" % i
		if out.contains(rk):
			var r := _translate_text(grp, ctx, depth + 1)
			if r == "":
				return ""
			out = out.replace(rk, r)
		out = out.replace("$%d" % i, grp)
	return out


func _record_miss(src: String, ctx: String) -> void:
	if src.length() < 2 or _misses.size() >= MAX_MISSES:
		return
	if _outputs.has(src) or _skip_rx.search(src) != null:
		return
	var k := ctx + "\t" + src
	_misses[k] = int(_misses.get(k, 0)) + 1


func flush_misses(out_path: String) -> void:
	if _misses.is_empty():
		return
	DirAccess.make_dir_recursive_absolute(out_path.get_base_dir())
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	if f == null:
		return
	f.store_line("count\tctx\ttext")
	for k in _misses:
		var clean := String(k).replace("\n", "\\n")
		f.store_line("%d\t%s" % [int(_misses[k]), clean])
	f.close()
