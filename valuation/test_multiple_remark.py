"""multiple_remark: spec_problems refuses a round whose data/multiple_remark.json entry is stale (name_update.py finish), and
the re-mark arithmetic follows its docstring (k-rule, yield inverse, offset, follow). python3 test_multiple_remark.py"""
import os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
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
assert same.same_rounded(20 * m, repr(float(mi['horizon_multiples'][0]['value']))), rep                         # k-rule on the booked value
assert same.same_rounded(0.05 / m, repr(mi['horizon_multiples'][1]['value'])), rep  # stored at 6 places                       # a yield divides
assert mi['horizon_multiples'][0]['remark']['booked_value'] == 20.0
rep2 = mr.remark_set('ZZZ', '2026-12-01', SPEC['names']['ZZZ'], mi)                           # rerun: same value, booked kept
assert same.same_rounded(20 * m, repr(float(mi['horizon_multiples'][0]['value']))) and mi['horizon_multiples'][0]['remark']['booked_value'] == 20.0
mo = {'horizon_multiples': [{'metric': 'EV/EBITDA', 'value': 8.9 * 0.98}]}                   # peer median less a fixed discount
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/EBITDA', mode='peers', x='px', peers=['P1', 'P2', 'P3'], offset=1.1, growth=0.98, struck='2026-11-02')], mo)
assert same.same_rounded(((8.9 + 1.1) * 1.0 - 1.1) * 0.98, repr(float(mo['horizon_multiples'][0]['value']))), mo
mk = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}]}                                  # booked at k 0.8, exit_k 0.9
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='P/E', mode='k_rule', k_booked=0.8, gap_struck=1.5, x='px', own='ZZZ', peers=['P1', 'P2', 'P3'], struck='2026-11-02')], mk, exit_k=0.9)
assert same.same_rounded(20 * 1.5 ** 0.1 * 1.1 ** 0.9, repr(float(mk['horizon_multiples'][0]['value']))), mk
# coupled: a loss add-back capitalised at a segment multiple moves with it (GOOGL Waymo / Other Bets, 2026-12-02)
mc = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'segments': [{'name': 'Bets: loss x P/E peers', 'multiple': 20.0, 'ntm_metric': -100.0}],
      'adjustments': [{'name': 'Bets loss add-back', 'value': 500.0 + 100.0 * 20.0}]}
