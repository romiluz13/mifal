"""The one reload (ticket 08): what the entry and Team Lead teach, pinned in the files an agent reads.

Prose cannot be run. These tests pin the forms an agent is taught, and where the validator has a seam they run
the taught form through it: each taught line is filled in and handed to the public CLI, so the teaching and
the gate cannot drift apart.
They do not show that an agent follows the text.
"""
import hashlib
import os
from pathlib import Path
import re
import shlex
import shutil
import string
import subprocess
import sys
import tempfile
import unittest

from test_workflow_cuts import NO_BRANCH, StepFixture, steps
from paths import SCRIPTS

SCRIPT = SCRIPTS / "validate_contracts.py"
SKILLS = SCRIPTS.parents[1]
ENTRY = SKILLS / "engineering-workflow" / "SKILL.md"
TEAM_LEAD = SKILLS / "team-lead" / "SKILL.md"
COMMUNICATION = SKILLS / "team-lead" / "references" / "communication.md"
TEAM_MEMORY = SKILLS / "team-lead" / "references" / "team-memory.md"
HERDR = SKILLS / "team-lead" / "references" / "herdr.md"
RING = HERDR.with_name("ring.md")
RECORD_CARD = SKILLS / "engineering-workflow" / "references" / "record-card.md"
PHASE_RECORD = SKILLS / "engineering-workflow" / "references" / "phase-record.md"
WORKFLOW_MAP = SKILLS / "engineering-workflow" / "references" / "workflow-map.md"
OWNER_SENTENCE = "Matt owns engineering in every harness."
# sha256 prefix of a retired methodology's name, hashed so this file names none (as tests/test_content.py does)
RETIRED_OWNER = "87ac976952264a7b"

CHECK_FORM = "Check: start <step> | passed | <evidence> at:<UTC>"
STEP_DEFINED = "`<step>` is a name from the workflow map's Required steps"
CUT_FORM = "Cut: <steps> | <the human's own words> | <where they said it>"
ROUTE_FORM = "Route decision:"
PHASES = ("scope", "research", "resolve design", "plan", "build", "review", "verify", "retro")


def prose(path):
    """The file with every run of whitespace collapsed, so a re-wrapped line does not break a pin."""
    return " ".join(path.read_text().split())


def taught(body, prefix):
    """The backticked line starting `prefix` that `body` teaches, as written."""
    found = re.search(r"`(" + re.escape(prefix) + r"[^`]+)`", prose(body))
    assert found, f"{body.name} teaches no `{prefix}...` line"
    return found.group(1)


def taught_block(body, prefix):
    """The line starting `prefix` in a ```text block of `body`, as written."""
    for block in re.findall(r"(?ms)^```text\n(.*?)^```", body.read_text()):
        for line in block.splitlines():
            if line.startswith(prefix):
                return line
    raise AssertionError(f"{body.name} teaches no {prefix!r} line")


def validator(*args):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True)


class DefaultOwnerTests(unittest.TestCase):
    def test_the_entry_makes_matt_the_owner_in_every_harness_without_a_launcher(self):
        text = prose(ENTRY)
        self.assertIn(OWNER_SENTENCE, text)
        words = {hashlib.sha256(w.encode()).hexdigest()[:16] for w in re.findall(r"[a-z0-9]+", text.lower())}
        self.assertNotIn(RETIRED_OWNER, words)


class TheGateIsLoggedTests(StepFixture):
    """The taught `Check:` line is the one the validator holds a late read against."""

    def test_the_gate_before_every_dispatch_review_and_acceptance_is_taught_with_its_check_line(self):
        lead = prose(TEAM_LEAD)
        self.assertIn("Gate before every dispatch, review and acceptance.", lead)
        self.assertIn("For a record kept by hand, the entry's record card has the commands.", lead)
        card = prose(RECORD_CARD)
        for needle in (CHECK_FORM, "--gate entry", "--gate review", "--gate accept", "--matt"):
            self.assertIn(needle, card)

    def test_the_taught_check_line_is_one_the_gate_holds_a_late_read_against(self):
        line = taught(RECORD_CARD, "Check: start").replace("<step>", "implement").replace(
            "<evidence>", "brief --matt exit 0").replace("<UTC>", "2026-10-17T10:00:00Z")

        def reads_stamped(when):
            text = self.record(steps("Scope", "Grilling", pending=("Implement",)),
                               NO_BRANCH + " at:2026-10-17T09:00:00Z", phase="implement", extra=line + "\n")
            return "\n".join(f"{row} at:{when}" if row.startswith("Loaded:") else row
                             for row in text.splitlines()) + "\n"

        self.passes(reads_stamped("2026-10-17T09:59:00Z"))
        self.refused(reads_stamped("2026-10-17T10:05:00Z"), "after", "start Check")


