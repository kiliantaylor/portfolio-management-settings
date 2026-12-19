"""Scoped finish for a narrow model fix on a finished round (Kilian 2026-11-30: "for narrow fixes like this you shouldn't be blocked
for completing just the relevant work, fix that"; RULES.md 28). NVDA's cash-tax line was refused over three stale sources and 102
outdated alternatives the change never touched; MRVL hit the same with rules 25 and 23.

  python3 name_update.py fix U SYM BUILD.py [build args]

Runs every finish check on the round before the build script and again after it, then sorts each open finding:
  REFUSES when the finding is new (absent before the build), or when it touches the change: it names a touched row, driver or
          judgment item, cites a touched source, sits on a changed path, or (consensus) its booked figure moved.
  INFO    when it was already open before the build and touches none of that: listed in the finish flags, never a stop.
Touched = what the build changed in supervisor.json (sizing fields written by judgment_check.size are not changes):
  rows      inputs_detail rows, drivers, judgment_alternatives items and cards whose content is new or changed;
  paths     the changed leaf paths under model.reconciled_inputs; an alternative whose patch path overlaps one is touched;
  sources   sources added or edited, plus every source the touched rows, items and cards cite. Each touched source is also
            screened for currency (timeliness.screen) whatever the gate's scope.
Whole-model checks always refuse, as in the full finish: backups (46), one EPS (45), EPS tie-out (29), shared drivers, a
provisional deal, a gate that is not clean. Refused builds are undone in memory (every file of runs/U/SYM restored, new ones
removed); no copy is written. Full updates keep `name_update.py finish`.
Source trace (RULES 7, source_trace.py): every figure in a source the fix adds, or names by URL, or quotes in its docstring is
traced in supervisor.json source_trace to each driver it bears on, changed or with a reason that shows the model's number.
A fix is carried whatever its size, on a finished round too: errors never wait for the next update."""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.path.join(HERE, 'runs')
sys.path.insert(0, HERE)
SIZING = {'research_target', 'fv_effect_pct', 'sized', 'size_error', 'plausibility', 'outputs', 'derived', 'aid', 'sizing', 'base_notes_removed'}
TOP_SKIP = {'judgment_alternatives_sized', 'citation_audit'}
IDK = ('id', 'input', 'item')  # list entries keyed by identity, so a removed-and-appended row diffs as itself


def _strip(x):
    if isinstance(x, dict): return {k: _strip(v) for k, v in x.items() if k not in SIZING}
    if isinstance(x, list): return [_strip(v) for v in x]
    return x


def _ident(v):
    if isinstance(v, dict):
        for k in IDK:
            if v.get(k) is not None: return str(v[k])
    return None


def leaves(x, p=()):
    """{path tuple: leaf value}; list entries with an id / input / item are keyed by it, others by index."""
    out = {}
    if isinstance(x, dict):
        if not x: out[p] = {}
        for k, v in x.items(): out.update(leaves(v, p + (str(k),)))
    elif isinstance(x, list):
        if not x: out[p] = []
        ids = [_ident(v) for v in x]
        keyed = all(ids) and len(set(ids)) == len(ids)
        for j, v in enumerate(x): out.update(leaves(v, p + ((ids[j] if keyed else j),)))
    else: out[p] = x
    return out


def changed_paths(a, b):
    A, B = leaves(a), leaves(b)
    return sorted({k for k in set(A) | set(B) if A.get(k, KeyError) != B.get(k, KeyError)}, key=str)


def patch_tokens(path):
    """'drivers[id=acie].quarters[8:16]' -> ('drivers', 'acie', 'quarters'); slices cover the whole list (coarse on purpose)."""
    out = []
    for seg in str(path).split('.'):
        m = re.fullmatch(r'([^\[\]]+)((?:\[[^\]]+\])*)', seg)
        if not m: return tuple(out + [seg])
        out.append(m.group(1))
        for s in re.findall(r'\[([^\]]+)\]', m.group(2)):
            if ':' in s: return tuple(out)
            out.append(s.split('=', 1)[1] if '=' in s else int(s) if s.lstrip('-').isdigit() else s)
    return tuple(out)


