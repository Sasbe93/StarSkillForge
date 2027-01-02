"""Gate check for recorded pre-build decisions: the optional sketch offer and any clarification of an ambiguous request.
   python3 tools/planning_choices.py DESIGN_NOTE.md [...]      (exit 1 on FAIL)
A sketch is never required; the note only records which option the user chose."""
import os
import re
import sys

SKETCH_ID = 'GEN-SKETCH-01'
CLARIFY_ID = 'GEN-CLARIFY-01'
MEASURE_ARMS = True

LEGEND = [
    ('walls/no-pathing', r'wall|no[- ]pathing|unpathable|impassable'),
    ('elevation levels', r'elevation|height|levels?'),
    ('impassable water', r'(?:impassable|deep|unwalkable)[^;]*water|water[^;]*(?:impassable|deep)'),
    ('shallow/walkable water', r'shallow|ford|walkable water'),
    ('gorges/ravines', r'gorge|ravine|chasm'),
    ('ramps', r'ramp'),
]
LAYOUT = [
    ('main route', r'main route|mandatory route|route'),
    ('route choices/shortcuts', r'choice|shortcut|alternative|branch'),
    ('chambers/places', r'chamber|place|area|room|arena'),
    ('objectives/gates', r'objective|gate'),
]
BAD_TERRAIN = re.compile(r'\b(walls?|cliffs?|deep water|impassable(?: water| terrain)?|no[- ]pathing|unpathable|void|lava|'
                         r'gorges?|ravines?|chasms?|blocked)\b', re.I)
CROSSING = re.compile(r'\b(ramps?|fords?|bridges?|shallow water)\b', re.I)


def entries(text, key):
    text = re.sub(r'<!--.*?-->', '', (text or '').lstrip('\ufeff'), flags=re.S)
    out = []
    rx = re.compile(r'^[ \t]*(?:[-*][ \t]+)?(?:\[[ xX]\][ \t]*)?' + re.escape(key) + r'[ \t]*:[ \t]*(.*?)[ \t]*$', re.M)
    for m in rx.finditer(text):
        out.append(m.group(1).strip())
    return out


def concrete(s, n=3):
    s = (s or '').strip()
    if not s or re.search(r'<[^>]*>', s) or re.search(r'\b(TODO|TBD)\b', s, re.I):
        return False
    return len(re.findall(r"[A-Za-z][\w'-]*", s)) >= n


