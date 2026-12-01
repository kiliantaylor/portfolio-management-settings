#!/usr/bin/env python3
"""PreToolUse hook: backtests count no cost per trade (Kilian 2026-11-24: "Backtests: no trading costs"; 2026-11-30 "i know you
can put this in code"). RULES 55.

Refused, no override: an Edit/Write of a backtest script, or a Bash command that writes one (heredoc, redirect, tee), whose new
code carries a per-trade cost: a fee, commission, slippage, half-spread or transaction-cost term (fee, fees, fees_paid,
commission, slippage, half_spread, tcost, cost_bps, transaction_cost, trade_cost, spread_cost, round_trip_cost). A backtest
script is a .py whose path or text says backtest, back-test, strategy, replay or study. Comments and the words in prose are not
checked; set no such variable at all (a cost of zero is still a cost model someone can turn on).
Taxes are not trading costs (Kilian 2026-12-01 "you're not sizing taxes in this are you? cmon this is obvious stuff"): a backtest
whose code sells, trims, rebalances or realizes gains must model tax on realized gains from the book's own tax inputs, i.e. read
valuation/data/review_settings.json `tax` (flat_short_term_rate / flat_long_term_rate, as review.py's trim band does) and apply
a tax term. Refused otherwise (for an Edit, the whole file after the edit is checked).
Tests: python3 .claude/hooks/test_backtest_cost_check.py
"""
import json, re, sys

COST = re.compile(r'\b(?:fees?|fees_paid|fee_\w*|\w+_fees?|commissions?\w*|slippage\w*|half_?spread\w*|t_?costs?\w*|cost_bps|'
                  r'trans(?:action)?_costs?\w*|trade_costs?\w*|spread_costs?\w*|round_?trip_costs?\w*|cost_per_trade)\b', re.I)
BT = re.compile(r'back-?test|strategy|replay|_study|study_', re.I)


def code_only(src):
    """Python source without comments and string literals."""
    src = re.sub(r'("""|\'\'\')[\s\S]*?\1', ' ', src)
    src = re.sub(r'#[^\n]*', ' ', src)
    src = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', ' ', src)
    return src


def hits(src): return sorted({m.group(0) for m in COST.finditer(code_only(src or ''))})


TRADES = re.compile(r'\b(?:sells?|selling|sold|trims?|trimm\w*|rebalanc\w*|turnover|realiz\w*|liquidat\w*)\b', re.I)
TAX_SRC = re.compile(r'flat_short_term_rate|flat_long_term_rate|review_settings')
TAX_USE = re.compile(r'\b\w*tax\w*\b', re.I)


def tax_missing(src):
    """True when backtest code trades but does not take tax on realized gains from review_settings.json tax."""
    c = code_only(src or '')
    return bool(TRADES.search(c)) and not (TAX_SRC.search(src or '') and TAX_USE.search(c))


def _after_edit(inp):
    try: old = open(str(inp.get('file_path') or '')).read()
    except OSError: old = ''
    edits = inp.get('edits') or [inp]
    for e in edits:
        o, n = e.get('old_string') or '', e.get('new_string') or ''
        old = old.replace(o, n) if e.get('replace_all') else (old.replace(o, n, 1) if o else old + n)
    return old


TAX_MSG = ('BACKTEST TAX (RULES 55, Kilian 2026-12-01 "you\'re not sizing taxes in this are you? cmon this is obvious stuff"): this '
           'backtest sells or rebalances a taxable book but does not model tax on realized gains. Read the rates from '
           'valuation/data/review_settings.json tax (flat_short_term_rate, flat_long_term_rate; the trim band\'s inputs) and charge '
           'tax on each realized gain. Taxes are not trading costs: still no fee, commission, slippage or spread. No override.')


def check(tool, inp):
    if tool in ('Edit', 'Write', 'MultiEdit'):
        path = str(inp.get('file_path') or '')
        if not path.endswith('.py'): return None
        new = inp.get('content') if tool == 'Write' else inp.get('new_string')
        if tool == 'MultiEdit': new = '\n'.join(e.get('new_string') or '' for e in inp.get('edits') or [])
        if not (BT.search(path) or BT.search(new or '')): return None
        h = hits(new)
        if not h and tax_missing(new if tool == 'Write' else _after_edit(inp)): return TAX_MSG
    elif tool == 'Bash':
        cmd = str(inp.get('command') or '')
        m = re.search(r'(?:>|\btee\b)\s*["\']?(\S+\.py)\b', cmd)
        if not m or not (BT.search(m.group(1)) or BT.search(cmd)): return None
        h = hits(cmd)
        if not h and tax_missing(cmd): return TAX_MSG
    else: return None
    if not h: return None
    return (f'BACKTEST COST (RULES 55, Kilian 2026-11-24 "no trading costs"; 11-30 "i know you can put this in code"): this backtest '
            f'code carries a per-trade cost ({", ".join(h[:6])}). Backtests count no fee, commission, slippage or spread: remove the '
            f'term entirely. No override.')


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'backtest_cost_check error: {e}\n')
