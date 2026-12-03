"""Definition tests (RULES.md 29; 2026-11-30 math audit). Each test checks a number against the DEFINITION of the statistic its
name claims (a median has P = 0.5, a mean is the integral, a tilt moves the centre by exactly its log shift, a floor compares
like with like, an overlapping-window standard error does not shrink with re-marks). Synthetic cases always run; live cases
read the newest runs/D (D = latest folder with portfolio.json) and check every name.

Known violations (data/method_factors.json known_violations) are reported, not failed; a NEW violation fails, and so does a
listed one that no longer happens (take it off the list).   python3 test_math_definitions.py"""
import glob, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'scoring'))
import combine as C
N, Ninv = C.N, C.Ninv
KNOWN = set((json.load(open(os.path.join(HERE, 'data', 'method_factors.json'))).get('known_violations') or {}))
found, fails = set(), []


def ok(cond, msg):
    if not cond: fails.append(msg)


def violation(key, cond, msg):
    """cond True = the definition is violated. Known keys are recorded; unknown ones fail."""
    if cond:
        found.add(key)
        if key not in KNOWN: fails.append(f'NEW VIOLATION {key}: {msg}')


def page_date():
    ds = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(HERE, 'runs', '*', 'portfolio.json')))
    return ds[-1] if ds else None


