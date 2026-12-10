"""RULES 23: publish_check.live_check fails when live data is not on the published build (no 'live' claim without it),
publish_check.check blocks a publish while rules_check fails, and guards.session_open marks market hours (the nightly refuses
a past-close re-mark then). Scratch folder; no clone, push or publish. python3 test_publish_check.py"""
import contextlib, datetime as dt, io, json, os, sys, tempfile
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import publish_check as pc, guards

T = tempfile.mkdtemp(); os.makedirs(f'{T}/data')
page = lambda gen: ('<script id="data" type="application/json">'
                    + json.dumps(dict(as_of='2026-12-01', generated=gen, live={'time_utc': 'x'})) + '</script>')
open(f'{T}/report.html', 'w').write(page('g1'))
pc.HERE, pc.PUBLISHED, pc.STATE = T, f'{T}/data/published_page.json', f'{T}/data/state.json'


def q(f, *a):
    o = io.StringIO()
    with contextlib.redirect_stdout(o): r = f(*a)
    return r, json.loads(o.getvalue())


key = pc.stamp_published(); assert key == '2026-12-01|g1|x'
r, out = q(pc.live_check, 'old|base|y'); assert r == 1 and out['live_check'] == 'FAIL', out   # live data on another build
r, out = q(pc.live_check, ''); assert r == 1                                                   # unreadable slice
r, out = q(pc.live_check, key); assert r == 0 and out['live_check'] == 'ok', out               # on the published build
open(f'{T}/report.html', 'w').write(page('g2')); open(f'{T}/other.html', 'w').write(page('g1'))
try: pc.stamp_published(f'{T}/other.html'); assert False
except SystemExit as e: assert 'publish report.html itself' in str(e)                          # stamped page is not report.html
# a rules_check failure blocks the publish
open(f'{T}/rules_check.py', 'w').write('import json, sys\nprint(json.dumps(dict(ok=False, violations=[dict(rule="no-buy-without-memo", '
                                       'symbol="ZZZ", why="no memo")])))\nsys.exit(1)\n')
c = pc.check('2026-12-01'); assert c['publish'] is False and c.get('blocked') and 'no-buy-without-memo' in c['why'][0], c
# market hours
ny = lambda *a: dt.datetime(*a, tzinfo=ZoneInfo('America/New_York'))
assert guards.session_open(ny(2026, 12, 1, 10, 0)) and guards.session_open(ny(2026, 12, 1, 16, 14))
assert not guards.session_open(ny(2026, 12, 1, 16, 15)) and not guards.session_open(ny(2026, 12, 1, 9, 29))
assert not guards.session_open(ny(2026, 12, 5, 11, 0))                                         # Saturday
import nightly  # the nightly's own market-hours stop: no override, --after-targets (go live now) allowed
R = lambda **k: nightly.in_session_refusal(**dict(dict(dry=False, after=None, D='2026-11-30', session_open=True, today='2026-12-01'), **k))
assert R() and 'REFUSED (RULES 23)' in R() and 'No override' in R()                                  # past close in session: refused
assert R(after=['ZZZ']) is None                                                                       # midday target change: allowed
assert R(session_open=False) is None and R(D='2026-12-01') is None and R(dry=True) is None
src = open(os.path.join(HERE, 'nightly.py')).read()
assert 'in_session_refusal(dry, after, D, guards.session_open()' in src and 'need_why' not in src
# RULES 33 live publish (publish_check.live_gate): in market hours a Price Targets file without the live patch for its own
# build is refused, so a midday publish can never draw the last close
LIVE_JS = "const el = document.getElementById('live0');"
open(f'{T}/pt.html', 'w').write('<html>' + LIVE_JS + page('g2') + '</html>'); K2 = pc.page_key(f'{T}/pt.html')
pc.in_session = lambda now=None: True
w = pc.live_gate(f'{T}/pt.html'); assert w and w.startswith('REFUSED (RULES 33') and 'no live patch' in w, w           # no patch: refused
pc.embed_live(f'{T}/pt.html', dict(base='2026-12-01|g1|x', version='2026-12-01T17:00:00Z', quotes_as_of='17:00', set=[], **{'del': []}))
w = pc.live_gate(f'{T}/pt.html'); assert w and 'REFUSED' in w and 'for build 2026-12-01|g1|x' in w, w                   # another build's patch: refused
pc.embed_live(f'{T}/pt.html', dict(base=K2, version='2026-12-01T17:40:00Z', set=[[['note'], '</script> x']], **{'del': []}))
w = pc.live_gate(f'{T}/pt.html'); assert w and 'REFUSED' in w and 'quotes_as_of' in w, w                                # no live quotes: refused
lp = dict(base=K2, version='2026-12-01T17:41:00Z', quotes_as_of='2026-12-01T17:40Z', set=[[['note'], '</script> x']], **{'del': []})
pc.embed_live(f'{T}/pt.html', lp)
assert pc.live_gate(f'{T}/pt.html') is None and pc.live0_of(f'{T}/pt.html') == lp                                       # ok, round-trips
h = open(f'{T}/pt.html').read(); assert h.count('id="live0"') == 1 and pc.page_key(f'{T}/pt.html') == K2                 # one patch, key unchanged
open(f'{T}/old.html', 'w').write(page('g3')); pc.embed_live(f'{T}/old.html', dict(lp, base=pc.page_key(f'{T}/old.html')))
w = pc.live_gate(f'{T}/old.html'); assert w and 'REFUSED' in w and 'template' in w, w                                    # template can't apply it: refused
pc.in_session = lambda now=None: False
assert pc.live_gate(f'{T}/old.html') is None and pc.live_gate(f'{T}/report.html') is None                               # after the close: any file
open(f'{T}/report.html', 'w').write(page('g2')); pc.stamp_published(f'{T}/pt.html')
assert json.load(open(pc.PUBLISHED))['live_patch'] == dict(base=K2, version=lp['version'], quotes_as_of=lp['quotes_as_of'])
pc.stamp_published(); assert json.load(open(pc.PUBLISHED))['live_patch']['base'] == K2                                   # bare re-stamp, same build: patch kept
open(f'{T}/report.html', 'w').write(page('g4')); pc.stamp_published(); assert 'live_patch' not in json.load(open(pc.PUBLISHED))  # new build: dropped
# the page applies it before the first draw, and publish_pt waits for it and refuses without it in market hours
tpl = open(os.path.join(HERE, 'report_template.html')).read(); assert LIVE_JS in tpl and '[ps, p0]' in tpl
ppt = open(os.path.join(HERE, 'publish_pt.py')).read()
assert 'publish_check.in_session()' in ppt and 'publish_check.fetch_live_patch' in ppt and 'publish_check.live_gate(page)' in ppt and 'sys.exit' in ppt
print('test_publish_check: ok')
