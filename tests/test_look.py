"""tools/look.py from its command line: what it finds on real pages, and how it behaves around agent-browser."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from pathlib import Path

from support import PYTHON, REPO

LOOK = REPO / "tools/look.py"
SIZES = ("1440x900", "390x844", "375x553", "844x390", "320x256")
MODES = ("", "reduced-", "noscript-")

# A stand-in for agent-browser that answers in the shapes agent-browser 0.45 prints. It is bash and uses builtins
# only: a run calls it more than a hundred times, and starting Python each time made these tests take a minute.
STUB = r"""#!/bin/bash
echo "${!AGENT_BROWSER_@}|$*" >> "$STUB/log"
[[ $* == *--profile* ]] && launched=true || launched=false  # another profile starts another Chrome
while [[ $1 == --* ]]; do if [[ $1 == --json ]]; then shift; else shift 2; fi; done
ok() { [[ $1 ]] && data=", ${1#?}" || data='}'  # with whether this command had to start a Chrome
  printf '{"success": true, "data": {"lifecycle": {"launched": %s}%s, "error": null}\n' "$launched" "$data"; exit 0; }
fail() { printf '{"success": false, "data": null, "error": "%s"}\n' "$1"; exit 1; }
[[ $1 == "$STUB_FAIL" ]] && fail "Failed to read: Resource temporarily unavailable"
if [[ $1 == "$STUB_LOSE" ]]; then  # the browser goes away under this command, as many times as asked
  echo >> "$STUB/losses"; losses=0; while read -r _; do ((losses++)); done < "$STUB/losses"
  if ((losses <= STUB_LOSSES)); then : > "$STUB/chrome"; [[ $STUB_LOST ]] && fail "$STUB_LOST"; fi; fi
if [[ $1 == close ]]; then : > "$STUB/chrome"; ok; fi
[[ -s $STUB/chrome ]] || launched=true; echo up > "$STUB/chrome"
[[ $1 == "$STUB_HANG" ]] && exec /bin/sleep 30
case $1 in
  batch) read -r -d '' commands
    if [[ $STUB_FAIL == screenshot && $commands == *screenshot* ]]; then
      echo '[{"success": false, "error": "Failed to read: Resource temporarily unavailable"}]'; exit 1; fi
    echo '[{"success": true, "result": {"lifecycle": {"launched": '$launched'}}, "error": null}]' ;;
  eval) read -r -d '' script
    if [[ $script == *__pulse* ]]; then  # ten seconds pass between one feel of the page and the next
      echo >> "$STUB/pulses"; pulses=0; while read -r _; do ((pulses++)); done < "$STUB/pulses"
      ok "{\"result\": {\"at\": ${pulses}0000, \"busy\": 0, \"text\": \"words\", \"height\": 0, \"latest\": 0, \"moved\": $STUB_MOVED}}"
    fi
    ok "{\"result\": $(<"$STUB/page.json")}" ;;
  errors) [[ $2 == --clear ]] && ok '{"errors": []}'; ok "{\"errors\": $(<"$STUB/errors.json")}" ;;
  pdf) echo made > "$2"; ok ;;
  record)
    [[ $2 == start ]] && { echo made > "$3"; ok; }
    echo stop >> "$STUB/stops"; stops=0; while read -r _; do ((stops++)); done < "$STUB/stops"
    ((stops <= STUB_FILM_FAILURES)) && fail "ffmpeg write failed: Broken pipe (os error 32)"
    ok '{"frames": 100}' ;;
  *) ok ;;
