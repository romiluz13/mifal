"""A disk that is gone, unplugged or bound over, an account nobody named that cannot be read, and the commands
Mifal prints. In a disposable HOME."""

import itertools
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import Sandbox, snapshot
from test_plug import Plug
from test_rollback import other_filesystem
from test_update import Update

CLAUDE = ["--harness", "claude"]
OUTSIDE = CLAUDE + ["--allow-root-outside-home"]
CRASH = {"MIFAL_TEST_FAIL_AT": "before-publication:exit"}

# The command line with a folder reported on the engine's filesystem, or one mount point reported as none, or one
# folder that no rename leaves, as a bind mount does.
PRETEND = """
import errno, os, sys
sys.path.insert(0, sys.argv.pop(1))
from mifal import cli
what, under = sys.argv.pop(1), sys.argv.pop(1)
if what == "device":
    real, engine = os.stat, os.stat(os.environ["HOME"]).st_dev
    def stat(path, *args, **kw):
        found = real(path, *args, **kw)
        if not str(path).startswith(under):
            return found
        fields = list(found)
        fields[2] = engine
        return os.stat_result(fields)
    os.stat = stat
elif what == "unmounted":
    mounted = os.path.ismount
    os.path.ismount = lambda path: str(path) != under and mounted(path)
else:
    rename = os.rename
    def bound(src, dst, *args, **kw):
        if str(src).startswith(under + os.sep) != str(dst).startswith(under + os.sep):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return rename(src, dst, *args, **kw)
    os.rename = os.replace = bound
sys.exit(cli.main(sys.argv[1:]))
"""


def bwrap():
    return shutil.which("bwrap") and subprocess.run(["bwrap", "--dev-bind", "/", "/", "true"],
                                                    capture_output=True).returncode == 0


class Disk(Sandbox):
    """A Pool on a disk. self.point is where the disk is mounted, self.disk what is on it."""

    def seed(self, third=False):
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir()
        (self.home / ".claude/CLAUDE.md").write_text("mine\n")
        (self.home / ".agents").mkdir()
        away = other_filesystem(self)
        if third:
            # A third filesystem, for the disk to be on beside the mount point's.
            disk = Path(tempfile.mkdtemp(prefix="mifal-test-", dir="/tmp"))
            self.addCleanup(shutil.rmtree, disk, True)
            if len({os.stat(p).st_dev for p in (disk, away, self.home)}) != 3:
                self.skipTest("there is no third filesystem here")
        self.disk = disk if third else away / "disk"
        (self.disk / "skills").mkdir(parents=True)
        self.point = away / "point" if third else self.root / "point"
        self.point.mkdir()
        (self.home / ".agents/skills").symlink_to(self.point / "skills")
        self.binds, self.mounted = [], False

    def pretend(self, what, under, *args):
        return self.run_cmd(self.fakebin / "python3", "-B", "-c", PRETEND, self.clone / "lib", what, under, *args,
                            check=False)

    def manifest_left(self):
        return (self.home / ".agents/mifal/install-manifest.json").exists()

    def follow(self, said):
        """Run the moves a stop printed, as a shell reads them."""
        steps = re.findall(r"^  (?:make the folder (.+?), then )?(?:move aside (.+?), then )?move (.+?) to (.+)$",
                           said, re.M)
        self.assertTrue(steps, said)
        for number, (folder, aside, saved, place) in enumerate(steps):
            if folder:
                self.run_cmd("/bin/bash", "-c", f"mkdir -p {folder}")
            if aside:
                self.run_cmd("/bin/bash", "-c", f"mv {aside} {shlex.quote(str(self.root / f'aside{number}'))}")
            self.run_cmd("/bin/bash", "-c", f"mv {saved} {place}")

    def way_on(self, *install):
        """An install that stops: run what it prints, in the order printed, to a finished new install."""
        stopped = self.install(*install, check=False)
        self.assertEqual(stopped.returncode, 1, stopped.stdout + stopped.stderr)
        uninstall, again = re.findall(r"`([^`]+)`", stopped.stdout + stopped.stderr)
        done = self.run_cmd("/bin/bash", "-c", uninstall, check=False)
        if done.returncode:
            self.follow(done.stderr)
            self.run_cmd("/bin/bash", "-c", uninstall)
        self.assertFalse(self.manifest_left())
        self.run_cmd("/bin/bash", "-c", again)
        self.assertEqual(self.manifest()["state"], "complete")
        return uninstall


