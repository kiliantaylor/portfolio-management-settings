"""Market-wide median forward FCF yield, the anchor of FCF-yield legs for names without usable peers (Kilian card 2026-12-07
"Market median, k 0.9", thread "Find a non-peer leg to pair with P/E"; evidence wrds/results/nonpeer_fcf_leg/README.md: the
market median at k 0.9 ties the peer k-rule overall and in every 'no close peers' slice, and is the only peer-free anchor never
significantly worse than peers, incl. where FCF keeps growing).

Leg (multiple_remark.py mode 'market'): yield = M x (own / M)^0.9, M = this file's median at the close.

Universe   the 1,000 largest US common stocks by market cap in the Nasdaq screener file (country United States; preferreds,
           depositary shares, notes, warrants, units and rights dropped: cw_spread.BAD_NAME), the panel's top-1000 CRSP US common.
Yield      levered NTM FCF / market cap, NTM FCF = filed TTM FCF margin x consensus revenue of the fiscal year covering most of the
           next twelve months (peer_fcf_feed.py's rule, the booked FCF-yield builds' rule):
  margin   (operating cash flow - capex) / revenue over the last four filed quarters, SEC XBRL companyfacts as filed by D, each
           line merged over its standard tags (secfacts.flows' TTM rule; capex also on the 'other PP&E' / oil and gas tags); a
           filer with no standard capex tag over the period is left out (custom tag: 0 would overstate its yield).
           Cached in data/market_fcf/margins.json; re-read when the company has filed a 10-Q/10-K (or amendment) since the last read
           (EDGAR daily form index) or the cached read is over 100 days old.
  revenue  S&P Global consensus via the Stock Analysis forecast page (peer_fcf_feed.parse_sa), refreshed every night;
           data/market_fcf/consensus.json keeps the fiscal years (revenue, EPS) and the page's 'Last updated'.
Valid      FCF margin >= 2% (the study's own-margin floor), consensus revenue in USD, EPS consensus of the current fiscal year > 0
           and of the next > 0 where the page shows it (the panel's FY1 > 0 and FY2 > 0), yield > 0.
Median     of the valid names' yields (= 1 / median FCF multiple, the study's statistic).

Writes data/market_fcf/latest.json (the cross-section) and adds D to data/market_fcf/median.json (series: D -> median, counts).
Refuses (exit 2, series untouched) when fewer than 500 names are valid.

  python3 market_fcf_feed.py D [--no-refresh]     nightly (step 2h2b, before multiple_remark)
  python3 market_fcf_feed.py show [D]             print the series entry
"""
import concurrent.futures as cf, datetime as dt, json, os, re, statistics, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
import secfacts as S
import peer_fcf_feed as PF
OUT = os.path.join(HERE, 'data', 'market_fcf')
SERIES = os.path.join(OUT, 'median.json')
SCREENER = 'https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&download=true'
TOPN, TAU, MIN_VALID, MARGIN_MAX_AGE = 1000, 0.02, 500, 100
BAD_NAME = re.compile(r'\b(Preferred|Depositary|Notes|Warrants?|Limited Partner(ship)?|Units?|Rights)\b')
SEC_UA = os.environ.get('SEC_UA') or 'valuation-research script admin@example.com'  # $SEC_UA (env) first: sec.gov refuses the placeholder with 403; no personal details in code


def _json(path, default):
    try: return json.load(open(path))
    except Exception: return default


def _dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'; json.dump(obj, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def num(x):
    try: return float(str(x).replace('$', '').replace(',', ''))
    except Exception: return 0.0


def universe():
    """[(sym, cap, price)] top TOPN US common by market cap from the Nasdaq screener file."""
    import requests
    r = requests.get(SCREENER, headers={'User-Agent': 'Mozilla/5.0 (research script)', 'Accept': 'application/json'}, timeout=90)
    r.raise_for_status(); rows = r.json()['data']['rows']
    U = []
    for x in rows:
        s = x['symbol'].strip().replace('/', '.'); cap, px = num(x.get('marketCap')), num(x.get('lastsale'))  # class shares: BRK/B -> BRK.B
        if x.get('country') != 'United States' or '^' in s or BAD_NAME.search(x.get('name') or '') or cap <= 0 or px <= 0: continue
        U.append((s, cap, px))
    if len(U) < 2000: raise RuntimeError(f'screener file has only {len(U)} US common rows; download looks incomplete')
    return sorted(U, key=lambda u: -u[1])[:TOPN]