class StartChecksNameAStepTests(StepFixture):
    """Correction 28.2 part 2: `<step>` in `Check: start <step>` is defined where it is taught, and the validator reads it."""
    BODIES = (RECORD_CARD, PHASE_RECORD)

    def line(self, step):
        return taught(RECORD_CARD, "Check: start").replace("<step>", step).replace(
            "<evidence>", "gate exit 0").replace("<UTC>", "2026-10-17T10:00:00Z")

    def at_implement(self, line):
        return self.record(steps("Scope", "Grilling", pending=("Implement",)),
                           NO_BRANCH + " at:2026-10-17T09:00:00Z", phase="implement", extra=line + "\n")

    def test_every_teaching_file_names_the_step_and_none_still_says_phase(self):
        for body in self.BODIES:
            with self.subTest(body=body.parent.name):
                text = prose(body)
                self.assertIn("Check: start <step> | passed |", text)
                self.assertNotIn("Check: start <phase>", text)

    def test_every_teaching_file_defines_the_step_and_refuses_an_unknown_name(self):
        for body in self.BODIES:
            with self.subTest(body=body.parent.name):
                text = prose(body)
                self.assertIn(STEP_DEFINED, text)
                self.assertRegex(text, r"(?i)the route's phase word")
                self.assertRegex(text, r"(?i)`start entry`[^.]{0,40}refused")

    def test_every_step_of_a_gated_route_in_the_table_is_a_name_the_validator_reads(self):
        rows = [line.split("|") for line in WORKFLOW_MAP.read_text().split("## Required steps")[1].splitlines()
                if line.startswith("| build |")]
        names = list(dict.fromkeys(row[3].strip() for row in rows))
        self.assertIn("to-tickets", names)
        for name in names:
            with self.subTest(step=name):
                self.passes(self.at_implement(self.line(name)))

    def test_an_unknown_name_such_as_entry_is_refused(self):
        self.refused(self.at_implement(self.line("entry")), "unknown step 'entry'")

    def test_the_lead_logs_a_start_check_as_each_step_begins_to_spec_included(self):
        text = prose(RECORD_CARD)
        self.assertRegex(text, r"(?i)as each step begins")
        self.assertIn("`Check: start to-spec`", text)

    def test_a_reload_is_a_second_loaded_line_beside_the_original(self):
        for body in (PHASE_RECORD,):
            with self.subTest(body=body.name):
                self.assertRegex(prose(body), r"(?i)reload[^.]{0,120}(add|write)[^.]{0,40}new `Loaded:` line beside the original")

    def test_the_read_rule_in_the_phase_record_is_the_one_the_validator_holds(self):
        text = prose(PHASE_RECORD)
        self.assertRegex(text, r"(?i)at least one `Loaded:` (line|read) [^.]{0,80}no later than the earliest")
        self.assertRegex(text, r"(?i)later reload never makes an earlier on-time read late")
        for governed in ("grilling, grill-with-docs and domain-modeling", "to-spec", "to-tickets", "implement and tdd",
                         "code-review", "retro"):
            self.assertIn(governed, text)
        self.assertNotRegex(text, r"(?i)earliest start Check of any phase")


