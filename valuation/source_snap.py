"""Every cited source opens and is dated when it is cited (RULES.md 39).

A source the gate cannot open (an error page, a robots.txt-disallowed PDF, a page whose figures appear only after its
scripts run, a forecast page with no date) is refused when it is cited, not found 30 minutes into a gate round. Each page
is fetched once by script and saved in the round (RUN_DIR/sources/: the text and index.json with the fetch time, the page's
own date and where that date came from); the gate checkers read the saved copy instead of re-fetching it.

  python3 source_snap.py add RUN_DIR URL [--forecast]   fetch, date and save one cited page; exit 1 + REFUSED: reason
  python3 source_snap.py show RUN_DIR URL               print the saved record
  python3 source_snap.py add RUN_DIR URL [--forecast] --event-date D --sym SYM --quarter "Q3 2026" [--release URL]
        a page that prints no date (an earnings-call transcript) carries the call date only when source_dates.py ties it to an
        8-K Item 2.02 filed within a day (edgar_filings.py) or the company's release dated that day, and the page names the
        company and quarter (Kilian 2026-12-09); the gate checker then confirms it (date_check)

The citing agent runs `add` for every URL it cites, and replaces any refused source before the set is handed on.
run_digest.py gate / gate-update runs the same check on every URL a checker would open and refuses the round, before any
checker starts, while one is refused (gate/unopenable.json).

What is refused:
- HTTP errors (404, 410, 5xx other than 503 ...), a login or payment wall (401, 402), timeouts, a non-text body; except that a
  page saved in this round when it still opened keeps its saved copy, and a page with a Wayback / archive.today copy that opens
  and shows the cited figures is saved from that copy (kind archived_copy, copy_url: link it, RULES 40) (2026-12-03, AMZN 12-02);
- a URL the site's robots.txt disallows for automated fetches (the checkers' fetch tool honours it too);
- a page whose text (without running scripts) shows none of the figures cited to it;
- a forecast source (RULES.md 14) whose page states no publication date and has no verified event date (source_dates.py);
- a claimed event date no independent record confirms.
SEC filing documents (www.sec.gov/Archives) refuse script fetches with a generic User-Agent; they are dated by the SEC's
filing index (data.sec.gov submissions) and registered in data/sec_text_fetches.jsonl for the gate (purpose
"citation gate"), so the checker's own fetch is allowed. A site that answers scripts with 403 / 429 / 503 (anti-bot
walls such as investing.com) is not refused: the citing agent opened it with its fetch tool and the checker does the same. XBRL stays first (RULES.md 18): the checker still runs
secfacts.py lookup before reading one. The Nasdaq / Zacks consensus feeds go through consensus_fetch.py.
Generic User-Agent, no personal details."""
import concurrent.futures as CF, datetime as dt, hashlib, html, json, os, re, ssl, subprocess, sys, tempfile, threading
import urllib.error, urllib.parse, urllib.request, urllib.robotparser

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import shared_log; from shared_log import append_jsonl  # each row in its own shard file (shared mount, RULES 34)
UA = 'valuation-research script'
SEC_LOG = os.path.join(HERE, 'data', 'sec_text_fetches.jsonl')
BOT_WALL = (403, 429, 503)  # anti-bot answers to a script; not proof the page is gone
MIN_TEXT = 200  # characters of visible text below which a page shows nothing without its scripts
MONTHS = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}


def _ctx():
    for p in (os.environ.get('SSL_CERT_FILE'), os.environ.get('REQUESTS_CA_BUNDLE'), '/root/.ccr/ca-bundle.crt'):
        if p and os.path.exists(p): return ssl.create_default_context(cafile=p)
    return ssl.create_default_context()


def http_get(url, timeout=40):
    """-> (status, content_type, body bytes, final url). Tests replace this."""
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
            return r.status, r.headers.get('Content-Type') or '', r.read(30_000_000), r.geturl()
    except urllib.error.HTTPError as e: return e.code, e.headers.get('Content-Type') or '', b'', url
    except Exception as e: return 0, f'{type(e).__name__}: {str(e)[:160]}', b'', url


