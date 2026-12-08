#!/usr/bin/env python3
"""PreToolUse hook on mcp__hearthbot__request_decision: no decision card without its reasoning laid out first.

Rule (Kilian 2026-11-10, "when you give me cards relevant to valuations i need you to give full context as well as the
sources + reasoning supporting each"; 2026-11-13 "enforce the every card needs reasoning laid out rule in code"):
every decision card follows a message in the thread that gives the full context, and for EACH option its reasoning and
linked sources (and, for a valuation card, its engine-sized effect). A card holds one short line per option, so the
message is where the reasoning lives.

What this hook refuses (the card is never posted; the session gets the list of problems):
  1. no post_message since the last card that went out (the context message must come FIRST, in an earlier step, not
     in the same parallel batch as the card),
  2. no context part (no words before the first option). No length floor: Kilian never set one (2026-12-02: a 120-char
     floor refused a full context message; "i never asked for that fix it"),
  3. an option of the card with no section of its own in the message. A section starts on its own line with the
     option's label, e.g. "**Keep 0.33**: ...", "1. Keep 0.33 - ...", "### Option A: Keep 0.33", "- Keep 0.33: ...",
  4. a section with no reasoning (no words besides links and the label); no length floor,
  5. a section with no source link (http/https URL, or a Markdown link to a project file). Only when no outside source
     can exist (e.g. a pure workflow choice) may the section say "No source: <why>" with a reason,
  6. on a valuation card (is_valuation(): a STRONG valuation word, or a weaker one like target/weight/exit with no
     PROCESS word, or with a covered ticker or $ price named), a section with no sized number (a % or a price).
     A code/process card (about a hook, check, override, nightly, PR, thread, workflow... and not a valuation card) still
     needs 1-4, but no source line (5) and no sized number, since neither exists for it (2026-12-01).
  7. STREET FIGURE (RULES.md 25, Kilian 2026-11-24, after APP's FY2027 revenue ran ~10% above the Street and no card showed
     it): a valuation message that talks about revenue / sales / EPS and names fiscal years (FY2027, FY27, FY2027-29) needs a
     line with "Street" or "consensus" naming each of those years with its figure, or saying none is published (years
     before the current calendar year are actuals and are skipped).
     `judgment_check.py cards` prints those lines (consensus_gap.py).
The text is checked for form only; whether the reasoning is right and the links show what it says is still on the
session (and the gate text agent for model cards).

GATE RULE (Kilian 2026-11-15, SPCX: five cards went out while the citation gate ran, then the gate failed an invented
claim, wrong numbers and missing options in them): no card while the round it is about has a citation gate that is not
clean. The rounds a session works on are found in its transcript (runs/DATE/SYM paths or "script.py ... DATE SYM", and
driver_models/SYM[/quarterly] paths or "drv.py/qdrv.py ... SYM"). Checked: a round the card or its context message names
outright (runs/DATE/SYM, "DATE SYM", "SYM round DATE", driver_models/SYM) is added to the session's; per symbol the
newest research round is checked, plus a driver set only when named outright or built after that round (2026-12-02: an old
driver folder listed earlier in the session is not the round being carded); if the card names no symbol and is a
valuation card: the symbol touched last.
  round runs/DATE/SYM (has supervisor.json): clean = citation_audit.json with clean true and no open_failures, written
     after gate/merged.json and gate/checklist.json (a later merge or re-prep means the gate is running again);
  driver set driver_models/SYM[/quarterly]: clean = gate.json with clean true, written after set.json.
Exception (the gate-round cap (gate_rounds.py), Kilian 2026-11-18): after gate round 2, when every row still open is a must-card row
(gate/must_card.json: unsupported / trend_only / back_solved), the round counts as clean for cards: those rows are carded now.
Also from gate round 2 on, after the fix pass (citation_audit.json newer than the merge), a round whose every open row is a
must-card row or is named by one of the set's open cards (judgment_calls_for_kilian gate_rN_row / gate_row) counts as clean
for cards (2026-12-03, AMZN 12-02: rows only Kilian's answer could close, and no card allowed while they were open).
Open (no gate yet or still running) or failed -> refused. A card that is not gated (e.g. a driver-set approval before
the build) needs a logged override:
    python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py allow-ungated --why "<what the card is and why no gate applies>"
which lets exactly the next card past the gate check (the reasoning check still applies).
Status of a round: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py gate-status DATE SYM | drv SYM [quarterly]

Override (only when Kilian asked in words for a bare card): run
    python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py allow-next --why "<Kilian's words and when>"
in this session; it logs to valuation/data/rule_overrides.jsonl and lets exactly the next card through.

Test a draft before posting:
    python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py draft MSG.md "Label 1" "Label 2" [--valuation]
Model cards from supervisor.json: `python3 valuation/judgment_check.py cards D SYM` prints a message in this form.
CLOUD THREADS (2026-12-08, "Enforce tracing releases to every driver": three cards refused with "No context message" after a
correct one went out): a cloud thread runs Claude Code as a tool server (`claude mcp serve --session-tunnel`) and writes
no session transcript, so transcript_path names a file that does not exist and every card looked message-less. The same
script therefore also runs as a PostToolUse hook (every tool) and keeps its own log of what it needs, in the transcript's
format: messages, cards, close_decision calls, allow-next / allow-ungated runs, and the round references of other calls.
    STATE_DIR/<session id>.jsonl   (STATE_DIR = $CARD_CHECK_STATE_DIR or /tmp/thread-guard-cards)
PostToolUse fires only for calls that went out, so a refused card or failed post is never logged. The checks read the
real transcript when it exists and is not empty, and this log otherwise.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_card_check.py
"""
import datetime as dt, glob, json, os, re, sys, uuid

