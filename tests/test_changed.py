import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import PYTHON, REPO, git

sys.path.insert(0, str(Path(__file__).resolve().parent))
import changed_tests  # noqa: E402
import run_files  # noqa: E402

ALWAYS = ("test_readme", "test_content")
SHIPPED = ("tests/shipped/team-lead", "tests/shipped/stewardship", "tests/shipped/tools", "tests/shipped/herdr_adapter")
ODD = ("with space.md", "new\nline.txt", "-leading-dash", "tab\there", 'quote".txt', "back\\slash", "ünï.txt")
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "t",
           "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}


class Disposable(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mifal-changed-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, True)
        patch = mock.patch.dict(os.environ, GIT_ENV)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *args):
        return git(["git", "-C", self.repo, *args]).stdout.strip()

    def write(self, rel, text="x\n"):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message="c"):
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", message)
        return self.git("rev-parse", "HEAD")


class ChangeSet(Disposable):
    """Every path a builder touched since BASE counts: committed, staged, unstaged and untracked."""

    def setUp(self):
        super().setUp()
        self.repo = self.root / "repo"
        git(["git", "init", "-q", self.repo])
        self.write("kept.txt")
        self.write("old.txt", "a file long enough to be seen as the same file after a rename\n" * 4)
        self.write("gone.txt")
        self.write("edited.txt")
        self.base = self.commit("base")

    def paths(self):
        return set(changed_tests.change_set(self.repo, self.base))

    def test_no_changes_is_empty(self):
        self.assertEqual(self.paths(), set())

    def test_each_of_the_four_sources_counts(self):
        self.write("committed.txt")
        self.commit()
        self.write("staged.txt")
        self.git("add", "staged.txt")
        self.write("edited.txt", "now different\n")
        self.write("untracked.txt")
        self.assertEqual(self.paths(), {"committed.txt", "staged.txt", "edited.txt", "untracked.txt"})

    def test_odd_file_names_come_through_whole(self):
        for i, name in enumerate(ODD):
            self.write(name)
            if i % 2:
                self.git("add", "--", name)
        self.assertEqual(self.paths(), set(ODD))

    def test_a_committed_rename_counts_both_sides(self):
        self.git("mv", "old.txt", "new.txt")
        self.commit()
        self.assertEqual(self.paths(), {"old.txt", "new.txt"})

    def test_a_staged_rename_counts_both_sides(self):
        self.git("mv", "old.txt", "new.txt")
        self.assertEqual(self.paths(), {"old.txt", "new.txt"})

    def test_deletions_count_committed_or_not(self):
        self.git("rm", "-q", "gone.txt")
        self.commit()
        (self.repo / "kept.txt").unlink()
        self.assertEqual(self.paths(), {"gone.txt", "kept.txt"})

    def test_committed_changes_are_measured_from_the_merge_base(self):
        self.git("checkout", "-q", "-b", "work")
        self.write("mine.txt")
        self.commit()
        self.git("checkout", "-q", self.base)
        self.write("theirs.txt")
        later = self.commit()
        self.git("checkout", "-q", "work")
        self.assertEqual(set(changed_tests.change_set(self.repo, later)), {"mine.txt"})

    def test_ignored_files_do_not_count(self):
        self.write(".gitignore", "*.pyc\n")
        self.commit()
        self.write("cache.pyc")
        self.assertEqual(self.paths(), {".gitignore"})