def _overlap(p, q):
    n = min(len(p), len(q)); return n > 0 and tuple(map(str, p[:n])) == tuple(map(str, q[:n]))


def touched(before, after):
    """What the build changed: dict(paths, rows, items, cards, sources, urls, names)."""
    import timeliness
    b, a = _strip(before), _strip(after)
    RIb = (b.get('model') or {}).get('reconciled_inputs') or {}; RIa = (a.get('model') or {}).get('reconciled_inputs') or {}
    paths = changed_paths(RIb, RIa)
    T = dict(paths=paths, rows=set(), drivers=set(), items=set(), cards=set(), sources=set(), urls=set(), top=set())
    by = lambda L, k: {str(x.get(k)): x for x in L or [] if isinstance(x, dict) and x.get(k) is not None}
    for k, key, lab in (('inputs_detail', 'input', 'rows'), ('drivers', 'id', 'drivers')):
        o, n = by(RIb.get(k), key), by(RIa.get(k), key)
        T[lab] = {x for x in set(o) | set(n) if o.get(x) != n.get(x)}
    o, n = by(b.get('judgment_alternatives'), 'item'), by(a.get('judgment_alternatives'), 'item')
    T['items'] = {x for x in set(o) | set(n) if o.get(x) != n.get(x)}
    for x, it in n.items():  # an alternative on a changed path
        if any(_overlap(patch_tokens(pt.get('path')), p) for al in ('alternatives', 'rejected_alternatives') for alt in it.get(al) or []
               for pt in alt.get('patch') or [] if isinstance(pt, dict) for p in paths): T['items'].add(x)
    T['items'] |= {x for x in n if x in T['rows'] | T['drivers']}
    co, cn = b.get('judgment_calls_for_kilian') or [], a.get('judgment_calls_for_kilian') or []
    T['cards'] = {i for i, c in enumerate(cn) if (co[i] if i < len(co) else None) != c or str(c.get('item')) in T['items']}
    T['items'] |= {str(cn[i].get('item')) for i in T['cards'] if cn[i].get('item')}
    so, sn = b.get('sources') or [], a.get('sources') or []
    T['sources'] = {i + 1 for i, x in enumerate(sn) if (so[i] if i < len(so) else None) != x}
    T['top'] = {k for k in set(a) | set(b) if k not in TOP_SKIP | {'model', 'sources', 'judgment_alternatives', 'judgment_calls_for_kilian'} and a.get(k) != b.get(k)}
    T['top'] |= {k for k in set((a.get('model') or {})) | set((b.get('model') or {})) if k != 'reconciled_inputs'
                 and (a.get('model') or {}).get(k) != (b.get('model') or {}).get(k)}
    cite = [x for x in RIa.get('inputs_detail') or [] if str(x.get('input')) in T['rows']]
    cite += [x for x in RIa.get('drivers') or [] if str(x.get('id')) in T['drivers']]
    cite += [n[x] for x in T['items'] if x in n] + [cn[i] for i in T['cards']]
    LA = leaves(RIa); pre = {p[:3] for p in paths if p and p[0] not in ('inputs_detail', 'drivers')}
    cite += [v for k, v in LA.items() if k[:3] in pre]  # the changed branch only (driver_build.quarters.X), not all of driver_build
    if cite: T['sources'] |= {i for i in timeliness.cited_ids(cite) if 1 <= i <= len(sn)}
    T['urls'] = {sn[i - 1].get('url') for i in T['sources'] if sn[i - 1].get('url')}
    T['names'] = T['rows'] | T['drivers'] | T['items'] | {'.'.join(map(str, p[:3])) for p in paths}
    return T