CARD_TOOL = 'mcp__hearthbot__request_decision'
MSG_TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message')
WORDS = re.compile(r'[A-Za-z]{2,}')  # presence only: no character floors (Kilian 2026-12-02)
VALUATION = re.compile(r'research target|price target|\btarget\b|valuation|driver|multiple|forecast|\beps\b|margin|'
                       r'revenue|capex|guid(?:e|ance)|exit|weight|sizing|position|\bRT\b', re.I)
# Words that mean a valuation call whatever else the card is about. The rest of VALUATION (target, exit, weight, sizing,
# position, driver, multiple, guide, RT) also name code and process things ("the go-live publish of a finished target",
# "the nightly market-hours stop"), so on their own they make a valuation card only when no PROCESS word is there or a
# covered ticker or a $ price is named (2026-12-01: a card on removing a nightly --why override was held to valuation form).
STRONG = re.compile(r'research target|price target|valuation|forecast|\beps\b|margin|revenue|capex|guidance|\bP/E\b|'
                    r'EV/EBITDA|\bFCF\b|\bstop[- ]loss|take[- ]profit|\$\s?\d', re.I)
PROCESS = re.compile(r'\b(?:code|hook|script|check|test|override|nightly|cron|job|plugin|PR|pull request|commit|merge|branch|'
                     r'repo|thread|workflow|card|rule|refus\w*|flag|log|file|folder|run|publish|schedule|market[- ]hours)\b', re.I)
SIZED = re.compile(r'[+\-−]?\d+(?:\.\d+)?\s?%|\$\s?\d|\b\d+\.\d+\b|\bbp\b|\b\d+\s?bps?\b', re.I)
URL = re.compile(r'https?://[^\s)\]>]+')
MDLINK = re.compile(r'\[[^\]]+\]\(([^)\s]+)\)')
REVEPS = re.compile(r'\brevenues?\b|\bsales\b|\beps\b', re.I)
FYR = re.compile(r'\bFY\s?(20\d\d|\d\d)(?:\s?[-\u2013]\s?(?:FY\s?)?(20\d\d|\d\d))?\b', re.I)
STREET = re.compile(r'\bstreet\b|\bconsensus\b', re.I)
STREET_OK = re.compile(r'\d|none published|no consensus', re.I)
NOSRC = re.compile(r'no (?:outside )?sources?\s*[:\-–—]\s*(.+)', re.I)
ALLOW_CMD = re.compile(r'card_check\.py\s+allow-next\b')
UNGATED_CMD = re.compile(r'card_check\.py\s+allow-ungated\b')
VAL = os.environ.get('CARD_CHECK_VAL_DIR', '/mnt/project-files/valuation')
SYM = r'[A-Z][A-Z0-9]{0,6}(?:\.[A-Z])?'
ROUND_REF = re.compile(r'\b(20\d\d-\d\d-\d\d)(?:/|[ \t]+)(' + SYM + r')\b')
DRV_REF = re.compile(r'driver_models/(' + SYM + r')(/quarterly)?\b|\b(q?)drv\.py[ \t]+[\w-]+[ \t]+(' + SYM + r')\b')
STATE_DIR = os.environ.get('CARD_CHECK_STATE_DIR', '/tmp/thread-guard-cards')
LOG = os.environ.get('CARD_CHECK_LOG', '/mnt/project-files/valuation/data/rule_overrides.jsonl')
# a line that opens an option section: optional quote/bullet/number/heading/bold/"Option X:", then the label
PREFIX = (r'^[ \t>]*(?:[-*+•]|\d+[.)])?[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*|__|\*)?[ \t]*'
          r'(?:option[ \t]*\w{0,2}[ \t]*[:.)\-–—]?[ \t]*(?:\*\*|__)?[ \t]*)?[(\[\"“\']?[ \t]*')


