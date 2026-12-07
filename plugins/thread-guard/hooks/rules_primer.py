#!/usr/bin/env python3
"""SessionStart hook: the script-first steps behind the refusals that cost a rewrite, in one short block at session start,
so a thread takes the right route the first time (Kilian 2026-12-07: fix it "so it never makes the mistake in the first
place", "i don't want to burn extra tokens", "implement similar fixes where possible for the other rules").
Each line names the RULES number whose check refuses the wrong route. Keep it under PRIMER_MAX characters.
Tests: python3 plugins/thread-guard/hooks/test_rules_primer.py
"""
import json, sys

PRIMER_MAX = 1200
V = '/mnt/project-files/valuation/'
PRIMER = '\n'.join([
    "Kilian's rules, script first (thread-guard refuses the other route):",
    f"- Filed or not (SEC form, 8-K item): {V}edgar_filings.py check SYM --form F --since D; state YES/NO/FAILED (42).",
    f"- Page won't open: {V}source_ladder.py exhaust URL before saying so (40).",
    "- Filing figures: XBRL via secfacts.py; text only after secfacts.py untagged SYM URL (18).",
    "- Book: book.load() / book_sync.trades(); trades quoted from the page's next-share table (32, 24).",
    "- Sizing dry runs: sizing_dry.py (37). Backtests: no fees; tax at review_settings rates (36).",
    "- Wording: research target (12m), upside/downside, times in ET, no fees, no lint, no close enough; "
    "upside vs last price labelled; a method value names its source (10, 30).",
    "- No yes/no permission questions, no unenforced promises, no deferring approved work (30, 33).",
    "- Say each state-changing step in chat just before it runs (31). Stop means stop (41).",
])


def main():
    try: json.load(sys.stdin)
    except ValueError: pass
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': PRIMER}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'rules_primer error: {e}\n')
