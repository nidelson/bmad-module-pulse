---
name: bmad-pulse-track-backfill
description: 'Retroactively record HI/HF and PULSE metrics for an unmeasured story'
standalone: true
main_config: '{project-root}/_bmad/config.yaml'
config_section: 'pulse'
---

# Workflow Track Backfill

**Goal:** Reconstruct a complete ledger entry — start, end, and the
same leverage/process math `track-done` produces — for a story whose
`track-start`/`track-done` were never invoked, marking it `retroactive: true`
for traceability.

**Your Role:** You are Max, recovering lost measurements with rigor and
honest provenance. You never disguise reconstructed data as real-time data.

You will continue to operate with your given name, identity, and communication_style, merged with the details of this role description.

## Conventions

- Bare paths (e.g. `customize.toml`) resolve from the skill root.
- `{skill-root}` resolves to this skill's installed directory (where `customize.toml` lives).
- `{project-root}`-prefixed paths resolve from the project working directory.
- `{skill-name}` resolves to the skill directory's basename.

## On Activation

### Step 1: Resolve the Workflow Block

Run: `python3 {project-root}/_bmad/scripts/resolve_customization.py --skill {skill-root} --key workflow`

**If the script fails**, resolve the `workflow` block yourself by reading these three files in base → team → user order and applying the same structural merge rules as the resolver:

1. `{skill-root}/customize.toml` — defaults
2. `{project-root}/_bmad/custom/{skill-name}.toml` — team overrides
3. `{project-root}/_bmad/custom/{skill-name}.user.toml` — personal overrides

Any missing file is skipped. Scalars override, tables deep-merge, arrays of tables keyed by `code` or `id` replace matching entries and append new entries, and all other arrays append.

### Step 2: Execute Prepend Steps

Execute each entry in `{workflow.activation_steps_prepend}` in order before proceeding.

### Step 3: Load Persistent Facts

Treat every entry in `{workflow.persistent_facts}` as foundational context you carry for the rest of the workflow run. Entries prefixed `file:` are paths or globs under `{project-root}` — load the referenced contents as facts. All other entries are facts verbatim.

### Step 4: Load Config and Execute Append Steps

Load the PULSE configuration as described in INITIALIZATION below, then execute each entry in `{workflow.activation_steps_append}` in order. Activation is complete; begin the workflow EXECUTION section.

---

## INITIALIZATION

### Configuration Loading

