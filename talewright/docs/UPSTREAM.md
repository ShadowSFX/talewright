# Bringing a new upstream release

`talewright/tools/upstream_sync.py` merges a Godot release into the fork by rule: paths the fork owns (`OWNED` in
`plan/tools/core_diff_check.py`) stay as they are, upstream files listed in `plan/UPSTREAM_PATCHES.md` are merged
three-way, and every other file is exactly the new release's. A plain `git merge` of two release tags conflicts in
many files the fork never touched. The result is an ordinary merge commit.
The example brings `4.9-stable` to the branch `talewright`, in Git Bash.

## 1. Fetch, and make a worktree of its own
```
git fetch upstream --tags
git worktree add -b talewright-4.9 ../talewright-next talewright
cd ../talewright-next
```
Never do this in the main checkout: other projects run the engine from its `bin/`, and `build.py` stops the
processes that lock the binaries it is about to build. A worktree has its own `bin/`. Run all that follows there.

## 2. Merge
```
python talewright/tools/upstream_sync.py 4.9-stable
```
- Exit 0: merged, committed and checked. Exit 2: the merge waits for you; the files to resolve are listed.
- Exit 1: refused, nothing changed. The message says why: a dirty tree, no branch checked out, or an upstream
  file the fork changes that the ledger does not list (add its row, commit, run again).

## 3. Resolve (exit 2 only)
`git status` shows each listed file as unmerged. Edit it and remove the conflict markers, then `git add` it, or
`git rm` it if it must go. A file that one side deleted, or a binary changed on both sides, has no markers: decide
which version stays (`git show 4.9-stable:<path>` is upstream's, `git show HEAD:<path>` the fork's). Then:
```
python talewright/tools/upstream_sync.py --continue
```
To give up instead: `git merge --abort`.

## 4. Check that nothing was lost
```
python talewright/tools/upstream_sync.py --check
python plan/tools/core_diff_check.py
```
Both must pass. A `[NOTE]` says that a ledger file no longer differs from upstream: remove the patch's row if
upstream has the change now, or restore the patch if it was dropped by mistake.

## 5. AccessKit, when its version changed
Compare `ac_version` in `misc/scripts/install_accesskit.py` with the `version` file of the installed
`build_deps/accesskit`. If they differ, from Git Bash at the worktree's root:
```
python misc/scripts/install_accesskit.py
```
This installs into the worktree's `bin/build_deps/`. With `TALEWRIGHT_CACHE` set, `build.py` looks in the shared
folder instead: add `-- accesskit_sdk_path="$(pwd -W)/bin/build_deps/accesskit"` to every build command below.

## 6. Build and test
Builds that share the machine read `TALEWRIGHT_CACHE` (folder of the SCons cache and `build_deps/` shared by every
checkout; default: each one's `bin/`), `TALEWRIGHT_JOBS` (default for `-j`) and `TALEWRIGHT_LOW_PRIORITY=1`
(compile below normal priority). Keep this order: the static checks read the module list and compile commands of the last build, so an editor one.
```
python talewright/tools/build.py template_release
python talewright/tools/build.py template-tests
bin/godot.windows.template_release.x86_64.tests.console.exe --headless --test > talewright/build_logs/template-tests.log 2>&1
python talewright/tools/build.py editor
bin/godot.windows.editor.x86_64.console.exe --headless --test > talewright/build_logs/editor-tests.log 2>&1
python -m unittest discover -s talewright/tools/tests
python talewright/tools/static_checks.py --base 4.9-stable
python talewright/tools/smoke_samples.py
python talewright/tools/jrpg_bridge_checks.py
```
Fix the fork's modules for what the release changed (compare with how upstream
adapted its own: `git log -S'name' 4.8-stable..4.9-stable -- path`) and commit on the new branch.

## 7. Take it, or go back
The branch `talewright` is untouched until you move it. When everything passes, in the main checkout, on
`talewright`, while no other project depends on the old engine:
```
git merge --ff-only talewright-4.9
```
To go back before that, keep using `talewright`; remove the worktree with `python ~/.claude/hooks/safe_delete.py
--worktree ../talewright-next` (never a recursive delete by hand), then `git branch -D talewright-4.9`.
