"""One part of the test files, several of them side by side, each under every Python, for tests/run.sh.

    python3 tests/run_files.py REPO SCRATCH K/N JOBS PYTHON...

The N parts share out the files by name and size, so that N computers that run them run every file. Each file is one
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
# Small files that run for longer than any other: started last, one would run on alone.
SLOW = ("tests/shipped/team-lead/test_flow_walk.py",)


def split(value):
    found = re.fullmatch(r"([1-9][0-9]?)/([1-9][0-9]?)", value)
    if not found or int(found.group(1)) > int(found.group(2)):
        print(f"tests/run.sh: MIFAL_PART={value!r} is not K/N with K from 1 to N", file=sys.stderr)
        sys.exit(2)
    return int(found.group(1)), int(found.group(2))


def test_files(repo):
    """Every suite's test files, longest first as far as their size tells. A file no suite runs is an error."""
    files = []
    for suite in SUITES:
        found = [p for p in (repo / suite).glob("test_*.py")]
        if not found:
            sys.exit(f"tests/run.sh: {suite} has no test file")
        files += found
    for path in (repo / "tests").rglob("test_*.py"):
        if path not in files:
            sys.exit(f"tests/run.sh: {path.relative_to(repo).as_posix()} is in no suite, so no part would run it")
    return sorted(files, key=lambda p: (p.relative_to(repo).as_posix() not in SLOW, -p.stat().st_size,
                                        p.relative_to(repo).as_posix()))


def shares(files, count):
    parts, sizes = [[] for _ in range(count)], [0] * count
    for path in files:
        lightest = sizes.index(min(sizes))
        parts[lightest].append(path)
        sizes[lightest] += path.stat().st_size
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
    chosen = shares(test_files(repo), count)[k - 1]
    if not chosen:
        sys.exit(f"tests/run.sh: part {part} has no test file")
    print(f"tests/run.sh: part {part}, {len(chosen)} files under each of {len(pythons)} Pythons, {jobs} at a time",
          flush=True)
    failed, totals = [], {}
    with ThreadPoolExecutor(jobs) as pool:
        running = {pool.submit(run, repo, homes, python, path): python for path in chosen for python in pythons}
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
    print(f"tests/run.sh: part {part}: {len(running)} runs, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
