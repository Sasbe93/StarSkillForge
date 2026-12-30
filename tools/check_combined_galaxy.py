#!/usr/bin/env python3
"""Apply all independent patches to a copy and compile every resulting Galaxy script together (GEN-GALAXY-03)."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
RULE = 'GEN-GALAXY-03'


def git_env(tmp):
    env = dict(os.environ)
    # Do not let an enclosing repository change how git apply interprets paths.
    for k in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR'):
        env.pop(k, None)
    env['GIT_CEILING_DIRECTORIES'] = os.path.dirname(os.path.abspath(tmp))
    env['LC_ALL'] = 'C'
    return env


def patch_file_paths(data):
    text = data.decode('utf-8', 'replace')
    paths = []
    for line in text.splitlines():
        if line.startswith(('--- ', '+++ ')):
            p = line[4:].split('\t')[0]
            if p != '/dev/null':
                paths.append(p)
        elif line.startswith(('rename from ', 'rename to ', 'copy from ', 'copy to ')):
            paths.append(line.split(' ', 2)[2])
        elif line.startswith('diff --git '):
            paths.extend(line[len('diff --git '):].split(' '))
    return paths


def safe_patch(data, strip):
    for p in patch_file_paths(data):
        if p.startswith(('/', '\\', '"')) or re.match(r'^[A-Za-z]:', p):
            raise ValueError('unsupported or unsafe patch path: %s' % p)
        parts = p.replace('\\', '/').split('/')
        if '..' in parts:
            raise ValueError('patch path leaves the source tree: %s' % p)


def reject_links(root):
    for base, ds, fs in os.walk(root):
        ds[:] = [d for d in ds if d != '.git']
        for n in ds + fs:
            p = os.path.join(base, n)
            if os.path.islink(p):
                raise ValueError('source tree contains a symbolic link: %s; use a self-contained source tree' % os.path.relpath(p, root))


def compile_tree(root):
    """Strictly compile each Galaxy file; return a list of errors."""
    for p in (HERE, os.path.join(HERE, 'checks'), os.path.join(HERE, 'lib')):
        if p not in sys.path:
            sys.path.insert(0, p)
    import check_mod as CM
    plax = os.environ.get('VSF_PLAXTONY') or os.path.join(ROOT, 'external', 'plaxtony', 'node_modules', 'plaxtony')
    galaxy = []
    for base, ds, fs in os.walk(root):
        ds.sort()
        for f in sorted(fs):
            if f.lower().endswith('.galaxy'):
                galaxy.append(os.path.join(base, f))
    if not galaxy:
        return ['no Galaxy scripts found in the combined source'], []
    if not os.path.isdir(plax):
        return ['Galaxy checker not installed; run python3 tools/sc2/fetch_external.py'], []
    errors, compiled = [], []
    tl, cleanup = CM._merged_triggerlibs()
    try:
        for p in galaxy:
            rel = os.path.relpath(p, root).replace(os.sep, '/')
            with open(p, 'rb') as f:
                src = f.read().decode('utf-8-sig')
            for e in CM._strict_galaxy_check(rel, src, plax, tl):
                errors.append('%s: %s' % (rel, e))
            compiled.append(rel)
    finally:
        cleanup()
    return errors, compiled


def run(base, patches, output=None, strip=1, compiler=compile_tree):
    errors = []
    try:
        base = os.path.abspath(base)
        if not os.path.isdir(base):
            raise ValueError('base is not a source directory: %s' % base)
        if not patches:
            raise ValueError('no patches were given')
        if not shutil.which('git'):
            raise ValueError('git is required to apply patches')
        reject_links(base)
        resolved = [os.path.abspath(p) for p in patches]
        if len(set(resolved)) != len(resolved):
            raise ValueError('the same patch was given more than once')
        if output:
            out = os.path.abspath(output)
            if os.path.exists(out):
                raise ValueError('output already exists: %s; choose a new directory' % out)
            if os.path.commonpath([base, out]) == base:
                raise ValueError('output must be outside the base source directory')
        with tempfile.TemporaryDirectory(prefix='combined_galaxy_') as tmp:
            work = os.path.join(tmp, 'source')
            shutil.copytree(base, work, ignore=shutil.ignore_patterns('.git'))
            env = git_env(work)
            seen = set()
            for p in resolved:
                name = os.path.basename(p)
                with open(p, 'rb') as f:
                    data = f.read()
                if not data.strip():
                    raise ValueError('%s is an empty patch' % name)
                digest = hashlib.sha256(data).hexdigest()
                if digest in seen:
                    raise ValueError('%s duplicates an earlier patch' % name)
                seen.add(digest)
                safe_patch(data, strip)
                r = subprocess.run(['git', 'apply', '-p%d' % strip, '--whitespace=nowarn', '-'],
                                   input=data, cwd=work, env=env, capture_output=True)
                if r.returncode:
                    errors.append('%s does not apply on top of the preceding patches: %s. Resolve the conflict and regenerate the patch.'
                                  % (name, r.stderr.decode('utf-8', 'replace').strip()))
                    return errors, []
                reject_links(work)
            errors, compiled = compiler(work)
            if not errors and not compiled:
                errors = ['no Galaxy scripts were compiled']
            if not errors and output:
                shutil.copytree(work, os.path.abspath(output))
            return errors, compiled
    except Exception as e:
        return ['cannot check combined patches: %s' % e], []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('base', help='directory containing the base source tree; it is never modified')
    ap.add_argument('patches', nargs='+', help='all patches, in the order in which they will be applied')
    ap.add_argument('-p', type=int, default=1, dest='strip', help='path components removed from patch paths (default 1)')
    ap.add_argument('--output', help='new directory for the combined tree; written only when every check passes')
    a = ap.parse_args(argv)
    errors, compiled = run(a.base, a.patches, a.output, a.strip)
    for e in errors:
        print('FAIL %s %s' % (RULE, e))
    if errors:
        print('Fix the combined patches before building. Do not build from separately checked patches.')
        return 1
    print('PASS %s %d patch(es) applied together; %d Galaxy script(s) compiled: %s'
          % (RULE, len(a.patches), len(compiled), ', '.join(compiled)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
