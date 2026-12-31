"""mifal doctor: prove an install is healthy. Read-only: it writes nothing, uses no network, runs no harness,
and opens no token or credential file itself (`herdr status` loads Herdr's own config). It reads Mifal's own
files and the rules files it wired, plus declared skill-setting files using the Harness's supported schema.
In a Codex Home served through config.toml, it also reads the Guide key, hooks.json and the [hooks] table."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import codex_config as cc
from . import harness
from . import herdr
from . import manifest as mf
from .install import Unreadable, blocker, configured, engine_missing, further_homes, moved_folders
from .manifest import expected, state

ROOT_VARIABLES = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR", "OPENCODE_CONFIG_DIR",
                  "XDG_CONFIG_HOME")


class Report:
    def __init__(self, out):
        self.out, self.counts = out, {"PASS": 0, "WARN": 0, "FAIL": 0}

    def line(self, status, check, detail, fix=None):
        self.counts[status] += 1
        self.out(f"{status} {check}: {detail}")
        if fix:
            self.out(f"     fix: {fix}")


def _validator(h):
    path = h.pool / "team-lead" / "scripts" / "validate_contracts.py"
    spec = importlib.util.spec_from_file_location("mifal_installed_validator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return path, module


def _state(path):
    """state(path), or ("unreadable",) inside a folder that cannot be searched, where Python 3.9 raises."""
    try:
        return state(path)
    except OSError:
        return ("unreadable",)


def _edited(h, data) -> bool:
    """Whether a plain reinstall would stop on something of Mifal's that the person changed, not merely removed."""
    for e in data["entries"]:
        path = Path(e["path"])
        if e["kind"] in ("file", "symlink") and _state(path) not in (expected(e), mf.MISSING, ("unreadable",)):
            return True
        if e["kind"] == "block" and os.path.isfile(path) and not os.path.islink(path):
            try:
                found = harness.BLOCK.findall(path.read_bytes().decode("utf-8", errors="replace"))
            except OSError:
                continue  # _guide reports it
            # A block removed from a file that is still there stops a plain reinstall too.
            if len(found) > 1 or e["sha256"] not in map(harness.digest, found):
                return True
    return False


def _reinstall(h, data) -> str:
    # --overwrite-edits saves a file by moving it, which Mifal does not do between filesystems.
    across = [h.show(e["path"]) for e in data["entries"] if e["kind"] in ("file", "symlink")
              and _state(Path(e["path"])) not in (expected(e), mf.MISSING, ("unreadable",))
              and mf.device(Path(e["path"]).parent) != mf.device(h.saved)]
    if across:
        return f"move {', '.join(across)} out of the way, then run `{mf.installer_for(data)}`"
    if _edited(h, data):
        return (f"run `{mf.installer_for(data, ' --overwrite-edits')}`; it saves a copy of each file you changed, "
                "then replaces it")
    return f"run `{mf.installer_for(data)}`"


