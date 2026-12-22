extends RefCounted
## Universal UI auto-layout & text overflow prevention for Defilade PT-BR.
## Layer 1: Watches all Godot Control nodes (Button, Label, OptionRow, etc.) and auto-fits
##          font size / clipping when translated text exceeds its container.
## Layer 2: Proportionally re-layouts immediate-mode HUD panels (SquadDeck, HudRows,
##          CommandRows, SquadPips, CommandStrip, DirectStrip) so buttons and toggles never overlap.

const _ORIG_FS := &"_ptbr_orig_fs"
const _FS_SET := &"_ptbr_fs_set"
const _WIRED := &"_ptbr_layout_wired"
const _CLIP_SET := &"_ptbr_clip_set"
const _DECK_SIG := &"_ptbr_deck_sig"
const _DECK_SHIFT := &"_ptbr_deck_shift"
const _DECK_BASE_Y := &"_ptbr_deck_base_y"
const _PARTS_SIG := &"_ptbr_parts_sig"

const _MIN_RATIO := 0.72
const _MIN_PX := 9

var _dossier_script: Script = null
var _cmd_rows_script: Script = null
var _ammo_chips_script: Script = null
var _hud_look_script: Script = null
var _parts_done: Dictionary = {}


func _dossier() -> Script:
	if _dossier_script == null and ResourceLoader.exists("res://scripts/ui/dossier.gd"):
		_dossier_script = load("res://scripts/ui/dossier.gd")
	return _dossier_script


func _cmd_rows() -> Script:
	if _cmd_rows_script == null and ResourceLoader.exists("res://scripts/ui/command_rows.gd"):
		_cmd_rows_script = load("res://scripts/ui/command_rows.gd")
	return _cmd_rows_script


func _ammo_chips() -> Script:
	if _ammo_chips_script == null and ResourceLoader.exists("res://scripts/ui/ammo_chips.gd"):
		_ammo_chips_script = load("res://scripts/ui/ammo_chips.gd")
	return _ammo_chips_script


func _hud_look() -> Script:
	if _hud_look_script == null and ResourceLoader.exists("res://scripts/ui/hud_look.gd"):
		_hud_look_script = load("res://scripts/ui/hud_look.gd")
	return _hud_look_script


# ==============================================================================
# Layer 1: Universal Godot Control auto-layout & auto-fit
# ==============================================================================

func watch(n: Node) -> void:
	if not (n is Control):
		return
	if n is Button or n is Label:
		if n.has_meta(_WIRED):
			return
		n.set_meta(_WIRED, true)
		var ctrl := n as Control
		ctrl.resized.connect(_fit_control.bind(ctrl))
		ctrl.visibility_changed.connect(_fit_control_deferred.bind(ctrl))
		_fit_control.call_deferred(ctrl)


func refresh_all(root: Node) -> void:
	if root == null:
		return
	if root is Control:
		if root.has_meta(_DECK_SIG):
			root.remove_meta(_DECK_SIG)
		if root is Button or root is Label:
			_fit_control.call_deferred(root as Control)
	if root is CanvasItem:
		(root as CanvasItem).queue_redraw()
	for ch in root.get_children():
		refresh_all(ch)


func _fit_control_deferred(ctrl: Control) -> void:
	if is_instance_valid(ctrl) and ctrl.is_visible_in_tree():
		_fit_control.call_deferred(ctrl)


func _fit_control(ctrl: Control) -> void:
	if not is_instance_valid(ctrl) or not ctrl.is_inside_tree():
		return
	# Skip language picker buttons and credit labels (managed explicitly)
	if ctrl.has_meta("lang") or ctrl.name == "DefiladePtBrCredit":
		return
	if ctrl.size.x < 16.0:
		return

	if ctrl is Button:
		_fit_button(ctrl as Button)
	elif ctrl is Label:
		_fit_label(ctrl as Label)


func _get_orig_font_size(ctrl: Control) -> int:
	if ctrl.has_meta(_FS_SET) and ctrl.has_meta(_ORIG_FS):
		return int(ctrl.get_meta(_ORIG_FS))
	var fs := ctrl.get_theme_font_size(&"font_size")
	if fs <= 0:
		fs = 14
	ctrl.set_meta(_ORIG_FS, fs)
	return fs


