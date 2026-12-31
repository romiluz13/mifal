"""A lowered bar: what `flow` shows of deleted tests, new skips, silenced warnings and keys, and never refuses."""
import re
import signal
import sys
import time
import unittest
from types import SimpleNamespace

from flow_routes import Routes
from flow_ticket_env import WORK, Tickets
from paths import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
import flow_lowered  # noqa: E402

# {file: [(the kind of mark the line holds, or '', the line)]}
CASES = {
    "tests/test_a.py": [
        ("skip", "@unittest.skip('x')"), ("skip", "@unittest.skipIf(sys.platform == 'win32', 'x')"),
        ("skip", "@skipUnless(shutil.which('git'), 'x')"), ("skip", "    self.skipTest('x')"),
        ("skip", "raise unittest.SkipTest('x')"), ("skip", "@unittest.expectedFailure"),
        ("skip", "    raise unittest.SkipTest"), ("skip", "    raise SkipTest"),
        ("skip", "@pytest.mark.xfail(reason='x')"), ("skip", "pytestmark = pytest.mark.skip"),
        ("skip", "np = pytest.importorskip('numpy')"), ("skip", "    skip('x')"), ("skip", "xfail('x')"),
        ("", "text = '@unittest.skip'"), ("", "# @unittest.skip"),
        ("", 'DOC = """'), ("", "@unittest.skip"), ("", "# noqa"), ("", '"""'),
        ("silenced", "import os  # noqa: F401"), ("silenced", "y = 1  # type: ignore[assignment]"),
        ("silenced", "z = 1  # pylint: disable=invalid-name"), ("silenced", "z = 1  # pyright: ignore"),
        ("", "# The rule behind `# noqa` is ruff's.")],
    "src/app.py": [("", "@unittest.skip('x')"), ("silenced", "import os  # noqa")],
    "src/a.test.ts": [
        ("skip", "it.skip('x', () => {})"), ("skip", "  test.only(`x`, fn)"),
        ("skip", "describe.skip.each([1])('x', fn)"), ("skip", "xit('x', fn)"), ("skip", "fdescribe('x', fn)"),
        ("skip", "test.skipIf(ci)('x', fn)"), ("skip", "test.fixme('x', fn)"), ("skip", "    this.skip()"),
        ("", "const q = (s) => /`/.test(s);"), ("skip", "it.skip('after an arrow', fn)"),
        ("", "  return /[`]/.test(s)"), ("skip", "it.each([1, 2]).skip('x', fn)"), ("skip", "describe.each(rows()).only('x', fn)"),
        ("skip", "xit(name, fn)"), ("", "fit(model)"), ("", "fit();"), ("", "const s = 'it.skip(1)'"), ("", "// it.skip('x')"), ("", "const t = `"),
        ("", "it.skip('x')"), ("", "// eslint-disable"), ("", "`"), ("", "/*"), ("", "it.only('x')"), ("", "*/"),
        ("", "const re = /[`'\"]/g"), ("silenced", "// eslint-disable-next-line no-console -- why"),
        ("silenced", "/* eslint-disable */"), ("silenced", "const a = b as any // @ts-ignore"),
        ("silenced", "// @ts-expect-error the type is wrong"), ("silenced", "  {/* biome-ignore lint: x */}"),
        ("", "// we do not use eslint-disable here")],
    "site/line.js": [("", "fit();"), ("", "it.only('x')")],
    "pkg/a_test.go": [
        ("skip", "\tt.Skip(\"x\")"), ("skip", "\tb.Skipf(\"%s\", x)"), ("skip", "\tt.SkipNow()"),
        ("", "\tdecoder.Skip()"), ("", "s := `"), ("", "t.Skip()"), ("", "`"), ("silenced", "x() //nolint:errcheck"),
        ("silenced", "y() // #nosec G104")],
    "src/lib.rs": [
        ("skip", "#[ignore]"), ("skip", "    #[ignore = \"slow\"]"), ("skip", "#[cfg_attr(miri, ignore)]"),
        ("", "fn f<'a>(x: &'a str) -> char { '\"' }"), ("silenced", "#[allow(dead_code)]"),
        ("silenced", "#![allow(clippy::all)]"), ("silenced", "#[allow("), ("", "    dead_code,"), ("", ")]"), ("", "let s = r#\"a \"quoted\" word"), ("", "#[ignore]"),
        ("", "\"#;")],
    "src/test/java/ATest.java": [
        ("skip", "@Disabled(\"x\")"), ("skip", "  @Ignore"), ("skip", "@Test(enabled = false)"),
        ("skip", "assumeTrue(ci);"), ("silenced", "@SuppressWarnings(\"unchecked\")"),
        ("silenced", "// noinspection unused"), ("silenced", "@SuppressWarnings({"), ("", '    "unused",'),
        ("", "})"), ("", "String s = \"@Disabled\";")],
    "src/test/kotlin/ATest.kt": [
        ("skip", "@Disabled"), ("silenced", "@file:Suppress(\"unused\")"),
        ("silenced", "// ktlint-disable max-line-length"), ("", "val s = \"\"\""), ("", "@Disabled"),
        ("", "\"\"\"")],
    "spec/a_spec.rb": [
        ("skip", "  skip 'x'"), ("skip", "  pending"), ("skip", "  skip if ci?"), ("skip", "xit 'x' do"),
        ("skip", "fdescribe Thing do"), ("skip", "  xit do"), ("skip", "  xit { is_expected }"),
        ("skip", "  fit { is_expected }"), ("skip", "  it 'x', :focus do"), ("skip", "  it 'x', skip: true do"),
        ("", "  skip = 1"), ("", "  fit(model)"), ("", "text = <<~DOC"), ("", "  skip"), ("", "DOC"),
        ("", "a = <<~RUBY.strip"), ("", "  xit 'works' do"), ("", "RUBY"), ("", "b = <<-Source"), ("", "  skip"),
        ("", "Source"), ("", "c = <<~ruby"), ("", "  pending"), ("", "ruby"), ("", "items <<Item.new"),
        ("skip", "  skip 'after an append'"), ("", "Item"),
        ("silenced", "x = 1 # rubocop:disable Lint/UselessAssignment"), ("", "y = \"# rubocop:disable all\"")],
    "docs/notes.md": [("", "# noqa"), ("", "it.skip('x')")],
}
BODIES = "implement,tdd,code-review,retro,writing-for-agents"
# A test file that the work may delete or move.
PLAIN = "def test_plain():\n    assert 1 + 1 == 2\n"
# A test file with one skip mark, on line 5.
SKIPPED = ("import unittest\n\n\nclass More(unittest.TestCase):\n    @unittest.skip('slow')\n    def test_more(self):\n"
           "        pass\n")
