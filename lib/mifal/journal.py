"""Run an install's steps under a journal, and roll back a failed or interrupted one.

The Manifest is the journal: it is written with state "installing", listing every step, before the first
backup or write, and replaced by the complete Manifest last. A step runs only when what it would change is
still as planned. A write or copy is undone only when its effect still matches and any planned displacement
has a backup. Changed paths and paths whose displacement may not have run are kept and reported.

A rollback can stop at any file operation and be run again. A rules file or config.toml is replaced from its copy in
one step, so it is never absent meanwhile. Nothing in the journal folder, and no backup, is deleted while it is the only
copy of something: it is restored or saved first, and if that fails the rollback stops with everything kept.
"""
from __future__ import annotations

import errno
import json
import os
import shlex
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from . import codex_config as cc
from . import harness
from . import manifest as mf
from .manifest import MISSING, state

TXN = ".txn"
FAIL_AT = "MIFAL_TEST_FAIL_AT"


class Fs:
    """Acts on the filesystem, or in a dry run only says what it would do, answering later checks as if it had."""

    def __init__(self, dry_run: bool, out):
        self.dry_run, self.out = dry_run, out
        self.gone, self.made, self.came_from = set(), set(), {}
        self.token = None

    def exists(self, path: Path) -> bool:
        if path in self.made:
            return True
        if path in self.gone or any(p in self.gone for p in path.parents):
            return False
        return os.path.lexists(path)

    def source_of(self, path: Path) -> Path:
        """Where to read what is at path: in a dry run, still the place it would have been moved or restored from."""
        for at in (path, *path.parents):
            if at in self.came_from:
                return self.came_from[at] / path.relative_to(at)
        return path

    def state(self, path: Path) -> tuple:
        return state(self.source_of(path)) if self.exists(path) else MISSING

    def empty(self, path: Path) -> bool:
        children = set(path.iterdir()) if path.is_dir() and not path.is_symlink() else set()
        children |= {p for p in self.made if p.parent == path}
        return not any(self.exists(c) for c in children)

    def remove(self, path: Path, line=None):
        if line:
            self.out(line)
        if not self.dry_run:
            if path.is_dir() and not path.is_symlink():
                path.rmdir()
            else:
                path.unlink()
        self.gone.add(path)
        self.made.discard(path)
        self.came_from.pop(path, None)

    def move(self, src: Path, dst: Path, line, own: bool = False):
        self.out(line)
        if not self.dry_run:
            _rename(src, dst, mf.temp_for(dst, self.token), own)
        at = self.source_of(src)
        self.came_from.pop(src, None)
        self.gone.add(src)
        self.made.discard(src)
        self._arrive(dst, at)

    def restore(self, copy: Path, path: Path, line, txn: Path):
        """Replace path with what copy holds, in one step on path's own filesystem, then drop the copy."""
        self.out(line)
        if not self.dry_run:
            own = txn / f"restore-{uuid.uuid4().hex}" if txn.is_dir() else None
            mf.replace_file(path, copy.read_bytes(), mf.mode_of(copy), mf.temp_for(path, self.token, own))
        self._arrive(path, self.source_of(copy))
        self.remove(copy)

    def save(self, src: Path, dst: Path, line):
        """Move what must outlive the journal folder, even to another filesystem."""
        for parent in reversed([p for p in dst.parents if not self.exists(p)]):
            self.mkdir(parent, None)
        self.out(line)
        if not self.dry_run:
            shutil.move(src, dst)
        self.gone.add(src)
        self._arrive(dst)

    def mkdir(self, path: Path, line):
        if line:
            self.out(line)
        if not self.dry_run:
            path.mkdir()
        self._arrive(path)

    def _arrive(self, path: Path, source: Path | None = None):
        """Something new is at path now, so nothing that left from there or below it counts any more."""
        self.gone = {g for g in self.gone if g != path and path not in g.parents}
        self.made.add(path)
        if self.dry_run and source:
            self.came_from[path] = source
        else:
            self.came_from.pop(path, None)


