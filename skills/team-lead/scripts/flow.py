#!/usr/bin/env python3
"""mifal flow: show the step, ask for its evidence, write the record, refuse to go on without proof.

Commands live in flow_commands/ and evidence kinds in flow_kinds/; adding a file there adds one.
`mifal flow ...` and `python3 <this file> ...` are the same program.
"""
from __future__ import annotations

import argparse
import contextlib
import errno
import fcntl
import itertools
import os
import shlex
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import flow_commands  # noqa: E402
import flow_record as records  # noqa: E402
import validate_contracts  # noqa: E402


def program():
    """The words that run this program, as typed: the direct path, under `~` when that needs no quoting."""
    path = Path(sys.argv[0]).expanduser().absolute()
    text = str(path)
    home = str(Path.home())
    if text.startswith(home + "/") and shlex.quote(text[len(home):]) == text[len(home):]:
        return "python3 ~" + text[len(home):]
    return "python3 " + shlex.quote(text)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"refused: {message} | fix: {self.prog} --help", file=sys.stderr)
        raise SystemExit(2)


def with_place(ctx, lines):
    """From review on, a refusal names what was judged, and offers the caller's checkout when that holds more."""
    try:
        record = ctx.record() if ctx.path() else None
        if record is None or record.closed() or not record.work() or not (
                record.current()[0] == "review" or record.past_review(record.current()[0])):
            return lines
        import flow_place
        flow_place.settle(ctx, record)
        where = flow_place.judged(ctx, record)
        other = flow_place.elsewhere(ctx, record)
        lacking = other if other and flow_place.lacks_work(ctx, record, other) else None
        at = flow_place.place(ctx, record)
    except (records.Refused, OSError, UnicodeError, ValueError, KeyError):
        return lines
    named = [line.replace(" | fix: ", f" (judged: {where}) | fix: ", 1) for line in lines]
    if lacking:
        named.append(f"refused: you stand in {records.tilde(lacking)}, which holds other content and not the work | "
                     f"fix: review in {records.tilde(at)}")
    elif other:
        named.append(f"refused: you stand in {records.tilde(other)}, which holds other content than the judged "
                     f"checkout | fix: {ctx.command('done --here')}")
    return named


LOCK_SECONDS = 30


def said_by(folder):
    """The file that says which command holds `folder`. Outside it: a file there would show up in Git's lists."""
    where = os.stat(folder)
    return Path(tempfile.gettempdir()) / f"mifal-flow-{os.getuid()}-{where.st_dev:x}-{where.st_ino:x}"


def holder(folder):
    """Who holds `folder`, in words, as far as it can be told."""
    try:
        note = said_by(folder)
        with open(os.open(note, os.O_RDONLY | os.O_NOFOLLOW), encoding="utf-8") as said:
            if os.fstat(said.fileno()).st_uid != os.getuid():
                raise ValueError
            pid, since, words = said.read().split(" ", 2)
        os.kill(int(pid), 0)
        return f"`flow {words}` (process {int(pid)}, since {since})"
    except (OSError, ValueError):
        return "another flow command"


@contextlib.contextmanager
def one_at_a_time(path, argv, again):
    """Hold the record's folder while a command reads, judges and writes, so two at once do not lose one's entry."""
    folder = path.parent if path else None
    try:
        held = os.open(folder, os.O_RDONLY) if folder and folder.is_dir() else None
    except OSError:
        held = None
    if held is None:
        yield
        return
    note = None
    try:
        end, told = time.monotonic() + LOCK_SECONDS, False
        while True:
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                pass
            except OSError:  # A file system with no locks: go on as before there was one.
                break
            if not told:
                print(validate_contracts.shown(f"waiting up to {LOCK_SECONDS} s: {holder(folder)} holds this record"),
                      file=sys.stderr, flush=True)
                told = True
            if time.monotonic() > end:
                raise records.Refused([f"refused: {holder(folder)} still holds this record | fix: let it finish, or end "
                                       f"it, then {again}"])
            time.sleep(0.05)
        with contextlib.suppress(OSError):
            note = said_by(folder)
            words = " ".join(itertools.takewhile(lambda word: not word.startswith("-"), argv[:2])) or "show"
            with open(os.open(note, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w",
                      encoding="utf-8") as out:
                out.write(f"{os.getpid()} {records.log_stamp(records.now())[:19]}Z {words}")
        yield
    finally:
        if note:
            with contextlib.suppress(OSError):
                note.unlink()
        os.close(held)


def unwritable(error, again):
    """The fix for a file flow may not write, or None for any other error."""
    if error.errno not in (errno.EACCES, errno.EPERM, errno.EROFS) or not error.filename:
        return None
    folder = shlex.quote(records.tilde(Path(os.fsdecode(error.filename)).parent))
    return f"make {folder} writable for you (or leave a read-only sandbox), then {again}"


def main(argv, prog=None):
    prog = prog or program()
    validate_contracts.FLOW_PROGRAM = prog
    commands = flow_commands.load()
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--record", default=argparse.SUPPRESS,
                        help="the record file; outside Git it must be named")
    parser = Parser(prog=prog, parents=[common], description="Show the step, take its evidence, keep the record.",
                    allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    for name, module in commands.items():
        child = sub.add_parser(name, parents=[common], help=module.HELP, allow_abbrev=False)
        module.add_arguments(child)
    args = parser.parse_args(argv)
    args.argv = argv
    again = f"{prog} {shlex.join(argv)}".rstrip()
    ctx = records.Context(validate_contracts, prog, getattr(args, "record", None), Path.cwd())
    try:
        with one_at_a_time(ctx.path(), argv, again):
            return commands[args.command or "show"].run(ctx, args)
    except records.Refused as refused:
        for line in with_place(ctx, refused.lines):
            print(validate_contracts.shown(line), file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError) as error:
        fix = unwritable(error, again) if isinstance(error, OSError) else None
        print(validate_contracts.shown(f"refused: {error} | fix: {fix or ctx.command()}"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
