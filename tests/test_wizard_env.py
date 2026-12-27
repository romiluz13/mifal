"""The wizard template writes .env values that the shell, the wizard and dotenv readers load back unchanged."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import REPO

LIBRARY_END = "# STAGES: author this section"
NODE_READ = ('process.stdout.write(require("util").parseEnv('
             'require("fs").readFileSync(".env", "utf8")).NAME)')
PLAIN_APOSTROPHES = ("O'Reilly", "it's a #1 pass!", "a'b=c d")
# Double quotes would change these, or end early, in one reader or another.
APOSTROPHE_AND_MORE = ("it's $HOME", "it's \"quoted\"", "it's `date`", "it's a\\b")


def node_parses_env():
    node = shutil.which("node")
    return bool(node) and subprocess.run(
        [node, "-e", 'process.exit(require("util").parseEnv ? 0 : 1)'], capture_output=True).returncode == 0


class WizardEnv(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        template = (REPO / "skills/wizard/template.sh").read_text()
        (self.folder / "library.sh").write_text(template.split(LIBRARY_END)[0])

    def bash(self, script, value=""):
        return subprocess.run(
            ["/bin/bash", "-c", "source ./library.sh\n" + script], cwd=self.folder, text=True, check=True,
            capture_output=True, env={**os.environ, "VALUE": value, "ENV_FILE": ".env"}).stdout

    def write(self, value):
        return self.bash('write_env NAME "$VALUE"\nfinish', value)

    def assert_the_wizard_and_the_shell_read(self, value):
        self.assertEqual(self.bash("_existing NAME"), value)
        self.assertEqual(self.bash('source ./.env\nprintf %s "$NAME"'), value)

    def test_a_value_with_an_apostrophe_is_double_quoted(self):
        for value in PLAIN_APOSTROPHES:
            with self.subTest(value=value):
                output = self.write(value)
                self.assertEqual((self.folder / ".env").read_text(), f'NAME="{value}"\n')
                self.assert_the_wizard_and_the_shell_read(value)
                self.assertNotIn("by hand", output)

    @unittest.skipUnless(node_parses_env(), "needs a Node with util.parseEnv")
    def test_node_reads_a_value_with_an_apostrophe_whole(self):
        for value in PLAIN_APOSTROPHES:
            with self.subTest(value=value):
                self.write(value)
                read = subprocess.run([shutil.which("node"), "-e", NODE_READ], cwd=self.folder, text=True,
                                      capture_output=True, check=True).stdout
                self.assertEqual(read, value)

    def test_a_value_double_quotes_would_change_keeps_the_shell_form_and_is_named_without_being_shown(self):
        for value in APOSTROPHE_AND_MORE:
            with self.subTest(value=value):
                output = self.write(value)
                self.assertTrue((self.folder / ".env").read_text().startswith("NAME='"))
                self.assert_the_wizard_and_the_shell_read(value)
                self.assertIn("NAME mixes", output)
                self.assertIn("may read it wrongly", output)
                self.assertIn("still to do by hand", output)
                self.assertIn("check the value your app reads for NAME", output)
                self.assertNotIn(value, output)

    def test_a_value_without_an_apostrophe_stays_single_quoted(self):
        value = 'p$ss w"rd \\ `x`'
        output = self.write(value)
        self.assertEqual((self.folder / ".env").read_text(), f"NAME='{value}'\n")
        self.assert_the_wizard_and_the_shell_read(value)
        self.assertNotIn("by hand", output)


if __name__ == "__main__":
    unittest.main()