def _label_re(label):
    words = re.findall(r'\w+|[^\w\s]', label)
    words = [re.escape(w) for w in words if re.match(r'\w', w)] or [re.escape(label.strip())]
    # leading punctuation of the label ("$1M-customer growth", "+5% capex", "~30x") is matched as written, or left out
    lead = re.match(r'[^\w\s]+', label.strip())
    lead = r'(?:' + re.escape(lead.group(0)) + r'[ \t]*)?' if lead else ''
    return re.compile(PREFIX + lead + r'[\W_]*'.join(words), re.I | re.M)


def fiscal_years(text):
    """FY2027 / FY27 / FY2027-29 / FY27-FY29 -> {2027, 2028, 2029}."""
    out = set()
    for a, b in FYR.findall(text or ''):
        a = int(a) + (2000 if len(a) == 2 else 0); b = (int(b) + (2000 if len(b) == 2 else 0)) if b else a
        out |= set(range(a, b + 1)) if 0 <= b - a <= 10 else {a}
    return out


def street_missing(text):
    """Fiscal years a revenue / EPS message names with no Street line (RULES.md 25) -> sorted list ([] = fine)."""
    text = text or ''
    if not REVEPS.search(text): return []
    named = {y for y in fiscal_years(text) if y >= dt.date.today().year}  # past fiscal years are actuals: no Street line needed
    if not named: return []
    have = set()
    for line in text.splitlines():
        if STREET.search(line) and STREET_OK.search(FYR.sub('', line)): have |= fiscal_years(line)
    return sorted(named - have)


FILEPATH = re.compile(r'[\w.\-]*(?:/[\w.\-]+)+\.(?:py|jsonl?|md|html|csv|xlsx|sh|txt)\b|\bvaluation/')


def tickers():
    """Names with a driver model or a research round (folder names under driver_models/ and runs/DATE/)."""
    out = set()
    for d in [os.path.join(VAL, 'driver_models')] + sorted(glob.glob(os.path.join(VAL, 'runs', '20*')))[-3:]:
        try: out |= {n for n in os.listdir(d) if re.fullmatch(r'[A-Z][A-Z0-9]{0,6}(?:\.[A-Z])?', n)}
        except OSError: pass
    return out


def is_valuation(text):
    """A valuation card (sources, sized numbers and Street lines required) or a code/process card (context and
    reasoning per option required). Strong valuation words always make it a valuation card; weak ones (target, weight,
    exit, ...) do unless the text is about process and names no covered ticker and no $ price."""
    text = FILEPATH.sub(' ', text or '')  # "valuation/nightly.py" names a folder, not a valuation
    if STRONG.search(text): return True
    if not VALUATION.search(text): return False
    if not PROCESS.search(text): return True
    return any(re.search(r'(?<![A-Za-z0-9$])' + re.escape(t) + r'(?![A-Za-z0-9])', text) for t in tickers())


