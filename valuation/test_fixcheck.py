"""Tests for the pre-fix preview gate (2026-12-16): pick_check.brief refuses a re-check of an applied build until
name_update.py fixcheck is clean for exactly that state.  python3 test_fixcheck.py"""
import hashlib, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pick_check as P

root = tempfile.mkdtemp(prefix='fixcheck_test_'); rd = os.path.join(root, 'runs', 'D', 'ZZZ'); os.makedirs(os.path.join(rd, 'gate'))
sp = os.path.join(rd, 'supervisor.json'); open(sp, 'w').write('{"a": 1}')
g = lambda *a: subprocess.run(['git', *a], cwd=root, capture_output=True, check=True)
g('init', '-q'); g('-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '.'); g('-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-qm', 'x')
assert P.fixcheck_problem(rd) is None                      # nothing applied: the committed round
open(sp, 'w').write('{"a": 2}')                             # a build applied for a re-check
assert 'no fixcheck yet' in P.fixcheck_problem(rd)
md5 = hashlib.md5(open(sp, 'rb').read()).hexdigest(); fc = os.path.join(rd, 'gate', 'fixcheck.json')
json.dump(dict(clean=False, supervisor_md5=md5, refused=['x', 'y']), open(fc, 'w'))
assert '2 refusal(s)' in P.fixcheck_problem(rd)              # a fixcheck that refused
json.dump(dict(clean=True, supervisor_md5='other', refused=[]), open(fc, 'w'))
assert P.fixcheck_problem(rd)                                # clean, but for another state
json.dump(dict(clean=True, supervisor_md5=md5, refused=[]), open(fc, 'w'))
assert P.fixcheck_problem(rd) is None                        # clean for exactly this state
untracked = tempfile.mkdtemp(prefix='fixcheck_untracked_'); open(os.path.join(untracked, 'supervisor.json'), 'w').write('{}')
assert P.fixcheck_problem(untracked) is None                 # not in git (a new round, a test): fix and finish still check
print('test_fixcheck: ok')
