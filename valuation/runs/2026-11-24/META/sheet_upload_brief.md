# Driver-model Sheet in Claude Sheets (REFRESH 2e; Kilian 2026-11-23; edit in place, Kilian 2026-11-30)

Put the verified driver model for META (round 2026-11-24) in META's Claude Sheet. The thread doing the update runs these steps
itself (the Artifact tool and the Claude Docs connector; a worker may not have the connector).
File: /mnt/project-files/valuation/runs/2026-11-24/META/driver_model_META.xlsx (already checked against model_engine.json by
`model_sheet.py verify`). Never read the file into context; the upload sends it as is.

EDIT THE EXISTING SHEET, NEVER MAKE A NEW ONE (Kilian 2026-11-30: "why on earth are you building new sheets just edit the existing
ones"). META's Sheet: https://claude.ai/artifact/8eaEPrEcgwHaKBKaR3rwXx. Only when that says "none" (a name's first Sheet) do step 0.

0. FIRST SHEET ONLY: Artifact publish with type_url https://claude.ai/artifact/RoVz4QPcPto4DDQBtvX1Jf, title "META driver model", no files. Use its url below.
1. UPLOAD: Artifact publish with url = the Sheet, file_path = the xlsx above, asset: true. Note the asset id. (If the path is
   refused as outside the working directory, copy the file to the scratchpad first and upload the copy.)
2. FIND THE NODE: Claude Docs read ref {"object":"project","id":"<id>"} -> files[0].content.id (engine workbook), and
   workbook.readSheets: the names of the sheets there now (the old tabs) and its revision (REV_BEFORE: the last version
   that holds the previous round; Version history keeps it).
3. IMPORT: Claude Docs update ref {"object":"node","id":"<node>"}, container {"kind":"project","id":"<id>"},
   engine "workbook", opId "import-META-2026-11-24", payload {"kind":"importFile","asset":"<asset id>"}. The file's tabs come in
   beside the old ones, named "<tab> 2" (nameInTheFile = the tab's own name). notBroughtIn may list the Sources hyperlinks,
   and functionsNotKnown GOOGLEFINANCE (the Live price cell falls back to the run price). Anything else: report it.
4. SWAP IN PLACE: one applyEdits (base = the import's revision): deleteSheet for every old tab from step 2 (Sheet1 too on a
   first Sheet), then renameSheet each imported tab back to its nameInTheFile. Same url, same tab names; the import deleted the
   uploaded file itself (fileDeleted true). The revision this update returns is REV_AFTER.
5. CHECK: readCells sheet "Summary" range "A4:B9". B6 (Model target) must be 499.26 and B8 (Research target (12m))
   499.26 (to the cent; rule 16: Sheet = engine exactly). Any #ERROR/#REF/#NAME cell: stop and report.
6. LINK: `python3 /mnt/project-files/valuation/name_update.py link 2026-11-24 META <Sheet url> --rev-before REV_BEFORE --rev-after REV_AFTER` (same url as
   before: records it under this round; on an in-place update link refuses without both revisions). The revisions go in
   runs/2026-11-24/META/sheet_route.json and, with driver_model_META.xlsx, into git at the nightly data commit, so every round
   of the Sheet is kept (Kilian 2026-11-30). Never restore an older version or delete Version history.

A workbook holds at most 200 sheets, deleted ones counted, so each in-place update uses ~14 of them. If the import is refused for
that limit, stop and tell Kilian (do not make a new Sheet on your own).

Report: SYM, the Sheet url, B6, B8, and anything import listed under notBroughtIn or functionsNotKnown beyond the two above.
