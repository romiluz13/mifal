import errno
import fcntl
import os
import signal
import subprocess
import time
import unittest

from support import Sandbox, changed, snapshot

REFUSED = "another mifal run is changing this install"


class OneRunAtATime(Sandbox):
    """Run A is held after its first write; anything started meanwhile must leave it alone."""

    def setUp(self):
        super().setUp()
        journal = self.clone / "lib/mifal/journal.py"
        hook = '''def _fault(point: str) -> None:
    held = os.environ.get("MIFAL_TEST_HOLD")
    if held and point == "after-write":
        Path(held + ".reached").touch()
        while not os.path.exists(held + ".go"):
            __import__("time").sleep(0.02)
'''
        text = journal.read_text()
        self.assertEqual(text.count("def _fault(point: str) -> None:\n"), 1)
        journal.write_text(text.replace("def _fault(point: str) -> None:\n", hook))
        self.hold = self.root / "hold"

    def held(self, *args):
        """A run of the clone's mifal, stopped in the middle of writing until release() lets it go."""
        log = open(self.root / "held.log", "w")
        self.addCleanup(log.close)
        process = subprocess.Popen(["/bin/bash", str(self.clone / "bin/mifal"), *args], cwd=self.root,
                                   env=self.env(MIFAL_TEST_HOLD=str(self.hold)), stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT)

        def stop():
            if process.poll() is None:
                process.kill()
                process.wait()

        self.addCleanup(stop)
        deadline = time.monotonic() + 60
        while not os.path.exists(f"{self.hold}.reached"):
            if process.poll() is not None or time.monotonic() > deadline:
                self.fail("the held run never got to its first write:\n" + (self.root / "held.log").read_text())
            time.sleep(0.02)
        return process

    def release_held(self, process):
        (self.root / "hold.go").touch()
        self.assertEqual(process.wait(timeout=120), 0, (self.root / "held.log").read_text())

    def assert_refused(self, *args):
        before = snapshot(self.home)
        result = self.clone_mifal(*args, check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(REFUSED, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(changed(before, snapshot(self.home)), set(), args)

    def test_a_second_run_cannot_roll_back_a_first_install_that_is_still_writing(self):
        self.their_grilling()
        before = snapshot(self.home)
        first = self.held("install")
        self.assert_refused("install")
        self.assert_refused("uninstall")
        self.assert_refused("update")
        self.release_held(first)
        self.assertEqual(self.manifest()["state"], "complete")
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_a_shared_lock_of_another_program_is_not_called_a_mifal_run(self):
        fd = os.open(self.home, os.O_RDONLY)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_SH)
        before = snapshot(self.home)
        result = self.clone_mifal("install", check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("another program holds a lock on your home folder", result.stderr)
        self.assertNotIn(REFUSED, result.stderr)
        self.assertEqual(changed(before, snapshot(self.home)), set())

    def test_dry_runs_doctor_version_and_flow_are_not_blocked(self):
        self.install()
        self.release("0.99.0", **{"SKILL.md": "grilling 0.99.0\n"})
        first = self.held("install")
        for args in (("install", "--dry-run"), ("uninstall", "--dry-run"), ("doctor",), ("version",),
                     ("flow", "--help")):
            result = self.clone_mifal(*args, check=False)
            self.assertNotIn(REFUSED, result.stdout + result.stderr, args)
            self.assertNotIn("Traceback", result.stderr, args)
        self.release_held(first)

    def test_a_killed_run_leaves_no_lock_behind(self):
        self.their_grilling()
        before = snapshot(self.home)
        first = self.held("install")
        first.send_signal(signal.SIGKILL)
        first.wait()
        result = self.install(check=False)
        self.assertIn("Rolled back. Run the installer again to install.", result.stdout, result.stderr)
        self.assertEqual(snapshot(self.home), before)
        self.install()

    def test_a_process_a_run_leaves_behind_does_not_keep_the_lock(self):
        pid = self.root / "left.pid"
        self.fake("herdr", f'if [ "$1" = "--version" ]; then echo "herdr 0.9.5"; fi\n'
                           f'[ -e "{pid}" ] || {{ sleep 60 >/dev/null 2>&1 & echo $! > "{pid}"; }}')
        self.addCleanup(lambda: pid.exists() and os.kill(int(pid.read_text()), signal.SIGKILL))
        self.install()
        os.kill(int(pid.read_text()), 0)
        self.install()

    def test_a_home_whose_filesystem_cannot_lock_is_still_served(self):
        entry = self.clone / "lib/mifal_cli.py"
        text = entry.read_text()
        hook = '''import fcntl


def _no_locks(*_):
    number = int(os.environ["MIFAL_TEST_FLOCK_ERRNO"])
    raise OSError(number, os.strerror(number))


fcntl.flock = _no_locks

sys.path.insert'''
        entry.write_text(text.replace("sys.path.insert", hook, 1))
        for number in (errno.ENOTSUP, errno.EOPNOTSUPP, errno.EBADF, errno.ENOLCK, errno.EINVAL):
            with self.subTest(error=errno.errorcode[number]):
                self.install(MIFAL_TEST_FLOCK_ERRNO=str(number))
                self.mifal("uninstall", MIFAL_TEST_FLOCK_ERRNO=str(number))


if __name__ == "__main__":
    unittest.main()
