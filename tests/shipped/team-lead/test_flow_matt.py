"""Matt's interview, two review axes and retrospective stay whole on the build route."""
import json
import os
import re
import unittest

from flow_env import sha
from flow_ticket_env import WORK, Workers, typed
from test_flow_claims import START
from test_flow_close import BODIES, Closing, subprocess_gate

READ = ("--read", "engineering-workflow,ask-matt,grilling," + BODIES)


class Branch(Closing):
    """Ask Matt asks 'one session or more?' after the interview."""

    def test_single_alone_is_refused_and_the_branch_comes_after_grilling(self):
        env = self.env()
        refused = env.flow(*START, "--single", "one function", *READ)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("after grilling", refused.stderr)
        self.assertIn('--single WHY --stated "WORDS" --source WHERE', refused.stderr)
        self.assertFalse(env.record.exists())
        self.ok(env.flow(*START, *READ))
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan())))
        self.assertIn('branch no --reason "WHY"', self.ok(env.flow()))
        self.assertIn("step: implement", self.ok(env.flow("branch", "no", "--reason", "one function")))


class Interview(Closing):
    """grilling: "Do not act on it until the user confirms you have reached a shared understanding." """

    SAID = "yes, we understand each other: build it"

    def grilling(self, *read, team=False):
        """A build at its grilling step, with the bodies in `read` read."""
        env = self.env()
        self.named = ()
        if team:
            self.named = ("--record", str(env.out / "state.md"))
        self.ok(env.flow(*START, "--read", ",".join(["engineering-workflow,ask-matt", *read]), *self.named))
        return env

    def settled(self, env):
        path = env.out / "decisions.md"
        path.write_text("- use plus | source: request | cost: one line to undo | reversible: yes\n")
        return ("done", "grilling", "--self-settled", str(path))

    def closed(self, env):
        """Go from grilling closed to the report."""
        self.ok(env.flow("branch", "no", "--reason", "one function"))
        self.have(env, *BODIES.split(","))
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))
        return self.ok(self.finish(env))

    def test_self_settled_decisions_need_why_nobody_could_answer(self):
        env = self.grilling("grilling")
        refused = env.flow(*self.settled(env))
        self.assertEqual(refused.returncode, 1)
        self.assertIn("--away", refused.stderr)
        self.ok(env.flow(*self.settled(env), "--away", "the human is on a flight until Monday"))
        report = self.closed(env)
        self.assertIn("No interview: the agent settled its own decisions, because the human is on a flight until Monday",
                      report)
        self.assertIn("use plus | source: request", report)

    def test_the_interview_and_its_absence_both_need_the_read_of_grilling(self):
        env = self.grilling()
        self.assertIn("load grilling", self.ok(env.flow()))
        env.write("chat.md", self.SAID + "\n")
        for flags in (["done", "grilling", "--quote", self.SAID, "--source", str(env.repo / "chat.md")],
                      [*self.settled(env), "--away", "nobody is here"]):
            refused = env.flow(*flags)
            self.assertIn("needs the read of grilling", refused.stderr)
            self.assertIn("load grilling", refused.stderr)

    def test_the_report_repeats_the_words_that_confirmed_the_understanding(self):
        env = self.grilling("grilling", "domain-modeling")
        self.assertIn("shared understanding", self.ok(env.flow()))
        chat = env.out / "chat.md"
        chat.write_text(self.SAID + "\n")
        self.ok(env.flow("done", "grilling", "--quote", self.SAID, "--source", str(chat)))
        report = self.closed(env)
        self.assertIn(f'Interview closed on these words of the human, as the agent recorded them: "{self.SAID}" (',
                      report)
        for absent in ("No interview", "confirmed", "could not check"):
            self.assertNotIn(absent, report)

    def test_words_from_no_file_are_repeated_as_words_flow_could_not_check(self):
        env = self.grilling("grilling", "domain-modeling")
        self.ok(env.flow("done", "grilling", "--quote", "start", "--source", "chat"))
        self.assertIn('Interview closed on these words of the human, as the agent recorded them: "start" (chat); flow '
                      "could not check the source", self.closed(env))

    def test_a_build_the_request_stated_says_there_was_no_interview(self):
        for source, checked in (("chat", False), ("request.md", True)):
            with self.subTest(source):
                env = self.env()
                self.ok(env.flow(*START, "--single", "one function", "--stated", "make add return the sum", "--source",
                                 source, *READ))
                self.ok(env.flow("done", "implement", *env.implemented()))
                self.ok(env.flow("done", "review", "--findings", self.findings(env)))
                report = self.ok(self.finish(env))
                self.assertIn('No interview: the request stated the behaviour: "make add return the sum" (', report)
                self.assertEqual("flow could not check the source" in report, not checked, report)

    def test_a_build_on_an_accepted_plan_names_the_plan_and_who_grilled_it(self):
        env = self.grilling("grilling")
        plan = env.plan()
        self.ok(env.flow("done", "grilling", "--plan", str(plan)))
        report = self.closed(env)
        self.assertIn(f"Interview held before this record, as the accepted plan says: {plan}", report)
        self.assertNotIn("No interview", report)
        self.assertIn("Human-grilled: grill-me s1 | https://example.invalid/s1", report)

    def test_a_build_on_a_plan_an_agent_grilled_says_so_and_names_that_brief_where_it_is(self):
        for beside, dotted in ((False, False), (True, False), (False, True)):
            with self.subTest(beside=beside, dotted=dotted):
                env = self.grilling("grilling", "domain-modeling")
                plan, folder = env.plan(), env.record.parent
                if beside:
                    plan = plan.rename(folder / "plan.md")
                self.ok(env.flow("brief", "1", "--role", "griller", "--plan", str(plan), *WORK))
                task = Workers(env).fill(1, {})
                task.write_text(task.read_text().replace("<the plan you grilled>", str(plan))
                                .replace("<what design-digest prints>", env.design_digest(plan).replace("sha256:", ""))
                                .replace("<empty, when no question is left>", "empty"))
                self.ok(env.flow("accept", "1"))
                named = "tasks/1.md" if beside else os.path.relpath(task, plan.parent) if dotted else task
                self.assertEqual(str(named).startswith(".."), dotted)
                plan.write_text("".join(f"Griller: sha256:{sha(task)} | {named}\n"
                                        if line.startswith("Human-grilled:") else line
                                        for line in plan.read_text().splitlines(True)))
                self.ok(env.flow("done", "grilling", "--plan", str(plan)))
                report = self.closed(env)
                done = self.done_record(env).with_suffix("")
                self.assertTrue((done / "tasks" / "1.md").is_file())
                self.assertIn(f"\nAnother agent grilled the accepted plan "
                              f"{done / 'plan.md' if beside else plan}; its brief and return: {done / 'tasks' / '1.md'}\n",
                              report)
                self.assertNotIn(str(task), report)
                self.assertNotIn("No interview", report)

    def test_the_stated_form_is_offered_only_while_it_can_close_grilling(self):
        env = self.grilling("grilling")
        self.assertNotIn("--stated", env.flow("done", "grilling").stderr)
        env.edit("## Workflow\n", "## Workflow\nRoute decision: multi-session: no; reason: one function "
                 "at:2026-12-24T00:00:00Z\n")
        self.assertIn("--stated", env.flow("done", "grilling").stderr)

    def test_an_accepted_plan_needs_no_second_interview(self):
        env = self.grilling(team=True)
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan()), *self.named))

    def test_a_team_that_runs_each_printed_line_closes_grilling_without_a_refusal(self):
        env = self.grilling(team=True)
        plan = env.plan()
        text = re.sub(r"(?m)^Human-grilled: .*\n", "", plan.read_text())
        plan.write_text(text)
        self.ok(env.flow("brief", "1", "--role", "griller", "--plan", str(plan), *WORK, *self.named))
        crew = Workers(env)
        crew.brief_path = lambda number: env.out / "tasks" / f"{number}.md"
        path = crew.fill(1, {})
        form = path.read_text().replace("<the plan you grilled>", str(plan)).replace("<empty, when no question is left>", "empty")
        path.write_text(form.replace("<what design-digest prints>", env.design_digest(plan).split(":")[-1]))
        self.ok(env.flow("accept", "1", *self.named))
        plan.write_text(text + f"Griller: sha256:{sha(path)} | {path}\n")
        ran = []
        while "step: grilling" in (said := self.ok(env.flow(*self.named))):
            line = next(row for row in said.splitlines() if row.startswith("Next: "))
            ran.append([str(plan) if word == "FILE" else word for word in typed(line)])
            self.ok(env.flow(*ran[-1]))
        self.assertEqual([argv[:2] for argv in ran], [["load", "grilling"], ["load", "domain-modeling"], ["done", "grilling"]])

    def test_a_record_that_settled_its_decisions_before_this_rule_still_closes(self):
        env = self.grilling("grilling")
        self.ok(env.flow(*self.settled(env), "--away", "x"))
        env.log_edit("grilling", away=None)
        self.assertIn("No interview: the agent settled its own decisions; the record does not say why", self.closed(env))


