extends RefCounted
## Injects a native-styled "PORTUGUÊS" button with a crisp Brazilian flag icon into
## Defilade's Options language bar (LanguageRow) for live runtime language switching.

const _ACCENT := Color(0.87, 0.73, 0.44)
const _DIM := Color(0.74, 0.77, 0.80)
const _INK := Color(0.94, 0.95, 0.96)
const _ATTACHED := &"_ptbr_lang_row_attached"
const _DUB_ATTACHED := &"_ptbr_dub_row_attached"

var _flag_tex: ImageTexture = null
var _rows: Array = []  # Array of {row, lang_lbl, btns: Dictionary}
var _dub_rows: Array = []  # Array of Button (MenuStyle.option_row)
var _menu_style_ref: Script = null


func watch(n: Node, boot: Node) -> void:
	if n is Button:
		if n.has_meta("lang") and String(n.get_meta("lang")) == "zh_CN":
			_attach.call_deferred(n as Button, boot)
		elif n.has_meta("slider") and (n as Button).text == "High command":
			_attach_dub_row.call_deferred(n as Button, boot)


func _attach(zh_btn: Button, boot: Node) -> void:
	if not is_instance_valid(zh_btn):
		return
	var row := zh_btn.get_parent()
	if not (row is HBoxContainer) or row.has_meta(_ATTACHED):
		return
	row.set_meta(_ATTACHED, true)

	var en_btn: Button = null
	var lang_lbl: Label = null
	for ch in row.get_children():
		if ch is Button and ch.has_meta("lang") and String(ch.get_meta("lang")) == "en":
			en_btn = ch as Button
		elif ch is Label and String((ch as Label).text).to_upper() in ["LANGUAGE", "IDIOMA", "语言"]:
			lang_lbl = ch as Label

	if en_btn == null:
		return

	var pt_btn := _make_pt_button(en_btn)
	row.add_child(pt_btn)
	row.move_child(pt_btn, zh_btn.get_index() + 1)

	var entry := {
		"row": row,
		"lang_lbl": lang_lbl,
		"btns": {
			"en": en_btn,
			"zh_CN": zh_btn,
			"pt_BR": pt_btn,
		},
	}
	_rows.append(entry)

	pt_btn.pressed.connect(func() -> void:
		boot.call("switch_language", "pt_BR")
	)
	en_btn.pressed.connect(func() -> void:
		boot.call("switch_language", "en")
	)
	zh_btn.pressed.connect(func() -> void:
		boot.call("switch_language", "zh_CN")
	)

	refresh_all(String(boot.get("_lang")))


func _make_pt_button(template: Button) -> Button:
	var b := Button.new()
	b.auto_translate_mode = Node.AUTO_TRANSLATE_MODE_DISABLED
	b.text = "PORTUGUÊS"
	b.icon = _get_flag_texture()
	b.icon_alignment = HORIZONTAL_ALIGNMENT_LEFT
	b.flat = template.flat
	b.alignment = template.alignment
	b.focus_mode = template.focus_mode
	b.mouse_default_cursor_shape = template.mouse_default_cursor_shape
	b.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	b.set_meta("lang", "pt_BR")

	# Match MenuStyle.item typography & styleboxes directly from the sibling ENGLISH button
	var f := template.get_theme_font(&"font")
	if f != null:
		b.add_theme_font_override(&"font", f)
	var fs := template.get_theme_font_size(&"font_size")
	if fs > 0:
		b.add_theme_font_size_override(&"font_size", fs)
	for sb_name in [&"normal", &"hover", &"pressed", &"focus", &"disabled"]:
		if template.has_theme_stylebox_override(sb_name):
			b.add_theme_stylebox_override(sb_name, template.get_theme_stylebox(sb_name))
	b.add_theme_constant_override(&"h_separation", 8)

	b.mouse_entered.connect(func() -> void:
		if b.focus_mode != Control.FOCUS_NONE:
			b.grab_focus()
	)
	return b


func refresh_all(active_lang: String) -> void:
	var alive: Array = []
	for entry in _rows:
		var row: Variant = entry["row"]
		if not is_instance_valid(row):
			continue
		alive.append(entry)
		var lbl: Variant = entry["lang_lbl"]
		if is_instance_valid(lbl) and lbl is Label:
			if active_lang == "pt_BR":
				(lbl as Label).text = "IDIOMA"
			elif active_lang == "zh_CN":
				(lbl as Label).text = "语言"
			else:
				(lbl as Label).text = "LANGUAGE"
		var btns: Dictionary = entry["btns"]
		for id in btns:
			var b: Variant = btns[id]
			if not is_instance_valid(b) or not (b is Button):
				continue
			var on := (String(id) == active_lang)
			var btn := b as Button
			btn.add_theme_color_override(&"font_color", _ACCENT if on else _DIM)
			btn.add_theme_color_override(&"font_hover_color", _ACCENT if on else _INK)
			btn.add_theme_color_override(&"font_focus_color", _ACCENT if on else _INK)
			btn.add_theme_color_override(&"font_pressed_color", _ACCENT)
			btn.add_theme_color_override(&"font_hover_pressed_color", _ACCENT)
	_rows = alive