CP = [dict(target='Bets loss add-back', fixed=500.0, terms=[dict(leg='Bets', coef=100.0)])]
legs = [dict(metric='P/E', mode='peers', x='px', peers=['P1', 'P2', 'P3'], struck='2026-11-02'), dict(segment='Bets', mode='follow', follow='P/E#0', struck='2026-11-02')]
px[('P2', '2026-12-01')] = 18  # peer median 20 -> 18: multiplier 0.9
rep = mr.remark_set('ZZZ', '2026-12-01', legs, mc, coupled=CP)
assert same.same_rounded(18.0, repr(float(mc['segments'][0]['multiple']))), rep
assert same.same_rounded((500 + 100 * 18.0), repr(float(mc['adjustments'][0]['value']))), rep                    # add-back follows the segment it cancels
assert mc['adjustments'][0]['remark']['booked_value'] == 2500.0
mr.remark_set('ZZZ', '2026-12-01', legs, mc, coupled=CP)                                      # rerun: booked kept, same value
assert same.same_rounded(2300.0, repr(float(mc['adjustments'][0]['value']))) and mc['adjustments'][0]['remark']['booked_value'] == 2500.0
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
assert same.same_rounded(3064.0 * (40.0 * 0.9 - 20.0 * 1.1), repr(float(ma['segments'][1]['ntm_metric']))), ma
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
assert same.same_rounded(19.8, repr(float(P(0)['value']))) and P(0)['struck_value'] == 18.0 and P(0)['struck_on'] == 20.0, P(0)   # 18 x 1.1
assert same.same_rounded(23.1, repr(float(P(1)['value']))) and 'value' not in P(2), (P(1), P(2))                                       # selector path; scale untouched
assert mr.alt_problems(D) == []                                                                                     # placed: passes
assert mr.follow_alts(D) == [] and same.same_rounded(19.8, repr(float(P(0)['value'])))                                                 # idempotent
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
mr.follow_alts(DY_); assert same.same_rounded(0.04 / 1.1, repr(float(DY_['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'])))
# offset leg: ((v / g + o) x m - o) x g, as the leg
mo2 = {'horizon_multiples': [{'metric': 'EV/EBITDA', 'value': 8.9 * 0.98}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/EBITDA', mode='own', x='px', own='ZZZ', offset=1.1, growth=0.98, struck='2026-11-02')], mo2)
DO = {'model': {'reconciled_inputs': mo2}, 'judgment_alternatives': [{'item': 'e', 'alternatives': [{'aid': 'a1', 'patch': [{'path': 'horizon_multiples[0].value', 'value': 9.8}]}]}]}
mr.follow_alts(DO); assert same.same_rounded(((9.8 / 0.98 + 1.1) * 1.1 - 1.1) * 0.98, repr(float(DO['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'])))
# coupled item: the alternative's own capitalised amount at the re-marked leg (fixed held)
mc2 = copy.deepcopy(mc)   # Bets segment 20 -> 18, add-back 500 + 100 x leg
DC = {'model': {'reconciled_inputs': mc2}, 'judgment_alternatives': [{'item': 'c', 'alternatives': [{'aid': 'a1', 'patch': [{'path': 'adjustments[0].value', 'value': 500.0 + 150.0 * 20.0}]}]}]}
mr.follow_alts(DC); assert same.same_rounded((500.0 + 150.0 * 18.0), repr(float(DC['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'])))
assert mr.alt_problems(DC) == []
# judgment_check.check carries the refusal
import judgment_check as JC
assert 'multiple_remark.alt_problems' in open(JC.__file__).read() and 'multiple_remark.follow_alts' in open(JC.__file__).read()

# ---- peer FCF revisions (Kilian 2026-12-07 "can you automate this"): x 'pfcf' = price / (filed TTM FCF margin x consensus revenue)
import peer_fcf_feed as PF, secfacts as SF
FEED = {}  # (ticker, date) -> NTM FCF
mr.PF.ntm_fcf = lambda t, D: dict(fcf=FEED[(t, D)], margin=0.2, rev=FEED[(t, D)] / 0.2, rev_fy='2027-12-31') if (t, D) in FEED else dict(error='none')
for t, f in (('P1', 1.0), ('P2', 4.0), ('P3', 3.0)): FEED[(t, '2026-11-02')] = f; FEED[(t, '2026-12-01')] = f
px.update({('P1', '2026-12-01'): 10, ('P2', '2026-12-01'): 20, ('P3', '2026-12-01'): 30})
PFL = [dict(metric='FCF yield', mode='peers', x='pfcf', peers=['P1', 'P2', 'P3'], struck='2026-11-02')]
mp = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.04}]}
r = mr.remark_set('ZZZ', '2026-11-02', PFL, mp)                                               # at the struck close: the booked value exactly
assert mp['horizon_multiples'][0]['value'] == 0.04 and r['FCF yield#0']['multiplier'] == 1.0, r
FEED[('P2', '2026-12-01')] = 4.0 * 1.25; FEED[('P3', '2026-12-01')] = 3.0 * 1.25                # consensus / margin up 25%, prices flat
mp = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.04}]}
r = mr.remark_set('ZZZ', '2026-12-01', PFL, mp)                                               # P/FCF 10/1, 20/4, 30/3 -> 10, 4, 8: median 10 -> 8
assert same.same_rounded(0.04 / 0.8, repr(float(mp['horizon_multiples'][0]['value']))), r                        # the yield rises with the peers' FCF revision
FEED.pop(('P3', '2026-12-01'))                                                                 # a peer's feed fails tonight: its FCF held at the reference
mp2 = copy.deepcopy(mp); r = mr.remark_set('ZZZ', '2026-12-01', PFL, mp2)
assert any('P3' in f for f in r['FCF yield#0']['flags']) and same.same_rounded(0.04, repr(float(mp2['horizon_multiples'][0]['value']))), r  # P/FCF 10, 4, 30/3: median 10 -> 10
FEED[('P3', '2026-12-01')] = 3.0 * 1.25
mq = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.05}]}                           # x changed on a leg re-marked last night: re-struck on its booked value
mr.remark_set('ZZZ', '2026-12-01', [dict(PFL[0], x='px')], mq)
assert mq['horizon_multiples'][0]['remark']['booked_value'] == 0.05
mr.remark_set('ZZZ', '2026-12-01', PFL, mq)
assert mq['horizon_multiples'][0]['remark']['booked_value'] == 0.05 and mq['horizon_multiples'][0]['remark']['x'] == 'pfcf'
assert same.same_rounded(0.05 / 0.8, repr(float(mq['horizon_multiples'][0]['value']))), mq
# feed parsers: Stock Analysis consensus table, the fiscal year covering most of the NTM, TSM's FS 6-K, filings as of a date
H = ('stats:{annual:{epsNext:{last:1,this:2,growth:3},epsThis:{last:1,this:2,growth:3},revenueNext:{last:100,this:150,growth:50},'
     'revenueThis:{last:80,this:100,growth:25}},quarterly:{}},table:{annual:{eps:[1,"[PRO]"],dates:["2024-12-31","2025-12-31","2026-12-31","2027-12-31","2028-12-31"],'
     'revenue:[60,80,100,"[PRO]","[PRO]"]},quarterly:{}} Financial currency is TWD. lastUpdated:1796403481423,')
