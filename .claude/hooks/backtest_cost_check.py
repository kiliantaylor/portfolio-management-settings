#!/usr/bin/env python3
"""PreToolUse hook: backtests count no cost per trade (Kilian 2026-11-24: "Backtests: no trading costs"; 2026-11-30 "i know you
can put this in code"). RULES 55.

Refused, no override: an Edit/Write of a backtest script, or a Bash command that writes one (heredoc, redirect, tee), whose new
code carries a per-trade cost: a fee, commission, slippage, half-spread or transaction-cost term (fee, fees, fees_paid,
commission, slippage, half_spread, tcost, cost_bps, transaction_cost, trade_cost, spread_cost, round_trip_cost). A backtest
script is a .py whose path or text says backtest, back-test, strategy, replay or study. Comments and the words in prose are not
checked; set no such variable at all (a cost of zero is still a cost model someone can turn on).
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


def check(tool, inp):
    if tool in ('Edit', 'Write', 'MultiEdit'):
        path = str(inp.get('file_path') or '')
        if not path.endswith('.py'): return None
        new = inp.get('content') if tool == 'Write' else inp.get('new_string')
        if tool == 'MultiEdit': new = '\n'.join(e.get('new_string') or '' for e in inp.get('edits') or [])
        if not (BT.search(path) or BT.search(new or '')): return None
        h = hits(new)
    elif tool == 'Bash':
        cmd = str(inp.get('command') or '')
        m = re.search(r'(?:>|\btee\b)\s*["\']?(\S+\.py)\b', cmd)
        if not m or not (BT.search(m.group(1)) or BT.search(cmd)): return None
        h = hits(cmd)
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
