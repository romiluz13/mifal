"""Start and implement say only what is so: how a read happened, what was done, and in which repository."""
import os
import shutil
import subprocess
import sys
import time
import unittest

from flow_env import READ_ENTRY, Env
from test_flow_claims import START, Case


class Repairs(Case):
    def build(self, env, *record, **kw):
        self.have(env, "implement", "tdd", record=record)
        return env.flow("done", "implement", *env.implemented(), *record, **kw)

    def nothing_done(self, env, check, *record, **kw):
        self.have(env, "implement", "tdd", record=record)
        return env.flow("done", "implement", "--no-behaviour", "docs only", "--check", check, *record, **kw)

    def test_start_read_does_not_say_a_skill_tool_read_it(self):
        env = self.env()
        self.ok(self.stated(env))
        self.assertRegex(env.text(), r"ask-matt/SKILL.md .* named at start by the agent")
        self.assertNotIn("skill tool", env.text())

    def test_nothing_done_after_an_outside_git_start_does_not_close(self):
        env = self.env(git=False)
        record = ("--record", str(env.out / "flow.md"))
        work = self.env()
        time.sleep(1.1)
        self.ok(env.flow(*START, "--single", "s", "--stated", "make add return the sum", "--source",
                         str(env.repo / "request.md"), *READ_ENTRY, *record))
        refused = self.nothing_done(env, work.run("check", "true"), *record, cwd=work.repo)
        self.assertIn("nothing is committed", refused.stderr)

    def test_committing_what_was_already_there_is_not_work(self):
        env = self.env()
        env.git("update-ref", "-d", "HEAD")
        self.ok(self.stated(env))
        env.commit("first")
        refused = self.nothing_done(env, env.run("check", "true"))
        self.assertIn("nothing is committed", refused.stderr)

    def test_work_after_an_unborn_start_closes(self):
        env = self.env()
        env.git("update-ref", "-d", "HEAD")
        self.ok(self.stated(env))
        env.commit("first")
        self.ok(self.build(env))
        self.ok(env.gate())

    @unittest.skipIf(os.geteuid() == 0, "root reads any file")
    def test_an_unreadable_untracked_file_is_named_not_fatal(self):
        env = self.env()
        log = env.write("server.log", "x\n")
        log.chmod(0)
        self.addCleanup(lambda: log.exists() and log.chmod(0o644))
        self.ok(self.stated(env))
        self.ok(env.flow())
        log.chmod(0o644)
        self.have(env, "implement", "tdd")
        flags = env.implemented()
        env.git("rm", "-q", "--cached", "server.log")
        env.git("commit", "-qm", "leave it out")
        flags[5] = env.check_run("again")
        self.assertIn("server.log", self.ok(env.flow("done", "implement", *flags)))

    def test_a_renamed_repository_folder_still_closes(self):
        env = self.env()
        self.ok(env.flow(*START, *READ_ENTRY, "--read", "grilling"))
        decisions = env.out / "decisions.md"
        decisions.write_text("- use + | source: request | cost: none | reversible: yes\n")
        self.ok(env.flow("done", "grilling", "--self-settled", str(decisions), "--away", "nobody is here"))
        self.ok(env.flow("branch", "no", "--reason", "one function"))
        self.have(env, "implement", "tdd")
        moved = env.tmp / "renamed"
        env.repo.rename(moved)
        env.repo = moved
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.ok(env.gate())

    def test_a_folder_left_where_a_worktree_was_changes_no_verdict(self):
        a = self.env()
        a.write(".gitignore", "__pycache__/\n.team/\n")
        a.commit("ignore")
        linked = a.tmp / "linked"
        a.git("worktree", "add", "-q", "-b", "work", str(linked))
        (a.repo / ".team").mkdir()
        record = ("--record", str(a.repo / ".team" / "state.md"))
        self.ok(self.stated(a, *record, cwd=linked))
        self.have(a, "implement", "tdd", record=record, cwd=linked)
        first, a.repo = a.repo, linked
        a.out = first / ".team"
        flags = a.implemented()
        a.repo = first
        self.ok(a.flow("done", "implement", *flags, *record, cwd=first))
        a.git("worktree", "remove", "--force", str(linked))
        linked.mkdir()
        self.ok(a.gate(first / ".team" / "state.md"))


class RunRefusal(Case):
    def test_a_repository_with_no_commit_gets_one_line_and_a_repair(self):
        env = self.env()
        env.git("update-ref", "-d", "HEAD")
        out = subprocess.run([sys.executable, "-B", str(env.scripts / "validate_contracts.py"), "run", "--out",
                              str(env.out / "r.json"), "--", "true"], cwd=env.repo, capture_output=True, text=True,
                             env=env.environment)
        self.assertEqual(out.returncode, 125)
        self.assertEqual(len(out.stderr.strip().splitlines()), 1)
        fix = out.stderr.strip().split(" | fix: ")[1]
        subprocess.run(fix, shell=True, cwd=env.repo, check=True, env=env.environment)
        self.assertFalse((env.out / "r.json").exists())
        env.run("r", "true")


if __name__ == "__main__":
    unittest.main()
