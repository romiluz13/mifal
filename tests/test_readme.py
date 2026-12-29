import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from support import REPO, Sandbox, changed, snapshot, git
from test_ci_time import TIMED
from test_content import SHIPPED, denied, tracked
from test_lifecycle import planned_paths

sys.path.insert(0, str(Path(__file__).resolve().parent / "helpers"))
import readme_writes  # noqa: E402

README = REPO / "README.md"
INSTALL = REPO / "docs" / "INSTALL.md"
TRUST = REPO / "docs" / "TRUST.md"
HARNESSES = ("claude", "codex", "droid", "pi", "opencode")
FAMILIES = ("Claude Code", "Codex", "Droid", "Pi", "OpenCode")
SH = re.compile(r"(?ms)^```sh\n(.*?)^```")
URL = re.compile(r"git clone (\S+)")


def text(path=README):
    return path.read_text(encoding="utf-8")


# The recorded live check behind TRUST.md's limits: one Mac, one date, kept by the maintainer. Pinning it makes
# an upgrade a deliberate, reviewed change to that claim and TRUST.md together; it is not evidence anything was observed.
RECORDED_CHECK = "one Mac on 2026-10-25"


def limits():
    """TRUST.md from "What is not proven yet" up to doctor's audit: the unproven list and the recorded live check."""
    return re.search(r"(?ms)^## What is not proven yet\n(.*?)^## Doctor's skill-filter audit", text(TRUST)).group(1)


def paragraphs(page):
    """Each paragraph, list item and table row of a page as one line, without its code blocks."""
    page = re.sub(r"(?ms)^```.*?^```", "", page)
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n|\n(?=\s*(?:[-*|]|\d+\.))", page) if p.strip()]


def matts_skills():
    components = json.loads(text(REPO / "third_party" / "provenance.json"))["components"]
    return set(next(c for c in components if c["name"] == "mattpocock-skills")["skills"])