def problems(text, labels, valuation=None, process=False):
    """Form problems of a context message for a card with these option labels ([] = fine)."""
    text = text or ''
    P = []
    starts = []
    for i, lab in enumerate(labels):
        m = _label_re(lab).search(text)
        if not m:
            P.append(f'option {i + 1} "{lab}" has no section of its own: start a line with the label, '
                     f'e.g. "**{lab}**: <reasoning> <source link>"')
        else:
            starts.append((m.start(), m.end(), i))
    starts.sort()
    first = starts[0][0] if starts else len(text)
    ctx = URL.sub('', text[:first]).strip()
    if not WORDS.search(ctx):
        P.append(f'no context before the first option: say what the item is, how it '
                 f'enters the model or the work, what is booked now and on what evidence, and why it is a call')
    if valuation is None:
        valuation = is_valuation(text)
    process = process or not valuation and bool(PROCESS.search(text))
    for k, (s, e, i) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(text)
        sec, lab = text[e:end], labels[i]
        prose = MDLINK.sub(lambda m: m.group(0).split('](')[0], sec)
        prose = re.sub(r'\s+', ' ', URL.sub('', prose)).strip()
        nos = NOSRC.search(sec)
        if not WORDS.search(prose[len(lab):] if prose.lower().startswith(lab.lower()) else prose):
            P.append(f'option {i + 1} "{lab}": no reasoning: why for and against it')
        if not process and not (URL.search(sec) or MDLINK.search(sec)):  # a code/process card has no outside source
            if not nos or not WORDS.search(nos.group(1)):
                P.append(f'option {i + 1} "{lab}": no linked source (a URL, or "No source: <why none can exist>")')
        if valuation and not SIZED.search(sec):
            P.append(f'option {i + 1} "{lab}": valuation card but no sized number (its research target (12m) or % effect)')
    if valuation:
        miss = street_missing(text)
        if miss:
            P.append('no Street figure for ' + ', '.join(f'FY{y}' for y in miss) + ' (RULES.md 25, Kilian 2026-11-24): a revenue / EPS card '
                     'shows the consensus for each year it names, e.g. "Street FY2027 revenue ($M): 10,470 (Zacks, 2026-11-24); booked 11,494 '
                     '(+9.8% vs Street)", or "no consensus published"; `python3 /mnt/project-files/valuation/judgment_check.py cards D SYM` prints them')
    return P


# ---------- transcript ----------

def _entries(path):
    try:
        for line in open(path, encoding='utf-8'):
            try: yield json.loads(line)
            except ValueError: continue
    except OSError:
        return


def _blocks(e):
    c = (e.get('message') or {}).get('content')
    return c if isinstance(c, list) else []


def _why(cmd):
    m = re.search(r'--why[ =](["\'])(.+?)\1', cmd, re.S)
    return m.group(2) if m else ''


def scan(path):
    """Since the last card that went out: the last context message text and whether an allow-next ran (and its why)."""
    uses, results = [], {}
    for e in _entries(path):
        for b in _blocks(e):
            if b.get('type') == 'tool_use':
                uses.append(b)
            elif b.get('type') == 'tool_result':
                results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    # the card being checked has no result yet; earlier cards count only if they went out
    last_card = max((k for k, u in enumerate(uses) if u.get('name') == CARD_TOOL and ok(u)), default=-1)
    msg, allow = None, None
    for u in uses[last_card + 1:]:
        n, inp = u.get('name'), u.get('input') or {}
        if n in MSG_TOOLS and (u.get('id') not in results or ok(u)) and inp.get('text'):
            msg = inp['text']
        elif n == 'Bash' and ALLOW_CMD.search(inp.get('command', '')) and ok(u):
            allow = _why(inp.get('command', ''))
    return msg, allow


def scan_gate(path):
    """Rounds this session touched, in order of last mention: [('run', DATE, SYM) | ('drv', SYM, quarterly)], and the
    why of an allow-ungated that ran since the last card that went out (None if none)."""
    uses, results = [], {}
    for e in _entries(path):
        for b in _blocks(e):
            if b.get('type') == 'tool_use': uses.append(b)
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    last_card = max((k for k, u in enumerate(uses) if u.get('name') == CARD_TOOL and ok(u)), default=-1)
    seen, allow = {}, None
    for k, u in enumerate(uses):
        if u.get('name') == CARD_TOOL: continue
        t = json.dumps(u.get('input') or {}).replace('\\/', '/')
        for m in ROUND_REF.finditer(t):
            key = ('run', m.group(1), m.group(2))
            if os.path.exists(f'{VAL}/runs/{key[1]}/{key[2]}/supervisor.json'):
                seen.pop(key, None); seen[key] = k
        for m in DRV_REF.finditer(t):
            key = ('drv', m.group(1), bool(m.group(2))) if m.group(1) else ('drv', m.group(4), m.group(3) == 'q')
            if os.path.isdir(f'{VAL}/driver_models/{key[1]}'):
                seen.pop(key, None); seen[key] = k
        if k > last_card and u.get('name') == 'Bash' and UNGATED_CMD.search((u.get('input') or {}).get('command', '')) and ok(u):
            allow = _why(u['input']['command'])
    return list(seen), allow


