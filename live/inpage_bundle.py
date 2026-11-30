"""Files for in-page sizing (live/inpage.py, Kilian 2026-11-30): the slice the page starts from, and each live run's overlay.

    python3 live/inpage_bundle.py bundle SLICE OUTDIR    (live/nightly.sh push, after slicing)
        OUTDIR/bundle.json {id, chunks, bytes} and OUTDIR/bundle.<sha>.b64.txt: the slice plus live/inpage.py and
        live/patch.py as one gzip tar split into content-addressed base64 packs (bundle() below), published beside Price
        Targets (artifacts serve no archives). Writes
        SLICE/inpage_manifest.json {id, files: {path: sha1}}, which goes to live-data with the slice, so every live run
        knows what the page's bundle holds.
    python3 live/inpage_bundle.py overlay SLICE          (a test print of live run's overlay size)

overlay(SLICE) is what live/run.py writes to the Sheet's `inpage` tab after each run: every slice file that differs from
the manifest (live quotes, re-marked priors and results, the folded trades, the scorecard, research pushed intraday) and
every file it no longer has. The page lays it over its bundle before it runs the fill-dependent steps, so it starts from
exactly the state the live run ended in."""
import base64, gzip, hashlib, io, json, os, sys, tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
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


PACK_MERGE = 200_000   # consecutive small groups are packed together up to this many compressed bytes
PACK_MAX = 8_000_000   # raw tar bytes per pack (its base64 stays under the 12 M character file limit once compressed)


def group(rel):
    """Files that change together share a pack: one per run folder (runs/D/SYM), per risk model file, else per folder."""
    p = rel.split('/')
    if rel.startswith('valuation/runs/'): return '/'.join(p[:4])
    if rel.startswith('risk/model/'): return rel
    return os.path.dirname(rel)


def member(rel, p):
    """One tar member (header + data, padded to 512), so packs concatenate into one valid tar stream."""
    ti = tarfile.TarInfo(rel); ti.size = os.path.getsize(p); ti.mtime = 0; ti.mode = 0o644
    with open(p, 'rb') as f: data = f.read()
    return ti.tobuf(tarfile.PAX_FORMAT, 'utf-8', 'surrogateescape') + data + b'\0' * (-len(data) % 512)


def gz3(raw):
    """gzip member whose length is a multiple of 3 (padded in the header's FEXTRA field, which gzip readers skip), so the
    packs' base64 texts join into one valid base64 text: a page that joins the chunk texts before decoding still works."""
    z = gzip.compress(raw, compresslevel=9, mtime=0)
    k = -(len(z) + 6) % 3
    extra = b'PD' + k.to_bytes(2, 'little') + b'\0' * k
    hdr = bytearray(z[:10]); hdr[3] |= 4  # FLG.FEXTRA
    return bytes(hdr) + len(extra).to_bytes(2, 'little') + extra + z[10:]


def bundle(slice_dir, out):
    """2026-11-30 (Kilian "it takes you too long to publish to pt"): the bundle is a list of content-addressed packs,
    bundle.<sha>.b64.txt, each a gzip member holding whole tar members. Joined in order they are one multi-member gzip of
    one tar stream (tarfile reads it as before). A pack whose files did not change keeps its name, so a republish only
    uploads the packs that changed (valuation/publish_pt.py) and the browser keeps the rest cached."""
    man = {rel: sha(p) for rel, p in files(slice_dir)}
    entries = [(rel, p) for rel, p in files(slice_dir)] + [(f'_live/{f}', os.path.join(HERE, f)) for f in OWN]
    groups = []  # [[key, [raw members]]] in path order
    for rel, p in entries:
        k = '_live' if rel.startswith('_live/') else group(rel)
        if not groups or groups[-1][0] != k: groups.append([k, []])
        groups[-1][1].append(member(rel, p))
    packs, cur, cur_z = [], [], 0
    def flush():
        nonlocal cur, cur_z
        if cur: packs.append(b''.join(cur))
        cur, cur_z = [], 0
    for k, mem in groups:
        raw = b''.join(mem)
        if len(raw) > PACK_MAX:  # one big folder: split it at member boundaries
            flush(); part = []
            for m in mem:
                if part and sum(map(len, part)) + len(m) > PACK_MAX: packs.append(b''.join(part)); part = []
                part.append(m)
            if part: packs.append(b''.join(part))
            continue
        z = len(gzip.compress(raw, compresslevel=1, mtime=0))
        if z >= PACK_MERGE: flush(); packs.append(raw); continue
        if cur_z + z > PACK_MERGE: flush()
        cur.append(raw); cur_z += z
    flush()
    packs[-1] += b'\0' * 1024  # end of the tar stream
    zs = [gz3(r) for r in packs]
    bid = hashlib.sha1(b''.join(zs)).hexdigest()[:16]
    os.makedirs(out, exist_ok=True)
    chunks = []
    for z in zs:
        name = f'bundle.{hashlib.sha1(z).hexdigest()[:16]}.b64.txt'; chunks.append(name)
        dst = os.path.join(out, name)
        if not os.path.exists(dst): open(dst, 'w').write(base64.b64encode(z).decode())
    for f in os.listdir(out):
        if f.startswith('bundle.') and f != 'bundle.json' and f not in chunks: os.remove(os.path.join(out, f))
    meta = dict(id=bid, chunks=chunks, bytes=sum(map(len, zs)), files=len(man))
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
