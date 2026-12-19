"""Expected-miss add hold (Kilian 2026-10-30 01:45Z card 'Hold adds before expected misses', AMZN Q3 thread): when OUR model's EPS for
a name's next unreported quarter is 5% or more below the Street (Zacks consensus), adds wait until after that print. Applies to every
name (held adds, staged tranches, new buys). Never sells: trims, exits and stops are unchanged.

  python3 expected_miss.py D [SYM ...]    nightly (step 3b0, after earnings_miss.py): writes data/expected_miss.json
  python3 expected_miss.py --show         prints the current records

Per name:
  quarter  = the model's first unreported quarter (quarterly sets: quarters.actual), else the next-report text's fiscal quarter
  ours     = routines/preprint_log.our_quarter (the same number the pre-print log files and scoring scores: valuation/eps_path.py,
             the engine's quarter EPS + the Zacks bridge, 2026-11-17); none -> no record
  street   = Nasdaq.com analyst earnings forecast (Zacks consensus) for that quarter, else the next-report text's consensus
  gap      = ours / street - 1 (street > 0); hold when gap <= -GAP and |gap| <= preprint_log.CHECK (beyond that it is a basis question,
             flagged, no hold), and never when routines/eps_checks.py finds a blocking basis mismatch (perimeter: spin, deal,
             segment-only model; discontinued ops; 2026-11-03 after MOD)
  basis    names whose Zacks bridge deducts stock comp (CRDO COHR SNOW AMBQ...): the Zacks consensus mixes bases, so ours and the
             Street are both on the company basis (sbc_basis: ours less the bridge's SBC rows vs the LSEG mean); no LSEG number -> no
             hold (2026-12-01; the Zacks-basis pair stays in the record as zacks_*)
  block    = from D until the day after the next report date (unknown date: quarter end + 45 days, provisional; re-set nightly, and the
             hold ends once that quarter shows in the reported history)
earnings_miss.blocks(D) adds these records to the big-miss blocks, so review.py and allocate.py hold adds the same way.
"""
import datetime as dt, json, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines'))
OUT = os.path.join(HERE, 'data', 'expected_miss.json')
GAP = 0.05


def street_q(sym, fq):
    """Zacks consensus EPS for fiscal quarter fq ('Dec 2026') from Nasdaq.com's earnings forecast, else None."""
    u = f'https://api.nasdaq.com/api/analyst/{sym}/earnings-forecast'
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}), timeout=30))['data']
        for r in ((d or {}).get('quarterlyForecast') or {}).get('rows') or []:
            if str(r.get('fiscalEnd', '')).strip() == fq: return float(r['consensusEPSForecast']), u
    except Exception: pass
    return None, u


def model_quarter(sym):
    """('Dec 2026', end) of the model's first unreported quarter for quarterly sets, else (None, None)."""
    import preprint_log as pl
    ms = pl.model_set(sym)
    if not ms: return None, None
    q = (ms[2].get('quarters') or {})
    try:
        e = dt.date.fromisoformat(q['ends'][int(q['actual'])])
        m = e - dt.timedelta(days=e.day) if e.day < 15 else e  # 2026-12-01 AVGO: a 52/53-week quarter ending 2026-11-01 is Zacks' 'Oct 2026'
        return m.strftime('%b %Y'), e.isoformat()
    except Exception: return None, None


def model_eps(sym, fq):
    """The quarterly set's own EPS for fiscal quarter fq, else None."""
    import copy, preprint_log as pl, model_engine as me
    ms = pl.model_set(sym)
    if not ms: return None
    try:
        val = me.value(dict(copy.deepcopy(ms[2]), _allow_long=True), ms[0])
        qd = pl.mend(pl.mkey(fq))
        r = next((r for r in val.get('quarters') or [] if not r['actual'] and abs((dt.date.fromisoformat(r['end']) - qd).days) <= 20), None)
        return None if r is None else float(r['eps'])
    except Exception: return None


SBC_ITEMS = ('sbc', 'basic_shares')  # bridge rows taking the company's non-GAAP EPS to Zacks' "less stock comp" measure
COMPANY_STREET = 'Yahoo'               # eps_checks.street source on the company's own non-GAAP basis (LSEG; matches stockanalysis.com)


