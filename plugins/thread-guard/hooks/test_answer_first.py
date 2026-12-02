"""Tests for answer_first.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_answer_first.py"""
import datetime as dt, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answer_first as a

T0 = dt.datetime(2026, 11, 30, 15, 27, tzinfo=dt.timezone.utc)
def at(m): return (T0 + dt.timedelta(minutes=m)).isoformat().replace('+00:00', 'Z')
def human(m): return dict(type='user', timestamp=at(m), message=dict(role='user', content='<wake><message from="human" trust="principal" author="K">why</message></wake>'))
def relay(m): return dict(type='user', timestamp=at(m), message=dict(role='user', content='<relay from="coordinator">note</relay>'))
def tool(m, name): return dict(type='assistant', timestamp=at(m), message=dict(role='assistant', content=[dict(type='tool_use', name=name, input={})]))
def result(m): return dict(type='user', timestamp=at(m), message=dict(role='user', content=[dict(type='tool_result', content='from="human" trust="principal"')]))

def owed(entries, now_min):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False); f.write('\n'.join(json.dumps(e) for e in entries)); f.close()
    try: return a.reply_owed(f.name, T0 + dt.timedelta(minutes=now_min))
    finally: os.unlink(f.name)

assert owed([human(0), tool(1, 'Bash')], 4) is None                                   # inside 5 minutes
assert owed([human(0), tool(1, 'Bash'), result(2)], 6) == 360                          # late, a tool result is not a human message
assert owed([human(0), tool(1, 'mcp__hearthbot__update_progress_checklist')], 6)       # a checklist is not a reply
assert owed([human(0), tool(1, 'mcp__hearthbot__react')], 6)                           # nor a reaction
assert owed([human(0), tool(3, 'mcp__hearthbot__post_message')], 30) is None           # replied
assert owed([human(0), tool(3, 'mcp__hearthbot__post_message'), human(10)], 16)        # a new message resets it
assert owed([human(0), tool(3, 'mcp__hearthbot__post_message'), relay(10)], 30) is None  # coordinator notes don't
assert owed([relay(0)], 30) is None
assert owed([], 30) is None

S = lambda c: bool(a.mount_search('Bash', {'command': c}))
assert S('cd /mnt/project-files/ && ls && grep -rln foo --include=*.py . | head')
assert S('grep -rn foo /mnt/project-files/') and S('find /mnt/attach/project-files -name x') and S('du -sh /mnt/project-files')
assert not S('cd /mnt/project-files/valuation && grep -rn foo .')
assert not S('grep -rn foo /mnt/project-files/valuation') and not S('ls /mnt/project-files/') and not S('du -sh /mnt/project-files/risk')
assert a.mount_search('Grep', {'path': '/mnt/project-files/'}) and not a.mount_search('Grep', {'path': '/mnt/project-files/valuation'})

# SUBAGENTS (2026-12-02): a checker subagent can't post, so ANSWER WITHIN 5 MINUTES must not refuse its calls; the
# whole-mount search refusal still applies to it.
import subprocess
def hook(inp, entries):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False); f.write('\n'.join(json.dumps(e) for e in entries)); f.close()
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'answer_first.py')],
                         input=json.dumps(dict(inp, transcript_path=f.name)), capture_output=True, text=True).stdout
    os.unlink(f.name); return out.strip()
old = dict(type='user', timestamp=(dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=20)).isoformat().replace('+00:00', 'Z'),
           message=dict(role='user', content='<wake><message from="human" trust="principal" author="K">why</message></wake>'))
assert 'REPLY FIRST' in hook(dict(tool_name='Read', tool_input={}), [old])                     # parent still bound
assert hook(dict(tool_name='Read', tool_input={}, agent_id='a1'), [old]) == ''                # subagent not
assert 'WHOLE-MOUNT' in hook(dict(tool_name='Grep', tool_input={'path': '/mnt/project-files/'}, agent_id='a1'), [old])
print('test_answer_first ok')
