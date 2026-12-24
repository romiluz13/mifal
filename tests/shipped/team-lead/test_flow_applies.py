"""A build whose documentation or user journey applies: started, briefed and closed, with the bodies each step owes."""
import re
import unittest

import test_flow_routes as routes
from flow_env import READ_ENTRY
from test_flow_claims import START
from test_flow_close import BODIES, Closing, subprocess_gate

SMALL = ("--single", "one function", "--stated", "make add return the sum", "--source", "request.md")
WORK = ("--goal", "make add return the sum", "--done", "sum: python3 test_calc.py", "--stop", "Stop after two tries.")
UX = ("--ux", "applies: the sum the person reads")
DDD = ("--ddd", "applies: an operator nobody here has used")


class Applies(Closing):
    def started(self, *flags, read="", how=SMALL):
        env = self.env()
        self.ok(env.flow(*START, *how, *flags, "--read", "engineering-workflow,ask-matt" + read))
        return env

    def procedures(self, env, number, role, *extra):
        self.ok(env.flow("brief", number, "--role", role, *WORK, *extra))
        text = (env.repo / ".mifal" / "tasks" / f"{number}.md").read_text()
        return re.findall(r"(?m)^Procedure: .*/\.agents/skills/(\S+)$", text)

    def closed(self, env):
        self.ok(self.finish(env))
        gate = subprocess_gate(env, self.done_record(env))
        self.assertEqual(gate.returncode, 0, gate.stderr)

    def test_start_names_the_bodies_an_applying_discipline_owes_and_a_command_that_prints_each(self):
        for flags, names in ((UX, ["ux-acceptance"]), (DDD, ["ddd", "ddd-scope"])):
            with self.subTest(flags[0]):
                env = self.env()
                refused = env.flow(*START, *SMALL, *flags, *READ_ENTRY)
                self.assertEqual(refused.returncode, 1)
                self.assertFalse(env.record.exists())
                for name in names:
                    self.assertRegex(refused.stderr, rf"start needs the read of {name} \| fix: .*--read.* load {name}\n")
                    self.assertIn("-- end of body ", self.ok(env.flow("load", name)))
                self.ok(env.flow(*START, *SMALL, *flags, "--read", ",".join(["engineering-workflow,ask-matt", *names])))

    def test_a_build_with_a_user_journey_closes_and_its_briefs_carry_the_reference(self):
        env = self.started(*UX, read=",ux-acceptance," + BODIES)
        self.assertEqual(self.procedures(env, "7", "implementer"),
                         ["implement/SKILL.md", "tdd/SKILL.md", "code-review/SKILL.md", "team-lead/references/ux-acceptance.md"])
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))
        self.closed(env)

    def test_a_build_with_ddd_asks_for_each_steps_body_and_closes(self):
        env = self.started(*DDD, read=",ddd,ddd-scope,implement,tdd,code-review,retro,writing-for-agents")
        view = self.ok(env.flow())
        self.assertIn("ddd-ground (to read)", view)
        self.assertRegex(view, r"(?m)^Next: .* load ddd-ground$")
        self.have(env, "ddd-ground")
        self.assertIn("\nPhase: implement\n", env.text())
        self.assertEqual(self.procedures(env, "7", "implementer")[-1], "ddd/SKILL.md")
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.assertIn("ddd-verify (to read)", self.ok(env.flow()))
        refused = env.flow("done", "review", "--findings", self.findings(env))
        self.assertIn("step review needs the read of ddd-verify", refused.stderr)
        self.have(env, "ddd-verify")
        self.assertEqual(self.procedures(env, "8", "reviewer")[-2:], ["ddd/SKILL.md", "ddd-verify/SKILL.md"])
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))
        self.closed(env)

    def test_a_grilled_build_with_both_goes_through_the_branch(self):
        env = self.started(*UX, *DDD, read=",ux-acceptance,ddd,ddd-scope", how=())
        plan = env.plan()
        self.assertEqual(self.procedures(env, "7", "griller", "--plan", str(plan))[-3:],
                         ["ddd/SKILL.md", "ddd-ground/SKILL.md", "team-lead/references/ux-acceptance.md"])
        self.ok(env.flow("done", "grilling", "--plan", str(plan)))
        self.ok(env.flow("branch", "no", "--reason", "one function"))
        self.have(env, *BODIES.split(","), "ddd-ground", "ddd-verify")
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))
        self.closed(env)

    def test_a_ddd_build_goes_back_and_changes_its_route_and_still_closes(self):
        env = self.started(*DDD, read=",ddd,ddd-scope,implement,tdd,code-review,retro,writing-for-agents")
        self.have(env, "ddd-ground")
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.have(env, "ddd-verify")
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))
        self.ok(env.flow("back", "implement", "--reason", "the check was the wrong one"))
        self.ok(env.flow("done", "implement", "--no-behaviour", "nothing changed", "--check", env.check_run("again")))
        self.ok(env.flow("route", "review", "--base", "HEAD~1", "--reason", "somebody else goes on"))
        self.ok(env.flow("done", "inspect", "--file", str(env.plan())))
        self.ok(env.flow("done", "review", "--findings", self.findings(env, name="new.md")))
        self.ok(env.flow("done", "substantiate", "--source", "calc.py"))
        self.ok(env.flow("done", "verify", "--run", env.check_run("last")))
        self.ok(env.flow("done", "report", "--met", "sum: compared"))
        gate = subprocess_gate(env, self.done_record(env))
        self.assertEqual(gate.returncode, 0, gate.stderr)

    def test_neither_is_taken_as_printed(self):
        env = self.env()
        for flag in ("--ux", "--ddd"):
            for value in ("applies: WHY", "applies:", "yes"):
                with self.subTest(flag=flag, value=value):
                    refused = env.flow(*START, *SMALL, flag, value, *READ_ENTRY)
                    self.assertIn(f"{flag} needs \"applies: WHY\" or \"n/a: WHY\"", refused.stderr)


class EveryRoute(unittest.TestCase):
    """The full walk of each route, with both disciplines on and no body loaded but the ones the view names."""
    WALKS = ((routes.Documents, "test_research_from_start_to_finished"),
             (routes.Documents, "test_plan_from_start_to_finished_with_one_accepted_plan"),
             (routes.Debug, "test_a_fix_from_start_to_finished_with_no_grilled_plan"),
             (routes.Review, "test_from_start_to_finished_with_a_finding_reported_and_not_fixed"),
             (routes.Triage, "test_from_start_to_finished_with_a_bug_confirmed"),
             (routes.Wayfinder, "test_charting_from_start_to_finished"),
             (routes.Wayfinder, "test_working_a_ticket_from_start_to_finished"))

    def test_each_route_closes_with_both_disciplines(self):
        for base, name in self.WALKS:
            class Applying(base):
                def start(self, env, route, *extra, **kw):
                    return super().start(env, route, *extra, *UX, *DDD, "--read", "ddd,ddd-scope,ux-acceptance", **kw)

                def read(self, env):
                    for owed in re.findall(r"(ddd-\w+) \(to read\)", env.flow().stdout):
                        env.flow("load", owed, "--have")

                def ok(self, env, *args, **kw):
                    self.read(env)
                    return super().ok(env, *args, **kw)

                def no(self, env, *args, **kw):
                    self.read(env)
                    return super().no(env, *args, **kw)

            with self.subTest(name):
                Applying(name).debug()


if __name__ == "__main__":
    unittest.main()
