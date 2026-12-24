"""Matt's interview, two review axes and retrospective stay whole on the build route."""
import json
import unittest

from flow_env import sha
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
        env = self.grilling("grilling")
        self.assertIn("shared understanding", self.ok(env.flow()))
        chat = env.out / "chat.md"
        chat.write_text(self.SAID + "\n")
        self.ok(env.flow("done", "grilling", "--quote", self.SAID, "--source", str(chat)))
        report = self.closed(env)
        self.assertIn(f'the human confirmed a shared understanding: "{self.SAID}"', report)
        self.assertNotIn("No interview", report)

    def test_an_accepted_plan_needs_no_second_interview(self):
        env = self.grilling(team=True)
        self.assertIn("done grilling --plan FILE", self.ok(env.flow(*self.named)))
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan()), *self.named))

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
        self.assertIn("Spec: not reviewed, there is no spec: a typo fix nobody specified", self.ok(self.finish(env)))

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
                event["scope"] = lines[0][6:] if lines[0].startswith("none: ") else ""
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
                            (("- C1 | Navigation | no change named",), "- C1 | Navigation"),
                            ((self.C1, self.C1), "C1 twice"), ((self.C1, "none: the log"), "both candidates and"),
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
