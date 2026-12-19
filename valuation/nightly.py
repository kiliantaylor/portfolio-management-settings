"""Nightly re-mark, mechanical part (REFRESH.md "Every weekday" steps 0-4), in one command (2026-10-19).

Usage (from anywhere):  python3 nightly.py [D] [--all] [--dry-run] [--force]
                        python3 nightly.py D --after-targets SYM [SYM ...]
                        python3 nightly.py D --retry-stale
  D            market date of the close being re-marked. Omitted: the market date of the latest close (Yahoo SPY bar).
               Given and different from the latest close's date (a market holiday): stops quietly.
  --all        the active names (active_names.py), which include every driver-model name; archived names are no longer re-marked
               (Kilian 2026-11-06); add --archived-too to re-mark the whole universe
  --force      re-mark even when every name already has runs/D/<SYM>/result.json (default: treat that as done/holiday)
  --dry-run    print the plan and exit
  --retry-stale  late pass (Cboe refreshes some names' delayed chains hours after the close): re-fetch chains for names
               with no runs/D/<SYM>/result.json, then combine + joint steps + pages for those now quoted from D; writes
               runs/D/nightly_summary_retry.json (still_stale lists the rest)
  --after-targets SYM...  after the model has updated data/analyst_targets.json (step 2): re-run combine/explain/model
               for those names, then the joint steps (conviction, allocate, score, review) and the pages for D.

Runs, in REFRESH order, each with cwd set explicitly (steps after combine once lost their cwd):
  0   daily_<SYM>.csv rows for the re-marked names and open limit orders (valuation/data; Yahoo daily bars, the same feed
      divs.py/live_quotes.py use; names it cannot fill are listed under skipped for Twelve Data)
  0b  check_limits.py                  1  market_dist.py SYM (one process per name, 6 at a time; a failure skips that name)
  2b  analyst_weights: fetch_history.py SYMS, fetch_current.py, build_current.py (Fridays: fetch_history.py and score.py first)
  2f  ../revisions_sleeve/live_scores.py on the month's last weekday and after any active name's print (Kilian 2026-10-22)
  2g  short_interest.py (FINRA days to cover; a cheap probe unless a new settlement is out; non-fatal)
  2h  stake_marks.py D (listed stakes in held names' sets at D's close, data/listed_stakes.json; revalues the set)
  2h2 buyback_reprice.py D (sets with shares.buyback: buybacks re-marked to D's close every night, Kilian 2026-11-24)
  2h2b market_fcf_feed.py D (median NTM FCF yield of the top-1000 US common, anchor of 'market' FCF-yield legs;
      Kilian card 2026-12-07 'Market median, k 0.9'; evidence wrds/results/nonpeer_fcf_leg/README.md)
  2h3 multiple_remark.py D (spot-derived exit multiples in data/multiple_remark.json re-marked to D's close, consensus
      refreshed with nasdaq_est.py; Kilian 2026-12-02; evidence wrds/results/exit_multiple_anchor/README.md)
  2i  momentum.py D (12-1 momentum vs the S&P 500, data/momentum.json; bottom fifth gets combine.py's -3% tilt; non-fatal)
  2j  cw_spread.py D (call-put IV spread across $1-5B names, data/cw_spread/D.json, refreshed every 6 days; $1-5B names get
      combine.py's 0.85%-per-sd tilt; non-fatal, a failure keeps the old file until it is 10 days old)
  2k  deal_filings.py D (EDGAR deal filings for held + bench + watch names, data/deal_filings.json; Kilian 2026-11-16
      special situations playbook; non-fatal; hits to read and fetch misses go to model_todo)
  3   combine.py D SYMS (then one_target.py check D: page, engine and stored target agree; sheet_sync.py push D + check D: every Google model Sheet gets its engine; review_errors.py check: errors a review lists that are now fixed)   3a explain.py D   3b divs.py SYMS, 3b0d driver_sensitivity/sens.py run [SYMS], conviction.py D, 3b0 earnings_miss.py D, 3b0t tape_hold.py check D, allocate.py D   3b1 score.py D
  3a0 scoring/std_model_log.py D, scoring/llm_view.py log D + --score D (frozen research-day views, 12-07), scoring/target_calibration.py D (hit rate by upside vs Street, 12-08), scoring/score_live.py, then scoring/scorecard.py D   3a1 scoring/attribution.py D   3b2 review.py D   (3b3 book_track.py retired 2026-10-19)
  4f  ../routines/preprint_log.py D (pre-print log, 2026-11-17; was a brief step) + its audit at the top of model_todo;
      guide_call_log.py D; preprint_figures.py --build D (ours vs Street vs whisper, prints in the next 7 days)
  4   build_report.py D (active names -> report.html); Fridays / --all also build_report.py D --archive (archive.html);
      sync_fills.py --check: if trades.json changed, sync_fills.py (review, page, dashboard), else sync_fills.py --stamp D
      (2c0 insider_flags.py D runs just before the sync, non-fatal) news_page.py D; every night ../routines/event_flags.py --build-only D and calendar/build_calendar.py D (RULES 38)
One run at a time (2026-10-21): the nightly run, a --retry-stale pass and the --after-targets runs that research threads
start all rewrite the same joint files (forecast_log.csv, portfolio.json, the pages), so each takes data/nightly.lock
first and waits (up to 90 min, checking every 30s) while another run holds it; a lock older than 3 hours is treated as
left over from a crash and removed.
It does NOT run the model steps (2 analyst targets via WebFetch, 2c news agents, 2d Morgan Stanley via Drive, 2e capex,
5b re-research, publishing, messages). It ends with one JSON summary (also runs/D/nightly_summary.json) that lists what
the model still has to do; the full step log is runs/D/nightly_log.txt."""
import concurrent.futures as cf, datetime as dt, glob, json, os, shutil, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
PY = sys.executable or 'python3'
T0 = time.time()
UA = {'User-Agent': 'Mozilla/5.0'}


def wrote(p):
    """This run wrote p: exact, from the run's write record (write_log.py, 2026-12-17; was a file-time comparison before
    and after). False when no record is kept (dry run)."""
    import write_log
    log = os.environ.get(write_log.ENV); w = write_log.read(log) if log else None
    return bool(w) and os.path.realpath(p) in w


def jload(p, default=None):
    try:
        with open(p) as f: return json.load(f)
    except Exception: return default


