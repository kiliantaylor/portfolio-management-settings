"""Bundle packs (2026-11-30): the page's two ways of reading them give the slice back, and a changed file changes only its pack."""
import base64, gzip, hashlib, json, os, sys, tarfile, tempfile, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inpage_bundle as ib


def make(root, files):
    for rel, data in files.items():
        p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(data)


def read(out):
    m = json.load(open(os.path.join(out, 'bundle.json')))
    texts = [open(os.path.join(out, c)).read() for c in m['chunks']]
    joined = base64.b64decode(''.join(texts))                 # report_template.html: join the texts, decode once
    assert joined == b''.join(base64.b64decode(t) for t in texts)
    t = tarfile.open(fileobj=io.BytesIO(joined))
    return m, {n: t.extractfile(n).read() for n in t.getnames()}


def main():
    import random
    rnd = lambda n, s: random.Random(s).randbytes(n)
    files = {'base.json': b'{"a": 1}', 'valuation/review.py': b'print(1)\n', 'valuation/data/trades.json': b'{"trades": []}',
             'risk/model/riskprism_model-2026-11-23.json': rnd(400_000, 'r1'),
             **{f'valuation/runs/2026-11-2{d}/S{i}/supervisor.json': rnd(300_000, f'{d}{i}') for d in range(5) for i in range(3)}}
    with tempfile.TemporaryDirectory() as w:
        sl, out = os.path.join(w, 's'), os.path.join(w, 'o'); make(sl, files)
        m1, got = read(out) if ib.bundle(sl, out) else None
        for rel, data in files.items(): assert got[rel] == data, rel
        assert '_live/inpage.py' in got and m1['files'] == len(files) and len(m1['chunks']) > 3
        assert ib.bundle(sl, out)['chunks'] == m1['chunks']  # deterministic
        make(sl, {'valuation/runs/2026-11-24/S1/supervisor.json': rnd(300_000, 'new')})
        m2, got = read(out) if ib.bundle(sl, out) else None
        assert len(set(m2['chunks']) - set(m1['chunks'])) == 1, 'one changed file must change one pack'
        assert sorted(os.listdir(out)) == sorted(['bundle.json', *m2['chunks']])  # old packs removed
        assert got['valuation/runs/2026-11-24/S1/supervisor.json'] == rnd(300_000, 'new')
        assert json.load(open(os.path.join(sl, 'inpage_manifest.json')))['id'] == m2['id']
    print('test_inpage_bundle ok')


if __name__ == '__main__':
    main()