def doctor(h: mf.Home, env, out) -> int:
    r = Report(out)
    loaded = mf.load(h)
    if loaded is None:
        r.line("FAIL", "manifest", f"no Manifest at {h.show(h.manifest)}",
               f"run `{mf.installer(Path(__file__).resolve().parents[2])}`")
        return 1
    data = loaded[0]
    source = data.get("source") or {}
    out(f"mifal {data.get('version')}, installed from {source.get('path')} at {(source.get('revision') or 'no revision')[:12]}")
    if data.get("uninstalling"):
        r.line("FAIL", "manifest", "an uninstall was interrupted", f"run `{mf.finish_uninstall(data)}` to finish it")
        return 1
    if data.get("state") != "complete":
        r.line("FAIL", "manifest", "an install was interrupted", f"run `{mf.installer_for(data)}` to roll it back")
        return 1
    show = h.show
    shell = env
    fix_all = _reinstall(h, data)
    env, notes = harness.recorded_env(data, shell, show)
    for line in notes:
        out(line)

    for line in moved_folders(h, data.get("folders", {})):
        r.line("FAIL", "folders", line, "put the folder back where it was")

    layout = [h.engine / "bin" / "mifal", h.engine / "AGENTS.md", h.pool]
    missing = [show(p) for p in layout if not p.exists()]
    linked = os.path.islink(h.link) and os.readlink(h.link) == str(h.engine / "bin" / "mifal")
    if missing or not linked:
        r.line("FAIL", "layout", "missing " + ", ".join(missing + ([] if linked else [show(h.link)])), fix_all)
    else:
        r.line("PASS", "layout", f"engine {show(h.engine)}, Pool {show(h.pool)}, command {show(h.link)}")

    changed = [show(e["path"]) for e in data["entries"]
               if e["kind"] in ("file", "symlink") and _state(Path(e["path"])) != expected(e)]
    if changed:
        more = f" and {len(changed) - 5} more" if len(changed) > 5 else ""
        r.line("FAIL", "manifest", f"{len(changed)} installed path(s) changed or missing: "
               + ", ".join(changed[:5]) + more, fix_all)
    else:
        r.line("PASS", "manifest", f"{sum(e['kind'] in ('file', 'symlink') for e in data['entries'])} paths as installed")

    try:
        absent = engine_missing(h, data)
    except Unreadable as e:
        r.line("WARN", "engine", f"completeness could not be checked: {e}",
               "restore the clone recorded in the Manifest at its installed revision, or run "
               f"`{mf.installer_for(dict(data, source={'url': source.get('url')}))}`")
    else:
        if absent:
            r.line("WARN", "engine", f"{len(absent)} file(s) the installed revision installs are missing from "
                   f"{show(h.engine)}, e.g. {show(absent[0])}", "run mifal update")

    clone = (data.get("source") or {}).get("path")
    saved = [Path(e["path"]) for e in data["entries"] if e["kind"] == "backup" and os.path.lexists(e["backup"])]
    from_clone = sum(bool(clone) and p.is_relative_to(clone) for p in saved)
    if len(saved) > from_clone:
        out(f"note {len(saved) - from_clone} skill folder(s) or link(s) of yours are saved in "
            f"{show(h.engine / 'backup')}: a release took their names. To keep one under another name, copy it from "
            "there; mifal uninstall puts each back where it was when that place is free")
    if from_clone:
        out(f"note {from_clone} item(s) of yours from your Mifal clone are saved in {show(h.engine / 'backup')}: git "
            "ignored them and a release added tracked files where they were. They stay there after mifal uninstall "
            "while the clone has the release's files in their place; to keep one, copy it from there, but copying "
            "it back into the clone makes the clone's tracked file differ")

    guide = h.engine / "AGENTS.md"
    guide_text = guide.read_text(encoding="utf-8") if guide.is_file() else ""
    guide_sha = hashlib.sha256(guide.read_bytes()).hexdigest() if guide.is_file() else None
    blocks = {e["path"]: e for e in data["entries"] if e["kind"] == "block"}
    skills = sorted(p.name for p in h.pool.iterdir() if (p / "SKILL.md").is_file()) if h.pool.is_dir() else []
    pool_prefix = str(h.pool) + os.sep
    mifal_skills = {e["path"][len(pool_prefix):].split(os.sep, 1)[0] for e in data["entries"]
                    if e["kind"] in ("file", "symlink") and e["path"].startswith(pool_prefix)}
    keys = {e["path"]: e for e in data["entries"] if e["kind"] == "key"}
    for name, rec in sorted(mf.homes(data), key=lambda home: home[0]):
        if rec["status"] == "wired":
            audit = harness.skill_filters(name, h.home, Path(rec["root"]), h.pool, mifal_skills, show, env=env)
            _skill_filters(r, name, audit, rec.get("delivery") == "config")
        if rec.get("delivery") == "config":
            _key(r, rec, keys.get(rec["config"]), guide_sha, h, data, fix_all)
            continue
        if rec["status"] != "wired":
            again = f"run `{mf.installer_for(data)}`"
            try:
                w = harness.plan(name, h.home, env, Path(rec["root"]), show, again)
            except (OSError, UnicodeError):
                r.line("WARN", f"guide {name}", f"not wired, and {show(rec['root'])} holds a file that cannot be read")
                continue
            why = None
            if not w.skip and w.rules.is_symlink():
                why = blocker(h, env, name, Path(rec["root"]), guide_text, again)
                if why and name != "codex" and harness.text_block_in(w.rules, guide_sha):
                    why = None
            if w.skip:
                r.line("FAIL", f"guide {name}", "not wired: " + w.reason, w.way)
            elif why:
                r.line("WARN", f"guide {name}", "not wired: " + why[0], why[1])
            else:
                # The fix runs in a shell where the variable may be unset, so the command names the recorded root itself.
                variable = harness.VARIABLES.get(name)
                if not os.path.lexists(rec["root"]):
                    run = f"run `{mf.installer_for(data, ' --home ' + shlex.quote(name + '=' + rec['root']))}`"
                elif variable and Path(rec["root"]) != harness.roots(
                        h.home, {k: v for k, v in env.items() if k != variable})[name]:
                    run = f"run `{variable}={shlex.quote(str(rec['root']))} {mf.installer_for(data)}`"
                else:
                    run = again
                fix = run
                if w.warn:
                    fix = (f"{run[:-1]} --overwrite-edits`; {harness.TITLES[name]} then reads "
                           f"{show(w.rules)}, not {show(harness.reads_now(name, h.home, env, Path(rec['root'])))}")
                r.line("WARN", f"guide {name}", f"found at {show(Path(rec['root']))}, not served", fix)
            continue
        rules, root = Path(rec["rules"]), Path(rec["root"])
        if rec.get("delivery") == "link":
            _through(r, name, rules, root, guide_sha, guide_text, h, env, data, fix_all)
        else:
            _guide(r, name, rules, root, blocks.get(rec["rules"]), guide_sha, h, env, data, fix_all)
        if name == "claude":
            def exact(n):
                link = root / "skills" / n
                if os.path.realpath(root / "skills") == str(h.pool):
                    return os.path.isdir(link)
                return os.path.islink(link) and os.readlink(link) == str(h.pool / n)

            def resolves(n):
                link = root / "skills" / n
                return os.path.islink(link) and os.path.realpath(link) == os.path.realpath(h.pool / n)

            # Uninstall matches the recorded link text, so Mifal's own links must match exactly; a link of yours only has to work.
            wrong = [n for n in skills if n in mifal_skills and not exact(n)]
            yours = [n for n in skills if n not in mifal_skills and not resolves(n)]
            if wrong:
                r.line("FAIL", "skills claude", f"{len(wrong)} skill link(s) missing or changed in "
                       f"{show(root / 'skills')}: " + ", ".join(wrong[:5]), fix_all)
            else:
                r.line("PASS", "skills claude", f"{len(skills) - len(yours)} links in {show(root / 'skills')}")
            if yours:
                out(f"note {len(yours)} skills of your own in {show(h.pool)} are not linked into Claude Code; "
                    "Mifal leaves them alone")
    _elsewhere(r, h, data, shell)
    _readers(r, h, data, shell)
    _accounts(h, data, shell, guide_text, mifal_skills, out)

    try:
        path, validator = _validator(h)
    except (OSError, SyntaxError) as e:
        r.line("FAIL", "validator", f"cannot load the contract validator ({e})", fix_all)
    else:
        run = subprocess.run([sys.executable, "-B", "-I", str(path), "selfcheck"], capture_output=True, text=True,
                             stdin=subprocess.DEVNULL, timeout=120)
        if run.returncode == 0:
            r.line("PASS", "validator", "selfcheck passed")
        else:
            r.line("FAIL", "validator", "selfcheck failed: " + (run.stdout + run.stderr).strip().splitlines()[-1],
                   fix_all)
        errors = validator.workflow_map_errors(h.pool, lambda p: Path(p).read_text(encoding="utf-8"))
        if errors:
            r.line("FAIL", "ask-matt pin", errors[0],
                   "restore ~/.agents/skills/ask-matt/SKILL.md: " + fix_all)
        else:
            r.line("PASS", "ask-matt pin", "the workflow map matches the installed Ask Matt body")

    _herdr(r, h, data)
    _desktop(r, h)
    if shutil.which("agent-browser"):
        r.line("PASS", "agent-browser", "the agent-browser skill's CLI is on PATH")
    else:
        r.line("WARN", "agent-browser", "the agent-browser skill's CLI is not on PATH, and Mifal does not install it; "
               "look.py needs it, and so do browser checks without Claude in Chrome", "npm i -g agent-browser && agent-browser install")
    if shutil.which("ffmpeg"):
        r.line("PASS", "ffmpeg", "on PATH; tools/look.py films with it")
    else:
        r.line("WARN", "ffmpeg", "not on PATH, and Mifal does not install it; tools/look.py makes no film and no "
               "contact sheet without it",
               "brew install ffmpeg" if herdr.homebrew_is_usual() else "install ffmpeg with your package manager")

    if shell.get("FACTORY_HOME_OVERRIDE"):
        r.line("WARN", "droid", "FACTORY_HOME_OVERRIDE is set; Droid may not read the wiring in ~/.factory")
    for variable in ROOT_VARIABLES:
        value = shell.get(variable)
        if value and os.path.isabs(value) and not (os.path.realpath(value) + os.sep).startswith(str(h.real) + os.sep):
            out(f"WARN {variable} is {value}, outside your home folder")
            r.counts["WARN"] += 1

    out(f"doctor: {r.counts['PASS']} passed, {r.counts['WARN']} warning(s), {r.counts['FAIL']} failed")
    return 1 if r.counts["FAIL"] else 0


