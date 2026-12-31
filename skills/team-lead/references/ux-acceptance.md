# UI, UX and motion acceptance

Read at planning, and again before accepting, when work changes a user journey,
visual direction or interaction, backend changes a user can see included.
Research and planning define the checks and run none. Backend work with no
effect on a journey keeps its normal checks and reads nothing here. This is
acceptance inside the current engineering phase, not another lifecycle or
tracker.

What to read before doing the work is one table in
[the interface procedure](../../frontend-design/references/interface/interface.md#select-the-work):
load `frontend-design` and follow it. A pinned or scroll-driven story includes
[scroll media](../../frontend-design/references/interface/scroll-media.md). A
behavior-only repair is not a visual redesign. The project's design system,
accepted direction and libraries stay.

Read a selected body before its work. For a missing tool, use a
permitted equivalent or mark the check untested; installing is a separate
decision. Use DDD for the installed library's animation or platform behavior.

## Which browser

To open, walk or check a page, use Claude in Chrome when this session has its
tools and they answer, else `agent-browser`, after loading the CLI's own guide.
Claude in Chrome runs in the person's own browser, signed in as them: work only
in tabs you opened, and send, buy, post or delete nothing there that the task
did not ask for. `look.py` and recordings always use `agent-browser`: they need
exact sizes, reduced motion, pages without scripts and film.

## Check the journey

Before building, write the person, the starting state, the task and what
success looks like in the plan or brief. Check what the change touches; a small
repair needs a short walkthrough.

- **Task:** walk the real controls from that start and record what happened.
  Seeded data and API calls may set the scene; they never replace the user
  actions the claim covers.
- **States and recovery:** loading, empty, success and failure. For a failure:
  the message, the kept input, the way out and a completed retry. Try back,
  cancel and a second submit where work can be lost or doubled.
- **Input and layout:** phone and desktop sizes, overflow, keyboard, visible
  focus, and touch where it applies.
- **Look:** both themes where the product has two. Colour is never the only
  sign of anything. Compare rendered screens, not code, with the brief.
- **Motion:** its purpose, reduced motion with state feedback kept,
  interruption and repeated input, cleanup, and the target device or a named
  simulation. [Motion craft](../../frontend-design/references/interface/motion.md)
  has the procedures.
- **Accessibility:** run the project's own accessibility check if it has one.
  A design-time audit is not runtime proof.

## Look at the page

One command photographs and films a web page. It fails on text out of reach,
page errors and sideways overflow, and takes about two minutes, so run it in
the background:

```sh
python3 ~/.agents/mifal/tools/look.py URL --out FOLDER [--step SELECTOR] [--no-film]
```

It writes `stills/`, `film/film.mp4`, `film/sheet.png`, `look.json` and
`SUMMARY.md`. `--step` names the steps of a staged or scrolled page, and
`--no-film` suits a page where nothing moves. It takes two to three minutes:
where commands have a time limit, run it in the background. `--quick` takes
under one, for use while building, never for acceptance. Read `SUMMARY.md` and
the pictures. A failure is a fault to fix; what is listed apart is a question
to answer; a capture that failed is an untested check.

## What a script cannot judge

Look for these yourself, and report each:

- Words over a drawing, at every step and every size.
- A fixed header after each jump to a link inside the page: it covers no
  heading or focused control, and its colour matches where it landed.
- Pages that link here (README, share text and picture): what they promise is
  still true of this page.
- After cutting words: every caveat is still there and every sentence is true.
- Safari's engine and a real phone: looked at, or named as untested. Never
  change the person's browser settings to get there.

A screenshot does not show keyboard or screen-reader use, and your own
walkthrough does not show that real users understand. Record those assumptions
for user validation.

## Judge and accept

For a new page or a substantial visual change, a visual judge who saw no code
looks at the evidence folder before acceptance. For changed motion, a motion
reviewer does too, a small component change included. Hand them
[judges.md](judges.md).

With a team, `flow brief --screen "WHAT"` marks the brief that finishes a
screen, and adds this page and `frontend-design` to it. Its return says who
judged it, in one line under Evidence:
`- Judge: NAME | accept | PICTURES`,
`- Judge: NAME | fix | PICTURES | WHAT STAYS OPEN`, or `- Judge: none: WHY`.
NAME is not the builder; PICTURES are files, a comma between two. With both
judges it is still one line: both names in NAME and the harsher verdict. Solo,
with no brief, the line goes in the review's findings file, in the same three
forms. Several screens get one each: `Judge (SCREEN):`. flow reminds of a
missing line and never refuses for one; a line that says too little is refused.

The lead checks the required loads, the decisive evidence and the final
revision. A specialist left out is requested when it matters; reading it late
does not prove earlier compliance. A solo agent applies the same gate. A
required check that failed or could not run keeps that gate open; a screen
nobody judged holds none, and the report says so.

Put revision, environment, starting state, viewport and input, steps, results
and evidence paths in the existing receipt or task note, each claim passed,
failed or untested with why. Keep secrets and private user data out. A passed
checklist is not accessibility conformance: check the applicable WCAG criteria
before claiming it. Reduced motion on interaction is
[animation from interactions](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html),
Level AAA: a project quality bar, not an AA failure.
