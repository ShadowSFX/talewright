"""Runs the pangya-remake project on a given Talewright engine, in an isolated copy, and compares two runs.

The real project and the grpg-maker checkout are only read. Everything written goes under F:/talewright-compat.

    python pangya_compat.py copy [--dest DIR]
    python pangya_compat.py run --engine EXE --label NAME [--copy DIR] [--jobs 8] [--files a,b::test]
    python pangya_compat.py compare A[,A2...] B
    python pangya_compat.py captures --engine EXE --label NAME [--copy DIR]
    python pangya_compat.py images A B

`copy` clones the project's HEAD (no hardlinks, no remote, no submodules), copies the git-ignored assets the game and
its tests read (never following junctions), copies the 4.7.2 editor, and checks that nothing in the copy leads back to
the real project. It can be run again: it updates what differs and deletes nothing.
`run` imports, boots and runs the GDScript unit suite headless with an APPDATA of its own, and writes
results/<label>/run.json. Import changes the copy, so give each engine version a copy of its own (`copy --dest`).
`compare` prints what B fails or reports that A does not; exit code 1 when there is such a thing. A few messages
depend on which worker ran which test first, so A may name several runs of one engine: a message of any counts.
`captures` opens windows and saves six of the project's own offline pictures (menu, course, character, play) into
results/<label>/captures/; `images` measures how far apart those of two labels are (needs Pillow);
exit code 1 when one is missing or of another size.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

SOURCE = Path("F:/Projectos/pangya-remake")  # until 2026-12-25 on the Desktop: the reports name that folder
ENGINE_HOME = Path("C:/Users/Relic/Desktop/grpg-maker")
BASE = Path("F:/talewright-compat")
COPY = BASE / "pangya-remake"
ENGINE_472 = BASE / "engine-4.7.2"
RESULTS = BASE / "results"
USERDATA = BASE / "userdata"
TIMES = BASE / "unit_times.json"  # pins how the suite splits its work, so every run has the same plan
ENGINE_FILES = ("godot.windows.editor.x86_64.exe", "godot.windows.editor.x86_64.console.exe")
# Ignored paths of the project that the game or its tests read. Not copied: build/, external/, temp/, legacy-re/,
# native/, tools' local logins and golden/data/captures/raw (player data).
ASSET_PREFIXES = ("game/", "golden/data/parity/client/")
PRIORITY = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)  # Windows only; CI reads this file on Linux
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# How much leaks at exit depends on which tests a worker happened to run.
LEAKS_RE = re.compile(r"\d+ (resources still in use|ObjectDB instances|RID allocations|RIDs? of type)")
MESSAGE_RE = re.compile(r"^\s*((?:USER )?(?:SCRIPT |SHADER )?(?:ERROR|WARNING):.*)$")


def git(root: Path, *args: str) -> str:
    # --no-optional-locks: `status` must not rewrite the index of the real project.
    done = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return done.stdout


def forward(path: Path) -> str:
    return str(path).replace("\\", "/")


def inside(path: Path, root: Path) -> bool:
    return Path(os.path.realpath(path)).is_relative_to(Path(os.path.realpath(root)))


def check_target(path: Path) -> None:
    for root in (SOURCE, ENGINE_HOME):
        if inside(path, root) or inside(root, path):
            sys.exit(f"refused: {path} overlaps {root}, which is read only")


def save_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 22):
            digest.update(chunk)
    return digest.hexdigest()


# --- copy -----------------------------------------------------------------------------------------------------------


def links_in(root: Path) -> list[str]:
    """Junctions and symlinks under root, not followed."""
    found, todo = [], [str(root)]
    while todo:
        with os.scandir(todo.pop()) as entries:
            for entry in entries:
                attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
                if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    found.append(entry.path)
                elif entry.is_dir(follow_symlinks=False):
                    todo.append(entry.path)
    return found


def check_isolated(dest: Path) -> None:
    check_target(dest)
    if not (dest / ".git").is_dir():
        sys.exit(f"{dest} is not a clone (run `copy` first)")
    common = Path(git(dest, "rev-parse", "--git-common-dir").strip())
    if not inside(dest / common, dest):
        sys.exit(f"refused: the git directory of {dest} is {common}")
    if (dest / ".git/objects/info/alternates").exists() or git(dest, "remote").strip():
        sys.exit(f"refused: {dest} borrows objects or has a remote")
    links = links_in(dest)
    if links:
        sys.exit(f"refused: links in the copy: {links[:5]}")


def clone(dest: Path) -> None:
    head = git(SOURCE, "rev-parse", "HEAD").strip()
    if (dest / ".git").is_dir():
        mine = git(dest, "rev-parse", "HEAD").strip()
        if mine != head:
            print(f"note: the copy stays at {mine[:9]}; the project is now at {head[:9]} (use --dest for a new copy)")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    # The project keeps LF files (core.autocrlf=false); the machine's global setting would write CRLF.
    config = ["-c", "core.autocrlf=false", "-c", "core.symlinks=false"]
    subprocess.run(["git", "clone", "--no-hardlinks", *config, str(SOURCE), str(dest)], check=True)
    git(dest, "remote", "remove", "origin")


def copy_file(source: Path, target: Path) -> None:
    if target.is_file():
        a, b = source.stat(), target.stat()
        if a.st_size == b.st_size and abs(a.st_mtime - b.st_mtime) < 2:
            return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def ignored_assets() -> list[str]:
    listed = git(SOURCE, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
    wanted = []
    for name in filter(None, listed.split("\0")):
        if name.startswith(ASSET_PREFIXES) and "__pycache__" not in name:
            wanted.append(name)
    return wanted


def copy_assets(dest: Path) -> list[str]:
    assets = ignored_assets()
    for name in assets:
        source, target = SOURCE / name, dest / name
        print(f"copy {name}", flush=True)
        if not name.endswith("/"):
            copy_file(source, target)
            continue
        # /XJ: never follow a junction. No /MIR or /PURGE: nothing is deleted.
        args = ["robocopy", str(source), str(target), "/E", "/XJ", "/COPY:DAT", "/DCOPY:DAT", "/R:2", "/W:2"]
        args += ["/XD", "__pycache__", "/NFL", "/NDL", "/NP", "/NJH"]
        done = subprocess.run(args, capture_output=True, text=True, errors="replace")
        if done.returncode >= 8:
            sys.exit(f"robocopy {name} failed ({done.returncode}):\n{done.stdout[-2000:]}")
    return assets


def redirect_paths(dest: Path) -> list[str]:
    """The ignored settings files that name the real project or its engine are pointed at the copy."""
    swaps = [
        (forward(SOURCE), forward(dest)),
        (forward(ENGINE_HOME / "bin"), forward(ENGINE_472)),
    ]
    changed = []
    for name in ("game/export_presets.cfg", "game/.godot/editor/project_metadata.cfg"):
        path = dest / name
        if not path.is_file():
            continue
        data = old = path.read_bytes()
        for was, now in swaps:
            data = re.sub(re.escape(was.encode()), now.encode(), data, flags=re.IGNORECASE)
        if data != old:
            path.write_bytes(data)
            changed.append(name)
    return changed


def paths_to_real(dest: Path) -> dict[str, list[str]]:
    """Files of the copy (not .git, not documents) that spell out a path of the real project or of grpg-maker."""
    pattern = re.compile(rb"(?:desktop|projectos)(?:/|\\{1,2})(?:pangya-remake|grpg-maker)")
    found: dict[str, list[str]] = {}
    for folder, folders, files in os.walk(dest):
        folders[:] = [d for d in folders if d != ".git" and not (Path(folder) == dest and d == "docs")]
        for name in files:
            if name.endswith(".md"):
                continue
            path = Path(folder) / name
            hits: set[str] = set()
            tail = b""
            with open(path, "rb") as f:
                while chunk := f.read(1 << 22):
                    data = tail + chunk.lower()
                    hits.update(m.decode() for m in pattern.findall(data))
                    tail = data[-64:]
            if hits:
                found[path.relative_to(dest).as_posix()] = sorted(hits)
    return found


def tracked_differences(dest: Path) -> list[str]:
    """Tracked files whose bytes differ between the project's working tree and the copy's."""
    differ = []
    for name in filter(None, git(dest, "ls-files", "-z").split("\0")):
        a, b = SOURCE / name, dest / name
        if a.is_file() and (not b.is_file() or a.read_bytes() != b.read_bytes()):
            differ.append(name)
    return differ


def cmd_copy(args: argparse.Namespace) -> int:
    dest = args.dest.resolve()
    check_target(dest)
    before = git(SOURCE, "status", "--short")
    t0 = time.time()
    clone(dest)
    assets = copy_assets(dest)
    for name in ENGINE_FILES:
        copy_file(ENGINE_HOME / "bin" / name, ENGINE_472 / name)
    if not TIMES.is_file() and (SOURCE / "build/unit_times.json").is_file():
        copy_file(SOURCE / "build/unit_times.json", TIMES)
    redirected = redirect_paths(dest)
    check_isolated(dest)
    report = {
        "source": forward(SOURCE),
        "head": git(dest, "rev-parse", "HEAD").strip(),
        "seconds": round(time.time() - t0),
        "assets": assets,
        "redirected": redirected,
        "links": [],
        "paths_to_real_project": paths_to_real(dest),
        "tracked_differences": tracked_differences(dest),
        "engine_4.7.2_sha256": {n: sha256(ENGINE_472 / n) for n in ENGINE_FILES},
        "source_status_unchanged": git(SOURCE, "status", "--short") == before,
    }
    save_json(BASE / f"copy-{dest.name}.json", report)
    print(json.dumps(report, indent=1))
    return 0 if report["source_status_unchanged"] and not report["tracked_differences"] else 1


# --- run ------------------------------------------------------------------------------------------------------------


def set_aside(folder: Path) -> None:
    """A new run starts without what the last one left; that is renamed, not deleted."""
    if folder.exists():
        folder.rename(folder.with_name(f"{folder.name}.{time.strftime('%Y%m%d-%H%M%S')}.old"))


def run_env(engine: Path, label: str) -> dict[str, str]:
    """This environment without the project's and the engine's variables, with a user folder of its own."""
    drop = ("PANGYA_", "GODOT_", "TALEWRIGHT", "SCRATCHY_", "MYSQL")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(drop)}
    appdata = USERDATA / label
    set_aside(appdata)
    (appdata / "local").mkdir(parents=True)
    # Python's user packages (psutil) live under the owner's APPDATA: read from there, write no bytecode into it.
    env.setdefault("PYTHONUSERBASE", str(Path(os.environ["APPDATA"]) / "Python"))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["APPDATA"] = env["PANGYA_REAL_APPDATA"] = str(appdata)
    env["LOCALAPPDATA"] = str(appdata / "local")
    env["GODOT_EDITOR"] = str(engine)
    env["TALEWRIGHT"] = str(engine.parent)  # the project's tools fall back to grpg-maker without it
    return env


def step(cmd: list[str], cwd: Path, env: dict[str, str], log: Path, timeout: int) -> dict[str, object]:
    print(f"run {' '.join(cmd)}", flush=True)
    t0 = time.time()
    with open(log, "wb") as out:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=PRIORITY,
        )
        try:
            code = proc.wait(timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
            # The tree of the process started here, by its pid.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
            code = proc.wait()
    return {"exit_code": code, "seconds": round(time.time() - t0, 1), "timed_out": timed_out}


def normalizer(dest: Path, engine: Path, label: str):
    """Makes a message of one run comparable with another's: this run's folders and changing numbers removed."""
    swaps = [(dest, "<copy>"), (engine.parent, "<engine>"), (USERDATA / label, "<userdata>")]

    def normalize(text: str) -> str:
        for path, name in swaps:
            for spelled in (forward(path), str(path)):
                text = re.sub(re.escape(spelled), name, text, flags=re.IGNORECASE)
        text = re.sub(r"godot_userdata/\d+(w\d+)?/", "godot_userdata/<worker>/", text)
        text = LEAKS_RE.sub(r"N \1", text)
        text = re.sub(r"0x[0-9a-fA-F]{8,}", "0x?", text)
        text = re.sub(r"#-?\d{3,}", "#?", text)
        return re.sub(r"\d{7,}", "N", text).strip()

    return normalize


def messages(logs: list[Path], normalize) -> list[dict[str, object]]:
    """The distinct ERROR and WARNING lines of the logs, each with its count and the first place it was printed from."""
    count: collections.Counter[str] = collections.Counter()
    at: dict[str, str] = {}
    for log in logs:
        lines = ANSI_RE.sub("", log.read_text(encoding="utf-8", errors="replace")).splitlines()
        for i, line in enumerate(lines):
            if m := MESSAGE_RE.match(line):
                key = normalize(m[1])
                count[key] += 1
                if key not in at and i + 1 < len(lines) and lines[i + 1].strip().startswith("at:"):
                    at[key] = normalize(lines[i + 1])
    return [{"line": k, "count": n, "at": at.get(k, "")} for k, n in sorted(count.items(), key=lambda x: (-x[1], x[0]))]


def changed_files(dest: Path) -> dict[str, str]:
    """{path: "XY sha256"} of what git status reports in the copy."""
    out = {}
    fields = iter(git(dest, "status", "--porcelain", "-z", "--untracked-files=all").split("\0"))
    for field in fields:
        if not field:
            continue
        code, name = field[:2], field[3:]
        if "R" in code or "C" in code:
            next(fields, None)
        path = dest / name
        out[name] = f"{code} {sha256(path) if path.is_file() else '-'}"
    return out


def read_suite(junit: Path, output: str, normalize) -> dict[str, object]:
    result: dict[str, object] = {"complete": False}
    summary = re.search(r"^(\d+) tests, (\d+) failed, (\d+) files skipped", output, re.M)
    if not summary or not junit.is_file():
        return result
    text = junit.read_text(encoding="utf-8", errors="replace")
    text = re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "?", text)
    cases = list(ET.fromstring(text.encode("utf-8")))
    failed, ran = {}, []
    for case in cases:
        if case.find("skipped") is not None:
            continue
        name = f"{case.get('classname')}::{case.get('name')}"
        ran.append(name)
        failure = case.find("failure")
        if failure is not None:
            failed[name] = normalize(failure.get("message", ""))[:1500]
    result.update(
        complete="THE SUITE DID NOT RUN TO ITS END" not in output,
        tests=int(summary[1]),
        failed=int(summary[2]),
        files_skipped=int(summary[3]),
        failing=dict(sorted(failed.items())),
        ran=sorted(ran),
        passes_alone=re.findall(r"^ISOLATION (\S+):", output, re.M),
    )
    return result


def cmd_run(args: argparse.Namespace) -> int:
    dest, engine, label = args.copy.resolve(), args.engine.resolve(), args.label
    if not re.fullmatch(r"[\w.-]+", label):
        sys.exit("a label holds letters, digits, '.', '_' and '-'")
    check_isolated(dest)
    check_target(engine)
    console = engine if engine.name.endswith(".console.exe") else engine.with_name(engine.stem + ".console.exe")
    windowed = console.with_name(console.name.replace(".console.exe", ".exe"))
    if not console.is_file() or not windowed.is_file():
        sys.exit(f"need both {windowed} and {console}")
    out = RESULTS / label
    out.mkdir(parents=True, exist_ok=True)
    (out / "run.json").unlink(missing_ok=True)
    env = run_env(windowed, label)
    set_aside(dest / "build/godot_userdata")  # the user folders of the suite's workers (tools/godot_lock.py)
    normalize = normalizer(dest, engine, label)
    source_before = git(SOURCE, "status", "--short")
    changed_before = changed_files(dest)
    if TIMES.is_file():
        (dest / "build").mkdir(exist_ok=True)
        shutil.copyfile(TIMES, dest / "build/unit_times.json")
    version = subprocess.run([str(console), "--version"], env=env, capture_output=True, text=True).stdout.strip()
    data: dict[str, object] = {
        "label": label,
        "engine": forward(engine),
        "version": version,
        "copy": forward(dest),
        "head": git(dest, "rev-parse", "HEAD").strip(),
        "jobs": args.jobs,
        "files": args.files,
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    steps = {}
    for name, extra, timeout in (("import", ["--import"], 7200), ("boot", ["--quit"], 600)):
        log = out / f"{name}.log"
        steps[name] = step([str(console), "--headless", "--path", "game", *extra], dest, env, log, timeout)
        steps[name]["messages"] = messages([log], normalize)

    junit = out / "junit.xml"
    junit.unlink(missing_ok=True)
    runs = dest / "build/unit_suite"
    old = set(runs.iterdir()) if runs.is_dir() else set()
    cmd = [sys.executable, "tools/unit_suite.py", f"--jobs={args.jobs}", f"--junit={forward(junit)}"]
    cmd += [f"--files={args.files}"] if args.files else ["--compile-all"]
    log = out / "suite.log"
    suite = step(cmd, dest, env, log, 4 * 3600)
    workers = sorted(p for d in set(runs.iterdir()) - old for p in d.glob("*.log")) if runs.is_dir() else []
    (out / "workers").mkdir(exist_ok=True)
    for stale in (out / "workers").glob("*.log"):
        stale.unlink()
    for p in workers:
        shutil.copyfile(p, out / "workers" / f"{p.parent.name}_{p.name}")
    suite["messages"] = messages(workers, normalize)
    suite.update(read_suite(junit, log.read_text(encoding="utf-8", errors="replace"), normalize))
    steps["suite"] = suite

    changed_after = changed_files(dest)
    data["steps"] = steps
    changed = sorted(k for k, v in changed_after.items() if changed_before.get(k) != v)
    data["changed_by_run"] = changed
    data["changed_before_run"] = sorted(changed_before)
    data["source_status_unchanged"] = git(SOURCE, "status", "--short") == source_before
    data["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_json(out / "run.json", data)
    summary = {n: {k: v for k, v in s.items() if k not in ("messages", "ran", "failing")} for n, s in steps.items()}
    print(json.dumps(summary, indent=1))
    print(f"{len(changed)} file(s) of the copy changed; {out / 'run.json'}")
    complete = bool(suite["complete"]) and not any(s["timed_out"] for s in steps.values())
    return 0 if complete and data["source_status_unchanged"] else 1


# --- captures -------------------------------------------------------------------------------------------------------


def capture_cases(folder: Path) -> dict[str, tuple[list[str], str]]:
    """{name: (arguments after `--path game`, the picture it writes)}: the project's own offline pictures."""
    out = forward(folder)
    viewers = "res://scenes/viewers/"
    hole = [viewers + "hole_viewer.tscn", "--", "--course=0", "--hole=1"]
    return {
        "menu_lobby": (
            ["res://tests/tools/relicfx_menu_look.tscn", "--", f"--out={out}/menu", "--save_dir=user://saves/menu"]
            + ["--fresh", "--player_menu", "--noauto", "--size=1600x900"],
            "menu/lobby.png",
        ),
        "course_classic": (
            hole
            + ["--capture={repo}/golden/data/captures/frames/blue01_tee.json", "--size=800x450"]
            + [f"--shot={out}/course_classic.png"],
            "course_classic.png",
        ),
        "course_relicfx": (
            hole
            + ["--look=remaster", "--rm_quality=high", "--size=1280x720", "--frames=90"]
            + [f"--shot={out}/course_relicfx.png"],
            "course_relicfx.png",
        ),
        "character": (
            [viewers + "model_viewer.tscn", "--", "--scene=res://characters/spika/spika.tscn", "--size=400x500"]
            + ["--yaw=20", "--pitch=5", f"--shot={out}/character.png"],
            "character.png",
        ),
        "effect": (
            [viewers + "effect_viewer.tscn", "--", "--effect=k_4star.seq", "--frames=40", f"--shot={out}/effect.png"],
            "effect.png",
        ),
        "play_aim": (
            ["res://tests/tools/remaster_round.tscn", "--", "--look=remaster", "--rm_quality=medium", "--rounds=0:1"]
            + [f"--shots={out}/play", "--save_dir=user://saves/play", "--size=1600x900", "--no_putt"],
            "play/play_0_1_aim.png",
        ),
    }