class RouteDecisionIsStampedTests(StepFixture):
    """Correction 28.2 part 2 (F31-3): the taught Route decision carries the stamp the validator asks for."""
    START = "Check: start implement | passed | gate exit 0 at:2026-10-17T10:00:00Z\n"

    def test_the_phase_record_teaches_the_stamp(self):
        shown = [row for row in PHASE_RECORD.read_text().splitlines() if row.startswith("Route decision: multi-session")]
        self.assertEqual(len(shown), 2, shown)
        for row in shown:
            self.assertTrue(row.endswith("at:<UTC>"), row)

    def test_the_taught_line_filled_in_passes_and_without_its_stamp_is_refused(self):
        line = taught_block(PHASE_RECORD, "Route decision: multi-session: no").replace(
            "<why this work needs no spec and tickets>", "a one-file fix").replace(
            "<UTC>", "2026-10-17T09:00:00Z")
        decision = line.removeprefix("Route decision: ")
        done = steps("Scope", "Grilling", "Implement", pending=("Review",))
        self.passes(self.record(done, decision, phase="implement", extra=self.START))
        unstamped = decision.replace(" at:2026-10-17T09:00:00Z", "")
        self.refused(self.record(done, unstamped, phase="implement", extra=self.START), "Route decision", "at:")


class TheDriverChoosesThePathTests(unittest.TestCase):
    def test_neither_body_asks_the_human_which_steps_to_run(self):
        self.assertIn("choose the path with its branches", prose(ENTRY))
        for body in (ENTRY, TEAM_LEAD):
            with self.subTest(body=body.parent.name):
                self.assertNotRegex(prose(body), r"(?i)full workflow or (a )?cut")


class FullWorkflowTests(StepFixture):
    def test_the_entry_keeps_the_cut_for_the_human_and_the_phase_record_shows_the_line(self):
        text = prose(ENTRY)
        self.assertRegex(text, r"(?i)only the human cuts a step")
        self.assertRegex(text, r"(?i)silence is not a cut")
        self.assertIn("the Ask Matt branch that dropped any", text)
        record = prose(PHASE_RECORD)
        self.assertIn(CUT_FORM, record)
        self.assertIn(ROUTE_FORM, record)
        self.assertRegex(record, r"Ask Matt's branch is not a cut; it shows on the `Path:` line")

    def test_the_taught_cut_line_is_one_the_gate_accepts_for_a_missing_step(self):
        skipped = steps("Scope", "Implement")
        with tempfile.TemporaryDirectory() as folder:
            decisions = Path(folder) / "decisions.md"
            decisions.write_text('# Decisions\n\n## 2026-10-17\n\n"skip the interview, just build it"\n')
            line = taught_block(PHASE_RECORD, "Cut: ").replace("<steps>", "grilling").replace(
                "<the human's own words>", '"skip the interview, just build it"').replace("<where they said it>", f"{decisions}#2026-10-17")
            self.refused(self.record(skipped), "'grilling'")
            self.passes(self.record(skipped, extra=line + "\n"))


class LocalOverrideTests(unittest.TestCase):
    def test_the_entry_records_the_two_local_overrides(self):
        text = prose(ENTRY)
        self.assertRegex(text, r"(?i)under Team Lead,? the grilled user is the lead")
        self.assertRegex(text, r"(?i)distributed grilling feeds to-spec")


class ConsultMatrixTests(unittest.TestCase):
    def matrix(self):
        text = prose(TEAM_MEMORY)
        found = re.search(r"`Consult: ([^`]+)`", text)
        assert found, "team-memory.md shows no `Consult: ...` example line"
        return dict(pair.strip().rsplit(": ", 1) for pair in found.group(1).split(";"))

    def test_the_agreement_carries_one_level_per_phase_and_a_default(self):
        rows = self.matrix()
        self.assertEqual(set(rows), set(PHASES) | {"default"})
        self.assertTrue(set(rows.values()) <= {"high", "medium", "low"}, rows)

    def test_the_example_is_the_recommended_setting(self):
        rows = self.matrix()
        self.assertEqual({k for k, v in rows.items() if v == "high"}, {"scope", "resolve design"})
        self.assertEqual(rows["default"], "low")

    def test_no_level_moves_what_only_the_human_decides(self):
        text = prose(TEAM_MEMORY)
        self.assertRegex(text, r"(?i)reserved actions and scope changes always go to the human")
        self.assertRegex(text, r"(?i)consult(ation|ing)? never (expands|widens) authority")

    def test_the_lead_asks_once_with_a_recommended_matrix(self):
        self.assertRegex(prose(TEAM_LEAD), r"(?i)Consult matrix[^.]*once[^.]*recommended")


