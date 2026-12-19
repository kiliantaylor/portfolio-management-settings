"""Model freeze (Kilian 2026-11-30: "didnt i say nothing until i say it gets a driver"; "all you had to do was block tt and
be model work like i asked"). A name in data/driver_model_wait.json `names` is FROZEN: no model engine run, no driver-model
or Sheet rebuild, no update round, no new target publish for it, until Kilian okays its driver model and the name is removed
from that file. No override, no --why. The nightly's plain re-mark (combine.py D with no --research, at the existing model)
keeps running; `nightly.py D --after-targets SYM` and `combine.py --research` for a frozen name are refused.
The PreToolUse hook model_freeze_check.py (settings repo) refuses the same commands before they start.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'data', 'driver_model_wait.json')
DEFAULT = ('BE', 'TT')  # used only if the file cannot be read: fail closed


def frozen():
    try: return {str(x).upper() for x in (json.load(open(FILE)).get('names') or [])}
    except (OSError, ValueError): return set(DEFAULT)


def check(sym, what):
    """Exit with a refusal when SYM is frozen. Call before any model work on SYM."""
    s = str(sym or '').upper()
    if s in frozen():
        sys.exit(f'REFUSED (model freeze, Kilian 2026-11-30): {s} is frozen; {what} does not run for it until Kilian says it '
                 f'gets a driver model (data/driver_model_wait.json). No override. Tell Kilian in chat instead.')


if __name__ == '__main__':
    print(' '.join(sorted(frozen())))
