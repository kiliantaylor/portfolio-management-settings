"""RULES 39: every cited source opens and is dated when it is cited. source_snap.snap refuses a page that errors (the 456X
404), one robots.txt disallows (the OECD PDF), one whose text without scripts shows none of its figures (the Treasury
par-yield page), and a forecast source with no date (Singularity); it saves a dated text copy of a good page and points the
checker at it; an SEC filing is dated from the SEC index and registered so the checker's fetch is allowed.
run_digest.gate_prep refuses the round before any checker brief is written while a source is refused.
No network: http_get and the SEC index are stubbed.  python3 test_source_snap.py"""
import shared_log
import inspect, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import source_snap as SS

T = tempfile.mkdtemp(); rd = f'{T}/runs/2026-12-01/ZZZ'; os.makedirs(rd)
SS.SEC_LOG = f'{T}/sec_text_fetches.jsonl'
NAV = '<html><body><nav>' + ' '.join(['Home About Data Services Press Releases Reports'] * 20) + '</nav><script>render()</script></body></html>'
ARTICLE = ('<html><head><meta property="article:published_time" content="2026-11-20T10:00:00Z"></head><body><p>'
           + 'Industry outlook. ' * 20 + 'We forecast the optical transceiver market at $26.4 billion in 2027.</p></body></html>')
UNDATED = '<html><body><p>' + 'Optics supply chain notes. ' * 20 + 'AEC units reach 12.5 million in 2027.</p></body></html>'
PAGES = {
    'https://ex.com/robots.txt': (200, 'text/plain', b'User-agent: *\nDisallow: /content/dam/\n'),
    'https://ex.com/404': (404, 'text/html', b''),
    'https://ex.com/content/dam/faq.pdf': (200, 'application/pdf', b'%PDF-1.4'),
    'https://ex.com/textview': (200, 'text/html', NAV.encode()),
    'https://ex.com/outlook': (200, 'text/html; charset=utf-8', ARTICLE.encode()),
    'https://ex.com/undated': (200, 'text/html', UNDATED.encode()),
    'https://ex.com/botwall': (403, 'text/html', b'blocked'),
    'https://ex.com/paywall': (402, 'text/html', b''),
}
fetched = []
def get(u, timeout=40):
    fetched.append(u); st, ct, b = PAGES.get(u, (404, 'text/html', b'')); return st, ct, b, u
SS._ROBOTS.clear()

r = SS.snap(rd, 'https://ex.com/404', values=['268.0'], get=get)
assert r['status'] == 'refused' and '404' in r['reason'], r                                       # error page refused
r = SS.snap(rd, 'https://ex.com/content/dam/faq.pdf', values=['15%'], get=get)
assert r['status'] == 'refused' and 'robots.txt' in r['reason'], r                                # robots.txt disallow refused
assert 'https://ex.com/content/dam/faq.pdf' not in fetched                                        # and never fetched
r = SS.snap(rd, 'https://ex.com/textview', values=['4.12%'], get=get)
assert r['status'] == 'refused' and 'none of the figures' in r['reason'], r                       # script-only page refused
r = SS.snap(rd, 'https://ex.com/undated', forecast=True, values=['12.5M'], get=get)
assert r['status'] == 'refused' and 'no publication date' in r['reason'], r                       # undated forecast refused
r = SS.snap(rd, 'https://ex.com/undated', forecast=False, values=['12.5M'], get=get)
assert r['status'] == 'ok' and r['published'] is None                                             # undated non-forecast page is fine
r = SS.snap(rd, 'https://ex.com/outlook', forecast=True, values=['$26.4B'], get=get)
assert r['status'] == 'ok' and r['published'] == '2026-11-20' and 'metadata' in r['date_basis'], r
txt = open(r['file']).read(); assert '26.4 billion' in txt and 'PAGE DATE: 2026-11-20' in txt
r = SS.snap(rd, 'https://ex.com/paywall', values=['1.5'], get=get)
assert r['status'] == 'refused' and 'login or payment' in r['reason'], r                         # paywall refused
r = SS.snap(rd, 'https://ex.com/botwall', values=['1.5'], get=get)
assert r['status'] == 'ok' and r['kind'] == 'script_blocked' and 'WebFetch' in SS.brief_line(r)    # anti-bot 403: checker's fetch tool
line = SS.brief_line(SS.load(rd)['https://ex.com/outlook']); assert 'SNAPSHOT' in line and SS.load(rd)['https://ex.com/outlook']['file'] in line

