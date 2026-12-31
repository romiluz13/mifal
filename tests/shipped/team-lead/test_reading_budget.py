"""What a lead reads before its first dispatch: one list of files, one sum, and no pointer that quietly adds a file.

The sum counts bytes, a proxy for tokens. It does not show that a lead reads the files, or reads nothing else.
"""
import re
import unittest

from flow_env import READ_ENTRY, Env
from paths import SCRIPTS

SKILLS = SCRIPTS.parents[1]
GUIDE = SKILLS.parent / "guide" / "AGENTS.md"
BUDGET = 41_000
HERDR_BUDGET = 55_000
# Set at the sum measured when the list was made. It may not grow: a new sentence replaces an old one.
TEAM_BUDGET = 89_000
ENTRY = SKILLS / "engineering-workflow" / "SKILL.md"
TEAM_LEAD = SKILLS / "team-lead" / "SKILL.md"
# The one list of what a lead reads before its first dispatch, without Herdr. Flow's output is measured beside it.
FIRST = (GUIDE, ENTRY, SKILLS / "ask-matt" / "SKILL.md", TEAM_LEAD)
# What the same lead reads on top when Herdr is the channel. The upstream herdr skill is read later, for a command
# herdr.md lacks. Desktop's own manual, `hc --skill`, belongs to the installed hc and cannot be measured here, so no
# listed page may send a lead to it.
HERDR = SKILLS / "team-lead" / "references" / "herdr.md"
HERDR_PATHS = {"herdr TUI": (HERDR,),
               "Herdr Desktop": (HERDR, HERDR.with_name("herdr-desktop.md"), SKILLS / "herdr-core" / "SKILL.md")}
# What a new team whose agents run in parallel reads on top, still before its first dispatch: the two guides and
# the grilling skills.
PARALLEL = (TEAM_LEAD.parent / "references" / "communication.md", TEAM_LEAD.parent / "references" / "team-memory.md",
            *(SKILLS / name / "SKILL.md" for name in ("grill-with-docs", "grilling", "domain-modeling")))
# Ask Matt is Matt's and names skills, not files to read first, so its pointers are not judged here.
OURS = (GUIDE, ENTRY, TEAM_LEAD)
# Every other file those three send a reader to, with the words, in the same paragraph, that put it at another moment.
LATER = {
    "engineering-workflow/references/workflow-map.md": r"\) row before you start it",
    "engineering-workflow/references/record-card.md": r"\) \(only for a record kept by hand\)",
    "engineering-workflow/references/phase-record.md": r"\) when a refusal is unclear",
    "engineering-workflow/references/verify-recipe.md": r"None: see the \[recipe\]",
    "team-lead/references/ux-acceptance.md": r"For changed user journeys, [^.]*, read \[UI/UX acceptance\]",
    "team-lead/references/herdr.md": r"when Herdr is the channel: read \[herdr\]\([^)]*\) before the first brief, launch or prompt",
    "team-lead/references/moments.md": r"\[moments\]\([^)]*\) when it comes",
    "team-lead/references/team-memory.md": r"\[team memory\]\([^)]*\) (when you create it|on a return)",
    "team-lead/references/communication.md": r"\[communication\]\([^)]*\) when the channel or an identity is unclear, the "
                                             r"work is ambiguous or consequential, or agents run in parallel",
    "team-lead/references/messages.md": r"\[messages\]\([^)]*\) when a brief feels weak",
    "team-lead/references/contracts/compliance.md": r"With tiered instruction checks, read the \[compliance contract\]",
    "team-lead/stewardship/README.md": r"\[stewardship\]\([^)]*\) when no listed skill description settles the specialist",
    "team-lead/roles/README.md": r"\[roles\]\([^)]*\) when you onboard a durable teammate",
}
HERDR_LATER = {
    "herdr-desktop.md": r"Herdr Desktop\. .*\[herdr-desktop\]",
    "herdr-watch.md": r"To stop one that is `working`|To free one whose ticket was accepted|with no return is not completion|open it when its moment comes|"
                      r"duties in herdr\.md",
    "herdr.md": r"^Read with \[herdr\]|goes? to \[Blocked\]",
    "ring.md": r"for a brief kept by hand, copy that text in",
    "moments.md": r"A return that closes the attempt goes to \[M5\]|\[M4\]\([^)]*\) says whose answer it is",
}
LINK = re.compile(r"\]\(([^)\s]+)\)|`(?:~/\.agents/skills/)?([\w-]+/[\w./-]+\.md)`")


def pointers(path):
    """(target, paragraph) of every file `path` names, links and pool paths alike."""
    for paragraph in re.split(r"\n\s*\n|\n(?=\s*(?:- |\* |\d+\. |\|))", path.read_text(encoding="utf-8")):
        for link, pooled in LINK.findall(paragraph):
            if pooled and not (SKILLS / pooled.split("/", 1)[0]).is_dir():
                continue
            target = link.split("#", 1)[0]
            if "://" in target or not (pooled or target.endswith(".md")):
                continue
            yield SKILLS / pooled if pooled else (path.parent / target).resolve(), " ".join(paragraph.split())


