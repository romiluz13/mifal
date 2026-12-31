"""The record `flow` reads and writes: the same Markdown the gates read, edited in place, never rewritten whole.

`## Workflow` holds the `Key: value` lines, `## Phase checklist` the boxes, `## Flow log` one JSON line per
event: when a step opened and the evidence that closed it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path

LOG = "Flow log"
CHECKLIST = "Phase checklist"
REQUIRED_AT_START = ("engineering-workflow", "ask-matt")
# NAMES stays a placeholder: a printed command must never claim a read.
START_EXAMPLE = 'start build --goal GOAL --done "CLAIM: CHECK" --read NAMES'


def start_example(route="build", flags=""):
    return START_EXAMPLE.replace("build", route, 1).replace(" --read", f"{flags} --read")


# Steps that publish to the issue tracker, and the file its setup writes.
TRACKER_STEPS = ("to-spec", "to-tickets", "outcome", "map", "tickets", "record")
TRACKER = "docs/agents/issue-tracker.md"
GRILLING_SKILLS = {"grill-with-docs", "grill-me", "grilling", "domain-modeling"}
# The one body an agent reads by name that is no SKILL.md.
UX = "ux-acceptance"
# What a record owes from its start when the line says 'applies:', and the DDD body the gate asks for in each step's phase.
APPLIES_AT_START = {"UX": (UX,), "DDD": ("ddd", "ddd-scope")}
# What the record says of each when `start` was told nothing: no agent's words, so the report does not repeat them.
UNSAID = {"DDD": "n/a: not selected at start", "UX": "n/a: no user-facing change stated at start"}
STEP_DDD = {"to-spec": "ddd-ground", "to-tickets": "ddd-ground", "implement": "ddd-ground", "review": "ddd-verify",
            "retro": "ddd-verify"}


# A word flow prints where the caller's own words belong; typed as printed it is not evidence.
PLACEHOLDERS = {"WHY", "WHAT", "ISSUE", "STATE", "TYPE", "YES-OR-NO", "FILE", "PATH", "WORDS", "WHERE", "SCOPE",
                "URL", "COMMIT", "VERDICT", "CLAIM", "EVIDENCE", "CHECK", "GOAL", "NAME", "WHO", "WHERE THE WORK IS"}


def filled(text):
    """Whether `text` is the caller's own: not blank and not a printed placeholder."""
    return bool(text and text.strip()) and text.strip() not in PLACEHOLDERS


CUT_NOTE = "cut by the human"
# What closes scope where the goal and the claims are the scope.
GOAL_EVIDENCE = {"kind": "start", "covers": "goal and done means"}


def rows(lines, noun):
    """The '- ID | a | b | c' rows of one section, what its last 'none:' line examined ('' without one), and what
    keeps the section from being either rows or one 'none:' line, '' when nothing does."""
    found, examined, faults = [], "", []
    for line in lines:
        parts = [p.strip() for p in line[2:].split("|")]
        row = line.startswith("- ") and len(parts) == 4 and all(parts) and " " not in parts[0]
        none = line.casefold().startswith("none:") and filled(line[5:])
        words = parts if row else [line[5:].strip()] if none else []
        printed = next((w for w in words if re.fullmatch(r"<[^<>]+>", w)), "")
        if not words:
            faults.append(f"holds the unjudged line '{line[:40]}'")
        elif printed:
            faults.append(f"holds '{printed}', which stands for your own words")
        elif none and examined:
            faults.append("holds two 'none:' lines")
        if row:
            found.append(parts)
        elif none:
            examined = words[0]
    if bool(found) == bool(examined):
        faults.append(f"holds both a {noun} and a 'none:' line" if found else
                      f"holds neither a {noun} nor a 'none:' line")
    return found, examined, faults[0] if faults else ""


class Refused(Exception):
    def __init__(self, lines):
        super().__init__("\n".join(lines))
        self.lines = lines


class Rules:
    """Collects the faults of one command; `rid` names the rule, so each can be tested alone."""

    def __init__(self):
        self.lines = []

    def check(self, rid, ok, fault, fix):
        if not ok:
            self.lines.append(f"refused: {fault} | fix: {fix}")
        return ok

    def stop(self):
        if self.lines:
            raise Refused(self.lines)


def now():
    return datetime.now(timezone.utc)


