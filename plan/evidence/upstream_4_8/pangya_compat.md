# pangya-remake on Talewright 4.8: what changes (2026-12-25)

**Verdict.** pangya-remake works on Talewright 4.8 without changing it: it imports, boots, loads its GDExtension built
for 4.7, passes 8706 of 8707 tests, draws the six pictures taken the same as 4.7.2 (within the noise of two 4.7.2
runs), and goes back to 4.7.2 afterwards with 8707 of 8707. Two things differ, neither a bug of the fork's modules: one
test fails because the TLS library of Godot 4.8 no longer matches an IP address against a certificate's CN, and the
Relic FX grass prints 3 harmless errors when a hole is closed, because the project frees by hand a buffer that 4.8 now
frees itself. Each is a one or two line fix in pangya, and both lines also work on 4.7.2. The one thing to decide on
purpose: pangya's tools use whatever `grpg-maker/bin` holds (`tools/godot.py`, variable `TALEWRIGHT`), so building 4.8
there moves pangya to 4.8 with no step on its side.

Project `6649e5d5d`; engines `4.7.2.stable.custom_build.bd84ec111` and `4.8.stable.custom_build.64b296d65` (editor).
Runs in `F:/talewright-compat/results/` (`4.8`, `4.7.2-after-4.8`); baseline in `pangya_baseline.md`.

## Differences

| What | Cause | Whose | Fix |
|---|---|---|---|
| `test_web_session_965.gd::test_a_certificate_nobody_signed_is_refused` fails: its second half, the *trusted* certificate, gets `TLS handshake error: -9984` (and the script error that follows) | mbedTLS 3.6.7 → 4.1.2 (upstream `8693d38588`): `thirdparty/mbedtls/library/x509_crt.c:3051` checks an IP host only against subjectAltName addresses. `Crypto.generate_self_signed_certificate` writes a CN and no subjectAltName | Godot 4.8 (upstream), not the fork | pangya, 2 test lines: `CN=localhost` and `TLSOptions.client(certificate, "localhost")` |
| `ERROR: Attempted to free invalid ID` ×3 at each hole teardown with Relic FX blades (`course_relicfx`, `play_aim`) | Upstream `49af1976af`: a freed MultiMesh now frees its indirect command buffer (`mesh_storage.cpp`, `_multimesh_free`); `game/core/course/remaster/world_grass.gd:511` frees it again, its workaround for the 4.7 leak | project relies on a 4.7 bug; harmless (a RID is not reused) | pangya, 1 line: free `command` only if `Engine.get_version_info().hex < 0x040800` |
| `project.godot`, once 4.8 saves it: `"4.7"` → `"4.8"` and every input event spread over several lines (about 860 lines → 4200) | Upstream `d3a753d31d` (pretty-prints objects); features: `core/config/project_settings.cpp`, `save_custom` | Godot 4.8, cosmetic | nothing; 4.7.2 reads it |

**Both fixes were tried** (`experiments/fixes.py`, on the scratch copy, then undone): the test file passes 23 of 23 on 4.7.2
and on 4.8, and the six pictures on 4.8 print no `invalid ID`.

**Proofs** (`F:/talewright-compat/experiments/`). `tls/tls_probe.gd`, a trusted self-signed certificate: `CN=127.0.0.1`
asked as `127.0.0.1` connects on 4.7.2 and is refused on 4.8; `CN=localhost`, asked as `localhost` or as `127.0.0.1`
with that name override, connects on both. `tls/multimesh_probe.gd`: freeing a MultiMesh and then its command buffer
is silent on 4.7.2 and prints the error on 4.8. `inputmap.gd`: 4.7.2 reads the same 161 actions, events and deadzones
from the original `project.godot` and from the one 4.8 saved.

