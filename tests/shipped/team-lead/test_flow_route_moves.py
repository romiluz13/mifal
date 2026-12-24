"""The repository moves under a debug and under a review alone, as test_flow_moves.py moves it under a build: typing
what flow prints still reaches a finished record whose report is true."""
import unittest

import test_flow_moves as moves

READ = ["--read", "engineering-workflow,ask-matt,diagnosing-bugs,tdd,code-review,retro,writing-for-agents"]
START = ["--goal", "add returns the sum", "--done", "sum: python3 test_calc.py", *READ]
SOLO = ("commit a file", "edit a file", "squash", "amend", "rename the folder", "leave a new file loose")
TEAM = ("merge and remove the worktree", "merge into a moved integration branch", "squash merge and remove the worktree",
        "make a file executable")


class Route(moves.Build):
    def note(self, text):
        self.n += 1
        path = self.folder / f"note-{self.n}.md"
        path.write_text(f"{text}\nnote {self.n}\n", encoding="utf-8")
        return str(path)

    def type(self, line):
        words = line.split()
        if "--file" in words:
            line = line.replace("--file FILE", f"--file {self.note('what the step found')}")
        for flag in ("--loop", "--green"):
            if "regression" in words and flag in words:
                line = line.replace(words[words.index(flag) + 1], self.run(self.path("again")))
        return super().type(line)

    def walk(self, how, where):
        self.begin()
        for name in ("start", "review", "after"):
            if name != "start":
                self.follow(until=self.STEPS[name])
            if name == where:
                self.log.append(f"## {how} at {where}")
                self.move(how)
        self.follow()
        self.judge()


class Debug(Route):
    STEPS = {"review": "step: review", "after": "step: retro"}

    def begin(self):
        self.flow("start", "debug", *START, *self.named(), ok=True)
        bug = self.run(self.path("bug"))
        self.flow("done", "reproduce", "--red", bug, *self.named(), ok=True)
        self.flow("done", "hypothesis", "--file", self.note("1. a constant\n2. another calc\n3. swapped"),
                  "--minimised", bug, "--hard-to-reverse", "no", *self.named(), ok=True)

    def follow(self, until=None):
        if '"step": "diagnose", "event": "evidence"' not in self.record.read_text():
            self.flow("done", "diagnose", *self.implement(), "--cause", "1", *self.named(), ok=True)
        return super().follow(until)


class Review(Route):
    STEPS = {"review": "step: substantiate", "after": "step: report"}

    def begin(self):
        self.implement()
        self.flow("start", "review", "--base", self.start, *START, *self.named(), ok=True)


class RouteMoves(moves.Moves):
    test_random_orders_in_an_awkward_folder = test_solo = test_team = None

    def test_a_debug_and_a_review_finish_true_whatever_moves(self):
        self.each({f"{route.__name__} {'team' if team else 'solo'}: {how} at {where}":
                   lambda route=route, team=team, how=how, where=where: route(self, team).walk(how, where)
                   for route in (Debug, Review) for team, where, hows in
                   ((False, "review", SOLO[:3]), (False, "after", SOLO[3:]), (True, "start", TEAM[:1]),
                    (True, "review", TEAM[1:3]), (True, "after", TEAM)) for how in hows})


if __name__ == "__main__":
    unittest.main()
