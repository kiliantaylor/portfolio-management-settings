"""Rows changed after the citation gate are re-checked against their sources before finish (RULES 49). Kilian 2026-12-10, INTC:
"you cannot make mistakes like getting something as basic as what next year is wrong. identify why this happened and don't let
it happen again"; "why has this only come up now? this information was all available at the last run".

Why it happened: Kilian's card picks are applied after the last gate round (name_update.py: picks never trigger a round), and
finish checked only that citation_audit.json was clean. INTC 11-24: the pick "Median of revised five 36.0B / 41.0B" set the DCAI
FY2027/FY2028 totals; FY2028 was spread on a template quarter shape, so Q1 FY2028 fell to 9,688.8 from Q4 FY2027's 10,100 while
the gated text dated the +40% substrate capacity and Oregon Intel 3 to H2 2027 (gate/values_r3.json held the gated ramp, 11,330.4).
Nothing compared the picked path with those dated statements until the 12-09 gate flagged the shape.

What it checks, for every driver / constant series whose forecast quarters differ from the set the LAST gate round saw
(gate/supervisor_rN.json, saved by name_update.py gate): picks, gate-fix edits after the last round, any hand edit.
  pick-dated-contradiction  a dated statement in the row's gated or current text, or in the title of a source the row cites
                            (period written absolutely: "H2 2027", "back half of 2027", "Q1 FY28", "2027"), says the row steps up
                            (capacity, ramp, lands, production, launch, adds, growth ...) or down (hit, headwind, decline, roll-off,
                            expiry ...) in that period, and the changed path now moves the other way in a quarter from the
                            period's start to two quarters after its end (the usual output lag), where the gated path did not.
  pick-date-dropped         a period written in the gated text of any model row is gone from the same passage now, or the
                            passage now says "no date given" / "undated" (RULES 47: a fix never deletes a resolved date).
  pick-recheck-missing      a changed row has no checker result for its current values: run `brief`, give
                            gate/brief_pick_check.md to ONE checker agent, then `record`.
  pick-recheck-failed       the checker found the changed row contradicts or is not supported by its sources.
A hit is never fixed silently: it goes to Kilian as a decision card (RULES 4) in supervisor.json judgment_calls_for_kilian with
`"pick_check": "<hit id>"`; once he decides it (status decided, card_id cmsg_...) that hit is closed. A hit id carries the row's
values hash, so a path changed again is checked again. No override.
Not a choice for Kilian (2026-12-14 CRDO, "WHY IS IT A CARD THEN STOP DOING THIS"): when the fix is rebuilt from filed data (the pick
is the booked option citing a 10-Q/10-K/8-K source) or is a sized sweep booking its middle option, and no option moves the research target (12m) by more
than 5% (judgment_check.CARD_PCT) and none is a method change, the thread closes the hit itself with `close` and tells Kilian in
one plain-English line what it booked and why. Bigger moves and method changes stay cards.

Where it runs: name_update.py finish and fix (_finish_tail) refuse; name_update.py gate round >= 2 refuses pick-date-dropped
against the previous round's snapshot (a gate fix cannot answer a not_found by deleting a date); routines/nightly_audit.py sweeps
every name's newest gated round (`sweep`); thread-guard pick_check_guard.py refuses gate_accept.py accept / name_update.py
finish|fix in a thread while `check` fails.

    python3 pick_check.py check U SYM      problems (exit 1 if any)
    python3 pick_check.py brief U SYM      writes runs/U/SYM/gate/brief_pick_check.md for one checker agent
    python3 pick_check.py record U SYM FILE  checker output {"rows": [{"row", "verdict": supported|contradicts|unsupported,
                                           "statement", "source", "period", "why", "refutes": [{"hit": "<id>", "why"}]}]}
                                           -> gate/pick_check.json; a supported row that refutes a pick-dated-contradiction id
                                           by name closes that hit without a card (RULES 51, Kilian 2026-12-10 ABT)
    python3 pick_check.py close U SYM N --basis filed|sweep --pick LABEL --why EVIDENCE
                                           thread closes card N's re-check hit (no card) and prints Kilian's one line
    python3 pick_check.py sweep [--json]   every name's newest gated round -> data/pick_check_sweep.json"""
import datetime as dt, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
EPS = 0.005   # a quarter-on-quarter move under 0.5% is flat (rounding of a spread path), not a direction
LAG_Q = 2     # quarters after a dated period an event may still show up in the row (wafer-to-product, install-to-revenue)
VERDICTS = ('supported', 'contradicts', 'unsupported')
TEXT_KEYS = ('source', 'derivation', 'quarter_derivation', 'why', 'flag')
UP = re.compile(r"\b(?:capacity|ramp\w*|steps?\s+up|stepping\s+up|step|adds?|added|adding|lands?|landing|comes?\s+online|online|in\s+(?:the\s+)?production|"
                r"production|launch\w*|start\w*|begins?|expan\w*|grow\w*|growth|higher|increase\w*|accelerat\w*|recover\w*|rebound\w*|"
                r"new\s+(?:fab|plant|line|capacity|contract|product)|constraints?\s+(?:end|ease)\w*|supply\s+(?:eases|improves|loosens))\b", re.I)
