"""Relative dates resolved (RULES 47). Kilian 2026-12-10, INTC 12-09 round: the CEO planned Oregon Intel 3 "in the second half of
next year to be in the production" on the 2026-10-29 call, so H2 2027, and the CFO's "back half of the year" is 2027 too, but the
capacity step was placed in Q3 FY2028; earlier a gate fix step rewrote a correct "H2 2027" to "(no date given)". "don't let any more
mistakes of this type get past the citation gate".

Every QUOTED relative time phrase ("next year", "this year", "second half of next year", "back half of the year", "next quarter",
"early next year", "the first half" ...) is resolved against the date the speaker said it (the call or publish date), on the
company's fiscal calendar (the set's quarters labels / ends). Calendar and fiscal readings are both candidates when they differ
("next year" on a fiscal-January company can mean either); an implicit year ("the back half of the year", a bare "the first
half") takes the current or the next year, whichever the written period names.

What this script refuses (no override; fix the text, never hide the quote):
  relative-date-undated     no date for the quote: no date written in its sentence ("said 2026-10-29", "Oct 29, 2026 call") and
                            no dated `src N` in the sentence or the text before it.
  relative-date-unresolved  no absolute period written beside the quote, e.g. 'in the second half of next year' (said 2026-10-29:
                            H2 2027). The period goes right after the quote (or in the parenthesis that follows it).
  relative-date-deleted     the quote is followed by "no date given" / "undated" / "no timing": a resolved date was deleted.
  relative-date-wrong       the written period is not inside what the phrase means on that date (Oct-2026 "next year" written 2028).
  relative-date-placement   the same sentence places the event ("in", "from", "lands", "starts", "step ... in", "booked in" + a
                            period) outside the resolved period, beyond any lag the sentence itself states in quarters
                            ("one to two quarters").
  relative-date-dropped     (fix steps) a quote whose period was written before the fix lost it, or its period changed.

Where it runs:
  model text        forecast_lint.round_fail() -> name_update.py gate / finish / fix refuse, run_digest.py gate-merge fails the row
                    (result `unsupported`); no lint override applies.
  alternatives, cards  judgment_check.check() (gate, finish, card gate): judgment_alternatives booked / build / why_none / rejected
                    and every open judgment_calls_for_kilian context, question, option reasoning, recommendation and why.
  fix steps         scoped_finish.run (name_update.py fix): fix_findings(S0, S1) refuses a dropped or changed resolved date.
  posted cards      thread-guard card_check.py hook (decision card and its context message) via text_problems().
  nightly           routines/nightly_audit.py sweeps every current set (all_()); a hit is a morning-audit FAIL.

    python3 relative_dates.py round D SYM     problems for runs/D/SYM/supervisor.json; exit 1 if any
    python3 relative_dates.py all [D]         every name's current set -> data/relative_dates.json and a summary; exit 1 if any
    python3 relative_dates.py text SYM|- "..."  the check on one string (SYM's fiscal calendar, - for calendar years)"""
import datetime as dt, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
SINCE = '2026-12-10'
WHY = ('resolve every quoted relative time phrase against the date it was said, on the company\'s fiscal calendar, write the '
       'absolute period right beside the quote, and place the event in that period (RULES 47, Kilian 2026-12-10, INTC Oregon '
       'Intel 3: Oct-2026 "second half of next year" = H2 2027, booked Q3 FY2028)')
D_ = dt.date
SLACK = 10  # days: a 52/53-week fiscal quarter end vs the calendar month end (INTC Q4 ends 12-27, NVDA FY ends late January)

# ---------------------------------------------------------------- the fiscal calendar


def _add_months(d, n):
    m = d.month - 1 + n; y = d.year + m // 12; m = m % 12 + 1
    import calendar
    return D_(y, m, min(d.day, calendar.monthrange(y, m)[1]))