# Built from two parts, so that no key's shape stands in this file.
TOKEN = "ghp_" + "a1B2" * 9
# What `lower` makes the work do, one line for each kind, keys first.
ALL_FOUR = [r"^- Key shape: settings\.py, line 1 \(GitHub token, commit [0-9a-f]{12}\)",
            r"^- Deleted test file: tests/test_gone\.py$", r"^- New skip or only mark: tests/test_more\.py, line 5$",
            r"^- Silenced warning: app\.py, line 1$"]
BEFORE = {"tests/test_gone.py": PLAIN}


def lower(repo, commit):
    """One of each kind in `repo`, the key added and then removed; `commit` commits what stands there."""
    (repo / "settings.py").write_text(f"KEY = '{TOKEN}'\n")
    commit("add a key")
    (repo / "settings.py").write_text("KEY = None\n")
    (repo / "tests").mkdir(exist_ok=True)
    (repo / "tests" / "test_gone.py").unlink()
    (repo / "tests" / "test_more.py").write_text(SKIPPED)
    (repo / "app.py").write_text("import os  # noqa\n")


class Lowered(Routes):
    def opened(self, files=()):
        """A solo build at implement, whose start already holds `files`."""
        env = self.env()
        for name, text in dict(files).items():
            env.write(name, text)
        env.commit("before the work")
        self.ok(env, "start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py",
                "--single", "one function", "--stated", "make add return the sum", "--source",
                str(env.repo / "request.md"), "--read", "engineering-workflow,ask-matt," + BODIES)
        return env

    def implemented(self, env):
        return self.ok(env, "done", "implement", *env.implemented())

    def report(self, env, *after):
        self.ok(env, "done", "review", "--findings", self.findings(env), *after)
        check = env.run("final", "python3", "test_calc.py")
        return self.ok(env, "done", "retro", "--smooth", "the diff", "--met", f"sum: {check}")

    def look_first(self, report):
        lines = report.split("Look here first", 1)[1].splitlines()[1:]
        return lines[:next((n for n, line in enumerate(lines) if not line.startswith("- ")), len(lines))]

    def shown(self, output):
        """The lines under the heading of a command that printed the list."""
        rows = output.split("Lowered bar, shown and never refused:\n", 1)[1].splitlines()
        return rows[:next(n for n, row in enumerate(rows + [""]) if not row.startswith("- "))]

    def all_four(self, lines):
        self.assertEqual(len(lines), 4, lines)
        for line, shape in zip(lines, ALL_FOUR):
            self.assertRegex(line, shape)


