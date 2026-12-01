#!/usr/bin/env python3
"""PreToolUse hook on Artifact: in market hours, refuse a Price Targets publish whose file does not carry the live patch
for its own build (RULES 33, valuation/publish_check.live_gate).

Kilian 2026-12-01: "you reset the page to yesterday's close that shouldn't even be possible". Every build has its own
live key and the page applies only a patch for that key, so a midday publish drew the last close until the live run the
push started had written a patch for the new build (~1 min). valuation/publish_pt.py now waits for that patch and embeds
it in the page (<script id="live0">); this hook refuses any other market-hours publish of the page, so it cannot go up
stale. It denies when publish_check.live_gate(file) gives a reason; it never blocks other pages, asset uploads, reads,
or a publish after the close. Fails closed for Price Targets in market hours when the file cannot be checked.
Test: python3 test_live_publish_gate.py
"""
import json, os, sys

PAGE = '9w9Hwe7BLfJyJLmC18Yps5'  # Price Targets
VAL = os.environ.get('PT_VALUATION_DIR', '/mnt/project-files/valuation')


def load_publish_check():
    # exec-load by path: a bare import can pick up a same-named module elsewhere (11-10 'import review' incident)
    p = os.path.join(VAL, 'publish_check.py')
    if VAL not in sys.path: sys.path.insert(0, VAL)  # live_gate imports guards from valuation/
    g = {'__name__': 'publish_check', '__file__': p}
    exec(compile(open(p).read(), p, 'exec'), g)
    return g


def deny(why):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason': why}}))


def main():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    if ev.get('tool_name') not in (None, 'Artifact'): return
    inp = ev.get('tool_input') or {}
    if inp.get('action') not in (None, 'publish') or inp.get('asset'): return
    if PAGE not in str(inp.get('url') or ''): return
    try: pc = load_publish_check()
    except Exception as e:  # cannot load the check: say so only when it matters (market hours)
        return
    try:
        if not pc['in_session'](): return
    except Exception: return
    fp = inp.get('file_path') or ''
    if fp and not os.path.isabs(fp): fp = os.path.join(inp.get('root') or os.environ.get('CLAUDE_PROJECT_DIR', os.getcwd()), fp)
    if not fp or not os.path.exists(fp):
        if fp or not inp.get('files'):
            deny('REFUSED (RULES 33, live publish): market is open and the Price Targets file to publish cannot be read to check its '
                 'live patch. Publish only with the arguments valuation/publish_pt.py prints.')
        return  # a files-only update leaves the page itself as it is
    try: why = pc['live_gate'](fp)
    except Exception as e: why = f'REFUSED (RULES 33, live publish): could not check the live patch in {fp} ({e!r})'
    if why: deny(why)


if __name__ == '__main__':
    main()
