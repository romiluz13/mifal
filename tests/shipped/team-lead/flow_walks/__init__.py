"""One file per route. A file holds PATHS = {name: (start argv builder, [Stage, ...])}."""
from typing import Callable, NamedTuple


class Case(NamedTuple):
    """A refusal: `rule` is the id whose removal must make this case stop saying `says`."""
    rule: str
    label: str
    says: str
    argv: Callable
    setup: Callable = None


class Stage(NamedTuple):
    step: str
    read: tuple
    good: Callable
    cases: tuple = ()
