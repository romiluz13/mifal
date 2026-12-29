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
# The one shell text flow reads: opening `set -e` and `cd`, then one command, in one pair of brackets at most. A word
# stands as its number, after `a` for an assignment, `d` for digits and `w` for any other.
WORD = r"(?:[wd]\d+|cd|set|-e|exit)"
PLAIN = re.compile(r"(\( )?((?:(?:a\d+ )*(?:set -e ; |cd [wd]\d+ (?:&& |; |\|\| exit d\d+ ; )))*)"
                   rf"(?:a\d+ )*({WORD}(?: (?:a\d+|{WORD}))*)(?(1) \))(?: ;)?")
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


def shell_tokens(text):
    """(whether it is a mark, the word or the one mark) of a shell text: a line end that ends a command is a `;`, a quoted
    mark is a word, and comments are left out. Nothing when the text cannot be split."""
    text = QUOTED.sub(lambda found: (found[1] or "").translate(HIDDEN), text.replace("\\\n", ""))
    last = ";"
    for word in shell_words(text.rstrip(), "();<>|&\n", " \t\r"):
        if not word or not set(word) <= MARKS:
            last = ""
            yield False, word.translate(BACK)
            continue
        for mark in MARK.findall(word):
            if mark != "\n" or last not in (";", "&&", "||", "|", "("):
                last = ";" if mark == "\n" else mark
                yield True, last


def texts_at(argv):
    """Where in `argv` stands a text that `sh`, `bash` or `zsh` was given with -c."""
    for at, word in enumerate(argv):
        if Path(word).name in ("sh", "bash", "zsh"):
            flag = next((n for n in range(at + 1, len(argv) - 1) if re.fullmatch(r"-[a-z]*c", argv[n])), None)
            if flag:
                yield flag + 1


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


def turnable(text):
    """(word or mark, whether a `!` or `||` stands before it in its command, which begins after the last `;` or `&&`) of a
    shell text."""
    turned = False
    for is_mark, word in shell_tokens(text):
        yield word, turned
        turned = not (is_mark and word in (";", "&&")) and (turned or word == "!" or is_mark and word == "||")


def plain_command(text):
    """(the folders its opening moves name, the words of its one command) of a plain shell text, else None."""
    # An escape, an expansion, a substitution or a redirected input changes what runs; shells differ on `&>`.
    if re.search(r"[\\$`<]|&>", text):
        return None
    words, line = [], []
    for is_mark, word in shell_tokens(text):
        if is_mark:
            line.append(word)
        else:
            # A `0` is no `d`: `cd none || exit 0` passes a run of nothing.
            kind = "a" if re.match(r"\w+=", word) else "d" if word.isdigit() and word.strip("0") else "w"
            line.append(word if word in ("set", "-e", "cd", "exit") else f"{kind}{len(words)}")
            words.append(word)
    # A redirection is no part of the command: the stream's number, the mark and what it writes to.
    found = PLAIN.fullmatch(re.sub(r"(?:d\d+ )?>\S* \w+ ?", "", " ".join(line)).strip())
    if not found:
        return None
    moves = [words[int(n)] for n in re.findall(r"cd [wd](\d+)", found[2])]
    command = [words[int(one[1:])] if one[1:].isdigit() else one for one in found[3].split()]
    if {"!", "[[", "eval", "coproc"}.intersection(command) or any(re.search(r"[*?\[]|^[~-]", move) for move in moves):
        return None
    return moves, command


def words_in(run):
    """(word, where it leads) of each word of the run's command. A shell's text is read when it is plain; the words of
    any other lead nowhere."""
    argv, texts = run["argv"], list(texts_at(run["argv"]))
    # Beside a text for a shell, another word is the text's to run or not.
    read = [([word for at, word in enumerate(argv) if at not in texts], None if texts else run["cwd"])]
    for at in texts:
        # With `-n` a shell reads the text and runs none of it.
        runs = argv[at - 2] != "-n" and "n" not in argv[at - 1]
        moves, words = runs and plain_command(argv[at]) or (None, [word for _, word in shell_tokens(argv[at])]
                                                            or [argv[at]])
        read.append((words, None if moves is None else os.path.normpath(os.path.join(run["cwd"], *moves))))
    for words, folder in read:
        for word in words:
            named = folder and word and not word.startswith("-") and "\n" not in word
            yield word, real(folder, word.split("::")[0]) if named else None


def named_at_first(run):
    """The files that make a test file of what a test-first red run names: from the folder a text's opening `cd` moves
    to. Following later moves too would refuse runs that were accepted."""
    argv, found = run["argv"], set()
    for words in [argv, *(shell_words(argv[at]) for at in texts_at(argv))]:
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
