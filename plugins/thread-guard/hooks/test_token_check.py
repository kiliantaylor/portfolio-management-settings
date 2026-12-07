"""Tests for token_check.py: python3 plugins/thread-guard/hooks/test_token_check.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import token_check as h

d = tempfile.mkdtemp()
big, small = os.path.join(d, 'METHOD.md'), os.path.join(d, 'small.md')
open(big, 'w').write('x' * 70000); open(small, 'w').write('x' * 100)
assert h.check('Read', {'file_path': big}), 'whole read of a 70 KB file refused'
assert not h.check('Read', {'file_path': big, 'offset': 1, 'limit': 200}), 'read in parts allowed'
assert not h.check('Read', {'file_path': small}), 'small file allowed'
assert not h.check('Read', {'file_path': os.path.join(d, 'nope.md')}), 'missing file left to the tool'
assert h.check('Bash', {'command': f'cat {big}'})
assert h.check('Bash', {'command': 'cat METHOD.md'}, cwd=d), 'relative path resolved from cwd'
assert h.check('Bash', {'command': f'cd {d} && cat METHOD.md'}), 'cd && cat resolved'
assert not h.check('Bash', {'command': f'cat {big} | head -50'}), 'piped cat allowed'
assert not h.check('Bash', {'command': f'grep -n foo {big}'})
assert not h.check('Bash', {'command': f'cat {big} {small}'}), 'multi-file cat left alone'
assert not h.check('Write', {'file_path': big})
print('token_check tests passed')
