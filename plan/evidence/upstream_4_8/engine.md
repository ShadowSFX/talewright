# Engine verification on 4.8-stable (subtask 3.3, 2026-12-25)

Windows 11, MSVC (Visual Studio 14.3, SDK 10.0.22621.0). Base commit c9071b985f plus this subtask's changes.

## Commands and results
| Command | Result |
|---|---|
| `build.py editor`, `editor-vanilla`, `template_release`, `template_debug`, `template-tests` | exit 0, 0 errors, 0 warnings |
| editor `--headless --test` | 1769 passed, 0 failed, 5 skipped (4.7.2: 1700) |
| template-tests `--headless --test` | 1648 passed, 0 failed, 5 skipped (4.7.2: 1586) |
| `smoke_samples.py` | ALL PASS (6 of 6), also with a doc cache left by the vanilla editor |
| `jrpg_bridge_checks.py` (real editor window) | 213 passed, 0 failed (4.7.2: 200); 5 goldens match, none updated |
| `static_checks.py --base 4.8-stable` | ALL PASS |
| `core_diff_check.py` | 6 core paths, 0 unlisted |
| Open each sample in the editor (window and `--headless --quit`) | file hashes unchanged |

There is no `talewright/samples/jrpg_demo` yet. `bridge_probe` opens and runs; its only error is its deliberate `PROBE_ERROR`.

## Binaries (bytes) and build times
| Binary (`godot.windows.*.x86_64`) | 4.8 size | 4.7.2 size | 4.8 time | 4.7.2 time |
|---|---|---|---|---|
| `editor` | 186 314 240 | 186 934 784 | 0.6 min (all from cache) | - |
| `editor` vanilla | 177 988 608 | 178 420 736 | 5.3 min | 5.8 min |
| `template_release` | 65 444 352 | 69 889 024 | 3.5 min | 3.7 min |
| `template_debug` | 80 273 408 | 82 990 592 | 3.6 min | 3.9 min |

- 4.7.2 sizes: the files in the main checkout's `bin/` (2026-10-13/14). 4.7.2 times: `plan/research/godot_current_state.md`
  (32 cores, normal priority). 4.8 times: `-j24`, below-normal priority, shared SCons cache with no hit for the three
  full builds, so the times are close to comparable, not exact.

## Warnings
- None new in 4.8. The only build notice is upstream's "ANGLE rendering driver requires dependencies", also in 4.7.2.
- Editor logs of the checks: two `WARNING` lines, both provoked by the checks (a nested project, a duplicated map id).

## Crash found and fixed
- `--headless --editor --quit` died with 0xC0000005 after `Parameter "singleton" is null` (`EditorNode::is_cmdline_mode`)
  whenever `%LOCALAPPDATA%/Godot/editor_doc_cache-4.x.res` had been written by another build (fork against vanilla,
  or the first run after a rebuild that changes the API). It made the first smoke run fail on `plain_2d`.
- Not from the merge: vanilla 4.8 does it, and so does 4.7.2 (copies of its fork and vanilla editors, 19 of 19 runs).
- Stack: `Main::cleanup` -> `CallQueue::flush` -> `EditorHelp::load_script_doc_cache`, after the editor was freed.
- Fix: a null check on `EditorNode` there (`plan/UPSTREAM_PATCHES.md` row 6). Alternating the two editors over one
  cache: before, every run after the first crashed (9 of 10); after, 0 crashes in 40 runs.

## Samples
`config/features` is now 4.8. The 4.8 editor also rewrites the header comment of `plain_2d` and `plain_3d` on open,
so both files keep the editor's header and lose their one-line description.
