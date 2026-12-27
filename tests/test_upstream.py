"""maint/upstream.py: see what changed upstream, take it without losing Mifal's changes, offer Mifal's back."""
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import NO_GIT_MAINTENANCE, REPO, git

TOOL = REPO / "maint" / "upstream.py"
SKILL = "---\nname: foo\n---\n# Foo\n\nStep one.\nStep two.\nStep three.\n"
NOTES = "notes, untouched by Mifal\n"


class Upstream(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mifal-upstream-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(self.root / "home"), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
                    "GIT_COMMITTER_EMAIL": "t@example.com", **NO_GIT_MAINTENANCE,
                    "MIFAL_UPSTREAM_BASE": str(self.root / "remotes"), "MIFAL_UPSTREAM_CACHE": str(self.root / "cache")}
        (self.root / "home").mkdir()
        self.work = self.root / "upstream-work"
        self.git(self.root, "init", "-q", "-b", "main", self.work)
        self.write_upstream({"skills/engineering/foo/SKILL.md": SKILL, "skills/engineering/foo/notes.md": NOTES,
                             "skills/engineering/bar/SKILL.md": "---\nname: bar\n---\n", "prose/guide.md": "v1\n"})
        self.base = self.commit("first")
        self.remote = self.root / "remotes" / "acme" / "skills.git"
        self.git(self.root, "clone", "-q", "--bare", self.work, self.remote)
        self.git(self.work, "remote", "add", "origin", self.remote)
        self.mifal = self.root / "mifal"
        local = SKILL.replace("Step one.", "Step one, as Mifal says it.")
        self.write(self.mifal / "skills/foo/SKILL.md", local)
        self.write(self.mifal / "skills/foo/notes.md", NOTES)
        self.provenance({"format": 1, "components": [
            {"name": "acme-skills", "repo": "acme/skills", "licence": "MIT", "skills": {"foo": {
                "upstream": "skills/engineering/foo", "commit": self.base,
                "tree": self.git(self.work, "rev-parse", f"{self.base}:skills/engineering/foo"),
                "modified": {"changed": ["SKILL.md"]}}}},
            {"name": "acme-prose", "repo": "acme/skills", "licence": "MIT", "revision": self.base,
             "paths": ["skills/frontend/guide.md"], "adaptations": "adapted into local prose"}]})

    def git(self, cwd, *args):
        return git(["git", "-C", cwd, *args], env=self.env).stdout.strip()

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def write_upstream(self, files):
        for rel, text in files.items():
            if text is None:
                (self.work / rel).unlink()
            else:
                self.write(self.work / rel, text)

    def commit(self, message):
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "-q", "-m", message)
        return self.git(self.work, "rev-parse", "HEAD")

    def publish(self, message, files):
        self.write_upstream(files)
        sha = self.commit(message)
        self.git(self.work, "push", "-q", "origin", "main")
        return sha

    def provenance(self, data=None):
        path = self.mifal / "third_party/provenance.json"
        if data is not None:
            self.write(path, json.dumps(data, indent=2) + "\n")
        return json.loads(path.read_text())

    def foo(self):
        return self.provenance()["components"][0]["skills"]["foo"]

    def tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), *args, "--repo", str(self.mifal)], env=self.env,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)


class Upstream2(Upstream):
    """Mifal also ships bar, unchanged."""

    def setUp(self):
        super().setUp()
        self.write(self.mifal / "skills/bar/SKILL.md", "---\nname: bar\n---\n")
        data = self.provenance()
        data["components"][0]["skills"]["bar"] = {
            "upstream": "skills/engineering/bar", "commit": self.base,
            "tree": self.git(self.work, "rev-parse", f"{self.base}:skills/engineering/bar"), "modified": {}}
        self.provenance(data)


class Status(Upstream):
    def test_up_to_date_exits_0(self):
        result = self.tool("status")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("foo: up to date", result.stdout)

    def test_an_upstream_change_is_named_with_its_files_and_exits_1(self):
        self.publish("rework foo", {"skills/engineering/foo/notes.md": "new notes\n",
                                    "skills/engineering/foo/EXTRA.md": "extra\n"})
        result = self.tool("status")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"foo: behind acme/skills by 1 commit")
        self.assertIn("changed notes.md", result.stdout)
        self.assertIn("added EXTRA.md", result.stdout)
        self.assertIn("rework foo", result.stdout)

    def test_upstream_skills_mifal_does_not_ship_are_listed(self):
        self.assertIn("not shipped: skills/engineering/bar", self.tool("status").stdout)

    def test_a_single_revision_component_reports_new_commits_on_its_paths(self):
        self.publish("rewrite the prose", {"prose/guide.md": "v2\n"})
        result = self.tool("status")
        self.assertRegex(result.stdout, r"acme-prose: 1 new upstream commit")

    def test_only_a_hand_adapted_component_moving_exits_0(self):
        self.publish("rewrite the prose", {"prose/guide.md": "v2\n"})
        result = self.tool("status")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Every vendored skill is current", result.stdout)

    def test_a_skill_moved_or_removed_upstream_is_said_so(self):
        self.publish("drop foo", {"skills/engineering/foo/SKILL.md": None, "skills/engineering/foo/notes.md": None})
        result = self.tool("status")
        self.assertEqual(result.returncode, 1)
        self.assertIn("foo: skills/engineering/foo is gone upstream", result.stdout)