# ---------------------------------------------------------------- synthetic
def synthetic():
    # split lognormal (model_engine.run_set): median, quantiles and mean by their definitions
    b, sd, su = 100.0, 0.25, 0.40; Z90 = Ninv(0.9)
    P = lambda K: 1 - N(math.log(K / b) / (sd if K < b else su))
    ok(abs(P(b) - 0.5) < 1e-12, 'split lognormal: P(median) != 0.5')
    ok(abs(P(b * math.exp(-Z90 * sd)) - 0.9) < 1e-6 and abs(P(b * math.exp(Z90 * su)) - 0.1) < 1e-6, 'split lognormal: q10/q90')
    mean_formula = b * (math.exp(sd ** 2 / 2) * N(-sd) + math.exp(su ** 2 / 2) * N(su))
    g = [b * math.exp(-8 + 16 * i / 40000) for i in range(40001)]
    mean_num = g[0] + sum((P(g[i]) + P(g[i - 1])) / 2 * (g[i] - g[i - 1]) for i in range(1, len(g)))
    ok(abs(mean_formula / mean_num - 1) < 1e-4, f'split lognormal mean formula {mean_formula:.4f} vs integral {mean_num:.4f}')
    # split Student-t (model_engine.split_t, Kilian 2026-12-03 card 'Split-t, recent tails'): P10 / median / P90 at the split
    # lognormal's points, tails beyond fatter, mean = the TAIL_GRID midpoint-quantile average of the price
    import model_engine as E
    Pt, mt, qt = E.split_t(b, sd, su)
    ok(abs(Pt(b) - 0.5) < 1e-12, 'split t: P(median) != 0.5')
    ok(abs(Pt(b * math.exp(-Z90 * sd)) - 0.9) < 1e-9 and abs(Pt(b * math.exp(Z90 * su)) - 0.1) < 1e-9, 'split t: q10/q90 off the lognormal anchors')
    ok(abs(qt['q10'] / (b * math.exp(-Z90 * sd)) - 1) < 1e-9 and abs(qt['q90'] / (b * math.exp(Z90 * su)) - 1) < 1e-9, 'split t: quantiles q10/q90')
    ok(Pt(b * math.exp(-3 * sd)) < P(b * math.exp(-3 * sd)) and Pt(b * math.exp(3 * su)) > P(b * math.exp(3 * su)), 'split t: tails not fatter than the lognormal')
    for k in ('q25', 'q75'): ok(abs(Pt(qt[k]) - (1 - int(k[1:]) / 100)) < 1e-9, f'split t: {k} not the quantile of its own P')
    cdf, qf, grid = E.tail_shape(); n = len(grid)
    lo_, hi_ = qf(0.5 / n), qf(1 - 0.5 / n)
    gg = [lo_ + (hi_ - lo_) * i / 200000 for i in range(200001)]  # mean of the price over the same quantile range by its CDF
    ex = lambda z: b * math.exp((sd if z < 0 else su) * z)
    m_num = sum((ex(gg[i]) + ex(gg[i - 1])) / 2 * (cdf(gg[i]) - cdf(gg[i - 1])) for i in range(1, len(gg))) / (1 - 1 / n)
    ok(abs(mt / m_num - 1) < 2e-3, f'split t mean {mt:.4f} vs integral over P{50 / n:.3f}..P{100 - 50 / n:.3f} {m_num:.4f}')
    # allocate.moments: lognormal mean / s.d. identity
    import allocate as A
    s = 0.35; S = 100.0; med = 110.0; mean = med * math.exp(s * s / 2)
    res = dict(symbol='ZZZZ', spot=S, expected=mean, quantiles=dict(q10=med * math.exp(-1.2816 * s), q90=med * math.exp(1.2816 * s)))
    mu, sig = A.moments(res)
    true_sd = mean * math.sqrt(math.exp(s * s) - 1) / S
    ok(abs(mu - (mean / S - 1)) < 1e-9 and abs(sig / true_sd - 1) < 1e-3, f'allocate.moments: sd {sig:.4f} vs lognormal {true_sd:.4f}')
    # combine.touch_prob: zero drift, reflection principle P(touch) = 2 P(end beyond)
    T = 1.0; v = 0.3; sf = lambda K: 1 - N(math.log(K / S) / (v * math.sqrt(T)))
    L = 80.0; p_end = 1 - sf(L)
    ok(abs(C.touch_prob(S, L, T, sf, S) - 2 * p_end) < 1e-3, 'touch_prob: zero-drift reflection 2 x P(end below)')
    # The buy floor is an ODDS rule (Kilian card 2026-11-30 'Keep median, relabel as odds'): bought at Entry below, the median
    # 12-month outcome (target + dividends) earns exactly the bar, so P(return > bar) = 50%. A zero-edge name (mean = bar) fails
    # it by about s^2/2 by design (margin of safety at entry; fewer marginal buys and swaps).
    bar = 0.12; s = 0.40; target = S * (1 + bar)
    old_basis = A.BAR_BASIS
    try:
        A.BAR_BASIS = 'target'; import divs; dy0 = divs.dy; divs.dy = lambda *a: 0.0
        r_tested = A.bar_return('ZZZZ', None, target, S)
    finally:
        A.BAR_BASIS = old_basis; divs.dy = dy0
    p_beat = 1 - N(math.log(S * (1 + bar) / target) / s)
    ok(abs(r_tested - bar) < 1e-6 and abs(p_beat - 0.5) < 1e-9,
       f'buy floor = 50% odds of beating the bar: median return tested {r_tested:.4f} vs bar {bar:.4f}, P(beat) {p_beat:.3f}')
    # scoring: 500 daily re-marks of two 12-month outcomes are 2 observations, not 500
    import datetime as dt
    from scores import overlap_mean_se
    by = {(dt.date(2025, 1, 2) + dt.timedelta(days=i * 365 // 250)).isoformat(): [1.0 if i < 250 else -1.0] for i in range(500)}
    mu_, se, n, w = overlap_mean_se(by)
    ok(se is not None and se > 0.3, f'overlapping 12m scoring s.e. {se} (two independent outcomes give ~0.5; s.d./sqrt(500) gives 0.045)')
    # model_engine.deal_mix: the key named median must be the mixture's median
    import model_engine as ME
    import types
    out = dict(median=100.0, mean=105.0, quantiles={}, p10_p90={}, P=lambda K: 1 - N(math.log(K / 100.0) / 0.3), base=dict(horizon='2027-11-30', horizon_value=100.0))
    ev = [dict(name='x', probability=0.7, probability_basis='test', price_per_share=130.0, deal_sd_log=0.03)]
    try:
        d = ME.deal_mix(ev, out)
        violation('deal_mix_median_is_weighted_average', abs(out['P'](out['median']) - 0.5) > 0.01,
                  f"deal_mix median {out['median']:.2f} has P = {out['P'](out['median']):.3f}; the mixture median is {d['median_mixture']:.2f}")
    except Exception as e: fails.append(f'deal_mix synthetic case failed to run: {e}')


# ---------------------------------------------------------------- live
def live(D):
    import conviction as CV
    rows = CV.fractions(D)
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', D, '*', 'result.json'))):
        r = json.load(open(f)); s = r['symbol']; Ks = [l['K'] for l in r['ladder']]; S = r['spot']
        lo, hi = S * 0.01, S * 20
        q = lambda col: C.quantile(C.survival_fn(Ks, [C.clip(l[col]) for l in r['ladder']]), .5, lo, hi)
        ok(abs(q('final') / r['target'] - 1) < 2e-3, f'{s}: target {r["target"]} is not the median of the final ladder ({q("final"):.4f})')
        # every log shift on result.json is a registered tilt (or Platt), and the target moved by exactly their sum
        shifts = {k for k, v in r.items() if isinstance(v, dict) and 'log_shift' in v and k != 'platt'}
        ok(shifts <= set(C.TILT_KEYS), f'{s}: result.json carries shifts {sorted(shifts - set(C.TILT_KEYS))} that combine.TILT_KEYS does not list')
        lt = sum(((r.get(k) or {}).get('log_shift') or 0.0) for k in C.TILT_KEYS)
        wm = r['method']['w_market']
        blend = [wm * l['market'] + (1 - wm) * l['llm_platt'] for l in r['ladder']]
        med0 = C.quantile(C.survival_fn(Ks, [C.clip(p) for p in C.monotone(blend)]), .5, lo, hi)
        ok(abs(math.log(r['target'] / med0) - lt) < 0.006, f'{s}: target / untilted median = {math.log(r["target"] / med0):+.4f} log, tilts sum {lt:+.4f}')
        # model research leg: its median sits on the engine model target (no centring shift; the engine target is a median)
        rl = r.get('research_leg') or {}
        if rl.get('source') in C.MODEL_SOURCES and rl.get('model_target'):
            # 1.5%: the 15-strike ladder (1.75x, 2x, 2.5x spot at the top) re-samples the leg; NVDA 11-27 sits 1.1% low on it (audit 2026-11-30)
            ok(abs(q('llm_platt') / rl['model_target'] - 1) < 0.015, f"{s}: research-leg median {q('llm_platt'):.2f} is not the engine model target {rl['model_target']:.2f}")
            me = os.path.join(HERE, 'runs', r['research_as_of'], s, 'model_engine.json')
            if os.path.exists(me):
                st = json.load(open(me))['sets'].get('supervisor') or {}
                if st.get('deal'): violation('deal_mix_median_is_weighted_average', abs(st['deal']['median_mixture'] / st['median'] - 1) > 1e-3, f'{s}: deal median')
                elif st.get('median'): ok(abs(st['median'] / rl['model_target'] - 1) < 1e-9, f'{s}: model_target is not the engine set median')
        # means are exact (2026-11-30, Kilian "fix the options mean too"): options leg = forward x (1 + premium)^T, the pool mean is
        # the weighted mean of the legs, scaled by e^tilt; never a 15-strike ladder integral (its tail overstated wide names up to 6%)
        mp = r.get('mean_parts')
        if mp:
            pr = json.load(open(os.path.join(HERE, 'priors', D, f'{s}.json')))
            ok(abs(mp['market'] / (pr['forward'] * (1 + pr['premium']) ** pr['horizon_years']) - 1) < 1e-4, f'{s}: options-leg mean is not forward x (1 + premium)^T')
            e_ = ((1 - mp['w_analyst']) * (wm * mp['market'] + (1 - wm) * mp['research']) + mp['w_analyst'] * mp['analysts']) * math.exp(mp['tilt_log'])
            ok(abs(r['expected'] / e_ - 1) < 1e-4, f"{s}: expected {r['expected']} is not the pool of the exact leg means ({e_:.4f})")
            ok(abs(mp['tilt_log'] - lt) < 1e-6, f'{s}: mean_parts tilt is not the sum of combine.TILT_KEYS')
        # conviction: the options part carries no tilt, and the parts add up to mu
        c = rows.get(s)
        if c:
            ok(abs(c['mu_market'] + c['tilt'] + c['alpha'] - c['mu']) < 2e-4, f'{s}: conviction parts do not add to mu')
            m_untilted = c['mu_market'] - __import__('divs').dy(s, S)
            ok(abs(c['tilt'] - (1 + m_untilted) * (math.exp(lt) - 1)) < 2e-4, f"{s}: conviction tilt {c['tilt']} is not (1 + m)(e^t - 1) over all of combine.TILT_KEYS (t {lt:+.4f})")


if __name__ == '__main__':
    synthetic()
    D = sys.argv[1] if len(sys.argv) > 1 else page_date()
    if D: live(D)
    stale = KNOWN - found - {k for k in KNOWN if k.startswith('_')}
    for k in stale: fails.append(f'known violation {k} no longer happens: take it off data/method_factors.json known_violations')
    for k in sorted(found & KNOWN): print('KNOWN VIOLATION (open, see data/method_factors.json):', k)
    if fails:
        print('FAIL'); [print(' -', x) for x in fails]; sys.exit(1)
    print(f'test_math_definitions ok ({D or "synthetic only"})')
