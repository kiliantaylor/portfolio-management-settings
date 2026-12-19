"""Checks for carry_trace.py (Kilian 2026-11-18, AMZN Q4 FY2026 AWS $49,663M). Run: python3 test_carry_trace.py
Synthetic series first (no files); then the AMZN 2026-11-17 states when the run folders are still there (copied to a temp dir)."""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import carry_trace as ct

n = 0
def ok(c, m):
    global n; n += 1
    if not c: sys.exit(f'FAIL {n}: {m}')

L = ['Q1 FY2026', 'Q2 FY2026', 'Q3 FY2026', 'Q4 FY2026', 'Q1 FY2027']
def S_(**kw):  # name -> (values, kind, inputs)
    return {k: dict(labels=L, values=v, actual=3, kind=kind, inputs=ins, id=k) for k, (v, kind, ins) in kw.items()}

# carry-step: last actual x a round factor
s = S_(**{'line AWS revenue': ([37587.0, 42232.0, 45984.0, 45984.0 * 1.08, 54065.1], 'line', {'ppe', 'turn'})})
h = ct.steps(s); ok(len(h) == 1 and h[0]['rule'] == 'carry-step' and 'x 1.08' in h[0]['value'], f'x1.08 step found: {h}')
s = S_(**{'line AWS revenue': ([37587.0, 42232.0, 45984.0, 49099.0, 53232.9], 'line', {'ppe', 'turn'})})
ok(not ct.steps(s), 'a built quarter off its drivers is not a step')
s = S_(**{'driver margin': ([0.58, 0.59, 0.5872, 0.5872 * 1.02, 0.6], 'driver', None)})
ok(not ct.steps(s), 'ratios (margins) are not level series')

# carry-held: built line at its base value while the inputs moved
cur = S_(**{'line AWS revenue': ([1, 2, 3, 49663.0, 5], 'line', {'ppe', 'turn'}), 'driver ppe': ([1, 2, 3, 340.741, 5], 'driver', None),
            'driver turn': ([1, 2, 3, 0.583, 5], 'driver', None)})
base = S_(**{'line AWS revenue': ([1, 2, 3, 49663.0, 5], 'line', {'ppe', 'turn'}), 'driver ppe': ([1, 2, 3, 326.521366, 5], 'driver', None),
             'driver turn': ([1, 2, 3, 0.608389, 5], 'driver', None)})
h = ct.holds(cur, [], [('base round 2026-10-29', base, [])])
ok([x['rule'] for x in h] == ['carry-held'] and 'ppe 326.521 -> 340.741' in h[0]['why'], f'inputs moved, output held: {h}')
ok(not ct.holds(base, [], [('base', base, [])]), 'nothing moved: no hit')

# carry-base: same value, the reason in words changed (and the same reason kept = no hit)
v = {'driver ads': ([1, 2, 3, 24.941, 5], 'driver', None)}
old = [('guidance_check net sales Q4 FY2026 drivers_note', "AWS $49,663M (Q3 x 1.08, +39.6%) + advertising $24,941M (+17%, the release's 'high teens') = $245,178M.")]
same = [('guidance_check net sales Q4 FY2026 drivers_note', "GATE ROUND 3 FIX 2026-11-17: AWS $49,099M (+38% y/y) + advertising $24,941M (+17%, the release's 'high teens') = $244,614M.")]
ok(not ct.holds(S_(**v), same, [('base', S_(**v), old)]), 'unchanged clause beside a changed one: no hit')
new = [('driver ads derivation', 'Q4 FY2026 advertising $24,941M from the agency ad-spend survey and Prime Video ad load.')]
h = ct.holds(S_(**v), new, [('base', S_(**v), old)])
ok(len(h) == 1 and h[0]['rule'] == 'carry-base', f'same value, new reason: {h}')
ok(not ct.holds(S_(**{'driver ads': ([1, 2, 3, 25.5, 5], 'driver', None)}), new, [('base', S_(**v), old)]), 'value changed: no hit')
ok(ct.quotes('AWS $49.66B', 49663.0) and ct.quotes('49,663', 49663.0) and not ct.quotes('+38%', 0.38), 'figure matching by scale and printed precision')

# AMZN 2026-11-17 states (rounds 1-3 and the final set) against the 10-29 base
R = os.path.join(HERE, 'runs'); A = f'{R}/2026-11-17/AMZN'
if os.path.exists(f'{A}/supervisor.json.pre_gatefix') and os.path.exists(f'{R}/2026-10-29/AMZN/supervisor.json'):
    import forecast_lint as fl
    tmp = tempfile.mkdtemp(); os.makedirs(f'{tmp}/2026-10-29/AMZN'); os.makedirs(f'{tmp}/2026-11-17/AMZN')
    shutil.copy(f'{R}/2026-10-29/AMZN/supervisor.json', f'{tmp}/2026-10-29/AMZN/'); shutil.copy(f'{A}/update.json', f'{tmp}/2026-11-17/AMZN/')
    fl.RUNS = tmp
    def state(suf):
        shutil.copy(f'{A}/supervisor.json{suf}', f'{tmp}/2026-11-17/AMZN/supervisor.json'); return ct.trace('2026-11-17', 'AMZN')
    for i, suf in enumerate(('.pre_gatefix', '.pre_gatefix2', '.pre_gatefix3'), 1):
        h = state(suf)
        ok(any(x['where'] == 'line AWS revenue' and x['rule'] == 'carry-held' for x in h), f'AMZN gate round {i}: AWS $49,663M caught as held')
        ok(any(x['where'] == 'line AWS revenue' and x['rule'] == 'carry-step' for x in h), f'AMZN gate round {i}: Q3 x 1.08 caught')
    ok(not [x for x in state('') if 'AWS' in x['where']], 'AMZN final set (rebuilt AWS $49,099M): no AWS hit')
    # round 2 against a round 1 snapshot
    shutil.copy(f'{A}/supervisor.json.pre_gatefix', f'{tmp}/2026-11-17/AMZN/supervisor.json')
    ct.snapshot(f'{tmp}/2026-11-17/AMZN', 1, json.load(open(f'{A}/supervisor.json.pre_gatefix'))['model']['reconciled_inputs'], 't')
    ok(any(r[0].startswith('gate round 1') for r in ct.refs('2026-11-17', 'AMZN')), 'gate/values_r1.json read as a reference round')
    shutil.rmtree(tmp)
