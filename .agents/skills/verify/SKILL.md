---
name: verify
description: Check a change to Mifal on the running product before saying it works or committing it. For a change to install.sh, bin, lib, tools, skills, guide, third_party or VERSION. Skip it for a change only to docs, tests, site, maint or .github.
---

From the repository's top folder, run:

```sh
python3 -B .agents/skills/verify/verify.py
```

It installs this tree into a throwaway home, runs `mifal doctor` there, and takes one build from `flow start` to its report in a tiny repository. It has taken under 20 seconds on a Mac, writes only in a temporary folder that it removes, and leaves the tree as it was.

- **`verify: passed`, exit 0:** the installed product did all of that. No real agent session, Herdr server, update or uninstall ran: stand-ins answer for `herdr`, `claude` and `codex`.
- **`verify: FAIL at STAGE`, exit 1:** `install`, `doctor` or `flow`, then the command and what it printed. Name the stage and the line that shows the cause; the change is not done.
