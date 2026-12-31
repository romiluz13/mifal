"""One part of the test files, several of them side by side, each under every Python, for tests/run.sh.

    python3 tests/run_files.py REPO SCRATCH K/N JOBS PYTHON...

The N parts share out the files by the time each takes, so that N computers that run them run every file. Each file is one
unittest run of its own. It passes only if it exits 0 and its own report counts a test.
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

SUITES = ("tests", "tests/shipped/team-lead", "tests/shipped/stewardship", "tests/shipped/tools",
          "tests/shipped/herdr_adapter")
# Seconds each file of 250 s or more took under both Pythons together on the GitHub Mac parts of the v0.7.2 release
# (run 52215760150). A file that is not here is weighed by its size at the rate of the other files, so none is left out.
BYTES_PER_SECOND = 228
SECONDS = {
    "tests/shipped/team-lead/test_flow_moves.py": 6612,
    "tests/shipped/team-lead/test_flow_walk.py": 4165,
    "tests/shipped/team-lead/test_flow_routes.py": 3744,
    "tests/shipped/team-lead/test_flow_walk_rules.py": 3322,
    "tests/shipped/team-lead/test_flow_tickets.py": 2771,
    "tests/shipped/team-lead/test_flow_looked.py": 2312,
    "tests/shipped/team-lead/test_flow_matt.py": 1970,
    "tests/shipped/team-lead/test_flow_omissions.py": 1463,
    "tests/shipped/team-lead/test_flow_route_moves.py": 1425,
    "tests/shipped/team-lead/test_flow_close.py": 1275,
    "tests/shipped/team-lead/test_flow_stated.py": 1215,
    "tests/shipped/herdr_adapter/test_lead.py": 886,
    "tests/shipped/team-lead/test_flow_brief_lead.py": 870,
    "tests/shipped/team-lead/test_flow_route_truth.py": 841,
    "tests/shipped/team-lead/test_flow_place.py": 754,
    "tests/test_rehearse_upgrade.py": 727,
    "tests/shipped/team-lead/test_flow_reopen.py": 704,
    "tests/shipped/team-lead/test_flow_request.py": 689,
    "tests/test_doctor.py": 592,
    "tests/shipped/team-lead/test_flow_briefs.py": 588,
    "tests/test_option_c.py": 561,
    "tests/shipped/team-lead/test_flow_applies.py": 535,
    "tests/test_update.py": 527,
    "tests/shipped/team-lead/test_flow_checkout_bytes.py": 523,
    "tests/test_rollback.py": 473,
    "tests/shipped/team-lead/test_workflow_contracts.py": 374,
    "tests/test_plug.py": 337,
    "tests/shipped/herdr_adapter/test_resume.py": 308,
    "tests/shipped/team-lead/test_flow_screens.py": 304,
    "tests/shipped/team-lead/test_flow_places.py": 259,
}
# These measure time or start eight browsers at once. Beside other files on a busy computer they fail for its sake, not
# for Mifal's, so they run last, one at a time. Their own limits stay as strict as they are.
ALONE = ("tests/shipped/herdr_adapter/test_event_loop.py", "tests/test_look.py")


def split(value):
    found = re.fullmatch(r"([1-9][0-9]?)/([1-9][0-9]?)", value)
    if not found or int(found.group(1)) > int(found.group(2)):
        print(f"tests/run.sh: MIFAL_PART={value!r} is not K/N with K from 1 to N", file=sys.stderr)
        sys.exit(2)
    return int(found.group(1)), int(found.group(2))


def weight(repo, path):
    return SECONDS.get(path.relative_to(repo).as_posix()) or path.stat().st_size / BYTES_PER_SECOND


def test_files(repo):
    """Every suite's test files, longest first as far as is known. A file no suite runs is an error."""
    files = []
    for suite in SUITES:
        found = [p for p in (repo / suite).glob("test_*.py")]
        if not found:
            sys.exit(f"tests/run.sh: {suite} has no test file")
        files += found
    for path in (repo / "tests").rglob("test_*.py"):
        if path not in files:
            sys.exit(f"tests/run.sh: {path.relative_to(repo).as_posix()} is in no suite, so no part would run it")
    return sorted(files, key=lambda p: (-weight(repo, p), p.relative_to(repo).as_posix()))


def shares(repo, files, count):
    parts, weights = [[] for _ in range(count)], [0] * count
    for path in files:
        lightest = weights.index(min(weights))
        parts[lightest].append(path)
        weights[lightest] += weight(repo, path)
    return parts


def fresh_home(repo, parent):
    """A HOME of its own for one run, whose Pool and tools are this tree's, as tests/run.sh makes them."""
    home = Path(tempfile.mkdtemp(dir=parent))
    (home / ".agents" / "mifal").mkdir(parents=True)
    (home / ".agents" / "skills").symlink_to(repo / "skills")
    (home / ".agents" / "mifal" / "tools").symlink_to(repo / "tools")
    return str(home)


def run(repo, homes, python, path):
    """The file's name, its exit status, how many tests it reported, its output and its seconds."""
    suite = path.parent.relative_to(repo).as_posix()
    command = [python, "-B", "-m", "unittest", "discover", "-s", "." if suite == "tests" else suite, "-p", path.name]
    if suite == "tests":
        cwd, env = path.parent, dict(os.environ, MIFAL_TEST_PYTHON=python, PYTHONDONTWRITEBYTECODE="1")
    else:
        cwd, env = repo, {"HOME": fresh_home(repo, homes), "PATH": "/usr/bin:/bin", "TERM": "dumb", "LANG": "en_US.UTF-8",
                          "PYTHONDONTWRITEBYTECODE": "1"}
    # A file that hangs prints nothing else until the job is cancelled.
    print(f"-- {suite}/{path.name} under {python}: started", flush=True)
    start = time.monotonic()
    done = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT)
    output = done.stdout.decode("utf-8", "replace")
    counts = re.findall(r"(?m)^Ran (\d+) tests? in ", output)
    return (f"{suite}/{path.name}", done.returncode, int(counts[-1]) if counts else 0, output,
            time.monotonic() - start)


def main(argv):
    repo, homes, part, jobs, pythons = Path(argv[0]), argv[1], argv[2], int(argv[3]), argv[4:]
    k, count = split(part)
    chosen = shares(repo, test_files(repo), count)[k - 1]
    if not chosen:
        sys.exit(f"tests/run.sh: part {part} has no test file")
    print(f"tests/run.sh: part {part}, {len(chosen)} files under each of {len(pythons)} Pythons, {jobs} at a time",
          flush=True)
    failed, totals, runs = [], {}, 0
    alone = [path for path in chosen if path.relative_to(repo).as_posix() in ALONE]
    for files, side in (([path for path in chosen if path not in alone], jobs), (alone, 1)):
        with ThreadPoolExecutor(side) as pool:
            running = {pool.submit(run, repo, homes, python, path): python for path in files for python in pythons}
            runs += len(running)
            for done in as_completed(running):
                python = running[done]
                name, status, ran, output, seconds = done.result()
                print(f"== {name} under {python}: exit {status}, {ran} tests, {seconds:.0f} s\n{output}", flush=True)
                key = (python, name.rsplit("/", 1)[0])
                totals[key] = totals.get(key, 0) + ran
                if status or not ran:
                    failed.append(f"{name} under {python}: exit {status}, {ran} tests")
    for (python, suite), ran in sorted(totals.items()):
        print(f"tests/run.sh: part {part}: {suite} under {python}: {ran} tests")
    for line in failed:
        print(f"tests/run.sh: FAILED {line}")
    print(f"tests/run.sh: part {part}: {runs} runs, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
