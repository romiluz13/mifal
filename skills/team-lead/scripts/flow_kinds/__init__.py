"""Every module in this folder is one evidence kind of the workflow map's Required steps table.

NAME is the table's Evidence cell. add_arguments(parser) adds the flags of `done`; FLAGS names their destinations;
hint(ctx, record) is what is owed and the flags to type; collect(ctx, record, args, rules) checks the flags and
returns the log entry; verify(ctx, record, entry, rules) re-checks that entry at every later gate. Optional:
commands(ctx, record) gives the owed words and the command lines in hint's place; undo(ctx, record, entry) takes back
what the entry wrote into the record when `back` or `route` makes it history. An entry's `notes` are printed and
reported, its `tell` is only printed.
"""
import importlib
import pkgutil


def load():
    modules = [importlib.import_module(f"{__name__}.{m.name}") for m in pkgutil.iter_modules(__path__)]
    return {m.NAME: m for m in sorted(modules, key=lambda m: m.NAME)}
