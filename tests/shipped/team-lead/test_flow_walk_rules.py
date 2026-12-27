"""The control of test_flow_walk.py: each refusal disappears when its rule is removed."""
import shutil
import tempfile
import unittest
from pathlib import Path

from flow_walker import Walker, walks
from paths import SCRIPTS


class WalkRuleTests(unittest.TestCase):
    def test_each_refusal_disappears_when_its_rule_is_removed(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        scripts = Path(temp.name) / "scripts"
        shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("roles", "references"):
            shutil.copytree(SCRIPTS.parent / name, Path(temp.name) / name)
        record = scripts / "flow_record.py"
        source = record.read_text(encoding="utf-8")
        mark = "    def check(self, rid, ok, fault, fix):\n"
        self.assertIn(mark, source)
        record.write_text(source.replace(mark, mark + "        if rid == os.environ.get('FLOW_SKIP'):\n"
                                                      "            return True\n"), encoding="utf-8")
        held = (w for w in walks() if w[1][1] or any(stage.cases for stage in w[1][2]))
        for name, path in held:
            with self.subTest(name):
                Walker(self, scripts, skip=True).walk(name, path)


if __name__ == "__main__":
    unittest.main()