def _accounts(h, data, shell, guide_text, skills, out):
    """The default Home of an agent served elsewhere that is configured and not served, then the other accounts."""
    records = data.get("harnesses") or {}
    try:
        defaults = harness.roots(h.home, {})
    except harness.Refused:
        return
    for name, homes in records.items():
        default = defaults[name]
        if any(r["status"] == "wired" for r in homes) and configured(name, default) and \
                os.path.realpath(default) not in {os.path.realpath(r["root"]) for r in homes}:
            command = mf.installer_for(data, " --home " + shlex.quote(f"{name}={default}"))
            why = blocker(h, shell, name, default, guide_text, f"run `{command}`")
            fix = f"{why[0]}. {why[1]}" if why else f"to add it, run `{command}`"
            out(f"note default {harness.TITLES[name]} Home {h.show(default)} is not served; {fix}")
    source = data.get("source") or {}
    for line in further_homes(h, shell, records, guide_text, source.get("path"), source.get("url"), skills=skills):
        out(line)


def _unknown(r, check, root, show):
    r.line("WARN", check, f"{show(root)} cannot be read; Guide status unknown",
           f"restore read access to {show(root)}, then run mifal doctor again")


def _through(r, name, rules: Path, root: Path, guide_sha, guide_text, h, env, data, fix_all):
    """An agent served through its link: the file it leads to must still hold this Guide's block."""
    show, check = h.show, f"guide {name}"
    try:
        target = os.path.realpath(rules)
        holds = harness.text_block_in(target, guide_sha, imports=name == "claude")
        blocks = len(harness.BLOCK.findall(Path(target).read_text(encoding="utf-8", errors="replace"))) if holds else 0
        reads = harness.reads_now(name, h.home, env, root)
        rules.is_symlink()
    except OSError:
        _unknown(r, check, root, show)
        return
    # A file Mifal writes is named by the agent whose rules file it is.
    written = {os.path.realpath(e["path"]) for e in data["entries"] if e["kind"] == "block"}
    if blocks > 1 and target not in written:
        r.line("FAIL", check, f"{show(target)} holds {blocks} Mifal blocks",
               f"remove all but one of them from {show(target)}")
        return
    if holds and reads in (None, rules):
        r.line("PASS", check, f"served through its link to {show(target)}")
        return
    fix = fix_all
    # When the target is a file Mifal writes, a reinstall restores its block and the link is no cause.
    if rules.is_symlink() and name != "codex" and target not in written:
        way = blocker(h, env, name, root, guide_text, fix_all)
        fix = way[1] if way else fix_all
    elif reads not in (None, rules):
        fix = harness.plan(name, h.home, env, root, show, fix_all).way or fix_all
    if holds:
        problem = f"{harness.TITLES[name]} reads {show(reads)}, not {show(rules)}"
    elif rules.is_symlink():
        problem = f"{show(target)} no longer holds Mifal's block for {show(rules)}"
    else:
        problem = f"{show(rules)} holds no Mifal block"
    r.line("FAIL", check, problem, fix)