class SoloBuild(Lowered):
    def test_a_new_skip_mark_is_shown_at_done_implement_and_first_in_the_report(self):
        env = self.opened()
        env.write("test_more.py", SKIPPED)
        said = self.implemented(env)
        self.assertIn("New skip or only mark: test_more.py, line 5", said)
        self.assertIn("Give these lines to your reviewers", said)
        self.assertEqual(self.look_first(self.report(env))[0], "- New skip or only mark: test_more.py, line 5")

    def test_a_deleted_test_file_is_shown_and_a_moved_one_is_not(self):
        env = self.opened({"tests/test_gone.py": PLAIN, "tests/test_moved.py": "def test_moved():\n    assert True\n",
                           "tests/test_rewritten.py": PLAIN.replace("plain", "old"), "tests/data.json": "{}\n"})
        env.git("rm", "-q", "tests/test_gone.py", "tests/data.json")
        env.git("mv", "tests/test_moved.py", "tests/test_renamed.py")
        env.git("rm", "-q", "tests/test_rewritten.py")
        env.write("tests/unit/test_rewritten.py", "import os\n\n\ndef test_new():\n    assert os.sep\n")
        said = self.implemented(env)
        self.assertEqual([line for line in said.splitlines() if "Deleted test" in line],
                         ["- Deleted test file: tests/test_gone.py"])

    def test_a_new_silenced_warning_is_shown_and_an_old_or_quoted_one_is_not(self):
        old = "import os  # noqa: F401\nimport sys\n"
        env = self.opened({"app.py": old})
        env.write("app.py", "VERSION = 1\n" + old.replace("import sys", "import sys  # noqa: F401")
                  + 'HELP = "# noqa"\n' + 'TEXT = """\n# type: ignore\n"""\n')
        said = self.implemented(env)
        self.assertEqual([line for line in said.splitlines() if "Silenced" in line],
                         ["- Silenced warning: app.py, line 3"])

    def test_a_key_added_and_later_removed_is_named_first_and_its_text_is_written_nowhere(self):
        env = self.opened()
        env.write('odd "name".py', f"KEY = '{TOKEN}'\nSAMPLE = '{'AKIA' + 'IOSFODNN7EXAMPLE'}'\n")
        env.commit("add a key")
        env.write('odd "name".py', "KEY = None\n")
        env.write("test_more.py", SKIPPED)
        said = self.implemented(env)
        report = self.report(env)
        first = self.look_first(report)
        self.assertRegex(first[0], r'^- Key shape: odd "name"\.py, line 1 \(GitHub token, commit [0-9a-f]{12}\); if it is '
                                   r"real, revoke it: deleting the line leaves it in the history$")
        self.assertEqual(first[1], "- New skip or only mark: test_more.py, line 5")
        self.assertNotIn("AWS", report)
        written = [path.read_text(encoding="utf-8") for path in (env.repo / ".mifal").rglob("*") if path.is_file()]
        self.assertEqual([text for text in (said, report, *written) if TOKEN in text], [])

    def test_a_key_that_replaced_another_on_the_same_line_is_named_beside_it(self):
        env = self.opened()
        commits = []
        for letter in "ab":
            env.write("config.txt", f"ghp_{letter * 36}\n")
            env.commit(f"key {letter}")
            commits.append(env.git("rev-parse", "HEAD").strip()[:12])
        shown = next(line for line in self.implemented(env).splitlines() if "Key shape" in line)
        self.assertEqual([commit for commit in commits if commit in shown], commits)

    def test_a_fault_of_its_own_is_told_without_a_key(self):
        def fails(*_, **__):
            raise ValueError(f"cannot read {TOKEN}")
        said = flow_lowered.lines(SimpleNamespace(tool=SimpleNamespace(git=fails)),
                                  SimpleNamespace(route=lambda: "build"), ".", "a", "b")
        self.assertEqual(said, ["flow could not look for a lowered bar: cannot read [key]"])

    def test_each_kind_is_shown_to_the_builder_the_reviewer_and_the_reader_of_the_report(self):
        env = self.opened(BEFORE)
        lower(env.repo, env.commit)
        self.all_four(self.shown(self.implemented(env)))
        self.ok(env, "brief", "1", "--role", "reviewer", *WORK)
        brief = (env.repo / ".mifal" / "tasks" / "1.md").read_text(encoding="utf-8")
        self.all_four([line for line in brief.splitlines() if any(re.match(s, line) for s in ALL_FOUR)])
        self.assertNotIn(TOKEN, brief)
        self.all_four(self.look_first(self.report(env))[:4])

    def test_the_report_looks_again_at_the_commit_it_delivers(self):
        env = self.opened()
        env.write("test_more.py", SKIPPED)
        self.implemented(env)
        env.write("test_more.py", SKIPPED.replace("    @unittest.skip('slow')\n", ""))
        env.commit("the reviewer had the mark taken out")
        self.assertNotIn("skip or only", self.report(env, "--check", env.check_run("after")))

    def with_marked_files(self, count):
        """The report of a build that brought a key and `count` test files with a skip."""
        env = self.opened()
        for n in range(count):
            env.write(f"tests/test_{n}.py", SKIPPED)
        env.write("z_last.py", f"KEY = '{TOKEN}'\n")
        self.implemented(env)
        return self.report(env)

    def test_the_first_part_of_the_report_shows_five_lines_keys_first_and_the_rest_stands_below(self):
        report = self.with_marked_files(6)
        first = self.look_first(report)
        self.assertRegex(first[0], "^- Key shape: z_last.py")
        self.assertEqual(first[1:6], [*[f"- New skip or only mark: tests/test_{n}.py, line 5" for n in range(4)],
                                      "- 2 more lines of a lowered bar, listed below"])
        self.assertIn("\nThe rest of the lowered bar:\n- New skip or only mark: tests/test_4.py, line 5\n"
                      "- New skip or only mark: tests/test_5.py, line 5\n", report)

    def test_one_line_beyond_five_is_counted_in_the_singular(self):
        report = self.with_marked_files(5)
        self.assertEqual(self.look_first(report)[5], "- 1 more line of a lowered bar, listed below")
        self.assertIn("\nThe rest of the lowered bar:\n- New skip or only mark: tests/test_4.py, line 5\n", report)

    def test_what_the_work_did_not_bring_raises_nothing(self):
        other = "def test_other():\n    assert 2 > 1\n"
        env = self.opened({"tests/test_old.py": SKIPPED, "tests/test_from.py": SKIPPED.replace("More", "From"),
                           "tests/test_moved.py": other, "tests/test_theirs.py": PLAIN, "old.py": "import os  # noqa\n"})
        env.git("checkout", "-q", "-b", "theirs")
        env.write("tests/test_theirs.py", PLAIN + "\n\n" + SKIPPED)
        env.write("theirs.py", f"KEY = '{TOKEN}'\nimport os  # noqa\n")
        env.commit("their work")
        env.git("checkout", "-q", "master")
        # A reworded reason on an old mark, a mark moved to another file, a moved test and marks inside strings.
        env.write("tests/test_old.py", SKIPPED.replace("'slow'", "'very slow'") + "\nTEXT = \"\"\"\n@unittest.skip\n\"\"\"\n")
        env.write("tests/test_from.py", PLAIN)
        env.write("tests/test_to.py", SKIPPED.replace("More", "From"))
        env.git("mv", "tests/test_moved.py", "tests/test_elsewhere.py")
        env.write("old.py", "import os  # noqa\nHELP = '# noqa'\n")
        env.write("tests/test_theirs.py", "import os\n" + PLAIN)
        env.commit("my work")
        env.git("merge", "-q", "--no-edit", "theirs")
        said = self.implemented(env)
        self.assertNotIn("Lowered bar", said)
        lowered = "Key shape|Deleted test file|skip or only mark|Silenced warning|lowered bar"
        self.assertEqual([line for line in self.look_first(self.report(env)) if re.search(lowered, line)], [])


