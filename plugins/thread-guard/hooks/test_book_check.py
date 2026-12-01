"""Tests for book_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_book_check.py"""
import json, os, sys, tempfile
V = tempfile.mkdtemp(); os.makedirs(os.path.join(V, 'data')); open(os.path.join(V, 'book_sync.py'), 'w').write('')
os.environ['BOOK_CHECK_VAL_DIR'] = V; os.environ['BOOK_CHECK_STATE_DIR'] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import book_check as m

def book(*rows): json.dump({'trades': [dict(zip(('fill_id', 'date', 'symbol', 'side', 'shares', 'price'), r)) for r in rows]},
                           open(os.path.join(V, 'data', 'trades.json'), 'w'))
OK = lambda: None
STALE = lambda: 'BOOK-STALE: cannot read the page fills on GitHub: offline'
B = {'command': 'python3 allocate.py 2026-11-30'}
POST = 'mcp__hearthbot__post_message'

book(('a', '2026-11-24', 'T', 'buy', 100, 22.0), ('b', '2026-11-24', 'NFLX', 'buy', 35, 58.0))
assert m.check('Bash', B, 's1', OK) is None                     # first look: recorded, allowed
assert m.check(POST, {'text': 'Sell 36 T'}, 's1', OK) is None   # unchanged book
book(('a', '2026-11-24', 'T', 'buy', 100, 22.0), ('b', '2026-11-24', 'NFLX', 'buy', 35, 58.0), ('c', '2026-11-30', 'T', 'sell', 24, 23.16))
r = m.check('Bash', B, 's1', OK); assert r and r.startswith('BOOK CHANGED') and 'sell 24 T' in r, r
assert m.check('Bash', B, 's1', OK) is None                     # refused once, then the session has seen it
r = m.check(POST, {'text': 'x'}, 's2', OK); assert r is None    # another session's first look
# stale: messages about the book refused, Bash and unrelated messages pass
assert m.check('Bash', B, 's1', STALE) is None
r = m.check(POST, {'text': 'NFLX is at 23 shares'}, 's1', STALE); assert r and 'BOOK-STALE' in r and 'NFLX' in r
r = m.check('mcp__hearthbot__request_decision', {'question': 'Trim the vol cap?'}, 's1', STALE); assert r and 'BOOK-STALE' in r
assert m.check(POST, {'text': 'The PR is merged.'}, 's1', STALE) is None
# other tools and sessions without the project folder are not checked
assert m.check('Read', {'file_path': '/x'}, 's1', STALE) is None
os.remove(os.path.join(V, 'book_sync.py')); assert m.check(POST, {'text': 'Sell T'}, 's9', STALE) is None
print('book_check tests passed')
