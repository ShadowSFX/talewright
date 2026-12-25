/**************************************************************************/
/*  jrpg_spin_unit.cpp                                                    */
/**************************************************************************/
/*                         This file is part of:                          */
/*                               TALEWRIGHT                               */
/*         a JRPG-focused fork of the Godot Engine (MIT License)          */
/**************************************************************************/
/* Copyright (c) 2026-present Talewright contributors.                    */
/* Based on the Godot Engine, Copyright (c) 2014-present Godot Engine     */
/* contributors and (c) 2007-2014 Juan Linietsky, Ariel Manzur.           */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#include "jrpg_spin_unit.h"

#include "core/input/input.h"
#include "core/object/callable_mp.h"
#include "scene/gui/line_edit.h"
#include "scene/gui/spin_box.h"

namespace {

// Runs before SpinBox reads the text, as its own handlers are deferred (scene/gui/spin_box.cpp:915-916).
void take_typed_number(SpinBox *p_spin) {
	const PackedStringArray unit = p_spin->get_format().split("%s");
	if (unit.size() != 2) {
		return; // No unit.
	}
	LineEdit *line = p_spin->get_line_edit();
	const String typed = line->get_text().strip_edges();
	const String prefix = unit[0].strip_edges().replace("%%", "%");
	const String suffix = unit[1].strip_edges().replace("%%", "%");
	const String number = typed.trim_prefix(prefix).trim_suffix(suffix).strip_edges();
	if (number != typed) {
		line->set_text(number);
		p_spin->apply();
	}
}

// Leaving the field takes the typed text too, unless the edit was canceled (scene/gui/spin_box.cpp:434-438).
void editing_toggled(bool p_editing, SpinBox *p_spin) {
	if (!p_editing && !Input::get_singleton()->is_action_pressed("ui_cancel")) {
		take_typed_number(p_spin);
	}
}

} // namespace

void JRPGSpinUnit::set(SpinBox *p_spin, const String &p_prefix, const String &p_suffix) {
	String format;
	if (!p_prefix.is_empty() || !p_suffix.is_empty()) {
		format = "%s";
		if (!p_prefix.is_empty()) {
			format = p_prefix.replace("%", "%%") + " " + format;
		}
		if (!p_suffix.is_empty()) {
			format += " " + p_suffix.replace("%", "%%");
		}
	}
	p_spin->set_format(format);

	LineEdit *line = p_spin->get_line_edit();
	const Callable submitted = callable_mp_static(&take_typed_number).bind(p_spin).unbind(1);
	if (!line->is_connected(SceneStringName(text_submitted), submitted)) {
		line->connect(SceneStringName(text_submitted), submitted);
		line->connect(SNAME("editing_toggled"), callable_mp_static(&editing_toggled).bind(p_spin));
	}
}
