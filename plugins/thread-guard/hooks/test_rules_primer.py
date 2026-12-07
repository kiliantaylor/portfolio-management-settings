"""Tests for rules_primer.py: python3 plugins/thread-guard/hooks/test_rules_primer.py"""
import json, os, re, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import rules_primer as h
assert len(h.PRIMER) <= h.PRIMER_MAX, len(h.PRIMER)
out = json.loads(subprocess.run([sys.executable, os.path.join(here, 'rules_primer.py')], input='{}', capture_output=True, text=True).stdout)
assert out['hookSpecificOutput']['hookEventName'] == 'SessionStart' and 'edgar_filings.py check' in out['hookSpecificOutput']['additionalContext']
# every script the primer names exists in the project (skipped where the project folder is not mounted)
V = '/mnt/project-files/valuation/'
if os.path.isdir(V):
    for s in set(re.findall(r'\b(\w+)\.py\b', h.PRIMER)):
        assert any(os.path.exists(os.path.join(d, s + '.py')) for d in (V, V + 'routines', '/mnt/project-files/routines')), s
print('rules_primer tests passed')
