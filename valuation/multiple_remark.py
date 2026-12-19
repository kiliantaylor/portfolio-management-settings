"""Nightly re-mark of spot-derived exit multiples at each close (Kilian 2026-12-02 03:43Z: "my concern with our exit p/e
and other multiple forecasts is that they basically fluctuate with spot, so either re-mark them at each close or find a
better way to forecast multiples"; thread "Forecast exit multiples independent of spot").

Evidence (wrds/results/exit_multiple_anchor/README.md): no spot-free forecast of the 12-month-ahead multiple beats today's
multiple (own 5-year, sector through-cycle and fundamentals fits all lose, book names included), and a month-stale
multiple loses to a fresh one, mostly through stale consensus. So the booked multiple is kept current instead of replaced.

Usage: python3 multiple_remark.py D [SYM ...] [--dry-run] [--no-refresh]

Spec: data/multiple_remark.json, one entry per spot-derived leg (legs built from forecaster or judgment multiples are not
listed and stay as booked). For each live driver-model set (stake_marks.set_file; skipped while a name update is pending):

  X(t)        a price-type multiple per ticker at close t: 'pe' price / calendar-NTM consensus EPS, 'ps' price /
              calendar-NTM consensus revenue ('pe@YYYY-MM-DD': the 12 months from that date, for a leg booked on one
              calendar year, GOOGL's CY2027) (data/estimates snapshots, refreshed here with nasdaq_est.py unless
              --no-refresh), 'pfcf' price / NTM levered FCF = filed TTM FCF margin x consensus revenue of the fiscal year
              covering most of the NTM, both refreshed each night (peer_fcf_feed.py: XBRL as filed by that date, TSM's FS 6-K,
              S&P Global consensus via Stock Analysis), so peer FCF revisions and new filings move FCF-yield legs between
              update rounds (Kilian 2026-12-07), 'ev' EV with the denominator held (w x price ratio + 1 - w, w = market cap / EV at the
              struck close), 'px' price (denominator held: TTM figures, or no consensus feed). A ticker with no usable
              snapshot falls back to 'px' and is flagged.
  reference   X at the leg's struck close (the close the booked multiple was set on), consensus from the snapshot of
              the first re-mark (consensus revisions between the struck date and that first night are not captured;
              every later night is). Stored in the leg's remark block, reset whenever the booked value changes
              (a new round or a scoped fix) or the leg's x changes (re-struck on the same booked value).
  multiplier  mode k_rule: (X_own(t) / X_own(ref))^k x (median X_peers(t) / median X_peers(ref))^(1-k), k = the spec's exit_k
              (0.9, Kilian card 2026-12-02); a leg booked at k_booked != k also takes gap_struck^(k - k_booked), gap_struck =
              own / peer median at its struck close (the booked figures); own null
              holds the own term (NVDA: own multiple kept pre-event, Kilian's event-factor cards); own: k = 1;
              peers: k = 0; follow: another leg's multiplier (follow_part 'peer' takes only its peer ratio); market: as
              k_rule with the peer median replaced by the median FCF multiple of the top-1000 US common (1 / median NTM FCF
              yield, data/market_fcf/median.json by market_fcf_feed.py), for FCF-yield legs of names without usable peers
              (Kilian card 2026-12-07 'Market median, k 0.9'; wrds/results/nonpeer_fcf_leg/README.md).
  value       booked x multiplier for a multiple, booked / multiplier for a yield (FCF yield); with offset o and growth
              factor g (a carded peer median less a fixed discount): ((booked / g + o) x multiplier - o) x g.

Writes the re-marked value into the leg (horizon_multiples[].value or segments[].multiple) with remark {booked_value,
value, date, struck, multiplier, own, peers, ...}, revalues the set (model_engine.py run U SYM) so combine.py reads it,
and writes runs/D/multiple_remark.json. Nightly step 2h3, after buyback_reprice.py.

Judgment alternatives that type a re-marked leg's figure (or a coupled item's) ride the same re-mark (follow_alts: struck_value
= the typed figure on the booked basis, struck_on = that booked figure, value = alt_map of it tonight), so they size their own
method, not the re-mark; alt_problems refuses one that is not (judgment_check.check). Also run by judgment_check.py size.

Coupled items (spec coupled[SYM]): an adjustment (or kind 'segment': a segment's ntm_metric) capitalised at a re-marked leg's
multiple, e.g. GOOGL's Waymo and Isomorphic loss add-backs that cancel the Other Bets loss at the same multiple, is re-marked
with it: value = fixed + sum(coef x the leg's value now). The spec must reproduce the booked item (fixed + coef x booked leg,
within tol, default $0.5M) or the item is left as is and reported; spec_problems refuses a round whose coupled entries do not
reproduce it, or whose loss add-back adjustments are in neither coupled nor held."""
import concurrent.futures as cf, copy, datetime as dt, json, os, statistics, subprocess, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
import same
import model_engine as me
from stake_marks import set_file
from buyback_reprice import target
import peer_fcf_feed as PF
SPEC = os.path.join(HERE, 'data', 'multiple_remark.json')
EST = os.path.join(HERE, 'data', 'estimates')
YIELD = ('FCF yield',)
_px = {}