func _menu_style() -> Script:
	if _menu_style_ref == null and ResourceLoader.exists("res://scripts/ui/menu_style.gd"):
		var s: Variant = load("res://scripts/ui/menu_style.gd")
		if s is Script:
			_menu_style_ref = s as Script
	return _menu_style_ref


func _attach_dub_row(anchor: Button, boot: Node) -> void:
	if not is_instance_valid(anchor):
		return
	var col := anchor.get_parent()
	if not (col is VBoxContainer) or col.has_meta(_DUB_ATTACHED):
		return
	var ms := _menu_style()
	if ms == null:
		return
	col.set_meta(_DUB_ATTACHED, true)

	var width := anchor.custom_minimum_size.x if anchor.custom_minimum_size.x > 0.0 else 380.0
	var row_v: Variant = ms.call("option_row", "Dublagem PT-BR", "", width)
	if not (row_v is Button):
		return
	var row := row_v as Button
	row.name = "PtBrDubToggle"
	row.mouse_default_cursor_shape = anchor.mouse_default_cursor_shape
	row.auto_translate_mode = Node.AUTO_TRANSLATE_MODE_DISABLED
	if row.has_meta("value"):
		var vlbl: Variant = row.get_meta("value")
		if vlbl is Node:
			(vlbl as Node).auto_translate_mode = Node.AUTO_TRANSLATE_MODE_DISABLED
	col.add_child(row)
	col.move_child(row, anchor.get_index() + 1)
	_dub_rows.append(row)

	row.mouse_entered.connect(func() -> void:
		if not row.disabled and row.focus_mode != Control.FOCUS_NONE:
			row.grab_focus()
	)
	row.pressed.connect(func() -> void:
		if bool(boot.call("has_voice_pack")):
			boot.call("toggle_dubbing")
	)
	refresh_dub(boot)


func refresh_dub(boot: Node) -> void:
	var ms := _menu_style()
	var lang := String(boot.get("_lang"))
	var has_pack := bool(boot.call("has_voice_pack"))
	var enabled := bool(boot.call("is_dub_enabled"))
	var active := has_pack and enabled and lang == "pt_BR"

	var lbl_text := "Dublagem PT-BR"
	var val_text := ""
	var col := _DIM
	if lang == "en":
		lbl_text = "PT-BR Dubbing"
		if not has_pack:
			val_text = "NOT INSTALLED"
		elif not enabled:
			val_text = "OFF"
		else:
			val_text = "PT-BR ONLY"
	elif lang == "zh_CN":
		lbl_text = "葡语配音"
		val_text = "未安装" if not has_pack else ("关闭" if not enabled else "仅葡语")
	else:
		if not has_pack:
			val_text = "NÃO INSTALADA"
		elif enabled:
			val_text = "LIGADO"
			col = _ACCENT
		else:
			val_text = "DESLIGADO"

	var alive: Array = []
	for r_v in _dub_rows:
		if not is_instance_valid(r_v) or not (r_v is Button):
			continue
		var r := r_v as Button
		alive.append(r)
		r.text = lbl_text
		r.disabled = not has_pack
		if ms != null:
			ms.call("set_value", r, val_text, col if not active else _ACCENT)
	_dub_rows = alive


## Procedurally generates a crisp 22x15 Brazilian flag icon (4x supersampled -> Lanczos).
func _get_flag_texture() -> ImageTexture:
	if _flag_tex != null:
		return _flag_tex
	var w := 88
	var h := 60
	var img := Image.create(w, h, false, Image.FORMAT_RGBA8)
	var green := Color(0.0, 0.612, 0.231, 1.0)    # #009C3B
	var yellow := Color(1.0, 0.875, 0.0, 1.0)     # #FFDF00
	var blue := Color(0.0, 0.153, 0.463, 1.0)     # #002776
	var white := Color(0.97, 0.98, 0.99, 1.0)
	var border := Color(0.0, 0.0, 0.0, 0.45)

	var cx := float(w) * 0.5
	var cy := float(h) * 0.5
	var dx_max := float(w) * 0.39
	var dy_max := float(h) * 0.37
	var r := float(h) * 0.255

	# White equatorial arc centered below the globe
	var arc_cx := cx - float(w) * 0.06
	var arc_cy := cy + float(h) * 0.44
	var arc_r_in := float(h) * 0.40
	var arc_r_out := float(h) * 0.47

	for y in h:
		for x in w:
			var px := float(x) + 0.5
			var py := float(y) + 0.5
			var col := green
			# Yellow diamond
			if absf(px - cx) / dx_max + absf(py - cy) / dy_max <= 1.0:
				col = yellow
			# Blue globe
			var d2 := (px - cx) * (px - cx) + (py - cy) * (py - cy)
			if d2 <= r * r:
				col = blue
				var ad := sqrt((px - arc_cx) * (px - arc_cx) + (py - arc_cy) * (py - arc_cy))
				if ad >= arc_r_in and ad <= arc_r_out:
					col = white
			# Subtle 2px border (becomes 0.5px crisp edge after 4x downscale)
			if x < 2 or x >= w - 2 or y < 2 or y >= h - 2:
				col = col.lerp(border, border.a)
			img.set_pixel(x, y, col)

	img.resize(22, 15, Image.INTERPOLATE_LANCZOS)
	_flag_tex = ImageTexture.create_from_image(img)
	return _flag_tex