class Cal:
    """Fiscal quarters [(fy, q, start, end)] from a set's quarters labels / ends, extended 12 quarters each way by 3 months.
    No set (or no labels): calendar quarters."""
    def __init__(self, RI=None):
        Q = (RI or {}).get('quarters') or {}; L = Q.get('labels') or []; E = Q.get('ends') or []
        rows = []
        for l, e in zip(L, E):
            m = re.match(r'Q([1-4])\s*FY\s*(\d{4})', str(l))
            try: rows.append((int(m.group(2)), int(m.group(1)), D_.fromisoformat(str(e)[:10])))
            except Exception: continue
        if not rows:
            fe = str(((RI or {}).get('base') or {}).get('fy_end') or '')[:10]
            try: f = D_.fromisoformat(fe)
            except Exception: f = D_(2025, 12, 31)
            rows = [(f.year, 4, f)]  # FY named by the year it ends in (NVDA FY2026 ends 2026-01-25)
        rows.sort(key=lambda r: r[2])
        fy, q, e = rows[0]
        for _ in range(12):  # back
            e = _add_months(e, -3); q -= 1
            if q == 0: q, fy = 4, fy - 1
            rows.insert(0, (fy, q, e))
        fy, q, e = rows[-1]
        for _ in range(16):  # forward
            e = _add_months(e, 3); q += 1
            if q == 5: q, fy = 1, fy + 1
            rows.append((fy, q, e))
        out = []
        for i, (fy, q, e) in enumerate(rows):
            s = rows[i - 1][2] + dt.timedelta(days=1) if i else _add_months(e, -3) + dt.timedelta(days=1)
            out.append((fy, q, s, e))
        self.q = out
        last = [r for r in out if r[1] == 4]
        self.calendar_fy = bool(last) and all(abs((r[3] - D_(r[3].year if r[3].month > 6 else r[3].year - 1, 12, 31)).days) <= SLACK for r in last)

    def qi(self, d):
        for i, r in enumerate(self.q):
            if r[2] <= d <= r[3]: return i
        return None

    def fy_of(self, d):
        i = self.qi(d); return self.q[i][0] if i is not None else None

    def fy(self, y):
        r = [x for x in self.q if x[0] == y]
        return (r[0][2], r[-1][3]) if len(r) == 4 else None

    def fq(self, y, q):
        r = [x for x in self.q if x[0] == y and x[1] == q]
        return (r[0][2], r[0][3]) if r else None

    def fqs(self, y, qs):
        w = [self.fq(y, q) for q in qs]
        return (w[0][0], w[-1][1]) if all(w) else None


def _cy(y): return (D_(y, 1, 1), D_(y, 12, 31))
def _cq(y, q): return (D_(y, 3 * q - 2, 1), _add_months(D_(y, 3 * q - 2, 1), 3) - dt.timedelta(days=1))
def _cqs(y, qs): return (_cq(y, qs[0])[0], _cq(y, qs[-1])[1])


# ---------------------------------------------------------------- relative phrases (inside quotes)
YW = r"(?P<{n}>next|this|last|the following|the coming|the|that)\s+(?P<{n}b>fiscal\s+|calendar\s+)?year"
HALF = r"(?P<half>first|second|back|front|latter|1st|2nd)[- ]half"
REL = re.compile(
    r"\b(?:" + HALF + r"\s+of\s+(?:the\s+)?" + YW.format(n='hy') +
    r"|(?P<hh>[HE]?[12]H|H[12])\s+(?:of\s+)?" + YW.format(n='hhy') +
    r"|(?P<pos>early|mid|late|end of|start of|beginning of|middle of|the end of|the start of|the beginning of|the middle of)[- ]\s*(?:the\s+)?" + YW.format(n='py') +
    r"|(?P<yr>next|this|last|the following|the coming)\s+(?P<yrb>fiscal\s+|calendar\s+)?year(?!['’]s?\s+(?:guid|plan|budget))" +
    r"|(?P<yrend>year[- ]end|end of the year)" +
    r"|(?P<qt>next|this|last|the following|the coming)\s+(?:fiscal\s+)?quarter" +
    r"|(?P<bare>(?:the\s+)?(?:first|second|back|front|latter)[- ]half)(?!\s+of\b)" +
    r")\b", re.I)
K = {'next': 1, 'the following': 1, 'the coming': 1, 'this': 0, 'last': -1, 'the': None, 'that': None}
H2W = {'second', 'back', 'latter', '2nd'}


def _year_cands(word, basis, C, d):
    """[(label, (start, end), base)] for 'next/this/last/the ... year' said on d."""
    k = K.get(word.lower().strip())
    ks = [0, 1] if k is None else [k]
    b = (basis or '').strip().lower(); out = []
    for k_ in ks:
        if b != 'fiscal':
            y = d.year + k_; out.append((f'{y}', _cy(y), 'cal', y))
        if b != 'calendar':
            fy = C.fy_of(d)
            if fy is not None and C.fy(fy + k_): out.append((f'FY{fy + k_}', C.fy(fy + k_), 'fis', fy + k_))
    return out


def _sub(cands, part, C):
    """Narrow year candidates to a part: 'h1', 'h2', 'early', 'mid', 'late', 'end', 'start'."""
    QS = dict(h1=[1, 2], h2=[3, 4], early=[1, 2], start=[1], mid=[2, 3], late=[3, 4], end=[4])[part]
    out = []
    for lab, w, base, y in cands:
        W = _cqs(y, QS) if base == 'cal' else C.fqs(y, QS)
        if W: out.append((f'{part.upper()} {lab}', W, base, y))
    return out


