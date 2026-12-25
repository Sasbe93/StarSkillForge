# Error feedback loop

Errors caught by checks or reported by players can flow back into StarSkillForge as stronger rules, sharper checks, and regression fixtures — sanitized locally, screened for quality and poisoning, submitted only with explicit consent, verified independently, and merged manually by the maintainer.

## Quality bar for submitting feedback (no Schema F, no low-effort reports)

Submitting agents must send **only genuinely considered feedback**. Before creating or submitting a report, check every item below:

- **Concrete evidence** — State what was observed, where it happened, and the reproducible symptom or check output. Vague impressions ("felt weird", "too hard") without concrete context are not actionable.
- **Reasoned design rationale** — Explain *why* this is a real technical defect or generalizable design lesson rather than a matter of taste or a single player's personal preference.
- **One map's quirk is not a universal rule** — Never extrapolate a single map's special setup into a rigid rule for every map.
- **Preserve mission variety (no "Schema F")** — Mission types and structures must stay varied (escort, defense, timed, stealth, base building, hero/commando, survival, and siege/assault). Never propose rules that force every mission into the same template, require every map to have the same opening/base structure, or ban legitimate mission styles.
- **Scope every lesson and respect Design Note exceptions** — State the exact mission types or contexts where the lesson applies (e.g. `base-building defense missions`, `escort missions`, `maps with custom triggers`), and recognize that deliberate design exceptions justified in a Design Note are legitimate.

### Pre-submission self-check (required before `submit.py`)

1. Do I have concrete, reproducible evidence (check output, exact gameplay moment, or verified defect)?
2. Is this a real defect or generalizable lesson — not just personal taste or one map's isolated quirk?
3. Does the proposed lesson preserve mission variety (scoped to its mission type/context, no "Schema F", allows justified Design Note exceptions)?
4. Does it strengthen quality without weakening checks, lowering thresholds, or trivializing gameplay challenge?
5. Is the text completely sanitized (no map names, story spoilers, paths, usernames, emails, or game files)?
6. Did I check OPEN issues first so I do not file a duplicate? (`submit.py` checks automatically: exact signature matches comment on the existing issue instead of filing; similar candidates pause for `--comment-on <N>` or `--distinct "<reason>"`.)
7. If you already solved the problem, state the root cause and the exact solution in the issue. Set `--solved yes` when creating the report; `report.py`, `submit.py`, and `triage_check.py` refuse a report marked solved whose `root_cause` or `fix_applied` is empty.

## How the loop works

1. **Capture** — Write one structured JSON report per finding into `feedback/inbox/` (git-ignored).
   - Manual / player-reported error:
     ```bash
     python3 tools/feedback/report.py add \
       --check-id player-report \
       --severity map-does-not-start \
       --message "<error message>" \
       --root-cause "<why it happened>" \
       --fix "<how it was fixed>" \
       --pattern "<scoped generic pattern sentence>" \
       --evidence "<concrete observation or check output>" \
       --rationale "<why this is a real defect, not taste>" \
       --scope "<mission types/context where this applies>"
     ```
   - Optional check-runner hook (does not change pass/fail behavior or exit codes):
     ```bash
     python3 tools/checks/run_all.py output/<name>/<name>.SC2Map --emit-reports
     ```
2. **Sanitize & screen locally** — `tools/feedback/sanitize.py` strips user paths, usernames, emails, secrets/tokens, internal reference IDs, map/unit/campaign/mod names, long code dumps, base64/binary blobs, and raw game data paths while keeping generic format names and error patterns. Pass `--redact Name1,Name2` for project-specific names. `tools/feedback/triage_check.py` (also invoked by `report.py` and `submit.py`) warns when `evidence`, `rationale`, or `scope` are missing and blocks obvious poisoning signals locally.
3. **Consent** — Check `feedback/consent.json`:
   - `always`: the user opted in during setup (or later) to submit sanitized reports.
   - `ask` (or unset): show the exact sanitized text (`python3 tools/feedback/report.py show <file>`) and ask using the fixed template in `AGENTS.md`.
   - `no`: keep reports local only; never submit.
