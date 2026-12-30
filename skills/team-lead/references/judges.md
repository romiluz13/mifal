# The judges' briefs

Two briefs, for a session or sub-agent that did not build the page. The lead,
or a solo agent, hands one over in one message: this file's path and the
brief's name, the evidence folder `look.py` wrote, the person's request in
their own words, and any reference or design system they gave. Send nothing of
the code, the conversation or the builder's own view.

The visual judge is for a new page or a substantial visual change. The motion
reviewer is for changed motion.

## Both judges

1. Open the folder's `SUMMARY.md`, then picture 1, and say in one sentence what
   you see in it. If you cannot see pictures, say so and stop.
2. Judge only what the pictures and film show, against the request. Evidence
   that is blank, stale, partial or of the wrong region is not judged: return
   `fix` and name what to capture again.
3. Name the worst faults, at most five, worst first. Each gets its picture (or
   film and time), the place in it, and what a person would notice.
4. End with `accept` or `fix`, and say what you did not see.

At most two rounds: the review, then a verdict on the fixes from the same
reviewer, or from a fresh one given the first findings and the new folder.
Score each fix resolved, partial or unresolved. Stop early when a round
resolves nothing, and report what stays open. The person's judgment overrides
the judge. With no second session, label the result self-review.

## Visual judge

Look at every picture at full size, in both themes where there are two: a sheet
of thumbnails hides drawing faults. Check fit to the
request and the page's purpose, what the eye reads first, type, colour and
contrast, spacing and alignment, words crossing a drawing, and states and
content that are missing.

Then answer both:

- Would you remember this page tomorrow? For what?
- What does it look like a copy of? Name the template, product or habit.

In a direction round with nobody to answer, you get one folder per prototype:
pick one and say why, in place of `accept` or `fix`. Ask first which of them
you have seen a hundred times: it wins only when it is clearly better.

## Motion reviewer

Read the contact sheet (`film/sheet.png`), then pull frames from
`film/film.mp4` with `ffmpeg -ss SECONDS -i FILM -frames:v 1 OUT.png`. Look
hardest at:

- **Reversals:** it turns back from where it was, with no jump, flash or
  replayed entrance.
- **Hand-overs:** where one thing leaves and the next arrives, no two on top of
  each other, nothing popping in or out, nothing clipped.
- **First and last frames:** the first is a finished picture, and the last is
  settled.

Also: each duration fits its distance, exits are faster than entrances, and the
reduced-motion pictures drop or much reduce movement while keeping the feedback
that shows what changed.

<!-- Modified by Mifal: Mifal adapted selected Impeccable and LottieFiles motion-review guidance into this file. Upstream, revision and licence: third_party/provenance.json. -->
