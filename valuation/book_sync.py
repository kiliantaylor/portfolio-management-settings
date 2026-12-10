"""The book is never behind the fills (RULES 32; Kilian 2026-11-30, after a sizing thread worked on a book missing five
fills: "you have the outdated book after I explicitly said to never let that happen", "don't let this happen again").

Fills entered on the Price Targets page land as fills/<id>.json on main of kiliantaylor/portfolio-management-settings
within a minute (the Sheet's checkFills trigger starts live.yml, which commits them). Until 2026-11-30 they reached
data/trades.json only at the nightly fold, so every session in between read a stale book. Now:

    trades()            every reader of the book calls this (book.load() does): it folds any fill on main that
                        trades.json lacks (same fill_intake.py checks and row format as the live job and the nightly),
                        mirrors a fill removed on the page after it was folded here, and returns trades.json's trades.
                        It raises StaleBookError ("BOOK-STALE: ...") when it cannot confirm the book is current: GitHub
                        unreachable, or a fill on the page that fill_intake rejects. No override.
    python3 book_sync.py          fold now, print {"logged", "removed", "pending", "trades_sha256"}; exit 1 on BOOK-STALE
    python3 book_sync.py --check  same, as the hook runs it

A check younger than TTL seconds on an unchanged trades.json is reused (data/book_sync.json), so a burst of scripts makes
one GitHub call. Skipped only where the book is current by construction: the live job's slice (slice.json beside
valuation/) and the page's Pyodide run, which fold the same fills themselves.
Tests: python3 test_book_sync.py"""
import base64, datetime as dt, hashlib, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
TRADES = os.path.join(HERE, 'data', 'trades.json')
STAMP = os.path.join(HERE, 'data', 'book_sync.json')
REPO = 'kiliantaylor/portfolio-management-settings'
TTL = 60
TAG = 'book_sync'  # rows folded here carry folded_by = TAG; the nightly fold later finds them already in trades.json


class StaleBookError(RuntimeError):
    pass


def _sha():
    return hashlib.sha256(open(TRADES, 'rb').read()).hexdigest()


def exempt():
    return sys.platform == 'emscripten' or os.path.exists(os.path.join(os.path.dirname(HERE), 'slice.json'))


def _gh(path):
    r = subprocess.run(['gh', 'api', '-H', 'Accept: application/vnd.github+json', path], capture_output=True, text=True, timeout=30)
    if r.returncode: raise StaleBookError(f'BOOK-STALE: cannot read the page fills on GitHub ({path}): {r.stderr.strip()[-300:]}')
    return json.loads(r.stdout)


def fetch_fills():
    """{fill_id: doc} for every fill waiting on main's fills/ (the page's fills not yet folded by the nightly)."""
    try:
        listing = _gh(f'repos/{REPO}/contents/fills?ref=main')
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        raise StaleBookError(f'BOOK-STALE: cannot read the page fills on GitHub: {e}')
    out = {}
    for f in listing:
        if not f['name'].endswith('.json'): continue
        blob = _gh(f"repos/{REPO}/git/blobs/{f['sha']}")
        out[f['name'][:-5]] = json.loads(base64.b64decode(blob['content']))
    return out


def removed_on_page(fid):
    """True when the newest commit touching fills/<fid>.json is the live job's (a row removed on the page), not the
    nightly's 'Fold fills into trades.json' (a folded file cleared after the fold)."""
    c = _gh(f'repos/{REPO}/commits?path=fills/{fid}.json&sha=main&per_page=1')
    return bool(c) and not c[0]['commit']['message'].startswith('Fold fills into trades.json')


