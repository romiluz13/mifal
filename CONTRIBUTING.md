# Contributing

Issues and pull requests are welcome. Mifal is alpha and supports macOS and Linux.

- **A problem:** open an issue with the output of `mifal doctor`, your operating system and Python versions, and what you expected.
- **A change:** keep it to one purpose, and add or change a test that fails without it. `python3 -m unittest tests.test_content`, from the repository root, runs one test file. `/bin/bash tests/run.sh -q` runs Mifal's own tests under the system Python (`/usr/bin/python3`, 3.9 on macOS; `MIFAL_SYSTEM_PYTHON` names another) and your current `python3`; a change under `skills/`, `tools/` or `tests/shipped/` also needs the full `/bin/bash tests/run.sh`, which adds the validator, stewardship, tool and adapter suites under `tests/shipped/` in a disposable home folder. `/bin/bash tests/run.sh --changed BASE` runs the tests your changes since the commit BASE need, committed or not, and runs wider when it can't tell; it says why it chose them, and it isn't release evidence. Any other argument, `-q` or a test name included, skips the shipped suites, and the script says so when it ends. Both Pythons must pass.
- **A vendored skill:** skills under `skills/` come from upstream projects, recorded in `third_party/provenance.json`. A fix that belongs upstream goes there first; [MAINTAINING.md](MAINTAINING.md) says how changes move in both directions.
- **The website:** `site/` is [the Mifal website](https://romiluz13.github.io/mifal/). The installer never copies it.

Security problems go through [SECURITY.md](SECURITY.md), not a public issue.
