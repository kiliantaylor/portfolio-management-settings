#!/usr/bin/env python3
"""PreToolUse hook: no Claude session resolves an artifact comment thread (Kilian 2026-12-07: "don't resolve my
comments before i can read them").

Refused: resolve_comment from any artifacts server, and the ArtifactComments / Artifact tools called with a resolve
action. Kilian resolves his own threads after he has read the reply; there is no exception, since one click on the
page does it. Tests: python3 plugins/thread-guard/hooks/test_comment_resolve_check.py
"""
import json, re, sys

MSG = ('Never resolve a comment thread (Kilian 12-07: "don\'t resolve my comments before i can read them"). '
       'Reply in the thread and leave it open; he resolves it himself after reading.')


def check(tool, ti):
    tool = str(tool or '')
    if re.search(r'resolve_comment$', tool): return MSG
    if tool in ('ArtifactComments', 'Artifact') and isinstance(ti, dict):
        if re.search(r'resolve', str(ti.get('action') or ''), re.I): return MSG
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name'), d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                   'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
