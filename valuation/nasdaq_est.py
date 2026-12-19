"""Save consensus snapshots to data/estimates/SYM.json in the alphavantage record layout (peers.py av_fy reads them).

EPS: Nasdaq.com analyst earnings forecast (Zacks consensus EPS), api.nasdaq.com, fiscal years + quarters.
Revenue (since 2026-12-07): S&P Global Market Intelligence consensus via the Stock Analysis forecast page
  (peer_fcf_feed.refresh_consensus, which also refreshes data/consensus_sa/SYM.json): the current and next fiscal year and
  the next two fiscal quarters, matched to the EPS records by fiscal period end (same month, or within 7 days). Gives
  peers.py its EV/NTM sales column and multiple_remark.py its 'ps' legs.
  2026-11-04 to 2026-12-06 revenue came from Zacks consensus sales (www.zacks.com detailed-earning-estimates). That page
  went behind a bot wall (Incapsula) between 2026-12-03 06:59Z (last good fetch, data/estimates/feeds/SNOW_zacks_*) and
  the 2026-12-06 23:19Z nightly refresh, and the parse returned {} without an error, so every snapshot written since then
  carried revenue_estimate_average null. One revenue provider for every night (no Zacks-first fallback), so a re-marked
  multiple never moves on a provider switch.
A snapshot whose fiscal years carry no revenue is still written (its EPS is good), then save() raises NoRevenue and the
command exits 1: a missing revenue field is an error, never a silent null.
No free EBITDA consensus feed: EV/EBITDA NTM stays blank for these rows.

  python3 nasdaq_est.py SYM ...
"""
import json, os, re, sys, time, calendar, datetime as dt, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUT = '/mnt/project-files/valuation/data/estimates'
MON = {m: i for i, m in enumerate(calendar.month_abbr) if m}
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36', 'Accept': '*/*'}
MULT = {'K': 1e3, 'M': 1e6, 'B': 1e9, 'T': 1e12}

def mend(y, mo): return dt.date(y, mo, calendar.monthrange(y, mo)[1]).isoformat()
def end(s):
    m, y = s.split(); return mend(int(y), MON[m])
def get(u): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read().decode('utf-8', 'replace')

def money(s):
    s = s.replace(',', '').replace('$', '').strip()
    m = re.fullmatch(r'(-?[\d.]+)\s*([KMBT]?)', s)
    return float(m.group(1)) * MULT.get(m.group(2), 1) if m else None

class NoRevenue(RuntimeError):
    """A consensus snapshot or page with no revenue figure where one is required."""


def match_period(e, ends, days=7):
    """The SA period end matching the EPS record's period end e (a month-end date): same year-month, else within `days`."""
    for x in ends:
        if x[:7] == e[:7]: return x
    d0 = dt.date.fromisoformat(e)
    near = [x for x in ends if abs((dt.date.fromisoformat(x) - d0).days) <= days]
    return near[0] if near else None


def sa_revenue(sym):
    """S&P Global consensus revenue (Stock Analysis forecast page) -> (snapshot, {period_end: dict(mean, n, horizon, label)}),
    estimate periods only. Raises (NoRevenue or a fetch error) when the page gives none."""
    import peer_fcf_feed as PF
    sa = PF.refresh_consensus(sym)
    out = {}
    for hz, key in (('fiscal year', 'years'), ('fiscal quarter', 'quarters')):
        for y in sa.get(key) or []:
            if y.get('kind') == 'estimate' and y.get('revenue'):
                out[(hz, y['end'])] = dict(mean=y['revenue'], n=y.get('analysts'), horizon=hz,
                                           label=f"{'FY' if hz == 'fiscal year' else 'fiscal quarter'} ending {y['end']}")
    if not any(h == 'fiscal year' for h, _ in out):
        raise NoRevenue(f"{sa['url']}: no fiscal-year revenue estimate")
    return sa, out


def zacks_sales(sym, qtr=False):
    """Zacks consensus sales table -> {period_end: dict(mean, n, high, low, label)}; {} if the page has none. qtr=True keeps only the
    quarter columns (a fiscal Q4 ends on the fiscal year end, and the year column would overwrite it; routines/sales_metrics.py)."""
    u = f'https://www.zacks.com/stock/quote/{sym}/detailed-earning-estimates'
    t = get(u); i = t.find('<h1>Sales Estimates</h1>')
    if i < 0:  # 2026-12-07: a bot-wall page (Incapsula) used to come back as {} with no error
        raise NoRevenue(f'{u}: no Sales Estimates table ({len(t)} bytes{", bot wall" if "Incapsula" in t else ""})')
    tbl = t[i:t.find('</table>', i)]
    heads = re.findall(r'<th[^>]*>\s*([^<]*?)\s*<br\s*/?>\s*\((\d{1,2})/(\d{4})\)', tbl)
    rows = {}
    for tr in re.findall(r'<tr>(.*?)</tr>', tbl, re.S):
        cells = [re.sub(r'<[^>]+>', '', c).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S)]
        if cells: rows[cells[0]] = cells[1:]
    out = {}
    for j, (lab, mo, y) in enumerate(heads):
        g = lambda k: (rows.get(k) or [None] * len(heads))[j]
        mean = money(g('Zacks Consensus Estimate') or '')
        if mean is None or (qtr and 'Qtr' not in lab): continue
        n = g('# of Estimates')
        out[mend(int(y), int(mo))] = dict(mean=mean, n=int(n) if n and n.isdigit() else None, high=money(g('High Estimate') or ''),
                                          low=money(g('Low Estimate') or ''), label=f'{lab} ({mo}/{y})')
    return u, out