def _skill_filters(r, name, audit, guide_config=False):
    if audit is None:
        return
    check = f"skill filters {name}"
    r.out(f"note {check}: {audit.coverage}")
    for note in audit.notes:
        r.out(f"note {check}: {note}")
    for detail, fix in audit.warnings:
        r.line("WARN", check, detail, None if guide_config and audit.unreadable else fix)


def _elsewhere(r, h, data, shell):
    """Agents found on this machine that the install does not serve, and a Claude home that shares a served one's
    skills and is not served itself."""
    show = h.show
    try:
        for line in harness.unserved(h.home, data, shell, show, unrecorded_only=True):
            r.out(line)
        homes = {harness.roots(h.home, e)["claude"] for e in (shell, {})}
    except harness.Refused as e:
        r.line("WARN", "agents", f"cannot look for agents or Claude homes Mifal does not serve: {e}")
        return
    recs = [r for r in (data.get("harnesses") or {}).get("claude", []) if r["status"] == "wired"]
    if not recs:
        return
    served = {os.path.realpath(Path(r["root"])) for r in recs}
    shared = {os.path.realpath(Path(r["root"]) / "skills") for r in recs}
    for other in sorted(homes):
        real = os.path.realpath(other / "skills")
        if os.path.realpath(other) not in served and real in shared:
            r.out(f"note also seen by {show(other)}: it shares {show(real)}, but Mifal does not serve "
                  f"{show(other)}, so the Guide reaches it only if its own rules file brings it in")