class Elsewhere(Lowered):
    """What came in by a merge is none of the work's, and what the work did beside it is still shown."""

    def theirs(self, env, change, message):
        env.git("checkout", "-q", "theirs")
        change()
        env.commit(message)
        env.git("checkout", "-q", "master")
        env.git("merge", "-q", "--no-edit", "theirs")

    def test_their_skip_on_a_renamed_test_their_deletion_and_a_narrowed_warning_raise_nothing(self):
        named = "def test_named():\n    assert 3 > 2\n\n\ndef test_more():\n    assert 4 > 3\n"
        env = self.opened({"tests/test_named.py": named, "tests/test_away.py": PLAIN,
                           "app.py": "import os  # noqa: F401, E501\nimport sys  # noqa\n"})
        env.git("branch", "theirs")
        env.git("mv", "tests/test_named.py", "tests/test_renamed.py")
        env.write("tests/test_away.py", PLAIN + "\n")
        env.write("app.py", "import os  # noqa: F401\nimport sys  # noqa: F401\n")
        env.commit("my work")
        env.write("tests/test_away.py", PLAIN)
        env.commit("my edit taken back")

        def change():
            env.write("tests/test_named.py", "@unittest.skip('theirs')\n" + named)
            env.git("rm", "-q", "tests/test_away.py")

        self.theirs(env, change, "their work")
        self.assertNotIn("Lowered bar", self.implemented(env))

    def test_the_works_own_marks_are_shown_after_merges_and_beside_old_ones(self):
        old = "@unittest.skip\ndef test_old():\n    pass\n"
        java = 'class A {{\n    @SuppressWarnings("{}")\n    void f() {{}}\n}}\n'
        env = self.opened({"tests/test_two.py": old, "tests/test_back.py": PLAIN, "A.java": java.format("unused")})
        env.git("branch", "theirs")
        self.theirs(env, lambda: env.write("tests/test_back.py", "@unittest.skip\n" + PLAIN), "they skip it")
        self.theirs(env, lambda: env.write("tests/test_back.py", PLAIN), "they take the skip out")
        env.write("tests/test_back.py", "@unittest.skip\n" + PLAIN)
        env.write("tests/test_two.py", "@unittest.skip\ndef test_new():\n    pass\n\n\n" + old)
        env.write("A.java", java.format("all"))
        env.commit("my work")
        self.assertEqual(self.shown(self.implemented(env)),
                         ["- New skip or only mark: tests/test_back.py, line 1",
                          "- New skip or only mark: tests/test_two.py, line 1", "- Silenced warning: A.java, line 2"])


    def test_what_two_merged_branches_each_skipped_in_a_file_the_work_edited_raises_nothing(self):
        body = "def test_{0}():\n    assert {0!r}\n\n\n"
        tests = [body.format(name) + "# kept apart\n" * 8 for name in ("one", "two", "three")]
        env = self.opened({"tests/test_x.py": "".join(tests)})
        for name in ("first", "second"):
            env.git("branch", name)
        env.write("tests/test_x.py", "".join(tests) + "X = 1\n")
        env.commit("my work")
        for name, n in (("first", 0), ("second", 1)):
            env.git("checkout", "-q", name)
            env.write("tests/test_x.py", "".join("@unittest.skip\n" * (i == n) + one for i, one in enumerate(tests)))
            env.commit("they skip a test")
            env.git("checkout", "-q", "master")
            env.git("merge", "-q", "--no-edit", name)
        self.assertNotIn("Lowered bar", self.implemented(env))

    def test_a_rename_git_sees_is_no_deletion_and_a_narrower_warning_on_other_code_is_new(self):
        env = self.opened({"tests/test_old.py": PLAIN, "tests/test_gone.py": PLAIN.replace("plain", "gone"),
                           "app.py": "import os  # noqa\n\n\ndef f():\n    return os\n"})
        env.git("mv", "tests/test_old.py", "tests/test_new.py")
        env.git("mv", "tests/test_gone.py", "tests/test_brief.py")
        env.commit("rename")
        env.write("tests/test_new.py", "import os\n\n\ndef test_all_new():\n    assert os.sep != os.pathsep\n")
        env.git("rm", "-q", "tests/test_brief.py")
        env.write("app.py", "import os\n\n\ndef f():\n    try:\n        return os\n    except:  # noqa: E722\n        pass\n")
        env.commit("rewrite")
        self.assertEqual(self.shown(self.implemented(env)),
                         ["- Deleted test file: tests/test_gone.py", "- Silenced warning: app.py, line 7"])


