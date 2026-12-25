#!/usr/bin/env python3
"""Bring an upstream Godot release into the fork's branch without losing a fork change.

Usage (in a worktree of its own, on the branch that receives the release; the tree must be clean):
    git fetch upstream --tags
    git worktree add -b talewright-4.9 ../talewright-next talewright
    python talewright/tools/upstream_sync.py 4.9-stable    # merge it
    python talewright/tools/upstream_sync.py --continue    # after resolving the files it lists, if any
    python talewright/tools/upstream_sync.py --check       # prove that the last sync lost nothing

`git merge` between two release tags stops at every file whose fixes were cherry-picked into the older release branch
(155 files from 4.7.2 to 4.8), though the fork never touched them. This builds the merged tree by rule instead:
  - a path the fork owns (OWNED in plan/tools/core_diff_check.py) stays exactly as it is on the branch;
  - a path the fork patches (the ledger, plan/UPSTREAM_PATCHES.md) is merged three-way: old release, fork, new release;
  - every other path is exactly the new release's.
The result is an ordinary merge commit with both parents, so nothing is rewritten and git blame and later merges work.
The release the fork stands on is kept in plan/upstream_base.txt.
The whole procedure is in talewright/docs/UPSTREAM.md.
"""

from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plan" / "tools"))
from core_diff_check import BASE_FILE, OWNED, git_paths, ledger_paths, upstream_base  # noqa: E402

LEDGER = "plan/UPSTREAM_PATCHES.md"
Entry = tuple[str, str]  # (mode, blob)
Stages = tuple[Entry | None, Entry | None, Entry | None]


class SyncError(Exception):
    """The sync cannot go on; the message says what to do."""


