#!/usr/bin/env python3
"""PreToolUse hook: Kilian's wording rules on everything he reads (replies, edits, cards, widgets, checklists, Claude Docs).

Moved from project memory into code (Kilian 2026-11-16: "put this and anything else in memory in code if you can to save
space"). Each rule below was a standing memory rule; the hook refuses the call and says what to write instead.

  research-target  "fair value" / "FV"            -> "research target (12m)"            (Kilian 10-22, 10-23)
  upside-downside  "bull"/"bear" (case, scenario)  -> "upside"/"downside"; the verb "bear on/the/out" is fine (10-30)
  times-et         a time in UTC / GMT / "Z"       -> ET, e.g. "2:25pm ET" (UTC-5 since Nov 1)             (10-29)
  no-lint          "lint"                          -> "the guide-anchor check" / "the forecast checks"      (11-09)
  no-fees          trading fees / commissions      -> never mention fees (fees are zero for sizing)
  agent-views      offering ~0x research weight, market-only sizing or dropping the agent forecasts      (11-09)
  obvious-question a yes/no permission question ("Should I fix it?", "Want me to ...?") in a message: do it and say so
                   (Kilian 2026-11-30 "if you ask me a question you should always consider what the most likely answer is
                   first stop wasting my time with this stuff" / "I need you to enforce this strictly"; RULES 49).
                   Decision cards (request_decision) are not checked for it: a card is for a real choice.
  no-promise       "from now on I'll ...", "going forward I will ...", "won't happen again", "I'll make sure": a promise
                   about future behavior is allowed only when code enforces it (Kilian 2026-11-30 "stop saying stuff like
                   this when it's not true unless it is forcibly fixed"); override with --why naming the enforcing hook or
                   check and its commit.
  close-enough     "close enough", "good enough", "immaterial", "negligible", "rounding error" about a model gap: name the gap
                   with its size and fix it (Kilian 2026-11-30 "THERE IS NO 'CLOSE ENOUGH', THAT IS NOT ACCEPTABLE").
  upside-label     a % called upside/downside with no "vs last price" (last close, spot, current or live price) in the same
                   sentence: a % next to a target change is only that change; upside vs the last price is labelled as such
                   (Kilian 2026-11-30, REPORTING %; RULES 12).
  trade-quote      "buy|sell|trim|add N SYM" in a message or card where N is not on the page's next-share table (live-out
                   sizing_breakdown.json add/trim rungs, patch.json, the page's swap test) or a logged fill in trades.json:
                   trades are quoted from the page only (RULES 38). Fails closed when the table cannot be read.

Not checked: URLs, Markdown link targets and `inline code` / ``` blocks (file and key names keep fair_value, bull/bear
aliases, forecast_lint.py). Quoting Kilian's own words or an outside title verbatim is the only reason for an override:
    python3 .claude/hooks/wording_check.py allow-next --why "<what is quoted and why it must stay verbatim>"
logs to valuation/data/rule_overrides.jsonl (rule wording) and lets exactly the next checked call through.
Check a draft: python3 .claude/hooks/wording_check.py draft FILE      Tests: python3 .claude/hooks/test_wording_check.py
"""
import datetime as dt, json, os, re, sys

TOOLS = re.compile(r'^mcp__hearthbot__(post_message|edit_message|request_decision|post_widget|update_progress_checklist|'
                   r'rename_thread)$|^mcp__Claude_Docs__(batch|update)$')
SKIP_KEYS = {'id', 'opId', 'ref', 'url', 'container', 'kind', 'message_id', 'thread_id', 'engine', 'version', 'object',
             'answering', 'attached_outputs', 'emoji', 'user', 'type'}
