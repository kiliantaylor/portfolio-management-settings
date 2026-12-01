#!/usr/bin/env python3
"""PreToolUse hook: model Claude Sheet builds run without asking (Kilian 2026-11-30, "always rebuild Claude Sheets at
finish"; "don't make me ask ever again"; card yes 2026-11-30 03:11Z).

Approves only the calls of the driver-model Sheet brief (valuation/agents/claude_sheet_upload.md):
  1. Artifact publish from the Sheets type, titled "<SYM> driver model (<YYYY-MM-DD>)", with no files,
  2. Artifact asset upload of a driver_model_<SYM>.xlsx to an existing artifact,
  3. Claude Docs update on the workbook: the importFile of that upload (opId "import-..."), and deleting Sheet1.
Anything else (deletes, sharing, other pages, other edits) prints nothing and goes through the normal checks.
"""
import json, os, re, sys

SHEETS_TYPE = 'https://claude.ai/artifact/RoVz4QPcPto4DDQBtvX1Jf'
TITLE = re.compile(r'^[A-Z][A-Z0-9.\-]{0,9} driver model \(\d{4}-\d{2}-\d{2}\)$')
XLSX = re.compile(r'^driver_model_[A-Z][A-Z0-9.\-]{0,9}\.xlsx$')
ARTIFACT = re.compile(r'^https://claude\.ai/(code/)?artifact/[A-Za-z0-9-]+$')
WHY = 'Driver-model Claude Sheet build: Kilian\'s standing OK (2026-11-30, "always rebuild Claude Sheets at finish").'


def artifact_ok(i):
    if i.get('action') not in (None, 'publish') or i.get('force') or i.get('capabilities') is not None:
        return False
    if i.get('type_url') == SHEETS_TYPE:  # 1. new Sheet
        return (TITLE.match(i.get('title') or '') is not None
                and not any(i.get(k) for k in ('url', 'file_path', 'file_paths', 'files', 'edits', 'asset')))
    if i.get('asset') is True:  # 2. xlsx upload
        return (ARTIFACT.match(i.get('url') or '') is not None
                and XLSX.match(os.path.basename(i.get('file_path') or '')) is not None
                and not any(i.get(k) for k in ('file_paths', 'from_url', 'asset_ids', 'type_url', 'files', 'edits')))
    return False


def docs_ok(i):
    p = i.get('payload')
    if isinstance(p, str):
        try: p = json.loads(p)
        except ValueError: return False
    if not isinstance(p, dict) or i.get('engine') != 'workbook' or (i.get('ref') or {}).get('object') != 'node':
        return False
    if p.get('kind') == 'importFile':
        return str(i.get('opId', '')).startswith('import-')
    if p.get('kind') == 'applyEdits':
        edits = p.get('edits') or []
        return bool(edits) and all(isinstance(e, dict) and e.get('kind') == 'deleteSheet' and e.get('sheet') == 'Sheet1'
                                   and set(e) <= {'kind', 'sheet'} for e in edits)
    return False


def main():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    tool, i = ev.get('tool_name', ''), ev.get('tool_input') or {}
    ok = artifact_ok(i) if tool == 'Artifact' else docs_ok(i) if tool == 'mcp__Claude_Docs__update' else False
    if ok:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'allow',
                                                 'permissionDecisionReason': WHY}}))


if __name__ == '__main__':
    main()
