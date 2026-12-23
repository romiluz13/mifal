"""Plug and play setup: one plain install serves every agent it can, never writes through a link, says what it
skipped, and every fix line doctor prints works as printed. All in a disposable HOME."""

import json
import os
import re
import shlex
import shutil
import unittest
from pathlib import Path

from support import Sandbox, snapshot
from test_update import Update

SHARED = "my shared rules\n"


def herdr_hooks(root):
    """The hooks.json `herdr integration install codex` wrote with Herdr 0.9.5, for this Home."""
    command = f"bash '{root}/herdr-agent-state.sh' session"
    return json.dumps({"hooks": {"SessionStart": [{"hooks": [
        {"command": command, "timeout": 10, "type": "command"}]}]}}, indent=2)


class Plug(Sandbox):
    def shared(self):
        path = self.home / ".ai/AGENTS.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text(SHARED)
        return path

    def codex(self, name=".codex", target=None, config="[features]\nhooks = true\n", hooks=True):
        root = self.home / name
        root.mkdir()
        (root / "AGENTS.md").symlink_to(target or self.shared())
        if config is not None:
            (root / "config.toml").write_text(config)
        if hooks:
            (root / "hooks.json").write_text(herdr_hooks(root))
        return root

    def claude(self, name=".claude", rules="@~/.ai/AGENTS.md\n"):
        root = self.home / name
        root.mkdir()
        (root / "settings.json").write_text("{}\n")
        (root / "CLAUDE.md").write_text(rules)
        return root

    def linked(self, folder, target):
        root = self.home / folder
        root.mkdir(parents=True)
        (root / ("CLAUDE.md" if folder.startswith(".claude") else "AGENTS.md")).symlink_to(target)
        return root

    def links(self):
        """Every link under HOME that Mifal did not make, with its target and the bytes behind it."""
        pool = str(self.home / ".agents")
        found = {}
        for root, dirs, files in os.walk(self.home):
            for name in dirs + files:
                path = Path(root, name)
                if path.is_symlink() and not os.readlink(path).startswith(pool):
                    target = Path(os.path.realpath(path))
                    found[str(path.relative_to(self.home))] = (
                        os.readlink(path), target.read_bytes() if target.is_file() else None)
        return found

    def doctor(self, **kw):
        kw.setdefault("check", False)
        return self.mifal("doctor", **kw)

    def records(self, name):
        return [(Path(r["root"]).name, r["status"], r.get("delivery")) for r in self.manifest()["harnesses"][name]]

    def command_in(self, text):
        return re.search(r"`([^`]*install\.sh[^`]*)`", text).group(1)

    def shell(self, command, **kw):
        return self.run_cmd("/bin/bash", "-c", command, **kw)


class Mac(Plug):
    """The person's Mac: Codex and other accounts linked to one shared file, Herdr's Codex hook, a second Claude."""

    def setUp(self):
        super().setUp()
        self.harness_fakes("claude", "codex", "droid")
        self.main = self.codex()
        self.work = self.codex(".codex-work")
        self.backup = self.codex(".codex-backup")
        self.first = self.claude()
        self.second = self.claude(".claude-second")
        (self.home / ".factory").mkdir()

    def test_one_plain_install_wires_codex_and_the_rest_and_doctor_has_no_failure(self):
        before, links = snapshot(self.home), self.links()
        result = self.install()
        self.assertIn("Wired: Claude Code, Codex, Droid", result.stdout)
        self.assertEqual(self.records("codex"), [(".codex", "wired", "config")])
        self.assertIn("developer_instructions", (self.main / "config.toml").read_text())
        self.assertEqual(self.links(), links)
        doctor = self.doctor()
        self.assertEqual(doctor.returncode, 0, doctor.stdout)
        self.assertNotIn("FAIL", doctor.stdout)
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_the_printed_command_wires_the_other_accounts_keeps_the_default_home_and_leaves_backups_out(self):
        for output in (self.install().stdout, self.doctor().stdout):
            lines = output.splitlines()
            [command] = [l.strip() for l in lines if "--home" in l and l.startswith("  ")]
            words = shlex.split(command)
            homes = [w for w in words if "=" in w]
            self.assertEqual(homes, [f"claude={self.first}", f"claude={self.second}",
                                     f"codex={self.main}", f"codex={self.work}"])
            self.assertIn("remove any account you do not want", output)
            self.assertRegex(output, r"left out: ~/\.codex-backup \(its name says it is a copy\)")
        result = self.shell(command)
        self.assertEqual(self.records("codex"), [(".codex", "wired", "config"), (".codex-work", "wired", "config")])
        self.assertEqual([r[:2] for r in self.records("claude")],
                         [(".claude", "wired"), (".claude-second", "wired")])
        self.assertNotIn("--home", result.stdout)


