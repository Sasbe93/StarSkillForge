#!/usr/bin/env python3
"""Selftest for recorded sketch choices and clarifications in delivered design notes."""
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tools', 'lib')]
import planning_choices as PC

FAILS = []

def case(name, text, expected, required=True):
    got = PC.problems(text, required=required)
    good = len(got) == len(expected) and all(any(e in g for g in got) for e in expected)
    print(('ok   ' if good else 'FAIL ') + name)
    if not good:
        print('     ', got)
        FAILS.append(name)

SKETCH = [
 'SKETCH_CHOICE: sketch :: the user approved the western valley sketch before building',
 'SKETCH_LEGEND: walls = ###; elevation = 1 or 2; impassable water = ~~~; shallow walkable water = ...; gorges = ===; ramps = ///',
 'SKETCH_LAYOUT: main route = west to east; choices and shortcuts = northern ford; chambers = western camp and eastern hall; objectives and gates = eastern hall and central gate',
 'SKETCH_EXTRAS: none',
 'SKETCH_ROUTE: main :: open ground > ramp over cliff > plateau',
 'SKETCH_ROUTE: northern shortcut :: open ground > shallow water > open ground',
]
if PC.MEASURE_ARMS:
    SKETCH.append('SKETCH_ARMS: separation 8 cells; shortcut saves 25% of the route')

def sketch(replace=None, drop=None):
    out = []
    for l in SKETCH:
        key = l.split(':', 1)[0]
        if key == drop:
            continue
        if replace and key in replace:
            l = replace[key]
        out.append(l)
    return '\n'.join(out)