def summary(T):
    return dict(paths=['.'.join(map(str, p)) for p in T['paths']][:40], n_paths=len(T['paths']), rows=sorted(T['rows']), drivers=sorted(T['drivers']),
                items=sorted(T['items']), cards=sorted(T['cards']), sources=sorted(T['sources']), top=sorted(T['top']))


def _exit_lines(fn, *a):
    """A refuse() that sys.exits -> its finding lines (the indented ones), else []."""
    try: fn(*a)
    except SystemExit as e:
        L = [l.strip() for l in str(e.code or '').splitlines() if l.startswith('  ')]
        return L or [str(e.code)[:300]]
    return []


def findings(U, s):
    """Every scoped check's open findings: dict(check, key, text, hay, urls, srcs, value)."""
    import timeliness, speaker, judgment_check, consensus_gap, forecast_lint, run_digest
    rd = f'{RUNS}/{U}/{s}'; S = json.load(open(f'{rd}/supervisor.json')); src = S.get('sources') or []
    url = lambda i: (src[i - 1].get('url') if isinstance(i, int) and 1 <= i <= len(src) else None)
    F = []
    def add(check, key, text, hay='', urls=(), srcs=(), value=None):
        F.append(dict(check=check, key=f'{check}|{key}', text=text, hay=str(hay), urls={u for u in urls if u}, srcs=set(srcs), value=value))
    for f in forecast_lint.round_fail(U, s):
        add('forecast_lint (RULES 7/7)', f['key'], f"[{f['rule']}] {f['where']}: {f['why']}", f"{f['where']} {f.get('sentence') or ''}",
            srcs=run_digest.src_ids(f.get('sentence') or ''), value=f.get('value'))
    for f in consensus_gap.round_fail(U, s, step='finish'):
        add('consensus_gap (RULES 25)', f['key'], f"[{f['rule']}] {f['where']}: {f['why']}", f['where'], value=f.get('value'))
    for r in timeliness.gate_check(rd):
        add('timeliness (RULES 14)', f"{r['origin']}|{r['source_url']}", f"[{r['result']}] {r['item']}: {r['value']}; {r['page_shows']}", r['item'], urls=[r['source_url']])
    for f in speaker.check_set(S, src):
        add('speaker (RULES 15)', f"set|{url(f['src'])}|{f.get('where')}|{f.get('figure')}|{f['result']}",
            f"[{f['result']}] src {f['src']} {f['title'][:100]} | {f.get('where') or ''} {f.get('figure') or ''}: {f['why']}", f.get('where') or '',
            urls=[url(f['src'])], srcs=[f['src']])
    for l in _exit_lines(speaker.refuse, U, s, 'finish'):
        add('speaker (RULES 15)', f'gate|{re.sub(r"[0-9.,]+%?", "#", l)}', l, l, urls=re.findall(r'https?://\S+', l), srcs=run_digest.src_ids(l))
    cards = S.get('judgment_calls_for_kilian') or []
    for v in judgment_check.check(U, s, S, lint=False):  # forecast_lint ran above, scoped
        w = str(v['where']); m = re.match(r'card (\d+)', w)
        hay = w + (' ' + str(cards[int(m.group(1))].get('item') or '') if m and int(m.group(1)) < len(cards) else '')
        add('judgment_check (RULES 4/24i)', f"{v['rule']}|{w}", f"[{v['rule']}] {w}: {v['why']}", hay, srcs=run_digest.src_ids(v['why']))
    return F


def _hit(names, hay):
    return any(re.search(r'(?<![\w.])' + re.escape(n) + r'(?![\w])', hay) for n in names if n)


def classify(before, after, T):
    """(refuse, info): new findings and findings on what the change touched refuse; the rest were open before and are info."""
    B = {f['key']: f for f in before}; R, I = [], []
    for f in after:
        b = B.get(f['key']); why = None
        if b is None: why = 'new with this change'
        elif f['urls'] & T['urls'] or f['srcs'] & T['sources']: why = 'cites a touched source'
        elif _hit(T['names'], f['hay']): why = 'on a touched row, driver, item or path'
        elif f['value'] != b['value']: why = 'its figure moved with this change'
        elif f['check'].startswith('consensus_gap') and any(p[:1] == ('reference',) and len(p) > 1 and str(p[1]).startswith('consensus') for p in T['paths']):
            why = 'the change edits the consensus rows'
        (R if why else I).append(dict(f, why=why))
    return R, I