def _reads(home: Path, rules: Path) -> set:
    """The realpaths a rules file brings in: its link target, or each whole `@PATH` line outside a code fence."""
    try:
        if rules.is_symlink():
            return {os.path.realpath(rules)}
        text = rules.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    found, fence = set(), None
    for line in text.splitlines():
        if fence:
            # A fence ends at a line of the same character, at least as long as the opener, and nothing else.
            if re.fullmatch(" {0,3}" + re.escape(fence[0]) + "{%d,}[ \\t]*" % len(fence), line):
                fence = None
        elif opens := re.match(r" {0,3}(`{3,}(?=[^`]*$)|~{3,})", line):
            fence = opens.group(1)
        elif line.strip().startswith("@"):
            path = line.strip()[1:]
            path = str(home) + path[1:] if path.startswith("~/") else path
            if os.path.isabs(path):
                found.add(os.path.realpath(path))
    return found


def _readers(r, h, data, shell):
    """One note per folder directly under HOME or the XDG config folder, served by no recorded Home, whose rules file
    reads a shared file a recorded Home reads. Only AGENTS.md and CLAUDE.md files are opened."""
    recorded = [rec for _, rec in mf.homes(data)]
    served = {os.path.realpath(rec["root"]) for rec in recorded}
    shared = set().union(*(_reads(h.home, Path(rec["rules"])) for rec in recorded))
    shared.discard(os.path.realpath(h.engine / "AGENTS.md"))
    if not shared:
        return
    bases = [h.home]
    try:
        bases.append(harness.config_home(h.home, shell))
    except harness.Refused:
        pass
    seen = set()
    for base in bases:
        try:
            folders = sorted(base.iterdir())
        except OSError:
            folders = []
        for folder in folders:
            reads = set()
            try:
                if not folder.is_dir() or os.path.realpath(folder) in served:
                    continue
                for name in ("AGENTS.md", "CLAUDE.md"):
                    rules = folder / name
                    if rules.is_symlink() or rules.is_file() and os.path.realpath(rules) not in shared:
                        reads |= _reads(h.home, rules) & shared
            except OSError:
                continue  # a folder nobody named never fails the doctor
            for path in sorted(reads):
                if (os.path.realpath(folder), path) in seen:
                    continue
                seen.add((os.path.realpath(folder), path))
                r.out(f"note {h.show(folder)} reads {h.show(path)}, not served by this install")