def closes(t):
    if t in _px: return _px[t]
    out = {}
    f = os.path.join(HERE, 'data', f'daily_{t}.csv')
    if os.path.exists(f):
        for r in open(f).read().strip().split('\n')[1:]:
            c = r.split(',')
            try: out[c[0]] = float(c[4])
            except Exception: pass
    try:
        u = f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=6mo&interval=1d'
        r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30))['chart']['result'][0]
        for ts, c in zip(r['timestamp'], r['indicators']['quote'][0]['close']):
            if c is not None: out.setdefault(dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime('%Y-%m-%d'), float(c))
    except Exception: pass
    _px[t] = out; return out


def close(t, D, exact=True):
    c = closes(t)
    if D in c: return c[D]
    if exact: raise ValueError(f'no {D} close for {t}')
    ks = [k for k in sorted(c) if k <= D]
    if not ks: raise ValueError(f'no close on or before {D} for {t}')
    return c[ks[-1]]


def ntm(t, D, key):
    """Calendar-NTM consensus from D (fiscal-year records of data/estimates/t.json, each weighted by its overlap with
    [D, D + 365] / its length): the same window peers.py uses. None if the snapshot does not cover the window."""
    f = os.path.join(EST, f'{t}.json')
    if not os.path.exists(f): return None, None
    d = json.load(open(f)); recs = sorted((r for r in d.get('records', []) if r.get('horizon') == 'fiscal year' and r.get(key) not in (None, '')),
                                          key=lambda r: r['date'])
    t0 = dt.date.fromisoformat(D); t1 = t0 + dt.timedelta(days=365); tot = 0.0; cov = 0
    for r in recs:
        e = dt.date.fromisoformat(r['date']); s = e - dt.timedelta(days=365)
        ov = (min(e, t1) - max(s, t0)).days
        if ov > 0: tot += float(r[key]) * ov / (e - s).days; cov += ov
    return (tot, d.get('retrieved_utc')) if cov >= 360 else (None, d.get('retrieved_utc'))


def X(t, D, kind, w=None, ref=None, exact=True):
    """Price-type multiple of ticker t at close D. Returns dict(x, price, basis, ...)."""
    p = close(t, D, exact and '.' not in t)  # a non-US listing takes its last close on or before D (its session ends first)
    if kind.split('@')[0] in ('pe', 'ps'):  # 'pe@2027-01-01': a fixed window from that date (a leg booked on one calendar year)
        v, ret = ntm(t, kind.split('@')[1] if '@' in kind else D, 'eps_estimate_average' if kind.startswith('pe') else 'revenue_estimate_average')
        if v and v > 0: return dict(x=p / v, price=p, basis=kind, denom=round(v, 4), snapshot=ret)
        return dict(x=p, price=p, basis='px', flag=f'no usable {kind} consensus snapshot: price only')
    if kind == 'pfcf':  # price / NTM levered FCF = filed TTM FCF margin x consensus revenue (peer_fcf_feed.py, Kilian 2026-12-07)
        f = PF.ntm_fcf(t, D)
        if f.get('fcf') and f['fcf'] > 0:
            return dict(x=p / f['fcf'], price=p, basis='pfcf', denom=f['fcf'], margin=round(f['margin'], 6), margin_end=f.get('margin_end'),
                        rev=f['rev'], rev_fy=f['rev_fy'], rev_updated=f.get('rev_updated'))
        return dict(x=p, price=p, basis='px', flag=f"no peer NTM FCF ({f.get('error', 'not positive')}): price only")
    if kind == 'ev':
        return dict(x=w * p + (1 - w) * (ref or p), price=p, basis='ev', w=w)  # EV in units of the struck market cap / w
    return dict(x=p, price=p, basis='px')


MARKET_MAX_AGE = 7  # days: an older market median is not used (the leg keeps last night's value, reported)


def market_ratio(struck, D):
    """Mode 'market' (Kilian card 2026-12-07 'Market median, k 0.9'): the anchor ratio = median FCF multiple of the top-1000 US
    common at D / at the struck close = median yield(struck) / median yield(D), from data/market_fcf/median.json
    (market_fcf_feed.py, nightly 2h2b). The struck close needs its own entry; D takes the latest on or before it, flagged when not
    D itself and refused when over MARKET_MAX_AGE days old. Returns (dict(ratio, ...), None) or (None, why)."""
    import market_fcf_feed as MF
    r0 = MF.median_on(struck, exact=True)
    if not r0: return None, f'no market median FCF yield for the struck close {struck} (market_fcf_feed.py {struck})'
    r1 = MF.median_on(D)
    if not r1: return None, f'no market median FCF yield on or before {D}'
    age = (dt.date.fromisoformat(D) - dt.date.fromisoformat(r1[0])).days
    if age > MARKET_MAX_AGE: return None, f'market median FCF yield last written {r1[0]}, {age} days before {D}: market_fcf_feed.py failed'
    flags = [] if r1[0] == D else [f'market median from {r1[0]} (no {D} entry)']
    return dict(ratio=r0[1] / r1[1], median_yield_struck=r0[1], median_yield_now=r1[1], now_date=r1[0], flags=flags), None