func _is_auto_sized(ctrl: Control, right_occupied: float) -> bool:
	# Controls without a fixed custom_minimum_size.x or right-side children inside a
	# Container (e.g. EndFace.left / EndFace.right victory buttons) auto-size natively
	# to their text. Setting clip_text=true on them collapses get_combined_minimum_size().x
	# to 0px in Godot 4, making the buttons vanish.
	if right_occupied > 0.0 or ctrl.custom_minimum_size.x > 0.0:
		return false
	if (ctrl.size_flags_horizontal & Control.SIZE_EXPAND) != 0:
		return false
	return ctrl.get_parent() is Container


func _apply_font_size(ctrl: Control, chosen: int) -> void:
	if not ctrl.has_meta(_FS_SET):
		var prev := ctrl.get_theme_font_size(&"font_size") if ctrl.has_theme_font_size_override(&"font_size") else -1
		ctrl.set_meta(_FS_SET, prev)
	ctrl.add_theme_font_size_override(&"font_size", chosen)


func _restore_control(ctrl: Control) -> void:
	if ctrl.has_meta(_FS_SET):
		var prev := int(ctrl.get_meta(_FS_SET))
		ctrl.remove_meta(_FS_SET)
		if prev > 0:
			ctrl.add_theme_font_size_override(&"font_size", prev)
		else:
			ctrl.remove_theme_font_size_override(&"font_size")
	if ctrl.has_meta(_CLIP_SET):
		if ctrl is Button:
			(ctrl as Button).clip_text = false
			(ctrl as Button).text_overrun_behavior = int(ctrl.get_meta(_CLIP_SET))
		elif ctrl is Label:
			(ctrl as Label).clip_text = false
			(ctrl as Label).text_overrun_behavior = int(ctrl.get_meta(_CLIP_SET))
		ctrl.remove_meta(_CLIP_SET)


func _fit_button(b: Button) -> void:
	if b.autowrap_mode != TextServer.AUTOWRAP_OFF:
		return
	var raw := b.text
	if raw == "" or raw.contains("\n"):
		return
	var shown := b.tr(raw) if b.auto_translate_mode != Node.AUTO_TRANSLATE_MODE_DISABLED else raw
	if shown == "":
		return

	var font := b.get_theme_font(&"font")
	if font == null:
		return

	# Compute horizontal padding from normal StyleBox + icon + right-side child controls (e.g. MenuStyle.option_row)
	var pad := 0.0
	var sb := b.get_theme_stylebox(&"normal")
	if sb != null:
		pad = sb.get_margin(SIDE_LEFT) + sb.get_margin(SIDE_RIGHT)
	if b.icon != null:
		pad += b.icon.get_width() + float(b.get_theme_constant(&"h_separation"))

	var right_occupied := 0.0
	for ch in b.get_children():
		if ch is Control and (ch as Control).visible:
			var cc := ch as Control
			if cc.size.x <= 0.0:
				continue
			# Right-aligned value labels / steppers / sliders inside MenuStyle option_row
			if cc is Label:
				var cl := cc as Label
				if cl.horizontal_alignment == HORIZONTAL_ALIGNMENT_RIGHT or cl.position.x > b.size.x * 0.25:
					var cc_raw := cl.text
					var cc_shown := cl.tr(cc_raw) if cl.auto_translate_mode != Node.AUTO_TRANSLATE_MODE_DISABLED else cc_raw
					var cc_font := cl.get_theme_font(&"font")
					var cc_fs := cl.get_theme_font_size(&"font_size")
					if cc_fs <= 0:
						cc_fs = 14
					if cc_font != null and cc_shown != "":
						var cc_w := cc_font.get_string_size(cc_shown, HORIZONTAL_ALIGNMENT_LEFT, -1, cc_fs).x
						var right_margin := maxf(0.0, b.size.x - (cl.position.x + cl.size.x))
						right_occupied = maxf(right_occupied, right_margin + cc_w + 16.0)
			elif cc.position.x > b.size.x * 0.25:
				right_occupied = maxf(right_occupied, b.size.x - cc.position.x + 8.0)

	if _is_auto_sized(b, right_occupied):
		_restore_control(b)
		return

	var avail := b.size.x - pad - right_occupied + 1.0
	if avail < 24.0:
		return

	var orig_fs := _get_orig_font_size(b)
	var min_fs := maxi(_MIN_PX, int(floor(float(orig_fs) * _MIN_RATIO)))
	var chosen := orig_fs
	while chosen > min_fs and font.get_string_size(shown, HORIZONTAL_ALIGNMENT_LEFT, -1, chosen).x > avail:
		chosen -= 1

	if chosen != orig_fs:
		_apply_font_size(b, chosen)
	elif b.has_meta(_FS_SET):
		_restore_control(b)

	if font.get_string_size(shown, HORIZONTAL_ALIGNMENT_LEFT, -1, chosen).x > avail:
		if not b.clip_text:
			b.set_meta(_CLIP_SET, b.text_overrun_behavior)
		b.clip_text = true
		if b.text_overrun_behavior == TextServer.OVERRUN_NO_TRIMMING:
			b.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	elif b.has_meta(_CLIP_SET):
		b.clip_text = false
		b.text_overrun_behavior = int(b.get_meta(_CLIP_SET))
		b.remove_meta(_CLIP_SET)


