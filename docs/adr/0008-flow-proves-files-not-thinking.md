# `mifal flow` proves files, digests and order, not that an agent read or thought

A step closes only on evidence the program can check: a run record, a pinned file, a review of a named snapshot, or a human's words with their source. An agent that skipped the thinking can still produce such files. We state that limit in the text instead of adding signatures or attestations, which would move the trust without removing it. Fresh reviewers, and reading the logs of live runs, cover what files cannot.

The strict rule applies only to records that flow made. A record kept by hand, including every record from 0.6.0 and earlier, passes under the older rules with a note that its ticks are not proven. Otherwise an update would refuse work already in progress.
