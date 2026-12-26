# Upstream (core) patches ledger

Talewright adds new modules and directories instead of patching Godot. Any change to a file that exists
upstream (`git diff <base> -- <path>` non-empty outside `modules/jrpg`, `modules/mmo`,
`modules/claude_bridge`, `talewright/`, `plan/`, `CLAUDE.md`, `TALEWRIGHT.md`) must be listed here so
merging later upstream releases stays easy. `<base>` is the release in `plan/upstream_base.txt` (now `4.8-stable`).

Check: `python plan/tools/core_diff_check.py` (fails on any changed upstream path not listed in the table below).

| # | File(s) | Change | Reason (why unavoidable) | Task | Upstreamable? |
|---|---------|--------|--------------------------|------|---------------|
| 1 | `.pre-commit-config.yaml` | `copyright-headers` hook excludes `modules/(claude_bridge\|jrpg\|mmo)/` | Godot's hook rewrites every C++ header to "This file is part of: GODOT ENGINE" with Godot's copyright; fork-authored files carry the Talewright header (D-027); `talewright/tools/add_header.py --check` checks them instead | 5.1.2 | No (fork-only) |
| 2 | `.github/CODEOWNERS` | Owner entries for the fork paths (`/plan/`, `/talewright/`, fork modules, `CLAUDE.md`, `TALEWRIGHT.md`) at the end of the file. The module rules, `/plan/` and `/talewright/` also name the `@godotengine/*` teams that 4.8 demands by path (buildsystem, tests, documentation, editor) | The `validate-codeowners` hook fails CI for files without an owner (D-027); 4.8's `EXPLICIT_OWNERSHIP` (`misc/scripts/validate_codeowners.py`, upstream bf7b044421) also fails a script, `SCsub`, `tests/`, `doc_classes/` or `editor/` file whose rule does not name that team. | 5.1.2 | No (fork-only) |
| 3 | `doc/classes/ProjectSettings.xml` | Member entry for `jrpg/enabled` | CI's doc-test runs `--doctool` and fails when a registered setting is undocumented; `jrpg/enabled` is the module's only project setting (D-008) | 5.2.1 | No (fork-only) |
| 4 | `.github/actions/godot-cpp-build/action.yml` | Moves the godot-cpp checkout to `$RUNNER_TEMP` before the SCons build | godot-cpp archives ~1100 objects with one `ar` command whose paths repeat the workspace path; `/home/runner/work/talewright/talewright/` made it 131 524 bytes, over Linux's 131 072-byte single-argument limit ("Argument list too long", CI run 38489070426). The temp path is shorter than upstream's (D-028) | CI | No (fork-only) |
| 5 | `.github/workflows/linux_builds.yml` | The "doubles and GCC sanitizers" job adds `module_claude_bridge_enabled=no module_jrpg_enabled=no module_mmo_enabled=no` | With the fork modules the unoptimized ASan+UBSan binary passes 2 GiB and mold fails (`.eh_frame` relocation out of range by 512 KiB, same run). The clang ASan/UBSan and ThreadSanitizer jobs keep building and testing the fork modules (D-028). Not verified: 4.8 adds `-mcmodel=medium` to Linux builds (`platform/linuxbsd/detect.py:171-172`), so this row may be unneeded; check with a CI run before dropping it | CI | No (fork-only) |
| 6 | `editor/doc/editor_help.cpp` | `EditorHelp::load_script_doc_cache` returns when there is no `EditorNode` | The doc thread defers this call, so `Main::cleanup()`'s flush can run it after the editor was freed: access violation on every `--editor --quit` that finds `editor_doc_cache-4.x.res` written by a different build (vanilla and fork, 4.7.2 too). No fork module can stop an upstream deferred call | upstream-4.8 3.3 | Yes |

## Candidates observed upstream (not patched; only if they start to matter)
- `thirdparty/enet/enet_godot.cpp:366` — `peers.size() < max_clients && status == HANDSHAKING || status == CONNECTED`
  operator precedence: the DTLS client cap is not applied on the CONNECTED branch. Talewright servers
  enforce their own connection caps, so no patch planned.