def cmd_captures(args: argparse.Namespace) -> int:
    """Each case in a window of its own (shaders only compile with a real renderer), with an empty user folder."""
    dest, engine, label = args.copy.resolve(), args.engine.resolve(), args.label
    check_isolated(dest)
    check_target(engine)
    out = RESULTS / label / "captures"
    set_aside(out)
    out.mkdir(parents=True)
    console = engine.with_name(engine.name.replace(".console.exe", ".exe").replace(".exe", ".console.exe"))
    source_before = git(SOURCE, "status", "--short")
    changed_before = changed_files(dest)
    data: dict[str, Any] = {"label": label, "engine": forward(engine), "cases": {}}
    for name, (extra, picture) in capture_cases(out).items():
        env = run_env(engine, f"{label}-captures/{name}")
        normalize = normalizer(dest, engine, f"{label}-captures/{name}")
        cmd = [str(console), "--path", "game", *[a.replace("{repo}", forward(dest)) for a in extra]]
        log = out / f"{name}.log"
        result = step(cmd, dest, env, log, 600)
        result["messages"] = messages([log], normalize)
        result["picture"] = picture if (out / picture).is_file() else ""
        data["cases"][name] = result
        print(f"{name}: exit {result['exit_code']}, {result['seconds']} s, picture {result['picture'] or 'MISSING'}")
    changed = changed_files(dest)
    data["changed_by_run"] = sorted(k for k, v in changed.items() if changed_before.get(k) != v)
    data["source_status_unchanged"] = git(SOURCE, "status", "--short") == source_before
    save_json(out / "captures.json", data)
    ok = all(c["picture"] and c["exit_code"] == 0 for c in data["cases"].values())
    return 0 if ok and data["source_status_unchanged"] else 1