class PrintedCommand(Plug):
    """An account the printed command could not wire is left out and named, so the command still works."""

    def run_printed(self, output):
        [command] = [l.strip() for l in output.splitlines() if "--home" in l and l.startswith("  ")]
        self.shell(command)
        return command

    def test_a_claude_account_with_its_own_skill_of_a_shipped_name(self):
        self.harness_fakes("claude")
        self.claude(rules="mine\n")
        self.claude(".claude-second", rules="mine\n")
        work = self.claude(".claude-work", rules="mine\n")
        (work / "skills/tdd").mkdir(parents=True)
        (work / "skills/tdd/SKILL.md").write_text("my own\n")
        output = self.install().stdout
        self.assertRegex(output, r"left out: ~/\.claude-work \(~/\.claude-work/skills/tdd is not Mifal's")
        self.assertNotIn("claude-work", self.run_printed(output))

    def test_a_codex_account_whose_rules_file_has_no_room_for_the_block(self):
        self.harness_fakes("codex")
        for name, text in ((".codex", "a\n"), (".codex-second", "a\n"), (".codex-work", "a" * 32000)):
            (self.home / name).mkdir()
            (self.home / name / "AGENTS.md").write_text(text)
        output = self.install().stdout
        self.assertRegex(output, r"left out: ~/\.codex-work \(~/\.codex-work/AGENTS\.md would be \d+ bytes")
        self.assertNotIn("codex-work", self.run_printed(output))


