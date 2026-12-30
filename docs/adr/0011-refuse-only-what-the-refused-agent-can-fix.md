# Refuse only what the refused agent can honestly fix; otherwise warn

A refusal pushes. When the agent it stops has no honest way out, it finds a dishonest one. Another project's limit on the size of a change made an agent delete its tests to get under the limit.

So each refusal of `mifal flow` names something the agent that receives it can truthfully do. A worker that did not meet a criterion may answer `not done: WHY`, so a blank there is refused. What that agent cannot fix, or may have done for a good reason, is a line for the reviewer and for the person: a skipped or deleted test, a silenced warning, or a key in a commit, which a worker cannot remove without rewriting history.

The price: a lowered bar does not stop the work. Someone has to read the line.