def _mt(p):
    try: return os.path.getmtime(p)
    except OSError: return None


def _load(p):
    try: return json.load(open(p))
    except (OSError, ValueError): return None


def gate_status(key):
    """(state, detail) for one round: state is 'clean', 'open' or 'failed'."""
    if key[0] == 'run':
        _, d, s = key
        rd = f'{VAL}/runs/{d}/{s}'; gd = f'{rd}/gate'; name = f'runs/{d}/{s}'
        a, ta = _load(f'{rd}/citation_audit.json'), _mt(f'{rd}/citation_audit.json')
        merged, tm, tc = _load(f'{gd}/merged.json'), _mt(f'{gd}/merged.json'), _mt(f'{gd}/checklist.json')
        if a and a.get('clean') is True and not a.get('open_failures') and all(t is None or ta >= t for t in (tm, tc)):
            return 'clean', f'{name}: citation_audit.json clean ({a.get("checked")} checked)'
        # the gate-round cap (gate_rounds.py) (Kilian 2026-11-18): after gate round 2, unsupported / trend_only / back_solved rows are must-card items
        # (gate/must_card.json). They are the blockers, so a card for them goes out now instead of waiting for a clean gate.
        mc = _load(f'{gd}/must_card.json'); MUST = ('unsupported', 'trend_only', 'back_solved')
        if mc and mc.get('items') and merged is not None and (tc is None or tm >= tc):
            if a and ta and (tm is None or ta >= tm): left = [f for f in (a.get('open_failures') or []) if f.get('status') != 'accepted_by_kilian']
            else: left = merged.get('failures') or []
            if left and all(f.get('result') in MUST for f in left):
                return 'clean', f'{name}: only must-card rows open ({len(left)}, gate round {mc.get("round")}; the gate-round cap (gate_rounds.py)): card them now'
        # 2026-12-03 (AMZN 12-02: after round 3 the open rows were a back-solved guide use, a report date only Kilian could state and
        # an engine finding fixed in code; each could close only on his answer, and no card could go out while they were open): from
        # gate round 2 on, once the fix pass has run (citation_audit.json written after the merge), a round whose every open row is a
        # must-card row or is named by one of the set's own cards (judgment_calls_for_kilian gate_rN_row / gate_row) counts as clean
        # for cards. Those cards are the only route left; any open row no card names still refuses.
        if a and ta and (tm is None or ta >= tm) and (tc is None or (tm or 0) >= tc) and _gate_round(rd) >= 2:
            left = [f for f in (a.get('open_failures') or []) if f.get('status') != 'accepted_by_kilian']
            rows = _card_rows(_load(f'{rd}/supervisor.json') or {})
            if left and all(f.get('result') in MUST or any(_row_match(r, f) for r in rows) for f in left):
                return 'clean', (f'{name}: every open row ({len(left)}, gate round {_gate_round(rd)}) is a must-card row or is named by '
                                 f'one of the set\'s cards: card them now')
        if a and ta and (a.get('clean') is False or a.get('open_failures')) and (tm is None or ta >= tm):
            n_ = len(a.get("open_failures") or a.get("failures") or [])
            return 'failed', (f'{name}: citation_audit.json not clean ({n_} open failures)' + (
                '; from gate round 2 on, a row only Kilian can close goes on a card: add one to judgment_calls_for_kilian with '
                'gate_rN_row = the row\'s item text, and the card can go out' if _gate_round(rd) >= 2 else ''))
        if merged is not None and (ta is None or tm > ta):
            nf = len(merged.get('failures') or [])
            if nf: return 'failed', (f'{name}: gate merged with {nf} failures and no clean citation_audit.json since '
                                     f'(fix agent on gate/brief_fix.md, then a clean citation_audit.json)')
            return 'open', f'{name}: gate merged clean but citation_audit.json was not written'
        if tc is not None:
            return 'open', f'{name}: gate is running (gate/checklist.json prepared, not merged yet)'
        return 'open', f'{name}: no citation gate has run on this round'
    _, s, q = key
    base = f'{VAL}/driver_models/{s}' + ('/quarterly' if q else ''); name = base.split('valuation/')[-1]
    g, tg, ts = _load(f'{base}/gate.json'), _mt(f'{base}/gate.json'), _mt(f'{base}/set.json')
    if ts is None and g is None:
        return 'clean', f'{name}: no set.json (nothing to gate)'
    if g is None:
        return 'open', f'{name}: set.json has no gate.json (driver-set gate not run)'
    if ts is not None and ts > tg:
        return 'open', f'{name}: set.json changed after gate.json (re-run the driver-set gate)'
    if g.get('clean') is not True:
        return 'failed', f'{name}: gate.json clean={g.get("clean")}, open: {"; ".join(map(str, g.get("open") or []))[:300]}'
    return 'clean', f'{name}: gate.json clean'