# SEC filing: no fetch (www.sec.gov refuses scripts), dated from the SEC index, registered for the gate
SS.filing_date = lambda u: ('2026-12-01', 'SEC filing index (8-K filed)')
sec = 'https://www.sec.gov/Archives/edgar/data/1807794/000162828026076473/credoq22027ex-991.htm'
r = SS.snap(rd, sec, values=['268.0'], get=get)
assert r['status'] == 'ok' and r['published'] == '2026-12-01' and sec not in fetched, r
reg = [json.loads(l) for l in shared_log.lines(SS.SEC_LOG)]; assert reg[-1]['filing'] == '1807794/000162828026076473' and reg[-1]['purpose'] == 'citation gate'
assert 'registered' in SS.brief_line(r)

# gate(): refused list for the round; a source saved at cite time is reused, not fetched again
groups = {'https://ex.com/outlook': [dict(item='market 2027', value='$26.4B', basis='estimate')],
          'https://ex.com/404': [dict(item='AEC units', value='12.5M', basis='reported')],
          '(no source cited)': [dict(item='x', value='1', basis='reported')]}
n0 = fetched.count('https://ex.com/outlook')
snaps, refused = SS.gate(rd, groups, {'https://ex.com/outlook'}, get=get)
assert len(refused) == 1 and refused[0]['url'] == 'https://ex.com/404' and refused[0]['figures'], refused
assert snaps['https://ex.com/outlook']['status'] == 'ok' and fetched.count('https://ex.com/outlook') == n0

# run_digest.gate_prep refuses (SystemExit) before the first shard brief is written
import run_digest
src = inspect.getsource(run_digest.gate_prep)
assert 'SS.gate(' in src and 'raise SystemExit' in src[src.index('SS.gate('):]
assert src.index('SS.gate(') < src.index("brief_shard_") and src.index('SS.gate(') < src.index('checklist.json')
# 2026-12-03 (AMZN 12-02, a relay page that opened at cite time began answering scripts 404 mid-round)
RELAY = ('<html><head><meta property="article:published_time" content="2026-06-24"></head><body><p>' + 'Commerce media notes. ' * 20
         + 'Commerce media ad spend reaches $83.71 billion in 2026.</p></body></html>')
PAGES['https://ex.com/relay'] = (200, 'text/html', RELAY.encode())
r = SS.snap(rd, 'https://ex.com/relay', forecast=True, values=['$83.71B'], get=get); assert r['status'] == 'ok', r
PAGES['https://ex.com/relay'] = (404, 'text/html', b'')                                          # the page dies mid-round
r = SS.snap(rd, 'https://ex.com/relay', forecast=True, values=['$83.71B'], get=get)
assert r['status'] == 'ok' and r['kind'] == 'html' and os.path.exists(r['file']) and '404' in r['live_check']['result'], r  # saved copy kept
snaps, refused = SS.gate(rd, {'https://ex.com/relay': [dict(item='commerce media 2026', value='$83.71B', basis='estimate')]}, {'https://ex.com/relay'}, get=get)
assert not refused and snaps['https://ex.com/relay']['status'] == 'ok', refused                 # the gate checks the saved copy
# never saved in this round, but archived: the Wayback copy is saved and linked
PAGES['https://ex.com/dead'] = (404, 'text/html', b'')
WB = 'https://web.archive.org/web/20260701000000/https://ex.com/dead'
PAGES['https://archive.org/wayback/available?url=https%3A%2F%2Fex.com%2Fdead'] = (200, 'application/json', json.dumps({'archived_snapshots': {'closest': {'url': WB}}}).encode())
PAGES[WB] = (200, 'text/html', RELAY.encode())
r = SS.snap(rd, 'https://ex.com/dead', forecast=True, values=['$83.71B'], get=get)
assert r['status'] == 'ok' and r['kind'] == 'archived_copy' and r['copy_url'] == WB and r['published'] == '2026-06-24', r
assert 'ARCHIVED COPY' in SS.brief_line(r) and WB in open(r['file']).read()
# an archived copy that does not show the cited figure is no copy: refused
PAGES['https://ex.com/dead2'] = (404, 'text/html', b'')
r = SS.snap(rd, 'https://ex.com/dead2', values=['$99.99B'], get=get)
assert r['status'] == 'refused' and 'no archived copy' in r['reason'], r
# a date the page carries in HTML-escaped structured data (Tiger Brokers news: &quot;pubTime&quot;) is the page's own date
assert SS.page_date('x &quot;pubTime&quot;:&quot;2026-11-16 21:30&quot;,', '') == ('2026-11-16', 'page structured data (pubTime)')
print('test_source_snap: ok')