_ROBOTS, _RLOCK = {}, threading.Lock()
def robots_ok(url, get=None):
    p = urllib.parse.urlsplit(url); host = f'{p.scheme}://{p.netloc}'
    with _RLOCK: rp = _ROBOTS.get(host)
    if rp is None:
        st, _, body, _ = (get or http_get)(host + '/robots.txt', 20)
        rp = urllib.robotparser.RobotFileParser()
        if st == 200 and body: rp.parse(body.decode('utf-8', 'replace').splitlines())
        else: rp.parse([])  # no robots.txt (or none readable): everything allowed
        with _RLOCK: _ROBOTS[host] = rp
    return rp.can_fetch(UA, url)


# ------------------------------------------------------------------------------------------------------------- text, date
def html_text(t):
    t = re.sub(r'(?is)<(script|style|noscript|svg|template)\b.*?</\1>', ' ', t)
    t = re.sub(r'(?i)<(br|/p|/div|/tr|/li|/h\d|/td|/th)\b[^>]*>', '\n', t)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
    return '\n'.join(re.sub(r'[ \t\r\f\v]+', ' ', l).strip() for l in t.split('\n') if l.strip())


def pdf_text(body):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'x.pdf'); open(p, 'wb').write(body)
        r = subprocess.run(['pdftotext', '-layout', p, '-'], capture_output=True, text=True, timeout=120)
        info = subprocess.run(['pdfinfo', p], capture_output=True, text=True, timeout=30).stdout
    return r.stdout, info


def _iso(y, m, d=1):
    try: return dt.date(int(y), int(m), int(d)).isoformat()
    except ValueError: return None


DATE_RX = [  # (regex, builder)
    (re.compile(r'\b(20\d\d|19\d\d)-(\d\d)-(\d\d)'), lambda m: _iso(m[1], m[2], m[3])),
    (re.compile(r'\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(20\d\d)\b', re.I),
     lambda m: _iso(m[3], MONTHS[m[1][:3].lower()], m[2])),
    (re.compile(r'\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+(20\d\d)\b', re.I),
     lambda m: _iso(m[3], MONTHS[m[2][:3].lower()], m[1])),
    (re.compile(r'\b(\d{1,2})/(\d{1,2})/(20\d\d)\b'), lambda m: _iso(m[3], m[1], m[2])),
    (re.compile(r'\b(january|february|march|april|may|june|july|august|september|october|november|december)\s+(20\d\d)\b', re.I),
     lambda m: _iso(m[2], MONTHS[m[1][:3].lower()], 1)),
]


def first_date(s):
    best = None
    for rx, mk in DATE_RX:
        m = rx.search(s or '')
        if m and mk(m) and (best is None or m.start() < best[0]): best = (m.start(), mk(m))
    return best[1] if best else None


META_KEYS = r'(?:article:published_time|article:modified_time|og:updated_time|datePublished|dateModified|date|dc\.date(?:\.issued)?|' \
            r'citation_publication_date|citation_date|pubdate|publish[-_]date|sailthru\.date|parsely-pub-date|last-modified)'


