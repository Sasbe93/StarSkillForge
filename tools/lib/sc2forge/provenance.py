"""Provenance record for StarSkillForge maps (docs/provenance.md).

The ledger is a sidecar `<map>.provenance.json` (git-ignored). The builder embeds the same record in the map as
`StarSkillForge\\provenance.json`. Human edits (map changed outside our tools) are kept in a separate list.
"""
import os, json, hashlib, datetime, re

FORMAT = 'starskillforge-provenance/1'
PLACEHOLDER_MODELS = {'', 'model', 'ai', 'llm', 'gpt', 'claude', 'gemini', 'grok', 'copilot', 'cursor', 'best',
                      'latest', 'default', 'auto', 'n/a', 'na', 'none', 'tbd', '?', 'unknown-model', 'the model',
                      'some model', 'my model', 'assistant'}

def repo_root():
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

def tool_version():
    try: return open(os.path.join(repo_root(), 'VERSION')).read().strip()
    except OSError: return 'unknown'

def model_name_problem(model):
    """Return a reason string when the model name is not an honest exact id, else None."""
    m = (model or '').strip()
    if m.lower() == 'unknown': return None
    if m.lower() in PLACEHOLDER_MODELS: return 'placeholder model name %r (write the exact model id or "unknown")' % m
    if not re.search(r'\d', m): return 'model name %r has no version; write the exact model id or "unknown"' % m
    if len(m) > 80: return 'model name too long'
    return None

def ledger_path(map_path): return map_path + '.provenance.json'
def now(): return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

def load(map_path):
    p = ledger_path(map_path)
    if os.path.exists(p): return json.load(open(p))
    return {'format': FORMAT, 'game': 'StarCraft II', 'map': os.path.basename(map_path), 'prompts': [], 'builds': [], 'human_edits': []}

def save(map_path, rec):
    os.makedirs(os.path.dirname(os.path.abspath(map_path)), exist_ok=True)
    rec['summary'] = {'prompt_count': len(rec['prompts']), 'build_count': len(rec['builds']),
                      'human_edit_count': len(rec['human_edits']),
                      'agents': sorted({p['agent'] for p in rec['prompts']}), 'models': sorted({p['model'] for p in rec['prompts']})}
    json.dump(rec, open(ledger_path(map_path), 'w'), indent=1)

def add_prompt(map_path, text, agent, agent_version, model, model_version=None, redact=False):
    prob = model_name_problem(model)
    if prob: raise ValueError(prob)
    if not agent or not agent.strip(): raise ValueError('agent required')
    rec = load(map_path)
    e = {'n': len(rec['prompts']) + 1, 'time': now(), 'agent': agent, 'agent_version': agent_version or 'unknown',
         'model': model, 'model_version': model_version or 'unknown', 'tool_version': tool_version(),
         'text_sha256': hashlib.sha256(text.encode()).hexdigest(), 'text': None if redact else text}
    rec['prompts'].append(e); save(map_path, rec); return e

def file_hash(path): return hashlib.sha256(open(path, 'rb').read()).hexdigest()

def record_build(map_path, script):
    rec = load(map_path)
    rec['builds'].append({'time': now(), 'tool_version': tool_version(), 'script': os.path.basename(script),
                          'map_sha256': file_hash(map_path) if os.path.exists(map_path) else None})
    save(map_path, rec); return rec

def embedded_json(map_path):
    rec = load(map_path); rec = dict(rec); return json.dumps(rec, indent=1).encode()

def check_human_edit(map_path, record=False):
    rec = load(map_path)
    if not rec['builds'] or not os.path.exists(map_path): return None
    last = rec['builds'][-1].get('map_sha256'); cur = file_hash(map_path)
    if last and cur != last and not any(h.get('map_sha256') == cur for h in rec['human_edits']):
        if record:
            rec['human_edits'].append({'time': now(), 'map_sha256': cur, 'summary': 'map changed outside StarSkillForge tools'})
            save(map_path, rec)
        return cur
    return None

def verify(map_path):
    """Return list of FAIL strings."""
    fails = []
    if not os.path.exists(ledger_path(map_path)): return ['no provenance record (%s)' % ledger_path(map_path)]
    rec = load(map_path)
    if not rec['prompts']: fails.append('no prompt logged (tools/provenance.py add-prompt)')
    if not rec['builds']: fails.append('no build recorded; build with tools/build.py')
    for p in rec['prompts']:
        prob = model_name_problem(p.get('model'))
        if prob: fails.append('prompt %s: %s' % (p.get('n'), prob))
        if not p.get('agent'): fails.append('prompt %s: no agent' % p.get('n'))
    he = check_human_edit(map_path)
    if he: fails.append('map changed after the last build and the human edit is not recorded (run tools/provenance.py check MAP --record)')
    return fails
