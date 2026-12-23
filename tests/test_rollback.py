"""A rollback never loses a user's file: not to a failed restore, not to a kill at any file operation, and not with
the file on another filesystem than Mifal's journal. In a disposable HOME."""

import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path

from support import Sandbox, snapshot

SHM = Path("/dev/shm")
MINE = {"claude": "MY CLAUDE RULES\n", "codex": "MY CODEX RULES\n", "config": 'model = "MY SETTINGS"\n',
        "skill": "MY OWN SKILL\n"}
# The command line's own recovery, or the command given, killed at its Nth file operation: just before it, or for a
# write, with half of it on disk. It prints how many it made. With MIFAL_TEST_WATCH, every one of those moments is
# also checked for a copy of config.toml that others can read, and these are printed too.
KILLED = """
import atexit, builtins, io, os, pathlib, shutil, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from mifal import journal, manifest as mf
at, made = int(sys.argv[2]), [0]
watch, open_to_others = os.environ.get("MIFAL_TEST_WATCH"), set()
engine = os.path.expanduser("~/.agents/mifal")
def look():
    if not watch:
        return
    config = Path(watch).read_bytes()
    private = os.stat(watch).st_mode & 0o077 == 0
    for folder, _, files in os.walk(engine):
        for name in files:
            path = os.path.join(folder, name)
            if not path.endswith(".json") and config.startswith(Path(path).read_bytes() or b"-"):
                closed = os.stat(os.path.join(engine, ".txn")).st_mode & 0o077 == 0 if "/.txn/" in path else False
                if os.stat(path).st_mode & 0o077 and (private or not closed):
                    open_to_others.add(os.path.relpath(path, engine))
def tick(half=None):
    made[0] += 1
    if half:
        half()
    look()
    if made[0] == at:
        os._exit(70)
def counted(real):
    def op(*args, **kw):
        tick()
        return real(*args, **kw)
    return op
# Before Python 3.11, pathlib calls its own references to these functions.
accessor = getattr(pathlib, "_NormalAccessor", object)
for name in ("remove", "rename", "replace", "link", "unlink", "mkdir", "rmdir", "symlink", "chmod", "utime"):
    real = getattr(os, name)
    setattr(os, name, counted(real))
    if vars(accessor).get(name) is real:
        setattr(accessor, name, staticmethod(getattr(os, name)))
class Halved:
    def __init__(self, file):
        self.file = file
    def __getattr__(self, name):
        return getattr(self.file, name)
    def __enter__(self):
        return self
    def __exit__(self, *error):
        self.file.close()
    def write(self, data):
        middle = len(data) // 2
        def half():
            self.file.write(data[:middle])
            self.file.flush()
        tick(half)
        self.file.write(data[middle:])
        return len(data)
def halved(real):
    def opened(file, mode="r", *args, **kw):
        found = real(file, mode, *args, **kw)
        return Halved(found) if set(mode) & set("wax+") else found
    return opened
io.open, builtins.open = halved(io.open), halved(builtins.open)
# A copy made inside the kernel would be one operation; make it a write like any other.
shutil._USE_CP_SENDFILE = shutil._USE_CP_COPY_FILE_RANGE = False
h = mf.Home(Path.home())
def report():
    look()
    print(*sorted(open_to_others))
    print(made[0])
if sys.argv[3:]:
    atexit.register(report)
    from mifal import cli
    sys.exit(cli.main(sys.argv[3:]))
loaded = mf.load(h)
if loaded and loaded[0]["state"] == "installing":
    journal.rollback(h, loaded[0], journal.Fs(False, lambda line: None))
else:
    journal.tidy(h)
report()
"""


def other_filesystem(case):
    """A folder on another filesystem than the test HOME, or a skip."""
    if not SHM.is_dir() or os.stat(SHM).st_dev == os.stat(case.home).st_dev:
        case.skipTest("/dev/shm is not another filesystem here")
    folder = Path(tempfile.mkdtemp(prefix="mifal-test-", dir=SHM))
    case.addCleanup(shutil.rmtree, folder, True)
    return folder


