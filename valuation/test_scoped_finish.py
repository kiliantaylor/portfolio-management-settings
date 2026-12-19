"""RULES.md 28: the scoped finish refuses new findings and findings on what the change touches; older untouched ones are info."""
import copy, scoped_finish as SF


def _set():
    return dict(sources=[dict(title='old consensus', url='u1'), dict(title='filing', url='u2'), dict(title='IDC', url='u3')],
                model=dict(reconciled_inputs=dict(
                    drivers=[dict(id='acie', quarters=[1, 2, 3], note='src 3'), dict(id='gm', quarters=[0.7, 0.7, 0.7])],
                    inputs_detail=[dict(input='rev', value='x', source_ids=[1]), dict(input='tax', value='21%', source_ids=[2])],
                    driver_build=dict(quarters=dict(constants=dict(oth_inc=[1, 1]))))),
                judgment_alternatives=[dict(item='acie', alternatives=[dict(build='lower', patch=[dict(path='drivers[id=acie].quarters[1:3]', scale=0.9)], fv_effect_pct=-2)]),
                                       dict(item='gm', alternatives=[dict(build='gm 0.68', patch=[dict(path='drivers[id=gm].quarters[1:3]', value=[0.68, 0.68])])])],
                judgment_calls_for_kilian=[])


def _fix(S):
    T = copy.deepcopy(S); RI = T['model']['reconciled_inputs']
    RI['driver_build']['quarters']['cash_tax_share'] = {'Q1': 0.93}
    RI['inputs_detail'] = [r for r in RI['inputs_detail'] if r['input'] != 'tax'] + [dict(input='tax', value='21%', source_ids=[2]), dict(input='cash taxes', value='0.93', source_ids=[2])]
    T['judgment_alternatives'].append(dict(item='cash taxes', alternatives=[dict(build='1.0', patch=[dict(path='driver_build.quarters.cash_tax_share', value={'Q1': 1.0})])]))
    T['judgment_alternatives'][0]['alternatives'][0]['fv_effect_pct'] = -2.5  # a re-size is not a change
    return T


def test_patch_tokens():
    assert SF.patch_tokens('drivers[id=acie].quarters[8:16]') == ('drivers', 'acie', 'quarters')
    assert SF.patch_tokens('horizon_multiples[0].value') == ('horizon_multiples', 0, 'value')


def test_touched_is_the_change_only():
    S = _set(); T = SF.touched(S, _fix(S))
    assert T['rows'] == {'cash taxes'}  # the re-appended 'tax' row is unchanged
    assert T['items'] == {'cash taxes'}  # acie re-size and gm untouched
    assert T['sources'] == {2} and T['urls'] == {'u2'}
    assert not T['drivers']


def test_alternative_on_changed_path_is_touched():
    S = _set(); A = copy.deepcopy(S); A['model']['reconciled_inputs']['drivers'][1]['quarters'][2] = 0.71
    T = SF.touched(S, A)
    assert 'gm' in T['items'] and 'acie' not in T['items'] and T['drivers'] == {'gm'}


def _f(check, key, hay='', urls=(), srcs=(), value=None):
    return dict(check=check, key=f'{check}|{key}', text=key, hay=hay, urls=set(urls), srcs=set(srcs), value=value)


def test_classify():
    S = _set(); T = SF.touched(S, _fix(S))
    old_stale = _f('timeliness', 'u3', 'src 3 IDC', urls=['u3'])  # NVDA's IDC row: open before, untouched
    old_alt = _f('judgment_check', 'alt-base-moved|acie: lower', 'acie: lower')
    old_on_src = _f('timeliness', 'u2', 'src 2', urls=['u2'])  # open before, but the change cites src 2
    cons = _f('consensus_gap', 'consensus-gap:eps:2027', 'consensus eps 2027', value=10.0)
    before = [old_stale, old_alt, old_on_src, cons]
    new_card = _f('judgment_check', 'unlisted|cash taxes', 'cash taxes')
    after = [old_stale, old_alt, old_on_src, dict(cons, value=10.4), new_card]
    R, I = SF.classify(before, after, T)
    assert {f['key'] for f in I} == {old_stale['key'], old_alt['key']}
    assert {f['key'] for f in R} == {old_on_src['key'], cons['key'], new_card['key']}


def _round(tmp_path, monkeypatch, v_after):
    """A finished gated round under a temp RUNS, a fake engine that writes model_fair_value v_after, checks stubbed out."""
    import json, sys, types
    rd = tmp_path / 'runs' / 'U' / 'X'; rd.mkdir(parents=True)
    (rd / 'citation_audit.json').write_text(json.dumps(dict(clean=True)))
    (rd / 'model_engine.json').write_text(json.dumps(dict(model_fair_value=100.0)))
    S = _set(); (rd / 'supervisor.json').write_text(json.dumps(S))
    (tmp_path / 'model_engine.py').write_text(
        'import json,sys\njson.dump(dict(model_fair_value=%r), open("runs/%%s/%%s/model_engine.json" %% (sys.argv[2], sys.argv[3]), "w"))\n' % v_after)
    build = tmp_path / 'build.py'
    build.write_text('import json\np=%r\nS=json.load(open(p))\nS["model"]["reconciled_inputs"]["drivers"][1]["quarters"][2]=0.71\n'
                     'json.dump(S,open(p,"w"))\n' % str(rd / 'supervisor.json'))
    monkeypatch.setattr(SF, 'RUNS', str(tmp_path / 'runs')); monkeypatch.setattr(SF, 'HERE', str(tmp_path))
    monkeypatch.setattr(SF, 'findings', lambda U, s: [])
    monkeypatch.setitem(sys.modules, 'judgment_check', types.SimpleNamespace(size=lambda U, s: None))
    return rd, S, str(build)


def test_run_carries_small_fix(tmp_path, monkeypatch):
    """A fix of any size is carried: no minimum target move."""
    import json
    rd, S, build = _round(tmp_path, monkeypatch, 100.5)  # +0.5%: carried
    T, info, v0, tie = SF.run('U', 'X', build)
    assert v0 == 100.0 and T['drivers'] == ['gm']
    assert json.loads((rd / 'supervisor.json').read_text()) != S