def sketch_problems(text, required=True):
    F = []
    choices = entries(text, 'SKETCH_CHOICE')
    if not choices:
        if required:
            F.append('SKETCH_CHOICE is missing (%s): record direct, sketch or delegated choice; a missing sketch itself never blocks delivery' % SKETCH_ID)
        return F
    if len(choices) > 1:
        return ['SKETCH_CHOICE appears more than once; keep the current choice only (%s)' % SKETCH_ID]
    parts = [p.strip() for p in choices[0].split('::', 1)]
    kind = parts[0].lower()
    reason = parts[1] if len(parts) == 2 else ''
    allowed = ('direct', 'sketch', 'delegated-direct', 'delegated-sketch', 'existing')
    if kind not in allowed:
        return ['SKETCH_CHOICE must start with one of %s; found %r. If the user has not answered the sketch offer, do not claim a choice (%s)'
                % (', '.join(allowed), parts[0][:80], SKETCH_ID)]
    if not concrete(reason):
        F.append('SKETCH_CHOICE needs a concrete explanation after :: (%s)' % SKETCH_ID)
    sketched = kind in ('sketch', 'delegated-sketch')
    if kind == 'delegated-direct' or kind == 'delegated-sketch':
        if not re.search(r'\brisk|\bsimple\b|\bcomplex\b|\bbranch|\bmultiple\b|\bseveral\b|\bsingle\b|\bfew\b', reason, re.I):
            F.append('delegated SKETCH_CHOICE must explain the layout risk behind the decision (%s)' % SKETCH_ID)
    if not sketched:
        return F

    # The user chose a sketch: it must have been approved and follow the sketch standard.
    if not re.search(r'\bapproved\b', reason, re.I) or re.search(r'\b(not|never|pending|awaiting)\b[^.;]*\bapprov|\bunapproved\b', reason, re.I):
        F.append('the chosen sketch has no recorded user approval; record when or how the user approved it (%s)' % SKETCH_ID)

    def one(key):
        v = entries(text, key)
        if len(v) != 1:
            F.append('%s is required once for a chosen sketch (%s)' % (key, SKETCH_ID))
            return ''
        if not v[0] or re.search(r'<[^>]*>', v[0]) or re.search(r'\b(TODO|TBD)\b', v[0], re.I):
            F.append('%s is empty or still a placeholder (%s)' % (key, SKETCH_ID))
            return ''
        return v[0]

    legend = one('SKETCH_LEGEND')
    if legend:
        segments = [x.strip() for x in legend.split(';') if x.strip()]
        missing = [label for label, rx in LEGEND if not any(re.search(rx, seg, re.I) for seg in segments)]
        if missing:
            F.append('SKETCH_LEGEND lacks %s; mark an absent element as not present on this map (%s)' % (', '.join(missing), SKETCH_ID))
    layout = one('SKETCH_LAYOUT')
    if layout:
        missing = [label for label, rx in LAYOUT if not re.search(rx, layout, re.I)]
        if missing:
            F.append('SKETCH_LAYOUT lacks %s (%s)' % (', '.join(missing), SKETCH_ID))
    extras = entries(text, 'SKETCH_EXTRAS')
    if len(extras) != 1 or not extras[0] or re.search(r'<[^>]*>', extras[0]):
        F.append('SKETCH_EXTRAS is required once for a chosen sketch: list mission-design extras separately or write none (%s)' % SKETCH_ID)
    routes = entries(text, 'SKETCH_ROUTE')
    if not routes:
        F.append('SKETCH_ROUTE is required for a chosen sketch: <route> :: <terrain> > <terrain> (%s)' % SKETCH_ID)
    for r in routes:
        p = [x.strip() for x in r.split('::')]
        if len(p) != 2 or not p[0] or not p[1] or re.search(r'<[^>]*>', r):
            F.append('invalid SKETCH_ROUTE %r; expected <route> :: <terrain> > <terrain> (%s)' % (r[:100], SKETCH_ID))
            continue
        for seg in p[1].split('>'):
            seg = seg.strip()
            if not seg:
                F.append('SKETCH_ROUTE %s has an empty segment (%s)' % (p[0], SKETCH_ID))
            elif BAD_TERRAIN.search(seg):
                # A ramp, bridge or ford may cross; the crossing itself must be the named terrain.
                lead = re.split(r'\b(?:over|across|through|between|to|into)\b', seg, maxsplit=1, flags=re.I)[0]
                if not CROSSING.search(lead):
                    F.append('SKETCH_ROUTE %s crosses impassable terrain (%s); use a ramp, bridge or shallow crossing (%s)'
                             % (p[0], seg, SKETCH_ID))
    if MEASURE_ARMS:
        arms = one('SKETCH_ARMS')
        if arms:
            none = re.match(r'^none\b', arms, re.I) and concrete(arms, 3)
            measured = re.search(r'\d', arms) and re.search(r'separat|distance|gap|apart', arms, re.I) and re.search(r'shortcut|share|ratio|%', arms, re.I)
            if not (none or measured):
                F.append('SKETCH_ARMS needs the measured separation and shortcut share, or none with a reason why no arms run close (%s)' % SKETCH_ID)
    return F


def clarify_problems(text):
    F = []
    for v in entries(text, 'CLARIFIED_SCOPE'):
        p = [x.strip() for x in v.split('::')]
        if len(p) != 3 or not all(x and not re.search(r'<[^>]*>', x) and not re.search(r'\b(TODO|TBD)\b', x, re.I) for x in p):
            F.append('CLARIFIED_SCOPE must be <ambiguous request> :: <chosen referent and scope> :: <user answer or your choice> (%s)' % CLARIFY_ID)
            continue
        if re.search(r'\b(pending|guessed|assumed|no answer|awaiting)\b', p[2], re.I):
            F.append('CLARIFIED_SCOPE has no answer from the user; ask one focused question before acting (%s)' % CLARIFY_ID)
        elif not re.search(r'\b(user|your choice|delegat\w*)\b', p[2], re.I):
            F.append('CLARIFIED_SCOPE must record the user answer or the user delegation (%s)' % CLARIFY_ID)
    return F


def problems(text, required=False):
    return sketch_problems(text, required=required) + clarify_problems(text)


if __name__ == '__main__':
    rc = 0
    for p in sys.argv[1:]:
        try:
            with open(p, encoding='utf-8-sig', errors='replace') as f:
                F = problems(f.read(), required=True)
        except Exception as e:
            F = ['cannot read %s: %s' % (os.path.basename(p), e)]
        for x in F:
            print('FAIL planning_choices: ' + x)
        if not F:
            print('OK   planning_choices: ' + os.path.basename(p))
        rc |= int(bool(F))
    sys.exit(rc)
