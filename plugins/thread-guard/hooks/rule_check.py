#!/usr/bin/env python3
"""PreToolUse hook: no standing rule without the code that enforces it (Kilian 2026-11-30, after a rule he had stated was
missed again: "don't let this happen again what do i need to do to force you to actually do stuff when i say it").

Refuses, with no override:
  1. an Edit/Write of valuation/RULES.md that adds or changes a numbered rule whose text names no check in [brackets]
     (a .py file or module.name that exists: valuation/, routines/, portfolio/, live/, or this repo's plugins/thread-guard/hooks/), unless
     Kilian's card already exempted that rule (valuation/data/rule_coverage.json no_check, with his card answer);
  2. an Edit/Write of project memory that adds a "## Kilian standing rules" bullet to MEMORY.md, or writes a `type: feedback`
     memory file, that neither cites a RULES.md rule that has a check ("RULES 49") nor names a [check: x.py];
  3. a Bash command that writes RULES.md or a memory file by other means (sed -i, redirect, tee, cp/mv, Python open(...,'w')),
     so 1 and 2 cannot be stepped around. Use Edit or Write.
So a new rule lands together with its check: build the check first (or card Kilian when code cannot check it), then write
the rule citing it. The parsing is routines/rule_coverage.py in the project folder (same rules the nightly reports on);
when it cannot be loaded, edits of RULES.md and standing memory are refused (fail closed).
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_rule_check.py
"""
import importlib.util, json, os, re, sys

ROUTINES = os.environ.get('RULE_CHECK_ROUTINES_DIR', '/mnt/project-files/routines')
MEM_RX = re.compile(r'/memory/[^\s\'"]*\.md\b')
RULES_RX = re.compile(r'(?:^|/)valuation/RULES\.md\b')
WRITE_RX = re.compile(r'\bsed\b[^|;&]*\s-i|\bperl\b[^|;&]*\s-[a-z]*i|>>?\s*["\']?\S*(?:RULES\.md|/memory/\S*\.md)|\btee\b[^|;&]*(?:RULES\.md|/memory/)'
                      r'|\b(?:cp|mv|install|dd|truncate)\b[^|;&]*(?:RULES\.md|/memory/\S*\.md)\s*(?:$|[|;&])'
                      r'|open\([^)]*(?:RULES\.md|/memory/|MEMORY\.md|\bp\b|\bf\b)[^)]*,\s*["\'][wa]|\.write_text\(|\.write\(')
EXEMPT_CMD = re.compile(r'routines/memory_trim\.py|routines/rule_coverage\.py|project_rules\.py')


def rc():
    spec = importlib.util.spec_from_file_location('rule_coverage', os.path.join(ROUTINES, 'rule_coverage.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def new_text(tool, inp, path):
    try: old = open(path).read()
    except OSError: old = ''
    if tool == 'Write': return old, inp.get('content') or ''
    o, n = inp.get('old_string') or '', inp.get('new_string') or ''
    if not o: return old, old + n
    return old, (old.replace(o, n) if inp.get('replace_all') else old.replace(o, n, 1))


def deny_text(head, items, tail):
    return f'{head}\n' + '\n'.join(f'  - {x}' for x in items) + f'\n{tail}'


TAIL = ('Build the check first (a script, a test or a hook that refuses the breach), then write the rule naming it in [brackets]. '
        'If code cannot check it, post Kilian a decision card and record his answer in valuation/data/rule_coverage.json '
        'no_check {id: {card, option, decided_utc}}. No override (Kilian 2026-11-30: "what do i need to do to force you to '
        'actually do stuff when i say it").')


def check(tool, inp, m=None):
    if tool in ('Edit', 'Write', 'MultiEdit'):
        path = str(inp.get('file_path') or '')
        is_rules, is_mem = bool(RULES_RX.search(path)), bool(MEM_RX.search(path))
        if not (is_rules or is_mem): return None
        try: m = m or rc()
        except Exception as e:
            return f'RULE CHECK: cannot load routines/rule_coverage.py ({e}); RULES.md and standing memory edits are refused until it loads.'
        old, new = new_text(tool, inp, path)
        if is_rules:
            exc = m.exceptions()
            bad = [f"rule {i}: {st['why']}" for i, t in m.changed_rules(old, new) for st in [m.rule_status(i, t, exc)] if not st['covered']]
            if bad: return deny_text('RULE WITHOUT A CHECK: this edit adds or changes a RULES.md rule that names no working check:', bad, TAIL)
            return None
        cov = m.covered_ids()
        if os.path.basename(path) == 'MEMORY.md':
            bad = [f'"{b[:90]}": {why[0]}' for b in m.new_standing(old, new) for ok, why in [m.memory_status(b, cov)] if not ok]
            if bad: return deny_text('STANDING RULE WITHOUT A CHECK: this edit adds a "Kilian standing rules" bullet that cites no '
                                     'checked RULES.md rule and names no [check: x.py]:', bad,
                                     'Put the rule in valuation/RULES.md with its check, then cite it here ("RULES 52"). ' + TAIL)
            return None
        if re.search(r'(?m)^\s*type:\s*feedback\b', new[:600]) and new != old:
            ok, why = m.memory_status(new, cov)
            if not ok: return deny_text('FEEDBACK MEMORY WITHOUT A CHECK: a feedback memory is a standing rule; this one:', [why[0]],
                                        'Cite the checked RULES.md rule it falls under ("RULES 49"), or add the rule to '
                                        'valuation/RULES.md with its check first. ' + TAIL)
        return None
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if not (re.search(r'RULES\.md', cmd) or MEM_RX.search(cmd) or 'MEMORY.md' in cmd): return None
        if EXEMPT_CMD.search(cmd): return None
        if WRITE_RX.search(cmd):
            return ('RULE CHECK: this command looks like it writes valuation/RULES.md or a memory file outside Edit/Write, '
                    'which would skip the check that every new rule names its enforcing code. Use the Edit or Write tool. '
                    'Reading (cat, grep, git show/diff) is fine.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e:
        sys.stderr.write(f'rule_check error: {e}\n')