class Pull(Upstream):
    def test_an_upstream_change_is_merged_and_mifals_change_is_kept(self):
        head = self.publish("tighten step three", {
            "skills/engineering/foo/SKILL.md": SKILL.replace("Step three.", "Step three, tightened.")})
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = (self.mifal / "skills/foo/SKILL.md").read_text()
        self.assertIn("Step one, as Mifal says it.", text)
        self.assertIn("Step three, tightened.", text)
        self.assertEqual(self.foo()["commit"], head)
        self.assertEqual(self.foo()["tree"], self.git(self.work, "rev-parse", f"{head}:skills/engineering/foo"))
        self.assertEqual(self.foo()["modified"], {"changed": ["SKILL.md"]})

    MAP = "skills/engineering-workflow/references/workflow-map.md"

    def pin_ask_matt(self, digest):
        self.write(self.mifal / "skills/ask-matt/SKILL.md", "---\nname: ask-matt\n---\nthe router\n")
        self.write(self.mifal / self.MAP, f"# Workflow map\n\nAsk Matt body: sha256:{digest}\n")
        return hashlib.sha256((self.mifal / "skills/ask-matt/SKILL.md").read_bytes()).hexdigest()

    def test_a_pull_says_when_the_workflow_map_pins_another_ask_matt_body(self):
        actual = self.pin_ask_matt("0" * 64)
        self.publish("tighten step three", {
            "skills/engineering/foo/SKILL.md": SKILL.replace("Step three.", "Step three, tightened.")})
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Ask Matt body", result.stdout)
        self.assertIn(f"sha256:{actual}", result.stdout)

    def test_a_pull_stays_quiet_when_the_workflow_map_pins_the_current_ask_matt_body(self):
        actual = self.pin_ask_matt("0" * 64)
        self.write(self.mifal / self.MAP, f"# Workflow map\n\nAsk Matt body: sha256:{actual}\n")
        self.publish("tighten step three", {
            "skills/engineering/foo/SKILL.md": SKILL.replace("Step three.", "Step three, tightened.")})
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("Ask Matt body", result.stdout)

    def test_when_upstream_takes_mifals_change_the_skill_is_recorded_as_unmodified(self):
        self.publish("take Mifal's wording", {
            "skills/engineering/foo/SKILL.md": (self.mifal / "skills/foo/SKILL.md").read_text()})
        self.assertEqual(self.tool("pull", "foo").returncode, 0)
        self.assertEqual(self.foo()["modified"], {})
        self.assertEqual(self.tool("diff", "foo").stdout, "")

    def test_upstream_additions_and_deletions_of_untouched_files_are_applied(self):
        self.publish("restructure", {"skills/engineering/foo/notes.md": None,
                                     "skills/engineering/foo/STEPS.md": "steps\n"})
        self.assertEqual(self.tool("pull", "foo").returncode, 0)
        self.assertFalse((self.mifal / "skills/foo/notes.md").exists())
        self.assertEqual((self.mifal / "skills/foo/STEPS.md").read_text(), "steps\n")

    def test_a_conflict_leaves_markers_lists_the_file_and_exits_1(self):
        self.publish("reword step one", {
            "skills/engineering/foo/SKILL.md": SKILL.replace("Step one.", "Step one, as upstream says it.")})
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("conflict skills/foo/SKILL.md", result.stdout)
        text = (self.mifal / "skills/foo/SKILL.md").read_text()
        self.assertIn("<<<<<<< mifal", text)
        self.assertIn("Step one, as Mifal says it.", text)
        self.assertIn("Step one, as upstream says it.", text)

    def test_a_file_mifal_changed_and_upstream_deleted_is_kept_and_reported(self):
        (self.mifal / "skills/foo/notes.md").write_text("Mifal's notes\n")
        self.publish("drop notes", {"skills/engineering/foo/notes.md": None})
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 1)
        self.assertIn("conflict skills/foo/notes.md: deleted upstream, changed by Mifal", result.stdout)
        self.assertEqual((self.mifal / "skills/foo/notes.md").read_text(), "Mifal's notes\n")

    def test_up_to_date_pull_changes_nothing(self):
        before = (self.mifal / "third_party/provenance.json").read_bytes()
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 0)
        self.assertEqual((self.mifal / "third_party/provenance.json").read_bytes(), before)

    def test_a_symlink_in_the_skill_is_refused_before_any_write(self):
        foreign = self.root / "foreign.md"
        foreign.write_text(NOTES)
        (self.mifal / "skills/foo/notes.md").unlink()
        (self.mifal / "skills/foo/notes.md").symlink_to(foreign)
        before = (self.mifal / "third_party/provenance.json").read_bytes()
        self.publish("upstream notes", {"skills/engineering/foo/notes.md": "upstream replacement\n",
                                        "skills/engineering/foo/SKILL.md": SKILL + "More.\n"})
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn("skills/foo/notes.md is a symlink", result.stderr)
        self.assertEqual(foreign.read_text(), NOTES)
        self.assertNotIn("More.", (self.mifal / "skills/foo/SKILL.md").read_text())
        self.assertEqual((self.mifal / "third_party/provenance.json").read_bytes(), before)

    def test_a_linked_skill_folder_is_refused(self):
        elsewhere = self.root / "elsewhere-foo"
        (self.mifal / "skills/foo").rename(elsewhere)
        (self.mifal / "skills/foo").symlink_to(elsewhere)
        self.publish("tighten step three", {
            "skills/engineering/foo/SKILL.md": SKILL.replace("Step three.", "Step three, tightened.")})
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertNotIn("tightened", (elsewhere / "SKILL.md").read_text())

    def test_a_symlink_upstream_is_refused_before_any_write(self):
        (self.work / "skills/engineering/foo/link.md").symlink_to("notes.md")
        self.write_upstream({"skills/engineering/foo/SKILL.md": SKILL + "More.\n"})
        self.commit("add a link")
        self.git(self.work, "push", "-q", "origin", "main")
        before = (self.mifal / "third_party/provenance.json").read_bytes()
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn("link.md is a symlink", result.stderr)
        self.assertNotIn("More.", (self.mifal / "skills/foo/SKILL.md").read_text())
        self.assertEqual((self.mifal / "third_party/provenance.json").read_bytes(), before)

    def test_an_upstream_executable_arrives_executable(self):
        upstream = self.work / "skills/engineering/foo/run.sh"
        self.write(upstream, "#!/bin/sh\nexit 0\n")
        upstream.chmod(0o755)
        self.commit("executable helper")
        self.git(self.work, "push", "-q", "origin", "main")
        self.assertEqual(self.tool("pull", "foo").returncode, 0)
        self.assertEqual(stat.S_IMODE((self.mifal / "skills/foo/run.sh").stat().st_mode), 0o755)

    def test_an_unknown_skill_is_refused(self):
        result = self.tool("pull", "nope")
        self.assertEqual(result.returncode, 2)
        self.assertIn("nope", result.stdout + result.stderr)


