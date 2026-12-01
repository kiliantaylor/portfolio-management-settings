"""Tests for model_work_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_model_work_check.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['MODEL_FREEZE_VAL_DIR'] = tempfile.mkdtemp()  # no data files: frozen falls back to BE, TT
import model_work_check as m

FZ = {'BE', 'TT'}
WAKE = dict(type='user', message=dict(role='user', content='<wake reason="spawn"><message from="human">go</message></wake>'))
def post(text): return dict(type='assistant', message=dict(role='assistant', content=[dict(type='tool_use', name=m.POST, input=dict(text=text))]))
def tr(*entries):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False); f.write('\n'.join(json.dumps(e) for e in entries)); f.close(); return f.name
B = lambda c: ('Bash', {'command': c})
def ref(call, path, fz=FZ): return m.check(call[0], call[1], path, fz)

assert m.frozen() == FZ  # fail closed
announced_tt = tr(WAKE, post('Rerunning the TT model engine now'))
# 1. freeze: refused even when announced
for c in ['cd /mnt/project-files/valuation && python3 model_engine.py run 2026-11-27 TT',
          'python3 model_sheet.py 2026-10-30 TT', 'python3 name_update.py start TT --why x', 'python3 name_update.py fix 2026-11-27 BE b.py',
          'python3 name_update.py sheet 2026-10-30 TT', 'python3 combine.py 2026-11-27 TT NVDA --research 2026-10-30',
          'python3 nightly.py 2026-11-27 --after-targets NVDA TT', 'python3 driver_sensitivity/sens.py run TT',
          'python3 driver_models/BE/legs_1130/build.py', 'python3 -c "import model_engine; model_engine.run_set(x, \'TT\')"']:
    r = ref(B(c), announced_tt); assert r and r.startswith('MODEL FREEZE'), c
assert ref(('Write', {'file_path': '/mnt/project-files/valuation/runs/2026-11-27/TT/supervisor.json'}), announced_tt).startswith('MODEL FREEZE')
assert ref(('Edit', {'file_path': '/mnt/attach/project-files/valuation/driver_models/BE/x.py'}), announced_tt).startswith('MODEL FREEZE')
assert ref(('Artifact', {'type_url': 'x', 'title': 'TT driver model (2026-11-30)'}), announced_tt).startswith('MODEL FREEZE')
assert ref(('Artifact', {'url': 'https://claude.ai/artifact/a', 'asset': True, 'file_path': '/x/driver_model_BE.xlsx'}), announced_tt).startswith('MODEL FREEZE')
# not frozen work: verify, plain nightly re-mark, other names, read-only
nightly = tr(WAKE, post('Running the nightly combine re-mark'))
for c in ['python3 model_sheet.py verify 2026-10-30 TT', 'python3 combine.py 2026-11-27 TT NVDA', 'python3 nightly.py 2026-11-27',
          'cat /mnt/project-files/valuation/runs/2026-11-27/TT/result.json', 'git checkout HEAD -- valuation/runs/2026-11-27/TT']:
    r = ref(B(c), nightly); assert r is None or not r.startswith('MODEL FREEZE'), (c, r)
assert ref(B('python3 model_engine.py run 2026-11-27 TT'), announced_tt, fz=set()) is None  # unfrozen + announced
# 2. say it first
silent = tr(WAKE)
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), silent).startswith('SAY IT FIRST')
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), tr(WAKE, post('Rerunning the model engine for AMAT'))).startswith('SAY IT FIRST')  # wrong ticker
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), tr(WAKE, post('Rerunning the NVDA model engine to apply the fix'))) is None
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), tr(WAKE, post('Rerunning the NVDA model engine'), post('Done.'))).startswith('SAY IT FIRST')  # latest line only
assert ref(B('git commit -m x -- a.py'), tr(WAKE, post('Writing the hook'))).startswith('SAY IT FIRST')
assert ref(B('git add a && git commit -m x'), tr(WAKE, post('Committing the hook and opening a PR'))) is None
assert ref(B('git commit -m x && git push -u origin b'), tr(WAKE, post('Committing the hook'))).startswith('SAY IT FIRST')  # push not named
assert ref(B('gh api -X POST repos/o/r/pulls -f title=x'), tr(WAKE, post('Opening the PR now'))) is None
assert ref(('Write', {'file_path': '/mnt/project-files/valuation/data/trades.json'}), tr(WAKE, post('Writing the data'))).startswith('SAY IT FIRST')
assert ref(('Write', {'file_path': '/mnt/project-files/valuation/data/trades.json'}), tr(WAKE, post('Adding the fill to trades.json'))) is None
assert ref(('Edit', {'file_path': '/mnt/project-files/valuation/model_engine.py'}), silent) is None  # code edits are not data writes
assert ref(('Artifact', {'file_path': '/x/p.html'}), tr(WAKE, post('Republishing Price Targets with the fix'))) is None
assert ref(('Artifact', {'file_path': '/x/p.html'}), silent).startswith('SAY IT FIRST')
assert ref(('Artifact', {'action': 'read', 'url': 'u'}), silent) is None
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), tr()) is None  # no thread (scheduled nightly): part 2 off
assert ref(('mcp__hearthbot__post_message', {'text': 'x'}), silent) is None
print('test_model_work_check ok')