def _live(c, d, part):
    """An implicit year ('the back half of the year', a bare 'the first half', 'year-end'): a period already under way by more
    than ~45 days when it was said is not meant (Oct-2026 'back half of the year' = H2 2027, Kilian 2026-12-10)."""
    g = dt.timedelta(days=45)
    return [x for x in c if (x[1][1] >= d if part in ('end', 'start') else x[1][0] >= d - g)]


def resolve(m, C, d):
    """Candidate windows [(label, (start, end), base, year)] for the phrase matched by REL on date d, and its year-only candidates."""
    g = m.groupdict()
    imp = lambda w: (w or '').lower().strip() in ('the', 'that')
    if g.get('half') and g.get('hy'):
        y = _year_cands(g['hy'], g.get('hyb'), C, d); part = 'h2' if g['half'].lower() in H2W else 'h1'
        c = _sub(y, part, C); return (_live(c, d, part) if imp(g['hy']) else c), y
    if g.get('hh'):
        y = _year_cands(g['hhy'], g.get('hhyb'), C, d); part = 'h2' if '2' in g['hh'] else 'h1'
        c = _sub(y, part, C); return (_live(c, d, part) if imp(g['hhy']) else c), y
    if g.get('pos'):
        p = g['pos'].lower().replace('the ', '')
        part = {'early': 'early', 'mid': 'mid', 'middle of': 'mid', 'late': 'late', 'end of': 'end', 'start of': 'start', 'beginning of': 'start'}[p]
        y = _year_cands(g['py'], g.get('pyb'), C, d)
        c = _sub(y, part, C); return (_live(c, d, part) if imp(g['py']) else c), y
    if g.get('yr'):
        y = _year_cands(g['yr'], g.get('yrb'), C, d)
        if g['yr'].lower() == 'this':  # said on a call just after the year closed ('we grew 20% this year' in late January)
            y += [c for c in _year_cands('last', g.get('yrb'), C, d) if (d - c[1][1]).days <= 45]
        return y, y
    if g.get('yrend'):
        y = _year_cands('the', None, C, d)
        return _live(_sub(y, 'end', C), d, 'end'), y
    if g.get('qt'):
        # on an earnings call the reference quarter is also the one just reported (Aug-20 'next quarter' on AMAT's Q3 call = Q4,
        # 'this quarter' = Q3): within 60 days of a quarter end both readings are candidates
        k = K[g['qt'].lower()]; i = C.qi(d); out = []
        refs = [i] + ([i - 1] if i is not None and i > 0 and (d - C.q[i - 1][3]).days <= 60 else [])
        for r in refs:
            if r is not None and 0 <= r + k < len(C.q):
                fy, q, s, e = C.q[r + k]; out.append((f'Q{q} FY{fy}', (s, e)))
        if not C.calendar_fy:
            for back in ([0, 1] if (d - _cq(d.year, (d.month - 1) // 3 + 1)[0]).days <= 60 else [0]):
                cq = (d.month - 1) // 3 + 1 + k - back; y = d.year + (cq - 1) // 4; cq = (cq - 1) % 4 + 1
                out.append((f'Q{cq} {y}', _cq(y, cq)))
        return [(l, w, None, None) for l, w in dict(out).items()], []
    if g.get('bare'):
        part = 'h2' if re.search(r'second|back|latter', g['bare'], re.I) else 'h1'
        return _live(_sub(_year_cands('the', None, C, d), part, C), d, part), []
    return [], []


# ---------------------------------------------------------------- dates in text and absolute periods
MON = dict(jan=1, feb=2, mar=3, apr=4, may=5, jun=6, jul=7, aug=8, sep=9, sept=9, oct=10, nov=11, dec=12)
MONRE = r"(?P<mon>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
DATE_RE = re.compile(r"\b(?P<iso>20\d\d-\d\d-\d\d)\b|\b" + MONRE + r"\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<y>20\d\d)\b|\b" + MONRE.replace('mon', 'mon2') + r"\s+(?P<y2>20\d\d)\s+(?:call|earnings|conference|transcript|remarks|interview|presentation|investor)", re.I)
SRC_RE = re.compile(r"\bsrcs?\.?\s*#?((?:\d+(?:\s*[-–]\s*\d+)?(?:\s*(?:,|and|&)\s*)?)+)", re.I)
YY = r"'?(?P<{n}>20\d\d|\d\d)\b"
PER = re.compile(
    r"(?P<pre>FY|CY|fiscal\s+|calendar\s+)?(?:(?P<h>H[12]|[12]H)\s*(?P<hb>FY|CY|fiscal\s+|calendar\s+)?" + YY.format(n='hy') +
    r"|(?P<hw>first|second|back|front|latter)[- ]half\s+(?:of\s+)?(?P<hwb>FY|CY|fiscal\s+|calendar\s+)?" + YY.format(n='hwy') +
    r"|(?P<yh>FY|CY)?\s*'?(?P<yhy>20\d\d|\d\d)\s+(?P<yhh>H[12])\b" +
    r"|Q(?P<q>[1-4])\s*(?P<qb>FY|CY|fiscal\s+|calendar\s+)?" + YY.format(n='qy') +
    r"|(?P<fq>FY|CY)\s*" + YY.format(n='fqy') + r"\s+Q(?P<fqq>[1-4])" +
    r"|(?P<pos>early|mid|late|end[- ]of|start[- ]of|beginning[- ]of)[- ]\s*(?P<pb>FY|CY|fiscal\s+|calendar\s+)?" + YY.format(n='py') +
    r"|(?P<yb>FY|CY|fiscal\s+|calendar\s+)" + YY.format(n='yy') +
    r"|(?<![\d$.,/-])(?P<y>20[2-4]\d)(?![\d.,]|-\d\d|\s*(?:call|earnings|conference|transcript|10-[KQ]|annual report|results|investor day|presentation)))", re.I)
NODATE = re.compile(r"\bno (?:date|timing|period|year) (?:given|stated|named)\b|\bundated\b|\bno date\b|\bdate (?:unknown|not given)\b", re.I)
PLACE = re.compile(r"\b(?:lands?|landing|landed|starts?|starting|started|begins?|beginning|began|booked|placed|put|steps?(?:\s+up)?|stepping|arrives?|arriving|ramps?|ramping|comes? online|reach(?:es|ed)?|hits?|adds?|added|phased?|phasing|shipp?(?:ed|ing|s)?|delivered|produc(?:es|ed|tion))\b"
                   r"(?:\s+[\w$.,%'-]+){0,4}?\s+(?:in|from|at|by|until|through|into|for)\s+(?:the\s+)?(?:quarter\s+)?$", re.I)
# an event verb up to five words before the period it places the quoted event in ('so the step lands in Q3 FY2028',
# 'reaches products from Q1 FY2028'); a bare 'in 2028' about another figure is not a placement (DY 'is not the limit in CY2028')
LAG = re.compile(r"(?P<a>one|two|three|four|\d)(?:\s*(?:to|-|–|or)\s*(?P<b>one|two|three|four|\d))?[- ]quarters?\b", re.I)
LAGCTX = re.compile(r"\b(?:lag|cycle|after|later|delay|take|takes|taking|while|before|out of the fab|to ramp|ramp time)\b", re.I)
NUMW = dict(one=1, two=2, three=3, four=4)
QUOTE = re.compile(r"(?:(?<=^)|(?<=[\s(\[:;,]))[\"'‘“](?P<q>[^\"”’]{3,500}?)[\"'’”](?![A-Za-z])")


def _y4(s):
    s = s.lstrip("'"); return int(s) if len(s) == 4 else 2000 + int(s)


def _base(b): return 'fis' if b and b.strip().lower() in ('fy', 'fiscal') else ('cal' if b and b.strip().lower() in ('cy', 'calendar') else None)


def period(m, C):
    """(label, (start, end)) for an absolute period matched by PER, read on the company's calendar: 'FY'/'fiscal' fiscal,
    'CY'/'calendar' or a plain year calendar; 'Qn FYyyyy' fiscal, 'Qn yyyy' fiscal on a calendar-year company else calendar."""
    g = m.groupdict(); pre = _base(g.get('pre'))
    def fiscal(b): return (b or pre) == 'fis'
    def W(y, qs, fis): return C.fqs(y, qs) if fis else _cqs(y, qs)
    if g.get('h'):
        y = _y4(g['hy']); f = fiscal(_base(g.get('hb'))); qs = [3, 4] if '2' in g['h'] else [1, 2]
        return (('H2 ' if '2' in g['h'] else 'H1 ') + ('FY' if f else '') + str(y), W(y, qs, f))
    if g.get('yhh'):
        y = _y4(g['yhy']); f = fiscal(_base(g.get('yh'))); qs = [3, 4] if '2' in g['yhh'] else [1, 2]
        return (('H2 ' if '2' in g['yhh'] else 'H1 ') + ('FY' if f else '') + str(y), W(y, qs, f))
    if g.get('hw'):
        y = _y4(g['hwy']); f = fiscal(_base(g.get('hwb'))); h2 = g['hw'].lower() in H2W
        return (('H2 ' if h2 else 'H1 ') + ('FY' if f else '') + str(y), W(y, [3, 4] if h2 else [1, 2], f))
    if g.get('q'):
        y = _y4(g['qy']); b = _base(g.get('qb')) or pre; f = b == 'fis' or (b is None and C.calendar_fy)
        return (f"Q{g['q']} {'FY' if f else ''}{y}", W(y, [int(g['q'])], f))
    if g.get('fq'):
        y = _y4(g['fqy']); f = _base(g['fq']) == 'fis'
        return (f"Q{g['fqq']} {'FY' if f else ''}{y}", W(y, [int(g['fqq'])], f))
    if g.get('pos'):
        y = _y4(g['py']); f = fiscal(_base(g.get('pb'))); p = g['pos'].lower()[:3]
        qs = dict(ear=[1, 2], mid=[2, 3], lat=[3, 4], end=[4], sta=[1], beg=[1])[p]
        return (f"{g['pos']} {'FY' if f else ''}{y}", W(y, qs, f))
    if g.get('yb'):
        y = _y4(g['yy']); f = _base(g['yb']) == 'fis'
        return (('FY' if f else 'CY') + str(y), C.fy(y) if f else _cy(y))
    if g.get('y'):
        y = int(g['y'])
        return (f'FY{y}', C.fy(y)) if pre == 'fis' else (str(y), _cy(y))
    return None


def _in(w, c): return w and c and w[0] >= c[0] - dt.timedelta(days=SLACK) and w[1] <= c[1] + dt.timedelta(days=SLACK)
def _overlap(w, c): return w and c and w[0] < c[1] - dt.timedelta(days=SLACK) and w[1] > c[0] + dt.timedelta(days=SLACK)  # more than the slack in common


def _date(s):
    for m in DATE_RE.finditer(s):
        try:
            if m.group('iso'): return D_.fromisoformat(m.group('iso')), m
            if m.group('mon'): return D_(int(m.group('y')), MON[m.group('mon').lower()[:3]], int(m.group('day'))), m
            if m.group('mon2'): return D_(int(m.group('y2')), MON[m.group('mon2').lower()[:3]], 15), m
        except Exception: continue
    return None, None


def _src_dates(t, sources):
    out = []
    for g in SRC_RE.findall(t or ''):
        for a, b in re.findall(r'(\d+)(?:\s*[-–]\s*(\d+))?', g):
            for j in (range(int(a), int(b) + 1) if b and int(b) >= int(a) else [int(a)]):
                x = sources[j - 1] if sources and 0 < j <= len(sources) else None
                ds = str(x.get('event_date') or x.get('published') or x.get('date') or '') if isinstance(x, dict) else ''  # access date last
                m = re.match(r'(20\d\d)-(\d\d)(?:-(\d\d))?', ds)
                if m: out.append(D_(int(m.group(1)), int(m.group(2)), int(m.group(3) or 15)))
    return out


def _sentences(t):
    """(start, end) spans of sentences in t (a period inside a quote does not end one)."""
    spans, s, inq = [], 0, None
    i = 0
    while i < len(t):
        ch = t[i]
        if ch == '\n':
            if t[s:i].strip(): spans.append((s, i))
            s = i + 1
        elif ch in '.;!?' and i + 2 < len(t) and t[i + 1] == ' ' and (t[i + 2].isupper() or t[i + 2] in '([') and not re.search(r'\b(?:[A-Z]|vs|Inc|Corp|Co|U\.S|e\.g|i\.e|approx|est|No|St|Mr|Ms|Dr|Jr)$', t[s:i]):
            # never inside an open quote
            pre = t[s:i + 1]
            if (pre.count('"') + pre.count('“') - pre.count('”')) % 2 == 0:
                spans.append((s, i + 1)); s = i + 2
        i += 1
    if t[s:].strip(): spans.append((s, len(t)))
    return spans


HISTORY = re.compile(r"\b(?:BEFORE|PREVIOUS|PRIOR VERSION|EARLIER|WAS)\b\s*(?:\([^)]{0,120}\))?\s*:")


def _current(t):
    m = HISTORY.search(t); return t[:m.start()] if m else t


def scan(t, C, sources=None):
    """[dict] one row per quoted relative phrase in t: phrase, quote, said (date or None), cands, annotation (label, window)
    or None, problems [(rule, detail)]. Quotes inside a history block ('BEFORE: ...') are skipped."""
    t = _current(t if isinstance(t, str) else '')
    rows = []
    for ss, se in _sentences(t):
        sent = t[ss:se]
        for qm in QUOTE.finditer(sent):
            q = qm.group('q')
            for rm in REL.finditer(q):
                if re.match(r"\s*,?\s*(?:\(|of\s+)?(?:FY|CY|fiscal\s+|calendar\s+)?'?20\d\d\b", q[rm.end():]): continue  # 'year-end 2027'
                if re.match(r'(?:the|that)\b', rm.group(0), re.I) and not re.search(r'year', rm.group(0), re.I) and not rm.group('bare'):
                    continue
                rows.append(_row(t, ss, sent, qm, rm, C, sources))
    return rows


CONNECT = re.compile(r"(?:[:=]|\bso\b|\bi\.e\.?|\bmeans?\b|\bmeaning\b|\bsaid of\b|\bbeing\b|\bthat is\b|\bin\b|\bfor\b|\bby\b|\bfrom\b|->|\u2192|=)\s*(?:the\s+|calendar\s+|fiscal\s+)?$", re.I)
SRCDESC = re.compile(r"^['\u2019]?s?\s*(?:earnings\s+|Q[1-4]\s+)?(?:call|letter|release|results|report|transcript|prepared|10-[KQ]|shareholder|conference|presentation|deck|investor|guid|annual|filing)", re.I)


def _blank(z):
    z = DATE_RE.sub(lambda x: ' ' * len(x.group(0)), z)
    return SRC_RE.sub(lambda x: ' ' * len(x.group(0)), z)


def _annotation(zone, paren, C):
    """The absolute period written right after a quote: the first period in the zone that opens it (in a parenthesis that follows
    the quote) or follows a connector ('so', '=', ':', 'means', 'said of', 'being', 'in', 'i.e.'); never a period that names a
    source ('Q2 FY27 call', '2025's letter') or another figure's year ('on FY26's base')."""
    z = _blank(zone)
    for pm in PER.finditer(z):
        if SRCDESC.match(z[pm.end():]): continue
        pre = z[:pm.start()]
        lead = re.sub(r"[^A-Za-z0-9]", '', pre) == '' if paren else False
        if not (lead or CONNECT.search(pre[-40:])): continue
        p = period(pm, C)
        if p and p[1]: return p
    return None


def _annotation_before(pre, C):
    """'... capacity in H2 2027 ('quote' ...)': a period right before the quote's own parenthesis or the quote."""
    m = re.search(r"\b(?:in|by|from|for|during|=|:)\s+([^()'\"\u2018\u201c]{2,24}?)\s*\(?\s*$", _blank(pre[-60:]), re.I)
    if not m: return None
    pm = PER.fullmatch(m.group(1).strip()) or PER.match(m.group(1).strip())
    p = period(pm, C) if pm and pm.end() >= len(m.group(1).strip()) - 1 else None
    return p if p and p[1] else None


def _row(t, ss, sent, qm, rm, C, sources):
    q = qm.group('q'); after_q = sent[qm.end():]
    # the annotation: right after the quote, through the parenthesis that follows it, else up to the next quote / 140 chars
    m = re.match(r"\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)", after_q)
    ann_zone = m.group(1) if m else re.split(r"[\"'‘“]", after_q[:140], maxsplit=1)[0]
    # an echo of the phrase inside the zone ("next year = 2027") counts as the annotation zone too
    said, dm = _date(ann_zone)
    if not said:
        b = [x for x in DATE_RE.finditer(sent[:qm.start()])]
        said, dm = _date(b[-1].group(0)) if b else (None, None)
    if not said:
        said, dm = _date(sent[qm.end():])
    if not said:  # the src cited right after the quote, else the last one before it in the sentence, else in the text before
        sd = _src_dates(sent[qm.end():], sources)[:1] or _src_dates(sent[:qm.start()], sources)[-1:] or _src_dates(t[:ss], sources)[-1:]
        said = sd[0] if sd else None
    ann = _annotation(ann_zone, bool(m), C) or _annotation_before(sent[:qm.start()], C)
    row = dict(phrase=rm.group(0), quote=q[:200], said=said.isoformat() if said else None, annotation=ann[0] if ann else None,
               sentence=sent[:500], problems=[])
    if NODATE.search(ann_zone):
        row['problems'].append(('relative-date-deleted', f"'{rm.group(0)}' is followed by \"{NODATE.search(ann_zone).group(0)}\": write the period it means"))
        return row
    if not said:
        row['problems'].append(('relative-date-undated', f"'{rm.group(0)}': no date for when it was said: write it beside the quote (said YYYY-MM-DD) or cite a dated src"))
        return row
    cands, ycands = resolve(rm, C, said)
    row['means'] = ' or '.join(c[0] for c in cands)
    if not ann:
        row['problems'].append(('relative-date-unresolved', f"'{rm.group(0)}' said {said} means {row['means'] or '?'}: write that period right after the quote"))
        return row
    W = ann[1]
    ok = [c for c in cands if _in(W, c[1])]
    if not ok and (W[1] - W[0]).days <= 370:  # the year the phrase speaks of, written as a whole year: '(said of 2027)', 'next year being 2027'
        ok = [c for c in cands if _in(c[1], W)]
    if not ok:
        row['problems'].append(('relative-date-wrong', f"'{rm.group(0)}' said {said} means {row['means']}, written as {ann[0]}"))
        return row
    win = (min(c[1][0] for c in ok), max(c[1][1] for c in ok))
    # placement in the same sentence, outside quotes, after the annotation zone
    rest = QUOTE.sub(lambda x: ' ' * len(x.group(0)), sent)
    rest = DATE_RE.sub(lambda x: ' ' * len(x.group(0)), rest)
    lag = 0
    for lm in LAG.finditer(rest):
        if LAGCTX.search(rest[max(0, lm.start() - 120):lm.end() + 60]):
            lag = max(lag, *(NUMW.get(x.lower(), int(x) if x and x.isdigit() else 0) for x in (lm.group('a'), lm.group('b')) if x))
    lim = (win[0], _add_months(win[1], 3 * lag))
    start = qm.end() + len(ann_zone) + 2  # placements AFTER the quote and its period ('..., so the step lands in Q3 FY2028');
    end = len(rest)  # to the end of the sentence (the INTC lag and placement follow a ';')
    for pm in PER.finditer(rest):         # text before the quote dates other items (VST: 'the cohort is approved through Q1 2027')
        if pm.start() < start or pm.start() > end: continue
        if not PLACE.search(rest[max(start, pm.start() - 60):pm.start()]): continue
        p = period(pm, C)
        if p and p[1] and not _overlap(p[1], lim):
            row['problems'].append(('relative-date-placement', f"'{rm.group(0)}' = {ann[0]}{f' + {lag} quarter(s) stated lag' if lag else ''}, but the sentence places it {rest[max(0, pm.start() - 20):pm.end()].strip()}"))
    return row


# ---------------------------------------------------------------- texts in a round

def _model_texts(RI):
    t = []
    for g in RI.get('guidance_check') or []:
        if isinstance(g, dict): t += [(f"guidance_check {g.get('metric')} {g.get('fy')} {k}", g.get(k)) for k in ('why', 'drivers_note')]
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if isinstance(d, dict): t += [(f"driver {d.get('id')} {k}", d.get(k)) for k in ('derivation', 'quarter_derivation', 'flag')]
    for i in RI.get('inputs_detail') or []:
        if isinstance(i, dict): t.append((f"inputs_detail {i.get('input')} derivation", i.get('derivation')))
    cn = ((RI.get('driver_build') or {}).get('constants_note') or {})
    for k, n in (cn.items() if isinstance(cn, dict) else []):
        if isinstance(n, dict): t.append((f"driver_build constant {k} derivation", n.get('derivation')))
    return [(w, x) for w, x in t if isinstance(x, str) and x.strip()]


def _card_texts(d):
    t = []
    for it in d.get('judgment_alternatives') or []:
        if not isinstance(it, dict): continue
        n = it.get('item'); t += [(f"judgment_alternatives {n} {k}", it.get(k)) for k in ('booked', 'why_none')]
        for j, a in enumerate((it.get('alternatives') or []) + (it.get('rejected_alternatives') or [])):
            if isinstance(a, dict): t += [(f"judgment_alternatives {n} alt {j} {k}", a.get(k)) for k in ('build', 'why_rejected', 'why_not')]
    import judgment_check
    for i, c in enumerate(d.get('judgment_calls_for_kilian') or []):
        if not isinstance(c, dict) or not judgment_check._card_open(c): continue  # a decided card's text is history
        t += [(f"card {i} {k}", c.get(k)) for k in ('context', 'question', 'recommendation', 'why')]
        for j, o in enumerate(c.get('options') or []):
            if isinstance(o, dict): t.append((f"card {i} option {j} {str(o.get('label'))[:40]}", f"{o.get('label', '')}: {o.get('reasoning', '')}"))
    return [(w, x) for w, x in t if isinstance(x, str) and x.strip()]


def _problems(texts, C, sources):
    out = []
    for where, x in texts:
        for n, r in enumerate(scan(x, C, sources)):
            for rule, det in r['problems']:
                out.append(dict(rule=rule, key=f"{rule}:{where}:{r['phrase']}:{n}", where=where, phrase=r['phrase'], value=det,
                                sentence=r['sentence'][:400], since=SINCE, why=f'{det}; ' + WHY))
    return out


def model_problems(RI, sources=None):
    """forecast_lint.round_fail() hook: the model set's text."""
    return _problems(_model_texts(RI), Cal(RI), sources) if isinstance(RI, dict) else []


def card_problems(d):
    """judgment_check.check() hook: alternatives and open cards."""
    RI = ((d or {}).get('model') or {}).get('reconciled_inputs') or {}
    return _problems(_card_texts(d or {}), Cal(RI), (d or {}).get('sources'))


def round_problems(D, s):
    d = json.load(open(os.path.join(RUNS, D, s, 'supervisor.json')))
    RI = (d.get('model') or {}).get('reconciled_inputs')
    return model_problems(RI, d.get('sources')) + card_problems(d)


def _annotations(d):
    RI = ((d or {}).get('model') or {}).get('reconciled_inputs') or {}; C = Cal(RI); out = {}
    for where, x in _model_texts(RI) + _card_texts(d or {}):
        for r in scan(x, C, (d or {}).get('sources')):
            k = (where, re.sub(r'\W+', ' ', r['quote'].lower()).strip(), r['phrase'].lower())
            if r['annotation'] and not r['problems']: out[k] = r['annotation']
            elif k not in out: out[k] = None
    return out


def fix_findings(S0, S1):
    """scoped_finish.run: a resolved period written beside a quote before the fix that is gone or changed after it."""
    a0, a1 = _annotations(S0), _annotations(S1); out = []
    for k, v in a0.items():
        if v and k in a1 and a1[k] != v:
            out.append(f"relative-date-dropped (RULES 47) {k[0]}: '{k[2]}' in '{k[1][:80]}' was resolved to {v} before the fix and is "
                       f"{'unresolved' if a1[k] is None else a1[k]} after it: keep the resolved period beside the quote (no override)")
    return out


def text_problems(t, sym=None):
    """thread-guard card_check hook: a context message or card option. The fiscal calendar is SYM's current set, else calendar."""
    RI, S = {}, None
    if sym:
        try:
            ds = sorted((x for x in os.listdir(RUNS) if re.match(r'20\d\d-\d\d-\d\d$', x)), reverse=True)
            D = next((x for x in ds if os.path.exists(os.path.join(RUNS, x, sym.upper(), 'supervisor.json'))), None)
            d = json.load(open(os.path.join(RUNS, D, sym.upper(), 'supervisor.json'))) if D else {}
            RI = (d.get('model') or {}).get('reconciled_inputs') or {}; S = d.get('sources')
        except Exception: pass
    return [f"{rule}: {det} (RULES 47, no override)" for r in scan(t, Cal(RI), S) for rule, det in r['problems']]


SKIP_KEYS = {'sources', 'text_frozen', 'citation_audit', 'source_trace', 'changes', 'speakers', 'disagreements'}


def annotate(S, edits):
    """Fix-build helper: for each (snippet, text) write ' (text)' right after the closing quote of every quote that contains snippet
    and has no period written beside it, anywhere in the supervisor dict S except sources and frozen history. Returns the count."""
    C = Cal(((S.get('model') or {}).get('reconciled_inputs')) or {}); n = [0]
    def fix(t):
        for snip, ann in edits:
            for _ in range(20):
                bad = [r for r in scan(t, C, S.get('sources')) if r['problems'] and snip in r['quote'] + "'"]
                if not bad: break
                q = bad[0]['quote']; m = None; j = t.find(q)
                while j >= 0:  # the first copy of the quote with no period beside it (an earlier copy may already carry one)
                    m = re.compile(r"[\"'\u2019\u201d](?![A-Za-z])").search(t, j + len(q))
                    if m and not t[m.end():m.end() + 2] == ' (': break
                    m = None; j = t.find(q, j + 1)
                if not m: break
                t = t[:m.end()] + f' ({ann})' + t[m.end():]; n[0] += 1
        return t
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in SKIP_KEYS: continue
                x[k] = fix(v) if isinstance(v, str) else walk(v)
            return x
        if isinstance(x, list):
            for k, v in enumerate(x): x[k] = fix(v) if isinstance(v, str) else walk(v)
            return x
        return x
    walk(S)
    return n[0]


def all_(D=None):
    import forecast_lint
    rep = {}
    for s, ra in sorted(forecast_lint.current_sets(D).items()):
        try: rep[s] = dict(round=ra, problems=round_problems(ra, s))
        except Exception as e: rep[s] = dict(round=ra, problems=[dict(rule='relative-date-error', where='relative_dates.py', value=f'{type(e).__name__}: {str(e)[:200]}', sentence='')])
    try: json.dump(rep, open(os.path.join(HERE, 'data', 'relative_dates.json'), 'w'), indent=1, default=str)
    except OSError: pass
    return rep


def summary(rep):
    return [f"{s} ({r['round']}) [{p['rule']}] {p['where']}: {p['value']}" for s, r in rep.items() for p in r['problems']]


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'round':
        p = round_problems(a[1], a[2].upper()); print(json.dumps(p, indent=1, default=str)); sys.exit(1 if p else 0)
    elif a[0] == 'all':
        L = summary(all_(a[1] if len(a) > 1 else None)); print('\n'.join(L) or 'clean: every quoted relative date resolved and placed in its period'); sys.exit(1 if L else 0)
    elif a[0] == 'text':
        p = text_problems(' '.join(a[2:]), None if a[1] == '-' else a[1]); print('\n'.join(p) or 'clean'); sys.exit(1 if p else 0)
    else: print(__doc__); sys.exit(1)
