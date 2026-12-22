# Stewardship registries (spec 0001, ticket 02)

The lead's stewardship picture of what the fleet can do. Three registries, one
stdlib-only tool (`steward.py`), all plain files.

## Sources of truth — reconciled, never duplicated

The generator **reads** the agency's existing configuration and reconciles
against it; it never forks it into a second hand-maintained registry:

| Source | What it contributes |
|---|---|
| `~/.agents/skills/*/SKILL.md` | What actually exists on disk (name, description) |
| `~/.agents/.skill-lock.json` (v3) | Origin, owner repo, install/update timestamps for lock-managed skills, when a lock exists |
| `stewardship/skill-scopes.json` (optional) | Mirror scopes and skill dependencies |
| `stewardship/invocation-policy.json` | Local default-auto intent (legacy allowlists remain supported) |
| Skill frontmatter and `agents/openai.yaml` | Declared per-engine invocation flags and body paths |
| `~/.agents/skills/SKILLS.md` (optional) | A catalog's curated decision + purpose text per pool skill |

## Layout

The installed skill is read-only: what a run writes goes to the project's team
folder, named with `--record`, under its `stewardship/`. Without `--record` a
writing command prints the result and writes nothing.

In the skill:

- `steward.py` — the tool (Python stdlib only)
- `overlays/skill-overlays.json` — shipped maturity/owner/notes per skill
- `briefs/TEMPLATE.md` — the shape of a capability brief
- `generated/` — the inventory as shipped

In the team folder's `stewardship/`, read on top of the skill's:

- `briefs/` — **capability briefs**: what a member said in its return, installed
  by the lead
- `tool-ledger.json` — per-member MCPs/connectors with record + verify dates
- `generated/skill-inventory.json`, `generated/INVENTORY.md` — build output,
  committed with the project so changes are reviewable history

## Commands

Run from the project folder; `.team` is its team folder. Write `.team/kai-brief.md`
from `briefs/TEMPLATE.md` first.

```sh
steward=~/.agents/skills/team-lead/stewardship/steward.py
python3 "$steward" brief add .team/kai-brief.md --record .team    # install a member self-report
python3 "$steward" briefs --record .team                          # list briefs
python3 "$steward" ledger add kai chrome-devtools --kind mcp --record .team
python3 "$steward" ledger verify kai chrome-devtools --record .team  # refresh verification date
python3 "$steward" ledger show --record .team                     # ledger with staleness flags
python3 "$steward" build --record .team                           # reconcile + write generated/
python3 "$steward" check --working-tree --record .team            # preparation gate
git add .team/stewardship && git commit -qm "Stewardship inventory"
python3 "$steward" check --record .team                           # drift gate: HEAD blob == real tree
python3 "$steward" who database indexing --record .team           # candidates, claims, tools
```

## Merge rules (sources stay distinguishable)

- Skill facts (origin, scopes, policy, catalog decision) come from the agency
  tree on every build. Overlay fields (`owner`, `maturity`, `notes`) win where
  set, and the applied overlay is echoed under each entry's `curated` key.
- Member briefs never touch curated fields: their claims surface under
  `selfReportedClaims` (split into `matched` vs `notInInventory`) and in
  `who` output annotated `[source: member brief]`.
- The tool ledger is lead-maintained; entries carry `recordedAt` +
  `lastVerifiedAt`, and `ledger show` marks anything older than
  `--stale-days` (default 30) as STALE.

## Stewardship workflow

1. Curate: install briefs with `brief add`; record tools with `ledger add`.
2. `steward.py build`, review the diff, commit when authorized — stewardship
   edits are commits, not silent edits.
3. `steward.py check` before relying on the inventory: it compares a fresh
   reconcile against the **committed blob at HEAD** of the team folder's
   repository, so a rebuilt-but-never-committed inventory fails the gate.
   `check --working-tree` verifies the working copy; passing it does not
   establish committed freshness.
4. At entry and when scope or technology changes, inspect the complete inventory's descriptions, scopes and declared eligibility. Before briefing a task, use `who <need>` for candidate discovery (case-insensitive), then read the selected bodies. A keyword match is not demonstrated worker fit. Use `ledger show` when the task needs recorded tools.

`automaticPolicy` is local policy intent. `declaredInvocation` reports the
Claude and Codex source flags separately; absent flags use their default
eligibility. `resolvedBody` names the actual source file. `runtimeDiscovery`
stays `unverified`: this generator cannot prove a particular session sees,
loads or follows a skill. Keep methodology ownership and mirror scopes in
the selection decision. Automatic eligibility does not authorize external
actions or make every skill relevant to every task.

The vendored `stewardship/invocation_policy.py` supplies the parsing and
normalization rules for that policy file.