SMELL = "- S1 | calc.py:2 | possible Mysterious Name: 'a', 'b' | a reader cannot tell what is added"
MISSING = "- P1 | missing | the request: 'return the sum of three numbers' | a third number is refused"


class Axes(Closing):
    """code-review: "Do not merge or rerank findings, because the two axes are deliberately separate." """

    def give(self, env, text, name="given.md"):
        path = env.out / name
        path.write_text(text.replace("HEAD", env.git("rev-parse", "HEAD")), encoding="utf-8")
        return env.flow("findings", str(path))

    def test_the_report_keeps_the_axes_apart_with_a_count_each(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, SMELL, spec=[MISSING, "- P2 | calc.py:9 | not asked for | x"])))
        for name in ("S1", "P1", "P2"):
            self.ok(env.flow("rule", name, "later", "next ticket"))
        self.ok(env.flow("done", "review"))
        report = self.ok(self.finish(env))
        lines = report.splitlines()
        at = [next(i for i, line in enumerate(lines) if text in line)
              for text in ("Standards: 1 finding", "S1 later", "Spec (request.md): 2 findings", "P1 later", "P2 later")]
        self.assertEqual(at, sorted(at), report)
        self.assertIn("possible Mysterious Name", report)
        self.assertIn("return the sum of three numbers", report)
        self.assertNotIn("3 finding", report)

    def test_an_axis_that_found_nothing_says_what_it_examined(self):
        env = self.built()
        self.ok(env.flow("done", "review", "--findings", self.findings(
            env, "none: calc.py against the standards file and the smells", spec=["none: the one line of the request"])))
        report = self.ok(self.finish(env))
        self.assertIn("Standards: no findings (calc.py against the standards file and the smells)", report)
        self.assertIn("Spec (request.md): no findings (the one line of the request)", report)

    def test_a_review_that_leaves_an_axis_out_is_refused_by_its_name(self):
        env = self.built()
        head = "Reviewed: HEAD\nReviewer: self\n"
        for text, says in (
                (head + "none: the diff\n", "no 'Spec:' line"),
                (head + "Spec: request.md\nnone: the diff\n", "'none: the diff' is under neither"),
                (head + "Spec: request.md\n## Findings\n" + SMELL, "S1 is under neither"),
                (head + "Spec: request.md\n## Standards\nnone: x\n", "'## Spec' holds neither"),
                (head + "Spec: request.md\n## Standards\n## Spec\nnone: x\n", "'## Standards' holds neither"),
                (head + "Spec: request.md\n## Standards\n" + SMELL + "\nnone: x\n## Spec\nnone: x\n", "holds both"),
                (head + "Spec: none\n## Standards\nnone: x\n", "why there is no spec"),
                (head + "Spec: none: nobody wrote one\n## Standards\nnone: x\n## Spec\n" + MISSING,
                 "names no spec"),
                (head + "Spec: none: nobody wrote one\n## Standards\nnone: x\n## Spec\nit misses a case\n",
                 "the unjudged line 'it misses a case'"),
                (head + "Spec: no spec available\n## Standards\nnone: x\n## Spec\nnone: x\n", "why there is no spec"),
                (head + "Spec: none (a typo)\n## Standards\nnone: x\n## Spec\nnone: x\n", "why there is no spec"),
                (head + "Spec: request.md\n## Standards\nnone: <what was examined>\n## Spec\nnone: x\n",
                 "'<what was examined>', which stands for"),
                (head + "Spec: request.md\n## Standards\n- S1 | <where> | t | c\n## Spec\nnone: x\n",
                 "'<where>', which stands for"),
                (head + "Spec: request.md\n## Standards\nnone: x\nnone: y\n## Spec\nnone: x\n", "two 'none:' lines"),
                (head + "Spec: PATH\n## Standards\nnone: x\n## Spec\nnone: x\n", "no 'Spec:' line")):
            with self.subTest(says):
                refused = self.give(env, text)
                self.assertEqual(refused.returncode, 1, text)
                self.assertIn(says, refused.stderr)

    def test_with_no_spec_the_axis_is_reported_as_not_run(self):
        env = self.built()
        self.ok(self.give(env, "Reviewed: HEAD\nReviewer: self\nSpec: none: a typo fix nobody specified\n"
                               "## Standards\nnone: the diff\n"))
        self.ok(env.flow("done", "review"))
        self.assertIn("Spec: not reviewed, the findings file says there is no spec: a typo fix nobody specified",
                      self.ok(self.finish(env)))

    def test_a_spec_named_like_a_refusal_is_still_a_spec(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, source="none-of-these.md")))

    def pinned(self):
        """A build of several sessions at its review, and the spec its record pins."""
        env = self.env()
        self.ok(env.flow(*START, *READ))
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan())))
        spec, ticket = env.out / "spec.md", env.out / "one.md"
        self.ok(env.flow("branch", "yes", "--spec", str(spec), "--tickets", str(env.out / "t.md"), "--builder",
                         "implement", "--request", "none: a fixture"))
        spec.write_text("add returns the sum\n")
        ticket.write_text("build add\n")
        self.have(env, "to-spec")
        self.ok(env.flow("done", "to-spec"))
        self.have(env, "to-tickets")
        self.ok(env.flow("done", "to-tickets", "--ticket", str(ticket)))
        crew = Workers(env)
        self.ok(env.flow("brief", "1", "--role", "implementer", "--ticket", "one", *WORK))
        crew.work(1, 1)
        self.ok(env.flow("accept", "1"))
        crew.merge(1)
        self.ok(env.flow("done", "implement", "--check", crew.integration_run(crew.record.parent / "check.json")))
        return env, spec

    def test_another_spec_than_the_pinned_one_is_reported_beside_it(self):
        for said, other in (("n/a: nobody wrote one", True), ("PINNED", False), ("../out/spec.md", False)):
            with self.subTest(said):
                env, spec = self.pinned()
                self.ok(env.flow("done", "review", "--findings", self.findings(env, source=said.replace("PINNED", str(
                    spec)))))
                report = self.ok(self.finish(env, "--smooth", "ticket one: its log"))
                self.assertEqual(f"Spec ({said}; the record pins {spec}): no findings" in report, other, report)
                self.assertEqual("the record pins" in report, other, report)

    def test_the_spec_the_record_pins_cannot_be_called_missing(self):
        env, spec = self.pinned()
        refused = self.give(env, "Reviewed: HEAD\nReviewer: self\nSpec: none: nobody wrote one\n"
                                 "## Standards\nnone: the diff\n")
        self.assertEqual(refused.returncode, 1)
        self.assertIn(f"'Spec: {spec}'", refused.stderr)
        self.ok(env.flow("findings", self.findings(env, source=str(spec))))

    def test_a_heading_with_a_tail_and_code_in_angle_brackets_are_read(self):
        env = self.built()
        self.ok(self.give(env, "Reviewed: HEAD\nReviewer: self\nSpec: request.md\n## Standards (1)\n"
                               "- S1 | calc.py:1 | a List<String> would do | <b> is printed as text\n"
                               "## Spec, nothing missing\nnone: the request\n"))

    def test_the_report_keeps_a_findings_place_and_consequence(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, SMELL)))
        self.ok(env.flow("rule", "S1", "rejected", "the names are the file's own"))
        self.ok(env.flow("done", "review"))
        self.assertIn("- S1 rejected: calc.py:2 | possible Mysterious Name: 'a', 'b' | a reader cannot tell what is "
                      "added; ruling: the names are the file's own", self.ok(self.finish(env)))

    def test_a_finding_handed_to_done_stays_until_it_is_ruled(self):
        for extra in ([], ["--no-rereview", "WHY"]):
            with self.subTest(extra=extra):
                env = self.built()
                first = self.findings(env, SMELL)
                self.assertIn("S1 has no ruling" if not extra else "needs your reason",
                              env.flow("done", "review", "--findings", first, *extra).stderr)
                self.assertIn("rule S1 VERDICT", self.ok(env.flow()))
                clean = self.findings(env, name="clean.md")
                self.assertIn("S1 has no ruling", env.flow("done", "review", "--findings", clean).stderr)
                self.ok(env.flow("rule", "S1", "later", "next ticket"))
                self.ok(env.flow("done", "review"))
                self.assertIn("- S1 later, not fixed", self.ok(self.finish(env)))

    def test_a_finding_fixed_before_its_file_was_handed_over_is_not_lost(self):
        for command in (["done", "review", "--findings"], ["findings"]):
            with self.subTest(command=command):
                env = self.built()
                first, seen = self.findings(env, SMELL), env.git("rev-parse", "HEAD")
                env.write("calc.py", "def add(first, second):\n    return first + second\n")
                env.commit("name them")
                head = env.git("rev-parse", "HEAD")
                self.assertIn(f"reviewed {seen[:12]}; the tree moved on to {head[:12]}",
                              env.flow(*command, first).stdout)
                clean = self.findings(env, name="clean.md")
                check = env.check_run("after")
                self.assertIn("S1 has no ruling",
                              env.flow("done", "review", "--findings", clean, "--check", check).stderr)
                self.ok(env.flow("rule", "S1", "upheld", "true", "--fix", head))
                self.ok(env.flow("done", "review", "--check", check))
                self.assertIn(f"S1 upheld (fix commit {head[:12]}",
                              self.ok(env.flow("done", "retro", "--smooth", "d", "--met", "sum: seen")))

    def test_a_clean_file_on_an_earlier_commit_does_not_close_the_later_one(self):
        env = self.built()
        clean = self.findings(env)
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("more")
        refused = env.flow("done", "review", "--findings", clean, "--check", env.check_run("after"))
        self.assertIn("are ones nobody reviewed", refused.stderr)

    def test_a_file_on_a_commit_outside_the_history_names_the_commit_to_stand_on(self):
        env = self.built()
        first, seen = self.findings(env, SMELL), env.git("rev-parse", "HEAD")
        env.write("calc.py", "def add(first, second):\n    return first + second\n")
        env.git("commit", "-qa", "--amend", "-m", "fix, renamed")
        refused = env.flow("findings", first)
        self.assertEqual(refused.returncode, 1)
        self.assertIn(f"switch --detach {seen[:12]}", refused.stderr)
        env.git("switch", "-q", "--detach", seen)
        self.ok(env.flow("findings", first))
        env.git("switch", "-q", "-")
        self.assertIn("rule S1 VERDICT", self.ok(env.flow()))

    def test_the_same_findings_file_given_again_is_one_round(self):
        env = self.built()
        first = self.findings(env, SMELL)
        self.assertEqual(env.flow("done", "review", "--findings", first).returncode, 1)
        env.write("calc.py", "def add(first, second):\n    return first + second\n")
        env.commit("name them")
        self.ok(env.flow("rule", "S1", "upheld", "true", "--fix", env.git("rev-parse", "HEAD")))
        again = self.findings(env, name="again.md")
        self.assertIn("--check", env.flow("done", "review", "--findings", again).stderr)
        self.ok(env.flow("done", "review", "--findings", again, "--check", env.check_run("after")))
        report = self.ok(env.flow("done", "retro", "--smooth", "d", "--met", "sum: seen"))
        self.assertEqual(report.count("Review: "), 2, report)

    def test_one_id_serves_one_finding_over_both_axes(self):
        env = self.built()
        refused = env.flow("findings", self.findings(env, SMELL, spec=[MISSING.replace("P1", "S1")]))
        self.assertIn("id no other round used", refused.stderr)

    def test_a_missing_requirement_is_fixed_without_a_place_in_the_code(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, spec=[MISSING])))
        env.write("calc.py", "def add(a, b, c=0):\n    return a + b + c\n")
        env.commit("take a third number")
        self.ok(env.flow("rule", "P1", "upheld", "asked for", "--fix", env.git("rev-parse", "HEAD")))
        self.ok(env.flow("done", "review", "--findings", self.findings(env, name="again.md"), "--check",
                         env.check_run("after")))
        report = self.ok(env.flow("done", "retro", "--smooth", "d", "--met", "sum: seen"))
        self.assertIn("P1 upheld (fix commit", report)
        self.assertNotIn("cannot tell", report)

    def test_a_look_at_the_fixes_owes_both_axes(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, SMELL)))
        env.write("calc.py", "def add(first, second):\n    return first + second\n")
        env.commit("name them")
        self.ok(env.flow("rule", "S1", "upheld", "true", "--fix", env.git("rev-parse", "HEAD")))
        refused = self.give(env, "Reviewed: HEAD\nReviewer: self\nSpec: request.md\n## Standards\nnone: the fix\n")
        self.assertIn("'## Spec' holds neither", refused.stderr)
        self.ok(env.flow("findings", self.findings(env, name="again.md")))


