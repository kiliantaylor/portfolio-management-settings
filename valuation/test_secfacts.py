"""RULES 18: secfacts.untagged refuses a filing-text fetch when XBRL tags the figure (no reason given) and a non-filing URL;
an untagged figure is registered; a given reason is logged as a bypass for Kilian. No network: lookup is stubbed.
python3 test_secfacts.py"""
import contextlib, io, json, os, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import secfacts as S
T = tempfile.mkdtemp(); S.FETCH_LOG = f'{T}/fetches.jsonl'; logged = []
sys.modules['guards'] = types.SimpleNamespace(log=lambda rule, why, **k: logged.append((rule, why)))
HITS = [dict(concept='us-gaap:InterestExpense', label='Interest expense', unit='USD', newest='2026-09-30',
             rows=[dict(kind='Q', start='2026-07-01', end='2026-09-30', val=358e6, form='10-Q', filed='2026-11-01', url='u')])]
tagged = {'v': True}
S.lookup = lambda sym, words, period=None, limit=40: ('ZZZ', 1, ['interest'], HITS if tagged['v'] else [])
URL = 'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000123/q3.htm'


def refused(*a, **k):
    try:
        with contextlib.redirect_stdout(io.StringIO()): S.untagged(*a, **k)
    except SystemExit as e: return str(e)


assert 'not a filing document URL' in refused('ZZZ', 'https://example.com/x', 'interest')
r = refused('ZZZ', URL, 'interest expense'); assert r and 'REFUSED (sec-tagged-fetch)' in r, r          # tagged: refused
assert not os.path.exists(S.FETCH_LOG)
assert refused('ZZZ', URL, 'interest expense', why='tagged value excludes capitalized interest') is None  # reason: logged bypass
row = json.loads(open(S.FETCH_LOG).read().splitlines()[-1]); assert row['bypass'] and logged == [('sec-tagged-fetch', 'tagged value excludes capitalized interest')]
tagged['v'] = False
assert refused('ZZZ', URL, 'backlog narrative') is None                                                 # untagged: registered
assert not json.loads(open(S.FETCH_LOG).read().splitlines()[-1])['bypass'] and len(logged) == 1
print('test_secfacts: ok')