def _gate_round(rd):
    """Gate rounds logged for a round folder (update.json gate_rounds), or the round in gate/must_card.json."""
    u = _load(f'{rd}/update.json') or {}; mc = _load(f'{rd}/gate/must_card.json') or {}
    return max(len(u.get('gate_rounds') or []), int(mc.get('round') or 0))


def _norm(t): return re.sub(r'[^a-z0-9.%$]+', ' ', str(t or '').lower()).strip()


def _row_match(row, f):
    """A card's gate row names this open gate row (same test as small_flag._row_match)."""
    a, b = _norm(row), _norm(f.get('item'))
    if not a or not b: return False
    return a == b or a in b or b in a or a == _norm(f"{f.get('item')} = {f.get('value')}")


def _card_rows(S):
    """Gate rows the set's open cards are about: judgment_calls_for_kilian[].gate_rN_row / gate_row."""
    out = []
    for c in S.get('judgment_calls_for_kilian') or []:
        if not isinstance(c, dict) or str(c.get('status') or '').lower().startswith(('decided', 'withdrawn')): continue
        out += [v for k, v in c.items() if (re.fullmatch(r'gate_r\d+_row', str(k)) or k == 'gate_row') and isinstance(v, str) and v.strip()]
    return out


SYM_DATE = re.compile(r'\b(' + SYM + r')[ \t]+(?:update[ \t]+)?(?:round[ \t]+)?(?:(?:dated|of|from|on)[ \t]+)?(20\d\d-\d\d-\d\d)\b')


def named_rounds(text):
    """Rounds the card or its context message names outright (runs/DATE/SYM, "DATE SYM", "SYM round DATE",
    driver_models/SYM[/quarterly]) that exist on disk -> [key]."""
    out = []
    def add(k):
        if k not in out: out.append(k)
    for m in ROUND_REF.finditer(text):
        if os.path.exists(f'{VAL}/runs/{m.group(1)}/{m.group(2)}/supervisor.json'): add(('run', m.group(1), m.group(2)))
    for m in SYM_DATE.finditer(text):
        if os.path.exists(f'{VAL}/runs/{m.group(2)}/{m.group(1)}/supervisor.json'): add(('run', m.group(2), m.group(1)))
    for m in DRV_REF.finditer(text):
        k = ('drv', m.group(1), bool(m.group(2))) if m.group(1) else ('drv', m.group(4), m.group(3) == 'q')
        if os.path.isdir(f'{VAL}/driver_models/{k[1]}'): add(k)
    return out


def _sym(k):
    return k[2] if k[0] == 'run' else k[1]


def _built(k):
    """When a round was last built: update.json / supervisor.json of a run, set.json of a driver set (None if absent)."""
    if k[0] == 'run':
        ts = [_mt(f'{VAL}/runs/{k[1]}/{k[2]}/{f}') for f in ('update.json', 'supervisor.json')]
    else:
        ts = [_mt(f'{VAL}/driver_models/{k[1]}' + ('/quarterly' if k[2] else '') + '/set.json')]
    ts = [t for t in ts if t is not None]
    return max(ts) if ts else None


def gate_problems(rounds, text, valuation):
    """Rounds the card is about whose gate is not clean -> list of details ([] = fine).
    2026-12-02 (CRDO xAI cards refused because the session had listed the old October driver_models/CRDO folder, which
    has no gate.json): the card checks only the round it is about. Per symbol the card or its context message names:
    the newest research round among those the session touched and those the text names outright; a driver set only when
    the text names it or it was built after that research round (an older driver set is not the work being carded).
    A genuinely ungated round the card is about is still refused."""
    explicit = named_rounds(text)
    syms = {_sym(k) for k in rounds}
    named = {s for s in syms if re.search(r'(?<![A-Za-z0-9])' + re.escape(s) + r'(?![A-Za-z0-9])', text)}
    pick = [k for k in rounds if _sym(k) in named]
    if not pick and not explicit and valuation and rounds:
        ls = _sym(rounds[-1])
        pick = [k for k in rounds if _sym(k) == ls]
    newest = {}
    for k in pick + explicit:  # one research round per symbol: the newest
        if k[0] == 'run' and k[1] >= newest.get(k[2], ('run', '', ''))[1]: newest[k[2]] = k
    drv = [k for k in explicit if k[0] == 'drv']
    for k in pick:
        if k[0] != 'drv' or k in drv: continue
        r = newest.get(k[1]); tr, td = (_built(r) if r else None), _built(k)
        if r is None or tr is None or (td is not None and td > tr): drv.append(k)
    return [d for st, d in map(gate_status, list(newest.values()) + drv) if st != 'clean']