def ev_weight(t, sym, mi, D_struck):
    if t == sym:
        b = mi.get('balance') or {}; sh = (mi.get('shares') or {}).get('diluted_now')
        cap = close(t, D_struck, False) * sh; oth = (b.get('net_debt') or 0) + (b.get('minorities') or 0) + (b.get('preferred') or 0)
        return cap / (cap + oth)
    import glob
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', '*', '*', 'peers.json')), reverse=True):
        try: pe = next((p for p in json.load(open(f))['peers'] if p['symbol'] == t), None)
        except Exception: continue
        if pe:
            fx = {x['key']: x['value'] for x in pe['facts']}
            if fx.get('mcap') and fx.get('ev'): return fx['mcap'] / fx['ev']
    return 1.0


def locate(mi, leg):
    if leg.get('segment'):
        seg = next((s for s in mi.get('segments') or [] if s['name'].startswith(leg['segment'])), None)
        return (seg, 'multiple') if seg else (None, None)
    if leg.get('sotp'):  # a SOTP part built on a leg's multiple (META's Family of Apps EV/EBIT = core P/E x (1 - tax), 2026-12-10)
        p_ = next((p_ for p_ in (mi.get('sotp') or {}).get('parts') or [] if p_['name'].startswith(leg['sotp']) and 'multiple' in p_), None)
        return (p_, 'multiple') if p_ else (None, None)
    hms =[h for h in mi.get('horizon_multiples') or [] if h['metric'] == leg['metric']]
    j = leg.get('index', 0)
    return (hms[j], 'value') if len(hms) > j else (None, None)


def legkey(leg): return leg.get('segment') or ('sotp:' + leg['sotp'] if leg.get('sotp') else f"{leg['metric']}#{leg.get('index', 0)}")


