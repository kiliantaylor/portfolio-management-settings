"""Tests for zacks_basis_io.py: per-name merge under a lock."""
import json, os, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zacks_basis_io as io


def test_concurrent_updates_keep_every_name():
    d = tempfile.mkdtemp(); p = os.path.join(d, 'zb.json')
    json.dump({f'S{i}': {'n': 0} for i in range(8)}, open(p, 'w'))
    def bump(s):
        for _ in range(10): io.update(s, lambda e: e.update(n=e['n'] + 1), p)
    T = [threading.Thread(target=bump, args=(f'S{i}',)) for i in range(8)]
    for t in T: t.start()
    for t in T: t.join()
    D = json.load(open(p))
    assert all(D[f'S{i}']['n'] == 10 for i in range(8)), D
    assert not os.path.exists(p + '.lock')


def test_stale_lock_broken():
    d = tempfile.mkdtemp(); p = os.path.join(d, 'zb.json'); json.dump({}, open(p, 'w'))
    open(p + '.lock', 'w').write('x'); os.utime(p + '.lock', (0, 0))
    assert io.update('A', lambda e: {'k': 1}, p) == {'k': 1}


if __name__ == '__main__':
    test_concurrent_updates_keep_every_name(); test_stale_lock_broken(); print('ok')