class Narrowed(Lowered):
    """A silencing that names nothing new raises nothing, however it is laid out."""

    def quiet(self, before, after):
        env = self.opened(before)
        for name, text in after.items():
            env.write(name, text)
        env.commit("my work")
        self.assertNotIn("Lowered bar", self.implemented(env))

    def test_a_new_layout_of_an_annotation_raises_nothing(self):
        line, spread = "#[allow(dead_code, unused_variables)]\n", "#[allow(\n    dead_code,\n    unused_variables,\n)]\n"
        java = 'class A {{\n  @SuppressWarnings({})\n  void a() {{}}\n}}\n'
        self.quiet({"a.rs": line + "fn a() {}\n", "b.rs": spread + "fn b() {}\n",
                    "A.java": java.format('{\n    "unchecked",\n    "rawtypes"\n  }')},
                   {"a.rs": spread + "fn a() {}\n", "b.rs": "#[allow(dead_code)]\nfn b() {}\n",
                    "A.java": java.format('"unchecked"')})

    def test_the_words_of_a_reason_are_no_rule(self):
        self.quiet({"a.rs": "#[allow(dead_code)]\nfn a() {}\n",
                    "b.rs": '#[allow(dead_code, reason = "old words")]\nfn b() {}\n'},
                   {"a.rs": '#[allow(dead_code, reason = "called from C")]\nfn a() {}\n',
                    "b.rs": '#[allow(dead_code, reason = "new words")]\nfn b() {}\n'})

    def test_a_reason_in_a_comment_hides_no_rule(self):
        old = '#[allow(\n    dead_code, // reason = "used by C"\n)]\nfn a() {}\n'
        env = self.opened({"a.rs": old})
        env.write("a.rs", old.replace("\n)]", "\n    unused_variables,\n)]"))
        env.commit("my work")
        self.assertEqual(self.shown(self.implemented(env)), ["- Silenced warning: a.rs, line 1"])

    def test_two_directives_on_one_line_made_narrower_raise_nothing(self):
        self.quiet({"app.py": "x = int()  # type: ignore  # noqa\n"},
                   {"app.py": "x = int()  # type: ignore[attr-defined]  # noqa: E501\n"})