class Readme(Sandbox):
    def generated_table(self):
        self.harness_fakes(*HARNESSES)
        before = snapshot(self.home)
        preview = self.install("--dry-run")
        self.install()
        planned = planned_paths(preview.stdout)
        self.assertEqual(planned, changed(before, snapshot(self.home)))
        return readme_writes.table(self.home, planned)

    def test_the_writes_table_matches_a_dry_run_with_all_five_harnesses(self):
        self.assertEqual(readme_writes.section(text(INSTALL)), self.generated_table(),
                         "regenerate it with: python3 tests/helpers/readme_writes.py")

    def test_every_command_runs_as_written_in_a_disposable_home(self):
        blocks = SH.findall(text()) + SH.findall(text(INSTALL))
        self.assertTrue(SH.findall(text()))
        self.assertIn("mifal uninstall", "".join(SH.findall(text(INSTALL))))
        url = URL.search(text()).group(1)
        origin = self.root / "origin.git"
        env = dict(self.env(), GIT_CONFIG_NOSYSTEM="1")
        commit = ["git", "-C", str(self.clone), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        for args in (["git", "init", "-q", "-b", "main", str(self.clone)], commit + ["add", "-A"],
                     commit + ["commit", "-q", "-m", "release"],
                     ["git", "clone", "-q", "--bare", str(self.clone), str(origin)]):
            git(args, env=env)
        (self.home / ".gitconfig").write_text(f'[url "{origin}"]\n\tinsteadOf = {url}\n')
        self.fake("brew", "")
        script = "set -eu\n" + "\n".join(blocks)
        result = self.run_cmd("/bin/bash", "-c", script, check=False,
                              PATH=f"{self.home}/.local/bin:{self.fakebin}:/usr/bin:/bin")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("doctor: ", result.stdout)
        self.assertNotRegex(result.stdout, r"(?m)^FAIL")

    def test_nothing_personal_in_the_readme_or_its_docs(self):
        for path in (README, INSTALL, TRUST):
            rel = str(path.relative_to(REPO))
            self.assertEqual([line for line in text(path).splitlines() if denied(rel, line)], [], rel)

    def test_the_readme_links_what_is_checked_by_a_program_and_what_relies_on_the_agent(self):
        self.assertRegex(text(TRUST), r"(?m)^## What is checked, and what relies on the agent")
        self.assertIn("(docs/TRUST.md)", text())
        self.assertIn("(docs/INSTALL.md)", text())

    def test_the_limits_are_agent_agnostic_and_name_every_family(self):
        section = limits()
        self.assertIn("agent-agnostic", section)
        for family in FAMILIES:  # every family Mifal wires, not a per-agent results table
            with self.subTest(family=family):
                self.assertIn(family, section)
        self.assertNotIn("| macOS", section)
        self.assertIn(RECORDED_CHECK, section)
        self.assertIn("kept by the maintainer, not in this repository", section)

    def test_the_limits_are_all_stated(self):
        section = limits()
        for phrase in ("entry gate", "edited before asking", "not a measure of reliability",
                       "experimental", "fake agents", "audited passively by `mifal doctor`", "`disabledSkills`",
                       "`[[skills.config]]`", "`permission.skill`", "no sandbox or isolation",
                       "not live-checked", "never edits or runs a hook"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_the_limits_keep_the_recorded_rows_and_levels(self):
        # The recorded check's per-version, per-model rows and levels, restored after the
        # table-to-prose rewrite: an upgrade drops these only by editing this pin on purpose.
        section = limits()
        for row in ("Claude Code 2.1.310 with Sonnet 5.5 and with Opus 5.5",
                    "Codex 0.164.0 with GPT-6.1-Sol",
                    "Droid 0.249.0 with GLM 5.3",
                    "Pi 1.4.0 with Claude Sonnet 5 via GitHub Copilot",
                    "OpenCode 1.19.4 with GLM-5.3-Flash Free and DeepSeek V4.1 Flash Free"):
            with self.subTest(row=row):
                self.assertIn(row, section)
        for level in ("**L1**", "**L2**", "**L3**", "**L4**"):
            with self.subTest(level=level):
                self.assertIn(level, section)
        self.assertIn("except the Claude Code 2.1.310, Opus 5.5 row, which was not run", section)
        self.assertIn("L1 was partial on every row", section)
        self.assertIn("failed on Pi and OpenCode", section)

    def test_the_front_page_is_honest_about_what_is_unproven_and_links_the_whole_list(self):
        section = re.search(r"(?ms)^## What is not proven yet\n(.*?)^## ", text()).group(1)
        for phrase in ("Nothing forces an agent", "no sandbox", "experimental", "fake agents", "0.2.4", "Pi and OpenCode",
                       "(docs/TRUST.md)"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_no_paragraph_is_a_wall_of_text(self):
        for path in (README, INSTALL, TRUST):
            for paragraph in paragraphs(text(path)):
                with self.subTest(page=path.name, starts=paragraph[:60]):
                    self.assertLessEqual(len(paragraph), 600)

    def test_the_map_shows_every_shipped_skill_of_matts(self):
        diagram = re.search(r"(?ms)^```mermaid\n(.*?)^```", text()).group(1)
        table = re.search(r"(?ms)When Mifal starts each one(.*?)</details>", text()).group(1)
        page = re.search(r'(?s)<section[^>]*id="skills".*?</section>', text(REPO / "site" / "index.html"))
        for name, part in (("README diagram", diagram), ("README table", table), ("site", page and page.group(0))):
            with self.subTest(map=name):
                self.assertEqual({s for s in matts_skills()
                                  if not re.search(r"(?<![\w-])" + re.escape(s) + r"(?![\w-])", part or "")}, set())

    def test_the_readme_says_herdr_stays_and_how_to_remove_it(self):
        self.assertRegex(text(INSTALL), r"Herdr stays installed")
        self.assertIn("brew uninstall herdr", text(INSTALL))


class Release(unittest.TestCase):
    """A version bump carries its notes and reaches every place that names it; no test may pin the version it was written at."""

    def version(self):
        return text(REPO / "VERSION").strip()

    def test_the_changelogs_first_heading_is_the_version(self):
        first = re.search(r"(?m)^## (.*)$", text(REPO / "CHANGELOG.md"))
        self.assertEqual(first.group(1).strip() if first else None, self.version(),
                         "the newest CHANGELOG heading must be exactly VERSION, with nothing after it")

    def test_the_readme_status_line_and_bug_template_name_the_version(self):
        for name, pattern in (("README.md", r"(?m)^\*\*\w+\*\*, version (\S+?)\.(?:\s|$)"),
                              (".github/ISSUE_TEMPLATE/bug.yml", r'(?m)^\s*placeholder: "Mifal (\S+?),')):
            with self.subTest(name=name):
                found = re.findall(pattern, text(REPO / name))
                self.assertEqual(found, [self.version()], f"{name} must name VERSION exactly once")

    def test_no_test_file_holds_the_current_version(self):
        literal = re.compile(r"(?<![\d.])" + re.escape(self.version()) + r"(?!\.?\d)")
        tests = [p for p in tracked()
                 if p.startswith("tests/") or "/tests/" in p or Path(p).name.startswith("test_")]
        self.assertIn("tests/test_readme.py", tests)
        found = [f"{p}:{n}" for p in tests for n, line in enumerate(
            (REPO / p).read_text(encoding="utf-8", errors="replace").splitlines(), 1) if literal.search(line)]
        self.assertEqual(found, [], "a test that names the current version goes stale at the next bump; "
                                   "read VERSION instead")


class CurrentText(unittest.TestCase):
    """What the pages say about Mifal today; CHANGELOG and the records of past releases are history."""

    PAGES = ("README.md", "AGENTS.md", "CONTRIBUTING.md", "SECURITY.md", "docs/INSTALL.md", "site/index.html",
             ".github/ISSUE_TEMPLATE/bug.yml")
    ONE_SYSTEM = re.compile(r"(?i)macos only|your mac\b|on this mac\b|your macos\b|macos and python|"
                            r"platform-macos[)?]|linux and windows are not")

    def test_no_page_says_macos_is_the_only_system(self):
        found = [f"{name}: {m.group(0)}" for name in self.PAGES
                 for m in self.ONE_SYSTEM.finditer(text(REPO / name))]
        self.assertEqual(found, [])
        for name in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "site/index.html"):
            with self.subTest(name=name):
                self.assertIn("Linux", text(REPO / name))

    def test_every_skill_count_is_the_shipped_count(self):
        for name in ("README.md", "docs/INSTALL.md", "site/index.html"):
            with self.subTest(name=name):
                found = re.findall(r"\b(\d+) skills\b", text(REPO / name))
                self.assertEqual(set(found), {str(len(SHIPPED))})

    def test_the_site_installs_with_the_readme_s_commands(self):
        shown = re.search(r'(?s)<pre id="commands"[^>]*>(.*?)</pre>', text(REPO / "site/index.html"))[1]
        parts = [part.strip() for line in shown.replace("&amp;", "&").splitlines()
                 for part in line.replace("$ ", "", 1).replace("~/.local/bin/", "").split("&&")]
        self.assertEqual(len(parts), 5)
        for part in parts:
            with self.subTest(part):
                self.assertIn(f"\n{part}\n", text(REPO / "README.md"))

    def test_every_link_into_the_site_lands(self):
        ids = set(re.findall(r'\bid="([^"]+)"', text(REPO / "site/index.html")))
        for name in ("README.md", "CONTRIBUTING.md"):
            with self.subTest(name=name):
                links = re.findall(re.escape("https://romiluz13.github.io/mifal/") + r"#([\w-]+)", text(REPO / name))
                self.assertEqual(set(links) - ids, set())

    def test_the_credits_name_no_project_that_ships_nothing(self):
        for name in ("README.md", "site/index.html"):
            with self.subTest(name=name):
                self.assertNotIn("Superpowers", text(REPO / name))


class MaintainerPages(unittest.TestCase):
    def test_the_jobs_said_to_report_their_time_are_the_ones_that_do(self):
        sentence = re.search(r"(?m)^   The (.*?) jobs end with a step", text(REPO / "MAINTAINING.md"))[1]
        self.assertEqual(sorted(re.findall(r"`([\w-]+)`", sentence)), sorted(j for jobs in TIMED.values() for j in jobs))

    def test_tests_that_need_a_release_tag_are_not_all_said_to_be_opt_in(self):
        self.assertIn("test_only_what_runs.py", text(REPO / "MAINTAINING.md"))

    def test_the_steps_for_taking_renaming_and_dropping_a_skill_name_every_place(self):
        page = text(REPO / "MAINTAINING.md")
        for place in ('"paths"', "SHIPPED", "test_content.py", "test_workflow_map.py", '"was"'):
            with self.subTest(place):
                self.assertIn(place, page)

    def test_the_way_out_of_a_late_hook_is_one_that_works(self):
        row = next(line for line in text(REPO / "docs/INSTALL.md").splitlines()
                   if line.startswith("| A hook that appears later"))
        self.assertIn("Remove the hook, or run `mifal uninstall`", row)

class RunScript(unittest.TestCase):
    """Any argument to tests/run.sh skips the shipped suites; the person running it is told, and so is a contributor."""

    def test_an_argument_says_the_shipped_suites_did_not_run(self):
        result = subprocess.run(["/bin/bash", str(REPO / "tests" / "run.sh"), "-k", "no_test_is_named_this"],
                                capture_output=True, text=True, timeout=600)
        self.assertIn("the shipped suites did not run", result.stderr)
        self.assertRegex(text(REPO / "CONTRIBUTING.md"), r"Any other argument[^.]*skips the shipped suites")


if __name__ == "__main__":
    unittest.main()
