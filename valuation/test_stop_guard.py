"""Tests for stop_guard.py (RULES 41).  python3 valuation/test_stop_guard.py"""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stop_guard, safe_commit

STOPS = ['stop', 'stop working', 'ok stop', 'hold on ... none of these are true peers besides avgo', 'pause', 'wait',
         "don't commit that", 'this is wrong, stop']
NOT = ["if i say stop i mean stop don't commit anything ever again if i tell you to stop", 'yes', 'the stop is too tight',
       'stop making these requests get flagged', 'wait, what does the k-rule do?', "don't stop"]


def wake(body, i):
    return (f'<wake reason="mention"><project id="chan_x"><thread ts="cmsg_A"><message trigger="true" from="human" '
            f'trust="principal" author="Kilian" id="{i}">{body}</message></thread></project></wake>')


def session(bodies):
    """A fake HOME holding a transcript for session id 'sess-1'; returns the env to run under."""
    home = tempfile.mkdtemp()
    d = os.path.join(home, '.claude', 'projects', '-home-user'); os.makedirs(d)
    with open(os.path.join(d, 'sess-1.jsonl'), 'w') as f:
        for n, b in enumerate(bodies):
            f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': wake(b, f'cmsg_{n}')}}) + '\n')
    return dict(os.environ, HOME=home, CLAUDE_CODE_SESSION_ID='sess-1')


def plugin_cases():
    """The plugin's own STOPS/NOT lists, when a settings-repo checkout is here (keeps the two copies in step)."""
    p = '/home/user/portfolio-management-settings/plugins/thread-guard/hooks'
    if not os.path.exists(os.path.join(p, 'test_stop_check.py')): return [], []
    sys.path.insert(0, p)
    import test_stop_check as t
    return t.STOPS, t.NOT


def test():
    ps, pn = plugin_cases()
    for s in STOPS + ps: assert stop_guard.is_stop(s), s
    for s in NOT + pn: assert not stop_guard.is_stop(s), s

    old = dict(os.environ)
    try:
        os.environ.clear(); os.environ.update(session(['build the AVGO set', 'stop working']))
        assert stop_guard.held() == 'stop working'
        r = safe_commit.commit(['valuation/stop_guard.py'], 'x')  # refused before anything is staged
        assert not r['ok'] and 'REFUSED (RULES 41' in r['problems'][0], r
        try: stop_guard.refuse('publish'); raise AssertionError('not refused')
        except SystemExit as e: assert 'REFUSED (RULES 41' in str(e)
        os.environ.update(session(['stop', 'ok carry on']))
        assert stop_guard.held() is None
        os.environ.pop('CLAUDE_CODE_SESSION_ID')  # nightly / Actions: no session, nothing refused
        assert stop_guard.held() is None
    finally:
        os.environ.clear(); os.environ.update(old)
    # the scripts refuse on their own, before any work
    env = session(['stop'])
    for cmd in (['publish_pt.py', '--done', 'x'], ['name_update.py', 'queue']):
        r = subprocess.run([sys.executable, os.path.join(HERE, cmd[0]), *cmd[1:]], capture_output=True, text=True, env=env, timeout=120)
        assert r.returncode != 0 and 'REFUSED (RULES 41' in r.stderr, (cmd, r.stderr[-300:])
    print('stop_guard tests passed')


if __name__ == '__main__':
    test()