def sec_ciks():
    f = os.path.join(S.CACHE, 'company_tickers.json')
    if not (os.path.exists(f) and time.time() - os.path.getmtime(f) < 86400):  # www.sec.gov refuses secfacts' bare User-Agent
        body = urllib.request.urlopen(urllib.request.Request('https://www.sec.gov/files/company_tickers.json', headers={'User-Agent': SEC_UA}), timeout=60).read()
        open(f + '.tmp', 'wb').write(body); os.replace(f + '.tmp', f)
    d = json.load(open(f))
    return {v['ticker'].upper().replace('-', '.'): int(v['cik_str']) for v in d.values()}


def filers_since(day0, D):
    """CIKs with a 10-Q / 10-K (or amendment) in the EDGAR daily form index for days after day0 through D."""
    out, t = set(), dt.date.fromisoformat(day0) + dt.timedelta(days=1)
    while t <= dt.date.fromisoformat(D):
        if t.weekday() < 5:
            q = (t.month - 1) // 3 + 1
            u = f'https://www.sec.gov/Archives/edgar/daily-index/{t.year}/QTR{q}/form.{t:%Y%m%d}.idx'
            try:
                time.sleep(0.15)
                txt = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': SEC_UA}), timeout=60).read().decode('latin-1')
                for ln in txt.split('\n'):
                    if ln[:12].strip() in ('10-Q', '10-K', '10-Q/A', '10-K/A', '10-KT'):
                        m = re.search(r'\s(\d{3,10})\s+\d{8}\s', ln)
                        if m: out.add(int(m.group(1)))
            except Exception as e:
                # a holiday has no index (404); SEC answers 403 for a day's index until it is posted (seen lagging by a
                # week in Dec 2026), so a 403 day is read from EDGAR full-text search instead (same forms, that filing date)
                if '404' in str(e): pass
                elif '403' in str(e): out |= filers_efts(t)
                else: raise
        t += dt.timedelta(days=1)
    return out


def filers_efts(t):
    """CIKs with a 10-Q / 10-K (or amendment) filed on day t, from EDGAR full-text search (efts.sec.gov), paged 100 at a time."""
    import edgar_filings as EF
    out, start, total = set(), 0, None
    while total is None or start < min(total, 10000):
        u = (f'https://efts.sec.gov/LATEST/search-index?forms=10-Q,10-K,10-KT&dateRange=custom'
             f'&startdt={t:%Y-%m-%d}&enddt={t:%Y-%m-%d}&from={start}')
        st, body = EF.http_get(u, timeout=60)
        if st != 200: raise RuntimeError(f'{u}: HTTP {st or "no answer"} {body[:80]}')
        h = json.loads(body)['hits']
        total = h['total']['value']
        if not h['hits']: break
        for x in h['hits']:
            for c in x['_source'].get('ciks', []): out.add(int(c))
        start += len(h['hits'])
        time.sleep(0.15)
    return out


CAPEX = S.C['capex'] + ['PaymentsToAcquireOtherPropertyPlantAndEquipment', 'PaymentsToAcquireOtherProductiveAssets',
                        'PaymentsToAcquireOilAndGasPropertyAndEquipment', 'PaymentsToAcquireOilAndGasProperty']
REVENUE = S.C['revenue'] + ['RevenuesNetOfInterestExpense']


def ttm(cf, names):
    """(TTM value, period end, concepts) from the entries of all the listed concepts merged per period (the first-listed concept
    tagging a period wins: a filer that moved tags between its 10-K and its 10-Qs, ANET's capex, still adds up), by secfacts.flows'
    rule: last FY + YTD - prior-year YTD, or the FY when the annual report is the latest filing; None if nothing current."""
    per, used = {}, {}
    for n in names:
        for tax in ('us-gaap', 'ifrs-full'):
            c = (cf.get('facts') or {}).get(tax, {}).get(n)
            if not c: continue
            for unit, es in c['units'].items():
                if unit != 'USD': continue
                for e in S._dedupe([e for e in es if e.get('form') in S.ANNUAL_FORMS + S.Q_FORMS]):
                    k = (e.get('start'), e['end'])
                    if k not in per: per[k] = e; used[k] = n
    if not per: return None
    f = S.flows({'facts': {'us-gaap': {'X': {'units': {'USD': list(per.values())}}}}}, ['X'])
    if not f or not f['fy']: return None
    a = f['fy'][-1]
    if f['ytd'] and f['ytd_prior'] and f['ytd']['end'] > a['end']:
        y, p = f['ytd'], f['ytd_prior']
        return a['val'] + y['val'] - p['val'], y['end'], sorted({used[(e.get('start'), e['end'])] for e in (a, y, p)})
    return a['val'], a['end'], [used[(a.get('start'), a['end'])]]


