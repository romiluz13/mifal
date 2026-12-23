#!/usr/bin/env python3
"""mifal flow: show the step, ask for its evidence, write the record, refuse to go on without proof.

Commands live in flow_commands/ and evidence kinds in flow_kinds/; adding a file there adds one.
`mifal flow ...` and `python3 <this file> ...` are the same program.
"""
from __future__ import annotations

import argparse
import shlex
import sys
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
    ctx = records.Context(validate_contracts, prog, getattr(args, "record", None), Path.cwd())
    try:
        return commands[args.command or "show"].run(ctx, args)
    except records.Refused as refused:
        for line in refused.lines:
            print(validate_contracts.shown(line), file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError) as error:
        print(validate_contracts.shown(f"refused: {error} | fix: {ctx.command()}"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