def _guide(r, name, rules: Path, root: Path, entry, guide_sha, h, env, data, fix_all):
    show, check = h.show, f"guide {name}"
    try:
        now = harness.reads_now(name, h.home, env, root)
        text = mf.read_rules(rules) if rules.is_file() else ""
    except UnicodeDecodeError:
        r.line("WARN", check, f"{show(rules)} is not UTF-8; Guide status unknown",
               f"save it as UTF-8, then run mifal doctor again")
        return
    except OSError:
        _unknown(r, check, root, show)
        return
    if now is not None and now != rules:
        w = harness.plan(name, h.home, env, root, show, fix_all)
        r.line("FAIL", check, f"{harness.TITLES[name]} reads {show(now)}, not {show(rules)}", w.way or fix_all)
        return
    found = harness.BLOCK.findall(text)
    overwrite = f"run `{mf.installer_for(data, ' --overwrite-edits')}`"
    relink = f"replace the link {show(rules)} with a regular file, then {overwrite}"
    if len(found) > 1:
        # The installer repairs only a block this install recorded, in a regular file of an agent it does not skip.
        w = harness.plan(name, h.home, env, root, show, fix_all)
        if w.skip:
            fix = w.way
        elif entry is None:
            fix = f"remove the Mifal blocks from {show(rules)}, then {fix_all}"
        elif rules.is_symlink():
            fix = relink
        else:
            fix = f"{overwrite}; it saves a copy of {show(rules)}, then leaves one block"
        r.line("FAIL", check, f"{show(rules)} holds {len(found)} Mifal blocks", fix)
        return
    if entry is None or [b for b in found if harness.digest(b) == entry["sha256"]] == []:
        fix = fix_all
        if rules.is_symlink():
            # The file that replaces the link holds no block, which a plain reinstall stops on.
            fix = relink
        r.line("FAIL", check, f"the Mifal block in {show(rules)} is missing or edited", f"restore it: {fix}")
        return
    if f"guide=sha256:{guide_sha}" not in found[0].splitlines()[0]:
        r.line("FAIL", check, f"the block in {show(rules)} carries another Guide than {show(h.engine / 'AGENTS.md')}",
               fix_all)
        return
    if name == "codex" and len(text.encode("utf-8")) > 0.9 * harness.CODEX_CAP:
        r.line("WARN", check, f"{show(rules)} is {len(text.encode('utf-8'))} bytes, near Codex's 32 KiB default cap")
        return
    r.line("PASS", check, f"block in {show(rules)}")


