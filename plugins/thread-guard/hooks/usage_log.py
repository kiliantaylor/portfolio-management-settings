#!/usr/bin/env python3
"""Stop / SessionEnd hook: log this session's token use (Kilian 2026-12-07: "start logging all token usage and identify ways you
can be more efficient going forward").

At the end of each turn it re-reads the session transcript (main thread plus every subagent transcript: forecasters,
supervisor, gate checkers) and writes one summary per session to
    /mnt/project-files/usage/sessions/<first day>/<session id>.json
(overwritten each turn, so the file always holds the session's running total; nothing is appended twice).
The summary holds, per model: API calls, input, cache read, cache write (1h / 5m) and output tokens; the largest context seen;
per tool: calls and result characters; hook refusals by check name; the biggest tool results; files read 3+ times;
whole-mount searches. routines/usage_report.py in the project folder turns these into usage/report.md and usage/lessons.md,
and rules_primer.py puts the lessons in front of every new session.

No transcript on disk (cloud threads, 12-08): run.py points transcript_path at session_log.py's own log, and session_log
also calls write() every 2 min from PostToolUse (Stop may not fire there). That log has calls, result sizes and refusals
but no token counts, so the summary carries source "thread-guard-log" and an empty models block.
Writes only where the project folder is mounted (valuation/RULES.md exists); prints nothing; never blocks (fails silent).
Tests: python3 plugins/thread-guard/hooks/test_usage_log.py
"""
import glob, json, os, re, sys

ROOT = os.environ.get('USAGE_ROOT', '/mnt/project-files')
REFUSAL = re.compile(r'^(?:PreToolUse|PostToolUse|Stop)?:?\S*\s*hook (?:error|blocking error)[^:]*:\s*(.*)', re.S)
MOUNT_SEARCH = re.compile(r'\b(?:grep\s+-\w*[rR]|rg\b|find\b|du\b|ls\s+-\w*R)[^|;&]*\s/mnt/(?:attach/)?project-files/?(?:\s|$|["\'])')
OWN_LOG_DIR = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')  # session_log.py, when no transcript
BIG = 20000  # characters: a tool result this size is ~5k tokens carried through every later call of the session


def refusal_key(text):
    """The check's name from a hook refusal: the capitalised lead words ('KEEP TALKING', 'BACKTEST TAX') or the first words."""
    m = REFUSAL.match(text.strip())
    if not m: return None
    body = m.group(1).strip()
    k = re.match(r'([A-Z][A-Z0-9 /_-]{3,40}?)(?=\s*[(:.]|\s+[a-z]|$)', body)
    return (k.group(1).strip() if k else ' '.join(body.split()[:4]))[:48]


def text_of(c):
    if isinstance(c, str): return c
    out = []
    for x in c or []:
        if isinstance(x, dict):
            if x.get('type') == 'text': out.append(str(x.get('text') or ''))
            elif x.get('type') == 'tool_result': out.append(text_of(x.get('content')))
    return '\n'.join(out)


def tool_key(name, inp):
    if name == 'Bash': return ' '.join(str(inp.get('command') or '').split())[:140]
    if name in ('Read', 'Edit', 'Write', 'NotebookEdit'): return str(inp.get('file_path') or '')
    if name in ('Grep', 'Glob'): return f"{inp.get('pattern')} @ {inp.get('path') or '.'}"
    if name == 'WebFetch': return str(inp.get('url') or '')[:140]
    return ''


