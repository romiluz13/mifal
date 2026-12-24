"""What a `Flow: 1` record owes on top of today's gates. validate_contracts.py loads this for such records only."""
from __future__ import annotations

from pathlib import Path

import flow_kinds
import flow_record as records


def context(vc, path):
    path = Path(path).resolve()
    return records.Context(vc, vc.FLOW_PROGRAM, str(path), getattr(vc, "FLOW_CWD", None) or path.parent)


def errors(vc, path, text):
    """Every ticked step carries evidence flow checked, and that evidence still holds."""
    ctx = context(vc, path)
    record = records.Record(ctx, path, records.expanded(text, path))
    rules = records.Rules()
    try:
        kinds = flow_kinds.load()
        evidence = record.evidence()
        rows = {r.step: r for r in record.steps()}
        if "report" in evidence:
            rows["report"] = vc.Step("report", (), "report", "accept", "continue", (), "")
        cut = record.cuts()
        fix = f"close the step with evidence, as shown by: {ctx.command()}"
        for done, label in record.checklist():
            step = next((s for s in rows if vc.step_matches(vc.step_key(s), vc.step_key(label))), None)
            if done:
                rules.check("tick-unproven", step is not None and (step in evidence or vc.step_key(step) in cut),
                            f"'{label}' is ticked but flow holds no evidence for it",
                            f"untick it, then {fix}")
        making = record.work_step()
        rules.check("cut-unseen", not making or not record.is_cut(making) or record.logged("work"),
                    f"the Cut line of {making} was written by hand, so flow never looked at what is there instead",
                    f"take that line out, then {ctx.command(f'cut {making} --quote ' + chr(34) + 'WORDS' + chr(34) + ' --source WHERE')}")
        seen = {}
        for step, digest in [(e["step"], d) for e in record.logged("evidence") for d in e.get("runs", [])]:
                rules.check("run-reused", seen.get(digest, step) == step, f"one run record serves both {seen.get(digest)} and {step}",
                            f"run the command again for {step}: {ctx.command()}")
                seen[digest] = step
        for step, entry in evidence.items():
            kind = kinds.get(entry.get("kind"))
            row = rows.get(step)
            if step == "scope" and entry.get("kind") == "start":
                continue
            if not rules.check("log-forged", kind is not None and row is not None and row.evidence == kind.NAME,
                               f"the log holds '{entry.get('kind')}' evidence for step '{step}'", fix):
                continue
            for target, digest in entry.get("files", []):
                try:
                    same = records.sha256_file(target) == digest
                except OSError:
                    same = False
                rules.check("file-changed", same, f"{step} evidence changed or is gone ({records.tilde(target)})",
                            f"restore the file as it was accepted, then {ctx.command()}")
            kind.verify(ctx, record, entry, rules)
    except records.Refused as refused:
        return refused.lines
    except (LookupError, TypeError, ValueError, AttributeError) as error:
        return [f"refused: the flow log is not as flow wrote it ({error}) | fix: restore {records.tilde(path)}"]
    return rules.lines


def grilling_errors(vc, path, value):
    """The two Grilling forms only a flow record may use; None when `value` is neither."""
    import flow_kinds.grilling as grilling
    return grilling.line_errors(context(vc, path), path, records.expanded(value, path))
