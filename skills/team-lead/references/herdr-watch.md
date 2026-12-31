# Watching a Herdr team

[herdr](herdr.md) covers the launch, the dispatch and the first stop. Open the section here whose moment came.

The commands here are the TUI's. When both `HC_TERMINAL_ID` and `HERDR_ENV` are set, the command at the top of herdr.md
tells which Herdr your pane belongs to; run it again after a restart, because the lead may have moved to the other.

## Deadlines

Herdr reports no activity time, so an assignment's age is now minus the dispatch time you recorded. Record a deadline
for every assignment, whatever agent runs it: the task line in `state.md` carries the dispatch time and the expected
duration (`Sent 10:00Z; deadline 10:00Z plus 90 min`). A correction and a re-review each get their own.

A deadline counts working time, and time the machine slept is not a teammate's overrun. Before you treat a jump in the
clock as a hang, check whether the machine slept, however your system shows that. Work the deadline out fresh each
time: dispatch time plus expected duration plus all the sleep since dispatch, never sleep added to a deadline you
already moved. Sent 10:00Z for 90 minutes with 10 minutes asleep gives 11:40Z on every pass.

At the deadline, read the Return first, then the pane if no Return closes the attempt, even when the pane went idle
long before. Read an earlier wake the same way: an idle wake with no Return is not completion. When a deadline passes
on an idle pane with no ring, walk this case:

