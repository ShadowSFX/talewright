"""Tests of talewright/tools/upstream_sync.py on throwaway repositories.

python -m unittest discover -s talewright/tools/tests
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Mapping
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "upstream_sync.py"

# Neither the machine's git configuration nor a surrounding git command may reach the throwaway repositories.
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "PYTHONIOENCODING": "cp1252"}

PATCHED = "core/patched.cpp"
UNICODE = "core/設定 ñ.txt"  # not in the console's code page, and with a space
OWNED = {
    "plan/notes.md": b"plan\n",
    "talewright/tool.py": b"print('fork')\r\n",
    "modules/jrpg/database.cpp": b"int hp;\n",
    "modules/jrpg/datos é 日.txt": "é 日\r\n".encode(),
}


def source(first: str = "one", middle: str = "five", last: str = "nine") -> bytes:
    """A CRLF file whose three edits are far enough apart to merge."""
    lines = [first, "two", "three", "four", middle, "six", "seven", "eight", last]
    return "".join(f"{x}\r\n" for x in lines).encode()


def ledger(*paths: str) -> bytes:
    rows = "".join(f"| {n} | `{p}` | change | reason | 1 | No |\n" for n, p in enumerate(paths, 1))
    head = "# Ledger\n\n| # | File(s) | Change | Reason | Task | Upstreamable? |\n|---|---------|---|---|---|---|\n"
    return (head + rows + "\nOther `core/shared.txt` backticks do not count.\n").encode()


class Repository(unittest.TestCase):
    """A throwaway repository and what the tests do with it."""

    repo: Path

    def build(self) -> None:
        """Upstream: 1.0, 1.1 on a release branch (cherry-picks), 2.0 on the main line. The fork stands on 1.1."""
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("core.autocrlf", "false")):
            self.git("config", key, value)

        self.commit({
            "core/shared.txt": b"v1\n",
            "core/obsolete.txt": b"goes away in 2.0\n",
            "core/untouched.txt": b"same\r\nfor ever\r\n",
            UNICODE: source(),
            "core/image.bin": b"\0base",
            PATCHED: source(),
        })
        self.git("tag", "1.0")
        self.commit({"core/shared.txt": b"v2\n"})
        fix = self.git("rev-parse", "HEAD")
        self.commit({"core/shared.txt": b"v3\n", "core/obsolete.txt": None, PATCHED: source(first="ONE 2.0")})
        self.commit({"core/added.txt": b"new in 2.0\n"})
        self.git("tag", "2.0")

        self.git("switch", "-q", "-c", "release", "1.0")
        self.git("cherry-pick", "-x", fix)
        self.git("tag", "1.1")

        self.git("switch", "-q", "-c", "fork")
        self.commit(OWNED | {"plan/upstream_base.txt": b"1.1\n", "plan/UPSTREAM_PATCHES.md": ledger(PATCHED)})
        self.commit({PATCHED: source(last="NINE fork")})

    # Helpers.

    def git(self, *args: str, check: bool = True) -> str:
        r = subprocess.run(["git", *args], cwd=self.repo, env=ENV, capture_output=True)
        if check and r.returncode:
            self.fail(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace')}")
        return r.stdout.decode("utf-8", "replace").strip()

    def write(self, files: Mapping[str, bytes | None]) -> None:
        for path, content in files.items():
            file = self.repo / path
            if content is None:
                file.unlink()
            else:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(content)

    def commit(self, files: Mapping[str, bytes | None]) -> None:
        self.write(files)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")

    def upstream(self, tag: str, files: dict[str, bytes | None]) -> None:
        """A further release on the main line, after 2.0."""
        self.git("switch", "-q", "-c", f"main-{tag}", "2.0")
        self.commit(files)
        self.git("tag", tag)
        self.git("switch", "-q", "fork")

    def read(self, path: str) -> bytes:
        return (self.repo / path).read_bytes()

    def released(self, ref: str, path: str) -> bytes:
        return subprocess.run(
            ["git", "cat-file", "blob", f"{ref}:{path}"], cwd=self.repo, env=ENV, capture_output=True, check=True
        ).stdout

    def sync(self, *args: str, code: int = 0) -> str:
        r = subprocess.run(
            [sys.executable, str(TOOL), "--root", str(self.repo), *args], env=ENV, capture_output=True, timeout=60
        )
        out = (r.stdout + r.stderr).decode("cp1252", "replace")
        self.assertEqual(r.returncode, code, out)
        return out

    def assert_refused(self, message: str, *args: str) -> None:
        """The tool fails with this message and leaves the branch, the index and the files as they were."""
        before = self.state()
        self.assertIn(message, self.sync(*args, code=1))
        self.assertEqual(self.state(), before)

    def state(self) -> tuple[str, ...]:
        return (
            self.git("rev-parse", "HEAD"),
            self.git("status", "--porcelain"),
            self.git("rev-parse", "--verify", "--quiet", "MERGE_HEAD", check=False),
        )

    def assert_merged(self, ref: str, before: str) -> None:
        self.assertEqual(self.git("rev-list", "--parents", "-n1", "HEAD").split()[1:], [before, self.commit_of(ref)])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def commit_of(self, ref: str) -> str:
        return self.git("rev-parse", f"{ref}^{{commit}}")


class SyncTest(Repository):
    template: Path

    @classmethod
    def setUpClass(cls) -> None:
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.template = Path(folder.name)
        builder = Repository()
        builder.repo = cls.template
        builder.build()

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        shutil.copytree(self.template, self.repo, dirs_exist_ok=True)

    # Merging.

    def test_plain_git_merge_would_conflict_in_an_untouched_file(self) -> None:
        self.git("merge", "2.0", check=False)
        self.assertEqual(self.git("diff", "--name-only", "--diff-filter=U"), "core/shared.txt")

    def test_clean_merge(self) -> None:
        before = self.commit_of("HEAD")
        out = self.sync("2.0")
        self.assertNotIn("[FAIL]", out)
        self.assert_merged("2.0", before)
        for path, content in OWNED.items():
            self.assertEqual(self.read(path), content, path)
        for path in ("core/shared.txt", "core/untouched.txt", "core/added.txt", "core/image.bin", UNICODE):
            self.assertEqual(self.read(path), self.released("2.0", path), path)
        self.assertFalse((self.repo / "core/obsolete.txt").exists())
        self.assertEqual(self.read(PATCHED), source(first="ONE 2.0", last="NINE fork"))
        self.assertEqual(self.read("plan/upstream_base.txt"), b"2.0\n")
        self.sync("--check")

    def test_commit_instead_of_tag_is_recorded_in_full(self) -> None:
        target = self.commit_of("2.0")
        self.sync(target[:10])
        self.assertEqual(self.read("plan/upstream_base.txt"), f"{target}\n".encode())
        self.sync("--check")

    def test_patched_non_ascii_file_merges(self) -> None:
        self.commit({UNICODE: source(last="NINE fork"), "plan/UPSTREAM_PATCHES.md": ledger(PATCHED, UNICODE)})
        self.upstream("3.0", {UNICODE: source(first="ONE 3.0")})
        self.sync("3.0")
        self.assertEqual(self.read(UNICODE), source(first="ONE 3.0", last="NINE fork"))

    def test_ledger_file_upstream_left_alone_keeps_the_forks_state(self) -> None:
        # A file the fork added outside its own paths, one it deleted, and a binary it changed.
        extra = ("core/fork_only.yml", "core/untouched.txt", "core/image.bin")
        self.commit({
            extra[0]: b"fork\n",
            extra[1]: None,
            extra[2]: b"\0fork",
            "plan/UPSTREAM_PATCHES.md": ledger(PATCHED, *extra),
        })
        self.sync("2.0")
        self.assertEqual(self.read(extra[0]), b"fork\n")
        self.assertFalse((self.repo / extra[1]).exists())
        self.assertEqual(self.read(extra[2]), b"\0fork")

    def test_conflict_in_the_patched_file(self) -> None:
        self.upstream("3.0", {PATCHED: source(last="NINE 3.0")})
        before = self.commit_of("HEAD")
        out = self.sync("3.0", code=2)
        self.assertIn(PATCHED, out)
        self.assertIn(b"<<<<<<< fork (fork)", self.read(PATCHED))
        self.assertEqual(self.commit_of("HEAD"), before)

        self.assert_refused("not resolved yet", "--continue")
        self.git("add", PATCHED)
        self.assert_refused("conflict markers are left", "--continue")
        self.write({PATCHED: source(last="NINE both")})
        self.assert_refused("not staged", "--continue")
        self.git("add", PATCHED)
        self.sync("--continue")
        self.assert_merged("3.0", before)
        self.assertEqual(self.read(PATCHED), source(last="NINE both"))

    def test_conflict_in_a_non_ascii_file_is_listed_on_any_console(self) -> None:
        self.commit({UNICODE: source(last="NINE fork"), "plan/UPSTREAM_PATCHES.md": ledger(PATCHED, UNICODE)})
        self.upstream("3.0", {UNICODE: source(last="NINE 3.0")})
        out = self.sync("3.0", code=2)
        self.assertIn("core/?? ñ.txt", out)

    def test_patched_file_that_upstream_deleted_waits_for_a_decision(self) -> None:
        self.upstream("3.0", {PATCHED: None})
        before = self.commit_of("HEAD")
        self.assertIn(PATCHED, self.sync("3.0", code=2))
        self.assertEqual(self.read(PATCHED), source(last="NINE fork"))
        self.assert_refused("not resolved yet", "--continue")
        self.git("rm", "-q", PATCHED)
        self.sync("--continue")
        self.assert_merged("3.0", before)
        self.assertFalse((self.repo / PATCHED).exists())

    def test_file_the_fork_deleted_and_upstream_changed_waits_for_a_decision(self) -> None:
        self.commit({PATCHED: None})
        before = self.commit_of("HEAD")
        self.sync("2.0", code=2)
        self.assert_refused("not resolved yet", "--continue")
        self.git("add", PATCHED)
        self.sync("--continue")
        self.assert_merged("2.0", before)
        self.assertEqual(self.read(PATCHED), self.released("2.0", PATCHED))

    def test_binary_file_changed_on_both_sides(self) -> None:
        self.commit({"core/image.bin": b"\0fork", "plan/UPSTREAM_PATCHES.md": ledger(PATCHED, "core/image.bin")})
        self.upstream("3.0", {"core/image.bin": b"\0upstream"})
        self.assertIn("core/image.bin", self.sync("3.0", code=2))
        self.assertEqual(self.read("core/image.bin"), b"\0fork")
        self.assert_refused("not resolved yet", "--continue")

    # Refusals.

    def test_unlisted_core_change(self) -> None:
        self.commit({"core/untouched.txt": b"changed\n"})
        self.assert_refused("does not list: core/untouched.txt", "2.0")

    def test_dirty_tree(self) -> None:
        self.write({"core/stray.txt": b"x\n"})
        self.assert_refused("uncommitted or untracked", "2.0")

    def test_detached_head(self) -> None:
        self.git("switch", "-q", "--detach")
        self.assert_refused("no branch is checked out", "2.0")

    def test_release_already_merged(self) -> None:
        before = self.state()
        for ref in ("1.0", "1.1"):
            self.assertIn("nothing to do", self.sync(ref))
        self.assertEqual(self.state(), before)

    def test_failed_checkout_leaves_no_merge_behind(self) -> None:
        # A file git status is told not to show, where 2.0 has one of its own: git will not overwrite it.
        self.git("config", "status.showUntrackedFiles", "no")
        self.write({"core/added.txt": b"mine\n"})
        self.assert_refused("core/added.txt", "2.0")
        self.assertEqual(self.read("core/added.txt"), b"mine\n")

    def test_continue_without_a_sync(self) -> None:
        self.assert_refused("no sync is under way", "--continue")
        self.git("merge", "-q", "--no-commit", "--no-ff", "-s", "ours", "2.0")
        self.assert_refused("not one of this tool", "--continue")

    # --check.

    def hand_merge(self, mistakes: dict[str, bytes | None]) -> None:
        """Merge 2.0 the way a person would, then spoil it."""
        self.git("merge", "-q", "--no-commit", "--no-ff", "-s", "ours", "2.0")
        self.git("checkout", "2.0", "--", "core")
        self.git("rm", "-q", "core/obsolete.txt")
        self.write({PATCHED: source(first="ONE 2.0", last="NINE fork"), "plan/upstream_base.txt": b"2.0\n"})
        self.commit(mistakes)

    def test_check_passes_a_right_hand_made_merge(self) -> None:
        self.hand_merge({})
        self.sync("--check")

    def test_check_finds_a_dropped_owned_file(self) -> None:
        self.hand_merge({"modules/jrpg/database.cpp": None})
        out = self.sync("--check", code=1)
        self.assertIn("[FAIL]", out)
        self.assertIn("modules/jrpg/database.cpp", out)

    def test_check_finds_an_altered_upstream_file(self) -> None:
        self.hand_merge({"core/untouched.txt": b"altered\n"})
        out = self.sync("--check", code=1)
        self.assertIn("[FAIL]", out)
        self.assertIn("core/untouched.txt", out)

    def test_check_after_the_sync_branch_was_merged_into_another(self) -> None:
        self.git("switch", "-q", "-c", "next")
        self.sync("2.0")
        self.git("switch", "-q", "fork")
        self.commit({"talewright/later.txt": b"meanwhile\n"})
        self.git("merge", "-q", "--no-ff", "-m", "bring 2.0", "next")
        self.sync("--check")


if __name__ == "__main__":
    unittest.main()