class Run:
    def __init__(self, D, dry):
        self.D, self.dry, self.errors, self.skipped, self.steps = D, dry, [], [], []
        self.nasdaq_chain = []  # names re-marked on the Nasdaq fallback chain (Cboe stale), Kilian 2026-11-24
        self.log_path = os.path.join(HERE, 'runs', D, 'nightly_log.txt')

    def log(self, text):
        if self.dry: return
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        with open(self.log_path, 'a') as f: f.write(text if text.endswith('\n') else text + '\n')

    def sh(self, step, cmd, cwd=HERE, timeout=3600, fatal=False):
        """Run one command in cwd; log its output; record a failure. Returns (ok, stdout)."""
        line = f"[{dt.datetime.now(dt.timezone.utc):%H:%M:%SZ}] {step}: (cd {os.path.relpath(cwd, HERE) if cwd != HERE else '.'}) {' '.join(cmd)}"
        print(line, file=sys.stderr, flush=True)
        if self.dry: self.steps.append(dict(step=step, cmd=' '.join(cmd), cwd=cwd)); return True, ''
        t = time.time()
        try:
            r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
            ok, out, err = r.returncode == 0, r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            ok, out, err = False, (e.stdout or b'').decode() if isinstance(e.stdout, bytes) else (e.stdout or ''), f'timed out after {timeout}s'
        self.steps.append(dict(step=step, seconds=round(time.time() - t, 1), ok=ok))
        self.log(f"{line}  ({time.time() - t:.1f}s, {'ok' if ok else 'FAILED'})\n{out[-20000:]}{err[-5000:]}")
        if not ok:
            self.errors.append(dict(step=step, cmd=' '.join(cmd), error=(err.strip() or out.strip())[-600:]))
            if fatal: raise SystemExit(f'{step} failed')
        return ok, out


def wait_momentum(run, D, timeout=180):
    """2026-11-04 (Kilian: "fix it so that doesn't happen again"): wait until data/momentum.json is readable on the shared
    mount (dated D when momentum.py succeeded) before combine reads it. The 11-03 nightly's combine started while the
    file was still landing and dropped the -3% momentum tilt for 21 names. Logs how long it waited; never fatal."""
    if run.dry: return
    f = os.path.join(HERE, 'data', 'momentum.json'); t0 = time.time(); d = None
    while time.time() - t0 < timeout:
        try:
            d = json.load(open(f))
            if (d.get('as_of') or '') >= D: break
        except Exception: d = None
        time.sleep(3)
    msg = (f"momentum.json ready (as_of {d.get('as_of')}) after {time.time() - t0:.0f}s" if d else
           f"momentum.json MISSING after {timeout}s")
    run.log(f"[{dt.datetime.now(dt.timezone.utc):%H:%M:%SZ}] 2i wait: {msg}")
    if not d: run.errors.append(dict(step='2i momentum', cmd='wait for data/momentum.json', error=msg))


def momentum_missing(D, syms):
    """Names whose runs/D/SYM/result.json was written without the momentum file (combine.momentum_tilt reason)."""
    out = []
    for s in syms:
        r = jload(os.path.join(HERE, 'runs', D, s, 'result.json'), {}) or {}
        if r.get('special_situation') or (r.get('method') or {}).get('special_situation'): continue
        m = r.get('momentum')
        if r and (m is None or 'MISSING' in (m.get('reason') or '')): out.append(s)
    return out


def take_lock(run, what):
    """Hold data/nightly.lock for this run (runlock.py); waits while another run or a page publish holds it."""
    import runlock
    tok = runlock.take(what, D=run.D, wait_s=5400, stale_s=10800, log=run.log, heartbeat=True)  # 2026-11-02: frees within 10 min if this run dies
    return lambda: runlock.release(tok)


def latest_close():
    """Date of the latest finished daily bar (Yahoo SPY, regular market time in New York)."""
    u = 'https://query1.finance.yahoo.com/v8/finance/chart/SPY?range=5d&interval=1d'
    m = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))['chart']['result'][0]['meta']
    d = dt.datetime.fromtimestamp(m['regularMarketTime'] + m.get('gmtoffset', -14400), dt.timezone.utc).date().isoformat()
    # 2026-11-02: during the session regularMarketTime is now, so today counted as a finished close and midday runs with
    # D=today re-marked a half-empty book (base Sharpe 0). Before 4:15pm ET on a session day the latest close is the
    # previous bar's date.
    try:
        from zoneinfo import ZoneInfo
        now = dt.datetime.now(ZoneInfo('America/New_York'))
    except Exception: now = dt.datetime.now(dt.timezone(dt.timedelta(seconds=m.get('gmtoffset', -14400))))
    if d == now.date().isoformat() and (now.hour, now.minute) < (16, 15):
        u2 = 'https://query1.finance.yahoo.com/v8/finance/chart/SPY?range=10d&interval=1d'
        r = json.load(urllib.request.urlopen(urllib.request.Request(u2, headers=UA), timeout=30))['chart']['result'][0]
        off = r['meta'].get('gmtoffset', -14400)
        days = sorted({dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date().isoformat() for t in r.get('timestamp') or []})
        prev = [x for x in days if x < d]
        if prev: d = prev[-1]
    return d


def yahoo_bars(sym, since):
    u = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d'
    r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))['chart']['result'][0]
    off = r['meta'].get('gmtoffset', -14400); q = r['indicators']['quote'][0]
    out = []
    for i, ts in enumerate(r.get('timestamp') or []):
        d = dt.datetime.fromtimestamp(ts + off, dt.timezone.utc).date().isoformat()
        row = [q[k][i] for k in ('open', 'high', 'low', 'close', 'volume')]
        if d > since and None not in row: out.append((d, row))
    return out


def step0(run, syms):
    """Append missing daily rows (after the file's last row, up to D) to valuation/data/daily_<SYM>.csv."""
    D, done, todo = run.D, [], []
    for s in syms:
        f = os.path.join(HERE, 'data', f'daily_{s}.csv')
        if not os.path.exists(f): continue  # names without a valuation/data file use portfolio/data (dashboard routine)
        last = open(f).read().rstrip('\n').rsplit('\n', 1)[-1].split(',')[0]
        if last < D: todo.append((s, f, last))
    if run.dry: return dict(to_update=[s for s, _, _ in todo])

    def one(a):
        s, f, last = a
        try: bars = [b for b in yahoo_bars(s, last) if b[0] <= D]
        except Exception as e: return s, None, f'Yahoo failed: {e}'
        if not bars or bars[-1][0] != D: return s, None, f'no {D} bar (last {bars[-1][0] if bars else last})'
        with open(f, 'a') as fh:
            for d, (o, h, l, c, v) in bars: fh.write(f'{d},{o:.5f},{h:.5f},{l:.5f},{c:.5f},{int(v)}\n')
        return s, len(bars), None
    with cf.ThreadPoolExecutor(4) as ex:
        for s, n, why in ex.map(one, todo):
            if why: run.skipped.append(dict(sym=s, step='0', reason=why + '; take the row from Twelve Data'))
            else: done.append(s)
    run.log(f'step 0: appended rows for {done}')
    return dict(updated=done)