sa = PF.parse_sa(H); ys = {y['end']: (y['revenue'], y['kind']) for y in sa['years']}
assert ys == {'2024-12-31': (60, 'actual'), '2025-12-31': (80, 'actual'), '2026-12-31': (100, 'estimate'), '2027-12-31': (150, 'estimate')}, ys
assert sa['currency'] == 'TWD'
assert PF.fy_majority(sa['years'], '2026-12-04')['end'] == '2027-12-31' and PF.fy_majority(sa['years'], '2026-05-01')['end'] == '2026-12-31'
assert PF.fy_majority(sa['years'], '2027-09-01') is None                                       # majority year past the last estimate: no figure
T6 = ('NET REVENUE (Notes 20 and 31) $ 1,494 100 $ 990 100 $ 3,899 100 $ 2,763 100 COST ... Net cash generated by operating activities 2,402 1,549 '
      '(Continued) CASH FLOWS FROM INVESTING ACTIVITIES Acquisitions of&#58; Financial assets (5) (6) Property, plant and equipment (1,290) (916) Right')
assert PF.parse_tsm_fs(T6) == dict(rev=3899, rev_prior=2763, ocf=2402, ocf_prior=1549, capex=1290, capex_prior=916)
CF = {'facts': {'us-gaap': {'X': {'units': {'USD': [{'val': 1, 'filed': '2026-11-01'}, {'val': 2, 'filed': '2026-12-03'}]}}}}}
assert [e['val'] for e in SF.asof_facts(CF, '2026-11-30')['facts']['us-gaap']['X']['units']['USD']] == [1]  # a 10-Q filed later is not in the struck margin
# mode 'market' (Kilian card 2026-12-07 'Market median, k 0.9'): yield = M x (own / M)^0.9, M the top-1000 median FCF yield
import market_fcf_feed as MF
SER = {'2026-11-02': 0.040, '2026-12-01': 0.044, '2026-11-20': 0.050}
MF.median_on = lambda D, exact=False: (D, SER[D]) if D in SER else (None if exact else max(((k, v) for k, v in SER.items() if k <= D), default=None))
mm = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.06}]}                           # own held (null): only the anchor moves
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='FCF yield', mode='market', x='pfcf', own=None, struck='2026-11-02')], mm, exit_k=0.9)
mult = (0.040 / 0.044) ** 0.1                                                                    # median multiple ratio^(1 - k)
assert same.same_rounded(0.06 / mult, repr(float(mm['horizon_multiples'][0]['value']))), mm                        # a yield divides: 0.06 x (0.044/0.040)^0.1
assert mm['horizon_multiples'][0]['remark']['market']['median_yield_now'] == 0.044
mo2 = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.06}]}                          # own re-marked too (k on own, 1 - k on the median)
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='FCF yield', mode='market', x='px', own='ZZZ', struck='2026-11-02')], mo2, exit_k=0.9)
assert same.same_rounded(0.06 / (1.1 ** 0.9 * (0.040 / 0.044) ** 0.1), repr(float(mo2['horizon_multiples'][0]['value']))), mo2
mx = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.06}]}                            # no entry for the struck close: refused, left as is
r = mr.remark_set('ZZZ', '2026-12-01', [dict(metric='FCF yield', mode='market', x='pfcf', own=None, struck='2026-11-03')], mx)
assert 'error' in r['FCF yield#0'] and mx['horizon_multiples'][0]['value'] == 0.06, r
SER.pop('2026-12-01'); SER['2026-11-02'] = 0.040                                                 # D missing: latest on or before it, flagged; too old: refused
r = mr.remark_set('ZZZ', '2026-11-25', [dict(metric='FCF yield', mode='market', x='pfcf', own=None, struck='2026-11-02')], copy.deepcopy(mx))
assert any('market median from 2026-11-20' in f for f in r['FCF yield#0']['flags']), r
r = mr.remark_set('ZZZ', '2026-12-10', [dict(metric='FCF yield', mode='market', x='pfcf', own=None, struck='2026-11-02')], copy.deepcopy(mx))
assert 'error' in r['FCF yield#0'] and 'days before' in r['FCF yield#0']['error'], r
# feed row validity (market_fcf_feed.row): the study's filters
C = dict(currency='USD', last_updated='x', years=[dict(end='2026-12-31', revenue=100.0, kind='estimate', eps=2.0), dict(end='2027-12-31', revenue=120.0, kind='estimate', eps=None)])
assert MF.row('A', 1000.0, 1, dict(margin=0.10), C, '2026-12-04')['yld'] == round(0.10 * 120 / 1000, 6)
assert MF.row('A', 1000.0, 1, dict(margin=0.01), C, '2026-12-04')['why'] == 'FCF margin < 2%'
C2 = dict(C, years=[dict(C['years'][0], eps=-1.0), C['years'][1]]); assert not MF.row('A', 1000.0, 1, dict(margin=0.1), C2, '2026-12-04')['valid']
assert not MF.row('A', 1000.0, 1, dict(margin=0.1), dict(C, currency='EUR'), '2026-12-04')['valid']
# 'ev' with the own w stated in the spec (DY's pro-forma EV basis, 2026-12-10): own EV ratio = 0.7 x 110/100 + 0.3 = 1.07, not ev_weight's
mw = {'horizon_multiples': [{'metric': 'EV/EBITDA', 'value': 10.0}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/EBITDA', mode='own', x='ev', own='ZZZ', w={'ZZZ': 0.7}, struck='2026-11-02')], mw)
assert same.same_rounded(10.0 * 1.07, repr(float(mw['horizon_multiples'][0]['value']))) and mw['horizon_multiples'][0]['remark']['ref']['ZZZ']['w'] == 0.7, mw
# a SOTP part following a leg (META's Family of Apps, 2026-12-10): moves by the leg's multiplier; spec_problems counts it covered
ms = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'sotp': {'parts': [{'name': 'Apps', 'method': 'multiple', 'multiple': 16.0}]}}
SL = [dict(metric='P/E', mode='own', x='px', own='ZZZ', struck='2026-11-02'), dict(sotp='Apps', mode='follow', follow='P/E#0', struck='2026-11-02')]
mr.remark_set('ZZZ', '2026-12-01', SL, ms)
assert same.same_rounded(16.0 * 1.1, repr(float(ms['sotp']['parts'][0]['multiple']))) and same.same_rounded(22.0, repr(float(ms['horizon_multiples'][0]['value']))), ms
assert mr.spec_problems('2026-12-01', 'ZZZ', ms, {'rounds': {'ZZZ': '2026-12-01'}, 'names': {'ZZZ': SL}}) == []
# coupled item booked at an exact tie (AMZN Leo 1,915 x 22.75 = 43,566.25 booked as 43,566.2 by round()): passes; a real 0.1 gap does not
mc = {'horizon_multiples': [{'metric': 'P/E', 'value': 22.75}], 'adjustments': [{'name': 'Leo add-back', 'value': 43566.2}]}
cc = dict(target='Leo add-back', kind='adjustment', fixed=0.0, terms=[dict(leg='P/E#0', coef=1915.0)])
assert mr.coupled_check(mc, cc) is None, mr.coupled_check(mc, cc)
mc['adjustments'][0]['value'] = 43566.3; assert mr.coupled_check(mc, cc) is None   # half-up print of the tie
mc['adjustments'][0]['value'] = 43566.1; assert mr.coupled_check(mc, cc)            # off by 0.1: refused
mc['adjustments'][0]['value'] = 43566.4; assert mr.coupled_check(mc, cc)
print('test_multiple_remark: ok')