class Interrupted(Sandbox):
    """A user with rules files for two agents, a config.toml and a skill of their own, and an install cut short."""

    def trim(self):
        """A small release: the sweep repeats once per file operation."""
        for skill in (self.clone / "skills").iterdir():
            if skill.name != "grilling":
                shutil.rmtree(skill)
        for name in ("tools", "third_party", "lib/mifal/__pycache__"):
            for child in (self.clone / name).glob("*"):
                if child.name != "tomli":
                    shutil.rmtree(child) if child.is_dir() else child.unlink()

    def seed(self, elsewhere=None, pool=None, yours="link"):
        """elsewhere holds the agents' Homes, or pool the Pool, on another filesystem. Nothing of yours is moved
        between filesystems, so with pool your own skill has a name Mifal does not install: a link, a file or an empty
        folder. Without pool it is the folder, or the link, that Mifal installs over. Files named like Mifal's
        temporary files lie beside everything it writes."""
        self.harness_fakes("claude", "codex")
        roots = {}
        for name in (".claude", ".codex", ".codex-work"):
            root = self.home / name
            if elsewhere:
                (elsewhere / name).mkdir()
                root.symlink_to(elsewhere / name)
            else:
                root.mkdir()
            roots[name] = root
        (roots[".claude"] / "CLAUDE.md").write_text(MINE["claude"])
        (roots[".codex"] / "AGENTS.md").write_text(MINE["codex"])
        (self.home / ".ai").mkdir()
        (self.home / ".ai/AGENTS.md").write_text("shared\n")
        (roots[".codex-work"] / "AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
        (roots[".codex-work"] / "config.toml").write_text(MINE["config"])
        skills = self.home / ".agents/skills"
        self.yours = dict(MINE)
        if pool:
            (pool / "skills").mkdir()
            skills.parent.mkdir()
            skills.symlink_to(pool / "skills")
        else:
            skills.mkdir(parents=True)
        mine = skills / ("their-own" if pool else "grilling")
        self.mine = mine / "SKILL.md"
        if pool or yours == "link":
            (self.home / ".ai/grilling").mkdir()
            self.note(self.home / ".ai/grilling/.SKILL.md.my-notes.mifal-tmp")
        if yours == "link" or yours == "linked":
            (self.home / ".ai/grilling").mkdir(exist_ok=True)
            (self.home / ".ai/grilling/SKILL.md").write_text(MINE["skill"])
        if pool and yours == "link" or yours == "linked":
            mine.symlink_to(self.home / ".ai/grilling")
        elif yours == "file":
            mine.write_text(MINE["skill"])
            self.mine = mine
        elif pool:
            mine.mkdir()
            mine.chmod(0o751)
            del self.yours["skill"]
            self.mine = None
        else:
            mine.mkdir()
            self.mine.write_text(MINE["skill"])
            self.note(mine / ".SKILL.md.my-notes.mifal-tmp")
        for beside in (roots[".claude"] / ".CLAUDE.md.my-notes.mifal-tmp", roots[".codex"] / ".AGENTS.md.k3j9x0qa.mifal-tmp",
                       roots[".codex-work"] / ".config.toml.k3j9x0qa.mifal-tmp", skills / ".grilling.my-notes.mifal-tmp"):
            self.note(beside)
        self.flags = ["--home", f"codex={self.home / '.codex'}", "--home", f"codex={roots['.codex-work']}",
                      "--harness", "claude", "--harness", "codex"]
        if elsewhere or pool:
            self.flags.append("--allow-root-outside-home")
        self.elsewhere = elsewhere or pool

    def note(self, path):
        """A file of yours, with bytes of its own so that losing it shows."""
        self.yours[path.name + str(len(self.yours))] = f"MY NOTES {len(self.yours)}\n"
        path.write_text(f"MY NOTES {len(self.yours) - 1}\n")

    def state(self):
        """Everything in the home and on the other filesystem, empty Mifal folders aside."""
        found = snapshot(self.home)
        if self.elsewhere:
            found.update({"elsewhere/" + k: v for k, v in snapshot(self.elsewhere).items()})
        return {k: v for k, v in found.items()
                if not (v == "dir" and k.startswith(".agents") and not any(o.startswith(k + "/") for o in found))}

    def lost(self):
        texts = []
        for top in filter(None, (self.home, self.elsewhere)):
            for folder, _, files in os.walk(top):
                texts += [Path(folder, f).read_bytes() for f in files if not Path(folder, f).is_symlink()]
        return [name for name, mine in self.yours.items() if not any(mine.encode() in text for text in texts)]

    def crash(self, *args):
        result = self.install(*self.flags, *args, check=False, MIFAL_TEST_FAIL_AT="before-publication:exit")
        self.assertEqual(result.returncode, 70, result.stdout + result.stderr)

    def contents(self):
        """The bytes of each rules file and config.toml that exists."""
        paths = dict(self.rules(), shared=self.home / ".ai/AGENTS.md", work=self.home / ".codex-work/AGENTS.md")
        return {name: path.read_bytes() for name, path in paths.items() if path.is_file()}

    def assert_intact(self, before, original):
        """Each file that was there is there, whole: as it was before this run, or as it is to be again."""
        now = self.contents()
        for name, was in before.items():
            self.assertIn(name, now, f"{name} is absent after the kill")
            self.assertIn(now[name], (was, original[name]), f"{name} is neither of its two whole states after the kill")

    def rules(self):
        return {"claude": self.home / ".claude/CLAUDE.md", "codex": self.home / ".codex/AGENTS.md",
                "config": self.home / ".codex-work/config.toml"}


class Restore(Interrupted):
    def test_a_failed_install_restores_files_on_another_filesystem(self):
        self.seed(other_filesystem(self))
        before = self.state()
        result = self.install(*self.flags, check=False, MIFAL_TEST_FAIL_AT="before-publication")
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.state(), before, result.stdout + result.stderr)

    def test_a_file_missing_from_a_cut_short_rollback_is_restored(self):
        # What a released version leaves when its rollback stops between removing a file and renaming its copy.
        for name in ("claude", "codex", "config"):
            with self.subTest(name):
                self.setUp()
                self.seed()
                before = self.state()
                self.crash()
                self.rules()[name].unlink()
                result = self.clone_mifal("uninstall")
                self.assertEqual(self.lost(), [], result.stdout)
                self.assertEqual(self.state(), before, result.stdout)

    def test_a_restore_that_fails_keeps_everything_and_the_next_run_finishes(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores folder permissions")
        self.seed()
        before = self.state()
        self.crash()
        folder = self.home / ".claude"
        folder.chmod(0o500)
        self.addCleanup(folder.chmod, 0o700)
        result = self.clone_mifal("uninstall", check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertRegex(result.stderr, r"could not restore ~/.claude/CLAUDE.md .*Your copy is ~/.agents/mifal/.txn/")
        self.assertEqual(self.lost(), [])
        folder.chmod(0o700)
        self.clone_mifal("uninstall")
        self.assertEqual(self.state(), before)

    def test_a_copy_of_the_original_is_saved_when_you_changed_the_file_after_the_crash(self):
        self.seed()
        self.crash()
        rules = self.rules()["claude"]
        rules.write_text("something else\n")
        result = self.clone_mifal("uninstall")
        self.assertEqual(rules.read_text(), "something else\n")
        [copy] = list((self.home / ".agents/mifal-saved").rglob("CLAUDE.md"))
        self.assertEqual(copy.read_text(), MINE["claude"])
        self.assertIn(f"-> ~/{copy.relative_to(self.home)}", result.stdout)

    def test_uninstall_saves_the_config_backup_when_the_config_has_changed_since(self):
        self.seed()
        self.install(*self.flags)
        config = self.rules()["config"]
        config.write_text(config.read_text().replace("MY SETTINGS", "new settings"))
        result = self.clone_mifal("uninstall")
        self.assertEqual(config.read_text(), 'model = "new settings"\n')
        self.assertEqual(self.lost(), [], result.stdout)
        self.assertEqual(self.install(*self.flags, "--dry-run", check=False).returncode, 0)

    def test_a_backup_is_kept_when_its_file_is_not_restored(self):
        self.seed()
        self.crash()
        config = self.rules()["config"]
        config.write_text("changed = true\n")
        self.clone_mifal("uninstall")
        self.assertEqual(config.read_text(), "changed = true\n")
        self.assertEqual(self.lost(), [])
        self.install(*self.flags, check=False)
        self.assertEqual(self.manifest()["state"], "complete")

    def rollback_copy(self, name):
        [copy] = [Path(s["copy"]) for s in self.manifest()["steps"]
                  if s["op"] in ("block", "key") and s["path"] == str(self.rules()[name])]
        return copy

    def test_a_half_written_copy_is_not_restored_over_a_missing_file(self):
        # A released version copied straight into the journal folder, so a kill left a part of the file there.
        self.seed()
        self.crash()
        copy = self.rollback_copy("claude")
        copy.write_text("MY CL")
        self.rules()["claude"].unlink()
        self.clone_mifal("uninstall")
        self.assertFalse(self.rules()["claude"].exists())
        [saved] = list((self.home / ".agents/mifal-saved").rglob("CLAUDE.md"))
        self.assertEqual(saved.read_text(), "MY CL")

    def test_the_backup_outlives_a_rollback_that_has_no_copy_to_restore_from(self):
        self.seed()
        self.crash()
        self.rollback_copy("config").unlink()
        config = self.rules()["config"]
        config.write_text("changed = true\n")
        self.clone_mifal("uninstall")
        self.assertEqual(self.lost(), [])

    def partial_copies(self, keep, edit=False):
        """An upgrade over your own config and edited rules block, cut short, with each copy made of them cut to the
        part a released version leaves when it is killed while writing it in place."""
        self.seed()
        claude = self.rules()["claude"]
        self.install(*self.flags)
        claude.write_text(claude.read_text().replace("<!-- mifal:end", "my line\n<!-- mifal:end"))
        self.release("9.9.9")
        self.crash("--overwrite-edits")
        copies = [Path(s["to"]) for s in self.manifest()["steps"] if s["op"] == "copy"]
        self.assertTrue(copies)
        for copy in copies:
            copy.write_bytes(copy.read_bytes()[:keep])
        for step in self.manifest()["steps"] if edit else ():
            if step["op"] == "copy":
                Path(step["from"]).write_text("edited after the crash\n")
        result = self.clone_mifal("uninstall")
        return copies, result

    def test_a_partial_copy_of_an_unchanged_file_is_removed(self):
        for keep in (0, 5):
            with self.subTest(keep=keep):
                self.setUp()
                copies, result = self.partial_copies(keep)
                self.assertNotIn("changed after", result.stdout)
                self.assertEqual([c for c in copies if c.exists()], [], result.stdout)
                self.assertFalse((self.home / ".agents/mifal-saved").exists(), result.stdout)
                self.assertEqual(self.lost(), [])

    def test_a_partial_copy_of_an_edited_file_is_not_called_your_original(self):
        copies, result = self.partial_copies(5, edit=True)
        self.assertNotIn("as it was before the install", result.stdout)
        self.assertIn("changed after the interrupted install", result.stdout)
        self.assertTrue(all(c.exists() for c in copies), result.stdout)

    def test_a_partial_config_backup_does_not_block_the_next_install(self):
        self.seed()
        self.crash()
        [backup] = [Path(s["to"]) for s in self.manifest()["steps"] if s["op"] == "copy"]
        backup.write_bytes(backup.read_bytes()[:5])
        self.clone_mifal("uninstall")
        self.install(*self.flags)

    def test_a_copy_that_is_not_a_partial_one_is_saved_out_of_the_engine_folder(self):
        self.seed()
        self.crash()
        [backup] = [Path(s["to"]) for s in self.manifest()["steps"] if s["op"] == "copy"]
        backup.write_text("something else\n")
        self.clone_mifal("uninstall")
        [saved] = list((self.home / ".agents/mifal-saved").rglob("config.toml"))
        self.assertEqual(saved.read_text(), "something else\n")
        self.install(*self.flags)

    def test_a_manifest_left_half_saved_does_not_block_a_first_install(self):
        self.seed()
        stray = self.home / ".agents/mifal/.install-manifest.json.k3j9x0qa.mifal-tmp"
        stray.parent.mkdir(parents=True)
        stray.write_text('{"state": ')
        self.install(*self.flags)

    def test_anything_else_in_the_engine_folder_still_blocks_a_first_install(self):
        self.seed()
        engine = self.home / ".agents/mifal"
        for name in ("notes.txt", ".install-manifest.json.mifal-tmp", "sub/.install-manifest.json.k3j9x0qa.mifal-tmp", ".other.k3j9x0qa.mifal-tmp"):
            with self.subTest(name):
                (engine / name).parent.mkdir(parents=True, exist_ok=True)
                (engine / name).write_text("mine\n")
                result = self.install(*self.flags, check=False)
                self.assertIn("holds no Manifest", result.stderr, result.stdout)
                (engine / name).unlink()

    def test_no_copy_of_config_toml_is_ever_readable_by_others(self):
        for mode in (0o600, 0o644):
            with self.subTest(mode=oct(mode)):
                self.setUp()
                self.seed()
                config = self.rules()["config"]
                config.chmod(mode)
                seen = self.root / "seen"
                seen.write_bytes(config.read_bytes())
                seen.chmod(mode)
                result = self.run_cmd(self.fakebin / "python3", "-B", "-c", KILLED, self.clone / "lib", 0, "install",
                                      *self.flags, MIFAL_TEST_WATCH=str(seen), check=False)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.splitlines()[-2], "", "readable by others")
                self.assertEqual(stat.S_IMODE(config.stat().st_mode), mode)

    def test_a_temporary_file_that_is_not_this_runs_is_left_alone(self):
        self.seed()
        planted = self.root / "planted"
        hook = f"""
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
from mifal import cli, journal
real, copy = os.stat, journal._copy
def stat(path, *args, **kw):
    found = real(path, *args, **kw)
    if not str(path).endswith(".txn"):
        return found
    fields = list(found)
    fields[2] += 1
    return os.stat_result(fields)
def planted(src, dst, private, tmp):
    if not private:
        return copy(src, dst, private, tmp)
    mine = dst.with_name("." + dst.name + ".mifal-tmp")
    mine.write_text("not yours\\n")
    Path({str(planted)!r}).write_text(str(mine))
    copy(src, dst, private, tmp)
os.stat, journal._copy = stat, planted
sys.exit(cli.main(sys.argv[1:]))
"""
        self.run_cmd(self.fakebin / "python3", "-B", "-c", hook, self.clone / "lib", "install", *self.flags,
                     check=False)
        self.assertEqual(Path(planted.read_text()).read_text(), "not yours\n")


class RecreatedAfterACrash(Interrupted):
    def test_a_file_you_put_back_does_not_cost_you_the_backup(self):
        """The same bytes at the original path do not make the backup a second copy: its mode is its own."""
        self.seed(yours="file")
        self.mine.chmod(0o751)
        self.assertEqual(self.install(*self.flags, check=False, MIFAL_TEST_FAIL_AT="after-backup:exit").returncode, 70)
        self.mine.write_text(MINE["skill"])
        result = self.clone_mifal("uninstall")
        self.assertIn("exists again", result.stdout)
        [backup] = list((self.home / ".agents/mifal/backup").rglob("grilling"))
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o751)