class Report(Upstream):
    SKIP = "skills/engineering/bar"

    def record(self, **keys):
        data = self.provenance()
        data["components"][0].update(keys)
        self.provenance(data)

    def test_a_decided_skip_is_quiet(self):
        self.record(skipped={self.SKIP: "not wanted"})
        self.assertNotIn("skills/engineering/bar", self.tool("status").stdout)

    def test_a_new_skill_in_a_watched_folder_holding_nothing_of_ours_is_named(self):
        self.record(watch=["skills/in-progress"])
        self.publish("try baz", {"skills/in-progress/baz/SKILL.md": "---\nname: baz\n---\n"})
        result = self.tool("status")
        self.assertIn("acme/skills: new, not shipped: skills/in-progress/baz", result.stdout)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_renamed_skill_is_named_with_both_paths(self):
        self.git(self.work, "mv", "skills/engineering/foo", "skills/engineering/fizz")
        self.publish("rename foo", {"skills/engineering/fizz/SKILL.md": SKILL.replace("name: foo", "name: fizz")})
        result = self.tool("status")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("foo: skills/engineering/foo was renamed to skills/engineering/fizz", result.stdout)
        self.assertNotIn("not shipped: skills/engineering/fizz", result.stdout)
        pulled = self.tool("pull", "foo")
        self.assertEqual(pulled.returncode, 1, pulled.stdout + pulled.stderr)
        self.assertIn("was renamed to skills/engineering/fizz", pulled.stdout)

    def test_a_skipped_skill_removed_upstream_is_said_once_the_record_is_stale(self):
        self.record(skipped={self.SKIP: "not wanted"})
        self.publish("drop bar", {"skills/engineering/bar/SKILL.md": None})
        result = self.tool("status")
        self.assertIn("acme/skills: skipped skills/engineering/bar is gone upstream", result.stdout)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class PullSeveral(Upstream2):
    def test_a_removed_skill_is_reported_and_the_rest_are_still_pulled(self):
        self.publish("drop bar, tighten foo", {
            "skills/engineering/bar/SKILL.md": None,
            "skills/engineering/foo/SKILL.md": SKILL.replace("Step three.", "Step three, tightened.")})
        result = self.tool("pull", "bar", "foo")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("bar: skills/engineering/bar is gone upstream", result.stdout)
        self.assertIn("tightened", (self.mifal / "skills/foo/SKILL.md").read_text())
        self.assertTrue((self.mifal / "skills/bar/SKILL.md").exists())
        self.assertEqual(self.provenance()["components"][0]["skills"]["bar"]["commit"], self.base)

    def test_all_clean_takes_every_clean_skill_and_leaves_a_conflicting_one_untouched(self):
        self.publish("reword foo, grow bar", {
            "skills/engineering/foo/SKILL.md": SKILL.replace("Step one.", "Step one, as upstream says it."),
            "skills/engineering/foo/EXTRA.md": "extra\n",
            "skills/engineering/bar/SKILL.md": "---\nname: bar\n---\nmore\n"})
        before = (self.mifal / "skills/foo/SKILL.md").read_bytes()
        result = self.tool("pull", "--all", "--clean")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("foo: left out: conflict in skills/foo/SKILL.md", result.stdout)
        self.assertEqual((self.mifal / "skills/foo/SKILL.md").read_bytes(), before)
        self.assertFalse((self.mifal / "skills/foo/EXTRA.md").exists())
        self.assertEqual(self.foo()["commit"], self.base)
        self.assertIn("more", (self.mifal / "skills/bar/SKILL.md").read_text())

    def test_all_leaves_out_a_skill_it_cannot_copy_and_takes_the_rest(self):
        (self.work / "skills/engineering/foo/link.md").symlink_to("notes.md")
        self.publish("link in foo, grow bar", {"skills/engineering/bar/SKILL.md": "---\nname: bar\n---\nmore\n"})
        result = self.tool("pull", "--all")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("foo: left out: skills/engineering/foo/link.md is a symlink", result.stdout)
        self.assertIn("more", (self.mifal / "skills/bar/SKILL.md").read_text())

    def test_all_with_nothing_behind_exits_0_and_changes_nothing(self):
        before = (self.mifal / "third_party/provenance.json").read_bytes()
        result = self.tool("pull", "--all", "--clean")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.mifal / "third_party/provenance.json").read_bytes(), before)