def _key(r, rec, entry, guide_sha, h, data, fix_all):
    """Option C: the owned block's bytes against the record, never a claim that a session loaded it, and the
    Home's hooks.json and config.toml [hooks] read again as data. No config value or hook command is printed."""
    show, check = h.show, "guide codex"
    root, config = Path(rec["root"]), Path(rec["config"])
    try:
        status, reason, _, source = cc.hooks(root, cc.spellings(h), show)
    except RecursionError:
        r.line("WARN", check, f"{show(config)} has TOML nesting too deep to parse; Guide delivery unknown",
               f"repair the TOML in {show(config)}, then run mifal doctor again")
        return
    mend = None
    if status == "unknown":
        try:
            state(source)
        except OSError:
            mend = f"restore read access to {show(source)} so Mifal can classify it"
        else:
            mend = (f"make {show(source)} a regular file in the JSON shape Codex reads"
                    if source.name == "hooks.json"
                    else f"fix the [hooks] table in {show(source)} to the shape Codex reads")
    if rec["status"] in ("pending", "unknown"):
        if status == "unknown":
            r.line("FAIL", check, f"{show(root)} is unknown: {reason}", f"{mend}, then run mifal update")
        elif status == "pending":
            r.line("WARN", check, f"{show(root)} is pending: {reason}",
                   "Mifal never edits your hook; once its SessionStart hooks are gone, run mifal update")
        else:
            r.line("WARN", check, f"{show(root)} is {rec['status']}, and nothing in its hooks stops the key now",
                   "run mifal update to add it")
        return
    try:
        read = harness.read_settings(config, harness.CODEX_SETTINGS, show)
        if read.missing:
            r.line("FAIL", check, f"{show(config)} is missing", f"restore it: {fix_all}")
            return
        if read.invalid_utf8:
            raise cc.Invalid("invalid UTF-8")
        if read.failure:
            r.line("FAIL", check, f"cannot read {show(config)}; Guide is not delivered", read.failure[1])
            return
        text = read.text
        cc.parse(text)
    except RecursionError:
        r.line("WARN", check, f"{show(config)} has TOML nesting too deep to parse; Guide delivery unknown",
               f"repair the TOML in {show(config)}, then run mifal doctor again")
        return
    except cc.NoParser as e:
        r.line("FAIL", check, f"{show(config)} {e}", f"restore Mifal's files: {fix_all}")
        return
    except cc.Invalid:
        r.line("FAIL", check, f"{show(config)} is not UTF-8 TOML any more",
               f"fix it so Codex can read it, then {fix_all}")
        return
    found = cc.split(text, entry["sha256"]) if text is not None and entry else None
    if found is None:
        fix = fix_all
        if text is not None and cc.MARKER.search(text):
            fix = f"remove the lines from # mifal:begin to # mifal:end in {show(config)}, then {fix_all}"
        r.line("FAIL", check, f"the Mifal {cc.KEY} key in {show(config)} is missing or edited", f"restore it: {fix}")
        return
    if f"guide=sha256:{guide_sha}" not in found[0].splitlines()[0]:
        r.line("FAIL", check, f"the key in {show(config)} carries another Guide than {show(h.engine / 'AGENTS.md')}",
               fix_all)
        return
    if status == "unknown":
        r.line("FAIL", check, f"{reason}, beside Mifal's {cc.KEY} key in {show(config)}",
               mend)
    elif status == "pending":
        r.line("WARN", check, f"{show(source)} has a SessionStart hook beside Mifal's {cc.KEY} key in "
               f"{show(config)}", "remove the hook, or run mifal uninstall to remove the key; the next install or "
               "update holds until one of them goes")
    else:
        r.line("PASS", check, f"Mifal's {cc.KEY} key in {show(config)}, as installed")