def fold(fills):
    """Fold fills into trades.json with fill_intake.py (checks and row format shared with the live job and nightly).
    Returns (logged ids, removed ids)."""
    book = json.load(open(TRADES)); have = {t.get('fill_id') for t in book['trades']}
    new = {k: v for k, v in fills.items() if k not in have}
    logged = []
    if new:
        with tempfile.TemporaryDirectory() as tmp:
            docs = []
            for fid, doc in sorted(new.items()):
                q = os.path.join(tmp, f'{fid}.json'); json.dump({'id': fid, 'data': {**doc, 'status': 'new'}}, open(q, 'w')); docs.append(q)
            r = subprocess.run([sys.executable, os.path.join(HERE, 'fill_intake.py'), *docs], capture_output=True, text=True)
            if r.returncode: raise StaleBookError(f'BOOK-STALE: fill_intake.py failed: {r.stderr[-500:]}')
            res = json.loads(r.stdout)
        if res['rejected']:
            raise StaleBookError('BOOK-STALE: fills on the page that fill_intake rejects (fix them on the page): '
                                 + ', '.join(f"{x['id']} {x['why']}" for x in res['rejected']))
        logged = res['logged']
    # tag what was folded here, and mirror a page removal of a fill folded here earlier
    book = json.load(open(TRADES)); removed = []
    for t in book['trades']:
        if t.get('fill_id') in logged: t['folded_by'] = TAG
    keep, settled = [], False
    for t in book['trades']:
        if t.get('folded_by') == TAG and t.get('fill_id') not in fills:
            if removed_on_page(t['fill_id']): removed.append(t['fill_id']); continue
            t['folded_by'] = TAG + ', kept by the nightly fold'; settled = True  # checked once, never again
        keep.append(t)
    book['trades'] = keep
    if logged or removed or settled:
        tmp = TRADES + '.tmp'; json.dump(book, open(tmp, 'w'), indent=1); os.replace(tmp, TRADES)
        commit(f'book_sync: fold page fills {logged}' + (f', remove {removed} (removed on the page)' if removed else ''))
    return logged, removed


def commit(msg):
    """Commit data/trades.json alone on top of the project's HEAD (the book's history is git; Kilian 2026-11-30 'that data is
    critical'). Built in a private index and set with a compare-and-swap on HEAD, so another thread's staged work and a commit
    landing meanwhile are left alone (it retries). Never fails the sync; the nightly's data_commit commits it too."""
    try:  # 2026-12-03: valuation/safe_commit.py (private index from HEAD, this path only, compare-and-swap on HEAD with retries)
        sys.path.insert(0, HERE); import safe_commit
        r = safe_commit.commit(['valuation/data/trades.json'], msg, root=os.path.dirname(HERE))
        if not r['ok']: print(f"book_sync: trades.json commit refused: {r['problems']}", file=sys.stderr)
    except Exception as e:
        print(f'book_sync: trades.json commit skipped: {e!r}', file=sys.stderr)


def sync(force=False):
    """Make trades.json current with the page's fills. Returns a report dict; raises StaleBookError."""
    try: st = json.load(open(STAMP))
    except (OSError, ValueError): st = {}
    if not force and st.get('trades_sha256') == _sha() and time.time() - st.get('checked_ts', 0) < TTL:
        return {'logged': [], 'removed': [], 'pending': [], 'trades_sha256': st['trades_sha256'], 'cached': True}
    fills = fetch_fills()
    logged, removed = fold(fills)
    have = {t.get('fill_id') for t in json.load(open(TRADES))['trades']}
    pending = sorted(set(fills) - have)
    if pending: raise StaleBookError(f'BOOK-STALE: page fills still missing from trades.json after the fold: {pending}')
    sha = _sha()
    tmp = STAMP + '.tmp'
    json.dump({'checked_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'checked_ts': time.time(),
               'trades_sha256': sha, 'page_fills': sorted(fills), 'logged': logged, 'removed': removed}, open(tmp, 'w'), indent=1)
    os.replace(tmp, STAMP)
    return {'logged': logged, 'removed': removed, 'pending': [], 'trades_sha256': sha, 'cached': False}


_DONE = False


def trades():
    """trades.json's trades, current with every fill on the page. Raises StaleBookError."""
    global _DONE
    if not _DONE and not exempt():
        sync(); _DONE = True
        try:  # 2026-12-01: install the project pre-commit hook on this machine (routines/git_hooks.py; .git/hooks can't hold it)
            sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines')); import git_hooks; git_hooks.ensure()
        except Exception: pass
    T = json.load(open(TRADES))
    return T.get('trades', T) if isinstance(T, dict) else T


def trades_doc():
    """The whole trades.json dict (for readers that keep its other keys), current as trades()."""
    trades()
    return json.load(open(TRADES))


if __name__ == '__main__':
    try:
        print(json.dumps(sync(force='--check' not in sys.argv)))
    except StaleBookError as e:
        print(str(e), file=sys.stderr); sys.exit(1)