def page_date(raw_html, text, pdfinfo=''):
    """-> (YYYY-MM-DD, basis) for the date the page states, or (None, why)."""
    if raw_html:
        for m in re.finditer(r'(?is)<meta\b[^>]*>', raw_html):
            tag = m.group(0)
            if re.search(r'(?:property|name|itemprop)\s*=\s*["\']' + META_KEYS + r'["\']', tag, re.I):
                c = re.search(r'content\s*=\s*["\']([^"\']+)', tag, re.I); d = first_date(c.group(1)) if c else None
                if d: return d, 'page metadata (' + re.search(META_KEYS, tag, re.I).group(0) + ')'
        m = re.search(r'(?:"|&quot;)(datePublished|dateModified|uploadDate|pubTime|publishTime|publish_time)(?:"|&quot;)\s*:\s*(?:"|&quot;)([^"&]+)', raw_html)
        if m and first_date(m.group(2)): return first_date(m.group(2)), f'page structured data ({m.group(1)})'
        m = re.search(r'(?is)<time\b[^>]*datetime\s*=\s*["\']([^"\']+)', raw_html)
        if m and first_date(m.group(1)): return first_date(m.group(1)), 'page <time> tag'
    for m in re.finditer(r'(?i)\b(published|updated|last updated|posted|released|issued|as of|dated?)\b[:\s,-]{0,6}(.{0,40})', text or ''):
        d = first_date(m.group(2))
        if d: return d, f'page text ("{m.group(1)} ...")'
    d = first_date((text or '')[:2500])
    if d: return d, 'first date in the page text'
    if pdfinfo:
        m = re.search(r'(?m)^(CreationDate|ModDate):\s*(.+)$', pdfinfo)
        if m:
            d = first_date(m.group(2)) or (lambda x: _iso(*x.groups()) if x else None)(re.search(r'(20\d\d)\D?(\d\d)\D?(\d\d)', m.group(2)))
            if d: return d, f'PDF {m.group(1)}'
    return None, 'the page states no date'


def nums(v):
    """Digit strings of the figures in a cited value ('$268.0M' -> ['2680', '268']) for a loose is-it-on-the-page test."""
    out = []
    for a, b in re.findall(r'(\d[\d,]*)(\.\d+)?', str(v or '')):
        a = a.replace(',', '')
        if len(a + (b or '')) < 2 and not b: continue
        whole = (a + (b or '').lstrip('.')).rstrip('0') or a
        out += [whole, a] if b else [a]
    return [x for x in dict.fromkeys(out) if len(x) >= 2]


def shows_any(text, values):
    """None when the values carry no figure; else whether any figure's digits appear in the text."""
    want = [n for v in values for n in nums(v)]
    if not want: return None
    t = re.sub(r'(?<=\d)[,.\s](?=\d)', '', text or '')
    return any(n in t for n in want)


# ------------------------------------------------------------------------------------------------------------------ SEC
def is_filing(url): return bool(re.search(r'(?:www\.)?sec\.gov/(?:Archives/edgar/data/|ix\?doc=/?Archives/edgar/data/)', url or '', re.I))


def filing_date(url):
    sys.path.insert(0, HERE)
    import secfacts
    key = secfacts.filing_key(url)
    if not key: return None, 'not a filing document URL'
    cik, accn = key.split('/')
    want = f'{accn[:10]}-{accn[10:12]}-{accn[12:]}'
    try:
        sub = secfacts.submissions(int(cik)); blocks = [sub['filings']['recent']]
        for f in sub['filings'].get('files') or []:
            blocks.append(secfacts._get(f"https://data.sec.gov/submissions/{f['name']}", f"{secfacts.CACHE}/{f['name']}"))
        for r in blocks:
            if want in r['accessionNumber']:
                i = r['accessionNumber'].index(want); return r['filingDate'][i], f"SEC filing index ({r['form'][i]} filed)"
    except Exception as e: return None, f'SEC filing index not read ({type(e).__name__})'
    return None, 'accession not in the SEC filing index'


def register_sec(url, rd, items):
    import secfacts
    key = secfacts.filing_key(url)
    row = dict(utc=dt.datetime.utcnow().strftime('%Y-%m-%dT%H:%MZ'), symbol=os.path.basename(rd.rstrip('/')), update=None, url=url,
               filing=key, item='citation gate: ' + '; '.join(str(x)[:80] for x in items[:3]), purpose='citation gate', terms=[], tagged=[],
               why=None, bypass=False)
    append_jsonl(SEC_LOG, row)


# ---------------------------------------------------------------------------------------------------------------- snapshot
def sid(url): return hashlib.sha1(url.encode()).hexdigest()[:16]
def _idx_path(rd): return os.path.join(rd, 'sources', 'index.json')
_ILOCK = threading.Lock()


def load(rd):
    try: return json.load(open(_idx_path(rd)))
    except (OSError, ValueError): return {}


