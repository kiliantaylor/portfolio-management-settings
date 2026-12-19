"""pick_check.py (RULES 49, Kilian 2026-12-10, INTC 11-24 pick). python3 test_pick_check.py"""
import copy, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = os.path.join(T, 'runs')
sys.path.insert(0, HERE)
import pick_check as P

LAB = [f'Q{q} FY{y}' for y in (2026, 2027, 2028) for q in (1, 2, 3, 4)]
ENDS = [f'{y}-{m}' for y in (2026, 2027, 2028) for m in ('03-28', '06-27', '09-26', '12-26')]
GATED = [5052, 6262, 7318, 8415.7, 8415.7, 8715.7, 9587.3, 10458.8, 11330.4, 12202.0, 12202.0, 12202.0]
PICKED = [5052, 6262, 7318, 8415.7, 8100, 8500, 9300, 10100, 9688.8, 10434.1, 10434.1, 10434.1]
DER = ("the +40% substrate capacity phased in from Q3 FY27; Intel 3 constraint and the +40% substrate capacity mostly in H2 2027 [src 1].")


def S(q, der=DER, cards=()):
    return dict(sources=[dict(title='Intel Q3 2026 earnings call transcript', url='https://x', date='2026-10-30')],
                judgment_calls_for_kilian=list(cards),
                model=dict(reconciled_inputs=dict(quarters=dict(labels=LAB, ends=ENDS, actual=4),
                                                  drivers=[dict(id='dcai_rev', quarters=list(q), basis='estimate', derivation=der, source='[src 1]'),
                                                           dict(id='other', quarters=[1.0] * 12, basis='estimate', derivation='flat')])))


def put(U, s, S0, S1):
    rd = os.path.join(T, 'runs', U, s); os.makedirs(os.path.join(rd, 'gate'), exist_ok=True)
    json.dump(S0, open(os.path.join(rd, 'gate', 'supervisor_r1.json'), 'w')); json.dump(S1, open(os.path.join(rd, 'supervisor.json'), 'w'))
    return rd


def rules(U, s, recheck=True): return [i.split('|')[0] for i, _ in P.problems(U, s, recheck)]