def main():
    direct = 'SKETCH_CHOICE: direct :: the user declined a sketch and chose a direct build'
    case('direct build needs no sketch', direct, [])
    case('missing recorded choice fails', '', ['SKETCH_CHOICE is missing'])
    case('missing choice is optional where no brief is required', '', [], required=False)
    case('delegated direct build', 'SKETCH_CHOICE: delegated-direct :: simple single route with low layout risk', [])
    case('delegation without layout risk', 'SKETCH_CHOICE: delegated-direct :: the agent started building immediately', ['must explain the layout risk'])
    case('existing map repair', 'SKETCH_CHOICE: existing :: existing map; only its broken opening trigger was repaired', [])
    case('unanswered offer', 'SKETCH_CHOICE: pending :: waiting for the user to answer', ['must start with'])
    case('placeholder choice', 'SKETCH_CHOICE: <direct|sketch> :: <reason>', ['must start with'])
    case('choice without explanation', 'SKETCH_CHOICE: direct', ['needs a concrete explanation'])
    case('duplicate choice', direct + '\n' + direct, ['more than once'])
    case('approved sketch passes', sketch(), [])
    case('delegated approved sketch passes', sketch({'SKETCH_CHOICE': 'SKETCH_CHOICE: delegated-sketch :: several branches increase layout risk; the user approved the sketch'}), [])
    case('unapproved sketch fails', sketch({'SKETCH_CHOICE': 'SKETCH_CHOICE: sketch :: the user has not approved this sketch'}), ['no recorded user approval'])
    case('missing legend part fails', sketch({'SKETCH_LEGEND': 'SKETCH_LEGEND: walls = ###; elevation = 1 or 2; impassable water = ~~~; gorges = ===; ramps = ///'}), ['shallow/walkable water'])
    case('missing layout part fails', sketch({'SKETCH_LAYOUT': 'SKETCH_LAYOUT: main route = west to east; choices and shortcuts = none; chambers = western camp'}), ['objectives/gates'])
    case('missing separate extras fails', sketch(drop='SKETCH_EXTRAS'), ['SKETCH_EXTRAS is required'])
    case('route across deep water fails', sketch({'SKETCH_ROUTE': 'SKETCH_ROUTE: main :: open ground > deep water > open ground'}), ['crosses impassable terrain', 'crosses impassable terrain'])
    case('route across a gorge fails', '\n'.join(l for l in SKETCH if not l.startswith('SKETCH_ROUTE')) + '\nSKETCH_ROUTE: main :: open ground > gorge > open ground', ['crosses impassable terrain'])
    case('bridge across a gorge passes', '\n'.join(l for l in SKETCH if not l.startswith('SKETCH_ROUTE')) + '\nSKETCH_ROUTE: main :: open ground > bridge across gorge > open ground', [])
    case('no route fails', sketch(drop='SKETCH_ROUTE'), ['SKETCH_ROUTE is required'])
    if PC.MEASURE_ARMS:
        case('unmeasured route arms fail', sketch({'SKETCH_ARMS': 'SKETCH_ARMS: the two arms are close together'}), ['SKETCH_ARMS needs'])
        case('map without close arms passes', sketch({'SKETCH_ARMS': 'SKETCH_ARMS: none, the map has a single main route'}), [])
    case('user clarification passes', direct + '\nCLARIFIED_SCOPE: fix this one :: only variant B of the current mission :: user selected variant B', [])
    case('delegated clarification passes', direct + '\nCLARIFIED_SCOPE: which sketch :: the second layout sketch :: user chose your choice', [])
    case('guessed clarification fails', direct + '\nCLARIFIED_SCOPE: fix this one :: every mission :: guessed by the agent', ['no answer'])
    case('incomplete clarification fails', direct + '\nCLARIFIED_SCOPE: fix this one :: the current mission', ['CLARIFIED_SCOPE must be'])
    case('hints and comments are ignored', direct + '\n> SKETCH_CHOICE: <direct|sketch>\n<!--\nCLARIFIED_SCOPE: <request>\n-->', [])

    with tempfile.TemporaryDirectory(prefix='planning_choices_') as d:
        mp = os.path.join(d, 'Fixture.' + ('scx' if os.path.isdir(os.path.join(ROOT, 'tools', 'bw')) else 'w3x'))
        note = os.path.join(d, 'Design_Note_Fixture.md')
        other = os.path.join(d, 'Alternate.md')
        if os.path.isfile(os.path.join(ROOT, 'tools', 'checks', 'checks_planning.py')):
            sys.path.insert(0, os.path.join(ROOT, 'tools', 'checks'))
            import checks_planning as CP
            class Context:
                kind = 'mission'
                def text(self, name):
                    path = os.path.join(d, name)
                    return open(path, encoding='utf8').read() if os.path.isfile(path) else None
            def run(sketch_text, clarify_text=None):
                with open(os.path.join(d, 'Design_Brief.md'), 'w', encoding='utf8') as f:
                    f.write(sketch_text + ('\n' + clarify_text if clarify_text else ''))
            for label, content, want in [
                ('StarCraft delivery accepts direct build', direct, []),
                ('StarCraft delivery rejects missing choice', '', ['sketch_choice']),
                ('StarCraft delivery rejects guessed scope', direct + '\nCLARIFIED_SCOPE: fix it :: all maps :: guessed', ['clarified_scope']),
            ]:
                run(content)
                failed = [n for n in ('sketch_choice', 'clarified_scope') if any(s == 'FAIL' for s, _ in getattr(CP, n)(Context()))]
                good = failed == want
                print(('ok   ' if good else 'FAIL ') + label)
                if not good:
                    print('     ', failed)
                    FAILS.append(label)
            return
        import deliver
        cases = [
            ('delivery accepts direct build', direct, None, False, False),
            ('delivery rejects missing choice', 'A note without a choice', None, False, True),
            ('delivery reads explicit alternate note', direct, 'A note without a choice', False, True),
            ('delivery rejects guessed clarification', direct + '\nCLARIFIED_SCOPE: fix it :: all maps :: guessed', None, False, True),
            ('ranked delivery checks its own note', 'A note without a choice', None, True, True),
            ('ranked delivery accepts direct build', direct, None, True, False),
        ]
        for label, content, explicit, ranked, fail in cases:
            with open(note, 'w', encoding='utf8') as f:
                f.write(content + '\n')
            if explicit is not None:
                with open(other, 'w', encoding='utf8') as f:
                    f.write(explicit + '\n')
            rep = {'checks': {}, 'problems': []}
            deliver.planning_choices(mp, other if explicit is not None else None, rep, ranked=ranked)
            good = bool(rep['problems']) == fail and rep['checks']['planning_choices']['status'] == ('FAIL' if fail else 'OK')
            good = good and not any('crashed' in x for x in rep['problems'])
            print(('ok   ' if good else 'FAIL ') + label)
            if not good:
                print('     ', rep)
                FAILS.append(label)
        os.remove(note)
        rep = {'checks': {}, 'problems': []}
        deliver.planning_choices(mp, None, rep, ranked=True)
        good = not rep['problems']
        print(('ok   ' if good else 'FAIL ') + 'ranked delivery without a design note remains possible')
        if not good:
            FAILS.append('ranked without note')

if __name__ == '__main__':
    main()
    print('SELFTEST', 'FAIL' if FAILS else 'PASS', len(FAILS))
    sys.exit(1 if FAILS else 0)