class Selection(unittest.TestCase):
    """A mapping narrows only where the tests that read a path are known; anything else runs wider."""

    def setUp(self):
        self.repo = REPO

    def select(self, *paths):
        return changed_tests.select(paths, self.repo)

    def assertNarrow(self, choice):
        self.assertEqual((choice.tests, choice.shipped), (ALWAYS, ()))

    def assertTestsOnly(self, choice):
        self.assertEqual((choice.tests, choice.shipped), (changed_tests.ALL, ()))

    def assertEverything(self, choice):
        self.assertEqual((choice.tests, choice.shipped), (changed_tests.ALL, SHIPPED))

    def project_without_test_content(self):
        repo = Path(tempfile.mkdtemp(prefix="mifal-changed-")).resolve()
        self.addCleanup(shutil.rmtree, repo, True)
        (repo / "tests").mkdir()
        (repo / "tests" / "test_readme.py").write_text("")
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "--no-verify", "-m", "c"]):
            git(["git", "-C", repo, *args], env={**os.environ, **GIT_ENV})
        return repo

    def test_no_changes_still_runs_the_readme_and_content_tests(self):
        self.assertNarrow(self.select())

    def test_a_docs_only_change_adds_nothing(self):
        self.assertNarrow(self.select("CHANGELOG.md", "MAINTAINING.md", "docs/adr/0001-one-installer.md"))

    def test_a_docs_only_name_inside_another_folder_is_not_docs(self):
        self.assertEverything(self.select("skills/team-lead/CHANGELOG.md"))
        self.assertEverything(self.select("docs/TRUST.md"))

    def test_a_changed_test_module_runs_all_of_tests_because_modules_import_each_other(self):
        for path in ("tests/test_content.py", "tests/support.py", "tests/helpers/readme_writes.py"):
            self.assertTestsOnly(self.select(path))

    def test_the_runner_itself_runs_everything(self):
        self.assertEverything(self.select("tests/run.sh"))
        self.assertEverything(self.select("tests/run_files.py"))

    def test_validator_and_tools_changes_reach_their_consumers(self):
        for path in ("skills/team-lead/scripts/validate_contracts.py", "tools/review-snapshot.py",
                     "tools/herdr_adapter/lead.py", "skills/tdd/SKILL.md"):
            self.assertEverything(self.select(path))

    def test_a_changed_shipped_suite_runs_the_shipped_suites(self):
        self.assertEverything(self.select("tests/shipped/tools/test_review_snapshot.py"))

    def test_an_unknown_path_runs_everything(self):
        for path in ("lib/mifal/install.py", ".github/workflows/test.yml", "new-top-level-thing", "-leading-dash",
                     "new\nline.md"):
            self.assertEverything(self.select(path))

    def test_the_widest_path_wins(self):
        self.assertEverything(self.select("CHANGELOG.md", "tests/test_content.py", "lib/mifal/cli.py"))
        self.assertTestsOnly(self.select("CHANGELOG.md", "tests/test_content.py"))

    def test_a_deleted_selected_test_widens_rather_than_finding_nothing(self):
        self.repo = self.project_without_test_content()
        self.assertEverything(self.select("CHANGELOG.md"))
        self.assertEverything(self.select())

    def test_a_missing_always_run_test_widens_even_when_all_of_tests_is_selected(self):
        self.repo = self.project_without_test_content()
        self.assertEverything(self.select("tests/test_other.py"))

    def test_any_deleted_file_under_tests_widens_to_everything(self):
        choice = self.select("tests/helpers/never_existed.py")
        self.assertEverything(choice)
        self.assertIn("tests/helpers/never_existed.py", "\n".join(choice.reasons))

    def test_the_shipped_suites_are_the_ones_the_full_run_runs(self):
        loops = re.findall(r"for dir in ([^;]+); do", (REPO / "tests" / "run.sh").read_text())
        self.assertEqual([tuple(loop.split()) for loop in loops if "$" not in loop], [SHIPPED])
        self.assertEqual(changed_tests.SHIPPED, SHIPPED)

    def test_every_path_gets_a_reason(self):
        choice = self.select("CHANGELOG.md", "tests/test_content.py", "lib/mifal/cli.py")
        said = "\n".join(choice.reasons)
        for path in ("CHANGELOG.md", "tests/test_content.py", "lib/mifal/cli.py"):
            self.assertIn(path, said)