def stamp(when):
    return f"{when:%Y-%m-%dT%H:%M:%SZ}"


def log_stamp(when):
    return f"{when:%Y-%m-%dT%H:%M:%S.%fZ}"


def log_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest_or_none(path):
    """The digest of a regular file this user can read."""
    try:
        return sha256_file(path) if path.is_file() else None
    except OSError:
        return None


def tilde(path):
    home = str(Path.home())
    text = str(path)
    return "~" + text[len(home):] if text.startswith(home + os.sep) else text


# How a path inside the record's own folder is written, so a renamed project keeps its evidence.
HERE = "././"
# The step whose evidence is the committed code, on the routes that make some.
WORK_STEPS = {"build": "implement", "debug": "diagnose"}
# The folders flow and a team lead keep records in; what lies beside one is its project.
RECORD_FOLDERS = (".mifal", ".team")


def _swap(text, folder, stored):
    """`text` with the record's folder written as HERE (`stored`), or the reverse; log lines hold JSON strings."""
    folder = Path(folder)
    # A finished record lies one folder deeper, in done/.
    roots = [folder, folder.parent] if folder.name == "done" else [folder]
    if roots[-1].name in RECORD_FOLDERS:
        roots.append(roots[-1].parent)
    pairs = [(str(root) + os.sep, HERE + "../" * n) for n, root in enumerate(roots)]
    if not stored:
        pairs.reverse()
    lines = []
    for line in text.split("\n"):
        for full, short in pairs:
            if line.startswith("- {"):
                full = json.dumps(full)[1:-1]
            line = line.replace(full, short) if stored else line.replace(short, full)
        lines.append(line)
    return "\n".join(lines)


def expanded(text, path):
    # A caller may name the record relatively, and the stored form is relative to the record's full folder.
    return _swap(text, Path(os.path.abspath(path)).parent, False)


def clip(text, size):
    data = text.encode("utf-8")
    return text if len(data) <= size else data[:size - 3].decode("utf-8", "ignore") + "..."


def placeless(value, path, folder):
    """`value` as JSON with no trace of where the record lies: `path` is the record's, `folder` the one `value` names."""
    folder = folder.parent if folder.name == "done" else folder
    text = "- " + json.dumps(value, sort_keys=True)
    return _swap(text.replace(json.dumps(f"/done/{path.stem}/")[1:-1], "/"), folder, True)


def keep(record, target, stem):
    """Flow's own copy of `target` beside the record, so that later edits of the file change no closed step."""
    kept, n = record.path.parent / f"{stem}-1{target.suffix}", 1
    while kept.exists() and kept.read_bytes() != target.read_bytes():
        n += 1
        kept = record.path.parent / f"{stem}-{n}{target.suffix}"
    kept.touch(0o600)
    kept.chmod(0o600)  # one an earlier version left open
    kept.write_bytes(target.read_bytes())
    return kept


# Where a folder lies: one command asks it many times, from more than one Context, and Git is a process each time.
LOCATION = {("rev-parse", "--show-toplevel"), ("rev-parse", "--git-common-dir"), ("rev-parse", "--git-dir")}
# It ends with the process, which is one command.
_answers = {}


def _folder_stamp(folder):
    """The folder, the nearest `.git` at or above it and, where that is a file, the Git folder it names, as they are
    now. None: keep no answer about the folder."""
    try:
        here = os.stat(folder)
        for above in (Path(folder), *Path(folder).parents):
            try:
                found = os.stat(above / ".git")
            except (FileNotFoundError, NotADirectoryError):
                continue
            stamp = here.st_dev, here.st_ino, above, found.st_ino, found.st_mtime_ns, found.st_size
            if stat.S_ISREG(found.st_mode):
                # A linked worktree: its Git folder can go, or be moved, while this file stays.
                named = os.fsdecode((above / ".git").read_bytes()).partition("gitdir:")[2].strip()
                there = os.stat(above / named)
                stamp += there.st_ino, there.st_mtime_ns
            return stamp
    except OSError:
        pass
    return None