DOWN = re.compile(r"\b(?:hit|headwinds?|declin\w*|loss|lost|roll(?:s|ing)?[- ]off|expir\w*|cut\w*|shut\w*|moratorium|lower|decreas\w*|drops?|"
                  r"falls?|falling|weak\w*|slow\w*|wind[- ]?down|exit\w*|destock\w*)\b", re.I)
SRCNAME = re.compile(r"\s*(?:earnings\s+)?(?:call|earnings|results|transcript|release|letter|10-[KQ]|conference|presentation|report|guid)", re.I)
PREP = {'in', 'from', 'by', 'until', 'through', 'of', 'the', 'during', 'into', 'at', 'for', 'to', 'since', 'before', 'after', 'end', 'early', 'late', 'mid'}
MAX_SPAN = 200  # days: a half-year or a quarter ('H2 2027', 'back half of 2027', 'Q1 FY28', 'late 2027'); a full year is a level
SHARE_BY = re.compile(r"\d+(?:\.\d+)?\s?%\s+of\s+[^.;,()]{0,60}?\b(?:by|in|from|through)\s+$", re.I)
CONSTR_END = re.compile(r"\bconstraints?\s+(?:end|ease)\w*", re.I)


def J(p): return json.load(open(p))


def _RI(S): return ((S or {}).get('model') or {}).get('reconciled_inputs') or {}


def _h(v): return hashlib.sha1(json.dumps([round(float(x), 6) for x in v]).encode()).hexdigest()[:10]


def last_gated(rd):
    """(n, supervisor dict) of the newest gate/supervisor_rN.json, or (None, None)."""
    gd = os.path.join(rd, 'gate'); ns = []
    for f in (os.listdir(gd) if os.path.isdir(gd) else []):
        m = re.fullmatch(r'supervisor_r(\d+)\.json', f)
        if m: ns.append(int(m.group(1)))
    if not ns: return None, None
    n = max(ns)
    try: return n, J(os.path.join(gd, f'supervisor_r{n}.json'))
    except (OSError, ValueError): return n, None


def _rows(RI):
    """{key: dict(id, labels, values, actual, texts)} for driver and constant series with a numeric quarter path."""
    import carry_trace as CT
    S = CT.series(RI); out = {}
    ds = RI.get('drivers') or []; byid = {str(d.get('id')): d for d in (ds.values() if isinstance(ds, dict) else ds) if isinstance(d, dict)}
    cn = ((RI.get('driver_build') or {}).get('constants_note') or {})
    for k, v in S.items():
        if v['kind'] not in ('driver', 'constant'): continue
        src = byid.get(v['id']) if v['kind'] == 'driver' else (cn.get(v['id']) if isinstance(cn, dict) else None)
        tx = {t: src.get(t) for t in TEXT_KEYS if isinstance(src, dict) and isinstance(src.get(t), str)}
        ids = [str(x) for x in (src or {}).get('source_ids') or []] if isinstance(src, dict) else []
        out[k] = dict(id=v['id'], labels=list(v['labels']), values=list(v['values']), actual=int(v['actual']), texts=tx, source_ids=ids)
    return out


def changed(S0, S1):
    """[(key, row0, row1)]: rows whose forecast quarters (index >= actual) differ between the gated and the current set."""
    R0, R1 = _rows(_RI(S0)), _rows(_RI(S1)); out = []
    for k, r1 in R1.items():
        r0 = R0.get(k)
        if r0 is None: out.append((k, None, r1)); continue
        a = r1['actual']; v0, v1 = r0['values'], r1['values']
        if len(v0) != len(v1) or r0['labels'] != r1['labels'] or any(x != y for x, y in zip(v0[a:], v1[a:])):
            out.append((k, r0, r1))
    return out


def _current(t):
    import relative_dates as R
    return R._current(t or '')


def _clauses(t):
    """Clauses of t: split at ; and at ', ' / ' and ' / ' but ' joins, so one dated event reads with its own verbs."""
    for s in re.split(r';|\.\s+(?=[A-Z(\[])', t):
        for c in re.split(r',\s+(?:but|while|whereas)\s+|\s+but\s+|\s+while\s+', s):
            if c.strip(): yield c.strip()


def _cites(texts, ids, sources):
    """Titles of the sources the row cites ([src N], source_ids)."""
    import relative_dates as R
    n = set()
    for t in texts:
        for g in R.SRC_RE.findall(t or ''):
            for a, b in re.findall(r'(\d+)(?:\s*[-–]\s*(\d+))?', g):
                n |= set(range(int(a), int(b) + 1)) if b and int(b) >= int(a) and int(b) - int(a) < 20 else {int(a)}
    for x in ids:
        if str(x).isdigit(): n.add(int(x))
    return [(f'src {j}', str(sources[j - 1].get('title') or '')) for j in sorted(n) if sources and 0 < j <= len(sources) and isinstance(sources[j - 1], dict)]