def step1(run, syms):
    """market_dist.py per name (the CLI exactly as REFRESH step 1 runs it). A name whose chain is unusable or whose quotes
    are not from D keeps no prior for D and is skipped from the re-mark (unless a prior for D already exists)."""
    D, t = run.D, time.time()
    if run.dry: run.sh('1', ['python3', 'market_dist.py', '<each SYM>']); return syms
    def one(s):
        p = os.path.join(HERE, 'priors', D, f'{s}.json')
        try: r = subprocess.run([PY, 'market_dist.py', s], cwd=HERE, capture_output=True, text=True, timeout=600); rc, out = r.returncode, (r.stdout + r.stderr).strip()
        except subprocess.TimeoutExpired: rc, out = 1, 'timed out'
        return s, rc, out, rc == 0 and os.path.exists(p) and wrote(p), os.path.exists(p)
    ok = []
    def nq(s):
        # Kilian 2026-11-24 card "Nasdaq only when Cboe is stale": a name whose Cboe chain is stale or unusable gets one
        # try from Nasdaq's chain (nasdaq_chain.py); the prior then carries chain_source='nasdaq' and the page tags it.
        try:
            r = subprocess.run([PY, 'nasdaq_chain.py', D, s], cwd=HERE, capture_output=True, text=True, timeout=300)
            if r.returncode: return False, (r.stdout + r.stderr).strip()[-300:]
            p = os.path.join(HERE, 'priors', D, f'{s}.json')
            r2 = subprocess.run([PY, 'market_dist.py', s, '--chains', os.path.join(HERE, 'chains', 'nasdaq', D)], cwd=HERE, capture_output=True, text=True, timeout=600)
            return r2.returncode == 0 and os.path.exists(p) and wrote(p), (r2.stdout + r2.stderr).strip()[-300:]  # source: the 300-character message tail is unchanged from the 2026-11-24 code (only the wrote check is new)
        except Exception as e: return False, str(e)[:300]
    with cf.ThreadPoolExecutor(6) as ex:
        for s, rc, out, fresh, have in ex.map(one, syms):
            run.log(f'market_dist {s}: rc={rc} fresh={fresh}\n{out[-1500:]}')
            if not fresh:
                nq_ok, nq_out = nq(s); run.log(f'nasdaq fallback {s}: ok={nq_ok}\n{nq_out}')
                if nq_ok: ok.append(s); run.nasdaq_chain.append(s); continue
            if fresh: ok.append(s); continue
            reason = out.splitlines()[-1][:200] if rc else 'quotes not from ' + D + ' (stale)'
            if have:
                ok.append(s); run.skipped.append(dict(sym=s, step='1', reason=f'{reason}; reused the prior already saved for {D}'))
            else: run.skipped.append(dict(sym=s, step='1', reason=f'{reason}; not re-marked'))
    run.steps.append(dict(step='1 market_dist', seconds=round(time.time() - t, 1), ok=True, n=len(ok)))
    return sorted(ok)


def prev_run_date(D):
    ds = sorted(d for d in os.listdir(os.path.join(HERE, 'runs')) if len(d) == 10 and d < D and os.path.exists(os.path.join(HERE, 'runs', d, 'portfolio.json')))
    return ds[-1] if ds else None


def review_changes(D, prev):
    """REFRESH 3b2: suggested trades that changed since the previous day, and names ahead of schedule."""
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', D, '*', 'review.json'))):
        s = f.split(os.sep)[-2]; a = jload(f, {}); b = jload(os.path.join(HERE, 'runs', prev or '', s, 'review.json'), {}) if prev else {}
        ka, kb = (a.get('action'), a.get('trade_shares')), (b.get('action'), b.get('trade_shares'))
        if b and ka != kb: out.append(f"{s}: {kb[0]} {kb[1] or ''} -> {ka[0]} {ka[1] or ''}".replace('  ', ' '))
        if a.get('ahead_of_schedule'): out.append(f'{s}: ahead of schedule')
    return out