class NeverThroughALink(Plug):
    """Each case of P1 and P2: every link and the bytes behind it are the same after install, update, uninstall."""

    def check(self, *args, **kw):
        before, links = snapshot(self.home), self.links()
        result = self.install(*args, **kw)
        written = self.links()
        for name, (target, data) in links.items():
            self.assertEqual(written[name][0], target, name)
        return before, links, result

    def undo(self, before, links):
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(self.links(), links)

    def test_a_linked_agent_nobody_named_is_skipped_loudly_and_the_others_are_installed(self):
        self.harness_fakes("droid", "claude")
        self.linked(".factory", self.shared())
        self.claude()
        before, links, result = self.check()
        self.assertEqual(self.links(), links)
        last = result.stdout.strip().splitlines()[-1]
        reason = "~/.factory/AGENTS.md is a link to ~/.ai/AGENTS.md, and Mifal does not write through a link"
        self.assertTrue(last.startswith(f"Not wired: Droid ({reason}). To wire Droid, replace the link"), last)
        doctor = self.doctor()
        self.assertEqual(doctor.returncode, 0, doctor.stdout)
        self.assertIn(f"WARN guide droid: not wired: {reason}", doctor.stdout)
        way = last.split("). ", 1)[1]
        self.assertIn(way, doctor.stdout)
        self.assertIn("Nothing to change", self.install().stdout)
        (self.home / ".factory/AGENTS.md").unlink()
        (self.home / ".factory/AGENTS.md").write_text("mine\n")
        self.shell(self.command_in(way))
        self.assertIn("PASS guide droid", self.doctor().stdout)

    def test_every_agent_skipped_writes_nothing_and_exits_one(self):
        self.harness_fakes("droid")
        self.linked(".factory", self.shared())
        before = snapshot(self.home)
        result = self.install(check=False)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("Not wired: Droid", result.stdout)
        self.assertEqual(snapshot(self.home), before)

    def test_a_named_linked_agent_still_stops_the_plan(self):
        self.harness_fakes("droid", "claude")
        self.linked(".factory", self.shared())
        self.claude()
        for args in (("--harness", "droid"), ("--home", f"droid={self.home / '.factory'}")):
            before = snapshot(self.home)
            result = self.install(*args, check=False)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertEqual(snapshot(self.home), before)

    def test_a_wired_agent_whose_file_becomes_a_link_still_stops_the_plan(self):
        self.harness_fakes("droid")
        (self.home / ".factory").mkdir()
        (self.home / ".factory/AGENTS.md").write_text("mine\n")
        self.install()
        rules = self.home / ".factory/AGENTS.md"
        shutil.move(rules, self.home / "moved.md")
        rules.symlink_to(self.home / "moved.md")
        before = snapshot(self.home)
        self.assertEqual(self.install(check=False).returncode, 1)
        self.assertEqual(snapshot(self.home), before)

    def test_a_codex_link_to_a_file_mifal_writes_is_served_through_it_without_a_key(self):
        self.harness_fakes("droid", "codex")
        (self.home / ".factory").mkdir()
        (self.home / ".factory/AGENTS.md").write_text("droid rules\n")
        codex = self.codex(target=self.home / ".factory/AGENTS.md")
        before = snapshot(self.home)
        result = self.install()
        self.assertIn("served through its link", result.stdout)
        self.assertEqual(self.records("codex"), [(".codex", "wired", "link")])
        self.assertNotIn("developer_instructions", (codex / "config.toml").read_text())
        self.assertEqual((self.home / ".factory/AGENTS.md").read_text().count("mifal:begin"), 1)
        self.assertIn("PASS guide codex: served through its link", self.doctor().stdout)
        self.assertIn("Nothing to change", self.install().stdout)
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_a_codex_link_to_claudes_file_gets_the_key_and_claude_linked_to_codex_gets_skill_links(self):
        self.harness_fakes("claude", "codex")
        claude = self.claude()
        codex = self.codex(target=claude / "CLAUDE.md")
        before, links, _ = self.check()
        self.assertEqual(self.records("codex"), [(".codex", "wired", "config")])
        self.undo(before, links)

    def test_claude_linked_to_a_file_mifal_writes_is_served_through_it_with_skill_links(self):
        self.harness_fakes("claude", "droid")
        (self.home / ".factory").mkdir()
        (self.home / ".factory/AGENTS.md").write_text("droid rules\n")
        self.linked(".claude", self.home / ".factory/AGENTS.md")
        before = snapshot(self.home)
        result = self.install()
        self.assertIn("served through its link", result.stdout)
        self.assertEqual(self.records("claude"), [(".claude", "wired", "link")])
        self.assertTrue((self.home / ".claude/skills/grilling").is_symlink())
        self.assertNotIn("FAIL", self.doctor().stdout)
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_when_the_target_loses_the_block_the_agent_is_decided_again(self):
        self.harness_fakes("claude", "droid", "codex")
        (self.home / ".factory").mkdir()
        rules = self.home / ".factory/AGENTS.md"
        rules.write_text("droid rules\n")
        self.linked(".claude", rules)
        codex = self.codex(target=self.shared(), hooks=False)
        other = self.home / "other.md"
        other.write_text("other\n")
        self.install()
        link = self.home / ".claude/CLAUDE.md"
        link.unlink()
        link.symlink_to(other)
        doctor = self.doctor()
        self.assertIn("FAIL guide claude", doctor.stdout)
        self.assertIn("replace the link with a regular file", doctor.stdout)
        result = self.install()
        self.assertIn("Not wired: Claude Code", result.stdout)
        self.assertFalse(os.path.lexists(self.home / ".claude/skills/grilling"))
        self.assertEqual(other.read_text(), "other\n")

    def test_a_guard_skips_an_unnamed_codex_home_and_stops_a_named_one(self):
        self.harness_fakes("claude", "codex")
        self.claude()
        codex = self.codex(config='developer_instructions = "mine"\n')
        before = snapshot(self.home)
        named = self.install("--home", f"codex={codex}", check=False)
        self.assertEqual(named.returncode, 1, named.stdout)
        self.assertEqual(snapshot(self.home), before)
        links = self.links()
        result = self.install()
        self.assertIn("Not wired: Codex (~/.codex/config.toml: already sets developer_instructions", result.stdout)
        self.assertEqual(self.links(), links)
        self.assertEqual((codex / "config.toml").read_text(), 'developer_instructions = "mine"\n')
        self.assertIn("WARN guide codex: not wired", self.doctor().stdout)

    def test_a_linked_config_toml_skips_codex(self):
        self.harness_fakes("claude", "codex")
        self.claude()
        codex = self.codex(config=None)
        (self.home / "dot.toml").write_text("a = 1\n")
        (codex / "config.toml").symlink_to(self.home / "dot.toml")
        before, links, result = self.check()
        self.assertIn("Not wired: Codex", result.stdout)
        self.assertEqual(self.links(), links)
        self.undo(before, links)

    def test_herdrs_hook_is_clear_only_in_exactly_its_form_for_that_home(self):
        self.harness_fakes("codex")
        codex = self.codex(hooks=False)
        other = f"bash '{self.home}/elsewhere/herdr-agent-state.sh' session"
        for command in (other, f"bash '{codex}/herdr-agent-state.sh' session; true"):
            (codex / "hooks.json").write_text(json.dumps({"hooks": {"SessionStart": [
                {"hooks": [{"type": "command", "command": command}]}]}}))
            self.install()
            self.assertEqual(self.records("codex"), [(".codex", "pending", "config")])
        both = json.loads(herdr_hooks(codex))
        both["hooks"]["SessionStart"].append({"hooks": [{"type": "command", "command": "echo mine"}]})
        (codex / "hooks.json").write_text(json.dumps(both))
        self.install()
        self.assertEqual(self.records("codex"), [(".codex", "pending", "config")])