class Before(Closing):
    """A record whose review was received in one list, before the axes were asked for."""

    def older(self, env, *lines):
        """Rewrite the round flow logged, and its file, as the version before wrote them."""
        path = env.repo / ".mifal" / "review-1.md"
        path.write_text(f"Reviewed: {env.git('rev-parse', 'HEAD')}\nReviewer: self\n" + "\n".join(lines) + "\n")
        rows = env.text().splitlines()
        for i, row in enumerate(rows):
            if row.startswith("- {") and json.loads(row[2:]).get("event") == "findings":
                event = {k: v for k, v in json.loads(row[2:]).items() if k not in ("spec", "scopes")}
                event["findings"] = [{k: v for k, v in f.items() if k != "axis"} for f in event["findings"]]
                event["scope"] = next((line[6:] for line in reversed(lines) if line.startswith("none: ")), "")
                rows[i] = "- " + json.dumps({**event, "sha256": sha(path)})
        env.record.write_text("\n".join(rows) + "\n", encoding="utf-8")

    def test_a_round_with_a_finding_is_ruled_and_closed(self):
        env = self.built()
        finding = "- F1 | calc.py:2 | negatives | wrong sum"
        self.ok(env.flow("findings", self.findings(env, finding)))
        self.older(env, finding)
        self.ok(env.flow("rule", "F1", "later", "next ticket"))
        self.ok(env.flow("done", "review"))
        report = self.ok(self.finish(env))
        self.assertIn("1 finding, in one list and not by axis", report)
        self.assertIn("F1 later, not fixed", report)
        self.assertEqual(subprocess_gate(env, self.done_record(env)).returncode, 0)

    def test_a_round_whose_file_already_had_matts_headings_closes_and_stays_finished(self):
        finding = "- F1 | calc.py:2 | negatives | wrong sum"
        for what, lines in (("a finding", ["## Standards", finding, "## Spec"]),
                            ("none on both axes", ["## Standards", "none: the smells", "## Spec", "none: the request"]),
                            ("two none lines", ["none: the diff", "none: the tests"]),
                            ("the printed form", ["none: <what was examined>"])):
            with self.subTest(what):
                env = self.built()
                self.ok(env.flow("findings", self.findings(env, *([finding] if finding in lines else []))))
                self.older(env, *lines)
                if finding in lines:
                    self.ok(env.flow("rule", "F1", "later", "next ticket"))
                self.ok(env.flow("done", "review"))
                self.assertIn("in one list and not by axis", self.ok(self.finish(env)))
                gate = subprocess_gate(env, self.done_record(env))
                self.assertEqual(gate.returncode, 0, gate.stderr)

    def test_a_round_with_no_finding_closes(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env)))
        self.older(env, "none: the diff of calc.py")
        self.ok(env.flow("done", "review"))
        self.assertIn("no findings (the diff of calc.py), in one list and not by axis", self.ok(self.finish(env)))


