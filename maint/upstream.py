#!/usr/bin/env python3
"""Keep the vendored skills current with their upstreams, and offer Mifal's changes back.

    python3 maint/upstream.py status          what changed upstream; exit 1 if a vendored skill is behind
    python3 maint/upstream.py pull SKILL...   three-way merge the upstream head into skills/SKILL; exit 1 on a conflict
                                              or a skill left out. --all takes every one behind; --clean never
                                              leaves a conflict marker
    python3 maint/upstream.py diff SKILL      Mifal's changes to SKILL against its recorded upstream, as a patch

third_party/provenance.json is the record: per skill, the upstream folder, the commit it was taken from and that
folder's tree. pull rewrites those and the list of files Mifal changed; it never commits. Upstreams are fetched with
git into ~/.cache/mifal-upstream (MIFAL_UPSTREAM_CACHE); MIFAL_UPSTREAM_BASE replaces https://github.com.
"""
import argparse
import difflib
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

IGNORED = {"__pycache__", ".DS_Store"}


class Failed(Exception):
    pass


def git(git_dir, *args, check=True):
    result = subprocess.run(["git", "--git-dir", str(git_dir), *args], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL)
    if check and result.returncode:
        raise Failed(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def fetch(repo, fetched={}):
    """The cache's bare clone of repo, fetched once per run; a repo that failed is not tried again."""
    if repo not in fetched:
        try:
            fetched[repo] = _fetch(repo)
        except Failed as e:
            fetched[repo] = e
    if isinstance(fetched[repo], Failed):
        raise fetched[repo]
    return fetched[repo]


def one_line(error) -> str:
    """The weekly job picks what needs a person by line."""
    return " ".join(str(error).split())


def _fetch(repo):
    base = os.environ.get("MIFAL_UPSTREAM_BASE", "https://github.com")
    cache = Path(os.environ.get("MIFAL_UPSTREAM_CACHE") or Path.home() / ".cache" / "mifal-upstream")
    git_dir = cache / (repo.replace("/", "__") + ".git")
    url = f"{base}/{repo}.git"
    if not git_dir.exists():
        cache.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(["git", "clone", "--quiet", "--bare", "--filter=blob:none", url, str(git_dir)],
                                capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if result.returncode:
            raise Failed(f"cannot clone {url}: {result.stderr.strip()}")
    else:
        git(git_dir, "fetch", "--quiet", "--prune", url, "+HEAD:refs/heads/mifal-upstream-head")
    if not git(git_dir, "rev-parse", "--verify", "--quiet", "refs/heads/mifal-upstream-head", check=False).stdout:
        git(git_dir, "fetch", "--quiet", url, "+HEAD:refs/heads/mifal-upstream-head")
    return git_dir, git(git_dir, "rev-parse", "refs/heads/mifal-upstream-head").stdout.strip()


def tree_of(git_dir, commit, path):
    result = git(git_dir, "rev-parse", "--verify", "--quiet", f"{commit}:{path}", check=False)
    return result.stdout.strip() or None


def skill_tree(git_dir, commit, path):
    """The tree of the skill folder, or None: a folder upstream left without its SKILL.md is not a skill any more."""
    return tree_of(git_dir, commit, path) if tree_of(git_dir, commit, f"{path}/SKILL.md") else None


def files_at(git_dir, commit, path, executable=None):
    """{relative path: bytes} of every file under path at commit; executable, when given, collects the 100755 ones."""
    out = git(git_dir, "ls-tree", "-r", "-z", f"{commit}:{path}").stdout
    files = {}
    for entry in filter(None, out.split("\0")):
        meta, rel = entry.split("\t", 1)
        mode, kind, sha = meta.split()[:3]
        if mode == "120000" or kind != "blob":
            raise Failed(f"{path}/{rel} is a {'symlink' if mode == '120000' else kind} at {commit[:12]}; "
                         "upstream.py copies regular files only, so take this skill by hand")
        if mode == "100755" and executable is not None:
            executable.add(rel)
        # The cache is a partial clone, so this read can need the network.
        blob = subprocess.run(["git", "--git-dir", str(git_dir), "cat-file", "blob", sha], capture_output=True,
                              stdin=subprocess.DEVNULL)
        if blob.returncode:
            raise Failed(f"cannot read {path}/{rel} at {commit[:12]}: {blob.stderr.decode(errors='replace').strip()}")
        files[rel] = blob.stdout
    return files


def renamed_to(git_dir, commit, head, path):
    """The skill folder path's SKILL.md moved to between commit and head, or None when it was removed."""
    out = git(git_dir, "diff-tree", "-r", "-z", "-M", "--name-status", commit, head).stdout.split("\0")
    fields = iter(filter(None, out))
    for code in fields:
        old = next(fields)
        new = next(fields) if code[0] in "RC" else None
        if code[0] == "R" and old == f"{path}/SKILL.md" and new.endswith("/SKILL.md"):
            return new[:-len("/SKILL.md")]
    return None


def gone(git_dir, head, record, repo_name):
    new = renamed_to(git_dir, record["commit"], head, record["upstream"])
    if new:
        return f"{record['upstream']} was renamed to {new} upstream in {repo_name}", new
    return f"{record['upstream']} is gone upstream in {repo_name}", None


def refuse_links(repo: Path, name):
    """pull writes only regular files inside the checkout, so a link on the way to any of them stops it."""
    folder = repo / "skills" / name
    found = [p for p in (repo / "skills", folder) if p.is_symlink()]
    for root, dirs, files in os.walk(folder):
        found += [Path(root) / e for e in dirs + files if (Path(root) / e).is_symlink()]
    if found:
        raise Failed(f"{found[0].relative_to(repo)} is a symlink; pull writes only regular files inside the "
                     "checkout, so nothing was pulled")


def files_on_disk(folder: Path):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and not IGNORED & set(p.relative_to(folder).parts)}


def modified(ours, theirs):
    record = {"changed": sorted(r for r in ours if r in theirs and ours[r] != theirs[r]),
              "added": sorted(r for r in ours if r not in theirs),
              "removed": sorted(r for r in theirs if r not in ours)}
    return {k: v for k, v in record.items() if v}


def load(repo: Path):
    return json.loads((repo / "third_party" / "provenance.json").read_text(encoding="utf-8"))


def save(repo: Path, data):
    (repo / "third_party" / "provenance.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def skills(data):
    for component in data["components"]:
        for name, record in component.get("skills", {}).items():
            yield component, name, record


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def status(repo: Path) -> int:
    data, behind, shipped, renamed = load(repo), 0, {}, set()
    unreachable = set()

    def reachable(repo_name):
        if repo_name in unreachable:
            return False
        try:
            fetch(repo_name)
            return True
        except Failed as e:
            unreachable.add(repo_name)
            print(f"{repo_name}: left out: {one_line(e)}")
            return False

    for component, name, s in skills(data):
        shipped.setdefault(component["repo"], set()).add(s["upstream"])
        if not reachable(component["repo"]):
            continue
        git_dir, head = fetch(component["repo"])
        now = skill_tree(git_dir, head, s["upstream"])
        if now is None:
            behind += 1
            message, new = gone(git_dir, head, s, component["repo"])
            if new:
                renamed.add((component["repo"], new))
            print(f"{name}: {message}")
            continue
        if now == s["tree"]:
            print(f"{name}: up to date")
            continue
        behind += 1
        log = git(git_dir, "log", "--format=%h %s", f"{s['commit']}..{head}", "--", s["upstream"]).stdout.splitlines()
        print(f"{name}: behind {component['repo']} by {plural(len(log), 'commit')}")
        for line in log[:10]:
            print(f"    {line}")
        diff = git(git_dir, "diff-tree", "-r", "--name-status", s["tree"], now).stdout.splitlines()
        verbs = {"A": "added", "M": "changed", "D": "removed"}
        for line in diff:
            code, rel = line.split("\t", 1)
            print(f"    {verbs.get(code[0], code)} {rel}")
    for component in data["components"]:
        repo_name, paths = component["repo"], shipped.get(component["repo"])
        if "skills" not in component or not reachable(repo_name):
            continue
        git_dir, head = fetch(repo_name)
        skipped = component.get("skipped", {})
        parents = {str(Path(s["upstream"]).parent) for s in component["skills"].values()}
        parents |= set(component.get("watch", []))
        # A category folder beside the watched ones that nobody has decided about.
        for root in sorted({str(Path(p).parent) for p in parents} - {"."}):
            for child in git(git_dir, "ls-tree", "-d", "--name-only", f"{head}:{root}", check=False).stdout.split():
                folder = f"{root}/{child}"
                if folder in parents or folder in skipped:
                    continue
                for file in git(git_dir, "ls-tree", "-r", "--name-only", head, f"{folder}/").stdout.splitlines():
                    path = file[:-len("/SKILL.md")]
                    if (file.endswith("/SKILL.md") and path not in paths and path not in skipped
                            and (repo_name, path) not in renamed):
                        print(f"{repo_name}: new, not shipped: {path}")
        for parent in sorted(parents):
            listing = git(git_dir, "ls-tree", "-d", "--name-only", f"{head}:{parent}", check=False).stdout.split()
            for child in listing:
                path = f"{parent}/{child}"
                if (path not in paths and path not in skipped and (repo_name, path) not in renamed
                        and tree_of(git_dir, head, f"{path}/SKILL.md")):
                    print(f"{repo_name}: new, not shipped: {path}")
        for path in skipped:
            if not tree_of(git_dir, head, f"{path}/SKILL.md"):
                print(f"{repo_name}: skipped {path} is gone upstream; drop it from provenance.json")
    for component in data["components"]:
        if "skills" in component or not _commit(component.get("revision", "")) or not reachable(component["repo"]):
            continue
        git_dir, head = fetch(component["repo"])
        count = int(git(git_dir, "rev-list", "--count", f"{component['revision']}..{head}").stdout)
        if count:
            print(f"{component['name']}: {plural(count, 'new upstream commit')} since the adapted revision; "
                  f"read them and adapt by hand ({component.get('adaptations', 'adapted')})")
        else:
            print(f"{component['name']}: up to date")
    if unreachable:
        print(f"{plural(len(unreachable), 'upstream')} could not be checked.")
    if behind or not unreachable:
        print(f"{plural(behind, 'vendored skill')} behind upstream." if behind
              else "Every vendored skill is current with upstream.")
    return 1 if behind or unreachable else 0


def _commit(text):
    return len(text) == 40 and all(c in "0123456789abcdef" for c in text)


def find(data, name):
    for component, skill, s in skills(data):
        if skill == name:
            return component, s
    print(f"upstream.py: no vendored skill named {name!r} in third_party/provenance.json", file=sys.stderr)
    raise SystemExit(2)


def pull(repo: Path, names, every=False, clean=False) -> int:
    data, conflicts, left_out, planned = load(repo), 0, 0, []
    if every:
        names = [name for _, name, _ in skills(data)]
    for name in names:
        component, s = find(data, name)
        refuse_links(repo, name)
        try:
            git_dir, head = fetch(component["repo"])
        except Failed as e:
            if not every:
                raise
            left_out += 1
            print(f"{name}: left out: {one_line(e)}")
            continue
        now = skill_tree(git_dir, head, s["upstream"])
        if now is None:
            left_out += 1
            print(f"{name}: {gone(git_dir, head, s, component['repo'])[0]}; not pulled")
            continue
        if now == s["tree"]:
            if not every:
                print(f"{name}: up to date")
            continue
        executable, base_executable = set(), set()
        try:
            # "was": where the folder sat at the recorded commit, when upstream has moved it since.
            base = files_at(git_dir, s["commit"], s.get("was", s["upstream"]), base_executable)
            theirs = files_at(git_dir, head, s["upstream"], executable)
        except Failed as e:
            if not every:
                raise
            left_out += 1
            print(f"{name}: left out: {one_line(e)}")
            continue
        planned.append((name, component, s, head, now, base, theirs, executable, executable ^ base_executable))
    for name, component, s, head, now, base, theirs, executable, moded in planned:
        folder = repo / "skills" / name
        writes, notes, clashes = plan_merge(name, base, theirs, files_on_disk(folder))
        if clean and clashes:
            left_out += 1
            print(f"{name}: left out: conflict in {', '.join(clashes)}; run `python3 maint/upstream.py pull {name}`")
            continue
        conflicts += len(clashes)
        # Removals first: on a disk that ignores case, a new spelling and the old one are the same file.
        for rel, content in sorted(writes.items(), key=lambda item: item[1] is not None):
            if content is None:
                (folder / rel).unlink()
                parent = (folder / rel).parent
                while parent != folder and not any(parent.iterdir()):
                    parent.rmdir()
                    parent = parent.parent
            else:
                (folder / rel).parent.mkdir(parents=True, exist_ok=True)
                (folder / rel).write_bytes(content)
                (folder / rel).chmod(0o755 if rel in executable else 0o644)
        for note in notes:
            print(note)
        for rel in sorted((moded & set(base) & set(theirs)) - set(writes)):
            if (folder / rel).is_file():
                (folder / rel).chmod(0o755 if rel in executable else 0o644)
                print(f"mode skills/{name}/{rel}")
        s.update(commit=head, tree=now, modified=modified(files_on_disk(folder), theirs))
        s.pop("was", None)
        print(f"{name}: now at {component['repo']} {head[:12]}")
    save(repo, data)
    ask_matt_pin(repo)
    if conflicts:
        print(f"{plural(conflicts, 'conflict')} to resolve. Then follow MAINTAINING.md: inventory, tests, review.")
        return 1
    print("Next: review the diff, then follow MAINTAINING.md: inventory, tests, review.")
    return 1 if left_out else 0


def plan_merge(name, base, theirs, ours):
    """What merging theirs into ours would write (None removes a file), say, and fail to merge; nothing is written."""
    writes, notes, clashes = {}, [], []
    for rel in sorted(set(base) | set(theirs) | set(ours)):
        b, t, o = base.get(rel), theirs.get(rel), ours.get(rel)
        shown = f"skills/{name}/{rel}"
        if o == t or b == t:
            continue
        if o == b:
            writes[rel] = t
            notes.append(f"{'remove' if t is None else 'update' if o is not None else 'add'} {shown}")
            continue
        if t is None:
            notes.append(f"conflict {shown}: deleted upstream, changed by Mifal; kept Mifal's")
        elif o is None:
            notes.append(f"conflict {shown}: deleted by Mifal, changed upstream; left deleted")
        else:
            writes[rel], merged = merge(o, b or b"", t)
            if merged:
                notes.append(f"merge {shown}")
                continue
            notes.append(f"conflict {shown}: both changed the same lines; resolve the markers")
        clashes.append(shown)
    kept = {rel.casefold(): rel for rel in ours if writes.get(rel, b"") is not None}
    for rel in [r for r, content in writes.items() if content is not None and r not in ours]:
        other = kept.get(rel.casefold())
        if other:
            del writes[rel]
            notes.append(f"conflict skills/{name}/{rel}: the same file as {other} on a disk that ignores case; kept "
                         f"{other}")
            clashes.append(f"skills/{name}/{rel}")
    return writes, notes, clashes


def ask_matt_pin(repo: Path):
    """The workflow map pins the Ask Matt body it was reviewed against, and every Matt gate refuses another body."""
    body, workflow_map = repo / "skills/ask-matt/SKILL.md", repo / "skills/engineering-workflow/references/workflow-map.md"
    if not body.is_file() or not workflow_map.is_file():
        return
    digest = hashlib.sha256(body.read_bytes()).hexdigest()
    if f"Ask Matt body: sha256:{digest}" not in workflow_map.read_text(encoding="utf-8"):
        print(f"The workflow map pins another Ask Matt body. Read skills/ask-matt/SKILL.md against the map's rows, fix "
              f"any row that no longer matches, then set its 'Ask Matt body:' line to sha256:{digest}.")


def merge(ours: bytes, base: bytes, theirs: bytes):
    with tempfile.TemporaryDirectory(prefix="mifal-merge-") as temp:
        paths = [Path(temp) / n for n in ("ours", "base", "theirs")]
        for path, content in zip(paths, (ours, base, theirs)):
            path.write_bytes(content)
        result = subprocess.run(["git", "merge-file", "-p", "-L", "mifal", "-L", "upstream base", "-L", "upstream",
                                 *map(str, paths)], capture_output=True, stdin=subprocess.DEVNULL)
        if result.returncode < 0 or result.returncode > 127:
            raise Failed(f"git merge-file failed: {result.stderr.decode(errors='replace').strip()}")
        return result.stdout, result.returncode == 0


def diff(repo: Path, name) -> int:
    component, s = find(load(repo), name)
    git_dir, _ = fetch(component["repo"])
    base = files_at(git_dir, s["commit"], s.get("was", s["upstream"]))
    ours = files_on_disk(repo / "skills" / name)
    for rel in sorted(set(base) | set(ours)):
        if base.get(rel) == ours.get(rel):
            continue
        a = (base.get(rel) or b"").decode("utf-8", errors="replace").splitlines(keepends=True)
        b = (ours.get(rel) or b"").decode("utf-8", errors="replace").splitlines(keepends=True)
        for line in difflib.unified_diff(a, b, f"a/{s['upstream']}/{rel}" if rel in base else "/dev/null",
                                         f"b/{s['upstream']}/{rel}" if rel in ours else "/dev/null"):
            sys.stdout.write(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return 0


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1],
                        help="the Mifal checkout (default: the one holding this script)")
    parser = argparse.ArgumentParser(prog="upstream.py", description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", parents=[common])
    pulling = sub.add_parser("pull", parents=[common])
    pulling.add_argument("skills", nargs="*")
    pulling.add_argument("--all", action="store_true", help="every vendored skill that is behind")
    pulling.add_argument("--clean", action="store_true", help="leave a skill that would conflict untouched")
    sub.add_parser("diff", parents=[common]).add_argument("skill")
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            return status(args.repo)
        if args.command == "pull":
            if bool(args.skills) == args.all:
                parser.error("pull takes skill names or --all")
            return pull(args.repo, args.skills, args.all, args.clean)
        return diff(args.repo, args.skill)
    except Failed as e:
        print(f"upstream.py: {e}", file=sys.stderr)
        return 3
    except Exception as e:
        # Python would exit 1, which the weekly job reads as "some skills are behind".
        print(f"upstream.py: {type(e).__name__}: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
