"""Design brief gate (gate:design_brief): the design note states the mission's brief in checkable lines.

Required lines (templates/Design_Note_template.md):
  TARGET_DURATION: <Normal minutes> :: ...                    (planned length; a number of minutes)
  POWER_BUDGET: <player start force and income> :: <enemy force, bases and income> :: <why the enemy is a challenge>
  FIRST_CONTACT: <time> :: <what the first fight is> :: objective <earliest time the first main objective can be done>
  VARIETY: <what is new compared with the previous mission> :: <mission type, start, tileset or mechanic that differs>
  SYSTEM_VALUE: <system or key building> :: <decision> :: <benefit> :: <if ignored>
  RESCUE_BUDGET: <total count> :: <total value> :: <why that many>
  CHOICE_INTEGRITY: <choice or twist> :: <bypassable? yes/no and how> :: <intended? dialogue/quest match?>
  MAIN_BASE_RESERVE: <total resource number> :: <breakdown and why that number>
FAIL when a line is missing, still holds a template placeholder ('<...>'), has fewer than 4 words of its own, or when
the first contact comes at or after the earliest objective completion (the player finishes the objective without a
fight). A deliberate late first contact needs 'FIRST_CONTACT_LATE_OK: <reason of 4+ words>'.
  python3 tools/lib/design_brief.py Design_Note_X.md        (prints the problems; exit 1 if any)
"""
import re, sys

LINES = {
    'TARGET_DURATION': 'planned length in minutes and a time budget per objective',
    'POWER_BUDGET': 'player start force and income vs enemy force, bases and income',
    'FIRST_CONTACT': 'time of the first fight and the earliest objective completion',
    'VARIETY': 'what is new compared with the previous mission',
    'SYSTEM_VALUE': 'per offered system/key building: decision, concrete benefit, and cost of ignoring it',
    'RESCUE_BUDGET': 'total rescuable unit count, total value, and why that many (or 0 :: none :: reason)',
    'CHOICE_INTEGRITY': 'per twist or claimed choice: whether it is bypassable and whether dialogue/quest agree',
    'MAIN_BASE_RESERVE': 'explicit total main-base resource reserve number and why that number',
}
TIME = re.compile(r'(\d+):(\d\d)\b|(\d+(?:\.\d+)?)\s*(s|sec|seconds|min|minutes)\b', re.I)


def seconds(text):
    m = TIME.search(text or '')
    if not m: return None
    if m.group(1): return int(m.group(1)) * 60 + int(m.group(2))
    v = float(m.group(3)); return v * 60 if m.group(4).lower().startswith('m') else v


def line(text, key):
    m = re.search(r'^\s*' + key + r':\s*(.*)$', text or '', re.M)
    return None if m is None else m.group(1).strip()


def problems(text):
    P = []
    for k, what in LINES.items():
        v = line(text, k)
        if v is None: P.append(f'design brief lacks {k}: ({what})'); continue
        if re.search(r'<[^>\n]{1,60}>', v): P.append(f'design brief {k} still has a template placeholder: {v[:80]!r}'); continue
        if len(re.findall(r"[A-Za-z][\w'-]+", v)) < 4: P.append(f'design brief {k} is too thin (4+ words): {v[:80]!r}')
    d = line(text, 'TARGET_DURATION')
    if d and not re.search(r'\d', d): P.append('design brief TARGET_DURATION has no number of minutes')
    rb = line(text, 'RESCUE_BUDGET')
    if rb and not re.search(r'\d', rb.split('::')[0]):
        P.append('design brief RESCUE_BUDGET must start with an explicit total count number')
    mb = line(text, 'MAIN_BASE_RESERVE')
    if mb and not re.search(r'\d', mb.split('::')[0]):
        P.append('design brief MAIN_BASE_RESERVE must start with an explicit total resource number')
    fc = line(text, 'FIRST_CONTACT')
    if fc and not re.search(r'<', fc):
        parts = [p.strip() for p in fc.split('::')]
        t_contact = seconds(parts[0])
        obj = next((p for p in parts[1:] if re.match(r'objective\b', p, re.I)), None)
        t_obj = seconds(obj) if obj else None
        if t_contact is None: P.append('design brief FIRST_CONTACT must start with a time (e.g. 2:30 or 150 s)')
        elif t_obj is None: P.append("design brief FIRST_CONTACT needs ':: objective <earliest completion time>'")
        elif t_contact >= t_obj:
            late = line(text, 'FIRST_CONTACT_LATE_OK')
            if not late or len(re.findall(r"[A-Za-z][\w'-]+", late)) < 4 or '<' in late:
                P.append(f'first contact at {int(t_contact)} s comes at or after the earliest objective completion '
                         f'({int(t_obj)} s): the objective can be done without a fight (redesign, or FIRST_CONTACT_LATE_OK: <reason>)')
    return P


if __name__ == '__main__':
    if len(sys.argv) < 2: print(__doc__); sys.exit(2)
    pr = problems(open(sys.argv[1], encoding='utf8', errors='replace').read())
    for p in pr: print('FAIL', p)
    print('RESULT design_brief:', 'OK' if not pr else f'{len(pr)} problem(s)'); sys.exit(1 if pr else 0)