class GrillerBriefTests(unittest.TestCase):
    """The griller's protocol has one home, the role's template, which `flow brief --role griller` fills in;
    test_flow_briefs.py runs that command and the Matt gate on its output."""
    TEMPLATE = SKILLS / "team-lead" / "roles" / "griller" / "brief-template.md"

    def test_the_template_names_the_round_files_the_return_lines_and_an_empty_frontier(self):
        text = prose(self.TEMPLATE)
        for needed in ("round-<k>.md", "answers-<k>.md", "`Plan path:`", "`Design digest:`", "`Frontier:`", "empty frontier",
                       "design-digest", "never ring ROUND", "Facts are yours to find"):
            with self.subTest(needed=needed):
                self.assertIn(needed, text)
        self.assertRegex(text, r"(?i)files are authoritative")
        self.assertRegex(text, r"`validate_contracts\.py receipt` \(`--matt` for Matt work\)")

    def test_every_ring_the_template_teaches_is_a_valid_doorbell_and_round_is_not(self):
        text = self.TEMPLATE.read_text().replace("$task", "7").replace("$return", ".team/tasks/7.md")
        rings = [re.sub(r"<[^<>]+>", "1", ring) for ring in re.findall(r"`((?:HELP|DONE|STOPPED) [^`]+)`", text)]
        self.assertEqual(sorted({ring.split()[0] for ring in rings}), ["DONE", "HELP", "STOPPED"], rings)
        for ring in rings:
            with self.subTest(ring=ring):
                self.assertEqual(validator("doorbell", ring).returncode, 0, ring)
        self.assertEqual(validator("doorbell", "ROUND 1 2").returncode, 1)

    def test_the_communication_guide_sends_the_lead_to_flow_brief_for_it(self):
        self.assertIn("`flow brief ID --role griller --plan FILE`", prose(COMMUNICATION))
        self.assertNotIn("```text", COMMUNICATION.read_text().split("## Acceptance evidence", 1)[0])


class TheFirstRefusalTeachesTests(unittest.TestCase):
    """A stranger's first `brief --matt` lacks the Workflow section; the refusal shows one."""

    FRONTMATTER = "---\ntask: 7\nowner: kai\nlatitude: do-tell\nreturn: .team/tasks/7.md\n---\n# Task\n"

    def refusal(self, body):
        with tempfile.TemporaryDirectory() as d:
            brief = Path(d) / "7.md"
            brief.write_text(self.FRONTMATTER + body)
            result = validator("brief", str(brief), "--matt")
        self.assertEqual(result.returncode, 1)
        return result.stdout + result.stderr

    def test_a_missing_workflow_section_is_refused_with_every_required_field_and_the_template(self):
        out = self.refusal("")
        self.assertIn("e.g.:\n", out)
        example = out.split("e.g.:\n", 1)[1]
        for key in ("Methodology: matt", "Executor: kai", "Route: build", "Phase: implement", "Next gate:",
                    "Start:", "DDD: n/a:", "UX: n/a:", "Procedure: ~/.agents/skills/engineering-workflow/SKILL.md",
                    "Procedure: ~/.agents/skills/ask-matt/SKILL.md", "Loaded:"):
            self.assertIn(key, example)
        self.assertIn("engineering-workflow/references/phase-record.md", out)

    def test_two_workflow_sections_are_refused_as_two(self):
        self.assertIn("2 '## Workflow' sections; keep one",
                      self.refusal("\n## Workflow\nMethodology: matt\n\n## Workflow\nMethodology: matt\n"))