LOG = os.environ.get('CARD_CHECK_LOG', '/mnt/project-files/valuation/data/rule_overrides.jsonl')
ALLOW_CMD = re.compile(r'wording_check\.py\s+allow-next\b')
I = re.I
RULES = [
    ('research-target', re.compile(r'\bfair[ -]values?\b', I), 'say "research target (12m)", never fair value'),
    ('research-target', re.compile(r'\bFVs?\b'), 'say "research target (12m)" (or RT), never FV'),
    ('upside-downside', re.compile(r'\bbull(?:ish|s)?\b|\bbearish\b|\bbears?\b(?!\s+(?:on|in mind|the|out|with|down|fruit)\b)', I),
     'say upside/downside, never bull/bear'),
    ('times-et', re.compile(r'\b\d{1,2}:\d{2}(?::\d{2})?\s?(?:UTC|GMT|Z)\b|\b\d{1,2}(?::\d{2})?\s?(?:am|pm)?\s?(?:UTC|GMT)\b'
                            r'|\bT\d{2}:\d{2}(?::\d{2})?Z\b|\bUTC\b', I),
     'give times in ET, e.g. "2:25pm ET" (UTC-5 since Nov 1)'),
    ('no-lint', re.compile(r'\blint(?:s|ed|ing|er)?\b', I), 'never say "lint": say "the guide-anchor check", "the forecast '
     'checks", "flag", "logged exception"'),
    ('no-fees', re.compile(r'\b(?:trading|transaction|broker(?:age)?|per[- ]trade|round[- ]trip|execution)\s+(?:fees?|costs?|commissions?)\b'
                           r'|\bfees?\b(?=[^.\n]{0,40}\b(?:trade|trades|trading|sizing|order|orders|fill|fills|broker)\b)'
                           r'|\b(?:trade|trades|trading|sizing|order|orders|fill|fills|broker)\b[^.\n]{0,40}\bfees?\b'
                           r'|\bcommissions?\b(?=[^.\n]{0,40}\b(?:trade|trades|trading|broker|order|fill)\b)', I),
     'never mention fees (they are zero for sizing)'),
    ('agent-views', re.compile(r'\b0(?:\.0+)?\s?x\s+(?:research|alpha|conviction)\b|\bresearch weight\s+(?:of\s+)?(?:~\s?)?0(?:\.0+)?\b(?!\.\d)'
                               r'|\b(?:pure|market)[- ]only\s+(?:sizing|market|weights?)\b|\bpure[- ]market\s+(?:sizing|option|weights?)\b'
                               r'|\b(?:drop|cut|remove|strip|without|zero)\s+(?:out\s+)?(?:the\s+)?agents?(?:\'s|s\')?\s+'
                               r'(?:forecasts?|views?|legs?|research)\b', I),
     'never suggest cutting out the agent forecasts (no ~0x research weight / market-only sizing options); keep research '
     'weight inside 0.5-1x'),
    ('obvious-question', re.compile(r'(?:^|[.!:\n]\s*|\bor\s+|\b(?:so|ok|okay),?\s+)(?:should|shall|can|could|may)\s+I\b[^?\n]{0,240}\?'
                                    r'|\b(?:do|would)\s+you\s+(?:want|like)\s+me\s+to\b[^?\n]{0,240}\?'
                                    r'|(?:^|[.!:\n]\s*)(?:want|ok|okay)\s+(?:me\s+to|to|if\s+I)\b[^?\n]{0,240}\?'
                                    r'|\b(?:go\s+ahead|proceed)\s*(?:with\s+[^?\n]{0,120})?\?'
                                    r'|\bshould\s+(?:this|that|it)\s+be\s+(?:fixed|done|added|changed)\b[^?\n]{0,120}\?', I | re.M),
     'do not ask Kilian a yes/no question whose likely answer is yes (RULES 49): do it, say in one line that you did, and '
     'let him stop you. A genuine either/or choice goes on a decision card with a recommendation'),
]
RULES.append(('no-promise', re.compile(r"\b(?:from now on|going forward|in (?:the )?future|next time|from here on)\b[^.\n]{0,80}\bI(?:'ll| will| won't| will not| am going to)\b"
                                     r"|\bI(?:'ll| will)\s+(?:always|never|make sure|remember|be sure)\b"
                                     r"|\b(?:won't|will not|never) happen again\b|\bI(?:'ve| have) learned\b|\blesson learned\b", I),
              'no promise about future behavior unless code enforces it: name the hook/check and commit that does, or say '
              'nothing (Kilian 2026-11-30 "stop saying stuff like this when it\'s not true unless it is forcibly fixed")'))
RULES.append(('close-enough', re.compile(r"\b(?:close|good) enough\b|\bimmaterial\b|\bnegligible\b|\brounding error\b|\bwithin (?:rounding|tolerance)\b", I),
              'never call a model gap close enough / immaterial: name it with its size and fix it (Kilian 2026-11-30 "THERE IS '
              'NO \'CLOSE ENOUGH\', THAT IS NOT ACCEPTABLE")'))