class Mounted(Disk):
    def setUp(self):
        super().setUp()
        if not bwrap():
            self.skipTest("bwrap cannot make a mount here")

    def run_cmd(self, *args, **kw):
        if getattr(self, "mounted", False):
            pre = ["bwrap", "--dev-bind", "/", "/"]
            for source, point in self.binds:
                pre += ["--bind", source, point]
            args = (*pre, *args)
        return super().run_cmd(*args, **kw)

    def mount(self, third=False, crash=False):
        self.seed(third)
        self.binds, self.mounted = [(self.disk, self.point)], True
        result = self.install(*OUTSIDE, check=False, **(CRASH if crash else {}))
        self.assertEqual(result.returncode, 70 if crash else 0, result.stdout + result.stderr)

    def test_a_disk_gone_for_good_is_left_only_with_the_flag(self):
        for crash in (False, True):
            with self.subTest(crash=crash):
                self.setUp()
                self.mount(crash=crash)
                self.mounted = False
                result = self.clone_mifal("uninstall", check=False)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertLess(result.stderr.index("Mount it"), result.stderr.index("--disk-gone"))
                command = result.stderr.split("`")[1]
                done = self.run_cmd("/bin/bash", "-c", command)
                self.assertIn(f"left {self.point}/skills/grilling/SKILL.md: its disk is missing", done.stdout)
                self.assertFalse(self.manifest_left())
                self.assertEqual((self.home / ".claude/CLAUDE.md").read_text(), "mine\n")
                self.assertEqual(os.listdir(self.point), [])
                self.assertEqual(self.install(*OUTSIDE, "--dry-run", check=False).returncode, 0)

    def test_a_disk_merged_into_the_home_needs_no_flag(self):
        for crash in (False, True):
            with self.subTest(crash=crash):
                self.setUp()
                self.mount(crash=crash)
                self.mounted = False
                shutil.copytree(self.disk, self.point, symlinks=True, dirs_exist_ok=True)
                self.clone_mifal("uninstall")
                self.assertFalse(self.manifest_left())
                self.assertEqual(list((self.point / "skills").iterdir()), [])

    def test_the_flag_changes_nothing_while_no_disk_is_missing(self):
        for crash in (False, True):
            with self.subTest(crash=crash):
                self.setUp()
                self.mount(crash=crash)
                plain = self.clone_mifal("uninstall", "--dry-run").stdout
                self.assertEqual(self.clone_mifal("uninstall", "--disk-gone", "--dry-run").stdout, plain)
                result = self.clone_mifal("uninstall", "--disk-gone")
                self.assertNotIn("left ", result.stdout)
                self.assertFalse(self.manifest_left())
                self.assertEqual(os.listdir(self.disk / "skills"), [])
                self.assertEqual((self.home / ".claude/CLAUDE.md").read_text(), "mine\n")

    def test_an_unmounted_disk_on_a_third_filesystem_is_noticed(self):
        for crash in (False, True):
            with self.subTest(crash=crash):
                self.setUp()
                self.mount(third=True, crash=crash)
                self.mounted = False
                before = snapshot(self.home)
                result = self.clone_mifal("uninstall", check=False)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("may not be mounted", result.stderr)
                self.assertEqual(snapshot(self.home), before)
                self.mounted = True
                self.clone_mifal("uninstall")
                self.assertFalse(self.manifest_left())
                self.assertEqual(os.listdir(self.disk / "skills"), [])

    def merged(self):
        """The disk's contents copied onto the home's filesystem, where its mount point was."""
        self.mounted = False
        shutil.copytree(self.disk, self.point, symlinks=True, dirs_exist_ok=True)

    def test_a_merged_disk_with_an_edited_and_a_deleted_file_needs_no_flag(self):
        for crash in (False, True):
            with self.subTest(crash=crash):
                self.setUp()
                self.mount(crash=crash)
                self.merged()
                (self.point / "skills/grilling/SKILL.md").write_text("mine now\n")
                next(p for p in sorted(self.point.rglob("*.md")) if p.parent.name != "grilling").unlink()
                result = self.clone_mifal("uninstall", check=False)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(self.manifest_left())
                self.assertEqual((self.point / "skills/grilling/SKILL.md").read_text(), "mine now\n")
                self.assertEqual((self.home / ".claude/CLAUDE.md").read_text(), "mine\n")

    def test_a_merged_disk_after_an_upgrade_that_dropped_a_skill_needs_no_flag(self):
        going = self.clone / "skills/going"
        going.mkdir()
        (going / "SKILL.md").write_text("going\n")
        self.mount()
        shutil.rmtree(going)
        self.release("9.9.9")
        self.install(*OUTSIDE)
        self.merged()
        result = self.clone_mifal("uninstall", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list((self.point / "skills").iterdir()), [])

    def test_one_old_file_under_the_mount_point_loses_nothing_and_the_rest_is_named(self):
        self.mount()
        self.mounted = False
        (self.point / "skills/grilling").mkdir(parents=True)
        shutil.copy(self.disk / "skills/grilling/SKILL.md", self.point / "skills/grilling/SKILL.md")
        before = snapshot(self.disk)
        result = self.clone_mifal("uninstall", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(snapshot(self.disk), before)
        away = [p for p in (self.disk / "skills").rglob("*") if p.is_file()]
        for path in away:
            if path.relative_to(self.disk / "skills") != Path("grilling/SKILL.md"):
                self.assertIn(f"left {self.point / path.relative_to(self.disk)}: not there", result.stdout)

    def test_an_install_stops_while_a_disk_is_missing(self):
        for third in (False, True):
            with self.subTest(third=third):
                self.setUp()
                self.mount(third=third)
                self.mounted = False
                before = snapshot(self.home)
                for args in ((), ("--dry-run",)):
                    result = self.install(*OUTSIDE, *args, check=False)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("may not be mounted", result.stderr)
                self.assertEqual(snapshot(self.home), before)
                self.assertEqual(os.listdir(self.point), [])

    def test_recovering_an_upgrade_over_a_manifest_without_disks_names_each_path(self):
        self.mount()
        record = self.home / ".agents/mifal/install-manifest.json"
        data = json.loads(record.read_text())
        del data["elsewhere"]  # as v0.6.0 wrote it
        record.write_text(json.dumps(data))
        self.release("9.9.9", **{"SKILL.md": "g 9\n"})
        self.assertEqual(self.install(*OUTSIDE, check=False, **CRASH).returncode, 70)
        self.mounted = False
        result = self.clone_mifal("uninstall", "--disk-gone", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for path in (self.disk / "skills").rglob("*"):
            if path.is_file() and not path.name.endswith(".mifal-tmp"):
                self.assertIn(f"left {self.point / path.relative_to(self.disk)}: its disk is missing", result.stdout)

    def moved_to_a_disk(self, hidden, crash=False, home=".claude", own=True):
        """~/.claude was on the home with your own skill in it, then copied to a disk mounted over it and upgraded
        there. The disk is then unplugged; below its mount point lies the whole old copy, or one old link of it."""
        self.harness_fakes("claude")
        claude = self.home / home
        served = CLAUDE if home == ".claude" else CLAUDE + ["--home", f"claude={claude}"]
        claude.mkdir()
        if own:
            (claude / "skills/grilling").mkdir(parents=True)
            (claude / "skills/grilling/SKILL.md").write_text("MY OWN SKILL\n")
        (claude / "CLAUDE.md").write_text("mine\n")
        self.install(*served)
        self.disk = other_filesystem(self) / "disk"
        shutil.copytree(claude, self.disk, symlinks=True)
        self.point, self.binds, self.mounted = claude, [(self.disk, claude)], True
        self.release("9.9.9", **{"SKILL.md": "g 9\n"})
        self.install(*served)
        if crash:
            self.release("9.9.10", **{"SKILL.md": "g 10\n"})
            self.assertEqual(self.install(*served, check=False, **CRASH).returncode, 70)
        self.mounted = False
        if hidden == "one old link":
            shutil.rmtree(claude)
            (claude / "skills").mkdir(parents=True)
            shutil.copy(self.disk / "skills/tdd", claude / "skills/tdd", follow_symlinks=False)
        elif hidden == "only the rules file":
            shutil.rmtree(claude)
            claude.mkdir()
            shutil.copy(self.disk / "CLAUDE.md", claude / "CLAUDE.md")

    def backed_up(self):
        [skill] = [p for p in (self.home / ".agents/mifal/backup").rglob("SKILL.md") if p.read_text() == "MY OWN SKILL\n"]
        return skill.parent

    def test_your_skill_is_never_put_back_where_its_disk_is_not(self):
        for hidden, crash in (("whole", False), ("one old link", False), ("whole", True)):
            with self.subTest(hidden=hidden, crash=crash):
                self.setUp()
                self.moved_to_a_disk(hidden, crash)
                before, disk = snapshot(self.home), snapshot(self.disk)
                for args in (("--dry-run",), ()):
                    result = self.clone_mifal("uninstall", *args, check=False)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("a disk may not be mounted", result.stderr)
                    self.assertIn("~/.claude/skills/grilling", result.stderr)
                    self.assertIn(f"~/{self.backed_up().relative_to(self.home)}", result.stderr)
                self.assertEqual(snapshot(self.home), before)
                self.assertEqual(snapshot(self.disk), disk)

    def test_the_way_printed_for_a_skill_copied_home_leads_to_a_finished_uninstall(self):
        for hidden, crash, home in (("whole", False, ".claude"), ("one old link", False, ".claude"),
                                    ("whole", True, ".claude"), ("whole", False, "my claude's")):
            with self.subTest(hidden=hidden, crash=crash, home=home):
                self.setUp()
                self.moved_to_a_disk(hidden, crash, home)
                self.follow(self.clone_mifal("uninstall", check=False).stderr)
                result = self.clone_mifal("uninstall", check=False)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(self.manifest_left())
                self.assertEqual((self.home / home / "skills/grilling/SKILL.md").read_text(), "MY OWN SKILL\n")

    def test_a_file_you_edited_that_an_interrupted_run_moved_aside_is_not_put_where_its_disk_is_not(self):
        self.mount()
        self.release("9.9.9", **{"SKILL.md": "g 9\n"})
        self.assertEqual(self.install(*OUTSIDE, check=False, **CRASH).returncode, 70)
        self.mounted = False
        original = (self.clone / "skills/tdd/SKILL.md").read_bytes()
        (self.point / "skills/tdd").mkdir(parents=True)
        (self.point / "skills/tdd/SKILL.md").write_bytes(original)
        [held] = [p for p in (self.home / ".agents/mifal/.txn").iterdir()
                  if p.name.isdigit() and p.read_text().startswith("---\nname: grilling")]
        held.write_text("MY EDIT\n")  # as a released version moved it, without looking
        before = snapshot(self.home)
        result = self.clone_mifal("uninstall", check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("a disk may not be mounted", result.stderr)
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(os.listdir(self.point / "skills"), ["tdd"])

    def test_files_left_on_a_disk_that_counts_as_there_are_told_of(self):
        self.mount()
        self.merged()
        result = self.clone_mifal("uninstall")
        self.assertEqual(result.stdout.count("if its disk comes back, Mifal's files are still on it"), 1, result.stdout)

    def test_a_pool_moved_home_from_a_disk_since_unplugged_is_told_it_moved(self):
        self.mount()
        self.mounted = False
        link = self.home / ".agents/skills"
        link.unlink()
        shutil.copytree(self.disk / "skills", link, symlinks=True)
        result = self.install(*OUTSIDE, check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("now resolves to", result.stdout)
        self.assertNotIn("may not be mounted", result.stderr)
        self.assertLess(result.stdout.index("now resolves to"), result.stdout.index("--disk-gone"))
        self.run_cmd("/bin/bash", "-c", result.stdout.split("`")[1])
        self.assertFalse(self.manifest_left())

    def claude_on_its_own_disk(self, *install):
        claude = self.home / ".claude"
        second = other_filesystem(self) / "claude"
        shutil.copytree(claude, second, symlinks=True)
        self.binds, self.mounted = self.binds + [(second, claude)], True
        self.install(*install)
        return claude, second

    def test_the_way_on_keeps_a_folder_mifal_made_that_a_disk_is_mounted_on(self):
        for disk in ("copied home", "gone"):
            with self.subTest(disk=disk):
                self.setUp()
                self.harness_fakes("claude")
                (self.home / ".claude").mkdir()
                (self.home / ".claude/CLAUDE.md").write_text("mine\n")
                self.install(*CLAUDE)
                pool = self.home / ".agents/skills"
                self.disk = other_filesystem(self) / "pool"
                shutil.copytree(pool, self.disk, symlinks=True)
                self.binds = [(self.disk, pool)]
                claude, second = self.claude_on_its_own_disk(*CLAUDE)
                self.binds = [(self.disk, pool)]
                shutil.rmtree(claude)
                if disk == "copied home":
                    shutil.copytree(second, claude, symlinks=True)
                else:
                    claude.mkdir()
                self.assertEqual("--disk-gone" in self.way_on(*CLAUDE), disk == "gone")

    def test_an_install_names_every_folder_off_its_disk_and_which_the_flag_would_leave(self):
        self.mount()
        claude, _ = self.claude_on_its_own_disk(*OUTSIDE)
        self.mounted = False
        shutil.copytree(self.disk, self.point, symlinks=True, dirs_exist_ok=True)
        shutil.rmtree(claude)
        claude.mkdir()
        said = self.install(*OUTSIDE, check=False).stderr
        self.assertIn("\n  ~/.claude: Mifal's files are not here; --disk-gone leaves what was on its disk\n", said)
        self.assertIn(f"\n  {self.point}/skills: Mifal's files are here, as after copying its disk\n", said)
        self.assertNotIn(f"{self.point}/skills/", said)

    def test_a_moved_folder_is_to_be_put_back_before_the_way_on(self):
        self.mount()
        self.mounted = False
        shutil.copytree(self.disk, self.point, symlinks=True, dirs_exist_ok=True)
        link = self.home / ".agents/skills"
        link.unlink()
        shutil.copytree(self.point / "skills", link, symlinks=True)
        result = self.install(*OUTSIDE, check=False)
        said = result.stdout + result.stderr
        self.assertLess(said.index("Put each moved folder back first"), said.index("uninstall"))
        shutil.rmtree(link)
        link.symlink_to(self.point / "skills")
        self.assertNotIn("Put each moved folder back first", self.install(*OUTSIDE, check=False).stderr)
        self.way_on(*OUTSIDE)

    def test_an_install_stops_and_its_way_on_works_after_a_disk_was_copied_home(self):
        self.mount()
        self.merged()
        before = snapshot(self.home)
        for args in ((), ("--dry-run",)):
            self.assertEqual(self.install(*OUTSIDE, *args, check=False).returncode, 1)
        self.assertEqual(snapshot(self.home), before)
        self.assertNotIn("--disk-gone", self.way_on(*OUTSIDE))

    def test_the_same_with_a_saved_skill_of_yours(self):
        self.moved_to_a_disk("whole")
        shutil.rmtree(self.point)
        shutil.copytree(self.disk, self.point, symlinks=True)
        self.way_on(*CLAUDE)
        self.clone_mifal("uninstall")
        self.assertEqual((self.home / ".claude/skills/grilling/SKILL.md").read_text(), "MY OWN SKILL\n")

    def test_the_way_on_from_a_disk_gone_for_good(self):
        self.mount()
        self.mounted = False
        self.assertIn("--disk-gone", self.way_on(*OUTSIDE))

    def test_a_printed_move_makes_the_folder_it_needs(self):
        self.moved_to_a_disk("only the rules file")
        self.follow(self.clone_mifal("uninstall", check=False).stderr)
        self.clone_mifal("uninstall")
        self.assertEqual((self.home / ".claude/skills/grilling/SKILL.md").read_text(), "MY OWN SKILL\n")

    def test_recovery_does_not_write_a_rules_file_again_where_its_disk_is_not(self):
        self.moved_to_a_disk("one old link", crash=True, own=False)
        (self.point / "CLAUDE.md").unlink(missing_ok=True)
        result = self.clone_mifal("uninstall", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.point / "CLAUDE.md").exists())
        [saved] = (self.home / ".agents/mifal-saved").rglob("CLAUDE.md")
        self.assertIn("mine\n", saved.read_text())
        self.assertIn(f"~/{saved.relative_to(self.home)}", result.stdout)

    def test_a_bind_mount_never_takes_your_file_by_copy(self):
        self.harness_fakes("claude", "droid")
        real = self.root / "host-claude"
        real.mkdir()
        (self.home / ".claude").mkdir()
        (self.home / ".factory").mkdir()
        (self.home / ".factory/AGENTS.md").write_text("droid\n")
        (real / "CLAUDE.md").symlink_to(self.home / ".factory/AGENTS.md")
        (real / "skills").mkdir()
        (real / "skills/grilling").write_text("mine\n")
        self.binds, self.mounted = [(real, self.home / ".claude")], True
        result = self.install(check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual((real / "skills/grilling").read_text(), "mine\n")
        self.assertIn("does not copy your files", result.stdout)
        self.assertEqual(list((self.home / ".agents").rglob("grilling")), [])


class WithoutMounts(Disk):
    """The same rules with the mount pretended, for a machine without bwrap."""

    def test_a_disk_gone_for_good_is_left_only_with_the_flag(self):
        self.seed()
        (self.home / ".agents/skills").unlink()
        away = other_filesystem(self)
        (away / "skills").mkdir()
        (self.home / ".agents/skills").symlink_to(away / "skills")
        self.install(*OUTSIDE)
        shutil.rmtree(away / "skills")
        result = self.pretend("device", away, "uninstall")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("--disk-gone", result.stderr)
        result = self.pretend("device", away, "uninstall", "--disk-gone")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("its disk is missing", result.stdout)
        self.assertFalse(self.manifest_left())

    def test_a_mount_point_that_is_one_no_longer_stops_the_run(self):
        self.seed()
        (self.home / ".agents/skills").unlink()
        away = other_filesystem(self)
        (away / "skills").mkdir()
        (self.home / ".agents/skills").symlink_to(away / "skills")
        self.install(*OUTSIDE)
        shutil.rmtree(away / "skills")
        (away / "skills").mkdir()
        mount = next(p for p in away.parents if os.path.ismount(p))
        result = self.pretend("unmounted", mount, "uninstall")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("may not be mounted", result.stderr)
        self.assertTrue(self.manifest_left())

    def test_a_rename_the_system_refuses_copies_nothing_of_yours(self):
        self.harness_fakes("claude")
        (self.home / ".claude/skills").mkdir(parents=True)
        (self.home / ".claude/skills/grilling").write_text("mine\n")
        before = snapshot(self.home)
        result = self.pretend("bound", self.home / ".claude", "install", *CLAUDE)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("does not copy your files", result.stdout)
        self.assertEqual({k: v for k, v in snapshot(self.home).items() if v != "dir"},
                         {k: v for k, v in before.items() if v != "dir"})


class DisksStillThere(Disk):
    def link(self, link):
        """link leads to a folder on another disk, and Mifal is installed through it."""
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir()
        (self.home / ".claude/CLAUDE.md").write_text("mine\n")
        link = self.home / link
        link.parent.mkdir(exist_ok=True)
        away = other_filesystem(self)
        link.symlink_to(away)
        self.install(*OUTSIDE)
        return link, away

    def test_a_skills_link_made_a_plain_folder_again_stops_with_a_way_on(self):
        link, _ = self.link(".claude/skills")
        link.unlink()
        (link / "tdd").mkdir(parents=True)
        (link / "tdd/SKILL.md").write_text("MY TDD\n")
        before = snapshot(self.home)
        result = self.install(*OUTSIDE, "--overwrite-edits", check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(snapshot(self.home), before)
        shutil.move(link / "tdd", self.root / "aside-tdd")
        self.way_on(*OUTSIDE)

    def test_a_skill_in_a_folder_off_its_disk_is_never_left_inside_mifals(self):
        link, _ = self.link(".claude/skills")
        link.unlink()
        (link / "tdd").mkdir(parents=True)
        (link / "tdd/SKILL.md").write_text("MY TDD\n")
        self.install(*OUTSIDE, "--overwrite-edits", check=False, MIFAL_TEST_FAIL_AT="after-backup:exit")
        self.clone_mifal("uninstall", "--disk-gone", check=False)
        self.assertEqual((link / "tdd/SKILL.md").read_text(), "MY TDD\n")

    def test_the_mount_point_of_a_linked_skills_folder_is_where_the_link_leads(self):
        _, away = self.link(".claude/skills")
        mount = next(p for p in (away, *away.parents) if os.path.ismount(p))
        self.assertEqual(set(self.manifest()["elsewhere"].values()), {str(mount)})


class UpdateStops(Update):
    def test_update_stops_in_the_same_words_and_leaves_the_clone_where_it_was(self):
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir(exist_ok=True)
        (self.home / ".claude/CLAUDE.md").write_text("mine\n")
        link = self.home / ".claude/skills"
        if not link.is_symlink():
            if link.exists():
                shutil.rmtree(link)
            link.symlink_to(other_filesystem(self))
        self.install("--allow-root-outside-home")
        link.unlink()
        link.mkdir()
        self.publish(**{"VERSION": "9.9.9\n"})
        head = self.head()
        result = self.update("--yes")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("a disk may not be mounted", result.stdout + result.stderr)
        self.assertEqual(self.head(), head)


class AccountsNobodyNamed(Sandbox):
    def account(self, name, kind):
        self.harness_fakes("claude", "codex")
        (self.home / ".claude").mkdir()
        (self.home / ".claude/CLAUDE.md").write_text("mine\n")
        (self.home / ".codex").mkdir()
        (self.home / ".codex/AGENTS.md").write_text("mine\n")
        work = self.home / name
        work.mkdir()
        claude = "claude" in name
        (work / (".claude.json" if claude else "auth.json")).write_text("{}")
        rules = work / ("CLAUDE.md" if claude else "AGENTS.md")
        if kind == "latin1":
            rules.write_bytes(b"caf\xe9\n")
        elif kind in ("file 000", "folder 000"):
            rules.write_text("x\n")
            (rules if kind == "file 000" else work).chmod(0)
            self.addCleanup(work.chmod, 0o700)
        elif kind == "fifo":
            os.mkfifo(rules)
        elif kind == "socket":
            here = os.getcwd()
            os.chdir(work)
            with socket.socket(socket.AF_UNIX) as s:
                s.bind(rules.name)
            os.chdir(here)
        elif kind == "link to a fifo":
            os.mkfifo(work / "pipe")
            rules.symlink_to(work / "pipe")
        elif kind == "link loop":
            rules.symlink_to(rules.name)
        elif kind == "folder link into 000":
            shutil.rmtree(work)
            (self.root / "locked/in").mkdir(parents=True)
            work.symlink_to(self.root / "locked/in")
            (self.root / "locked").chmod(0)
            self.addCleanup((self.root / "locked").chmod, 0o700)
        return work

    def test_install_preview_and_doctor_never_fail_on_one(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores folder permissions")
        for name in (".claude-work", ".codex-work"):
            for kind in ("latin1", "file 000", "folder 000", "fifo", "socket", "link to a fifo", "link loop",
                         "folder link into 000"):
                with self.subTest(name=name, kind=kind):
                    self.setUp()
                    self.account(name, kind)
                    for args in ((), ("--dry-run",)):
                        result = self.install(*args, check=False)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertNotIn("Traceback", result.stderr)
                    result = self.mifal("doctor", check=False)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    if kind in ("latin1", "file 000", "folder 000"):
                        self.assertRegex(result.stdout, rf"left out: ~/\{name} \(")

    def test_doctor_finishes_on_your_own_rules_file_it_cannot_read(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores file permissions")
        for kind in ("unreadable", "latin1"):
            with self.subTest(kind):
                self.setUp()
                self.harness_fakes("claude")
                (self.home / ".claude").mkdir()
                rules = self.home / ".claude/CLAUDE.md"
                rules.write_text("mine\n")
                self.install()
                rules.chmod(0) if kind == "unreadable" else rules.write_bytes(b"caf\xe9\n")
                result = self.mifal("doctor", check=False)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIn("doctor: ", result.stdout)
                rules.chmod(0o644)


class HomesThatCannotBeRead(Plug):
    """Python 3.9 raises on is_file or is_symlink inside such a folder, where newer versions answer False."""

    def test_doctor_reports_without_a_traceback(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores folder permissions")
        for which in ("claude", "codex", "droid", "codex by key", "claude by link", "skipped", "claude default"):
            with self.subTest(which):
                self.setUp()
                self.harness_fakes("claude", "codex", "droid")
                (self.home / ".factory").mkdir()
                (self.home / ".factory/AGENTS.md").write_text("d\n")
                flags = []
                if which == "codex by key":
                    root = self.codex(hooks=False)
                elif which == "claude by link":
                    root = self.linked(".claude", self.home / ".factory/AGENTS.md")
                elif which == "skipped":
                    root = self.linked(".claude", self.shared())
                elif which == "claude default":
                    root = self.claude(rules="mine\n")
                    self.claude(".claude-work", rules="mine\n")
                    flags = ["--home", f"claude={self.home / '.claude-work'}"]
                else:
                    root = self.home / {"claude": ".claude", "codex": ".codex", "droid": ".factory"}[which]
                    root.mkdir(exist_ok=True)
                self.install(*flags)
                root.chmod(0)
                self.addCleanup(root.chmod, 0o700)
                result = self.doctor()
                self.assertNotIn("Traceback", result.stderr)
                self.assertIn("doctor: ", result.stdout)
                root.chmod(0o700)


class Printed(Plug):
    def outside(self):
        self.harness_fakes("claude")
        self.claude(rules="mine\n")
        away = other_filesystem(self)
        (away / "skills").mkdir()
        (self.home / ".agents").mkdir()
        (self.home / ".agents/skills").symlink_to(away / "skills")
        self.claude(".claude-second", rules="mine\n")
        return self.install("--allow-root-outside-home")

    def fix(self):
        return next(l for l in self.doctor().stdout.splitlines() if "fix:" in l and "install.sh" in l)

    def test_commands_carry_the_flag_an_outside_folder_needs(self):
        output = self.outside().stdout
        [command] = [l.strip() for l in output.splitlines() if l.startswith("  ") and "--home" in l]
        self.shell(command)
        skill = self.home / ".agents/skills/grilling/SKILL.md"
        skill.unlink()
        self.shell(self.command_in(self.fix()))
        self.assertTrue(skill.is_file())

    def test_an_edited_file_on_another_filesystem_is_moved_by_you(self):
        self.outside()
        skill = self.home / ".agents/skills/grilling/SKILL.md"
        skill.write_text("edited\n")
        fix = self.fix()
        self.assertNotIn("--overwrite-edits", fix)
        self.assertIn("grilling/SKILL.md out of the way", fix)
        shutil.move(skill, self.root / "kept")
        self.shell(self.command_in(fix))
        self.assertNotIn("FAIL", self.doctor().stdout)


class LowOnes(Plug):
    def test_a_block_no_install_wrote_is_removed_by_the_way_printed(self):
        self.harness_fakes("claude")
        rules = self.claude(rules="mine\n") / "CLAUDE.md"
        self.install()
        left = rules.read_text()
        self.clone_mifal("uninstall")
        rules.write_text(left)
        result = self.install("--overwrite-edits", check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("delete the lines from mifal:begin to mifal:end, then run again", result.stdout)
        self.assertIn("no install here recorded", result.stdout)
        self.assertNotIn("cannot write", result.stdout)
        self.assertNotIn("--overwrite-edits", result.stdout)
        self.assertEqual(rules.read_text(), left)
        rules.write_text(re.sub(r"(?ms)^<!-- mifal:begin.*?mifal:end -->\n", "", left))
        self.install()

    def test_the_command_for_a_skipped_agent_carries_the_flag_a_linked_skills_folder_needs(self):
        self.harness_fakes("claude", "droid")
        claude = self.claude(rules="mine\n")
        away = self.root / "away"
        away.mkdir()
        (claude / "skills").symlink_to(away)
        (self.home / ".factory").mkdir()
        (self.home / ".factory/AGENTS.md").symlink_to(self.shared())
        result = self.install("--allow-root-outside-home")
        line = next(l for l in result.stdout.splitlines() if l.startswith("Not wired"))
        (self.home / ".factory/AGENTS.md").unlink()
        (self.home / ".factory/AGENTS.md").write_text("droid\n")
        self.shell(self.command_in(line))

    def test_a_rules_file_of_a_served_account_that_cannot_be_read_stops_with_its_name(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores file permissions")
        files = (".claude/CLAUDE.md", ".codex/AGENTS.md", ".factory/AGENTS.md")
        for name, kind, installed in itertools.product(files, ("latin1", "unreadable"), (False, True)):
            with self.subTest(name=name, kind=kind, installed=installed):
                self.setUp()
                self.harness_fakes("claude", "codex", "droid")
                for other in files:
                    (self.home / other).parent.mkdir()
                    (self.home / other).write_text("mine\n")
                if installed:
                    self.install()
                rules = self.home / name
                rules.write_bytes(b"caf\xe9\n") if kind == "latin1" else rules.chmod(0)
                before = os.lstat(rules).st_mtime_ns
                for args in ((), ("--dry-run",)):
                    result = self.install(*args, check=False)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertIn(f"~/{name} ", result.stdout)
                    self.assertIn("Nothing was written", result.stdout)
                self.assertEqual(os.lstat(rules).st_mtime_ns, before)

    def test_your_skill_left_in_the_backup_is_named_when_claude_stops_being_served(self):
        self.harness_fakes("claude", "droid")
        (self.home / ".factory").mkdir()
        (self.home / ".factory/AGENTS.md").write_text("d\n")
        claude = self.linked(".claude", self.home / ".factory/AGENTS.md")
        (claude / "skills/tdd").mkdir(parents=True)
        (claude / "skills/tdd/SKILL.md").write_text("MY TDD\n")
        self.install()
        (claude / "CLAUDE.md").unlink()
        (claude / "CLAUDE.md").symlink_to(self.shared())
        line = next(l for l in self.install().stdout.splitlines() if l.startswith("Not wired: Claude Code"))
        self.assertRegex(line, r"~/\.claude/skills/tdd is saved in ~/\.agents/mifal/backup/")

    def test_account_names_match_copies_as_whole_words_and_claude_needs_a_sign_of_use(self):
        self.harness_fakes("claude")
        self.claude(rules="mine\n")
        for name in ("gold", "household", "work-old", "bak", "work.copy", "mem"):
            root = self.home / f".claude-{name}"
            root.mkdir()
            (root / "settings.json").write_text("{}")
            if name != "mem":
                (root / ".claude.json").write_text("{}")
        output = self.install().stdout
        [left] = [l for l in output.splitlines() if "left out" in l]
        for name in ("work-old", "bak", "work.copy"):
            self.assertIn(f"~/.claude-{name} ", left)
        for name in ("gold", "household"):
            self.assertIn(f"  ~/.claude-{name}:", output)
        self.assertNotIn(".claude-mem", output)

    def test_a_config_edited_after_a_killed_upgrade_does_not_block_the_next_install(self):
        self.harness_fakes("codex", "claude")
        self.claude(rules="mine\n")
        codex = self.codex(config='model = "mine"\n', hooks=False)
        self.install()
        self.release("9.9.9")
        (self.clone / "guide/AGENTS.md").write_text("another guide\n")
        self.assertEqual(self.install(check=False, **CRASH).returncode, 70)
        config = codex / "config.toml"
        config.write_text(config.read_text().replace("another guide", "my words"))
        self.clone_mifal("uninstall")
        saved = [p.read_text() for p in (self.home / ".agents/mifal-saved").rglob("config.toml*")]
        self.assertIn('model = "mine"\n', saved)
        result = self.install("--dry-run", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
