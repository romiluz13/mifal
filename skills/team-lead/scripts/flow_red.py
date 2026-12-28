"""What a failing run printed: whether it failed for a reason other than the missing behaviour, seen plainly, as a test
file that does not parse or a runner that ran no test, and which tests it names as failed. Every doubtful case is taken
as a real failure."""
from __future__ import annotations

import re
import shlex
from pathlib import Path
from urllib.parse import unquote

TEST_NAME = re.compile(r"test_.*|.*_test\..*|.*\.test\..*|.*\.spec\..*")
# Python names the file right above the error, with no function: an error raised while the code runs has one.
PYTHON_ERROR = re.compile(r"(?:SyntaxError|IndentationError|TabError): ")
PYTHON_PLACE = re.compile(r'  File "(.+)", line \d+$')
# Node starts with the place, and only its own compiling names these, not a SyntaxError thrown by a test.
NODE_PLACE = re.compile(r"(?:file://)?(/.+):\d+$")
NODE_COMPILING = re.compile(r"\b(?:wrapSafe|compileSourceTextModule|moduleStrategy)\b")
# Jest parses with Babel and vitest with vite; vite's line says nothing of syntax by itself.
BABEL_PLACE = re.compile(r"(?m)^[ \t]*SyntaxError: (/.+?): .*\(\d+:\d+\)$")
VITE_PLACE = re.compile(r"(?m)^[ \t]*File: (/.+?):\d+:\d+$")
VITE_SYNTAX = "invalid JS syntax"
# What each runner known here prints when it ran no test at all.
NONE_RAN = re.compile("(?m)" + "|".join((
    r"^Ran 0 tests in [\d.]+s\n\nNO TESTS RAN\b",
    r"^(?:=+ )?(?:no tests ran|\d+ deselected(?:, \d+ warnings?)?|\d+ warnings?) in [\d.]+s",
    r"^Tests: +0 total$",
    r"^ *Tests +no tests$",
    r"^No test(?:s| files) found, exiting with code 1$")))
# Some test ran, or one failed on its own: then the run did not fail only for what is above.
RAN = re.compile("(?m)" + "|".join((
    r"^Ran [1-9]\d* tests? in ",
    r"\b[1-9]\d* passed\b.* in [\d.]+s",
    r"^Tests: .*\b[1-9]\d* total$",
    r"^ *Tests +\d+ (?:passed|failed|skipped)")))
FAILED = re.compile("(?m)" + "|".join((
    r"^FAILED \(.*\bfailures=[1-9]",
    r"\b[1-9]\d* failed\b.* in [\d.]+s",
    r"^Tests: .*\b[1-9]\d* failed",
    r"^ *Tests +.*\b[1-9]\d* failed")))
# A missing module or name is what a test written first fails on; a TypeScript diagnostic says the same in its codes.
MISSING = re.compile(r"ModuleNotFoundError|No module named |cannot import name |Cannot find (?:module|package)|"
                     r"Failed to resolve import|MODULE_NOT_FOUND|does not provide an export named|\bTS\d{4,5}\b")
SYNTAX = re.compile(r"SyntaxError|IndentationError|TabError|invalid JS syntax|Transform failed|Failed to parse")
# How many failed in all, for the runners that count a file that does not load among them.
ALL_FAILED = re.compile(r"(?m)^FAILED \(.*\berrors=(\d+)|^(?:\u2139|#) fail (\d+)$|\b(\d+) errors? in [\d.]+s")
# A failure in words no pattern above holds: it may be why a runner that ran nothing is not the whole story.
OTHER_FAILURE = re.compile("(?m)" + "|".join((
    r"^Traceback \(most recent call last\):",
    r"^[ \t]*(?:\w+\.)*\w*(?:Error|Exception)\b(?: \[\w+\])?:(?! No test suite found)",
    r"\bENOENT\b",
    r"^(?:\u2139|#) fail [1-9]",
    r"^--- FAIL",
    r"\b[1-9]\d* failing\b",
    r"^test result: FAILED",
    r"^panic: ")))
# A failed test as each runner known here names it: unittest, pytest, jest, go and cargo.
FAILED_TEST = re.compile("(?m)" + "|".join((
    r"^(?:FAIL|ERROR): (\S+ \(.+\).*)$",
    r"^FAILED ([^\s(]\S*)",
    r"^  ● (?!Test suite failed to run|Console)(.+)$",
    r"^--- FAIL: (\S+)",
    r"^test (\S+) \.\.\. FAILED$")))


def failed_tests(vc, run):
    """The names of the failed tests in what `run` printed; none for a runner not known here."""
    found = [name for text in vc.run_output(run) or () for groups in FAILED_TEST.findall(text) for name in groups if name]
    return [vc.shown(" ".join(name.split())[:100]) for name in dict.fromkeys(found)]


