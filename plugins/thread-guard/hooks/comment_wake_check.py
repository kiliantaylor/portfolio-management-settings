#!/usr/bin/env python3
"""PostToolUse hook on ReadNotifications: a finished thread woken by an artifact comment drops its watch and stays out.

Every session that ever published a page keeps a comment watch on it, so one comment Kilian sends to Claude wakes many old
threads. On 2026-12-07 one of them ("Audit unapproved method choices", resolved 11-30) replied to his Price Targets comment
and resolved the thread 3 s later, before he read it; two others replied as well. Rule (Kilian 2026-11-09, 2026-12-07):
only the owner thread (artifact_watch.OWNER, Daily routines) handles comment wakes. Any other session that reads a comment
notification is told to unwatch that artifact, reply nowhere, and end its turn. A comment Kilian sends straight to a thread
arrives as his own message, not as a notification, so that thread still answers it.
Tests: python3 plugins/thread-guard/hooks/test_comment_wake_check.py
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from artifact_watch import OWNER

SLUG = re.compile(r'"slug"\s*:\s*"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"\s*,\s*"event"\s*:\s*"comment"')


def check(response, me):
    me = re.sub(r'^(cse_|session_)', '', me or '')
    if me == OWNER: return None
    blob = json.dumps(response) if not isinstance(response, str) else response
    blob = blob.replace('\\"', '"').replace('&#34;', '"').replace('&quot;', '"')
    slugs = sorted(set(SLUG.findall(blob)))
    if not slugs: return None
    calls = '; '.join(f'mcp__claude-artifacts__unwatch slug "{s}" (or ArtifactComments action "watch", on false, '
                      f'url "https://claude.ai/code/artifact/{s}")' for s in slugs)
    return ('ARTIFACT COMMENT WAKE, NOT YOURS (Kilian 2026-11-09 and 2026-12-07 "don\'t resolve my comments before i can '
            'read them"): only the Daily routines thread handles comment notifications. Do not read, reply to or resolve '
            'the comment, and post nothing in this thread. Drop the watch now: ' + calls + '. Then end the turn with '
            'mcp__hearthbot__no_reply_needed.')


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_response'), os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', ''))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': r}}))


if __name__ == '__main__':
    main()
