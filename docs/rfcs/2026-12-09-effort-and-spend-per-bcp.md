# RFC — Effort and AI spend per BCP

> **Status:** Accepted (2026-12-09) — not implemented yet
> **Author:** Nidelson Gimenez (with Claude Opus 5.5)
> **Date opened:** 2026-12-09
> **Supersedes:** [token telemetry](2026-05-23-pulse-token-telemetry.md), [storage-agnostic metrics](2026-09-11-storage-agnostic-metrics.md)
> **Related:** [#120](https://github.com/nidelson/bmad-module-pulse/issues/120), [#121](https://github.com/nidelson/bmad-module-pulse/issues/121), [#129](https://github.com/nidelson/bmad-module-pulse/issues/129)

## 1. Purpose

> **PULSE measures how much effort and how much AI spend each BCP takes, from idea to delivery, to show the return on AI and to let a team commit to dates with confidence.**

PULSE does four things:

1. **Scores** every story when it is born, with the 13-dimension BCP ruler.
2. **Measures** hours, tokens and model.
3. **Recalibrates** the team's rates as stories are delivered.
4. **Answers** what AI returned, and how much the next project should take.

BCP is the size of a story and does not depend on the team. Hours per BCP (h/BCP)
is the team's rate. Tokens are an input, never a target.

## 2. What the evidence says

Measured on two private projects that run BMAD with `bmad-loop`.

| Finding | Evidence | Consequence |
| --- | --- | --- |
| Recalibration has not improved prediction yet | 38 scored and measured stories: median error 36% in the first half, 35% in the second | Predictability must be tested, not assumed (§7) |
| A batch is under-forecast while the rate drifts | Forecasting 10 stories from the previous 10 under-forecast in 18 of 19 windows. The windows overlap, so they are not independent | Use a moving window, and show the error of past forecasts |
| The closing hook loses measurements | #129: it writes into a worktree that is deleted within the same second | Do not depend on when the hook fires (§4) |
| Session times are reliable | Summing loop sessions matched six hand-closed stories to within 0.02h | Collect hours from the loop |
| Loop token counts are inflated | In 32 sessions on 0.13.2, the loop's count equalled the sum of every transcript line. Counting each API message once gives 1.8x to 2.6x less, depending on token type | Count from transcripts (§5) |
| The evidence expires | 50 of 82 sessions had no transcript left, consistent with a 30-day cleanup | Collect early, keep what was collected |
| The model is not recorded | Empty in 82 of 82 `session-start` events | Read it from the transcript |
| Scores break the ruler | 17 of 113 stories use a size that does not exist or skip a mandatory element, and the script accepts them | Compute and validate in code (§6) |

The loop's token defect is [bmad-loop#836](https://github.com/bmad-code-org/bmad-loop/issues/836):
fixed on `main`, not in a release as of this date.

## 3. Scope

**In:** a PULSE-owned ledger, 13-dimension scoring, team rates, API-priced spend,
BMAD v7 support alongside v6, and upstream measurement as the last delivery.

**Out:**

- Business value beyond hours saved (conversion, revenue). It is not PULSE's data.
- Ranking people by consumption. The ledger stores no author.
- Licence and subscription allocation. Spend is always the API price.
- Per-category rates. They can return when one category has enough stories.

`pulse_estimation_method = "hours"` keeps working as it does today. Everything
that needs a BCP applies only to `"bcp"`.

## 4. The ledger

PULSE stops writing to `sprint-status.yaml` and owns its storage:

```text
{output_folder}/pulse/
  stories/<spec>--<id>.yaml   one file per story: score, sessions, totals
  unassigned.yaml             spend that belongs to no story
  rates.yaml                  derived: current rates and their history
```

```yaml
# stories/<spec>--<id>.yaml
identity: { id: "2", spec_folder: plans/spec-checkout, key: "4.2", source: bmad-loop }
score:                      # delivery 3
  rule_version: "2.0"
  birth: { total: 14, at: "2026-12-10T10:00:00-03:00" }
  final: { total: 16, at: "2026-12-11T09:00:00-03:00" }
status: accepted            # open | accepted
accepted_at: "2026-12-11T10:02:00-03:00"
metrics:                    # same field names as today's pulse_metrics entry
  category: backend
  estimated_hours: 2.0
sessions:
  - run: 20261211-090000-ab12
    task: 2-dev-1
    role: dev
    adapter: claude
    phase: upstream         # upstream | downstream
    started_at: "2026-12-11T09:00:00-03:00"
    hours: 0.25
    tokens_quality: exact   # exact | inflated | unknown
    usage:
      - model: claude-opus-5-5
        input: 82
        output: 31462
        cache_read: 5006199
        cache_write_5m: 0
        cache_write_1h: 284579
```

Story ids repeat across specs, so identity is always spec plus id. Totals and
money are computed when read and are never stored.

### Why not the story's frontmatter

The previous RFC proposed the frontmatter. Three reasons against it:

1. A story has no file when it is born. `bmad-spec` writes only an entry in
   `stories.yaml`; the file appears during planning.
2. Spend without a story has no frontmatter to live in.
3. BMAD v6 and v7 keep stories in different places.

It also keeps the rule that PULSE never edits a story file. One file per story
avoids merge conflicts.

### Sync

A deterministic script, with no LLM and no tokens, reads the loop's run
directories (including archived ones) and updates the ledger.

- **Idempotent.** Running it twice changes nothing. A session is identified by run
  and task id.
- **Merge, not mirror.** Runs and transcripts get deleted, so a missing source
  never deletes a ledger entry. A less reliable reading never replaces a better one.
- **Main checkout only.** It never writes inside a loop worktree. A copy there would
  be committed with the story and collide with the main one on merge.
- **Hook-independent.** The dashboard and the scoring skill always sync first. A
  loop hook may call it too, but nothing is lost if the hook fails.
- **Never silent.** It reports what was read, skipped and left unassigned.

Without the loop, `track-start`, `track-done` and `track-backfill` stay as the
manual path and write to the same ledger.

Existing `pulse_metrics` entries are imported once, marked `source: legacy`. The
old file is not modified.

## 5. Measurement

### Hours

| Phase | What counts | Available |
| --- | --- | --- |
| Upstream | Planning and writing the story | The loop's planning session from delivery 1, the rest in delivery 5 |
| Downstream | Implementation and code review | Delivery 1 |

A session's hours are `session-end − session-start`. Waiting for approval falls
between sessions, so it is excluded without extra rules. A session that produced
a `plan_halt` result is upstream. Failed attempts count: the next project will
have them too.

These are **agent hours**. They indicate lead time, not labour cost. Pricing them
as labour would count AI twice, because it is already in the tokens.

### Tokens and model

Sources, in order of preference:

1. The CLI transcript, counting each message id once and including subagents.
2. The loop's per-model usage, in versions that include the #836 fix.
3. The loop's total in older versions, marked `inflated`. It never feeds a rate.

Cache writes are stored by duration, because the 5-minute and 1-hour prices differ.

### Spend

`spend = Σ tokens by type × that model's API price on the session date`

The price table ships with PULSE, has an effective date per row, and can be
overridden by the project. A model with no price shows as unknown; PULSE never
guesses. Every amount is labelled "at API price".

### Accepted work

- Only stories that reach `story-done` (or `track-done`) count as delivered BCP.
- A story's spend includes its failed attempts.
- Spend on stories not accepted yet appears as open. Spend linked to no story
  appears as unassigned. Neither is hidden in an average.

## 6. Scoring

### The ruler

PULSE embeds CI&T's 13-dimension rules from
[`ciandt-oss/bcp-agent`](https://github.com/ciandt-oss/bcp-agent) (MIT), pinned at
commit `03099eb` and recorded as `rule_version: "2.0"`. There is no server, API
key or runtime dependency.

| # | Dimension | What the model returns | What the code computes |
| --- | --- | --- | --- |
| 1 | Business rules | A score per rule (1, 2, 3 or 8) | Sum |
| 2 | Interface elements | Static and dynamic elements, new or existing context | `ceil(static/5) × (3 new, 2 existing) + ceil(dynamic/5) × (8 new, 5 existing)` |
| 3 | Boundaries | A size per boundary (1, 2, 3 or 8) | Sum |
| 4 | Roles and permissions | Size (1, 2 or 3) | Value |
| 5 | Solution variabilities | Size (1, 3 or 8) | Value |
| 6 | Domain entities | Distinct entities | Size by count |
| 7 | New domain entities | Modified and new entities | `2 × ceil(modified/3) + 5 × ceil(new/3)` |
| 8 | Background processes | The most complex trigger (0, 2, 3, 5 or 8) | Value |
| 9 | Notifications | Distinct business events | Count |
| 10 | Audits | Distinct audited entities | Count |
| 11 | Quality attributes | Size, only if explicit (0, 1, 2, 3, 5 or 8) | Value |
| 12 | Security and compliance | Same | Value |
| 13 | UX and accessibility | Same | Value |

The script rejects a score that is missing a dimension or uses a size the ruler
does not define.

CI&T advises against running these prompts inside an agent, because model and
environment vary. PULSE accepts that trade-off to stay dependency-free, with two
safeguards: scoring runs in a clean context that sees only the spec and the story,
and delivery 3 ships only if the reproducibility test passes (§10).

### When

1. **At birth.** When `bmad-spec` finishes breaking a spec into stories, every
   story gets its `birth` score.
2. **Before implementation.** If planning changed the scope, the story is rescored
   once. That `final` score freezes when implementation starts. If the scope did
   not change, `final` equals `birth`.

Forecasts use the latest score. Rates use `final`. The gap between the two shows
how much scope grows during planning.

### The safety net

A deterministic check lists every story without a score, and its message says how
to fix it. It exits non-zero, so a project can run it in CI or before launching
the loop. A story without a score must not start implementation.

### Two rulers never mix

Scores from rule 1.0 and 2.0 are not comparable. A rate uses one `rule_version`
only. Delivered stories may be rescored with 2.0 to seed the window, from the spec
as it was before implementation. The scorer must not see hours, diffs or outcomes,
and the score is marked `retroactive`.

## 7. Rates and answers

### Rates

One rate per team, recalculated after each accepted story:

| Stories accepted | Downstream h/BCP | Spend per BCP |
| --- | --- | --- |
| 0–9 | 5.0, the market reference | Not shown |
| 10 or more | `Σ hours / Σ BCP` over the last 10 | `Σ spend / Σ BCP` over the last 10 |

Dividing the sums weights large stories correctly, which matters when forecasting
a project. The 5.0 reference never changes after that: it is the denominator for
leverage. Upstream h/BCP gets its own rate in delivery 5.

This replaces the current rule (per category, five stories, usable from the first).

### What the dashboard answers

| Question | Measure |
| --- | --- |
| How much will the next project take? | Hours and spend: `BCP × rate` |
| Can I trust that forecast? | Predictability: error of past forecasts, batches of 10 |
| Are we spending as planned? | Actual vs. forecast spend |
| Are prompts, context and agents well designed? | BCP per million tokens, by model and tool |
| Is this the right model for the task? | AI spend per BCP, by model |
| What did AI return? | Leverage: `5.0 × BCP / downstream hours` |
| Where are tokens lost? | Open and unassigned spend, share of cache reads |

Rules for honest reading:

- **Predictability** needs 20 stories: 10 to set the rate and 10 to test it. Until
  then the dashboard says "calibrating".
- **Forecast range** comes from the observed error of past forecasts. With no past
  forecasts, the dashboard shows no range.
- **Leverage** is labelled "implementation and review only". The reference covers
  the whole story and the measurement does not, so it is not a saving and not a
  figure to show a client.
- **BCP per million tokens** counts fresh input, cache writes and output. Cache
  reads are shown apart: they are about 96% of the volume and would hide the rest.
- **Total cost per BCP** (people plus tokens) appears only in delivery 5, when
  people's hours exist.

## 8. BMAD v6 and v7

Both are supported. The ledger, scoring rules and rates do not depend on the BMAD
version; only three points do:

| Point | v6 | v7 |
| --- | --- | --- |
| Detection | `bmad-build` customize file | `bmod-method/bmod.toml`, in any skills folder |
| Scoring at birth | `bmad-spec` completion; `bmad-create-story` where installed | `bmad-agent-po`, `refine_after` / `tickets_after` |
| Registration | `module.yaml`, `module-help.csv` | `bmod.toml`, `routing.toml`, roster |

The detector must recognise v7 before any template is written: today it
classifies v7 as v6 and installs the wrong hooks. The v7 column comes from a review
of v7.1.0 and must be rechecked when delivery 2 starts.

The loop's `tickets` source is supported once it is in a release.

## 9. Deliveries

Each one ships on its own and leaves the module working.

| # | Delivery | Done when |
| --- | --- | --- |
| 1 | **Measurement that is not lost:** ledger, sync, hours, tokens, model. Closes #120 and #129 | Six hand-closed stories match within 0.02h; syncing twice gives identical files; deleting a run changes nothing |
| 2 | **BMAD v7** alongside v6 | A v7 sandbox runs a story end to end; a copy of a v6 project keeps its hooks identical |
| 3 | **13-dimension scoring** at birth, plus the check | The reproducibility test passes; every invalid score in the fixtures is rejected |
| 4 | **Rates, spend and dashboard.** Closes #121 | Backtest on real stories rescored with 2.0 runs end to end; one story's spend matches a hand calculation |
| 5 | **Upstream:** hours per planning skill, people's hours, total cost | One real story measured from idea to delivery |

v7 comes second because projects that use PULSE are about to move to it. Scoring at
birth then reaches v6 and v7 together in delivery 3.

Delivery 5 marks the start and end of the planning skills through their customize
hooks. Idle gaps over 10 minutes are excluded. Planning shared by several stories
is split in proportion to BCP. Meetings held outside the agent are not captured.

## 10. Testing

Tests come first, with at least 80% coverage, using synthetic fixtures. No private
project data enters this repository.

**Reproducibility test (delivery 3).** Score the 15 sample stories from CI&T's
repository five times each, in independent contexts. It passes when the coefficient
of variation is at most 10% in 12 of the 15 stories and at most 20% in all of them.
If it fails, the fallback is to call CI&T's calculator.

| Failure | Behaviour |
| --- | --- |
| Malformed journal or transcript line | Skip, count and report it |
| Transcript missing | Keep hours; mark tokens `inflated` or `unknown` |
| Unknown model or price | Show spend as unknown |
| Session that matches no story | Record it as unassigned |
| Ledger cannot be written | Exit non-zero with the path and the cause |

## 11. What changes for users

- `sprint-status.yaml` stops growing with PULSE data.
- Rates become one per team, from 10 stories.
- Spend and tokens appear in the dashboard.
- The README keeps predictability as its headline and adds spend per BCP. Its
  current criticism of token tools still holds: PULSE ties tokens to delivery.

## 12. Decisions from review

1. **Failed attempts count as hours.** Until now they were removed by hand. Counting
   them raises h/BCP and makes forecasts more realistic. Hours already recorded in
   imported entries stay as they are.
2. **The reproducibility limit** is 10% in 12 of 15 stories and 20% in all of them.
3. **New installs keep `hours` as the default,** with BCP opt-in, as `docs/bcp.md`
   promises.
