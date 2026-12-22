# Good and bad examples

Real failure cases from delivered StarCraft II maps and the patterns that fix them, so an agent learns the principles
instead of repeating old mistakes.

> **Do NOT copy from the examples.** Never copy layout, terrain, story, names, numbers or triggers from any example,
> good or bad. They exist only to teach principles. Accidentally reusing a few general ideas is fine; a map that
> copies an example's design is rejected (`GEN-EXAMPLES-ARE-STRUCTURE`, check `not_example`).

## What is here
| File | Content |
|---|---|
| `bad-terrain-and-editor.md` | Bad cases about terrain, ramps, doodads, playable bounds and editor errors |
| `bad-missions-bases-and-quests.md` | Bad cases about bases, routes, drops, rewards, side quests, AI and proof |
| `bad-story-edges-and-resources.md` | Bad cases about story delivery, repeated mechanics, outline, edges, mineral backing, geyser footprints and timers (The Molt, Kessel's Rest) |
| `good-examples.md` | The good examples (what each teaches, how they are checked) |
| `good_examples.json` | Machine-readable registry of good examples, and of examples that were moved to bad |

Each case has: bad pattern, why it is bad, correct pattern, the check that catches it and the rule IDs. Cases use only own
text. No Blizzard data, no maps, no chat details.

## Maintenance rule: good examples must stay good
A good example is only good until a newer rule or a playtest shows otherwise. Keep them current:
1. **Re-check on every new rule or check.** `python3 tools/selftest_examples.py` (also run by `python3 tools/selftest.py`)
   rebuilds every good example in `good_examples.json` and runs the current map checks over it. It fails if one no longer
   passes. Run it in the same turn you add a rule, a check or a lesson (`docs/workflows.md`, section 3).
2. **When a good example turns out to be bad** (user feedback, or a new check fails on it): do not just edit it. Move its
   entry from `good` to `moved_to_bad` in `good_examples.json` with `id`, `reason`, `date`, the new bad case `case` and
   `replaced_by` (a better good example), write the bad case in a `bad-*.md` file with the reason, and add or promote the
   replacement. The selftest checks that the case and the replacement exist.
3. **If an example breaks a rule, fix or replace it immediately.** Examples get copied.
4. **Every bad case names a check or says why none exists** and names the rule IDs it relates to; the selftest verifies that
   each named check and rule exists.

## Add a new case
Copy the block format of the existing cases (`### BAD-...: title`, then `Bad pattern`, `Why it is bad`, `Correct pattern`,
`Caught by`, optional `Rules`). Describe a real failure recorded in `docs/lessons.md`, in your own words. Run
`python3 tools/selftest_examples.py`.