def _asked_once(ask):
    """`ask` (the snapshot tool's `git`) with each LOCATION question asked once per folder while that folder stays."""
    def git(repo, *args, data=None):
        if data is not None or args not in LOCATION:
            return ask(repo, *args, data=data)
        folder = os.path.realpath(repo)
        # Read before asking, so that a change while Git answers is asked about again.
        stamp = _folder_stamp(folder)
        kept = _answers.get((folder, args))
        if stamp and kept and kept[0] == stamp:
            return kept[1]
        answer = ask(repo, *args)  # A failed answer raises, so it is never kept.
        if stamp:
            _answers[folder, args] = stamp, answer
        return answer

    return git


# What a record nobody checked can raise: another program, or a person, may have written it.
UNREADABLE = (Refused, OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RecursionError)


class Context:
    def __init__(self, vc, prog, named, cwd):
        self.vc, self.prog, self.cwd = vc, prog, Path(cwd).resolve()
        self.named = Path(named).expanduser() if named else None
        self._tool = self._table = None

    @property
    def tool(self):
        if self._tool is None:
            self._tool = self.vc.run_snapshot_tool()
            # The tool's own functions, `snapshot` among them, ask through this name too.
            self._tool.git = _asked_once(self._tool.git)
        return self._tool

    def worktree(self, folder=None):
        """The root of the worktree holding `folder` or the caller, or None outside Git."""
        try:
            found = self.tool.git(folder or self.cwd, "rev-parse", "--show-toplevel")
        except (OSError, ValueError):
            return None
        return Path(os.fsdecode(found).strip()).resolve()

    def commit(self, repo, name):
        """The full id of the commit `name` in `repo`, or None."""
        try:
            return self.tool.git(repo, "rev-parse", "--verify", "--end-of-options",
                                 f"{name}^{{commit}}").decode().strip() if name else None
        except (OSError, ValueError):
            return None

    def holds(self, repo, commit):
        try:
            self.tool.git(repo, "cat-file", "-e", f"{commit}^{{commit}}")
        except (OSError, ValueError):
            return False
        return True

    def tree(self, repo, commit):
        """The content of `commit`, or None."""
        try:
            return self.tool.git(repo, "rev-parse", "--verify", "--end-of-options", f"{commit}^{{tree}}").decode().strip()
        except (OSError, ValueError):
            return None

    def ancestor(self, repo, commit, of):
        try:
            return self.tool.git(repo, "rev-list", "--count", f"{of}..{commit}").decode().strip() == "0"
        except (OSError, ValueError):
            return False

    def head(self, repo=None):
        try:
            return self.tool.git(repo or self.cwd, "rev-parse", "--verify", "HEAD").decode().strip()
        except (OSError, ValueError):
            return None

    def typed(self, path):
        """`path` as an agent standing in `cwd` types it."""
        short = self.cwd == self.worktree() and self.cwd in path.parents
        return shlex.quote(str(path.relative_to(self.cwd) if short else path))

    def common_dir(self, repo):
        """The Git folder a repository and its worktrees share, or None."""
        try:
            found = os.fsdecode(self.tool.git(repo, "rev-parse", "--git-common-dir")).strip()
        except (OSError, ValueError):
            return None
        return str((Path(repo) / found).resolve())

    def untracked(self, repo, staged=False):
        """{name: digest} of the files Git neither tracks nor ignores; `staged` adds the files in the index."""
        listed = self.tool.git(repo, "ls-files", *["--cached"] * staged, "--others", "--exclude-standard",
                               "--full-name", "-z", ":/")
        names = [os.fsdecode(n) for n in listed.split(b"\0") if n]
        return {n: digest_or_none(repo / n) for n in names}

    def tracker(self):
        """The file that says how the repository's issue tracker works, in the caller's checkout or the record's."""
        path = self.path()
        roots = (self.worktree() or self.cwd, path and path.parent.is_dir() and self.worktree(path.parent))
        return next((root / TRACKER for root in roots if root and (root / TRACKER).is_file()), None)

    def tracker_missing(self):
        return self.tracker() is None

    def tracker_is_local(self):
        """Whether the tracker file's title names local files; a wrong guess only asks for one address more."""
        found = self.tracker()
        return found is None or bool(re.search(r"(?mi)^#[ \t].*\blocal\b", self.vc.regular_text(found)))

    def tracker_fix(self):
        return (f"run setup-matt-pocock-skills until {TRACKER} is there (with the human away, its local Markdown "
                f"tracker); its body: {self.command('load setup-matt-pocock-skills')}")

    def default_record(self):
        root = self.worktree()
        return root / ".mifal" / "flow.md" if root else None

    def path(self):
        if self.named:
            return (self.cwd / self.named).resolve()
        return self.default_record()

    def record(self):
        path = self.path()
        if path is None:
            raise Refused(["refused: this folder is not in a Git worktree, so the record has no default place"
                           f" | fix: {self.prog} --record PATH"])
        if not path.is_file():
            return None
        return Record(self, path, expanded(path.read_text(encoding="utf-8"), path))

    def open_record(self):
        record = self.record()
        if record is None or not record.is_flow():
            raise Refused([f"refused: there is no open flow record at {tilde(self.path())}"
                           f" | fix: {self.command(START_EXAMPLE)}"])
        if record.closed():
            raise Refused([f"refused: the record at {tilde(self.path())} is closed ({record.closed()})"
                           f" | fix: {self.prog} {START_EXAMPLE} --record NEW-PATH"])
        return record

    def command(self, rest=""):
        """The exact command to type, in the form flow was called with, naming the record only when it must."""
        words = [self.prog]
        if rest:
            words.append(rest)
        if self.named:
            words.append("--record " + shlex.quote(str(self.path())))
        return " ".join(words)

    def validator_command(self, rest):
        script = Path(self.vc.__file__).resolve()
        pooled = Path.home() / ".agents" / "skills" / "team-lead" / "scripts" / script.name
        if pooled.is_file() and pooled.samefile(script):
            return f"python3 {tilde(pooled)} {rest}"
        return f"python3 {shlex.quote(str(script))} {rest}"

    def skill_path(self, name):
        pool = Path.home() / ".agents" / "skills"
        return pool / "team-lead" / "references" / f"{UX}.md" if name == UX else pool / name / "SKILL.md"

    def table(self):
        if self._table is not None:
            return self._table
        map_path = Path.home() / ".agents" / "skills"
        map_path = map_path.joinpath(*self.vc.WORKFLOW_MAP)
        table, errors = self.vc.read_steps(self.vc.workflow_text(self.vc.regular_text(map_path)))
        if errors:
            raise Refused([f"refused: the workflow map {errors[0]} | fix: mifal doctor"])
        self._table = table
        return table