# 1. the INTC 11-24 pick: FY2028 spread on a template shape, Q1 FY28 falls against the dated H2 2027 capacity
put('D1', 'INTC', S(GATED), S(PICKED))
r = rules('D1', 'INTC')
assert r.count('pick-dated-contradiction') == 1 and 'pick-recheck-missing' in r, r
assert [i for i, _ in P.problems('D1', 'INTC') if 'Q1 FY2028' in i], 'names the quarter'
# only the changed row needs a checker
assert sum(1 for i, _ in P.problems('D1', 'INTC') if i.startswith('pick-recheck-missing|driver dcai_rev')) == 1
assert not [i for i, _ in P.problems('D1', 'INTC') if 'driver other' in i]
# 2. a picked path that keeps the dated ramp passes the script (the checker still has to see it)
OK = [5052, 6262, 7318, 8415.7, 8100, 8500, 9300, 10100, 10400, 10600, 10800, 11000]
put('D2', 'INTC', S(GATED), S(OK))
assert rules('D2', 'INTC') == ['pick-recheck-missing'], rules('D2', 'INTC')
# 3. checker result recorded for the current values -> clean; a later change re-opens it
f = os.path.join(T, 'agent.json'); json.dump(dict(rows=[dict(row='driver dcai_rev', verdict='supported', statement='s', source='src 1', period='H2 2027', why='ramp kept')]), open(f, 'w'))
P.record('D2', 'INTC', f)
assert rules('D2', 'INTC') == [], rules('D2', 'INTC')
put('D2', 'INTC', S(GATED), S(OK[:-1] + [11100]))
assert rules('D2', 'INTC') == ['pick-recheck-missing']
# 4. checker says contradicts -> refused until a decided card names the hit
put('D3', 'INTC', S(GATED), S(OK))
json.dump(dict(rows=[dict(row='driver dcai_rev', verdict='contradicts', statement='s', source='src 1', period='H2 2027', why='x')]), open(f, 'w'))
P.record('D3', 'INTC', f)
(i, _), = P.problems('D3', 'INTC'); assert i.startswith('pick-recheck-failed'), i
put('D3', 'INTC', S(GATED), S(OK, cards=[dict(item='dcai_rev', pick_check=i, status='decided', card_id='cmsg_x')]))
assert rules('D3', 'INTC') == []
# an undecided card does not close it
put('D3', 'INTC', S(GATED), S(OK, cards=[dict(item='dcai_rev', pick_check=i, status='open', card_id='cmsg_x')]))
assert rules('D3', 'INTC') == ['pick-recheck-failed']
# 5. the script hit is closed only by a card naming its id (values hash included)
put('D4', 'INTC', S(GATED), S(PICKED))
hid = [i for i, _ in P.problems('D4', 'INTC') if i.startswith('pick-dated')][0]
put('D4', 'INTC', S(GATED), S(PICKED, cards=[dict(pick_check=hid, status='decided', card_id='cmsg_y')]))
assert 'pick-dated-contradiction' not in rules('D4', 'INTC')
# 6. a gate fix that deletes a date (INTC 12-09: 'H2 2027' -> '(no date given)'), with the path unchanged
put('D5', 'INTC', S(GATED), S(GATED, der=DER.replace('mostly in H2 2027', 'mostly (no date given)')))
assert rules('D5', 'INTC') == ['pick-date-dropped'], rules('D5', 'INTC')
put('D6', 'INTC', S(GATED), S(GATED, der=DER.replace(' in H2 2027', '')))
assert rules('D6', 'INTC') == ['pick-date-dropped'], rules('D6', 'INTC')
# a date changed to another period is not a drop (relative_dates.py judges whether it is right)
put('D7', 'INTC', S(GATED), S(GATED, der=DER.replace('H2 2027', 'H1 2028')))
assert rules('D7', 'INTC') == [], rules('D7', 'INTC')
# 7. whole-year and source-name periods are not quarter timing; a step down placed in a half is honoured both ways
put('D8', 'INTC', S(GATED, der='server CPU units +30% in 2027; Q3 2026 call growth.'), S(PICKED, der='server CPU units +30% in 2027; Q3 2026 call growth.'))
assert rules('D8', 'INTC', recheck=False) == [], rules('D8', 'INTC', False)
DN = 'the Fab 28 hit ends: revenue headwind in H1 2027 from the moratorium.'
G2 = [5052, 6262, 7318, 8415.7, 8000, 7900, 8500, 9000, 9500, 10000, 10500, 11000]
P2 = [5052, 6262, 7318, 8415.7, 8600, 8700, 8800, 9000, 9500, 10000, 10500, 11000]
put('D9', 'INTC', S(G2, der=DN), S(P2, der=DN))
assert 'pick-dated-contradiction' in rules('D9', 'INTC', False), rules('D9', 'INTC', False)
# 8. no gate snapshot: nothing to compare (a round not gated yet is refused by the clean-audit check instead)
os.makedirs(os.path.join(T, 'runs', 'D0', 'X'), exist_ok=True); json.dump(S(GATED), open(os.path.join(T, 'runs', 'D0', 'X', 'supervisor.json'), 'w'))
assert P.problems('D0', 'X') == []
# 9. refuse exits with the RULES 49 message
try: P.refuse('D1', 'INTC', 'finish'); raise AssertionError('not refused')
except SystemExit as e: assert 'RULES 49' in str(e) and 'pick_check' in str(e)
# 10. record refuses a row that did not change or a bad verdict
json.dump(dict(rows=[dict(row='driver other', verdict='supported', why='x')]), open(f, 'w'))
try: P.record('D1', 'INTC', f); raise AssertionError('not refused')
except SystemExit as e: assert 'not a row changed' in str(e)
# 11. name_update.py wires it into finish/fix and gate rounds >= 2
src = open(os.path.join(HERE, 'name_update.py')).read()
assert "pick_check.refuse(U, s, 'finish')" in src.split('def _finish_tail')[1], '_finish_tail (finish and fix) refuses'
assert 'pick_check.dropped' in src.split('def gate(')[1].split('def sheet_host')[0], 'gate round >= 2 refuses a deleted date'
# 12. RULES 51 seasonality (ABT / COHR 2026-12-10): the seasonal reading only drops hits. Filed Q2 and Q4 fall; at Q4 FY2027 the gated
# path falls with y/y growth rising (seasonal) and the new path falls with y/y growth falling: the raw move is unchanged, so no hit
G12 = [100, 90, 100, 90, 110, 100, 112, 110, 120, 125, 130, 135]
N12 = [100, 90, 100, 90, 110, 100, 112, 99, 120, 125, 130, 135]
put('D12', 'COHR', S(G12), S(N12))
assert 'pick-dated-contradiction' not in rules('D12', 'COHR', recheck=False), rules('D12', 'COHR', recheck=False)
# the ABT form: filed Q4 -> Q1 rises; a new Q1 rise with y/y growth falling has no direction, so it does not reverse a gated fall
assert P._sdir([675, 755, 705, 730, 788, 861, 873, 931.5, 941.6], 8, [f'Q{q} FY{y}' for y in (2025, 2026, 2027) for q in (1, 2, 3, 4)], 8) == 0
# the brief names each script finding by the id the recorder reads, and gives the "refutes" format (2026-12-14 T hi_arpu)
put('DB', 'INTC', S(GATED), S(PICKED))
_ids = [i for i, _ in P.problems('DB', 'INTC', recheck=False) if i.startswith('pick-dated-contradiction|')]
assert _ids, 'fixture must carry a dated hit'
P.brief('DB', 'INTC')
_b = open(os.path.join(T, 'runs', 'DB', 'INTC', 'gate', 'brief_pick_check.md')).read()
assert all(i in _b for i in _ids), 'brief must list every dated hit by id'
assert '"refutes": [{"hit"' in _b, 'brief must give the refutes format'
# 13. Kilian 2026-12-14 CRDO "WHY IS IT A CARD THEN STOP DOING THIS": a hit fixed on filed data, or a sweep booking its middle, is
# closed by the thread (no card) unless an option moves the target over 5% or it is a method change
def SC(cards):
    x = S(OK, cards=cards); x['sources'].append(dict(title='Credo Form 10-Q for the quarter ended 2026-10-31', url='https://www.sec.gov/x', date='2026-12-02'))
    return x