def statements(texts, C):
    """[(direction +1/-1, period label, (start, end), clause)] dated directional statements in texts (history parts skipped)."""
    import relative_dates as R
    out = []
    for t in texts:
        for c in _clauses(_current(t)):
            ps = []
            for m in R.PER.finditer(c):
                if SRCNAME.match(c[m.end():]): continue  # 'Q3 2026 call', 'Q2 FY27 results': names a source, not an event's period
                if SHARE_BY.search(c[max(0, m.start() - 80):m.start()]): continue  # '~80% of US AF ablation revenue by mid-2026' dates a mix share, not a step (ABT 2026-12-10)
                p = R.period(m, C)
                if p and p[1] and (p[1][1] - p[1][0]).days <= MAX_SPAN: ps.append(p)  # a whole year states a level, not quarter timing
            if not ps: continue
            if CONSTR_END.search(c): up, dn = True, False
            else: up, dn = bool(UP.search(c)), bool(DOWN.search(c))
            if up == dn: continue  # no verb, or both ways: not a direction
            for lab, w in ps: out.append((1 if up else -1, lab, w, c[:240]))
    return out


def _qwin(C, label):
    m = re.match(r'Q([1-4])\s*FY\s*(\d{4})', str(label))
    return C.fq(int(m.group(2)), int(m.group(1))) if m else None


def _f(x): return f'{x:,.1f}' if abs(x) >= 100 else f'{x:.4g}'


def _dir(a, b):
    if a is None or b is None or a == 0: return 0
    g = b / a - 1
    return 1 if g > EPS else (-1 if g < -EPS else 0)


def _sdir(v, i, L=None, a=0):
    """Direction of quarter i net of the row's FILED seasonality (ABT 2026-12-10: filed EP rises every Q4 -> Q1, Q4 FY2025 730 to Q1
    FY2026 788, so a raw Q1 rise against a dated slowdown was flagged though y/y growth slowed). The raw q/q direction is dropped
    only when a reported transition into the same fiscal quarter moved the same way AND y/y growth does not move with it; with no
    filed transition of that kind (INTC 11-24: four reported quarters, no Q4 -> Q1), the raw direction stands."""
    raw = _dir(v[i - 1], v[i])
    if not raw or i < 5 or not L or not all(isinstance(v[j], (int, float)) and v[j] for j in (i - 5, i - 4)): return raw
    qn = lambda k: (re.match(r'Q([1-4])', str(L[k])) or [None, None])[1]
    filed = [k for k in range(1, min(a, len(v))) if qn(k) == qn(i) and _dir(v[k - 1], v[k]) == raw]
    if not filed: return raw
    g1, g0 = v[i] / v[i - 4], v[i - 1] / v[i - 5]
    yoy = 1 if g1 - g0 > EPS else (-1 if g1 - g0 < -EPS else 0)
    return raw if yoy == raw else 0


def contradictions(key, r0, r1, C, sources):
    """pick-dated-contradiction hits for one changed row."""
    if r0 is None: return []
    tx = [t for r in (r0, r1) for t in r['texts'].values()]
    st = statements(tx + [t for _, t in _cites(tx, r1['source_ids'], sources)], C)
    if not st: return []
    a, L, v0, v1 = r1['actual'], r1['labels'], r0['values'], r1['values']
    hits, seen = [], set()
    for i in range(max(a, 1), len(L)):
        w = _qwin(C, L[i])
        if not w: continue
        r0, r1 = _dir(v0[i - 1], v0[i]), _dir(v1[i - 1], v1[i])
        if r1 == r0: continue  # the raw move did not change (COHR dc_capture 2026-12-10: seasonality may only drop hits, never add one)
        d0, d1 = r0, _sdir(v1, i, L, a)
        if d1 == d0: continue
        for sgn, lab, pw, cl in st:
            ext = _qwin_after(C, pw[1], LAG_Q)
            if not (w[1] >= pw[0] and w[0] <= ext): continue
            if d1 == -sgn and d0 != -sgn:
                if i in seen: continue  # one hit per quarter: its first dated statement is named
                seen.add(i)
                hits.append(dict(rule='pick-dated-contradiction', row=key, quarter=L[i], period=lab, statement=cl,
                                 gated=[round(v0[i - 1], 4), round(v0[i], 4)], now=[round(v1[i - 1], 4), round(v1[i], 4)],
                                 detail=f"{key} {L[i]}: {'falls' if d1 < 0 else 'rises'} {_f(v1[i - 1])} -> {_f(v1[i])} (gated "
                                        f"{_f(v0[i - 1])} -> {_f(v0[i])}) against a dated {'step up' if sgn > 0 else 'step down'} in "
                                        f"{lab}: \"{cl[:160]}\""))
    return hits


