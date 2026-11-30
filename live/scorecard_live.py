"""Live scorecard: the Holdings tab's Scorecard box (live book vs SPY and equal weight) at today's prices, in the live job.

    python3 live/scorecard_live.py SLICE        (run by live/run.py before build_report.py)

Why (Kilian 2026-11-27 "the scorecard should update automatically"): the box was written only by the nightly
(valuation/scoring/scorecard.py D, nightly.py 3a0), so it sat on the last nightly's close whenever the nightly did not run,
and never moved intraday while the rest of the page did. This reruns the same live_book() from the slice's
valuation/scoring/scorecard.py (no copy of its method here) with two additions, both only for dates after the slice's own
data ends, so the nightly's official closes and dividends always win:
  closes     Yahoo daily bars (split-adjusted close, no dividend adjustment, as the project's daily files) for SPY and every
             name in trades.json; while the market is open today's bar is the live price, so the box is marked to market
  dividends  Yahoo dividend events with an ex-date after the last one dividends.json has for that name; names not in
             dividends.json stay "paying nothing", exactly as the nightly treats them
The forecast rows are left as the nightly wrote them (12-month driver-model forecasts mature months out). The result is
written over the slice's valuation/scoring/scorecard.json (the Actions checkout, never the project files), so
build_report.py puts it on the page and live/patch.py sends only what changed. `as_of` reads "D, live h:mm ET" while
today's bar is still trading. No tokens, no Claude session. Prints one JSON line; any failure leaves the nightly's
scorecard as it was and says why (the live run goes on).
"""
import datetime as dt, importlib.util, json, os, sys, tempfile, urllib.request
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York'); UA = {'User-Agent': 'Mozilla/5.0'}


def yahoo(sym, rng='3mo'):
    """({date: close}, [(ex_date, amount)]) from Yahoo's daily chart; today's bar is the live price while it trades."""
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d&events=div'
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))['chart']['result'][0]
    ts = r.get('timestamp') or []; cl = ((r.get('indicators') or {}).get('quote') or [{}])[0].get('close') or []
    closes = {dt.datetime.fromtimestamp(t, NY).date().isoformat(): round(c, 4) for t, c in zip(ts, cl) if c}
    divs = sorted((dt.datetime.fromtimestamp(int(e['date']), NY).date().isoformat(), float(e['amount']))
                  for e in ((r.get('events') or {}).get('dividends') or {}).values())
    return closes, divs, r.get('meta') or {}


def main(SLICE, now=None, fetch=yahoo):
    now = now or dt.datetime.now(dt.timezone.utc)
    V = f'{SLICE}/valuation'; src = f'{V}/scoring/scorecard.py'; out_p = f'{V}/scoring/scorecard.json'
    if not os.path.exists(src): return dict(skipped='no scoring/scorecard.py in the slice (live/slice.py adds it from the next nightly push)')
    today = now.astimezone(NY).date().isoformat()
    argv = sys.argv; sys.argv = [src, today]  # scorecard.py reads D from argv at import
    try:
        spec = importlib.util.spec_from_file_location('scorecard_live_sc', src); SC = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(SC)
    finally: sys.argv = argv
    T = json.load(open(f'{V}/data/trades.json'))['trades']
    syms = sorted({t['symbol'] for t in T} | {'SPY'})
    got, failed, meta = {}, {}, {}
    for s in syms:
        try: c, d, m = fetch(s); got[s] = (c, d); meta[s] = m
        except Exception as e: failed[s] = str(e)[:80]
    file_closes = SC.closes
    def closes(s):  # the slice's own closes, then Yahoo's for later dates only
        c = dict(file_closes(s)); last = max(c) if c else ''
        c.update({d: v for d, v in (got.get(s) or ({}, []))[0].items() if d > last})
        return c
    SC.closes = closes
    added_px = {}
    for s in got:
        fc = file_closes(s); last = max(fc) if fc else ''
        new = sorted(d for d in got[s][0] if d > last)
        if new: added_px[s] = new
    # dividends: the slice's file plus later ex-dates, in a scratch copy of portfolio/data (scorecard.py reads PORT/data)
    port = SC.PORT; tmp = tempfile.mkdtemp(prefix='sc_live_'); os.makedirs(f'{tmp}/data')
    for f in os.listdir(f'{port}/data'):
        if f != 'dividends.json': os.symlink(os.path.abspath(f'{port}/data/{f}'), f'{tmp}/data/{f}')
    try: DIV = json.load(open(f'{port}/data/dividends.json'))
    except Exception: DIV = {}
    added = []
    for s, rows in list(DIV.items()):
        if not isinstance(rows, list) or s not in got: continue
        last = max((r[0] for r in rows if r and r[0]), default='')
        new = [[d, None, a] for d, a in got[s][1] if d > last and d <= today]
        if new: DIV[s] = rows + new; added += [f'{s} {d} {a}' for d, _, a in new]
    json.dump(DIV, open(f'{tmp}/data/dividends.json', 'w'))
    SC.PORT = tmp
    lb = SC.live_book()
    if 'cum_return' not in lb: return dict(failed=f'live_book: {lb.get("status")}', fetch_failed=failed)
    end = lb['end']
    m = meta.get('SPY') or {}
    trading = (end == today and now.astimezone(NY).time() < dt.time(16, 0) and now.astimezone(NY).weekday() < 5)
    try: sc = json.load(open(out_p))
    except Exception: sc = {}
    if (sc.get('live_book') or {}).get('end', '') > end: return dict(skipped=f'nightly scorecard ({sc["live_book"]["end"]}) is newer than the live data ({end})')
    lb['live'] = dict(time_utc=now.strftime('%Y-%m-%dT%H:%M:%SZ'), through=end, intraday=trading, nightly_as_of=sc.get('as_of'),
                      closes_added=added_px,
                      dividends_added=added, fetch_failed=failed)
    sc['live_book'] = lb
    t = now.astimezone(NY)
    sc['as_of'] = f'{end}, live {t.strftime("%I:%M %p").lstrip("0")} ET' if trading else end
    json.dump(sc, open(out_p, 'w'), indent=1)
    c = lb['cum_return']
    return dict(as_of=sc['as_of'], whole_book=c['whole_book'], spy=c['spy'], equal_weight=c['equal_weight'],
                days=lb['n_days'], dividends_added=added, fetch_failed=failed)


if __name__ == '__main__':
    try: r = main(os.path.abspath(sys.argv[1]))
    except Exception as e: r = dict(failed=repr(e)[:300])
    print(json.dumps(r))