CLOSE_TOOL = 'mcp__hearthbot__close_decision'
CMSG = re.compile(r'cmsg_[A-Za-z0-9]{10,}')


def _card_key(inp):
    return (str(inp.get('question', '')).strip(),
            tuple(str(o.get('label', '')).strip() for o in inp.get('options') or [] if isinstance(o, dict)))


def is_repost(path, inp):
    """True when this card repeats (same question and labels) a card that already went out and whose old copy was
    withdrawn with close_decision (no `chose`). Kilian 11-19 (rule 5): never close and reopen cards, so such a re-post
    is refused (it was allowed 11-18 for the old open_cards_stop.py re-post instruction)."""
    uses, results = [], {}
    for e in _entries(path):
        for b in _blocks(e):
            if b.get('type') == 'tool_use': uses.append(b)
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    key, ids, withdrawn = _card_key(inp), set(), set()
    for u in uses:
        i = u.get('input') or {}
        if u.get('name') == CARD_TOOL and ok(u) and _card_key(i) == key:
            c = results[u['id']].get('content')
            ids.update(CMSG.findall(c if isinstance(c, str) else json.dumps(c)))
        elif u.get('name') == CLOSE_TOOL and ok(u) and i.get('chose') is None and i.get('message_id'):
            withdrawn.add(i['message_id'])
    return bool(ids & withdrawn)


# ---------- own log (cloud threads have no transcript on disk) ----------

def state_path(ev):
    sid = str(ev.get('session_id') or os.environ.get('CLAUDE_CODE_SESSION_ID') or 'session')
    return os.path.join(STATE_DIR, re.sub(r'[^\w.-]', '_', sid) + '.jsonl')


def transcript(ev):
    """The session transcript when it is on disk and not empty, else this hook's own log of the session."""
    tp = str(ev.get('transcript_path') or '')
    try:
        if tp and os.path.getsize(tp) > 0: return tp
    except OSError:
        pass
    return state_path(ev)


def record(ev):
    """PostToolUse: log the parts of a call that went out which the card checks read, as a tool_use + tool_result pair."""
    name, inp = str(ev.get('tool_name') or ''), ev.get('tool_input') or {}
    if not isinstance(inp, dict): return
    if name in MSG_TOOLS + (CARD_TOOL, CLOSE_TOOL):
        keep = inp
    elif name == 'Bash' and (ALLOW_CMD.search(str(inp.get('command', ''))) or UNGATED_CMD.search(str(inp.get('command', '')))):
        keep = {'command': str(inp['command'])}
    else:
        t = json.dumps(inp).replace('\\/', '/')
        refs = [m.group(0) for m in ROUND_REF.finditer(t)] + [m.group(0) for m in DRV_REF.finditer(t)]
        if not refs: return
        keep = {'refs': '\n'.join(refs)}
    uid = str(ev.get('tool_use_id') or 'tg_' + uuid.uuid4().hex)
    resp = ev.get('tool_response')
    content = resp if isinstance(resp, str) else json.dumps(resp)
    rows = [{'type': 'assistant', 'message': {'role': 'assistant', 'content': [
                {'type': 'tool_use', 'id': uid, 'name': name, 'input': keep}]}},
            {'type': 'user', 'message': {'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': uid, 'content': content, 'is_error': False}]}}]
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(state_path(ev), 'a', encoding='utf-8') as f:
            for r in rows: f.write(json.dumps(r) + '\n')
    except OSError:
        pass


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason': reason}}))


