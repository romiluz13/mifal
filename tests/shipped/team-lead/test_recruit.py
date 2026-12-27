#!/usr/bin/env python3
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from paths import SCRIPTS

TEAM_LEAD = SCRIPTS.parent


def snapshot(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
            for p in sorted(root.rglob("*"))}


class RecruitCase(unittest.TestCase):
    """A disposable HOME with its own pool and a project team folder; the tools read ~/.agents."""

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
        self.record = self.home / "project/.team"
        self.record.mkdir(parents=True)
        self.run_tool("stewardship/steward.py", "build", "--record", str(self.home / "seed"))
        shutil.copy(self.home / "seed/stewardship/generated/skill-inventory.json",
                    self.skill / "stewardship/generated/skill-inventory.json")
        self.installed = snapshot(self.skill)

    def tearDown(self):
        self.assert_skill_unchanged()

    def assert_skill_unchanged(self):
        self.assertEqual(snapshot(self.skill), self.installed)

    def add_skill(self, name):
        (self.pool / name).mkdir(parents=True)
        (self.pool / name / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Does {name.replace('-', ' ')}.\n---\n")

    def run_tool(self, script, *args, code=0):
        env = dict(os.environ, HOME=str(self.home))
        env.pop("PYTHONDONTWRITEBYTECODE", None)
        result = subprocess.run(
            [sys.executable, str(self.skill / script), *args],
            env=env,
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def steward(self, *args, record=True, code=0):
        extra = ("--record", str(self.record)) if record else ()
        return self.run_tool("stewardship/steward.py", *args, *extra, code=code)

    def recruit(self, *args, record=True, code=0):
        extra = ("--record", str(self.record)) if record else ()
        return self.run_tool("recruitment/recruit.py", *args, *extra, code=code)

    def mission(self, *capabilities):
        mission = self.home / "mission.md"
        mission.write_text(f"---\nmission: trial\ncapabilities: {', '.join(capabilities)}\n---\n")
        return str(mission)

    def pitch(self, *capabilities):
        self.recruit("pitch", "--mission", self.mission(*capabilities))
        return {re.search(r"^gap: (.*)$", p.read_text(), re.M).group(1): p
                for p in (self.record / "stewardship/pitches").glob("*.md")}

    def approve(self, pitch, decision="approved"):
        text = pitch.read_text()
        text = text.replace("decision: undecided", f"decision: {decision}")
        text = text.replace("decision-reason:", "decision-reason: not now", 1)
        pitch.write_text(text.replace("decided-by:", "decided-by: sam", 1))

    def record_files(self):
        return {str(p.relative_to(self.record)) for p in self.record.rglob("*") if p.is_file()}


class StewardWriteTests(RecruitCase):
    def brief(self, member="kai"):
        path = self.home / "brief.md"
        path.write_text(f"---\nmember: {member}\ncapabilities: zorbing-maps\n---\nnotes\n")
        return str(path)

    def test_build_writes_the_inventory_into_the_team_folder(self):
        self.steward("build")
        self.assertEqual(self.record_files(), {"stewardship/generated/skill-inventory.json",
                                               "stewardship/generated/INVENTORY.md"})
        self.steward("check", "--working-tree")

    def test_build_without_a_record_prints_the_inventory_and_writes_nothing(self):
        out = self.steward("build", record=False).stdout
        self.assertIn("| zorbing-maps |", out)
        self.assertIn("--record", out)
        self.assertEqual(self.record_files(), set())

    def test_the_committed_gate_reads_the_team_folder_repository(self):
        def git(*args):
            subprocess.run(["git", "-C", str(self.record.parent), "-c", "user.name=t",
                            "-c", "user.email=t@example.invalid", *args], check=True, capture_output=True)
        git("init", "-q")
        self.steward("build")
        self.steward("check", code=1)
        git("add", ".team")
        git("commit", "-qm", "inventory")
        self.steward("check")

    def test_a_brief_is_installed_into_the_team_folder_and_read_back(self):
        self.steward("brief", "add", self.brief())
        self.assertIn("stewardship/briefs/kai.md", self.record_files())
        self.assertIn("kai", self.steward("briefs").stdout)
        self.assertIn("claims zorbing-maps", self.steward("who", "zorbing").stdout)
        self.steward("brief", "add", self.brief(), code=1)
        self.steward("brief", "add", self.brief(), "--replace")

    def test_a_brief_without_a_record_is_printed_and_not_installed(self):
        out = self.steward("brief", "add", self.brief(), record=False).stdout
        self.assertIn("capabilities: zorbing-maps", out)
        self.assertIn("not installed", out)
        self.assertEqual(self.record_files(), set())

    def test_the_ledger_is_written_into_the_team_folder(self):
        self.steward("ledger", "add", "kai", "chrome", "--at", "2026-01-01")
        self.steward("ledger", "verify", "kai", "chrome")
        self.assertEqual(self.record_files(), {"stewardship/tool-ledger.json"})
        self.assertIn("chrome", self.steward("ledger", "show").stdout)
        self.assertNotIn("chrome", self.steward("ledger", "show", record=False).stdout)

    def test_ledger_commands_without_a_record_write_nothing(self):
        out = self.steward("ledger", "add", "kai", "chrome", record=False).stdout
        self.assertIn("chrome", out)
        self.assertIn("not written", out)
        self.assertEqual(self.record_files(), set())
        self.steward("ledger", "verify", "kai", "chrome", record=False, code=1)


class OddSkillTests(RecruitCase):
    def test_a_skill_the_steward_cannot_read_is_named_and_left_out(self):
        odd = {"no-frontmatter": b"Just text.\n",
               "quoted-flag": b'---\nname: quoted-flag\ndisable-model-invocation: "true"\n---\n',
               "not-utf8": b"---\nname: not-utf8\ndescription: caf\xe9\n---\n"}
        for name, content in odd.items():
            (self.pool / name).mkdir()
            (self.pool / name / "SKILL.md").write_bytes(content)
        result = self.steward("build")
        inventory = (self.record / "stewardship/generated/skill-inventory.json").read_text()
        for name in odd:
            self.assertIn(name, result.stderr)
            self.assertNotIn(f'"{name}"', inventory)
        self.assertIn('"zorbing-maps"', inventory)


class InsideTheSkillTests(RecruitCase):
    def test_a_record_inside_the_skill_is_refused(self):
        alias = self.home / "alias"
        alias.symlink_to(self.skill)
        for folder in (self.skill, self.skill / "roles", alias):
            with self.subTest(folder=folder):
                for script, args in (("stewardship/steward.py", ("ledger", "add", "kai", "chrome")),
                                     ("stewardship/steward.py", ("build",)),
                                     ("recruitment/recruit.py", ("pitch", "--mission", self.mission("zorbing-maps")))):
                    result = self.run_tool(script, *args, "--record", str(folder), code=2)
                    self.assertIn("inside the installed skill", result.stderr)

    def test_an_output_folder_inside_the_skill_is_refused(self):
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch)
        result = self.recruit("onboard", str(pitch), "--out", str(self.skill / "roles/implementer"), code=2)
        self.assertIn("inside the installed skill", result.stderr)

    def test_the_committed_gate_without_a_record_asks_for_one(self):
        result = self.steward("check", record=False, code=1)
        self.assertIn("pass --record", result.stderr)

    def test_a_printed_command_runs_with_a_space_in_the_team_folder(self):
        self.record = self.home / "my project/.team"
        self.record.mkdir(parents=True)
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch, "declined")
        command = re.search(r"- declined: `(.*)`", pitch.read_text()).group(1)
        env = dict(os.environ, HOME=str(self.home))
        env.pop("PYTHONDONTWRITEBYTECODE", None)
        subprocess.run(["bash", "-c", command], env=env, check=True, capture_output=True, timeout=60)


