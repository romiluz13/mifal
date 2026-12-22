#!/usr/bin/env python3
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TEAM_LEAD = Path(__file__).resolve().parent.parent


class RecruitCase(unittest.TestCase):
    """A disposable HOME with its own pool: the recruiter writes beside itself and reads ~/.agents."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.pool = self.home / ".agents/skills"
        self.skill = self.pool / "team-lead"
        shutil.copytree(TEAM_LEAD, self.skill, ignore=shutil.ignore_patterns(
            "__pycache__", "pitches", "onboarded", "gaps.md", "briefs"))
        self.add_skill("zorbing-maps")
        self.add_skill("quux-tuning")
        self.run_tool("stewardship/steward.py", "build")

    def add_skill(self, name):
        (self.pool / name).mkdir(parents=True)
        (self.pool / name / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Does {name.replace('-', ' ')}.\n---\n")

    def run_tool(self, script, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-B", str(self.skill / script), *args],
            env=dict(os.environ, HOME=str(self.home)),
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def pitch(self, *capabilities):
        mission = self.home / "mission.md"
        mission.write_text(f"---\nmission: trial\ncapabilities: {', '.join(capabilities)}\n---\n")
        self.run_tool("recruitment/recruit.py", "pitch", "--mission", str(mission))
        return {re.search(r"^gap: (.*)$", p.read_text(), re.M).group(1): p
                for p in (self.skill / "recruitment/pitches").glob("*.md")}


class OnboardTests(RecruitCase):
    def approve(self, pitch):
        text = pitch.read_text()
        text = text.replace("decision: undecided", "decision: approved")
        pitch.write_text(text.replace("decided-by:", "decided-by: sam", 1))

    def assert_refused(self, pitch, skill):
        result = self.run_tool("recruitment/recruit.py", "onboard", str(pitch), code=1)
        self.assertIn(skill, result.stderr)
        self.assertIn("status: pitched", pitch.read_text())
        self.assertFalse((self.skill / "stewardship/briefs/zorbing-maps.md").exists())
        self.assertFalse((self.skill / "recruitment/onboarded").exists())
        self.assertNotIn("FILLED", (self.skill / "recruitment/gaps.md").read_text())

    def test_a_pool_skill_is_hired_and_recorded(self):
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch)
        self.run_tool("recruitment/recruit.py", "onboard", str(pitch))
        brief = (self.skill / "stewardship/briefs/zorbing-maps.md").read_text()
        self.assertIn("capabilities: zorbing-maps", brief)
        self.assertIn("FILLED", (self.skill / "recruitment/gaps.md").read_text())

    def test_a_skill_that_never_existed_is_not_recorded(self):
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch)
        pitch.write_text(pitch.read_text().replace(
            "candidate-skill: zorbing-maps", "candidate-skill: not-installed-anywhere"))
        self.assert_refused(pitch, "not-installed-anywhere")

    def test_a_skill_removed_since_the_pitch_is_not_recorded(self):
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch)
        shutil.rmtree(self.pool / "zorbing-maps")
        self.assert_refused(pitch, "zorbing-maps")

class PitchTests(RecruitCase):
    LAST = "closing the last uncovered"

    def text(self, pitch):
        return " ".join(pitch.read_text().split())

    def test_the_only_gap_is_pitched_as_the_last_one(self):
        self.assertIn(self.LAST, self.text(self.pitch("zorbing-maps")["zorbing-maps"]))

    def test_one_of_two_gaps_is_not_pitched_as_the_last_one(self):
        pitches = self.pitch("zorbing-maps", "quux-tuning")
        for gap, other in (("zorbing-maps", "quux-tuning"), ("quux-tuning", "zorbing-maps")):
            with self.subTest(gap=gap):
                text = self.text(pitches[gap])
                self.assertNotIn(self.LAST, text)
                self.assertNotIn("fully assignable", text)
                self.assertIn(f"still uncovered: `{other}`", text)

    def test_a_gap_with_no_pool_candidate_still_counts_as_uncovered(self):
        text = self.text(self.pitch("zorbing-maps", "vlorp")["zorbing-maps"])
        self.assertNotIn(self.LAST, text)
        self.assertIn("still uncovered: `vlorp`", text)


if __name__ == "__main__":
    unittest.main()
