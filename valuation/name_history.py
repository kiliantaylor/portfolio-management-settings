"""What happened on a name since a date, from our own records, in one table: run this before stating our target, the Street,
a trade or the sizing call on SYM for any past day, and before claiming any of it is absent (RULES 43, absence_search.py).

  python3 valuation/name_history.py SYM [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--forms 8-K,SC 13D] [--no-filings] [--all-days]

--since defaults to 7 days before SYM's newest trade (or 30 days back when it has none). The table's target is that night's close; a trade was made against the prior nightly's target, which
the Book section prints next to each trade as 'target in force'. Rows print only on days where a
trade, the target, a leg, the Street or the sizing call changed, unless --all-days.

Columns (each night's valuation/runs/D/nightly_log.txt, read loose, from runs_archive zips or git through runs_store):
  spot       the close the nightly used                      target   blended research target (12m): the traded target
  mkt / llm  market leg (options q50) / research-agent leg    model    research leg (the driver model's value)
  agents     median of the supervised agent targets           street   analyst-weighted median and firm count
  sizing     the optimizer line: buy N sh / BLOCKED and the binding reason
data/assumption_grades.json research_target is one input to the research leg, never "our target".
Below the table: every book trade (book_sync.trades(), RULES 32), score.json flags when they changed, the pre-print EPS log,
and the SEC filings answer (edgar_filings.check, RULES 42; default 8-K).
A reported deal, bid or price still needs a WebSearch for the figure and one in the bidder's home-market language, logged
with absence_search.py press (RULES 43): this script only covers our own records and EDGAR.
Tests: python3 valuation/test_name_history.py"""
import datetime as dt, glob, json, os, re, statistics, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import runs_store

NUM = r'(-?[\d.]+)'


def run_days():
    days = {os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(runs_store.RUNS, '*', 'nightly_log.txt'))}
    for p in glob.glob(os.path.join(runs_store.ARCH, '20??-??.zip')):
        try: days |= {n.split('/')[0] for n in zipfile.ZipFile(p).namelist() if n.endswith('/nightly_log.txt') and n.count('/') == 1}
        except (OSError, zipfile.BadZipFile): pass
    days |= {n.split('/')[0] for n in runs_store._git_names() if n.count('/') == 1 and n.endswith('/nightly_log.txt')}
    return sorted(d for d in days if re.fullmatch(r'\d{4}-\d\d-\d\d', d))


def parse_log(text, sym):
    """The last occurrence of each of SYM's lines in one nightly log (the log repeats sections on reruns)."""
    s = re.escape(sym)
    out = {}
    for line in text.splitlines():
        m = re.match(rf'{s}\s+spot\s+{NUM}\s+target\s+{NUM}\s+\(([-+][\d.]+)%\)(.*)$', line)
        if m:
            rest = m.group(4)
            d = dict(spot=float(m.group(1)), target=float(m.group(2)), upside=float(m.group(3)))
            for k, rx in (('mkt', rf'mkt tgt\s+{NUM}'), ('llm', rf'llm tgt\s+{NUM}'), ('model', rf'research leg:[^\d-]*{NUM}'),
                          ('tp', rf'\bTP\s+{NUM}'), ('sl', rf'\bSL\s+{NUM}')):
                x = re.search(rx, rest)
                if x: d[k] = float(x.group(1))
            a = re.search(r'agents \[([^\]]*)\]', rest)
            if a:
                v = [float(t) for t in re.findall(r'-?[\d.]+', a.group(1))]
                if v: d['agents'] = round(statistics.median(v), 2)
            x = re.search(r'sup=(\w+)', rest)
            if x: d['sup'] = x.group(1)
            out.update(d); continue
        m = re.match(rf'{s}\s+n=\s*(\d+)\s+eff=\s*{NUM}\s+flat=\s*{NUM}\s+weighted=\s*{NUM}', line)
        if m: out.update(street=float(m.group(4)), street_n=int(m.group(1))); continue
        m = re.match(rf'{s}\s+buy\s+(-?\d+) sh .*binding=(\S+)', line)
        if m: out.update(buy=int(m.group(1)), binding=m.group(2)); continue
        m = re.match(rf'{s}\s+score\s+([-+][\d.]+) at (\d+) sh(.*)$', line)
        if m:
            st = re.search(r'\b([A-Z]{3,})\s*$', m.group(3))
            out.update(score=float(m.group(1)), score_sh=int(m.group(2)), status=st.group(1) if st else ''); continue
        m = re.match(rf'{s}\s+(\w{{3}} \d{{4}}) ours {NUM} street {NUM} gap ([-+][\d.]+)%', line)
        if m: out.update(eps_q=m.group(1), eps=float(m.group(2)), eps_street=float(m.group(3)))
    return out


def sizing(d):
    if 'buy' not in d and 'score' not in d: return ''
    s = [f"buy {d['buy']} sh"] if 'buy' in d else []
    if d.get('status'): s.append(f"{d['status']} at {d.get('score_sh')} sh")
    if d.get('binding'): s.append(d['binding'])
    return ' '.join(s)


def score_flags(day, sym):
    s = runs_store.load_json(day, '', 'score.json') or {}
    n = (s.get('names') or {}).get(sym) or {}
    return n.get('flags') or []


def book(sym, trades=None):
    if trades is None:
        import book_sync
        trades = book_sync.trades()
    return sorted((t for t in trades if t.get('symbol') == sym), key=lambda t: t.get('date', ''))


