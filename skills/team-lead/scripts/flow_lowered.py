"""A lowered bar: what the work brought that makes its own checks easier to pass. It is shown and never refused,
as ADR 0011 says."""
from __future__ import annotations

import difflib
import os
import re
from bisect import bisect_right
from collections import Counter
from typing import NamedTuple

import flow_red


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

# One row for each language; a language that needs more than a row here is left out. A new silencing directive goes
# into SILENCING too, and into NAMED when a word and a colon stand before its name.
LANGUAGES = (
    Language(
        endings=(".py", ".pyi"),
        lexer=rf"(?P<comment>#[^\n]*)|(?P<string>{TRIPLE}|{QUOTED})",
        skips=r"@(?:unittest\.)?(?:skip(?:If|Unless)?|expectedFailure)\b|@(?:pytest\.)?mark\.(?:skip|skipif|xfail)\b"
              r"|pytestmark *= *(?:\[\s*)?(?:pytest\.)?mark\.(?:skip|skipif|xfail)\b"
              r"|(?:return |raise )?(?:self\.skipTest|pytest\.(?:skip|xfail)|(?:unittest\.)?SkipTest)\("
              r"|raise (?:unittest\.)?SkipTest\b"
              r"|(?:skip|xfail)\(\s*\"\""
              r"|(?:\w+ *= *)?pytest\.importorskip\(",
        comments=r"(?<![`'\"])#[ \t]*(?:noqa\b(?::[ \t]*[A-Z]+\d+(?:[, \t]+[A-Z]+\d+)*)?|type:[ \t]*ignore(?:\[[^\]]*\])?"
                 r"|pylint:[ \t]*(?:disable(?:-next)?|skip-file)(?:=[\w, -]+)?|pyright:[ \t]*ignore(?:\[[^\]]*\])?"
                 r"|mypy:[ \t]*ignore-errors|ruff:[ \t]*noqa(?::[ \t]*[\w, ]+)?)"),
    Language(
        endings=(".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"),
        # A quote or a backtick inside a regular expression opens no string.
        lexer=rf"(?P<comment>{SLASHES})|(?P<string>`[^`\\]*(?:\\[\s\S][^`\\]*)*`?|{QUOTED}"
              r"|(?:(?<=[=(,:;!&|?\[{])|(?<=return)|(?<==>))[ \t]*/(?![/*\s])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/)",
        # One stretch from the first `(` to a later `)` holds every call between: a choice per call doubles the time.
        skips=r"(?:await )?(?:it|test|describe|context|suite|specify|bench)(?:\.\w+)*?"
              r"(?:\.\w+\([^\n]*?\)(?:\.\w+)*?)??\.(?:skip|only|skipIf|runIf|fixme|failing)\b(?=\s*[.(<\"])"
              r"|x(?:it|test|describe|context|specify)(?:\.each\b|(?=\s*\())"
              r"|f(?:it|test|describe|context|specify)(?:\.each\b|(?=\s*\(\s*\"\"))|(?:this|t|ctx|context)\.skip\(",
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
        skips=r"#\[ignore\b[^\]]*\]|#\[cfg_attr\((?=[^\]]*\])[^\]]*\bignore\b[^\]]*\]",
        code=r"#!?\[(?:allow|expect)\([^\]]*\)\]"),
    Language(
        endings=(".java", ".kt", ".kts"),
        lexer=rf"(?P<comment>{SLASHES})|(?P<string>\"\"\"[\s\S]*?(?:\"\"\"|\Z)|{QUOTED})",
        skips=r"@(?:Disabled\w*|Ignore)\b|@Test\s*\([^)]*\benabled\s*=\s*false"
              r"|(?:(?:Assumptions|Assume)\.)?assume(?:True|False|That)\s*\(",
        comments=r"^(?://+|/\*+)\s*(?:noinspection\b.*|ktlint-disable\b[^*\n]*|CHECKSTYLE:OFF)",
        code=r"@(?:\w+:)?Suppress(?:Warnings|Lint)?\s*\([^)]*\)"),
    Language(
        endings=(".rb", ".rake"),
        # `<<~` and `<<-` open a heredoc; a bare `<<WORD` may be a shift or an append, so only capitals with nothing called.
        lexer=r"(?P<comment>(?m:^=begin\b[\s\S]*?(?:^=end\b|\Z))|#[^\n]*)|(?P<string>"
              r"(?m:<<(?P<dash>[~-])?(?P<quote>[\"']?)(?P<end>(?(dash)[A-Za-z_]\w*|[A-Z_][A-Z0-9_]*))(?P=quote)"
              rf"(?(dash)|(?![\w.:(]))[\s\S]*?^[ \t]*(?P=end)\b)|{QUOTED})",
        skips=r"[xf](?:it|describe|context|specify|scenario|feature)\b(?=[ (]\"\"| +[A-Z]|[ \t]*(?:\{|do\b))"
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
    return bool(TEST_FOLDERS.intersection(folders) or flow_red.TEST_NAME.fullmatch(name))


def lexed(row, text):
    """(the text with every string emptied and every comment blanked, as long as before; [(number, comment)])."""
    code, comments, at, number = [], [], 0, 1
    for found in re.finditer(row.lexer, text):
        before, part = text[at:found.start()], found.group()
        number += before.count("\n")
        blank = re.sub(r"[^\n]", " ", part)
        if found.lastgroup == "comment":
            comments.append((number, part))
        elif len(part) > 1 and "\n" not in part[:2]:
            blank = '""' + blank[2:]
        code.append(before + blank)
        number += part.count("\n")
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
    ends = [at for at, char in enumerate(code) if char == "\n"]

    def mark(kind, start, end, source):
        number = bisect_right(ends, start - 1) + 1
        token = " ".join(source[start:end].split()).replace("[ ", "[")  # A list split over lines is the same list.
        return Mark(kind, token, number, lines[number - 1].strip())

    if row.skips and (anywhere or is_test(path) or path.endswith(".rs")):
        # A new reason on an old skip is the same mark, so its token comes from the code, where strings are empty.
        found += [mark("skip", *m.span(1), code) for m in re.finditer(rf"(?m)^[ \t]*((?:{row.skips}))", code)]
    if row.code:
        # What an annotation silences stands in its strings, so its token comes from the text.
        held = [mark("silenced", *m.span(), text) for m in re.finditer(rf"(?m){row.code}", code)]
        found += [m._replace(token=" ".join([said(m.token)[0], *sorted(said(m.token)[1])])) for m in held]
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


def commits(ctx, record, repo, base, head, own, squashed):
    """(the work's own commits, the tips of what was merged in from elsewhere).

    Its own are `own` when the caller has them, else those on the first parent from `base` to `head`, no merges, and
    those of accepted returns; `squashed` counts an accepted one that `head` no longer reaches, as after a squash.
    """
    rows = ctx.tool.git(repo, "rev-list", "--parents", head, *([f"^{base}"] if base else [])).decode().split("\n")
    parents = {row.split()[0]: row.split()[1:] for row in rows if row}
    if own is None:
        own, at = [], head
        while at in parents:
            own += [at] * (len(parents[at]) < 2)
            at = next(iter(parents[at]), None)
        accepted = [c for e in record.logged("accept") for c in e.get("commits", [])]
        beyond = [c for c in accepted if c not in parents] if squashed else []
        if beyond:  # An accepted commit that `head` reaches from before `base` is not of this range.
            asked = "".join(f"{c}\n" for c in [*beyond, f"^{head}"]).encode()
            loose = ctx.tool.git(repo, "rev-list", "--ignore-missing", "--stdin", data=asked).decode().split()
            beyond = [c for c in beyond if c in set(loose)]
        own = list(dict.fromkeys(own + [c for c in accepted if c in parents] + beyond))
    mine = set(own)
    merged = [(row[0], tip) for row in parents.values() for tip in row[1:] if tip in parents]
    tips = {tip for first, tip in merged if not (reached(parents, tip) - reached(parents, first)) & mine}
    # A later merge of the same line of work holds what that line took out again.
    return own, sorted(tip for tip in tips if not any(tip in reached(parents, other) for other in tips - {tip}))


def unquoted(name):
    """A path as a patch names it, which Git quotes where it holds a quote, a backslash or a control character."""
    name = name.rstrip("\t")
    if not name.startswith('"'):
        return name
    plain = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v"}
    return re.sub(r"\\([0-7]{3}|.)", lambda m: chr(int(m[1], 8)) if len(m[1]) == 3 else plain.get(m[1], m[1]),
                  name[1:-1])


def patches(ctx, repo, own):
    """(the paths the commits `own` touched, those they deleted, [(commit, path, line number, line)] they added), in
    one Git process for any number of them."""
    touched, removed, moved, added = set(), set(), {}, []
    if not own:
        return touched, removed, added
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
            meta, *names = line.split("\t")
            names = [unquoted(name) for name in names]
            touched.update(names)
            status = meta.split()[-1][0]
            removed.update(names[:1] if status == "D" else [])
            moved.update([names] if status == "R" else [])
        elif re.fullmatch(r"[0-9a-f]{40,64}", line):
            commit = line
    for first in moved:  # What was renamed and then deleted is gone under its first name too.
        at, seen = first, set()
        while at in moved and at not in seen:
            seen.add(at)
            at = moved[at]
        removed.update([first] if at in removed else [])
    return touched, removed, added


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
    """{what was asked: its text} of the files among `wanted`, in one Git process."""
    wanted = list(dict.fromkeys(wanted))
    if not wanted:
        return {}
    answer = ctx.tool.git(repo, "cat-file", "--batch", data="".join(f"{w}\n" for w in wanted).encode("utf-8", "surrogateescape"))
    found, at = {}, 0
    for item in wanted:
        end = answer.index(b"\n", at)
        header, at = answer[at:end].split(), end + 1
        if header[-1].isdigit():
            size = int(header[-1])
            if header[1] == b"blob":
                found[item] = answer[at:at + size].decode("utf-8", "replace")
            at += size + 1
    return found


# The name of a silencing directive or annotation; what follows it names its rules.
NAMED = re.compile(r"\W*(?:(?:type|pylint|pyright|mypy|ruff|rubocop|lint|standard)\s*:\s*)?[\w-]+")


# Where a silencing of a line stands, so that what is left of the line is the code it stands on.
SILENCING = re.compile(r"(?:#|//|/\*)\s*(?:noqa|type:|pylint:|pyright:|mypy:|ruff:|eslint|@ts-|biome|tslint|nolint|#nosec|lint:"
                       r"|noinspection|ktlint|CHECKSTYLE|rubocop|standard:|steep).*|#!?\[(?:allow|expect)\b[^\]]*\]?"
                       r"|@(?:\w+:)?Suppress\w*(?:\s*\([^)]*\)?)?")


def said(token):
    """(the name of a silencing, its rules): what it says, however it is laid out."""
    # The quoted words of a Rust reason are no rules. Only they go: a comment may say `reason =` before a lint.
    token = re.sub(r'\breason\s*=\s*"[^"\\]*(?:\\.[^"\\]*)*"', "", token)
    name = NAMED.match(token)
    return name.group(), set(re.findall(r"[\w/-]+", token[name.end():]))


def narrowed(new, old):
    """Whether the silencing `new` names only rules that `old` silenced already."""
    (now, rules), (was, had) = said(new), said(old)
    return now == was and bool(rules) and (not had or rules <= had)


def compared(before, after, theirs, texts_of):
    """(the marks of `after` that the file did not hold, those of `before` that left it); `theirs` are the marks of
    what a merge brought from elsewhere, which were there too, and `texts_of` gives the file then and now."""
    had = Counter((m.kind, m.line) for m in before)
    was_there = Counter((m.kind, m.token) for m in before)
    began, held = +had, +was_there
    for marked in theirs:  # Added up: what each merged side brought beyond the start is there beside the others'.
        had += Counter((m.kind, m.line) for m in marked) - began
        was_there += Counter((m.kind, m.token) for m in marked) - held
    is_there = Counter((m.kind, m.token) for m in after)
    extra, lost = is_there - was_there, Counter((m.kind, m.token) for m in before) - is_there
    replaced = []  # A narrower silencing is excused only by the one it replaced, on the same code.
    for mark in after:
        if mark.kind == "silenced" and extra[mark.kind, mark.token]:
            rest = SILENCING.sub("", mark.line).strip()
            old = next((o for o in before if o.kind == mark.kind and lost[o.kind, o.token]
                        and narrowed(mark.token, o.token) and SILENCING.sub("", o.line).strip() == rest), None)
            if old:
                extra[mark.kind, mark.token] -= 1
                lost[old.kind, old.token] -= 1
                replaced.append(mark)
    left, stays = Counter(), Counter((m.kind, m.line) for m in after)
    for mark in before:
        if stays[mark.kind, mark.line] > 0:
            stays[mark.kind, mark.line] -= 1
        elif lost[mark.kind, mark.token] > 0:
            lost[mark.kind, mark.token] -= 1
            left[mark.kind, mark.line] += 1
    # Of two marks alike, the one on a line the work wrote is the new one.
    wrote = set()
    if any(extra[m.kind, m.token] and had[m.kind, m.line] for m in after):
        then, now = (text.split("\n") for text in texts_of())
        changes = difflib.SequenceMatcher(None, then, now, autojunk=len(now) > 1000).get_opcodes()
        wrote = {n + 1 for tag, _, _, i, j in changes if tag != "equal" for n in range(i, j)}
    unseen, kept = [], []
    for mark in sorted((m for m in after if m not in replaced), key=lambda m: m.number in wrote):
        known = had[mark.kind, mark.line] > 0
        had[mark.kind, mark.line] -= known
        (kept if known else unseen).append(mark)
    fresh = []
    for mark in unseen + kept:
        if extra[mark.kind, mark.token] > 0:
            extra[mark.kind, mark.token] -= 1
            fresh.append(mark)
    return fresh, left


def new_marks(ctx, repo, changed, elsewhere):
    """{(kind, path): [line numbers]} of the marks the files of `changed` hold at the end and did not before."""
    changed = [row for row in changed if language(row[1]) or language(row[2])]
    merged = {new: [f"{tip}:{name}" for tip in elsewhere for name in dict.fromkeys((old, new)) if "\n" not in name]
              for _, old, new, _, _ in changed}
    read = texts(ctx, repo, [blob for status, _, new, was, now in changed
                             for blob in [was] * (status != "A") + [now] * (status != "D") + merged[new]])
    fresh, gone = [], Counter()
    for status, old, new, was, now in changed:
        before = marks(old, read.get(was, ""), anywhere=True) if status != "A" else []
        after = marks(new, read.get(now, "")) if status != "D" else []
        theirs = [marks(new, read.get(name, ""), anywhere=True) for name in merged[new]]
        found, left = compared(before, after, theirs, lambda: (read.get(was, ""), read.get(now, "")))
        fresh += [(new, mark) for mark in found]
        gone += left
    held = {}
    for path, mark in fresh:
        # A mark that left another file of the work moved here.
        if gone[mark.kind, mark.line] > 0:
            gone[mark.kind, mark.line] -= 1
            continue
        held.setdefault((mark.kind, path), []).append(mark.number)
    return held


def deleted(changed, removed):
    """{("deleted", path): []} of the test files the work took away, one moved under its own name aside."""
    added = {new.rpartition("/")[2] for status, _, new, _, _ in changed if status == "A"}
    return {("deleted", old): [] for status, old, _, _, _ in changed
            if status == "D" and old in removed and language(old) and is_test(old)
            and old.rpartition("/")[2] not in added}


def keys(added):
    """{path: {(line number, the provider, commit)}} of the key shapes the added lines hold; the same key again on the
    same line is told once, another one there is another key to revoke."""
    found = {}
    for commit, path, number, line in added:
        for name, shape in KEYS:
            for m in shape.finditer(line):
                if "EXAMPLE" not in m.group():
                    # A private key's first line is the same for every key, so each commit that adds one counts.
                    value = commit if name == "private key block" else m.group()
                    found.setdefault(path, {})[number, name, value] = commit
    return {path: {(number, name, commit) for (number, name, _), commit in held.items()} for path, held in found.items()}


def redacted(text):
    for _, shape in KEYS:
        text = shape.sub("[key]", text)
    return text


def numbered(numbers):
    numbers = sorted(set(numbers))
    more = f" and {len(numbers) - 10} more" * (len(numbers) > 10)
    return f"line{'s' * (len(numbers) > 1)} {', '.join(map(str, numbers[:10]))}{more}"


def look(ctx, record, repo, base, head, own, squashed):
    own, elsewhere = commits(ctx, record, repo, base, head, own, squashed)
    touched, removed, added = patches(ctx, repo, own)
    changed = pairs(ctx, repo, base, head, touched)
    found = {**deleted(changed, removed), **new_marks(ctx, repo, changed, elsewhere)}
    told = []
    for path, held in sorted(keys(added).items()):
        at = ", ".join(f"line {number} ({name}, commit {commit[:12]})" for number, name, commit in sorted(held))
        told.append(f"Key shape: {path}, {at}; {REVOKE}")
    return told + [f"{TITLES[kind]}: {path}" + (f", {numbered(numbers)}" if numbers else "")
                   for title in TITLES for (kind, path), numbers in sorted(found.items()) if kind == title]


def lines(ctx, record, repo, base, head, own=None, squashed=True):
    """One line for each file and kind that the work from `base` to `head` lowered the bar in; builds and fixes only."""
    if record.route() not in ("build", "debug"):
        return []
    try:
        found = look(ctx, record, repo, base, head, own, squashed)
        return [ctx.vc.shown(redacted(line)) for line in found]
    except Exception as error:  # It only warns (ADR 0011), so no fault of its own may stop the command that asked.
        return [f"flow could not look for a lowered bar: {redacted(' '.join(str(error).split()))[:200]}"]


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