class DocsConsumers(unittest.TestCase):
    """A docs-only path may narrow the run only while no code outside test_readme and test_content reads it."""

    READERS = {"tests/test_readme.py", "tests/test_content.py", "tests/helpers/readme_writes.py",
               "tests/changed_tests.py", "tests/test_changed.py"}
    NAMES_ONLY = {("README.md", "tests/test_update.py"): "copies a disposable clone's README into a commit",
                  ("MAINTAINING.md", "maint/upstream.py"): "prints the file's name",
                  ("MAINTAINING.md", ".github/workflows/upstream.yml"): "prints the file's name",
                  ("docs/INSTALL.md", "tests/test_homes.py"): "a docstring",
                  ("README.md", "tests/shipped/team-lead/test_reading_budget.py"): "names READMEs inside team-lead",
                  ("README.md", "tests/shipped/herdr_adapter/test_cli.py"): "reads the adapter's own README",
                  ("README.md", "tests/test_starters.py"): "reads the starters' own README",
                  ("README.md", "tests/test_upstream.py"): "writes a README into a fixture skill"}

    def code(self):
        files = subprocess.run(["git", "-C", str(REPO), "ls-files", "--cached", "--others", "--exclude-standard",
                                "-z"], capture_output=True, check=True).stdout.decode().split("\0")
        return [p for p in files if p and (p.endswith((".py", ".sh", ".yml")) or p.startswith("bin/"))
                and (REPO / p).is_file()]

    def docs(self):
        files = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z", "--", *changed_tests.DOCS,
                                *changed_tests.DOCS_FOLDERS], capture_output=True, check=True).stdout.decode()
        return [p for p in files.split("\0") if p]

    def test_the_repository_records_no_symlink_or_submodule(self):
        recorded = changed_tests.recorded(REPO, "HEAD")
        self.assertEqual(sorted(p for p, kinds in recorded.items() if any(m in ("120000", "160000") for m, _ in kinds)
                                or p == ".gitmodules"), [],
                         "a recorded symlink or submodule makes every tests/run.sh --changed run wide, since a reader "
                         "can reach a docs file by another path: keep the tree plain, or accept wide runs")

    def test_no_other_code_reads_a_docs_only_file(self):
        docs = self.docs()
        self.assertIn("CHANGELOG.md", docs)
        self.assertIn("docs/adr/0001-one-installer.md", docs)
        code = {p: (REPO / p).read_text(encoding="utf-8", errors="replace") for p in self.code()}
        found = []
        for doc in docs:
            name = "/".join(Path(doc).parts[-2:])
            for path, text in code.items():
                if path not in self.READERS and name in text and (name, path) not in self.NAMES_ONLY:
                    found.append(f"{path} names {doc}")
        self.assertEqual(found, [], "a docs-only file has a new reader: map it in tests/changed_tests.py, "
                                    "or show the reader ignores its content")


class NotPlain(Disposable):
    """A docs path narrows the run only while it is a plain file that no symlink reaches, in a repository whose
    every change Git can see: no submodules."""

    def setUp(self):
        super().setUp()
        self.repo = self.root / "repo"
        git(["git", "init", "-q", self.repo])
        for name in ("tests/test_readme.py", "tests/test_content.py", "lib/code.py", "docs/adr/a.md"):
            self.write(name)

    def choose(self, base):
        return changed_tests.select(changed_tests.change_set(self.repo, base), self.repo, base)

    def assertEverything(self, choice):
        self.assertEqual((choice.tests, choice.shipped), (changed_tests.ALL, SHIPPED), choice.reasons)

    def assertNarrow(self, choice):
        self.assertEqual((choice.tests, choice.shipped), (ALWAYS, ()), choice.reasons)

    def linked(self, *links):
        for link, target in links:
            (self.repo / link).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(target, self.repo / link)
        base = self.commit()
        self.write("docs/adr/a.md", "edited\n")
        return self.choose(base)

    def test_a_plain_repository_stays_narrow(self):
        self.assertNarrow(self.linked())

    def test_any_recorded_symlink_runs_everything(self):
        cases = {"root-dot": [("alias", ".")], "root-parent": [("lib/alias", "..")],
                 "chain-root": [("alias", "second"), ("second", ".")], "unrelated": [("lib/alias.py", "code.py")],
                 "review 202's TRUST.md": [("docs/TRUST.md", "adr/a.md")]}
        for case, links in cases.items():
            with self.subTest(case=case):
                choice = self.linked(*links)
                self.assertEverything(choice)
                self.assertIn("symlink", "\n".join(choice.reasons))
                self.git("rm", "-rq", "--cached", *(link for link, _ in links))
                for link, _ in links:
                    (self.repo / link).unlink()
                self.commit()

    def test_a_symlink_only_at_base_runs_everything(self):
        os.symlink(".", self.repo / "alias")
        base = self.commit()
        (self.repo / "alias").unlink()
        self.commit()
        self.write("docs/adr/a.md", "edited\n")
        self.assertEverything(self.choose(base))

    def test_a_changed_path_that_is_a_symlink_on_disk_runs_everything(self):
        base = self.commit()
        os.symlink("a.md", self.repo / "docs" / "adr" / "new.md")
        self.assertEverything(self.choose(base))

    def test_a_change_inside_a_submodule_git_is_told_to_ignore_runs_everything(self):
        sub = self.root / "sub"
        git(["git", "init", "-q", sub])
        (sub / "input.txt").write_text("good\n")
        git(["git", "-C", sub, "add", "-A"])
        git(["git", "-C", sub, "commit", "-q", "-m", "s"])
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "vendor")
        base = self.commit()
        (self.repo / "vendor" / "input.txt").write_text("bad\n")
        self.git("config", "submodule.vendor.ignore", "all")
        self.assertIn("vendor", changed_tests.change_set(self.repo, base))
        choice = self.choose(base)
        self.assertEverything(choice)
        self.assertIn("submodule", "\n".join(choice.reasons))

    def test_any_recorded_gitlink_or_gitmodules_runs_everything(self):
        self.git("add", "-A")
        self.git("update-index", "--add", "--cacheinfo", "160000," + "1" * 40 + ",vendor")
        self.git("commit", "-q", "--no-verify", "-m", "a gitlink with no .gitmodules")
        base = self.git("rev-parse", "HEAD")
        self.write("docs/adr/a.md", "edited\n")
        self.assertEverything(self.choose(base))
        self.git("rm", "-q", "--cached", "vendor")
        self.write(".gitmodules", "")
        base = self.commit()
        self.write("docs/adr/a.md", "again\n")
        self.assertEverything(self.choose(base))