def touched_source_flags(U, s, T):
    """Every touched source screened for currency, whatever the gate's scope (a consensus page added by the fix too)."""
    import timeliness, datetime
    S = json.load(open(f'{RUNS}/{U}/{s}/supervisor.json')); src = S.get('sources') or []; d = datetime.date.today().isoformat(); out = []
    for i in sorted(T['sources']):
        f = timeliness.screen(src[i - 1], d, src)
        if f: out.append(dict(check='timeliness (RULES 14)', key=f'touched|{i}', text=f"[{f['result']}] src {i} {str(f.get('title'))[:100]}: published {f.get('published')}, {f['kind']}",
                              hay='', urls={src[i - 1].get('url')}, srcs={i}, value=None, why='a touched source'))
    return out


def _snap(rd):
    out = {}
    for r, _, fs in os.walk(rd):
        for f in fs:
            p = os.path.join(r, f); out[p] = open(p, 'rb').read()
    return out


def _restore(rd, snap):
    for r, _, fs in os.walk(rd):
        for f in fs:
            p = os.path.join(r, f)
            if p not in snap: os.remove(p)
    for p, b in snap.items():
        if not os.path.exists(p) or open(p, 'rb').read() != b:
            os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(b)


# RULES 28: lists early the refusals the scoped finish of a fix would make; it refuses nothing of its own
def preview(U, s, build, args=()):
    """Every refusal a fix would meet before the engine runs (2026-12-16, INTC 11-24: the pick re-check passed three builds that
    this step then refused 38 times; nothing ran these checks before the fix). Applies the build, classifies like run(), and
    ALWAYS restores the round. Returns (refusal lines, open-before count, md5 of supervisor.json as the build left it)."""
    import hashlib
    rd = f'{RUNS}/{U}/{s}'; snap = _snap(rd)
    def undo(msg): raise SystemExit(msg)
    try:
        try: R, I, T, S0, S1, v0 = _classified(U, s, build, args, undo)
        except SystemExit as e: return [f'REFUSED before classifying: {str(e.code)[:1500]}'], 0, None
        md5 = hashlib.md5(open(f'{rd}/supervisor.json', 'rb').read()).hexdigest()
        return [f"{f['check']} ({f.get('why', '')}): {f['text'][:400]}" for f in R], len(I), md5
    finally:
        _restore(rd, snap)


def run(U, s, build, args=(), whole=None):
    """Snapshot (memory), findings before, run the build, size, findings after, classify. Refusal restores the round and exits.
    whole(U, s): the whole-model checks (name_update._whole_model_checks), run on the fixed set; a refusal undoes the build too.
    Returns (touched summary, info lines, before-fix model value, tie-out result)."""
    rd = f'{RUNS}/{U}/{s}'; snap = _snap(rd)
    def undo(msg):
        _restore(rd, snap); sys.exit(msg + f'\nThe build was undone: runs/{U}/{s} is as it was before the fix.')
    R, I, T, S0, S1, v0 = _classified(U, s, build, args, undo, snap)
    print(json.dumps(dict(touched=summary(T), refused=len(R), info=len(I)), indent=1))
    if R:
        undo(f'REFUSED (scoped finish, RULES.md 28): {s} {U}: {len(R)} problem(s) on what this fix touches or adds:\n'
             + '\n'.join(f"  {f['check']} ({f['why']}): {f['text'][:400]}" for f in R)
             + '\nFix them in the build (they touch the change, so no override exists; Kilian 2026-11-25: "there is absolutely no bypass permitted").')
    tie = None
    if whole:
        try: tie = whole(U, s)
        except SystemExit as e: undo(str(e.code))
    info =[f"OPEN BEFORE THIS FIX (info, untouched by it; RULES 28): {f['check']}: {f['text'][:300]}" for f in I]
    return summary(T), info, v0, tie


