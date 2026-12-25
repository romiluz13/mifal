"""A repository in which a checkout changes a file's bytes, or leaves files out: what `git status` calls clean is no uncommitted edit."""
import sys
import unittest

from flow_routes import Routes
from test_flow_place import Placed

BODIES = "implement,tdd,code-review,retro,writing-for-agents"
SMALL = ["--single", "one function", "--stated", "make add return the sum", "--source", "chat", "--read", BODIES]


def crlf(env):
    env.write(".gitattributes", "*.bat text eol=crlf\n")
    (env.repo / "go.bat").write_bytes(b"echo a\r\necho b\r\n")


def written_with_crlf(env):
    """A checkout would write LF here; an editor wrote CRLF, and Git calls that clean too."""
    env.write(".gitattributes", "*.bat text eol=lf\n")
    (env.repo / "go.bat").write_bytes(b"echo a\r\necho b\r\n")


def filtered(env):
    """How Git LFS and git-crypt store a file: a clean and a smudge program."""
    env.git("config", "filter.up.clean", "tr a-z A-Z")
    env.git("config", "filter.up.smudge", "tr A-Z a-z")
    env.write(".gitattributes", "*.bat filter=up\n")
    env.write("go.bat", "echo a\n")


def mode(env):
    env.git("config", "core.fileMode", "false")
    env.write("go.bat", "echo a\n")


KINDS = {"eol=crlf": crlf, "written with CRLF": written_with_crlf, "a clean and smudge filter": filtered, "core.fileMode=false": mode}


class CheckoutBytes(Routes):
    def repository(self, kind):
        env = self.env()
        KINDS[kind](env)
        env.commit(kind)
        if kind == "core.fileMode=false":
            (env.repo / "go.bat").chmod(0o755)
        self.assertEqual(env.git("status", "--porcelain"), "")
        return env

    def test_a_build_closes(self):
        for kind in KINDS:
            with self.subTest(kind):
                env = self.repository(kind)
                self.start(env, "build", *SMALL)
                self.ok(env, "done", "implement", *env.implemented())
                self.ok(env, "findings", self.findings(env))
                self.ok(env, "done", "review")
                check = env.repo / ".mifal" / "check.json"
                self.finished(env, self.ok(env, "done", "retro", "--smooth", "the diff", "--met", f"sum: {check}"))

    def test_a_fix_closes_after_a_finding(self):
        env = self.repository("eol=crlf")
        self.fixed(env)
        self.ok(env, "findings", self.findings(env, "- F1 | calc.py:1 | no docstring | unclear"))
        env.write("calc.py", 'def add(a, b):\n    """The sum."""\n    return a + b\n')
        env.commit("docstring")
        self.ok(env, "rule", "F1", "upheld", "true", "--fix", env.git("rev-parse", "HEAD"))
        self.ok(env, "findings", self.findings(env, name="second.md"))
        check = env.run("after", sys.executable, "-B", "-c", "import test_calc, test_add")
        self.ok(env, "done", "review", "--check", check)
        self.ok(env, "done", "regression", *self.again(env))

    def test_a_sparse_checkout_closes_a_build_and_a_deleted_file_is_named(self):
        env = self.env()
        env.write("keep/k.txt", "k\n")
        env.write("big/b.txt", "b\n")
        env.commit("two folders")
        env.git("sparse-checkout", "set", "keep", "docs")
        self.assertFalse((env.repo / "big").exists())
        self.start(env, "build", *SMALL)
        runs = env.implemented()
        (env.repo / "keep/k.txt").unlink()
        said = self.no(env, "tracked files hold uncommitted changes: keep/k.txt | fix", "done", "implement", *runs)
        self.assertNotIn("big", said)
        env.git("checkout", "-q", "--", "keep/k.txt")
        self.ok(env, "done", "implement", *runs[:-1], env.check_run("again"))
        self.ok(env, "findings", self.findings(env))
        self.ok(env, "done", "review")
        self.finished(env, self.ok(env, "done", "retro", "--smooth", "the diff", "--met",
                                   f"sum: {env.repo / '.mifal' / 'again.json'}"))

    def test_an_edit_of_such_a_file_is_refused_until_it_is_committed(self):
        for kind in KINDS:
            with self.subTest(kind):
                env = self.repository(kind)
                self.start(env, "build", *SMALL)
                runs = env.implemented()
                with (env.repo / "go.bat").open("ab") as file:
                    file.write(b"echo c\r\n" if "CRLF" in kind or "crlf" in kind else b"echo c\n")
                loose = env.check_run("loose")
                self.no(env, "tracked files hold uncommitted changes: go.bat", "done", "implement", *runs[:-1], loose)
                env.commit("the edit, unchanged since the run")
                self.no(env, "ran on an older commit", "done", "implement", *runs[:-1], loose)
                self.ok(env, "done", "implement", *runs[:-1], env.check_run("whole"))

    def test_a_run_beside_an_edit_proves_nothing_once_the_edit_is_committed(self):
        env = self.repository("eol=crlf")
        self.start(env, "build", *SMALL)
        self.ok(env, "done", "implement", *env.implemented())
        self.ok(env, "findings", self.findings(env))
        self.ok(env, "done", "review")
        with (env.repo / "go.bat").open("ab") as file:
            file.write(b"echo c\r\n")
        loose = env.check_run("loose")
        env.git("checkout", "-q", "--", "go.bat")
        self.no(env, "in no commit", "done", "retro", "--smooth", "the diff", "--met", f"sum: {loose}")


class Removed(Placed):
    def env(self):
        env = super().env()
        crlf(env)
        env.commit("go.bat")
        return env

    def test_a_check_made_in_a_worktree_that_is_gone_still_counts(self):
        env = self.reviewed_team()
        self.merge(env)
        env.git("worktree", "remove", "--force", str(self.wt))
        self.ok(self.retro(env, env.out / "check.json"))


if __name__ == "__main__":
    unittest.main()
