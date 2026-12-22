# Error feedback loop

Errors caught by checks or reported by players can flow back into VibeStarForge as stronger rules, sharper checks, and regression fixtures — sanitized locally, submitted only with explicit consent, and merged manually by the maintainer.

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
       --pattern "<generic pattern sentence>"
     ```
   - Optional check-runner hook (does not change pass/fail behavior or exit codes):
     ```bash
     python3 tools/checks/run_all.py output/<name>/<name>.SC2Map --emit-reports
     ```
2. **Sanitize** — `tools/feedback/sanitize.py` strips user paths, usernames, emails, secrets/tokens, internal reference IDs, map/unit/campaign/mod names, long code dumps, base64/binary blobs, and raw game data paths while keeping generic format names and error patterns. Pass `--redact Name1,Name2` for project-specific names.
3. **Consent** — Check `feedback/consent.json`:
   - `always`: the user opted in during setup (or later) to submit sanitized reports.
   - `ask` (or unset): show the exact sanitized text (`python3 tools/feedback/report.py show <file>`) and ask using the fixed template in `AGENTS.md`.
   - `no`: keep reports local only; never submit.
4. **Submit** — `python3 tools/feedback/submit.py <report.json>` re-sanitizes the payload, enforces consent (requiring `--approved-once` when consent is `ask` or unset), and opens a GitHub issue via `gh issue create` — or prints a prefilled issue URL if `gh` is not installed. Use `--dry-run` to inspect without sending.
5. **Triage (GitHub Action)** — `.github/workflows/forge-lesson-triage.yml` parses the issue's `Signature` and `Severity`, finds duplicate issues with the same signature, links them, updates `count:<N>` and `severity:<sev>` labels, and adds `ready-for-fix` when `count >= 2` or severity is `map-does-not-start` or `blocker`.
6. **Fix PR** — The maintainer triggers a coding agent using `docs/fix-agent-prompt.md`. The PR must add/extend a rule in `docs/`, add or sharpen a check, add a regression fixture (expected-FAIL without fix, PASS with fix), and update `CHANGELOG.md` (with optional credit handle).
7. **PR gate (CI + local)** — `.github/workflows/pr-gate.yml` runs `tools/feedback/guard_no_weakening.py` and all selftests. No auto-merge is configured; the maintainer merges manually.

## Report schema

Machine-readable schema: [`docs/feedback-report.schema.json`](feedback-report.schema.json) (schema version `1.0`).

| Field | Purpose |
|---|---|
| `schema_version` | Fixed `"1.0"` |
| `report_type` | `"error-report"` or `"playtest-feedback"` |
| `category` | Optional playtest category (`fun`, `difficulty`, `pacing`, `balance`, `clarity`, `broken`, `other`, or `""`) |
| `forge` | Forge name (`VibeStarForge`) |
| `forge_version` | Value read from `VERSION` |
| `game` | `"sc2"` (StarCraft II) |
| `check_id` | Check name/id or `"player-report"` |
| `severity` | `map-does-not-start`, `blocker`, `error`, or `warn` |
| `normalized_message` | Sanitized error message |
| `signature` | Stable 16-hex-char SHA-256 of `check_id` + normalized message (numbers, paths, quotes, and custom identifiers normalized) |
| `root_cause` | Sanitized root cause |
| `fix_applied` | Sanitized fix summary |
| `pattern` | Generic reusable pattern sentence |
| `timestamp` | ISO-8601 UTC timestamp |
| `consent_state` | `always`, `ask`, `no`, or `pending` |
| `credit` | Optional GitHub handle for `CHANGELOG.md` credit |

## Privacy and safety boundaries

- `feedback/` is in `.gitignore`: inbox reports and `consent.json` never enter git commits.
- `submit.py` always re-runs `sanitize_report()` before creating an issue or URL.
- Consent defaults to honest, reversible choices (no dark patterns). Users can update `feedback/consent.json` at any time via `python3 tools/feedback/report.py consent --set always|ask|no`.
- `guard_no_weakening.py` uses diff-based heuristics against the base branch; it catches common weakenings (deleted fixtures/checks, lowered thresholds, `FAIL` to `WARN`) but does not replace maintainer review.
- GitHub Actions workflows run only on GitHub and should be verified on the first live issue/PR.

## Playtest quality feedback (`quality-feedback`)

After a playthrough **only when the user explicitly says they played or tested a map**, agents ask whether to submit generic design lessons (fun, difficulty, pacing, balance, clarity, broken) as a separate `quality-feedback` issue (`.github/ISSUE_TEMPLATE/quality-feedback.yml`).

- Uses `report_type: "playtest-feedback"` and `category` in `feedback/inbox/`.
- Uses a **separate** consent key `playtest_consent` in `feedback/consent.json` (independent from error-report `consent`). Manage via:
  ```bash
  python3 tools/feedback/report.py consent --scope playtest --set always|ask|no
  ```
- Sanitized with the same pipeline (no map names, story spoilers, paths, emails, or personal data) and shown in full before sending.
- `.github/workflows/forge-lesson-triage.yml` groups `quality-feedback` duplicates by signature separately from `forge-lesson`, applies `category:<cat>`, `severity:<sev>`, and `count:<N>`, and adds `ready-for-fix` at `count >= 2` or `map-does-not-start`/`blocker`.
- **Never ask if the user did not say they played or tested a map.**