class Project(Disposable):
    """A disposable project with this tests/run.sh, whose tests log what ran."""

    TEST = ("import unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n"
            "        with open({log!r}, 'a') as f:\n            f.write({name!r} + '\\n')\n        self.assertTrue({ok})\n")

    def setUp(self):
        super().setUp()
        self.repo = self.root / "repo"
        self.log = self.root / "ran.log"
        git(["git", "init", "-q", self.repo])
        (self.repo / "tests").mkdir()
        for name in ("run.sh", "changed_tests.py", "run_files.py"):
            shutil.copy2(REPO / "tests" / name, self.repo / "tests" / name)
        for name in ("tests/test_readme.py", "tests/test_content.py", "tests/test_other.py",
                     *(root + "/test_" + root.replace("/", "_").replace("-", "_") + ".py" for root in SHIPPED)):
            self.fake_test(name)
        self.write("CHANGELOG.md")
        self.write("lib/code.py")
        self.base = self.commit("base")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        os.symlink(PYTHON, self.bin / "python3")

    def fake_test(self, rel, ok=True):
        self.write(rel, self.TEST.format(log=str(self.log), name=rel, ok=ok))

    def run_sh(self, *args, script=None, merged=False):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "LANG": "en_US.UTF-8", **GIT_ENV}
        return subprocess.run(["/bin/bash", str(script or self.repo / "tests" / "run.sh"), *args],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merged else subprocess.PIPE,
                              text=True, env=env, timeout=300)

    def ran(self):
        return sorted(self.log.read_text().splitlines()) if self.log.exists() else []

    def interpreters_recorded(self, *args):
        """Run a copy of run.sh whose two interpreters only record that they started."""
        calls = self.root / "calls.log"
        fake = self.root / "fakepy"
        fake.write_text(f'#!/bin/bash\necho "$0 $*" >> "{calls}"\nexit 1\n')
        fake.chmod(0o755)
        (self.bin / "python3").unlink()
        os.symlink(fake, self.bin / "python3")
        script = (self.repo / "tests" / "run.sh").read_text()
        self.assertIn("/usr/bin/python3", script)
        copy = self.repo / "tests" / "recorded.sh"
        copy.write_text(script.replace("/usr/bin/python3", str(fake)))
        result = self.run_sh(*args, script=copy)
        return result, calls.read_text() if calls.exists() else ""


