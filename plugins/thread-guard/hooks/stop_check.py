#!/usr/bin/env python3
"""PreToolUse hook (all tools): STOP MEANS STOP, RULES 41.

Once Kilian's newest message in the thread is a stop ("stop", "stop working", "hold on ...", "pause", "wait" alone, "don't
commit", "ok stop", "this is wrong, stop"), every tool that can change something is refused: Bash (commits, scripts,
writes), Edit/Write/MultiEdit/NotebookEdit, Agent/Task/Workflow, publishes, Docs, Drive, memory writes, schedules. Only
thread replies (mcp__hearthbot__*), plain reads (Read, Grep, Glob, ToolSearch, memory_read/list/search) and stopping
background work (TaskStop, TaskList, TaskGet) still run. It lifts when Kilian writes again with a message that is not a stop.
No override: only his next message lifts it.

Whose messages count: the same as thread_guard.py (his own wake messages, and his messages a coordinator relay cites), plus
messages still waiting in the queue (queue-operation enqueue lines), so a stop typed mid-turn bites at the next tool call,
not at the end of the turn. A subagent's calls are judged on the parent thread's transcript (a stop halts its agents too).
Only the first sentence or the end of a message is read as a stop: "stop making these requests get flagged" and "if i say
stop i mean stop" are instructions, not stops.
Fails open on a read error (a broken check must not freeze every thread), never on a found stop.
Tests: python3 plugins/thread-guard/hooks/test_stop_check.py
"""
import html, json, os, re, sys

ALLOWED = {'Read', 'Grep', 'Glob', 'ToolSearch', 'TaskStop', 'TaskList', 'TaskGet', 'TaskOutput', 'KillShell',
           'mcp__memory__memory_read', 'mcp__memory__memory_list', 'mcp__memory__memory_search'}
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


def check(tool, inp, path):
    if not tool or tool.startswith('mcp__hearthbot__') or tool in ALLOWED: return None
    try: last = latest(parent_transcript(path))
    except OSError: return None
    if not last or not is_stop(last[1]): return None
    said = re.sub(r'\s+', ' ', html.unescape(last[1])).strip()[:120]
    return (f'STOP (RULES 41; Kilian 2026-12-07: "if i say stop i mean stop don\'t commit anything ever again if i tell you to '
            f'stop"). His newest message is a stop: "{said}". No {tool} call: no commit, file change, script, publish or agent '
            'until he writes again with something that is not a stop. Reply in one line that you stopped and what had already '
            'changed before it, then end the turn. Stopping background work (TaskStop) is allowed. No override.')


def main():
    try:
        d = json.load(sys.stdin)
        r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path') or '')
    except Exception as e:  # fail open
        sys.stderr.write(f'stop_check error: {e}\n'); return
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