NOT_ON = {'obvious-question': re.compile(r'^mcp__hearthbot__request_decision$')}
MSG_TOOLS = re.compile(r'^mcp__hearthbot__(post_message|edit_message|request_decision|post_widget)$')
UPSIDE = re.compile(r'[+\-\u2212]?\d+(?:\.\d+)?\s?%\s+(?:of\s+)?(?:up|down)side\b|\b(?:up|down)side\s+(?:of\s+)?[+\-\u2212]?\d+(?:\.\d+)?\s?%', I)
ANCHOR = re.compile(r'\b(?:last|current|live|latest)\s+(?:price|close|quote|trade)\b|\bspot\b|\blast close\b', I)
TRADE = re.compile(r'\b(?i:buy|sell|trim|add)\s+(\d+)\s+(?:(?i:sh(?:ares?)?)\.?\s+(?:(?i:of)\s+)?)?([A-Z]{1,5})\b')
LIVE_OUT = 'https://raw.githubusercontent.com/kiliantaylor/portfolio-management-settings/live-out/'
VAL = os.environ.get('WORDING_VAL_DIR', '/mnt/project-files/valuation')


def upside_unlabelled(t):
    out = []
    for sent in re.split(r'(?<=[.!?;])\s+|\n', t):
        for m in UPSIDE.finditer(sent):
            if not ANCHOR.search(sent): out.append(m.group(0).strip())
    return out


def _get(url):
    import urllib.request
    with urllib.request.urlopen(url, timeout=10) as r: return json.loads(r.read().decode())


def table_shares():
    """{SYM: set(shares)} quotable today: next-share rungs, the live patch, the page's swap test and logged fills. None = unreadable."""
    cache = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'wording_trade_table.json')
    try:
        c = json.load(open(cache))
        if c.get('t', 0) > __import__('time').time() - 120: return {k: set(v) for k, v in c['q'].items()}
    except (OSError, ValueError): pass
    q = {}
    add = lambda s, n: q.setdefault(str(s).upper(), set()).add(int(round(float(n)))) if isinstance(n, (int, float)) and n else None
    try:
        sb = _get(LIVE_OUT + 'sizing_breakdown.json')
        for s, v in (sb.get('names') or {}).items():
            for k in ('add', 'trim'):
                for r in v.get(k) or []: add(s, r.get('shares'))
        pt = _get(LIVE_OUT + 'patch.json')
    except Exception: return None
    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items(): walk(v, path + [k])
        elif isinstance(x, list):
            if len(x) == 2 and isinstance(x[0], list) and all(isinstance(p, (str, int)) for p in x[0]): walk(x[1], path + list(x[0]))
            else:
                for v in x: walk(v, path)
        elif (isinstance(x, (int, float)) and str(path[-1] if path else '') in ('shares', 'buy_shares', 'sell_shares', 'swap_shares')
              and any(str(p) in ('marginal', 'swap', 'live_swaps', 'due', 'tranches', 'fills', 'add', 'trim') for p in path)):
            for p in path:
                if isinstance(p, str) and re.fullmatch(r'@?[A-Z]{1,5}', p): add(p.lstrip('@'), x)
    walk(pt, [])
    try:
        runs = sorted(d for d in os.listdir(os.path.join(VAL, 'runs')) if d[:2] == '20')
        st = json.load(open(os.path.join(VAL, 'runs', runs[-1], 'swap_test.json'))).get('swap') or {}
        for side in ('buy', 'sell'):
            if st.get(side): add(st[side], st.get(side + '_shares') or st.get('shares_' + side) or st.get('shares'))
    except Exception: pass
    try:  # logged fills, read through book_sync (RULES 51: no reader of trades.json goes around it)
        sys.path.insert(0, VAL); import book_sync
        for t in book_sync.trades(): add(t.get('symbol'), t.get('shares'))
    except BaseException: pass
    try: json.dump(dict(t=__import__('time').time(), q={k: sorted(v) for k, v in q.items()}), open(cache, 'w'))
    except OSError: pass
    return q


def trade_problems(t, table=None):
    hits = [(int(n), s) for n, s in TRADE.findall(t)]
    if not hits: return []
    q = table_shares() if table is None else table
    if q is None:
        return ['trade-quote: cannot read the page\'s next-share table (live-out sizing_breakdown.json / patch.json); quote no '
                'trade until it loads (RULES 38)']
    bad = [f'{n} {s}' for n, s in hits if n not in q.get(s, set())]
    return [f"trade-quote: {', '.join(bad)} is not on the page's next-share table or due list (it shows "
            + '; '.join(f"{s}: {sorted(q.get(s, set())) or 'nothing'}" for s in sorted({s for _, s in hits})) +
            '); quote the page only (RULES 38)'] if bad else []


