/**************************************************************************/
/*  test_jrpg_spin_unit.h                                                 */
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

#pragma once

#ifdef TOOLS_ENABLED

#include "core/input/input.h"
#include "core/object/message_queue.h"
#include "scene/gui/line_edit.h"
#include "scene/gui/spin_box.h"
#include "scene/main/scene_tree.h"
#include "scene/main/window.h"
#include "tests/test_macros.h"

#include "modules/jrpg/core/jrpg_traits.h"
#include "modules/jrpg/editor/jrpg_spin_unit.h"
#include "modules/jrpg/editor/jrpg_trait_editor.h"

namespace TestJRPGSpinUnit {

// As Enter does: the text is in the field and the LineEdit submits it.
static void submit(SpinBox *p_spin, const String &p_text) {
	LineEdit *line = p_spin->get_line_edit();
	line->set_text(p_text);
	line->emit_signal(SceneStringName(text_submitted), p_text);
	MessageQueue::get_singleton()->flush(); // SpinBox takes it deferred.
}

// As moving to another control does.
static void leave(SpinBox *p_spin, const String &p_text) {
	LineEdit *line = p_spin->get_line_edit();
	line->set_text(p_text);
	line->emit_signal(SNAME("editing_toggled"), false);
	MessageQueue::get_singleton()->flush();
}

TEST_CASE("[SceneTree][JRPG][SpinUnit] A trait's amount is stored typed with or without its unit") {
	JRPGTraitDialog *dialog = memnew(JRPGTraitDialog);
	ERR_PRINT_OFF;
	SceneTree::get_singleton()->get_root()->add_child(dialog);
	dialog->setup(false);
	dialog->popup_for(Dictionary());
	ERR_PRINT_ON;
	MessageQueue::get_singleton()->flush();
	dialog->choose(JRPGTraits::TRAIT_ELEMENT_RATE);
	SpinBox *amount = nullptr;
	for (const Variant &v : dialog->find_children("*", "SpinBox", true, false)) {
		SpinBox *spin = Object::cast_to<SpinBox>(v);
		if (spin->get_accessibility_name() == "Element Rate: amount") {
			amount = spin;
		}
	}
	REQUIRE(amount != nullptr);
	CHECK(amount->get_line_edit()->get_text() == "100 %");

	submit(amount, "50%");
	CHECK(int64_t(dialog->get_entry()["value"]) == 5000);
	CHECK(amount->get_line_edit()->get_text() == "50 %");
	submit(amount, "75");
	CHECK(int64_t(dialog->get_entry()["value"]) == 7500);
	submit(amount, "60 %");
	CHECK(int64_t(dialog->get_entry()["value"]) == 6000);
	leave(amount, "40%");
	CHECK(int64_t(dialog->get_entry()["value"]) == 4000);
	leave(amount, "30");
	CHECK(int64_t(dialog->get_entry()["value"]) == 3000);
	CHECK(amount->get_line_edit()->get_text() == "30 %");
	// Escape cancels: what was typed is not taken.
	Input::get_singleton()->action_press(SNAME("ui_cancel"));
	leave(amount, "20%");
	Input::get_singleton()->action_release(SNAME("ui_cancel"));
	CHECK(int64_t(dialog->get_entry()["value"]) == 3000);
	CHECK(amount->get_line_edit()->get_text() == "30 %");
	dialog->hide();
	memdelete(dialog);
}

TEST_CASE("[SceneTree][JRPG][SpinUnit] A unit before or after the number, replaced or taken away") {
	SpinBox *spin = memnew(SpinBox);
	spin->set_max(255);
	SceneTree::get_singleton()->get_root()->add_child(spin);
	JRPGSpinUnit::set(spin, "Region", "");
	CHECK(spin->get_line_edit()->get_text() == "Region 0");
	submit(spin, "Region 7");
	CHECK(spin->get_value() == 7);
	submit(spin, "8");
	CHECK(spin->get_value() == 8);
	leave(spin, "Region 9");
	CHECK(spin->get_value() == 9);
	CHECK(spin->get_line_edit()->get_text() == "Region 9");

	JRPGSpinUnit::set(spin, "", "cells");
	CHECK(spin->get_line_edit()->get_text() == "9 cells");
	submit(spin, "12cells");
	CHECK(spin->get_value() == 12);
	submit(spin, "13 cells");
	CHECK(spin->get_value() == 13);

	JRPGSpinUnit::set(spin, "", "");
	CHECK(spin->get_line_edit()->get_text() == "13");
	submit(spin, "14");
	CHECK(spin->get_value() == 14);
	memdelete(spin);
}

} // namespace TestJRPGSpinUnit

#endif // TOOLS_ENABLED
