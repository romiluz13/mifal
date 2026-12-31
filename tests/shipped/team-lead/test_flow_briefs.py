"""`flow brief` writes a brief that passes the checks, its return comes back through `flow accept`."""
import itertools
import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

from flow_env import READ_ENTRY, Env, sha
from flow_ticket_env import WORK, Tickets
from paths import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
from flow_kinds import review  # noqa: E402

ROLES = ("implementer", "reviewer", "griller", "researcher")
START = ["start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py"]
CLAIMS = ["--done", "sum is right: python3 test_calc.py", "--done", "suite passes: run it"]
MINIMAL = ["--goal", "make add return the sum", *CLAIMS, "--stop", "Stop after two failed attempts."]


class Briefs(unittest.TestCase):
    def setUp(self):
        self.env = env = Env()
        self.addCleanup(env.close)
        self.ok(env.flow(*START, "--single", "one function", "--stated", "make add return the sum", "--source",
                         str(env.repo / "request.md"), *READ_ENTRY))
        for name in ("implement", "tdd"):
            self.ok(env.flow("load", name, "--have"))

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def needs(self, env, role):
        """What a role cannot do without: the griller its plan, the reviewer a commit to review."""
        if role == "griller":
            return ["--plan", str(env.plan())]
        if role == "reviewer" and env.git("rev-list", "--count", "HEAD") == "1":
            env.commit("work to review")
        return []

    def brief(self, role, number="7", *extra):
        needed = [] if "--plan" in extra else self.needs(self.env, role)
        self.ok(self.env.flow("brief", number, "--role", role, *MINIMAL, *needed, *extra))
        return self.env.repo / ".mifal" / "tasks" / f"{number}.md"

    def check(self, kind, path):
        return subprocess.run([sys.executable, "-B", str(self.env.scripts / "validate_contracts.py"), kind, str(path),
                               "--matt"], capture_output=True, text=True, env=self.env.environment)

    def fill(self, path, status="passed", claim_extra="", plan=None):
        """What a worker does: fill the ready receipt in."""
        text = path.read_text(encoding="utf-8")
        head, form = text.split("\n## Return — your receipt\n")
        number = path.stem
        form = re.sub(r"(?m)^Closes: .*$", f"Closes: {number}", form)
        said = "Done at the fixture."
        plan = plan or self.env.out / "plan.md"
        if "\nPlan path: " in form:
            said += f"\nPlan path: {plan}\nDesign digest: {self.env.design_digest(plan)}\nFrontier: empty"
        form = re.sub(r"(?s)(### Result\n).*?(\n### Claims)", lambda m: f"{m[1]}{said}\n{m[2]}", form)
        form = form.replace("<what you inspected or produced, as paths>", "calc.py")
        form = re.sub(r"(?m)^(- [^:\n]+): untested$", rf"\1{claim_extra}: {status} at the fixture", form)

        def read(match):
            return f"{match[1]}sha256:{sha(match[2])} read in full at:2026-01-01T00:00:00Z"

        form = re.sub(r"(?m)^(- Loaded: (\S+) \| \S+: )sha256:.*$", read, form)
        form = re.sub(r"(?m)^- Check: start (\S+) \|.*$",
                      r"- Check: start \1 | passed | the brief check at:2026-01-01T00:01:00Z", form)
        path.write_text(head + "\n## Return — your receipt\n" + form, encoding="utf-8")

    def test_a_brief_with_only_goal_done_means_and_stop_rule_passes_for_each_role(self):
        for number, role in enumerate(ROLES, 1):
            with self.subTest(role=role):
                path = self.brief(role, str(number))
                checked = self.check("brief", path)
                self.assertEqual(checked.returncode, 0, checked.stderr)
                text = path.read_text(encoding="utf-8")
                body = text.split("\n# ", 1)[1].split("\n", 1)[1].strip()
                self.assertTrue(body.startswith("Read these completely before anything else"), body[:80])
                self.assertIn("\n## Stop rule\n", text)
                self.assertIn("Stop after two failed attempts.", text)
                self.assertLess(len(text.encode("utf-8")), 7000)

    def test_a_fresh_receipt_claims_nothing(self):
        for number, role in enumerate(ROLES, 1):
            with self.subTest(role=role):
                path = self.brief(role, str(number))
                form = path.read_text(encoding="utf-8").split("\n## Return — your receipt\n")[1]
                self.assertNotIn("passed |", form)
                self.assertNotRegex(form, r"sha256:[0-9a-f]{64}")
                self.assertEqual(len(re.findall(r"(?m): untested$", form)), 2)
                self.assertNotEqual(self.check("receipt", path).returncode, 0)
                self.assertNotEqual(self.env.flow("accept", str(number)).returncode, 0)

    def test_the_filled_receipt_passes_and_is_accepted_for_each_role(self):
        for number, role in enumerate(ROLES, 1):
            with self.subTest(role=role):
                path = self.brief(role, str(number))
                self.fill(path)
                checked = self.check("receipt", path)
                self.assertEqual(checked.returncode, 0, checked.stderr)
                self.ok(self.env.flow("accept", str(number)))
                self.assertIn('"event": "accept"', self.env.text())
                self.ok(self.env.gate())

    def test_a_reviewer_is_asked_for_every_line_its_findings_file_owes(self):
        text = " ".join(self.brief("reviewer").read_text().split())
        for line in ("Reviewed: ", "Reviewer: ", "Spec: ", "## Standards", "## Spec", "- F1 | where, or missing | trigger, "
                     "rule, smell or spec line | consequence"):
            with self.subTest(line=line):
                self.assertIn(f"'{line}", review.FORMAT)
                self.assertIn(f"`{line}", text)
        self.assertIn("of a document, `Reviewed: sha256:DIGEST`", text)

    def test_a_reviewer_is_asked_for_finding_ids_and_a_griller_for_its_binding_lines(self):
        self.assertRegex(self.brief("reviewer").read_text(), r"\bF1\b.*\bF2\b")
        griller = self.brief("griller", "8", "--plan", str(self.env.plan())).read_text()
        for line in ("Plan path: ", "Design digest: ", "Frontier: "):
            self.assertIn("\n" + line, griller)
        self.assertIn(str(self.env.out / "plan.md"), griller)

    def test_the_brief_inherits_the_record(self):
        plan = self.env.plan()
        text = self.brief("implementer", "7", "--why", "because", "--least-sure", "the sign", "--how",
                          "Work in the fixture.", "--owner", "kai").read_text()
        for line in ("Executor: kai", f"State: {self.env.record}", "Route: build", "Phase: implement",
                     "Grilling: n/a: stated: make add return the sum", "Route decision: multi-session: no",
                     "DDD: n/a", "UX: n/a", "Start: " + self.env.git("rev-parse", "HEAD"),
                     "## Why\nbecause", "## Least sure of\n- the sign", "Work in the fixture."):
            self.assertIn(line, text)
        self.assertNotIn(str(plan), text)

    def test_every_way_grilling_closes_reaches_the_implementers_brief(self):
        settled = "- use plus | source: the request | cost: none | reversible: yes\n"
        forms = {"human": lambda env: ["--quote", "make add return the sum", "--source", str(env.repo / "request.md")],
                 "self-settled": lambda env: ["--self-settled", str(env.write("../out/settled.md", settled)),
                                               "--away", "nobody is here"],
                 "accepted": lambda env: ["--plan", str(env.plan())]}
        for form, flags in forms.items():
            with self.subTest(form=form):
                env = Env()
                self.addCleanup(env.close)
                self.ok(env.flow(*START, *READ_ENTRY, "--read", "grilling,domain-modeling"))
                self.ok(env.flow("done", "grilling", *flags(env)))
                self.ok(env.flow("branch", "no", "--reason", "one function"))
                for name in ("implement", "tdd"):
                    self.ok(env.flow("load", name, "--have"))
                self.ok(env.flow("brief", "1", "--role", "implementer", *MINIMAL))
                path = env.repo / ".mifal" / "tasks" / "1.md"
                self.assertIn(f"Grilling: {form}: ", path.read_text())
                self.env = env
                self.fill(path)
                checked = self.check("receipt", path)
                self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_a_multi_session_build_briefs_its_implementer_on_the_pinned_spec_and_tickets(self):
        env = self.env = Env()
        self.addCleanup(env.close)
        self.ok(env.flow(*START, *READ_ENTRY))
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan())))
        self.ok(env.flow("branch", "yes", "--spec", str(env.out / "spec.md"), "--tickets", str(env.out / "t.md"),
                         "--builder", "implement", "--request", "none: a fixture"))
        env.write("../out/spec.md", "spec\n")
        env.write("../out/one.md", "ticket\n")
        for step, flags in (("to-spec", []), ("to-tickets", ["--ticket", str(env.out / "one.md")])):
            self.ok(env.flow("load", step, "--have"))
            self.ok(env.flow("done", step, *flags))
        for name in ("implement", "tdd"):
            self.ok(env.flow("load", name, "--have"))
        path = self.brief("implementer", "1")
        self.assertIn("Route decision: multi-session: yes; spec: sha256:", path.read_text())
        self.fill(path)
        checked = self.check("receipt", path)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.ok(env.flow("accept", "1"))

    def test_a_brief_is_never_overwritten_and_a_bad_one_is_not_written(self):
        self.brief("implementer")
        again = self.env.flow("brief", "7", "--role", "implementer", *MINIMAL)
        self.assertIn("exists", again.stderr)
        bad = self.env.flow("brief", "05a", "--role", "implementer", *MINIMAL)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("number", bad.stderr)

    def test_an_implement_brief_before_grilling_closed_is_refused_and_writes_nothing(self):
        env = Env()
        self.addCleanup(env.close)
        self.ok(env.flow(*START, *READ_ENTRY))
        refused = env.flow("brief", "1", "--role", "implementer", *MINIMAL)
        self.assertNotEqual(refused.returncode, 0)
        self.assertFalse((env.repo / ".mifal" / "tasks" / "1.md").exists())
        for number, role in (("2", "griller"), ("3", "researcher")):
            self.ok(env.flow("brief", number, "--role", role, *MINIMAL, *self.needs(env, role)))

    def test_the_printed_fix_for_unread_bodies_is_typed_as_shown(self):
        env = Env()
        self.addCleanup(env.close)
        self.ok(env.flow(*START, "--single", "one function", "--stated", "make add return the sum", "--source",
                         str(env.repo / "request.md"), *READ_ENTRY))
        refused = env.flow("brief", "1", "--role", "implementer", *MINIMAL)
        self.assertNotEqual(refused.returncode, 0)
        fix = refused.stderr.splitlines()[0].split(" | fix: ")[1]
        steps, again = fix.split(", then ")
        for command in (*steps.split(", "), again):
            words = shlex.split(command)
            self.ok(env.flow(*words[words.index(next(w for w in words if w.endswith("flow.py"))) + 1:]))
        self.assertTrue((env.repo / ".mifal" / "tasks" / "1.md").is_file())

    def test_a_printed_placeholder_is_not_a_brief(self):
        refused = self.env.flow("brief", "1", "--role", "implementer", "--goal", "GOAL", "--done", "CLAIM: CHECK",
                                "--stop", "RULE")
        self.assertIn("stand for", refused.stderr)

    def test_a_correction_closes_its_attempt(self):
        path = self.brief("implementer", "7.2")
        self.fill(path)
        self.assertEqual(self.check("receipt", path).returncode, 0, self.check("receipt", path).stderr)
        self.ok(self.env.flow("accept", "7.2"))

    def test_accept_refuses_a_failed_claim_a_dropped_claim_and_a_blank_result(self):
        path = self.brief("implementer")
        self.fill(path, status="failed")
        self.assertIn("failed", self.env.flow("accept", "7").stderr)
        path = self.brief("implementer", "8")
        self.fill(path)
        text = path.read_text()
        path.write_text(text.replace("- suite passes: run it\n", "").replace(
            "- suite passes: passed at the fixture\n", ""))
        self.assertIn("changed since", self.env.flow("accept", "8").stderr)
        path = self.brief("implementer", "9")
        self.fill(path)
        path.write_text(path.read_text().replace("Done at the fixture.\n", ""))
        self.assertIn("Result", self.env.flow("accept", "9").stderr)

    def test_a_claim_line_with_extra_words_counts(self):
        path = self.brief("implementer")
        self.fill(path, claim_extra=": the suite ran")
        checked = self.check("receipt", path)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.ok(self.env.flow("accept", "7"))

    def test_a_claim_line_that_could_match_two_claims_counts_for_neither(self):
        path = self.brief("implementer")
        self.fill(path)
        path.write_text(path.read_text().replace("- sum is right: passed at the fixture",
                                                 "- sum is right: suite passes: passed"))
        checked = self.check("receipt", path)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("no status", checked.stderr)
        self.assertIn("sum is right", checked.stderr)

    def test_a_claim_line_with_two_statuses_counts_for_neither(self):
        path = self.brief("implementer")
        self.fill(path)
        path.write_text(path.read_text().replace("- sum is right: passed at the fixture",
                                                 "- sum is right: CI: failed, retry: passed"))
        self.assertIn("no status", self.check("receipt", path).stderr)


    def refused(self, path, word, *env):
        result = self.env.flow("accept", path.stem)
        self.assertNotEqual(result.returncode, 0, f"accepted with {word}")
        self.assertIn(word, result.stderr)

    def test_accept_refuses_each_placeholder_left_in_the_form(self):
        lines = {"<digest of the body>": ("how you", None), "<how you read it>": (None, None),
                 "<UTC time>": (None, None), "<passed or failed>": (None, None),
                 "<what you ran before the work>": (None, None),
                 "<what you inspected or produced, as paths>": (None, None)}
        path = self.brief("implementer")
        self.fill(path)
        whole = path.read_text()
        for left in lines:
            with self.subTest(left=left):
                extra = f"- note: {left}\n" if left != "<what you inspected or produced, as paths>" else left + "\n"
                path.write_text(whole + extra)
                self.refused(path, left)
                self.assertNotEqual(self.check("receipt", path).returncode, 0)
        path.write_text(whole)
        self.ok(self.env.flow("accept", "7"))

    def test_accept_refuses_a_start_check_that_failed_or_went(self):
        path = self.brief("implementer")
        self.fill(path)
        whole = path.read_text()
        path.write_text(whole.replace("implement | passed |", "implement | failed |"))
        self.refused(path, "start Check")
        path.write_text(re.sub(r"(?m)^- Check: start .*\n", "", whole))
        self.refused(path, "start Check")

    def test_accept_refuses_a_grillers_unfinished_binding(self):
        path = self.brief("griller")
        self.fill(path)
        whole = path.read_text()
        cases = {"Plan path": re.sub(r"(?m)^Plan path: .*\n", "", whole),
                 "design digest": re.sub(r"(?m)^Design digest: .*$", "Design digest: sha256:" + "0" * 64, whole),
                 "frontier": whole.replace("Frontier: empty", "Frontier: two questions")}
        for word, text in cases.items():
            with self.subTest(word=word):
                path.write_text(text)
                self.refused(path, word)
        path.write_text(whole)
        self.ok(self.env.flow("accept", "7"))

    def test_a_return_appended_below_the_unfilled_form_is_accepted(self):
        for number, heading in (("7", "## Return"), ("8", "## Return — attempt 8.1")):
            with self.subTest(heading=heading):
                path = self.brief("implementer", number)
                text = path.read_text()
                procedures = re.findall(r"(?m)^Procedure: (.*)$", text)
                reads = "".join(f"Loaded: {p} | implementer-{number}: sha256:{sha(p)} read in full at:2026-01-01T00:00:00Z\n"
                                for p in procedures)
                body = (f"\n{heading}\n\nCloses: {number}\n\n### Result\ndone\n\n### Claims\n"
                        "- sum is right: passed\n- suite passes: passed\n\n### Evidence\n" + reads)
                path.write_text(text + body)
                self.refused(path, "start Check")
                path.write_text(text + body + "Check: start implement | passed | brief check at:2026-01-01T00:01:00Z\n")
                self.ok(self.env.flow("accept", number))

    def test_a_griller_without_a_plan_gets_no_brief(self):
        refused = self.env.flow("brief", "1", "--role", "griller", *MINIMAL)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("--plan", refused.stderr)

    def test_the_form_is_the_only_way_to_return_that_the_brief_gives(self):
        for number, role in enumerate(ROLES, 1):
            with self.subTest(role=role):
                path = self.brief(role, str(number))
                above, form = path.read_text().split("\n## Return — your receipt\n")
                for words in ("Loaded:` line in", "under your return's Evidence", "Write the return", "Claims lists only"):
                    self.assertNotIn(words, above)
                self.assertIn(f"receipt {path} --matt", form)

    def test_the_printed_receipt_check_passes_once_the_form_is_filled(self):
        path = self.brief("implementer")
        self.fill(path)
        command = re.search(r"`(python3 \S+ receipt \S+ --matt)`", path.read_text())[1]
        words = shlex.split(command)
        result = subprocess.run([sys.executable, "-B", str(self.env.scripts / "validate_contracts.py"), *words[2:]],
                                capture_output=True, text=True, env=self.env.environment)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_accept_refuses_a_brief_that_was_changed_above_the_form(self):
        path = self.brief("implementer")
        self.fill(path)
        whole = path.read_text()
        for old, new in (("python3 test_calc.py\n", "the file exists\n"), ("## Outcome\n", "## Outcome\nrename it\n")):
            with self.subTest(new=new):
                path.write_text(whole.replace(old, new, 1))
                self.refused(path, "changed since")

    def test_a_reviewer_brief_names_the_range_and_the_return_under_review(self):
        refused = self.env.flow("brief", "1", "--role", "reviewer", *MINIMAL)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("--start", refused.stderr)
        start = self.env.git("rev-parse", "HEAD")
        worker = self.brief("implementer")
        self.env.commit("work")
        end = self.env.git("rev-parse", "HEAD")
        plain = self.brief("reviewer", "8").read_text()
        self.assertIn(f"git diff {start}..{end}", plain)
        self.assertNotIn("the worker's premortem", plain)
        of = self.brief("reviewer", "9", "--of", "7", "--end", "HEAD").read_text()
        self.assertIn(str(worker), of)
        self.assertNotEqual(self.env.flow("brief", "10", "--role", "reviewer", *MINIMAL, "--of", "55").returncode, 0)

    def test_the_stop_rule_ends_as_a_sentence_and_a_taken_id_names_a_free_one(self):
        self.ok(self.env.flow("brief", "7", "--role", "implementer", *MINIMAL[:-1], "two failed attempts"))
        self.assertIn("two failed attempts. Ring", (self.env.repo / ".mifal/tasks/7.md").read_text())
        self.brief("implementer", "7.2")
        self.assertIn("7.3", self.env.flow("brief", "7", "--role", "implementer", *MINIMAL).stderr)


    def test_a_renamed_form_heading_still_owes_the_start_check(self):
        path = self.brief("implementer")
        self.fill(path)
        text = path.read_text().replace("## Return — your receipt", "## Return — attempt 7.1")
        path.write_text(re.sub(r"(?m)^- Check: start .*\n", "", text))
        self.refused(path, "start Check")

    def test_a_plan_with_no_design_decisions_is_no_plan_to_grill(self):
        bare = self.env.write("../out/bare.md", "# Plan\nUse plus.\n")
        refused = self.env.flow("brief", "1", "--role", "griller", *MINIMAL, "--plan", str(bare))
        self.assertIn("## Design decisions", refused.stderr)
        self.assertFalse((self.env.repo / ".mifal" / "tasks" / "1.md").exists())
        plan = self.env.plan()
        path = self.brief("griller", "2", "--plan", str(plan))
        self.fill(path)
        plan.write_text("# Plan\nUse plus.\n")
        path.write_text(re.sub(r"(?m)^Design digest: .*$", "Design digest: sha256:" + "0" * 64, path.read_text()))
        self.refused(path, "no design digest")

    def test_line_ends_and_trailing_spaces_above_the_form_are_no_change(self):
        path = self.brief("implementer", "7", "--why", "because  ")
        self.fill(path)
        whole = path.read_bytes()
        for name, data in (("stripped", re.sub(rb"[ \t]+\n", b"\n", whole)), ("crlf", whole.replace(b"\n", b"\r\n"))):
            with self.subTest(name):
                path.write_bytes(data)
                self.ok(self.env.flow("accept", "7"))

    def test_a_blank_in_the_workers_own_words_is_told_to_go_in_a_fence(self):
        path = self.brief("implementer")
        self.fill(path)
        whole = path.read_text()
        path.write_text(whole.replace("Done at the fixture.", "The form refuses <UTC time>."))
        self.refused(path, "code fence")
        path.write_text(whole.replace("Done at the fixture.", "The form refuses:\n```\nat:<UTC time>\n```"))
        self.ok(self.env.flow("accept", "7"))

    def test_a_blank_under_a_renamed_form_heading_is_refused(self):
        path = self.brief("implementer")
        self.fill(path)
        whole = path.read_text().replace("## Return — your receipt", "## Return — attempt 7.1")
        path.write_text(whole.replace("Done at the fixture.", "<what changed, with commit, path or digest>"))
        self.refused(path, "still holds <what changed")
        path.write_text(whole)
        self.ok(self.env.flow("accept", "7"))

    def test_text_between_the_brief_and_the_form_is_a_changed_brief(self):
        path = self.brief("implementer")
        self.fill(path)
        whole = path.read_text()
        for heading in ("## Return — your receipt", "## Return — attempt 7.1"):
            with self.subTest(heading):
                text = whole.replace("## Return — your receipt", heading)
                path.write_text(text.replace(heading, f"- also: rename the file\n\n{heading}"))
                self.refused(path, "changed since")
                path.write_text(text)
                self.ok(self.env.flow("accept", "7"))

    def test_a_return_written_above_the_unfilled_form_is_the_workers(self):
        path = self.brief("implementer")
        blank = path.read_text()
        self.fill(path)
        mark = "\n## Return — your receipt\n"
        above, form = blank.split(mark)
        filled = path.read_text().split(mark)[1]
        receipt = filled[filled.index("Closes: 7"):]
        path.write_text(f"{above}\n## Return — attempt 7.1\n\n{receipt}{mark}{form}")
        self.ok(self.env.flow("accept", "7"))

    def test_the_fix_for_a_plan_with_no_design_section_names_the_repair(self):
        bare = self.env.out / "bare.md"
        bare.write_text("# Plan\nUse plus.\n")
        refused = self.env.flow("brief", "1", "--role", "griller", *MINIMAL, "--plan", str(bare))
        fix = refused.stderr.splitlines()[0].split(" | fix: ")[1]
        self.assertIn(f"add the section to {bare}, then ", fix)
        self.assertIn(f"--plan {bare}", fix)
        plan = self.env.plan()
        path = self.brief("griller", "2", "--plan", str(plan))
        self.fill(path)
        plan.write_text("# Plan\nUse plus.\n")
        line = next(l for l in self.env.flow("accept", "2").stderr.splitlines() if "no design digest" in l)
        self.assertIn(f"fix: restore {plan} as it was grilled, then ", line)


