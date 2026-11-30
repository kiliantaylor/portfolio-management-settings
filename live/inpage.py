"""In-page sizing (Kilian 2026-11-30 "fix", to "the page can't run our Python"): the fill-dependent part of the live run,
run inside Price Targets with Pyodide, so a fill entered on the page re-sizes the page in seconds.

The page loads this file and the slice it was published with (live/inpage_bundle.py) into Pyodide's file system at
/mnt/project-files, lays the newest live run's overlay on top (the files that run changed: live quotes, re-marked priors and
results, folded fills, scorecard; live/inpage_bundle.py overlay, in the Sheet's `inpage` tab) and calls run(fills, ...).
The steps are the live job's own (live/run.py after the re-mark), on the same code, in the same order:
  fill_intake.py (live/fold_fills.py) -> review.py at live quotes -> swap_test.run (live/swaps.py) -> build_report.py ->
  live/patch.py diff against the published page's data.
Nothing here re-implements a number. Two runtime shims only, because Pyodide has no processes or threads:
subprocess.run of a Python command runs it in this interpreter (market_color/beats_check.py starts allocate.py that way), and
thread pools run their jobs one after another (fscache.py lists folders on one). The option-chain re-mark, live quotes and
the Scorecard's Yahoo closes stay in the live job (the page cannot reach Cboe or Yahoo); this run reuses the latest live
run's, and the live job's next patch, started within a minute of the fill, replaces this one.

    python3 live/inpage.py SLICE FILLS_JSON [CANDIDATES_JSON]   (a native run of the same steps, for tests)
"""
import builtins, concurrent.futures as cf, contextlib, datetime as dt, glob, io, json, os, runpy, shlex, subprocess, sys

ROOT = '/mnt/project-files'
HERE = os.path.dirname(os.path.abspath(__file__))


class _SyncPool(cf.Executor):  # Pyodide cannot start threads: run each job when it is submitted
    def __init__(self, *a, **k): pass
    def submit(self, fn, /, *a, **k):
        f = cf.Future()
        try: f.set_result(fn(*a, **k))
        except BaseException as e: f.set_exception(e)
        return f


def _script(path, argv, env=None, stdin=None):
    """Run a Python script as __main__ in this interpreter: (returncode, stdout, stderr)."""
    saved = (sys.argv[:], os.getcwd(), dict(os.environ), sys.path[:], sys.stdin)
    out, err = io.StringIO(), io.StringIO(); code = 0
    try:
        sys.argv = [path, *argv]; os.environ.update(env or {})
        if stdin is not None: sys.stdin = io.StringIO(stdin)
        if path != '-c': os.chdir(os.path.dirname(os.path.abspath(path))); sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                if path == '-c': exec(compile(argv[0], '<string>', 'exec'), {'__name__': '__main__'})
                else: runpy.run_path(path, run_name='__main__')
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else (0 if e.code is None else (print(e.code, file=sys.stderr) or 1))
            except BaseException:
                import traceback; traceback.print_exc(); code = 1
    finally:
        sys.argv, cwd, env0, sys.path[:], sys.stdin = saved[0], saved[1], saved[2], saved[3], saved[4]
        os.environ.clear(); os.environ.update(env0); os.chdir(cwd)
    return code, out.getvalue(), err.getvalue()


def _subprocess_run(cmd, *a, cwd=None, env=None, input=None, capture_output=False, text=False, check=False, **k):
    """subprocess.run for `python3 [-I] script.py args` and `python3 [-I] -c code` only, run in this interpreter."""
    args = shlex.split(cmd) if isinstance(cmd, str) else [os.fspath(x) for x in cmd]
    if not args or os.path.basename(args[0]) not in ('python', 'python3', os.path.basename(sys.executable or 'python3')):
        raise OSError(f'in-page run cannot start {args[:1]}')
    args = [x for x in args[1:] if x not in ('-I', '-u', '-B')]
    old = os.getcwd()
    try:
        if cwd: os.chdir(cwd)
        if args[0] == '-c': code, o, e = _script('-c', args[1:2], env, input)
        else: code, o, e = _script(os.path.abspath(args[0]), args[1:], env, input)
    finally: os.chdir(old)
    r = subprocess.CompletedProcess(args, code, o if (text or k.get('universal_newlines')) else o.encode(), e if (text or k.get('universal_newlines')) else e.encode())
    if check and code: raise subprocess.CalledProcessError(code, args, r.stdout, r.stderr)
    return r


_SAVED = None
def _snapshot():  # everything fscache.install() and the scripts may patch, put back after each step
    import glob as g
    return [(builtins, 'open', builtins.open), (io, 'open', io.open), (g, 'glob', g.glob), (g, 'iglob', g.iglob),
            *((os, n, getattr(os, n)) for n in ('listdir', 'scandir', 'makedirs', 'mkdir', 'rename', 'replace', 'remove', 'unlink', 'rmdir', 'utime', 'stat')),
            *((os.path, n, getattr(os.path, n)) for n in ('exists', 'isfile', 'isdir', 'getmtime', 'getsize'))]

def _fresh():
    """Forget every module loaded from the slice and undo fscache, so each run re-reads the files (no stale cache)."""
    for o, n, v in _SAVED: setattr(o, n, v)
    for m, mod in list(sys.modules.items()):
        f = getattr(mod, '__file__', None) or ''
        if f.startswith(ROOT + '/') or f.startswith(os.path.realpath(ROOT) + '/'): del sys.modules[m]