def preprint(sym, path=None):
    try: d = json.load(open(path or os.path.join(HERE, 'data', 'preprint_log.json')))
    except (OSError, ValueError): return []
    out = []
    for k, r in (d.get('rows') or {}).items():
        if k.split(' ')[0] == sym: out.append(('scored', k, r))
    for k, r in (d.get('forward') or {}).items():
        if k.split(' ')[0] == sym: out.append(('forward', k, r))
    return out


def f(x, nd=2): return '' if x is None else f'{x:.{nd}f}'


def history(sym, since, until, read=runs_store.read_bytes, logs=None):
    rows = []
    for day in (logs if logs is not None else run_days()):
        if not (since <= day <= until): continue
        b = read(day, '', 'nightly_log.txt')
        if b is None: continue
        d = parse_log(b.decode('utf-8', 'replace'), sym)
        if d: rows.append(dict(day=day, **d))
    return rows


KEYS = ('target', 'mkt', 'llm', 'model', 'agents', 'street', 'street_n', 'buy', 'status', 'binding')


def table(rows, trades, all_days=False):
    by_day = {}
    for t in trades: by_day.setdefault(t['date'], []).append(f"{t['side']} {t['shares']}@{t['price']}")
    hdr = f"{'date':10} {'trade':16} {'spot':>8} {'target':>8} {'upside':>7} {'mkt':>8} {'llm':>8} {'model':>8} {'agents':>8} {'street':>10}  sizing"
    L, prev = [hdr], None
    shown = sorted({r['day'] for r in rows} | set(by_day))
    rd = {r['day']: r for r in rows}
    for day in shown:
        r = rd.get(day, {})
        key = tuple(r.get(k) for k in KEYS)
        if not all_days and day not in by_day and r and key == prev and day != shown[-1]: continue
        if r: prev = key
        st = f"{f(r.get('street'))} ({r['street_n']})" if r.get('street') is not None else ''
        up = f"{r['upside']:+.1f}%" if 'upside' in r else ''
        L.append(f"{day:10} {'; '.join(by_day.get(day, [])):16} {f(r.get('spot')):>8} {f(r.get('target')):>8} {up:>7} "
                 f"{f(r.get('mkt')):>8} {f(r.get('llm')):>8} {f(r.get('model')):>8} {f(r.get('agents')):>8} {st:>10}  {sizing(r)}")
    return '\n'.join(L)


def in_force(rows, day):
    """The target a trade on `day` was made against: the newest nightly strictly before that day (nightlies run after the close)."""
    prior = [r for r in rows if r['day'] < day and 'target' in r]
    return prior[-1] if prior else None


def main(a):
    if not a or a[0].startswith('-'): sys.exit(__doc__)
    sym = a[0].upper()
    def opt(k, d=None): return a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d
    trades = book(sym)
    today = dt.date.today().isoformat()
    if opt('--since'): since = opt('--since')
    elif trades: since = (dt.date.fromisoformat(trades[-1]['date']) - dt.timedelta(days=7)).isoformat()
    else: since = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    until = opt('--until', today)
    first = min([since] + [t['date'] for t in trades])
    allrows = history(sym, (dt.date.fromisoformat(first) - dt.timedelta(days=10)).isoformat(), until)
    rows = [r for r in allrows if r['day'] >= since]
    win = [t for t in trades if since <= t['date'] <= until]
    print(f'{sym} {since} to {until} (nightly logs: {len(rows)} days with {sym} lines; prices = close the nightly used)')
    print(table(rows, win, '--all-days' in a))
    pos = 0
    print('\nBook (book_sync.trades(), all dates):')
    for t in trades:
        pos += t['shares'] * (1 if t['side'] == 'buy' else -1)
        r = in_force(allrows, t['date'])
        tf = f"target in force {r['target']:.2f} (nightly {r['day']}, spot {r['spot']:.2f})" if r else 'no earlier nightly'
        print(f"  {t['date']} {t['side']:4} {t['shares']:>5} @ {t['price']:<9} -> {pos:>4} sh  {tf}")
    if not trades: print('  no trades on record')
    last = None
    out = []
    for r in rows:
        fl = score_flags(r['day'], sym)
        if fl != last: out.append(f"  {r['day']}: " + ('; '.join(x[:160] for x in fl) or '(no flags)'))
        last = fl
    if out: print('\nscore.json flags (when they changed):'); print('\n'.join(out))
    eps = [r for r in rows if 'eps' in r]
    if eps:
        e = eps[-1]
        print(f"\nModel EPS {e['eps_q']}: ours {e['eps']} vs Street {e['eps_street']} (nightly {e['day']})")
    pp = preprint(sym)
    if pp:
        print('\nPre-print EPS log (data/preprint_log.json):')
        for kind, k, r in pp:
            h = r.get('history') or []
            last_h = h[-1] if h else r
            ours = last_h.get('eps', r.get('ours_eps')); st = last_h.get('street', r.get('street_eps'))
            act = next((r[x] for x in ('actual', 'actual_eps', 'reported_eps') if r.get(x) is not None), '')
            print(f"  {kind} {k} ({r.get('fiscal_quarter', '')}): ours {ours} street {st} actual {act}")
    if '--no-filings' not in a:
        import edgar_filings
        for form in (opt('--forms') or '8-K').split(','):
            try: print('\n' + edgar_filings.report(edgar_filings.check(sym, form.strip(), since, until)))
            except SystemExit as e: print(f'\nedgar_filings {form}: {e}')
            except Exception as e: print(f'\nedgar_filings {form} FAILED: {type(e).__name__}: {e}')
    print('\nDeal/bid/price reports: WebSearch the figure, in English and the bidder\'s home-market language, and log each with '
          f'absence_search.py press {sym} (RULES 43). Absence of anything of ours: absence_search.py search {sym}.')


if __name__ == '__main__':
    main(sys.argv[1:])
