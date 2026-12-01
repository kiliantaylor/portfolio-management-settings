#!/usr/bin/env python3
"""PreToolUse hook: no work and no message on an outdated book (RULES 33; Kilian 2026-11-30, after a sizing thread
worked on a book missing five page fills: "you have the outdated book after I explicitly said to never let that happen",
"don't let this happen again what do i need to do to force you to actually do stuff when i say it").

Before every Bash call and every thread message it runs valuation/book_sync.py --check, which folds any fill entered on
the Price Targets page (fills/ on main) into data/trades.json (reused for 60 seconds on an unchanged trades.json).
1. BOOK CHANGED. When trades.json differs from the last book this session saw (a fill folded now, by another session or
   by the nightly), the call is refused once with the new fills listed, so anything computed on the old book is redone.
2. BOOK STALE. When book_sync cannot confirm the book is current (GitHub unreachable, a fill fill_intake rejects), a
   message naming a held name, the book, shares, or a buy / sell / trim / add is refused with the BOOK-STALE reason.
   Bash still runs (the scripts that read the book refuse on their own, and a fix needs the shell).
Sessions without the project folder are not checked.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_book_check.py
"""
import json, os, re, subprocess, sys, tempfile

VAL = os.environ.get('BOOK_CHECK_VAL_DIR', '/mnt/project-files/valuation')
STATE_DIR = os.environ.get('BOOK_CHECK_STATE_DIR', tempfile.gettempdir())
MESSAGES = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision',
            'mcp__hearthbot__post_widget')
BOOK_WORDS = re.compile(r'\b(book|held|holding|holdings|shares?|buy|buys|sell|sells|trim|trims|add|adds|position|positions|fills?)\b', re.I)


def trades():
    try: return json.load(open(os.path.join(VAL, 'data', 'trades.json')))['trades']
    except (OSError, ValueError, KeyError): return None


def held(T):
    pos = {}
    for t in T or []: pos[t['symbol']] = pos.get(t['symbol'], 0) + (t['shares'] if t['side'] == 'buy' else -t['shares'])
    return {s for s, n in pos.items() if n > 0}


def sync():
    """None when the book is current, else the BOOK-STALE reason."""
    try:
        r = subprocess.run([sys.executable, os.path.join(VAL, 'book_sync.py'), '--check'], capture_output=True, text=True, timeout=25)
    except subprocess.TimeoutExpired:
        return 'BOOK-STALE: book_sync.py timed out reading the page fills'
    return None if r.returncode == 0 else (r.stderr.strip().splitlines() or ['BOOK-STALE: book_sync.py failed'])[-1]


def text_of(inp):
    return json.dumps(inp, ensure_ascii=False)


def check(tool, inp, session, sync_fn=sync):
    if tool != 'Bash' and tool not in MESSAGES: return None
    if not os.path.exists(os.path.join(VAL, 'book_sync.py')): return None
    stale = sync_fn()
    T = trades()
    if T is None: return None
    ids = sorted(str(t.get('fill_id') or f"{t['date']} {t['symbol']} {t['side']} {t['shares']}") for t in T)
    state = os.path.join(STATE_DIR, f'book_check_{re.sub(r"[^A-Za-z0-9_-]", "", session or "none")}.json')
    try: seen = json.load(open(state))
    except (OSError, ValueError): seen = None
    json.dump(ids, open(state, 'w'))
    if seen is not None and seen != ids:
        new = [t for t in T if str(t.get('fill_id') or f"{t['date']} {t['symbol']} {t['side']} {t['shares']}") not in set(seen)]
        gone = sorted(set(seen) - set(ids))
        rows = '; '.join(f"{t['date']} {t['side']} {t['shares']} {t['symbol']} @ {t['price']}" for t in new) or 'none'
        return (f'BOOK CHANGED (RULES 33): trades.json changed since this session last read it. New trades: {rows}'
                + (f'; removed fill ids: {gone}' if gone else '') + '. Re-read the book (book.load() / trades.json) and redo '
                'anything sized, counted or written on the old book before you run or say it.')
    if stale and tool in MESSAGES:
        txt = text_of(inp)
        names = [s for s in held(T) if re.search(r'(?<![A-Za-z0-9])' + re.escape(s) + r'(?![A-Za-z0-9])', txt)]
        if names or BOOK_WORDS.search(txt):
            return (f'{stale} (RULES 33). This message names {", ".join(names) or "the book"}, which cannot be confirmed '
                    'current. Fix the fill source first (python3 /mnt/project-files/valuation/book_sync.py) or say only that the '
                    'book cannot be checked right now.')
    return None


if __name__ == '__main__':
    try: ev = json.load(sys.stdin)
    except ValueError: sys.exit(0)
    reason = check(ev.get('tool_name', ''), ev.get('tool_input') or {}, ev.get('session_id'))
    if reason:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': reason}}))
