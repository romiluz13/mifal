"""The Manifest: every path an install owns, by realpath, and the journal of an install in progress."""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import uuid
from pathlib import Path

FORMAT = 1
ENGINE = Path(".agents/mifal")
POOL = Path(".agents/skills")
BIN = Path(".local/bin")
SAVED = Path(".agents/mifal-saved")
MISSING = ("missing",)
REPO_URL = "https://github.com/romiluz13/mifal.git"


def manual_commands(url=None, args: str = "") -> list:
    """The two commands that clone Mifal again and install, for a person whose clone is gone."""
    return [f"git clone {shlex.quote(url or REPO_URL)} mifal", "cd mifal && ./install.sh" + args]


def installer(clone, args: str = "", url=None) -> str:
    """The command that runs the installer, as every message prints it: the clone's own path, so it works from any
    folder, or the commands that clone it again when that file is gone. args starts with a space."""
    script = Path(clone) / "install.sh" if clone else None
    if script and script.is_file():
        return shlex.quote(str(script)) + args
    return " && ".join(manual_commands(url, args))


def installer_for(data: dict, args: str = "", extra=()) -> str:
    """The installer command for the install data records, with the flag its folders, or those in extra that the
    command names, need."""
    source = data.get("source") or {}
    home = data.get("home")
    folders = [f["real"] for f in (data.get("folders") or {}).values()]
    folders += [os.path.realpath(p) for p in [*linked_skill_folders(data), *extra]]
    if home and any(not (f + os.sep).startswith(home + os.sep) for f in folders):
        args += " --allow-root-outside-home"
    return installer(source.get("path"), args, source.get("url"))


def _recorded_mifal(data: dict):
    """The recorded clone's mifal, quoted for a command line, or None when it is gone."""
    clone = (data.get("source") or {}).get("path")
    script = Path(clone) / "bin" / "mifal" if clone else None
    return shlex.quote(str(script)) if script and script.is_file() else None


def uninstaller_for(data: dict, args: str = "") -> str:
    return (_recorded_mifal(data) or "mifal") + " uninstall" + args


def finish_uninstall(data: dict, args: str = "") -> str:
    """The command that finishes a stopped uninstall. The installed mifal may be half removed, so it is the recorded
    clone's, or a new clone's when that is gone."""
    mifal = _recorded_mifal(data)
    if mifal is None:
        mifal = f"{manual_commands((data.get('source') or {}).get('url'))[0]} && mifal/bin/mifal"
    return f"{mifal} uninstall{args}"


class Home:
    """HOME, and the realpaths of the folders Mifal writes into."""

    def __init__(self, home):
        self.home = Path(home)
        self.real = Path(os.path.realpath(self.home))
        self.engine = self.resolve(ENGINE)
        self.pool = self.resolve(POOL)
        self.bin = self.resolve(BIN)
        self.saved = self.resolve(SAVED)
        self.manifest = self.engine / "install-manifest.json"
        self.link = self.bin / "mifal"

    def resolve(self, rel: Path) -> Path:
        return Path(os.path.realpath(self.home / rel))

    def linked(self):
        """(folder, realpath) for each folder Mifal writes into that a symlink leads somewhere else."""
        for rel in (ENGINE, POOL, BIN):
            real = self.resolve(rel)
            if real != self.real / rel:
                yield self.home / rel, real

    def show(self, path) -> str:
        path = Path(path)
        for base in (self.real, self.home):
            try:
                return "~/" + str(path.relative_to(base))
            except ValueError:
                pass
        return str(path)

    def under(self, base: Path, path: Path) -> Path:
        """Where path goes when moved into base, keeping its place relative to HOME."""
        try:
            return base / path.relative_to(self.real)
        except ValueError:
            return base / path.relative_to(path.anchor)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def state(path: Path) -> tuple:
    """What is at path, without following a symlink there."""
    path = Path(path)
    if path.is_symlink():
        return ("link", os.readlink(path))
    if path.is_dir():
        return ("dir",)
    if path.is_file():
        return ("file", sha256_file(path))
    return ("other",) if os.path.lexists(path) else MISSING


def diverted(path: Path, through=()):
    """The nearest folder above path that is now a symlink, or None. Manifest paths are realpaths, so a link above
    one means the user replaced that folder since install, and what it leads to is not Mifal's. A folder named in
    through is a link of the user's that Mifal wrote into, so it is not a replacement."""
    for parent in Path(path).parents:
        if parent.is_symlink() and parent not in through:
            return parent
    return None


def homes(data: dict):
    """(harness, record) for every Home the Manifest records."""
    for name, records in (data.get("harnesses") or {}).items():
        for rec in records:
            yield name, rec


def linked_skill_folders(data: dict) -> set:
    """The wired agents' skills folders that are links and were never Mifal's own folders: the person's link, which
    Mifal wrote its skill links through. A recorded dir entry is a folder Mifal made, so it never counts."""
    made = {Path(e["path"]) for e in data.get("entries", []) if e["kind"] == "dir"}
    found = {Path(r["root"]) / "skills" for _, r in homes(data) if r.get("status") == "wired"}
    return {f for f in found if os.path.islink(f) and f not in made}


def device(path: Path) -> int:
    """The filesystem path is on, or would be made on."""
    while not os.path.exists(path):
        path = path.parent
    return os.stat(path).st_dev


def mount_of(path: Path) -> str:
    """The mount point path is under, or would be made under."""
    while not os.path.ismount(path):
        path = path.parent
    return str(path)


