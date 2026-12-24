#!/usr/bin/env python3
"""Log prompts and read the provenance record of StarSkillForge maps (docs/provenance.md).

  python3 tools/provenance.py add-prompt --map output/X/X.SC2Map --agent "Claude Code" --agent-version 2.1 \
      --model claude-opus-4-1 --text-file prompt.txt       (--redact keeps only a hash of the text)
  python3 tools/provenance.py show MAP
  python3 tools/provenance.py check MAP [--record]     detect and record human (editor) edits
  python3 tools/provenance.py verify MAP               exit 1 on any problem
"""
import os, sys, json, argparse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib'))
from sc2forge import provenance as P

def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('add-prompt'); a.add_argument('--map', required=True); a.add_argument('--agent', required=True)
    a.add_argument('--agent-version'); a.add_argument('--model', required=True); a.add_argument('--model-version')
    g = a.add_mutually_exclusive_group(required=True); g.add_argument('--text'); g.add_argument('--text-file')
    a.add_argument('--redact', action='store_true')
    for c in ('show', 'verify'): sp.add_parser(c).add_argument('map')
    c = sp.add_parser('check'); c.add_argument('map'); c.add_argument('--record', action='store_true')
    x = ap.parse_args()
    if x.cmd == 'add-prompt':
        text = open(x.text_file, encoding='utf8').read() if x.text_file else x.text
        if not text.strip(): sys.exit('empty prompt')
        try: e = P.add_prompt(x.map, text, x.agent, x.agent_version, x.model, x.model_version, x.redact)
        except ValueError as err: sys.exit('add-prompt refused: %s' % err)
        print('logged prompt #%d for %s' % (e['n'], x.map))
    elif x.cmd == 'show':
        print(json.dumps(P.load(x.map), indent=1))
    elif x.cmd == 'check':
        h = P.check_human_edit(x.map, record=x.record)
        print('human edit detected%s' % (' and recorded' if x.record else ' (use --record)') if h else 'no human edit since last build')
    elif x.cmd == 'verify':
        f = P.verify(x.map)
        for s in f: print('FAIL', s)
        print('OK' if not f else '%d problem(s)' % len(f)); sys.exit(1 if f else 0)

if __name__ == '__main__': main()