class Record:
    def __init__(self, ctx, path, text):
        self.ctx, self.path, self.text = ctx, path, text

    def runs(self, number=None):
        """The folder of this record's run records, or of ticket brief `number`'s: beside the record, or, where Git
        would see them there, `runs/` with an ignore rule of its own, because `run` refuses an output Git sees."""
        folder = self.path.resolve().parent
        beside = folder / "tasks" / number if number else folder
        root = self.ctx.worktree(folder)
        if root is None:
            return beside
        ignored = self.ctx.vc.run_ignore_checker(self.ctx.tool, root)

        def unseen(place):
            return all(ignored(str(place / f"NAME.json{kind}")) for kind in ("", ".stdout", ".stderr"))
        if unseen(beside):
            return beside
        made = folder / "runs"
        if not unseen(made) and not self.ctx.tool.names(root, "ls-files", "-z", "--", str(made)):
            made.mkdir(exist_ok=True)
            with (made / ".gitignore").open("a", encoding="utf-8") as rule:
                rule.write("\n*\n" if rule.tell() else "*\n")
        if number and unseen(made):
            (made / number).mkdir(exist_ok=True)
        return made / number if number else made

    # ------------------------------------------------------------ sections

    def _span(self, heading):
        """(start, end) line indexes of the body of `## heading`, or None."""
        rows, _, _ = self.ctx.vc.scan_markdown(self.text)
        heads = [i for i, row in enumerate(rows) if not row.fenced and re.match(r"^##\s", row.line)]
        for n, i in enumerate(heads):
            if rows[i].line[2:].strip().lower() == heading.lower():
                return i + 1, heads[n + 1] if n + 1 < len(heads) else len(rows)
        return None

    def section(self, heading):
        span = self._span(heading)
        return [] if not span else self.text.splitlines()[span[0]:span[1]]

    def _replace_section(self, heading, body):
        lines = self.text.splitlines()
        span = self._span(heading)
        if span is None:
            lines += ["", f"## {heading}", *body]
        else:
            tail = lines[span[1]:]
            lines[span[0]:span[1]] = [*body, ""] if tail else body
        self.text = "\n".join(lines).rstrip("\n") + "\n"

    def _trimmed(self, heading):
        body = self.section(heading)
        while body and not body[-1].strip():
            body.pop()
        return body

    # ------------------------------------------------------------ workflow lines

    def values(self, key):
        found = []
        for line in self.section("Workflow"):
            m = re.match(rf"^\s*(?:- )?{re.escape(key)}:\s*(.*)$", line, re.I)
            if m:
                found.append(m.group(1).strip())
        return found

    def value(self, key):
        found = self.values(key)
        return found[0] if found else ""

    def set(self, key, value):
        body = self._trimmed("Workflow")
        for i, line in enumerate(body):
            if re.match(rf"^\s*(?:- )?{re.escape(key)}:", line, re.I):
                body[i] = f"{key}: {value}"
                break
        else:
            body.append(f"{key}: {value}")
        self._replace_section("Workflow", body)

    def unset(self, key):
        """Take out every `key:` line; returns them."""
        body = self._trimmed("Workflow")
        gone = [line for line in body if re.match(rf"^\s*(?:- )?{re.escape(key)}:", line, re.I)]
        self._replace_section("Workflow", [line for line in body if line not in gone])
        return gone

    def add(self, key, value):
        self._replace_section("Workflow", self._trimmed("Workflow") + [f"{key}: {value}"])

    # ------------------------------------------------------------ log and checklist

    def events(self):
        found = []
        for line in self.section(LOG):
            if line.startswith("- "):
                try:
                    found.append(json.loads(line[2:]))
                except ValueError:
                    raise Refused([f"refused: a '## {LOG}' line is not the JSON flow wrote | fix: restore {tilde(self.path)}"])
        return found

    def log(self, **event):
        self._replace_section(LOG, self._trimmed(LOG) + ["- " + json.dumps(event, ensure_ascii=True)])

    def closed(self):
        """'finished' or 'stopped', or None while the record is open."""
        return next((e["how"] for e in self.events() if e.get("event") == "closed"), None)

    def logged(self, event):
        return [e for e in self.events() if e.get("event") == event]

    def builder(self):
        """Who builds a multi-session build, as the branch in force says."""
        return next((e["builder"] for e in reversed(self.logged("branch")) if e.get("builder")), "implement")

    def rulings(self):
        """{finding id: its latest ruling}."""
        return {e["id"]: e for e in self.logged("ruling")}

    def at_start(self):
        return next((e for e in self.events() if e.get("event") == "start"), {})

    def first_read(self, name):
        times = [log_time(e["at"]) for e in self.events() if e.get("event") == "read" and e.get("name") == name]
        return min(times, default=None)

    def evidence(self):
        """{step: the evidence that holds it closed}; a reopened step holds none."""
        found = {}
        for e in self.events():
            if e.get("event") == "evidence":
                found[e["step"]] = e
            elif e.get("event") == "reopened":
                found.pop(e["step"], None)
        return found

    def work(self):
        """The entry that says where the code under judgement is: the build's or the fix's evidence, or what flow
        looked at when a review route began or the human cut the step that makes the code. None when there is none."""
        step = self.work_step()
        entry = self.evidence().get(step)
        if entry:
            return entry if entry.get("trees") else None
        if self.route() == "review" or (step and self.is_cut(step)):
            return next(iter(reversed(self.logged("work"))), None)
        return None

    def work_step(self):
        return WORK_STEPS.get(self.route())

    def is_cut(self, step):
        return self.ctx.vc.step_key(step) in self.cuts()

    def past_review(self, step):
        """Whether `step` comes after the route's review, the report included."""
        names = [row.step for row in self.steps()] + ["report"]
        return "review" in names and step in names and names.index(step) > names.index("review")

    def used_runs(self):
        """Every run record any step was ever closed on, or a ticket accepted on."""
        return {d for e in self.logged("evidence") + self.logged("accept") for d in e.get("runs", [])}

    def first_opened(self, step):
        times = [log_time(e["at"]) for e in self.events() if e.get("event") == "opened" and e.get("step") == step]
        return times[0] if times else None

    def reopen(self, step, history=False):
        """Take the close of `step` back; with `history`, nothing it was closed on counts again."""
        self.log(event="reopened", step=step, at=log_stamp(now()), **({"history": True} if history else {}))
        body = self._trimmed(CHECKLIST)
        key = self.ctx.vc.step_key(step)
        body = [re.sub(r"\[[xX]\]", "[ ]", line) if self.ctx.vc.step_key(line.partition("]")[2]) == key else line
                for line in body]
        self._replace_section(CHECKLIST, body)
        self.settle(now())

    def opened_from(self, step):
        """What flow saw of the repository when `step` opened."""
        return next((e for e in reversed(self.events()) if e.get("event") == "opened" and e.get("step") == step), {})

    def opened(self, step):
        times = [log_time(e["at"]) for e in self.events() if e.get("event") == "opened" and e.get("step") == step]
        return times[-1] if times else None

    def checklist(self):
        return [(m.group(1) != " ", m.group(2).strip()) for m in
                (re.match(r"^\s*- \[([ xX])\]\s+(.+)$", line) for line in self.section(CHECKLIST)) if m]

    def set_checklist(self, names, done):
        self._replace_section(CHECKLIST, [
            f"- [ ] {n[0].upper() + n[1:]}: {CUT_NOTE}" if n != "report" and n not in done and self.is_cut(n)
            else f"- [{'x' if n.lower() in done else ' '}] {n[0].upper() + n[1:]}" for n in names])

    def tick_cuts(self):
        """Tick each cut step the record is past; one still ahead would read as a later step done first."""
        if not self.values("Cut"):
            return
        names, now_ = [row.step for row in self.steps()], self.current()[0]
        if now_ == "branch":
            now_ = next(n for n in names if n not in ("scope", "grilling"))
        ahead = {self.ctx.vc.step_key(n) for n in (names[names.index(now_):] if now_ in names else [])}
        body = [line.replace("- [ ]", "- [x]", 1) if line.endswith(f": {CUT_NOTE}")
                and self.ctx.vc.step_key(line[6:-len(CUT_NOTE) - 2]) not in ahead else line
                for line in self._trimmed(CHECKLIST)]
        self._replace_section(CHECKLIST, body)

    def tick(self, step):
        body = self._trimmed(CHECKLIST)
        for i, line in enumerate(body):
            m = re.match(r"^\s*- \[ \]\s+(.+)$", line)
            if m and self.ctx.vc.step_key(m.group(1)) == self.ctx.vc.step_key(step):
                body[i] = f"- [x] {m.group(1)}"
                break
        self._replace_section(CHECKLIST, body)

    # ------------------------------------------------------------ what the record says

    def applies(self, key):
        """Whether the record's `DDD` or `UX` line says 'applies:'."""
        return self.value(key).lower().startswith("applies:")

    def is_flow(self):
        return self.value("Flow") == "1"

    def goal(self):
        return " ".join(line.strip() for line in self.section("Goal")).strip()

    def route(self):
        return self.value("Route").lower()

    def branch(self):
        m = re.match(r"multi-session:\s*(yes|no)\b", self.value("Route decision"), re.I)
        return m.group(1).lower() if m else None

    def steps(self):
        """The table rows of this route and branch; before the branch is recorded, only the shared ones."""
        table = self.ctx.table()
        if self.route() != "build":
            rows = table.get((self.route(), self.value("Mode") or None), [])
            if self.value("Retro").startswith("n/a: diagnosis-only:"):
                return rows[:[row.step for row in rows].index("diagnose") + 1]
            return rows
        branch = self.branch()
        rows = table.get(("build", branch or "yes"), [])
        if branch:
            return rows
        shared = {row.step for row in table.get(("build", "no"), [])}
        return [row for row in rows if row.step in shared]

    def step_names(self):
        """The checklist of this route and branch, the report last."""
        if self.route() == "build" and not self.branch():
            return ["scope", "grilling", "implement", "review", "retro", "report"]
        return [row.step for row in self.steps()] + ["report"]

    def goal_is_scope(self):
        """Whether `start` closes scope; a triage or wayfinder scope still owes its body and its issue."""
        return self.steps()[0].evidence == "file"

    def cuts(self):
        keys = {self.ctx.vc.step_key(r.step) for rows in self.ctx.table().values() for r in rows}
        cut, _ = self.ctx.vc.cut_errors([(v, self.path) for v in self.values("Cut")], keys, self.ctx.vc.regular_text)
        return cut

    def current(self):
        """(step name, row or None): the first step with no evidence; 'branch' when that must be chosen first."""
        done = self.evidence()
        cut = self.cuts()
        for row in self.steps():
            if row.step not in done and self.ctx.vc.step_key(row.step) not in cut:
                if self.route() == "build" and not self.branch() and row.step not in ("scope", "grilling"):
                    return "branch", None
                return row.step, row
        return "report", None

    # ------------------------------------------------------------ reads

    def read_names(self):
        """Skills with a Loaded line at the body's current digest."""
        found = set()
        for value in self.values("Loaded"):
            target, _, evidence = value.partition("|")
            path = self.ctx.vc.workflow_path(target.strip(), self.path)
            proof = re.search(r"sha256:([0-9a-f]{64})", evidence)
            if proof and path.is_file() and sha256_file(path.resolve()) == proof.group(1):
                found.add(path.parent.name if path.name == "SKILL.md" else path.stem)
        return found

    def needed_reads(self, row):
        """The bodies `done` on this step needs: the row's and DDD's."""
        return [*self.own_reads(row), *self.ddd_reads(row)] if row else []

    def ddd_reads(self, row):
        """What the gate asks for in the step's phase, and in the report's at the last step, which has no reads."""
        if not self.applies("DDD"):
            return []
        if self.route() == "build":
            return [STEP_DDD[row.step]] if row.step in STEP_DDD else []
        phases = [re.match("[a-z]+", row.step).group(), *["report"] * (row.step == self.steps()[-1].step)]
        names = [self.ctx.vc.DDD_PHASE_SKILL.get(phase) for phase in phases]
        return [n for n in dict.fromkeys(names) if n and n not in APPLIES_AT_START["DDD"]]

    def own_reads(self, row):
        """The row's bodies, one of an alternative, none for grilling."""
        names = [name for name, _, only in row.skills
                 if only is None and name not in GRILLING_SKILLS]
        if "implement-spec" in names:
            names = [n for n in names if n not in ("implement", "implement-spec") or n == self.builder()]
            names = list(dict.fromkeys(["implement", *names]))
        return names

    def missing_reads(self, row):
        have = self.read_names()
        return [n for n in self.needed_reads(row) if n not in have]

    def unread(self, name):
        """Forget the read of `name`: its lines would claim a step the record has gone back before."""
        body = self.ctx.skill_path(name)
        self._replace_section("Workflow", [
            line for line in self._trimmed("Workflow")
            if not (m := re.match(r"^\s*(?:- )?(?:Procedure|Loaded):\s*([^|]+)", line, re.I))
            or self.ctx.vc.workflow_path(m.group(1).strip(), self.path) != body])

    def record_read(self, name, pointer, when):
        body = self.ctx.skill_path(name)
        shown = tilde(body)
        # A body only offered beside the steps is reached mid-step; a Procedure line would call its read late.
        rows = [row for rows in self.ctx.table().values() for row in rows]
        offered = {skill for row in rows for _, skill in row.offers} - {n for row in self.steps() for n, _, _ in row.skills}
        if name not in offered and shown not in self.values("Procedure"):
            self.add("Procedure", shown)
        self.add("Loaded", f"{shown} | {self.value('Executor')}: sha256:{sha256_file(body.resolve())} "
                           f"{pointer} at:{stamp(when)}")
        self.log(event="read", name=name, at=log_stamp(when))

    def started(self, step):
        return any(re.match(rf"start {re.escape(step)}\s*\|\s*passed\b", v, re.I) for v in self.values("Check"))

    def start_step(self, step, when, how):
        if not self.started(step):
            self.add("Check", f"start {step} | passed | {how} at:{stamp(when)}")

    def unstart(self, step):
        """Take out the start Check of a step that starts again."""
        body = self._trimmed("Workflow")
        self._replace_section("Workflow", [line for line in body if not re.match(
            rf"^\s*(?:- )?Check:\s*start {re.escape(step)}\s*\|", line, re.I)])

    def uncut(self, step):
        """Take `step` out of the Cut lines; the log keeps the human's words."""
        body = []
        for line in self._trimmed("Workflow"):
            m = re.match(r"^(\s*(?:- )?Cut:\s*)(.*?)( \| .*)$", line, re.I)
            if m:
                names = [n.strip() for n in m.group(2).split(",")]
                left = [n for n in names if self.ctx.vc.step_key(n) != self.ctx.vc.step_key(step)]
                if not left:
                    continue
                line = m.group(1) + ", ".join(left) + m.group(3)
            body.append(line)
        self._replace_section("Workflow", body)

    def settle(self, when):
        """Set Phase and Next gate for the current step, and stamp its start once its bodies are all read.

        A step with no body to read, or with grilling bodies, starts when it is closed: a start Check written
        earlier would turn a read made during the step into a late one.
        """
        self.tick_cuts()
        step, row = self.current()
        ready = row is not None and self.own_reads(row) and not self.missing_reads(row)
        phase = {"scope": "scope", "grilling": "context grilling", "branch": "context branch",
                 "to-spec": "plan to-spec", "to-tickets": "plan to-tickets"}.get(step)
        if step == "implement":
            phase = "implement" if ready else "plan next implement"
        elif step == "review":
            phase = "review" if ready else "implement done, review next"
        elif step == "retro":
            phase = "retro" if ready else "review done, retro next"
        elif phase is None:
            phase = step
        if self.route() != "build":
            # The gates ask a phase for its bodies, and a plan at resolve for its interview's: neither is owed yet.
            phase = step
            if row is not None and step != "scope" and self.missing_reads(row):
                phase = f"scope; {step} next, its bodies unread"
            elif self.route() == "plan" and row is not None and row.evidence == "grilling":
                phase = f"context {step}"
        elif phase.startswith("plan ") and self.applies("DDD") and STEP_DDD.get(step) in self.missing_reads(row):
            # The gate wants ddd-ground read in any 'plan' phase.
            phase = f"context next {step}"
        self.set("Phase", phase)
        self.set("Next gate", f"evidence for {step}" if step != "report" else "report")
        if ready:
            self.start_step(step, when, "flow read every body of the step")

    def advance(self):
        """Open the current step and settle the record on it."""
        when = now()
        step = self.current()[0]
        seen = {}
        if step == self.work_step():
            root = self.ctx.worktree()
            if root:
                seen = {"head": self.ctx.head(root), "common": self.ctx.common_dir(root)}
        self.log(event="opened", step=step, at=log_stamp(when), **seen)
        self.settle(when)

    def close(self, step, entry):
        """Log the evidence of `step` and tick it."""
        self.log(step=step, event="evidence", by=self.value("Executor"), at=log_stamp(now()), **entry)
        self.tick(step)

    # ------------------------------------------------------------ gate and write

    def gate(self, level="entry"):
        """The gate on the record, read from a file beside it so relative paths resolve."""
        text = self.text
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix=".flow-gate-", suffix=".md")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            self.ctx.vc.READ_NOTES.clear()
            self.ctx.vc.FLOW_CWD = self.ctx.cwd
            try:
                errors = self.ctx.vc.validate_workflow(text, Path(name), level)
            except (OSError, ValueError) as e:
                errors = [f"{name}: invalid record: {e}"]
            return [e.replace(name, str(self.path)).replace(str(self.path) + ": ", "", 1) for e in errors]
        finally:
            os.unlink(name)

    def refusals(self, errors, fix=None):
        """Gate errors as refusal lines: flow's own already name a fix; the others get `fix`."""
        fix = fix or f"repair {tilde(self.path)}, then {self.ctx.command()}"
        lines = []
        for error in errors:
            stale = re.match(rf"Loaded body changed: .*/(?:([^/]+)/SKILL|({UX}))\.md", error)
            repair = self.ctx.command(f"load {stale.group(1) or stale.group(2)}") if stale else fix
            if error.startswith(("Ask Matt ", "workflow map ")):
                repair = "mifal doctor"  # the installed map and body disagree: the record is sound
            lines.append(error if error.startswith("refused: ") else f"refused: {error} | fix: {repair}")
        return lines

    def write(self):
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix=".flow-", suffix=".md")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(_swap(self.text, self.path.parent, True))
                f.flush()
                os.fsync(f.fileno())
            os.chmod(name, 0o644)
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)