def install_shims():
    global _SAVED
    if getattr(sys, '_inpage_saved', None) is None:  # once per interpreter: this module is reloaded from each new bundle
        if sys.platform == 'emscripten':
            subprocess.run = _subprocess_run
            cf.ThreadPoolExecutor = _SyncPool
        sys._inpage_saved = _snapshot()
    _SAVED = sys._inpage_saved


def _step(script, *argv, env=None):
    _fresh()
    code, out, err = _script(f'{ROOT}/valuation/{script}', list(argv), env)
    if code: raise RuntimeError(f'{script} failed:\n{err[-3000:]}')
    return out


def page_data(html):
    import re
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', open(html).read(), re.S)
    return json.loads(m.group(1).replace('<\\/', '</'))


def apply_overlay(o):
    """Lay a live run's overlay (live/inpage_bundle.py overlay, from the Sheet's inpage tab) over the extracted bundle."""
    import base64
    for rel, b in o.get('files', {}).items():
        p = os.path.join(ROOT, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f: f.write(base64.b64decode(b))
    for rel in o.get('deleted', []):
        try: os.remove(os.path.join(ROOT, rel))
        except FileNotFoundError: pass


def page(fills_json, payload_json):
    """The page's entry: the bundle is freshly extracted at ROOT; returns the patch as JSON text."""
    o = json.loads(payload_json); apply_overlay(o)
    # the page cannot reach SEC: it takes the live run's 8-K lookup (valuation/last_print.py's cache, refreshed by that run)
    # as current instead of letting a failed refetch drop every swap candidate
    c8 = f'{ROOT}/valuation/data/last_print_8k.json'
    try:
        c = json.load(open(c8))
        if c.get('_as_of') == json.load(open(f'{ROOT}/slice.json'))['date']:
            import time; c['_t'] = time.time(); json.dump(c, open(c8, 'w'), indent=0)
    except (OSError, ValueError): pass
    return json.dumps(run(json.loads(fills_json), o.get('candidates') or {}, o.get('live') or {}), separators=(',', ':'))


def run(fills, candidates=None, live=None):
    """fills: the Sheet's fill rows [{id, symbol, side, shares, price, date, note, entered_at}] that are not removed or
    rejected; candidates: the latest live run's swap candidates (live/remark.py); live: that run's patch extras to carry
    (remarked, remark_failed, ..., scorecard_live). Returns a live/patch.py patch on the published page's data."""
    install_shims()
    try: return _run(fills, candidates, live)
    finally: _fresh()  # put back what fscache.install() patched


def _run(fills, candidates, live):
    V = f'{ROOT}/valuation'; meta = json.load(open(f'{ROOT}/slice.json')); D = meta['date']
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    # 1. fills -> trades.json (live/fold_fills.py: the same fill_intake.py, the same row format and checks)
    os.makedirs('/tmp/inpage_fills', exist_ok=True)
    for p in glob.glob('/tmp/inpage_fills/*.json'): os.remove(p)
    docs = []
    for f in fills:
        doc = {k: f.get(k) for k in ('symbol', 'side', 'shares', 'price', 'date', 'note', 'entered_at')}; doc['status'] = 'new'
        q = f'/tmp/inpage_fills/{f["id"]}.json'; json.dump({'id': f['id'], 'data': doc}, open(q, 'w')); docs.append(q)
    intake = json.loads(_step('fill_intake.py', *docs).strip().splitlines()[-1]) if docs else {'logged': [], 'already_in_trades': [], 'rejected': []}
    # 2. review.py at the live quotes the live run pulled
    _step('review.py', D, env={'LIVE_QUOTES': '1'})
    # 3. swap candidates on the nightly whole-book test (live/swaps.py)
    _fresh()
    try:
        sys.path[:0] = [V, f'{ROOT}/market_color']; cwd = os.getcwd(); os.chdir(V)
        import swap_test
        quotes = json.load(open(f'{V}/data/live_quotes.json')).get('quotes') or {}
        session = max([q.get('date') or '' for q in quotes.values()] + [''])
        with contextlib.redirect_stdout(io.StringIO()): swaps = swap_test.run(D, candidates or {}, quotes=quotes, session=session)
    except Exception as e:
        swaps = dict(failed=f'{type(e).__name__}: {e}'[-500:], winners=[])
    finally:
        os.chdir(cwd); sys.path[:] = [p for p in sys.path if p not in (V, f'{ROOT}/market_color')]
    # 4. the page build and the patch on the published page's data
    _step('build_report.py', D, '--out', '/tmp/inpage.html')
    live_d = page_data('/tmp/inpage.html'); base = json.load(open(f'{ROOT}/base.json'))
    live_d['live_swaps'] = dict(swaps, time_utc=stamp)
    sys.path.insert(0, HERE); import patch
    p = patch.diff(base, live_d)
    q = json.load(open(f'{V}/data/live_quotes.json'))
    p.update(live or {})
    p.update(base=meta['base'], version=stamp, quotes_as_of=q.get('as_of'), inpage=True,
             fills=dict(applied=intake['logged'], already=intake['already_in_trades'], rejected=intake['rejected']))
    return p


if __name__ == '__main__':
    ROOT = os.path.abspath(sys.argv[1])
    fills = json.loads(open(sys.argv[2]).read()); cands = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    p = run(fills, cands)
    if os.environ.get("INPAGE_OUT"): json.dump(p, open(os.environ["INPAGE_OUT"], "w"))
    print(json.dumps(dict(sets=len(p['set']), dels=len(p['del']), fills=p['fills'], bytes=len(json.dumps(p)))))