class BriefPinTeachingTests(StepFixture):
    """The pin is taught where a lead reads it, and the taught Check line is one the validator reads."""

    def test_the_phase_record_teaches_the_pin_commands_and_the_stamp_and_herdrs_chain_runs_them(self):
        for body, needles in ((PHASE_RECORD, ("brief-digest", "brief=sha256:", "--brief-digest sha256:")),
                              (HERDR, ('digest=$(python3 "$v" brief-digest "$brief")', "brief=$digest",
                                       "After you amend a brief, stamp it again."))):
            for needle in needles:
                with self.subTest(body=body.name, needle=needle):
                    self.assertIn(needle, prose(body))

    def test_the_phase_record_says_what_the_pin_ignores_and_when_to_re_stamp(self):
        text = prose(PHASE_RECORD)
        self.assertIn("above its first `## Return` line", text)
        self.assertIn("`- [x]` or `- [X]` read as `- [ ]`", text)
        self.assertRegex(text, r"(?i)amend the brief yourself, run `brief-digest` again and stamp the new digest")
        self.assertRegex(text, r"(?i)without it `receipt` behaves as before")

    def test_the_taught_dispatch_check_line_with_a_pin_is_read_by_the_gate(self):
        line = taught(PHASE_RECORD, "Check: start implement").replace("<digest>", "a" * 64).replace(
            "<UTC>", "2026-10-17T10:00:00Z")
        self.assertIn("brief=sha256:" + "a" * 64, line)
        text = self.record(steps("Scope", "Grilling", pending=("Implement",)),
                           NO_BRANCH + " at:2026-10-17T09:00:00Z", phase="implement", extra=line + "\n")
        self.passes(text)


class ResearchChecklistTeachingTests(unittest.TestCase):
    """A lead that copies the taught research checklist gets one that stays valid as its phases are ticked."""

    def test_the_communication_guide_sends_a_brief_with_its_own_checklist_to_the_maps_steps(self):
        text = prose(COMMUNICATION)
        self.assertIn("A brief that keeps its own Phase checklist uses its route's step names in order from "
                      "[workflow-map.md](../../engineering-workflow/references/workflow-map.md) Required steps; "
                      "otherwise it points to the parent checklist with `State:`.", text)

    def test_no_teaching_file_keeps_its_own_list_of_a_routes_steps(self):
        listed = re.compile(r"(?i)\bscope\b[^`.|]{0,60}(\u2192|,)[^`.|]{0,80}\b(implement|investigate|reproduce|inspect)\b")
        for body in (ENTRY, TEAM_LEAD, PHASE_RECORD, COMMUNICATION, PHASE_RECORD.parent / "record-card.md"):
            with self.subTest(body=body.name):
                self.assertNotRegex(prose(body), listed)
        self.assertNotRegex(PHASE_RECORD.read_text(), r"(?m)^- \[[ x]\] (Source|Investigate|Synthesize):")


