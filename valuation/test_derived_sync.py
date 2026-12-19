"""Tests for derived_sync.py and driver_models/NVDA/fcf_conv_sync.py (2026-12-10: engine-derived fcf_conv written by code).
python3 test_derived_sync.py"""
import copy, json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = T
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import derived_sync as DS
DS.RUNS = T
F = DS._mod('driver_models/NVDA/fcf_conv_sync.py')
N = [0]


def ok(c, m):
    N[0] += 1
    if not c: sys.exit(f'FAIL {m}')


def lines(rv27, rv28, rv29, e28, e29, da=0.0115, sb=0.0206):
    L = dict(rv27=rv27, rv28=rv28, rv29=rv29, da28=da * rv28, da29=da * rv29, sb28=sb * rv28, sb29=sb * rv29,
             NI28=(e28 + F.NETINT) * F.KEEP, NI29=(e29 + F.NETINT) * F.KEEP)
    L['inc28'], L['inc29'] = rv28 - rv27, rv29 - rv28
    L['ft28'] = L['da28'] + L['sb28'] - F.CAPEX - F.PRINC; L['ft29'] = L['da29'] + L['sb29'] - F.CAPEX - F.PRINC
    return L


def mkset(L, da=0.0116, sb=0.0212):
    c28, c29, A, step = F.values(L); ft = F.first_term(L, c28, c29, da, sb); pr = f'FY28 {c28:.4f} / FY29 {c29:.4f}'
    q = [0.87] * 8 + [c28] * 4 + [c29] * 4
    alts = [dict(aid=a, build=f'w build: FY28 {A[a][0]:.4f}, FY29 {A[a][1]:.4f} ({F.live_path(L)})',
                 patch=[dict(path='drivers[id=fcf_conv].quarters[8:16]', value=[A[a][0]] * 4 + [A[a][1]] * 4)],
                 base_at={'drivers[id=fcf_conv].quarters[8:16]': dict(booked=q[8:], patch=[A[a][0]] * 4 + [A[a][1]] * 4)}) for a in ('a1', 'a3', 'a4', 'a7')]
    alts.append(dict(aid='a2', build='level 0.7004', patch=[dict(path='drivers[id=fcf_conv].quarters[8:16]', value=[0.7004] * 8)]))
    alts.append(dict(aid='a5', build='DSO [src 149]: one-off 4/364 x old', patch=[dict(path='drivers[id=fcf_conv].quarters[8:12]', value=[A['a5'][0]] * 4)]))
    alts.append(dict(aid='a6', build='Previous booking [src 143]): FY28 0.8508 = old', patch=[dict(path='drivers[id=fcf_conv].quarters[8:16]', value=[A['a6'][0]] * 4 + [A['a6'][1]] * 4)]))
    fc = dict(id='fcf_conv', base=0.8691, years=[0.7677, c28, c29], quarters=q, derivation='Booked. ' + ft + '. Rest.',
              quarter_derivation=f'{pr} (live path)', flag=f'first term: {pr}; owner card.')
    row = dict(input='driver:fcf_conv', value='x', derivation=fc['derivation'], flag=fc['flag'])
    RI = dict(years=[dict(label='FY2027', da_pct_rev=da, sbc_pct_rev=sb)], drivers=[fc], inputs_detail=[row])
    return dict(model=dict(reconciled_inputs=RI), key_drivers=['x', f'fcf_conv: 0.7004 9M / {pr} on the live path'],
                judgment_alternatives=[dict(item='fcf_conv', booked='Conversion. ' + ft + '. No target effect.', alternatives=alts)])


L0 = lines(422700, 725000, 913200, 478900, 614600); L1 = lines(422045, 725000, 909363, 478943, 605345)
cur = [L0]; F.engine_lines = lambda RI, U, s, as_of: cur[0]
# 1. a set built on L0 is current: nothing changes
d = mkset(L0); F.sync(d, 'D', 'NVDA'); d1 = copy.deepcopy(d)
ok(F.sync(d, 'D', 'NVDA') == [] and d == d1, 'second sync is a no-op (idempotent)')
# 2. revenue moves: every figure follows the engine
cur[0] = L1; Lr = F.sync(d, 'D', 'NVDA')
c28, c29, A, _ = F.values(L1); fc = d['model']['reconciled_inputs']['drivers'][0]
ok(fc['years'][1:] == [c28, c29] and fc['quarters'][8:] == [c28] * 4 + [c29] * 4, 'booked years and quarters follow the engine')
ok('$909.4B' in fc['derivation'] and '$913.2B' not in fc['derivation'], 'derivation quotes the new revenue path')
ok(f'FY28 {c28:.4f} / FY29 {c29:.4f}' in d['key_drivers'][1] and f'FY29 {c29:.4f}' in fc['flag'], 'key driver and flag follow')
alt = {a['aid']: a for a in d['judgment_alternatives'][0]['alternatives']}
ok(alt['a1']['patch'][0]['value'] == [A['a1'][0]] * 4 + [A['a1'][1]] * 4 and f"FY29 {A['a1'][1]:.4f}" in alt['a1']['build'], 'a1 patch and build follow')
ok(alt['a1']['base_at']['drivers[id=fcf_conv].quarters[8:16]']['booked'] == [c28] * 4 + [c29] * 4, 'base_at stamp on today\'s booked values')
ok(alt['a2']['patch'][0]['value'] == [0.7004] * 8, 'a level alternative (a2) is left as stated')
ok(f'FY29 unchanged at the booked {c29:.4f}' in alt['a5']['build'] and f"FY28 {A['a6'][0]:.4f} = 1.0026" in alt['a6']['build'], 'a5 and a6 rebuilt')
ok(any('years FY28' in x for x in Lr), 'the move is printed')
# 3. the rate wording reads the set's years rows
d['model']['reconciled_inputs']['years'][0].update(da_pct_rev=3378 / 293681, sbc_pct_rev=6042 / 293681); F.sync(d, 'D', 'NVDA')
ok('D&A 1.150% and SBC 2.057%' in fc['derivation'] and '1.16%' not in d['judgment_alternatives'][0]['booked'], 'rates printed from the set')
# 4. a text that lost its generated block is an error, never a silent skip
bad = copy.deepcopy(d); bad['model']['reconciled_inputs']['drivers'][0]['derivation'] = 'hand text'
try: F.sync(bad, 'D', 'NVDA'); ok(False, 'missing block refused')
except SystemExit: ok(True, 'missing block refused')
# 5. derived_sync: registry run writes the set; a module error is printed and the set is left
DS.REG = os.path.join(T, 'reg.json'); json.dump({'NVDA': {'fcf_conv': 'driver_models/NVDA/fcf_conv_sync.py'}}, open(DS.REG, 'w'))
DS._mod = lambda rel, _F=F: _F
os.makedirs(os.path.join(T, 'D', 'NVDA')); p = os.path.join(T, 'D', 'NVDA', 'supervisor.json')
cur[0] = L0; json.dump(mkset(L0), open(p, 'w')); cur[0] = L1
L = DS.run('D', 'NVDA'); s = json.load(open(p))
ok(L and s['model']['reconciled_inputs']['drivers'][0]['years'][1] == c28, 'derived_sync.run writes the synced set')
json.dump(bad, open(p, 'w')); L = DS.run('D', 'NVDA')
ok(any('NOT synced' in x for x in L) and json.load(open(p)) == json.loads(json.dumps(bad)), 'module error printed, set untouched')
ok(DS.run('D', 'OTHER') == [], 'unregistered name: nothing')
print(f'ok {N[0]} checks')
