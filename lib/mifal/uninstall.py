"""Remove unchanged recorded entries, keeping changed paths and entries under a missing saved copy."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from . import codex_config as cc
from . import harness
from .herdr import removal_hint
from .install import is_cache, moved_folders
from .journal import (Disks, Fs, check_filesystems, clear_save_temp, clear_temps, find_disks, say_left, save_aside,
                      use_token, within)
from .manifest import (Home, diverted, expected, finish_uninstall, linked_skill_folders, read_rules, save, save_temp,
                       temp_for, write_text)


def _depth_first(entries):
    return sorted(entries, key=lambda e: (-len(Path(e["path"]).parts), e["path"]))


def how_to_finish(h: Home, data: dict, disk_gone: bool) -> str:
    """What to do about an uninstall that stopped."""
    if not h.manifest.exists():
        return "There may be only empty folders and caches of Mifal's left."
    return f"Run `{finish_uninstall(data, ' --disk-gone' if disk_gone else '')}` to finish it."


def uninstall(h: Home, data: dict, fs: Fs, disk_gone: bool = False, disks: Disks | None = None) -> int:
    try:
        return _uninstall(h, data, fs, disk_gone, disks or find_disks(h, data))
    except OSError as e:
        raise SystemExit(f"mifal: uninstall stopped: {e}. Nothing it still needs was deleted; what it had not "
                         f"restored is under {h.show(h.engine / 'backup')}. Fix the cause. "
                         f"{how_to_finish(h, data, disk_gone)}")


def _uninstall(h: Home, data: dict, fs: Fs, disk_gone: bool, disks: Disks) -> int:
    moved = moved_folders(h, data.get("folders", {}), disks.gone if disk_gone else [])
    if moved:
        for line in moved:
            fs.out(line)
        fs.out("Nothing was removed. Put those folders back where they were, then run uninstall again.")
        return 1
    gone = check_filesystems(h, data, disks, [(Path(e["path"]), Path(e["backup"])) for e in data["entries"]
                                       if e["kind"] == "backup"], disk_gone)
    use_token(h, data, fs)
    # Until the Manifest is gone, every other command sends the person back here.
    if not fs.dry_run:
        data["uninstalling"] = True
        save(h, data)
    on_gone = [e for e in data["entries"] if within(Path(e["path"]), gone)]
    say_left(h, data, disks, [Path(e["path"]) for e in on_gone], fs)
    # A backup of what was there must not stay in Mifal's folder, which outlives no Manifest.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for e in on_gone:
        held = e["backup"] if e["kind"] in ("backup", "key") else None
        if held and fs.exists(Path(held)):
            save_aside(h, Path(held), Path(e["path"]), stamp, fs)
    present = [e for e in data["entries"] if e not in on_gone]
    clear_temps(fs, [Path(e["path"]) for e in present], fs.token)
    kept = []
    links = {}
    entries = []
    through = linked_skill_folders(data)
    for e in present:
        link = diverted(e["path"], through) or (diverted(e["backup"], through) if e["kind"] == "backup" else None)
        if link:
            links.setdefault(link, h.show(e["path"]))
        else:
            entries.append(e)
    for link in sorted(links):
        kept.append(f"kept {h.show(link)}: it is a link now, so Mifal leaves it and what it leads to alone")

    backups = [(Path(e["path"]), Path(e["backup"])) for e in entries if e["kind"] == "backup"]

    def under(path, original):
        physical = Path(os.path.realpath(path.parent)) / path.name
        base = Path(os.path.realpath(original.parent)) / original.name
        return path == original or original in path.parents or physical == base or base in physical.parents

    def restored(path):
        return any(under(path, original) and not fs.exists(saved)
                   for original, saved in backups)

    active = []
    for e in entries:
        path = Path(e["path"])
        if e["kind"] not in ("backup", "saved") and restored(path):
            continue
        else:
            active.append(e)
    entries = active

    for e in entries:
        if e["kind"] == "block":
            _remove_block(h, e, fs, kept)
        elif e["kind"] == "key":
            _remove_key(h, e, fs, kept)

    for e in entries:
        if e["kind"] not in ("file", "symlink"):
            continue
        path = Path(e["path"])
        now = fs.state(path)
        if now == expected(e):
            fs.remove(path, f"remove {h.show(path)}")
        elif fs.exists(path):
            kept.append(f"kept {h.show(path)}: changed since install")

    dirs = [Path(e["path"]) for e in _depth_first(entries) if e["kind"] == "dir"]
    # Skip folders already returned on a retry, then check again after this run returns backups.
    _remove_empty(h, [path for path in dirs if not restored(path)], fs)

    for e in entries:
        if e["kind"] == "backup":
            original, saved = Path(e["path"]), Path(e["backup"])
            if not fs.exists(saved):
                if fs.exists(original):
                    kept.append(f"kept {h.show(original)}: its saved copy is missing; leaving the existing path alone")
                else:
                    kept.append(f"missing backup {h.show(saved)} for {h.show(original)}")
            elif fs.exists(original):
                kept.append(f"kept backup {h.show(saved)}: {h.show(original)} exists again")
            else:
                for parent in reversed([p for p in original.parents if not fs.exists(p)]):
                    fs.mkdir(parent, f"create {h.show(parent)}")
                fs.move(saved, original, f"restore {h.show(original)} <- {h.show(saved)}")
        elif e["kind"] == "saved" and fs.exists(Path(e["path"])):
            kept.append(f"kept {h.show(e['path'])}: your edited copy of {h.show(e['original'])}")

    # Without this the engine folder would outlive the uninstall, holding what a run killed mid-save left.
    clear_save_temp(h, fs, f"remove {h.show(save_temp(h))}")
    fs.remove(h.manifest, f"remove {h.show(h.manifest)}")
    _remove_empty(h, [path for path in dirs if not restored(path)], fs)
    for line in kept:
        fs.out(line)
    hint = removal_hint(data.get("dependencies", {}).get("herdr"), h.show)
    if hint:
        fs.out(hint)
    return 0


def _remove_empty(h, dirs, fs):
    for path in dirs:
        # A mount point cannot be removed while its disk is mounted.
        if fs.state(path) == ("dir",) and not os.path.ismount(path):
            _remove_caches(h, path, fs)
            if fs.empty(path):
                fs.remove(path, f"remove {h.show(path)}")


def _remove_caches(h, folder, fs):
    """Remove the caches in folder when they are all it holds, so the folder can go; beside anything else they stay."""
    found = []
    for child in sorted(folder.iterdir()):
        if not fs.exists(child):
            continue
        if child.name == "__pycache__" and child.is_dir() and not child.is_symlink():
            inside = [f for f in sorted(child.iterdir()) if fs.exists(f)]
            if not all(map(is_cache, inside)):
                return
            found += [*inside, child]
        elif is_cache(child):
            found.append(child)
        else:
            return
    for path in found:
        fs.remove(path, f"remove {h.show(path)}")


def _remove_key(h, e, fs, kept):
    """Remove Mifal's developer_instructions block from a Codex config.toml when it is exactly as installed, keeping
    every other byte, and its backup with it; an edited block stays, and so does the backup."""
    path, backup = Path(e["path"]), Path(e["backup"]) if e["backup"] else None
    where = f"the Mifal {cc.KEY} key in {h.show(path)}"
    held = bool(backup) and fs.exists(backup)
    if not fs.exists(path):
        if held:
            saved = _save_backup(h, path, backup, fs)
            kept.append(f"kept {h.show(saved)}: {h.show(path)} is gone, and this is your copy from before install")
        return
    try:
        found = cc.split(cc.read(fs.source_of(path)), e["sha256"]) if fs.state(path)[0] == "file" else None
    except (cc.Invalid, OSError):
        found = None
    if found is None:
        text = _unmarked(path, fs)
        if text is None:
            yours = ""
            if held:
                yours = f"; your copy from before install is {h.show(_save_backup(h, path, backup, fs))}"
            kept.append(f"kept {where}: changed since install{yours}")
        else:
            # The block is gone already, as after an uninstall stopped here.
            _drop_backup(h, e, path, backup, text, fs)
        return
    if found[1] == "" and e["created"]:
        fs.remove(path, f"remove {h.show(path)}")
    else:
        fs.out(f"remove {where.replace(' in ', ' from ', 1)}")
        if not fs.dry_run:
            write_text(path, found[1], temp_for(path, fs.token))
    _drop_backup(h, e, path, backup, found[1], fs)


def _save_backup(h, path, backup, fs):
    """Keep the person's copy from before install among their saved files, out of Mifal's own folder."""
    return save_aside(h, backup, path, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"), fs)


def _unmarked(path, fs):
    """The text of a config.toml with no Mifal marker in it, else None."""
    try:
        text = cc.read(fs.source_of(path)) if fs.state(path)[0] == "file" else None
    except (cc.Invalid, OSError):
        return None
    return None if text is None or cc.MARKER.search(text) else text


def _drop_backup(h, e, path, backup, text, fs):
    """Remove the unchanged backup once path holds the same again, Mifal's own block aside. While it holds something
    path does not, it is kept among the person's saved files, out of Mifal's own folder."""
    if not backup or fs.state(backup) != ("file", e["backup_sha256"]):
        return
    if _without_block(fs.source_of(backup).read_bytes().decode("utf-8")) == text:
        fs.remove(backup, f"remove {h.show(backup)}")
    else:
        _save_backup(h, path, backup, fs)


def _without_block(text):
    marks = list(cc.MARKER.finditer(text))
    if [m.group(1) for m in marks] != ["begin", "end"]:
        return text
    end = text.find("\n", marks[1].start())
    return text[:marks[0].start()] + text[len(text) if end < 0 else end + 1:]


def _remove_block(h, e, fs, kept):
    path = Path(e["path"])
    if not fs.exists(path):
        return
    if fs.state(path)[0] != "file":
        kept.append(f"kept the Mifal block in {h.show(path)}: it is not a plain file now, so Mifal leaves it alone; "
                    "remove the block between the mifal:begin and mifal:end lines yourself")
        return
    try:
        text = read_rules(fs.source_of(path))
    except UnicodeDecodeError:
        kept.append(f"kept the Mifal block in {h.show(path)}: it is not UTF-8, so Mifal leaves it alone; remove the "
                    "block between the mifal:begin and mifal:end lines yourself")
        return
    found = harness.BLOCK.findall(text)
    mine = [b for b in found if harness.digest(b) == e["sha256"]]
    if not mine:
        if found:
            kept.append(f"kept the Mifal block in {h.show(path)}: changed since install")
        return
    at = text.index(mine[0])
    sep = e["sep"]
    # A single newline that no blank line precedes is the one ending the person's own line, not Mifal's.
    ours = sep and text[:at].endswith(sep) and (sep != "\n" or text[:at - 1].endswith("\n"))
    start = at - len(sep) if ours else at
    before, after = text[:start], text[at + len(mine[0]):]
    # The person's first line below the block stays a line of its own.
    rest = before + ("\n" if before and after and not before.endswith("\n") else "") + after
    if harness.BLOCK.search(rest):
        kept.append(f"kept a Mifal block in {h.show(path)}: Mifal removes only the one this install recorded; delete "
                    "the lines from mifal:begin to mifal:end yourself")
    if rest == "" and e["created"]:
        fs.remove(path, f"remove {h.show(path)}")
    else:
        fs.out(f"remove the Mifal block from {h.show(path)}")
        if not fs.dry_run:
            write_text(path, rest, temp_for(path, fs.token))