**In the game, not only in the test** (read, not run): the web session uses the system's certificate store, and public
certificates carry subjectAltName. MySQL over TLS with `mysql_tls_ca` and an IP host would now refuse a certificate
that names the IP only in its CN; `mysql_tls_server_name` with a DNS name still matches. mbedTLS 4 also has no static
RSA or finite-field DHE suites; whether the owner's MySQL needs one is not checked (no connection was made).

## Which files the first 4.8 use rewrites

- `--headless --import`, boot, suite and a headless editor open and quit: **no tracked file**, no `.import`, `.uid` or
  scene. In `.godot/` only `uid_cache.bin`, `global_script_class_cache.cfg`, `editor/filesystem_cache10` and
  `editor/project_metadata.cfg` change; nothing is imported again.
- `project.godot` changes when something saves it (a project setting edited). The project manager asks first ("last
  edited in Godot 4.7. Opening will change it", `project_manager.cpp:735`); that window was not driven here.
- Worst case, all 1558 tracked `.tscn`/`.tres` loaded and saved, then `project.godot`: 480 files change on 4.8 **and
  the same 480 on 4.7.2** (old `load_steps`, ids, order: the files' own age). The changed lines are identical except
  in `project.godot` (above) and one translation fixture whose message order shuffles on each engine.

## GDExtension

The DLLs in `game/bin` (built for 4.7, `compatibility_minimum = "4.7"`, same bytes as the project's) load as they are:
`PANGYA_NATIVE_OK pangya_core 0.1.0 (float)` on 4.8, and every test that uses them passes. No rebuild needed.

## Going back to 4.7.2

Yes. The copy 4.8 had imported, run and resaved (all the files above) then ran on 4.7.2: import, boot, 8707 tests, 0
failed, no new message; the six pictures match too (lobby 0.14 %, the still ones 0, the shot within the noise below). To undo in the real project: `git checkout -- game/project.godot`
(and any scene saved meanwhile); `.godot` needs nothing.

## Time

| | 4.7.2 (4 runs) | 4.8 | 4.7.2 after 4.8 |
|---|---|---|---|
| suite | 212–246 s | 235 s | 210 s |
| first `--import` of the run | 23 s | 36 s | 31 s |
| boot | 10–11 s | 9 s | 10 s |

The suite's difference is inside the spread of identical runs.

## Rendering

`captures` takes the project's own offline pictures in real windows (Vulkan, Forward+, RX 6900 XT), each with an empty
user folder: no MySQL, server or login. 4.7.2 twice and 4.8 once, each on its copy. Pixels differing by more than 2 of
255 (`images`):

| picture | 4.7.2 vs 4.7.2 | 4.7.2 vs 4.8 | looked at |
|---|---|---|---|
| lobby menu (Relic FX, as a player) | 0.02 % | 0.04 % | same |
| Blue Lagoon hole 1, classic look | 0 | 0 | identical |
| same hole, Relic FX high | 0 | 0 | identical |
| character (Spika) | 0 | 0 | identical |
| star effect `k_4star` | 0 | 0 | identical |
| a real shot, aiming (Relic FX medium) | 34.8 % | 2.4 % and 33.3 % (against each 4.7.2 run) | same |
| the same shot's ball flight | 37.2 % | 32.5 % and 28.7 % | same; timing moves the camera |

No picture shows a difference that 4.7.2 does not show against itself. In play the clouds, leaves, grass, wind arrow and
ball camera follow the clock, hence the large numbers. Not covered: other courses and weathers, My Room, shop,
the editor's viewport, an export.

## Not run

The project's parity runners, pytest and native doctests, a rebuild of its GDExtension, an export (4.8 export templates
would have to be built in `grpg-maker/bin`, which `export_presets.cfg` names), a windowed editor session, and anything
with the MySQL server or a login.

## Repeat

`pangya_compat.py`: `copy --dest`, `run`, `compare`, `captures`, `images` (its docstring). The real project was only
read: `git status --short` empty before and after, and no write in its `PangYa Remake` user folder during these runs.