def sbc_basis(det, ours):
    """ONE consistent basis (RULES 27; 2026-12-01 CRDO, from the bull-trap thread): where the Zacks bridge deducts stock comp
    (data/zacks_basis.json item 'sbc', and the loss-on-basic-shares step after it), Zacks' REPORTED actual is 'non-GAAP less SBC' but
    its CONSENSUS mixes analysts on both bases (CRDO Oct 2026: Zacks 1.03 vs company-basis 1.28 on LSEG and stockanalysis.com, a 0.25
    gap against a real SBC of 0.37 a share). Ours on the Zacks measure against that consensus showed a -10% 'miss' that was only the
    basis. These names compare on the company basis on both sides: ours = our Zacks-basis EPS less the bridge's SBC rows (= the
    engine's own quarter EPS plus any non-SBC item, e.g. AMBQ D&A), Street = the LSEG mean eps_checks.street already fetches.
    None when the bridge has no SBC row (Zacks' measure is the model's basis); else (ours_company, (street, source) or None)."""
    rows = ((det or {}).get('bridge') or {}).get('items') or []
    if not any(r.get('item') == 'sbc' for r in rows): return None
    oc = ours - sum(r.get('per_share') or 0.0 for r in rows if r.get('item') in SBC_ITEMS)
    y = next((x for x in ((det or {}).get('checks') or {}).get('street') or [] if str(x.get('source', '')).startswith(COMPANY_STREET) and x.get('mean') is not None), None)
    return oc, ((float(y['mean']), y['source']) if y and float(y['mean']) > 0 else None)


WORKERS = 12  # names run at once (the Nasdaq fetch and the mount stats are waits, not CPU); records and warnings keep name order


def one(s, D, c):
    """(record or None, warnings) for one name."""
    import preprint_log as pl
    warns = []
    nr = c.get('next_report') or {}; hist = c.get('history') or []
    fq, _ = model_quarter(s)
    fq = fq or pl.fq_of(nr, hist)
    if not fq: return None, warns
    if any(h.get('fiscal_quarter') == fq for h in hist): return None, warns  # already reported; the model update has not rolled yet
    st, src = street_q(s, fq)
    if st is None and pl.fq_of(nr, hist) == fq: st, src = pl.street_eps(nr), 'Nasdaq.com next-report text (Zacks consensus)'
    if st is None: return None, warns
    det = {}
    try: ours, note, det = pl.our_quarter(s, dict(fiscal_quarter=fq, date=nr.get('date') if pl.fq_of(nr, hist) == fq else None), hist)
    except Exception as e: ours, note = None, f'derivation failed: {str(e)[:100]}'
    blocking = ((det or {}).get('checks') or {}).get('blocking') or []
    if ours is None:  # one EPS path (2026-11-17, valuation/eps_path.py): no second number when it gives none
        warns.append(f'{s}: no own EPS for {fq} ({str(note)[:120]}): no hold'); return None, warns
    if blocking:  # a like-for-like number filed by hand in the pre-print log for this quarter replaces the flagged auto number
        try:
            h = next(x for x in pl.load()['rows'].values() if x['symbol'] == s and x.get('fiscal_quarter') == fq and x.get('ours_source') == 'hand' and x.get('ours_eps') is not None)
            ours, note, blocking = h['ours_eps'], f"hand-filed like-for-like number (preprint_log {h['date']}): {h.get('ours_note', '')}", []
        except StopIteration: pass
    zacks_ours, zacks_st = ours, st
    zg = round(100 * (zacks_ours / zacks_st - 1), 1) if zacks_st > 0 else None
    sb = None if blocking else sbc_basis(det, ours)  # a blocking perimeter check already rules the comparison out
    if sb is not None:  # 2026-12-01 CRDO: the Zacks consensus mixes bases on stock-comp names; both sides go on the company basis
        ours, cst = sb
        if cst is None:
            r = dict(fiscal_quarter=fq, ours_eps=round(ours, 4), street_eps=None, gap_pct=None, basis='company', zacks_ours_eps=round(zacks_ours, 4),
                     zacks_street_eps=zacks_st, zacks_gap_pct=zg, ours_note=note[:300], next_report=nr.get('date'), computed_D=D,
                     basis_check='no company-basis Street (LSEG) for the quarter; the Zacks consensus mixes bases on stock-comp names (2026-12-01): no hold')
            warns.append(f'{s}: {r["basis_check"]}'); return r, warns
        st, src = cst
    if st <= 0: return None, warns
    gap = ours / st - 1
    r = dict(fiscal_quarter=fq, ours_eps=round(ours, 4), street_eps=st, gap_pct=round(100 * gap, 1), ours_note=note[:300],
             street_source=src, next_report=nr.get('date'), computed_D=D,
             basis_flags=[f['flag'] for f in ((det or {}).get('checks') or {}).get('flags') or []])
    if sb is not None:
        r.update(basis='company', zacks_ours_eps=round(zacks_ours, 4), zacks_street_eps=zacks_st, zacks_gap_pct=zg,
                 basis_note=(f"the Zacks measure deducts stock comp but its consensus mixes bases (CRDO 2026-12-01: Zacks 1.03 vs company 1.28 "
                             f"against a real SBC of 0.37/sh), so both sides are on the company basis: ours {ours:.3f} = Zacks-basis "
                             f"{zacks_ours:.3f} less the bridge's SBC rows, Street = {src} {st}"))
    if blocking:  # not like-for-like with the Street (routines/eps_checks.py, 2026-11-03): no hold on it
        r['basis_check'] = f"basis checks {', '.join(blocking)}: ours is not like-for-like with the Street, no hold"; warns.append(f'{s}: {r["basis_check"]}')
    elif gap <= -GAP and abs(gap) <= pl.CHECK:
        nd = nr.get('date')
        qe = dt.date(*map(int, (pl.mend(pl.mkey(fq)).isoformat()).split('-')))
        until = (dt.date.fromisoformat(nd) + dt.timedelta(days=1)).isoformat() if nd and nd >= D else (qe + dt.timedelta(days=45)).isoformat()
        r.update(block_from=D, block_until=until, expected_miss=True,
                 reason=f"our {fq} EPS {ours:.2f} is {-gap:.0%} below the Street {st:.2f}: adds wait until after that print"
                        + (f" ({nd})" if nd and nd >= D else f' (date not announced; provisional {until}, re-set nightly)'),
                 source='expected_miss.py (Kilian 2026-10-30 card)')
    elif gap <= -GAP:
        r['basis_check'] = f'gap {gap:+.0%} is beyond {pl.CHECK:.0%}: likely a basis gap, no hold'; warns.append(f'{s}: {r["basis_check"]}')
    return r, warns


