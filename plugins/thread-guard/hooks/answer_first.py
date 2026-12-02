#!/usr/bin/env python3
"""PreToolUse hook: answer first (Kilian 2026-11-30, thread 'Explain low add-next levels': "how will you enforce this because
I know I've already asked you to fix this and it hasn't worked").

1. ANSWER WITHIN 5 MINUTES. When Kilian's latest message in the thread is more than REPLY_SECONDS old and no reply
   (post_message, request_decision or post_widget) has gone out since it, every tool call other than the thread tools
   (mcp__hearthbot__*) is refused until one does. The reply says what is already known (the main finding or driver so far),
   then the work goes on. A reaction or a checklist update does not count.
2. NO WHOLE-MOUNT SEARCHES. A recursive search (grep -r, rg, find, du, ls -R, Grep/Glob) rooted at the project files
   folder itself (/mnt/project-files or /mnt/attach/project-files) is refused: the network mount times out. Search the
   folder that holds the code (valuation/, routines/, live/, ...).
Part 1 skips a subagent's own tool calls (hook input carries agent_id): a subagent cannot post in the thread, so it could
never clear the refusal (2026-12-02, CRDO citation-gate checkers). Part 2 applies to subagents too.
Prints nothing for any other call.
"""
import json, os, re, sys, datetime as dt

REPLY_SECONDS = int(os.environ.get('ANSWER_FIRST_SECONDS', '300'))
REPLY_TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget')
HUMAN = re.compile(r'from="human"[^>]*trust="principal"|trust="principal"[^>]*from="human"')
ROOT = r'/mnt/(?:attach/)?project-files/?'
ROOT_ARG = re.compile(r'(?<![\w/.-])' + ROOT + r'(?=$|[\s"\';|&)])')
SEARCH = re.compile(r'\b(grep\s+(-\w*[rR]\w*|--recursive)|rg\b|find\b|du\b|ls\s+-\w*R|tree\b)')
CD_ROOT = re.compile(r'\bcd\s+["\']?' + ROOT + r'["\']?\s*(&&|;|$)')
DOT_SEARCH = re.compile(r'\b(grep\s+(-\w*[rR]\w*|--recursive)[^|;&]*\s\.(\s|$)|rg\b[^|;&]*\s\.(\s|$)|find\s+\.(\s|$)|du\b[^|;&]*\s\.(\s|$)|ls\s+-\w*R)')


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason': reason}}))


def ts(e):
    t = e.get('timestamp')
    if not t: return None
    try: return dt.datetime.fromisoformat(str(t).replace('Z', '+00:00'))
    except ValueError: return None


def text_of(content):
    if isinstance(content, str): return content
    out = []
    for c in content or []:
        if isinstance(c, dict):
            if c.get('type') == 'text': out.append(str(c.get('text') or ''))
            elif c.get('type') == 'tool_result':
                out.append(text_of(c.get('content')) if not isinstance(c.get('content'), str) else c['content'])
    return '\n'.join(out)


def reply_owed(path, now=None):
    """Seconds since Kilian's latest message when no reply has gone out since it, else None."""
    try: lines = open(path).read().splitlines()
    except OSError: return None
    last_h, replied = None, False
    for l in lines:
        try: e = json.loads(l)
        except ValueError: continue
        m = e.get('message') or {}
        if e.get('type') == 'user' and not e.get('isSidechain'):
            content = m.get('content')
            # a human wake arrives as user text, not as a tool result
            if isinstance(content, list) and any(isinstance(c, dict) and c.get('type') == 'tool_result' for c in content): continue
            if HUMAN.search(text_of(content)) and ts(e): last_h, replied = ts(e), False
        elif e.get('type') == 'assistant' and last_h is not None:
            for c in m.get('content') or []:
                if isinstance(c, dict) and c.get('type') == 'tool_use' and c.get('name') in REPLY_TOOLS: replied = True
    if last_h is None or replied: return None
    age = ((now or dt.datetime.now(dt.timezone.utc)) - last_h).total_seconds()
    return age if age > REPLY_SECONDS else None


def mount_search(tool, inp):
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        for part in re.split(r'\|\||&&|;|\|', cmd):
            if SEARCH.search(part) and ROOT_ARG.search(part): return cmd
        if CD_ROOT.search(cmd) and DOT_SEARCH.search(cmd): return cmd
        return None
    if tool in ('Grep', 'Glob'):
        p = str(inp.get('path') or '')
        if re.fullmatch(ROOT, p): return p
        if tool == 'Glob' and re.match(ROOT + r'\*\*', str(inp.get('pattern') or '')): return inp['pattern']
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    tool, inp = d.get('tool_name') or '', d.get('tool_input') or {}
    if tool.startswith('mcp__hearthbot__'): return
    sub = bool(d.get('agent_id')) or '/subagents/' in str(d.get('transcript_path') or '')
    age = None if sub else reply_owed(d.get('transcript_path') or '')
    if age is not None:
        return deny(f'REPLY FIRST (Kilian 2026-11-30: answer as soon as the main finding is known). His latest message is '
                    f'{int(age // 60)} min old and no reply has gone out since. Post what you already know now with '
                    'mcp__hearthbot__post_message (the main finding or driver so far, in one or two lines, and what you are '
                    'checking next), then continue. Every other tool is refused until then.')
    hit = mount_search(tool, inp)
    if hit:
        return deny('WHOLE-MOUNT SEARCH REFUSED (Kilian 2026-11-30): a recursive search rooted at the project files folder '
                    'times out on the network mount. Search the folder that holds what you need, e.g. '
                    '/mnt/project-files/valuation (code), valuation/data, routines/, or a single runs/D/SYM folder.')


if __name__ == '__main__':
    main()