else: print('(AMZN 2026-11-17 run folders gone: real-case checks skipped)')

# coordinator 2026-12-17: two false carries on real rounds (run folders in the project's git)
import forecast_lint as fl
fl.RUNS = R
if os.path.exists(f'{R}/2026-12-09/INTC/supervisor.json'):
    # the base round 11-24 got DCAI Q3 FY2027 9,189.1 from the same reshape on a later commit (c7820f6, 12-16): not a carry
    h = ct.trace('2026-12-09', 'INTC')
    ok(not [x for x in h if x['key'] == 'carry-base:driver dcai_rev:Q3 FY2027'], f'INTC 12-09: base read as of the update start: {[x["key"] for x in h]}')
    ok(any(r[0].startswith('base round 2026-11-24 (as of 2026-12-09T18:26Z') for r in ct.refs('2026-12-09', 'INTC')), 'INTC 12-09 base read as of its start')
if os.path.exists(f'{R}/2026-12-01/CRDO/supervisor.json'):
    # hs_self_funded is in the Optical formula but Q3 FY2027 is pinned: halving it leaves the line, so nothing was re-solved
    h = ct.trace('2026-12-01', 'CRDO')
    ok(not [x for x in h if x['rule'] == 'carry-held'], f'CRDO 12-01: an input that does not feed the quarter is not "moved": {[x["key"] for x in h]}')
    # a re-solve on an unpinned quarter is still caught: the reference had another optical_share there and the same line
    import copy
    RI = json.load(open(f'{R}/2026-12-01/CRDO/supervisor.json'))['model']['reconciled_inputs']; S = ct.series(RI)
    nm = [k for k in S if k.startswith('line Optical') and k.endswith('revenue')][0]; x = S[nm]; lab = x['labels'][-1]
    RS = copy.deepcopy(S); RS['driver optical_share']['values'][-1] *= 0.9
    h = ct.holds(S, [], [('base', RS, [])], RI)
    ok(any(y['rule'] == 'carry-held' and y['where'] == nm and 'optical_share' in y['why'] for y in h), f'CRDO re-solve on {lab} still caught: {h}')
# 2026-12-17 (nightly data commit timed out): one history walk per process gives the commit `rev-list -1 --before` prints
import subprocess
g = tempfile.mkdtemp(); run = lambda *a, **e: subprocess.run(['git', '-C', g, *a], capture_output=True, text=True,
                                                            env=dict(os.environ, **e)).stdout.strip()
run('init', '-q'); os.makedirs(f'{g}/r')
for i, d in enumerate(['2026-11-20T10:00:00Z', '2026-11-25T10:00:00Z', '2026-12-09T18:00:00Z']):
    json.dump(dict(v=i), open(f'{g}/r/supervisor.json', 'w')); run('add', '-A')
    run('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', str(i), GIT_COMMITTER_DATE=d, GIT_AUTHOR_DATE=d)
ct._WALK.clear()
for c in ['2026-11-19T00:00Z', '2026-11-20T10:00Z', '2026-11-30T01:50Z', '2026-12-09T18:26Z', '2026-12-31T00:00:00+00:00']:
    ok(ct._rev_before(g, c) == run('rev-list', '-1', f'--before={c}', 'HEAD'), f'history walk lookup = git rev-list --before for {c}')
ok(len(ct._WALK) == 1, f'one history walk serves every cutoff: {len(ct._WALK)}')
ok(ct.base_as_of(f'{g}/r/supervisor.json', '2026-11-30T01:50Z')[0] == dict(v=1), 'base read as of its cutoff')
ok(ct.base_as_of(f'{g}/r/supervisor.json', '2026-11-19T00:00Z')[0] == dict(v=2), 'no commit before the cutoff: the file as it is now')
shutil.rmtree(g)
# the figure index answers exactly what quotes() answers per sentence
T_ = [('a', 'AWS $49,663M (+20%)'), ('b', 'capex 1,067.46 then 1,246.19; margin 31.25%'), ('c', 'no figures'), ('d', '$49.663B and 1,067.5')]
Q = ct.Quoting(T_)
for v in (49663, 49663.4, 49.663, 1067.46, 1067.5, 1246.19, 0.3125, 31.25, -49663, 1234.5):
    ok(Q.hits(v) == [i for i, (_, t) in enumerate(T_) if ct.quotes(t, v)], f'figure index = quotes() for {v}: {Q.hits(v)}')
print(f'test_carry_trace: {n} checks ok')