def clean(t):
    t = re.sub(r'```.*?```', ' ', t, flags=re.S)
    t = re.sub(r'`[^`\n]*`', ' ', t)
    t = re.sub(r'\]\([^)\s]*\)', ']', t)
    t = re.sub(r'https?://\S+|/mnt/\S+|\b[\w.-]+\.(?:py|json|md|csv|html|jsonl|xlsx)\b', ' ', t)
    t = re.sub(r'\b\w*_\w*\b', ' ', t)  # identifiers such as fair_value, STD_MODEL_MEAN_CENTRE
    return t


def strings(x, key=None):
    if key in SKIP_KEYS: return
    if isinstance(x, str): yield x
    elif isinstance(x, dict):
        for k, v in x.items(): yield from strings(v, k)
    elif isinstance(x, list):
        for v in x: yield from strings(v, key)


def problems(text, tool='', table=None):
    t = clean(text or '')
    P, seen = [], set()
    for rule, rx, fix in RULES:
        if rule in NOT_ON and NOT_ON[rule].match(tool or ''): continue
        hits = sorted({m.group(0).strip() for m in rx.finditer(t)})
        if hits and (rule, fix) not in seen:
            seen.add((rule, fix)); P.append(f'{rule}: found {", ".join(repr(h) for h in hits[:5])}; {fix}')
    up = upside_unlabelled(t)
    if up: P.append(f'upside-label: found {", ".join(repr(h) for h in up[:5])}; label upside vs the last price explicitly '
                    '("+12% vs the last price"); a % beside a target change is only that change (Kilian 2026-11-30)')
    if MSG_TOOLS.match(tool or ''): P += trade_problems(t, table)
    return P


def _entries(path):
    try:
        for line in open(path, encoding='utf-8'):
            try: yield json.loads(line)
            except ValueError: continue
    except OSError: return


def allowed(path):
    """True when an allow-next ran (and succeeded) after the last call this hook let through."""
    uses, results = [], {}
    for e in _entries(path):
        c = (e.get('message') or {}).get('content')
        for b in c if isinstance(c, list) else []:
            if b.get('type') == 'tool_use': uses.append(b)
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    last = max((k for k, u in enumerate(uses) if TOOLS.match(u.get('name') or '') and ok(u)), default=-1)
    return any(u.get('name') == 'Bash' and ALLOW_CMD.search((u.get('input') or {}).get('command', '')) and ok(u)
               for u in uses[last + 1:])


def hook():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    if not TOOLS.match(ev.get('tool_name') or ''): return
    P = problems('\n'.join(strings(ev.get('tool_input') or {})), ev.get('tool_name') or '')
    if not P or allowed(ev.get('transcript_path') or ''): return
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason':
        'REFUSED (Kilian\'s wording rules, moved from project memory into code 11-16):\n- ' + '\n- '.join(P) +
        '\nReword and send again. Only to quote Kilian or an outside title verbatim (or, for obvious-question, when both '
        'answers are genuinely likely: name them in --why): python3 .claude/hooks/wording_check.py allow-next --why "<reason>"'}}))


def main(a):
    if not a: return hook()
    if a[0] == 'allow-next':
        why = a[a.index('--why') + 1] if '--why' in a and a.index('--why') + 1 < len(a) else ''
        if len(why.strip()) < 20: sys.exit('REFUSED: --why must say what is quoted verbatim and why (20+ chars).')
        row = dict(utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), rule='wording', why=why,
                   session=os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', ''))
        try:
            with open(LOG, 'a') as f: f.write(json.dumps(row) + '\n')
        except OSError as e: sys.exit(f'REFUSED: could not log the override to {LOG} ({e}).')
        return print('Logged. The next checked message, card or doc edit goes through without the wording check.')
    if a[0] == 'draft' and len(a) > 1:
        P = problems(open(a[1], encoding='utf-8').read())
        print('OK' if not P else 'PROBLEMS:\n- ' + '\n- '.join(P)); sys.exit(1 if P else 0)
    sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
