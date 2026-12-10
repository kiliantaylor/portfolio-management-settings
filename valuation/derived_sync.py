"""Engine-derived drivers: a reference driver whose value and text are worked out from the engine's own lines (revenue, EBIT, D&A,
SBC) is rewritten by code whenever the set changes, never by hand (2026-12-10, NVDA fcf_conv: its FY28-29 conversions and text
were hand-derived in gate fix gf13/gf17 and went stale when later fixes moved revenue; an independent checker also found its
D&A / SBC rate wording wrong).

Registry: data/derived_drivers.json {SYM: {driver id: module path relative to valuation/}}. Each module has sync(d, U, s) that
rewrites the set in memory and returns printed lines ([] when already current). Runs:
  - pregate_self.before (every gate round), after rule drivers are installed;
  - scoped_finish.run (name_update.py fix), right after the fix's build, so a fix that moves revenue carries the derived text.
A module error is printed, never silent; the set is left as it was then.

    python3 derived_sync.py show D SYM     what would change (no write)
    python3 derived_sync.py sync D SYM     write it
Tests: test_derived_sync.py
"""
import importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
REG = os.path.join(HERE, 'data', 'derived_drivers.json')
sys.path.insert(0, HERE)


def registry():
    try: return json.load(open(REG))
    except (OSError, ValueError): return {}


def _mod(rel):
    p = os.path.join(HERE, rel)
    spec = importlib.util.spec_from_file_location('derived_' + os.path.splitext(os.path.basename(p))[0], p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def apply(d, U, s):
    """Run every registered module for s on d (in place). Returns printed lines."""
    L = []
    for did, rel in (registry().get(s) or {}).items():
        if not any(x.get('id') == did for x in (((d.get('model') or {}).get('reconciled_inputs') or {}).get('drivers') or [])): continue
        try: L += _mod(rel).sync(d, U, s)
        except (Exception, SystemExit) as e: L.append(f'derived driver {did}: NOT synced ({type(e).__name__}: {str(e)[:200]})')
    return L


def run(U, s, write=True):
    p = os.path.join(RUNS, U, s, 'supervisor.json')
    if s not in registry() or not os.path.exists(p): return []
    d = json.load(open(p)); L = apply(d, U, s)
    if write and any('NOT synced' not in x for x in L): json.dump(d, open(p, 'w'), indent=1, ensure_ascii=False)
    return L


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) != 3 or a[0] not in ('show', 'sync'): sys.exit(__doc__)
    for l in run(a[1], a[2], write=a[0] == 'sync') or ['nothing to change']: print(l)
