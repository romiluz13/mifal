"""A build of several tickets: the plan they come from, their briefs and returns, and what `done implement` asks."""
import unittest

from flow_ticket_env import Tickets, typed


class TrackerTests(unittest.TestCase):
    def test_to_spec_and_to_tickets_wait_for_the_tracker_file(self):
        for upto, argv in (("to-spec", ["done", "to-spec"]), ("to-tickets", None)):
            with self.subTest(upto):
                build = Tickets(self, upto=upto)
                tracker = build.env.repo / "docs" / "agents" / "issue-tracker.md"
                kept = tracker.read_text()
                tracker.unlink()
                said = build.refused("docs/agents/issue-tracker.md", *(argv or build.closes_tickets()))
                self.assertIn("setup-matt-pocock-skills", said)
                if upto == "to-spec":
                    build.refused("docs/agents/issue-tracker.md", "load", "to-spec", "--have")
                view = build.ok()
                self.assertIn("docs/agents/issue-tracker.md", view)
                line = next(l for l in view.splitlines() if l.startswith("Next: "))
                self.assertTrue(line.endswith("load setup-matt-pocock-skills"), line)
                build.ok(*typed(line))
                self.assertNotIn("load setup-matt-pocock-skills", build.ok())
                tracker.write_text(kept)
                build.have(upto)
                build.ok(*(argv or build.closes_tickets()))


class PlanTests(unittest.TestCase):
    def test_the_index_pins_the_plan_the_spec_and_every_ticket(self):
        build = Tickets(self, upto="done")
        index = build.index.read_text()
        for line in ("- spec spec.md sha256:", "- ticket 01 issues/01-t1.md sha256:", "- ticket 03 issues/03-t3.md sha256:"):
            self.assertIn(line, index)
        self.assertRegex(index, r"(?m)^- plan \S+plan\.md sha256:[0-9a-f]{64}$")

    def test_a_ticked_box_a_status_and_a_comment_are_no_change_and_a_criterion_is(self):
        build = Tickets(self, upto="done")
        path = build.files[0]
        whole = path.read_text()
        path.write_text(whole.replace("- [ ]", "- [x]").replace("ready-for-agent", "resolved")
                        + "\n## Comments\n\nDone, see the return.\n")
        build.ok()
        self.assertEqual(build.validator("workflow", build.record, "--gate", "entry").returncode, 0)
        for old, new in (("returns its number", "returns a word"), ("returns 1.", "returns 7."),
                         ("**Blocked by:** None", "**Blocked by:** 02"), ("- [ ] it is tested\n", "")):
            with self.subTest(new=new or "a criterion dropped"):
                path.write_text(whole.replace(old, new))
                gate = build.validator("workflow", build.record, "--gate", "entry")
                self.assertIn("ticket 01 changed", gate.stderr)
        path.unlink()
        self.assertIn("ticket 01", build.validator("workflow", build.record, "--gate", "entry").stderr)

    def later(self, build):
        """A second record on the plan `build` accepted, up to its to-tickets step."""
        build.ok("stop", "--reason", "another day")
        build.ok("start", "build", "--goal", "again", "--done", "all: run it", "--read", "engineering-workflow,ask-matt")
        build.ok("done", "grilling", "--plan", str(build.plan))
        build.ok("branch", "yes", "--spec", str(build.spec), "--tickets", str(build.index), "--builder", "implement")
        build.have("to-spec")
        build.ok("done", "to-spec")
        build.have("to-tickets")

    def test_a_later_record_reuses_an_unchanged_accepted_plan(self):
        build = Tickets(self, upto="done")
        before = build.index.read_bytes()
        build.files[0].write_text(build.files[0].read_text().replace("- [ ]", "- [x]"))
        self.later(build)
        self.assertIn("done to-tickets", build.ok())
        out = build.ok("done", "to-tickets")
        self.assertIn("step: implement", out)
        self.assertEqual(before, build.index.read_bytes())

    def test_a_later_record_refuses_a_changed_accepted_plan(self):
        def ticket(build):
            build.files[1].write_text(build.files[1].read_text().replace("returns its number", "returns a word"))

        def spec(build):
            build.spec.write_text("# Spec\nFour functions.\n")

        def plan(build):
            build.plan = build.env.plan(design="Use the minus operator.")

        for change, says in ((ticket, "ticket 02 changed"), (spec, "the spec changed"), (plan, "the plan changed")):
            with self.subTest(says):
                build = Tickets(self, upto="done")
                change(build)
                self.later(build)
                build.refused(says, "done", "to-tickets")
                build.ok(*build.closes_tickets())

    def test_two_tickets_need_two_names(self):
        build = Tickets(self, upto="to-tickets")
        other = build.env.write("other/01-t1.md", "# another\n")
        build.refused("two tickets are named", *build.closes_tickets(), "--ticket", str(other))
        twin = build.env.write("other/01-more.md", "# another\n")
        build.ok(*build.closes_tickets(), "--ticket", str(twin))
        self.assertIn("- ticket 01-more ", build.index.read_text())


if __name__ == "__main__":
    unittest.main()