class DoorbellTeachingTests(unittest.TestCase):
    """The four doorbell rules and the neutral launch sentence, as herdr.md teaches them."""

    def test_the_return_file_is_authoritative_and_the_lead_checks_for_it_whenever_it_wakes(self):
        text = prose(HERDR)
        self.assertIn("The file is authoritative; the ring is only a hint, so whenever you wake, and between your "
                      "own steps, check the expected return files whether or not a ring came.", text)

    def test_the_worker_runs_its_bounded_retry_in_the_foreground_and_never_sends_to_a_busy_lead(self):
        parts = dict(re.findall(r"(?ms)^## (.+?)\n\n(.*?)(?=^## |\Z)", RING.read_text(encoding="utf-8")))
        self.assertEqual(list(parts), ["Every ring", "herdr TUI", "Herdr Desktop"])
        filled = {name: " ".join(string.Template(part).safe_substitute(
            lead="boss", task="7", line="'DONE 7 /team/tasks/7.md'", **{"return": "/team/tasks/7.md"}).split()) for name, part in parts.items()}
        for part, rule in (
                ("Every ring", "first write the full report to `/team/tasks/7.md`. Then show a short summary in your own "
                               "chat, derived from the receipt: task, result, decisive checks, blockers, path. Then ring "
                               "the lead, `boss`, with one line: `DONE 7 /team/tasks/7.md`, or `HELP 7 <question>`, "
                               "`HELD 7 <approval needed>`, `STOPPED 7 <reason>`."),
                ("Every ring", "The file counts, the ring is a hint: a ring that was sent is never sent again."),
                ("herdr TUI", "Ring in the foreground and never as a background task: `herdr agent wait boss --until idle "
                              "--until done --timeout 60000`, check that the pane is still the lead's, then `python3 "
                              "~/.agents/mifal/tools/herdr_adapter/guard_send.py boss 'DONE 7 /team/tasks/7.md'`."),
                ("herdr TUI", "If the wait times out or the guard refuses, leave the lead's input alone and do the whole "
                              "step again every 2 minutes for up to 30 minutes, then note the last refusal in the return "
                              "and stop: the file is enough."),
                ("herdr TUI", "After `unsupported_profile`, send by hand only into a composer you can read and see is "
                              "empty. After `send_uncertain`, never send it again. Never send to a busy lead."),
                ("Herdr Desktop", "`$HC_TERMINAL_ID` in your own shell is yours and would ring yourself. Look first, "
                                  "`hc read --lines 0 boss`; when no question or draft is open there, `hc send boss "
                                  "'DONE 7 /team/tasks/7.md'`."),
                ("Herdr Desktop", "Otherwise leave the lead's input alone and look again every 2 minutes for up to 30 "
                                  "minutes, then note it in the return and stop: the file is enough.")):
            with self.subTest(part=part, rule=rule[:50]):
                self.assertIn(rule, filled[part])

    def test_the_page_tells_a_nested_lead_which_herdr_is_nearest_to_the_shell(self):
        command = re.search(r"(?m)^\s*(p=\$\$.*)$", HERDR.read_text(encoding="utf-8")).group(1)
        core, app = "herdr-core", "/Applications/Herdr.app/Contents/MacOS/herdr-core"
        for chain, nearest in ((["zsh", "claude", "zsh", "herdr", "herdr", "zsh", core, "systemd"], "herdr"),
                               (["bash", core, "bash", "herdr", "systemd"], core), (["bash", app, "launchd"], core),
                               (["bash", "tmux", "/srv/herdr/claude", "systemd"], "")):
            for shell in filter(shutil.which, ("sh", "bash", "zsh")):
                with self.subTest(chain=chain, shell=shell), tempfile.TemporaryDirectory() as folder:
                    stub = Path(folder) / "ps"
                    stub.write_text("#!/bin/sh\necho \"$2 $4\" >> \"$0.log\"\nn=$(grep -c \"^$2\" \"$0.log\")\ncase $2 in\n"
                                    f"ppid=) test $n -lt {len(chain)} && echo \"   $((900 - n))\" || echo '   0';;\n"
                                    "comm=) printf '%s\\n' " + " ".join(map(shlex.quote, chain)) + " | sed -n \"${n}p\";;\nesac\n",
                                    encoding="utf-8")
                    stub.chmod(0o755)
                    done = subprocess.run([shell, "-c", command], capture_output=True, text=True, timeout=30,
                                          env={**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"})
                    self.assertEqual((done.stdout.strip(), done.stderr), (nearest, ""))

    def test_no_page_asks_a_lead_to_pass_the_ring_through_shell_quotes(self):
        for page in (HERDR, HERDR.with_name("herdr-desktop.md"), HERDR.with_name("herdr-watch.md")):
            with self.subTest(page=page.name):
                self.assertNotIn("`--how`", prose(page))
        self.assertIn("never through a shell's quotes, which would run its commands", prose(RING))

    def test_the_composer_rule_is_one_a_worker_can_meet(self):
        text = prose(HERDR)
        self.assertIn("read the visible composer, and use `herdr agent prompt <name> \"<text>\"` only if it is readable "
                      "and empty.", text)
        self.assertNotIn("verified layout", text)

    def test_the_launch_sentence_names_no_launcher_and_no_second_methodology(self):
        text = prose(HERDR)
        self.assertIn("Launch a fresh worker plainly: Mifal's Guide makes Matt the owner in every harness.", text)
        for gone in ("launcher", "another methodology", "fresh Claude worker", "owner contract", "advisory review"):
            self.assertNotIn(gone, text)


if __name__ == "__main__":
    unittest.main()