def cmd_images(args: argparse.Namespace) -> int:
    """How far apart the captures of two labels are (channel tolerance 2 of 255, as the project's visual suites)."""
    from PIL import Image, ImageChops

    a, b = RESULTS / args.a / "captures", RESULTS / args.b / "captures"
    report: dict[str, dict[str, Any]] = {}
    compared = True
    for name, (_, picture) in capture_cases(a).items():
        if not (a / picture).is_file() or not (b / picture).is_file():
            report[name] = {"missing": True}
            compared = False
            print(f"{name}: MISSING a picture")
            continue
        x, y = Image.open(a / picture).convert("RGB"), Image.open(b / picture).convert("RGB")
        if x.size != y.size:
            report[name] = {"sizes": [x.size, y.size]}
            compared = False
            print(f"{name}: sizes differ {x.size} {y.size}")
            continue
        channels = ImageChops.difference(x, y).split()
        worst = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
        histogram = worst.histogram()
        total = x.size[0] * x.size[1]
        over2, over16 = sum(histogram[3:]), sum(histogram[17:])
        mean = sum(i * n for i, n in enumerate(histogram)) / total
        report[name] = {"size": x.size, "over_2": over2 / total, "over_16": over16 / total, "mean": mean}
        print(
            f"{name}: {100 * over2 / total:.3f} % over 2/255, {100 * over16 / total:.3f} % over 16/255, mean {mean:.3f}"
        )
    save_json(RESULTS / f"images-{args.a}-{args.b}.json", report)
    return 0 if compared else 1