class RunChanged(Project):
    """tests/run.sh --changed BASE."""

    def test_a_bad_base_stops_before_any_interpreter_starts(self):
        tree = self.git("rev-parse", "HEAD:tests")
        unrelated = self.git("commit-tree", tree, "-m", "orphan")
        for base in ("no-such-ref", "", "--output=x", "-q", "HEAD:tests", tree, unrelated):
            with self.subTest(base=base):
                result, calls = self.interpreters_recorded("--changed", base)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("--changed", result.stderr)
                self.assertEqual(calls, "")
                self.assertNotIn("Traceback", result.stderr)
        self.assertFalse((self.repo / "x").exists())

    def test_conflicting_arguments_stop_before_any_interpreter_starts(self):
        for args in (["--changed"], ["--changed", "HEAD", "-q"], ["-q", "--changed", "HEAD"], ["--changed=HEAD"],
                     ["--changed", "HEAD", "--changed", "HEAD"], ["--changed HEAD"]):
            with self.subTest(args=args):
                result, calls = self.interpreters_recorded(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("usage: tests/run.sh --changed BASE", result.stderr)
                self.assertEqual(calls, "")

    def test_a_docs_only_change_runs_the_readme_and_content_tests_under_both_pythons(self):
        self.write("CHANGELOG.md", "edited\n")
        result = self.run_sh("--changed", self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ran(), ["tests/test_content.py"] * 2 + ["tests/test_readme.py"] * 2)
        self.assertIn("not release evidence", result.stderr)
        self.assertIn("--changed: 1 path changed since", result.stderr)

    def test_an_unmapped_change_runs_everything_under_both_pythons(self):
        self.write("lib/code.py", "edited\n")
        self.commit()
        result = self.run_sh("--changed", self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        everything = self.ran()
        self.assertEqual(len(everything), 2 * 7)
        self.assertEqual(len(set(everything)), 7)

    def test_failures_are_counted_and_the_other_suites_still_run(self):
        self.fake_test("tests/shipped/tools/test_tests_shipped_tools.py", ok=False)
        result = self.run_sh("--changed", self.base)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.ran().count("tests/shipped/herdr_adapter/test_tests_shipped_herdr_adapter.py"), 2)
        self.assertEqual(self.ran().count("tests/shipped/tools/test_tests_shipped_tools.py"), 2)

    def test_a_missing_always_run_test_widens_the_run(self):
        (self.repo / "tests" / "test_content.py").unlink()
        self.commit()
        base = self.git("rev-parse", "HEAD")
        self.write("CHANGELOG.md", "edited\n")
        result = self.run_sh("--changed", base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("tests/test_other.py", self.ran())
        self.assertIn("tests/shipped/tools/test_tests_shipped_tools.py", self.ran())

    def test_a_suite_that_finds_no_tests_fails_the_run(self):
        for name in ("tests/test_readme.py", "tests/test_content.py", "tests/test_other.py"):
            (self.repo / name).unlink()
        result = self.run_sh("--changed", "HEAD")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr.count("tests/run.sh --changed: tests/ ran no tests, which is never a pass"), 2)
        self.assertEqual(self.ran().count("tests/shipped/tools/test_tests_shipped_tools.py"), 2)

    def test_a_shipped_suite_that_finds_no_tests_fails_the_run(self):
        (self.repo / "tests/shipped/tools/test_tests_shipped_tools.py").unlink()
        result = self.run_sh("--changed", "HEAD")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr.count("tests/run.sh --changed: tests/shipped/tools ran no tests, which is never a pass"), 2)

    def test_a_suite_passes_only_on_its_own_completion_record(self):
        cases = {"early-zero": ("tests/test_readme.py", "import os\nos._exit(0)\n", "tests/"),
                 "import-exit-zero": ("tests/test_readme.py", "raise SystemExit(0)\n", "tests/"),
                 "nested-positive-no-outer": ("tests/test_readme.py", "import unittest, os\nunittest.TextTestRunner()"
                                              ".run(unittest.FunctionTestCase(lambda: None))\nos._exit(0)\n", "tests/"),
                 "shipped-early-zero": ("tests/shipped/tools/test_tests_shipped_tools.py", "import os\nos._exit(0)\n", "tests/shipped/tools")}
        for case, (rel, body, suite) in cases.items():
            with self.subTest(case=case):
                self.write(rel, body)
                base = self.commit(case)
                self.write("CHANGELOG.md" if suite == "tests/" else "lib/code.py", case + "\n")
                result = self.run_sh("--changed", base)
                self.fake_test(rel)
                self.commit()
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(result.stderr.count(f"tests/run.sh --changed: {suite} did not finish, so it isn't "
                                                     "a pass"), 2, result.stderr)

    def test_output_keeps_the_order_of_a_run_without_changed(self):
        self.write("tests/test_other.py", "import sys\nimport unittest\n\n\nclass T(unittest.TestCase):\n"
                   "    def test_it(self):\n        sys.stderr.write('ERR-before\\n')\n        sys.stderr.flush()\n"
                   "        sys.stdout.write('OUT-after\\n')\n        sys.stdout.flush()\n")
        orders = []
        for args in (["--changed", self.base], ["-q"]):
            out = self.run_sh(*args, merged=True).stdout
            orders.append(re.findall("ERR-before|OUT-after", out))
        self.assertEqual(orders[0], ["ERR-before", "OUT-after"] * 2)
        self.assertEqual(orders[0], orders[1])

    def test_the_suite_entry_names_discovers_and_fails_as_python_m_unittest_does(self):
        self.fake_test("tests/test_other.py", ok=False)
        record = self.root / "record"
        tests = self.repo / "tests"
        same = lambda text: re.sub(r"Ran (\d+) tests? in [0-9.]+s", r"Ran \1", text)
        for args in (["discover", "-v", "-s", ".", "-p", "test_*.py"], ["-v", "test_readme", "test_other"],
                     ["-v", "-k", "test_it", "test_content"], ["-v", "test_other.T.test_it"]):
            with self.subTest(args=args):
                plain = subprocess.run([PYTHON, "-B", "-m", "unittest", *args], cwd=tests, capture_output=True,
                                       text=True, timeout=60)
                entry = subprocess.run([PYTHON, "-B", str(tests / "changed_tests.py"), "--suite", str(record), *args],
                                       cwd=tests, capture_output=True, text=True, timeout=60)
                self.assertEqual(same(entry.stderr), same(plain.stderr))
                self.assertEqual((entry.stdout, entry.returncode), (plain.stdout, plain.returncode))
                self.assertEqual(record.read_text(), re.search(r"Ran (\d+)", plain.stderr).group(1))
                record.unlink()

    def test_without_changed_the_runner_behaves_as_before(self):
        result = self.run_sh()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.ran()), 2 * 7)
        self.assertNotIn("not release evidence", result.stderr)
        self.log.unlink()
        result = self.run_sh("-q")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(set(self.ran())), ["tests/test_content.py", "tests/test_other.py",
                                                   "tests/test_readme.py"])
        self.assertIn("the shipped suites did not run", result.stderr)