esac
"""


class Stubbed(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mifal-look-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.out = self.root / "out"
        self.log = self.root / "log"
        self.command("agent-browser", STUB)
        self.command("ffmpeg", '#!/bin/bash\necho sheet > "${@: -1}"\n')

    def command(self, name, body):
        path = self.bin / name
        path.write_text(body)
        path.chmod(0o755)

    def look(self, *args, **page):
        return subprocess.run(self.command_line(*args, **page), capture_output=True, text=True, env=self.env, timeout=120)

    def command_line(self, *args, out=True, env=None, status=200, lost=(), overlaps=(), overflow=0, errors=(), fail="",
                     film_failures=0, moved=False, links=(), grows=0):
        """The command, for a stand-in page that is as told; self.env is what it runs in."""
        page = {"status": status, "matched": 0, "stops": [0], "ys": [0], "links": list(links), "lost": list(lost), "seen": [],
                "overlaps": list(overlaps), "overflow": overflow, "words": True, "held": [], "apart": [], "more": [0] * grows}
        (self.root / "page.json").write_text(json.dumps(page))
        (self.root / "errors.json").write_text(json.dumps(list(errors)))
        self.env = {"PATH": str(self.bin), "HOME": str(self.root), "STUB": str(self.root), "STUB_FAIL": fail,
                    "STUB_FILM_FAILURES": str(film_failures), "STUB_MOVED": json.dumps(moved), **(env or {})}
        args = ["http://127.0.0.1:9/page", *(["--out", str(self.out)] if out else []), *args]
        return [PYTHON, str(LOOK), *args]

    def calls(self):
        """(AGENT_BROWSER_ variables it was given, its arguments) for each call."""
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [(line.split("|")[0].split(), line.split("|", 1)[1].split()) for line in lines]

    def commands(self, name):
        return [argv for _, argv in self.calls() if name in argv]

    def assert_closed(self):
        self.assertIn("close", self.calls()[-1][1])

    def test_the_options_of_the_contract_are_the_only_ones(self):
        for args, out in ((("--no-film",), False), (("--width", "800"), True)):
            with self.subTest(args=args):
                result = self.look(*args, out=out)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(self.calls(), [])

    def test_a_folder_that_holds_something_is_refused_and_left_alone(self):
        self.out.mkdir()
        (self.out / "mine.txt").write_text("mine")
        result = self.look()
        self.assertEqual(result.returncode, 2)
        self.assertIn("not empty", result.stderr)
        self.assertEqual([p.name for p in self.out.iterdir()], ["mine.txt"])
        self.assertEqual(self.calls(), [])

    def test_a_file_in_the_place_of_the_folder_is_refused(self):
        self.out.write_text("mine")
        self.assertEqual(self.look().returncode, 2)
        self.assertEqual(self.out.read_text(), "mine")

    def test_without_agent_browser_it_says_it_could_not_look(self):
        (self.bin / "agent-browser").unlink()
        result = self.look()
        self.assertEqual(result.returncode, 2)
        self.assertIn("agent-browser", result.stderr)

    def test_a_page_that_does_not_open_exits_2_and_closes_the_session(self):
        for plan in ({"fail": "open"}, {"status": 404}):
            with self.subTest(plan=plan):
                if self.log.exists():
                    self.log.unlink()
                shutil.rmtree(self.out, True)
                result = self.look(**plan)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("could not look", result.stderr)
                self.assert_closed()

    def test_an_error_in_the_middle_closes_the_session(self):
        result = self.look(fail="screenshot")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assert_closed()

    def assert_could_not_look(self, result):
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        lines = result.stderr.strip().splitlines()
        self.assertTrue(all(line.startswith("look.py: ") for line in lines), result.stderr)
        self.assertEqual(len([line for line in lines if "could not look" in line]), 1, result.stderr)

    def test_an_unexpected_answer_from_agent_browser_is_one_line_and_exit_2(self):
        for answer in ('{"success": true, "data": {}}', "null"):
            with self.subTest(answer=answer):
                self.command("agent-browser", f"#!/bin/bash\necho '{answer}'\n")
                self.assert_could_not_look(self.look("--no-film"))

    def test_a_folder_that_cannot_be_written_is_one_line_and_exit_2(self):
        self.out.mkdir()
        self.out.chmod(0o555)
        self.addCleanup(self.out.chmod, 0o755)
        self.assert_could_not_look(self.look("--no-film"))

    def test_an_ffmpeg_that_cannot_start_loses_the_sheet_only(self):
        self.command("ffmpeg", "#!/nonexistent/interpreter\n")
        result = self.look()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ffmpeg made no sheet", result.stdout)
        self.assertIn("ffmpeg made no sheet", (self.out / "SUMMARY.md").read_text())
        self.assertTrue((self.out / "film/film.mp4").is_file())

    def test_a_run_that_could_not_look_removes_what_it_made_so_the_retry_is_not_refused(self):
        for existed in (False, True):
            with self.subTest(existed=existed):
                shutil.rmtree(self.out, True)
                if existed:
                    self.out.mkdir()
                self.assert_could_not_look(self.look(fail="screenshot"))
                self.assertEqual(self.out.exists(), existed)
                self.assertEqual(list(self.out.glob("*")), [])
                self.assertEqual(self.look("--no-film").returncode, 0)

    def test_a_folder_that_cannot_be_listed_keeps_what_it_holds(self):
        self.out.mkdir()
        (self.out / "SUMMARY.md").write_text("mine")
        self.out.chmod(0o333)
        self.addCleanup(self.out.chmod, 0o755)
        self.assert_could_not_look(self.look("--no-film"))
        self.out.chmod(0o755)
        self.assertEqual((self.out / "SUMMARY.md").read_text(), "mine")

    def test_a_list_without_an_end_is_checked_so_far_and_said(self):
        result = self.look("--no-film", grows=150)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.out / "SUMMARY.md").read_text().count("kept growing at 1440x900, as it is"), 1)
        shutil.rmtree(self.out)
        again = self.look("--no-film", grows=150, moved=True)  # a second look at a list without an end gains nothing
        self.assertNotIn("looking: again", again.stdout)

    def test_a_session_that_does_not_close_is_said(self):
        result = self.look("--no-film", fail="close")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("the browser session did not close", result.stderr)
        self.assertNotIn("the browser was lost", result.stderr)

    def test_a_chrome_that_dies_while_filming_costs_the_film_one_try(self):
        result = self.look(env={"STUB_LOSE": "record", "STUB_LOST": "CDP response channel closed", "STUB_LOSSES": "1"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("\nfilmed\n", result.stdout)
        self.assertEqual(len(self.commands("start")), 2)

    def test_a_run_that_is_killed_leaves_no_browser_and_no_work_folder(self):
        # agent-browser closes an idle browser, but not while a command still runs, as when a look is killed during one.
        work = self.root / "tmp"
        work.mkdir()
        run = subprocess.Popen(self.command_line("--no-film", env={"STUB_HANG": "open", "TMPDIR": str(work)}),
                               env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(run.wait)
        self.addCleanup(run.kill)
        self.until(lambda: self.commands("open"), "the page was never opened")
        self.assertEqual(self.commands("close"), [])
        run.kill()
        self.until(lambda: self.commands("close"), "nothing closed the browser")
        self.until(lambda: not list(work.iterdir()), "the work folder stayed")
        self.assertEqual(self.commands("close")[0][:2], self.commands("open")[0][:2])

    def until(self, true, what):
        end = time.monotonic() + 20
        while not true():
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.05)

    def lose(self, how, times, at="eval"):
        (self.root / "losses").unlink(missing_ok=True)
        shutil.rmtree(self.out, True)
        self.log.unlink(missing_ok=True)
        return self.look("--no-film", env={"STUB_LOSE": at, "STUB_LOST": how, "STUB_LOSSES": str(times)})

    # What agent-browser said when the browser or its page went away under a look, in saved runs, when its Chrome or its
    # helper was killed in the middle of a command, and, for the last, in its own text.
    LOST = (("eval", "Evaluation error: ReferenceError: __look is not defined at <anonymous>:1:1"),
            ("set", "Failed to read: Resource temporarily unavailable (os error 35) (the command reached the daemon but "
                    "no response came back; it may or may not have run)"),
            ("set", "Auto-launch failed: CDP WebSocket connect failed: WebSocket protocol error: Handshake not finished"),
            ("open", "Navigation failed: net::ERR_SOCKET_NOT_CONNECTED"), ("eval", "Target crashed"),
            ("eval", "Target closed: CDP session detached"), ("eval", "CDP response channel closed"),
            ("eval", "Invalid response: EOF while parsing a value at line 1 column 0 (the command reached the daemon but "
                     "no response came back; it may or may not have run, so it was not retried)"),
            ("eval", "the active tab stopped responding and was replaced by a blank tab; navigate again to continue"))

    def test_a_browser_that_is_lost_once_is_started_again_and_said(self):
        for at, how in self.LOST:
            with self.subTest(how=how):
                result = self.lose(how, 1, at)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("the browser was lost", result.stderr)
                self.assertIn("The browser was lost once", (self.out / "SUMMARY.md").read_text())
                self.assertEqual(len({argv[argv.index("--session") + 1] for _, argv in self.calls()}), 2)

    def test_a_chrome_that_is_replaced_without_a_word_is_a_lost_browser(self):
        # When Chrome dies between two commands, the next one starts a new, empty Chrome and succeeds.
        for at in ("eval", "open", "errors", "batch"):
            with self.subTest(at=at):
                result = self.lose("", 1, at)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("the browser was lost", result.stderr)
                self.assertIn("The browser was lost once", (self.out / "SUMMARY.md").read_text())

    def test_a_browser_that_is_lost_twice_blames_neither_the_page_nor_the_computer(self):
        result = self.lose("Target crashed", 2)
        self.assert_could_not_look(result)
        self.assertIn("the browser was lost twice", result.stderr)
        self.assertIn("the computer may be too busy, or the page may crash, hang or leave by itself", result.stderr)
        self.assertFalse(self.out.exists())

    def test_a_file_that_appears_before_the_second_look_is_left_and_not_blamed_on_the_caller(self):
        self.command("agent-browser", STUB.replace("if [[ $1 == close ]]; then", 'if [[ $1 == close ]]; then echo > "$STUB/out/.DS_Store";', 1))
        result = self.lose("Target crashed", 1)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.out / ".DS_Store").is_file())

    def test_a_look_that_cannot_make_its_work_folder_leaves_no_folder(self):
        (self.root / "sitecustomize.py").write_text(
            "import tempfile\ndef full(*a, **k): raise OSError(28, 'No space left on device')\ntempfile.mkdtemp = full\n")
        result = self.look("--no-film", env={"PYTHONPATH": str(self.root)})
        self.assert_could_not_look(result)
        self.assertIn("No space left on device", result.stderr)
        self.assertFalse(self.out.exists())

    def test_a_browser_that_does_not_close_is_closed_by_the_shell_beside_it(self):
        refused = self.lose("cannot close now", 99, "close").stderr.count("the browser session did not close")
        self.assertGreater(refused, 0)
        self.until(lambda: len(self.commands("close")) == refused + 1, "nobody tried again")

    def test_a_page_that_does_not_answer_is_not_a_lost_browser(self):
        result = self.lose("Navigation failed: net::ERR_CONNECTION_REFUSED", 1, "open")
        self.assert_could_not_look(result)
        self.assertNotIn("the browser was lost", result.stderr)

    def test_one_private_session_and_none_of_the_persons_browser_settings(self):
        mine = {"AGENT_BROWSER_AUTO_CONNECT": "1", "AGENT_BROWSER_PROFILE": "Default", "AGENT_BROWSER_CDP": "9222",
                "AGENT_BROWSER_SESSION": "mine"}
        self.assertEqual(self.look("--no-film", env=mine).returncode, 0)
        sessions = set()
        for variables, argv in self.calls():
            sessions.add(argv[argv.index("--session") + 1])
            self.assertIn("--config", argv)
            self.assertEqual(set(variables) & set(mine), set())
        self.assertEqual(len(sessions), 1, sessions)
        self.assertRegex(sessions.pop(), r"^mifal-look-")
        self.assertEqual(self.commands("record"), [])

    def test_the_persons_socket_folder_is_kept(self):
        self.assertEqual(self.look("--no-film", env={"AGENT_BROWSER_SOCKET_DIR": "/s"}).returncode, 0)
        for variables, _ in self.calls():
            self.assertIn("AGENT_BROWSER_SOCKET_DIR", variables)

    def test_each_stage_is_said_as_it_starts(self):
        result = self.look()
        said = result.stdout.splitlines()
        for stage in ("normal 1440x900", "links", "print", "film", "reduced 320x256", "noscriptfile 390x844",
                      "noscript 844x390"):
            self.assertIn(f"looking: {stage}", said)

    def test_text_that_keeps_changing_is_looked_at_once_more_and_then_said(self):
        result = self.look("--no-film", moved=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.commands("screenshot")), 0)
        summary = (self.out / "SUMMARY.md").read_text()
        self.assertIn("kept changing", summary)
        self.assertEqual(summary.count("- stills/1440x900-01.png"), 1)

    def test_links_whose_names_come_out_alike_get_their_own_pictures(self):
        result = self.look("--no-film", links=["a.b", "a-b", "A-b", "main"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary = (self.out / "SUMMARY.md").read_text()
        pictures = [line.split(":")[0][2:] for line in summary.splitlines() if line.startswith("- jump-")]
        self.assertEqual(len({name.lower() for name in pictures}), 4, pictures)
        self.assertIn("jump-main.png", pictures)

    def test_a_quick_look_is_two_sizes_as_it_is_and_without_scripts_and_says_it_is_not_the_full_one(self):
        result = self.look("--quick", links=["main"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        said = result.stdout.splitlines()
        self.assertEqual([line for line in said if line.startswith("looking:")], [
            "looking: normal 1440x900", "looking: normal 390x844", "looking: noscript 1440x900",
            "looking: noscript 390x844"])
        for name in ("record", "pdf", "media", "route"):
            self.assertEqual(self.commands(name), [], name)
        summary = (self.out / "SUMMARY.md").read_text()
        for text in (said[-1], summary):
            self.assertIn("quick look", text)
            self.assertIn("acceptance needs the full one", text)
        self.assertNotIn("jump-", summary)
        self.assertIn("not filmed: --quick", said)

    def test_exit_codes(self):
        lost = [{"text": "a menu", "why": "invisible"}, {"text": "buried", "why": "covered by p"}]
        cases = ((1, {"lost": lost}), (1, {"errors": [{"text": "Error: planted"}]}), (1, {"overflow": 40}),
                 (0, {"overlaps": [["First", "Second"]]}))
        for code, plan in cases:
            with self.subTest(plan=plan):
                shutil.rmtree(self.out, True)
                result = self.look("--no-film", **plan)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                summary = (self.out / "SUMMARY.md").read_text()
                for word in ("http://127.0.0.1:9/page", "Safari", "a real phone", "a screen reader"):
                    self.assertIn(word, summary)
                if "lost" in plan:  # a menu is not a fault: the line for words that are only invisible says so
                    menu, buried = (next(line for line in summary.splitlines() if word in line)
                                    for word in ("a menu", "buried"))
                    self.assertIn("if it opens on hover or click, check it by hand", menu)
                    self.assertNotIn("check it by hand", buried)

    def test_the_film_is_taken_at_1280x800_and_tried_there_again_when_it_fails(self):
        result = self.look(film_failures=1)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.sizes_filmed(), ["1280x800", "1280x800"])
        self.assertIn("film/film.mp4: 1280x800", (self.out / "SUMMARY.md").read_text())
        self.assertTrue((self.out / "film/film.mp4").is_file())
        self.assertTrue((self.out / "film/sheet.png").is_file())

    def sizes_filmed(self):
        """The viewport in force at each start of the recorder."""
        size, filmed = None, []
        for _, argv in self.calls():
            if "viewport" in argv:
                size = "x".join(argv[-2:])
            if "record" in argv and "start" in argv:
                filmed.append(size)
        return filmed

    def test_a_recorder_that_fails_twice_films_at_800x500_and_says_so_loudly(self):
        result = self.look(film_failures=2)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.sizes_filmed(), ["1280x800", "1280x800", "800x500"])
        summary = (self.out / "SUMMARY.md").read_text()
        for text in (result.stdout, summary):
            self.assertIn("FILMED SMALL, at 800x500", text)
        self.assertIn("film/film.mp4: 800x500", summary)

    def test_a_film_that_fails_at_both_sizes_is_reported_as_failed(self):
        result = self.look(film_failures=4)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.sizes_filmed(), ["1280x800", "1280x800", "800x500", "800x500"])
        self.assertIn("FILM FAILED", result.stdout)
        self.assertIn("Broken pipe", (self.out / "SUMMARY.md").read_text())
        self.assertFalse((self.out / "film/film.mp4").exists())

    def test_without_ffmpeg_it_says_there_is_no_film_and_no_sheet(self):
        (self.bin / "ffmpeg").unlink()
        result = self.look()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.commands("record"), [])
        for text in (result.stdout, (self.out / "SUMMARY.md").read_text()):
            self.assertRegex(text, r"no film and no sheet.*ffmpeg")


PARAGRAPH = "Every one of these words has to reach the reader, whatever the size of the screen they hold."
PAGES = {
    "clipped": f"""<style>@media (max-width: 400px) {{ .box {{ height: 22px; overflow: hidden }} }}</style>
        <div><div class=box><p>{PARAGRAPH}</p></div></div>""",
    "hidden": """<p style="opacity:0">stacked and invisible</p>
        <div style="position:relative"><p>under the drawing</p>
        <div style="position:absolute;inset:0;background:#000"></div></div>""",
    "blank": """<style>.reveal { opacity: 0 }</style><h1 class=reveal>Only a script shows this</h1>
        <script>document.querySelector('.reveal').style.opacity = 1</script>""",
    "ghost": """<div style="position:relative;height:200px">
        <h2 style="position:absolute;top:0;margin:0">First headline</h2>
        <h2 style="position:absolute;top:20px;margin:0">Second headline</h2></div>""",
    # Too wide for a phone, and tall. Its script eases towards where the scroll stopped, and words in its last line
    # end exactly on a pixel boundary: neither may be reported as out of reach.
    "wide": """<style>body { margin: 0 } h1 { position: fixed; top: 0; margin: 0 } .edge { padding-left: .7px }</style>
        <h1>Back at the top</h1><p style="margin-top:60px">fine words</p>
        <div style="width:600px;height:20px;background:#ccc"></div><div style="height:200vh"></div>
        <p class=edge><a href=#>Herdr</a> and <code>wayfinder</code>, <code>mifal flow</code>, <code>research</code>.</p>
        <script>
        let shown = 0, last = performance.now()
        const step = now => { shown += (scrollY - shown) * (1 - Math.exp(-(now - last) / 90)); last = now
          document.querySelector('h1').style.opacity = shown < 40 ? 1 : 0
          requestAnimationFrame(step) }
        requestAnimationFrame(step)
        </script>""",
    "error": "<p>fine words</p><script>throw new Error('planted fault')</script>",
    # An inline script hides the words and a file was to show them.
    "nofile": """<script>document.documentElement.className = 'js'</script><style>.js p { opacity: 0 }</style>
        <p>Only the file shows this</p><script src="show.js"></script>""",
    "repaired": f"""<style>
        body {{ margin: 0; font: 16px/1.4 sans-serif }}
        header {{ position: sticky; top: 0; background: #fff; z-index: 1 }} header h1 {{ margin: 0 }}
        .skip {{ position: absolute; top: -200px }} .skip:focus {{ top: 0; background: #fff; z-index: 2 }}
        .sr {{ position: absolute; width: 1px; height: 1px; overflow: hidden }}
        pre {{ overflow-x: auto }} .step {{ min-height: 70vh; padding: 0 8px }}
        .js .late {{ opacity: 0; transition: opacity .8s }} .js .late.on {{ opacity: 1 }}
        </style>
        <a class=skip href="#main">Skip to the words</a>
        <header><h1>Title</h1><a href="#main">Words</a> <a href="#more">More</a></header>
        <main id=main>
        <section class=step><h2>One</h2><p>{PARAGRAPH}</p>
          <pre>a-long-command --with-a-flag=and-a-value --and-another=flag-that-runs-far-past-the-edge-of-any-phone</pre></section>
        <section class=step><h2>Two</h2><p class=late>Comes in on scroll. {PARAGRAPH}</p>
          <details><summary>Closed</summary><p>Behind a summary</p></details>
          <span class=sr>Only for a screen reader</span>
          <span style="pointer-events:none">Clicks pass through these words</span></section>
        <section class=step id=more><h2>Three</h2><p>{PARAGRAPH}</p></section>
        </main>
        <script>
        document.documentElement.classList.add('js')
        const seen = new IntersectionObserver(all => all.forEach(e => e.isIntersecting && e.target.classList.add('on')))
        document.querySelectorAll('.late').forEach(e => seen.observe(e))
        const copy = document.createElement('button'); copy.textContent = 'Copy'; document.querySelector('pre').after(copy)
        </script>""",
    # Readouts that only a script fills in, marked as such, one unmarked, and a marked one that nobody can see.
    "live": """<output id=a>Still</output><p aria-live="off" id=b>Still</p><p role=status id=c>Still</p>
        <p role=timer id=d>Still</p><div role=log id=e>Still</div><p id=f>Still</p>
        <p role=status style="opacity:0">stuck status words</p>
        <script>
        const said = {a: 'Said by output', b: 'Said by live', c: 'Said by status', d: 'Said by timer',
          e: 'Said by log', f: 'Said by nobody marked'}
        for (const id in said) document.getElementById(id).textContent = said[id]
        </script>""",
    # A short word that is also part of a longer one, and headings a script splits into words and letters.
    "pieces": """<p>Google is named here</p><p id=x></p><h2 class=words>We build quiet tools</h2>
        <h2 class=letters>Slowly</h2><script>document.getElementById('x').textContent = 'Go'
        for (const [name, by] of [['words', ' '], ['letters', '']]) { const h = document.querySelector('.' + name)
          h.innerHTML = h.textContent.split(by).map(w => `<span style="display:inline-block">${w}</span>`).join(by) }
        </script>""",
    "empty": "<div id=root></div>",
    # All its words are in a shadow tree, which is not read but is not nothing.
    "shadow": """<div id=root></div><script>document.getElementById('root').attachShadow({mode: 'open'})
        .innerHTML = '<p>words in a shadow tree</p>'</script>""",
    # What an ordinary page keeps shut, a row of logos that never stops, and a label that is merely pale.
    "shut": """<style>nav ul, .panel { visibility: hidden } .sheer { opacity: 0 }
        .drawnav { position: fixed; top: 50px; visibility: hidden } .drawer { position: fixed; top: 0; left: -600px }
        .fold { height: 0; overflow: hidden } .row { overflow: hidden; white-space: nowrap }
        .row div { display: inline-block; animation: m 20s linear infinite }
        @keyframes m { to { transform: translateX(-50%) } }</style>
        <nav><a href=/x>Products</a><ul><li>entry of a dropdown</li></ul></nav>
        <nav class=drawnav><a href=/x>entry of a drawer nav</a></nav>
        <div role=menu class=sheer><p>entry of a menu</p></div><div role=dialog class=panel><p>words of a dialog</p></div>
        <div popover class=sheer style="display:block"><p>words of a popover</p></div>
        <div aria-hidden=true class=sheer><p>words hidden from everyone</p></div>
        <div inert class=panel><p>words of an inert panel</p></div>
        <button aria-expanded=false aria-controls=side>Open</button><div id=side class=drawer><p>words off to the side</p></div>
        <button aria-expanded=false aria-controls=fold>More</button><div id=fold class=fold><p>words folded away</p></div>
        <p style="opacity:.45">Secondary label at 45 percent</p>
        <div class=row><div>""" + " ".join(f"<span>Logo number {n} of the row</span>" for n in range(12)) + "</div></div>",
    # None of these is waiting to be opened.
    "stuck": """<p style="opacity:0">stuck at zero</p><p style="visibility:hidden">stuck unseen</p>
        <p style="opacity:.1">too faint to read</p>
        <header><nav style="opacity:0"><a href=/x>a header nav never shown</a></nav></header>
        <button aria-expanded=true aria-controls=open>Close</button><div id=open style="opacity:0"><p>said to be open</p></div>
        <nav><div style="width:50px;overflow:hidden;white-space:nowrap">links cut off in a nav bar</div></nav>
        <div role=dialog><div style="width:50px;overflow:hidden;white-space:nowrap">cut off in an open dialog</div></div>
        <h2 aria-label="Split headline"><span aria-hidden=true style="opacity:0">Split headline</span></h2>
        <h2><span style="position:absolute;width:1px;height:1px;overflow:hidden">Copied for readers</span>
          <span aria-hidden=true style="opacity:0">Copied for readers</span></h2>""",
    # A list that a script holds back behind "Loading" for 0.7 s, and words that arrive stuck at 3.5 s.
    "late": "<main>" + "".join(f'<p style="height:400px">Row {n} of the late list</p>' for n in range(6)) + """</main>
        <script>
        const list = document.querySelector('main'), rows = list.innerHTML
        list.innerHTML = '<p>Loading</p>'
        setTimeout(() => list.innerHTML = rows, 700)
        setTimeout(() => list.insertAdjacentHTML('beforeend', '<p style="opacity:0">never visible words</p>'), 3500)
        </script>""",
    # Nothing moves on the page while a slow answer is on its way, for longer than the page is watched.
    "slow": """<p id=x>Loading</p><script>fetch('/slow').then(r => r.text()).then(words =>
        x.outerHTML = `<p>${words}</p><p style="opacity:0">stuck in the slow answer</p>`)</script>""",
    # Three more rows, each once the last has been scrolled to.
    "growing": """<div id=list><p style="height:900px">Row 0</p></div><script>
        let rows = 0
        addEventListener('scroll', () => { if (rows < 3 && scrollY + innerHeight > list.offsetHeight - 40) {
          rows += 1; list.insertAdjacentHTML('beforeend', `<p style="height:900px">Row ${rows}</p>`) } })
        </script>""",
    # A count that never stops and a spinner that never stops, which nobody should wait for.
    "ticker": """<style>@keyframes spin { to { transform: rotate(360deg) } }
        .spin { width: 20px; height: 20px; background: #000; animation: spin 1s linear infinite }</style>
        <p>fine words</p><p>Count <b id=n aria-live=off>0</b></p><div class=spin></div>
        <script>let i = 0; setInterval(() => n.textContent = ++i, 100)</script>""",
    # A request that is never answered, as a long poll holds one.
    "poll": "<p>fine words</p><script>fetch('/never')</script>",
    # A line a script rewrites while the reader is further down, so the new words are never passed on the way.
    "readout": """<p id=now aria-live=off>Ready to start</p><div style="height:2500px"></div><p>end of the page</p>
        <script>addEventListener('scroll', () => { if (scrollY > 600) now.textContent = 'Written while away' })
        </script>""",
    # Words a script brings in a while after the page has loaded, by a class alone: no word and no height changes.
    "reveal": """<style>.js .late { opacity: 0 } .js .late.on { opacity: 1 }</style><h1>Title</h1>
        <p class=late>Revealed a moment after load</p><script>document.documentElement.className = 'js'
        setTimeout(() => document.querySelector('.late').classList.add('on'), 2500)</script>""",
    # A radio at opacity 0 lies over its own label, and a sheet nobody can see lies over a line.
    "overlaid": """<style>label { position: relative; display: block; padding: 20px }
        input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0 }</style>
        <label><input type=radio name=night><span>Friday the first</span></label>
        <div style="position:relative"><p>under a sheet nobody sees</p>
        <div style="position:absolute;inset:0;opacity:.03;background:#000"></div></div>""",
    # A form that only a script makes, and a line it writes outside the form.
    "booking": """<h1>Said in the page itself</h1><div id=form></div><p id=said></p><script>
        document.getElementById('form').innerHTML = '<form><div><h2>Book a night</h2><p>Open on clear Fridays.</p></div>' +
          '<fieldset><legend>Which night?</legend>' +
          '<label>How many of you? <input type=number></label></fieldset><p>Nothing is sent until you send it.</p>' +
          '</form><button>Copy the note</button>'
        document.getElementById('said').textContent = 'Said outside the form by a script'</script>""",
    # Every word is in the page, and each is shown only once a script has run.
    "cloak": """<style>[v-cloak], .wait { display: none } .tiny { transform: scale(0) }</style>
        <div v-cloak><p>held behind a cloak</p></div><p class=wait>held until a class goes</p>
        <p class=tiny>held at no size</p><form class=wait><h2>held heading of a form</h2>
        <label>held label of a form <input></label></form><button type=button hidden>Copy it</button>
        <p aria-live=polite class=wait>held in a live region</p><p aria-hidden=true style="opacity:0">held from readers too</p>
        <p inert style="opacity:0">held inert</p><p style="position:absolute;left:-9999px">held far off the page</p>
        <button role=tab aria-selected=false aria-controls=one>One</button>
        <div role=tabpanel id=one class=wait>held in a tab</div><script>
        document.querySelectorAll('[inert], [aria-hidden], [style]').forEach(e => { e.inert = false; e.style = ''
          e.removeAttribute('aria-hidden') })
        document.querySelector('[role=tab]').setAttribute('aria-selected', 'true')
        document.querySelectorAll('[v-cloak], .wait, .tiny, [hidden]').forEach(e => { e.removeAttribute('v-cloak')
          e.classList.remove('wait', 'tiny'); e.hidden = false })</script>""",
    # An app: the page itself holds no word, a script makes them all.
    "app": """<div id=root></div><script>document.getElementById('root').innerHTML =
        '<h1>Your lists</h1><p>Nothing is due today.</p><button>Add a list</button>'</script>""",
    # A card that is one link, by a stretched part of the link and by an empty link laid over it.
    "stretched": """<style>.card { position: relative; padding: 20px }
        .stretch::after, .over { content: ""; position: absolute; inset: 0 }</style>
        <div class=card><h3><a class=stretch href=/x>Read the story</a></h3><p>a teaser under a stretched link</p></div>
        <div class=card><a class=over href=/x aria-label="Read it"></a><p>a teaser under an empty link</p></div>""",
    # What an ordinary page keeps out of sight on purpose.
    "aside": """<style>.off { position: absolute; left: -9999px } .tip { position: absolute; opacity: 0 }
        .shut { visibility: hidden; height: 0; overflow: hidden } .car { overflow: hidden; width: 300px }
        .track { display: flex; width: 300px } .track > div { flex: 0 0 300px }
        .dots { width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap }</style>
        <span class=off>words off to the left</span><span role=tooltip class=tip>words of a tooltip</span>
        <div role=tablist><button role=tab aria-selected=true aria-controls=one>First</button>
        <button role=tab aria-selected=false aria-controls=two>Second</button></div>
        <div id=one role=tabpanel>words of the first panel</div><div id=two role=tabpanel class=shut>words of the second panel</div>
        <section aria-roledescription=carousel class=car><div class=track>
        <div aria-roledescription=slide>first slide</div><div aria-roledescription=slide>second slide</div></div></section>
        <p class=dots>a long title that ends in three dots on purpose</p>""",
    # An app with a closed dialog written in the page itself.
    "appmenu": """<div id=root></div><div role=dialog style="visibility:hidden"><p>Are you sure?</p></div>
        <script>document.getElementById('root').innerHTML = '<h1>Your lists</h1><p>Nothing is due today.</p>'</script>""",
    # A word and a number that a script fills into lines the page already has.
    "filled": """<h1>We build <span id=what>websites</span></h1><p>© <span id=year></span> The shop</p>
        <script>document.getElementById('what').textContent = 'shops'
        document.getElementById('year').textContent = '2026'</script>""",
    "shrunk": """<p>fine words</p><p style="transform:scale(0)">never at any size</p><p>\u200b</p>""",
}


class Server(ThreadingHTTPServer):
    request_queue_size = 128  # with the default of 5, a burst from eight browsers at once is refused


class Quiet(SimpleHTTPRequestHandler):
    asked = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path not in ("/slow", "/never"):
            return super().do_GET()
        first, _ = self.path not in self.asked, self.asked.append(self.path)
        # Only the first answer is slow: it is the one the wait has not yet learned the page from.
        time.sleep(60 if self.path == "/never" else 5 if first else 0)
        self.send_response(200)
        self.send_header("Content-Length", "22")
        self.end_headers()
        self.wfile.write(b"words from far away ok")


@unittest.skipUnless(shutil.which("agent-browser"),
                     "agent-browser is not on PATH (as on GitHub's machines), so nothing here looks in a real browser")
class InABrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="mifal-look-")).resolve()
        cls.addClassCleanup(shutil.rmtree, cls.root, True)
        site = cls.root / "site"
        site.mkdir()
        for name, body in PAGES.items():
            (site / f"{name}.html").write_text(
                f'<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width">'
                f'<title>{name}</title><body>{body}')
        (site / "show.js").write_text("document.documentElement.className = ''")
        server = Server(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        options = {name: ["--no-film"] for name in PAGES}
        options["repaired"] = ["--no-film", "--step", ".step"]
        if shutil.which("ffmpeg"):
            options["clipped"] = []

        def look(name):
            return subprocess.run(
                [PYTHON, str(LOOK), f"http://127.0.0.1:{server.server_port}/{name}.html", "--out", str(cls.root / name),
                 *options[name]], capture_output=True, text=True, timeout=240)

        with ThreadPoolExecutor(8) as pool:
            cls.runs = dict(zip(PAGES, pool.map(look, PAGES)))

    def found(self, name, code):
        result = self.runs[name]
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads((self.root / name / "look.json").read_text())["findings"]

    def lost(self, found, text):
        return {(f["mode"], f["size"]) for f in found["unreachable"] if text in f["text"]}

    def test_words_cut_off_on_small_screens_are_found_there_only(self):
        where = {size for _, size in self.lost(self.found("clipped", 1), "Every one of these words")}
        self.assertEqual(where, {"390x844", "375x553", "320x256"})

    def test_invisible_words_and_words_under_a_layer_are_found(self):
        found = self.found("hidden", 1)
        for text in ("stacked and invisible", "under the drawing"):
            # Five sizes three times over, and two more where the script files are refused.
            self.assertEqual(len(self.lost(found, text)), 17, found)

    def test_a_page_that_is_blank_without_scripts_is_found(self):
        found = self.found("blank", 1)
        self.assertEqual({mode for mode, _ in self.lost(found, "Only a script shows this")}, {"noscript"})

    def test_words_that_a_missing_script_file_was_to_show_are_found(self):
        found = self.found("nofile", 1)
        self.assertEqual(self.lost(found, "Only the file shows this"),
                         {("noscriptfile", "1440x900"), ("noscriptfile", "390x844")})

    def test_words_only_a_script_speaks_are_not_counted_as_gone_without_it(self):
        found = self.found("live", 1)
        gone = {f["text"] for f in found["unreachable"] if f["why"].startswith("gone")}
        self.assertEqual(gone, {"Said by nobody marked"})
        self.assertIn(("normal", "1440x900"), self.lost(found, "stuck status words"))

    def test_a_short_word_inside_a_longer_one_is_still_missed_and_split_words_are_not(self):
        found = self.found("pieces", 1)
        self.assertEqual({f["text"] for f in found["unreachable"]}, {"Go"}, found)

    def test_a_page_that_shows_no_text_fails(self):
        found = self.found("empty", 1)
        self.assertEqual({f["size"] for f in found["empty"]}, set(SIZES))
        self.assertIn("the page shows no text", (self.root / "empty/SUMMARY.md").read_text())

    def test_a_page_with_words_in_a_shadow_tree_only_is_not_called_empty(self):
        self.assertEqual(self.found("shadow", 0)["empty"], [])

    def test_what_waits_to_be_opened_or_rides_an_endless_row_is_listed_apart(self):
        self.found("shut", 0)
        apart = json.loads((self.root / "shut/look.json").read_text())["apart"]
        opens = {f["text"] for f in apart if f["why"] == "hidden until something opens it"}
        self.assertEqual(opens, {"entry of a dropdown", "entry of a drawer nav", "entry of a menu", "words of a dialog",
                                 "words of a popover", "words hidden from everyone", "words of an inert panel",
                                 "words off to the side", "words folded away"})
        self.assertIn("Logo number 11 of the row", {f["text"] for f in apart if "endless animation" in f["why"]})
        summary = (self.root / "shut/SUMMARY.md").read_text()
        for word in ("Listed apart", "words of a popover", "Logo number 11"):
            self.assertIn(word, summary)

    def test_words_that_nothing_will_open_stay_a_failure(self):
        found = self.found("stuck", 1)
        for text in ("stuck at zero", "stuck unseen", "too faint to read", "a header nav never shown",
                     "said to be open", "links cut off in a nav bar", "cut off in an open dialog", "Split headline",
                     "Copied for readers"):
            self.assertIn(("normal", "1440x900"), self.lost(found, text), text)

    def notes(self, name):
        return " ".join(json.loads((self.root / name / "look.json").read_text())["notes"])

    def test_content_that_arrives_late_is_waited_for(self):
        found = self.found("late", 1)
        self.assertEqual({f["text"] for f in found["unreachable"]}, {"never visible words"}, found["unreachable"][:5])
        self.assertIn(("normal", "1440x900"), self.lost(found, "never visible words"))
        self.assertTrue((self.root / "late/stills/1440x900-03.png").is_file())

    def test_a_request_that_is_still_out_is_waited_for(self):
        found = self.found("slow", 1)
        self.assertIn(("normal", "1440x900"), self.lost(found, "stuck in the slow answer"))
        self.assertNotIn("looking: again", self.runs["slow"].stdout)
        self.assertNotIn("kept changing", self.notes("slow"))
        self.assertNotIn("settled", self.notes("slow"))

    def test_a_page_that_grows_as_it_is_scrolled_is_checked_to_its_end(self):
        found = self.found("growing", 1)  # without scripts the rows never come, which is the only fault
        self.assertEqual([f for f in found["unreachable"] if f["mode"] != "noscript"], [])
        self.assertNotIn("kept changing", self.notes("growing"))

    def test_a_count_and_a_spinner_that_never_stop_are_not_waited_for(self):
        self.found("ticker", 0)
        self.assertNotIn("settled", self.notes("ticker"))
        self.assertNotIn("kept changing", self.notes("ticker"))

    def test_a_page_that_never_settles_is_waited_for_once_and_then_said(self):
        self.found("poll", 0)
        self.assertEqual(self.notes("poll").count("had not settled after 8 s"), 1)
        self.assertIn("never held still", "\n".join(self.runs["poll"].stdout.splitlines()[-3:]))

    def test_words_written_while_the_page_is_scrolled_elsewhere_are_gone_to(self):
        self.assertEqual(self.found("readout", 0)["unreachable"], [])

    def test_words_revealed_a_while_after_loading_are_waited_for_at_every_size(self):
        self.assertEqual(self.found("reveal", 0)["unreachable"], [])

    def test_what_cannot_be_seen_covers_nothing(self):
        self.assertEqual(self.found("overlaid", 0)["unreachable"], [])

    def test_a_form_that_only_a_script_makes_is_listed_apart_and_the_rest_that_is_gone_is_not(self):
        found = self.found("booking", 1)
        self.assertEqual({f["text"] for f in found["unreachable"]},
                         {"Said outside the form by a script", "Book a night", "Open on clear Fridays."}, found)
        apart = json.loads((self.root / "booking/look.json").read_text())["apart"]
        self.assertEqual({f["text"] for f in apart},
                         {"Which night?", "How many of you?", "Nothing is sent until you send it.", "Copy the note"})
        self.assertEqual({f["why"] for f in apart},
                         {"made by a script: does the page still do its job without it?"})

    def test_words_the_page_holds_but_shows_only_with_scripts_are_faults(self):
        found = self.found("cloak", 1)
        hidden = {f["text"] for f in found["unreachable"]
                  if f["mode"] == "noscript" and f["why"] == "hidden until a script runs"}
        self.assertEqual(hidden, {"held behind a cloak", "held until a class goes", "held at no size",
                                  "held heading of a form", "held label of a form", "held in a live region",
                                  "held from readers too", "held inert", "held far off the page", "held in a tab"},
                         found["unreachable"][:6])
        # A button that does nothing without a script is right to wait for one, and is only mentioned.
        self.assertEqual({text for text, _ in self.apart("cloak")}, {"Copy it"})

    def test_a_page_that_scripts_build_whole_is_said_once_and_does_not_fail(self):
        self.assertEqual(self.found("app", 0)["unreachable"], [])
        apart = json.loads((self.root / "app/look.json").read_text())["apart"]
        self.assertEqual({f["text"] for f in apart}, {"The whole page"})
        self.assertIn("a fault for a page the public must be able to read",
                      (self.root / "app/SUMMARY.md").read_text())

    def apart(self, name):
        return {(f["text"], f["why"]) for f in json.loads((self.root / name / "look.json").read_text())["apart"]}

    def test_what_paints_nothing_covers_nothing(self):
        self.assertEqual(self.found("stretched", 0)["unreachable"], [])

    def test_what_a_page_keeps_out_of_sight_on_purpose_is_listed_apart(self):
        self.assertEqual(self.found("aside", 0)["unreachable"], [])
        listed = {text for text, _ in self.apart("aside")}
        for text in ("words off to the left", "words of a tooltip", "words of the second panel", "second slide",
                     "a long title that ends in three dots on purpose"):
            self.assertIn(text, listed)

    def test_a_closed_dialog_does_not_make_an_app_a_broken_page(self):
        self.assertEqual(self.found("appmenu", 0)["unreachable"], [])
        self.assertIn("The whole page", {text for text, _ in self.apart("appmenu")})

    def test_a_word_a_script_fills_into_a_line_of_the_page_is_listed_apart(self):
        self.assertEqual(self.found("filled", 0)["unreachable"], [])
        self.assertEqual({text for text, _ in self.apart("filled")}, {"shops", "2026"})

    def test_words_that_stay_at_no_size_are_out_of_reach(self):
        found = self.found("shrunk", 1)
        self.assertEqual({f["text"] for f in found["unreachable"]}, {"never at any size"})
        self.assertIn(("normal", "1440x900"), self.lost(found, "never at any size"))

    def test_two_headlines_over_each_other_are_reported_without_failing(self):
        found = self.found("ghost", 0)
        self.assertIn("First headline", json.dumps(found["overlaps"]))
        self.assertIn("Second headline", (self.root / "ghost/SUMMARY.md").read_text())

    def test_sideways_overflow_is_found(self):
        found = self.found("wide", 1)
        self.assertIn("320x256", {f["size"] for f in found["overflow"]})
        self.assertNotIn("1440x900", {f["size"] for f in found["overflow"]})

    def test_a_page_error_is_found(self):
        self.assertIn("planted fault", json.dumps(self.found("error", 1)["errors"]))

    def test_a_page_that_eases_to_the_scroll_position_is_read_once_it_has_arrived(self):
        self.assertEqual(self.found("wide", 1)["unreachable"], [])

    def test_the_repaired_page_passes(self):
        found = self.found("repaired", 0)
        self.assertEqual(found, {"unreachable": [], "empty": [], "overlaps": [], "overflow": [], "errors": []})

    def test_every_size_and_mode_has_a_picture_per_step_and_the_summary_lists_each(self):
        out = self.root / "repaired"
        self.found("repaired", 0)
        wanted = {f"{mode}{size}-{n:02}.png" for mode in MODES for size in SIZES for n in (1, 2, 3)}
        wanted |= {f"noscriptfile-{size}-{n:02}.png" for size in ("1440x900", "390x844") for n in (1, 2, 3)}
        self.assertEqual({p.name for p in (out / "stills").iterdir()}, wanted)
        summary = (out / "SUMMARY.md").read_text()
        for name in [*wanted, "print.pdf", "jump-main.png", "jump-more.png"]:
            self.assertIn(name, summary)
        for name in ("print.pdf", "jump-main.png", "jump-more.png"):
            self.assertTrue((out / name).stat().st_size, name)

    def test_without_steps_there_is_a_picture_per_screen_height(self):
        self.found("wide", 1)
        stills = sorted(p.name for p in (self.root / "wide/stills").glob("1440x900-*.png"))
        self.assertEqual(stills, ["1440x900-01.png", "1440x900-02.png", "1440x900-03.png"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not on PATH, so there is no film to check")
    def test_the_film_and_its_sheet_are_made(self):
        self.found("clipped", 1)
        for name in ("film/film.mp4", "film/sheet.png"):
            self.assertGreater((self.root / "clipped" / name).stat().st_size, 1000, name)


if __name__ == "__main__":
    unittest.main()
