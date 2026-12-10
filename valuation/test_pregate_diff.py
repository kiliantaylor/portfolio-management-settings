"""RULES 16: pregate_diff refuses (exit 1) while a line Kilian sees still shows an old value of a moved number; a fix or a
per-hit explanation clears it; a 'what changed' explanation is refused; name_update gate calls it. Scratch run folder.
python3 test_pregate_diff.py"""
import json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = f'{T}/runs'
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pregate_diff as P

os.makedirs(f'{T}/runs/B/XYZ'); os.makedirs(f'{T}/runs/U/XYZ')
base = dict(fair_value=dict(value=136.54, reason='Target $136.54.'),
            model=dict(reconciled_inputs=dict(terminal=dict(exit_ev_ebitda=10.5), inputs_detail=[])), key_drivers=['k'])
cur = json.loads(json.dumps(base))
cur['fair_value'].update(value=150.12, reason='Target $150.12.')
cur['model']['reconciled_inputs']['terminal']['exit_ev_ebitda'] = 11.2
cur['key_drivers'] = ['Exit multiple 10.5x on EBITDA.']                     # old figure left in text Kilian sees
SP = f'{T}/runs/U/XYZ/supervisor.json'
json.dump(base, open(f'{T}/runs/B/XYZ/supervisor.json', 'w')); json.dump(cur, open(SP, 'w'))
json.dump(dict(base='B'), open(f'{T}/runs/U/XYZ/update.json', 'w'))


def run(*a):
    try: P.main(list(a)); return 0
    except SystemExit as e: return e.code


assert run('U', 'XYZ', '--no-drop') == 1                                    # stale old value: refused
d, op = P.open_hits('U', 'XYZ', drop=False); assert len(op) == 1 and op[0]['figure'] == '10.5x', op
try: P.explain('U', 'XYZ', [op[0]['id']], 'kept to show what changed, the base round value'); assert False
except SystemExit as e: assert 'refused' in str(e)                         # history is dropped, not explained
try: P.explain('U', 'XYZ', [op[0]['id']], ''); assert False
except SystemExit: pass                                                     # no blank explanation
P.explain('U', 'XYZ', [op[0]['id']], 'the 10.5x is the peer median quoted as written in src 3')
assert run('U', 'XYZ', '--no-drop') == 0                                    # explained per hit: passes
cur['key_drivers'] = ['Exit multiple 11.2x on EBITDA.']; json.dump(cur, open(SP, 'w'))
assert not P.open_hits('U', 'XYZ', drop=False)[1]                           # fixed: passes
src = open(os.path.join(HERE, 'name_update.py')).read()
assert 'pregate_diff.open_hits(U, s)' in src and 'REFUSED (pregate-diff' in src  # the gate calls it and refuses
print('test_pregate_diff: ok')