def _qwin_after(C, d, n):
    i = C.qi(d)
    if i is None:
        for j, r in enumerate(C.q):
            if r[2] > d: i = j - 1; break
    if i is None: return d
    return C.q[min(i + n, len(C.q) - 1)][3]


def _passages(RI):
    """[(where, text)] every model text, plus driver source fields, current parts only."""
    import relative_dates as R
    t = list(R._model_texts(RI))
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if isinstance(d, dict) and isinstance(d.get('source'), str): t.append((f"driver {d.get('id')} source", d['source']))
    return [(w, _current(x)) for w, x in t]


def _norm(s): return re.sub(r'\s+', ' ', re.sub(r'[^\w%$.]+', ' ', s.lower())).strip()


def dropped(S0, S1):
    """pick-date-dropped hits: a period in a gated passage is gone from the same passage now (the words before it are still there
    and no period follows them), or the passage newly says 'no date given' / 'undated'."""
    import relative_dates as R
    P0, P1 = dict(_passages(_RI(S0))), dict(_passages(_RI(S1))); hits = []; seen = set()
    for w, t0 in P0.items():
        t1 = P1.get(w)
        if not t1 or t1 == t0: continue
        n1 = _norm(t1)
        if R.NODATE.search(t1) and not R.NODATE.search(t0):
            m = R.NODATE.search(t1)
            hits.append(dict(rule='pick-date-dropped', row=w, detail=f"{w}: now says '{m.group(0)}' where the gated text had none: "
                                                                     f"\"...{t1[max(0, m.start() - 120):m.end() + 20]}...\""))
            continue
        for m in R.PER.finditer(t0):
            if not R.period(m, R.Cal(_RI(S0))): continue
            pre = _norm(t0[max(0, m.start() - 80):m.start()]).split(' ')
            while pre and pre[-1] in PREP: pre.pop()  # 'mostly in H2 2027' -> 'mostly': the preposition goes with the date
            pre = pre[-5:]
            if len(pre) < 4: continue
            ctx = ' '.join(pre)
            post = [x for x in _norm(t0[m.end():m.end() + 80]).split(' ') if x][:4]
            if len(post) < 3: continue
            # a deletion: the words before and after the date both survive, next to each other (at most a few words between)
            pat = re.compile(re.escape(ctx) + r'((?: \S+){0,4}?) ' + re.escape(' '.join(post)))
            bare = lambda n: sum(1 for x in pat.finditer(n) if not R.PER.search(x.group(1) or ''))
            dated = lambda n: sum(1 for x in pat.finditer(n) if R.PER.search(x.group(1) or ''))
            n0 = _norm(t0)  # a deletion: this dated wording lost an occurrence and the undated one gained it (not a new summary line)
            if not (bare(n1) > bare(n0) and dated(n1) < dated(n0)): continue
            key = (m.group(0).strip(), ctx)
            if key in seen: continue  # the same passage mirrored (driver derivation and inputs_detail)
            seen.add(key)
            hits.append(dict(rule='pick-date-dropped', row=w, detail=f"{w}: '{m.group(0).strip()}' between \"{ctx}\" and \"{' '.join(post)}\" in the gated text is gone now"))
    return hits


def hit_id(h, rows):
    r = rows.get(h['row']); v = _h(r['values']) if r else 'text'
    return f"{h['rule']}|{h['row']}|{h.get('quarter') or ''}|{v}"


def _decided(S1):
    return {str(c.get('pick_check')) for c in S1.get('judgment_calls_for_kilian') or []
            if isinstance(c, dict) and c.get('pick_check') and c.get('status') == 'decided' and str(c.get('card_id') or '').startswith('cmsg_')}


REFUTE_MIN = 40


def refuted(PR, h, i, rows):
    """RULES 51 (Kilian 2026-12-10, ABT "again why are you carding me this"): a code hit closes without a card when the one checker,
    ruling the row's CURRENT values supported, refuted this hit id by name with its reason (record: "refutes": [{"hit", "why"}])."""
    g = PR.get(h['row']) or {}; r = rows.get(h['row'])
    if not r or g.get('hash') != _h(r['values']) or g.get('verdict') != 'supported': return False
    return any(isinstance(x, dict) and x.get('hit') == i and len(str(x.get('why') or '').strip()) >= REFUTE_MIN for x in g.get('refutes') or [])