class EarlierWritesTests(RecruitCase):
    """Files an earlier release left inside the skill are still read, and never rewritten."""

    def setUp(self):
        super().setUp()
        (self.skill / "stewardship/briefs").mkdir(exist_ok=True)
        (self.skill / "stewardship/briefs/old.md").write_text(
            "---\nmember: old\ncapabilities: quux-tuning\n---\n")
        (self.skill / "stewardship/tool-ledger.json").write_text(
            '{"version": 1, "members": {"old": {"tools": [{"name": "drill", "recordedAt": "2026-01-01"}]}}}')
        self.installed = snapshot(self.skill)

    def test_an_earlier_brief_and_ledger_entry_are_read_and_carried_over(self):
        self.assertIn("old", self.steward("briefs").stdout)
        self.assertIn("drill", self.steward("ledger", "show").stdout)
        self.steward("ledger", "verify", "old", "drill")
        self.steward("ledger", "add", "kai", "chrome")
        shown = self.steward("ledger", "show").stdout
        self.assertIn("drill", shown)
        self.assertIn("chrome", shown)

    def test_a_pitch_left_inside_the_skill_is_not_rewritten(self):
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch)
        old = self.skill / "recruitment/pitches" / pitch.name
        old.parent.mkdir()
        shutil.copy(pitch, old)
        self.installed = snapshot(self.skill)
        result = self.recruit("onboard", str(old), code=1)
        self.assertIn("stewardship/pitches", result.stderr)