Resolve the PULSE configuration **toml-first** (issue #73):

1. Run `python3 {project-root}/_bmad/scripts/resolve_config.py --project-root {project-root} --key modules.pulse --key core` and read `pulse_*` from the `modules.pulse` table and core keys (`output_folder`, `user_name`, `communication_language`) from `core`.
2. **Per-key fallback** — for any key absent from the resolved toml, read it from the legacy `pulse:` section (module keys) or root (core keys) of `{main_config}`; the yaml is the lowest-priority layer, never authoritative over the toml.
3. **Default last** — if neither has the key, use the `module.yaml` default.

If `resolve_config.py` is unavailable (pre-#2285 install), read `{main_config}` directly as before.

The keys this workflow uses:

- `output_folder`, `user_name`, `communication_language`
- `pulse_data_folder`, `pulse_dashboard_folder`
- `pulse_sprint_status_filename`
- `pulse_estimation_method` — `hours` / `story_points` / `tshirt` / `bcp`
- `pulse_story_point_hours_factor` (story points → hours conversion factor)
- `pulse_field_estimated_hours`, `pulse_field_dev_count`, `pulse_field_category`
- `pulse_dev_categories` — list of valid configured categories
- `pulse_leverage_threshold_exceptional`, `pulse_leverage_threshold_solid`, `pulse_leverage_warning_threshold`
- `pulse_verbosity`, `pulse_coaching_mode`
- `date` as current system-generated datetime (ISO 8601)

> **Renamed in v0.9.** `pulse_verbosity` and `pulse_coaching_mode` were
> `pulse_levi_verbosity` and `pulse_levi_coaching_mode`. Read the new key
> first and **fall back to the legacy name** when it is absent: an upgrading
> project still has the old key in its config, and a rename without a
> fallback reverts it to the default silently — the setting is still in the
> file, just no longer read, so nothing looks broken.

> **Note on `pulse_estimation_method`:** estimate conversion is identical to
> `track-done` (see Step 4). For `story_points` the estimate field holds
> points; for `bcp` this skill stays **passive** toward BCP data — it does NOT
> compute hours from BCP. `bcp` only signals that `estimated_hours`
> was already derived by the sibling `bmad-bcp-score` skill;
> this skill reads `estimated_hours` exactly as for `hours` and additionally
> snapshots the read-only `bcp.*` block for audit. It never writes the
> story frontmatter and never touches the BCP baseline file.

### Ledger access

Metrics live in the measurement ledger, not in the sprint-status file. Never read or write a `pulse_metrics:` section by hand.

The commands below use `uv run` because the script needs PyYAML, which its header declares. If `uv` is not available, run the same command with `python3` instead of `uv run`.

- **Read:** `uv run {skill-root}/../bmad-pulse-dashboard/scripts/pulse_sync.py get --project-root {project-root} --story {story_id}` prints the story's entry as JSON (`null` when there is none). Without `--story` it prints every entry, keyed by story. "The story's entry" below is what `get --story` prints, and `pulse_metrics[story].x` names its field `x`.
- **Write:** `uv run {skill-root}/../bmad-pulse-dashboard/scripts/pulse_sync.py set --project-root {project-root} --story {story_id} --fields '<JSON object>'` (add `--accept`: a backfilled story is finished). The fields merge over what the story already records; a `null` value removes a field. Add `--replace` only when the user confirmed overwriting a previous run: it discards the stored metrics, reopens the story and drops its accepted time, keeping the story's identity and sessions. Add `--spec-folder {spec_folder}` when the story comes from a spec folder. The script prints the resulting entry.
- **Quoting:** put the JSON in single quotes, as in `--fields '{"review_cycles": 1}'`. For text that contains an apostrophe, write it as `\u0027` inside the JSON.
- If the script prints `skipped: loop session`, stop without writing anything: the sync records this story. Also stop the workflow's later steps for this story (the confirmation card, the dashboard refresh and `on_complete`).


---

## EXECUTION

### Step 1: Parse Arguments

Expected invocation:

```text
/bmad-pulse-track-backfill [story_id] --hi "2026-05-18 14:00" --hf "2026-05-18 15:00"
```

1. `story_id` — first positional argument (e.g. `1.2`).
2. `--hi` (HI, hora início) — implementation start, parsed as a local datetime.
3. `--hf` (HF, hora fim) — implementation end.
4. Optional `--review-cycles N` — defaults to `1` (first-pass) if omitted; prompt only if not supplied and `pulse_verbosity` is not `concise`.
5. Optional `--effective-hours H` — overrides the wall-clock derivation when the user already knows the effective AI working time (mirrors `track-done`'s `effective_hours`).
6. Optional `--note "..."` — free text appended to `retroactive_note`.

Any of `story_id`, `--hi`, `--hf` missing → prompt the user for the missing value(s). Do not invent timestamps.

### Step 2: Validate Inputs

1. Parse `--hi` and `--hf` to ISO 8601 (`YYYY-MM-DDTHH:MM:SS`). Accept `YYYY-MM-DD HH:MM` and ISO forms; reject anything unparseable with a one-line error and exit.
2. Require `HF > HI`. If `HF <= HI`, error (`⚠ HF must be after HI`) and exit — never write a non-positive duration.
3. Run `get --story {story_id}`. If an entry already exists for `story_id`:
   - If it has both `start_ts` and `end_ts` and **no** `retroactive: true`, warn: this looks like real-time tracked data — backfilling would overwrite genuine measurements. Ask for explicit confirmation before proceeding.
   - Otherwise ask whether to overwrite the existing (likely earlier backfill) entry.
   - When the user confirms overwriting, pass `--replace` to the `set` call in Step 5.

### Step 3: Extract Story Data (read-only)

1. Locate the story file in the configured implementation-artifacts folder.
2. Extract, identically to `track-start`:
   - the field configured in `pulse_field_estimated_hours` (hours or points per `pulse_estimation_method`)
   - the field configured in `pulse_field_dev_count`
   - `task_count` (number of tasks/subtasks)
   - the field configured in `pulse_field_category` (infer from name; if ambiguous, ask using `pulse_dev_categories`)
   - the `bcp:` frontmatter block **only if present** (written exclusively by `bmad-bcp-score`):
     - Read `bcp.schema_version`. If it is anything other than `"1.0"`, emit `⚠ Unknown bcp.schema_version <v> — ignoring bcp.* for this story` and treat the block as absent.
     - Otherwise capture `bcp.total`, `bcp.rule_version`, `bcp.scored_by`. This skill does not interpret `bcp.breakdown` or `bcp.history`.
   - This extraction is **read-only** — this skill never writes back to the story frontmatter.
3. If the story file or the estimate field cannot be found, ask the user to supply `estimated_hours` (and `category`) directly rather than aborting — the backfill's purpose is to recover otherwise-lost data.

### Step 4: Calculate Metrics

Estimate conversion is identical to `track-done`:

- `story_points` → `estimated_hours = points * pulse_story_point_hours_factor`
- `tshirt` → S=2h, M=4h, L=8h, XL=16h
- `hours` → value used directly
- `bcp` → value used directly (already derived by `bmad-bcp-score`; this skill does NOT compute hours from BCP — it consumes the field as-is, identical to the `hours` branch)

Leverage:

```text
elapsed_minutes = (HF - HI) in minutes
actual_hours    = effective_hours ?? max(0.01, elapsed_minutes / 60)
leverage_ratio  = estimated_hours / actual_hours
estimate_error_pct = round(abs(actual_hours - estimated_hours) / max(0.01, estimated_hours) * 100, 1)  # |drift_pct| for BCP stories
first_pass      = review_cycles == 1
```

There is no halt subtraction in backfill — halts are real-time-only signal that
cannot be reconstructed honestly after the fact. If the user supplied
`--effective-hours`, it wins (they already corrected for non-dev time);
otherwise `actual_hours` is the raw `HF − HI` wall-clock, floored at 0.01h to
avoid divide-by-zero.

**BCP productivity (only when a BCP total is available):** resolve `bcp_total`
from the `bcp.*` block captured in Step 3. If absent, skip this block entirely.
When `bcp_total` is a positive number:

```text
h_per_bcp_actual    = round(actual_hours    / bcp_total, 2)
h_per_bcp_estimated = round(estimated_hours / bcp_total, 2)
drift_pct           = round((h_per_bcp_actual - h_per_bcp_estimated)
                            / h_per_bcp_estimated * 100, 1)   # 0.0 if estimated == 0
```

This skill does **not** edit any BCP baseline file. When the story goes from open
to accepted, the `set --accept` call adds the story's sample to the BCP baseline.
If it prints a `warning: baseline` line, show it to the user: the story is
recorded all the same.

**Stable leverage vs frozen reference (issue #65 — only when available):**
read `estimated_hours_reference` from the story frontmatter (read-only — the
frozen leverage anchor written by `bmad-bcp-score`). When it is a positive
number, record `leverage_vs_reference = round(estimated_hours_reference /
actual_hours, 1)`. This denominator is **frozen** (governed configuration, never
recalibrated), so unlike `leverage_ratio` (vs PLAN, which collapses to ~1.0x as
the basis calibrates) it **does not collapse** — an honest ROI multiplier vs a
fixed external benchmark, not vs human and not a target. Absent → omit the
field, behave exactly as today. PULSE only reads and divides; it never computes
the reference, reads the baseline, or writes the story frontmatter.

### Step 5: Write the Retroactive Entry

Create or overwrite the entry for `story_id` with one `set --accept` call
(`--accept` takes the accepted time from the `end_ts` field below, so the story is accepted at HF).
**Shape note:** `get` prints the entries as a **mapping keyed by story id**
(same shape `track-start`/`track-done` write and the dashboard reads), not a
list. Use these canonical field names so the entry is readable by every other
PULSE skill:

```bash
uv run {skill-root}/../bmad-pulse-dashboard/scripts/pulse_sync.py set --project-root {project-root} --story "1.2" --accept --fields '{
  "start_ts": "2026-05-18T14:00:00",
  "end_ts": "2026-05-18T15:00:00",
  "estimated_hours": 103,
  "dev_count": 1,
  "task_count": 4,
  "category": "backend",
  "actual_hours": 1.0,
  "review_cycles": 1,
  "leverage_ratio": 103.0,
  "estimate_error_pct": 99.0,
  "first_pass": true,
  "retroactive": true,
  "retroactive_note": "Data inserted manually via track-backfill — TS/TD not invoked in the original cycle"
}'
```

Rules:

1. `retroactive: true` is **mandatory and non-negotiable** on every entry this
   skill writes. Never omit it, never set it to `false`. It is the provenance
   marker that lets the dashboard and any consumer distinguish reconstructed
   data from real-time measurement.
2. `retroactive_note` always records that TS/TD were not invoked in the
   original cycle. Append the user's `--note` text when provided.
3. Show the `actual_hours` derivation (HI/HF, or `effective_hours override` when
   `--effective-hours` was supplied) in the card, since JSON has no comments, so
   the math stays traceable.
4. Always write `estimate_error_pct` (the per-story **predictability** signal —
   accuracy of plan vs reality, **lower is better**). It is the field that reads
   as previsibilidade per-story; `leverage_ratio` is a 1.0-centered ratio that
   mis-signals it. The dashboard medians this across stories.
5. **BCP snapshot (only when a valid `bcp:` block was captured):** add
   `estimation_basis: <method>`, `bcp_at_start:` (`total`, `rule_version`,
   `scored_by`), and `bcp_recorded:` (`total`, `h_per_bcp_actual`,
   `h_per_bcp_estimated`, `drift_pct`). When no valid `bcp:` block is present,
   omit all BCP fields entirely.
6. **Frozen-reference leverage (only when `estimated_hours_reference` is present
   in the story frontmatter):** add `leverage_vs_reference` (issue #65). Omit it
   entirely when the field is absent — never fabricate it.
7. Do not write `process_health` — flow/halt/skill checks require real-time
   observation `track-done` performs live. Backfill deliberately leaves
   `process_health` absent; readers already treat it as optional.

### Step 6: Confirm

Display (respect `pulse_verbosity`):

```text
📐 Max: Backfill recorded — RETROACTIVE entry for story {story_id}
   ⚠ Reconstructed data — TS/TD were not run in the original cycle.

   HI: {start_ts}  →  HF: {end_ts}
   Human estimate: {estimated_hours}h ({dev_count} devs)
   Actual AI time: {actual_hours}h ({elapsed_minutes}min wall-clock)
   AI Leverage: {leverage_ratio}x (vs PLAN, not vs human)
   {if leverage_vs_reference}AI Leverage: {leverage_vs_reference}x (vs REFERENCE, frozen — stable ROI, does not collapse){end}
   Estimate accuracy: {estimate_error_pct}% off plan
   {if bcp_recorded}BCP: {bcp_recorded.total} pts | {bcp_recorded.h_per_bcp_actual}h/BCP actual vs {bcp_recorded.h_per_bcp_estimated}h/BCP est ({bcp_recorded.drift_pct:+}% drift){end}
   Quality: {first_pass ? "✅ first-pass" : "🔄 " + review_cycles + " cycles"}
   Category: {category}
   {pulse_estimation_method == "bcp" ? (estimate_error_pct <= 15 ? (first_pass ? "🎯 On-plan! (estimate within 15%, first-pass)" : "🎯 On-plan (estimate within 15%)") : estimate_error_pct >= 50 ? "⚠ Off-plan — review the estimate basis, not the speed." : "📊 Data recorded.") : (first_pass ? "✅ First-pass" : "📊 Data recorded.")}
   <!-- #97: same branch as track-done, with one deliberate difference — the non-bcp celebration here checks first_pass ONLY, never a HALT count. This skill does not reconstruct halts (see BEHAVIOR RESTRICTIONS), so "no HALTs" would be a claim about data it refused to invent. A retroactive entry celebrates the one observed signal it actually has. -->

   💡 {if pulse_coaching_mode == yes}Run /bmad-pulse-track-start and /bmad-pulse-track-done on future stories to capture process health and halts, which backfill cannot reconstruct.{end}
```

### Step 7: Offer Dashboard Refresh

Ask the user (default yes unless `pulse_verbosity` is `concise`, in which
case proceed without prompting): "Regenerate the PULSE dashboard now to include
this story?" If yes, invoke the `bmad-pulse-dashboard` skill. Consumers who
want this unconditional can set it in `{workflow.on_complete}` instead.

---

## BEHAVIOR RESTRICTIONS

- DO NOT write metrics by hand: only through `pulse_sync.py set`
- DO NOT write to the story file frontmatter or to any BCP baseline file (`bcp-baseline.yaml`) — `bcp.*` is read-only input owned by `bmad-bcp-score`; the script behind `set --accept` updates the baseline
- Every entry this skill writes MUST carry `retroactive: true` — backfilled data is never presented as real-time data
- Never reconstruct `process_health` or halts — those require live observation; leave them absent
- If a real-time-tracked entry (has `start_ts`+`end_ts`, no `retroactive` flag) already exists for the story, require explicit confirmation before overwriting
- Communicate in the language configured in `communication_language`

---

## On Completion

After Step 6 (Confirm) has displayed the recorded entry and the optional
dashboard refresh in Step 7 has run, execute the `{workflow.on_complete}`
scalar if non-empty. Override wins; an empty value means no custom
post-completion behavior.
