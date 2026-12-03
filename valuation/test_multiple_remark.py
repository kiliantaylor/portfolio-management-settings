"""multiple_remark: spec_problems refuses a round whose data/multiple_remark.json entry is stale (name_update.py finish), and
the re-mark arithmetic follows its docstring (k-rule, yield inverse, offset, follow). python3 test_multiple_remark.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import multiple_remark as mr

MI = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}, {'metric': 'FCF yield', 'value': 0.05}],
      'segments': [{'name': 'Cloud: x peers', 'multiple': 25.0}]}
SPEC = {'rounds': {'ZZZ': '2026-12-01'},
        'names': {'ZZZ': [dict(metric='P/E', mode='k_rule', k=0.8, x='px', own='ZZZ', peers=['P1', 'P2', 'P3'], struck='2026-11-02'),
                          dict(metric='FCF yield', mode='follow', follow='P/E#0', struck='2026-11-02')]},
        'held': {'ZZZ': {'Cloud': 'judgment multiple'}}}
assert mr.spec_problems('2026-12-01', 'ZZZ', MI, SPEC) == []                                  # current spec: passes
p = mr.spec_problems('2026-12-15', 'ZZZ', MI, SPEC); assert p and 'not this round' in p[0], p  # new round, old spec: refused
s2 = dict(SPEC, held={}); p = mr.spec_problems('2026-12-01', 'ZZZ', MI, s2)
assert any('Cloud' in x and 'neither re-marked' in x for x in p), p                           # unclassified leg: refused
mi2 = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'segments': MI['segments']}
p = mr.spec_problems('2026-12-01', 'ZZZ', mi2, SPEC); assert any('FCF yield#0 is not in' in x for x in p), p  # spec leg gone: refused
assert mr.spec_problems('2026-12-01', 'NEW', MI, SPEC)                                         # a name with no entry: refused

# arithmetic: prices own 100 -> 110, peers 10/20/30 -> 11/20/36 (median 20 -> 20), k 0.8
px = {('ZZZ', '2026-11-02'): 100, ('ZZZ', '2026-12-01'): 110, ('P1', '2026-11-02'): 10, ('P1', '2026-12-01'): 11,
      ('P2', '2026-11-02'): 20, ('P2', '2026-12-01'): 20, ('P3', '2026-11-02'): 30, ('P3', '2026-12-01'): 36}
mr.close = lambda t, D, exact=True: px[(t, D)]
import copy
mi = copy.deepcopy({'horizon_multiples': MI['horizon_multiples']})
rep = mr.remark_set('ZZZ', '2026-12-01', SPEC['names']['ZZZ'], mi)
m = 1.1 ** 0.8 * (20 / 20) ** 0.2
assert abs(mi['horizon_multiples'][0]['value'] - 20 * m) < 1e-5, rep                         # k-rule on the booked value
assert abs(mi['horizon_multiples'][1]['value'] - 0.05 / m) < 1e-6, rep                       # a yield divides
assert mi['horizon_multiples'][0]['remark']['booked_value'] == 20.0
rep2 = mr.remark_set('ZZZ', '2026-12-01', SPEC['names']['ZZZ'], mi)                           # rerun: same value, booked kept
assert abs(mi['horizon_multiples'][0]['value'] - 20 * m) < 1e-5 and mi['horizon_multiples'][0]['remark']['booked_value'] == 20.0
mo = {'horizon_multiples': [{'metric': 'EV/EBITDA', 'value': 8.9 * 0.98}]}                   # peer median less a fixed discount
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/EBITDA', mode='peers', x='px', peers=['P1', 'P2', 'P3'], offset=1.1, growth=0.98, struck='2026-11-02')], mo)
assert abs(mo['horizon_multiples'][0]['value'] - ((8.9 + 1.1) * 1.0 - 1.1) * 0.98) < 1e-6, mo
mk = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}]}                                  # booked at k 0.8, exit_k 0.9
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='P/E', mode='k_rule', k_booked=0.8, gap_struck=1.5, x='px', own='ZZZ', peers=['P1', 'P2', 'P3'], struck='2026-11-02')], mk, exit_k=0.9)
assert abs(mk['horizon_multiples'][0]['value'] - 20 * 1.5 ** 0.1 * 1.1 ** 0.9) < 1e-5, mk
# coupled: a loss add-back capitalised at a segment multiple moves with it (GOOGL Waymo / Other Bets, 2026-12-02)
mc = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'segments': [{'name': 'Bets: loss x P/E peers', 'multiple': 20.0, 'ntm_metric': -100.0}],
      'adjustments': [{'name': 'Bets loss add-back', 'value': 500.0 + 100.0 * 20.0}]}
CP = [dict(target='Bets loss add-back', fixed=500.0, terms=[dict(leg='Bets', coef=100.0)])]
legs = [dict(metric='P/E', mode='peers', x='px', peers=['P1', 'P2', 'P3'], struck='2026-11-02'), dict(segment='Bets', mode='follow', follow='P/E#0', struck='2026-11-02')]
px[('P2', '2026-12-01')] = 18  # peer median 20 -> 18: multiplier 0.9
rep = mr.remark_set('ZZZ', '2026-12-01', legs, mc, coupled=CP)
assert abs(mc['segments'][0]['multiple'] - 18.0) < 1e-9, rep
assert abs(mc['adjustments'][0]['value'] - (500 + 100 * 18.0)) < 1e-6, rep                    # add-back follows the segment it cancels
assert mc['adjustments'][0]['remark']['booked_value'] == 2500.0
mr.remark_set('ZZZ', '2026-12-01', legs, mc, coupled=CP)                                      # rerun: booked kept, same value
assert abs(mc['adjustments'][0]['value'] - 2300.0) < 1e-6 and mc['adjustments'][0]['remark']['booked_value'] == 2500.0
bad = [dict(CP[0], fixed=400.0)]                                                               # spec does not reproduce the booked item: refused
mb = copy.deepcopy(mc); r = mr.remark_set('ZZZ', '2026-12-01', legs, mb, coupled=bad)
assert 'error' in r['coupled:Bets loss add-back'] and mb['adjustments'][0]['value'] == mc['adjustments'][0]['value'], r
SC = {'rounds': {'ZZZ': '2026-12-01'}, 'names': {'ZZZ': legs}, 'held': {}}
p = mr.spec_problems('2026-12-01', 'ZZZ', mc, SC); assert any('loss add-back' in x for x in p), p  # unlisted add-back: refused
assert mr.spec_problems('2026-12-01', 'ZZZ', mc, dict(SC, coupled={'ZZZ': CP})) == []
p = mr.spec_problems('2026-12-01', 'ZZZ', mc, dict(SC, coupled={'ZZZ': bad})); assert any('re-state' in x for x in p), p
# AMZN (2026-12-02): a kind 'segment' coupled item on two legs (venture basis correction 3,064 x (Stores - P/E)), and a
# driver_build formula that names a segment multiple (segmult_WORD, model_drivers.seg_mults) instead of typing it
ma = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'segments': [{'name': 'Stores: x 40', 'multiple': 40.0}, {'name': 'Venture: basis', 'multiple': 1.0, 'ntm_metric': 3064.0 * 20.0}]}
CA = [dict(target='Venture', kind='segment', terms=[dict(leg='Stores', coef=3064.0), dict(leg='P/E#0', coef=-3064.0)])]
la = [dict(metric='P/E', mode='own', x='px', own='ZZZ', struck='2026-11-02'), dict(segment='Stores', mode='peers', x='px', peers=['P1', 'P2', 'P3'], struck='2026-11-02')]
mr.remark_set('ZZZ', '2026-12-01', la, ma, coupled=CA)
assert abs(ma['segments'][1]['ntm_metric'] - 3064.0 * (40.0 * 0.9 - 20.0 * 1.1)) < 1e-6, ma
import model_drivers as MD
sm = MD.seg_mults(ma); assert sm == {'segmult_Stores': 36.0, 'segmult_Venture': 1.0}, sm
assert MD._ev('0.5*segmult_Stores', sm, 't') == 18.0
assert 'segmult_A' not in MD.seg_mults({'segments': [{'name': 'A x', 'multiple': 1.0}, {'name': 'A y', 'multiple': 2.0}]})  # shared first word: no name

# alternatives follow the re-mark (2026-12-02, COHR f82cf2d): a typed alternative multiple was struck on the booked basis; left as
# typed it sizes the re-mark itself. follow_alts re-bases it with the leg's own map; alt_problems refuses any mismatch.
mx = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}]}
px[('P2', '2026-12-01')] = 20
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='P/E', mode='own', x='px', own='ZZZ', struck='2026-11-02')], mx)   # 20 -> 22 (x1.1)
D = {'model': {'reconciled_inputs': mx}, 'judgment_alternatives': [{'item': 'P/E', 'alternatives': [
    {'aid': 'a1', 'patch': [{'path': 'horizon_multiples[0].value', 'value': 18.0}]},
    {'aid': 'a2', 'patch': [{'path': 'horizon_multiples[metric=P/E].value', 'value': 21.0}]},
    {'aid': 'a3', 'patch': [{'path': 'horizon_multiples[0].value', 'scale': 0.9}]}]}]}
P = lambda a: D['judgment_alternatives'][0]['alternatives'][a]['patch'][0]
v = mr.alt_problems(D); assert len(v) == 2 and all(x['rule'] == 'alt-remark' and 'sizes the re-mark' in x['why'] for x in v), v  # unstamped typed: refused
mv = mr.follow_alts(D); assert len(mv) == 2, mv
assert abs(P(0)['value'] - 19.8) < 1e-9 and P(0)['struck_value'] == 18.0 and P(0)['struck_on'] == 20.0, P(0)   # 18 x 1.1
assert abs(P(1)['value'] - 23.1) < 1e-9 and 'value' not in P(2), (P(1), P(2))                                       # selector path; scale untouched
assert mr.alt_problems(D) == []                                                                                     # placed: passes
assert mr.follow_alts(D) == [] and abs(P(0)['value'] - 19.8) < 1e-9                                                 # idempotent
P(0)['value'] = 18.0                                                                                                # back to the typed figure: refused
v = mr.alt_problems(D); assert len(v) == 1 and 'not the struck 18.0' in v[0]['why'], v
mr.follow_alts(D); P(0)['struck_on'] = 19.0                                                                         # struck on another booked figure: refused, not moved
v = mr.alt_problems(D); assert len(v) == 1 and 'struck on a booked 19.0' in v[0]['why'], v
was = P(0)['value']; mr.follow_alts(D); assert P(0)['value'] == was
P(0)['struck_on'] = 20.0
mx['horizon_multiples'][0]['value'] = 21.5                                                                          # a fix books a new figure (re-mark not live)
v = mr.alt_problems(D); assert any('leg now books 21.5' in x['why'] for x in v), v
mx['horizon_multiples'][0]['value'] = 22.0
# a yield divides by the multiplier: the alternative takes the same ratio
my = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.05}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='FCF yield', mode='own', x='px', own='ZZZ', struck='2026-11-02')], my)
DY_ = {'model': {'reconciled_inputs': my}, 'judgment_alternatives': [{'item': 'y', 'alternatives': [{'aid': 'a1', 'patch': [{'path': 'horizon_multiples[0].value', 'value': 0.04}]}]}]}
mr.follow_alts(DY_); assert abs(DY_['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'] - 0.04 / 1.1) < 1e-6
# offset leg: ((v / g + o) x m - o) x g, as the leg
mo2 = {'horizon_multiples': [{'metric': 'EV/EBITDA', 'value': 8.9 * 0.98}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/EBITDA', mode='own', x='px', own='ZZZ', offset=1.1, growth=0.98, struck='2026-11-02')], mo2)
DO = {'model': {'reconciled_inputs': mo2}, 'judgment_alternatives': [{'item': 'e', 'alternatives': [{'aid': 'a1', 'patch': [{'path': 'horizon_multiples[0].value', 'value': 9.8}]}]}]}
mr.follow_alts(DO); assert abs(DO['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'] - ((9.8 / 0.98 + 1.1) * 1.1 - 1.1) * 0.98) < 1e-6
# coupled item: the alternative's own capitalised amount at the re-marked leg (fixed held)
mc2 = copy.deepcopy(mc)   # Bets segment 20 -> 18, add-back 500 + 100 x leg
DC = {'model': {'reconciled_inputs': mc2}, 'judgment_alternatives': [{'item': 'c', 'alternatives': [{'aid': 'a1', 'patch': [{'path': 'adjustments[0].value', 'value': 500.0 + 150.0 * 20.0}]}]}]}
mr.follow_alts(DC); assert abs(DC['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'] - (500.0 + 150.0 * 18.0)) < 1e-6
assert mr.alt_problems(DC) == []
# judgment_check.check carries the refusal
import judgment_check as JC
assert 'multiple_remark.alt_problems' in open(JC.__file__).read() and 'multiple_remark.follow_alts' in open(JC.__file__).read()
print('test_multiple_remark: ok')