class Unreachable(Upstream2):
    """One upstream is deleted or cannot be reached."""

    def setUp(self):
        super().setUp()
        data = self.provenance()
        data["components"].append({"name": "gone", "repo": "gone/repo", "licence": "MIT", "skills": {"baz": {
            "upstream": "skills/baz", "commit": self.base, "tree": "0" * 40, "modified": {}}}})
        data["components"].append({"name": "gone-prose", "repo": "gone/prose", "licence": "MIT",
                                   "revision": self.base, "paths": []})
        self.provenance(data)
        self.head = self.publish("grow bar", {"skills/engineering/bar/SKILL.md": "---\nname: bar\n---\nmore\n"})

    def test_status_names_it_and_checks_the_others(self):
        result = self.tool("status")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("bar: behind acme/skills", result.stdout)
        self.assertRegex(result.stdout, r"(?m)^gone/repo: left out: cannot clone ")
        self.assertRegex(result.stdout, r"(?m)^gone/prose: left out: cannot clone ")
        self.assertNotIn("Every vendored skill is current", result.stdout)

    def test_pull_all_takes_the_others_and_says_what_it_left_out(self):
        result = self.tool("pull", "--all", "--clean")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"(?m)^baz: left out: cannot clone ")
        self.assertIn("more", (self.mifal / "skills/bar/SKILL.md").read_text())


class RenamedAndEdited(Upstream):
    def test_the_record_can_name_the_old_path_so_the_skill_can_be_pulled(self):
        self.git(self.work, "mv", "skills/engineering/foo", "skills/engineering/fu")
        head = self.publish("rename and reword", {
            "skills/engineering/fu/SKILL.md": SKILL.replace("Step three.", "Step three, tightened.")})
        data = self.provenance()
        data["components"][0]["skills"]["foo"].update(upstream="skills/engineering/fu", was="skills/engineering/foo")
        self.provenance(data)
        self.assertIn("Step one, as Mifal says it.", self.tool("diff", "foo").stdout)
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = (self.mifal / "skills/foo/SKILL.md").read_text()
        self.assertIn("Step one, as Mifal says it.", text)
        self.assertIn("Step three, tightened.", text)
        self.assertEqual(self.foo()["commit"], head)
        self.assertNotIn("was", self.foo())