class RunBoth(Project):
    """MIFAL_PARALLEL_PYTHONS=1 runs the two Pythons' suites at the same time; a failure in either still fails."""

    MEET = ("import os\nimport time\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n"
            "        side = os.environ['MIFAL_SIDE']\n        print('printed by ' + side, flush=True)\n"
            "        other = {{'system': 'current', 'current': 'system'}}[side]\n"
            "        open(os.path.join({root!r}, 'here-' + side), 'w').close()\n"
            "        deadline = time.monotonic() + {wait}\n"
            "        while not os.path.exists(os.path.join({root!r}, 'here-' + other)):\n"
            "            self.assertLess(time.monotonic(), deadline, side + ' ran alone')\n"
            "            time.sleep(0.02)\n"
            "        self.assertFalse(os.path.exists(os.path.join({root!r}, 'fail-' + side + '-' + {name!r})), side)\n")

    def setUp(self):
        super().setUp()
        (self.bin / "python3").unlink()
        for side, path in (("current", self.bin / "python3"), ("system", self.root / "system-python")):
            path.write_text(f'#!/bin/bash\nexport MIFAL_SIDE={side}\nexec "{sys.executable}" "$@"\n')
            path.chmod(0o755)

    def both(self, parallel=True, wait=30, failing=()):
        for mark in self.root.glob("here-*"):
            mark.unlink()
        for mark in self.root.glob("fail-*"):
            mark.unlink()
        for side, name in failing:
            (self.root / f"fail-{side}-{name}").write_text("")
        for name, rel in (("own", "tests/test_other.py"), ("shipped", "tests/shipped/tools/test_tests_shipped_tools.py")):
            self.write(rel, self.MEET.format(root=str(self.root), wait=wait, name=name))
        for rel in ("tests/test_readme.py", "tests/test_content.py", "tests/shipped/team-lead", "tests/shipped/stewardship",
                    "tests/shipped/herdr_adapter"):
            for path in [self.repo / rel] if rel.endswith(".py") else (self.repo / rel).glob("*.py"):
                path.write_text("import unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        pass\n")
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "LANG": "en_US.UTF-8",
               "MIFAL_SYSTEM_PYTHON": str(self.root / "system-python")}
        if parallel:
            env["MIFAL_PARALLEL_PYTHONS"] = "1"
        return subprocess.run(["/bin/bash", str(self.repo / "tests" / "run.sh")], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, env=env, timeout=300)

    def test_the_two_run_at_the_same_time_and_their_output_is_not_mixed(self):
        result = self.both()
        self.assertEqual(result.returncode, 0, result.stdout)
        first, second = result.stdout.split("== Python")[1:]
        self.assertIn("printed by system", first)
        self.assertNotIn("printed by current", first)
        self.assertIn("printed by current", second)
        self.assertNotIn("printed by system", second)
        self.assertEqual((first.count("\nOK"), second.count("\nOK")), (5, 5), result.stdout)

    def test_a_failure_on_either_side_fails_the_run_and_is_shown(self):
        for side in ("system", "current"):
            for name in ("own", "shipped"):
                with self.subTest(side=side, suite=name):
                    result = self.both(failing=[(side, name)])
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn(f"AssertionError: True is not false : {side}", result.stdout)
                    self.assertEqual(result.stdout.count("FAILED (failures=1)"), 1, result.stdout)

    def test_without_the_variable_one_python_runs_after_the_other(self):
        result = self.both(parallel=False, wait=1)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("system ran alone", result.stdout)
        self.assertNotIn("at the same time", result.stdout)

    def test_a_parallel_run_leaves_no_bytecode_in_the_tree(self):
        self.write("tools/probed.py", "VALUE = 1\n")
        probe = ("import os\nimport subprocess\nimport sys\nimport unittest\n\n\nclass T(unittest.TestCase):\n"
                 "    def test_it(self):\n"
                 "        subprocess.run([sys.executable, '-c', 'import probed'], check=True,\n"
                 f"                       env=dict(os.environ, PYTHONPATH={str(self.repo / 'tools')!r}))\n")
        for name in ("tests/test_other.py", "tests/shipped/tools/test_tests_shipped_tools.py"):
            self.write(name, probe)
        result = self.plain_run({"MIFAL_PARALLEL_PYTHONS": "1"})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual([str(p.relative_to(self.repo)) for p in self.repo.rglob("*.pyc")], [])

    def test_without_a_python3_on_path_the_system_suites_still_run_and_the_run_fails(self):
        tools = self.root / "tools-only"
        tools.mkdir()
        for name in ("cat", "cp", "dirname", "env", "git", "head", "ln", "mkdir", "mktemp", "rm"):
            os.symlink(shutil.which(name), tools / name)
        for extra in ({}, {"MIFAL_PARALLEL_PYTHONS": "1"}):
            with self.subTest(extra=extra):
                self.log.unlink(missing_ok=True)
                result = self.plain_run(extra, path=str(tools))
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual(len(self.ran()), 7, result.stdout)

    def test_a_run_that_a_test_starts_is_not_parallel(self):
        said = self.root / "nested.log"
        self.write("tests/test_other.py",
                   "import subprocess\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n"
                   "        inner = subprocess.run(['/bin/bash', 'run.sh', '-k', 'no_test_is_named_this'],\n"
                   "                               capture_output=True, text=True, timeout=60)\n"
                   f"        with open({str(said)!r}, 'a') as f:\n            f.write(inner.stdout)\n")
        result = self.plain_run({"MIFAL_PARALLEL_PYTHONS": "1"})
        self.assertIn("== Python", said.read_text(), result.stdout)
        self.assertNotIn("at the same time", said.read_text())

    def plain_run(self, extra, path=None):
        env = {"PATH": path or f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "LANG": "en_US.UTF-8",
               "MIFAL_SYSTEM_PYTHON": str(self.root / "system-python"), **extra}
        return subprocess.run(["/bin/bash", str(self.repo / "tests" / "run.sh")], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, env=env, timeout=300)