def problems(U, s, recheck=True):
    """[(hit id, message)] open problems for runs/U/SYM; [] when no gate round snapshot exists (nothing gated yet)."""
    import relative_dates as R
    rd = os.path.join(RUNS, U, s); n, S0 = last_gated(rd)
    if S0 is None: return []
    S1 = J(os.path.join(rd, 'supervisor.json')); C = R.Cal(_RI(S1)); src = S1.get('sources') or []
    ch = changed(S0, S1); rows = _rows(_RI(S1)); done = _decided(S1); out = []
    hits = dropped(S0, S1)
    for k, r0, r1 in ch: hits += contradictions(k, r0, r1, C, src)
    pc0 = os.path.join(rd, 'gate', 'pick_check.json'); PR = (J(pc0).get('rows') or {}) if os.path.exists(pc0) else {}
    for h in hits:
        i = hit_id(h, rows)
        if i in done or refuted(PR, h, i, rows): continue
        out.append((i, f"{h['rule']} (RULES 49): {h['detail']}"))
    if recheck and ch:
        pc = os.path.join(rd, 'gate', 'pick_check.json'); P = J(pc).get('rows', {}) if os.path.exists(pc) else {}
        for k, r0, r1 in ch:
            got = P.get(k); hv = _h(r1['values'])
            if not got or got.get('hash') != hv:
                i = f'pick-recheck-missing|{k}|{hv}'
                out.append((i, f"pick-recheck-missing (RULES 49): {k} changed after gate round {n} and has no checker result for its "
                               f"current values: python3 {HERE}/pick_check.py brief {U} {s}, one checker agent on gate/brief_pick_check.md, "
                               f"then python3 {HERE}/pick_check.py record {U} {s} FILE"))
            elif got.get('verdict') != 'supported':
                i = f"pick-recheck-failed|{k}|{hv}"
                if i not in done:
                    out.append((i, f"pick-recheck-failed (RULES 49): the checker found {k} {got.get('verdict')}: {got.get('why', '')[:300]} "
                                   f"(statement: \"{str(got.get('statement') or '')[:160]}\", {got.get('source') or ''})"))
    return out


def refuse(U, s, step):
    P = problems(U, s)
    if not P: return
    sys.exit(f'REFUSED (RULES 49, pick_check.py) {s} {U} {step}: {len(P)} row(s) changed after the last gate round are not re-checked '
             'against their sources, or contradict them:\n- ' + '\n- '.join(m for _, m in P) +
             '\nNever fix a contradiction silently: card it to Kilian (RULES 4) as a judgment_calls_for_kilian entry with '
             '"pick_check": "<id>" (ids: python3 ' + f'{HERE}/pick_check.py check {U} {s}); his decision closes it, unless it is no choice for him: a '
             f'fix rebuilt from filed data, or a sized sweep booking its middle, with no option over 5% and no method change, is closed by the '
             f'thread (python3 {HERE}/pick_check.py close {U} {s} N --basis filed|sweep --pick LABEL --why EVIDENCE) and Kilian gets its one '
             'plain-English line, no card (Kilian 2026-12-14). A card whose options all move '
             f'the research target (12m) under 0.5% is not carded (RULES 51): python3 {HERE}/zero_move.py trace {U} {s}, fix the model if the '
             f'change does not carry through, else zero_move.py decide closes the hit. No override.')



# ------------------------------------------------------------------------------------------------ thread-closed hits
# Kilian 2026-12-14, CRDO exempt-share card rebuilt from three filed 10-Q quarters: "WHY IS IT A CARD THEN STOP DOING THIS".
# A re-check hit the thread fixed on filed data, or sized as a sweep that books its evidence-based middle, is not a choice for
# Kilian: the thread closes it and tells him in one plain-English line what was booked and why. Real choices stay cards: an option
# moving the research target (12m) by more than judgment_check.CARD_PCT (his 5% line), a method change, a hit not re-checked.
STANDING_1214 = 'cmsg_01HdhANNPxz1f5xqDwR22cfLEDGpcsS7hRh7ysePB1dZ6u'  # Kilian 2026-12-14 "WHY IS IT A CARD THEN STOP DOING THIS"
FILED = re.compile(r'\b(?:10-[KQ]|8-K|20-F|6-K|40-F|S-1|DEF 14A)\b|sec\.gov/', re.I)
METHOD = re.compile(r'\bmethod\b|\bmethodology\b', re.I)
SRC = re.compile(r'\bsrcs?\.?\s*#?(\d+)', re.I)
WHY_MIN = 30


def _src_ids(o):
    t = ' '.join(str(x) for x in (o.get('sources') or [])) + ' ' + str(o.get('reasoning') or '')
    return sorted({int(m) for m in SRC.findall(t)})


def filed_sources(o, sources):
    """1-based source numbers an option cites that are SEC filings (form named in the title, kind filing, or a sec.gov url)."""
    out = []
    for n in _src_ids(o):
        if 1 <= n <= len(sources):
            x = sources[n - 1] or {}
            if str(x.get('kind') or '').lower() == 'filing' or FILED.search(f"{x.get('title') or ''} {x.get('url') or ''}"): out.append(n)
    return out


