#!/usr/bin/env python3
"""PreToolUse hook on Bash: forecast and scoring data is never deleted by hand (Kilian 2026-11-30 04:57Z: "don't delete data
ever unless it's in scope, we are trying to measure the accuracy of llm forecasting with this project, that data is critical").

Refused, no override: a command that deletes (rm, git rm, unlink, find -delete, shred, truncate, os.remove / os.unlink /
shutil.rmtree / Path.unlink in inline Python) a path under valuation/runs/ or valuation/scoring/, or the logs
forecast_log.csv, preprint_log.json, preprint_calendar.json, rule_overrides.jsonl, trades.json, book.json, or a round's
driver_model_*.xlsx. The retention scripts routines/prune.py and routines/runs_archive.py keep their own KEEP rules (only
files git already holds byte for byte leave the disk, nothing is deleted from git) and are not checked here.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_data_delete_check.py
"""
import json, re, sys

DEL = re.compile(r'\b(?:rm|unlink|shred|truncate)\b|\bgit\s+(?:-C\s+\S+\s+)?rm\b|\bfind\b[^|;&]*-delete\b|os\.(?:remove|unlink|rmdir)\(|'
                 r'shutil\.rmtree\(|\.unlink\(|\bmv\b[^|;&]*\s/dev/null\b')
DATA = re.compile(r'\bvaluation/(?:runs|scoring)\b|(?:^|[\s\'"=])(?:runs|scoring)/|\bforecast_log\.csv\b|\bpreprint_(?:log|calendar)\.json\b|\brule_overrides\.jsonl\b|'
                  r'\btrades\.json\b|\bbook\.json\b|\bdriver_model_[\w.-]*\.xlsx\b')
EXEMPT = re.compile(r'routines/(?:prune|runs_archive)\.py')


def segments(cmd): return [p for p in re.split(r'\|\||&&|;|\||\n', cmd) if p.strip()]


def check(tool, inp):
    if tool != 'Bash': return None
    cmd = str(inp.get('command') or '')
    if EXEMPT.search(cmd): return None
    py = re.search(r'python3?\s+(?:-c|-\s*<<)', cmd)
    parts = [cmd] if py else segments(cmd)
    for p in parts:
        if DEL.search(p) and DATA.search(p):
            return ('NO DATA DELETES (Kilian 2026-11-30: "don\'t delete data ever unless it\'s in scope ... that data is critical"; '
                    'RULES 35). This command deletes forecast, run, scoring or book data. Nothing under runs/ or scoring/, no '
                    'forecast or pre-print log, no trades.json/book.json and no round Sheet file is deleted by hand; old run '
                    'files leave the disk only through routines/runs_archive.py (git keeps them). No override; if a file truly '
                    'must go, tell Kilian which and why on a decision card.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'data_delete_check error: {e}\n')