def _classified(U, s, build, args, undo, snap=None):
    """Apply the build and classify every scoped finding: (refused, open before, touched, S0, S1, model value before)."""
    import subprocess, judgment_check
    rd = f'{RUNS}/{U}/{s}'; sp = f'{rd}/supervisor.json'
    ca = f'{rd}/citation_audit.json'
    if not (os.path.exists(ca) and json.load(open(ca)).get('clean') is True): sys.exit(f'{s}: {ca} missing or not clean: a fix applies to a gated round')
    if not os.path.exists(build): sys.exit(f'no build script {build}')
    S0 = json.load(open(sp))
    v0 = (json.load(open(f'{rd}/model_engine.json')) if os.path.exists(f'{rd}/model_engine.json') else {}).get('model_fair_value')
    F0 = findings(U, s)
    r = subprocess.run([sys.executable, os.path.abspath(build), *args], cwd=os.path.dirname(os.path.abspath(build)), capture_output=True, text=True,
                       env=dict(os.environ, SCOPED_FINISH_ROUND=f'{U}/{s}'))  # judgment_check.size: forecast check scoped here, not whole-round
    print(r.stdout[-2000:], r.stderr[-800:], sep='')
    if r.returncode: undo(f'{s}: build {build} failed (exit {r.returncode})')
    import derived_sync  # 2026-12-10 (NVDA fcf_conv): engine-derived drivers follow the fixed set, so a fix that moves revenue carries them
    for l_ in derived_sync.run(U, s): print(l_)
    S1 = json.load(open(sp)); T = touched(S0, S1)
    if not (T['paths'] or T['rows'] or T['drivers'] or T['items'] or T['cards'] or T['sources'] or T['top']): undo(f'{s}: the build changed nothing in {sp}')
    import forecast_lint  # RULES 7 (Kilian 2026-12-14, CRDO exempt share): a build that fits a path passes only on a clean forecast check
    fh = forecast_lint.fit_hits(open(os.path.abspath(build)).read())
    if fh:
        F = forecast_lint.round_fail(U, s)
        if F: undo(f'REFUSED (scoped finish, RULES 7): {s} {U}: build {os.path.basename(build)} fits a path ({", ".join(fh)}) and the round has '
                   f'{len(F)} forecast failure(s); a fitted path passes only when the whole forecast check is clean:\n{forecast_lint._fail_lines(F)}')
    os.environ['SCOPED_FINISH_ROUND'] = f'{U}/{s}'
    try: judgment_check.size(U, s)  # sizes on the fixed set; a size the change pushed over 5% shows as a new finding
    finally: os.environ.pop('SCOPED_FINISH_ROUND', None)
    R, I = classify(F0, findings(U, s), T)
    seen = {u for f in R for u in f['urls']}; R += [f for f in touched_source_flags(U, s, T) if not f['urls'] & seen]
    import source_trace  # RULES 7 (Kilian 2026-12-08, T: release cited for adds, its fiber ARPU figure never traced to hi_arpu)
    R += [dict(check='source_trace (RULES 7)', key=f'trace|{l}', text=l, hay='', urls=set(), srcs=set(), value=None, why='a source this fix adds or cites')
          for l in source_trace.fix_findings(U, s, S0, S1, build, T)]
    import relative_dates  # RULES 47 (Kilian 2026-12-10: INTC gatefix_1209 rewrote 'H2 2027' to '(no date given)'): a fix never drops a resolved date
    R += [dict(check='relative_dates (RULES 47)', key=f'reldate|{l}', text=l, hay='', urls=set(), srcs=set(), value=None, why='a resolved date this fix removed')
          for l in relative_dates.fix_findings(S0, S1)]
    return R, I, T, S0, S1, v0