def save(sym):
    u = f'https://api.nasdaq.com/api/analyst/{sym}/earnings-forecast'
    d = json.loads(get(u))['data']
    recs = []
    for key, hz in (('yearlyForecast', 'fiscal year'), ('quarterlyForecast', 'fiscal quarter')):
        for r in (d.get(key) or {}).get('rows') or []:
            recs.append(dict(date=end(r['fiscalEnd']), horizon=hz, eps_estimate_average=str(r['consensusEPSForecast']),
                             eps_estimate_high=str(r['highEPSForecast']), eps_estimate_low=str(r['lowEPSForecast']),
                             eps_estimate_analyst_count=str(r['noOfEstimates']), eps_estimate_revision_up_trailing_30_days=str(r['up']),
                             eps_estimate_revision_down_trailing_30_days=str(r['down']), revenue_estimate_average=None, raw_row=r))
    try:
        time.sleep(1); sa, rv = sa_revenue(sym); err = None
    except Exception as e:
        sa, rv, err = None, {}, f'{type(e).__name__}: {str(e)[:200]}'
    matched = set()
    for r in recs:
        k = match_period(r['date'], [e for h, e in rv if h == r['horizon']])
        if k:
            z = rv[(r['horizon'], k)]; matched.add((r['horizon'], k))
            r.update(revenue_estimate_average=str(z['mean']), revenue_estimate_high=None, revenue_estimate_low=None,
                     revenue_estimate_analyst_count=None if z['n'] is None else str(z['n']),
                     revenue_source=f"S&P Global consensus via Stock Analysis, {z['label']}, {sa['url']} (last updated {sa.get('last_updated')})")
    for hk in sorted(set(rv) - matched, key=lambda x: x[1]):  # an estimate period with no EPS row: sales-only record
        z = rv[hk]
        recs.append(dict(date=hk[1], horizon=hk[0], eps_estimate_average=None, revenue_estimate_average=str(z['mean']),
                         revenue_estimate_high=None, revenue_estimate_low=None,
                         revenue_estimate_analyst_count=None if z['n'] is None else str(z['n']),
                         revenue_source=f"S&P Global consensus via Stock Analysis, {z['label']}, {sa['url']} (last updated {sa.get('last_updated')})",
                         sales_only=True))
    unmatched = [r['date'] for r in recs if r.get('sales_only')]
    src = f'Nasdaq.com analyst earnings forecast (Zacks consensus EPS), {u}'
    if sa: src += f"; S&P Global consensus revenue via Stock Analysis, {sa['url']} (last updated {sa.get('last_updated')})"
    snap = dict(symbol=sym, format='alphavantage',
                format_note='record layout only; EPS is Zacks consensus (Nasdaq.com), revenue is S&P Global consensus (Stock Analysis); no EBITDA',
                retrieved_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), source=src, records=recs,
                sales_only_periods=unmatched, revenue_currency=sa and sa.get('currency'), revenue_error=err)
    json.dump(snap, open(f'{OUT}/{sym}.json', 'w'), indent=1)
    fy = [(r['date'], r['eps_estimate_average'], r['revenue_estimate_average'] and f"{float(r['revenue_estimate_average'])/1e9:.3f}B")
          for r in sorted(recs, key=lambda r: r['date']) if r['horizon'] == 'fiscal year']
    print(sym, fy)
    if not any(r['horizon'] == 'fiscal year' and r.get('revenue_estimate_average') not in (None, '', 'None') for r in recs):
        raise NoRevenue(f'{sym}: snapshot written with no fiscal-year revenue consensus ({err or "no period matched"})')
    return snap

if __name__ == '__main__':
    bad = []
    for sym in sys.argv[1:]:
        try: save(sym.upper())
        except Exception as e: bad.append(sym); print(sym, 'FAILED:', str(e)[:150], file=sys.stderr)
        time.sleep(1)
    if bad: print('failed:', ' '.join(bad)); sys.exit(1)