class RepositoryParts(unittest.TestCase):
    """This repository's own test files, as the release workflow shares them out."""

    def test_every_test_file_lands_in_exactly_one_part(self):
        every = sorted((REPO / "tests").rglob("test_*.py"))
        for count in (1, 2, 4):
            with self.subTest(parts=count):
                parts = run_files.shares(REPO, run_files.test_files(REPO), count)
                self.assertEqual(sorted(path for part in parts for path in part), every)

    def test_the_table_names_only_files_that_exist(self):
        self.assertEqual([name for name in (*run_files.SECONDS, *run_files.ALONE) if not (REPO / name).is_file()], [])


class RunParts(Project):
    """MIFAL_PART=K/N runs one part of the test files, MIFAL_JOBS of them side by side; nothing goes missing."""

    def setUp(self):
        super().setUp()
        for root in ("tests", *SHIPPED):
            for i in range(3):
                self.fake_test(f"{root}/test_more_{i}.py")
        # A version manager's shim answers only to the name python3.
        (self.root / "system").mkdir()
        os.symlink(PYTHON, self.root / "system" / "python3")

    def part(self, value, jobs="3"):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "LANG": "en_US.UTF-8",
               "MIFAL_SYSTEM_PYTHON": str(self.root / "system" / "python3"), "MIFAL_PART": value, "MIFAL_JOBS": jobs}
        return subprocess.run(["/bin/bash", str(self.repo / "tests" / "run.sh")], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, env=env, timeout=300)

    def files(self):
        return sorted(str(p.relative_to(self.repo)) for p in (self.repo / "tests").rglob("test_*.py"))

    def test_the_parts_together_run_every_file_once_under_each_python(self):
        for count in (1, 2, 3):
            with self.subTest(parts=count):
                self.log.unlink(missing_ok=True)
                for k in range(1, count + 1):
                    result = self.part(f"{k}/{count}")
                    self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(self.ran(), sorted(self.files() * 2))

    def red(self, rel, text):
        """Every part count: the run that gets rel is red, and says which file."""
        self.write(rel, text)
        results = [self.part(f"{k}/2") for k in (1, 2)]
        self.assertIn(1, [r.returncode for r in results], results[0].stdout + results[1].stdout)
        return "".join(r.stdout for r in results)

    def test_a_failing_crashing_or_empty_file_is_red(self):
        case = "import os\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        "
        for name, text in (("fails", case + "self.fail('no')\n"), ("exits 0 midway", case + "os._exit(0)\n"),
                           ("is killed", case + "os.kill(os.getpid(), 9)\n"), ("does not import", "import no_such\n"),
                           ("holds no test", "import unittest\n")):
            for rel in ("tests/test_more_1.py", "tests/shipped/team-lead/test_more_2.py"):
                with self.subTest(name, rel=rel):
                    self.assertIn(rel, self.red(rel, text))
                    self.fake_test(rel)

    def test_a_suite_without_files_is_red(self):
        for path in (self.repo / "tests/shipped/tools").glob("*.py"):
            path.unlink()
        result = self.part("1/1")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("tests/shipped/tools has no test file", result.stdout)

    def test_a_test_file_outside_every_suite_is_red(self):
        self.fake_test("tests/shipped/new-suite/test_new.py")
        result = self.part("1/1")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("tests/shipped/new-suite/test_new.py is in no suite", result.stdout)

    def test_a_file_that_vanishes_before_its_turn_is_red(self):
        gone = self.repo / "tests/shipped/herdr_adapter/test_more_0.py"
        self.write("tests/test_more_0.py", "import os\nimport unittest\n\n\nclass T(unittest.TestCase):\n"
                   f"    def test_it(self):\n        os.unlink({str(gone)!r})\n")
        result = self.part("1/1", jobs="1")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("herdr_adapter/test_more_0.py", result.stdout)

    def test_the_longest_file_starts_first_although_it_is_small(self):
        self.fake_test("tests/shipped/team-lead/test_flow_walk.py")
        result = self.part("1/1", jobs="1")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.log.read_text().splitlines()[:2], ["tests/shipped/team-lead/test_flow_walk.py"] * 2)

    def test_the_files_that_a_busy_computer_fails_run_last_and_alone(self):
        spans = self.root / "spans.log"
        alone = ["tests/shipped/herdr_adapter/test_event_loop.py", "tests/test_look.py"]
        for rel in {*self.files(), *alone}:
            self.write(rel, "import time\nimport unittest\n\n\ndef say(what):\n"
                            f"    with open({str(spans)!r}, 'a') as f:\n        f.write({rel!r} + what)\n\n\n"
                            "class T(unittest.TestCase):\n    def test_it(self):\n        say(' starts\\n')\n"
                            "        time.sleep(0.3)\n        say(' ends\\n')\n")
        result = self.part("1/1", jobs="4")
        self.assertEqual(result.returncode, 0, result.stdout)
        last = spans.read_text().splitlines()[-8:]
        self.assertEqual(sorted(last[::2]), sorted(f"{rel} starts" for rel in alone * 2))
        self.assertEqual([line.replace(" starts", " ends") for line in last[::2]], last[1::2])

    def test_a_part_that_cannot_exist_is_refused(self):
        for value in ("0/2", "3/2", "2", "1/0", "a/b"):
            with self.subTest(value=value):
                self.assertEqual(self.part(value).returncode, 2)
        self.assertEqual(self.ran(), [])

    def test_a_run_that_a_test_starts_is_not_in_parts(self):
        said = self.root / "nested.log"
        self.write("tests/test_other.py",
                   "import os\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n"
                   f"        with open({str(said)!r}, 'a') as f:\n"
                   "            f.write(str({'MIFAL_PART', 'MIFAL_JOBS'} & set(os.environ)) + '\\n')\n")
        result = self.part("1/1")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(said.read_text(), "set()\nset()\n")


if __name__ == "__main__":
    unittest.main()