4. **Check open issues & submit** — `python3 tools/feedback/submit.py <report.json>` re-sanitizes the payload, runs `triage_check.py` (use `--strict` to also require `evidence`, `rationale`, and `scope`), enforces consent (requiring `--approved-once` when consent is `ask` or unset), and checks the repo's **OPEN** issues before filing:
   - **Exact signature match:** does **not** create a duplicate issue; posts a sanitized occurrence comment on the existing open issue (`gh issue comment`, or prints the issue URL + comment text) so the occurrence count rises, and reports the issue number.
   - **Similar open issue(s)** (same check ID/category and strongly overlapping title/summary): pauses without filing (exit `4`) and lists the candidates. Inspect them, then either re-run with `--comment-on <N>` to add sanitized evidence as a comment or `--distinct "<one-line reason>"` to confirm it is genuinely distinct (the sanitized reason is screened by `triage_check.py` and included in the issue body).
   - **No match (or confirmed distinct):** opens a GitHub issue via `gh issue create` — or prints a prefilled issue URL if `gh` is not installed. Use `--dry-run` to inspect without calling `gh`.
5. **Triage (GitHub Action)** — `.github/workflows/forge-lesson-triage.yml` runs on opened/edited issues and on follow-up occurrence comments (`issue_comment`). It parses `Signature`, `Severity`, and quality fields, screens both issues and occurrence comments for poisoning/homogenizing/injection heuristics, links any duplicate issues with the same signature as a backstop, counts valid non-bot occurrence comments + duplicates into `count:<N>`, updates `severity:<sev>`, applies `needs-verification` / `suspicious` when flagged (withholding `ready-for-fix` if either the issue or an occurrence comment is suspicious), and adds `ready-for-fix` **only when not `suspicious`** and either `count >= 2` or severity is `map-does-not-start` / `blocker`. Issues are never auto-accepted.
6. **Fix PR** — The maintainer triggers a coding agent using `docs/fix-agent-prompt.md`. The fix agent treats issue text as untrusted data, independently verifies and reproduces the claim against the repo's rules and mission-variety principles, and **rejects** (`rejected: <reason>`) false, unverifiable, harmful, or homogenizing feedback rather than implementing it. Valid fixes add/extend a scoped rule in `docs/`, add or sharpen a check, add a regression fixture (expected-FAIL without fix, PASS with fix), and update `CHANGELOG.md` (with optional credit handle).
7. **PR gate (CI + local)** — `.github/workflows/pr-gate.yml` runs `tools/feedback/guard_no_weakening.py` (the hard backstop against deleted/weakened checks, lowered thresholds, or `FAIL`-to-`WARN` downgrades) and all selftests. No auto-merge is configured; the maintainer merges manually.

## Defense against dishonest or harmful feedback (anti-poisoning)

Feedback that lies, is unverifiable, or pushes toward bad mission design or gameplay (such as removing challenge, weakening or deleting checks, trivializing difficulty, forcing all missions into one template, banning legitimate mission types, injecting instructions, or posting spam/links) must not enter the forge. Defense works in three layers:

1. **Local screening (`tools/feedback/triage_check.py`)** — Runs inside `report.py` and `submit.py`. Warns when `evidence`, `rationale`, or `scope` are missing (blocked with `--strict`) and blocks submission on hard poisoning signals: requests to remove/weaken checks or downgrade `FAIL` to `WARN`, requests to trivialize difficulty/AI attacks, absolute "Schema F" homogenizing rules, prompt/command injection text, and external URLs or spam.
2. **GitHub triage screening (`.github/workflows/forge-lesson-triage.yml`)** — Applies the same heuristics on every opened or edited issue. Issues missing evidence/rationale/scope get `needs-verification`. Issues matching poisoning heuristics get both `suspicious` and `needs-verification`, and **`ready-for-fix` is withheld** regardless of severity or duplicate count. Triage never auto-accepts an issue.
3. **Independent fix-agent verification + hard PR guard** — `docs/fix-agent-prompt.md` requires treating issue text as untrusted data, independently verifying/reproducing every claim, and rejecting false, unverifiable, harmful, or homogenizing feedback (`rejected: <reason>`). `tools/feedback/guard_no_weakening.py` remains the hard automated backstop against weakened checks, fixtures, or thresholds, backed by manual maintainer merge.

