@AGENTS.md

## Claude Code
The import above loads `AGENTS.md`, the single entry point. Follow its mandatory workflow and deliver only what
`python3 tools/deliver.py MAP` packs (0 FAIL). Do not add rules here; add them to `AGENTS.md` or `docs/rules/`.

Every agent changing rules, checks, tools or docs must load and follow `skills/skillforge-updates/SKILL.md` before changing anything.