def read_margin(sym, cik, D):
    """TTM filed FCF margin as filed by D: (operating cash flow - capex) / revenue from SEC XBRL companyfacts (the SEC ticker
    file's CIK), each line over the same TTM end. A filer with no standard capex tag over that period (a custom tag, NEE) is
    left out: reading it as 0 would overstate its yield. The companyfacts download is removed after the read unless another script caches it."""
    cf_path = os.path.join(S.CACHE, f'cf_{cik:010d}.json'); keep = os.path.exists(cf_path)
    try: cf = S.asof_facts(S.companyfacts(cik), D)
    finally:
        if not keep and os.path.exists(cf_path): os.remove(cf_path)
    cfo = ttm(cf, S.C['cfo'])
    if not cfo: return dict(margin=None, why='no filed TTM operating cash flow', read=D, cik=cik)
    rv, cx = ttm(cf, REVENUE), ttm(cf, CAPEX)
    rv = rv if rv and rv[1] == cfo[1] else None; cx = cx if cx and cx[1] == cfo[1] else None
    if not rv or rv[0] <= 0: return dict(margin=None, why=f'no filed TTM revenue to {cfo[1]} (operating cash flow period)', read=D, cik=cik)
    if not cx: return dict(margin=None, why=f'no standard capex tag to {cfo[1]} (custom tag: left out rather than read as 0)', read=D, cik=cik)
    capex = cx[0]
    return dict(margin=(cfo[0] - capex) / rv[0], fcf_ttm=cfo[0] - capex, rev_ttm=rv[0], margin_end=cfo[1], read=D, cik=cik,
                concepts=[rv[2], cfo[2], cx[2]])


def consensus(sym):
    """Stock Analysis forecast page -> compact snapshot (years with revenue and EPS, currency, 'Last updated')."""
    u = f'https://stockanalysis.com/stocks/{sym.lower().replace(".", "-")}/forecast/'
    html = urllib.request.urlopen(urllib.request.Request(u, headers=PF.UA), timeout=30).read().decode('utf-8', 'replace')
    p = PF.parse_sa(html)
    i = html.find('table:{annual:{'); seg = html[i:html.find('quarterly:', i)]
    dates = PF._arr(seg, 'dates'); eps = PF._arr(seg, 'adjustedEps') or PF._arr(seg, 'eps')
    e = {d: (float(v) if v is not None else None) for d, v in zip(dates, eps)} if len(eps) == len(dates) else {}
    for y in p['years']: y['eps'] = e.get(y['end'])
    return dict(retrieved_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), url=u, currency=p['currency'],
                last_updated=p['last_updated'], years=p['years'])


def row(sym, cap, px, m, c, D):
    r = dict(cap=cap, price=px)
    if not m or m.get('margin') is None: return dict(r, valid=False, why=(m or {}).get('why', 'no filed margin'))
    r.update(margin=round(m['margin'], 6), margin_end=m.get('margin_end'))
    if not c: return dict(r, valid=False, why='no consensus page')
    if c.get('currency') not in (None, 'USD'): return dict(r, valid=False, why=f"consensus in {c['currency']}")
    y = PF.fy_majority(c['years'], D)
    if not y: return dict(r, valid=False, why='no consensus revenue for the fiscal year covering most of the NTM')
    est = [x for x in c['years'] if x['kind'] == 'estimate']
    r.update(rev=y['revenue'], rev_fy=y['end'], rev_updated=c.get('last_updated'))
    if m['margin'] < TAU: return dict(r, valid=False, why='FCF margin < 2%')
    if not est or est[0].get('eps') is None or est[0]['eps'] <= 0: return dict(r, valid=False, why='current-year EPS consensus missing or <= 0')
    if len(est) > 1 and est[1].get('eps') is not None and est[1]['eps'] <= 0: return dict(r, valid=False, why='next-year EPS consensus <= 0')
    yld = m['margin'] * y['revenue'] / cap
    if yld <= 0: return dict(r, valid=False, why='yield <= 0')
    return dict(r, yld=round(yld, 6), valid=True)