def hook():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    if ev.get('hook_event_name') == 'PostToolUse':
        return record(ev)
    if ev.get('tool_name') != CARD_TOOL: return
    inp = ev.get('tool_input') or {}
    path = transcript(ev)
    labels = [str(o.get('label', '')) for o in inp.get('options') or [] if isinstance(o, dict)]
    if is_repost(path, inp):
        deny('CARD REFUSED (project rule 5, Kilian 11-19: "why are you closing and reopening every card" ... "if '
             'there are multiple cards just wait until i respond to all of them"). This card repeats one you withdrew. '
             'Do not re-post cards: leave the set as first posted and wait until Kilian has answered all of them.')
        return
    msg, allow = scan(path)
    rounds, ungated = scan_gate(path)
    card_text = ' '.join([str(inp.get('question', '')), str(inp.get('reason', ''))] + labels +
                         [str(o.get('consequence', '')) for o in inp.get('options') or [] if isinstance(o, dict)])
    G = [] if ungated is not None and len(ungated.strip()) >= 20 else \
        gate_problems(rounds, card_text + ' ' + (msg or ''), is_valuation(card_text + ' ' + (msg or '')))
    gate_txt = ('' if not G else
                'CARD REFUSED (project rule, Kilian 11-15: no card while its round\'s citation gate is open or flagged). '
                'Not clean:\n- ' + '\n- '.join(G) + '\nFix: wait for the gate, run the fix agent until citation_audit.json '
                '(or driver_models gate.json) is clean, re-check the card\'s numbers and options against the fixed set, '
                'then post the context message and the card. Only for a card no gate covers (e.g. a driver-set approval '
                'before the build): python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py allow-ungated --why "<what the card is, why no gate>"\n')
    if allow is not None and len(allow.strip()) >= 20:
        if gate_txt: deny(gate_txt)
        return  # logged when allow-next ran
    head = ('CARD REFUSED (project rule, Kilian 11-10/11-13: every card comes with its reasoning laid out). ')
    how = ('\nFix: post a message FIRST (its own step, not in the same batch as the card) with the context, then one '
           'section per option starting on its own line with the option label, each with its reasoning, linked '
           'sources and, for a valuation card, its sized research target (12m) / % effect. Then post the card again. '
           'Check a draft with: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py draft MSG.md "' + '" "'.join(labels) + '"')
    if msg is None:
        deny(gate_txt + head + 'No context message was posted since the last card.' + how)
        return
    P = problems(msg, labels, valuation=is_valuation(card_text + ' ' + msg))
    if P:
        deny(gate_txt + head + 'The last message posted has these problems:\n- ' + '\n- '.join(P) + how)
    elif gate_txt:
        deny(gate_txt)


# ---------- CLI ----------

def allow_next(why, rule='card-reasoning'):
    if len(why.strip()) < 20:
        sys.exit('REFUSED: --why must say ' + ('what Kilian asked for and when' if rule == 'card-reasoning' else
                                              'what the card is and why no citation gate covers it') + ' (20+ chars).')
    row = dict(utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), rule=rule, why=why,
               session=os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', ''))
    try:
        with open(LOG, 'a') as f: f.write(json.dumps(row) + '\n')
    except OSError as e:
        sys.exit(f'REFUSED: could not log the override to {LOG} ({e}).')
    print('Logged. The next decision card in this session goes through without the ' +
          ('reasoning check' if rule == 'card-reasoning' else 'citation-gate check') + '; the one after is checked again.')


def main(a):
    if not a:
        return hook()
    if a[0] == 'allow-next':
        why = a[a.index('--why') + 1] if '--why' in a and a.index('--why') + 1 < len(a) else ''
        return allow_next(why)
    if a[0] == 'allow-ungated':
        why = a[a.index('--why') + 1] if '--why' in a and a.index('--why') + 1 < len(a) else ''
        return allow_next(why, 'card-gate')
    if a[0] == 'gate-status' and len(a) >= 3:
        key = ('drv', a[2].upper(), len(a) > 3 and a[3] == 'quarterly') if a[1] == 'drv' else ('run', a[1], a[2].upper())
        st, d = gate_status(key); print(st.upper() + ': ' + d); sys.exit(0 if st == 'clean' else 1)
    if a[0] == 'draft' and len(a) >= 3:
        val = '--valuation' in a
        labels = [x for x in a[2:] if x != '--valuation']
        P = problems(open(a[1], encoding='utf-8').read(), labels, valuation=True if val else None)
        print('OK: the card can go out after this message.' if not P else 'PROBLEMS:\n- ' + '\n- '.join(P))
        sys.exit(1 if P else 0)
    sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