class Large(Lowered):
    def test_the_added_mark_is_named_not_an_old_one_between_edited_lines(self):
        def tests(new):
            lines = []
            for n in range(200):
                lines += ["@unittest.skip"] * (n % 10 == 0 or new and n == 25)
                lines += [f"def test_{n}{'_renamed' * (new and n in (99, 100))}():", "    pass", ""]
            return lines

        env = self.opened({"tests/test_long.py": "\n".join(tests(False))})
        text = tests(True)
        env.write("tests/test_long.py", "\n".join(text))
        env.commit("one more test off")
        added = text.index("def test_25():")
        self.assertEqual(self.shown(self.implemented(env)),
                         [f"- New skip or only mark: tests/test_long.py, line {added}"])

    def test_a_long_test_file_is_compared_in_little_time(self):
        def java(new):
            tests = [["    @Test", *["    @Disabled"] * (n % 40 == 0 or new and n == 2997), f"    void t{n}() {{",
                      f"        assertEquals({n}, f({n + (new and n % 5 == 0)}));", "    }", ""] for n in range(3000)]
            return ["class ATest {", *[line for one in tests for line in one], "}"]

        env = self.opened({"src/test/java/ATest.java": "\n".join(java(False))})
        text = java(True)
        env.write("src/test/java/ATest.java", "\n".join(text))
        env.commit("one more test off, many edited")
        started = time.monotonic()
        said = self.implemented(env)
        # Under a second for the comparison; comparing without difflib's shortcut takes a minute.
        self.assertLess(time.monotonic() - started, 30)
        added = max(number for number, line in enumerate(text, 1) if line == "    @Disabled")
        self.assertEqual(self.shown(said), [f"- New skip or only mark: src/test/java/ATest.java, line {added}"])

    def test_a_file_on_either_side_of_1000_lines_is_compared_in_little_time(self):
        def java(count, new):
            tests = [["    @Test", *["    @Disabled"] * (n % 5 == 0 or new and n == count - 3), f"    void t{n}() {{",
                      f"        assertEquals({n}, f({n + new}));", "    }", ""] for n in range(count)]
            return "\n".join(["class ATest {", *[line for one in tests for line in one], "}"])

        for count, lines, seconds in ((189, 986, 3), (375, 1953, 0.4)):
            with self.subTest(lines=lines):
                then, now = java(count, False), java(count, True)
                self.assertEqual(len(now.split("\n")), lines)
                before, after = (flow_lowered.marks("src/test/java/ATest.java", text) for text in (then, now))
                started = time.process_time()
                fresh, _ = flow_lowered.compared(before, after, [], lambda: (then, now))
                # 986 lines, compared exactly, take 0.1 to 0.3 s, and once for each mark 4 to 10 s. 1953 lines take 0.07 s
                # with difflib's shortcut and over 1 s without.
                self.assertLess(time.process_time() - started, seconds)
                added = max(n for n, line in enumerate(now.split("\n"), 1) if line == "    @Disabled")
                self.assertEqual([mark.number for mark in fresh], [added])



