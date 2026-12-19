"""RULES 31: model_freeze.check refuses model work on a frozen name, lets others run, and fails closed when the freeze
file cannot be read. python3 test_model_freeze.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_freeze as mf

T = tempfile.mkdtemp(); mf.FILE = f'{T}/driver_model_wait.json'
json.dump({'names': ['zzz']}, open(mf.FILE, 'w'))


def refused(s):
    try: mf.check(s, 'name_update.py sheet')
    except SystemExit as e: return str(e)


r = refused('ZZZ'); assert r and 'REFUSED (model freeze' in r and 'No override' in r, r     # frozen (any case): refused
assert refused('AAA') is None                                                                 # not frozen: runs
os.remove(mf.FILE)
assert refused('BE') and refused('TT') and refused('AAA') is None                             # unreadable: DEFAULT frozen
open(mf.FILE, 'w').write('{broken')
assert refused('BE')
print('test_model_freeze: ok')
