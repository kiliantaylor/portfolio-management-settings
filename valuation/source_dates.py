"""Known source dates (RULES.md 39, Kilian 2026-12-09: "if you know the date of a transcript or a source just write it. Install
some guardrails to make sure you never hallucinate an incorrect date though").

A cited page that prints no date (an earnings-call transcript on Webull) can still carry its date when that date is a known
event, but only once code ties it to an independent record. The agent never just types a date:

  date_basis  how the date is known                                   verified by
  page        the page states it (meta tag, <time>, text)             source_snap.page_date (code reads the page)
  filing      an SEC filing document                                  the SEC filing index (source_snap.filing_date)
  event       an earnings call the page transcribes or recaps         an 8-K Item 2.02 (results release) filed within
                                                                       EVENT_SLACK days of the date (edgar_filings.check),
                                                                       or the company's own release page whose page date is
                                                                       that day; AND the saved page names the company and
                                                                       the quarter

Refused: a future date, a date after the page was fetched, no matching record, an edgar_filings FAILED answer with no release
fallback, or a page that does not name the company or the quarter. The gate checker then confirms, reading the page, that it is
that company's call for that quarter (shard row `date_check`: ok | wrong); `wrong` fails the round (timeliness.gate_check).

  python3 source_snap.py add RUN_DIR URL [--forecast] --event-date YYYY-MM-DD --sym SYM --quarter "Q3 2026" [--release URL]
"""
import datetime as dt, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)

EVENT_SLACK = 1  # days: a release after the close is filed the same day or the next morning; a call can be the morning after
ORD = {1: 'first', 2: 'second', 3: 'third', 4: 'fourth'}


def _d(s):
    try: return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError): return None


def parse_quarter(q):
    """'Q3 2026' / 'Q3 FY2026' / '3Q26' / 'third quarter 2026' -> (3, 2026) or None."""
    s = str(q or '').strip()
    m = (re.search(r'\bQ([1-4])\s*[\'’]?\s*(?:FY\s*)?(20\d\d|\d\d)\b', s, re.I) or re.search(r'\b([1-4])Q\s*(?:FY\s*)?(20\d\d|\d\d)\b', s, re.I))
    if m: return int(m.group(1)), int(m.group(2)) % 100 + 2000
    m = re.search(r'\b(first|second|third|fourth)\s+(?:fiscal\s+)?quarter\s+(?:of\s+)?(?:fiscal\s+(?:year\s+)?)?(20\d\d)\b', s, re.I)
    if m: return {v: k for k, v in ORD.items()}[m.group(1).lower()], int(m.group(2))
    return None


def names_quarter(text, q):
    """The page names quarter q=(n, year): 'Q3 2026', "Q3'26", 'Q3 FY26', 'third quarter ... 2026'."""
    n, y = q; t = text or ''
    if re.search(rf"\bQ{n}\s*(?:[\'’]|FY\s*|fiscal\s*)?\s*(?:20)?{y % 100:02d}\b", t, re.I): return True
    if re.search(rf"\b{n}Q\s*(?:FY\s*)?(?:20)?{y % 100:02d}\b", t, re.I): return True
    return bool(re.search(rf'\b{ORD[n]}[\s-]+(?:fiscal[\s-]+)?quarter\b', t, re.I) and re.search(rf'\b(?:FY\s*)?{y}\b', t))


def names_company(text, sym, name=''):
    t = text or ''
    if sym and re.search(rf'(?<![A-Za-z]){re.escape(sym.upper())}(?![A-Za-z])', t): return True
    words = [w for w in re.findall(r'[A-Za-z][A-Za-z&\-]+', name or '') if w.upper() not in ('INC', 'CORP', 'CORPORATION', 'CO', 'LTD', 'PLC', 'THE', 'HOLDINGS', 'GROUP', 'COMPANY')]
    return bool(words) and all(re.search(rf'\b{re.escape(w)}\b', t, re.I) for w in words[:2])


def verify_event(sym, date, quarter, text, fetched_utc=None, release=None, check=None, release_snap=None):
    """-> (ok, basis_or_reason, evidence). check: edgar_filings.check stand-in (tests); release_snap: fn(url) -> source_snap record."""
    D = _d(date); q = parse_quarter(quarter)
    today = _d(fetched_utc) or dt.datetime.now(dt.timezone.utc).date()
    if not D: return False, f'event date {date!r} is not YYYY-MM-DD', {}
    if D > today: return False, f'event date {D} is after the page was fetched ({today})', {}
    if not sym: return False, 'an event date needs --sym (the company whose call it is)', {}
    if not q: return False, f'quarter {quarter!r} not understood: give it like "Q3 2026"', {}
    ev = dict(date_basis='event', event='earnings_call', sym=sym.upper(), quarter=f'Q{q[0]} {q[1]}', date=D.isoformat())
    name, routes = '', []
    if check is None:
        import edgar_filings; check = edgar_filings.check
    try:
        o = check(sym, '8-K', (D - dt.timedelta(days=EVENT_SLACK)).isoformat(), (D + dt.timedelta(days=EVENT_SLACK)).isoformat(), '2.02')
        name = o.get('name') or ''
        routes.append(dict(route='edgar_filings.py 8-K Item 2.02', answer=o.get('answer'),
                           filings=[dict(acc=f.get('acc'), date=f.get('date'), url=f.get('url')) for f in o.get('filings') or []]))
    except (Exception, SystemExit) as e:  # noqa: BLE001 - a failed route is recorded, never hidden
        o = dict(answer='FAILED'); routes.append(dict(route='edgar_filings.py 8-K Item 2.02', answer='FAILED', error=f'{type(e).__name__}: {e}'[:200]))
    basis = None
    if o.get('answer') == 'YES':
        f = (o.get('filings') or [{}])[0]
        basis = f"event: {sym.upper()} Q{q[0]} {q[1]} earnings call; 8-K Item 2.02 filed {f.get('date')} ({f.get('url') or f.get('acc')})"
    elif release:
        r = (release_snap or (lambda u: {}))(release) or {}
        rt = open(r['file']).read() if r.get('file') and os.path.exists(r['file']) else ''
        routes.append(dict(route='company release page', url=release, status=r.get('status'), published=r.get('published'), date_basis=r.get('date_basis')))
        if r.get('status') == 'ok' and r.get('published') == D.isoformat() and names_quarter(rt, q) and names_company(rt, sym, name):
            basis = f"event: {sym.upper()} Q{q[0]} {q[1]} earnings call; company release dated {D} on its page ({release})"
    ev['routes'] = routes
    if not basis:
        why = {'NO': f'edgar_filings.py answered NO: no 8-K Item 2.02 filed {D - dt.timedelta(days=EVENT_SLACK)} to {D + dt.timedelta(days=EVENT_SLACK)}',
               'FAILED': 'edgar_filings.py FAILED on every route'}.get(o.get('answer'), 'no record')
        return False, (f'{why}' + ('; the --release page is not dated that day or does not name the company and quarter' if release else
                       '; give --release URL (the company\'s own results release dated that day)') + ': the date is not written'), ev
    if not names_quarter(text, q): return False, f'the saved page does not name Q{q[0]} {q[1]}: it may be another call', ev
    if not names_company(text, sym, name): return False, f'the saved page does not name {sym.upper()} or {name}: it may be another company\'s call', ev
    ev['basis'] = basis
    return True, basis, ev
