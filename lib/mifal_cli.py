import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _from_the_clone():
    """Run the recorded clone's command in place of this one, whose files an install or update killed part-way had
    moved aside. Returns when no such run is recorded."""
    try:
        data = json.loads((Path(__file__).resolve().parents[1] / "install-manifest.json").read_text(encoding="utf-8"))
        clone = Path(data["source"]["path"]) / "bin" / "mifal"
    except (OSError, ValueError, KeyError, TypeError):
        return
    if data.get("state") != "installing":
        return
    if not clone.is_file():
        sys.exit("mifal: an install or update stopped part-way, and the clone it ran from is not at "
                 f"{clone.parents[1]} any more. What was there before is kept. Get a new clone of Mifal and run its "
                 "./install.sh, which rolls the run back first.")
    sys.stdout.flush()
    os.execv("/bin/bash", ["/bin/bash", str(clone), *sys.argv[1:]])


try:
    from mifal.cli import main  # noqa: E402
except ImportError:
    _from_the_clone()
    raise

sys.exit(main(sys.argv[1:]))
