"""Lint Blender scripts for add-ons enabled without checking the result and stopping on failure.

  python3 tools/lint_blender_addons.py [file or folder ...]
  python3 tools/lint_blender_addons.py --selftest

Without arguments, scans the Python files and the Python code blocks of Markdown files in this repository.
Pure Python; Blender is not needed. Exit 0 = no finding, 1 = unchecked add-on enable or unreadable input.
Static check only: it does not prove that an add-on loads."""
import ast
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SKIP = {'.git', '__pycache__', 'external', 'output', 'node_modules', '.venv'}


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    else:
        return ''
    return '.'.join(reversed(parts))


def aliases(tree):
    modules = {'addon_utils'}
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name == 'addon_utils':
                    modules.add(a.asname or a.name)
        elif isinstance(n, ast.ImportFrom) and n.module == 'addon_utils':
            for a in n.names:
                if a.name == 'enable':
                    names.add(a.asname or a.name)
    return {m + '.enable' for m in modules} | names


def is_enable(call, known):
    if not isinstance(call, ast.Call):
        return False
    name = dotted(call.func)
    return name in known or name.endswith('ops.preferences.addon_enable')


def exits(stmts):
    """True if the block stops: a raise, return or exit call is among its direct statements."""
    for s in stmts:
        if isinstance(s, (ast.Raise, ast.Return)):
            return True
        if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call):
            if dotted(s.value.func) in {'sys.exit', 'os._exit', 'exit', 'quit'}:
                return True
    return False


def checks(stmt, var):
    if not isinstance(stmt, ast.If):
        return False
    used = {n.id for n in ast.walk(stmt.test) if isinstance(n, ast.Name)}
    return var in used and exits(stmt.body)


def failing_inline(stmt, known):
    if not isinstance(stmt, ast.If) or not exits(stmt.body):
        return []
    t = stmt.test
    if isinstance(t, ast.Compare) and len(t.ops) == 1 and isinstance(t.ops[0], ast.Is) \
            and isinstance(t.comparators[0], ast.Constant) and t.comparators[0].value is None and is_enable(t.left, known):
        return [t.left]
    return []


def uses(node, var):
    return any(isinstance(n, ast.Name) and n.id == var for n in ast.walk(node))


def assigns(node, var):
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)) and n.id == var:
            return True
    return False


def lint_source(src):
    tree = ast.parse(src)
    known = aliases(tree)
    good = set()
    for parent in ast.walk(tree):
        for field in ('body', 'orelse', 'finalbody'):
            block = getattr(parent, field, None)
            if not isinstance(block, list):
                continue
            for i, st in enumerate(block):
                for c in failing_inline(st, known):
                    good.add(id(c))
                target = value = None
                if isinstance(st, ast.Assign) and len(st.targets) == 1:
                    target, value = st.targets[0], st.value
                elif isinstance(st, ast.AnnAssign):
                    target, value = st.target, st.value
                if isinstance(st, ast.Try) and st.body and not st.finalbody:
                    last = st.body[-1]
                    if isinstance(last, ast.Assign) and len(last.targets) == 1 and isinstance(last.targets[0], ast.Name) \
                            and is_enable(last.value, known):
                        var = last.targets[0].id
                        handlers_ok = all(exits(h.body) or (
                            len(h.body) >= 1 and isinstance(h.body[-1], ast.Assign)
                            and len(h.body[-1].targets) == 1 and dotted(h.body[-1].targets[0]) == var
                            and isinstance(h.body[-1].value, ast.Constant) and h.body[-1].value.value is None
                        ) for h in st.handlers)
                        if handlers_ok and not st.orelse and i + 1 < len(block) and checks(block[i + 1], var):
                            good.add(id(last.value))
                if isinstance(target, ast.Name) and is_enable(value, known):
                    for nxt in block[i + 1:]:
                        if checks(nxt, target.id):
                            good.add(id(value))
                            break
                        # Another add-on may be enabled in between; it needs its own check.
                        if isinstance(nxt, ast.Assign) and len(nxt.targets) == 1 and is_enable(nxt.value, known) \
                                and not assigns(nxt.targets[0], target.id) and not uses(nxt.value, target.id):
                            continue
                        break
    return sorted(n.lineno for n in ast.walk(tree) if is_enable(n, known) and id(n) not in good)


FENCE = re.compile(r'^\s*([' + chr(96) + r'~]{3,})\s*([\w+-]*)')


def blocks(path, src):
    if path.endswith('.py'):
        return [(src, 0)]
    out = []
    cur = None
    fence = ''
    lang = ''
    start = 0
    indent = 0
    for i, line in enumerate(src.splitlines()):
        m = FENCE.match(line)
        if cur is None:
            if m:
                cur = []
                fence = m.group(1)
                lang = m.group(2).lower()
                start = i + 1
                indent = len(line) - len(line.lstrip())
        else:
            if m and m.group(1).startswith(fence) and not m.group(2):
                if lang in ('py', 'python', 'python3'):
                    out.append(('\n'.join(l[indent:] if not l[:indent].strip() else l for l in cur), start))
                cur = None
            else:
                cur.append(line)
    return out


