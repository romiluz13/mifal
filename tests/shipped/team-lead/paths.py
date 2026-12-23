import os
from pathlib import Path

# MIFAL_SCRIPTS lets tests/test_installed.py point these modules at an installed Pool.
SCRIPTS = Path(os.environ.get("MIFAL_SCRIPTS") or Path(__file__).resolve().parents[3] / "skills/team-lead/scripts")
