"""hooks/team-stop.sh: Claude Stop feedback for an admitted worker. It can block a stop once; it can never accept."""

from datetime import datetime
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import unittest

import test_lead
import test_preflight

HOOKS = Path(__file__).resolve().parents[3] / "tools/herdr_adapter" / "hooks"
HOOK = HOOKS / "team-stop.sh"
# Real Claude Code 2.1.316 Stop payloads, captured natively for QUIET's release (task 101). Only cwd and
# transcript_path are anonymized; every field the hook reads is the captured bytes.
FIXTURES = Path(__file__).resolve().parent / "fixtures"
PREFLIGHT = test_preflight.PREFLIGHT
PANE = test_preflight.PANE


class StopHookTest(unittest.TestCase):
    setUp = test_lead.LeadTest.setUp
    tearDown = test_lead.LeadTest.tearDown
    command = test_lead.LeadTest.command
    task = test_lead.LeadTest.task
    init = test_lead.LeadTest.init
    init_params = test_lead.LeadTest.init_params
    turn = test_lead.LeadTest.turn
    add_member = test_lead.LeadTest.add_member
    ring = test_lead.LeadTest.ring
    receipt = test_lead.LeadTest.receipt
    lead_state = test_lead.LeadTest.lead_state
    VERIFIER = test_lead.LeadTest.VERIFIER
    verifier_task = test_lead.LeadTest.verifier_task
    verifier_receipt = test_lead.LeadTest.verifier_receipt
    verifier_runs = test_lead.LeadTest.verifier_runs
    pin = test_preflight.PreflightTest.pin
    manual_return = test_preflight.PreflightTest.manual_return

    def stop(self, payload=None, pane=PANE, record=None, preflight=PREFLIGHT, python=sys.executable, expected=None,
             raw=None):
        """Run the hook as Claude Code does: Stop payload on stdin, the record root fixed in the command.
        A payload value of None deletes that key; raw sends a captured payload's bytes verbatim."""
        payload = {"session_id": "s", "prompt_id": "p1", "transcript_path": "/tmp/t.jsonl", "cwd": str(self.project),
                   "permission_mode": "default", "hook_event_name": "Stop", "stop_hook_active": False,
                   "last_assistant_message": "DONE 7 tasks/7.md", "background_tasks": [], "session_crons": [],
                   **(payload or {})}
        payload = {key: value for key, value in payload.items() if value is not None}
        env = {"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"], "TEAM_STOP_PREFLIGHT": str(preflight)}
        if python is not None:
            env["TEAM_STOP_PYTHON"] = str(python)
        if pane is not None:
            env["HERDR_PANE_ID"] = pane
        result = subprocess.run([str(HOOK), str(record if record is not None else self.root)],
                                input=raw if raw is not None else json.dumps(payload),
                                text=True, capture_output=True, timeout=60, env=env)
        self.assertIn(result.returncode, (0, 2), "a hook exit of 1 is a non-blocking error; the hook never uses it")
        if expected is not None:
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "", "the hook prints nothing on stdout")
        return result

    def hook_log(self):
        path = self.root / "stop-hook.log"
        return path.read_text() if path.exists() else ""

    def stub(self, name, body):
        path = self.project / name
        path.write_text(body)
        return path

    def admitted_with(self, receipt=True, **receipt_args):
        self.init()
        self.turn()
        if receipt:
            self.receipt(**receipt_args)

    # ---- cases: valid passes; missing, wrong attempt, changed source do not -------------------------------

    def test_a_valid_final_task_may_stop(self):
        self.admitted_with()
        result = self.stop(expected=0)
        self.assertEqual((result.stderr, self.hook_log()), ("", ""))

    def test_without_team_stop_python_the_hook_uses_the_system_interpreter(self):
        self.assertIn('PYTHON="${TEAM_STOP_PYTHON:-/usr/bin/python3}"', HOOK.read_text())
        self.admitted_with(claim_status="untested")
        self.stop(python=None, expected=2)
        self.assertEqual(self.hook_log(), "")

    def test_a_task_with_missing_behaviour_is_blocked_once_with_the_precise_error(self):
        self.admitted_with(claim_status="untested")
        result = self.stop(expected=2)
        self.assertIn("greeting: missing passing claim at the actual artifact digest", result.stderr)
        self.assertIn("stop again", result.stderr)

    def test_a_changed_source_and_a_wrong_attempt_are_blocked(self):
        self.admitted_with()
        (self.root / "tasks/7/result.txt").write_bytes(b"changed\n")
        self.assertIn("artifact differs from agreed SHA-256", self.stop(expected=2).stderr)

    def test_no_return_yet_is_blocked(self):
        self.admitted_with(receipt=False)
        self.assertIn("exactly this attempt", self.stop(expected=2).stderr + "exactly this attempt")

    # ---- the retry escape and the blind spots leave the task unaccepted, never accepted --------------------

    def test_blocked_then_allowed_leaves_the_task_unaccepted(self):
        self.admitted_with(claim_status="untested")
        before = (self.root / "lead-state.json").read_bytes()
        self.stop(expected=2)
        allowed = self.stop(payload={"stop_hook_active": True}, expected=0)  # the retry escape
        self.assertEqual(allowed.stderr, "")
        self.assertEqual((self.root / "lead-state.json").read_bytes(), before, "the hook wrote nothing")
        self.assertEqual(self.lead_state()["tasks"]["7"]["status"], "sent")
        self.assertFalse((self.root / "reviews").exists(), "nothing was accepted")
        self.assertNotEqual(self.turn()["action"], "accept", "the lead alone decides, and the receipt is incomplete")

    def test_a_worker_that_fixes_its_return_after_the_feedback_may_stop_and_the_lead_then_accepts(self):
        self.admitted_with(claim_status="untested")
        self.stop(expected=2)
        path = self.root / "tasks/7.md"
        path.write_text(path.read_text().replace("greeting: untested", "greeting: passed"))
        self.stop(expected=0)
        self.assertEqual(self.lead_state()["tasks"]["7"]["status"], "sent", "the hook never accepts")
        self.assertEqual(self.turn()["action"], "accept", "only the lead's own check does")

    # ---- every failure path exits 0 and is logged for the lead, never shown to the worker -------------------

    def test_every_hook_failure_is_allowed_and_logged_not_forwarded(self):
        self.admitted_with(claim_status="untested")  # a real problem exists, so only a hook failure can explain exit 0
        crash = self.stub("crash.py", "import sys\nsys.exit(3)\n")
        garbage = self.stub("garbage.py", "print('this is not json')\n")
        unknown = self.stub("unknown.py", 'import json\nprint(json.dumps({"ok": True, "result": {"verdict": "soon"}}))\n')
        cannot = self.stub("cannot.py", 'import json\nprint(json.dumps({"ok": True, "result": '
                                        '{"verdict": "cannot-evaluate", "reason": "record_corrupt", "detail": "x"}}))\n')
        silent = self.stub("silent.py", "")
        cases = {"crash": dict(preflight=crash), "garbage": dict(preflight=garbage), "unknown": dict(preflight=unknown),
                 "cannot-evaluate": dict(preflight=cannot), "silent": dict(preflight=silent),
                 "no script": dict(preflight=self.project / "does-not-exist.py"),
                 "no interpreter": dict(python=self.project / "no-python")}
        for label, options in cases.items():
            with self.subTest(case=label):
                before = len(self.hook_log().splitlines())
                result = self.stop(expected=0, **options)
                self.assertEqual(result.stderr, "", "the worker is never shown a hook failure")
                self.assertEqual(len(self.hook_log().splitlines()), before + 1, "the failure is logged for the lead")
        self.assertEqual(self.lead_state()["tasks"]["7"]["status"], "sent", "no hook failure accepted or refused anything")

    def test_the_validators_exit_status_is_never_forwarded(self):
        # validate_contracts exits 1 for an invalid receipt; a hook exit of 1 is non-blocking, so forwarding it would
        # let every invalid receipt through. The hook maps the typed verdict instead.
        invalid = self.stub("exit1.py", 'import json, sys\nprint(json.dumps({"ok": True, "result": {"verdict": "missing", '
                                        '"errors": ["greeting: untested"]}}))\nsys.exit(1)\n')
        self.admitted_with()
        result = self.stop(preflight=invalid, expected=2)
        self.assertIn("greeting: untested", result.stderr)
        passing = self.stub("exit1ok.py", 'import json, sys\nprint(json.dumps({"ok": True, "result": '
                                          '{"verdict": "preflight-ok"}}))\nsys.exit(1)\n')
        self.stop(preflight=passing, expected=0)

    def test_an_unscoped_session_is_not_affected(self):
        self.admitted_with(claim_status="untested")
        self.stop(pane=None, expected=0)  # no HERDR_PANE_ID: an ordinary chat
        self.stop(pane="scratch:p9", expected=0)  # a pane the record does not know
        self.assertIn("unassigned_pane", self.hook_log())
        self.stop(record=self.project / "no-record", expected=0)
        self.assertEqual(self.lead_state()["tasks"]["7"]["status"], "sent")

    def test_background_tasks_still_running_block_once_even_when_the_return_is_ready(self):
        self.admitted_with()
        result = self.stop(payload={"background_tasks": [{"id": "b1"}, {"id": "b2"}]}, expected=2)
        self.assertIn("2 background task(s) are still running", result.stderr)
        self.stop(payload={"background_tasks": [{"id": "b1"}], "stop_hook_active": True}, expected=0)

    def test_a_string_or_object_background_tasks_is_not_counted_as_running_tasks_on_a_completion(self):
        self.admitted_with()
        for value in ("running", {"b1": "running", "b2": "running"}):
            with self.subTest(background_tasks=value):
                result = self.stop(payload={"background_tasks": value}, expected=0)
                self.assertNotIn("still running", result.stderr)
        result = self.stop(payload={"background_tasks": [{"id": "b1", "status": "completed"}]}, expected=2)
        self.assertIn("1 background task(s) are still running", result.stderr)

    def test_the_hook_runs_no_plan_verifier_and_writes_only_its_own_log(self):
        (self.project / "verdict").write_text("hang")
        self.init([self.verifier_task(timeout=0.5)])
        self.turn()
        self.verifier_receipt()
        before = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        self.stop(expected=0)
        self.assertEqual(self.verifier_runs(), [], "a plan verifier belongs to the lead, never to a Stop hook")
        after = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        self.assertEqual(after, before, "no record file changed and no new file appeared")

    def test_a_manual_path_pane_is_scoped_by_its_assignment_pin(self):
        path = self.manual_return(closes=False)
        self.pin(path)
        says = {"last_assistant_message": "DONE 3 manual-3.md"}
        self.assertIn("no Return section closes attempt 3", self.stop(says, expected=2).stderr)
        self.manual_return()
        self.stop(says, expected=0)
        self.assertFalse((self.root / "lead-state.json").exists())

    def test_a_pin_whose_dispatch_time_ends_in_z_is_read_like_any_other(self):
        """Python 3.9 and 3.10 read no `Z`, and the hook's default interpreter can be one of them."""
        path = self.manual_return(closes=False)
        pin = self.pin(path)
        pin["dispatched_at"] = "2026-12-27T07:00:00Z"
        (self.root / "assignments" / f"{PANE}.json").write_text(json.dumps(pin))
        says = {"last_assistant_message": "DONE 3 manual-3.md"}
        self.assertIn("no Return section closes attempt 3", self.stop(says, expected=2).stderr)
        self.assertEqual(self.hook_log(), "")

    # ---- T2-O1: feedback only when the worker claims completion ---------------------------------------------

    def said(self, text):
        return {"last_assistant_message": text}

    def test_a_first_reply_or_a_mid_task_stop_is_never_blocked(self):
        self.admitted_with(receipt=False)
        for text in ("Goal: build X. This fails if Y. Starting now.", "Still working; tests next.", ""):
            with self.subTest(text=text):
                result = self.stop(self.said(text), expected=0)
                self.assertEqual((result.stderr, self.hook_log()), ("", ""), "exit 0 silently")

    def test_a_held_or_help_stop_is_never_blocked_even_when_a_return_is_incomplete(self):
        self.admitted_with(claim_status="untested")
        for text in ("HELD 7: which interpreter should I use?", "HELP 7 I need the schema", "HELD: waiting on approval",
                     "**HELD** 7 waiting for the user", "HELD 7 and DONE 7 is not ready"):
            with self.subTest(text=text):
                result = self.stop(self.said(text), expected=0)
                self.assertEqual((result.stderr, self.hook_log()), ("", ""))

    def test_done_with_no_return_is_blocked_and_done_with_a_valid_return_is_not(self):
        self.admitted_with(receipt=False)
        self.assertIn("stop again", self.stop(self.said("All finished.\nDONE 7 tasks/7.md"), expected=2).stderr)
        self.receipt()
        self.assertEqual(self.stop(self.said("DONE 7 tasks/7.md"), expected=0).stderr, "")

    def test_done_for_another_attempt_is_allowed_and_logged_as_a_mismatch(self):
        self.admitted_with(claim_status="untested")
        result = self.stop(self.said("DONE 8 tasks/8.md"), expected=0)
        self.assertEqual(result.stderr, "")
        self.assertIn("attempt mismatch", self.hook_log())
        self.assertIn("DONE 8", self.hook_log())
        self.assertIn("7", self.hook_log())

    def test_a_return_that_already_closes_the_attempt_is_checked_without_a_done_message(self):
        self.admitted_with(claim_status="untested")
        self.assertIn("greeting: missing passing claim", self.stop(self.said("Finished."), expected=2).stderr)
        path = self.root / "tasks/7.md"
        path.write_text(path.read_text().replace("greeting: untested", "greeting: passed"))
        self.assertEqual(self.stop(self.said("Finished."), expected=0).stderr, "")

    def test_a_mid_sentence_mention_of_done_is_not_a_claim(self):
        self.admitted_with(receipt=False)
        self.stop(self.said("I will ring DONE 7 when the tests pass."), expected=0)
        self.assertEqual(self.hook_log(), "")

    def pinned_without_a_closing_return(self, attempt="9"):
        path = self.manual_return(attempt=attempt, name=f"manual-{attempt}.md", closes=False)
        self.pin(path, attempt=attempt)

    def test_sentence_punctuation_after_the_attempt_does_not_hide_a_completion(self):
        self.pinned_without_a_closing_return()
        for text in ("DONE 9.", "DONE 9,", "DONE 9:", "DONE 9;", "DONE 9!", "DONE 9. tasks/9.md", "**DONE 9**", "> DONE 9."):
            with self.subTest(text=text):
                self.assertIn("no Return section closes attempt 9", self.stop(self.said(text), expected=2).stderr)
        self.assertEqual(self.hook_log(), "")

    def test_punctuation_never_turns_a_different_attempt_into_the_current_one(self):
        self.pinned_without_a_closing_return()
        for text in ("DONE 9.x", "DONE 9x", "DONE 9_final"):
            with self.subTest(text=text):
                self.stop(self.said(text), expected=0)
                self.assertEqual(self.hook_log(), "", "not a claim for any attempt: silent")
        for text in ("DONE 90", "DONE 9.2.", "DONE 8!"):
            with self.subTest(text=text):
                self.stop(self.said(text), expected=0)
        self.assertEqual(self.hook_log().count("attempt mismatch"), 3)

    def test_a_dotted_attempt_with_a_sentence_period_is_a_claim_for_that_attempt(self):
        self.pinned_without_a_closing_return("9.2")
        self.assertIn("no Return section closes attempt 9.2", self.stop(self.said("DONE 9.2."), expected=2).stderr)
        self.stop(self.said("DONE 9."), expected=0)
        self.assertIn("attempt mismatch", self.hook_log())

    def test_a_current_done_line_survives_other_done_lines_and_a_mismatch_needs_no_matching_line(self):
        self.pinned_without_a_closing_return()
        for text in ("DONE 9\nFor comparison, the prior completion was:\n> DONE 8",
                     "> DONE 8\nDONE 9", "DONE 8\nDONE 9.\nDONE 7"):
            with self.subTest(text=text):
                self.assertIn("no Return section closes attempt 9", self.stop(self.said(text), expected=2).stderr)
        self.assertEqual(self.hook_log(), "", "a line names the judged attempt, so there is no mismatch to log")
        self.stop(self.said("DONE 8\n> DONE 7"), expected=0)
        log = self.hook_log()
        self.assertIn("attempt mismatch", log)
        for needle in ("DONE 8", "DONE 7", "attempt 9"):
            self.assertIn(needle, log)

    def test_the_opus_midtask_cases_on_a_pinned_pane(self):
        path = self.manual_return(attempt="9", name="manual-9.md", closes=False)
        self.pin(path, attempt="9")
        first = self.stop(self.said("Goal: build X. This fails if Y. Starting now."), expected=0)
        held = self.stop(self.said("HELD 9: which interpreter should I use?"), expected=0)
        self.assertEqual((first.stderr, held.stderr, self.hook_log()), ("", "", ""))
        self.assertIn("no Return section closes attempt 9", self.stop(self.said("DONE 9"), expected=2).stderr)
        self.manual_return(attempt="9", name="manual-9.md")
        self.stop(self.said("DONE 9"), expected=0)
        self.stop(self.said("DONE 8"), expected=0)
        self.assertIn("attempt mismatch", self.hook_log())
        self.assertFalse((self.root / "lead-state.json").exists(), "the hook still writes nothing but its log")

    def test_the_settings_template_registers_the_hook_with_a_20_second_timeout(self):
        settings = json.loads((HOOKS / "settings.example.json").read_text())
        hook = settings["hooks"]["Stop"][0]["hooks"][0]
        self.assertEqual((hook["type"], hook["timeout"]), ("command", 20))
        self.assertTrue(shlex.split(hook["command"])[0].endswith("team-stop.sh"), hook["command"])
        self.assertEqual(len(shlex.split(hook["command"])), 2, "the record root is fixed in the command")
        self.assertTrue(os.access(HOOK, os.X_OK))

    def test_the_settings_template_still_works_when_both_paths_have_spaces(self):
        self.root = self.project / "my project" / ".team"
        self.admitted_with(claim_status="untested")
        hook = self.project / "my hooks" / "team-stop.sh"
        hook.parent.mkdir()
        hook.symlink_to(HOOK)
        settings = json.loads((HOOKS / "settings.example.json").read_text())
        command = settings["hooks"]["Stop"][0]["hooks"][0]["command"]
        command = command.replace("/absolute/path/to/.claude/hooks/team-stop.sh", str(hook))
        command = command.replace("/absolute/path/to/project/.team", str(self.root))
        result = subprocess.run(
            ["/bin/sh", "-c", command], text=True, capture_output=True, timeout=60,
            input=json.dumps({"session_id": "s", "prompt_id": "p1", "stop_hook_active": False,
                              "last_assistant_message": "DONE 7 tasks/7.md",
                              "background_tasks": [], "session_crons": []}),
            env={"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"], "HERDR_PANE_ID": PANE,
                 "TEAM_STOP_PREFLIGHT": str(PREFLIGHT), "TEAM_STOP_PYTHON": sys.executable})
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("greeting: missing passing claim", result.stderr)


    # ---- ticket 02: a silent stop leaves one QUIET event; today's feedback is unchanged ---------------------

    def fixture(self, name):
        return (FIXTURES / name).read_text()

    def quiet_events(self):
        quiet = self.root / "quiet"
        return sorted(p.name for p in quiet.glob("*.json")) if quiet.is_dir() else []

    def quiet_event(self):
        events = self.quiet_events()
        self.assertEqual(len(events), 1, f"expected exactly one quiet event, found {events}")
        return json.loads((self.root / "quiet" / events[0]).read_text())

    def test_a_silent_stop_writes_one_schema_1_quiet_event(self):
        self.admitted_with(receipt=False)
        result = self.stop(raw=self.fixture("stop-c1-baseline.json"), expected=0)
        self.assertEqual((result.stderr, self.hook_log()), ("", ""), "a written event is not a complaint")
        captured = json.loads(self.fixture("stop-c1-baseline.json"))
        event = self.quiet_event()
        self.assertEqual(set(event), {"schema", "type", "owner", "pane", "attempt", "session_id", "prompt_id",
                                      "reason", "waiting", "written_at"})
        self.assertEqual((event["schema"], event["type"], event["owner"], event["pane"], event["attempt"]),
                         (1, "QUIET", "alpha", PANE, "7"))
        self.assertEqual((event["session_id"], event["prompt_id"]),
                         (captured["session_id"], captured["prompt_id"]))
        self.assertEqual((event["reason"], event["waiting"]), ("no report", "none"))
        self.assertEqual(datetime.fromisoformat(event["written_at"]).utcoffset().total_seconds(), 0,
                         "the write time is UTC")
        self.assertRegex(self.quiet_events()[0], r"^[0-9a-f]{64}\.json$",
                         "the file name is a derived id, never text from the payload")

    def test_one_stop_delivered_twice_leaves_exactly_one_event(self):
        self.admitted_with(receipt=False)
        self.stop(raw=self.fixture("stop-c2-delivery-1.json"), expected=0)
        self.stop(raw=self.fixture("stop-c2-delivery-2.json"), expected=0)  # the same stop, delivered again
        self.assertEqual(len(self.quiet_events()), 1)
        self.assertEqual(self.hook_log(), "")

    def test_two_stops_in_one_session_leave_two_events(self):
        self.admitted_with(receipt=False)
        self.stop(raw=self.fixture("stop-c3-delivery-1.json"), expected=0)
        self.stop(raw=self.fixture("stop-c3-delivery-2.json"), expected=0)  # same session, a new prompt_id
        events = self.quiet_events()
        self.assertEqual(len(events), 2)
        first = json.loads((self.root / "quiet" / events[0]).read_text())
        second = json.loads((self.root / "quiet" / events[1]).read_text())
        self.assertEqual(first["session_id"], second["session_id"])
        self.assertNotEqual(first["prompt_id"], second["prompt_id"])

    def test_the_retry_of_a_blocked_stop_writes_nothing_new(self):
        self.admitted_with(receipt=False)
        self.stop(raw=self.fixture("stop-c9-delivery-1.json"), expected=0)
        first = self.quiet_events()[0]
        before = (self.root / "quiet" / first).read_bytes()
        self.stop(raw=self.fixture("stop-c9-retry.json"), expected=0)  # stop_hook_active: the same stop again
        self.assertEqual(self.quiet_events(), [first])
        self.assertEqual((self.root / "quiet" / first).read_bytes(), before)
        self.assertEqual(self.hook_log(), "")

    def test_an_existing_event_file_is_never_overwritten(self):
        self.admitted_with(receipt=False)
        self.stop(raw=self.fixture("stop-c2-delivery-1.json"), expected=0)
        path = self.root / "quiet" / self.quiet_events()[0]
        path.write_text('{"sentinel": true}\n')
        self.stop(raw=self.fixture("stop-c2-delivery-2.json"), expected=0)
        self.assertEqual(path.read_text(), '{"sentinel": true}\n')
        self.assertEqual(len(self.quiet_events()), 1)
        self.assertEqual(self.hook_log(), "")

    def test_background_work_in_flight_or_scheduled_writes_no_event(self):
        self.admitted_with(receipt=False)
        for name in ("stop-c6-delivery-1.json", "stop-c6-delivery-2.json", "stop-c7-scheduled.json"):
            with self.subTest(fixture=name):
                self.stop(raw=self.fixture(name), expected=0)
        self.assertEqual(self.quiet_events(), [])
        self.assertEqual(self.hook_log(), "")

    def test_an_unreadable_background_state_is_recorded_as_unknown_waiting(self):
        self.admitted_with(receipt=False)
        cases = {"key absent": {"background_tasks": None}, "not a list": {"session_crons": "none"},
                 "unknown status": {"background_tasks": [{"id": "b1", "status": "queued"}]},
                 "task without a status": {"background_tasks": [{"id": "b1"}]}}
        for label, changes in cases.items():
            with self.subTest(case=label):
                self.stop({**self.said("Still working; tests next."), "prompt_id": label, **changes}, expected=0)
        events = [json.loads((self.root / "quiet" / name).read_text()) for name in self.quiet_events()]
        self.assertEqual(len(events), len(cases))
        self.assertEqual({event["waiting"] for event in events}, {"unknown"})
        self.assertEqual(self.hook_log(), "")

    def test_known_background_work_wins_over_a_missing_or_malformed_other_key(self):
        self.admitted_with(receipt=False)
        running, scheduled = [{"status": "running"}], [{"id": "cron"}]
        cases = {"running, crons absent": {"background_tasks": running, "session_crons": None},
                 "running, crons malformed": {"background_tasks": running, "session_crons": 1},
                 "scheduled, tasks absent": {"background_tasks": None, "session_crons": scheduled},
                 "scheduled, tasks malformed": {"background_tasks": "bad", "session_crons": scheduled}}
        for label, changes in cases.items():
            with self.subTest(case=label):
                self.stop({**self.said("Still working."), "prompt_id": label, **changes}, expected=0)
        self.assertEqual(self.quiet_events(), [])
        self.assertEqual(self.hook_log(), "")

    def test_a_scalar_background_tasks_value_reaches_preflight_and_writes_unknown_waiting(self):
        self.admitted_with(receipt=False)
        for value in (1, True):
            with self.subTest(background_tasks=value):
                self.stop({**self.said("Still working."), "prompt_id": f"scalar {value!r}",
                           "background_tasks": value}, expected=0)
        events = [json.loads((self.root / "quiet" / name).read_text()) for name in self.quiet_events()]
        self.assertEqual(len(events), 2, "a scalar is a non-list value, not an unreadable payload")
        self.assertEqual({event["waiting"] for event in events}, {"unknown"})
        self.assertEqual(self.hook_log(), "")

    def test_id_pairs_that_only_differ_in_where_a_newline_falls_leave_two_events(self):
        self.admitted_with(receipt=False)
        for session_id, prompt_id in (("a\nb", "c"), ("a", "b\nc")):
            self.stop({**self.said("Still working."), "session_id": session_id, "prompt_id": prompt_id}, expected=0)
        events = [json.loads((self.root / "quiet" / name).read_text()) for name in self.quiet_events()]
        self.assertEqual(sorted((event["session_id"], event["prompt_id"]) for event in events),
                         [("a", "b\nc"), ("a\nb", "c")])
        self.assertEqual(self.hook_log(), "")

    def test_a_stop_without_a_reliable_identity_writes_no_event_and_logs_one_line(self):
        self.admitted_with(receipt=False)
        for missing in ("prompt_id", "session_id"):
            with self.subTest(missing=missing):
                before = len(self.hook_log().splitlines())
                self.stop({**self.said("Still working."), missing: None}, expected=0)
                self.assertEqual(self.quiet_events(), [])
                self.assertEqual(len(self.hook_log().splitlines()), before + 1)
                self.assertIn("unknown stop identity", self.hook_log().splitlines()[-1])

    def test_path_like_ids_stay_inside_the_quiet_folder(self):
        self.admitted_with(receipt=False)
        self.stop({**self.said("Still working."), "session_id": "../../etc/x"}, expected=0)
        events = self.quiet_events()
        self.assertEqual(len(events), 1)
        self.assertRegex(events[0], r"^[0-9a-f]{64}\.json$")
        self.assertEqual([p.name for p in (self.root / "quiet").iterdir()], events, "no stray temp file is left")
        event = json.loads((self.root / "quiet" / events[0]).read_text())
        self.assertEqual(event["session_id"], "../../etc/x", "payload text is data, never a file name")
        self.assertEqual(self.hook_log(), "")

    def test_a_done_claim_or_a_closing_return_writes_no_event_and_keeps_today_s_feedback(self):
        self.admitted_with(claim_status="untested")
        result = self.stop(self.said("Finished."), expected=2)  # a Return closes attempt 7, but is not ready
        self.assertIn("greeting: missing passing claim", result.stderr)
        self.assertEqual(self.quiet_events(), [])
        path = self.root / "tasks/7.md"
        path.write_text(path.read_text().replace("greeting: untested", "greeting: passed"))
        self.stop(self.said("Finished."), expected=0)  # a closing Return without a DONE line
        self.stop(expected=0)  # a DONE line naming the pane's attempt
        self.assertEqual(self.quiet_events(), [])
        self.assertEqual(self.hook_log(), "")

    def test_help_held_and_stopped_are_exempt_from_quiet_events(self):
        self.admitted_with(receipt=False)
        for text in ("HELP 7 I need the schema", "HELD 7 waiting for approval", "STOPPED 7 two approaches failed"):
            with self.subTest(text=text):
                self.stop(self.said(text), expected=0)
        self.assertEqual(self.quiet_events(), [])
        self.assertEqual(self.hook_log(), "")

    def test_an_unadmitted_pane_writes_no_quiet_event(self):
        self.admitted_with(receipt=False)
        self.stop(self.said("Still working."), pane="scratch:p9", expected=0)
        self.stop(self.said("Still working."), pane=None, expected=0)
        self.assertEqual(self.quiet_events(), [])
        self.assertEqual(self.hook_log(), "")

    def test_a_pinned_pane_records_no_owner(self):
        self.pinned_without_a_closing_return()
        self.stop(self.said("Still working."), expected=0)
        event = self.quiet_event()
        self.assertEqual((event["owner"], event["attempt"]), ("-", "9"))
        self.assertEqual(self.hook_log(), "")

    # ---- task 115: review 800's F3. A Return no reader can see is not a Return ---------------------------------

    def test_a_return_only_inside_an_html_comment_is_a_silent_stop_like_a_fenced_one_or_none(self):
        examples = {"comment": "\n<!--\n## Return — attempt 9\n\nCloses: 9\n-->\n",
                    "fence": "\n```markdown\n## Return — attempt 9\n\nCloses: 9\n```\n",
                    "none": ""}
        for name, extra in examples.items():
            with self.subTest(example=name):
                path = self.manual_return(attempt="9", name="manual-9.md", closes=False, extra=extra)
                self.pin(path, attempt="9")
                before = len(self.quiet_events())
                says = {"last_assistant_message": "Still working.", "prompt_id": "p-" + name}
                self.assertEqual(self.stop(says, expected=0).stderr, "", "the first call records the silence")
                self.assertEqual(len(self.quiet_events()), before + 1)
                self.stop({**says, "stop_hook_active": True}, expected=0)
                self.assertEqual(len(self.quiet_events()), before + 1, "the retry writes nothing new")
        self.assertEqual(self.hook_log(), "")

    def test_a_lead_record_return_only_inside_an_html_comment_is_a_silent_stop(self):
        self.admitted_with(receipt=False)
        with (self.root / "tasks/7.md").open("a") as stream:
            stream.write("\n<!--\n## Return — attempt 7\n\nCloses: 7\n-->\n")
        self.assertEqual(self.stop(self.said("Still working."), expected=0).stderr, "")
        self.assertEqual(self.quiet_event()["attempt"], "7")

    def test_a_visible_rejected_return_after_a_comment_still_gets_its_completion_feedback(self):
        visible = "\n<!-- a note -->\n## Return — attempt 9\n\nCloses: 9\n\n### Result\nDone.\n"
        path = self.manual_return(attempt="9", name="manual-9.md", closes=False, extra=visible)
        self.pin(path, attempt="9")
        self.assertIn("missing section '### Claims'", self.stop(self.said("Still working."), expected=2).stderr)
        self.assertEqual(self.quiet_events(), [])

    def test_a_read_only_quiet_folder_is_logged_and_the_stop_is_allowed(self):
        self.admitted_with(receipt=False)
        quiet = self.root / "quiet"
        quiet.mkdir()
        quiet.chmod(0o555)
        try:
            result = self.stop(self.said("Still working."), expected=0)
        finally:
            quiet.chmod(0o755)
        self.assertEqual(result.stderr, "")
        log = self.hook_log().splitlines()
        self.assertEqual(len(log), 1)
        self.assertIn("write failed", log[0])
        self.assertEqual([p.name for p in quiet.iterdir()], [])


if __name__ == "__main__":
    unittest.main()