class UpdateNeverThroughALink(Update):
    """The same cases across an update to a next release: every link and the bytes behind it stay as they were."""

    links = Plug.links

    def install(self, *args, **kw):
        if not (self.home / ".ai").exists():
            (self.home / ".ai").mkdir()
            (self.home / ".ai/AGENTS.md").write_text(SHARED)
            (self.home / ".factory").mkdir()
            (self.home / ".factory/AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
            (self.home / ".pi/agent").mkdir(parents=True)
            (self.home / ".pi/agent/AGENTS.md").write_text("pi rules\n")
            (self.home / ".claude").mkdir()
            (self.home / ".claude/CLAUDE.md").symlink_to(self.home / ".pi/agent/AGENTS.md")
            (self.home / ".codex").mkdir()
            (self.home / ".codex/AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
            (self.home / ".codex/config.toml").write_text("a = 1\n")
            (self.home / ".config/opencode").mkdir(parents=True)
            (self.home / ".config/opencode/AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
            self.before = self.links()
        return super().install(*args, **kw)

    def statuses(self):
        return {n: (r[0]["status"], r[0].get("delivery")) for n, r in self.manifest()["harnesses"].items()}

    def test_an_update_keeps_skips_redoes_link_served_agents_and_writes_through_no_link(self):
        self.assertEqual(self.statuses(), {"claude": ("wired", "link"), "codex": ("wired", "config"),
                                           "droid": ("skipped", None), "opencode": ("skipped", None),
                                           "pi": ("wired", None)})
        def untouched():
            """Every link's text, and the bytes behind each link that leads to a file Mifal does not write."""
            return {n: (t, None if t.endswith(".pi/agent/AGENTS.md") else data) for n, (t, data) in self.links().items()}

        links = untouched()
        self.assertEqual(links, {n: (t, None if t.endswith(".pi/agent/AGENTS.md") else data)
                                 for n, (t, data) in self.before.items()})
        self.publish(**{"VERSION": "9.9.9\n"})
        result = self.update("--yes")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(untouched(), links)
        self.assertEqual(self.statuses()["claude"], ("wired", "link"))
        self.assertIn("Not wired: Droid", result.stdout.strip().splitlines()[-2])
        link = self.home / ".claude/CLAUDE.md"
        link.unlink()
        link.symlink_to(self.home / ".ai/AGENTS.md")
        links = untouched()
        result = self.update("--yes")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.statuses()["claude"], ("skipped", None))
        self.assertFalse(os.path.lexists(self.home / ".claude/skills/grilling"))
        self.assertIn("Not wired: Claude Code", result.stdout)
        self.assertEqual(untouched(), links)
        self.mifal("uninstall")
        self.assertEqual({n: data for n, (_, data) in self.links().items() if n != ".claude/CLAUDE.md"},
                         {n: data for n, (_, data) in self.before.items() if n != ".claude/CLAUDE.md"})


class FixLines(Plug):
    """Run what doctor prints, from another folder, with the clone at a path with a space."""

    def setUp(self):
        super().setUp()
        moved = self.root / "my clone"
        self.clone.rename(moved)
        self.clone = moved
        self.harness_fakes("claude", "codex")
        self.first = self.claude()
        self.main = self.codex()
        self.install()

    def fixed(self, check):
        doctor = self.doctor()
        self.assertIn(check, doctor.stdout)
        after = doctor.stdout.split(check, 1)[1]
        self.shell(self.command_in(after.split("\n", 2)[1]))
        again = self.doctor()
        self.assertNotIn(check, again.stdout)
        self.assertEqual(again.returncode, 0, again.stdout)

    def test_a_missing_installed_file(self):
        (self.home / ".agents/skills/grilling/SKILL.md").unlink()
        self.fixed("FAIL manifest")

    def test_an_edited_installed_file(self):
        (self.home / ".agents/skills/grilling/SKILL.md").write_text("edited\n")
        self.fixed("FAIL manifest")

    def test_a_missing_command_link(self):
        link = self.home / ".local/bin/mifal"
        link.unlink()
        doctor = self.clone_mifal("doctor", check=False)
        self.shell(self.command_in(doctor.stdout.split("FAIL layout", 1)[1].split("\n")[1]))
        self.assertEqual(self.doctor().returncode, 0)

    def test_a_missing_rules_file(self):
        (self.first / "CLAUDE.md").unlink()
        self.fixed("FAIL guide claude")

    def test_an_edited_block(self):
        rules = self.first / "CLAUDE.md"
        rules.write_text(rules.read_text().replace("<!-- mifal:end", "x\n<!-- mifal:end"))
        self.fixed("FAIL guide claude")

    def test_a_missing_skill_link(self):
        (self.first / "skills/grilling").unlink()
        self.fixed("FAIL skills claude")

    def test_a_removed_key_and_a_removed_config(self):
        (self.main / "config.toml").write_text("[features]\nhooks = true\n")
        self.fixed("FAIL guide codex")
        (self.main / "config.toml").unlink()
        self.fixed("FAIL guide codex")

    def test_an_edited_key_needs_the_person_then_the_command(self):
        config = self.main / "config.toml"
        config.write_text(config.read_text().replace("# mifal:end", "# x\n# mifal:end"))
        doctor = self.doctor()
        fix = doctor.stdout.split("FAIL guide codex", 1)[1].split("\n")[1]
        self.assertIn("remove the lines from # mifal:begin to # mifal:end", fix)
        config.write_text(re.sub(r"(?ms)^# mifal:begin.*?^# mifal:end\n", "", config.read_text()))
        self.shell(self.command_in(fix))
        self.assertEqual(self.doctor().returncode, 0)

    def test_the_target_of_a_link_served_agent_loses_the_block(self):
        self.mifal("uninstall")
        (self.main / "AGENTS.md").unlink()
        (self.home / ".factory").mkdir()
        (self.home / ".factory/AGENTS.md").write_text("droid\n")
        (self.main / "AGENTS.md").symlink_to(self.home / ".factory/AGENTS.md")
        self.harness_fakes("droid")
        self.install()
        (self.home / ".factory/AGENTS.md").write_text("droid\n")
        self.fixed("FAIL guide codex")

    def test_a_missing_manifest(self):
        self.mifal("uninstall")
        doctor = self.clone_mifal("doctor", check=False)
        self.shell(self.command_in(doctor.stdout))
        self.assertEqual(self.doctor().returncode, 0)

    def test_a_home_that_appeared_since_and_a_default_home_left_out(self):
        work = self.codex(".codex-work", hooks=False)
        self.mifal("uninstall")
        self.install("--home", f"codex={work}", "--harness", "codex")
        doctor = self.doctor()
        note = [l for l in doctor.stdout.splitlines() if "default Codex Home" in l]
        self.assertEqual(len(note), 1, doctor.stdout)
        self.shell(self.command_in(note[0]))
        self.assertNotIn("default Codex Home", self.doctor().stdout)

    def fix_under(self, check, doctor=None):
        doctor = doctor or self.doctor()
        self.assertIn(check, doctor.stdout)
        return doctor.stdout.split(check, 1)[1].split("\n")[1]

    def test_an_interrupted_install(self):
        self.release("9.9.9")
        self.install(check=False, MIFAL_TEST_FAIL_AT="before-publication:exit")
        fix = self.fix_under("FAIL manifest: an install was interrupted", self.clone_mifal("doctor", check=False))
        self.assertTrue(self.clone_mifal("doctor", check=False).stdout.startswith("mifal "))
        self.shell(self.command_in(fix), check=False)
        self.assertNotIn("interrupted", self.clone_mifal("doctor", check=False).stdout)

    def test_a_missing_validator_and_ask_matt_skill(self):
        (self.home / ".agents/skills/team-lead/scripts/validate_contracts.py").unlink()
        self.fixed("FAIL validator")
        (self.home / ".agents/skills/ask-matt/SKILL.md").unlink()
        self.fixed("FAIL ask-matt pin")

    def test_a_missing_herdr(self):
        self.unfake("herdr")
        fakes = self.fakebin
        self.fake("brew", f"printf '#!/bin/bash\\necho herdr 0.9.5\\n' > {shlex.quote(str(fakes / 'herdr'))}; "
                          f"chmod 755 {shlex.quote(str(fakes / 'herdr'))}")
        self.shell(self.command_in(self.fix_under("FAIL herdr")))
        self.assertNotIn("FAIL herdr", self.doctor().stdout)

    def test_the_engine_completeness_warning_when_the_clone_is_gone(self):
        url = self.root / "origin"
        shutil.copytree(self.clone, url)
        for command in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
            self.run_cmd("git", "-C", url, *command)
        manifest = self.home / ".agents/mifal/install-manifest.json"
        data = json.loads(manifest.read_text())
        data["source"].update(url=str(url), revision="0" * 40)
        manifest.write_text(json.dumps(data))
        shutil.rmtree(self.clone)
        self.shell(self.command_in(self.fix_under("WARN engine")))
        self.assertNotIn("WARN engine", self.doctor().stdout)

    def test_a_moved_folder_needs_the_person(self):
        shutil.move(self.first, self.home / "moved")
        self.first.symlink_to(self.home / "moved")
        self.assertIn("put the folder back", self.fix_under("FAIL folders"))
        self.first.unlink()
        shutil.move(self.home / "moved", self.first)
        self.assertEqual(self.doctor().returncode, 0)

    def test_an_override_needs_the_person_then_the_command(self):
        (self.first / "CLAUDE.md").unlink()
        override = self.main / "AGENTS.override.md"
        override.write_text("mine\n")
        self.mifal("uninstall")
        (self.main / "AGENTS.md").unlink()
        self.install()
        fix = self.fix_under("FAIL guide codex")
        self.assertIn("remove the override", fix)
        override.unlink()
        self.shell(self.command_in(fix))
        self.assertIn("PASS guide codex", self.doctor().stdout)

    def test_duplicated_blocks_and_a_link_in_place_of_a_block_need_the_person(self):
        rules = self.first / "CLAUDE.md"
        text = rules.read_text()
        block = text[text.index("<!-- mifal:begin"):]
        rules.write_text(text.replace(block, "") + block.replace("@~", "@x~") + block.replace("@~", "@y~"))
        fix = self.fix_under("FAIL guide claude")
        self.assertIn("remove the extra Mifal blocks", fix)
        rules.write_text(text.replace(block, ""))
        self.shell(self.command_in(fix))
        self.assertEqual(self.doctor().returncode, 0)
        (self.home / "elsewhere.md").write_text("mine\n")
        rules.unlink()
        rules.symlink_to(self.home / "elsewhere.md")
        fix = self.fix_under("FAIL guide claude")
        self.assertIn("replace the link", fix)
        rules.unlink()
        rules.write_text("mine\n")
        self.shell(self.command_in(fix))
        self.assertEqual(self.doctor().returncode, 0)

    def test_a_config_toml_that_no_longer_parses_needs_the_person_then_the_command(self):
        config = self.main / "config.toml"
        good = config.read_text()
        config.write_text(good + "[broken\n")
        fix = self.fix_under("FAIL guide codex")
        config.write_text(good)
        self.shell(self.command_in(fix))
        self.assertEqual(self.doctor().returncode, 0)

    def test_a_link_served_agent_keeps_its_link_when_only_the_block_was_lost(self):
        self.mifal("uninstall")
        (self.home / ".factory").mkdir()
        target = self.home / ".factory/AGENTS.md"
        target.write_text("droid\n")
        (self.first / "CLAUDE.md").unlink()
        (self.first / "CLAUDE.md").symlink_to(target)
        self.harness_fakes("droid")
        self.install()
        target.write_text("droid\n")
        fix = self.fix_under("FAIL guide claude")
        self.assertNotIn("replace the link", fix)
        self.shell(self.command_in(fix))
        self.assertEqual(self.doctor().returncode, 0)
        self.assertTrue((self.first / "CLAUDE.md").is_symlink())

    def test_a_link_served_agent_whose_link_was_replaced_by_a_file(self):
        self.mifal("uninstall")
        (self.home / ".factory").mkdir()
        (self.home / ".factory/AGENTS.md").write_text("droid\n")
        (self.main / "AGENTS.md").unlink()
        (self.main / "AGENTS.md").symlink_to(self.home / ".factory/AGENTS.md")
        self.harness_fakes("droid")
        self.install()
        (self.main / "AGENTS.md").unlink()
        (self.main / "AGENTS.md").write_text("own\n")
        self.assertIn("FAIL guide codex: ~/.codex/AGENTS.md holds no Mifal block", self.doctor().stdout)
        self.fixed("FAIL guide codex")

    def test_the_clone_is_gone(self):
        url = self.root / "origin"
        shutil.copytree(self.clone, url)
        for command in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
            self.run_cmd("git", "-C", url, *command)
        manifest = self.home / ".agents/mifal/install-manifest.json"
        data = json.loads(manifest.read_text())
        data["source"].update(url=str(url), revision="0" * 40)
        manifest.write_text(json.dumps(data))
        shutil.rmtree(self.clone)
        (self.home / ".agents/skills/grilling/SKILL.md").unlink()
        doctor = self.doctor()
        fix = doctor.stdout.split("FAIL manifest", 1)[1].split("\n")[1]
        self.assertIn("git clone", fix)
        self.shell(self.command_in(fix))
        self.assertEqual(self.doctor().returncode, 0, self.doctor().stdout)


class UpdateKeepsARemovedKey(Update):
    """A key the person removed stops an update, as before; the install command doctor prints adds it again."""

    def install(self, *args, **kw):
        if not (self.home / ".ai").exists():
            (self.home / ".ai").mkdir()
            (self.home / ".ai/AGENTS.md").write_text(SHARED)
            (self.home / ".codex").mkdir()
            (self.home / ".codex/AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
        return super().install(*args, **kw)

    def test_an_update_stops_on_the_removed_key(self):
        (self.home / ".codex/config.toml").write_text("a = 1\n")
        self.publish(**{"VERSION": "9.9.9\n"})
        result = self.update("--yes")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("block changed since install", result.stdout)
        self.assertEqual((self.home / ".codex/config.toml").read_text(), "a = 1\n")


class Doctor(Plug):
    def test_the_first_line_is_the_version_and_own_skills_are_one_note(self):
        self.harness_fakes("claude")
        self.claude()
        self.install()
        for name in ("mine", "other"):
            (self.home / f".agents/skills/{name}").mkdir()
            (self.home / f".agents/skills/{name}/SKILL.md").write_text("x\n")
        out = self.doctor().stdout
        version = (self.clone / "VERSION").read_text().strip()
        self.assertTrue(out.startswith(f"mifal {version}, installed from {self.clone}"), out)
        self.assertIn("note 2 skills of your own in ~/.agents/skills are not linked into Claude Code; "
                      "Mifal leaves them alone", out)
        self.assertNotIn("mine", out)


if __name__ == "__main__":
    unittest.main()