class FailedDownload(Upstream):
    """The cache is a partial clone, so reading a file can need the network."""

    def setUp(self):
        super().setUp()
        self.publish("new notes", {"skills/engineering/foo/notes.md": "new notes\n"})
        fake = self.root / "bin/git"
        fake.parent.mkdir()
        fake.write_text('#!/bin/sh\ncase "$*" in *"cat-file blob"*) echo "fatal: could not fetch" >&2; exit 128;; '
                        'esac\nexec /usr/bin/git "$@"\n')
        fake.chmod(0o755)
        self.env["PATH"] = f"{fake.parent}:{self.env['PATH']}"

    def test_pull_all_names_the_skill_it_left_out(self):
        result = self.tool("pull", "--all", "--clean")
        self.assertNotIn("Traceback", result.stderr)
        self.assertRegex(result.stdout, r"(?m)^foo: left out: .*could not fetch")
        self.assertEqual((self.mifal / "skills/foo/notes.md").read_text(), NOTES)

    def test_pull_of_one_skill_exits_3(self):
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_any_other_failure_exits_3_and_never_reads_as_behind(self):
        (self.mifal / "third_party/provenance.json").write_text("{")
        result = self.tool("status")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)


class CaseOnlyRename(Upstream):
    """notes.md becomes NOTES.md upstream; on a Mac's disk the two names are one file."""

    def rename(self, text=None):
        self.git(self.work, "mv", "skills/engineering/foo/notes.md", "skills/engineering/foo/NOTES.md")
        if text:
            (self.work / "skills/engineering/foo/NOTES.md").write_text(text)
        self.publish("shout", {})

    def names(self):
        return sorted(os.listdir(self.mifal / "skills/foo"))

    def test_the_file_arrives_under_its_new_name(self):
        self.rename()
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.names(), ["NOTES.md", "SKILL.md"])
        self.assertEqual((self.mifal / "skills/foo/NOTES.md").read_text(), NOTES)
        self.assertEqual(self.foo()["modified"], {"changed": ["SKILL.md"]})

    def test_a_file_mifal_changed_is_not_overwritten_by_its_new_spelling(self):
        (self.mifal / "skills/foo/notes.md").write_text("Mifal's notes\n")
        self.rename("upstream's notes\n")
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual((self.mifal / "skills/foo/notes.md").read_text(), "Mifal's notes\n")
        self.assertIn("conflict skills/foo/", result.stdout)


class NoLongerASkill(Upstream):
    def setUp(self):
        super().setUp()
        self.publish("foo keeps only a readme", {"skills/engineering/foo/SKILL.md": None,
                                                  "skills/engineering/foo/README.md": "moved on\n"})

    def test_status_says_it_is_gone(self):
        result = self.tool("status")
        self.assertIn("foo: skills/engineering/foo is gone upstream", result.stdout)

    def test_pull_keeps_mifals_skill_and_says_so(self):
        for args in (("foo",), ("--all", "--clean")):
            with self.subTest(args=args):
                result = self.tool("pull", *args)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("is gone upstream", result.stdout)
                self.assertTrue((self.mifal / "skills/foo/SKILL.md").is_file())


class NewCategory(Upstream):
    def test_a_skill_in_a_new_category_folder_is_named(self):
        self.publish("add design", {"skills/design/moodboard/SKILL.md": "---\nname: moodboard\n---\n"})
        result = self.tool("status")
        self.assertIn("acme/skills: new, not shipped: skills/design/moodboard", result.stdout)