def _herdr(r, h, data):
    show = h.show
    command = mf.installer_for(data)
    req = herdr.check()
    if req.status == "missing":
        r.line("FAIL", "herdr", "not found on PATH",
               f"run `{command}`, or install it with `brew install herdr`" if herdr.homebrew_is_usual() else
               f"run `{mf.installer_for(data, ' --herdr-script')}`, or install it from https://herdr.dev")
        return
    found = herdr.owner("herdr", herdr.copies("herdr"), show)
    if found:
        r.line(found[0], "herdr owner", *found[1:])
    if req.status == "old":
        r.line("FAIL", "herdr", f"{'.'.join(map(str, req.version))} is older than "
               f"{'.'.join(map(str, herdr.MINIMUM))}", herdr.upgrade_command(req.path))
        return
    if req.status != "ok":
        r.line("FAIL", "herdr", f"{show(req.path)} does not report a Herdr version",
               f"move it aside or fix it, then run `{command}`")
        return
    version = ".".join(map(str, req.version))
    try:
        status = subprocess.run([req.path, "status", "--json"], capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=10)
        reply = json.loads(status.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        reply = None
    server = reply.get("server") if isinstance(reply, dict) else None
    server = server if isinstance(server, dict) else {}
    if server.get("running"):
        r.line("PASS", "herdr", f"{version}, server {server.get('version')}")
    else:
        r.line("PASS", "herdr", f"{version}, server not running")
        r.line("WARN", "herdr server", "not running; start Herdr with `herdr` when you want a team")
    _protocol(r, req.path, h.engine / "tools" / "herdr_adapter" / "api-schema.json")


def _desktop(r, h):
    """Herdr Desktop runs its terminals in herdr-core (`hc`), a separate server from the herdr TUI. Only versions
    are read: on Unix `hc server status` may start the core, and the doctor starts nothing."""
    cores = herdr.copies("hc")
    app = shutil.which("herdr-app")
    if not cores and not app:
        r.out("note herdr desktop: not installed; the team lead uses the herdr TUI. Herdr Desktop (herdr.dev) runs "
              "agents in herdr-core, which the team lead's Herdr reference covers through `hc`")
        return
    def dotted(version):
        return ".".join(map(str, version)) if version else "no version"

    app_text = dotted(herdr.version(app)) if app else "not found"
    if cores:
        r.line("PASS", "herdr desktop", f"herdr-core {dotted(cores[0].version)} (hc), app {app_text}")
    else:
        r.line("WARN", "herdr desktop", f"app {app_text}, but herdr-core (`hc`) is not on PATH, and Desktop runs "
               "its terminals in it", "reopen Herdr Desktop, which installs herdr-core, or install it from herdr.dev")
    found = herdr.owner("hc", cores, h.show)
    if found:
        r.line(found[0], "hc owner", *found[1:])


def _protocol(r, path, adapter_schema: Path):
    """Herdr's bundled socket schema against the one the team lead's adapter was built for."""
    check = "herdr protocol"
    try:
        theirs = json.loads(subprocess.run([path, "api", "schema", "--json"], capture_output=True, text=True,
                                           stdin=subprocess.DEVNULL, timeout=10).stdout)
        ours = json.loads(adapter_schema.read_text(encoding="utf-8"))
        if not isinstance(theirs, dict) or not isinstance(ours, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        r.line("WARN", check, "could not compare `herdr api schema --json` with the adapter's schema; "
               "the team lead may not work with this Herdr")
        return
    if theirs.get("protocol") != ours.get("protocol"):
        r.line("WARN", check, f"Herdr speaks protocol {theirs.get('protocol')}, the team lead's experimental "
               f"adapter speaks protocol {ours.get('protocol')} and refuses this Herdr; the team lead's raw "
               "`herdr` commands still work, and `mifal update` brings an adapter built for it once released")
    elif theirs != ours:
        r.line("WARN", check, f"{ours.get('protocol')}, but its schema differs from the one the adapter was "
               "built for; run `mifal update`, and report a team-mode failure if you see one")
    else:
        r.line("PASS", check, f"{ours.get('protocol')}, the schema the team lead's adapter speaks")
