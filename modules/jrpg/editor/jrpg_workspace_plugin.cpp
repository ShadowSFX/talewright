/**************************************************************************/
/*  jrpg_workspace_plugin.cpp                                             */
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

#include "jrpg_workspace_plugin.h"

#include "jrpg_workspace_view.h"

#include "editor/docks/editor_dock.h"
#include "editor/docks/editor_dock_manager.h"

void JRPGWorkspacePlugin::focus_workspace() {
	if (singleton && singleton->dock) {
		// focus_dock() would do nothing while the current screen keeps other docks from taking its place.
		EditorDockManager::get_singleton()->force_focus_dock(singleton->dock);
	}
}

void JRPGWorkspacePlugin::close_workspace() {
	if (!dock) {
		return;
	}
	EditorDockManager::get_singleton()->remove_dock(dock); // Does not free it.
	dock->queue_free(); // Not at once: a tab update queued by the dock manager may still hold it.
	dock = nullptr;
}

JRPGWorkspacePlugin::JRPGWorkspacePlugin() {
	singleton = this;

	dock = memnew(EditorDock);
	dock->set_name("JRPG");
	dock->set_icon_name("JRPG");
	dock->set_available_layouts(EditorDock::DOCK_LAYOUT_MAIN_SCREEN | EditorDock::DOCK_LAYOUT_FLOATING);
	dock->set_default_slot(EditorDock::DOCK_SLOT_MAIN_SCREEN);
	dock->add_child(memnew(JRPGWorkspaceView));
	EditorDockManager::get_singleton()->add_dock(dock);
}

JRPGWorkspacePlugin::~JRPGWorkspacePlugin() {
	// Off and on again within a frame: the new plugin may exist before this one is freed.
	if (singleton == this) {
		singleton = nullptr;
	}
}