@unittest.skipUnless(GUIDE.is_file(), "an installed Pool has no Guide beside it")
class ReadingBudgetTests(unittest.TestCase):
    def flow_output(self):
        """What flow prints to a lead, on the team's record, from the `start` the entry teaches to its
        first brief, the griller's, with an installed user's paths: where this checkout and the temporary folder stand is
        no part of what a lead reads."""
        env = Env()
        self.addCleanup(env.close)
        printed = []
        plan, record = env.plan(), ["--record", str(env.repo / ".team" / "state.md")]
        for args in (["start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py",
                      "--request", "request.md", *READ_ENTRY], [],
                     ["brief", "1", "--role", "griller", "--goal", "settle the plan", "--done", "findings: the rounds",
                      "--stop", "Stop after three rounds.", "--plan", str(plan)]):
            done = env.flow(*args, *record)
            self.assertEqual(done.returncode, 0, done.stderr)
            printed.append(done.stdout)
        text = "".join(printed)
        for here, installed in ((SKILLS.parent, "~/.agents"), (env.tmp, "~/Dev")):
            for path in sorted({str(here.resolve()), str(here)}, key=len, reverse=True):
                text = text.replace(path, installed)
        return len(text.encode("utf-8"))

    def test_the_reading_before_the_first_dispatch_fits_the_budget(self):
        sizes = {str(p.relative_to(SKILLS.parent)): p.stat().st_size for p in FIRST}
        sizes["flow's own output"] = self.flow_output()
        self.assertLessEqual(sum(sizes.values()), BUDGET, f"{sum(sizes.values())} bytes: {sizes}")

    def test_the_reading_on_herdr_fits_its_budget(self):
        printed = self.flow_output()
        for channel, files in HERDR_PATHS.items():
            with self.subTest(channel=channel):
                sizes = {str(p.relative_to(SKILLS.parent)): p.stat().st_size for p in FIRST + files if p.is_file()}
                sizes["flow's own output"] = printed
                self.assertLessEqual(sum(sizes.values()), HERDR_BUDGET, f"{sum(sizes.values())} bytes: {sizes}")
                self.assertEqual([p.name for p in files if not p.is_file()], [])

    def test_the_reading_of_a_new_parallel_team_on_desktop_fits_its_budget(self):
        files = FIRST + HERDR_PATHS["Herdr Desktop"] + PARALLEL
        self.assertEqual([p.name for p in files if not p.is_file()], [])
        sizes = {str(p.relative_to(SKILLS.parent)): p.stat().st_size for p in files}
        sizes["flow's own output"] = self.flow_output()
        self.assertLessEqual(sum(sizes.values()), TEAM_BUDGET, f"{sum(sizes.values())} bytes: {sizes}")

    def test_no_listed_page_sends_the_lead_to_a_manual_the_count_cannot_see(self):
        for path in FIRST + HERDR_PATHS["Herdr Desktop"] + PARALLEL:
            with self.subTest(file=path.name):
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bhc\s+--skill\b")
        for path in (HERDR.with_name("herdr-desktop.md"), SKILLS / "herdr-core" / "SKILL.md"):
            with self.subTest(file=path.name, says="help for a missing command"):
                self.assertIn("`hc <command> --help`", path.read_text(encoding="utf-8"))

    def test_no_listed_file_sends_the_lead_to_an_unlisted_one_before_the_first_dispatch(self):
        first, used = {p.resolve() for p in FIRST}, set()
        for source in OURS:
            for target, paragraph in pointers(source):
                if target.resolve() in first or "<name>" in str(target):
                    continue
                with self.subTest(source=source.parent.name, target=target.name):
                    self.assertTrue(target.is_file(), f"{target} does not exist")
                    name = target.resolve().relative_to(SKILLS.resolve()).as_posix()
                    self.assertIn(name, LATER, "not in the reading list and not held to a later moment")
                    self.assertRegex(paragraph, LATER[name])
                    used.add(name)
        self.assertEqual(used, set(LATER), "a condition for a pointer that is gone says nothing")

    def test_the_herdr_pages_send_the_lead_on_only_at_a_named_moment(self):
        used = set()
        for source in (HERDR, HERDR.with_name("herdr-desktop.md")):
            for target, paragraph in pointers(source):
                with self.subTest(source=source.name, target=target.name):
                    self.assertTrue(target.is_file(), f"{target} does not exist")
                    self.assertRegex(paragraph, HERDR_LATER.get(target.name, r"(?!)"))
                    used.add(target.name)
        self.assertEqual(used, set(HERDR_LATER))


if __name__ == "__main__":
    unittest.main()