def git(root: Path, *args: str, env: dict[str, str] | None = None, data: bytes | None = None) -> str:
    r = subprocess.run(["git", *args], cwd=root, input=data, capture_output=True, env={**os.environ, **(env or {})})
    if r.returncode != 0:
        raise SyncError(f"git {' '.join(args[:3])}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout.decode("utf-8", "replace").strip()


def commit_of(root: Path, ref: str) -> str:
    try:
        return git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except SyncError:
        raise SyncError(f"{ref!r} is not a commit here: run git fetch upstream --tags") from None


def is_ancestor(root: Path, old: str, new: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", old, new], cwd=root).returncode == 0


def owned(path: str) -> bool:
    return path.startswith(OWNED)


def entries(root: Path, tree: str) -> dict[str, Entry]:
    """Every file of a tree: {path: (mode, blob)}."""
    out = subprocess.run(["git", "ls-tree", "-r", "-z", tree], cwd=root, capture_output=True, check=True).stdout
    found = {}
    for line in filter(None, out.decode("utf-8").split("\0")):
        meta, path = line.split("\t", 1)
        mode, _, blob = meta.split()
        found[path] = (mode, blob)
    return found


def blob(root: Path, entry: Entry | None) -> bytes:
    if entry is None:
        return b""
    return subprocess.run(["git", "cat-file", "blob", entry[1]], cwd=root, capture_output=True, check=True).stdout


def merge_file(ours: bytes, base: bytes, theirs: bytes, labels: tuple[str, str, str]) -> tuple[bytes, bool]:
    """The three-way merge of one file, and whether it is free of conflicts."""
    with tempfile.TemporaryDirectory() as folder:
        names = []
        for name, content in (("ours", ours), ("base", base), ("theirs", theirs)):
            file = Path(folder) / name
            file.write_bytes(content)
            names.append(str(file))
        flags = [x for label in labels for x in ("-L", label)]
        r = subprocess.run(["git", "merge-file", "-p", *flags, *names], capture_output=True)
    if r.returncode < 0 or r.returncode > 127:
        raise SyncError(f"git merge-file: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout, r.returncode == 0


def patched(root: Path, base: str, head: str) -> list[str]:
    """The upstream paths the fork changes; every one must be in the ledger."""
    changed = [p for p in git_paths(root, "diff", "--name-only", "--no-renames", "-z", base, head) if not owned(p)]
    listed = ledger_paths((root / LEDGER).read_text(encoding="utf-8"))
    missing = [p for p in changed if p not in listed]
    if missing:
        raise SyncError(f"the fork changes upstream files that {LEDGER} does not list: {', '.join(missing)}")
    return changed


def write_tree(root: Path, files: dict[str, Entry]) -> str:
    """A tree object with exactly these files, through an index of its own."""
    listing = b"".join(f"{mode} {sha}\t{path}\0".encode() for path, (mode, sha) in files.items())
    with tempfile.TemporaryDirectory() as folder:
        env = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        git(root, "update-index", "-z", "--index-info", env=env, data=listing)
        return git(root, "write-tree", env=env)


def unmerge(root: Path, conflicts: dict[str, Stages]) -> None:
    """Leave these unmerged in the index, as git merge does, so that nothing is committed before someone decided."""
    lines = []
    for path, stages in conflicts.items():
        present = [(n, e) for n, e in enumerate(stages, 1) if e]
        lines.append(f"0 {'0' * len(present[0][1][1])}\t{path}\0")
        lines += [f"{mode} {sha} {n}\t{path}\0" for n, (mode, sha) in present]
    if lines:
        git(root, "update-index", "-z", "--index-info", data="".join(lines).encode())


def merge(root: Path, ref: str) -> int:
    if git(root, "status", "--porcelain"):
        raise SyncError("the tree has uncommitted or untracked files: commit them or use a clean worktree")
    branch = git(root, "branch", "--show-current")
    if not branch:
        raise SyncError("no branch is checked out: git switch the one that receives the release")
    base_ref = upstream_base(root)
    base, head, target = commit_of(root, base_ref), git(root, "rev-parse", "HEAD"), commit_of(root, ref)
    if is_ancestor(root, target, head):
        print(f"{ref} is already in {branch}: nothing to do")
        return 0
    if not is_ancestor(root, base, head):
        raise SyncError(f"{BASE_FILE} says {base_ref}, which is not in {branch}: correct it first")
    was, ours, theirs = entries(root, base), entries(root, head), entries(root, target)
    taken = sorted(p for p in theirs if owned(p))
    if taken:
        raise SyncError(f"upstream now has paths the fork owns, move the fork's first: {', '.join(taken[:10])}")

    files = {p: e for p, e in theirs.items()} | {p: e for p, e in ours.items() if owned(p)}
    conflicts: dict[str, Stages] = {}  # path: (old release, fork, new release)
    for path in patched(root, base, head):
        old, mine, new = was.get(path), ours.get(path), theirs.get(path)
        if mine == new:
            continue
        if new == old:  # upstream did not touch it: the fork's file stands, or its deletion
            files.pop(path, None)
            if mine:
                files[path] = mine
            continue
        if mine is None or new is None or {mine[0], new[0]} & {"120000", "160000"}:
            # deleted on one side, or a link: only a person can say what the patch means now
            conflicts[path] = (old, mine, new)
            kept = mine or new
            assert kept  # they differ, so not both are missing
            files[path] = kept
            continue
        texts = blob(root, mine), blob(root, old), blob(root, new)
        if any(b"\0" in x[:8000] for x in texts):  # binary (git's own test): there is nothing to merge line by line
            conflicts[path] = (old, mine, new)
            files[path] = mine
            continue
        text, clean = merge_file(*texts, (f"{branch} (fork)", base_ref, ref))
        mode = new[0] if mine[0] == (old or mine)[0] else mine[0]
        files[path] = (mode, git(root, "hash-object", "-w", "--stdin", data=text))
        if not clean:
            conflicts[path] = (old, mine, new)
    # A branch tip moves, a tag does not: the base must name the same commit for ever.
    named = subprocess.run(["git", "show-ref", "--verify", "--quiet", f"refs/tags/{ref}"], cwd=root).returncode == 0
    base_blob = git(root, "hash-object", "-w", "--stdin", data=f"{ref if named else target}\n".encode())
    files[BASE_FILE] = ("100644", base_blob)
    tree = write_tree(root, files)

    git(root, "merge", "--no-ff", "--no-commit", "-s", "ours", target)  # both parents noted, the tree still the fork's
    try:
        git(root, "read-tree", "-m", "-u", "HEAD", tree)
        unmerge(root, conflicts)
    except SyncError:
        git(root, "merge", "--abort")  # or --continue would commit a merge that brought nothing
        raise
    print(f"merged {ref} ({target[:10]}) into {branch}: {len(files)} files")
    if conflicts:
        print("Resolve these by hand (conflict markers, a binary file, or one side deleted it), git add or git rm")
        print("each one, then --continue (git merge --abort gives up):")
        for path in conflicts:
            print("  ", path)
        return 2
    return finish(root)


def finish(root: Path) -> int:
    """Commit the merge that waits, once no file has conflict markers left."""
    if subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", "MERGE_HEAD"], cwd=root, capture_output=True
    ).returncode:
        raise SyncError("no sync is under way")
    ref = upstream_base(root)
    if commit_of(root, ref) != commit_of(root, "MERGE_HEAD"):
        raise SyncError(f"the merge under way is not one of this tool: {BASE_FILE} does not name MERGE_HEAD")
    unmerged = {x.split("\t", 1)[1] for x in git(root, "ls-files", "-u", "-z").split("\0") if x}
    if unmerged:
        raise SyncError(f"not resolved yet, git add or git rm each one: {', '.join(sorted(unmerged))}")
    if git(root, "diff", "--name-only"):
        raise SyncError("there are changes that are not staged: git add what you resolved")
    marked = []
    for path in patched(root, commit_of(root, ref), git(root, "write-tree")):
        file = root / path
        if file.is_file() and any(x.startswith((b"<<<<<<< ", b">>>>>>> ")) for x in file.read_bytes().splitlines()):
            marked.append(path)
    if marked:
        raise SyncError(f"conflict markers are left in: {', '.join(marked)}")
    git(root, "commit", "--no-verify", "-m", f"upstream: merge {ref}")
    return check(root)


def last_sync(root: Path, target: str) -> str:
    """The merge commit that brought the release `target`."""
    # The branch's own line first; else the branch that received the release was merged into this one.
    for walk in (["--first-parent"], []):
        for line in git(root, "rev-list", "--merges", *walk, "--parents", "HEAD").splitlines():
            sha, _, *others = line.split()
            if target in others:
                return sha
    return ""


def check(root: Path) -> int:
    """Prove from the commits that the last sync lost nothing."""
    ref = upstream_base(root)
    target = commit_of(root, ref)
    sync = last_sync(root, target)
    if not sync:
        raise SyncError(f"no merge of {ref} is in this branch's history")
    before = f"{sync}^1"
    fork, new, result = entries(root, before), entries(root, target), entries(root, sync)
    listed = ledger_paths((root / LEDGER).read_text(encoding="utf-8"))
    fork_owned = {p: e for p, e in fork.items() if owned(p) and p != BASE_FILE}
    lost = sorted(p for p, e in fork_owned.items() if result.get(p) != e)
    differ = sorted(p for p in new.keys() | result.keys() if not owned(p) and new.get(p) != result.get(p))
    patches = sorted(
        p for p in git_paths(root, "diff", "--name-only", "--no-renames", "-z", git(root, "merge-base", before, target), before)
        if p in listed and p not in differ
    )  # fmt: skip
    strays = [p for p in differ if p not in listed]
    in_head = is_ancestor(root, before, "HEAD") and is_ancestor(root, target, "HEAD")
    for good, text, names in (
        (in_head, "the fork's history and the release are both in this branch", []),
        (not lost, f"{len(fork_owned)} fork files kept byte for byte", lost),
        (not strays, f"{len(new)} upstream files as released, but for {len(differ)} in the ledger", strays),
    ):
        print(("[PASS] " if good else "[FAIL] ") + text)
        for name in names[:20]:
            print("   ", name)
    for name in patches:
        print(f"[NOTE] the patch of {name} is gone: upstream has the same now, or it was dropped")
    return 0 if in_head and not lost and not strays else 1


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")  # a path the console cannot show must not stop the sync half done
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("release", nargs="?", help="tag (or commit) of upstream to merge, e.g. 4.8-stable")
    ap.add_argument("--continue", dest="go_on", action="store_true", help="commit after resolving the listed files")
    ap.add_argument("--check", action="store_true", help="prove that the last sync lost nothing")
    ap.add_argument("--root", default=str(ROOT), help="repository (default: this checkout)")
    args = ap.parse_args()
    if sum((bool(args.release), args.go_on, args.check)) != 1:
        ap.error("give a release, --continue or --check")
    root = Path(args.root).resolve()
    try:
        return merge(root, args.release) if args.release else finish(root) if args.go_on else check(root)
    except SyncError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