def python_places(text):
    """The files Python names right above a syntax error."""
    lines = text.split("\n")
    for at, line in enumerate(lines):
        if not PYTHON_ERROR.match(line):
            continue
        for above in reversed(lines[:at]):
            found = PYTHON_PLACE.match(above)
            if found:
                yield found[1]
            if found or (above.strip() and not above.startswith("    ")):
                break


def node_places(text):
    lines = text.strip("\n").split("\n")
    first = NODE_PLACE.match(lines[0])
    at = next((n for n, line in enumerate(lines[1:8], 1) if line.startswith("SyntaxError: ")), None)
    if first and at:
        frames = [line for line in lines[at + 1:at + 12] if line.startswith("    at ")][:4]
        if any(NODE_COMPILING.search(frame) for frame in frames):
            yield unquote(first[1]) if lines[0].startswith("file://") else first[1]


def places(streams):
    """Every file the output names as the one that does not parse."""
    for text in streams:
        # pytest puts its own mark before each line of a traceback.
        yield from python_places(re.sub(r"(?m)^E {3}", "", text))
        yield from node_places(text)
        yield from BABEL_PLACE.findall(text)
        if VITE_SYNTAX in text:
            yield from VITE_PLACE.findall(text)


def shell_words(text):
    """`text` split as a shell splits it, its marks as words of their own; [] when it cannot be."""
    words = shlex.shlex(text, posix=True, punctuation_chars=True)
    words.whitespace_split, words.commenters = True, ""
    try:
        return list(words)
    except ValueError:
        return []


def commands_in(argv):
    """The words of a run, and of each text it gave `sh`, `bash` or `zsh` with -c."""
    yield list(argv)
    for at, word in enumerate(argv):
        if Path(word).name in ("sh", "bash", "zsh"):
            flag = next((n for n in range(at + 1, len(argv) - 1) if re.fullmatch(r"-[a-z]*c", argv[n])), None)
            if flag:
                yield shell_words(argv[flag + 1])


def real(base, name):
    """Where `name` leads from `base`, or None when the system cannot say: a loop of links, or no name of a file."""
    try:
        path = (Path(base) / name).resolve()
        path.stat()
    except FileNotFoundError:
        return path
    except (OSError, ValueError, RuntimeError):
        return None
    return path


def named_by(run):
    """The files the run's command names, the ones in the text a shell was given included, from the folder that text
    moves to first."""
    found = set()
    for words in commands_in(run["argv"]):
        moves = words[:1] == ["cd"] and words[2:3] in (["&&"], [";"])
        base = Path(run["cwd"]) / words[1] if moves else run["cwd"]
        found |= {real(base, word.split("::")[0]) for word in words if word and not word.startswith("-")
                  and "\n" not in word}
    return found - {None}


def broken(run, streams):
    """(the test files that do not parse, the other files of the repository that do not)."""
    repo, named, tests, others = Path(run["repo"]).resolve(), named_by(run), [], []
    for value in places(streams):
        path = real(run["cwd"], value)
        if path is None or repo not in path.parents:
            continue
        name = path.relative_to(repo).as_posix()
        if path in named or TEST_NAME.fullmatch(path.name):
            tests += [name] * (name not in tests)
        elif path.is_file() and name not in others:
            others.append(name)
    return tests, others


def fault(vc, run, bug=False):
    """(why `run` is no red run, or ''; a note on what was accepted, or ''). `bug` says the run reproduces a bug: what a
    test written first must not fail on may be the bug itself, so nothing is refused."""
    streams = vc.run_output(run) if run["outcome"] == "failed" else None
    if streams is None:
        return "", ""
    text = "\n".join(streams)
    tests, others = broken(run, streams)
    failed = FAILED.search(text) or any(int("".join(found)) > len(tests) for found in ALL_FAILED.findall(text))
    missing = MISSING.search(text)
    reproduced = "the run that reproduced the bug"
    if tests and not (failed or missing):
        if bug:
            return "", f"{reproduced} failed on a syntax error in {vc.shown(', '.join(tests[:3]))}; it was accepted, " \
                       "so check that this error is the bug"
        return f"failed on a syntax error in the test file {vc.shown(tests[0])}, not on the missing behaviour", ""
    if NONE_RAN.search(text) and not (failed or missing or RAN.search(text) or SYNTAX.search(text)
                                      or OTHER_FAILURE.search(text)):
        if bug:
            return "", f"{reproduced} ran no tests and names no missing module; it was accepted, so check that this is " \
                       "the bug"
        return "ran no tests and names no missing module", ""
    note = f"the red run failed on a syntax error in {vc.shown(', '.join(others[:3]))}, which is no test file, " \
           "and was accepted" if others else ""
    return "", note
