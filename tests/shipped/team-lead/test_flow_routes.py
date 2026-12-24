"""Every route but build, from start to a finished record, by its own evidence."""
import sys
import unittest

from flow_routes import BUG, Routes, digest

WORDS = "sum: I compared it with the sources"


class Documents(Routes):
    """Research and plan deliver a document, which is reviewed by its digest."""

    def researched(self, env):
        self.start(env, "research")
        self.ok(env, "done", "source", "--file", self.note(env, "sources.md", "- the language reference\n"))
        self.have(env, "research")
        self.ok(env, "done", "investigate", "--file", self.note(env, "notes.md", "- plus adds\n"))
        result = env.write("docs/adding.md", "Plus adds (language reference, 6.7).\n")
        self.ok(env, "done", "synthesize", "--file", str(result))
        return result

    def test_research_from_start_to_finished(self):
        env = self.env()
        result = self.researched(env)
        self.assertIn(digest(result), self.ok(env))
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewed=f"sha256:{digest(result)}"))
        self.ok(env, "done", "verify", "--source", "https://example.invalid/reference")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn(f"Delivered: {result} sha256:{digest(result)}", report)
        self.assertIn("self-review", report)
        self.assertIn("stated by the agent", report)
        self.finished(env, report)

    def test_a_document_finding_is_fixed_in_the_document_and_looked_at_again(self):
        env = self.env()
        result = self.researched(env)
        found = self.findings(env, "- F1 | adding.md:1 | no date | it may be old", reviewed=digest(result))
        self.ok(env, "findings", found)
        self.no(env, "F1 has no ruling", "done", "review")
        self.no(env, "the document reads the same", "rule", "F1", "upheld", "no date", "--fix", str(result))
        result.write_text(result.read_text() + "Read 2026-12-24.\n")
        self.ok(env, "rule", "F1", "upheld", "no date", "--fix", str(result))
        self.no(env, "nobody looked at", "done", "review")
        self.ok(env, "findings", self.findings(env, reviewed=digest(result), name="again.md"))
        self.ok(env, "done", "review")
        result.write_text("Something else.\n")
        self.no(env, "the review is not finished", "done", "verify", "--source", "https://example.invalid/reference")
        self.assertIn("findings FILE", self.ok(env))
        self.ok(env, "findings", self.findings(env, reviewed=digest(result), name="third.md"))
        self.ok(env, "done", "review")
        self.ok(env, "done", "verify", "--source", "https://example.invalid/reference")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn("F1 upheld", report)
        self.finished(env, report)

    def test_plan_from_start_to_finished_with_one_accepted_plan(self):
        env = self.env()
        self.start(env, "plan")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        plan = env.plan()
        refused = self.no(env, "has no source or reason", "done", "resolve", "--self-settled",
                          self.note(env, "d.md", "- x\n"))
        self.assertIn("done resolve --self-settled FILE", refused)
        self.ok(env, "done", "resolve", "--plan", str(plan))
        self.ok(env, "done", "plan", "--file", str(plan))
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewed=digest(plan)))
        self.ok(env, "done", "verify", "--run", env.run("same", sys.executable, "-c", "pass"))
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.finished(env, report)


if __name__ == "__main__":
    unittest.main()
