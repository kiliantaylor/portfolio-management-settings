"""The only way to write data/zacks_basis.json (2026-12-09: whole-file writes from concurrent threads dropped INTC's conversion item
between two threads' read and write; the coordinator asked that writes merge per name or lock).

update(sym, fn) takes an exclusive lock file (O_CREAT|O_EXCL: atomic on the shared network mount, where flock is not reliable
across containers), re-reads the file, calls fn(entry) on that one name's entry (a dict; fn changes it in place or returns a new one),
and writes the whole file back through a temp file + os.replace, so every other name is as the file held it under the lock.
A lock older than STALE_S seconds (a killed writer) is broken.

CLI: python3 zacks_basis_io.py show SYM"""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
FILE = os.path.join(HERE, 'data', 'zacks_basis.json')
STALE_S, WAIT_S = 120, 300


class _Lock:
    def __init__(self, path): self.p = path + '.lock'
    def __enter__(self):
        t0 = time.time()
        while True:
            try:
                fd = os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(fd, f'{os.getpid()} {time.time()}'.encode()); os.close(fd); return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.p) > STALE_S: os.remove(self.p); continue
                except FileNotFoundError: continue
                if time.time() - t0 > WAIT_S: raise TimeoutError(f'{self.p} held for over {WAIT_S}s')
                time.sleep(0.2)
    def __exit__(self, *a):
        try: os.remove(self.p)
        except FileNotFoundError: pass


def update(sym, fn, path=None):
    """Applies fn to sym's entry under the lock; returns the new entry. Other names are untouched."""
    path = path or FILE
    with _Lock(path):
        D = json.load(open(path))
        e = D.get(sym) or {}
        r = fn(e)
        D[sym] = e if r is None else r
        tmp = f'{path}.{os.getpid()}.tmp'
        with open(tmp, 'w') as f: json.dump(D, f, indent=1)
        os.replace(tmp, path)
        return D[sym]


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'show': print(json.dumps(json.load(open(FILE)).get(sys.argv[2]), indent=1))