def remark_set(sym, D, legs, mi, exit_k=0.9, coupled=None):
    """Mutates mi's legs; returns the per-leg report."""
    rep = {}; mults = {}
    for leg in sorted(legs, key=lambda l: l['mode'] == 'follow'):
        node, fld = locate(mi, leg); key = legkey(leg)
        if node is None: rep[key] = dict(error='leg not in the set'); continue
        rm = node.get('remark') or {}
        same = bool(rm) and float(node[fld]) == float(rm.get('value', -1e18))  # the value is still last night's re-mark
        booked = float(rm['booked_value']) if same else float(node[fld])
        fresh = not same or rm.get('struck') != leg['struck'] or rm.get('x') != leg.get('x')  # a new basis (x) re-strikes its references on the booked value
        if leg['mode'] == 'follow':
            src = mults.get(leg['follow'])
            if src is None: rep[key] = dict(error=f"follow: leg {leg['follow']} not re-marked"); continue
            m = src['peer_ratio'] if leg.get('follow_part') == 'peer' else src['multiplier']
            info = dict(follow=leg['follow'], follow_part=leg.get('follow_part', 'multiplier'))
        else:
            kind = leg['x']; own = leg.get('own') if leg['mode'] in ('k_rule', 'own', 'market') else None
            k = {'k_rule': leg.get('k', exit_k), 'market': leg.get('k', exit_k), 'own': 1.0, 'peers': 0.0}[leg['mode']]
            refs = {} if fresh else (rm.get('ref') or {})
            tick = ([own] if own else []) + (leg.get('peers') or [] if leg['mode'] not in ('own', 'market') else [])
            now, flags = {}, []
            for t in tick:
                try:
                    if t not in refs:
                        # a leg booked on its own EV basis (DY's pro-forma EV, 2026-12-10) states that ticker's w in spec w{}
                        w = ((leg.get('w') or {}).get(t) or ev_weight(t, sym, mi, leg['struck'])) if kind == 'ev' else None
                        r0 = X(t, leg['struck'], kind, w, exact=False); r0['date'] = leg['struck']; refs[t] = r0
                    elif refs[t].get('basis') == 'px' and refs[t].get('flag') and kind != 'px':
                        # 2026-12-07: a reference struck price-only because its consensus was missing (Zacks sales null
                        # 12-06) re-strikes once a snapshot is usable, from that snapshot (the first-re-mark rule above),
                        # instead of price-chaining for good; tonight's ratio is still the price ratio, revisions count after
                        r1 = X(t, leg['struck'], kind, None, exact=False)
                        if r1['basis'] != 'px':
                            r1['date'] = leg['struck']; r1['restruck'] = D; refs[t] = r1; flags.append(f'{t}: reference re-struck on {kind} (was price only)')
                    r0 = refs[t]
                    n = X(t, D, kind, r0.get('w'), r0.get('price'))
                    if n.get('flag') and not r0.get('flag'): flags.append(f"{t}: {n['flag']}")  # consensus missing tonight only
                    if n['basis'] != r0['basis']:  # a snapshot appeared or vanished: chain on price for this ticker
                        n = dict(x=r0['x'] * n['price'] / r0['price'], price=n['price'], basis=r0['basis'] + '/px-chain'); flags.append(f'{t}: basis changed, price-chained')
                    now[t] = n
                    if r0.get('flag'): flags.append(f"{t}: {r0['flag']}")
                except Exception as e: flags.append(f'{t}: {str(e)[:120]}')
            own_ratio = (now[own]['x'] / refs[own]['x']) if own and own in now else 1.0
            if own and own not in now: rep[key] = dict(error=f'own {own} has no close', flags=flags); continue
            ps = [t for t in (leg.get('peers') or []) if t in now and t in refs] if leg['mode'] not in ('own', 'market') else []
            if leg['mode'] not in ('own', 'market') and len(ps) < max(1, (len(leg.get('peers') or []) + 1) // 2):
                rep[key] = dict(error=f'only {len(ps)} of {len(leg.get("peers") or [])} peers priced', flags=flags); continue
            if leg['mode'] == 'market':  # Kilian card 2026-12-07 'Market median, k 0.9': the anchor is the top-1000 median (market_fcf_feed.py)
                mk, err = market_ratio(leg['struck'], D)
                if err: rep[key] = dict(error=err, flags=flags); continue
                peer_ratio = mk['ratio']; flags += mk['flags']
            else:
                peer_ratio = statistics.median(now[t]['x'] for t in ps) / statistics.median(refs[t]['x'] for t in ps) if ps else 1.0
            m = own_ratio ** k * peer_ratio ** (1 - k)
            if leg['mode'] == 'k_rule' and leg.get('k_booked') is not None and leg['k_booked'] != k:  # Kilian card 2026-12-02 'k 0.9':
                m *= leg['gap_struck'] ** (k - leg['k_booked'])  # a leg booked at another k moves to exit_k on its struck own/median gap
            info = dict(k=k, k_booked=leg.get('k_booked'), gap_struck=leg.get('gap_struck'), own=own, own_ratio=round(own_ratio, 5), peer_ratio=round(peer_ratio, 5), peers_used=ps, flags=flags,
                        **({'market': mk} if leg['mode'] == 'market' else {}),
                        ref={t: refs[t] for t in tick if t in refs}, now={t: now[t] for t in now})
            mults[key] = dict(multiplier=m, peer_ratio=peer_ratio)
        g = leg.get('growth', 1.0); o = leg.get('offset', 0.0)
        y = (leg.get('metric') in YIELD)
        if o: new = ((booked / g + o) * m - o) * g
        else: new = booked / m if y else booked * m
        node[fld] = round(new, 6)
        node['remark'] = dict(booked_value=booked, value=node[fld], date=D, struck=leg['struck'], multiplier=round(m, 6), mode=leg['mode'],
                              x=leg.get('x'), by='multiple_remark.py', **({'offset': o, 'growth': g} if o else {}), **info)
        rep[key] = dict(booked=booked, value=node[fld], multiplier=round(m, 5), move=round(new / booked - 1, 4), **{k_: v for k_, v in info.items() if k_ not in ('ref', 'now')})
    for c in coupled or []:  # after the legs: a coupled item reads its legs' re-marked values
        rep['coupled:' + c['target']] = remark_coupled(mi, c, D)
    return rep


def leg_node(mi, key):
    """The leg a coupled term names (a legkey: 'P/E#0' or a segment name prefix) -> (node, field)."""
    if '#' in key:
        m, j = key.rsplit('#', 1); return locate(mi, dict(metric=m, index=int(j)))
    return locate(mi, dict(segment=key))


def coupled_node(mi, c):
    if c.get('kind', 'adjustment') == 'adjustment':
        return next((a for a in mi.get('adjustments') or [] if a['name'].startswith(c['target'])), None), 'value'
    return next((s for s in mi.get('segments') or [] if s['name'].startswith(c['target'])), None), 'ntm_metric'


def booked_of(node, fld):
    rm = node.get('remark') or {}
    return float(rm['booked_value']) if rm and float(node[fld]) == float(rm.get('value', -1e18)) else float(node[fld])


def coupled_check(mi, c):
    """None if the coupled spec reproduces the booked item (fixed + sum coef x booked leg value, within tol $M), else why not."""
    node, fld = coupled_node(mi, c)
    if node is None: return f"coupled {c.get('kind', 'adjustment')} {c['target']!r} is not in the set"
    tot = float(c.get('fixed', 0.0))
    for t in c['terms']:
        ln, lf = leg_node(mi, t['leg'])
        if ln is None: return f"coupled {c['target']!r}: leg {t['leg']} is not in the set"
        tot += float(t['coef']) * booked_of(ln, lf)
    b = booked_of(node, fld)
    # the coupled figure printed as the booked one is written, == (RULES 54). An exact tie (43,566.25 at one decimal) was booked by
    # Python's round() as 43,566.2 (half-even) while printed() rounds half-up to 43,566.3: both are that exact figure written to the
    # booked decimals, so either rounding of the tie is the same number (AMZN 12-02 Leo add-back, 2026-12-15). No other gap passes.
    _d = same.decimals(b)
    if not (same.same_printed(tot, b, _d) or same.printed(tot, _d) - same.printed(b, _d) == same.Decimal(1).scaleb(-_d)
            and same._d(tot) * 10 ** (_d + 1) % 10 == 5 and same._d(round(tot, _d)) == same._d(b)):
        return f"coupled {c['target']!r}: fixed + coef x booked leg = {tot:,.1f} but the set books {b:,.1f}: re-state fixed/coef for this round"
    return None


def remark_coupled(mi, c, D):
    """An item capitalised at a leg's multiple (a loss add-back that cancels a segment's loss) moves with that leg:
    value = fixed + sum(coef x the leg's value now). Left as is, with an error, if the spec does not reproduce the booked item."""
    bad = coupled_check(mi, c)
    if bad: return dict(error=bad)
    node, fld = coupled_node(mi, c); booked = booked_of(node, fld)
    new = float(c.get('fixed', 0.0)); terms = []
    for t in c['terms']:
        ln, lf = leg_node(mi, t['leg']); lb, lv = booked_of(ln, lf), float(ln[lf])
        new += float(t['coef']) * lv; terms.append(dict(leg=t['leg'], coef=t['coef'], leg_booked=lb, leg_now=lv))
    node[fld] = round(new, 4)
    node['remark'] = dict(booked_value=booked, value=node[fld], date=D, by='multiple_remark.py', coupled=True, fixed=c.get('fixed', 0.0), terms=terms)
    return dict(booked=booked, value=node[fld], move=round(new / booked - 1, 4) if booked else None, terms=terms)


# ---- Judgment alternatives follow the re-mark (2026-12-02, COHR optics fix f82cf2d) ----
# An alternative that types a re-marked leg's multiple (horizon_multiples[0].value = 20.07x against the booked 19.54x) was struck
# on the booked basis. Left as typed while the leg re-marks each close, it sizes the re-mark itself (COHR: -12% to -20%), not its
# own method, and can cross the card threshold (RULES 4) by mistake. follow_alts re-bases every typed value patch on a re-marked leg
# or coupled item with the same map the leg took tonight (alt_map), keeping the typed figure as struck_value and the booked figure
# it was struck against as struck_on; alt_problems refuses a patch that is not on tonight's re-mark (judgment_check.check, test).
# Write a new alternative on the booked basis (the leg's remark.booked_value); 'scale' patches follow the leg by themselves.
ALT_KINDS = ('alternatives', 'rejected_alternatives')


def _parent(path):
    """'horizon_multiples[metric=P/E].value' -> ('horizon_multiples[metric=P/E]', 'value'); None for a slice/index ending."""
    if '.' not in path: return None
    a, k = path.rsplit('.', 1)
    return (a, k) if k and '[' not in k else None


def _node(RI, parent):
    import alt_base
    n = alt_base._get(RI, parent)
    return n if isinstance(n, dict) else None


def live_remark(node, key):
    """The node's remark block when the re-mark is live on node[key] (node[key] == remark.value), else None."""
    rm = (node or {}).get('remark') if isinstance(node, dict) else None
    if not rm or rm.get('by') != 'multiple_remark.py' or not isinstance(node.get(key), (int, float)): return None
    return rm if float(node[key]) == float(rm.get('value', -1e18)) else None


def alt_map(rm, v, spec_leg=None):
    """A figure struck on the booked basis -> the same figure on tonight's re-mark, by the map the leg took (booked -> value):
    coupled item fixed + (v - fixed) x sum(coef x leg now) / sum(coef x leg booked) (the alternative's own capitalised amount
    at the legs' re-marked multiples); offset leg ((v / g + o) x m - o) x g; otherwise v x value / booked (a multiple x m, a
    yield / m: the same ratio)."""
    v = float(v)
    if rm.get('coupled'):
        f = float(rm.get('fixed', 0.0)); sb = sum(t['coef'] * t['leg_booked'] for t in rm['terms']); sn = sum(t['coef'] * t['leg_now'] for t in rm['terms'])
        return f + (v - f) * sn / sb if sb else v
    o = rm.get('offset', (spec_leg or {}).get('offset', 0.0)); g = rm.get('growth', (spec_leg or {}).get('growth', 1.0))
    if o: return ((v / g + o) * rm['multiplier'] - o) * g
    return v * float(rm['value']) / float(rm['booked_value'])


def _alt_patches(d):
    for it in d.get('judgment_alternatives') or []:
        for kind in ALT_KINDS:
            for a in it.get(kind) or []:
                for pt in a.get('patch') or []:
                    yield it, a, pt


def _spec_leg(sym, node, spec):
    if not sym or not spec: return None
    for l in (spec.get('names') or {}).get(sym) or []:
        if l.get('offset') and node.get('metric') == l.get('metric'): return l
    return None


def alt_value(rm, struck_value, leg):
    """The value an alternative's patch takes on a re-marked leg: alt_map stored at 6 places. follow_alts writes it and
    alt_problems checks it with this one function, so the two are identical (RULES 54)."""
    return round(alt_map(rm, struck_value, leg), 6)


def follow_alts(d, sym=None, spec=None):
    """Re-base every typed value patch on a re-marked leg / coupled item onto tonight's re-mark (in place). Returns the list of
    {item, aid, path, struck_value, value_was, value} it moved. Patches it cannot place (struck on another booked figure) are left
    for alt_problems to refuse."""
    RI = ((d.get('model') or {}).get('reconciled_inputs')) or {}; out = []
    try: spec = spec or json.load(open(SPEC))
    except Exception: spec = {}
    for it, a, pt in _alt_patches(d):
        pk = _parent(pt.get('path', ''))
        if not pk or 'value' not in pt or not isinstance(pt['value'], (int, float)) or isinstance(pt['value'], bool): continue
        node = _node(RI, pk[0])
        if node is None or not isinstance(node.get('remark'), dict) or node['remark'].get('by') != 'multiple_remark.py': continue
        rm = live_remark(node, pk[1]); was = pt['value']
        if rm is None:  # the leg is not re-marked tonight (booked moved since): only a patch struck on the figure booked now is placed
            if 'struck_value' in pt and float(pt.get('struck_on', -1e18)) == float(node[pk[1]]): pt['value'] = pt['struck_value']
            if pt['value'] != was: out.append(dict(item=it.get('item'), aid=a.get('aid'), path=pt['path'], struck_value=pt.get('struck_value'), value_was=was, value=pt['value']))
            continue
        if 'struck_value' not in pt: pt['struck_value'] = pt['value']; pt['struck_on'] = rm['booked_value']
        elif 'struck_on' not in pt: pt['struck_on'] = rm['booked_value']  # COHR f82cf2d stamped struck_value against the booked 19.54x
        if float(pt['struck_on']) != float(rm['booked_value']): continue  # struck on another booked figure: refused, not guessed
        pt['value'] = alt_value(rm, pt['struck_value'], _spec_leg(sym, node, spec)); pt['remark_date'] = rm.get('date')
        if pt['value'] != was: out.append(dict(item=it.get('item'), aid=a.get('aid'), path=pt['path'], struck_value=pt['struck_value'], value_was=was, value=pt['value']))
    return out


def alt_problems(d, sym=None, spec=None):
    """Refusals (rule alt-remark): a typed value patch on a re-marked leg or coupled item that is not on tonight's re-mark, i.e.
    it would size the re-mark instead of its own method: not stamped (struck_value / struck_on), struck on another booked
    figure than the leg's, or value != alt_map(struck_value)."""
    RI = ((d.get('model') or {}).get('reconciled_inputs')) or {}; V = []
    try: spec = spec or json.load(open(SPEC))
    except Exception: spec = {}
    for it, a, pt in _alt_patches(d):
        pk = _parent(pt.get('path', ''))
        if not pk or 'value' not in pt or not isinstance(pt['value'], (int, float)) or isinstance(pt['value'], bool): continue
        node = _node(RI, pk[0])
        if node is None or not isinstance(node.get('remark'), dict) or node['remark'].get('by') != 'multiple_remark.py': continue
        where = f"{it.get('item')}: {a.get('aid') or (a.get('build') or '')[:50]}: {pt['path']}"
        rm = live_remark(node, pk[1]); cur = float(node[pk[1]])
        if rm is None:
            if 'struck_value' in pt and float(pt.get('struck_on', -1e18)) != cur:
                V.append(dict(rule='alt-remark', where=where, why=f"typed against a booked {pt.get('struck_on')}, but the leg now books {cur}: rebuild the alternative on today's booked figure"))
            continue
        if 'struck_value' not in pt or 'struck_on' not in pt:
            V.append(dict(rule='alt-remark', where=where, why=f"typed {pt['value']} on a leg re-marked {rm['booked_value']} -> {rm['value']} ({rm.get('date')}) with no struck_value/struck_on: it sizes the re-mark, not its own method (multiple_remark.follow_alts places it)"))
            continue
        if float(pt['struck_on']) != float(rm['booked_value']):
            V.append(dict(rule='alt-remark', where=where, why=f"struck on a booked {pt['struck_on']}, but the leg is booked at {rm['booked_value']}: rebuild the alternative on the booked figure"))
            continue
        want = alt_value(rm, pt['struck_value'], _spec_leg(sym, node, spec))  # the same function follow_alts writes with (RULES 54)
        if float(pt['value']) != want:  # the struck value IS alt_map's figure (RULES 54)
            V.append(dict(rule='alt-remark', where=where, why=f"value {pt['value']} is not the struck {pt['struck_value']} on the {rm.get('date')} re-mark ({want:.6f}): it sizes the re-mark, not its own method (multiple_remark.follow_alts)"))
    return V


def set_legs(mi):
    """Every multiple-bearing leg key of a set (the keys data/multiple_remark.json uses)."""
    out, seen = [], {}
    for h in mi.get('horizon_multiples') or ([mi['horizon_multiple']] if mi.get('horizon_multiple') else []):
        j = seen.get(h['metric'], 0); seen[h['metric']] = j + 1; out.append(f"{h['metric']}#{j}")
    out += [g['name'] for g in mi.get('segments') or [] if 'multiple' in g]
    out += ['sotp:' + p_['name'] for p_ in (mi.get('sotp') or {}).get('parts') or [] if p_.get('method', 'multiple') == 'multiple']
    return out


def spec_problems(U, sym, mi, spec=None):
    """name_update.py finish refuses a round whose spec entry is stale (Kilian 2026-12-02 thread: a new round must say which of
    its legs re-mark at each close): data/multiple_remark.json rounds[SYM] must be U, every spec leg must exist in the round's
    set, and every other multiple leg of the set must be listed in held[SYM] with why it is not spot-derived."""
    spec = spec or json.load(open(SPEC)); P = []
    if (spec.get('rounds') or {}).get(sym) != U:
        P.append(f"data/multiple_remark.json rounds.{sym} is {(spec.get('rounds') or {}).get(sym)!r}, not this round {U}: re-state this round's legs (struck close, peers, mode) or mark them held")
    legs = (spec.get('names') or {}).get(sym) or []; held = (spec.get('held') or {}).get(sym) or {}
    have = set_legs(mi); covered = set()
    for l in legs:
        k = legkey(l); m = [h for h in have if h == k or (l.get('segment') and h.startswith(l['segment']))]
        if not m: P.append(f'spec leg {k} is not in the {U} set')
        covered.update(m)
    for h in have:
        if h not in covered and not any(h == k or h.startswith(k) for k in held):
            P.append(f'set leg {h} is neither re-marked (names.{sym}) nor held with a reason (held.{sym})')
    cps = (spec.get('coupled') or {}).get(sym) or []  # items capitalised at a leg's multiple move with it (GOOGL Waymo / Isomorphic, 2026-12-02)
    for c in cps:
        bad = coupled_check(mi, c)
        if bad: P.append(bad)
    for a in mi.get('adjustments') or []:
        if 'add-back' in (a['name'] + ' ' + (a.get('note') or '')).lower() and not any(a['name'].startswith(c['target']) for c in cps) \
                and not any(a['name'].startswith(k) for k in held):
            P.append(f"adjustment {a['name'][:60]!r} is a loss add-back capitalised at a multiple: list it in coupled.{sym} (fixed + coef x leg) or held.{sym} with why")
    return P


def one(sym, D, legs, dry, exit_k=0.9, coupled=None):
    sf, why = set_file(sym, D)
    if not sf: return dict(skipped=why)
    raw = open(sf).read(); d = json.loads(raw); U = sf.split('/')[-3]
    d2 = copy.deepcopy(d)
    try: rep = remark_set(sym, D, legs, d2['model']['reconciled_inputs'], exit_k, coupled)
    except Exception as e: return dict(set=os.path.relpath(sf, HERE), error=f'{type(e).__name__}: {str(e)[:300]}')
    out = dict(set=os.path.relpath(sf, HERE), legs=rep)
    try:
        cur = target(d, U, sym); new = target(d2, U, sym)
        out.update(target_now=round(cur, 2), target_at_close=round(new, 2), move=round(new / cur - 1, 4))
    except me.ModelError as e: return dict(out, error=f'model: {str(e)[:300]}')
    out['alternatives_followed'] = len(follow_alts(d2, sym))  # alternatives typed on a re-marked leg ride the same re-mark (2026-12-02)
    if not dry and (any('value' in r for r in rep.values()) or out['alternatives_followed']):
        ind = len(raw.split('\n', 2)[1]) - len(raw.split('\n', 2)[1].lstrip()) if raw.count('\n') > 1 else 1
        json.dump(d2, open(sf, 'w'), indent=ind or 1)
        r = subprocess.run([sys.executable, 'model_engine.py', 'run', U, sym], cwd=HERE, capture_output=True, text=True)
        out['model_engine'] = 'ok' if r.returncode == 0 else f'failed: {(r.stdout + r.stderr)[-300:]}'
        try: out['model_target'] = round(json.load(open(os.path.join(os.path.dirname(sf), 'model_engine.json')))['model_target'], 2)
        except Exception: pass
    return out


def refresh(spec, D):
    """nasdaq_est.py for every pe/ps ticker whose snapshot was not retrieved on or after D (US listings only)."""
    ts = sorted({t for legs in spec.values() for l in legs if (l.get('x') or '').split('@')[0] in ('pe', 'ps') for t in ([l.get('own')] if l.get('own') else []) + (l.get('peers') or []) if t and '.' not in t})
    fs = sorted({t for legs in spec.values() for l in legs if l.get('x') == 'pfcf' for t in ([l.get('own')] if l.get('own') else []) + (l.get('peers') or []) if t and '.' not in t})
    ps_t = {t for legs in spec.values() for l in legs if (l.get('x') or '').split('@')[0] == 'ps' for t in ([l.get('own')] if l.get('own') else []) + (l.get('peers') or [])}
    old = []
    for t in ts:
        try: snap = json.load(open(os.path.join(EST, f'{t}.json'))); ret = snap.get('retrieved_utc', '')
        except Exception: snap, ret = {}, ''
        no_rev = t in ps_t and not any(r.get('horizon') == 'fiscal year' and r.get('revenue_estimate_average') not in (None, '', 'None') for r in snap.get('records') or [])
        if ret[:10] < D or no_rev: old.append(t)  # a 'ps' ticker whose snapshot lacks revenue is refetched even when fresh (2026-12-07)
    def run(t): return t, subprocess.run([sys.executable, 'nasdaq_est.py', t], cwd=HERE, capture_output=True, text=True, timeout=180).returncode
    with cf.ThreadPoolExecutor(4) as ex: res = dict(ex.map(run, old))
    def run_sa(t):  # peer FCF legs: S&P Global revenue consensus via Stock Analysis (peer_fcf_feed.py)
        try:
            ret = json.load(open(os.path.join(PF.SA, f'{t}.json'))).get('retrieved_utc', '')
            if ret[:10] >= D: return t, 0
        except Exception: pass
        try: PF.refresh_consensus(t); return t, 0
        except Exception: return t, 1
    with cf.ThreadPoolExecutor(4) as ex: sa = dict(ex.map(run_sa, fs))
    return dict(refreshed=[t for t, c in res.items() if c == 0], failed=[t for t, c in res.items() if c != 0],
                fcf_consensus_failed=[t for t, c in sa.items() if c != 0])


def main(D, dry, only=None, do_refresh=True):
    full = json.load(open(SPEC)); ek = full['exit_k']; cp = full.get('coupled') or {}
    spec = {k: v for k, v in full['names'].items() if not only or k in only}
    for legs in spec.values():  # mode 'market' takes the spec's market_k (Kilian card 2026-12-07 'Market median, k 0.9'; data/method_factors.json market_k)
        for l in legs:
            if l['mode'] == 'market' and 'k' not in l: l['k'] = full['market_k']
    rf = refresh(spec, D) if do_refresh and not dry else None
    with cf.ThreadPoolExecutor(6) as ex: res = dict(zip(spec, ex.map(lambda s: one(s, D, spec[s], dry, ek, cp.get(s)), spec)))
    out = dict(date=D, consensus_refresh=rf, names=res)
    if not dry:
        os.makedirs(os.path.join(HERE, 'runs', D), exist_ok=True); f = os.path.join(HERE, 'runs', D, 'multiple_remark.json')
        if only and os.path.exists(f):  # a run on some names keeps the other names' report for D (RULES 34)
            prev = json.load(open(f)); prev['names'].update(res); prev.setdefault('reruns', []).append(dict(names=sorted(res), consensus_refresh=rf)); out = prev
        json.dump(out, open(f, 'w'), indent=1)
    print(json.dumps(out, indent=1))
    loud = missing_revenue(res, rf)
    if loud and not dry:
        print('CONSENSUS MISSING (legs re-marked on price only): ' + '; '.join(loud), file=sys.stderr); sys.exit(2)


def missing_revenue(res, rf):
    """2026-12-07: lines naming each 'ps' leg ticker left price-only for want of revenue consensus tonight, and each failed
    consensus refresh; nonzero exit so the nightly records the step FAILED instead of a silent flag."""
    out = [f'refresh failed: {t}' for t in (rf or {}).get('failed') or []]
    for sym, r in (res or {}).items():
        for key, leg in ((r or {}).get('legs') or {}).items():
            for f in leg.get('flags') or []:
                if 'no usable ps consensus' in f and f'{sym} {key}: {f}' not in out: out.append(f'{sym} {key}: {f}')
    return out


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    main(a[0], '--dry-run' in a, [x for x in a[1:] if not x.startswith('--')] or None, '--no-refresh' not in a)
