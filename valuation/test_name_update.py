"""RULES 11 and 17: name_update.link refuses a new Sheet for a name that has one (edit in place), an in-place link without
its Version history revisions, and any non-Claude-Sheets URL (Google Sheets / Excel). Scratch folder.
python3 test_name_update.py"""
import json, os, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.modules['model_freeze'] = types.SimpleNamespace(check=lambda *a: None)   # RULES 31 freeze is tested in test_model_freeze.py
import name_update as NU

T = tempfile.mkdtemp(); NU.HERE, NU.RUNS = T, f'{T}/runs'
os.makedirs(f'{T}/data'); os.makedirs(f'{T}/runs/2026-12-01/ZZZ')
open(f'{T}/runs/2026-12-01/ZZZ/driver_model_ZZZ.xlsx', 'w').write('x')
A, B = 'https://claude.ai/artifact/aaa', 'https://claude.ai/artifact/bbb'
json.dump({'2026-11-20': {'ZZZ': A}}, open(f'{T}/data/model_sheets.json', 'w'))


def refused(*a, **k):
    try: NU.link(*a, **k)
    except SystemExit as e: return str(e)
    return None


r = refused('2026-12-01', 'ZZZ', B); assert r and 'REFUSED (RULES 11)' in r, r                   # a second Sheet: refused
r = refused('2026-12-01', 'ZZZ', 'https://docs.google.com/spreadsheets/d/x'); assert r and 'not a Claude Sheets URL' in r
assert refused('2026-12-01', 'ZZZ', A) and 'rev-before' in refused('2026-12-01', 'ZZZ', A)       # in place needs revisions
assert refused('2026-12-01', 'ZZZ', A, 3, 4) is None                                            # in place with revisions: ok
rt = json.load(open(f'{T}/runs/2026-12-01/ZZZ/sheet_route.json'))
assert rt['replaced_round_of_sheet'] and (rt['revision_before'], rt['revision_after']) == (3, 4)
assert json.load(open(f'{T}/data/model_sheets.json'))['2026-12-01']['ZZZ'] == A
os.makedirs(f'{T}/runs/2026-12-01/NEW'); open(f'{T}/runs/2026-12-01/NEW/driver_model_NEW.xlsx', 'w').write('x')
assert refused('2026-12-01', 'NEW', B) is None                                                  # a name's first Sheet: ok
os.makedirs(f'{T}/runs/2026-12-01/NOX')
assert 'name_update.py sheet' in refused('2026-12-01', 'NOX', B)                                 # no verified workbook: refused
print('test_name_update: ok')