def CARD(i, fe=(-0.39, -1.43, 0.64), src=('src 2',), q='How much of the rest counts?', booked='Low'):
    return dict(item='dcai_rev', pick_check=i, status='open', question=q,
                options=[dict(label=l, fv_effect_pct=e, sources=list(src), reasoning='r', booked=(l == booked) or None) for l, e in zip(('Mid', 'Low', 'High', 'Extra'), fe)])
json.dump(dict(rows=[dict(row='driver dcai_rev', verdict='contradicts', statement='s', source='src 1', period='H2 2027', why='x')]), open(f, 'w'))
def setup(card):
    put('D13', 'INTC', S(GATED), S(OK)); P.record('D13', 'INTC', f)
    (i, _), = P.problems('D13', 'INTC'); put('D13', 'INTC', S(GATED), SC([card(i)])); return i
def refused(basis, pick, card, why='rebuilt from the three filed 10-Q quarters of customer share', want=''):
    setup(card)
    try: P.close('D13', 'INTC', 0, basis, pick, why); return ''
    except SystemExit as e: assert 'stays a card' in str(e) or 'REFUSED' in str(e), e; assert want in str(e), (want, str(e)); return str(e)
assert refused('filed', 'Low', CARD) == '' and rules('D13', 'INTC') == [], 'filed-data fix closes the hit'
_c = json.load(open(os.path.join(T, 'runs', 'D13', 'INTC', 'supervisor.json')))['judgment_calls_for_kilian'][0]
assert _c['status'] == 'decided' and _c['card_id'] == P.STANDING_1214 and _c['decided']['basis'] == 'filed'
assert refused('sweep', 'Mid', CARD) == '' and rules('D13', 'INTC') == [], 'sweep middle closes the hit'
refused('filed', 'High', CARD, want='booked option')                              # filed basis books the fix as built, no cherry-pick
# a card the thread could close is flagged by judgment_check (zero_move.problems) with the close command
setup(CARD); import zero_move as ZM
_v = [v for v in ZM.problems('D13', 'INTC', trace_it=False) if v['rule'] == 'closable-pick-card']
assert _v and 'pick_check.py close' in _v[0]['why'], _v
setup(lambda i: CARD(i, fe=(-0.39, -6.2, 0.64)))
assert not [v for v in ZM.problems('D13', 'INTC', trace_it=False) if v['rule'] == 'closable-pick-card'], 'a 5%+ option stays a card'
refused('sweep', 'Low', CARD, want='middle')                                        # not the middle
refused('sweep', 'Mid', lambda i: CARD(i, fe=(-0.39, -1.43, 0.64, 1.0)), want='odd')  # no single middle
refused('filed', 'Low', lambda i: CARD(i, src=('src 1',)), want='SEC filing')         # src 1 is a call transcript
refused('filed', 'Low', lambda i: CARD(i, fe=(-0.39, -6.2, 0.64)), want='5.0%')       # a big move is Kilian's
refused('sweep', 'Mid', lambda i: CARD(i, q='Which valuation method for the leg?'), want='method')
refused('filed', 'Low', lambda i: CARD(i), why='short', want='--why')
refused('filed', 'Low', lambda i: CARD('pick-recheck-failed|driver dcai_rev|0000000000'), want='not an open')
assert rules('D13', 'INTC') == ['pick-recheck-failed'], 'a refused close leaves the hit open'
try: P.refuse('D13', 'INTC', 'finish'); raise AssertionError('not refused')
except SystemExit as e: assert 'pick_check.py close' in str(e), 'refuse names the close route'
print('test_pick_check: ok')