def build(D, syms=None):
    import concurrent.futures as cf, preprint_log as pl, model_engine as me
    out = dict(warnings=[])
    if not syms: syms, _ = pl.names(D, out)
    C = pl.calendar(syms, out)
    me.dcf_policy(); me.width_floor(None)  # load the engine's shared files once, before the threads
    recs = {}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for s, (r, warns) in zip(syms, ex.map(lambda s: one(s, D, C.get(s) or {}), syms)):
            out['warnings'] += warns
            if r is not None: recs[s] = r
    recs['_meta'] = dict(D=D, gap=GAP, computed_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), warnings=out['warnings'][:30])
    tmp = OUT + '.tmp'; json.dump(recs, open(tmp, 'w'), indent=1); os.replace(tmp, OUT)
    return recs


def blocks(D):
    """{SYM: record} holding adds at market date D. Never raises."""
    try:
        d = json.load(open(OUT)); out = {}
        for s, r in d.items():
            if s.startswith('_') or not isinstance(r, dict) or not r.get('expected_miss'): continue
            if r['block_from'] <= D < r['block_until']: out[s] = r
        return out
    except Exception as e:
        print('expected_miss.blocks failed, no expected-miss holds applied:', e, file=sys.stderr); return {}


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: raise SystemExit(__doc__)
    if a[0] == '--show': print(json.dumps(json.load(open(OUT)), indent=1)); raise SystemExit
    R = build(a[0], [x.upper() for x in a[1:]] or None)
    for s, r in R.items():
        if not s.startswith('_'): print(f"{s:6} {r['fiscal_quarter']} ours {r['ours_eps']} street {r['street_eps']} gap " + ('n/a' if r['gap_pct'] is None else f"{r['gap_pct']:+.1f}%")
                                      + (f" [{r['basis']} basis; Zacks basis {r['zacks_gap_pct']}%]" if r.get('basis') else '') + ('  HOLD ADDS' if r.get('expected_miss') else ''))
