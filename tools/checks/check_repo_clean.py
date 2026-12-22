#!/usr/bin/env python3
"""Repository checks: no third-party data (repo_clean) and rule traceability. Exit 1 on any FAIL."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checks as K
rows = K.repo_clean() + K.rules_traceability()
for st, msg in rows: print(st, msg)
sys.exit(1 if any(st == 'FAIL' for st, _ in rows) else 0)
