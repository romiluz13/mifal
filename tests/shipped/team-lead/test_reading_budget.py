"""What a lead reads before its first dispatch: one list of files, one sum, and no pointer that quietly adds a file.

The sum counts bytes, a proxy for tokens. It does not show that a lead reads the files, or reads nothing else.
"""
import re
import unittest

from flow_env import READ_ENTRY, Env
from paths import SCRIPTS

SKILLS = SCRIPTS.parents[1]
GUIDE = SKILLS.parent / "guide" / "AGENTS.md"
BUDGET = 40_000
ENTRY = SKILLS / "engineering-workflow" / "SKILL.md"
TEAM_LEAD = SKILLS / "team-lead" / "SKILL.md"
# The one list of what a lead reads before its first dispatch, without Herdr. Flow's output is measured beside it.
FIRST = (GUIDE, ENTRY, SKILLS / "ask-matt" / "SKILL.md", TEAM_LEAD)
# Ask Matt is Matt's and names skills, not files to read first, so its pointers are not judged here.
OURS = (GUIDE, ENTRY, TEAM_LEAD)
# Every other file those three send a reader to, with the words, in the same paragraph, that put it at another moment.
LATER = {
    "ask-matt/PHASE-BOUNDARIES.md": r"when the choice is unclear",
    "engineering-workflow/references/workflow-map.md": r"when a step or skill is unclear|before you start it",
    "engineering-workflow/references/record-card.md": r"only for a record kept by hand",
    "engineering-workflow/references/phase-record.md": r"when a refusal",
    "team-lead/references/ux-acceptance.md": r"[Ff]or changed user journeys",
    "team-lead/references/herdr.md": r"[Ww]hen Herdr is the channel|across Herdr panes",
    "team-lead/references/moments.md": r"when its moment comes|when it comes",
    "team-lead/references/team-memory.md": r"when you create|on a return|when one lifts",
    "team-lead/references/communication.md": r"[Ww]hen ",
    "team-lead/references/messages.md": r"[Ww]hen ",
    "team-lead/references/review-routing.md": r"[Ww]hen ",
    "team-lead/references/contracts/compliance.md": r"[Ww]ith tiered instruction checks",
    "team-lead/references/contracts/doorbell.md": r"[Ww]hen ",
    "team-lead/stewardship/README.md": r"[Ww]hen ",
    "team-lead/recruitment/README.md": r"[Ww]hen ",
    "team-lead/roles/README.md": r"[Ww]hen ",
}
LINK = re.compile(r"\]\(([^)\s]+)\)|`~/\.agents/skills/([\w./-]+\.md)`")


def pointers(path):
    """(target, paragraph) of every file `path` names, links and pool paths alike."""
    for paragraph in re.split(r"\n\s*\n|\n(?=\s*(?:- |\* |\d+\. |\|))", path.read_text(encoding="utf-8")):
        for link, pooled in LINK.findall(paragraph):
            target = link.split("#", 1)[0]
            if "://" in target or not target.endswith(".md"):
                continue
            yield (path.parent / target).resolve() if target else SKILLS / pooled, " ".join(paragraph.split())


@unittest.skipUnless(GUIDE.is_file(), "an installed Pool has no Guide beside it")
class ReadingBudgetTests(unittest.TestCase):
    def flow_output(self):
        """What flow prints to a lead from `start` to its first brief, the griller's."""
        env = Env()
        self.addCleanup(env.close)
        printed = []
        plan = env.plan()
        for args in (["start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py",
                      *READ_ENTRY], [],
                     ["brief", "1", "--role", "griller", "--goal", "settle the plan", "--done", "findings: the rounds",
                      "--stop", "Stop after three rounds.", "--plan", str(plan)]):
            done = env.flow(*args)
            self.assertEqual(done.returncode, 0, done.stderr)
            printed.append(done.stdout)
        return len("".join(printed).encode("utf-8"))

    def test_the_reading_before_the_first_dispatch_fits_the_budget(self):
        sizes = {str(p.relative_to(SKILLS.parent)): p.stat().st_size for p in FIRST}
        sizes["flow's own output"] = self.flow_output()
        self.assertLessEqual(sum(sizes.values()), BUDGET, f"{sum(sizes.values())} bytes: {sizes}")

    def test_no_listed_file_sends_the_lead_to_an_unlisted_one_before_the_first_dispatch(self):
        first = {p.resolve() for p in FIRST}
        for source in OURS:
            for target, paragraph in pointers(source):
                if target.resolve() in first or "<name>" in str(target):
                    continue
                with self.subTest(source=source.parent.name, target=target.name):
                    self.assertTrue(target.is_file(), f"{target} does not exist")
                    name = target.resolve().relative_to(SKILLS.resolve()).as_posix()
                    self.assertIn(name, LATER, "not in the reading list and not held to a later moment")
                    self.assertRegex(paragraph, LATER[name])


if __name__ == "__main__":
    unittest.main()