def holds_something(path: Path) -> bool:
    """Whether path is a folder with anything in it, which cannot move to another filesystem in one step."""
    return path.is_dir() and not path.is_symlink() and any(path.iterdir())


TEMP_SUFFIX = ".mifal-tmp"


def temp_prefix(path: Path) -> str:
    return f".{path.name}."


def is_temp_of(name: str, path: Path) -> bool:
    """Whether name has the shape of a temporary file for path. A shape proves nothing about whose the file is, so
    nothing is deleted because of it."""
    head = temp_prefix(path)
    return name.startswith(head) and name.endswith(TEMP_SUFFIX) and len(name) > len(head) + len(TEMP_SUFFIX)


def new_token() -> str:
    return uuid.uuid4().hex[:12]


def temp_for(path: Path, token: str, own: Path | None = None) -> Path:
    """The temporary name to write path through: own, in a folder Mifal made, when it can be renamed onto path, else
    the name beside path that token, recorded in the Manifest before any such file is made, gives exactly."""
    if own is not None and device(own.parent) == device(path.parent):
        return own
    return path.with_name(f"{temp_prefix(path)}{token}{TEMP_SUFFIX}")


def replace_file(path: Path, data: bytes, mode: int, tmp: Path) -> None:
    """Put data at path through tmp, which this call creates, never one that already exists and never through a
    link, then rename it over path."""
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchmod(f.fileno(), mode)
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        raise


def mode_of(path: Path, default: int = 0o644) -> int:
    return os.stat(path).st_mode & 0o7777 if path.is_file() and not path.is_symlink() else default


def read_rules(path: Path) -> str:
    """A rules file's text exactly as stored, line endings included."""
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def expected(entry: dict) -> tuple:
    if entry["kind"] == "file":
        return ("file", entry["sha256"])
    if entry["kind"] == "symlink":
        return ("link", entry["target"])
    return ("dir",)


def load(h: Home):
    """(data, raw text) of the Manifest, or None when there is none."""
    if not h.manifest.exists():
        return None
    raw = h.manifest.read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise _unreadable(h, "it is not a JSON object")
    if data.get("format") != FORMAT:
        raise SystemExit(f"mifal: {h.show(h.manifest)} has format {data.get('format')!r}; this mifal reads format {FORMAT}")
    recorded = data.get("home")
    if not isinstance(recorded, str):
        raise SystemExit(f'mifal: the Manifest at {h.show(h.manifest)} has no usable "home" field. Nothing was changed.')
    if not same_home(recorded, h):
        raise SystemExit(
            f"mifal: {h.show(h.manifest)} belongs to the Mifal install for {recorded}, not this home ({h.real}). "
            f"Nothing was changed.\n{_link_advice(h)}"
        )
    return migrate(h, data), raw


def _unreadable(h: Home, why: str) -> SystemExit:
    return SystemExit(f"mifal: the Manifest at {h.show(h.manifest)} cannot be read: {why}. Nothing was changed.")


def migrate(h: Home, data: dict) -> dict:
    """data with a list of Homes per Harness and a folder record per Home. Mifal 0.2.x kept one record and one folder
    record per Harness; each is read as a one-Home list, and the next install or update writes it back that way."""
    harnesses, folders = data.get("harnesses"), data.get("folders")
    if harnesses is not None and not isinstance(harnesses, dict):
        raise _unreadable(h, "its harness records are not a mapping")
    for name, records in (harnesses or {}).items():
        records = [records] if isinstance(records, dict) else records
        if not isinstance(records, list) or not all(
                isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ("root", "rules", "status")) for r in records):
            raise _unreadable(h, f"harness {name} has no usable home record")
        harnesses[name] = records
    if folders is not None and not (isinstance(folders, dict) and all(
            isinstance(f, dict) and isinstance(f.get("path"), str) and isinstance(f.get("real"), str) for f in folders.values())):
        raise _unreadable(h, "its folder records are not usable")
    for key in [k for k in folders or {} if k.startswith("harness:") and k.count(":") == 1]:
        record = folders.pop(key)
        folders[f"{key}:{record['path']}"] = record
    return data


def same_home(recorded: str, h: Home) -> bool:
    real = os.path.realpath(recorded)
    if real == str(h.real):
        return True
    try:
        return os.path.samefile(real, h.real)
    except OSError:
        return False


def _link_advice(h: Home) -> str:
    """Name the symlink that leads this home's engine folder elsewhere, deepest first."""
    path = h.home / ENGINE
    while True:
        if os.path.islink(path):
            shown = "~" if path == h.home else f"~/{path.relative_to(h.home)}"
            return f"Remove the link {shown} if it should not lead there."
        if path == h.home or h.home not in path.parents:
            break
        path = path.parent
    return (
        "If this home folder was renamed or moved, that install's recorded paths no longer match, "
        "and Mifal will not act on them."
    )


def save(h: Home, data: dict) -> None:
    save_text(h, json.dumps(data, indent=2, sort_keys=True) + "\n")


def save_temp(h: Home) -> Path:
    """The one temporary name the Manifest is saved through. It is fixed, and Mifal's own: before the first save
    there is no journal to record a name in."""
    return h.engine / f"{temp_prefix(h.manifest)}save{TEMP_SUFFIX}"


def save_text(h: Home, text: str) -> None:
    tmp = save_temp(h)
    if tmp.is_file() and not tmp.is_symlink():
        tmp.unlink()
    replace_file(h.manifest, text.encode("utf-8"), mode_of(h.manifest), tmp)


def write_text(path: Path, text: str, tmp: Path) -> None:
    replace_file(path, text.encode("utf-8"), mode_of(path), tmp)
