"""relative_dates.py (RULES 47, Kilian 2026-12-10, INTC Oregon Intel 3). python3 test_relative_dates.py"""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import relative_dates as R

LAB = [f'Q{q} FY{y}' for y in (2025, 2026, 2027, 2028) for q in (1, 2, 3, 4)]
INTC = dict(quarters=dict(labels=LAB, ends=[f'{y}-{m}' for y in (2025, 2026, 2027, 2028) for m in ('03-29', '06-28', '09-27', '12-27')]))
NV_LAB = [f'Q{q} FY{y}' for y in (2026, 2027, 2028) for q in (1, 2, 3, 4)]
NVDA = dict(quarters=dict(labels=NV_LAB, ends=['2025-04-27', '2025-07-27', '2025-10-26', '2026-01-25', '2026-04-26', '2026-07-26',
                                                '2026-10-25', '2027-01-31', '2027-05-02', '2027-08-01', '2027-10-31', '2028-01-30']))


def rules(t, RI=INTC, src=None):
    return [p[0] for r in R.scan(t, R.Cal(RI), src) for p in r['problems']]


Q = "Lip-Bu Tan (CEO) plans 'in the second half of next year to be in the production'"
assert rules(Q + " (said 2026-10-29, so H2 2027).") == [], 'the correct resolution passes'
assert rules(Q + " (said 2026-10-29: H2 2028).") == ['relative-date-wrong'], 'a wrong year is refused'
assert rules(Q + " (said 2026-10-29).") == ['relative-date-unresolved'], 'no period written'
assert rules(Q + " (no date given).") == ['relative-date-deleted'], 'gatefix_1209 deleted the date'
assert rules(Q + ".") == ['relative-date-undated']
assert rules(Q + " [src 1].", src=[dict(title='Intel Q3 2026 call', date='2026-10-29')]) == ['relative-date-unresolved'], 'src date used'
assert rules(Q + " (said 2026-10-29: H2 2027), so the step lands in Q3 FY2028.") == ['relative-date-placement'], 'the INTC miss'
assert rules(Q + " (said 2026-10-29: H2 2027); the wafer-to-product cycle takes one to two quarters, so the step lands in Q1 FY2028.") == [], 'stated lag'
assert rules(Q + " (said 2026-10-29: H2 2027); the wafer-to-product cycle takes one to two quarters, so the step lands in Q3 FY2028.") == ['relative-date-placement']
assert rules(Q + ", next year being 2027 (2026-10-29).") == [], 'year-level resolution of the phrase'
# the CFO's implicit year: Oct-2026 'back half of the year' = H2 2027 (H2 2026 was under way)
B = "'a lot of that doesn't hit until the back half of the year' (Zinsner, CFO, 2026-10-29: H2 {})"
assert rules(B.format(2027)) == [] and rules(B.format(2026)) == ['relative-date-wrong']
assert rules("capacity in H2 2027 ('a lot of that doesn't hit until the back half of the year', Zinsner, CFO, 2026-10-29)") == [], 'period before the quote'
# fiscal calendar: NVDA FY2028 = Feb 2027 - Jan 2028; 'next year' on 2026-11-19 is 2027 or FY2028, never FY2029
for ann, ok in (('FY2028', True), ('2027', True), ('FY2029', False), ('2028', False)):
    assert (rules(f"Rubin 'next year' (said 2026-11-19: {ann}).", NVDA) == []) == ok, ann
# earnings-call quarters: on an Aug-20 call 'this quarter' is the reported or the current quarter, 'next quarter' the guided one
assert rules("'we added people this quarter' (said 2026-08-20: Q2 FY2027)", NVDA) == []
assert rules("'next quarter' (said 2026-08-20: Q3 FY2027)", NVDA) == []
assert rules("'next quarter' (said 2026-08-20: Q1 FY2028)", NVDA) == ['relative-date-wrong']
# not a relative date: the quote names the year; a period naming a source is not an annotation
assert rules("'about 10GW by year-end 2027' [src 1]", src=[dict(date='2026-10-13')]) == []
assert rules("'roughly a quarter of our business next year' (Kress, CFO, Q2 FY27 call, 2026-08-26)", NVDA) == ['relative-date-unresolved']
# history text is not checked
assert rules("BEFORE: 'next year' (said 2026-10-29: 2031)") == []
# fix step: a resolved date dropped or changed
S0 = dict(model=dict(reconciled_inputs=dict(INTC, drivers=[dict(id='d', derivation=Q + " (said 2026-10-29: H2 2027).")])), sources=[])
S1 = copy.deepcopy(S0); S1['model']['reconciled_inputs']['drivers'][0]['derivation'] = Q + " (no date given)."
assert R.fix_findings(S0, S1) and not R.fix_findings(S0, copy.deepcopy(S0))
assert R.model_problems(S1['model']['reconciled_inputs'])[0]['rule'] == 'relative-date-deleted'
# annotate: a quote repeated in one text, the first copy already resolved, gets its period on the unresolved copy, once
Q2 = "'the second half of next year'"
S2 = dict(model=dict(reconciled_inputs=dict(INTC, drivers=[dict(id='d', derivation=f"Tan: {Q2} (said 2026-10-29: H2 2027); again {Q2}; end.")])), sources=[])
assert R.annotate(S2, [('second half of next year', 'said 2026-10-29: H2 2027')]) == 1
d2 = S2['model']['reconciled_inputs']['drivers'][0]['derivation']
assert d2.count('(said 2026-10-29: H2 2027)') == 2 and '(said 2026-10-29: H2 2027) (said' not in d2, d2
print('test_relative_dates: ok')
