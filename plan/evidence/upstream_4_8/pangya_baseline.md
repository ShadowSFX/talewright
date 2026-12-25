# pangya-remake on Talewright 4.7.2: the reference for the 4.8 test (2026-12-25)

Project commit `6649e5d5d`, engine `4.7.2.stable.custom_build.bd84ec111` (editor). Script: `pangya_compat.py` (here).

## The copy
`copy` made `F:/talewright-compat/pangya-remake` (16 GB) and `engine-4.7.2/` (editor and console exe from
`grpg-maker/bin`):
- `git clone --no-hardlinks`, LF files as in the project, no remote; `native/godot-cpp` not copied (tests use the DLLs).
- robocopy `/XJ` of the ignored files under `game/` (`.godot`, `imported` 5.5 GB, `remaster_data`, `bin`, gameplay
  rules, language packs) and `golden/data/parity/client` (1.9 GB). Not `build/`, `external/`, `temp/`, local logins.
- `build/unit_times.json`, pinned once, so every run splits the suite the same way.

## Isolation
- No junctions or symlinks in the copy; its git directory is its own; all tracked files equal the project's bytes.
- `export_presets.cfg` and `.godot/editor/project_metadata.cfg` named the project and grpg-maker: rewritten.
  Other hits are defaults of tools not run or overridden (`GODOT_EDITOR`, `TALEWRIGHT`), capture metadata and `.exp`.
- Each run: empty `APPDATA`/`LOCALAPPDATA` under `userdata/<label>`, fresh worker `user://` folders, no `PANGYA_*`,
  Python packages read through `PYTHONUSERBASE`. The owner's `PangYa Remake` user folder got no write.
- MySQL listens on this PC. In one run, sampled connections of the Godot processes showed none to port 3306 or off
  this machine (102 loopback peers).
- The project's `git status --short` was empty before and after.

## Result (`results/4.7.2/run.json`)
| Step | Exit | Time | ERROR / SCRIPT ERROR / WARNING lines |
|---|---|---|---|
| `--headless --import` | 0 | 23 s | none |
| `--headless --quit` (boot) | 0 | 10 s | none |
| `tools/unit_suite.py --jobs=8 --compile-all` | 0 | 231 s | 16 / 1 / 1373 (273 distinct) |

**8707 tests, 0 failed, 0 files skipped**; all 2285 scripts compile. **Baseline failures: none.** No file of the copy
changed (`git status`) in any run. Nothing had to be added to the copy after a failure.

Errors in the baseline, all with passing tests:
- leaks at each worker's exit (resources still in use; dummy textures, shaped texts and fonts);
- `http_front.gd` (3 lines), `local_session.gd` and `net_session.gd` (`no_such_intent_8637`), one each;
- one `SCRIPT ERROR: Parse Error: Class "-N.gd" must implement ... clock_ms()`.

## Noise between identical runs
Four full runs (`4.7.2`, `-again`, `-third`, `-netcheck`): every test passed each time. A few warnings appear in one run
and not another (which worker ran which test first). Against only the first run the second showed 5 such lines; with
two or three runs as the baseline, the next one showed none. So compare against all four.

## The 4.8 run
Give it a copy of its own (import rewrites `.godot`), with both editor exes in one folder outside `grpg-maker`:
```
python plan/evidence/upstream_4_8/pangya_compat.py copy --dest F:/talewright-compat/pangya-remake-4.8
python plan/evidence/upstream_4_8/pangya_compat.py run --copy F:/talewright-compat/pangya-remake-4.8 \
    --engine F:/talewright-compat/engine-4.8/godot.windows.editor.x86_64.exe --label 4.8
python plan/evidence/upstream_4_8/pangya_compat.py compare 4.7.2,4.7.2-again,4.7.2-third,4.7.2-netcheck 4.8
```

## Not covered
All headless: no rendering, screenshots or export. Not run: the project's parity runners, pytest and native doctests,
and a rebuild of its GDExtension (the copied DLLs, built for 4.7, are what gets loaded).
