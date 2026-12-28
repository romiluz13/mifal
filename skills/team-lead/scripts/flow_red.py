"""What a failing run printed: whether it failed for a reason other than the missing behaviour, seen plainly, as a test
file that does not parse or a runner that ran no test, and which tests it names as failed. Every doubtful case is taken
as a real failure."""
from __future__ import annotations

import os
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


# The characters of a shell's marks, and each mark that ends a command, groups commands or redirects one.
MARKS = set("();<>|&\n")
MARK = re.compile(r"&&|\|\||[<>]+[&|]?|&>+|[|&;()\n]")
# Words a shell reads before the name of a command.
LEADS = {"!", "time", "command", "builtin"}
# The words that move a shell, and those that open a command flow does not read to its end.
MOVES = {"cd", "pushd", "popd"}
COMPOUND = {"{", "function", "if", "case", "for", "while", "until", "select"}
# A quoted span or an escaped character, else a comment: shlex drops the quotes, so what they hold is hidden first.
QUOTED = re.compile(r"""('[^']*'|"(?:\\.|[^"\\])*"|\\.)|(?<![^\s;&|()<>])#[^\n]*""", re.S)
HIDDEN = {ord(mark): 0xE000 + n for n, mark in enumerate(sorted(MARKS))}
BACK = {hidden: mark for mark, hidden in HIDDEN.items()}


def shell_words(text, marks=True, space=" \t\r\n"):
    """`text` split as a shell splits it, its marks as words of their own; [] when it cannot be."""
    words = shlex.shlex(text, posix=True, punctuation_chars=marks)
    words.whitespace_split, words.commenters, words.whitespace = True, "", space
    try:
        return list(words)
    except ValueError:
        return []


def shell_lines(text):
    """(whether it is a mark, the word) of each word of a shell text: a line end is a mark, a quoted mark is not, and
    comments are left out. [] when the text cannot be split."""
    text = QUOTED.sub(lambda found: (found[1] or "").translate(HIDDEN), text.replace("\\\n", ""))
    return [(set(word) <= MARKS, word.translate(BACK)) for word in shell_words(text, "();<>|&\n", " \t\r")]


def texts_at(argv):
    """Where in `argv` stands a text that `sh`, `bash` or `zsh` was given with -c."""
    for at, word in enumerate(argv):
        if Path(word).name in ("sh", "bash", "zsh"):
            flag = next((n for n in range(at + 1, len(argv) - 1) if re.fullmatch(r"-[a-z]*c", argv[n])), None)
            if flag:
                yield flag + 1


def commands_in(argv):
    """The words of a run, and of each text it gave a shell."""
    yield list(argv)
    for at in texts_at(argv):
        yield shell_words(argv[at])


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


def reversals(text):
    """How much in `text` can turn a result round: the `!` and `||` a shell reads since the last `;` or line end of the
    same brackets, and each `exit 0`, which skips what follows it."""
    words = shell_lines(text)
    quits = sum(one == (False, "exit") and two == (False, "0") for one, two in zip(words, words[1:]))
    count, first, outer, last = 0, True, [0], ""
    for is_mark, word in words:
        if not is_mark:
            count, first, last = count + (first and word == "!"), word in LEADS, ""
            continue
        first = True
        for mark in MARK.findall(word):
            if mark == "(":
                outer.append(count)
            elif mark == ")" and len(outer) > 1:
                outer.pop()
            if mark == "||":
                count += 1
            elif mark == ";" or mark == "\n" and last not in ("&&", "||", "|"):
                count = outer[-1]
            last = last if mark == "\n" else mark
    return count + quits


def lost(words):
    """Up to where in `words` of a shell text a result is gone at its end: a later command's stands in its place, or
    nothing waits for it."""
    gone, behind, pipefail, before = 0, False, False, ""
    for at, (is_mark, word) in enumerate(words):
        if is_mark:
            marks = MARK.findall(word)
            gone = at if "&" in marks else gone
            drops = {";", "\n", "||", "" if pipefail else "|"}
            behind = behind or "&&" not in marks and not drops.isdisjoint(marks)
        else:
            # After `set -o pipefail` a pipe keeps a failure.
            pipefail = pipefail or word == "pipefail" and re.fullmatch(r"-\w*o", before) is not None
            if behind:
                gone, behind = at, False
        before = word
    return gone


