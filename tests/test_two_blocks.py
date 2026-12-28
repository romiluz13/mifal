"""Two Mifal blocks in one rules file: doctor names it, --overwrite-edits saves it and leaves one, uninstall names
the block it leaves, and nothing the person wrote is lost."""
import unittest

from support import Sandbox, snapshot

RULES = ".codex/AGENTS.md"
SHOWN = "~/.codex/AGENTS.md"
FLAGS = ("--harness", "codex")


class TwoBlocks(Sandbox):
    def setUp(self):
        super().setUp()
        self.harness_fakes("codex")
        self.rules = self.home / RULES
        self.rules.parent.mkdir()
        self.rules.write_text("my rules\n")
        self.install(*FLAGS)
        self.installed = self.rules.read_text()
        self.block = self.installed[self.installed.index("<!-- mifal:begin"):]
        self.edited = self.block.replace("<!-- mifal:end -->", "my line in the block\n<!-- mifal:end -->")

    def saved(self):
        return [p.read_text() for p in (self.home / ".agents/mifal-saved").rglob("AGENTS.md")]

    def assert_repaired(self, before, after):
        self.rules.write_text(before)
        self.install(*FLAGS, "--overwrite-edits")
        self.assertEqual(self.rules.read_text(), after)
        self.assertEqual(self.saved(), [before])

    def test_a_plain_reinstall_stops_before_any_write_and_offers_the_flag(self):
        self.rules.write_text(self.installed + "between\n" + self.block)
        before = snapshot(self.home)
        result = self.install(*FLAGS, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"{SHOWN}: holds 2 Mifal blocks", result.stdout)
        self.assertIn("--overwrite-edits", result.stdout)
        self.assertEqual(snapshot(self.home), before)

    def test_overwrite_edits_saves_the_file_and_leaves_one_block(self):
        two = self.installed + "between\n" + self.block + "after\n"
        self.rules.write_text(two)
        before = snapshot(self.home)
        preview = self.install(*FLAGS, "--overwrite-edits", "--dry-run").stdout
        self.assertEqual(snapshot(self.home), before)
        self.assertIn(f"save {SHOWN} -> ~/.agents/mifal-saved/", preview)
        self.assertIn(f"update {SHOWN}", preview)
        self.assert_repaired(two, self.installed + "between\nafter\n")
        self.assertIn("Nothing to change", self.install(*FLAGS).stdout)

    def test_the_block_this_install_wrote_is_the_one_that_stays(self):
        self.assert_repaired(self.edited + "mine\n" + self.installed, "mine\n" + self.installed)

    def test_two_edited_blocks_become_one_current_block_where_the_first_was(self):
        two = "top\n" + self.edited + "middle\n" + self.edited + "bottom\n"
        self.assert_repaired(two, "top\n" + self.block + "middle\nbottom\n")

    def test_doctor_fails_and_names_the_file_even_when_one_block_is_as_installed(self):
        self.rules.write_text(self.installed + self.block)
        doctor = self.mifal("doctor", check=False)
        self.assertNotEqual(doctor.returncode, 0)
        self.assertRegex(doctor.stdout, rf"(?m)^FAIL guide codex: {SHOWN} holds 2 Mifal blocks\n"
                                        r"\s+fix: run `\S+/install\.sh --overwrite-edits`")
        self.install(*FLAGS, "--overwrite-edits")
        self.assertIn("PASS guide codex", self.mifal("doctor", check=False).stdout)

    def test_doctor_fails_for_two_blocks_in_a_file_an_agent_reads_through_its_link(self):
        self.mifal("uninstall")
        theirs = self.home / "dotfiles/rules.md"
        theirs.parent.mkdir()
        theirs.write_text(self.block)
        self.rules.unlink()
        self.rules.symlink_to(theirs)
        self.install(*FLAGS)
        theirs.write_text(self.block + self.block)
        doctor = self.mifal("doctor", check=False)
        self.assertNotEqual(doctor.returncode, 0)
        self.assertIn("FAIL guide codex: ~/dotfiles/rules.md holds 2 Mifal blocks", doctor.stdout)

    def fix(self):
        out = self.mifal("doctor", check=False).stdout
        return out.split("FAIL guide codex", 1)[1].split("fix: ", 1)[1].splitlines()[0]

    def test_doctor_says_to_replace_a_link_before_the_repair_and_that_way_works(self):
        theirs = self.home / "theirs.md"
        theirs.write_text(self.installed + self.block)
        self.rules.unlink()
        self.rules.symlink_to(theirs)
        fix = self.fix()
        self.assertIn(f"replace the link {SHOWN} with a regular file", fix)
        self.rules.unlink()
        self.rules.write_text(theirs.read_text())
        self.run_cmd("/bin/bash", "-c", fix.split("`")[1])
        self.assertIn("PASS guide codex", self.mifal("doctor", check=False).stdout)

    def test_doctor_names_what_keeps_the_installer_from_the_file_first(self):
        self.rules.write_text(self.installed + self.block + "```\n")
        fix = self.fix()
        self.assertIn("Close it", fix)
        self.assertIn("--overwrite-edits", fix)
        self.assertNotIn("leaves one block", fix)

    def test_uninstall_after_a_repair_keeps_the_persons_last_newline(self):
        self.rules.write_text("my rules\n" + self.edited + self.block)
        self.install(*FLAGS, "--overwrite-edits")
        self.mifal("uninstall")
        self.assertEqual(self.rules.read_text(), "my rules\n")

    def test_uninstall_names_the_block_it_leaves(self):
        for label, second in (("an identical block", self.block), ("an edited block", self.edited)):
            with self.subTest(label):
                self.rules.write_text(self.installed + "between\n" + second)
                result = self.mifal("uninstall")
                self.assertIn(f"kept a Mifal block in {SHOWN}", result.stdout)
                self.assertEqual(self.rules.read_text(), "my rules\nbetween\n" + second)
            self.rules.write_text("my rules\n")
            self.install(*FLAGS)


if __name__ == "__main__":
    unittest.main()