def _fault(point: str) -> None:
    name, _, how = os.environ.get(FAIL_AT, "").partition(":")
    if name != point:
        return
    if how == "exit":
        os._exit(70)
    raise RuntimeError(f"injected failure at {point}")


def _planned(steps: list, previous: str | None) -> dict:
    """The state planned for each path a step changes or reads in place: a rules file or config before its block,
    and an installed file before it is moved aside. Read from what every released journal records."""
    planned = {e["path"]: mf.expected(e) for e in json.loads(previous or "{}").get("entries", [])
               if e["kind"] in ("file", "symlink", "dir")}
    for op in steps:
        if op["op"] in ("block", "key"):
            planned[op["path"]] = ("file", op["before"]) if op["before"] else MISSING
    return planned


def _guard(op: dict, planned: dict) -> None:
    """Refuse a step when something is in its way that was not there, or not so, when the plan was made."""
    kind = op["op"]
    want = []
    if kind in ("write", "link", "mkdir"):
        want = [(op["path"], MISSING)]
    elif kind in ("block", "key"):
        want = [(op["path"], planned[op["path"]])]
    elif kind == "check":
        want = [(op["path"], tuple(op["state"]))]
    elif kind == "move":
        want = [(op["to"], MISSING)]
        if op["why"] == "stash":
            want.append((op["from"], planned[op["from"]]))
    elif kind == "copy":
        want = [(op["to"], MISSING)]
        if op["from"] in planned:
            want.append((op["from"], planned[op["from"]]))
    elif kind == "rmdir":
        want = [(op["path"], ("dir",))]
    for path, expected in want:
        # A folder is moved aside or removed only when empty: anything still in it is not Mifal's.
        if state(Path(path)) != expected or expected == ("dir",) and any(Path(path).iterdir()):
            raise RuntimeError(f"{path} changed after Mifal read it; Mifal kept it, so run the command again")


def _copy(src: Path, dst: Path, private: bool, tmp: Path) -> None:
    """Put a copy of src at dst all at once and over nothing, so a copy that fails part-way is never seen at dst."""
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(src.read_bytes())
        if not private:
            shutil.copystat(src, tmp)
        try:
            os.link(tmp, dst)
        except FileExistsError:
            raise
        except OSError:
            # A filesystem without hard links: a rename is as whole, but would replace a file that appeared here.
            if os.path.lexists(dst):
                raise FileExistsError(f"{dst} exists")
            os.rename(tmp, dst)
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)


def _rename(src, dst, tmp: Path, own: bool) -> None:
    """os.rename. When the system refuses it as cross-device (another filesystem, or a bind mount, which no device
    number shows) and what moves is Mifal's own stash, a copy that is whole at dst before src goes: a file, a link or
    an empty folder. A stop in between leaves both. Anything else is the person's, and nothing of it is copied."""
    try:
        os.rename(src, dst)
        return
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        if not own:
            raise OSError(errno.EXDEV, f"{src} cannot be moved to {dst} in one step, and Mifal does not copy your "
                                       "files; move it out of the way yourself, then run again") from e
        src, dst = Path(src), Path(dst)
        if mf.holds_something(src):
            raise
    if src.is_symlink():
        os.symlink(os.readlink(src), dst)
    elif src.is_dir():
        # Made under another name, so dst never appears without the folder's mode.
        os.mkdir(tmp)
        shutil.copystat(src, tmp)
        os.rename(tmp, dst)
        src.rmdir()
        return
    else:
        _copy(src, dst, False, tmp)
    os.unlink(src)