def _save(rd, url, rec):
    with _ILOCK:
        idx = load(rd); idx[url] = rec
        os.makedirs(os.path.dirname(_idx_path(rd)), exist_ok=True)
        tmp = _idx_path(rd) + '.tmp'; json.dump(idx, open(tmp, 'w'), indent=1); os.replace(tmp, _idx_path(rd))


def _kept(rd, url, why, now):
    """The record saved when the page last opened, still readable on disk -> that record, noting the live page now fails."""
    r = load(rd).get(url)
    if not r or r.get('status') != 'ok' or r.get('kind') not in ('html', 'pdf', 'text', 'archived_copy') or not os.path.exists(r.get('file') or ''):
        return None
    r = dict(r, live_check=dict(utc=now, result=why), note=f"live page {why} at {now}; the gate checks the copy saved {r.get('fetched_utc')}")
    _save(rd, url, r); return r


def archived(rd, url, forecast, values, now, why, get=None, run=None):
    """A Wayback or archive.today copy of a page that no longer opens, saved as the snapshot when it opens and shows the cited
    figures (RULES 40: a copy that opens is used and linked). -> record or None."""
    import source_ladder as L
    g = get or http_get; tries = []
    if get is not None and run is None: run = lambda u: dict(status=0, err='no browser with an injected fetch')  # tests: no real browser
    try:
        st, _, body, _ = g('https://archive.org/wayback/available?url=' + urllib.parse.quote(url, safe=''))
        w = ((json.loads(body or b'{}').get('archived_snapshots') or {}).get('closest') or {}).get('url')
        if w: tries.append(('wayback', w))
    except (ValueError, AttributeError): pass
    tries.append(('archive_today', 'https://archive.ph/newest/' + url))
    for route, cu in tries:
        try: d, raw = L.fetch_any(cu, g, run)
        except Exception: continue
        if d.get('result') != 'opened': continue
        text = html_text(raw) if (raw or '').lstrip()[:1] == '<' else (raw or '')
        if len(text.strip()) < MIN_TEXT or shows_any(text, values) is False: continue
        dte, basis = page_date(raw, text)
        if forecast and not dte: continue
        f = os.path.join(rd, 'sources', sid(url) + '.txt'); os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, 'w').write(f'URL: {url}\nARCHIVED COPY ({route}): {d.get("final") or cu}\nFETCHED (UTC): {now}\nPAGE DATE: {dte or "none stated"} ({basis})\n\n{text}')
        rec = dict(url=url, fetched_utc=now, forecast=bool(forecast), status='ok', kind='archived_copy', file=f, copy_url=d.get('final') or cu,
                   route=route, published=dte, date_basis=basis, chars=len(text), live_check=dict(utc=now, result=why),
                   note=f'the live page {why}; the gate checks the {route} copy; link the copy where the source is quoted (RULES 40)')
        _save(rd, url, rec); return rec
    return None


