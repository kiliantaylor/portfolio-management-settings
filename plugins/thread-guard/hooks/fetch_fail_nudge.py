#!/usr/bin/env python3
"""PostToolUse hook (RULES 40, 42): when a fetch fails, say the next step at once, so no turn goes into a "couldn't
confirm" or "wouldn't open" line that wording_check.py then refuses (Kilian 2026-12-07: "so it never makes the mistake in
the first place", "i don't want to burn extra tokens"). It never blocks; it adds one line of context, only on a failure.

  - a failed fetch of anything on sec.gov (WebFetch, browser, curl/wget in Bash): whether a company filed a form comes only
    from `edgar_filings.py check` (RULES 42); www.sec.gov needs User-Agent $SEC_UA.
  - any other failed WebFetch / browser load: before saying it won't open, run `source_ladder.py exhaust URL` (RULES 40).
A failure is an error result, or a response that reads 403 / 404 / 429 / 5xx, access denied, request rejected, undeclared
automated tool, rate threshold, timed out, connection reset, paywall or "enable JavaScript".
Tests: python3 plugins/thread-guard/hooks/test_fetch_fail_nudge.py
"""
import json, re, sys

URL = re.compile(r'https?://[^\s"\'<>)\]]+')
FETCHY = re.compile(r'\b(?:curl|wget|urlopen|urllib|requests|httpx)\b')
FAIL = re.compile(r'\b(?:40[0-9]|429|5\d\d)\b[^\n]{0,40}\b(?:error|forbidden|not found|too many|unavailable|gateway|denied)\b'
                  r'|\b(?:HTTP Error|status(?: code)?:?\s*)(?:4\d\d|5\d\d)\b|\baccess denied\b|\brequest (?:was )?rejected\b'
                  r'|undeclared automated tool|request rate threshold|\btimed? ?out\b|connection (?:reset|refused|aborted)'
                  r'|\bfailed to (?:fetch|load|open)\b|\bpaywall|enable javascript|\bcould not resolve host\b', re.I)
SEC = re.compile(r'(?:^|[/.])sec\.gov\b', re.I)


def nudge(tool, ti, resp):
    if not isinstance(ti, dict): return None
    browser = 'navigate' in tool or tool.endswith('browser_batch') or tool.endswith('get_page_text')
    if tool == 'Bash':
        cmd = str(ti.get('command') or '')
        if not FETCHY.search(cmd): return None
        urls = URL.findall(cmd)
    elif tool == 'WebFetch' or browser:
        urls = URL.findall(json.dumps(ti))
    else:
        return None
    if not urls: return None
    if isinstance(resp, dict) and (resp.get('is_error') or resp.get('error')): failed = True
    else:
        r = resp if isinstance(resp, str) else json.dumps(resp)
        failed = bool(FAIL.search(r[:4000]))
    if not failed: return None
    if any(SEC.search(u.split('://', 1)[-1].split('/', 1)[0] + '/') for u in urls):
        return ('sec.gov fetch failed. Filed or not: python3 /mnt/project-files/valuation/edgar_filings.py check SYM --form FORM '
                '--since DATE (RULES 42). Documents: send User-Agent "$SEC_UA".')
    if tool == 'Bash': return None
    return f'Fetch failed. Before saying it won\'t open: python3 /mnt/project-files/valuation/source_ladder.py exhaust {urls[0]} (RULES 40).'


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    m = nudge(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('tool_response'))
    if m: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': m}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'fetch_fail_nudge error: {e}\n')