func _fit_label(l: Label) -> void:
	if l.autowrap_mode != TextServer.AUTOWRAP_OFF:
		return
	var raw := l.text
	if raw == "" or raw.contains("\n"):
		return
	var shown := l.tr(raw) if l.auto_translate_mode != Node.AUTO_TRANSLATE_MODE_DISABLED else raw
	if shown == "":
		return
	var font := l.get_theme_font(&"font")
	if font == null:
		return
	if _is_auto_sized(l, 0.0):
		_restore_control(l)
		return
	var avail := l.size.x + 1.0
	if avail < 20.0:
		return

	var orig_fs := _get_orig_font_size(l)
	# Only shrink labels whose width is actually constrained (smaller than needed text width)
	var needed := font.get_string_size(shown, HORIZONTAL_ALIGNMENT_LEFT, -1, orig_fs).x
	if needed <= avail:
		_restore_control(l)
		return

	var min_fs := maxi(_MIN_PX, int(floor(float(orig_fs) * _MIN_RATIO)))
	var chosen := orig_fs
	while chosen > min_fs and font.get_string_size(shown, HORIZONTAL_ALIGNMENT_LEFT, -1, chosen).x > avail:
		chosen -= 1
	_apply_font_size(l, chosen)
	if font.get_string_size(shown, HORIZONTAL_ALIGNMENT_LEFT, -1, chosen).x > avail:
		if not l.clip_text:
			l.set_meta(_CLIP_SET, l.text_overrun_behavior)
		l.clip_text = true
		if l.text_overrun_behavior == TextServer.OVERRUN_NO_TRIMMING:
			l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	elif l.has_meta(_CLIP_SET):
		l.clip_text = false
		l.text_overrun_behavior = int(l.get_meta(_CLIP_SET))
		l.remove_meta(_CLIP_SET)


func on_option_value(row: Variant) -> void:
	if not (row is Button) or not is_instance_valid(row):
		return
	var b := row as Button
	_fit_control.call_deferred(b)
	if b.has_meta("value"):
		var v: Variant = b.get_meta("value")
		if v is Control and is_instance_valid(v):
			_fit_control.call_deferred(v as Control)


# ==============================================================================
# Layer 2: Immediate-mode Tactical HUD Auto-Layout (SquadDeck, HudRows, CommandRows, etc.)
# ==============================================================================

func _tr_word(s: String) -> String:
	if s == "":
		return ""
	var t := TranslationServer.translate(s, "scripts/ui/dossier.gdc")
	return String(t) if t != &"" else s


func _caps_width(s: String, px: int) -> float:
	var ds := _dossier()
	if ds == null:
		return float(s.length() * px) * 0.65
	var f: Variant = ds.get("caps_font")
	if f is Font:
		return (f as Font).get_string_size(_tr_word(s), HORIZONTAL_ALIGNMENT_LEFT, -1, px).x
	return float(s.length() * px) * 0.65