def joint_and_pages(run, syms, all_names, friday, summary, sens_syms=None):
    D = run.D
    # 3b0d driver sensitivity (2026-11-30, coordinator: the page's table went stale because nothing re-ran it after updates;
    # Kilian 11-30 "automate anything possible"): before conviction (reads sigma_target) and build_report (the table).
    # Full nightly: every driver-model name; --after-targets: those names only (sens.py keeps the others). Non-fatal.
    run.sh('3b0d driver_sensitivity', ['python3', 'driver_sensitivity/sens.py', 'run'] + list(sens_syms or []))
    # 3a explain.py D (every result for D), 3b dividends, conviction, joint allocation
    run.sh('3a explain', ['python3', 'explain.py', D])
    run.sh('3b divs', ['python3', 'divs.py'] + syms)
    run.sh('3b conviction', ['python3', 'conviction.py', D])
    run.sh('3b0 earnings_miss', ['python3', 'earnings_miss.py', D])  # big-miss add block; a failed fetch keeps the stored history
    run.sh('3b0x expected_miss', ['python3', 'expected_miss.py', D])  # Kilian 2026-10-30: adds wait before a print our model expects to miss by 5%+
    run.sh('3b0t tape_hold', ['python3', 'tape_hold.py', 'check', D])  # Kilian 2026-11-05: a QQQ -4% / SMH -7% day holds exposed names' buys until its news is traced
    run.sh('3b0s staged_dates', ['python3', 'staged_dates.py', D])  # Kilian 2026-11-04: tranche dates from the 8-K / company release, never a typed guess
    run.sh('3b allocate', ['python3', 'allocate.py', D], timeout=10800)  # 2026-10-21: rubric gate off, ~70 more names in the joint solve (48 min on 10-20)
    run.sh('3b1 score', ['python3', 'score.py', D])
    run.sh('3a0 std_model_log', ['python3', 'scoring/std_model_log.py', D])  # model-target logger, standard model from 10-13 then driver models (refreshes rows until the next open)
    run.sh('3a0 llm_view', ['python3', 'scoring/llm_view.py', 'log', D])  # Kilian 2026-12-07: each round's own view, frozen (no re-mark), write-once
    run.sh('3a0 llm_view score', ['python3', 'scoring/llm_view.py', '--score', D], timeout=1800)
    run.sh('3a0 target_calibration', ['python3', 'scoring/target_calibration.py', D], timeout=1800)  # Kilian 2026-12-08: our target hit rate by upside vs the Street's
    run.sh('3a0 score_live', ['python3', 'scoring/score_live.py'])
    sc = os.path.join(HERE, 'scoring', 'scorecard.py')
    summary['scorecard_cmd_ran'] = os.path.exists(sc) and run.sh('3a0 scorecard', ['python3', 'scoring/scorecard.py', D])[0]
    run.sh('3a1 attribution', ['python3', 'scoring/attribution.py', D])  # Kilian 2026-11-11: monthly PM attribution on the scorecard
    run.sh('3b2 review', ['python3', 'review.py', D])
    run.sh('3b2s swap_test', ['python3', 'swap_test.py', D], timeout=1800)  # Kilian 2026-11-02: a winning swap goes into the next-share table (same test as live/swaps.py)
    # 3b3 scoring/book_track.py retired 2026-10-19 (scorecard.py live_book uses the real fills)
    # 3c model_xlsx.py (Excel workbook) deleted 2026-11-30: no Excel since Kilian 2026-11-24; the model is the Claude Sheet
    # 4 pages
    run.sh('4a bs_flags', ['python3', 'bs_flags.py', D])  # balance sheet risk flag, information only (Kilian 2026-11-01); a failure keeps the old file
    run.sh('4a silent_defaults', ['python3', 'silent_defaults.py', D])  # Kilian 2026-11-30 card 'Keep defaults, show on page'
    run.sh('4 build_report', ['python3', 'build_report.py', D])
    if friday or all_names: run.sh('4 build_report --archive', ['python3', 'build_report.py', D, '--archive'])
    ok, out = run.sh('4r rules_check', ['python3', 'rules_check.py', D])  # Kilian 2026-11-05: Reg T, buy gates, official close, shared drivers
    if not ok and not run.dry:
        try: summary['rules_violations'] = json.loads(out[out.index('{'):])['violations']
        except ValueError: summary['rules_violations'] = [dict(rule='rules_check', why=out.strip()[-300:])]
    # Kilian 2026-11-30 ("what do i need to do to force you to actually do stuff when i say it"): every RULES.md rule and standing
    # memory rule names the code that enforces it; a rule with none (or a cited check that does not exist) fails this step
    ok_rc, out_rc = run.sh('4r rule_coverage', ['python3', '../routines/rule_coverage.py'])
    if not run.dry:
        try: summary['rule_coverage'] = json.loads(out_rc[out_rc.index('{'):])
        except ValueError: summary['rule_coverage'] = dict(ok=False, error=out_rc.strip()[-300:])
    # 2c0 SEC Form 4 check on held names (display only; non-fatal). Before the dashboard build (sync_fills) and news_page.py,
    # which both read data/insider_flags.json; it exits cleanly without writing when no SEC contact is configured
    # 2c0 insider_flags retired 2026-10-19 15:21Z (Kilian: insider sales don't matter enough; insider buys showed no edge in
    # liquid names, insider_backtest/). insider_flags.py and data/insider_flags.json.retired-20261019 are kept.
    # run.sh('2c0 insider_flags', ['python3', 'insider_flags.py', D], timeout=900)
    ok, out = run.sh('4 sync_fills --check', ['python3', 'sync_fills.py', '--check'])
    stale = ok and '"stale": true' in out
    if stale: run.sh('4 sync_fills', ['python3', 'sync_fills.py'], timeout=3600)  # review + page + dashboard, writes the stamp
    else: run.sh('4 sync_fills --stamp', ['python3', 'sync_fills.py', '--stamp', D])
    summary['trades_changed_dashboard_synced'] = bool(stale)


def preprint_step(run, D, dry):
    """NIGHTLY 4f: routines/preprint_log.py D (snapshots the next business day's prints, files our EPS, scores past prints) and its
    audit. Returns the short result for the summary; a failure or audit problem is put at the top of model_todo by work()."""
    if dry: run.sh('4f preprint_log', ['python3', '../routines/preprint_log.py', D]); run.sh('4f guide_call_log', ['python3', '../routines/guide_call_log.py', D]); run.sh('4f preprint_figures', ['python3', 'preprint_figures.py', '--build', D]); return None
    ok, out = run.sh('4f preprint_log', ['python3', '../routines/preprint_log.py', D], timeout=2400)
    try: o = json.loads(out[out.index('{'):])
    except ValueError: o = None
    if not ok or o is None: return dict(ok=False, audit=[f'preprint_log.py {D} failed: see runs/{D}/nightly_log.txt step 4f'])
    # next-quarter guide calls (Kilian 2026-12-01 "build it"): routines/guide_call_log.py files our next-quarter revenue/EPS vs the
    # Street for every confirmed upcoming print and scores past ones against the company guide (x usual beat) and the reaction
    gok, gout = run.sh('4f guide_call_log', ['python3', '../routines/guide_call_log.py', D], timeout=1800)
    try: g = json.loads(gout[gout.index('{'):])
    except ValueError: g = None
    gaudit = (g or {}).get('audit') or ([] if gok and g is not None else [f'guide_call_log.py {D} failed: see runs/{D}/nightly_log.txt step 4f'])
    # pre-print figures (Kilian 2026-12-09 "build a pipeline so requests of this type are instant"): ours vs Street vs whisper for
    # every name printing in the next 7 days, from the two logs above, so a thread answers from data/preprint_figures.json at once
    fok, _ = run.sh('4f preprint_figures', ['python3', 'preprint_figures.py', '--build', D], timeout=900)
    if not fok: gaudit = gaudit + [f'preprint_figures.py --build {D} failed: see runs/{D}/nightly_log.txt step 4f']
    return dict(ok=True, snapshots=o.get('snapshots'), auto_ours=o.get('auto_ours'), scored=o.get('scored'), need_ours=o.get('need_ours'),
                guide_calls=dict(scored=(g or {}).get('scored'), warnings=(g or {}).get('warnings') or []),
                warnings=o.get('warnings') or [], audit=(o.get('audit') or []) + gaudit,
                sec_contact=bool(os.environ.get('SEC_UA') or os.path.exists(os.path.join(HERE, 'data', 'sec_contact.txt'))))


