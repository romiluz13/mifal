"""A lowered bar: what the work brought that makes its own checks easier to pass. It is shown and never refused,
as ADR 0011 says."""
from __future__ import annotations

import os
import re
from collections import Counter
from typing import NamedTuple


class Language(NamedTuple):
    endings: tuple
    lexer: str  # what a comment and a string of the language look like
    skips: str  # a skip or only mark, matched where a statement starts and only in a test file
    comments: str = ""  # a silencing directive, matched inside a comment
    code: str = ""  # a silencing annotation, matched in the code


# Each pattern takes its plain characters in one step, so that a long string stays quick.
TRIPLE = (r'"""[^"\\]*(?:(?:\\[\s\S]|"(?!""))[^"\\]*)*(?:"""|\Z)|'
          r"'''[^'\\]*(?:(?:\\[\s\S]|'(?!''))[^'\\]*)*(?:'''|\Z)")
QUOTED = r'"[^"\\\n]*(?:\\.[^"\\\n]*)*"?|' + r"'[^'\\\n]*(?:\\.[^'\\\n]*)*'?"
SLASHES = r"//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)"  # the comments of the C family

# One row for each language; a language that needs more than a row here is left out.
LANGUAGES = (
    Language(
        endings=(".py", ".pyi"),
        lexer=rf"(?P<comment>#[^\n]*)|(?P<string>{TRIPLE}|{QUOTED})",
        skips=r"@(?:unittest\.)?(?:skip(?:If|Unless)?|expectedFailure)\b|@(?:pytest\.)?mark\.(?:skip|skipif|xfail)\b"
              r"|pytestmark *= *\[?(?:pytest\.)?mark\.(?:skip|skipif|xfail)\b"
              r"|(?:return |raise )?(?:self\.skipTest|pytest\.(?:skip|xfail)|(?:unittest\.)?SkipTest)\("
              r"|(?:\w+ *= *)?pytest\.importorskip\(",
        comments=r"(?<![`'\"])#[ \t]*(?:noqa\b(?::[ \t]*[A-Z]+\d+(?:[, \t]+[A-Z]+\d+)*)?|type:[ \t]*ignore(?:\[[^\]]*\])?"
                 r"|pylint:[ \t]*(?:disable(?:-next)?|skip-file)(?:=[\w, -]+)?|pyright:[ \t]*ignore(?:\[[^\]]*\])?"
                 r"|mypy:[ \t]*ignore-errors|ruff:[ \t]*noqa(?::[ \t]*[\w, ]+)?)"),
    Language(
        endings=(".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"),
        # A quote or a backtick inside a regular expression opens no string.
        lexer=rf"(?P<comment>{SLASHES})|(?P<string>`[^`\\]*(?:\\[\s\S][^`\\]*)*`?|{QUOTED}"
              r"|(?<=[=(,:;!&|?\[{])[ \t]*/(?![/*\s])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/)",
        skips=r"(?:await )?(?:it|test|describe|context|suite|specify|bench)(?:\.\w+)*"
              r"\.(?:skip|only|skipIf|runIf|fixme|failing)\b(?=\s*[.(<\"])"
              r"|[xf](?:it|test|describe|context|specify)(?:\.each\b|(?=\s*\(\s*\"\"))|(?:this|t|ctx|context)\.skip\(",
        comments=r"^\s*(?://+|/\*+|\*)\s*(?:eslint-disable(?:-next-line|-line)?\b(?:[^*\n-]|-(?!-)|\*(?!/))*"
                 r"|@ts-(?:ignore|nocheck|expect-error)\b|biome-ignore\b[^:\n]*|tslint:disable(?:-next-line|-line)?\b)"),
    Language(
        endings=(".go",),
        lexer=rf"(?P<comment>{SLASHES})|(?P<string>`[^`]*`?|{QUOTED})",
        skips=r"(?:t|b|f|tb|s\.T\(\)|suite\.T\(\))\.Skip(?:Now|f)?\(",
        comments=r"^//\s*(?:nolint(?::[\w,-]+)?\b|#nosec\b|lint:(?:file-)?ignore\s+\S+)"),
    Language(
        endings=(".rs",),
        # A quote alone opens a lifetime, so only a whole character is a string.
        lexer=rf"(?P<comment>{SLASHES})|(?P<string>(?<![A-Za-z0-9_])b?r(?P<hash>#*)\"[\s\S]*?(?:\"(?P=hash)|\Z)"
              r"|\"[^\"\\]*(?:\\[\s\S][^\"\\]*)*\"?|'(?:\\.[^'\n]*|[^'\\\n])')",
        skips=r"#\[ignore\b[^\]]*\]|#\[cfg_attr\([^\]]*\bignore\b[^\]]*\]",
        code=r"^\s*#!?\[(?:allow|expect)\([^\]]*\)\]"),
    Language(
        endings=(".java", ".kt", ".kts"),
        lexer=rf"(?P<comment>{SLASHES})|(?P<string>\"\"\"[\s\S]*?(?:\"\"\"|\Z)|{QUOTED})",
        skips=r"@(?:Disabled\w*|Ignore)\b|@Test\s*\([^)]*\benabled\s*=\s*false"
              r"|(?:(?:Assumptions|Assume)\.)?assume(?:True|False|That)\s*\(",
        comments=r"^(?://+|/\*+)\s*(?:noinspection\b.*|ktlint-disable\b[^*\n]*|CHECKSTYLE:OFF)",
        code=r"@(?:\w+:)?Suppress(?:Warnings|Lint)?\s*\([^)]*\)"),
    Language(
        endings=(".rb", ".rake"),
        lexer=r"(?P<comment>(?m:^=begin\b[\s\S]*?(?:^=end\b|\Z))|#[^\n]*)|(?P<string>"
              rf"(?m:<<[~-]?(?P<quote>[\"']?)(?P<end>[A-Z_]\w*)(?P=quote)[\s\S]*?^[ \t]*(?P=end)\b)|{QUOTED})",
        skips=r"[xf](?:it|describe|context|specify|scenario|feature)\b(?=[ (]\"\"| +[A-Z])"
              r"|(?:skip|pending)(?=\s*$|\s*\(|\s+\"\"|\s+(?:if|unless)\b)"
              r"|(?:it|describe|context|specify|scenario|feature)\b.*?,\s*(?::(?:focus|skip)\b|(?:focus|skip):)",
        comments=r"(?<![`'\"])#\s*(?:rubocop:(?:disable|todo)\b[ \t]*[\w/, ]*|standard:disable\b.*|steep:ignore\b)"),
)