func _row_sig(arr: Array, idxs: Array, loc: String) -> String:
	var s := loc
	for idx in idxs:
		var r: Rect2 = arr[idx][1]
		s += "|%d:%d,%.0f,%.0f,%.0f" % [int(arr[idx][0]), int(arr[idx][2]), r.position.x, r.position.y, r.size.x]
	return s


func _mark_row_done(sig: String) -> void:
	if _parts_done.size() > 128:
		_parts_done.clear()
	_parts_done[sig] = true


## Rebalances horizontal button rows ([id, Rect2, kind]) proportionally to actual translated label widths.
func rebalance_parts(parts: Variant) -> void:
	if not (parts is Array):
		return
	var arr: Array = parts
	if arr.size() < 2:
		return
	var cr := _cmd_rows()
	if cr == null:
		return
	var word_map: Variant = cr.get("WORD")
	if not (word_map is Dictionary):
		return

	# Group indices by visual row (y coordinate)
	var rows: Dictionary = {}
	for i in arr.size():
		var e: Variant = arr[i]
		if not (e is Array) or (e as Array).size() < 3:
			continue
		var r: Variant = (e as Array)[1]
		if not (r is Rect2):
			continue
		var yk := int(round((r as Rect2).position.y))
		if not rows.has(yk):
			rows[yk] = []
		(rows[yk] as Array).append(i)

	var loc := TranslationServer.get_locale()
	var short_map: Variant = cr.get("SHORT")

	for yk in rows:
		var idxs: Array = rows[yk]
		if idxs.size() < 2:
			continue
		var rsig := _row_sig(arr, idxs, loc)
		if _parts_done.has(rsig):
			continue

		# Only rebalance uniform tile/chip rows (skip half-row fire button paired with disband)
		var first_r: Rect2 = arr[idxs[0]][1]
		var last_r: Rect2 = arr[idxs[idxs.size() - 1]][1]
		var x0 := first_r.position.x
		var x1 := last_r.end.x
		var total_span := x1 - x0
		if total_span < 80.0:
			_mark_row_done(rsig)
			continue

		# Compute original gap between first two tiles
		var second_r: Rect2 = arr[idxs[1]][1]
		var gap := maxf(2.0, second_r.position.x - first_r.end.x)
		var avail := total_span - gap * float(idxs.size() - 1)
		if avail <= 0.0:
			_mark_row_done(rsig)
			continue

		# Measure desired width of each tile in current language
		# Account for hud_rows.draw overhead: 32px when w >= 100, 28px when w < 100
		var needs: Array[float] = []
		var need_sum := 0.0
		var any_overflow := false
		for idx in idxs:
			var id: int = int(arr[idx][0])
			var r: Rect2 = arr[idx][1]
			var kind: int = int(arr[idx][2])
			var raw_w := String((word_map as Dictionary).get(id, ""))
			var px_check := 9 if kind == 2 else 8
			var text_w := _caps_width(raw_w, px_check)
			var pad_r: float
			var pad_need: float
			if kind == 3:
				pad_r = 8.0
				pad_need = 10.0
			elif kind == 2:
				pad_r = (32.0 if r.size.x >= 100.0 else 28.0) + 18.0
				pad_need = (34.0 if text_w + 46.0 >= 96.0 else 29.0) + 18.0
			else:
				pad_r = 32.0 if r.size.x >= 100.0 else 28.0
				pad_need = 34.0 if text_w + 29.0 >= 96.0 else 29.0
			var need := maxf(46.0, text_w + pad_need)
			if text_w + pad_r > r.size.x:
				any_overflow = true
			needs.append(need)
			need_sum += need

		# If total needed width still exceeds row width, use CommandRows.SHORT where available
		# (matches hud_rows.draw which falls back to SHORT[id] when width > room)
		if need_sum > avail and short_map is Dictionary:
			need_sum = 0.0
			for j in idxs.size():
				var id: int = int(arr[idxs[j]][0])
				var kind: int = int(arr[idxs[j]][2])
				if (short_map as Dictionary).has(id):
					var sh_w := _caps_width(String((short_map as Dictionary)[id]), 9 if kind == 2 else 8)
					var sh_pad := 10.0 if kind == 3 else (34.0 if sh_w + 29.0 >= 96.0 else 29.0)
					needs[j] = minf(needs[j], maxf(46.0, sh_w + sh_pad))
				need_sum += needs[j]

		if not any_overflow or need_sum <= 0.0:
			_mark_row_done(rsig)
			continue

		# Tighten gap down to 2px if needed so all tiles fit cleanly without shrinking below minimum
		if need_sum > avail and gap > 2.0:
			gap = maxf(2.0, floorf((total_span - need_sum) / float(idxs.size() - 1)))
			avail = total_span - gap * float(idxs.size() - 1)

		# Distribute available width proportionally while keeping x1 exact (zero drift)
		var x := x0
		var rem_w := avail
		var rem_need := need_sum
		for j in idxs.size():
			var idx: int = idxs[j]
			var r: Rect2 = arr[idx][1]
			var pw: float
			if j == idxs.size() - 1:
				pw = maxf(1.0, x1 - x)
			else:
				pw = roundf(rem_w * (needs[j] / rem_need))
				var max_pw := maxf(24.0, x1 - x - float(idxs.size() - 1 - j) * (24.0 + gap))
				pw = clampf(pw, 24.0, max_pw)
			var rw := roundf(pw)
			arr[idx][1] = Rect2(roundf(x), r.position.y, rw, r.size.y)
			x += rw + gap
			rem_w -= rw
			rem_need -= needs[j]

		_mark_row_done(_row_sig(arr, idxs, loc))


