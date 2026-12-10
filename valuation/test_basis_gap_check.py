"""Tests for basis_gap_check.py (RULES 19: no Zacks basis gap left open)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import basis_gap_check as bg

ROWS = [dict(end='2026-08-02', zacks=3.03, residual=0.040), dict(end='2026-05-03', zacks=2.17, residual=0.004)]


def _bridge(rows, flags=(), logged='2026-12-08T23:15Z'):
    return {'XYZ': dict(logged_utc=logged, quarters={'2026-11-01': dict(flags=list(flags), quarters=rows)})}


def test_unnamed_residual_fails():
    r = bg.check('2026-12-09', _bridge(ROWS), {'XYZ': dict(zacks='m', quarters=[])}, covered={'XYZ'}, frozen=set())
    assert not r['ok'] and len(r['problems']) == 1 and 'XYZ 2026-08' in r['problems'][0] and '+0.040' in r['problems'][0]


def test_named_piece_clears_it():
    B = {'XYZ': dict(zacks='m', quarters=[dict(end='2026-08-02', named=[dict(item='one_off', per_share=0.038, src='u')])])}
    assert bg.check('2026-12-09', _bridge(ROWS), B, covered={'XYZ'}, frozen=set())['ok']


def test_open_note_fails():
    r = bg.check('2026-12-09', _bridge([]), {'XYZ': dict(zacks='m', open='cause not found')}, covered={'XYZ'}, frozen=set())
    assert not r['ok'] and 'open item' in r['problems'][0]


def test_stale_and_unchecked_fail_frozen_skipped():
    r = bg.check('2026-12-09', _bridge([], logged='2026-11-25T05:37Z'), {'XYZ': dict(zacks='m')}, covered={'XYZ', 'FRZ'}, frozen={'FRZ'})
    assert not r['ok'] and len(r['problems']) == 1 and 'no Zacks bridge logged' in r['problems'][0]
    r = bg.check('2026-12-09', _bridge([], flags=['basis_unchecked']), {}, covered={'XYZ'}, frozen=set())
    assert 'never checked' in r['problems'][0]


def test_perimeter_skipped():
    assert bg.check('2026-12-09', _bridge(ROWS, flags=['perimeter']), {'XYZ': dict(zacks='m')}, covered={'XYZ'}, frozen=set())['ok']


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f()
    print('ok')