# --- compare --------------------------------------------------------------------------------------------------------


def load_run(label: str) -> dict[str, Any]:
    run: dict[str, Any] = json.loads((RESULTS / label / "run.json").read_text(encoding="utf-8"))
    return run


def cmd_compare(args: argparse.Namespace) -> int:
    others = [load_run(label) for label in args.a.split(",")]
    a, b = others[0], load_run(args.b)
    print(f"A = {args.a} ({a['version']}), B = {b['label']} ({b['version']})")
    if a["head"] != b["head"]:
        print(f"WARNING: different project commits: {a['head'][:9]} and {b['head'][:9]}")
    report: dict[str, dict[str, object]] = {}
    worse = False
    for name in a["steps"]:
        x, y = a["steps"][name], b["steps"][name]
        known = {m["line"] for run in others for m in run["steps"][name]["messages"]}
        new = [m for m in y["messages"] if m["line"] not in known]
        report[name] = {"exit_code": [x["exit_code"], y["exit_code"]], "new_messages": new}
        worse = worse or bool(new) or (y["exit_code"] != x["exit_code"] and y["exit_code"] != 0) or y["timed_out"]
        print(f"\n== {name}: exit {x['exit_code']} -> {y['exit_code']}, {x['seconds']} s -> {y['seconds']} s")
        for m in new:
            print(f"  new ({m['count']}x) {m['line']}  {m['at']}")
    x, y = a["steps"]["suite"], b["steps"]["suite"]
    if not (x["complete"] and y["complete"]):
        print(f"\nINCOMPLETE suite: A complete={x['complete']}, B complete={y['complete']}")
        worse = True
    else:
        lists = {
            "new_failures": sorted(set(y["failing"]) - set(x["failing"])),
            "no_longer_failing": sorted(set(x["failing"]) - set(y["failing"])),
            "tests_not_run_in_B": sorted(set(x["ran"]) - set(y["ran"])),
        }
        report["suite"].update(lists)
        worse = worse or bool(lists["new_failures"] or lists["tests_not_run_in_B"])
        print(f"\ntests {x['tests']} -> {y['tests']}, failed {x['failed']} -> {y['failed']}")
        for title, names in lists.items():
            print(f"{title}: {len(names)}")
            for test in names:
                print(f"  {test}")
                if title == "new_failures":
                    print(f"      {y['failing'][test].splitlines()[0][:300] if y['failing'][test] else ''}")
    report["changed_by_run"] = {"A": a["changed_by_run"], "B": b["changed_by_run"]}
    for key, run in (("A", a), ("B", b)):
        print(f"\nfiles of the copy changed by {key}: {len(run['changed_by_run'])}")
        for path in run["changed_by_run"][:50]:
            print(f"  {path}")
    save_json(RESULTS / f"compare-{args.a.replace(',', '+')}-{args.b}.json", report)
    return 1 if worse else 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("copy")
    p.add_argument("--dest", type=Path, default=COPY)
    p.set_defaults(func=cmd_copy)
    p = sub.add_parser("run")
    p.add_argument("--engine", type=Path, required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--copy", type=Path, default=COPY)
    p.add_argument("--jobs", type=int, default=8)
    p.add_argument("--files", default="", help="only these tests, as tools/unit_suite.py reads them")
    p.set_defaults(func=cmd_run)
    p = sub.add_parser("compare")
    p.add_argument("a")
    p.add_argument("b")
    p.set_defaults(func=cmd_compare)
    p = sub.add_parser("captures")
    p.add_argument("--engine", type=Path, required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--copy", type=Path, default=COPY)
    p.set_defaults(func=cmd_captures)
    p = sub.add_parser("images")
    p.add_argument("a")
    p.add_argument("b")
    p.set_defaults(func=cmd_images)
    args = parser.parse_args()
    code: int = args.func(args)
    return code


if __name__ == "__main__":
    sys.exit(main())
