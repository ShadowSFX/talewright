/**************************************************************************/
/*  jrpg_workspace_plugin.h                                               */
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

#include "editor/plugins/editor_plugin.h"

class EditorDock;

// The "JRPG" main screen (next to 2D, 3D, Script, Game): a dock of its own in the main-screen slot, as the editor's
// own screens are (editor/script/script_editor_plugin.cpp:4764-4771). Added and removed by JRPGBootstrapPlugin; the
// theme icon "JRPG" is modules/jrpg/icons/JRPG.svg.
class JRPGWorkspacePlugin : public EditorPlugin {
	GDCLASS(JRPGWorkspacePlugin, EditorPlugin);

	static inline JRPGWorkspacePlugin *singleton = nullptr;

	EditorDock *dock = nullptr; // Owned by the editor's dock manager until close_workspace().

public:
	virtual String get_plugin_name() const override { return "JRPG"; }

	// Shows the JRPG screen, also when its tab is closed or floating. Does nothing without a workspace.
	static void focus_workspace();
	// Takes the screen away and frees it, when jrpg/enabled goes off. At editor shutdown it goes with the editor's tree.
	void close_workspace();

	JRPGWorkspacePlugin();
	~JRPGWorkspacePlugin();
};