class OddNames(Lowered):
    def test_a_name_that_is_not_utf_8_loses_nothing_after_a_merge(self):
        env = self.opened()
        name = "caf\udce9.py"  # the byte E9, as Python holds a path that is not UTF-8

        def index(text):
            env.write("blob.txt", text)
            blob = env.git("hash-object", "-w", "blob.txt").strip()
            env.git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")

        # Their side is made first: a checkout after the odd name is indexed names it, and the helper reads UTF-8.
        env.git("checkout", "-q", "-b", "theirs")
        env.write("their.py", "X = 1\n")
        env.commit("theirs")
        env.git("checkout", "-q", "master")
        index("import os  # noqa\n")
        env.git("update-index", "--skip-worktree", name)
        (env.repo / "blob.txt").unlink()
        env.write("settings.py", f"KEY = '{TOKEN}'\n")
        env.git("add", "settings.py")
        env.git("commit", "-qm", "mine")
        env.git("merge", "-q", "--no-edit", "--no-stat", "theirs")
        said = self.shown(self.implemented(env))
        self.assertRegex(said[0], "^- Key shape: settings.py")
        self.assertEqual(said[1:], ["- Silenced warning: caf\\udce9.py, line 1"])

    def test_a_name_is_shown_as_it_is_and_a_submodule_named_like_a_source_file_stops_nothing(self):
        env = self.opened()
        (env.repo / "vendor" / "chart.js").mkdir(parents=True)
        env.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},vendor/chart.js")
        env.git("commit", "-qm", "a submodule")
        env.git("branch", "theirs")
        env.git("update-index", "--cacheinfo", f"160000,{'2' * 40},vendor/chart.js")
        env.git("commit", "-qm", "the submodule moved on")
        env.write("tests/two  spaces/test_\a.py", SKIPPED)
        env.git("add", "tests")
        env.git("commit", "-qm", "my test")
        env.git("checkout", "-q", "theirs")
        env.write("their.py", "X = 1\n")
        env.git("add", "their.py")
        env.git("commit", "-qm", "theirs")
        env.git("checkout", "-q", "master")
        env.git("merge", "-q", "--no-edit", "theirs")
        self.assertEqual(self.shown(self.implemented(env)),
                         ["- New skip or only mark: tests/two  spaces/test_\\x07.py, line 5"])


class Patterns(unittest.TestCase):
    def test_each_language_reads_its_marks_and_no_string_or_comment_that_only_names_one(self):
        for path, rows in CASES.items():
            text = "".join(line + "\n" for _, line in rows)
            with self.subTest(path):
                self.assertEqual(sorted((mark.number, mark.kind) for mark in flow_lowered.marks(path, text)),
                                 [(number, kind) for number, (kind, _) in enumerate(rows, 1) if kind])

    def read_in_time(self, path, text):
        def stop(*_):
            raise AssertionError(f"still reading {path} after 20 s")

        self.addCleanup(signal.signal, signal.SIGALRM, signal.signal(signal.SIGALRM, stop))
        self.addCleanup(signal.alarm, 0)
        signal.alarm(20)
        return [(mark.number, mark.kind) for mark in flow_lowered.marks(path, text)]

    def test_a_long_line_of_calls_is_read_in_little_time(self):
        rows = "[new Date(2026, 0).getTime(), 0], " * 60
        text = f"test.each([{rows}])('x', fn)\ntest.each([{rows}]).skip('x', fn)\n"
        self.assertEqual(self.read_in_time("src/a.test.ts", text), [(2, "skip")])

    def test_many_unclosed_rust_attributes_are_read_in_little_time(self):
        self.assertEqual(self.read_in_time("src/lib.rs", "#[cfg_attr(ignore\n" * 3000), [])

    def test_a_skip_on_the_line_after_the_bracket_is_seen(self):
        text = "pytestmark = [\n    pytest.mark.skip(reason='slow'),\n]\n"
        self.assertEqual(self.read_in_time("tests/test_a.py", text), [(1, "skip")])
        one_line = "pytestmark = [pytest.mark.skip(reason='slow')]\n"
        for old, new in ((one_line, text), (text, one_line)):
            marks = [flow_lowered.marks("tests/test_a.py", each) for each in (old, new)]
            self.assertEqual(flow_lowered.compared(*marks, [], lambda: (old, new))[0], [])

    def test_each_provider_has_a_shape_and_an_example_is_left_out(self):
        values = ["AKIA" + "Q" * 16, "ghp_" + "a" * 36, "github_pat_" + "a" * 22, "glpat-" + "a" * 20,
                  "sk-ant-" + "a" * 24, "sk-proj-" + "a" * 24, "xoxb-" + "1" * 12, "AIza" + "a" * 35,
                  "sk_live_" + "a" * 24, "npm_" + "a" * 36, "-----BEGIN " + "RSA PRIVATE KEY-----"]
        quiet = ["AKIA" + "IOSFODNN7EXAMPLE", "password = 'hunter2hunter2'", "task-ant-" + "a" * 24]
        found = flow_lowered.keys([("c", "f", number, line) for number, line in enumerate(values + quiet, 1)])
        self.assertEqual(sorted(number for number, *_ in found["f"]), list(range(1, len(values) + 1)))
        self.assertNotIn("a" * 20, flow_lowered.redacted(" ".join(values)))

    def test_a_private_key_that_replaced_another_is_named_beside_it(self):
        found = flow_lowered.keys([(commit, "id_rsa", 1, "-----BEGIN " + "RSA PRIVATE KEY-----") for commit in "ab"])
        self.assertEqual(sorted(commit for *_, commit in found["id_rsa"]), ["a", "b"])