def run(D, do_refresh=True):
    U = universe(); ciks = sec_ciks()
    M = _json(os.path.join(OUT, 'margins.json'), {}); C = _json(os.path.join(OUT, 'consensus.json'), {})
    last = _json(SERIES, {}).get('series') or {}
    since = max((k for k in last if k < D), default=None)
    filed = filers_since(since, D) if since and do_refresh else set()
    todo = []
    for s, cap, px in U:
        cik = ciks.get(s.upper())
        if not cik: continue
        e = M.get(s)
        if not e or e.get('cik') != cik or cik in filed or (dt.date.fromisoformat(D) - dt.date.fromisoformat(e['read'])).days > MARGIN_MAX_AGE:
            todo.append((s, cik))
    def get_m(a):
        s, cik = a
        try: return s, read_margin(s, cik, D)
        except Exception as ex: return s, dict(margin=None, why=f'filed margin: {str(ex)[:120]}', read=D, cik=cik)
    if do_refresh or not M:
        with cf.ThreadPoolExecutor(4) as ex:
            for s, m in ex.map(get_m, todo): M[s] = m
    def get_c(s):
        try: return s, consensus(s)
        except Exception as ex: return s, dict(error=str(ex)[:120])
    if do_refresh:
        with cf.ThreadPoolExecutor(6) as ex:
            for s, c in ex.map(get_c, [u[0] for u in U]):
                if 'error' in c and C.get(s, {}).get('years'): C[s]['refresh_error'] = c['error']  # keep the last good page, flagged
                else: C[s] = c
    rows = {}
    for s, cap, px in U:
        if s.upper() not in ciks: rows[s] = dict(cap=cap, price=px, valid=False, why='no SEC CIK in the ticker file'); continue
        c = C.get(s) if C.get(s, {}).get('years') else None
        if c and (dt.date.fromisoformat(D) - dt.date.fromisoformat(c['retrieved_utc'][:10])).days > 7: c = None  # stale page: not used
        rows[s] = row(s, cap, px, M.get(s), c, D)
    ys = sorted(r['yld'] for r in rows.values() if r.get('valid'))
    why = {}
    for r in rows.values():
        if not r.get('valid'): k = re.sub(r': .*', '', r['why']); why[k] = why.get(k, 0) + 1
    _dump(M, os.path.join(OUT, 'margins.json')); _dump(C, os.path.join(OUT, 'consensus.json'))
    if len(ys) < MIN_VALID:
        print(f'market_fcf_feed {D}: only {len(ys)} valid names (need {MIN_VALID}); series not written. Reasons: {why}', file=sys.stderr); sys.exit(2)
    med = statistics.median(ys)
    entry = dict(median_yield=round(med, 6), median_multiple=round(1 / med, 4), n_valid=len(ys), n_universe=len(U),
                 p25=round(ys[len(ys) // 4], 6), p75=round(ys[3 * len(ys) // 4], 6), invalid=why,
                 smallest_cap=U[-1][1], screener_fetched=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'))
    full = _json(SERIES, {}); full.setdefault('about', __doc__.split('\n\n')[0]); full.setdefault('series', {})[D] = entry
    full['series'] = dict(sorted(full['series'].items())); _dump(full, SERIES)
    _dump(dict(date=D, **entry, rows=rows), os.path.join(OUT, 'latest.json'))
    print(f"market_fcf_feed {D}: median NTM FCF yield {med:.4%} ({1 / med:.2f}x) over {len(ys)} valid of {len(U)}; invalid {why}")
    return entry


def median_on(D, exact=False):
    """(date, median_yield) of the series entry on D, or (exact=False) the latest on or before D; None if none."""
    s = (_json(SERIES, {}).get('series') or {})
    if D in s: return D, s[D]['median_yield']
    if exact: return None
    ks = [k for k in s if k <= D]
    return (ks[-1], s[ks[-1]]['median_yield']) if ks else None


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'show': print(json.dumps((_json(SERIES, {}).get('series') or {}).get(a[1] if len(a) > 1 else max((_json(SERIES, {}).get('series') or {'': 0})), {}), indent=1))
    else: run(a[0], '--no-refresh' not in a)
