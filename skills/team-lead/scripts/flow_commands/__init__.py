"""Every module in this folder is one `flow` command: NAME, HELP, add_arguments(parser) and run(ctx, args)."""
import importlib
import pkgutil


def load():
    modules = [importlib.import_module(f"{__name__}.{m.name}") for m in pkgutil.iter_modules(__path__)]
    return {m.NAME: m for m in sorted(modules, key=lambda m: m.ORDER)}