class KilledAtEveryOperation(Interrupted):
    """The rollback is killed before each of its file operations in turn, then run again. No sampling: the release is
    trimmed to one skill so that every operation can be tried."""

    def keep(self):
        kept = Path(tempfile.mkdtemp(dir=self.root))
        for i, top in enumerate(filter(None, (self.home, self.elsewhere))):
            shutil.copytree(top, kept / str(i), symlinks=True)

        def put_back():
            for i, top in enumerate(filter(None, (self.home, self.elsewhere))):
                shutil.rmtree(top)
                shutil.copytree(kept / str(i), top, symlinks=True)
        return put_back

    def recover(self, at):
        return self.run_cmd(self.fakebin / "python3", "-B", "-c", KILLED, self.clone / "lib", at, check=False)

    def sweep(self, expected, original, *retry_args):
        put_back, before = self.keep(), self.contents()
        folders = [self.home / ".agents/skills" / n for n in ("grilling", "their-own", "grilling/was")]
        clean = self.recover(0)
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertEqual(self.state(), expected)
        modes = {f: stat.S_IMODE(f.stat().st_mode) for f in folders if f.is_dir() and not f.is_symlink()}
        operations = int(clean.stdout.split()[-1])
        self.assertGreater(operations, 10)
        print(f"{self.id().rsplit('.', 1)[1]}: killed at each of {operations} file operations")
        for at in range(1, operations + 1):
            with self.subTest(killed_before_operation=at):
                put_back()
                self.assertEqual(self.recover(at).returncode, 70)
                self.assert_intact(before, original)
                self.assertEqual(self.lost(), [], "after the kill")
                again = self.recover(0)
                self.assertEqual(again.returncode, 0, again.stderr)
                self.assertEqual(self.state(), expected)
                for path, mode in modes.items():
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode, path)
                retry = self.install(*self.flags, *retry_args, "--dry-run", check=False)
                self.assertEqual(retry.returncode, 0, retry.stdout + retry.stderr)

    def first_install(self, elsewhere=None, pool=None, yours="link"):
        self.trim()
        self.seed(elsewhere, pool, yours)
        before, original = self.state(), self.contents()
        self.crash()
        self.sweep(before, original)

    def edit_sweep(self):
        """The upgrade is killed before each operation, then you edit a file it may be half way through moving."""
        put_back = self.keep()
        upgrade = lambda at: self.run_cmd(self.fakebin / "python3", "-B", "-c", KILLED, self.clone / "lib", at,
                                          "install", *self.flags, "--overwrite-edits", check=False)
        clean = upgrade(0)
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        skill = self.home / ".agents/skills/grilling/SKILL.md"
        for at in range(1, int(clean.stdout.split()[-1]) + 1):
            with self.subTest(killed_before_operation=at):
                put_back()
                self.assertEqual(upgrade(at).returncode, 70)
                if not skill.is_file():
                    continue
                self.yours["late"] = "MY LATE EDIT\n"
                skill.write_text("MY LATE EDIT\n")
                again = self.recover(0)
                self.assertEqual(again.returncode, 0, again.stderr)
                self.assertEqual(self.lost(), [], "after recovery")
                retry = self.install(*self.flags, "--dry-run", check=False)
                self.assertNotIn("holds no Manifest", retry.stdout + retry.stderr)

    def forward_sweep(self, installed, original):
        """The upgrade itself is killed before each of its file operations, then recovered and run again."""
        put_back, before = self.keep(), self.contents()
        upgrade = lambda at: self.run_cmd(self.fakebin / "python3", "-B", "-c", KILLED, self.clone / "lib", at,
                                          "install", *self.flags, "--overwrite-edits", check=False)
        clean = upgrade(0)
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        operations = int(clean.stdout.split()[-1])
        upgraded = self.contents()
        was = self.home / ".agents/skills/grilling/was"
        print(f"{self.id().rsplit('.', 1)[1]}: killed at each of {operations} file operations")
        for at in range(1, operations + 1):
            with self.subTest(killed_before_operation=at):
                put_back()
                self.assertEqual(upgrade(at).returncode, 70)
                self.assertEqual(self.lost(), [], "after the kill")
                again = self.recover(0)
                self.assertEqual(again.returncode, 0, again.stderr)
                if self.contents() != upgraded:
                    self.assertEqual(self.state(), installed)
                    if "grilling/was/inner.md" in str(sorted(installed)):
                        self.assertEqual(stat.S_IMODE(was.stat().st_mode), 0o751)
                self.install(*self.flags, "--overwrite-edits")
                self.assertEqual(self.contents(), upgraded)
                self.assertEqual(self.lost(), [])

    def forward_first_install(self, yours):
        """The first install is killed before each of its file operations, recovered, run again and removed."""
        self.trim()
        self.seed(pool=other_filesystem(self), yours=yours)
        put_back, original = self.keep(), self.state()
        mine = self.home / ".agents/skills/their-own"
        mode = stat.S_IMODE(mine.stat().st_mode)
        first = lambda at: self.run_cmd(self.fakebin / "python3", "-B", "-c", KILLED, self.clone / "lib", at,
                                        "install", *self.flags, check=False)
        clean = first(0)
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        operations = int(clean.stdout.split()[-1])
        print(f"{self.id().rsplit('.', 1)[1]}: killed at each of {operations} file operations")
        for at in range(1, operations + 1):
            with self.subTest(killed_before_operation=at):
                put_back()
                self.assertEqual(first(at).returncode, 70)
                self.assertEqual(self.lost(), [], "after the kill")
                again = self.recover(0)
                self.assertEqual(again.returncode, 0, again.stderr)
                self.install(*self.flags)
                self.clone_mifal("uninstall")
                self.assertEqual(self.state(), original)
                self.assertEqual(stat.S_IMODE(mine.stat().st_mode), mode)

    def test_the_first_install_itself_beside_your_file_in_a_pool_on_another_filesystem(self):
        self.forward_first_install("file")

    def test_the_first_install_itself_beside_your_empty_folder_in_a_pool_on_another_filesystem(self):
        self.forward_first_install("folder")

    def upgrade(self, elsewhere=None, pool=None, forward=False, edit=False):
        """With pool, the release also drops a file and a skill, and puts a file where a folder was, so each kind of
        thing Mifal moves aside crosses filesystems."""
        self.trim()
        self.seed(elsewhere, pool)
        skills = self.clone / "skills"
        if pool:
            (skills / "going").mkdir()
            (skills / "going/SKILL.md").write_text("going\n")
            (skills / "grilling/was").mkdir()
            (skills / "grilling/was/inner.md").write_text("inner\n")
        self.install(*self.flags)
        if pool:
            (self.home / ".agents/skills/grilling/was").chmod(0o751)
            self.note(self.home / ".agents/skills/grilling/.SKILL.md.my-notes.mifal-tmp")
        for rules in (self.rules()["claude"], self.rules()["codex"]):
            rules.write_text(rules.read_text().replace("<!-- mifal:end", "my line\n<!-- mifal:end"))
        installed, original = self.state(), self.contents()
        if pool:
            shutil.rmtree(skills / "going")
            shutil.rmtree(skills / "grilling/was")
            (skills / "grilling/was").write_text("a file now\n")
        self.release("9.9.9", **{"SKILL.md": "grilling 9.9.9\n"})
        if edit:
            return self.edit_sweep()
        if forward:
            return self.forward_sweep(installed, original)
        self.crash("--overwrite-edits")
        self.sweep(installed, original, "--overwrite-edits")

    def uninstall_sweep(self, elsewhere=None, pool=None, yours="folder"):
        self.trim()
        self.seed(elsewhere, pool, yours)
        before, original = self.state(), self.contents()
        self.install(*self.flags)
        engine = self.home / ".agents/mifal"
        # Files of yours that only look like Mifal's, then what a kill while saving the Manifest leaves.
        temps = lambda found: {k for k, v in found.items() if k.endswith(".mifal-tmp") and v != "dir"}
        installed_temps = temps(self.state())
        self.note(engine / ".install-manifest.json.k3j9x0qa.mifal-tmp")
        inside = self.home / ".agents/skills/grilling/.SKILL.md.my-notes.mifal-tmp"
        if pool:
            self.note(inside)
        kept = temps(before) | temps(self.state()) - installed_temps
        (engine / ".install-manifest.json.save.mifal-tmp").write_text("{")
        put_back, installed = self.keep(), self.contents()
        run = lambda at: self.run_cmd(self.fakebin / "python3", "-B", "-c", KILLED, self.clone / "lib", at,
                                      "uninstall", check=False)
        clean = run(0)
        self.assertEqual(clean.returncode, 0, clean.stderr)
        after = self.state()
        self.assertEqual(temps(after), kept)
        self.assertEqual({k: v for k, v in after.items() if v != "dir" and k not in kept},
                         {k: v for k, v in before.items() if v != "dir" and k not in kept})
        operations = int(clean.stdout.split()[-1])
        print(f"{self.id().rsplit('.', 1)[1]}: killed at each of {operations} file operations")
        for at in range(1, operations + 1):
            with self.subTest(killed_before_operation=at):
                put_back()
                self.assertEqual(run(at).returncode, 70)
                self.assert_intact(installed, original)
                self.assertEqual(self.lost(), [], "after the kill")
                if (engine / "install-manifest.json").exists():
                    self.clone_mifal("uninstall")
                self.assertEqual(self.lost(), [])
                self.assertEqual({k: v for k, v in self.state().items() if v != "dir"},
                                 {k: v for k, v in after.items() if v != "dir"})
                if pool:
                    # Your file in a folder of Mifal's keeps that folder, and the next install would move it across.
                    inside.unlink()
                    inside.parent.rmdir()
                retry = self.install(*self.flags, "--dry-run", check=False)
                self.assertEqual(retry.returncode, 0, retry.stdout + retry.stderr)
                for name, rules in self.rules().items():
                    self.assertEqual(rules.read_text(), MINE[name], name)
                if self.mine:
                    self.assertEqual(self.mine.read_text(), MINE["skill"])

    def test_a_first_install_with_the_pool_on_another_filesystem(self):
        self.first_install(pool=other_filesystem(self))

    def test_a_first_install_beside_your_file_in_a_pool_on_another_filesystem(self):
        self.first_install(pool=other_filesystem(self), yours="file")

    def test_a_first_install_beside_your_empty_folder_in_a_pool_on_another_filesystem(self):
        self.first_install(pool=other_filesystem(self), yours="folder")

    def test_a_first_install_over_your_linked_skill(self):
        self.first_install(yours="linked")

    def test_an_uninstall_over_your_linked_skill(self):
        self.uninstall_sweep(yours="linked")

    def test_an_upgrade_with_the_pool_on_another_filesystem(self):
        self.upgrade(pool=other_filesystem(self))

    def test_the_upgrade_itself_with_the_pool_on_another_filesystem(self):
        self.upgrade(pool=other_filesystem(self), forward=True)

    def test_an_edit_during_an_upgrade_with_the_pool_on_another_filesystem(self):
        self.upgrade(pool=other_filesystem(self), edit=True)

    def test_an_uninstall_with_the_pool_on_another_filesystem(self):
        self.uninstall_sweep(pool=other_filesystem(self))

    def test_an_uninstall(self):
        self.uninstall_sweep()

    def test_an_uninstall_with_rules_on_another_filesystem(self):
        self.uninstall_sweep(other_filesystem(self))

    def test_a_first_install(self):
        self.first_install()

    def test_an_upgrade(self):
        self.upgrade()

    def test_a_first_install_with_rules_on_another_filesystem(self):
        self.first_install(other_filesystem(self))

    def test_an_upgrade_with_rules_on_another_filesystem(self):
        self.upgrade(other_filesystem(self))


if __name__ == "__main__":
    unittest.main()