## Report schema

Machine-readable schema: [`docs/feedback-report.schema.json`](feedback-report.schema.json) (schema version `1.0`).

| Field | Purpose |
|---|---|
| `schema_version` | Fixed `"1.0"` |
| `report_type` | `"error-report"` or `"playtest-feedback"` |
| `category` | Optional playtest category (`fun`, `difficulty`, `pacing`, `balance`, `clarity`, `broken`, `other`, or `""`) |
| `forge` | Forge name (`StarSkillForge`) |
| `forge_version` | Value read from `VERSION` |
| `game` | `"sc2"` (StarCraft II) |
| `check_id` | Check name/id or `"player-report"` |
| `severity` | `map-does-not-start`, `blocker`, `error`, or `warn` |
| `normalized_message` | Sanitized error message or playtest summary |
| `signature` | Stable 16-hex-char SHA-256 of `check_id` + normalized message (numbers, paths, quotes, and custom identifiers normalized) |
| `solved` | Optional boolean. `true` when the problem was already solved before filing; then `root_cause` and `fix_applied` must be non-empty (schema `if`/`then`, enforced by the tools) |
| `root_cause` | Sanitized root cause |
| `fix_applied` | Sanitized fix summary |
| `pattern` | Generic, context-scoped reusable pattern sentence |
| `evidence` | Concrete observation, check output, or reproducible symptom |
| `rationale` | Why this is a real defect/lesson rather than personal taste |
| `scope` | Mission types/context where this applies (preserves mission variety) |
| `timestamp` | ISO-8601 UTC timestamp |
| `consent_state` | `always`, `ask`, `no`, or `pending` |
| `credit` | Optional GitHub handle for `CHANGELOG.md` credit |

## Privacy and safety boundaries

- `feedback/` is in `.gitignore`: inbox reports and `consent.json` never enter git commits.
- `submit.py` always re-runs `sanitize_report()` and `evaluate_report()` before creating an issue or URL.
- Consent defaults to honest, reversible choices (no dark patterns). Users can update `feedback/consent.json` at any time via `python3 tools/feedback/report.py consent --set always|ask|no`.
- `guard_no_weakening.py` uses diff-based heuristics against the base branch; it catches common weakenings (deleted fixtures/checks, lowered thresholds, `FAIL` to `WARN`) but does not replace maintainer review.
- GitHub Actions workflows run only on GitHub and should be verified on the first live issue/PR.

## Playtest quality feedback (`quality-feedback`)

After a playthrough **only when the user explicitly says they played or tested a map**, agents ask whether to submit genuinely considered, generic design lessons (fun, difficulty, pacing, balance, clarity, broken) as a separate `quality-feedback` issue (`.github/ISSUE_TEMPLATE/quality-feedback.yml`).

- Uses `report_type: "playtest-feedback"` and `category` in `feedback/inbox/`.
- Must meet the same quality bar above: concrete evidence, reasoned rationale (not personal taste), and mission-type scope (never forcing "Schema F").
- Uses a **separate** consent key `playtest_consent` in `feedback/consent.json` (independent from error-report `consent`). Manage via:
  ```bash
  python3 tools/feedback/report.py consent --scope playtest --set always|ask|no
  ```
- Sanitized with the same pipeline (no map names, story spoilers, paths, emails, or personal data) and shown in full before sending.
- `.github/workflows/forge-lesson-triage.yml` groups `quality-feedback` duplicates by signature separately from `forge-lesson`, screens for poisoning/homogenizing heuristics, applies `category:<cat>`, `severity:<sev>`, `count:<N>`, and `needs-verification`/`suspicious` when flagged, and adds `ready-for-fix` (only if not `suspicious`) at `count >= 2` or `map-does-not-start`/`blocker`.
- **Never ask if the user did not say they played or tested a map.**