def _do(step, own: Path, planned: dict, token: str) -> None:
    """Apply one step. own is this step's name in the journal's own .txn folder, so a temporary file there is
    provably Mifal's, and rollback removes it with the folder."""
    op = step.op
    _guard(op, planned)
    kind = op["op"]

    def temp(path):
        return mf.temp_for(Path(path), token, own)

    if kind == "mkdir":
        # The journal folder holds copies of the person's files.
        Path(op["path"]).mkdir(mode=0o700 if Path(op["path"]).name == TXN else 0o777)
    elif kind == "move":
        _rename(op["from"], op["to"], temp(op["to"]), op["why"] == "stash")
    elif kind == "write":
        path = Path(op["path"])
        mf.replace_file(path, Path(step.src).read_bytes(), mf.mode_of(Path(step.src)), temp(path))
    elif kind == "copy":
        _copy(Path(op["from"]), Path(op["to"]), op.get("private", False), temp(op["to"]))
    elif kind in ("block", "key"):
        path = Path(op["path"])
        if op["copy"]:
            _copy(path, Path(op["copy"]), False, temp(op["copy"]))
        mf.replace_file(path, step.content.encode("utf-8"), mf.mode_of(path), temp(path))
    elif kind == "link":
        os.symlink(op["target"], op["path"])
    elif kind == "rmdir":
        os.rmdir(op["path"])