def in_session_refusal(dry, after, D, session_open, today):
    """RULES 23: the refusal text for a past-close run during market hours, or None. --after-targets and dry runs pass."""
    if dry or after or not session_open or D >= today: return None
    return (f'REFUSED (RULES 23): market is open; nightly.py {D} would re-mark and rebuild the page on the {D} close. To change a '
            f'target midday use nightly.py {D} --after-targets SYM (then the publish sequence), or live/nightly.sh research SYM; '
            'the full run waits for tonight (after 4:15pm ET). No override.')


def main():
    a = sys.argv[1:]
    why = ''
    if '--why' in a: i = a.index('--why'); why = a[i + 1] if i + 1 < len(a) else ''; del a[i:i + 2]
    dry, force, alln = '--dry-run' in a, '--force' in a, '--all' in a
    after = None
    if '--after-targets' in a:
        i = a.index('--after-targets'); after = [s.upper() for s in a[i + 1:] if not s.startswith('--')]; a = a[:i]
        import model_freeze
        for _s in after: model_freeze.check(_s, 'nightly.py --after-targets')
    retry = '--retry-stale' in a
    pos = [x for x in a if not x.startswith('--')]
    try: close = latest_close()
    except Exception as e: close = None; print('latest close unknown:', e, file=sys.stderr)
    D = pos[0] if pos else close
    if not D: raise SystemExit('no market date: pass D')
    friday = dt.date.fromisoformat(D).weekday() == 4
    summary = dict(D=D, mode=None, names_remarked=0, skipped=[], errors=[], held_news_needed=[], pages={}, scorecard_cmd_ran=False)
    if pos and close and close < D and not force:  # D given but no close for it yet: holiday (or run before the close)
        summary.update(mode='holiday', note=f'latest close is {close}, not {D}: nothing to re-mark'); print(json.dumps(summary, indent=1)); return
    import guards  # Kilian 2026-11-05 ("why are you remarking on yesterday's close, market is already open"): during the session
    # the live job prices at live quotes and the intraday push carries new targets; a nightly for a past close waits for tonight
    # RULES 23, no override (Kilian card: remove the --why, keep go-live publishes): --after-targets (a finished target going
    # live now, RULES 33) is the one past-close run allowed in market hours
    if in_session_refusal(dry, after, D, guards.session_open(), guards.ny_now().date().isoformat()):
        sys.exit(in_session_refusal(dry, after, D, True, guards.ny_now().date().isoformat()))
    run = Run(D, dry)
    release = (lambda: None) if dry else take_lock(run, ' '.join(sys.argv[1:])[:200])
    # 2026-12-17 (Kilian "there has to be a better way"): the save takes exactly the data files this run wrote (write_log.py
    # records each write here and in every step it starts), minus files that already held another thread's unsaved changes
    unsaved_before = None if dry else dirty_data_paths()
    import tempfile, write_log
    written_log = None if dry else write_log.start(tempfile.mkstemp(prefix=f'nightly_writes_{D}_', suffix='.log')[1])
    try: work(run, D, dry, force, alln, after, retry, friday, summary)
    finally:
        if not dry:  # under the run lock: fold each shared log's shard files into it before the data commit (shared_log.py)
            try:
                import shared_log; run.log(f'shared logs folded (shards per log): {shared_log.compact_all()}')
            except Exception as e: run.errors.append(dict(step='shared-log fold', cmd='shared_log.compact_all()', error=f'{type(e).__name__}: {e}'))
        release()
        if not dry: data_commit(D, written_log=written_log, unsaved_before=unsaved_before)


DATA_PATHS = [':(glob)valuation/runs/*/*/result.json', ':(glob)valuation/runs/*/*/supervisor.json', ':(glob)valuation/runs/*/*/agent_[0-9].json',
              ':(glob)valuation/runs/*/*/driver_model_*.xlsx', ':(glob)valuation/runs/*/*/sheet_route.json',  # each round's Claude Sheet (Kilian 2026-11-30)
              ':(glob)valuation/runs/*/*/model_engine.json',  # 2026-12-17: the engine run that values each re-marked supervisor.json goes in with it (precommit engine_stale refused the 12-15/12-16 saves without it)
              'valuation/forecast_log.csv', 'valuation/data/preprint_log.json', 'valuation/data/guide_call_log.json', 'valuation/data/preprint_calendar.json', 'valuation/data/earnings_history_company.json',
              'valuation/data/rule_overrides.jsonl', 'valuation/data/market_fcf/median.json', 'valuation/data/trades.json', 'valuation/data/book.json', ':(glob)valuation/scoring/*.json', ':(glob)valuation/scoring/*.csv']  # trades.json, book.json: the book (RULES 32)


def dirty_data_paths(root='/mnt/project-files'):
    """Data files (DATA_PATHS) on disk that differ from HEAD or are not in it yet, i.e. unsaved work. None when git fails."""
    try:
        r = subprocess.run(['git', '-C', root, '-c', 'safe.directory=*', 'status', '--porcelain', '-z', '--no-renames',
                            '--untracked-files=all', '--'] + DATA_PATHS, capture_output=True, text=True, timeout=900)
        if r.returncode: return None
        return {e[3:] for e in r.stdout.split('\0') if len(e) > 3 and e[:2] != ' D' and e[0] != 'D' and os.path.isfile(os.path.join(root, e[3:]))}  # source: git status --porcelain v1 entry = 2 status letters, a space, the path
    except Exception: return None


def own_data_paths(root, written, unsaved_before):
    """2026-12-17 (the 12-15/12-16 saves picked up another thread's unsaved INTC 12-09 round edit): the nightly saves exactly
    the data files it wrote (written: real paths from write_log.py). A file that already held unsaved changes when the run
    started is another thread's work and is left out, even if the run wrote to it too (the two can't be told apart; the owner's
    save carries both). Returns (paths to save, left out)."""
    now = dirty_data_paths(root)
    if now is None: raise RuntimeError('could not list unsaved data files (git status failed): nothing saved')
    real = os.path.realpath(root)
    keep, left = [], []
    for p in sorted(now):
        (keep if os.path.realpath(os.path.join(real, p)) in written and (unsaved_before is None or p not in unsaved_before)
         else left).append(p)
    return keep, left