def closable(c, basis, pick, sources, open_ids):
    """'' when the thread may close card c on `basis` booking `pick`, else the reason it stays a card."""
    try: import judgment_check as JC; card_pct = JC.CARD_PCT
    except Exception: card_pct = 5.0
    if basis not in ('filed', 'sweep'): return f'--basis must be filed or sweep, not {basis}'
    if not c.get('pick_check'): return 'the card names no pick_check hit'
    if c['pick_check'] not in open_ids:
        return f"its pick_check {c['pick_check']} is not an open re-check hit of the current values (python3 {HERE}/pick_check.py check U SYM lists them)"
    if str(c['pick_check']).startswith('pick-recheck-missing|'): return 'the row has not been re-checked yet: run the checker first'
    try: import zero_move as ZM; is_open = ZM._open(c)
    except Exception: is_open = not str(c.get('status') or '').lower().startswith(('decided', 'withdrawn'))
    if not is_open and not str(c.get('status') or '').lower().startswith('withdrawn'): return f"the card is already {c.get('status')}"
    O = [o for o in c.get('options') or [] if isinstance(o, dict)]
    labs = [str(o.get('label') or '') for o in O]
    if pick not in labs: return f'--pick must be one of the option labels: {labs}'
    fe = [o.get('fv_effect_pct') for o in O]
    if len(O) < 2 or not all(isinstance(e, (int, float)) for e in fe): return 'every option must be engine-sized (judgment_check.py size) first'
    big = [f'{l} {e:+.2f}%' for l, e in zip(labs, fe) if abs(e) > card_pct]
    if big: return f"an option moves the research target (12m) by more than {card_pct}% ({', '.join(big)}): that is Kilian's choice"
    txt = ' '.join([str(c.get('question') or ''), str(c.get('context') or '')] + [f"{o.get('label')} {o.get('reasoning') or ''}" for o in O])
    if c.get('method_change') or any(o.get('method_change') for o in O) or METHOD.search(txt): return 'it is a method choice: that is Kilian\'s choice'
    o = O[labs.index(pick)]
    if basis == 'filed':
        if o.get('booked') is not True: return f'a filed-data close books the fix as built: the pick "{pick}" is not the booked option'
        if not filed_sources(o, sources): return f'the pick "{pick}" cites no SEC filing among its sources (src N pointing at a 10-Q/10-K/8-K or sec.gov entry)'
    else:
        if len(O) < 3 or len(O) % 2 == 0: return 'a sweep needs an odd number (3+) of sized options so it has one middle'
        mid = sorted(range(len(O)), key=lambda i: fe[i])[len(O) // 2]
        if labs[mid] != pick: return f'the pick is not the sweep\'s middle option ("{labs[mid]}", {fe[mid]:+.2f}%)'
        if not _src_ids(o): return f'the pick "{pick}" cites no source'
    return ''


def closable_pick(c, sources, open_ids):
    """(basis, pick) when the thread can close card c itself, else None (zero_move.problems flags such a card: RULES 49)."""
    O = [o for o in (c or {}).get('options') or [] if isinstance(o, dict)]
    fe = [o.get('fv_effect_pct') for o in O]
    cand = [('filed', str(o.get('label') or '')) for o in O if o.get('booked') is True]
    if len(O) >= 3 and len(O) % 2 and all(isinstance(e, (int, float)) for e in fe):
        cand.append(('sweep', str(O[sorted(range(len(O)), key=lambda i: fe[i])[len(O) // 2]].get('label') or '')))
    for b, l in cand:
        if not closable(c, b, l, sources, open_ids): return b, l
    return None


def close(U, s, n, basis, pick, why):
    """Thread closes a re-check hit card itself (filed-data fix or sweep middle); prints the one line for Kilian."""
    rd = os.path.join(RUNS, U, s); p = os.path.join(rd, 'supervisor.json'); d = J(p)
    cards = d.get('judgment_calls_for_kilian') or []
    if not (0 <= n < len(cards)): sys.exit(f'REFUSED: no card {n} in {p}')
    if len((why or '').strip()) < WHY_MIN: sys.exit(f'REFUSED: --why must give the evidence for what is booked ({WHY_MIN}+ chars, plain English)')
    c = cards[n]; open_ids = {i for i, _ in problems(U, s)}
    r = closable(c, basis, pick, d.get('sources') or [], open_ids)
    if r: sys.exit(f'REFUSED (RULES 49): card {n} stays a card for Kilian (RULES 4): {r}.')
    O = [o for o in c['options'] if isinstance(o, dict)]; fe = [o['fv_effect_pct'] for o in O]
    o = next(o for o in O if str(o.get('label')) == pick)
    utc = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    c['status'] = 'decided'; c['card_id'] = STANDING_1214
    c['decided'] = dict(chose=pick, by='thread under Kilian 2026-12-14 (pick_check.py close, RULES 49)', card=STANDING_1214, basis=basis,
                        filed_sources=filed_sources(o, d.get('sources') or []) if basis == 'filed' else None,
                        range_pct=[min(fe), max(fe)], why=why.strip(), utc=utc)
    json.dump(d, open(p, 'w'), indent=1)
    booked = next((str(x.get('label')) for x in O if x.get('booked') is True), None)
    print(f'CLOSED card {n} ({c.get("item")}): {pick}, basis {basis}. Range {min(fe):+.2f}% to {max(fe):+.2f}%.')
    if booked != pick: print(f'The pick is not the booked option ({booked}): apply it to the set now (name_update.py fix U SYM BUILD.py) and finish.')
    how = 'rebuilt from the filed figures' if basis == 'filed' else 'the middle of the sized range'
    print(f'Reply line (plain English, no ids, RULES 52): "Booked {pick} myself, {how}: {why.strip()} '
          f'(the alternatives moved the research target (12m) {min(fe):+.2f}% to {max(fe):+.2f}%)."')

def fixcheck_problem(rd):
    """2026-12-16 (INTC 11-24: this re-check passed three builds that the fix then refused 38 times): a re-check of a build applied
    to the round (supervisor.json differs from the committed copy) needs `name_update.py fixcheck` clean for exactly this state."""
    import subprocess
    sp = os.path.join(rd, 'supervisor.json'); cur = open(sp, 'rb').read()
    r = subprocess.run(['git', 'show', f'HEAD:./{os.path.basename(sp)}'], cwd=rd, capture_output=True)
    if r.returncode != 0 or r.stdout == cur: return None  # not committed (a new round, a test) or nothing applied: fix/finish still check
    fp = os.path.join(rd, 'gate', 'fixcheck.json'); fc = (J(fp) or {}) if os.path.exists(fp) else {}
    if fc.get('clean') is True and fc.get('supervisor_md5') == hashlib.md5(cur).hexdigest(): return None
    return ('the round holds an applied build that name_update.py fixcheck has not passed clean for this exact state '
            f"({'last fixcheck: ' + str(len(fc.get('refused') or [])) + ' refusal(s)' if fc else 'no fixcheck yet'}). Restore the round, run "
            'python3 name_update.py fixcheck U SYM BUILD[,BUILD], fix the builds until it is clean, re-apply them, then brief')


def brief(U, s):
    import relative_dates as R
    rd = os.path.join(RUNS, U, s); n, S0 = last_gated(rd)
    _fp = fixcheck_problem(rd)
    if _fp: sys.exit(f'REFUSED (pick_check brief) {s} {U}: {_fp}.')
    if S0 is None: sys.exit(f'{s} {U}: no gate round snapshot (gate/supervisor_rN.json): nothing to re-check')
    S1 = J(os.path.join(rd, 'supervisor.json')); src = S1.get('sources') or []; C = R.Cal(_RI(S1)); ch = changed(S0, S1)
    if not ch: print(f'{s} {U}: no row changed after gate round {n}'); return
    L = [f"# Pick re-check: {s} {U} (RULES 49)\n",
         f"You are an independent citation checker. These rows of runs/{U}/{s}/supervisor.json changed AFTER gate round {n} (a card pick "
         "or an edit after the gate), so no checker has seen their new values. For EACH row: open every source it cites (the saved copy "
         f"under runs/{U}/{s}/sources/ or the URL; use valuation/source_ladder.py exhaust URL before saying one will not open), find every "
         "dated statement about this row's business (capacity, launches, contracts, roll-offs, hits, guided timing), resolve any relative "
         "time phrase against the day it was said on the fiscal calendar (RULES 47), and test whether the NEW quarter path agrees with each, "
         "quarter by quarter (a step, a ramp, a drop, its timing). The old path passed the gate: say what the change breaks.\n",
         "verdict: supported (every dated statement agrees with the new path, and the new figures are sourced or are Kilian's stated pick "
         "applied with a sourced quarter shape) | contradicts (a dated statement says the path moves differently in a quarter: quote it) "
         "| unsupported (a new figure or quarter shape has no source, e.g. a total spread on a template shape).\n",
         f'Write JSON to runs/{U}/{s}/gate/pick_check_agent.json: {{"rows": [{{"row": KEY, "verdict": ..., "statement": "exact quote", '
         '"source": "src N URL", "period": "absolute period", "why": "one or two sentences, quarter by quarter", '
         '"refutes": [{"hit": "<finding id>", "why": "reason"}]}]}. "refutes" only on a supported row, one entry per script finding '
         'listed under that row that the evidence refutes, its id copied exactly; a finding you confirm is not refuted: rule the row contradicts. '
         'Change nothing else.\n']
    for k, r0, r1 in ch:
        a = r1['actual']
        L.append(f"\n## {k}\nlabels: {r1['labels'][a:]}\ngated: {[round(x, 2) for x in (r0 or {}).get('values', [])[a:]]}\nnow:   {[round(x, 2) for x in r1['values'][a:]]}\n")
        for t, v in r1['texts'].items(): L.append(f"{t} (now): {_current(v)[:3000]}\n")
        for t, v in (r0 or {}).get('texts', {}).items():
            if _current(v) != _current(r1['texts'].get(t, '')): L.append(f"{t} (gated): {_current(v)[:2000]}\n")
        cs = _cites(list(r1['texts'].values()), r1['source_ids'], src)
        for nm, ti in cs:
            j = int(nm.split()[1]); x = src[j - 1]
            L.append(f"{nm}: {ti[:200]} | {x.get('url')} | {x.get('date') or x.get('published') or ''}\n")
        h = contradictions(k, r0, r1, C, src)
        if h:  # each with the id the recorder reads in "refutes" (2026-12-14 T hi_arpu: ids missing, so no checker could close a hit)
            rws = _rows(_RI(S1))
            L.append('script findings to confirm or refute (id: finding):\n' + ''.join(f"- {hit_id(x, rws)}: {x['detail']}\n" for x in h))
    p = os.path.join(rd, 'gate', 'brief_pick_check.md'); open(p, 'w').write(''.join(L)); print(p)


def record(U, s, f):
    rd = os.path.join(RUNS, U, s); n, S0 = last_gated(rd)
    S1 = J(os.path.join(rd, 'supervisor.json')); ch = {k: r1 for k, _, r1 in changed(S0, S1)} if S0 else {}
    A = J(f); rows = A.get('rows') if isinstance(A, dict) else None
    if not isinstance(rows, list): sys.exit('REFUSED: the checker file needs {"rows": [...]}')
    pc = os.path.join(rd, 'gate', 'pick_check.json'); P = J(pc) if os.path.exists(pc) else dict(rows={})
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'); bad = []
    for r in rows:
        k = r.get('row')
        if k not in ch: bad.append(f'{k}: not a row changed after gate round {n}'); continue
        if r.get('verdict') not in VERDICTS: bad.append(f'{k}: verdict must be one of {VERDICTS}'); continue
        if not str(r.get('why') or '').strip(): bad.append(f'{k}: why is empty'); continue
        if any(not isinstance(x, dict) or not str(x.get('hit') or '').startswith('pick-dated-contradiction|' + k + '|') or len(str(x.get('why') or '').strip()) < REFUTE_MIN
               for x in r.get('refutes') or []):
            bad.append(f'{k}: each refutes entry needs "hit" (a pick-dated-contradiction id of this row) and "why" ({REFUTE_MIN}+ chars)'); continue
        if r.get('refutes') and r.get('verdict') != 'supported': bad.append(f'{k}: only a supported verdict can refute a hit'); continue
        P['rows'][k] = dict(r, hash=_h(ch[k]['values']), utc=now, after_round=n)
    miss = [k for k in ch if k not in {r.get('row') for r in rows}]
    if bad: sys.exit('REFUSED: ' + '; '.join(bad))
    json.dump(P, open(pc, 'w'), indent=1)
    print(json.dumps(dict(symbol=s, round=U, recorded=len(rows), not_in_file=miss)))


def _newest_gated():
    out = {}
    for d in sorted((x for x in os.listdir(RUNS) if re.fullmatch(r'20\d\d-\d\d-\d\d', x)), reverse=True):
        for s in os.listdir(os.path.join(RUNS, d)):
            if s in out or not os.path.exists(os.path.join(RUNS, d, s, 'supervisor.json')): continue
            if last_gated(os.path.join(RUNS, d, s))[0] is not None: out[s] = d
    return out


def sweep(write=True):
    """Every name's newest gated round: script hits only (the checker step is for rounds being finished)."""
    R = {}
    for s, d in sorted(_newest_gated().items()):
        try: P = problems(d, s, recheck=False)
        except Exception as e: P = [(f'error|{s}', f'error: {type(e).__name__}: {str(e)[:200]}')]
        if P: R[s] = dict(round=d, hits=[dict(id=i, msg=m) for i, m in P])
    if write: json.dump(dict(utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), names=R), open(os.path.join(HERE, 'data', 'pick_check_sweep.json'), 'w'), indent=1)
    return R


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(2)
    if a[0] == 'check':
        P = problems(a[1], a[2].upper())
        for i, m in P: print(f'[{i}]\n  {m}')
        print(f'{len(P)} problem(s)'); sys.exit(1 if P else 0)
    if a[0] == 'brief': brief(a[1], a[2].upper())
    elif a[0] == 'close':
        import argparse
        ap = argparse.ArgumentParser(prog='pick_check.py close U SYM N'); ap.add_argument('--basis', required=True)
        ap.add_argument('--pick', required=True); ap.add_argument('--why', required=True); o = ap.parse_args(a[4:])
        close(a[1], a[2].upper(), int(a[3]), o.basis, o.pick, o.why)
    elif a[0] == 'record': record(a[1], a[2].upper(), a[3])
    elif a[0] == 'sweep':
        R = sweep()
        for s, v in R.items():
            print(f"{s} {v['round']}: {len(v['hits'])} hit(s)")
            for h in v['hits']: print('  -', h['msg'][:400])
        print(f'{len(R)} name(s) with hits'); sys.exit(1 if R else 0)
    else: print(__doc__); sys.exit(2)