def run(plan, out, last=None, update=None) -> None:
    """Apply the plan. last, when given, is the final step before publication (an update's fast-forward);
    update records the clone's old and new SHAs in the journal, so a rollback can name them."""
    h = plan.home
    steps, pre = plan.steps, plan.pre
    tmps = [h.engine / TXN / f"{i}.tmp" for i in range(len(steps))]
    planned = _planned([s.op for s in steps], plan.previous)
    token = plan.data["token"]
    for step, tmp in zip(steps[:pre], tmps):
        _do(step, tmp, planned, token)
    journal = dict(plan.data, state="installing", previous=plan.previous, steps=[s.op for s in steps], pre=pre)
    if plan.off:
        journal["off_at_start"] = plan.off
    if update:
        journal["update"] = update
    mf.save(h, journal)
    moved = wrote = False
    try:
        clear_temps(Fs(False, out), _paths(journal["steps"]), token)
        for step, tmp in zip(steps[pre:], tmps[pre:]):
            _do(step, tmp, planned, token)
            if step.op["op"] == "move" and not moved:
                moved = True
                _fault("after-backup")
            if step.op["op"] == "write" and not wrote:
                wrote = True
                _fault("after-write")
        _fault("before-publication")
        if last:
            _fault("fast-forward")
            last()
            _fault("after-fast-forward")
        mf.save(h, dict(plan.data, installed_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
    except BaseException:
        out("Install failed; rolling back:")
        rollback(h, journal, Fs(False, out))
        raise
    _fault("after-publication")
    tidy(h)


def tidy(h) -> None:
    """Remove what a committed install moved aside, if the process stopped before removing it.
    An install still in progress keeps it: its rollback restores from there. Without a Manifest the folder is not
    Mifal's to remove."""
    loaded = mf.load(h)
    if loaded is None or loaded[0].get("state") == "installing":
        return
    _remove_txn(h)
    clear_save_temp(h, Fs(False, print))


def _remove_txn(h) -> None:
    txn = h.engine / TXN
    if txn.is_dir() and not txn.is_symlink():
        shutil.rmtree(txn)


def clear_save_temp(h, fs: Fs, line=None) -> None:
    tmp = mf.save_temp(h)
    if fs.exists(tmp) and tmp.is_file() and not tmp.is_symlink():
        fs.remove(tmp, line)


class Disks(NamedTuple):
    """The recorded folders on another disk as one run found them, before it changed anything."""
    off: dict    # Those not where the disk was: on the engine's filesystem, or their mount point is none any more.
    gone: list   # Those of off with nothing recorded under their mount point as recorded: the disk is missing.
    said: set    # The lines say_left has printed.


def find_disks(h, data: dict) -> Disks:
    """A disk copied onto the home's own is there: something recorded under its mount point is as recorded. Judged by
    mount point, so that a folder in which the person changed or deleted a file, or that an upgrade emptied, counts
    with the rest of its disk. That guess decides only about Mifal's own files (see check_filesystems)."""
    previous = json.loads(data.get("previous") or "{}")
    # A released version recorded no disks, so an interrupted install over one knows of them only in its own journal.
    elsewhere = {Path(f): m for f, m in {**data.get("elsewhere", {}), **previous.get("elsewhere", {})}.items()}
    engine = mf.device(h.engine)
    off = {f: m for f, m in elsewhere.items() if mf.device(f) == engine or not os.path.ismount(m)}
    found = {m for f, m in elsewhere.items()
             if any(f in Path(e["path"]).parents and _present(e) for e in _recorded(data))}
    return Disks(off, [f for f, m in off.items() if m not in found], set())


def _entries(data: dict) -> list:
    """The entries data records, and, of an interrupted install, those from before it."""
    return data["entries"] + json.loads(data.get("previous") or "{}").get("entries", [])


def _recorded(data: dict) -> list:
    """Every file, link and block the data records, and, of an interrupted install, the rules files as before it."""
    before = [{"kind": "file", "path": op["path"], "sha256": op["before"]} for op in data.get("steps", [])
              if op["op"] in ("block", "key") and op["before"]]
    return [e for e in _entries(data) + before if e["kind"] in ("file", "symlink", "block", "key")]


def _present(entry: dict) -> bool:
    path = Path(entry["path"])
    try:
        if entry["kind"] == "block":
            return any(harness.digest(b) == entry["sha256"] for b in harness.BLOCK.findall(mf.read_rules(path)))
        if entry["kind"] == "key":
            return cc.split(cc.read(path), entry["sha256"]) is not None
        return state(path) == mf.expected(entry)
    except (OSError, UnicodeDecodeError, cc.Invalid):
        return False


def within(path: Path, folders: list) -> bool:
    return any(path == f or f in path.parents for f in folders)


def _word(h, path: Path) -> str:
    """path as printed in a command, quoted for a shell when it needs it, with ~ left for the shell to expand."""
    shown = h.show(path)
    return "~/" + shlex.quote(shown[2:]) if shown.startswith("~/") else shlex.quote(shown)


def check_filesystems(h, data: dict, disks: Disks, moves, disk_gone: bool = False, taken=()) -> list:
    """Stop, before anything is written, when a disk the install used is not there, or when putting back a file of
    the person's, (its place, where it is saved) in moves, would put it where its disk is not or take it to another
    filesystem. With disk_gone the folders of a missing disk do not stop the run; they are returned, to be left as
    they are. taken: the saved places of files an interrupted run took from a folder that was off its disk already,
    which go back where they came from."""
    gone = disks.gone
    if gone and not disk_gone:
        raise SystemExit(f"mifal: {h.show(gone[0])} was on another filesystem than {h.show(h.engine)} when Mifal "
                         "installed, and is not there now; a disk may not be mounted. Nothing was changed. Mount it, "
                         "then run again. If that disk is gone for good, run "
                         f"`{mf.uninstaller_for(data, ' --disk-gone')}`: it leaves what was on it, names each path, "
                         "and removes the rest.")
    moves = [(path, saved) for path, saved in dict.fromkeys(moves)
             if not within(path, gone) and os.path.lexists(saved)]
    # Whether a disk counts as there is a guess, and no file of the person's follows a guess: it would be hidden once
    # the disk came back.
    held = [(path, saved) for path, saved in moves if within(path, list(disks.off)) and saved not in taken]
    if held:
        mounts = sorted({mount for folder, mount in disks.off.items() for path, _ in held if within(path, [folder])})
        ways = "".join(
            "\n  " + (f"move aside {_word(h, path)}, then " if os.path.lexists(path) else "")
            + f"move {_word(h, saved)} to {_word(h, path)}" for path, saved in held)
        raise SystemExit(f"mifal: a disk may not be mounted at {', '.join(h.show(m) for m in mounts)}, and Mifal does "
                         "not put your saved files back where their disk is not. Nothing was changed. Mount it, then "
                         f"run again. If you copied the disk here, do this yourself, then run again:{ways}")
    for path, saved in moves:
        if mf.device(path.parent) != mf.device(saved.parent):
            raise SystemExit(f"mifal: {h.show(path)} is on another filesystem than your saved {h.show(saved)}, and "
                             "Mifal does not move your files between filesystems. Nothing was changed. Move the saved "
                             "one back yourself, then run again.")
    return gone


def say_left(h, data: dict, disks: Disks, paths, fs: Fs) -> None:
    """Name what the run leaves behind: each path on a missing disk, each recorded one that is not found where a disk
    was, and each disk that counts as there while it is not mounted as it was, since it may still hold them."""
    off, gone = list(disks.off), disks.gone
    lines = [f"left {h.show(p)}: its disk is missing" for p in sorted({p for p in paths if within(p, gone)})]
    lines += [f"left {h.show(p)}: not there; if the disk it was installed on is elsewhere, it stays on it"
              for p in sorted({Path(e["path"]) for e in _recorded(data)})
              if not within(p, gone) and within(p, off) and not os.path.lexists(p)]
    lines += [f"note the disk that was at {h.show(mount)} is not mounted there; if its disk comes back, Mifal's files "
              "are still on it" for mount in sorted({m for f, m in disks.off.items() if f not in gone})]
    for line in lines:
        if line not in disks.said:
            disks.said.add(line)
            fs.out(line)


def use_token(h, data: dict, fs: Fs) -> None:
    """Give fs the token temporary names come from, recording one first when a released version's Manifest has none."""
    if not data.get("token"):
        data["token"] = mf.new_token()
        if not fs.dry_run:
            mf.save(h, data)
    fs.token = data["token"]


def update_note(journal: dict):
    """What an interrupted update left in the clone, or None."""
    u = journal.get("update")
    if not u:
        return None
    return (f"The interrupted update had moved the clone {u['clone']} from {u['from'][:12]} to {u['to'][:12]}; "
            f"the install is back at {u['from'][:12]}. To install {u['to'][:12]}, run "
            f"`{mf.installer_for(dict(journal, source={'path': u['clone']}))}`, "
            "or run mifal update again.")


def rollback(h, journal: dict, fs: Fs, disk_gone: bool = False, disks: Disks | None = None,
             then_uninstall: bool = False) -> None:
    """then_uninstall: the run goes on to uninstall, so what that would put back is checked before anything here."""
    try:
        _rollback(h, journal, fs, disk_gone, disks or find_disks(h, journal), then_uninstall)
    except OSError as e:
        raise SystemExit(f"mifal: the rollback stopped: {e}. Nothing it still needs was deleted; its copies are in "
                         f"{h.show(h.engine / TXN)}. Fix the cause, then run mifal again to finish.")


def _rollback(h, journal: dict, fs: Fs, disk_gone: bool, disks: Disks, then_uninstall: bool) -> None:
    steps, pre = journal["steps"], journal["pre"]
    planned = _planned(steps, journal["previous"])
    # A stash holds Mifal's own file, unless a released version moved one the person had edited.
    moves = [(Path(op["from"]), Path(op["to"])) for op in steps
             if op["op"] == "move" and (op["why"] != "stash" or not _spare(Path(op["to"]), planned.get(op["from"])))]
    was_off = [Path(f) for f in journal.get("off_at_start", [])]
    taken = {Path(op["to"]) for op in steps if op["op"] == "move" and within(Path(op["from"]), was_off)}
    if then_uninstall:
        moves += [(Path(e["path"]), Path(e["backup"])) for e in _entries(journal) if e["kind"] == "backup"]
    gone = check_filesystems(h, journal, disks, moves, disk_gone, taken)
    use_token(h, journal, fs)
    clear_save_temp(h, fs)
    through = mf.linked_skill_folders(journal)
    displaced = [(Path(op["from"]), Path(op["to"])) for op in steps if op["op"] == "move"]
    say_left(h, journal, disks, [Path(op[k]) for op in steps for k in ("path", "from") if k in op], fs)
    clear_temps(fs, [p for p in _paths(steps) if not within(p, gone)], fs.token)
    for op in reversed(steps[pre:]):
        # A copy only ever removes or saves what is on the engine's side, so it is undone whatever is missing.
        if op["op"] != "copy" and any(within(Path(op[k]), gone) for k in ("path", "from", "to") if k in op):
            continue
        # Matching bytes or link targets do not prove a write ran before its planned displacement.
        if op["op"] in ("write", "link", "mkdir"):
            path = Path(op["path"])
            if any((path == original or original in path.parents) and not fs.exists(saved)
                   for original, saved in displaced):
                if fs.exists(path):
                    fs.out(f"kept {h.show(path)}: its planned displacement has no backup; it may not have run")
                continue
        _undo(h, op, planned, fs, through)
    _save_unrestored(h, steps, planned, fs)
    # The journal folder goes while the Manifest still says "installing", so a run stopped here is taken up again.
    if not fs.dry_run:
        _remove_txn(h)
    if journal["previous"] is None:
        fs.remove(h.manifest, f"remove {h.show(h.manifest)}")
    else:
        fs.out(f"restore {h.show(h.manifest)}")
        if not fs.dry_run:
            mf.save_text(h, journal["previous"])
    for op in reversed(steps[:pre]):
        _undo(h, op, planned, fs, through)


def _spare(held: Path, planned: tuple | None) -> bool:
    """Whether a stash is what Mifal moved aside and nothing of anyone's: as planned, and if a folder, empty."""
    return state(held) == planned and not mf.holds_something(held)


def _save_unrestored(h, steps: list, planned: dict, fs: Fs) -> None:
    """What the journal folder still holds that is nowhere else is saved before the folder goes: the copy of a rules
    file or config.toml that was not restored over a later change, and an installed file moved aside that is not as
    installed (a released version moved it without looking)."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for op in steps:
        if op["op"] == "move" and op["why"] == "stash":
            held, path = Path(op["to"]), Path(op["from"])
            spare = fs.state(held) == planned.get(op["from"]) and (fs.state(held) != ("dir",) or fs.empty(held))
        elif op["op"] in ("block", "key") and op["copy"]:
            held, path = Path(op["copy"]), Path(op["path"])
            spare = fs.state(path) in (planned[op["path"]], fs.state(held))
        else:
            continue
        if fs.exists(held) and not spare:
            save_aside(h, held, path, stamp, fs)


def save_aside(h, held: Path, path: Path, stamp: str, fs: Fs) -> Path:
    """Keep held, a copy of path as it was, under the folder of the person's saved files."""
    saved = h.under(h.saved / stamp, path)
    while fs.exists(saved):
        saved = saved.with_name(saved.name + ".1")
    fs.save(held, saved, f"save {h.show(path)} as it was -> {h.show(saved)}")
    return saved


def _undo(h, op: dict, planned: dict, fs: Fs, through=()) -> None:
    kind = op["op"]
    if kind == "check":
        return
    touched = [Path(op[k]) for k in ("path", "from", "to") if k in op]
    link = next((d for d in (mf.diverted(t, through) for t in touched) if d), None)
    if link:
        fs.out(f"kept {h.show(touched[0])}: {h.show(link)} is a link now, changed after the interrupted install")
        return
    if kind == "move":
        src, dst = Path(op["from"]), Path(op["to"])
        if not fs.exists(dst):
            return
        if fs.exists(src):
            # A move to the journal folder stopped after its copy left Mifal's own file at both: the folder goes.
            if op["why"] != "stash" or fs.state(src) != fs.state(dst):
                fs.out(f"kept {h.show(dst)}: {h.show(src)} exists again")
        else:
            for parent in reversed([p for p in src.parents if not fs.exists(p)]):
                fs.mkdir(parent, f"create {h.show(parent)}")
            fs.move(dst, src, f"restore {h.show(src)}", op["why"] == "stash")
        return
    if kind == "copy":
        src, dst = Path(op["from"]), Path(op["to"])
        if not fs.exists(dst):
            return
        # A save copy with no block step after it is compared with its source, which was never changed.
        want = planned.get(op["from"]) or fs.state(src)
        unchanged = fs.state(src) == want
        if unchanged and (fs.state(dst) == want or _partial(dst, src)):
            fs.remove(dst)
        elif h.saved in dst.parents:
            why = (f"{h.show(src)} as it was before the install" if fs.state(dst) == want
                   else "changed after the interrupted install")
            fs.out(f"kept {h.show(dst)}: {why}")
        else:
            save_aside(h, dst, src, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"), fs)
        return
    path = Path(op["path"])
    if kind in ("block", "key"):
        _undo_block(h, op, path, fs)
        return
    if kind == "rmdir":
        if not fs.exists(path):
            fs.mkdir(path, f"restore {h.show(path)}")
        return
    if kind == "mkdir":
        if fs.state(path) == ("dir",) and fs.empty(path):
            fs.remove(path, f"remove {h.show(path)}")
        return
    if not fs.exists(path):
        return
    want = ("file", op["sha256"]) if kind == "write" else ("link", op["target"])
    if fs.state(path) == want:
        fs.remove(path, f"remove {h.show(path)}")
    else:
        fs.out(f"kept {h.show(path)}: changed after the interrupted install")


def _paths(steps: list) -> list:
    return [Path(op[k]) for op in steps for k in ("path", "from", "to", "copy") if op.get(k)]


def clear_temps(fs: Fs, paths: list, token: str) -> None:
    """Remove what a stopped run left beside paths under this install's own temporary names: a file, or the empty
    folder a move was making. No other name is touched, whatever it looks like."""
    for path in paths:
        tmp = mf.temp_for(path, token)
        if (fs.exists(tmp) and not tmp.is_symlink()
                and (tmp.is_file() or tmp.is_dir() and not mf.holds_something(tmp))):
            fs.remove(tmp)


def _partial(copy: Path, src: Path) -> bool:
    """Whether copy is the start of src and nothing else: what a released version leaves when it is killed while
    writing a copy in place."""
    return state(copy)[0] == state(src)[0] == "file" and src.read_bytes().startswith(copy.read_bytes())


def _undo_block(h, op: dict, path: Path, fs: Fs) -> None:
    copy = Path(op["copy"]) if op["copy"] else None
    before = ("file", op["before"]) if op["before"] else MISSING
    now = fs.state(path)
    # A file that is gone is restored too: a released rollback stopped part-way leaves it so, and the journal cannot
    # tell that from the person deleting it.
    gone = now == MISSING and fs.exists(path.parent)
    if copy and fs.state(copy) == before and (now == ("file", op["sha256"]) or gone):
        try:
            fs.restore(copy, path, f"restore {h.show(path)}" + (" (it was missing)" if gone else ""), h.engine / TXN)
        except OSError as e:
            raise SystemExit(f"mifal: could not restore {h.show(path)} ({e}). Your copy is {h.show(copy)}; nothing "
                             "it holds was deleted. Fix the cause, then run mifal again to finish.")
    elif now == ("file", op["sha256"]):
        if op["before"] is None:
            fs.remove(path, f"remove {h.show(path)}")
        else:
            fs.out(f"kept {h.show(path)}: its saved copy is missing")
    elif now not in (MISSING, before):
        fs.out(f"kept {h.show(path)}: changed after the interrupted install")
