"""Known source dates (RULES 39, Kilian 2026-12-09: "if you know the date of a transcript or a source just write it. Install some
guardrails to make sure you never hallucinate an incorrect date though"). An undated transcript (AMD Q3 call on Webull) takes
its call date only when an 8-K Item 2.02 filed within a day (edgar_filings.check, stubbed) or the company's release dated that
day backs it and the page names the company and quarter; a wrong, future or unbacked date is refused; the gate checker's
date_check wrong (or none) fails the round; a typed-in `published` for a page that states no date is not taken.
No network.  python3 test_source_dates.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import source_dates as SD, source_snap as SS, timeliness as TL

fails = []
def ok(c, msg): print(('ok   ' if c else 'FAIL ') + msg); c or fails.append(msg)

T = tempfile.mkdtemp(); rd = f'{T}/runs/2026-12-09/INTC'; os.makedirs(rd)
SS.SEC_LOG = f'{T}/sec.jsonl'
TRANSCRIPT = ('<html><body><p>' + 'Earnings call transcript. ' * 20 + 'Advanced Micro Devices (AMD) Q3 2026 earnings call. '
              'Lisa Su: we now see the server CPU TAM reaching $220 billion.</p></body></html>')
OTHER_Q = TRANSCRIPT.replace('Q3 2026', 'Q2 2026')
RELEASE = ('<html><head><meta property="article:published_time" content="2026-11-04T20:05:00Z"></head><body><p>' + 'News. ' * 30 +
           'AMD reports third quarter 2026 financial results.</p></body></html>')
PAGES = {'https://wb.com/t': (200, 'text/html', TRANSCRIPT.encode()), 'https://wb.com/q2': (200, 'text/html', OTHER_Q.encode()),
         'https://ir.amd.com/r': (200, 'text/html', RELEASE.encode()), 'https://wb.com/robots.txt': (404, 'text/plain', b''),
         'https://ir.amd.com/robots.txt': (404, 'text/plain', b'')}
def get(u, timeout=40):
    st, ct, b = PAGES.get(u, (404, 'text/html', b'')); return st, ct, b, u
SS._ROBOTS.clear()

def edgar(answer, date='2026-11-04'):
    def check(sym, form, since, until, item):
        assert form == '8-K' and item == '2.02'
        hit = answer == 'YES' and since <= date <= until
        return dict(name='ADVANCED MICRO DEVICES INC', answer='YES' if hit else ('NO' if answer != 'FAILED' else 'FAILED'),
                    filings=[dict(acc='0000002488-26-000101', date=date, url='https://www.sec.gov/x')] if hit else [])
    return check

def add(url, **known):
    return SS.snap(rd, url, forecast=True, values=('220',), get=get, known=known or None)

# 1 the AMD case: 8-K Item 2.02 filed the call day -> dated, basis event
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] == 'ok' and r['published'] == '2026-11-04' and r['date_basis'].startswith('event: AMD Q3 2026')
   and r['date_verified']['basis'], 'undated transcript takes the call date backed by an 8-K Item 2.02')
ok('KNOWN DATE 2026-11-04' in SS.brief_line(r) and 'date_check' in SS.brief_line(r), 'checker brief asks to confirm the known date')
# 2 a date off by more than a day from the 8-K is refused (hallucinated date)
r = add('https://wb.com/t', date='2026-11-10', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] == 'refused' and 'NO' in r['reason'], 'a date with no 8-K Item 2.02 within a day is refused')
# 3 future date refused
r = add('https://wb.com/t', date='2027-02-03', sym='AMD', quarter='Q4 2026', check=edgar('YES', '2027-02-03'))
ok(r['status'] == 'refused' and 'after the page was fetched' in r['reason'], 'a date after the fetch is refused')
# 4 page names another quarter
r = add('https://wb.com/q2', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] == 'refused' and 'does not name Q3 2026' in r['reason'], 'a transcript of another quarter is refused')
# 5 wrong company
r = add('https://wb.com/t', date='2026-11-04', sym='NVDA', quarter='Q3 2026', check=lambda *a: dict(name='NVIDIA CORP', answer='YES', filings=[dict(date='2026-11-04')]))
ok(r['status'] == 'refused' and 'does not name NVDA' in r['reason'], 'a transcript of another company is refused')
# 6 EDGAR FAILED: release fallback dated that day passes; without it refused
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('FAILED'))
ok(r['status'] == 'refused' and 'FAILED' in r['reason'], 'EDGAR failed and no release: refused')
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('FAILED'), release='https://ir.amd.com/r')
ok(r['status'] == 'ok' and 'company release dated 2026-11-04' in r['date_basis'], 'EDGAR failed: the company release dated that day backs it')
r = add('https://wb.com/t', date='2026-11-05', sym='AMD', quarter='Q3 2026', check=edgar('FAILED'), release='https://ir.amd.com/r')
ok(r['status'] == 'refused', 'a release dated another day does not back the date')
# 7 no known date: still refused as before
r = SS.snap(rd, 'https://wb.com/q2', forecast=True, values=('220',), get=get)
ok(r['status'] == 'refused' and '--event-date' in r['reason'], 'undated forecast without a known date is refused and names the route')
ok(SD.parse_quarter("Q3'26") == (3, 2026) and SD.parse_quarter('third quarter fiscal 2026') == (3, 2026) and SD.parse_quarter('FY26') is None,
   'quarter labels parse')

# 8 timeliness: known date needs the checker's date_check ok; a typed date on an undated page is not taken
rd2 = f'{T}/runs/2026-12-09/AMDX'; os.makedirs(rd2)
SS.snap(rd2, 'https://wb.com/t', True, ('220',), get, known=dict(date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES')))
SS.snap(rd2, 'https://wb.com/q2', False, ('220',), get)  # undated, no known date
row = dict(source_url='https://wb.com/t', result='ok')
ag = {}
out = TL.date_rows(rd2, [row], ag)
ok(len(out) == 1 and out[0]['result'] == 'date_unconfirmed', 'no date_check from the checker fails the round')
ok(ag['https://wb.com/t']['published'] == '2026-11-04', 'verified date fills the checker\'s empty published')
ok(not TL.date_rows(rd2, [dict(row, date_check='ok')], {}), 'date_check ok passes')
out = TL.date_rows(rd2, [dict(row, date_check='wrong', note='this is the Q2 call')], {})
ok(out and out[0]['result'] == 'wrong_date' and 'Q2' in out[0]['page_shows'], 'date_check wrong fails the round')
ag = {}; TL.date_rows(rd2, [], ag)
ok(ag.get('https://wb.com/q2', {}).get('page_undated'), 'undated page with no verified date is marked')
src = dict(title='AMD Q2 call', url='https://wb.com/q2', published='2026-08-05', kind='sell_side')
f = TL.screen(src, '2026-12-09', [src], ag['https://wb.com/q2'])
ok(f and f['result'] == 'no_pub_date', 'a typed-in published on an undated page is not taken')
ok(TL.screen(src, '2026-09-01', [src], {}) is None, 'the same source is dated when the page itself states nothing is known (no snapshot)')

print('all passed' if not fails else f'{len(fails)} FAILED'); sys.exit(1 if fails else 0)