def data_commit(D, root='/mnt/project-files', written_log=None, unsaved_before=None):
    """Commit the forecast and scoring data (.gitignore allowlist: runs/*/*/result.json, supervisor.json, agent_N.json, forecast_log.csv,
    preprint_log.json, scoring/*.json|csv ...) after every run (Kilian 2026-11-30 "do it", after name drops deleted untracked forecast data).
    2026-11-30: git is the store for these files (Kilian "just fix it so stuff reads git"); runs_archive.py takes old ones off
    disk and runs_store.py reads them back from HEAD. So a file missing from disk is NEVER committed as a deletion: the commit goes
    through safe_commit.py (private index from HEAD + `add --ignore-removal` of DATA_PATHS only), and another thread's staged
    code is left alone. Never fails the run."""
    import subprocess
    g = ['git', '-C', root, '-c', 'safe.directory=*', '-c', 'user.name=Claude', '-c', 'user.email=noreply@anthropic.com']
    try:
        # 2026-12-03: built by valuation/safe_commit.py (private index from HEAD, these paths only, never a deletion, compare-and-swap
        # on HEAD with a rebuild when another thread's commit lands meanwhile; the old copy-index-then-commit refused or could revert)
        sys.path.insert(0, HERE); import safe_commit
        import write_log
        written = None if written_log is None else write_log.read(written_log)
        if written_log is not None and written is None: raise RuntimeError(f'write record {written_log} unreadable: nothing saved')
        paths, left = (DATA_PATHS, []) if written is None else own_data_paths(root, written, unsaved_before)
        if left: print(f'data_commit {D}: left out {len(left)} data files this run did not write or that held another thread\'s '
                       f'unsaved changes when it started (their owners save them): {left[:10]}', file=sys.stderr)
        r = safe_commit.commit(paths, f'data: forecast and scoring files after nightly {D}', root=root) if paths else dict(ok=True)
        if not r['ok']: raise RuntimeError('; '.join(r['problems'])[:600])
        gone = subprocess.run(g + ['ls-files', '--deleted', '--'] + DATA_PATHS, capture_output=True, text=True, timeout=300).stdout.split()
        for k in range(0, len(gone), 200):  # off disk but in git (runs_archive, or anything else): read via runs_store, not a deletion
            subprocess.run(g + ['update-index', '--skip-worktree', '--'] + gone[k:k + 200], check=True, capture_output=True, timeout=600)
        if gone: print(f'data_commit {D}: {len(gone)} forecast data files are off disk and read from git: {gone[:5]}', file=sys.stderr)
    except Exception as e: print(f'data_commit {D} failed: {e!r}', file=sys.stderr)


