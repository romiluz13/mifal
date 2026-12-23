"""`flow brief` writes a brief that passes the checks, its return comes back through `flow accept`."""
import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

from flow_env import READ_ENTRY, Env, sha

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

    def brief(self, role, number="7", *extra):
        self.ok(self.env.flow("brief", number, "--role", role, *MINIMAL, *extra))
        return self.env.repo / ".mifal" / "tasks" / f"{number}.md"

    def check(self, kind, path):
        return subprocess.run([sys.executable, "-B", str(self.env.scripts / "validate_contracts.py"), kind, str(path),
                               "--matt"], capture_output=True, text=True, env=self.env.environment)

    def fill(self, path, status="passed", claim_extra=""):
        """What a worker does: fill the ready receipt in."""
        text = path.read_text(encoding="utf-8")
        head, form = text.split("\n## Return — your receipt\n")
        number = path.stem
        form = re.sub(r"(?m)^Closes: .*$", f"Closes: {number}", form)
        form = re.sub(r"(?s)(### Result\n).*?(\n### Claims)", r"\1Done at the fixture.\n\2", form)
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
                 "self-settled": lambda env: ["--self-settled", str(env.write("../out/settled.md", settled))],
                 "accepted": lambda env: ["--plan", str(env.plan())]}
        for form, flags in forms.items():
            with self.subTest(form=form):
                env = Env()
                self.addCleanup(env.close)
                self.ok(env.flow(*START, *READ_ENTRY))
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
                         "--builder", "implement"))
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
        for role in ("griller", "researcher"):
            self.ok(env.flow("brief", "2" if role == "griller" else "3", "--role", role, *MINIMAL))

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
        self.assertIn("suite passes", self.env.flow("accept", "8").stderr)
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


if __name__ == "__main__":
    unittest.main()
