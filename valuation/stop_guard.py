"""STOP MEANS STOP for project scripts (RULES 41): once Kilian's newest message in the running thread is a stop, commits and
live publishes refuse.

The thread-guard plugin (hooks/stop_check.py) refuses every tool call in a stopped thread; this is the same check inside the
scripts, so a commit is refused even where the plugin is not installed yet, by a subagent, or from a long script already
running when he wrote "stop". The detection (is_stop, kilian_msgs, latest) is a copy of the plugin's; test_stop_guard.py runs
the plugin's own cases against it when a plugin copy is found, so the two cannot drift silently.

The thread's transcript is ~/.claude/projects/*/$CLAUDE_CODE_SESSION_ID.jsonl. Outside a thread (nightly scheduled task,
GitHub Actions, no session id or no transcript) there is no Kilian message, so nothing is refused. No override.
    python3 valuation/stop_guard.py          prints the stop and exits 1, or exits 0
Callers: safe_commit.commit (so vgit.sh, nightly.data_commit, book_sync.commit), publish_pt.py, name_update.py.
Tests: python3 valuation/test_stop_guard.py
"""
import glob, html, json, os, re, sys

FILL = r'(?:ok(?:ay)?|no+|nope|please|pls|hey|just|claude|guys|whoa|woah|stop)'
VERB = (r'(?:stop|halt|pause|freeze|abort|cancel|quit|hold\s+(?:on|up|off|it)|'
        r'(?:don\'?t|do\s+not|dont)\s+(?:commit|push|publish|continue|do\s+(?:it|that|anything)))')
TAIL = r'(?:\s+(?:working|work|now|it|that|this|everything|all|all\s+work|right\s+now|here|there|immediately|please|for\s+now))*'
HEAD_RX = re.compile(rf'^\W*(?:{FILL}[\s,!.]+)*{VERB}{TAIL}\s*(?:$|[.!,;:?…\-—]|\.\.\.)', re.I)
END_RX = re.compile(rf'(?:^|[\s.,;:!\-—])(?:please\s+|just\s+|so\s+)?(?:stop|halt){TAIL}\s*[.!]*\s*$', re.I)
WAIT_RX = re.compile(rf'^\W*(?:{FILL}[\s,!.]+)*wait(?:\s+(?:a\s+(?:sec|second|minute|moment)|up))?\s*(?:[.!]+|\.\.\.|\u2026)?\s*$', re.I)
NEG_END = re.compile(r'\b(?:don\'?t|dont|not|never|to|n\'t|you|i|we|can|will|should|would)\s+(?:please\s+|just\s+)?(?:stop|halt)'
                     rf'{TAIL}\s*[.!]*\s*$', re.I)

MSG = re.compile(r'<message\b([^>]*)>(.*?)</message>', re.S)
CITED = re.compile(r'<cited\b([^>]*)>(.*?)</cited>', re.S)
RELAY = re.compile(r'<relay\b([^>]*)>(.*?)(?:</relay>|$)', re.S)


def is_stop(body):
    """True when a message Kilian wrote is a stop."""
    t = re.sub(r'\s+', ' ', html.unescape(body or '')).strip()
    if not t: return False
    if HEAD_RX.search(t) or WAIT_RX.search(t): return True
    return bool(END_RX.search(t)) and not NEG_END.search(t)


def kilian_msgs(text):
    """[(id, body)] of messages Kilian wrote in a wake or relay text, in order."""
    out = []
    for m in MSG.finditer(text):
        a = m.group(1)
        if 'from="human"' in a and 'trust="principal"' in a and 'trigger="true"' in a:
            i = re.search(r'\bid="([^"]+)"', a)
            out.append((m.start(), i.group(1) if i else m.group(0), m.group(2)))
    spans = [(r.start(), r.end(), 'from="coordinator"' in r.group(1)) for r in RELAY.finditer(text)]
    for m in CITED.finditer(text):
        if 'author="user"' not in m.group(1): continue
        inside = [c for a, b, c in spans if a <= m.start() < b]
        if inside and not inside[-1]: continue  # cited inside a relay from another thread: that thread answered it
        i = re.search(r'\bid="([^"]+)"', m.group(1))
        out.append((m.start(), i.group(1) if i else m.group(0), m.group(2)))
    return [(i, b) for _, i, b in sorted(out)]


def _text(c):
    if isinstance(c, str): return c
    return '\n'.join(str(x.get('text') or '') for x in c or [] if isinstance(x, dict) and x.get('type') == 'text')


def parent_transcript(path):
    """A subagent's transcript (<session>/subagents/agent-X.jsonl) -> the thread's own (<session>.jsonl)."""
    p = str(path or '')
    if '/subagents/' in p:
        q = p.split('/subagents/')[0] + '.jsonl'
        if os.path.exists(q): return q
    return p


def latest(path):
    """(id, body) of Kilian's newest message in the transcript, or None."""
    seen, last = set(), None
    with open(path, encoding='utf-8') as f:
        for line in f:
            try: e = json.loads(line)
            except ValueError: continue
            if e.get('isSidechain'): continue
            if e.get('type') == 'user': t = _text((e.get('message') or {}).get('content'))
            elif e.get('type') == 'queue-operation' and e.get('operation') == 'enqueue': t = str(e.get('content') or '')
            else: continue
            if '<message' not in t and '<cited' not in t: continue
            for i, b in kilian_msgs(t):
                if i in seen: continue
                seen.add(i); last = (i, b)
    return last



def transcript():
    """This session's own transcript, or None."""
    sid = os.environ.get('CLAUDE_CODE_SESSION_ID') or ''
    if not sid or not re.match(r'^[\w-]+$', sid): return None
    home = os.environ.get('HOME') or os.path.expanduser('~')
    hits = glob.glob(os.path.join(home, '.claude', 'projects', '*', sid + '.jsonl'))
    return max(hits, key=os.path.getmtime) if hits else None


def held(path=None):
    """Kilian's stop message (text) when his newest message in the thread is a stop, else None."""
    path = path or transcript()
    if not path: return None
    try: last = latest(path)
    except OSError: return None
    if not last or not is_stop(last[1]): return None
    return re.sub(r'\s+', ' ', html.unescape(last[1])).strip()[:120]


def message(what, said):
    return (f'REFUSED (RULES 41, stop means stop): Kilian\'s newest message in this thread is a stop ("{said}"). No {what} until '
            'he writes again with something that is not a stop. No override.')


def refuse(what, path=None):
    """Exit with the refusal when the thread is stopped."""
    said = held(path)
    if said: sys.exit(message(what, said))


if __name__ == '__main__':
    s = held()
    print(message('state-changing step', s) if s else 'not stopped')
    sys.exit(1 if s else 0)
