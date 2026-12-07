"""Tests for plugin_desc_check.py: python3 plugins/thread-guard/hooks/test_plugin_desc_check.py"""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import plugin_desc_check as h
P = '/x/plugins/thread-guard/.claude-plugin/plugin.json'
OLD = json.dumps({'name': 'thread-guard', 'version': '0.2.18', 'description': 'short one'}, indent=2)
R = lambda p: OLD
C = lambda t, ti: h.check(t, ti, R)
assert C('Edit', {'file_path': P, 'old_string': '"short one"', 'new_string': '"short one, and more"'})
assert C('Write', {'file_path': P, 'content': OLD.replace('short one', 'a much longer one')})
assert C('Edit', {'file_path': P, 'old_string': '"version"', 'new_string': '"version'})                    # unparseable
assert C('Bash', {'command': "python3 -c \"import json; json.dump(d, open('plugins/thread-guard/.claude-plugin/plugin.json','w'))\""})
assert C('Edit', {'file_path': P, 'old_string': '0.2.18', 'new_string': '0.2.19'}) is None
assert C('Edit', {'file_path': P, 'old_string': '"short one"', 'new_string': '"short"'}) is None
assert C('Bash', {'command': 'cat plugins/thread-guard/.claude-plugin/plugin.json'}) is None
assert C('Edit', {'file_path': '/x/other/plugin.json', 'old_string': 'a', 'new_string': 'bbbb'}) is None
# the shipped description stays at or under its 0.2.18 length
d = json.load(open(os.path.join(here, '..', '.claude-plugin', 'plugin.json')))['description']
assert len(d) <= 100, len(d)
print('plugin_desc_check tests passed')