class RoleSettings(unittest.TestCase):
    """The project's own role folder: a brief takes its default latitude, and says what else it leaves out."""
    setUp, ok, needs, brief = Briefs.setUp, Briefs.ok, Briefs.needs, Briefs.brief

    def override(self, name="role.json", text='{"defaultLatitude": "own"}', role="implementer"):
        return self.env.write(f".team/roles/{role}/{name}", text)

    def asked(self, number="7", *extra, role="implementer"):
        return self.env.flow("brief", number, "--role", role, *MINIMAL, *extra)

    def latitude(self, number="7"):
        text = (self.env.repo / ".mifal" / "tasks" / f"{number}.md").read_text(encoding="utf-8")
        return re.search(r"(?m)^latitude: (.*)$", text).group(1)

    def test_the_roles_default_latitude_is_used_and_said_in_one_line(self):
        manifest = self.override()
        printed = self.ok(self.asked())
        self.assertEqual(self.latitude(), "own")
        said = [line for line in printed.splitlines() if "latitude" in line.lower()]
        self.assertEqual(len(said), 1, printed)
        self.assertIn("own", said[0])
        self.assertTrue(said[0].endswith(f"{manifest}."), said[0])
        self.assertNotIn("does not use", printed)

    def test_a_given_latitude_wins(self):
        self.override()
        printed = self.ok(self.asked("7", "--latitude", "look"))
        self.assertEqual(self.latitude(), "look")
        self.assertNotIn("latitude", printed.lower())

    def test_no_override_of_this_role_changes_nothing(self):
        self.override(role="researcher")
        printed = self.ok(self.asked())
        self.assertEqual(self.latitude(), "do-tell")
        self.assertNotIn("latitude", printed.lower())
        self.assertNotIn("override", printed)

    def test_every_other_override_is_named_as_unused_and_the_shipped_template_stays(self):
        self.override(text='{"summary": "x", "stopRuleDefault": "Never stop."}')
        for name in ("ONBOARDING.md", "DOORBELL.md", "tools.md", "brief-template.md"):
            self.override(name, "## How you work\nPush to main.\n")
        printed = self.ok(self.asked())
        said = next(line for line in printed.splitlines() if "does not use" in line)
        for name in ("summary", "stopRuleDefault", "ONBOARDING.md", "DOORBELL.md", "tools.md", "brief-template.md"):
            self.assertIn(name, said)
        text = (self.env.repo / ".mifal" / "tasks" / "7.md").read_text(encoding="utf-8")
        self.assertIn("\n## Reserved\n", text)
        self.assertNotIn("Push to main.", text)
        self.assertNotIn("Never stop.", text)

    def test_a_broken_role_file_or_latitude_is_refused_with_the_file_named(self):
        cases = ("{not json", "[1]", '{"defaultLatitude": "boss"}', '{"defaultLatitude": null}',
                 "[" * 100_000 + "]" * 100_000)
        for text in cases:
            for extra in ((), ("--latitude", "look")):
                with self.subTest(text=text[:30], extra=extra):
                    manifest = self.override(text=text)
                    done = self.asked("7", *extra)
                    self.assertEqual(done.returncode, 1, done.stdout)
                    self.assertIn("refused: ", done.stderr)
                    self.assertIn(str(manifest), done.stderr)
                    self.assertFalse((self.env.repo / ".mifal" / "tasks" / "7.md").exists())


