import sys
from pathlib import Path

# Lets `python3 -m unittest tests.test_content` find support.py, as a run from inside tests/ does.
sys.path.insert(0, str(Path(__file__).resolve().parent))
