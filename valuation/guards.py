"""Hard stops for project rules (Kilian 2026-11-05: "how do i make you follow the rules strictly" -> rules in scripts, not text).

A guarded step refuses to run unless the caller gives a reason with --why; every override is logged to
data/rule_overrides.jsonl (kept 90 days, pruned on each write) so Kilian can see when and why a rule was bypassed.

    python3 guards.py log [N]     the last N overrides (default 20)
    python3 guards.py clear RULE SYM ROUND   drop the round's RULE bypasses from the bypass list once the check passes again (RECHECK)
"""
import datetime as dt, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'data', 'rule_overrides.jsonl')
KEEP_DAYS = 90


def _now(): return dt.datetime.now(dt.timezone.utc)


def need_why(rule, why, msg, **ctx):
    """Stop with `msg` unless `why` is given; a given reason is logged with the rule and context."""
    if not (why or '').strip():
        sys.exit(f'REFUSED ({rule}): {msg}\nTo go ahead anyway, re-run with --why "<reason>" (logged to data/rule_overrides.jsonl).')
    log(rule, why, **ctx)


def log(rule, why, **ctx):
    cut = (_now() - dt.timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%dT%H:%MZ')
    try: rows = [l for l in open(LOG) if l.strip() and json.loads(l).get('utc', '') >= cut]
    except OSError: rows = []
    rows.append(json.dumps(dict(utc=_now().strftime('%Y-%m-%dT%H:%MZ'), rule=rule, why=why, **ctx)) + '\n')
    open(LOG, 'w').writelines(rows)


SPEED_BYPASS = ('pregate-diff', 'sheet-full-rebuild', 'sec-tagged-fetch', 'eps-tieout')  # the bypass list (guards.bypass_lines) / 29: listed to Kilian at finish (eps-tieout 2026-11-23, Kilian: "nope, you have to tell me")


def bypasses(symbol, update, since='', rules=SPEED_BYPASS):
    """Logged bypasses of RULES.md 16-18 for one update: rows naming this update, or this symbol with no update since `since`."""
    try: rows = [json.loads(l) for l in open(LOG) if l.strip()]
    except (OSError, ValueError): rows = []
    gone = {}
    for r in rows:
        if r.get('rule') == CLEARED: gone[(r.get('cleared_rule'), r.get('symbol'), r.get('update'))] = r.get('utc', '')
    return [r for r in rows if r.get('rule') in rules and r.get('symbol') == symbol
            and r.get('utc', '') > gone.get((r['rule'], symbol, r.get('update')), '')
            and (r.get('update') == update or (not r.get('update') and since and r.get('utc', '') >= since[:16]))]


CLEARED = 'bypass-cleared'
RECHECK = {'eps-tieout': lambda U, s: __import__('eps_tieout').refuse(U, s, 'bypass-clear')}  # exits REFUSED unless the check passes now


def clear(rule, symbol, update):
    """Drop a round's logged bypasses of `rule` from the bypass list once the check passes again on that round (the rows stay in the
    log as history; a bypass logged later shows again). Only rules with a re-check route in RECHECK, run with no reason and no
    override; it exits on failure."""
    if rule not in RECHECK: sys.exit(f'REFUSED (bypass-clear): no re-check route for {rule}; add one to guards.RECHECK')
    try: rows = [json.loads(l) for l in open(LOG) if l.strip()]
    except (OSError, ValueError): rows = []
    if not [r for r in rows if r.get('rule') == rule and r.get('symbol') == symbol and r.get('update') == update]:
        sys.exit(f'REFUSED (bypass-clear): no {rule} bypass for {symbol} round {update} in {LOG}')
    res = RECHECK[rule](update, symbol)
    log(CLEARED, f'{rule} passes again on {symbol} {update}: {(res or {}).get("how", "")}', symbol=symbol, update=update, cleared_rule=rule)
    return res


def bypass_lines(symbol, update, since=''):
    return [f"BYPASS ({r['rule']}, {r['utc']}): {r.get('why')}" + (f" [{r.get('item') or r.get('url') or ''}]" if r.get('item') or r.get('url') else '')
            for r in bypasses(symbol, update, since)]


def ny_now():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo('America/New_York'))


def session_open(now=None):
    """True between 9:30am and 4:15pm ET on a trading day (4:15 = when nightly.latest_close() counts today's bar)."""
    from staged_dates import HOLIDAYS
    n = now or ny_now()
    return n.weekday() < 5 and n.date().isoformat() not in HOLIDAYS and (9, 30) <= (n.hour, n.minute) < (16, 15)


if __name__ == '__main__':
    if sys.argv[1:2] == ['log']:
        try: rows = open(LOG).readlines()
        except OSError: rows = []
        for l in rows[-int(sys.argv[2] if len(sys.argv) > 2 else 20):]: print(l.rstrip())
    elif sys.argv[1:2] == ['clear'] and len(sys.argv) == 5:
        r = clear(*sys.argv[2:5]); print(f'cleared {sys.argv[2]} bypass {sys.argv[3]} {sys.argv[4]}: {(r or {}).get("how", "")}')
    else: print(__doc__)