## Auto-layouts SquadDeck toggle row (AUTO RE-ARM / PRESERVE AMMO / VISION) and command rows.
func fix_squad_deck(deck: Control) -> void:
	if not is_instance_valid(deck):
		return
	var rparts: Variant = deck.get("_rparts")
	var ord: Variant = deck.get("_ord")
	var vm: Variant = deck.get("vm")
	var ammo_y: Variant = deck.get("_ammo_y")
	if not (vm is Dictionary) or not (ord is Array):
		return

	# Always rebalance command button rows first (cheap O(1) cache hit when unchanged)
	rebalance_parts(rparts)

	var am: Dictionary = (vm as Dictionary).get("ammo", {}) if (vm as Dictionary).get("ammo", {}) is Dictionary else {}
	var near_flag := 1 if bool(am.get("near", false)) else 0

	# Check signature so toggle layout runs once per layout/locale/near change
	var ord_arr: Array = ord
	var sig := "%s|%d|%d|%.1f|%.1f|%d" % [
		TranslationServer.get_locale(),
		ord_arr.size(),
		(rparts as Array).size() if rparts is Array else 0,
		float(ammo_y) if ammo_y != null else -1.0,
		deck.custom_minimum_size.y,
		near_flag,
	]
	if deck.has_meta(_DECK_SIG) and String(deck.get_meta(_DECK_SIG)) == sig:
		return

	# Undo any prior vertical shift still applied (e.g. live locale switch without _lay_out())
	var prev_shift := float(deck.get_meta(_DECK_SHIFT)) if deck.has_meta(_DECK_SHIFT) else 0.0
	var prev_base := float(deck.get_meta(_DECK_BASE_Y)) if deck.has_meta(_DECK_BASE_Y) else -1.0
	if prev_shift > 0.0 and prev_base >= 0.0 and is_equal_approx(deck.custom_minimum_size.y, prev_base + prev_shift):
		_shift_deck_down(deck, -prev_shift)
	var base_y := deck.custom_minimum_size.y

	# Auto-layout the toggle chips row (AUTO RE-ARM, PRESERVE AMMO, VISION)
	var applied_shift := 0.0
	if ord_arr.size() >= 2 and ammo_y != null and float(ammo_y) >= 0.0:
		var look := _hud_look()
		var pad := float(look.get("PAD")) if look != null and look.get("PAD") != null else 12.0
		var dw := float(deck.get("DW")) if deck.get("DW") != null else 362.0
		var cw := dw - pad * 2.0
		var right_limit := pad + cw
		var chips := _ammo_chips()
		var words_arr: Array = chips.get("WORDS") if chips != null and chips.get("WORDS") is Array else ["AUTO RE-ARM", "PRESERVE AMMO"]
		var ords: Dictionary = (vm as Dictionary).get("orders", {}) if (vm as Dictionary).get("orders", {}) is Dictionary else {}
		var ay := float(ammo_y)

		var widths: Array[float] = []
		for k in ord_arr.size():
			var word := String(words_arr[k]) if k < words_arr.size() else "VISION"
			var on_k := bool(ords.get("auto", true)) if k == 0 else (bool(ords.get("save", false)) if k == 1 else bool((vm as Dictionary).get("vision", false)))
			var st_w := _caps_width("ON" if on_k else "OFF", 8)
			var off_w := _caps_width("OFF", 8)
			var w := _caps_width(word, 8) + 6.0 + maxf(st_w, off_w)
			widths.append(w)

		var near_w := (_caps_width("RESUPPLY IN REACH", 8) + 8.0) if bool(am.get("near", false)) else 0.0
		var max_x_row1 := right_limit - near_w

		# Try single row with comfortable gap, then tighter gap, else wrap cleanly to 2nd+ row
		var total_w := 0.0
		for w in widths:
			total_w += w
		var row1_y := ay + 20.0
		var max_y := row1_y

		if total_w + 16.0 * float(ord_arr.size() - 1) <= max_x_row1 - pad:
			var wx := pad
			for k in ord_arr.size():
				ord_arr[k] = Rect2(wx - 2.0, row1_y, widths[k] + 4.0, 14.0)
				wx += widths[k] + 16.0
		elif total_w + 8.0 * float(ord_arr.size() - 1) <= max_x_row1 - pad:
			var gap := clampf((max_x_row1 - pad - total_w) / float(ord_arr.size() - 1), 8.0, 16.0)
			var wx := pad
			for k in ord_arr.size():
				ord_arr[k] = Rect2(wx - 2.0, row1_y, widths[k] + 4.0, 14.0)
				wx += widths[k] + gap
		else:
			# Wrap overflowing chips onto row 2+ neatly and expand card downward dynamically
			var wx := pad
			var cur_y := row1_y
			for k in ord_arr.size():
				var lim := max_x_row1 if cur_y == row1_y else right_limit
				if k > 0 and wx + widths[k] > lim:
					cur_y += 15.0
					wx = pad
					if cur_y > max_y:
						max_y = cur_y
				ord_arr[k] = Rect2(wx - 2.0, cur_y, widths[k] + 4.0, 14.0)
				wx += widths[k] + 12.0

		var extra_h := max_y - row1_y
		if extra_h > 0.0:
			_shift_deck_down(deck, extra_h)
			applied_shift = extra_h

	deck.set_meta(_DECK_SHIFT, applied_shift)
	deck.set_meta(_DECK_BASE_Y, base_y)
	sig = "%s|%d|%d|%.1f|%.1f|%d" % [
		TranslationServer.get_locale(),
		ord_arr.size(),
		(rparts as Array).size() if rparts is Array else 0,
		float(ammo_y) if ammo_y != null else -1.0,
		deck.custom_minimum_size.y,
		near_flag,
	]
	deck.set_meta(_DECK_SIG, sig)