def snap(rd, url, forecast=False, values=(), get=None, items=(), run=None, known=None):
    """Fetch, date and save one cited page. -> record with status 'ok' | 'refused' (+ reason).
    known: {date, sym, quarter[, release]} an event date for a page that prints none, written only once source_dates.py
    ties it to an independent record (Kilian 2026-12-09)."""
    get = get or http_get
    now = dt.datetime.utcnow().strftime('%Y-%m-%dT%H:%MZ')
    rec = dict(url=url, fetched_utc=now, forecast=bool(forecast))
    def done(**k):
        rec.update(k); _save(rd, url, rec); return rec
    if not re.match(r'https?://', url or ''): return done(status='refused', reason='not a web address')
    try:
        sys.path.insert(0, HERE); import consensus_fetch
        if consensus_fetch.feed_of(url): return done(status='ok', kind='consensus_feed', published=now[:10], date_basis='consensus feed (fetch date)')
    except ImportError: pass
    if is_filing(url):
        d, basis = filing_date(url)
        register_sec(url, rd, list(items) or list(values))
        return done(status='ok', kind='sec_filing', published=d, date_basis=basis,
                    note='registered for the citation gate in data/sec_text_fetches.jsonl; XBRL lookup first (RULES.md 18)')
    if not robots_ok(url, get):
        return done(status='refused', reason=f"the site's robots.txt disallows automated fetches of this address ({urllib.parse.urlsplit(url).netloc}); cite a page the checker can open")
    st, ct, body, final = get(url)
    if st == 0: st, ct, body, final = get(url)  # one retry on a network error or timeout
    if st in BOT_WALL:  # the site turns away scripts, not readers: the checker's fetch tool opens these (investing.com 403)
        return done(status='ok', kind='script_blocked', published=None, date_basis=f'not read (HTTP {st} to scripts)',
                    note='the citing agent opened it with its fetch tool; the checker opens it the same way')
    if st in (401, 402):
        return done(status='refused', reason=f'HTTP {st}: the page needs a login or payment; cite a source the checker can open')
    if st != 200 or not body:
        why = f'HTTP {st or ct}' + (' (page not found)' if st == 404 else '') + ' when fetched'
        kept = _kept(rd, url, why, now)  # 2026-12-03 (AMZN 12-02: a relay page cited and opened at cite time began answering
        if kept: return kept             # scripts 404 mid-round): a page saved earlier stays checkable on its saved copy
        arc = archived(rd, url, forecast, values, now, why, get, run)  # else an archived copy, used and linked (RULES 40)
        if arc: return arc
        return done(status='refused', reason=why + '; no saved copy in this round and no archived copy (Wayback, archive.today) that '
                    'shows the cited figures: cite another source, or run source_ladder.py exhaust URL before saying it will not open')
    raw, info = '', ''
    if 'pdf' in ct.lower() or body[:5] == b'%PDF-':
        try: text, info = pdf_text(body)
        except Exception as e: return done(status='refused', reason=f'PDF could not be read ({type(e).__name__})')
        kind = 'pdf'
    elif re.search(r'html|xml', ct, re.I) or body.lstrip()[:1] == b'<':
        raw = body.decode('utf-8', 'replace'); text = html_text(raw); kind = 'html'
    elif re.search(r'text|json|csv', ct, re.I):
        text = body.decode('utf-8', 'replace'); kind = 'text'
    else: return done(status='refused', reason=f'not a readable page ({ct or "unknown type"})')
    if len(text.strip()) < MIN_TEXT:
        return done(status='refused', reason=f'the page shows almost no text without running its scripts ({len(text.strip())} characters)')
    on = shows_any(text, values)
    if on is False:
        return done(status='refused', reason='the page text (as served, without running scripts) shows none of the figures cited to it: '
                    'cite a page or data file (CSV, PDF, release) that shows them')
    d, basis = page_date(raw, text, info)
    kd, extra = None, {}
    if known and d:  # the page's own date wins; the claimed one is kept beside it for the checker
        extra['known_date_ignored'] = dict(claimed=known.get('date'), note='the page states its own date, which is used')
    elif known:
        import source_dates
        ok_, why, kd = source_dates.verify_event(known.get('sym'), known.get('date'), known.get('quarter'), text, now, known.get('release'),
                                                 known.get('check'), lambda u: snap(rd, u, False, (), get, run=run))
        if not ok_:
            return done(status='refused', date_verified=kd, reason=f'known date not verified (source_dates.py): {why}. Never write a date '
                        'that no record backs: cite a dated copy, or give the event date with a record that confirms it')
        d, basis = kd['date'], why
    if forecast and not d:
        return done(status='refused', reason='forecast source with no publication date on the page (RULES.md 14): cite a dated edition, or, '
                    'when the date is a known event (an earnings call), add --event-date D --sym SYM --quarter "Qn YYYY" [--release URL] so '
                    'source_dates.py verifies it')
    f = os.path.join(rd, 'sources', sid(url) + '.txt'); os.makedirs(os.path.dirname(f), exist_ok=True)
    open(f, 'w').write(f'URL: {url}\nFETCHED (UTC): {now}\nPAGE DATE: {d or "none stated"} ({basis})\n\n{text}')
    return done(status='ok', kind=kind, file=f, final_url=final, published=d, date_basis=basis, chars=len(text),
                sha256=hashlib.sha256(body).hexdigest(), date_verified=kd, **extra)


