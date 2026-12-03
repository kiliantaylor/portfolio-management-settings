#!/usr/bin/env python3
"""PreToolUse hook on Bash: no plain git commit or staging in the shared project folder (/mnt/project-files).

Many threads and the nightly share one .git/index there; a commit written from it takes whatever that index holds, so a
stale or half-staged index drops or reverts other threads' files (2026-12-03: a COHR commit dropped 7 files another thread
had just added; 2026-11-30: a commit re-committed old text). Commits there go through valuation/safe_commit.py (private index
from HEAD, the caller's own paths only, refuses foreign deletes, retries when HEAD moves), also reached as
`sh valuation/vgit.sh commit -m MSG -- PATH ...`.

Refused, no override: `git commit`, `git add`/`stage`, `git commit-tree`/`update-ref`/`read-tree`/`write-tree`, merge, rebase,
cherry-pick, revert, am, stash, and `git reset` without paths, when the command targets the project folder (git -C on it, a
cd into it, or run with the shell already inside it). The settings repo and other clones are not checked.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_git_commit_check.py
"""
import json, os, re, sys

PROJECT = re.compile(r'/mnt/(?:attach/)?project-files\b')
VERB = re.compile(r'\bgit\b((?:\s+(?:-C\s+\S+|-c\s+\S+|--[\w-]+(?:=\S+)?))*)\s+'
                  r'(commit-tree|commit|add|stage|update-ref|read-tree|write-tree|merge|rebase|cherry-pick|revert|am|stash|reset)\b([^|;&\n]*)')


def segments(cmd): return [p for p in re.split(r'\|\||&&|;|\||\n', cmd) if p.strip()]


def check(tool, inp, cwd=''):
    if tool != 'Bash': return None
    cmd = str(inp.get('command') or '')
    here = bool(PROJECT.search(cwd or ''))
    for seg in segments(cmd):
        if re.search(r'\bcd\s+', seg):
            here = bool(PROJECT.search(seg))
            continue
        m = VERB.search(seg)
        if not m: continue
        opts, verb, rest = m.group(1) or '', m.group(2), m.group(3) or ''
        c = re.search(r'-C\s+(\S+)', opts)
        target = PROJECT.search(c.group(1)) if c else here
        if not target: continue
        if verb == 'reset' and ' -- ' in f' {rest} ' and '--hard' not in rest: continue  # path-limited reset only moves index entries
        if verb == 'stash' and re.match(r'\s*(list|show)\b', rest): continue
        return (f'SHARED GIT INDEX: `git {verb}` in the project folder is refused. Other threads share its .git/index, so a plain '
                'commit or staging takes their stale or half-done entries with it (12-03: a commit dropped 7 files another '
                'thread had just added). Commit only your own paths: `python3 /mnt/project-files/valuation/safe_commit.py -m "MSG" '
                'PATH ...` or `sh /mnt/project-files/valuation/vgit.sh commit -m "MSG" -- PATH ...`. No override.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd') or os.getcwd())
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'git_commit_check error: {e}\n')
