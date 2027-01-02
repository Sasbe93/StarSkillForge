"""Recorded sketch offer and clarification decisions (GEN-SKETCH-01, GEN-CLARIFY-01)."""
import os, sys
from checks import check, P, F, ROOT
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import planning_choices as PC


@check('sketch_choice', ['GEN-SKETCH-01'], 'static', scope='delivery', kinds=('mission', 'ladder', 'mod'))
def sketch_choice(c):
    text = c.text('Design_Brief.md') or ''
    required = c.kind == 'mission' or (c.kind == 'ladder' and bool(text))
    pr = PC.sketch_problems(text, required=required)
    return [F(x) for x in pr] or [P('sketch choice is recorded or this kind of map has no brief; a sketch itself is optional')]


@check('clarified_scope', ['GEN-CLARIFY-01'], 'static', scope='delivery', kinds=('mission', 'ladder', 'mod'))
def clarified_scope(c):
    pr = PC.clarify_problems(c.text('Design_Brief.md') or '')
    return [F(x) for x in pr] or [P('recorded clarifications are complete')]
