#!/usr/bin/env python3
"""Replays the 2026-12-01 05:45-05:58Z silence in thread 'Stop the vol target forcing sells into strength'."""
import json, os, sys, tempfile, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import thread_guard as g

def T(s): return dt.datetime.fromisoformat('2026-12-01T' + s + '+00:00')
def wake(t, i, who='human', trust='principal'):
    return {'type': 'user', 'timestamp': f'2026-12-01T{t}Z', 'message': {'role': 'user', 'content':
            f'<wake reason="mention"><message trigger="true" from="{who}" trust="{trust}" id="{i}">x</message></wake>'}}
def call(t, name, inp=None):
    return {'type': 'assistant', 'timestamp': f'2026-12-01T{t}Z', 'message': {'content': [{'type': 'tool_use', 'name': name, 'input': inp or {}}]}}
def tr(entries):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
    f.write('\n'.join(json.dumps(e) for e in entries)); f.close(); return f.name
P = 'mcp__hearthbot__post_message'
base = [wake('05:00:00', 'a'), wake('05:46:23', 'm1'), call('05:48:32', P, {'text': 'Yes...'})]
LONG = {'command': 'git commit && python3 publish_pt.py', 'timeout': 600000}
fails = 0
def expect(name, got, want):
    global fails
    ok = (got is not None) == want
    fails += not ok
    print(('ok  ' if ok else 'FAIL'), name, '->', (got or 'allowed')[:90])

p = tr(base)
expect('05:49:15 10-min foreground Bash after 43 s of quiet is refused', g.check('Bash', LONG, p, T('05:49:15')), True)
expect('same call in background is allowed', g.check('Bash', dict(LONG, run_in_background=True), p, T('05:49:15')), False)
expect('short Bash right after a line is allowed', g.check('Bash', {'command': 'ls'}, p, T('05:49:15')), False)
p = tr(base + [wake('05:49:20', 'm2'), call('05:49:22', 'mcp__hearthbot__react')])
expect('05:49:20 msg, only a reaction, 70 s later: refused', g.check('Read', {}, p, T('05:50:30')), True)
expect('thread tools never blocked', g.check(P, {}, p, T('05:50:30')), False)
p = tr(base + [wake('05:49:20', 'm2'), call('05:49:40', P)])
expect('replied, 3.5 min of quiet later: KEEP TALKING', g.check('Read', {}, p, T('05:53:10')), True)
expect('replied, 1 min later: allowed', g.check('Read', {}, p, T('05:50:40')), False)
p = tr(base + [wake('05:53:30', 'm3', trust='peer')])
expect('edit wake (peer) does not count as a new message', g.check('Read', {}, p, T('05:50:00')), False)
p = tr([wake('05:00:00', 'a'), call('05:00:30', P)])
expect('Kilian away > 30 min: no heartbeat', g.check('Bash', LONG, p, T('05:45:00')), False)
p = tr([{'type': 'user', 'timestamp': '2026-12-01T05:00:00Z', 'message': {'content': 'nightly run'}}])
expect('no thread (scheduled run): never blocked', g.check('Bash', LONG, p, T('05:45:00')), False)
expect('Agent foreground refused while quiet budget is short',
       g.check('Agent', {'run_in_background': False}, tr(base), T('05:49:00')), True)
relay = {'type': 'user', 'timestamp': '2026-12-01T05:57:54Z', 'message': {'role': 'user', 'content':
         '<wake reason="spawn"></wake><relay from="coordinator"><cited id="cmsg_K" author="user" name="Kilian" at="2026-12-01T05:57:45Z">too long</cited><note>fix it</note></relay>'}}
p = tr([relay])
expect('Kilian message forwarded by the coordinator, 90 s unanswered: refused', g.check('Read', {}, p, T('05:59:24')), True)
p = tr([relay, call('05:58:10', P), dict(relay, timestamp='2026-12-01T06:05:00Z')])
expect('same cited id forwarded again does not reset the reply clock', g.check('Read', {}, p, T('06:01:00')), False)
print('FAILED', fails) if fails else print('all passed')
sys.exit(1 if fails else 0)