class ExecutableBit(Upstream):
    def test_a_change_of_the_bit_alone_is_taken(self):
        (self.work / "skills/engineering/foo/notes.md").chmod(0o755)
        self.publish("make notes runnable", {})
        result = self.tool("pull", "foo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.mifal / "skills/foo/notes.md").stat().st_mode & stat.S_IXUSR)


class Diff(Upstream):
    def test_diff_shows_mifals_change_against_the_recorded_upstream(self):
        result = self.tool("diff", "foo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--- a/skills/engineering/foo/SKILL.md", result.stdout)
        self.assertIn("-Step one.", result.stdout)
        self.assertIn("+Step one, as Mifal says it.", result.stdout)
        self.assertNotIn("notes.md", result.stdout)

    def test_a_file_without_a_final_newline_gives_a_patch_git_applies(self):
        path = self.mifal / "skills/foo/SKILL.md"
        path.write_text(path.read_text().rstrip("\n"))
        result = self.tool("diff", "foo")
        check = subprocess.run(["git", "apply", "--check", "-"], cwd=self.work, env=self.env, input=result.stdout,
                               text=True, capture_output=True)
        self.assertEqual(check.returncode, 0, check.stderr + result.stdout)


WORKFLOW = REPO / ".github" / "workflows" / "upstream.yml"
BOT = "41898282+github-actions[bot]@users.noreply.github.com"
GH = """#!/bin/bash
printf '%s\\n' "$*" >> "$STUB/calls"
while [ $# -gt 0 ]; do
    [ "$1" = --body-file ] && cp "$2" "$STUB/$kind.md"
    case "$1" in pr|issue) kind="$1" ;; esac
    case "$1" in list) cat "$STUB/$kind" 2>/dev/null ;; create) [ ! -e "$STUB/$kind-refused" ] || exit 1 ;; esac
    shift
done
"""


def run_block(step):
    """The `run: |` script of the workflow step with this name."""
    lines = WORKFLOW.read_text().split(f"- name: {step}\n", 1)[1].split("run: |\n", 1)[1].split("\n")
    block = []
    for line in lines:
        if line and not line.startswith(" " * 10):
            break
        block.append(line[10:])
    return "\n".join(block)


class Workflow(unittest.TestCase):
    """The publish job's script against a throwaway repository, with gh stubbed."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mifal-weekly-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.stub, self.report, self.repo = self.root / "stub", self.root / "tmp" / "report", self.root / "repo"
        for folder in (self.stub, self.report, self.root / "home", self.root / "bin"):
            folder.mkdir(parents=True)
        (self.root / "bin/gh").write_text(GH)
        (self.root / "bin/gh").chmod(0o755)
        self.env = {"PATH": f"{self.root / 'bin'}:/usr/bin:/bin", "HOME": str(self.root / "home"),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com", **NO_GIT_MAINTENANCE,
                    "STUB": str(self.stub), "RUNNER_TEMP": str(self.root / "tmp"), "GH_TOKEN": "stub",
                    "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "acme/mifal",
                    "GITHUB_RUN_ID": "99", "CHECK": "success"}
        self.git(self.root, "init", "-q", "--bare", "-b", "main", self.root / "origin.git")
        self.git(self.root, "clone", "-q", self.root / "origin.git", self.repo)
        (self.repo / "skills").mkdir()
        (self.repo / "skills/a.md").write_text("one\n")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "first")
        self.git(self.repo, "push", "-q", "origin", "HEAD:main")
        self.main = self.git(self.repo, "rev-parse", "HEAD")
        self.reports(status="a: up to date\n", pull="")

    def git(self, cwd, *args):
        return git(["git", "-C", cwd, *args], env=self.env).stdout.strip()

    def reports(self, status, pull, patch=None, code="0"):
        (self.report / "status.txt").write_text(status)
        (self.report / "pull.txt").write_text(pull)
        (self.report / "tests.log").write_text("Ran 3 tests\nOK\n")
        (self.report / "tests.code").write_text(code + "\n")
        (self.report / "change.patch").write_text("" if patch is None else patch)

    def patch(self, text="two\n"):
        self.git(self.repo, "checkout", "-q", "--detach", self.main)
        (self.repo / "skills/a.md").write_text(text)
        diff = git(["git", "-C", self.repo, "diff"], env=self.env).stdout
        self.git(self.repo, "checkout", "-q", "skills/a.md")
        return diff

    def publish(self):
        self.git(self.repo, "checkout", "-q", "--detach", self.main)
        result = subprocess.run(["bash", "-e", "-c", run_block("Open or refresh the pull request and the issue")],
                                cwd=self.repo, env=self.env, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.stub / "calls"
        return calls.read_text() if calls.exists() else ""

    def branch(self, what="%s"):
        return self.git(self.root / "origin.git", "log", "-1", f"--format={what}", "upstream/weekly")

    def test_a_pulled_change_opens_one_pull_request_with_its_test_results(self):
        self.reports("a: behind x by 1 commit\n", "update skills/a.md\n", self.patch(), code="1")
        calls = self.publish()
        self.assertIn("pr create", calls)
        self.assertNotIn("issue create", calls)
        self.assertNotIn("merge", calls)
        body = (self.stub / "pr.md").read_text()
        self.assertIn("tests/run.sh exited 1", body)
        self.assertIn("    Ran 3 tests", body)
        self.assertEqual(self.branch(), "Weekly upstream sync")
        self.assertEqual(self.git(self.root / "origin.git", "rev-parse", "main"), self.main)

    def test_an_open_pull_request_is_refreshed(self):
        (self.stub / "pr").write_text("7\n")
        self.reports("", "", self.patch())
        self.publish()
        self.reports("", "", self.patch("three\n"))
        calls = self.publish()
        self.assertIn("pr edit 7", calls)
        self.assertNotIn("pr create", calls)
        self.assertEqual(self.git(self.root / "origin.git", "show", "upstream/weekly:skills/a.md"), "three")

    def test_a_persons_commit_on_the_branch_is_not_overwritten(self):
        self.reports("", "", self.patch())
        self.publish()
        self.git(self.repo, "checkout", "-q", "upstream/weekly")
        self.git(self.repo, "commit", "-q", "--allow-empty", "-m", "my fix")
        self.git(self.repo, "push", "-q", "origin", "upstream/weekly")
        self.reports("", "", self.patch("three\n"))
        self.publish()
        self.assertEqual(self.branch(), "my fix")
        self.assertIn("not refreshed", (self.stub / "issue.md").read_text())

    def test_a_skill_left_out_a_new_skill_and_ask_matt_are_said_in_the_issue(self):
        self.reports("ask-matt: behind x by 1 commit\nx: new, not shipped: skills/in-progress/baz\n",
                     "ask-matt: left out: conflict in skills/ask-matt/SKILL.md\n")
        calls = self.publish()
        self.assertIn("issue create", calls)
        self.assertNotIn("pr create", calls)
        body = (self.stub / "issue.md").read_text()
        for text in ("    ask-matt: left out: conflict", "    x: new, not shipped:", "workflow-map.md"):
            self.assertIn(text, body)

    def test_a_refused_pull_request_is_said_in_the_issue_with_a_compare_link(self):
        (self.stub / "pr-refused").write_text("")
        self.reports("", "", self.patch())
        self.publish()
        self.assertIn("https://github.com/acme/mifal/compare/main...upstream/weekly",
                      (self.stub / "issue.md").read_text())

    def test_nothing_waiting_closes_the_issue(self):
        (self.stub / "issue").write_text("14\n")
        calls = self.publish()
        self.assertIn("issue close 14", calls)

    def test_an_upstream_that_could_not_be_checked_is_said_in_the_issue(self):
        self.reports("gone/prose: left out: cannot clone it\n", "")
        calls = self.publish()
        self.assertIn("issue create", calls)
        self.assertIn("gone/prose: left out", (self.stub / "issue.md").read_text())

    def test_every_job_that_runs_the_suite_has_the_release_tags_it_needs(self):
        for workflow in sorted(WORKFLOW.parent.glob("*.yml")):
            for job in re.split(r"(?m)^(?=  [\w-]+:\n)", workflow.read_text().split("\njobs:\n", 1)[1]):
                if "tests/run.sh" in job:
                    with self.subTest(workflow=workflow.name, job=job.split(":")[0].strip()):
                        self.assertIn("fetch-depth: 0", job)

    def test_a_check_that_did_not_finish_is_reported_and_closes_nothing(self):
        for result in ("cancelled", "failure"):
            for number in ("", "14\n"):
                with self.subTest(result=result, open_issue=bool(number)):
                    (self.stub / "issue").write_text(number)
                    (self.stub / "calls").unlink(missing_ok=True)
                    for report in self.report.iterdir():
                        report.unlink()
                    self.env["CHECK"] = result
                    calls = self.publish()
                    self.assertIn("issue comment 14" if number else "issue create", calls)
                    self.assertIn("did not finish", calls)
                    self.assertIn("/acme/mifal/actions/runs/99", calls)
                    self.assertNotIn("issue close", calls)
                    self.assertNotIn("pr create", calls)

    def test_a_report_that_did_not_arrive_closes_nothing(self):
        (self.stub / "issue").write_text("14\n")
        for report in self.report.iterdir():
            report.unlink()
        result = subprocess.run(["bash", "-e", "-c", run_block("Open or refresh the pull request and the issue")],
                                cwd=self.repo, env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.stub / "calls").exists() and "issue" in (self.stub / "calls").read_text())

    def test_publish_runs_after_a_failed_or_cancelled_check(self):
        check, publish = WORKFLOW.read_text().split("\n  publish:\n")
        self.assertIn("if: always() && needs.check.result != 'skipped'", publish)
        self.assertIn("CHECK: ${{ needs.check.result }}", publish)
        self.assertIn("timeout-minutes: 300", check)

    def test_the_job_that_runs_upstream_content_cannot_write(self):
        check, publish = WORKFLOW.read_text().split("\n  publish:\n")
        self.assertIn("persist-credentials: false", check)
        self.assertNotIn(": write", check)
        self.assertNotIn("GH_TOKEN", check)
        self.assertNotIn("${{", "".join(run_block(n) for n in (
            "What changed upstream since each recorded commit", "Take every clean change",
            "Run the tests", "Open or refresh the pull request and the issue")))


class WorkflowCheck(Upstream2):
    """The read-only job's scripts against a throwaway checkout and upstream."""

    def test_the_clean_changes_are_sealed_in_a_patch_and_the_test_result_recorded(self):
        self.write(self.mifal / "maint/upstream.py", TOOL.read_text())
        self.write(self.mifal / "maint/rebuild-inventory.sh", "echo rebuilt > skills/inventory.md\n")
        self.write(self.mifal / "tests/run.sh", "echo one test failed\nexit 1\n")
        self.git(self.root, "init", "-q", "-b", "main", self.mifal)
        self.git(self.mifal, "add", "-A")
        self.git(self.mifal, "commit", "-q", "-m", "mifal")
        self.publish("reword foo, grow bar", {
            "skills/engineering/foo/SKILL.md": SKILL.replace("Step one.", "Step one, as upstream says it."),
            "skills/engineering/bar/SKILL.md": "---\nname: bar\n---\n::error::$(touch pwned)\n"})
        env = {**self.env, "RUNNER_TEMP": str(self.root / "tmp")}
        for step in ("What changed upstream since each recorded commit", "Take every clean change", "Run the tests"):
            result = subprocess.run(["bash", "-e", "-c", run_block(step)], cwd=self.mifal, env=env,
                                    capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(result.returncode, 0, step + result.stdout + result.stderr)
        report = self.root / "tmp/report"
        patch = (report / "change.patch").read_text()
        self.assertIn("+::error::$(touch pwned)", patch)
        self.assertIn("skills/inventory.md", patch)
        self.assertNotIn("skills/foo", patch)
        self.assertIn("foo: left out", (report / "pull.txt").read_text())
        self.assertEqual((report / "tests.code").read_text(), "1\n")
        self.assertFalse((self.mifal / "pwned").exists())

    def test_a_rename_that_only_changes_case_reaches_the_patch(self):
        self.write(self.mifal / "maint/upstream.py", TOOL.read_text())
        self.write(self.mifal / "maint/rebuild-inventory.sh", "true\n")
        self.git(self.root, "init", "-q", "-b", "main", self.mifal)
        self.git(self.mifal, "add", "-A")
        self.git(self.mifal, "commit", "-q", "-m", "mifal")
        self.git(self.work, "mv", "skills/engineering/foo/notes.md", "skills/engineering/foo/NOTES.md")
        self.publish("shout", {})
        env = {**self.env, "RUNNER_TEMP": str(self.root / "tmp")}
        for step in ("What changed upstream since each recorded commit", "Take every clean change"):
            result = subprocess.run(["bash", "-e", "-c", run_block(step)], cwd=self.mifal, env=env,
                                    capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(result.returncode, 0, step + result.stdout + result.stderr)
        names = self.git(self.mifal, "ls-files", "skills/foo").splitlines()
        self.assertEqual(names, ["skills/foo/NOTES.md", "skills/foo/SKILL.md"])

class RealProvenance(unittest.TestCase):
    def test_every_vendored_skill_names_a_github_repo_and_a_folder_the_tool_can_fetch(self):
        data = json.loads((REPO / "third_party/provenance.json").read_text())
        for c in data["components"]:
            for name, s in c.get("skills", {}).items():
                with self.subTest(skill=name):
                    self.assertRegex(c["repo"], r"^[\w.-]+/[\w.-]+$")
                    self.assertTrue((REPO / "skills" / name).is_dir())
                    self.assertFalse(s["upstream"].startswith("/"))

    def test_matts_in_progress_folder_is_watched_and_every_skip_has_a_reason(self):
        data = json.loads((REPO / "third_party/provenance.json").read_text())
        components = {c["name"]: c for c in data["components"]}
        self.assertIn("skills/in-progress", components["mattpocock-skills"]["watch"])
        for name in ("perfect-docs", "setup-ts-deep-modules", "ea", "software-factory"):
            self.assertIn(f"skills/in-progress/{name}", components["mattpocock-skills"]["skipped"])
        for c in data["components"]:
            shipped = {s["upstream"] for s in c.get("skills", {}).values()}
            for path, reason in c.get("skipped", {}).items():
                with self.subTest(skip=path):
                    self.assertTrue(reason.strip())
                    self.assertNotIn(path, shipped)

    def test_the_tool_is_not_shipped_to_users(self):
        sys.path.insert(0, str(REPO / "lib"))
        from mifal import install
        self.assertNotIn("maint", install.ENGINE_SOURCES)


if __name__ == "__main__":
    unittest.main()
