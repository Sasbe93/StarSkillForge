# Installation choices (StarSkillForge)

At the first setup the agent asks how to install StarSkillForge (see `START_PROMPT.md`, "Full setup instructions"). The
answers are recorded in `feedback/forge-install.json` and respected in every later session. The file is local:
`/feedback/` is in `.gitignore`.

## Question list

Ask the questions as a list, in this order, and keep the wording short.

```text
1. Installation: (a) complete or (b) specific?
   Complete = everything with the defaults below; no further questions except download consent.
   Specific = answer 2 to 9:
2. Parts: (a) AI-assisted, (b) Creative, (c) both
3. Tech-Tree-Maker (tech-tree charts as PDF, PNG or SVG): install? (yes / no)
4. TTS voice generation: download the Kokoro voice model? (yes / no)
5. Model pipeline: install Blender and the m3studio add-on for building and checking .m3 models? (yes / no)
6. Auto-test maps: build and use generated test maps where available? (yes / no; auto-test maps are still planned)
7. Feedback opt-in (sanitized error reports and playtest feedback as issues): (a) always, (b) ask each time, (c) no
8. Focus: (a) campaign / missions, (b) ladder / melee, (c) mods / units / models, (d) all
9. Automatic updates (git pull at each start)? (yes / no)
Defaults for complete: both parts; Tech-Tree-Maker yes; TTS yes; model pipeline yes; auto-test maps yes; feedback ask each time; focus all; automatic updates yes.
Downloads (Kokoro model download, Blender / m3studio, Tech-Tree-Maker if it is downloaded) start only after my consent, in both modes.
```

If the user does not answer a question, use the default of the complete installation for it.

## Recorded answers: feedback/forge-install.json

| Key | Values |
|---|---|
| `mode` | `complete` or `specific` |
| `parts` | list: `ai-assisted`, `creative` |
| `tech_tree_maker` | true / false |
| `tts` | true / false |
| `model_pipeline` | true / false |
| `auto_test_maps` | true / false |
| `feedback` | `always`, `ask` or `no` (same values as `feedback/consent.json`) |
| `focus` | campaign, ladder, mods, all |
| `auto_updates` | true / false |

Example (specific installation, AI-assisted only):

```json
{
  "mode": "specific",
  "parts": [
    "ai-assisted"
  ],
  "tech_tree_maker": false,
  "tts": true,
  "model_pipeline": false,
  "auto_test_maps": true,
  "feedback": "ask",
  "focus": "all",
  "auto_updates": true
}
```

An existing installation without this file counts as a complete installation with its defaults until the user chooses
otherwise. The user can ask to change the installation at any time.

## Respecting the answers

- **Parts:** use and offer only the installed parts. If only AI-assisted is installed, the user makes the creative decisions; if only Creative is installed, the agent designs the content. Offer the other part only if the user asks for it, and then offer to install it.
- **Tech-Tree-Maker:** if false, do not install or use it; make tech-tree charts with the existing data and chart tools of the repository instead.
- **TTS:** if false, deliver dialogue as text and do not download the voice model (Kokoro).
- **Model pipeline:** if false, do not install Blender or m3studio; use editor-composed looks instead of new built models, and say so.
- **Auto-test maps:** if false, do not generate auto-test maps; ask how new or changed content will be tested instead.
- **Feedback:** mirror it into `feedback/consent.json` with `python3 tools/feedback/report.py consent --scope all --set <always|ask|no>`.
- **Focus:** start from the chosen focus for defaults and suggestions; other areas stay available when the user asks for them.
- **Automatic updates:** if false, skip the `git pull` at session start and before new tasks; update only when the user asks.
- If the user changes an answer later, update the file.