def scan(path, acc, agent=False):
    try: f = open(path, encoding='utf-8')
    except OSError: return
    seen, uses = acc['_msg_ids'], {}
    with f:
        for line in f:
            try: e = json.loads(line)
            except ValueError: continue
            t = e.get('timestamp')
            if t:
                acc['first'] = min(acc['first'] or t, t); acc['last'] = max(acc['last'] or t, t)
            m = e.get('message') or {}
            if e.get('type') == 'assistant':
                u, mid, model = m.get('usage') or {}, m.get('id'), m.get('model') or '?'
                if u and mid and mid not in seen and model != '<synthetic>':
                    seen.add(mid)
                    s = acc['models'].setdefault(model, {k: 0 for k in ('calls', 'input', 'cache_read', 'cache_write_1h',
                                                                         'cache_write_5m', 'output')})
                    cc = u.get('cache_creation') or {}
                    w1h = cc.get('ephemeral_1h_input_tokens')
                    w5m = cc.get('ephemeral_5m_input_tokens')
                    if w1h is None and w5m is None: w1h, w5m = 0, u.get('cache_creation_input_tokens') or 0
                    s['calls'] += 1; s['input'] += u.get('input_tokens') or 0; s['cache_read'] += u.get('cache_read_input_tokens') or 0
                    s['cache_write_1h'] += w1h or 0; s['cache_write_5m'] += w5m or 0; s['output'] += u.get('output_tokens') or 0
                    ctx = (u.get('input_tokens') or 0) + (u.get('cache_read_input_tokens') or 0) + (u.get('cache_creation_input_tokens') or 0)
                    k = 'max_context_agents' if agent else 'max_context'
                    acc[k] = max(acc[k], ctx)
                    if not agent: acc['main_calls'] += 1
                for x in m.get('content') or []:
                    if isinstance(x, dict) and x.get('type') == 'tool_use':
                        inp = x.get('input') or {}
                        uses[x.get('id')] = (x.get('name') or '?', inp)
                        if x.get('name') in ('Agent', 'Task'): acc['agents_started'] += 1
                        if x.get('name') == 'Bash' and MOUNT_SEARCH.search(str(inp.get('command') or '')): acc['mount_searches'] += 1
                        if x.get('name') == 'Read' and not inp.get('limit'):
                            p = str(inp.get('file_path') or ''); acc['_reads'][p] = acc['_reads'].get(p, 0) + 1
            elif e.get('type') == 'user':
                c = m.get('content')
                if not agent and isinstance(c, str) and not acc['title']:
                    tt = re.search(r'Thread title: "([^"\n]{1,120})"', c)
                    if tt: acc['title'] = tt.group(1)
                    th = re.search(r'<thread ts="(cmsg_\w+)"', c)
                    if th and not acc['thread']: acc['thread'] = th.group(1)
                    if not acc['title'] and not acc['_prompt']: acc['_prompt'] = ' '.join(c.split())[:100]
                for x in (c if isinstance(c, list) else []):
                    if not isinstance(x, dict): continue
                    if x.get('type') == 'text' and not agent and not acc['title']:
                        tt = re.search(r'Thread title: "([^"\n]{1,120})"', str(x.get('text') or ''))
                        if tt: acc['title'] = tt.group(1)
                        th = re.search(r'<thread ts="(cmsg_\w+)"', str(x.get('text') or ''))
                        if th and not acc['thread']: acc['thread'] = th.group(1)
                    if x.get('type') != 'tool_result': continue
                    name, inp = uses.get(x.get('tool_use_id'), ('?', {}))
                    body = text_of(x.get('content'))
                    size = x.get('chars') if isinstance(x.get('chars'), int) else len(body)  # session_log keeps the full size
                    s = acc['tools'].setdefault(name, {'calls': 0, 'chars': 0, 'errors': 0})
                    s['calls'] += 1; s['chars'] += size; s['errors'] += bool(x.get('is_error'))
                    if x.get('is_error'):
                        k = refusal_key(body)
                        if k: acc['refusals'][k] = acc['refusals'].get(k, 0) + 1
                    if size >= BIG:
                        acc['big'].append({'tool': name, 'key': tool_key(name, inp), 'chars': size, 'agent': agent})


def summarize(transcript, session_id):
    acc = {'session': session_id, 'title': None, 'thread': None, '_prompt': None, 'first': None, 'last': None, 'models': {},
           'main_calls': 0, 'max_context': 0, 'max_context_agents': 0, 'agents_started': 0, 'agent_transcripts': 0,
           'tools': {}, 'refusals': {}, 'big': [], 'mount_searches': 0, '_reads': {}, '_msg_ids': set()}
    scan(transcript, acc)
    base = os.path.splitext(transcript)[0]
    subs = sorted(set(glob.glob(os.path.join(base, 'subagents', '*.jsonl')) + glob.glob(os.path.join(base, '*', '*.jsonl'))))
    for p in subs:
        acc['agent_transcripts'] += 1
        scan(p, acc, agent=True)
    acc['big'] = sorted(acc['big'], key=lambda b: -b['chars'])[:12]
    acc['repeat_reads'] = {p: n for p, n in acc['_reads'].items() if n >= 3}
    if not acc['title']: acc['title'] = acc['_prompt']
    acc['remote_session'] = os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID')
    for k in ('_reads', '_msg_ids', '_prompt'): acc.pop(k)
    return acc


def out_path(acc, root=ROOT):
    day = (acc.get('first') or '0000-00-00')[:10]
    return os.path.join(root, 'usage', 'sessions', day, f"{acc['session']}.json")


def write(d):
    """Write the session's summary from hook input d (its transcript_path: the transcript, or thread-guard's own log)."""
    if not os.path.exists(os.path.join(ROOT, 'valuation', 'RULES.md')): return
    tp, sid = d.get('transcript_path') or '', d.get('session_id') or ''
    if not tp or not sid or '/subagents/' in tp: return
    acc = summarize(tp, sid)
    if os.path.dirname(os.path.abspath(tp)) == os.path.abspath(OWN_LOG_DIR):
        # no transcript on disk (cloud threads, 12-08): hooks see calls and results but no token counts
        acc['source'] = 'thread-guard-log'
        acc['token_counts'] = 'not available: no session transcript on disk; calls, result sizes and refusals only'
        acc['main_calls'] = sum(s['calls'] for s in acc['tools'].values())
        if not acc['tools']: return
    elif not acc['models']: return
    p = out_path(acc)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w') as f: json.dump(acc, f, indent=1)
    os.replace(tmp, p)


def main():
    write(json.load(sys.stdin))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'usage_log error: {e}\n')
