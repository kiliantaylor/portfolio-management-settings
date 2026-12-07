#!/usr/bin/env python3
"""PreToolUse hook: no whole-file reads of big files (Kilian 2026-12-07: "start logging all token usage and identify ways you
can be more efficient going forward ... anything you identify should be automatically passed to future claudes").

Every tool result stays in the context and is re-read (as cached input) on every later call of the session, so a 70 KB
METHOD.md read whole costs ~18k tokens on each of the next hundred calls. Refused: a Read with no offset/limit, or a Bash
`cat`/`less`/`more` of one file with no pipe after it, when the file is over BIG_BYTES (60 KB). The message names the cheap
route: grep -n for the section, then Read with offset/limit (or sed -n 'A,Bp'). Reading it in parts with offset/limit is
always allowed, so nothing is out of reach.
Tests: python3 plugins/thread-guard/hooks/test_token_check.py
"""
import json, os, re, shlex, sys

BIG_BYTES = int(os.environ.get('TOKEN_CHECK_BIG_BYTES', '60000'))
CAT = re.compile(r'^\s*(?:cd\s+\S+\s*&&\s*)?(?:cat|less|more)\s+([^|;&<>]+?)\s*$')


def size(path, cwd):
    p = path if os.path.isabs(path) else os.path.join(cwd or '.', path)
    try: return os.path.getsize(p) if os.path.isfile(p) else None
    except OSError: return None


def msg(path, n):
    return (f'TOKENS (Kilian 2026-12-07): {os.path.basename(path)} is {n // 1000} KB (~{n // 4000}k tokens), and a whole-file read '
            'stays in the context and is re-read on every later call. Find the part you need with grep -n PATTERN FILE, then '
            "Read it with offset/limit (or sed -n 'A,Bp' FILE).")


def check(tool, inp, cwd=''):
    if tool == 'Read':
        if inp.get('limit') or inp.get('offset') or inp.get('pages'): return None
        p = str(inp.get('file_path') or '')
        if p.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp', '.pdf', '.ipynb')): return None
        n = size(p, cwd)
        return msg(p, n) if n and n > BIG_BYTES else None
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if '\n' in cmd.strip(): return None
        m = CAT.match(cmd)
        if not m: return None
        try: args = [a for a in shlex.split(m.group(1)) if not a.startswith('-')]
        except ValueError: return None
        if len(args) != 1: return None
        mcd = re.match(r'^\s*cd\s+(\S+)\s*&&', cmd)
        n = size(args[0], mcd.group(1) if mcd else cwd)
        return msg(args[0], n) if n and n > BIG_BYTES else None
    return None


def main():
    try:
        d = json.load(sys.stdin)
        r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd') or '')
    except Exception as e:
        sys.stderr.write(f'token_check error: {e}\n'); return
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
