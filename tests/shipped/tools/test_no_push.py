"""The push lock as a program: what a worker's Git answers when it was started through tools/no-push.sh.

Nothing here pushes. `git remote get-url --push` prints the address a push would use.
"""
import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "tools" / "no-push.sh"
LOCK = "mifal-push-is-the-leads:"
# Two remotes a user's own rules rewrite, one that needs no rule, one with two addresses, one with a space, and one
# that holds quotes and shell words, since the script evaluates what it reads.
REMOTES = {
    "origin": ["https://example.invalid/acme/app.git"],
    "mirror": ["https://mirror.invalid/acme/app.git"],
    "plain": ["git@plain.invalid:acme/app.git"],
    "both": ["https://one.invalid/a.git", "https://two.invalid/b.git"],
    "disk": ["../bare copy.git"],
    "marks": ["../it's $HOME `id`; \\n.git"],
}
USER_RULES = (("url.ssh://git@example.invalid/.insteadOf", "https://example.invalid/"),
              ("url.git@mirror.invalid:.pushInsteadOf", "https://mirror.invalid/"))


class NoPushTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.repo = self.tmp / "repo"
        self.env = {"HOME": str(self.tmp), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                    "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"}
        self.plain(self.tmp, "init", "-q", "-b", "main", str(self.repo))
        self.plain(self.repo, "commit", "-q", "--allow-empty", "-m", "start")

    def plain(self, cwd, *args, env=None):
        """Git as the lead has it, without the lock."""
        return subprocess.run(["git", *args], cwd=cwd, env=env or self.env, check=True, capture_output=True,
                              text=True).stdout

    def add_remotes(self):
        for name, urls in REMOTES.items():
            self.plain(self.repo, "remote", "add", name, urls[0])
            for url in urls[1:]:
                self.plain(self.repo, "config", "--add", f"remote.{name}.url", url)
        for key, value in USER_RULES:
            self.plain(self.repo, "config", "--global", key, value)

    def locked(self, script, env=None):
        """`script` run by sh, started through the lock."""
        return subprocess.run(["sh", str(SCRIPT), "sh", "-c", script], cwd=self.repo, env=env or self.env,
                              capture_output=True, text=True, timeout=60)

    def push_addresses(self, name, env=None):
        done = self.locked(f"git remote get-url --push --all {shlex.quote(name)}", env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.split("\n")[:-1]

    def test_every_remote_answers_with_the_lock_name_whatever_rules_rewrite_its_address(self):
        self.add_remotes()
        self.assertEqual(self.plain(self.repo, "remote", "get-url", "--push", "mirror").strip(),
                         "git@mirror.invalid:acme/app.git", "the user's own rule is in force without the lock")
        for name, urls in REMOTES.items():
            with self.subTest(remote=name):
                answers = self.push_addresses(name)
                self.assertEqual(len(answers), len(urls))
                for answer in answers:
                    self.assertTrue(answer.startswith(LOCK), answer)

    def test_a_fetch_address_is_what_it_was(self):
        self.add_remotes()
        for name in REMOTES:
            with self.subTest(remote=name):
                self.assertEqual(self.locked(f"git remote get-url {name}").stdout,
                                 self.plain(self.repo, "remote", "get-url", name))

    def test_pairs_already_in_the_environment_stay_and_the_lock_still_holds(self):
        self.add_remotes()
        env = dict(self.env, GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="user.nickname", GIT_CONFIG_VALUE_0="first",
                   GIT_CONFIG_KEY_1="user.motto", GIT_CONFIG_VALUE_1="second value")
        done = self.locked("git config user.nickname; git config user.motto", env)
        self.assertEqual(done.stdout, "first\nsecond value\n", done.stderr)
        for name in REMOTES:
            with self.subTest(remote=name):
                self.assertTrue(all(a.startswith(LOCK) for a in self.push_addresses(name, env)))

    def test_a_commit_and_a_local_merge_pass(self):
        self.add_remotes()
        done = self.locked("git switch -q -c side && git commit -q --allow-empty -m side && git switch -q main "
                           "&& git merge -q --no-ff -m merged side && git log -1 --format=%s")
        self.assertEqual((done.returncode, done.stdout), (0, "merged\n"), done.stderr)

    def test_with_no_remote_nothing_is_locked(self):
        done = self.locked("echo ${GIT_CONFIG_COUNT:-none}; git remote add later ../later.git "
                           "&& git remote get-url --push later")
        self.assertEqual((done.returncode, done.stdout), (0, "none\n../later.git\n"), done.stderr)

    def test_the_command_gets_no_variable_of_the_script_and_the_callers_own_unchanged(self):
        self.add_remotes()
        show = 'echo "${url-unset}|${remote-unset}|${n-unset}"'
        self.assertEqual(self.locked(show).stdout, "unset|unset|unset\n")
        env = dict(self.env, url="the caller's url", remote="kept", n="41")
        self.assertEqual(self.locked(show, env).stdout, "the caller's url|kept|41\n")
        added = self.locked("env").stdout.split("\n")
        plain = subprocess.run(["sh", "-c", "env"], cwd=self.repo, env=self.env, capture_output=True,
                               text=True, check=True).stdout.split("\n")
        self.assertEqual({line.split("=")[0] for line in set(added) - set(plain) if not line.startswith("GIT_CONFIG_")},
                         set())

    def test_an_empty_address_locks_no_other(self):
        self.plain(self.repo, "remote", "add", "origin", "https://example.invalid/acme/app.git")
        self.plain(self.repo, "config", "remote.hollow.url", "")
        done = self.locked("git remote add later ../later.git && git remote get-url --push later")
        self.assertEqual(done.stdout, "../later.git\n", done.stderr)

    def test_the_command_gets_its_arguments_and_gives_its_exit_status(self):
        done = subprocess.run(["sh", str(SCRIPT), "sh", "-c", 'printf "%s|" "$@"; exit 7', "sh", "two words", "*"],
                              cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout), (7, "two words|*|"), done.stderr)


if __name__ == "__main__":
    unittest.main()