func _shift_deck_down(deck: Control, dy: float) -> void:
	for prop in ["_ride_y", "_ctl_y", "_rows_y", "_hulls_y", "_foot_y"]:
		var v: Variant = deck.get(prop)
		if v is float and float(v) >= 0.0:
			deck.set(prop, float(v) + dy)
	var dis: Variant = deck.get("_disband")
	if dis is Rect2 and (dis as Rect2).size.x > 0.0:
		var dr: Rect2 = dis
		deck.set("_disband", Rect2(dr.position.x, dr.position.y + dy, dr.size.x, dr.size.y))
	var rparts: Variant = deck.get("_rparts")
	if rparts is Array:
		for e in (rparts as Array):
			if e is Array and (e as Array).size() >= 2 and (e as Array)[1] is Rect2:
				var r: Rect2 = (e as Array)[1]
				(e as Array)[1] = Rect2(r.position.x, r.position.y + dy, r.size.x, r.size.y)
	deck.custom_minimum_size = Vector2(deck.custom_minimum_size.x, deck.custom_minimum_size.y + dy)
	deck.update_minimum_size()


func fix_rparts_owner(node: Object) -> void:
	if is_instance_valid(node):
		rebalance_parts(node.get("_rparts"))


func fix_parts_owner(node: Object) -> void:
	if is_instance_valid(node):
		rebalance_parts(node.get("_parts"))


