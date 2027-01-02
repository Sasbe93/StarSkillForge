#!/usr/bin/env python3
"""Self-test for the ten-part forge setup: skills, decision logic, workflows, good/bad examples, tools overview.

  python3 tools/selftest_examples.py

What it proves (all static):
  - every skills/*/SKILL.md has YAML frontmatter (name = folder, a description that says when to use it) and the
    "examples are for learning, never for copying" notice; AGENTS.md carries the notice and points to skills/
  - docs/decision-logic.md, docs/workflows.md, docs/README.md, docs/tools-overview.md exist; the tools overview is current
  - every bad case in examples/good-vs-bad/bad-*.md has bad pattern, why, correct pattern and caught-by; every check it
    names exists, every rule ID it names exists
  - every good example in good_examples.json is rebuilt and still passes the CURRENT map checks; a good example that
    fails must be moved to the bad examples with a reason (moved_to_bad: reason, case, replaced_by - all verified here)
Exit 1 on any failure. Never weaken this test to make an example pass: move the example to the bad examples instead.
"""
import os, re, sys, json, glob, shutil, subprocess, tempfile, importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'checks')); sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
NOCOPY = 'never for copying'
FAILS = []


def need(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok: FAILS.append(msg)


def read(rel):
    p = os.path.join(ROOT, rel)
    return open(p, encoding='utf8', errors='replace').read() if os.path.isfile(p) else None


def skills():
    print('skills')
    ds = sorted(d for d in glob.glob(os.path.join(ROOT, 'skills', '*')) if os.path.isdir(d))
    need(len(ds) >= 5, f'{len(ds)} skill folders')
    for d in ds:
        n = os.path.basename(d); t = read(f'skills/{n}/SKILL.md')
        if t is None: need(False, f'skills/{n}/SKILL.md missing'); continue
        m = re.match(r'---\n(.*?)\n---\n', t, re.S)
        fm = dict(re.findall(r'^(\w+):\s*(.*)$', m.group(1), re.M)) if m else {}
        need(bool(m) and fm.get('name') == n and len(fm.get('description', '')) > 60 and re.search(r'\b(use|when)\b', fm.get('description', ''), re.I),
             f'skills/{n}: frontmatter name={n!r} and a description that says when to use it')
        need(NOCOPY in t, f'skills/{n}: carries the "examples are for learning, never for copying" notice')
        bad = []
        for p in re.findall(r'`((?:docs|tools|templates|examples|skills|data|campaigns)/[A-Za-z0-9_./-]+)`', t):
            if not glob.glob(os.path.join(ROOT, p.rstrip('/'))) and '<' not in p and '*' not in p: bad.append(p)
        need(not bad, f'skills/{n}: named paths exist' + (f' (missing {bad[:4]})' if bad else ''))
    r = read('skills/README.md') or ''
    need(all(f'`{os.path.basename(d)}`' in r for d in ds), 'skills/README.md lists every skill')
    ag = read('AGENTS.md') or ''
    need('skills/' in ag and NOCOPY in ag, 'AGENTS.md points to skills/ and carries the no-copy notice')


def docs():
    print('docs')
    for f in ('docs/decision-logic.md', 'docs/workflows.md', 'docs/README.md', 'docs/tools-overview.md', 'docs/lessons.md', 'examples/good-vs-bad/README.md'):
        need(read(f) is not None, f + ' exists')
    dl = read('docs/decision-logic.md') or ''
    for s in ('Which rule wins', 'Ask the user, or proceed', 'Feedback: fix the library or rebuild the map', 'When does a FAIL block', 'What counts as proof'):
        need(s in dl, f'decision-logic.md has the section "{s}"')
    wf = read('docs/workflows.md') or ''
    for s in ('New campaign or mission', 'Learning mode', 'Test-map loop', 'ladder map'):
        need(s in wf, f'workflows.md has "{s}"')
    need('selftest_examples' in wf and 'selftest_examples' in dl, 'workflows and decision logic tell agents to re-check the good examples')
    rd = read('docs/README.md') or ''
    miss = [os.path.basename(f) for f in glob.glob(os.path.join(ROOT, 'docs', '*.md')) if os.path.basename(f) != 'README.md' and os.path.basename(f) not in rd]
    need(not miss, 'docs/README.md links every docs/*.md' + (f' (missing {miss})' if miss else ''))
    rc = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'gen_tools_overview.py'), '--check'], capture_output=True, text=True)
    need(rc.returncode == 0, 'docs/tools-overview.md is current (python3 tools/gen_tools_overview.py --write)')
    rc = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'lint_blender_addons.py'), '--selftest'], capture_output=True, text=True, cwd=ROOT)
    need(rc.returncode == 0, 'Blender add-on lint (tools/lint_blender_addons.py --selftest)' + ('' if rc.returncode == 0 else ': ' + (rc.stdout + rc.stderr).strip()[-2000:]))


