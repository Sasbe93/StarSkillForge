# Good examples

Learn the principle; **do not copy** layout, terrain, story, names, numbers or triggers (`examples/good-vs-bad/README.md`).
The registry is `good_examples.json`; `python3 tools/selftest_examples.py` rebuilds every entry and runs the current map
checks over it.

| ID | File | What it teaches |
|---|---|---|
| GOOD-SC2-ASH-RIDGE | `examples/ash_ridge/build.py` | Structure of a small mission build script on the library API |
| GOOD-SC2-CINDER-STEPS-LADDER | `examples/cinder_steps_ladder/build.py` | Structure of a symmetric ladder map build script |
| GOOD-SC2-GLASS-DUNES-HOLDOUT | `examples/glass_dunes_holdout/build.py` | Structure of a holdout mission build script |

How they are checked now: built into a temporary folder and run through the map-scope checks of `tools/checks/run_all.py`
(static and structural only). The delivery-scope checks (design brief, self-review, provenance, `not_example`) do not apply to
these structure examples: they carry no brief and are marked as examples on purpose. Nothing here is proof that a map works in
the editor or in game.

The delivered maps that the bad cases describe (test missions and ladder maps) are not good examples.

## Examples that were moved to bad
None yet. When one is moved, it is listed in `good_examples.json` (`moved_to_bad`) with the reason and the replacement.
