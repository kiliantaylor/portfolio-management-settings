#!/usr/bin/env python3
"""PreToolUse hook (account plugin): never leave Kilian waiting in silence (Kilian 2026-12-01: "this is still taking too long
and you're not telling me what you're doing", "you were supposed to enforce it in code", "find a workaround").

Repo hooks in .claude/settings.json do not run in project threads, so this ships as an account plugin, which does load.
It only acts in thread sessions (a <wake> in the transcript) and never blocks the thread tools (mcp__hearthbot__*).

1. REPLY FIRST. Once Kilian's newest message is REPLY_S (60 s) old with no reply (post_message, request_decision,
   post_widget) since it, every other tool is refused until one goes out. A reaction or checklist update does not count.
2. KEEP TALKING. While Kilian is around (his newest message is under ACTIVE_S, 30 min, old), a chat line must go out at
   least every BEAT_S (3 min). Every other tool is refused once the last line (or his message, if later) is older than that.
3. NO LONG SILENT CALLS. While Kilian is around, a foreground call must end before the silence budget runs out:
   age of the last line + the call's longest run (Bash: its timeout, default 120 s; an Agent with
   run_in_background: false: 10 min) must be under MAX_SILENCE_S (5 min). Run long steps with run_in_background: true, then post status
   while they run.
Fails open on any error (a broken check must not stop all work).
Tests: python3 plugins/thread-guard/hooks/test_thread_guard.py
"""
import json, os, re, sys, datetime as dt

REPLY_S = int(os.environ.get('THREAD_GUARD_REPLY_S', '60'))
BEAT_S = int(os.environ.get('THREAD_GUARD_BEAT_S', '180'))
ACTIVE_S = int(os.environ.get('THREAD_GUARD_ACTIVE_S', '1800'))
MAX_SILENCE_S = int(os.environ.get('THREAD_GUARD_MAX_SILENCE_S', '300'))
REPLY_TOOLS = {'mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget'}
LINE_TOOLS = REPLY_TOOLS | {'mcp__hearthbot__edit_message'}
HUMAN_MSG = re.compile(r'<message\b[^>]*>', re.S)


def ts(e):
    t = e.get('timestamp')
    if not t: return None
    try: return dt.datetime.fromisoformat(str(t).replace('Z', '+00:00'))
    except ValueError: return None


def text_of(c):
    if isinstance(c, str): return c
    out = []
    for x in c or []:
        if isinstance(x, dict) and x.get('type') == 'text': out.append(str(x.get('text') or ''))
    return '\n'.join(out)


CITED = re.compile(r'<cited\b[^>]*\bauthor="user"[^>]*>', re.S)


def human_ids(text):
    """ids of new messages Kilian wrote in a wake: his own (trigger, from human, principal), and his messages the
    coordinator or another thread forwards (<cited author="user">), since he is waiting on those too."""
    out = []
    for m in HUMAN_MSG.finditer(text):
        tag = m.group(0)
        if 'from="human"' in tag and 'trust="principal"' in tag and 'trigger="true"' in tag:
            i = re.search(r'\bid="([^"]+)"', tag)
            out.append(i.group(1) if i else tag)
    for m in CITED.finditer(text):
        i = re.search(r'\bid="([^"]+)"', m.group(0))
        out.append(i.group(1) if i else m.group(0))
    return out


def state(path):
    """(is thread, time of Kilian's newest message, replied since it, time of the last chat line)."""
    wake, seen, last_h, replied, last_line = False, set(), None, True, None
    try: f = open(path, encoding='utf-8')
    except OSError: return wake, last_h, replied, last_line
    with f:
        for l in f:
            try: e = json.loads(l)
            except ValueError: continue
            if e.get('isSidechain'): continue
            m = e.get('message') or {}
            if e.get('type') == 'user':
                t = text_of(m.get('content'))
                if '<wake' in t: wake = True
                for i in human_ids(t):
                    if i in seen: continue
                    seen.add(i)
                    if ts(e): last_h, replied = ts(e), False
            elif e.get('type') == 'assistant':
                for x in m.get('content') or []:
                    if isinstance(x, dict) and x.get('type') == 'tool_use':
                        if x.get('name') in REPLY_TOOLS and last_h is not None: replied = True
                        if x.get('name') in LINE_TOOLS and ts(e): last_line = ts(e)
    return wake, last_h, replied, last_line


def longest_run(tool, inp):
    if tool == 'Bash':
        if inp.get('run_in_background'): return 0
        try: return min(float(inp.get('timeout') or 120000), 600000) / 1000
        except (TypeError, ValueError): return 120
    if tool in ('Agent', 'Task') and inp.get('run_in_background') is False: return 600  # agents default to background
    return 0


def check(tool, inp, path, now=None):
    if not tool or tool.startswith('mcp__hearthbot__'): return None
    wake, last_h, replied, last_line = state(path)
    if not wake or last_h is None: return None
    now = now or dt.datetime.now(dt.timezone.utc)
    h_age = (now - last_h).total_seconds()
    if not replied and h_age > REPLY_S:
        return (f'REPLY FIRST (Kilian 2026-12-01: "you\'re not telling me what you\'re doing"). His newest message is '
                f'{int(h_age)} s old and has no reply. Post one now with mcp__hearthbot__post_message: what you already know, '
                'and what you are doing next. Every other tool is refused until then.')
    if h_age > ACTIVE_S: return None
    since = max(x for x in (last_line, last_h) if x is not None)
    quiet = (now - since).total_seconds()
    if quiet > BEAT_S:
        return (f'KEEP TALKING (Kilian 2026-12-01: "this is still taking too long and you\'re not telling me what you\'re '
                f'doing"). Kilian wrote {int(h_age // 60)} min ago and your last chat line was {int(quiet)} s ago. Post a '
                'one-line status with mcp__hearthbot__post_message (what is running, what it found so far, what is next), '
                'then continue.')
    run = longest_run(tool, inp)
    if run and quiet + run > MAX_SILENCE_S:
        return (f'LONG SILENT CALL (Kilian 2026-12-01). This {tool} call may run {int(run)} s in the foreground, and your '
                f'last chat line was {int(quiet)} s ago, so Kilian could wait over {MAX_SILENCE_S // 60} min with no word. '
                'Run it with run_in_background: true and post status while it runs, or post a status line now and use '
                'a shorter timeout.')
    return None


def main():
    try:
        d = json.load(sys.stdin)
        r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path') or '')
    except Exception as e:  # fail open
        sys.stderr.write(f'thread_guard error: {e}\n'); return
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
