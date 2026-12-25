"""The steps are one table in the workflow map, and the gates read it: through the public validator CLI."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import unittest

from paths import SCRIPTS
import test_workflow_cuts as cuts
from test_workflow_cuts import HUMAN, NO_BRANCH, StepFixture, steps
from test_workflow_map import MAP, POOL

spec = importlib.util.spec_from_file_location("validator", SCRIPTS / "validate_contracts.py")
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)

SKILLS = SCRIPTS.parents[1]
REFERENCES = SKILLS / "engineering-workflow" / "references"


def prose(path):
    return " ".join(path.read_text().split())


def unheld(map_text, ask_matt):
    """The /skills Ask Matt names that no step row, no offer and no not-shipped line holds."""
    table, errors = validator.read_steps(map_text)
    assert not errors, errors
    held = {name for rows in table.values() for row in rows for name, _, _ in row.skills}
    held |= {skill for rows in table.values() for row in rows for _, skill in row.offers}
    block = map_text.split("## Named by Ask Matt, not shipped")[1].split("\n## ")[0]
    held |= set(re.findall(r"(?m)^- `?([a-z][a-z0-9-]*)`?:", block))
    named = set(re.findall(r"(?<![\w/.>-])/([a-z][a-z0-9-]*)(?![\w/-])", ask_matt))
    return named - held - set(validator.HARNESS_COMMANDS)


class AskMattIsHeldByTheTableTests(unittest.TestCase):
    def setUp(self):
        self.map = (POOL / MAP).read_text()
        self.ask_matt = (POOL / "ask-matt" / "SKILL.md").read_text()

    def test_every_skill_ask_matt_names_has_a_step_an_offer_or_a_not_shipped_line(self):
        self.assertEqual(unheld(self.map, self.ask_matt), set())

    def test_a_skill_ask_matt_names_and_the_table_drops_is_found(self):
        self.assertIn("wait-what", unheld(self.map.replace(": wait-what", ": pr"), self.ask_matt))


class PlainBugTests(StepFixture):
    def build(self, grilling, checklist=None, decision=None, extra="", phase="implement"):
        text = self.record(checklist or steps("Scope", pending=("Implement", "Review")), decision, phase, extra)
        return text.replace(self.f.grilling, grilling)

    def test_a_debug_fix_owes_no_grilled_plan(self):
        fix = cuts.DebugFixTests.fix
        text = fix(self, "diagnosing-bugs", "tdd", checklist=steps("Scope", "Reproduce", "Hypothesis",
                   "Diagnose", pending=("Review",))).replace(self.f.grilling, "")
        self.passes(text)

    def test_a_build_still_owes_a_grilling_line(self):
        self.refused(self.build(""), "Grilling needs")

    STATED = "Grilling: n/a: stated: " + HUMAN + " | decisions.md\n"

    def test_a_small_build_may_say_the_request_states_the_behaviour(self):
        self.passes(self.build(self.STATED))

    def test_the_stated_line_waives_the_grilling_step_and_no_other(self):
        self.passes(self.build(self.STATED, checklist=steps("Scope", "Implement", pending=("Review",)), phase="review"))
        self.refused(self.build(self.STATED, checklist=steps("Scope", "Review"), phase="review"), "'implement'")

    def test_the_stated_line_needs_a_quote_and_a_source_that_holds_it(self):
        for label, line, needle in (
                ("no source", f"Grilling: n/a: stated: {HUMAN}\n", "quote and a source"),
                ("placeholder", "Grilling: n/a: stated: <quote> | <source>\n", "quote and a source"),
                ("missing file", f"Grilling: n/a: stated: {HUMAN} | nowhere.md\n", "unavailable"),
                ("other words", 'Grilling: n/a: stated: "invented" | decisions.md\n', "does not contain the quote"),
                ("another reason", "Grilling: n/a: it is small\n", "Grilling needs")):
            with self.subTest(label):
                self.refused(self.build(line), needle)

    def test_the_record_cannot_be_its_own_source(self):
        self.refused(self.build('Grilling: n/a: stated: "invented words" | task.md\n'), "cites the record")

    def test_the_stated_line_needs_the_single_session_branch_recorded(self):
        text = self.build(self.STATED).replace(f"Route decision: {NO_BRANCH}\n", "")
        self.refused(text, "multi-session: no")

    def test_a_multi_session_build_and_a_plan_record_are_not_small_builds(self):
        self.refused(self.build(self.STATED, decision=self.yes), "multi-session")
        plan = self.build(self.STATED, checklist=steps("Scope", pending=("Plan",)), phase="plan")
        self.refused(plan.replace("Route: build", "Route: plan"), "only a build")

    def test_a_worker_brief_under_a_multi_session_parent_may_not_say_stated(self):
        parent = self.f.root / "parent.md"
        parent.write_text(f"## Workflow\nExecutor: lead\nRoute decision: {self.yes}\n## Phase checklist\n- [ ] Report\n")
        text = self.build(self.STATED, extra=f"State: {parent}\n").replace(f"Route decision: {NO_BRANCH}\n", "")
        self.refused(text, "multi-session")


class RequiredBodiesAreHeldTests(StepFixture):
    EARLY, LATE = "2026-10-17T09:30:00Z", "2026-10-17T10:30:00Z"

    def debug_review(self, when, procedure=False):
        text = self.record(steps("Scope", "Reproduce", "Hypothesis", "Diagnose", pending=("Review",)),
                           phase="review", extra="Check: start reproduce | passed | gate exit 0 at:2026-10-17T10:00:00Z\n")
        text = text.replace("Route: build", "Route: debug").replace(
            f"Route decision: {NO_BRANCH}\n", f"Route decision: {NO_BRANCH} at:2026-10-17T09:00:00Z\n")
        path = (POOL / "diagnosing-bugs" / "SKILL.md").resolve()
        line = (f"Loaded: {path} | worker: sha256:{hashlib.sha256(path.read_bytes()).hexdigest()} "
                f"read event fixture at:{when}\n")
        return text.replace("\n## Phase checklist", "\n" + line + (f"Procedure: {path}\n" if procedure else "")
                            + "\n## Phase checklist", 1)

    def test_a_route_body_read_late_is_refused_after_the_phase_moved_on_without_a_procedure_line(self):
        self.refused(self.debug_review(self.LATE), "diagnosing-bugs", "after", "'reproduce'")
        self.passes(self.debug_review(self.EARLY))

    def test_grill_me_and_ddd_verify_read_late_are_refused_without_a_procedure_line(self):
        for name, start, ddd in (("grill-me", "grilling", False), ("ddd-verify", "review", True)):
            with self.subTest(name):
                path = (POOL / name / "SKILL.md").resolve()
                line = (f"Loaded: {path} | worker: sha256:{hashlib.sha256(path.read_bytes()).hexdigest()} "
                        f"read event fixture at:{self.LATE}\n")
                text = self.record(steps("Scope", pending=("Grilling",)), f"{NO_BRANCH} at:2026-10-17T09:00:00Z",
                                   "implement", f"Check: start {start} | passed | gate at:2026-10-17T10:00:00Z\n")
                if ddd:
                    text = text.replace("DDD: n/a: no unfamiliar API assumption", "DDD: applies: unfamiliar API")
                text = text.replace("\n## Phase checklist", "\n" + line + "\n## Phase checklist", 1)
                result = self.gate(text)
                self.assertRegex(result.stderr, name + r"/SKILL\.md is stamped .* step '" + start)

    def test_a_skill_no_route_step_loads_stays_mid_step(self):
        text = self.debug_review(self.LATE)
        other = (POOL / "wizard" / "SKILL.md").resolve()
        text = text.replace(str((POOL / "diagnosing-bugs" / "SKILL.md").resolve()), str(other))
        text = re.sub(r"(wizard/SKILL.md \| worker: sha256:)\w+",
                      lambda m: m[1] + hashlib.sha256(other.read_bytes()).hexdigest(), text)
        self.passes(text)

    def test_team_lead_after_start_fix_is_refused_on_the_debug_route(self):
        coordinated = "Implement: n/a: coordination: workers own the fix at:2026-10-17T09:00:00Z\n"
        path = (POOL / "team-lead" / "SKILL.md").resolve()
        line = (f"Procedure: {path}\nLoaded: {path} | worker: sha256:{hashlib.sha256(path.read_bytes()).hexdigest()} "
                f"read event fixture at:{self.LATE}\n")
        text = self.record(steps("Scope", "Reproduce", "Hypothesis", pending=("Diagnose",)), phase="fix",
                           extra=coordinated + "Check: start fix | passed | gate exit 0 at:2026-10-17T10:00:00Z\n")
        text = text.replace("Route: build", "Route: debug").replace(
            f"Route decision: {NO_BRANCH}\n", f"Route decision: {NO_BRANCH} at:2026-10-17T09:00:00Z\n")
        diagnosing = (POOL / "diagnosing-bugs" / "SKILL.md").resolve()
        line += (f"Procedure: {diagnosing}\nLoaded: {diagnosing} | worker: "
                 f"sha256:{hashlib.sha256(diagnosing.read_bytes()).hexdigest()} read event fixture at:{self.EARLY}\n")
        text = text.replace("\n## Phase checklist", "\n" + line + "\n## Phase checklist", 1)
        self.refused(text, "team-lead", "after", "start Check of step 'fix'")

    def test_a_worker_receipt_with_a_late_router_read_and_no_procedure_line_is_refused(self):
        parent = self.f.root / "lead-state.md"
        parent.write_text(f"## Workflow\nExecutor: lead\n{self.f.load_lines('lead')}"
                          f"Procedure: {self.f.router}\nProcedure: {self.f.entry}\n## Phase checklist\n- [ ] Report\n")
        text = self.record(steps("Scope", "Grilling", pending=("Implement",)), phase="implement")
        for body in (self.f.router, self.f.entry):
            text = text.replace(f"Procedure: {body}\n", "")
        text = text.replace("\n## Phase checklist", f"\nState: {parent}\n\n## Phase checklist", 1)
        loads = "".join(f"{row} at:{self.LATE if 'ask-matt' in row else self.EARLY}\n"
                        for row in self.f.load_lines().splitlines())
        receipt = ("\n## Return\nCloses: 1\n### Result\nDone.\n### Claims\n- behavior: passed at the fixture\n"
                   "### Evidence\nCheck: start implement | passed | gate at:2026-10-17T10:00:00Z\n" + loads)
        brief = self.f.brief()
        result = self.f.run_check("receipt", brief + text + receipt, "--matt")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertRegex(result.stderr, r"ask-matt/SKILL\.md is stamped .* after the")


class SnapshotWordingTests(StepFixture):
    def test_a_snapshot_pasted_as_its_contents_says_to_save_it_and_name_the_file(self):
        pasted = json.dumps({"schema": 1, "head": "a" * 40, "files": ["x" * 400] * 20})
        text = self.record(steps("Scope", "Grilling", "Implement", pending=("Review",)),
                           extra=f"Snapshot: {pasted}\n")
        result = self.gate(text, "review")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Snapshot takes the path of the saved review-snapshot.py JSON file", result.stderr)
        self.assertLess(len(result.stderr), 2000)


class CarriedTextTests(unittest.TestCase):
    """Findings 23.2 and 23.4 are wording: the validator's behaviour was already right."""

    def test_a_copied_grilling_line_has_its_path_made_absolute(self):
        self.assertIn("copies the parent's `Grilling:` line with its path made absolute",
                      prose(REFERENCES / "phase-record.md"))

    def test_team_lead_is_read_before_the_step_that_changes_code(self):
        self.assertIn("read before the step that changes code (`implement`, or `fix`",
                      prose(REFERENCES / "record-card.md"))
        self.assertIn("a route with no such step leaves the `team-lead` read unverified",
                      prose(REFERENCES / "phase-record.md"))


if __name__ == "__main__":
    unittest.main()