## Drop-in proportional replacement for AmmoChips.rects(x0, x1, y) so PRESERVE AMMO never hits the toggle switch.
func ammo_chip_rects(x0: float, x1: float, y: float) -> Array:
	var chips := _ammo_chips()
	var h := float(chips.get("H")) if chips != null and chips.get("H") != null else 22.0
	var gap := float(chips.get("GAP")) if chips != null and chips.get("GAP") != null else 8.0
	var avail := (x1 - x0) - gap
	var eq := floorf(avail * 0.5)
	if avail <= 40.0:
		return [Rect2(x0, y, eq, h), Rect2(x1 - eq, y, eq, h)]
	var words_arr: Array = chips.get("WORDS") if chips != null and chips.get("WORDS") is Array else ["AUTO RE-ARM", "PRESERVE AMMO"]
	var w0 := (_caps_width(String(words_arr[0]), 9) + 38.0) if words_arr.size() > 0 else eq
	var w1 := (_caps_width(String(words_arr[1]), 9) + 38.0) if words_arr.size() > 1 else eq
	if w0 <= eq and w1 <= eq:
		return [Rect2(x0, y, eq, h), Rect2(x1 - eq, y, eq, h)]
	var r0 := clampf(roundf(avail * (w0 / (w0 + w1))), 60.0, maxf(60.0, avail - 60.0))
	var r1 := avail - r0
	return [Rect2(x0, y, r0, h), Rect2(x0 + r0 + gap, y, r1, h)]


func _direct_row(sw: float, y: float, codes: Array, words: Array, extra_r: Array) -> Array:
	var n := codes.size()
	if n == 0:
		return []
	var pad_x := 10.0
	var gap := 5.0
	var chip_h := 22.0
	var avail := sw - pad_x * 2.0 - gap * float(n - 1)
	var eq := floorf(avail / float(n))
	var needs: Array[float] = []
	var need_sum := 0.0
	var any_over := false
	for i in n:
		var tw := _caps_width(String(words[i]), 9)
		var ex := float(extra_r[i]) if i < extra_r.size() else 0.0
		var need := maxf(40.0, tw + 24.0 + ex)
		if tw + 23.0 + ex > eq:
			any_over = true
		needs.append(need)
		need_sum += need
	var out: Array = []
	if not any_over or need_sum <= 0.0:
		for i in n:
			out.append([int(codes[i]), Rect2(pad_x + float(i) * (eq + gap), y, eq, chip_h)])
		return out
	if need_sum > avail:
		gap = 3.0
		avail = sw - pad_x * 2.0 - gap * float(n - 1)
	if need_sum > avail:
		pad_x = 4.0
		gap = 2.0
		avail = sw - pad_x * 2.0 - gap * float(n - 1)
	var x := pad_x
	var x1 := sw - pad_x
	var rem_w := avail
	var rem_need := need_sum
	for i in n:
		var pw: float
		if i == n - 1:
			pw = maxf(1.0, x1 - x)
		else:
			pw = roundf(rem_w * (needs[i] / rem_need))
			var max_pw := maxf(24.0, x1 - x - float(n - 1 - i) * (24.0 + gap))
			pw = clampf(pw, 24.0, max_pw)
		var rw := roundf(pw)
		out.append([int(codes[i]), Rect2(roundf(x), y, rw, chip_h)])
		x += rw + gap
		rem_w -= rw
		rem_need -= needs[i]
	return out


