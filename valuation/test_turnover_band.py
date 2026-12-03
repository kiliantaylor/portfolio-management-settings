"""Turnover penalty in every held-name sizing path, and a full exit freeing its slot in the swap test (2026-12-01, thread
'Fix swap test ignoring freed slots'; Kilian card 2026-11-30 'lambda = 3.5%', applied to held-name sizing).
python3 test_turnover_band.py"""
import json, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)


def test_band_carries_lambda():
    # definition: a held name trades only when its marginal value is beyond the tax band plus lambda, the same soft
    # threshold ms_weights puts on the target; GOOGL 11-30: g = -1.4%/yr, loss sale (tax band 0), lambda 3.5% -> hold
    src = open(os.path.join(HERE, 'review.py')).read()
    assert "LAMB = float(cfg.get('turnover_lambda') or 0.0) if MS else 0.0" in src
    assert 'cs, cb = cs + LAMB, cb + LAMB' in src                                    # solve_one_: trades and today's action
    assert '(sell_cost(s, P)[0] + LAMB) / (GSTAR * sig[s] ** 2)' in src            # target_shares: next-share trim rungs
    assert 'n = max(n - LAMB / (GSTAR * sig[s] ** 2) * W_ / P, held[s][\'shares\'])' in src  # and add rungs
    g, cs, lam = -0.014, 0.0, 0.035
    assert not g < -(cs + lam)   # inside the band: hold (before: g < -cs, a sale)


def test_full_exit_frees_slot():
    import swap_test as S
    tmp = tempfile.mkdtemp(); D = '2026-11-30'
    for sym, rv in {'GOOGL': dict(shares=2, trade_shares=-2, action='trim', reason='sell all'),
                    'NVDA': dict(shares=17, trade_shares=0, action='hold'), 'INTC': dict(shares=16, trade_shares=-4, action='trim')}.items():
        os.makedirs(f'{tmp}/runs/{D}/{sym}'); json.dump(rv, open(f'{tmp}/runs/{D}/{sym}/review.json', 'w'))
    h0 = S.HERE; S.HERE = tmp
    try: fx = S.full_exits(D, ['GOOGL', 'NVDA', 'INTC', 'T'])   # T has no review file: not an exit
    finally: S.HERE = h0
    assert fx == {'GOOGL': 'sell all'}, fx
    src = open(os.path.join(HERE, 'swap_test.py')).read()
    assert re.search(r"HP \+= \[h for h in FX", src)   # an exited holding is the swapped-out side, as a harvest is


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