class Fix(Lowered):
    def test_each_kind_is_shown_in_a_fix(self):
        env = self.env()
        env.write("tests/test_gone.py", PLAIN)
        env.commit("before the work")
        self.diagnosed(env)
        self.have(env, "tdd")
        lower(env.repo, env.commit)
        self.all_four(self.shown(self.ok(env, "done", "diagnose", *self.fixing(env))))


class Older(Tickets):
    """A build of several tickets whose start already holds a test file."""

    def ticket_file(self, n, **said):
        self.env.write("tests/test_gone.py", PLAIN)
        return super().ticket_file(n, **said)


class TicketReturn(Lowered):
    def test_each_kind_is_shown_at_accept_in_a_reviewers_brief_and_in_the_report(self):
        t = Older(self, name="older")
        t.brief(1, "01")
        repo = t.worktree(1)
        lower(repo, lambda message: (t.git("add", "-A", repo=repo), t.git("commit", "-qm", message, repo=repo)))
        t.work(1, 1, repo=repo)
        said = t.ok("accept", "1")
        self.all_four(self.shown(said))
        t.ok("brief", "4", "--role", "reviewer", *WORK, "--of", "1", "--end", t.git("rev-parse", "HEAD", repo=repo))
        brief = t.brief_path(4).read_text(encoding="utf-8")
        self.all_four([line for line in brief.splitlines() if any(re.match(s, line) for s in ALL_FOUR)])
        t.merge(1)
        for n in (2, 3):
            t.ticket(n, n)
        t.have("code-review")
        done = t.ok("done", "implement", "--check", t.integration_check())
        self.all_four(self.shown(done))
        self.assertNotIn("Give these lines", done)
        t.have("retro", "writing-for-agents")
        t.ok("done", "review", "--findings", str(t.whole_review()))
        report = t.ok("done", "retro", "--smooth", "ticket 01: its return; ticket 02: its return; ticket 03: its return", "--met",
                      f"all: {t.integration_check('final')}")
        self.all_four(self.look_first(report)[:4])
        self.assertNotIn(TOKEN, said + brief + done + report)


class ReviewersRange(Lowered):
    def test_a_reviewers_brief_lists_nothing_of_another_ticket_or_of_before_its_range(self):
        t = Older(self, name="older")
        t.brief(1, "01")
        t.brief(2, "02")
        one, two = t.worktree(1), t.worktree(2)
        lower(one, lambda message: (t.git("add", "-A", repo=one), t.git("commit", "-qm", message, repo=one)))
        t.work(1, 1, repo=one)
        t.ok("accept", "1")
        t.merge(1)
        t.git("merge", "-q", "--no-edit", "master", repo=two)
        t.work(2, 2, repo=two)
        t.ok("brief", "4", "--role", "reviewer", *WORK, "--of", "2", "--end", t.git("rev-parse", "HEAD", repo=two))
        self.assertNotIn("Lowered bar", t.brief_path(4).read_text(encoding="utf-8"))
        t.env.commit("nothing")
        t.ok("brief", "5", "--role", "reviewer", *WORK, "--start", "HEAD~1")
        self.assertNotIn("Lowered bar", t.brief_path(5).read_text(encoding="utf-8"))

    def test_a_reviewers_brief_lists_what_accept_lists_after_a_fast_forward_to_an_unaccepted_ticket(self):
        t = Older(self, name="older")
        t.brief(1, "01")
        t.brief(2, "02")
        one, two = t.worktree(1), t.worktree(2)
        lower(one, lambda message: (t.git("add", "-A", repo=one), t.git("commit", "-qm", message, repo=one)))
        t.work(1, 1, repo=one)
        t.git("merge", "-q", "--no-edit", t.git("branch", "--show-current", repo=one).strip(), repo=two)
        t.work(2, 2, repo=two)
        t.ok("brief", "4", "--role", "reviewer", *WORK, "--of", "2", "--end", t.git("rev-parse", "HEAD", repo=two))
        self.assertNotIn("Lowered bar", t.brief_path(4).read_text(encoding="utf-8"))
        self.assertNotIn("Lowered bar", t.ok("accept", "2"))


if __name__ == "__main__":
    unittest.main()