# Only shapes that carry their provider's own prefix: a generic password pattern raises too much.
KEYS = tuple((name, re.compile(rf"(?<![A-Za-z0-9_-])(?:{shape})")) for name, shape in (
    ("AWS access key", r"(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Za-z0-9])"),
    ("GitHub token", r"gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,}"),
    ("GitLab token", r"glpat-[A-Za-z0-9_-]{20,}"),
    ("Anthropic key", r"sk-ant-[A-Za-z0-9_-]{20,}"),
    ("OpenAI key", r"sk-(?:proj|svcacct)-[A-Za-z0-9_-]{20,}"),
    ("Slack token", r"xox[abposr]-[0-9A-Za-z-]{10,}"),
    ("Google API key", r"AIza[0-9A-Za-z_-]{35}"),
    ("Stripe key", r"(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{20,}"),
    ("npm token", r"npm_[A-Za-z0-9]{36}"),
    ("private key block", r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
))
REVOKE = "if it is real, revoke it: deleting the line leaves it in the history"

TEST_FOLDERS = {"test", "tests", "__tests__", "spec"}
TEST_NAME = re.compile(r"test_|.*(?:_test|\.test|\.spec)\.[^.]+$")
# The order of the report: the first of these is the one to read first.
TITLES = {"deleted": "Deleted test file", "skip": "New skip or only mark", "silenced": "Silenced warning"}


class Mark(NamedTuple):
    kind: str
    token: str  # the mark itself: a new reason on an old one is the same mark
    number: int
    line: str


def language(path):
    return next((row for row in LANGUAGES if path.endswith(row.endings)), None)


def is_test(path):
    *folders, name = path.split("/")
    return bool(TEST_FOLDERS.intersection(folders) or TEST_NAME.match(name))


def lexed(row, text):
    """(the text with every string emptied and every comment taken out, line for line; [(number, comment)])."""
    code, comments, at, number = [], [], 0, 1
    for found in re.finditer(row.lexer, text):
        before, part = text[at:found.start()], found.group()
        number += before.count("\n")
        breaks = "\n" * part.count("\n")
        if found.lastgroup == "comment":
            comments.append((number, part))
            code.append(before + (breaks or " "))
        else:
            code.append(before + '""' + breaks)
        number += len(breaks)
        at = found.end()
    return "".join(code) + text[at:], comments


def marks(path, text, anywhere=False):
    """The marks `text` holds, read as the file `path`; skip marks only of a test file, or `anywhere`."""
    row = language(path)
    if not row:
        return []
    code, comments = lexed(row, text)
    lines, found = text.split("\n"), []
    for start, comment in comments:
        for number, part in enumerate(comment.split("\n"), start):
            found += [Mark("silenced", m.group().strip(), number, lines[number - 1].strip())
                      for m in re.finditer(row.comments or "(?!)", part)]
    for number, line in enumerate(code.split("\n"), 1):
        skip = (anywhere or is_test(path) or path.endswith(".rs")) and re.match(rf"\s*(?:{row.skips})", line)
        if skip:
            found.append(Mark("skip", skip.group().strip(), number, lines[number - 1].strip()))
        found += [Mark("silenced", m.group().strip(), number, lines[number - 1].strip())
                  for m in re.finditer(row.code or "(?!)", line)]
    return found


def reached(parents, commit):
    """The commits of the listed history that `commit` reaches, itself included."""
    found, waiting = set(), [commit]
    while waiting:
        at = waiting.pop()
        if at in parents and at not in found:
            found.add(at)
            waiting += parents[at]
    return found


def commits(ctx, record, repo, base, head, own, everything):
    """(the work's own commits, the tips of what was merged in from elsewhere).

    Its own are `own` when the caller has them, else those on the first parent from `base` to `head`, no merges, and
    those of accepted returns; `everything` counts an accepted one that `head` no longer reaches, as after a squash.
    """
    rows = ctx.tool.git(repo, "rev-list", "--parents", head, *([f"^{base}"] if base else [])).decode().split("\n")
    parents = {row.split()[0]: row.split()[1:] for row in rows if row}
    if own is None:
        own, at = [], head
        while at in parents:
            own += [at] * (len(parents[at]) < 2)
            at = next(iter(parents[at]), None)
        accepted = [c for e in record.logged("accept") for c in e.get("commits", [])]
        beyond = [c for c in accepted if c not in parents] if everything else []
        asked = "".join(f"{c}\n" for c in beyond).encode()
        held = ctx.tool.git(repo, "cat-file", "--batch-check", data=asked) if beyond else b""
        lost = {row.split()[0].decode() for row in held.split(b"\n") if row.endswith(b" missing")}
        own = list(dict.fromkeys(own + [c for c in accepted if (c in parents or everything) and c not in lost]))
    mine = set(own)
    merged = [(row[0], tip) for row in parents.values() for tip in row[1:] if tip in parents]
    return own, [tip for first, tip in merged if not (reached(parents, tip) - reached(parents, first)) & mine]


def unquoted(name):
    """A path as a patch names it, which Git quotes where it holds a quote, a backslash or a control character."""
    name = name.rstrip("\t")
    if not name.startswith('"'):
        return name
    plain = {"t": "\t", "n": "\n", "r": "\r"}
    return re.sub(r"\\([0-7]{3}|.)", lambda m: chr(int(m[1], 8)) if len(m[1]) == 3 else plain.get(m[1], m[1]),
                  name[1:-1])


def patches(ctx, repo, own):
    """(the paths the commits `own` touched, [(commit, path, line number, line)] they added), in one Git process for
    any number of them."""
    touched, added = set(), []
    if not own:
        return touched, added
    out = ctx.tool.git(repo, "-c", "core.quotePath=false", "diff-tree", "--stdin", "-r", "--root", "--raw", "-p", "-U0",
                       "-M", "--no-ext-diff", "--no-textconv", "--no-color", "--src-prefix=a/", "--dst-prefix=b/",
                       data="".join(f"{c}\n" for c in own).encode())
    commit = path = None
    old = new = number = 0  # the lines still to come in the hunk, and the number of its next added one
    for line in out.decode("utf-8", "surrogateescape").split("\n"):
        if old or new:
            if line.startswith("-"):
                old -= 1
            elif line.startswith("+"):
                added.append((commit, path, number, line[1:]))
                new, number = new - 1, number + 1
        elif line.startswith("@@ "):
            was, now = line.split()[1:3]
            old = int(was.partition(",")[2] or 1)
            number, new = int(now[1:].partition(",")[0]), int(now.partition(",")[2] or 1)
        elif line.startswith("+++ "):
            path = unquoted(line[4:]).partition("/")[2]
        elif line.startswith(":"):
            touched.update(unquoted(name) for name in line.split("\t")[1:])
        elif re.fullmatch(r"[0-9a-f]{40,64}", line):
            commit = line
    return touched, added


def pairs(ctx, repo, base, head, touched):
    """[(status, old path, new path, old blob, new blob)] of the touched files that differ from `base` to `head`, a
    renamed one under both its names."""
    base = base or ctx.tool.git(repo, "hash-object", "-t", "tree", os.devnull).decode().strip()
    words = iter(ctx.tool.git(repo, "diff-tree", "-r", "-z", "-M", "--raw", "--no-abbrev", base, head).split(b"\0"))
    found = []
    for meta in words:
        if not meta.startswith(b":"):
            continue
        _, _, was, now, status = meta.decode().split()
        old = os.fsdecode(next(words))
        new = os.fsdecode(next(words)) if status[0] in "RC" else old
        if old in touched or new in touched:
            found.append((status[0], old, new, was, now))
    return found


def texts(ctx, repo, wanted):
    """{object id: its text} of `wanted`, in one Git process."""
    wanted = list(dict.fromkeys(wanted))
    if not wanted:
        return {}
    answer = ctx.tool.git(repo, "cat-file", "--batch", data="".join(f"{w}\n" for w in wanted).encode())
    found, at = {}, 0
    for item in wanted:
        end = answer.index(b"\n", at)
        header, at = answer[at:end].split(), end + 1
        if header[-1] != b"missing":
            size = int(header[2])
            found[item] = answer[at:at + size].decode("utf-8", "replace")
            at += size + 1
    return found


def new_marks(ctx, repo, changed, elsewhere):
    """{(kind, path): [line numbers]} of the marks the files of `changed` hold at the end and did not before."""
    changed = [row for row in changed if language(row[1]) or language(row[2])]
    merged = {new: [f"{tip}:{new}" for tip in elsewhere if "\n" not in new] for _, _, new, _, _ in changed}
    read = texts(ctx, repo, [blob for status, _, new, was, now in changed
                             for blob in [was] * (status != "A") + [now] * (status != "D") + merged[new]])
    fresh, gone = [], Counter()
    for status, old, new, was, now in changed:
        before = marks(old, read.get(was, ""), anywhere=True) if status != "A" else []
        after = marks(new, read.get(now, "")) if status != "D" else []
        had = Counter((m.kind, m.line) for m in before)
        was_there = Counter((m.kind, m.token) for m in before)
        # What a merge brought from elsewhere was there too, and is none of the work's.
        for name in merged[new]:
            theirs = marks(new, read.get(name, ""), anywhere=True)
            had |= Counter((m.kind, m.line) for m in theirs)
            was_there |= Counter((m.kind, m.token) for m in theirs)
        is_there = Counter((m.kind, m.token) for m in after)
        # A mark that left the file may stand in another file of the work now.
        lost, stays = Counter((m.kind, m.token) for m in before) - is_there, Counter((m.kind, m.line) for m in after)
        for mark in before:
            if stays[mark.kind, mark.line] > 0:
                stays[mark.kind, mark.line] -= 1
            elif lost[mark.kind, mark.token] > 0:
                lost[mark.kind, mark.token] -= 1
                gone[mark.kind, mark.line] += 1
        extra = is_there - was_there
        # Of two marks alike, the one on a line the file did not have is the new one.
        unseen, kept = [], []
        for mark in after:
            known = had[mark.kind, mark.line] > 0
            had[mark.kind, mark.line] -= known
            (kept if known else unseen).append(mark)
        for mark in unseen + kept:
            if extra[mark.kind, mark.token] > 0:
                extra[mark.kind, mark.token] -= 1
                fresh.append((new, mark))
    found = {}
    for path, mark in fresh:
        # A mark that left another file of the work moved here.
        if gone[mark.kind, mark.line] > 0:
            gone[mark.kind, mark.line] -= 1
            continue
        found.setdefault((mark.kind, path), []).append(mark.number)
    return found


def deleted(changed):
    """{("deleted", path): []} of the test files that are gone, one moved under its own name aside."""
    added = {new.rpartition("/")[2] for status, _, new, _, _ in changed if status == "A"}
    return {("deleted", old): [] for status, old, _, _, _ in changed
            if status == "D" and language(old) and is_test(old) and old.rpartition("/")[2] not in added}


def keys(added):
    """{path: [(line number, the provider, commit)]} of the key shapes the added lines hold."""
    found = {}
    for commit, path, number, line in added:
        for name, shape in KEYS:
            if any("EXAMPLE" not in m.group() for m in shape.finditer(line)):
                found.setdefault(path, {})[number, name] = commit
    return found


def redacted(text):
    for _, shape in KEYS:
        text = shape.sub("[key]", text)
    return text


def numbered(numbers):
    numbers = sorted(set(numbers))
    more = f" and {len(numbers) - 10} more" * (len(numbers) > 10)
    return f"line{'s' * (len(numbers) > 1)} {', '.join(map(str, numbers[:10]))}{more}"


def look(ctx, record, repo, base, head, own, everything):
    own, elsewhere = commits(ctx, record, repo, base, head, own, everything)
    touched, added = patches(ctx, repo, own)
    changed = pairs(ctx, repo, base, head, touched)
    found = {**deleted(changed), **new_marks(ctx, repo, changed, elsewhere)}
    told = []
    for path, held in sorted(keys(added).items()):
        at = ", ".join(f"line {number} ({name}, commit {commit[:12]})" for (number, name), commit in sorted(held.items()))
        told.append(f"Key shape: {path}, {at}; {REVOKE}")
    return told + [f"{TITLES[kind]}: {path}" + (f", {numbered(numbers)}" if numbers else "")
                   for title in TITLES for (kind, path), numbers in sorted(found.items()) if kind == title]


def lines(ctx, record, repo, base, head, own=None, everything=True):
    """One line for each file and kind that the work from `base` to `head` lowered the bar in; builds and fixes only."""
    if record.route() not in ("build", "debug"):
        return []
    try:
        found = look(ctx, record, repo, base, head, own, everything)
        return [ctx.vc.shown(redacted(" ".join(line.split()))) for line in found]
    except (OSError, ValueError) as error:
        return [f"flow could not look for a lowered bar: {' '.join(str(error).split())[:200]}"]


def start_commit(record):
    """The commit the record's work began on, or None."""
    start = record.value("Start")
    return record.opened_from(record.work_step()).get("head") if start.startswith("sha256:") else start


def told(record, found):
    """The lines as the command that closes the work prints them."""
    if not found:
        return []
    ask = ["Give these lines to your reviewers."] * (record.branch() != "yes")
    return ["Lowered bar, shown and never refused:", *[f"- {line}" for line in found], *ask]