class OnboardTests(RecruitCase):
    def assert_refused(self, pitch, skill):
        result = self.recruit("onboard", str(pitch), code=1)
        self.assertIn(skill, result.stderr)
        self.assertIn("status: pitched", pitch.read_text())
        self.assertFalse((self.record / "stewardship/briefs").exists())
        self.assertFalse((self.record / "people").exists())
        self.assertNotIn("FILLED", (self.record / "stewardship/gaps.md").read_text())

    def test_a_second_hire_for_a_member_overwrites_nothing(self):
        self.recruit("pitch", "--mission", self.mission("zorbing-maps", "quux-tuning"), "--member", "kai")
        first, second = sorted((self.record / "stewardship/pitches").glob("*.md"))
        self.approve(first)
        self.approve(second)
        self.recruit("onboard", str(first))
        starter = self.record / "people/kai/starter-brief.md"
        starter.write_text(starter.read_text() + "\nWhat the lead added.\n")
        before = {p: (self.record / p).read_bytes() for p in self.record_files()}
        result = self.recruit("onboard", str(second), code=1)
        self.assertIn("--member", result.stderr)
        self.assertEqual({p: (self.record / p).read_bytes() for p in self.record_files()}, before)

    def test_a_pool_skill_is_hired_and_recorded(self):
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch)
        self.recruit("onboard", str(pitch))
        brief = (self.record / "stewardship/briefs/zorbing-maps.md").read_text()
        self.assertIn("capabilities: zorbing-maps", brief)
        self.assertIn("people/zorbing-maps/RESOLUTION.md", self.record_files())
        self.assertIn("status: hired", pitch.read_text())
        self.assertIn("FILLED", (self.record / "stewardship/gaps.md").read_text())
        self.assertIn("covers this mission",
                      self.recruit("gaps", "--mission", self.mission("zorbing-maps")).stdout)

    def test_a_decline_is_recorded_in_the_team_folder(self):
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch, "declined")
        self.recruit("record", str(pitch))
        self.assertIn("status: declined", pitch.read_text())
        self.assertIn("DECLINED", (self.record / "stewardship/gaps.md").read_text())

    def test_without_a_record_a_pitch_is_printed_and_not_written(self):
        out = self.recruit("pitch", "--mission", self.mission("zorbing-maps"), record=False).stdout
        self.assertIn("# Recruitment pitch", out)
        self.assertIn("--record", out)
        self.assertEqual(self.record_files(), set())

    def test_without_a_record_a_hire_or_decline_is_printed_and_not_written(self):
        pitches = self.pitch("zorbing-maps", "quux-tuning")
        self.approve(pitches["zorbing-maps"])
        self.approve(pitches["quux-tuning"], "declined")
        before = {p: p.read_bytes() for p in self.record.rglob("*") if p.is_file()}
        hire = self.recruit("onboard", str(pitches["zorbing-maps"]), record=False).stdout
        self.assertIn("capabilities: zorbing-maps", hire)
        self.assertIn("Onboarding resolution", hire)
        self.assertIn("not now", self.recruit("record", str(pitches["quux-tuning"]), record=False).stdout)
        self.assertEqual({p: p.read_bytes() for p in self.record.rglob("*") if p.is_file()}, before)

    def test_an_output_folder_needs_a_record(self):
        pitch = self.pitch("zorbing-maps")["zorbing-maps"]
        self.approve(pitch)
        self.recruit("onboard", str(pitch), "--out", str(self.home / "out"), record=False, code=2)
        self.assertFalse((self.home / "out").exists())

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


class ReadmeCommandTests(RecruitCase):
    """Every command block in the two tool folders' docs, run as written from a disposable project."""

    def blocks(self, folder):
        return [block for doc in sorted((self.skill / folder).glob("*.md"))
                for block in re.findall(r"^```sh\n(.*?)^```", doc.read_text(), re.M | re.S)]

    def shell(self, block, **extra):
        env = dict(os.environ, HOME=str(self.home), PATH="/usr/bin:/bin",
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid", **extra)
        env.pop("PYTHONDONTWRITEBYTECODE", None)
        result = subprocess.run(["bash", "-euc", block], cwd=self.record.parent, env=env,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, block + result.stdout + result.stderr)

    def test_the_stewardship_commands_run(self):
        self.shell("git init -q")
        (self.record / "kai-brief.md").write_text(
            "---\nmember: kai\ncapabilities: zorbing-maps\n---\n")
        blocks = self.blocks("stewardship")
        self.assertEqual(len(blocks), 1)
        self.shell(blocks[0])

    def test_the_recruitment_commands_run(self):
        (self.record.parent / "MISSION.md").write_text(
            "---\ncapabilities: zorbing-maps, quux-tuning\n---\n")
        search, settle = self.blocks("recruitment")
        self.shell(search)
        approved, declined = sorted((self.record / "stewardship/pitches").glob("*.md"), reverse=True)
        self.approve(approved)
        self.approve(declined, "declined")
        self.shell(settle, APPROVED=str(approved), DECLINED=str(declined))


if __name__ == "__main__":
    unittest.main()
