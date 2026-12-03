"""A case's annual EBIT margin delta moves the forecast quarters by the delta itself (model_engine.margin_delta_share): ABT's
2026-11-27 downside (-1.2pt) on FY2026, with three quarters reported, used to land the whole year's EBIT change in Q4
(-4.6pt there, EPS 1.485 -> 1.194). Reported quarters stay as filed; fully forecast years take the delta on the full year,
as before. python3 test_margin_delta_share.py"""
import sys, os, io, contextlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_engine as ME

d = ME.load(os.path.join(ME.HERE, 'runs/2026-11-27/ABT/supervisor.json')); mi = ME.extract(d); a = d['as_of']
m = lambda q: q['ebit'] / q['revenue']
for dm in (-0.012, 0.007):
    with contextlib.redirect_stdout(io.StringIO()):
        b = ME.value(mi, a); r = ME.value(mi, a, deltas={'ebit_margin': dm})
    qb, qr = b['quarters'], r['quarters']
    q4 = next(i for i, q in enumerate(qb) if q['label'] == 'Q4 FY2026')
    for i in range(q4): assert qb[i]['actual'] and abs(qr[i]['ebit'] - qb[i]['ebit']) < 1e-9  # reported quarters as filed
    assert not qb[q4]['actual'] and abs(m(qr[q4]) - m(qb[q4]) - dm) < 1e-9, (dm, m(qr[q4]) - m(qb[q4]))  # the old code: -4.6pt / +2.8pt
    for yb, yr in zip(b['rows'][1:3], r['rows'][1:3]):  # fully forecast years: the year moves by the delta on its full revenue
        assert abs(yr['ebit'] - yb['ebit'] - dm * yb['revenue']) < 1e-6 * yb['revenue']
fs = ME.forecast_share(ME.resolve_drivers(mi))
assert 0 < fs[0] < 0.4 and all(abs(x - 1) < 1e-12 for x in fs[1:])  # FY2026: one quarter left
print('test_margin_delta_share: ok')