def work(run, D, dry, force, alln, after, retry, friday, summary):
    run.log(f'\n===== nightly.py {" ".join(sys.argv[1:])} started {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%SZ}')
    sys.path.insert(0, HERE); import active_names as an, book
    cfg = jload(os.path.join(HERE, 'data', 'review_settings.json'), {})
    held = sorted(p['symbol'] for p in book.load().get('positions') or [] if p.get('shares'))
    prev = prev_run_date(D)

    if retry and after is None:  # Cboe refreshes each symbol's delayed chain at its own time, some hours after the close:
        # re-fetch the names that have no result for D yet and re-mark the ones whose quotes are now from D (2026-10-20)
        summary['mode'] = 'retry-stale'
        act_ = set(an.active_names(D))  # 2026-11-06: archived names are not re-marked, so they are not retried either
        stale = [s for s in an.universe(D) if s in act_ and not os.path.exists(os.path.join(HERE, 'runs', D, s, 'result.json'))]
        summary['retried'] = stale
        fresh = step1(run, stale) if stale else []
        summary['still_stale'] = sorted(set(stale) - set(fresh))
        if not fresh:
            summary['steps'] = run.steps; summary['skipped'] = run.skipped; summary['nasdaq_chain'] = run.nasdaq_chain
            if not dry: json.dump(summary, open(os.path.join(HERE, 'runs', D, 'nightly_summary_retry.json'), 'w'), indent=1)
            print(json.dumps(summary, indent=1)); return
        after = fresh
    if after is not None:  # step 2 updated some analyst targets: re-mark those names, then the joint steps and pages
        summary['mode'] = summary['mode'] or 'after-targets'
        # 2026-12-02: an --after-targets run rewrites runs/D/nightly_summary.json; keep the night's own 4f result (and
        # its first run's mode) so nightly_audit still sees that the pre-print log ran (the 12-01 CRDO rerun dropped it)
        _prev = os.path.join(HERE, 'runs', D, 'nightly_summary.json')
        if not retry and os.path.exists(_prev):
            try:
                _p = json.load(open(_prev))
                if _p.get('preprint') is not None and summary.get('preprint') is None: summary['preprint'] = _p['preprint']
                summary['first_run_mode'] = _p.get('first_run_mode') or _p.get('mode')
            except Exception: pass
        run.sh('3 combine', ['python3', 'combine.py', D] + after)
        lost = momentum_missing(D, after)  # 2026-11-04: same guard as the full run
        if lost:
            wait_momentum(run, D)
            run.sh('3 combine (momentum retry)', ['python3', 'combine.py', D] + lost)
            lost = momentum_missing(D, lost)
            if lost: run.errors.append(dict(step='3 combine', cmd='momentum tilt', error=f"MOMENTUM TILT MISSING for {' '.join(lost)}: data/momentum.json absent at combine time"))
        joint_and_pages(run, after, alln, friday and False, summary, sens_syms=after)
        syms = after
    else:
        all_names = alln or friday
        # Kilian 2026-11-14 (thread "Auto-bench formerly held names"): a fully sold name joins the bench (bench.auto_add;
        # AMZN excluded; same max-8 replace-weakest rule) before the active list is read, so it is re-marked tonight
        try:
            import bench; summary['bench_auto'] = bench.auto_add(D, dry=dry)
        except Exception as e: run.errors.append(dict(step='0 bench auto-add', cmd='bench.auto_add', error=repr(e)))
        univ = an.universe(D)
        act = an.active_names(D)
        # Kilian 2026-11-06 ("you don't need to remark archived names without a driver model"): --all and Fridays re-mark the
        # active names only (a driver-model name is always active, active_names.py); archived names keep their last mark and
        # show on the archive page as stored. --archived-too re-marks the whole universe as before.
        syms = univ if (all_names and '--archived-too' in sys.argv) else act
        summary.update(mode='all' if all_names else 'active', universe=len(univ), active=len(act), archive=len(univ) - len(act))
        if not force and not dry and syms and all(os.path.exists(os.path.join(HERE, 'runs', D, s, 'result.json')) for s in syms):
            summary.update(mode='done', note=f'every name already has runs/{D}/<SYM>/result.json (holiday or already run); pass --force to re-mark')
            print(json.dumps(summary, indent=1)); return
        limit_syms = sorted((cfg.get('limit_orders') or {}).keys())
        summary['step0'] = step0(run, sorted(set(syms) | set(limit_syms)))
        ok, out = run.sh('0b check_limits', ['python3', 'check_limits.py'])
        summary['limit_orders'] = [l for l in out.splitlines() if l.strip()][-10:] if limit_syms else []
        syms = step1(run, syms)
        # 2 (model): analyst targets via WebFetch. 2b weighted consensus (mechanical):
        aw = os.path.join(HERE, 'analyst_weights')
        try: import yfinance  # noqa: F401
        except ImportError: run.sh('2b pip yfinance', ['python3', '-m', 'pip', 'install', '-q', 'yfinance'])
        if friday:
            run.sh('2b fetch_history (Friday, all)', ['python3', 'fetch_history.py'], cwd=aw)
            run.sh('2b score (Friday)', ['python3', 'score.py'], cwd=aw)
        run.sh('2b fetch_history', ['python3', 'fetch_history.py'] + syms, cwd=aw)
        run.sh('2b fetch_current', ['python3', 'fetch_current.py'], cwd=aw)
        run.sh('2b build_current', ['python3', 'build_current.py'], cwd=aw)
        nxt = dt.date.fromisoformat(D) + dt.timedelta(days=3 if friday else 1)
        # 2f month's last weekday, and (Kilian 2026-10-22 18:53Z "obviously refresh revision tilts after earnings") any night
        # an active name has reported on or after the newest snapshot's date (earnings_miss.json last_report_date)
        _snaps = sorted(glob.glob(os.path.join(HERE, '..', 'revisions_sleeve', 'snapshots', '*.csv')))
        _last = os.path.basename(_snaps[-1])[:10] if _snaps else ''
        try: _em = json.load(open(os.path.join(HERE, 'data', 'earnings_miss.json')))
        except Exception: _em = {}
        _printed = sorted(x for x in syms if isinstance(_em.get(x), dict) and (_em[x].get('last_report_date') or '') >= _last)
        if nxt.month != dt.date.fromisoformat(D).month or _printed:
            run.sh('2f live_scores' + (f" (prints since {_last}: {' '.join(_printed)})" if _printed else ''), ['python3', '../revisions_sleeve/live_scores.py'])
        run.sh('2g short_interest', ['python3', 'short_interest.py'], timeout=600)  # FINRA days to cover; refetches only on a new settlement
        run.sh('2h stake_marks', ['python3', 'stake_marks.py', D], timeout=900)  # listed stakes at D's close (Kilian 2026-10-30)
        run.sh('2h2 buyback_reprice', ['python3', 'buyback_reprice.py', D], timeout=900)  # Kilian 2026-11-05 / 11-24: research buybacks re-marked to D's close every night (no threshold)
        run.sh('2h2b market_fcf_feed', ['python3', 'market_fcf_feed.py', D], timeout=2400)  # Kilian card 2026-12-07 'Market median, k 0.9': top-1000 median NTM FCF yield, the anchor of 'market' FCF-yield legs (data/market_fcf/median.json)
        run.sh('2h3 multiple_remark', ['python3', 'multiple_remark.py', D], timeout=1800)  # Kilian 2026-12-02: spot-derived exit multiples re-marked to D's close with consensus refreshed (data/multiple_remark.json)
        run.sh('2i momentum', ['python3', 'momentum.py', D], timeout=900)  # 12-1 momentum vs the S&P 500 (Kilian 2026-10-30); non-fatal, a failure keeps the old file
        run.sh('2j cw_spread', ['python3', 'cw_spread.py', D], timeout=900)  # call-put IV spread, $1-5B cross-section (Kilian 2026-11-12); weekly refresh, a no-op on other nights; non-fatal
        # 2k Kilian 2026-11-16 special situations playbook (Detection 2): EDGAR deal filings (8-K 1.01/1.02 with deal language,
        # SC TO-T, SC 14D9, PREM14A/DEFM14A, S-4, 425, Form 10, 13D) for held + bench + data/deal_filings.json watch names; non-fatal
        ok_, out_ = run.sh('2k deal_filings', ['python3', 'deal_filings.py', D], timeout=600)
        try: summary['deal_filings'] = {k: v for k, v in json.loads(out_).items() if k in ('to_read', 'misses')} if ok_ and not dry else None
        except Exception: summary['deal_filings'] = None
        wait_momentum(run, D)  # 2026-11-04: the write can land on the shared mount after the step ends (11-03 lost 21 tilts)
        # 3 combine (one process: it rewrites forecast_log.csv for each name)
        ok, out = run.sh('3 combine', ['python3', 'combine.py', D] + syms, timeout=7200)
        lost = momentum_missing(D, syms)
        if lost:  # a missing file at combine time: wait again and re-run those names once, then flag what is still missing
            wait_momentum(run, D)
            run.sh('3 combine (momentum retry)', ['python3', 'combine.py', D] + lost, timeout=7200)
            lost = momentum_missing(D, lost)
            if lost: run.errors.append(dict(step='3 combine', cmd='momentum tilt', error=f"MOMENTUM TILT MISSING for {' '.join(lost)}: data/momentum.json absent at combine time; re-run python3 nightly.py {D} --after-targets {' '.join(lost)}"))
        for l in out.splitlines():
            if l.startswith('BLOCKED'): run.skipped.append(dict(sym=None, step='3', reason=l[:300]))
        import one_target  # 2026-12-16: one research target (12m) per name: page, engine and the set's stored figure agree at cents
        for e_ in one_target.problems(D): run.errors.append(dict(step='3 one target', cmd=f'python3 one_target.py check {D}', error=e_))
        import sheet_sync  # 2026-12-16: every Sheet holds its current engine: verified workbooks go to the Google Sheets job (RULES 17)
        for e_ in sheet_sync.push(D): run.errors.append(dict(step='3 sheet push', cmd=f'python3 sheet_sync.py push {D}', error=e_))
        for e_ in sheet_sync.problems(D): run.errors.append(dict(step='3 sheet sync', cmd=f'python3 sheet_sync.py check {D}', error=e_))
        if not dry:  # 2026-12-16: errors a review lists are re-checked nightly; a fixed one is flagged before anything lists it again
            import review_errors
            try: summary['review_errors'] = review_errors.problems()
            except Exception as e: summary['review_errors'] = [f'review_errors.py check failed: {type(e).__name__}: {e}']
        joint_and_pages(run, syms, alln, friday, summary)
        # 4f pre-print log (2026-11-17): was a brief-only step and the 11-16 session skipped it, so held NVDA printed 11-17 with no
        # row. Now mechanical, after 3b0 earnings_miss refreshed the calendar; its own audit result goes to the top of model_todo.
        summary['preprint'] = preprint_step(run, D, dry)
    # news page (2c's agents write news.json later; re-run news_page.py after them), Friday calendar
    run.sh('2c news_page', ['python3', 'news_page.py', D])
    # RULES 38: every night (was Fridays only): earnings for every held and covered name, macro dates, then the Catalyst Calendar
    if after is None:
        run.sh('events', ['python3', '../routines/event_flags.py', '--build-only', D])
        run.sh('calendar', ['python3', 'calendar/build_calendar.py', D])
    remarked = [s for s in syms if not dry and wrote(os.path.join(HERE, 'runs', D, s, 'result.json'))]
    summary['names_remarked'] = len(remarked)
    missing_held = [s for s in held if not os.path.exists(os.path.join(HERE, 'runs', D, s, 'result.json'))]
    if missing_held: summary['held_missing_from_page'] = missing_held
    summary['held_news_needed'] = held
    summary['news_args'] = {s: dict(FROM=prev, RESEARCH_DATE=(jload(os.path.join(HERE, 'runs', D, s, 'result.json'), {}) or {}).get('research_as_of')) for s in held}
    for p in ('report.html', 'archive.html', 'news.html', 'calendar/calendar.html'):
        f = os.path.join(HERE, p)
        if os.path.exists(f) and wrote(f): summary['pages'][f] = os.path.getsize(f)
    summary['review_changes'] = review_changes(D, prev) if not dry else []
    cap = jload(os.path.join(HERE, 'data', 'ai_capex.json'), {}) or {}
    todo = [f"2 analyst targets: WebFetch stockanalysis.com forecast pages for the re-marked names (GPRO has none), update data/analyst_targets.json; if any changed: python3 nightly.py {D} --after-targets SYM...",
            f"2c news agents for {', '.join(held)} (agents/news.md, FROM={prev}; RESEARCH_DATE per news_args), verify material items, then python3 news_page.py {D} and publish Held-Name News; also every other driver-model name from python3 ../routines/driver_news.py args {D} (fetch cap 3) and one sector agent (agents/driver_readthrough.md), then NIGHTLY 4e0 driver_news.py check {D}",
            "2d Morgan Stanley: Drive search of the broker folder, broker_digests.py pending/brief/check",
            "4 publish report.html to Price Targets" + (" and archive.html to the archive page (set data/pages.json archive_url)" if (friday or alln) and after is None else "")
            + (", and the dashboard (trades.json changed)" if summary.get('trades_changed_dashboard_synced') else '')]
    dfl = summary.get('deal_filings') or {}
    if dfl.get('to_read') or dfl.get('misses') or (after is None and not dry and summary.get('deal_filings') is None):
        todo.insert(0, '2k deal filings (special situations playbook): ' + ('; '.join(
            (['read ' + ', '.join(dfl['to_read']) + ' (data/deal_filings.json hits): set the playbook type T1..T8; a deal on a held name starts the fast lane (provisional deal_events entry, review at the live quote), one line in the thread naming type, source and tier'] if dfl.get('to_read') else [])
            + ([f"EDGAR fetch failed for {', '.join(m['sym'] for m in dfl['misses'])}: check those names' filings by hand, a miss is not 'nothing filed'"] if dfl.get('misses') else []))
            or 'deal_filings.py failed: check runs/D/nightly_log.txt and scan EDGAR for held and bench names by hand'))
    if cap.get('refresh_after') and cap['refresh_after'] <= D: todo.append(f"2e AI capex refresh due (data/ai_capex.json refresh_after {cap['refresh_after']})")
    if summary['review_changes']: todo.append('3b2 one line in the thread: ' + '; '.join(summary['review_changes']))
    if any('assumed fill' in l.lower() or 'filled' in l.lower() for l in summary.get('limit_orders') or []): todo.append('0b a limit order filled: one line in the thread, ask Kilian to confirm the price')
    if after is None: todo.append(f'4h publish calendar/calendar.html (rebuilt tonight) to the Catalyst Calendar, then python3 calendar/build_calendar.py --published (RULES 38: the morning audit fails without it)')
    todo.append('5b if a held name\'s news is material: re-research it tonight (price-target-agents), then re-run combine..build and republish')
    if summary.get('review_errors'):
        todo.insert(0, 'REVIEW ERRORS TO CLEAR (a review lists these as errors, but they are fixed or their check broke): ' + '; '.join(summary['review_errors']))
    if summary.get('rules_violations'):
        todo.insert(0, 'DO NOT PUBLISH Price Targets: rules_check.py found ' + '; '.join(f"{v['rule']} {v.get('symbol', '')}: {v['why']}" for v in summary['rules_violations'])
                    + '. Fix the cause and rebuild; publish_check.py refuses until it passes.')
    pp = summary.get('preprint')
    if after is None and not retry and not dry:
        if pp is None: pp = summary['preprint'] = dict(ok=False, audit=['4f preprint_log did not run (nightly.py ended before it)'])
        if not pp.get('ok') or pp.get('audit'):
            todo.insert(0, 'PRE-PRINT LOG (4f) PROBLEM, fix before publishing the evening color: ' + '; '.join(pp.get('audit') or []))
        if pp.get('ok') and not pp.get('sec_contact') and pp.get('snapshots'):
            todo.append('4f no SEC contact (env SEC_UA unset): release/slides guide scan skipped (guide_unchecked); Kilian sets SEC_UA in the cloud environment, never type it')
        if pp.get('snapshots') or pp.get('need_ours') or any('guide_unchecked' in w or 'flagged' in w for w in pp.get('warnings') or []):
            todo.append('4f pre-print log ran (snapshots: ' + (', '.join(pp.get('snapshots') or []) or 'none') + '): hand steps per NIGHTLY 4f'
                        + (f" - file our EPS by hand for {', '.join(pp['need_ours'])}" if pp.get('need_ours') else '')
                        + ' - read warnings in summary.preprint (guide_unchecked, perimeter, tax, sell-side for sales rows)')
    summary['model_todo'] = todo
    summary['skipped'], summary['errors'] = run.skipped, run.errors
    summary['nasdaq_chain'] = sorted(set(summary.get('nasdaq_chain', [])) | set(run.nasdaq_chain))
    summary['runtime_s'] = round(time.time() - T0, 1)
    summary['steps'] = run.steps
    if not dry: json.dump(summary, open(os.path.join(HERE, 'runs', D, 'nightly_summary_retry.json' if retry else 'nightly_summary.json'), 'w'), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
