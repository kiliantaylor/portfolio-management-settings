"""Tests for write_log.py: every file written in this process and in child Python processes is recorded; reads are not."""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import write_log

d = os.path.realpath(tempfile.mkdtemp(prefix='write_log_test_'))
pre = os.path.join(d, 'pre.json'); open(pre, 'w').write('{}')  # written before start: not recorded
log = write_log.start(os.path.join(d, 'writes.log'))
open(os.path.join(d, 'a.json'), 'w').write('{}')
open(pre).read()  # read only: not recorded
with open(os.path.join(d, 'tmp'), 'w') as f: f.write('x')
os.replace(os.path.join(d, 'tmp'), os.path.join(d, 'b.json'))  # atomic write: the target is recorded
fd = os.open(os.path.join(d, 'c.csv'), os.O_WRONLY | os.O_CREAT); os.close(fd)
child = "import json,subprocess,sys; open(sys.argv[1]+'/child.json','w').write('1'); open(sys.argv[1]+'/pre.json').read(); " \
        "subprocess.run([sys.executable,'-c',\"open('%s/grandchild.json','a').write('1')\" % sys.argv[1]], check=True)"
subprocess.run([sys.executable, '-c', child, d], check=True)
w = write_log.read(log)
for n in ('a.json', 'b.json', 'c.csv', 'child.json', 'grandchild.json'): assert os.path.join(d, n) in w, (n, w)
assert pre not in w, w
assert log not in w
# the image's own sitecustomize still loads in children (system zlib)
r = subprocess.run([sys.executable, '-c', 'import sys; print("sitecustomize" in sys.modules)'], capture_output=True, text=True)
assert r.stdout.strip() == 'True', r
print('test_write_log: all passed')