RELEVANT = re.compile(r'addon_utils|addon_enable')


def collect(args):
    if not args:
        try:
            r = subprocess.run(['git', '-C', ROOT, 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
                               capture_output=True, check=True)
            files = [os.path.join(ROOT, p) for p in r.stdout.decode('utf8').split('\0') if p]
            return sorted({p for p in files if p.endswith(('.py', '.md')) and os.path.isfile(p)
                           and os.path.relpath(p, ROOT).split(os.sep)[0] not in SKIP})
        except (OSError, subprocess.CalledProcessError):
            args = [ROOT]
    files = []
    for a in args:
        if os.path.isdir(a):
            for d, dirs, fs in os.walk(a):
                dirs[:] = sorted(x for x in dirs if x not in SKIP)
                files += [os.path.join(d, f) for f in sorted(fs) if f.endswith(('.py', '.md'))]
        else:
            files.append(a)
    return sorted(set(files))


BAD = [
    "import addon_utils\naddon_utils.enable('x')\n",
    "import addon_utils\ntry:\n addon_utils.enable('x')\nexcept Exception:\n pass\n",
    "import addon_utils as au\nau.enable('x')\n",
    "from addon_utils import enable as en\nen('x')\n",
    "import bpy\nbpy.ops.preferences.addon_enable(module='x')\n",
    "import addon_utils\nm = addon_utils.enable('x')\nprint(m)\n",
    "import addon_utils\nm = addon_utils.enable('x')\nif m is None:\n print('warning')\n",
    "import addon_utils\nm = addon_utils.enable('x')\nm = object()\nif m is None:\n raise RuntimeError()\n",
    "import addon_utils\nm = addon_utils.enable('x')\nwork()\nif m is None:\n raise RuntimeError()\n",
    "import addon_utils\ntry:\n m = addon_utils.enable('x')\nexcept Exception:\n pass\nif m is None:\n raise RuntimeError()\n",
]
GOOD = [
    "import addon_utils\nm = addon_utils.enable('x', default_set=False)\nif m is None:\n raise RuntimeError('missing')\n",
    "import addon_utils\ndef f():\n if addon_utils.enable('x') is None:\n  return 1\n",
    "import addon_utils\ndef f():\n try:\n  m = addon_utils.enable('x')\n except Exception:\n  m = None\n if m is None:\n  return 1\n",
    "import sys, bpy\nr = bpy.ops.preferences.addon_enable(module='x')\nif 'FINISHED' not in r:\n sys.exit(1)\n",
    "# addon_utils.enable('x')\ns = \"addon_utils.enable('x')\"\n",
]


def selftest():
    ok = True
    for s in BAD:
        if not lint_source(s):
            ok = False
            print('FAIL bad fixture passed:', repr(s))
    for s in GOOD:
        if lint_source(s):
            ok = False
            print('FAIL good fixture failed:', repr(s))
    fence = chr(96) * 3
    md = '# Doc\n\n' + fence + 'python\n' + BAD[0] + fence + '\n'
    found = [line + off for src, off in blocks('doc.md', md) for line in lint_source(src)]
    if found != [5]:
        ok = False
        print('FAIL Markdown fixture:', found)
    print('SELFTEST', 'PASS' if ok else 'FAIL', '(%d fixtures)' % (len(BAD) + len(GOOD) + 1))
    return 0 if ok else 1


def main(argv):
    if argv in (['-h'], ['--help']):
        print(__doc__)
        return 0
    args = [a for a in argv if a != '--selftest']
    st = selftest() if '--selftest' in argv else 0
    findings = 0
    files = collect(args)
    for p in files:
        rel = os.path.relpath(os.path.abspath(p), ROOT).replace(os.sep, '/')
        shown = p if rel.startswith('..') else rel
        try:
            with open(p, encoding='utf8', errors='replace') as fh:
                src = fh.read()
        except OSError as e:
            print('FAIL %s: %s' % (shown, e))
            findings += 1
            continue
        if not RELEVANT.search(src):
            continue
        for code, off in blocks(p, src):
            if not RELEVANT.search(code):
                continue
            try:
                lines = lint_source(code)
            except SyntaxError as e:
                print('FAIL %s:%d: cannot parse file that mentions add-on loading: %s' % (shown, (e.lineno or 1) + off, e.msg))
                findings += 1
                continue
            for line in lines:
                print('FAIL %s:%d: add-on enabled without an immediate check that stops on failure' % (shown, line + off))
                findings += 1
    print('BLENDER ADDON LINT', 'FAIL' if findings or st else 'PASS', '(%d files, %d findings)' % (len(files), findings))
    return 1 if findings or st else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