def leads_to(folder, word):
    """Where `word` of a command run in `folder` leads, or None when flow cannot say; `folder` None is unknown."""
    name = word.split("::")[0]
    if not word or word.startswith("-") or "\n" in word or folder is None and not os.path.isabs(name):
        return None
    return real(folder or os.sep, name)


def folder_after(folder, command):
    """The folder a shell is in after `command`, None once a move cannot be read."""
    words = command[next((n for n, word in enumerate(command)
                          if word not in LEADS and not re.match(r"\w+=", word)), len(command)):]
    if not words or words[0] not in MOVES:
        return folder
    target = next((word for word in words[1:] if not word.startswith("-")), "")
    if not target or re.search(r"[$`*?\[]|^~", target) or folder is None and not os.path.isabs(target):
        return None
    return os.path.normpath(os.path.join(folder or os.sep, target))


def hides(words):
    """Whether a shell text runs a command whose result it does not return: in a substitution, or in a function it only
    defines."""
    return any("()" in word or "<(" in word or word.startswith("(") and before.endswith("$") if is_mark else "`" in word
               for (is_mark, word), (_, before) in zip(words, [(False, ""), *words]))


def walked(text, cwd):
    """(word, where it leads, whether its command's result is the text's) of each word of a shell text, from the folder
    its `cd`s have reached by then. Brackets and the sides of a pipe keep their moves to themselves; after a `cd` that
    may not have run the folder is unknown."""
    words = shell_lines(text)
    if not words:
        yield text, None, True
        return
    gone = len(words) if reversals(text) or hides(words) else lost(words)
    # Where a compound command begins and ends is not read, so no `cd` of such a text surely ran.
    compound = any(not is_mark and word in COMPOUND and (before or prior in LEADS)
                   for (is_mark, word), (before, prior) in zip(words, [(True, ""), *words]))
    folder, outer, command, before, chained = str(cwd), [], [], "", False
    for at, (is_mark, word) in enumerate([*words, (True, "\n")]):
        if not is_mark:
            command.append(word)
            yield word, leads_to(folder, word), at >= gone
            continue
        for mark in MARK.findall(word):
            if mark == "<<":
                # What follows may be a text for the command and no commands of the shell.
                folder = None
            if "<" in mark or ">" in mark or mark == "\n" and not command and before in ("&&", "||", "|"):
                continue
            if command and before != "|" and mark not in ("|", "&"):
                moved = folder_after(folder, command)
                if compound and MOVES.intersection(command) or moved != folder and before == "||":
                    moved = None
                chained = chained or moved != folder and before == "&&"
                folder = moved
            # A `cd` behind `&&` ran for what follows it in the same chain, and only there.
            if chained and mark in (";", "\n", "&"):
                folder, chained = None, False
            command, before = [], mark
            if mark == "(":
                outer.append((folder, chained))
            elif mark == ")" and outer:
                folder, chained = outer.pop()


def words_in(run):
    """(word, where it leads, whether its command's result is the run's) of each word of the run's command, a text it gave
    a shell read as the shell reads it."""
    argv, texts = run["argv"], list(texts_at(run["argv"]))
    for at, word in enumerate(argv):
        if at not in texts:
            yield word, leads_to(run["cwd"], word), True
    for at in texts:
        yield from walked(argv[at], run["cwd"])


def named_by(run, carried=False):
    """The files the run's command names; with `carried`, those of a command whose result is the run's."""
    return {path for _, path, kept in words_in(run) if kept or not carried} - {None}


def named_at_first(run):
    """The files that make a test file of what a test-first red run names: from the folder a text's opening `cd` moves
    to. Following later moves too would refuse runs that were accepted."""
    found = set()
    for words in commands_in(run["argv"]):
        moves = words[:1] == ["cd"] and words[2:3] in (["&&"], [";"])
        base = Path(run["cwd"]) / words[1] if moves else run["cwd"]
        found |= {real(base, word.split("::")[0]) for word in words if word and not word.startswith("-")
                  and "\n" not in word}
    return found - {None}


def broken(run, streams):
    """(the test files that do not parse, the other files of the repository that do not)."""
    repo, named, tests, others = Path(run["repo"]).resolve(), named_at_first(run), [], []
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