def rule_ids():
    ids = set()
    for f in glob.glob(os.path.join(ROOT, 'docs', 'rules', '**', '*.md'), recursive=True):
        t = open(f, encoding='utf8').read()
        ids |= set(re.findall(r'^###\s+([A-Z0-9][A-Z0-9-]+):', t, re.M)) | set(re.findall(r'\*\*([A-Z]+(?:-[A-Z]+)*-\d+)\*\*', t))
    try: ids |= set(json.load(open(os.path.join(ROOT, 'data', 'rules.json')))['rules'])
    except Exception: pass
    return ids


def check_names():
    import checks as K
    return set(K.REGISTRY)


def cases():
    print('bad cases')
    rules = rule_ids(); checks = check_names(); seen = {}
    files = sorted(glob.glob(os.path.join(ROOT, 'examples', 'good-vs-bad', 'bad-*.md')))
    need(bool(files), f'{len(files)} bad-*.md files')
    for f in files:
        t = open(f, encoding='utf8').read(); rel = os.path.basename(f)
        need(NOCOPY in t, f'{rel}: carries the no-copy notice')
        ms = list(re.finditer(r'^###\s+(BAD-[A-Z0-9-]+):\s*(.+)$', t, re.M))
        need(len(ms) >= 5, f'{rel}: {len(ms)} cases')
        for i, m in enumerate(ms):
            cid = m.group(1); body = t[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(t)]
            need(cid not in seen, f'{cid}: unique id'); seen[cid] = rel
            for field in ('Bad pattern', 'Why it is bad', 'Correct pattern', 'Caught by'):
                need(re.search(r'\*\*' + field + r':\*\*\s*\S', body) is not None, f'{cid}: has "{field}"')
            cb = re.search(r'\*\*Caught by:\*\*\s*(.*)', body)
            names = re.findall(r'`([^`]+)`', cb.group(1)) if cb else []
            need(bool(names) or (cb and cb.group(1).lower().startswith('no check')), f'{cid}: names a check or says "no check"')
            bad = [n for n in names if n not in checks]
            need(not bad, f'{cid}: every named check exists' + (f' (missing {bad})' if bad else ''))
            rr = re.search(r'\*\*Rules:\*\*\s*(.*)', body)
            rids = re.findall(r'`([^`]+)`', rr.group(1)) if rr else []
            badr = [r for r in rids if r not in rules]
            need(not badr, f'{cid}: every named rule exists' + (f' (missing {badr})' if badr else ''))
    return seen


def load(path):
    spec = importlib.util.spec_from_file_location('ex%d' % abs(hash(path)), path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def good(case_ids):
    print('good examples (current map checks)')
    import run_all
    reg = json.load(open(os.path.join(ROOT, 'examples', 'good-vs-bad', 'good_examples.json'), encoding='utf8'))
    ids = set(); tmp = tempfile.mkdtemp(prefix='vsf_examples_')
    try:
        need(len(reg.get('good', [])) >= 1, f'{len(reg.get("good", []))} good examples registered')
        for g in reg.get('good', []):
            gid = g['id']; ids.add(gid)
            need(bool(g.get('teaches')) and gid.startswith('GOOD-'), f'{gid}: id and "teaches"')
            src = os.path.join(ROOT, g['path'])
            need(os.path.isfile(src), f'{gid}: {g["path"]} exists')
            if not os.path.isfile(src): continue
            out = os.path.join(tmp, gid, 'Example.SC2Map')
            try:
                load(src).make().build(out)
                brief = os.path.join(os.path.dirname(src), 'Design_Brief.md')
                if os.path.isfile(brief):
                    shutil.copy(brief, os.path.join(os.path.dirname(out), 'Design_Brief.md'))
                bad = [r['check'] + ': ' + r['msg'] for r in run_all.run(out, ('map',)) if r['status'] == 'FAIL']
            except Exception as e:
                bad = ['build failed: %s' % e]
            need(not bad, f'{gid}: passes the current map checks' + (f' - FAILS: {bad[:3]}; move it to the bad examples' if bad else ''))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for m in reg.get('moved_to_bad', []):
        mid = m.get('id', '?')
        need(mid not in ids, f'{mid}: a moved example is not also listed as good')
        need(len(m.get('reason', '').split()) >= 6, f'{mid}: moved with a reason')
        need(m.get('case') in case_ids, f'{mid}: bad case {m.get("case")} exists')
        need(m.get('replaced_by') in ids, f'{mid}: replacement {m.get("replaced_by")} is a registered good example')


if __name__ == '__main__':
    skills(); docs(); seen = cases(); good(seen)
    print('SELFTEST FAIL' if FAILS else 'SELFTEST PASS')
    sys.exit(1 if FAILS else 0)
