"""The parsed record: the rules read a Record, so one built without any text gets the same answers."""
import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path
from paths import SCRIPTS

SCRIPT = SCRIPTS / "validate_contracts.py"
spec = importlib.util.spec_from_file_location("record_contracts", SCRIPT)
contracts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contracts)


class BuiltRecordTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "state.md"
        pool = Path.home() / ".agents" / "skills"
        self.bodies = [(pool / name / "SKILL.md").resolve() for name in ("ask-matt", "engineering-workflow")]

    def build(self, **changes):
        fields = {"methodology": "matt", "executor": "lead", "route": "research", "phase": "scope",
                  "next gate": "read the sources", "start": "a" * 40,
                  "ddd": "n/a: no unfamiliar API", "ux": "n/a: no journey"}
        fields.update(changes)
        return contracts.Record(
            path=self.path, fields=fields, procedure=[str(body) for body in self.bodies],
            loaded=[f"{body} | lead: sha256:{hashlib.sha256(body.read_bytes()).hexdigest()} read fixture"
                    for body in self.bodies],
            checklists=[contracts.Checklist(items=[(" ", "Scope")], has_item=True, malformed=False)],
            done_means=contracts.DoneMeans(sections=1, claim_lines=["- sources: cite them"], stray_lines=[]))

    def test_a_record_built_without_text_passes(self):
        self.assertEqual(contracts.validate_workflow(self.build()), [])

    def test_a_record_built_without_text_is_refused_by_the_same_rules(self):
        self.assertEqual(contracts.validate_workflow(self.build(route="ship")),
                         [f"{self.path}: Route must be research, plan, build, debug or review"])


if __name__ == "__main__":
    unittest.main()
