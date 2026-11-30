"""Files for in-page sizing (live/inpage.py, Kilian 2026-11-30): the slice the page starts from, and each live run's overlay.

    python3 live/inpage_bundle.py bundle SLICE OUTDIR    (live/nightly.sh push, after slicing)
        OUTDIR/bundle.json {id, chunks, bytes} and OUTDIR/bundle.N.b64.txt: the slice plus live/inpage.py and live/patch.py
        as one gzip tar in base64 text chunks, published beside Price Targets (artifacts serve no archives). Writes
        SLICE/inpage_manifest.json {id, files: {path: sha1}}, which goes to live-data with the slice, so every live run
        knows what the page's bundle holds.
    python3 live/inpage_bundle.py overlay SLICE          (a test print of live run's overlay size)

overlay(SLICE) is what live/run.py writes to the Sheet's `inpage` tab after each run: every slice file that differs from
the manifest (live quotes, re-marked priors and results, the folded trades, the scorecard, research pushed intraday) and
every file it no longer has. The page lays it over its bundle before it runs the fill-dependent steps, so it starts from
exactly the state the live run ended in."""
import base64, gzip, hashlib, io, json, os, sys, tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
CHUNK = 12_000_000  # characters per published text file (16 MB limit per file)
SKIP_DIRS = {'.git', '__pycache__', '.github'}
SKIP_FILES = {'inpage_manifest.json'}
OWN = ('inpage.py', 'patch.py')  # live/ files the page runs, packed under _live/


def files(slice_dir):
    for dp, dn, fn in os.walk(slice_dir):
        dn[:] = sorted(d for d in dn if d not in SKIP_DIRS)
        for f in sorted(fn):
            if f in SKIP_FILES or f.endswith('.pyc'): continue
            p = os.path.join(dp, f); yield os.path.relpath(p, slice_dir), p


def sha_bytes(b): return hashlib.sha1(b).hexdigest()


def sha(p):
    with open(p, 'rb') as f: return sha_bytes(f.read())


def bundle(slice_dir, out):
    man = {rel: sha(p) for rel, p in files(slice_dir)}
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0, compresslevel=9) as gz, tarfile.open(fileobj=gz, mode='w', format=tarfile.PAX_FORMAT) as tar:
        def add(rel, p):
            ti = tarfile.TarInfo(rel); ti.size = os.path.getsize(p); ti.mtime = 0; ti.mode = 0o644
            with open(p, 'rb') as f: tar.addfile(ti, f)
        for rel, p in files(slice_dir): add(rel, p)
        for f in OWN: add(f'_live/{f}', os.path.join(HERE, f))
    raw = buf.getvalue(); bid = hashlib.sha1(raw).hexdigest()[:16]
    text = base64.b64encode(raw).decode()
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.startswith('bundle.'): os.remove(os.path.join(out, f))
    chunks = []
    for i in range(0, len(text), CHUNK):
        name = f'bundle.{len(chunks)}.b64.txt'; open(os.path.join(out, name), 'w').write(text[i:i + CHUNK]); chunks.append(name)
    meta = dict(id=bid, chunks=chunks, bytes=len(raw), files=len(man))
    json.dump(meta, open(os.path.join(out, 'bundle.json'), 'w'))
    json.dump(dict(id=bid, files=man), open(os.path.join(slice_dir, 'inpage_manifest.json'), 'w'))
    return meta


def overlay(slice_dir):
    """{bundle, files: {path: base64}, deleted: [path]} against SLICE/inpage_manifest.json, or None without one."""
    try: man = json.load(open(os.path.join(slice_dir, 'inpage_manifest.json')))
    except FileNotFoundError: return None
    have, changed = set(), {}
    for rel, p in files(slice_dir):
        have.add(rel)
        if man['files'].get(rel) != sha(p):
            with open(p, 'rb') as f: changed[rel] = base64.b64encode(f.read()).decode()
    return dict(bundle=man['id'], files=changed, deleted=sorted(set(man['files']) - have))


def pack(payload):
    """The text the Sheet holds: gzip + base64 of the JSON (the page reverses it with DecompressionStream)."""
    return base64.b64encode(gzip.compress(json.dumps(payload, separators=(',', ':')).encode(), mtime=0)).decode()


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'bundle': print(json.dumps(bundle(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))))
    elif cmd == 'overlay':
        o = overlay(os.path.abspath(sys.argv[2]))
        print(json.dumps(None if o is None else dict(bundle=o['bundle'], files=sorted(o['files']), deleted=o['deleted'], chars=len(pack(o)))))
    else: sys.exit(__doc__)
