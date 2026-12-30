#!/usr/bin/env python3
"""Run or evaluate offline timelines of AI attack and retreat decisions before an in-game test (GEN-AI-SIM-01)."""
import argparse, hashlib, importlib.util, json, math, os, sys

RULE = 'GEN-AI-SIM-01'
STATES = {'gather', 'attack', 'retreat', 'defend', 'done'}
MIN_DURATION = 600.0


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def load_scripts(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for base, ds, fs in os.walk(p):
                ds.sort()
                files += [os.path.join(base, f) for f in sorted(fs) if f.lower().endswith('.galaxy')]
        else:
            files.append(p)
    if not files:
        raise ValueError('no Galaxy scripts found')
    return files


def simulate(adapter_path, scripts, duration=600.0, step=6.0):
    """Run an adapter whose decisions are read from, or anchored to, the current Galaxy scripts."""
    spec = importlib.util.spec_from_file_location('ai_timeline_adapter', adapter_path)
    if spec is None or spec.loader is None:
        raise ValueError('cannot load simulation adapter: %s' % adapter_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    texts = []
    for p in scripts:
        with open(p, encoding='utf-8-sig') as f:
            texts.append(f.read())
    source = '\n'.join(texts)
    anchors = getattr(mod, 'ANCHORS', None)
    if not anchors or not all(isinstance(a, str) and a.strip() for a in anchors):
        raise ValueError('simulation adapter must define ANCHORS: the decision statements of the Galaxy script it models')
    missing = [a for a in anchors if a not in source]
    if missing:
        raise ValueError('simulation adapter is out of date; Galaxy source does not contain: ' + ' | '.join(missing))
    scenarios = []
    definitions = mod.SCENARIOS
    for definition in definitions:
        name, kind = definition['name'], definition['kind']
        state = mod.create(definition, source)
        samples = []
        n = int(math.floor(duration / step))
        times = [i * step for i in range(n + 1)]
        if times[-1] < duration:
            times.append(duration)
        previous = 0.0
        for t in times:
            result = mod.step(state, t, t - previous)
            previous = t
            sample = dict(result)
            sample['t'] = t
            samples.append(sample)
        scenarios.append(dict(name=name, kind=kind, duration=duration, samples=samples))
    return dict(scripts={os.path.basename(p): sha256(p) for p in scripts}, scenarios=scenarios)


def evaluate(trace, scripts=None, max_idle=120.0, max_gap=30.0):
    errors = []
    if not isinstance(trace, dict) or not isinstance(trace.get('scenarios'), list):
        return ['trace must be an object with a scenarios list']
    if scripts is not None:
        expected = {os.path.basename(p): sha256(p) for p in scripts}
        if len(expected) != len(scripts):
            errors.append('script file names must be unique')
        if trace.get('scripts') != expected:
            errors.append('trace does not match the current Galaxy scripts; run the simulation again on the current source')
    scenarios = trace['scenarios']
    kinds = {s.get('kind') for s in scenarios if isinstance(s, dict)}
    for kind in ('superior', 'inferior'):
        if kind not in kinds:
            errors.append('missing %s scenario; simulate both a superior army and an inferior army facing an overwhelming enemy' % kind)
    for index, sc in enumerate(scenarios):
        if not isinstance(sc, dict):
            errors.append('scenario %d is not an object' % index)
            continue
        name = str(sc.get('name') or 'scenario %d' % index)
        kind = sc.get('kind')
        if kind not in ('superior', 'inferior'):
            errors.append('%s: unknown scenario kind %r' % (name, kind))
            continue
        duration = sc.get('duration')
        samples = sc.get('samples')
        if not number(duration) or duration < MIN_DURATION:
            errors.append('%s: duration must be at least %d seconds' % (name, MIN_DURATION))
            continue
        if not isinstance(samples, list) or len(samples) < 2:
            errors.append('%s: timeline has fewer than two samples' % name)
            continue
        bad = False
        previous = None
        for i, s in enumerate(samples):
            if (not isinstance(s, dict) or not number(s.get('t')) or s.get('state') not in STATES
                    or not isinstance(s.get('targets_destroyed'), int) or isinstance(s.get('targets_destroyed'), bool)
                    or s.get('targets_destroyed') < 0):
                errors.append('%s: invalid sample %d; each sample needs t, state (%s) and targets_destroyed'
                              % (name, i, ', '.join(sorted(STATES))))
                bad = True
                break
            if previous is None:
                if s['t'] != 0:
                    errors.append('%s: timeline must start at t=0' % name)
                    bad = True
                    break
            else:
                gap = s['t'] - previous['t']
                if gap <= 0 or gap > max_gap:
                    errors.append('%s: sample %d has an invalid time gap of %s seconds' % (name, i, gap))
                    bad = True
                    break
                if s['targets_destroyed'] < previous['targets_destroyed']:
                    errors.append('%s: targets_destroyed decreases at t=%s' % (name, s['t']))
                    bad = True
                    break
            previous = s
        if bad:
            continue
        if samples[-1]['t'] != duration:
            errors.append('%s: timeline ends at %s, expected %s seconds' % (name, samples[-1]['t'], duration))
            continue

        retreats = 0
        attacks = 0
        prev_state = None
        idle_since = None
        stalled = False
        for s in samples:
            state = s['state']
            if state == 'retreat' and prev_state != 'retreat':
                retreats += 1
            if state == 'attack' and prev_state != 'attack':
                attacks += 1
            prev_state = state
            if state in ('gather', 'retreat', 'defend'):
                if idle_since is None:
                    idle_since = s['t']
                elif s['t'] - idle_since > max_idle and not stalled:
                    errors.append('%s: AI stayed without attacking from %ss to more than %ss (limit %ss); fix the gathering or retreat logic'
                                  % (name, int(idle_since), int(s['t']), int(max_idle)))
                    stalled = True
            else:
                idle_since = None
                stalled = False
        destroyed = samples[-1]['targets_destroyed'] - samples[0]['targets_destroyed']
        if kind == 'superior':
            if retreats:
                errors.append('%s: superior army retreated %d time(s); compare the strength of the whole attacking wave with the enemy' % (name, retreats))
            if not attacks:
                errors.append('%s: superior army never launched an attack' % name)
            if destroyed < 1:
                errors.append('%s: superior army destroyed no target during the timeline' % name)
        elif kind == 'inferior' and retreats < 1:
            errors.append('%s: inferior army never retreated from an overwhelming enemy; the simulation must retain justified retreats' % name)
    return errors


def summary(trace):
    rows = []
    for sc in trace.get('scenarios', []):
        samples = sc.get('samples', []) if isinstance(sc, dict) else []
        if not samples:
            continue
        try:
            retreats = sum(1 for i, s in enumerate(samples)
                           if s['state'] == 'retreat' and (i == 0 or samples[i - 1]['state'] != 'retreat'))
            rows.append('%s: %d retreat(s), %d target(s) destroyed, %ss'
                        % (sc.get('name'), retreats, samples[-1]['targets_destroyed'] - samples[0]['targets_destroyed'], sc.get('duration')))
        except (KeyError, TypeError):
            continue
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        epilog='The adapter defines SCENARIOS, ANCHORS, create(scenario, source) and step(state, t, dt), '
               'which returns {"state": ..., "targets_destroyed": ...}.')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--simulate', metavar='ADAPTER', help='Python adapter that models the current AI decisions')
    g.add_argument('--trace', metavar='JSON', help='previously recorded simulation timeline')
    ap.add_argument('--script', nargs='+', required=True, help='current Galaxy files or a directory containing them')
    ap.add_argument('--write-trace', metavar='JSON', help='save the simulated timeline')
    ap.add_argument('--max-idle', type=float, default=120.0, help='longest allowed non-attacking period in seconds (default 120)')
    a = ap.parse_args(argv)
    try:
        if not number(a.max_idle) or a.max_idle <= 0:
            raise ValueError('--max-idle must be positive')
        scripts = load_scripts(a.script)
        if a.simulate:
            trace = simulate(a.simulate, scripts)
        else:
            with open(a.trace, encoding='utf-8') as f:
                trace = json.load(f)
        errors = evaluate(trace, scripts, a.max_idle)
        if a.write_trace:
            with open(a.write_trace, 'w', encoding='utf-8') as f:
                json.dump(trace, f, indent=2)
        for row in summary(trace) if isinstance(trace, dict) else []:
            print(row)
    except Exception as e:
        errors = ['cannot evaluate AI timeline: %s' % e]
    for e in errors:
        print('FAIL %s %s' % (RULE, e))
    if not errors:
        print('PASS %s offline AI timelines (not proof of in-game behaviour)' % RULE)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