## Drop-in proportional replacement for DirectStrip._parts() so translated chips & hitboxes stay aligned.
func direct_parts(strip: Variant) -> Array:
	if not (strip is Control) or not is_instance_valid(strip):
		return []
	var ctrl := strip as Control
	var st_v: Variant = ctrl.get("state")
	var st: Dictionary = st_v if st_v is Dictionary else {}
	var go_only := bool(st.get("go_only", false))
	var on := bool(st.get("on", false))
	var hull := bool(st.get("hull", false))
	var hull_codes: Array = []
	if bool(st.get("can_smoke", true)):
		hull_codes.append(40)
	if bool(st.get("can_shell", true)):
		hull_codes.append(41)
	var rows := 0
	if not go_only and on:
		if hull:
			rows = 1 if not hull_codes.is_empty() else 0
		else:
			rows = 5
	var sw := ctrl.size.x if ctrl.size.x > 0.0 else 300.0
	var base_y := 0.0 if go_only else 29.0
	var step_y := 25.0
	var out: Array = []
	if rows == 5:
		var firing := bool(st.get("firing", false))
		var field := bool(st.get("field", false))
		out.append_array(_direct_row(sw, base_y, [20, 21, 22, 23], ["AUTO", "STAND", "CROUCH", "PRONE"], [0.0, 0.0, 0.0, 0.0]))
		out.append_array(_direct_row(sw, base_y + step_y, [30, 31, 32], ["FIRE FREE", "RETURN FIRE", "HOLD FIRE"], [0.0, 0.0, 0.0]))
		out.append_array(_direct_row(sw, base_y + step_y * 2.0, [1, 2, 3], ["SMOKE", "GRENADE", "CEASE FIRE" if firing else "SUPPRESS"], [14.0, 14.0, 0.0]))
		out.append_array(_direct_row(sw, base_y + step_y * 3.0, [4, 5, 6], ["BREACH", "BLOW WALL", "BOUND"], [0.0, 0.0, 0.0]))
		out.append_array(_direct_row(sw, base_y + step_y * 4.0, [7, 8, 9], ["GET HIM", "CLEAR" if field else "FIELD", "LENS"], [0.0, 0.0, 0.0]))
	elif rows == 1:
		var firing := bool(st.get("firing", false))
		var hwords: Array = []
		var hextra: Array = []
		for hc in hull_codes:
			if int(hc) == 40:
				hwords.append("POP SMOKE")
				hextra.append(14.0)
			else:
				hwords.append("CEASE FIRE" if firing else "SHELL")
				hextra.append(0.0)
		out.append_array(_direct_row(sw, base_y, hull_codes, hwords, hextra))
	var shows_go := go_only or on
	if not shows_go:
		var go_arr: Variant = st.get("go", [])
		if go_arr is Array:
			for e in (go_arr as Array):
				if e is Array and (e as Array).size() >= 2 and (int((e as Array)[0]) > 0 or bool((e as Array)[1])):
					shows_go = true
					break
	if shows_go:
		var gw := floorf((sw - 20.0 - 10.0) / 3.0)
		var gy := base_y + float(rows) * step_y
		for i in 3:
			out.append([50 + i, Rect2(10.0 + float(i) * (gw + 5.0), gy, gw, 22.0)])
	return out


## Drop-in auto-fit replacement for CommandRows.word_for(id, room).
func word_for(id: int, room: float) -> Array:
	var cr := _cmd_rows()
	var ds := _dossier()
	if cr == null or ds == null:
		return ["", 9]
	var word_map: Variant = cr.get("WORD")
	var short_map: Variant = cr.get("SHORT")
	var s := String((word_map as Dictionary).get(id, "")) if word_map is Dictionary else ""
	var tr_s := _tr_word(s)
	var f: Variant = ds.get("caps_font")
	if not (f is Font):
		return [tr_s, 9]
	var font := f as Font
	for px in [10, 9, 8]:
		if font.get_string_size(tr_s, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x <= room:
			return [s, px]
	var sh := String((short_map as Dictionary).get(id, s)) if short_map is Dictionary else s
	var tr_sh := _tr_word(sh)
	for px in [9, 8, 7, 6]:
		if font.get_string_size(tr_sh, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x <= room:
			return [sh, px]
	# Still too wide at 6px: truncate cleanly with ellipsis
	var t := tr_sh
	while t.length() > 1 and font.get_string_size(t + "…", HORIZONTAL_ALIGNMENT_LEFT, -1, 6).x > room:
		t = t.substr(0, t.length() - 1)
	return [t.strip_edges() + "…", 6]
