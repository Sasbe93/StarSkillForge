# Provenance record

Every map carries a record of how it was made: every user prompt that changed it (text, or only a SHA-256 when
`--redact` is used), the agent and its version, the **exact** model id (or `unknown` - never a guess or a family name
like "Claude" or "GPT"), the StarSkillForge version, every build, and - separately - every human edit (the map changed
outside our tools, for example saved in the SC2 Editor).

- Ledger: `<map>.provenance.json` next to the map (git-ignored). The builder embeds the same JSON in the archive as
  `StarSkillForge\provenance.json`. Whether the SC2 Editor keeps an unreferenced archive file on save is
  **unverified**; the ledger is authoritative.
- `python3 tools/provenance.py add-prompt ...` before building; `show`, `check --record`, `verify`.
- The gate (`check_provenance`) fails without a record, without prompts or builds, with a placeholder model name, or
  with an unrecorded human edit.
