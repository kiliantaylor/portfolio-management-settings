"""Offline tests for name_history.py (python3 valuation/test_name_history.py)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import name_history as nh

LOG = """MOD    spot 135.66  target 148.37 (+9.4%)  TP 165.10  SL 85.76 [noise floor (2 x 1M IV)]  P(gain) 72%  mkt tgt 138.06  llm tgt 147.11  agents [203.38, 194.08, 179.04, 194.88, 193.97]  sup=low  research leg: standard model 147.30
MODX   spot 1.00  target 2.00 (+100.0%)  mkt tgt 1  llm tgt 1  agents [1]  sup=low  research leg: standard model 1
MOD    n=  9 eff=  7.9 flat=   242.17 weighted=    228.4 spot=135.66
MOD    buy   0 sh = $      0 ( 0.0% of wealth,  0.0% of risk)  Autos  binding=below_beta_return mu=+0.153 sigma=0.420 cap=0.000 w*=0.000
MOD    score +0.0087 at 8 sh  mu_ens +0.151   BLOCKED
MOD    Dec 2026 ours 1.2361 street 1.21 gap +2.2%
MOD    score +0.0080 at 8 sh  mu_ens +0.151   BLOCKED
"""


def test_parse():
    d = nh.parse_log(LOG, 'MOD')
    assert d['target'] == 148.37 and d['spot'] == 135.66 and d['upside'] == 9.4, d
    assert (d['mkt'], d['llm'], d['model']) == (138.06, 147.11, 147.30), d
    assert d['agents'] == 194.08 and d['street'] == 228.4 and d['street_n'] == 9
    assert d['buy'] == 0 and d['binding'] == 'below_beta_return' and d['status'] == 'BLOCKED' and d['score'] == 0.008
    assert d['eps'] == 1.2361 and d['eps_street'] == 1.21
    assert nh.parse_log(LOG, 'MO') == {}


def test_in_force_and_table():
    logs = {'2026-11-12': LOG.replace('148.37', '114.89'), '2026-11-13': LOG}
    rows = nh.history('MOD', '2026-11-01', '2026-11-30', read=lambda d, s, n: logs[d].encode(), logs=sorted(logs))
    assert nh.in_force(rows, '2026-11-13')['target'] == 114.89
    assert nh.in_force(rows, '2026-11-12') is None
    t = nh.table(rows, [dict(date='2026-11-13', side='sell', shares=11, price=138.89)])
    assert 'sell 11@138.89' in t and '148.37' in t


if __name__ == '__main__':
    test_parse(); test_in_force_and_table(); print('ok')