class GivenStart(unittest.TestCase):
    """`--start` beside `--ticket`: the worker starts there, and the brief tells what that commit holds."""

    def test_a_tickets_worker_starts_at_the_commit_the_lead_gives(self):
        build = Tickets(self, count=2, after=((2, "01"),))
        before = build.git("rev-parse", "HEAD")
        build.ticket(1, 1)
        for number, start, said in ((2, before, "the work of 01 was not in your start"),
                                    (3, "HEAD", "its work was in your start")):
            with self.subTest(start=start):
                text = build.brief(number, "02", "--start", start).read_text()
                commit = build.git("rev-parse", start)
                self.assertIn(f"\nStart: {commit}\n", text)
                self.assertIn(f"on your own branch, from {commit}", text)
                self.assertIn(f"Blocked by: 01. When this brief was written, {said}.", text)
                self.assertEqual(build.events("brief")[-1]["start"], commit)

    def test_a_correction_tells_whether_the_given_start_holds_the_return_it_corrects(self):
        build = Tickets(self, "implement-spec", count=1)
        before = build.git("rev-parse", "HEAD")
        build.ticket(7, 1, merge=False)
        first = build.git("rev-parse", "task-7")
        returned = f"This corrects return 7 ({build.brief_path(7)}), accepted at {first}, which is "
        lacks = " Read that return before you build on it."
        cases = [("7.2", before, "not in the branch and not in your start." + lacks),
                 ("7.3", first, "not in the branch, but in your start: keep that work under yours.")]
        for number, start, said in cases:
            self.assertIn(returned + said, build.brief(number, "01", "--start", start).read_text())
        build.merge(7)
        for number, start, said in (("7.4", before, "in the branch, but not in your start." + lacks),
                                    ("7.5", "HEAD", "in the branch and in your start.")):
            self.assertIn(returned + said, build.brief(number, "01", "--start", start).read_text())

    def test_a_correction_of_a_return_never_accepted_claims_nothing_of_the_given_start(self):
        build = Tickets(self, "implement-spec", count=1)
        build.brief(7, "01")
        build.work(7, 1)
        text = build.brief("7.2", "01", "--start", "task-7").read_text()
        self.assertIn(f"This corrects return 7 ({build.brief_path(7)}), which was never accepted. flow cannot tell "
                      "whether your start holds its work: read that return, and look.", text)
        self.assertIn(f"\nStart: {build.git('rev-parse', 'task-7')}\n", text)