def gate(rd, groups, fc_urls=(), get=None, workers=8):
    """Snapshot every URL a gate checker would open (reusing one saved at cite time). -> ({url: rec}, [refused recs])."""
    idx = load(rd); out = {}
    def one(u):
        vals = [it.get('value') for it in groups[u] if it.get('basis') not in ('claim', 'timeliness')]
        items = [it.get('item') for it in groups[u]]
        r = idx.get(u)
        if r and r.get('status') == 'ok' and (r.get('kind') != 'sec_filing') and (not (u in fc_urls) or r.get('published')):
            if r.get('kind') not in ('html', 'pdf', 'text', 'archived_copy') or os.path.exists(r.get('file') or ''): return u, r
        return u, snap(rd, u, u in fc_urls, vals, get, items)
    urls = [u for u in groups if re.match(r'https?://', u)]
    with CF.ThreadPoolExecutor(workers) as ex:
        for u, r in ex.map(one, urls): out[u] = r
    return out, [dict(r, figures=[f"{it.get('item')} = {it.get('value')}" for it in groups[u]][:6]) for u, r in out.items() if r.get('status') != 'ok']


def brief_line(rec):
    if not rec or rec.get('status') != 'ok': return ''
    if rec.get('kind') == 'sec_filing':
        return (f"  SEC FILING (filed {rec.get('published') or '?'}; registered for this gate, so your fetch is allowed): run secfacts.py lookup "
                'first; open the document only for what the tags do not carry')
    if rec.get('kind') == 'consensus_feed': return ''
    if rec.get('kind') == 'archived_copy':
        return (f"  ARCHIVED COPY ({rec.get('route')}, saved {rec['fetched_utc']}; the live page {rec.get('live_check', {}).get('result')}): "
                f"{rec['file']} (copy {rec.get('copy_url')})  -> read this file; do not fetch the URL again")
    if rec.get('kind') == 'script_blocked':
        return f"  NO SNAPSHOT (the site turns away scripts, {rec.get('date_basis')}): open it with WebFetch"
    kd = rec.get('date_verified')
    if kd and kd.get('basis'):
        return (f"  SNAPSHOT saved {rec['fetched_utc']}: {rec['file']}  -> read this file; do not fetch the URL again\n"
                f"  KNOWN DATE {kd['date']} (the page prints none; {kd['basis']}). Confirm from the text that this is {kd['sym']}'s "
                f"{kd['quarter']} earnings call: on every row for this URL record published {kd['date']} and date_check ok, or "
                "date_check wrong with what the page shows (another company, quarter or event)")
    return (f"  SNAPSHOT saved {rec['fetched_utc']} (page date {rec.get('published') or 'none stated'}, from {rec.get('date_basis')}): "
            f"{rec['file']}  -> read this file (grep / sed for the figures); do not fetch the URL again")


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 3 or a[0] not in ('add', 'show'): print(__doc__); sys.exit(1)
    rd, url = os.path.abspath(a[1]), a[2]
    if a[0] == 'show': print(json.dumps(load(rd).get(url) or {}, indent=1)); sys.exit(0)
    def opt(k): return a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    known = dict(date=opt('--event-date'), sym=opt('--sym'), quarter=opt('--quarter'), release=opt('--release')) if opt('--event-date') else None
    r = snap(rd, url, forecast='--forecast' in a, known=known)
    if r['status'] != 'ok': print(f"REFUSED (RULES.md 39): {url}\n  {r['reason']}\n  Cite another source that shows the figure.\n  Before saying it will not open, run source_ladder.py exhaust URL (RULES.md 40)."); sys.exit(1)
    print(f"OK {url}\n  page date {r.get('published') or 'none stated'} ({r.get('date_basis')})" + (f"\n  saved {r['file']}" if r.get('file') else ''))
