# Mifal

**[Matt Pocock's engineering skills](https://github.com/mattpocock/skills), run from idea to retro by your own coding agent.**

The method is Matt's: interview, spec, tickets, build, review, retro. Mifal installs his skills into the agents you already use, and adds three things:

- **It is built to run by itself.** You ask for a feature or a fix, and Mifal tells your agent to start each of Matt's steps, so you don't have to type a skill's name. Matt's interview still asks you.
- **Every step of a build or a fix owes evidence.** A small program, `mifal flow`, refuses to close a step until its evidence is there, such as a test that failed first and passes now.
- **You stay at the gate.** You get the change on a branch, with a report of what was proven and what was not. Your agent is told to leave merging, releasing and anything that cannot be undone to you. That instruction and your repository's own protection hold it; a team lead in Herdr is also told to start its workers with pushing locked, which stops a mistake, not intent.

For developers who use Claude Code, Codex, Droid, Pi or OpenCode on macOS or Linux. **[Install it in four commands](#quickstart)**, or [follow one change down the line on the website](https://romiluz13.github.io/mifal/).

**Follow the build:** [X](https://x.com/romiluz01) · [Instagram, in Hebrew](https://www.instagram.com/agentic.eng/)

[![tests](https://github.com/romiluz13/mifal/actions/workflows/test.yml/badge.svg)](https://github.com/romiluz13/mifal/actions/workflows/test.yml) ![status: alpha](https://img.shields.io/badge/status-alpha-C2362B) ![platform: macOS and Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-1C1B19) [![license: MIT](https://img.shields.io/badge/license-MIT-2E7A4C)](LICENSE)

## "Done" is not enough

Here `mifal flow` is asked to close steps too early, and says no. The request was "Orders over 100 get 10% off."

```text
$ mifal flow done implement --red .mifal/red.json --green .mifal/green.json
refused: implement needs --check, the repository's own check after the commit | fix: mifal flow done implement --red RED --green GREEN --check CHECK

$ mifal flow done review
refused: F1 has no ruling (…) | fix: mifal flow rule F1 VERDICT "WHY"
```

F1 was a real fault: an order of 100.01 came out at 90.009. It was fixed, reviewed again and tested again, and then the task could close:

```text
$ mifal flow done retro --smooth "both diffs and the four run records" --met "discount: .mifal/after.json"
…
Report: orders over 100 get 10% off
Look here first: nothing flow knows of
…
Claim discount: passed, `python3 test_cart.py`, run record sha256:700fc256… at 5cfa8a2c3865
Running product: no claim was closed by a `verify` run
Proof: red `python3 test_cart.py`, green `python3 test_cart.py`, check `python3 test_cart.py`; changed between red and green: cart.py
Review: self-review of e45518c52d77..3f7e8644286e, the whole
Standards: no findings (cart.py and test_cart.py, 2 lines each)
Spec (request.md): 1 finding
- F1 upheld (fix commit 5cfa8a2c3865; …): cart.py:2 | total(100.01) | returns 90.009, not a money amount; ruling: a price has two decimals
…
No interview: the request stated the behaviour: "Orders over 100 get 10% off." (…)
Retrospective: smooth, examined: both diffs and the four run records
Flow proves files, digests and order, not that anyone read or thought, or that a fix mends its finding; a range says what was put before a reviewer, not what they read.
```

This is real output from a throwaway repository, shortened where you see `…`. A script typed the commands, so it shows what the program refuses, not how an agent behaves.

**The report shows its weak points first.** An agent that cannot pass a test can skip it. So "Look here first" lists the skipped tests, deleted test files, silenced warnings and keys that the work brought in:

```text
Look here first:
- Key shape: config.py, line 1 (GitHub token, commit d04bc13697b2); if it is real, revoke it: deleting the line leaves it in the history
- New skip or only mark: tests/test_refunds.py, line 5
```

It warns and does not stop the work. It searches for known patterns, so it misses some. When the work has tickets, `mifal flow` also refuses a return that leaves a checkbox unanswered: each needs a file, a passed run, a stated reason or an honest "not done", and the last two stand in the same list.

## Matt's skills are the line

Mifal ships 26 of Matt Pocock's skills and follows his own map of them, `ask-matt`. Solid arrows are the path your agent follows. Dotted lines are skills it is offered at a step when their condition comes up.

```mermaid
flowchart TB
  ask(["ask-matt picks the way in<br/>setup-matt-pocock-skills runs once per repository"])
  subgraph ramps["Three on-ramps"]
    direction LR
    wayfinder["Too big or foggy<br/><b>wayfinder</b>"]
    triage["Issues piling up<br/><b>triage</b>"]
    bugs["Something is broken<br/><b>diagnosing-bugs</b>"]
  end
  subgraph main["The main flow"]
    direction TB
    grill["1. Interview<br/><b>grill-with-docs</b> or <b>grill-me</b><br/>using grilling, domain-modeling"]
    spec["2. Spec<br/><b>to-spec</b>"]
    tickets["3. Tickets<br/><b>to-tickets</b>"]
    build["4. Build<br/><b>implement</b> or <b>implement-spec</b><br/>using tdd, codebase-design"]
    review["5. Review<br/><b>code-review</b>"]
    retro["6. Retro<br/><b>retro</b><br/>using writing-for-agents"]
    grill --> spec --> tickets --> build --> review --> retro
    grill -->|fits one session| build
  end
  ask --> grill
  ask --> ramps
  wayfinder --> spec
  triage --> build
  bugs -->|fixed with tdd| review
  grill -.- o1["prototype, handoff<br/>research, to-questionnaire"]
  build -.- o2["wizard"]
  review -.- o3["pr"]
  retro -.- o4["improve-codebase-architecture"]
  ask -.- o5["wait-what"]
```

<details>
<summary><b>When Mifal starts each one</b></summary>

| When | Skills |
|---|---|
| At the start of every engineering request | `ask-matt` |
| Once per repository, before its first engineering flow | `setup-matt-pocock-skills` |
| The interview, before any code | `grill-with-docs`, or `grill-me` when there is no repository. Both run `grilling`; the first also runs `domain-modeling` |
| The build needs more than one session | `to-spec`, then `to-tickets` |
| The build | `implement` for one ticket or a small build, `implement-spec` for a whole spec in parallel. Both drive `tdd`, which uses `codebase-design` |
| The code is built and its checks pass | `code-review` |
| The end of every build and fix | `retro`, with `writing-for-agents` |
| You point it at raw issues you did not write | `triage` |
| A hard bug | `diagnosing-bugs` |
| Work too large or unclear for one session | `wayfinder`, which hands over to `to-spec` |
| A question needs a runnable answer | `prototype`, with `handoff` there and back |
| A fact needs outside reading | `research` |
| The answer is in someone else's head | `to-questionnaire` |
| Only you can take the step, such as setting up credentials | `wizard`: the agent writes the script unasked, and you run it |
| The work goes up as a pull request | `pr` |
| A fix has no good place for a regression test, or you ask for a health check of the code | `improve-codebase-architecture` |
| You say a message did not land | `wait-what` |

Your agent is told to drop a step that Matt's branches keep only when you say so. `mifal flow cut` asks for your words and where you said them, checks them when that is a file, and prints them in the report. The agent shows its route in one `Path:` line before it starts. Research, a plan or a review that fits one session and changes nothing opens no record, so there `mifal flow` holds nothing.

</details>

Matt Pocock wrote these skills. He has no part in Mifal and has not endorsed it.

## What Mifal changes in Matt's flow

His text ships word for word, except for one setting in 15 of the skills and two small fixes: `pr` writes the credit to its source on one line, and `wizard` saves a value with an apostrophe so that `.env` readers load it whole. If you would rather drive each step yourself, install [his skills](https://github.com/mattpocock/skills) and skip Mifal. The main differences:

- **The agent starts the skills.** Matt marks those 15 for you to start by hand. Mifal turns that setting off, so the agent can start them too.
- **A team lead is questioned by another agent.** Matt's interview is with you. When an agent leads a team, a different agent questions its plan, and only what the lead cannot settle comes to you.
- **A small, clear request can skip the interview.** If your request already states the behaviour, the agent may go straight to building it with `tdd`. Matt allows that for a concrete behaviour, but his usual first step is the interview.
- **The agent settles the test seams and the ticket breakdown.** Matt's `tdd`, `to-spec` and `to-tickets` ask you to confirm where the tests go and how the work is split, but in Mifal the agent decides both from your request and the repository, even when you are there.
- **With nobody there, an agent can settle its own decisions.** Matt's interview puts each decision to you and waits. An agent working alone may write its decisions down instead, each with what it would cost to undo, but it must say why nobody could answer. `mifal flow` refuses a decision marked as hard to undo, and the report says there was no interview.
- **`implement-spec` fixes the findings the lead agrees with.** Matt's version fixes every finding the review raised. In Mifal the lead first rules on each one, with a reason.
- **A bug fix gets a code review.** Matt's bug route goes from the fix to the retro. Mifal puts `code-review` between them.
- **`teach` is not included.** It teaches a person a topic, which is not engineering work.
- **Mifal adds its own parts.** These are the checks in `mifal flow`, written briefs and returns ("receipts"), the team lead, and DDD, which checks the work against official documentation. DDD runs when you ask for it, or when the agent meets unfamiliar technology.

## One agent, or a team with a lead

**A team when it pays.** One agent is the default. When work splits into independent parts, needs a large read or deserves a fresh pair of eyes, your agent becomes the lead of a team. The others are its own sub-agents, or builders in [Herdr](https://herdr.dev) panes that you can watch. Ask for a team inside Herdr, and each builder gets a pane named for its job, such as `shop-builder-1`, which closes once the lead has accepted the work.

| The lead does | You keep |
|---|---|
| Has another agent question its plan, beside your own request, before any code exists | The goal and its scope |
| Gives each worker a written brief: the claims to prove, and when to stop | Which steps may be skipped |
| Checks each return against its brief, and sends the code to a reviewer | Pushing, merging, installs, spending, anything destructive |
| Reports each decision it took for you, with the cost if it was wrong | The last look at the pull request |

The full version of the right-hand column is one list in the `engineering-workflow` entry.

<img src="docs/assets/mission-replay.gif" width="480" alt="Mission replay: the lead, a reviewer, a researcher and an outside critic built Mifal over 19 hours; the reviewer said HOLD five times, with 21 blocking findings across those rounds, all closed before the public release">

Mifal 0.1 was built this way: a Claude lead, a Codex reviewer, a Claude researcher, and an outside critic for the final plan. Every mark is an event from the build record and `git log`. The reviewer said HOLD five times, with 21 blocking findings across those rounds (a few were what remained of an earlier finding), and all were closed before the public release.

**What runs without you:** once you ask, the agent is told to start each step itself. It should interview you if you are there. If you are away, it should take the choice that can be undone and write it down.

**What does not:** nothing starts until you open an agent and ask, and your agent is told to leave a choice that cannot be undone to you. If you set up an issue tracker, Matt's skills do post specs, tickets and comments there. *Mifal* is Hebrew for factory, but it is a factory on your own machine with you at the gate: no schedule or ticket starts it, and it has no step that merges into your default branch or deploys.

## Screens that do not look like everyone else's

Ask for a page that looks great, and your agent is told to draw before it builds:

1. **Two or three working sketches**, each in a different medium: type, a drawn scene, live 3D, film or a game. At most one may be the page anybody would have made. You pick.
2. **Four small examples to learn from**: a 3D scene, a drawing that moves as you scroll, a game and a film. Agents take the technique, not the look.
3. **A program that looks at the result.** `look.py` photographs the page at five sizes and films it. It fails a page with words nobody can reach, or that stay hidden until a script runs. It needs `agent-browser`, which Mifal does not install.
4. **A judge who saw no code** looks at the pictures and says accept or fix. If nobody judged a screen, the report says so and nothing is blocked.

![Three pages for the same invented observatory: a poster with visitors climbing to a dome under a banded sunset, a dusk hill with the words Walk up into the dark, and a telescope view of the Moon beside the words Walk up. Look up.](docs/assets/three-observatories.jpg)

Three Claude agents with Mifal's design skills got the same short request for an invented observatory, with no photographs. Each drew its page in code. The pictures show the pages as they came: `look.py` still finds faults in the first and the third.

Does it help? Three judges, not told which was which, ranked two pages made with the new design skills (the middle one is one of them) above two made with 0.8.0's. The new ones scored bolder, just as useful and slightly less polished. That is two pages against two, for one request, judged by agents, so treat it as a hint and not as proof.

The rule against the obvious page came after that. The first and third pages were made with it: two other judges put one first and one last, so on average it changed nothing. Every page we got was still a dome on a hill.

## Quickstart

You need macOS or Linux, git, and Python 3.9 or later. The dry run lists every write and changes nothing.

```sh
git clone https://github.com/romiluz13/mifal.git
cd mifal
./install.sh --dry-run
./install.sh
```

Then check it:

```sh
mifal doctor
```

Open one of your agents in a project and ask for engineering work as you normally would. To see where a task stands, run `mifal flow` in the same folder.

The installer also installs Herdr if it is missing, with Homebrew or, after asking you, with Herdr's own script. It adds one marked block to each agent's rules file and leaves the rest of the file alone. `mifal update` moves to the newest release, and `mifal uninstall` takes Mifal out and keeps what you edited. Keep the clone, because updates come through it. [docs/INSTALL.md](docs/INSTALL.md) lists every write and the special cases: linked rules files, several accounts of one agent, your own skills.

## What is not proven yet

**Alpha**, version 0.10.1. Tests on GitHub's macOS and Linux machines cover the installer and the checks. Real agents also ran four builds on Linux before the 0.7.0 release. Each got a person's request and was told where Mifal's rules are, and each result passed a test the agent never saw:

- **A feature, with Claude Code sub-agents.** The agent did not point out a gap between the person's notes and the request.
- **A bug fix, with Claude Code sub-agents.** The review asked for one more test. The agent added it, nobody reviewed that last commit, and the report says so.
- **Three tickets built by a team, with Claude Code sub-agents.** Its lead pointed out what the person's notes left out, which the feature run had not. The build took 27 minutes and 11 helpers, and exposed two bugs in Mifal, both fixed in 0.7.0. The hidden test was corrected once, because it asked for something the request never said.
- **A typo fix, with Codex.** The agent called `mifal flow` 13 times, where the target was four.

What remains open:

- **Nothing forces an agent to follow it.** Mifal gives the agent its rules and a program that refuses. An agent that never runs the program is not stopped, so look for the report.
- **Evidence is not understanding.** `mifal flow` checks files, commits and order. It cannot tell whether a review was careful.
- **Much is untried with a real agent.** That covers Matt's interview, because the person was away in all four builds. It also covers the routes other than build and debug, Herdr on Linux or in its terminal version with this release, and whether an agent loads Mifal's rules by itself. For Droid, Pi and OpenCode, only the installed files and commands were checked.
- **A team in Herdr has one clean run.** On one Mac, in Herdr Desktop, Claude got a small task for two builders. It gave each builder a named pane, had the code reviewed and closed both panes. The connection broke once, and it went on after the one word "Continue." The run before it got the names wrong, which led to a clearer text. In neither did the lead name its own tab; in one run with 0.10.1 it did, after the connection had broken once there too.
- **The older live check was mixed.** On 0.2.4, on one Mac, all five agents finished a small brief, but Pi and OpenCode started editing before they should, and some sessions never received Mifal's rules.
- **There is no sandbox.** Agents run with the permissions you give them. The automatic lead loop for Herdr is experimental and tested only with fake agents.

[docs/TRUST.md](docs/TRUST.md) has the whole list, with the versions and models of the older check.

## More

- [docs/INSTALL.md](docs/INSTALL.md): every write, update, rollback, uninstall
- [docs/TRUST.md](docs/TRUST.md): what a program checks, what relies on the agent, every known limit
- [MAINTAINING.md](MAINTAINING.md) and [CONTRIBUTING.md](CONTRIBUTING.md): how changes get in

Mifal installs 36 skills: Matt's 26, plus Mifal's own `engineering-workflow` and `team-lead`, DDD, agent-browser, Anthropic's frontend-design, and Herdr's two. The design guidance also draws on Impeccable and LottieFiles motion-design. Each keeps its own licence: [NOTICE](NOTICE) names them, and [`third_party/provenance.json`](third_party/provenance.json) records the exact versions. Mifal itself is [MIT](LICENSE).