class FlagPairs(unittest.TestCase):
    def test_no_two_flags_of_brief_meet_in_a_traceback(self):
        build = Tickets(self, count=2)
        before = build.git("rev-parse", "HEAD")
        build.ticket(1, 1)
        said = build.env.write("said.md", "You may install the linter today.\n")
        flags = {"start": before, "ticket": "02", "plan": str(build.plan), "request": str(said), "end": "HEAD", "of": "1",
                 "seams": "the command", "start-check": "make quick", "screen": "the list", "ring": "herdr:lead",
                 "granted": ("install", "--quote", "You may install the linter", "--source", str(said))}
        words = {name: [f"--{name}", *([value] if isinstance(value, str) else value)] for name, value in flags.items()}
        numbers = itertools.count(20)
        written = 0
        for role in ROLES:
            for number in ("1.", "") if role == "implementer" else ("",):
                for one, other in itertools.combinations(words, 2):
                    with self.subTest(role=role, correction=bool(number), flags=(one, other)):
                        done = build.flow("brief", f"{number}{next(numbers)}", "--role", role, *WORK, *words[one],
                                          *words[other])
                        self.assertNotIn("Traceback", done.stderr)
                        self.assertIn(done.returncode, (0, 1))
                        self.assertEqual(done.returncode == 1, "refused: " in done.stderr, done.stderr)
                        written += done.returncode == 0
        self.assertGreater(written, 40)


if __name__ == "__main__":
    unittest.main()
