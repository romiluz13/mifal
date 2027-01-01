"""Earlier lessons reach the next build in time: at its start and in a worker's brief, not only at its retro."""
import unittest

import test_flow_close
from flow_env import READ_ENTRY
from test_flow_claims import START

SAID = "Earlier lessons here"
STATED = ["--single", "one function", "--stated", "make add return the sum"]
BRIEF = ["--goal", "make add return the sum", "--done", "sum is right: python3 test_calc.py", "--stop",
         "Stop after two failed attempts."]


class Lessons(test_flow_close.Closing):
    def start(self, env, *extra, cwd=None):
        return self.ok(env.flow(*START, *STATED, "--source", str(env.repo / "request.md"), *READ_ENTRY, *extra,
                                **({"cwd": cwd} if cwd else {})))

    def team_closed(self, env, *findings, place="state.md"):
        """A finished team record: a named record stays where it is, so it never reaches .mifal/done."""
        env = self.closed_with(env, *findings)
        record = self.done_record(env)
        team = env.repo / ".team" / place
        team.parent.mkdir(parents=True, exist_ok=True)
        record.rename(team)
        self.undo(env)
        return env

    def test_the_start_shows_what_went_wrong_and_what_to_change(self):
        env = self.closed_with(self.env(), "a wait had no limit")
        self.undo(env)
        view = self.start(env)
        self.assertEqual(view.count(SAID), 1, view)
        self.assertIn("- Lesson (process): a wait had no limit. Change: change it", view)

    def test_the_start_finds_the_lessons_of_a_finished_team_record(self):
        for place in ("state.md", "step2/state.md"):
            with self.subTest(place):
                env = self.team_closed(self.env(), "the lead polled", place=place)
                self.assertIn("the lead polled", self.start(env))

    def test_a_linked_worktree_finds_the_lessons_of_the_main_checkout(self):
        env = self.closed_with(self.env(), "kept in the main checkout")
        self.undo(env)
        other = env.tmp / "linked"
        env.git("worktree", "add", "-q", "-b", "other", str(other))
        self.assertIn("kept in the main checkout", self.start(env, cwd=other))

    def test_a_record_that_both_checkouts_hold_is_shown_once(self):
        env = self.team_closed(self.env(), "lesson one", "lesson two")
        env.git("add", "-f", ".team/state.md")
        env.commit("keep the record")
        other = env.tmp / "linked"
        env.git("worktree", "add", "-q", "-b", "other", str(other))
        view = self.start(env, "--record", str(other / ".team" / "next" / "state.md"), cwd=other)
        self.assertEqual((view.count("lesson one"), view.count("lesson two")), (1, 1), view)

    def test_a_lesson_that_is_no_text_never_stops_a_start(self):
        env = self.team_closed(self.env(), "a wait had no limit")
        state = env.repo / ".team" / "state.md"
        text = state.read_text(encoding="utf-8")
        self.assertIn('"a wait had no limit"', text)
        state.write_text(text.replace('"a wait had no limit"', '["x"]'), encoding="utf-8")
        env.commit("another program's record")
        self.assertNotIn("- Lesson", self.start(env))

    def test_a_folder_that_cannot_be_read_never_stops_a_start(self):
        env = self.env()
        env.write(".team/lessons.md", "x\n")
        env.commit("lessons")
        (env.repo / ".team").chmod(0)
        self.addCleanup((env.repo / ".team").chmod, 0o755)
        self.start(env)

    def test_the_start_names_the_projects_own_lessons_file(self):
        env = self.env()
        env.write(".team/lessons.md", "When a wait has no limit, set one.\n")
        env.commit("lessons")
        view = self.start(env)
        self.assertIn(SAID, view)
        self.assertIn(".team/lessons.md", view)

    def test_a_worker_and_a_reviewer_get_them_and_a_researcher_does_not(self):
        env = self.closed_with(self.env(), "a wait had no limit")
        self.undo(env)
        self.start(env)
        for name in ("implement", "tdd"):
            self.ok(env.flow("load", name, "--have"))
        self.ok(env.flow("brief", "7", "--role", "implementer", *BRIEF))
        env.write("calc.py", "def add(a, b):\n    return a + b\n")
        env.commit("fix")
        self.ok(env.flow("brief", "8", "--role", "reviewer", *BRIEF, "--of", "7"))
        for number in ("7", "8"):
            text = (env.repo / ".mifal" / "tasks" / f"{number}.md").read_text(encoding="utf-8")
            self.assertEqual(text.count("- Lesson (process): a wait had no limit"), 1, text)
            self.assertIn("told to start no agent", text)
        self.ok(env.flow("brief", "9", "--role", "researcher", *BRIEF))
        self.assertNotIn(SAID, (env.repo / ".mifal" / "tasks" / "9.md").read_text(encoding="utf-8"))

    def test_a_lesson_with_blanks_or_a_records_words_never_stops_a_brief(self):
        env = self.closed_with(self.env(), "kept lesson")
        old = self.done_record(env)
        old.write_text(old.read_text(encoding="utf-8").replace("kept lesson", "write <path>, Loaded: x and TODO"),
                       encoding="utf-8")
        self.undo(env)
        self.start(env)
        for name in ("implement", "tdd"):
            self.ok(env.flow("load", name, "--have"))
        self.ok(env.flow("brief", "7", "--role", "implementer", *BRIEF))
        self.assertIn("write (path), Loaded: x", (env.repo / ".mifal" / "tasks" / "7.md").read_text(encoding="utf-8"))

    def test_an_open_team_record_and_a_project_without_lessons_show_nothing(self):
        env = self.env()
        self.start(env, "--record", str(env.repo / ".team" / "state.md"))
        self.assertNotIn(SAID, self.start(env, "--record", str(env.repo / ".team" / "two" / "state.md")))


if __name__ == "__main__":
    unittest.main()