1. Read the Return file. If a Return closes the attempt, the work came back and the ring was lost: take it to
   [M5](moments.md#m5-a-report-comes-in). A Claude worker whose ring couldn't land is this case: it wrote its Return,
   so its Stop hook left no QUIET event, and only the deadline woke you.
2. No Return: work the deadline out again with the sleep since dispatch. If it is still ahead, set a plain timer to it,
   because a wait on an idle pane ends at once; if it has passed, go straight on to the pane.
3. Read a small window of the pane and name what it shows: a model or service timeout, a question or approval, a lost
   thread, or nothing.
4. Take one bounded action. A question or approval goes to [blocked](herdr.md#blocked), and a timeout or lost thread
   to [quiet teammates](#quiet-teammates). A pane that shows nothing gets one short status question, sent after the
   pane checks in Dispatch, asking for `DONE`, `HELP` or `HELD`.
5. Record the diagnosis, the action and a new deadline in `state.md`, see the work start, as in
   [Wait](herdr.md#wait), and start a new bounded `herdr agent wait` to that deadline, because a wait that ended on idle
   doesn't restart itself.

## Quiet teammates

A Claude Code worker with the team Stop hook (a per-project copy of
`~/.agents/mifal/tools/herdr_adapter/hooks/team-stop.sh`), admitted through `lead.py` or an assignment pin, leaves a
QUIET event when a turn ends with no report: one file in `<record>/quiet/`. Attend to it last, after any ring,
assignment or review that is due: look at the pane and ask for `DONE`, `HELP` or `HELD`. Under `lead.py` it is a row
in `state.md`'s Lead attention needed, and the turn that attends to it writes the `attend-quiet` entry that consumes
it. Without `lead.py`, list `quiet/` when you wake; an event from an assignment pin carries owner `-`, so match it to
its task by pane and attempt, and your progress log entry naming the event is what consumes it. QUIET closes, fails,
retries and unholds nothing. Which events are stale or superseded, and which files to leave unread: [doorbell
contract](contracts/doorbell.md#quiet-is-attention-only).

Herdr's `agent_session` is used to word a row and to attribute a ring to a session, but never to dismiss an event,
because a child `claude` in a pane reports its own id for that pane. A ring never supersedes it either: only a later
stop from another session can. Herdr's session is null on some panes, and that is normal.

Only Claude Code workers with that hook get QUIET events. Workers on other agents stay on the manual check below, as
does anything a Stop event cannot see: a cleared or replaced session, a worker that never stops, or one that exited.

A teammate that's still `working` past the time you expected, or is in `unknown`, isn't evidence of anything yet. Read
a small window, then work out which it is:

- **Progressing slowly:** extend the wait once, with a new limit.
- **Thrashing** (repeating attempts that fail): stop it and re-brief with what's missing.
- **Lost the thread** (re-asking settled questions, contradicting its own earlier findings, ignoring constraints in
  the brief): stop it and re-brief from the record. With authority, start a fresh session.
  The pane grant [below](#keeping-or-restarting-a-teammates-session) covers its pane.
- **A service or tool failure:** that's a problem with the environment, not with the teammate's reasoning. Record it
  that way.

Take one bounded action and record it.

When a pane shows a usage limit, don't prompt it; read the reset time. If the work can wait, wait until then. Otherwise
give the task, from its worktree and record, to a teammate the human already granted. With neither, put one line with
the reset time under `## Waiting on you` and go on with other work. Never sign in, switch an account or buy more.

## Reading a pane

The return file is your first source of evidence. A pane transcript is the last. When you need the pane (a teammate
has gone quiet, a UI is blocked, or a doorbell never came), read a small window: `herdr agent read <name> --source
recent-unwrapped --lines 40`. Widen it only if that doesn't answer the question. Every line you read comes out of the
context you need for judgment.

While a pane is working, use the installed CLI's passive `--source visible` read; history sources can require an idle
pane. Verify the current help.

`idle` or `done` doesn't mean the work was accepted, or that the artifact hasn't changed. Accept work only after
checking its evidence.

## Stopping and scope changes

To interrupt, use the kind's interrupt, usually `herdr agent send-keys <name> esc` (see the herdr skill for other
kinds). Wait for `idle`, then use the guarded send for a plain message saying what stopped, what to keep, and what
happens next. A stop that hasn't been acknowledged is unconfirmed. Record it that way. A thank-you or a reflection
message is not an instruction to resume old work. Say so if the teammate could read it that way.

## Paging the human

`herdr notification show "<title>" --body "<one line>" --sound request` is only for things the human needs to act on:
an approval, a product decision, or bad news. It's a pager, not a feed. Routine progress goes in the progress log in
`state.md`.

## Keeping or restarting a teammate's session

Where this page asks for authority, the team's [pane grant](herdr.md#launch) gives it for a pane. Keep the same
session for follow-on work on the same ticket: its context and the feedback you've already given it are an asset. Start
a fresh one, with authority, for the next ticket, for unrelated work, or once a teammate has lost the thread. On every
agent a new process in a shell pane is a fresh context. An agent's own clear command gives one too, once you have
looked at the pane and seen an empty session. Record the new session in `state.md`, and close the pane you made for a
ticket when its work is accepted (`herdr pane close <id>`). The development record belongs to the member, not the
session, so carry it into the next brief. Close only a pane your team opened, in Desktop too, once no correction is open
and after a look at its screen: a draft or a running program keeps it open, named in your closing report; a question the
finished agent left in its last message does not. Under `lead.py`, close or reuse a member's pane only once every task
that member owns is accepted: until then a gone pane stops every lead turn, also when the task left over was stopped or
refused.

To end an agent and reuse its pane, look first, as before every prompt: it is `idle` or `done`, its composer is empty
and nothing is running. When you see anything else, leave it and make a new pane. Then `herdr agent send-keys <name>
ctrl+c ctrl+c`, both keys in one call, until `herdr agent get <name>` fails. Claude Code never ends on a lone
`ctrl+c`, however often you repeat it, and each one deletes a draft or kills a running command. The pair was tried on
Claude Code, Codex and OpenCode, not on Droid or Pi.

A re-review after a fix is the exception: it goes to a new reviewer session, as [review and
disagreement](communication.md#review-and-disagreement) says.

A new `agent_session` value in a known pane may be a replaced worker, with none of the old context, or a child
`claude` running in that pane, which reports its own id. Look at the pane before you re-brief: re-brief a replaced
worker from the record, and don't assume it remembers anything.

Closing a workspace's last pane removes the workspace too, so close a last pane only when you mean to end its
workspace.

## What the guarded send can see

`guard_send.py` resolves the target, checks its identity and idle or done state, passively reads the complete visible
frame with truncation metadata, refuses known dialog menus before selecting a captured composer profile, and rechecks
identity before sending once to the pinned pane. A dim Claude prompt suggestion is empty input; the guarded ANSI read
distinguishes it from a typed draft.

Profiles cover the captured Codex 0.166 and 0.167, Claude and Pi 1.4.0 frames only, plus Pi's stats row once a session
has used tokens, which follows Pi 1.4.0's footer source; a newer Codex footer refuses until it is captured. Droid's
clear composer and OpenCode's profile are unverified. OpenCode startup installed dependencies in its disposable Home
despite suppression flags, so its captured frame is retained as evidence but is not enabled as a profile. The
signature table currently covers Codex hook review and Droid login menus, including a menu with footer lines below it.
Claude matches the empty composer itself; footer modes, status lines and notices below it do not decide whether it is
clear. Codex keeps its captured two-row footer boundary; missing or changed footer rows remain unsupported. Arbitrary
footer text is ambiguous with multiline draft text. Missing or ambiguous composer boundaries refuse. This is
known-pattern detection, not general dialog recognition. Quoted dialog text above a real clear composer does not
refuse; plain text cannot distinguish a perfectly copied menu from UI, or a draft that exactly reproduces an accepted
placeholder. The check-to-send race with human typing or a changing UI remains: no atomic lock or compare-and-swap is
claimed. A Codex pane whose status line is off or holds one item refuses, and says so: its footer can't be told from a
draft without a captured form. Claude's box is the last two column-0 rules in the frame, the upper one with the
session's title inside it when it has one: a footer drawing rules of its own could move it, though no captured footer
does.

In Herdr Desktop only Claude Code reports its status to `hc` (checked with Claude Code 2.1.327, Codex 0.167.1,
Droid 1.12.1, OpenCode 1.19.4 and omp 18.5.0).

## Chains of your own

`-e` stops at the first failed command, `-u` at an unset name and `pipefail` at a failure inside a pipe. A search that
decides something, like the task-line check, stops the chain when it finds nothing; a search you run only to look ends
in `|| true`, because finding nothing is not a failure.

`grep -q` in a `pipefail` chain can kill the command feeding it: it exits at the first match, the writer dies on the
closed pipe, and `pipefail` reports the pipe as failed, which reads as no match. Capture the output first, then search
it: `out=$(herdr agent read <name> --source visible)`, then `grep -q "<pattern>" <<<"$out"`.

In [the dispatch chain](herdr.md#command-chains) a failed gate or a missing task line stops the chain before it stamps
or sends, and a failed stamp stops it before it sends. Its task-line check reads the id as fixed text at the start of
a line, so `7.2` matches neither `- Task 712:` nor `- Task 7.3:`. It reads position and form, not meaning: the fields
come right after the id, on that same line, each time with or without a date before it, and a later copy doesn't
count. Known limits: it reads the first line that starts with the id, so a valid line inside an HTML comment or a code
example, or the first of two lines for one task, is read as the real one; and it doesn't know whether a date exists in
its month (Feb 31 passes) or the time is true.

## Other ways to coordinate

Engineering assignments use the task and receipt protocol of [herdr](herdr.md), with a visible summary in the worker's
chat. Herdr's own chat-first guidance still applies to an ad hoc exchange.

For a small peer exchange, use short inline messages with an exchange id, sender/receiver and a round limit. Finish on
the intended receiver's explicit reply for that id, not a matching line in another pane or an idle state. The lead
owns the overall wait bound; workers need no improvised timers or task factory for a joke exchange.

For a sustained fleet loop, read the agency tooling guide `~/.agents/mifal/tools/herdr_adapter/LEAD.md` before
choosing its one-turn socket controller and resume reconciliation. This is tooling, not another skill or an
automatically running scheduler. Its verified input-box framing and trusted expected-artifact digests are
prerequisites: for Claude it reads the captured box itself, and the zero-model live fixtures do not establish native
Codex, Droid or Pi framing. Use herdr.md's guarded send when that controller is unsuitable, after checking the
receiving harness. Do not invent frame delimiters or weaken the production draft guards.