class Retro(Closing):
    """retro: "Present these candidates to the user, in order of severity." """

    C1 = "- C1 | Automated checks | no test ran calc.py with a negative number | add one to test_calc.py"
    C2 = "- C2 | Navigation | the request was found last | point to request.md from AGENTS.md"

    def give(self, env, *found, after=""):
        path = env.repo / ".mifal" / "retro.md"
        path.write_text("## Sources\n- the session log\n## Findings, most severe first\n" + "\n".join(found) + "\n"
                        + after, encoding="utf-8")
        return env.flow("done", "retro", "--retro", str(path), "--met", "sum: seen")

    def test_the_report_presents_the_candidates_in_the_retros_order(self):
        env = self.reviewed()
        report = self.ok(self.give(env, self.C2, self.C1, after="## Details\nAnything else goes here.\n"))
        shown = report[report.index("Retrospective"):].splitlines()
        self.assertEqual(shown[1:3], [self.C2, self.C1])
        self.assertIn("most severe first", shown[0])
        self.assertIn("/done/", shown[0])
        written = self.done_record(env).read_text()
        self.assertIn(self.C1, written[written.index("## Report"):])

    def test_a_retro_that_found_nothing_says_what_it_examined(self):
        env = self.reviewed()
        report = self.ok(self.give(env, "none: the session log, in every category"))
        self.assertIn("no candidates (the session log, in every category)", report)

    def test_a_finding_the_report_could_not_present_is_refused(self):
        for found, says in (((self.C1, "Also, the build was slow."), "Also, the build was slow."),
                            (("- none",), "- none"), (("none:",), "none:"),
                            (("none: the log", "none: the diff"), "two 'none:' lines"),
                            (("- C1 | Navigation | no change named",), "- C1 | Navigation"),
                            ((self.C1, self.C1), "C1 twice"), ((self.C1, "none: the log"), "both a candidate and"),
                            (("### Navigation",), "neither a candidate")):
            with self.subTest(says):
                env = self.reviewed()
                refused = self.give(env, *found)
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertIn(says, refused.stderr)
                self.assertIn("- C1 | category | finding | change", refused.stderr)

    def test_a_refused_report_is_not_sent_to_the_smooth_form(self):
        env = self.reviewed()
        fix = self.give(env, "it was slow").stderr.split(" | fix: ")[1]
        self.assertIn("--retro FILE", fix)
        self.assertNotIn("--smooth", fix)

    def test_a_smooth_retro_is_asked_for_the_log_and_the_categories(self):
        env = self.reviewed()
        for text in (self.ok(env.flow()), " ".join(self.ok(env.flow("done", "--help")).split())):
            self.assertIn("the session log you read and the categories you looked at", text)
        self.assertIn("Retrospective: smooth, examined: the diff", self.ok(self.finish(env)))


if __name__ == "__main__":
    unittest.main()
