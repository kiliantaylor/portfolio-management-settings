
You are ONE modeler refreshing an existing, citation-checked research round for APP with what has happened since.
This is not a full run: there are no forecasters, no supervisor round and no revision round. The forecasters' 12-month
distribution from the base round is kept, and combine.py re-centres it on the value your reconciled set gets from
model_engine.py. So the quality of this one set is the whole job.

- Base round: /mnt/project-files/valuation/runs/2026-11-04/APP (research date 2026-11-04; gate-clean). Its research target (12m): 413.09 (driver model).
- Your folder: /mnt/project-files/valuation/runs/2026-11-18/APP (update date 2026-11-18, the last close). The base round's agent files and supervisor.json are
  copied here; you edit the copy of supervisor.json and update.json only.
- Mode: **update**. Trigger: model fix: net interest rebuilt on gross notes + cash yield (EPS-bridge check 11-18, Kilian OK).
- Flags already set by the script: none.
- A name with a driver model never goes to a full run (Kilian 2026-11-04): whatever would once have escalated (a big value
  move, a guide withdrawn, a move past 2x the implied one, a thesis trigger hit, structural news, an old base round) is a
  flag you handle inside this update, never a reason to stop.
- Sector playbook: software_internet.
- New since the base round (SEC filings; read the results release and the 10-Q/10-K first):
  - (none found in the SEC feed; check the company IR page)

## Read first
1. /mnt/project-files/valuation/agents/model_inputs.md: the `model_inputs` format and its rules (deep modeling, no DCF except the
   neoclouds, 3 projected years, guidance_check, sourcing). Everything in it applies to your set.
2. The playbook named above, if any: /mnt/project-files/valuation/agents/playbooks/<name>.md.
3. /mnt/project-files/valuation/runs/2026-11-04/APP/supervisor.json: `fair_value.reason`, `key_drivers`, `thesis_triggers` (older rounds: `thesis_break_reason`),
   `disagreements`, `sources`; in update mode also `model.reconciled_inputs` (the set you are updating).
   In build mode also skim the base agent files' `fair_value.methods[].inputs_detail` and `scenarios`, and
   /mnt/project-files/valuation/runs/2026-11-04/APP/model_backfill/supervisor.json if it exists (a transcription of the old work; a starting point only).
4. /mnt/project-files/valuation/runs/2026-11-18/APP/facts.md: a fresh SEC XBRL fact pack that includes the new quarter (cite ids in `fact_ids`).
5. The new information: the results release (8-K exhibit 99.1), the 10-Q/10-K when filed, the earnings-call transcript
   (/mnt/project-files/valuation/notes/transcripts/SYM_<print date>.md; if missing run `python3 /mnt/project-files/valuation/transcripts.py get SYM PRINT_DATE`,
   cite its fool.com URL; if still not out, the company's IR site or a PDF Kilian uploaded; never Yahoo Finance), and post-print consensus (Bigdata.com company
   tearsheet analyst estimates, https://bigdata.com, or a consensus page that shows the figure and its date).
   Use Bigdata.com search for material news since 2026-11-04.
6. Logged news moves (Kilian 2026-11-17, auto-updates on news): `python3 -c "import json;print(json.dumps(json.load(open('/mnt/project-files/valuation/data/driver_news.json'))['names'].get('APP'),indent=1))"`
   lists every sourced driver move the nightly news step logged since 2026-11-04 (row, years, screen delta, URL, evidence). Open each
   source and research the row's path from it; the logged delta is a screen, never an input (no back-solving: rule 5). Say in
   `what_changed` which logged moves you took, resized or rejected and why. Do not read anything under /mnt/project-files/valuation/priors/ (blind to the
   option market, like every research agent).

## What to do
**Update mode** (the base round has a gate-clean driver model): bring in the new information and re-check every projected year of every driver against its evidence.
- Roll the actuals: the base fiscal year or latest quarter, balance-sheet date, cash, debt, net debt, diluted shares.
- **Buybacks** (Kilian 2026-11-05): when the share count falls through buybacks by more than ~2% a year, price them at a
  stated price (a recent close or average repurchase price; a path that rises with EPS is fine), never at the model value, and
  keep or write `shares.buyback` {ref_price, retired: [{from, to, shares, ref_price?}], basis}: the shares the path retires per
  span at that price (net of issuance priced the same way). The nightly step re-prices them at the close (buyback_reprice.py);
  do not reset the price to spot by hand. Keep any stored `reprice` only if the path is unchanged; otherwise drop it.
- Re-argue each projected year of each driver (segment growth, margins, capex, working capital, buybacks) with the
  print, the call and the new guide. **No carried paths** (Kilian 2026-11-04): every projected year of every driver must rest on
  its own cited real-world evidence for its direction and level (hedge book and forward curves, contracted volumes, capacity
  and ramp dates, market size and share, pricing, a mix shift, a management statement checked against its record). "Live
  path", "old step", "ly + shift to live" or an earlier round's assumption are not evidence. Review every year of every
  driver, not only the ones the print moves; keep a year only if its evidence still holds (say which).
  **No pure extrapolation** (Kilian 2026-11-05 / 2026-11-09): a fitted or extended past trend is never a path on its own. Build
  the real-world case (what drives the line: end-market growth, share, customers, contracts, prices) and size it from outside
  data; a past trend can be one input beside it, said so. Where the evidence is thin, say which way it points and put the
  options in judgment_calls_for_kilian, each with its real-world case and value effect.
  **The guide is a cross-check, never the level** (Kilian 2026-11-09, VST FY2027 set to guide midpoint x the usual beat with
  gen_price back-solved to hit it): build each year bottom-up from the drivers, then compare with the guide, the
  record-adjusted guide and consensus in guidance_check. Never set a year's total to the guide or the record-adjusted guide
  and solve a driver (price, margin, fixed cost) to reach it. The company's usual beat may enter only as a named, sized
  component with its own cause (e.g. hedging gains, plant availability), not as a multiplier on the midpoint.
  **No carried-forward periods** (Kilian 2026-11-17, AMZN Q4 FY2026 capex = Q3 x the lowest past Q4/Q3 ratio: "you must
  project economic reality, not just blindly project forward past data"): never set a forecast period from a past period:
  last quarter x a past ratio (seasonal or sequential), a level or rate held at / rolled from a past quarter or year, a past
  step or growth rate reused. Project what drives the period (orders and backlog, capacity coming online, contracts and
  commitments, customers' own plans, prices, outside forecasts) with its own sources. forecast_lint.py refuses carry wording
  and numbers (a forecast quarter repeating the set's own past q/q or y/y, or the last actual held flat).
  **Guide as a last resort only, flagged** (Kilian 2026-11-17): if no driver-based build is possible for a period, the guide
  (or guide x the usual beat) may set it, but only with a `guide_use` declaration on the guidance_check row (or on the driver /
  driver_build constant for "guide less reported" residuals): {"kind": "guide" | "guide_x_beat", "why_nothing_better": ">= 150
  chars", "tried": [{"build": "...", "why_not": ">= 40 chars"}], "source": "src N | URL"}. It is listed for Kilian beside the
  cards, in the update reply and in the memo; an incomplete declaration fails the gate.
- Multiples change only with argued evidence (a peer re-rating is not enough on its own; say why it applies). Exception: the
  exit-multiple rule: exit = peer median x (own NTM multiple / peer
  median)^0.8 (0.75 Materials/Energy), own multiple on the peers' basis, a different k only with evidence; apply it on any
  peer refresh.
- **Growth term** (Kilian 2026-11-10): every update round then scales each horizon multiple by the growth factor. Refresh
  consensus (`python3 /mnt/project-files/valuation/nasdaq_est.py APP`), run `python3 /mnt/project-files/valuation/exit_growth.py APP 2026-11-18`
  on the reconciled set, multiply each horizon multiple (and SOTP segment multiple) by `factor` (divide an FCF yield), and
  record `comps_summary.growth_term` = the printed {factor, dG_ours, dG_cons, consensus_source, retrieved_utc}. Use
  `--no-consensus` only when consensus FY1 is distorted by one-offs (say which) or lacks a year. Over 5% -> a card with the
  consensus and our growth paths, the slopes and their evidence (METHOD.md 'Growth term').
- **Peers: quality before count** (Kilian 2026-10-26 / 2026-10-30): 10-12 GOOD peers if they exist; fewer is fine, say how many and why no more in `comps_summary.peer_count_flag`. Never add a weaker peer to reach 10. Every peer in `comps_summary.rows` carries `fit` = {segment, revenue_share, why}: the part of the subject it matches and that part's share of the subject's revenue in the year the multiple reads. A peer matching under 25% of revenue is segment-only: it values that segment, never the whole-company median. `model_engine.py check` prints a missing fit, a sub-25% peer or a missing count flag under GUIDANCE (quarterly sets).
- `guidance_check`: add the just-reported period to each metric's track record (first guide for that period vs the
  actual), add any new guide as the current guide, recompute `median_vs_mid_pct` and the record-adjusted guide, and state
  your value's position (above | inside | below) and why. Never copy the guide into the set.
- `reference`: post-print consensus and the new guide, cited and dated.
- **Driver-led sets, every name**: an update or earnings
  round updates the drivers, not the line items. Roll the reported actuals into each driver's `base` (cited to the new
  filing), re-check every year of each path against its evidence and re-set it where the print, call or guide moves it (a guide-based path keeps its `guidance_check`), check
  the base residual stays within ~3%, and let `driver_build` carry the line items. A set (any name) that has no drivers
  yet gets them in this round, and the round ends with the driver-model Sheet (REFRESH 2e). `key_drivers` = the drivers' ids and new values.
  A set built on disclosed segment lines is not rebuilt in an update, but a driver you add or replace starts from an economic driver mapped into the segment (Kilian 2026-11-04; agents/model_inputs.md "Economic drivers first"). Adding or replacing a driver needs Kilian's approval first: propose it in your output and leave the set unchanged until he approves ("Approval before build").
- **Quarterly sets** (the set has `quarters`; format in the valuation/model_drivers.py docstring, "Quarterly sets"): the new quarter becomes actual. Raise `quarters.actual` by one, put the reported value in each driver's quarter (the script already did this for scripted drivers), and add the quarter's `driver_build.quarters.reported` line items (revenue, operating income, every segment, da / capex / sbc / tax_rate / eps where built) from the 10-Q or the release (flag release rows for a 10-Q re-check). Then re-forecast the next quarter from the new guide with a quarter guidance_check (past quarter guides vs actuals, never at face value) and re-check the later quarters against the year path and seasonality. The gate checks the changed quarters.
  - **Seasonal shapes from several years, never one** (Kilian 2026-11-09, VST Q3 retail 98 vs our 37: the shape was copied from FY2025 alone, whose Q3 was the lowest since 2022): split each year into quarters by the mean (or median) quarter share of at least 3 reported years (say which years; drop a year only with a cited one-off such as Winter Storm Uri), and where a hedge book, forward curve or guide gives the quarter or half, use that instead. A small residual quarter (a margin squeeze quarter, a segment near zero) gets the reported range of past values in its derivation, so the post-print report can tell noise from a miss.
- **Financing events** (format in agents/model_inputs.md, "Probable financing at expected value"): a financing event that
  closed or priced since the base round moves out of `financing_events` into `balance` and `shares` at its actual terms. A
  new or changed probable one (announced plan, filed shelf or ATM, call comments, credible report, a funding gap the build
  shows) with a cited probability of at least 20% goes in or is re-sized; one that is withdrawn comes out. The gate checks
  the changed events.
- **Actuals already landed by script** (none: no driver set, no mapped driver, or the pull failed; take every actual from the filings): xbrl_actuals.py pulled each mapped driver's reported quarters
  from the SEC XBRL filings into the driver's `actuals` (quarters with accession numbers, YTD pace vs the path) and, for
  quarters new to the set, moved the first projected year by their surprise against the path (later years scaled the
  same; the derivation says so; update.json `xbrl_actuals`). Do not re-derive or re-cite those actuals. Judge only the
  forward values: keep the scripted y1 or change it with a stated reason (e.g. a guide for the rest of the year), and
  set the later years. Drivers listed under `xbrl_actuals.agent` (no XBRL tag: unit volumes, prices, non-GAAP margins,
  outside data) you source from the filings as before. When `actuals.new_fy` is set, the fiscal year has closed: roll
  the base to that actual and add the new third year.
  The gate checks the script's rows by script (re-pull from the filings) only while you leave their years as rolled; any
  driver whose years you change goes to the gate agents, so give the reason in its derivation.

**Build mode** (the name has no gate-clean driver model yet): write one complete reconciled set, as the supervisor
of a full run would (agents/model_supervisor.md rules: deep build per the playbook, no DCF unless the name is a
neocloud, argued horizon multiples, guidance_check, judgment calls flagged). Carry the base round's cited, still-valid
work across (keep its source URLs and fact ids) and bring it up to date with the new quarter. Where the base forecasters
disagreed, use the supervisor's settled view or say how you settled it.

Both modes:
- Review `thesis_triggers` and the `key_drivers` against the print. Change them only with cited evidence, and say what
  changed. A round that still has only `thesis_break_price` / `thesis_break_reason` gets `thesis_triggers` written now: 2 to 4
  specific fundamental events from the reason and the print, each {event, check, source_ids}; drop the price (Kilian
  2026-11-05: the stop is set independently; spend the effort on an evidenced downside case instead).
- Every number follows the sourcing rules: verify it at the source, cite it, label estimates with their derivation.
- Do not mention trading costs anywhere.

## What to write
1. /mnt/project-files/valuation/runs/2026-11-18/APP/supervisor.json (edit the copy; keep every other key):
   - `as_of` = "2026-11-18".
   - `model` = {"reconciled_inputs": {...}, "reasoning": "...", "set_review": []}. `reasoning` names the playbook's
     primary method and how the set carries it, the cross-check multiples, one line per guided metric (guide,
     record-adjusted guide, consensus, your value, position), and what this update changed and why.
   - `sources`: APPEND new sources to the end of the list, so the base round's `source_ids` still point at the same URLs.
   - `fair_value.value` = the engine's base horizon value for your set; prepend to `fair_value.reason`
     "Model update 2026-11-18 (update): <one or two sentences>.".
   - `thesis_triggers` / `key_drivers` as reviewed above (remove `thesis_break_price` / `thesis_break_reason`).
   - `judgment_alternatives` (Kilian 2026-11-09): see the rule below; then run judgment_check.py size, after your last
     change to the set (a later change makes the sizing stale and the gate refuses).
   - `judgment_calls_for_kilian`: [{item, question, context, options, recommendation, why, fv_effect_pct}] for any call you are unsure
     of, any leg weight or multiple premium resting on judgment, and EVERY judgment input with an evidence-based alternative
     that moves the research target (12m) by more than 5% (engine-sized by judgment_check.py; never sized against the guide
     midpoint or only against options you picked). Empty list if none.
     Card format (Kilian 2026-11-10: "when you give me cards relevant to valuations i need you to give full context as well as the sources + reasoning supporting each"): {item, question, context, options: [{label, reasoning, sources, research_target, fv_effect_pct}], recommendation, why, fv_effect_pct}. `context` says what the input is, what the set books and on what evidence, and why it is a call. Each option carries its own reasoning (the case for it, from the evidence) and its source links (URLs, or src ids that resolve to URLs in `sources`). Bare string options, a missing context, or an option with no reasoning or no link are refused by judgment_check.py.
   **Judgment calls are sized against the evidence, not the guide** (Kilian 2026-11-09, VST: FY2027 at the guide midpoint x 1.019 was 2.9% off the guide, so it was never carded, but building it from the hedge book moves the research target (12m) about -7%; the 2028 hedge prices alone span 131 to 158 a share). For EVERY forecast driver whose level rests on judgment (every driver whose basis is not "reported") and every `inputs_detail` row with basis "judgment", list in supervisor.json `judgment_alternatives` the evidence-based ways to build it: filings and their track record, hedge books and forward curves, contracts, capacity and ramp dates, peer data, outside forecasts found by web search. Not the guide midpoint as an alternative of its own, and not only the options you like: every build the evidence supports, each with its `source` (src id or URL) and a `patch` the engine can apply (judgment_check.py docstring has the schema; a quarterly driver is patched on its forecast quarters). Then run `python3 /mnt/project-files/valuation/judgment_check.py size 2026-11-18 APP`: the engine values each alternative and writes its `fv_effect_pct`. Any alternative over 5% is a card in `judgment_calls_for_kilian` with `item` = the same name and an fv_effect_pct equal to an engine-sized effect; every card carries `item` and an engine-sized number. A driver pinned by a signed contract or the company's own stated plan gives `why_none` naming that evidence instead. `name_update.py gate` and `finish` refuse while `judgment_check.py check` finds a gap. Write "none of the evidence-based alternatives moves the target >5%" (judgment_check.py statement prints it with what was sized), never a looser claim such as "no departure from the guide moves the target >5%".
2. /mnt/project-files/valuation/runs/2026-11-18/APP/update.json (edit; keep the keys name_update.py wrote):
   - `changed_inputs`: the exact `input` names of every row in `model.reconciled_inputs.inputs_detail` you added or whose
     value, basis or source changed (update mode; build mode may write ["*"]). The citation gate checks these rows and the
     whole `guidance_check`; unchanged rows keep the base round's clean audit, except that the gate also rechecks, by
     script, every normalizing row (tax, interest, shares, D&A / capex / NWC / SBC %, normalized margins) when a filing
     landed since the base, any normalizing row without an anchor, and any row last checked more than 90 days ago. After
     a print, refresh each normalizing row's `anchor` (agents/model_inputs.md) from the new filing and call.
     Before writing update.json run `python3 /mnt/project-files/valuation/norm_check.py set /mnt/project-files/valuation/runs/2026-11-18/APP/supervisor.json`; any row it lists
     fails the gate until it has an anchor (and cited evidence for any gap).
     For a driver-led set, list each driver you changed as "driver:<id>" (its `inputs_detail` row) and any
     `driver_build` formula you changed; the gate then checks just those driver rows (base, years, basis, source,
     derivation, guidance_check; driver_models/GATE.md).
   - `what_changed`: a short paragraph a reader can follow (the print vs your old numbers and consensus, the guide vs
     its record, what you moved and why).
   - `flags`: keep the script's entries and add each of these that holds, with its evidence, else leave it as is: research
     target (12m) moves more than ~10% from 413.09 (driver model); guidance withdrawn or far outside its normal range; the stock moved
     more than 2x its implied earnings move; a thesis trigger happened; structural news (deal, CEO change, litigation
     shift, restatement). A flag is work for this update, not a hand-off: say for each how the set now reflects it (which
     drivers and years it moved, with evidence). If it changes what drives the business (a deal adds or removes a
     segment, a new end market, a regime change in pricing), propose the new or replaced drivers as a judgment call for
     Kilian's driver-set card (`judgment_calls_for_kilian`, with the value effect) and model the base case on the current
     drivers meanwhile; the thread finishes the update on the set he approves.
3. Check: `python3 /mnt/project-files/valuation/model_engine.py check /mnt/project-files/valuation/runs/2026-11-18/APP/supervisor.json 2026-11-18` until it prints OK, and fix
   anything it prints under GUIDANCE:. Do not run `model_engine.py run` or combine.py (they read the priors; the thread
   runs them after the citation gate).

Finish with a reply of at most 12 lines: old vs new engine value, what moved it, flags and how each was handled, judgment calls,
and the line `judgment_check.py statement` prints (what was sized and the largest effect).

# Project rules (from project memory; Kilian's standing rules)

You are bound by these as much as by your brief. A forecast that breaks one is wrong even when every figure in it is cited.
Gate agents: a year or driver that breaks rule 4 (pure extrapolation) is `trend_only`; one that breaks rule 5 (set to the
guide or the guide x a usual beat, or a driver back-solved to reach any target) is `back_solved`. Both are failures.
forecast_lint.py also checks these by script and refuses the gate and finish; it cannot catch every wording, so you must.
Judgment calls are sized against the evidence-based alternatives, never the guide (rule 2; judgment_check.py refuses the gate
and finish): a cited source that supports a build of a driver not in `judgment_alternatives` is `missing_alternative`.


## Always-on rules
0. NO DEFENSE NAMES (project topic, Kilian 11-06). Never propose/research/buy defense names; overrides the defense suggestion in distinct-bets-1106. Topic widened 11-09: watchlist focused on but not limited to industrials, critical materials, tech (incl. biotech). Financials (e.g. FICO; credit scores/bureaus/ratings/payments) out of scope (Kilian 11-09). KRKNF one-off exception 11-10 ran: NOT a buy (blend +3.8% < 4% bar), moved to removed_names for good; never revisit.
0b. NEVER SUGGEST CUTTING OUT AGENT FORECASTS (Kilian 11-09): e.g. no ~0x research weight / pure-market options; it defeats the point of the LLM-forecasting exercise.
0c. BASE CASE MODERATELY CONSERVATIVE (Kilian 11-10): absent strong evidence, lean conservative on driver picks. Simple historical averages are a methodology gap: substantiate driver paths with real evidence (peers, filings, industry data), not just averages.
1. NO BUYS WITHOUT A DRIVER MODEL + MEMO (coded: [[buy-gates-1104]]).
2. DRIVER SETS + JUDGMENT CALLS go to Kilian as decision cards before building/booking, EACH WITH FULL CONTEXT + LINKED SOURCES + REASONING PER OPTION in a message (Kilian 11-10, [[cards-full-context-sources]]). JUDGMENT CALLS SIZED VS EVIDENCE (Kilian 11-09): every judgment driver/input sized by the engine against its evidence-based alternatives (hedge book, forwards, filings, peers, web forecasts), never vs the guide; card any >5%; say "none of the evidence-based alternatives moves the target >5%". Code: judgment_check.py refuses gate/finish ([[judgment-calls-vs-evidence-alternatives]]); src-link bug (upload -> neighbor URL) fixed 11-16. VALUATION CARDS NEED FULL CONTEXT (Kilian 11-10): every option gives full context plus the sources (linked) and reasoning behind it. CARDS ONLY AFTER CLEAN GATE (11-15, [[cards-after-clean-gate]]); card_check.py refuses cards while the round's gate is open/failed, override allow-ungated --why (settings PR #22, LIVE since 11-16). HOOKED 11-13: card_check.py refuses request_decision without a prior message laid out per option (settings PR #21, merged 11-13). SOURCE FLAGGED PATHS, DON'T CARD THEM (Kilian 11-16 "so source them that's the point"): when the source check flags an unsupported path under 5%, research and build it from real evidence, then re-check; don't hand it to Kilian as a card.
3. REAL ECONOMIC DRIVERS, not just disclosed segments, mapped into segment revenue/margins ([[drivers-economic-not-segments]]). Drivers forecast from past filings AND web search; both set the feasible range (Kilian 11-09). History window per company by judgment (Kilian 11-09). GROUND-UP FORECASTS (Kilian 11-13): peer-growth proxies (e.g. avg of Lam/KLA growth for AMAT) are not how he wants to forecast; build from customers/end markets.
4. NO PURE EXTRAPOLATION, NO CARRIED-FORWARD PERIODS (gate trend_only/unsupported paths ALWAYS carded, any size, Kilian 11-12 [[gate-flags-always-carded]]; but per 11-16, source them first): every forecast path needs a real-world case ([[forecast-paths-need-real-world-case]], [[no-carried-driver-paths]]). PROJECT ECONOMIC REALITY, NOT PAST DATA (Kilian 11-17, AMZN Q4 FY2026 capex = Q3 x the lowest past Q4/Q3 ratio: "you must project economic reality, not just blindly project forward past data ... if you need code to force you to stop doing this write it"): never set a period from a past period (last quarter x a past seasonal/sequential ratio, a level or rate held at / rolled from a past quarter or year, a past step or growth reused); build it from orders/backlog, capacity, contracts, customers' plans, prices, outside forecasts. [forecast_lint.py carry-forward (wording, incl. driver_build constants) and carry-num (a forecast quarter repeating the set's own past q/q or y/y, or the last actual held flat) refuse gate/finish; buys blocked on rounds from forecast_lint.BUY_BLOCK_FROM; override only with a sourced economic case in --why, logged] NUMBERS TRACED, NOT JUST WORDS (Kilian 11-18 "yes" to the AMZN fixes, after Q4 FY2026 AWS revenue $49,663M = the 10-29 "Q3 x 1.08" view passed gate rounds 1-2 while aws_ppe moved and aws_turn was re-solved to hold it): an unchanged number with a new reason is a carry until the new reason is shown to produce it. [carry_trace.py inside forecast_lint: the quarter lines the engine builds (segment revenue/EBIT, totals, D&A, capex) are traced as well as drivers and constants; carry-step = first forecast quarter = last actual x a round factor; carry-held = a built line held exactly at its base-round / earlier-gate-round value while its inputs moved; carry-base = a value unchanged from those rounds whose quoting text gives a different reason. References: update.json base round + gate/values_rN.json saved at each gate round. Gate/finish/gate-merge now; buys on rounds from BUY_BLOCK_FROM_1118 (2026-11-19); scan 11-18: reports/carry_trace_scan_1118.md; test_carry_trace.py]
5. NO BACK-SOLVING drivers to a target; build bottom-up, guide = cross-check ([[no-solving-drivers-to-target]], [[guidance-check]] 11-09). GUIDE AS A LAST RESORT, FLAGGED (Kilian 11-17: "you are allowed to use guidance or guidance * usual beat if you don't have anything better but it must be flagged to me with a satisfactory explanation"): a period may sit on the guide or guide x usual beat only with a guide_use declaration (kind, why_nothing_better >=150 chars, tried builds with why_not, guide source) on the guidance_check row or driver; it is then shown to Kilian beside the cards (judgment_check cards/statement), in finish flags and the update reply, and in the memo (forecast_lint.py guide-uses); undeclared or incomplete = refused. Solving another driver to hit the guide stays banned. HARD STOP in code 11-09: forecast_lint.py refuses gate/finish/buys; override only with logged --why and only for researched numbers ([[rules-in-code-1105]]). Past-beat unit bug fixed 11-10; rerun of 27 names added flags on AMAT (x2) and APP.
6. NEVER "NOTHING CHANGED" without tracing sector/peer/customer/supplier news to drivers ([[no-change-needs-analysis]]; routines/readthrough_check.py).
7. PRIMARY SOURCES PREFERRED; relay sites allowed when the original isn't reachable (Kilian 11-05) ([[primary-sources-not-relays]]).
8. BEYOND-HORIZON EVENTS: weigh them; the 12m price prices them in.
9. POST-PRINT REPORT: actuals vs our predictions and what was wrong ([[post-print-report-rule]]). Quarter shapes from >=3 years or hedge book/guide, never one year ([[seasonal-shapes-multiyear]]).
10. PEERS: 10-12 genuinely comparable; fewer is fine, flag it; never pad ([[peer-comps-rule]]) NO GENUINE PEERS -> no stand-in peer set; anchor the multiple on the true private peer's mark (e.g. OpenAI for ANT); NO DCF (Kilian 11-16 'why is there a dcf'). P/E wrong for early-stage loss-making growers; no 2030-projection methods (Kilian 11-16).
11. SHORT THREADS: new work -> new thread via the coordinator ([[rules-basics]]).
12. WORDING ([[wording-rules]]): "research target (12m)" never fair value/FV; "upside/downside" never bull/bear (pages filter old prose since 11-09; pitch memos not yet reworded, so rule stays); times in ET (UTC-5 since Nov 1); American spelling; NEVER MENTION FEES.
13. NO RE-MARKS for archived names without a driver model (Kilian 11-06).
14. POSITION CAP 8 NAMES (Kilian 11-08): no forced closes; NO NEW positions while count >= 8; swaps OK. 50% AI cap stays. 15% held back while book > 8 names, 0 at exactly 8 (Kilian 11-09 confirmed). Weighted effective bets shown on Price Targets as watch number, NOT a rule (2y 4.1, SPY<=-3% 2.1, QQQ<=-3% 2.2, QQQ<=-4% 1.75). Code valuation/eff_bets.py. New-name buys due the same day share the free slots: swap-test winner first, then the sizing's new names by dollars; the rest wait (report_template.html nextShareTable + rules_check.py, 11-17).
15. ONE COMMENT WATCHER (Kilian 11-09): only Daily routines (new thread cmsg_01HdhANNPxz1f5xqDwR22cfL1HQxQFyz83EuxG7YMxaMa3 since 11-11; hook OWNER updated in settings PR #19; [[routines-handoff-1111]]) watches the shared pages. Any other publishing thread unwatches right away and drops watches when done. Settings change merged; 82 old watches cleared 11-09 ([[threads-and-artifacts]]). EVENING COLOR AS CLAUDE DOC (Kilian 11-13) so he can comment to Claude directly. NO MORNING COLOR: stopped (Kilian 11-13); don't reference or revive it.
16. MODEL UPDATE = SHEET REBUILD (11-09): name_update.py finish builds/verifies/uploads the model Sheet; pitch_assets_check flags Sheets older than research_as_of. Memo block on page = Memo + Model sheet buttons only. SHEET = ENGINE EXACTLY (Kilian 11-09): zero discrepancies between model and Sheet, incl. upside/downside tabs (live formulas, done 11-09 for all 21; BE rebuilt 11-16); it is how Kilian checks the work.
17. SIZING: held names split at max-Sharpe mix; total invested in held names and new-name ranking still set by gamma=4 (quarter Kelly research, half Kelly options; ~0.4 Kelly effective), capped at 75%. Kilian (11-09) thought quarter Kelly was scrapped; thread offered a separate thread to replace it, no decision yet. Doc: How it works > Sizing and trading; math ref sec 04/06/07/08.
18. SHARED VALUATION FILES (11-13): combine.py was clobbered by a thread restoring an old backup. Only one thread edits combine.py/conviction.py at a time; never restore from a stale backup without diffing against the current file.
19. OWNER DECISIONS OVERRIDE THE CITATION GATE (Kilian 11-16 12:34Z: "generally if i manually decide something on a card and or state it myself the citation gate can be overridden"). Only his own words count (a card he tapped or a message he wrote, never a Claude's summary). [gate_accept.py accept U SYM --msg cmsg_... --quote "..." closes those gate failures as accepted_by_kilian, logged; changes no figure]
20. WORDING IN CODE (11-16): settings hook .claude/hooks/wording_check.py refuses replies, cards, widgets, checklists and Claude Doc edits that say fair value/FV, bull/bear, UTC/Z times, "lint", trading fees, ~0x research weight / dropping agent forecasts, or British spellings. Override only to quote verbatim: wording_check.py allow-next --why (logged).
21. UNIVERSE IN CODE (11-16): universe.py lists defense names, financials (GICS + credit/payments by hand) and removed_names; name_update.py start refuses them without --why (logged); rules_check.py blocks any due buy of them.
22. AUTO-UPDATE DRIVER MODELS ON PRINTS AND NEWS (Kilian 11-17: "models should be autoupdated with relevant decisions flagged to me, if not daily then at least whenever there is relevant news"). Every driver-model name, held or not, gets a model update after its print and whenever sourced news moves its driver rows enough; the update runs in its own fresh thread (never Daily routines/Price Targets) and only its judgment calls go to Kilian as cards (rules 2/2b, after a clean gate). Sector, peer, customer, supplier and financing news is traced to rows by one nightly sector agent, company news by the per-name news agents (rules 6, 7); deltas are sized from the item's own numbers and are a screen, never model inputs (rules 3-5). [routines/earnings_rerun_check.py watches held + driver_names.py names, 8-K 2.02 backstop; routines/driver_news.py check sizes moves with driver_sensitivity.json elasticities and requests an update at a running |move| >= TRIGGER_PCT (5%, Kilian 11-17 "keep 5%") since the research round or on verified material news; NIGHTLY 2c/4e/4f]
23. FORECAST SOURCES MUST BE CURRENT (Kilian 11-17, DY: "constructconnect is clearly outdated get something else, do we need to add a timeliness screen to the citation gate so you stop doing that too"; ConstructConnect's Spring 2026 forecast was used in November after Census actuals had overtaken it). Every outside forecast a set uses (rows, driver_build notes, cards, alternatives, gate corrections) carries its PUBLICATION date (`published`, from the page, never the day it was opened) and `kind`. It is stale when it is older than the window for its kind (consensus 21 days, sell-side 90, industry 120, agency 180, long-range study 365) or when actuals of its series came out after it. A stale or undated forecast is refused until the set cites the newer forecast of the same series, or shows the search that none exists (date, 2+ queries, publishers checked) and, when actuals have overtaken it, reconciles the path with those actuals in numbers; the value it supported is re-argued (card any >5% move). Company guidance is not screened here (guidance_check). [timeliness.py: run_digest.py gate marks forecast URLs for the checkers to date and gate-merge fails stale/undated ones; name_update.py finish refuses (--why logged); driver-set gates run `timeliness.py check`; `timeliness.py scan` lists live sets]
24. GATE ROUNDS CAPPED AT 3 (Kilian 11-18, ABT ran 13 rounds: "running 13 gate rounds is too many"; "these aren't reasons for doing a new round"; card "Yes, rule and code" 16:00Z). A round gets at most 3 citation-gate rounds. Every fix round sweeps every figure in the text that its changes move. A second round is only for the independent re-check of the first fix (a fix agent may not certify itself), or Kilian accepts the fixes himself (gate_accept). After round 2, anything still unsourced or trend_only goes to Kilian as a card at once (rule 4, never asked in words); re-gates check only rows that changed. After round 3, nothing re-gates: what is left goes to Kilian as cards. An extra-round reason must say why a re-check beats carding or his acceptance, never just list what changed. EVERY EXTRA ROUND NAMES ITS TRIGGER (Kilian 11-18: "if you're not providing reasons for why you need extra rounds the gate is not working as intended"): --why "trigger: <the change or finding that triggered it, naming the changed rows>; reason: <why a re-check beats carding / gate_accept>"; the trigger must name a part of the set that changed since the last round, nothing changed = refused; update.json gate_rounds logs trigger, reason and the changed parts, and every refusal and gate_rounds.py status print that history. [CODE (live 2026-11-18, gate_rounds.py): name_update.py gate refuses round 4 with no override, and a round 2-3 --why must weigh a re-check against carding / gate_accept; run_digest.py gate-update re-checks only rows changed since the last merged round (gate/rows_rN.json + merged_rN.json, unchanged results carried in gate/carried.json); gate_fix.md requires the full text sweep (gate_rounds.py sweep U SYM); after round 2 gate-merge writes gate/must_card.json (unsupported / trend_only / back_solved) and card_check.py lets those cards out before the gate is clean; test_gate_rounds.py]

25. TRANSCRIPT SPEAKER NAMED (Kilian 11-18, NVDA: "that coreweave mistake cannot happen". An analyst's ">3 GW by end-2027" on CoreWeave's Q2 call was booked as a CoreWeave target, set the ACIE FY29 step, and reached a card he picked; card "Rule and code" 21:06Z). Every figure or quote taken from an earnings-call transcript, conference or interview names its speaker and role (CEO, CFO, IR, analyst with firm). Only company speakers make company statements: an analyst's question, estimate or framing is never a company target, guide or plan, even if management doesn't dispute it. It counts as company evidence only when the executive restates it in their own words, and that answer is quoted. Gate checkers confirm the speaker when they open the transcript. Before EVERY valuation card, run `python3 .claude/hooks/card_check.py gate-status U SYM` by hand (settings hooks don't load in thread sessions) and post only on a clean result or a must_card row. [CODE LIVE 11-18: speaker.py (sources[].speakers {says, speaker, role, firm, restated}; check/scan; test_speaker.py). run_digest gate marks transcript URLs, shard checkers record speaker/speaker_role, gate-merge fails speaker_missing / analyst_as_company / speaker_mismatch; name_update finish refuses (override only --why quoting the executive, logged); GATE.md/GATE_Q.md run `speaker.py check`. Cards: `judgment_check.py cards` / `card-gate` run card_check's gate + form checks and exit 1 unless CARD GATE OK; finish prints card_gate]

26. SMALL FLAGGED PATHS ARE NOTED, NOT CARDED (Kilian 11-18 22:21Z card "Skip under 0.5%, note it", after the NVDA Edge Q4 card where every option moved the target 0.00%: "why is this a card if nothing moves the target either the model is wrong or it legitimately doesn't matter"). First check that the path feeds forward: a forecast quarter or year must be the jumping-off point for the path after it (horizon rule; Kilian 22:17Z "this should be informing the path ahead of it"), and a ~0% effect means check the model before anything else. If every evidence-based option on a gate-flagged (unsupported / trend_only) path still moves the research target (12m) by less than 0.5% after that check, book it with a one-line note in the reply (what was searched, the option range in %) instead of a card. The flagged row closes on this standing card (gate_accept --msg cmsg_01HdhANNPxz1f5xqDwR22cfL6x7Uwm1s8RxKyE9kDsHU8Z, quoting the option range). Rule 4 still applies: source the path first. Only alternatives for the flagged period count: one with an entry for that quarter (its full sized effect, chain included) or one spanning it (its effect on that quarter alone); alternatives on other periods of the same driver are not compared (11-19, NVDA Q4 FY27). [CODE: small_flag.py (suggest / check / notes / accept: feeds-forward check, 0.5% line, same-period test row_part, closes the row on the standing card and withdraws the draft card); judgment_check check refuses small-flag-card; gate_accept takes the standing card only for noted rows; must-card brief + gate-merge print the exception]
27. IMPLAUSIBLE OPTIONS SCREENED OFF CARDS (Kilian 11-18 22:11Z, NVDA supply floor at the FY23-26 history ratio put FY28 revenue at ~$1.6T, EPS $39.0 vs consensus $15.63: "why is this even suggested if it's not remotely plausible"; line 2.0x picked on his card 22:19Z). An alternative whose revenue or EPS, in any forecast year, sits more than 2.0x outside the band of EVERY independent anchor (company guide, latest consensus, the set's booked build, and any buyer build the item names) goes under rejected_alternatives with a written reason and is never carded; gate checkers don't list such builds as missing_alternative. Rule 2 holds: an evidence-based alternative is never cut only because it is large; a rejection inside 2.0x, or for a year with no guide, consensus or named anchor, is refused. Survey of 1,736 past alternatives (notes/plausibility_screen_1118/survey.md): only the two NVDA ratio options are above 2.0x; SPCX's signed-book floor (1.82x) and every other one stay carded. [CODE LIVE 11-18: judgment_check.py PLAUSIBLE_X = 2.0; `size` writes plausibility per alternative (rejected ones too); `check` refuses implausible-listed / rejected-no-reason / rejected-unscreened / rejected-plausible (gate + finish); `screen D SYM ['<patch>'] [--item X]` for one candidate build; gate_text.md / gate_fix.md run it; test_judgment_check.py]

## no-solving-drivers-to-target
Kilian 2026-10-30 18:38Z (AVGO driver rebuild, thread cmsg_01HdhANNPxz1f5xqDwR22cfL9iA45LitrShfpno4QsQo64): "do you mean you are solving for the new drivers so they don't change the target? don't do that".

**Why:** I had derived the XPU margin path from the old blended AI margin path, so the rebuild was value-neutral by construction and hid what the new drivers say.

**How to apply:** when splitting or adding drivers, set forecast paths from their own evidence (filings, calls, fitted actuals, cited analyst data, flagged estimates). Back-solving is fine only for actual quarters to reconcile to filed totals. Report the target move honestly and card Kilian if over 5%. See [[name-open-items]], [[driver-led-models]].

## forecast-paths-need-real-world-case
Kilian 2026-11-05 7:42pm ET (APP post-print thread cmsg_01HdhANNPxz1f5xqDwR22cfLAGefBwPEKL5CkD3jscC4Wn), after I carded "extend the 8-quarter y/y slowdown" vs "old slowdown shape" and gave statistical pros/cons: "I meant the real-world justification for the new shape, you should never just be extrapolating off of past trends without further analysis".

**Why:** a fitted trend line is not evidence of what the business will do; the path must rest on what drives revenue (end-market size and growth, share, product launches, advertiser/customer adds, pricing, competition).
**How to apply:** the "extend the observed trend" fallback in agents/name_update.md ("no carried paths") is not enough on its own. Before proposing any forward path, build the real-world case: decompose growth into its economic drivers, size each against outside data (market reports, company disclosures, peers, channel checks), and show the path those imply. Present each card option with its real-world case, not just fit statistics. Related [[no-carried-driver-paths]], [[drivers-economic-not-segments]].

## no-carried-driver-paths
Kilian 2026-11-04 01:34Z (8:34pm ET 11-03), BKNG Q3 update thread cmsg_01HdhANNPxz1f5xqDwR22cfLGkLgXfLF6CMokRc4HJgwkL: on learning the take-rate FY2028-29 "+5bp/yr (old yearly step)" had no filed evidence: "how is this happening did i not say this can't happen anymore".

**Why:** extends [[no-solving-drivers-to-target]] and [[every-assumption-sourced]]: "live path", "old step", "ly + shift to live" are not evidence. The gate passed it because the cited facts were real, not because anything supported the path.
**How to apply:** every update/build: each forecast year of each driver must cite evidence for its direction and level (trend, guide, mix, management statement); where none exists, build the real-world case or flag a judgment call with each option's real-world case and value effect (SUPERSEDED 11-05/11-09: never extend a trend on its own, see [[forecast-paths-need-real-world-case]], [[guidance-check]]). Root cause: agents/name_update.md line 37 "Leave a driver alone when nothing new bears on it, and keep its old citation" lets carried paths through; brief/gate fix proposed 11-04.

Delta refresh aligned 11-04 (Kilian "yes", thread cmsg_01HdhANNPxz1f5xqDwR22cfLVyKtQQrA7EBcrD1oLb2dh7): adhoc/delta_refresh.md step 4b now reviews every year/quarter of every driver (no "change only what the news touches"), gate fails unsupported years, added/replaced driver needs his card, P = latest gate-clean round (full or update), earnings go to model update. Docs commit 2f7a9d9, math page v82, How It Works doc row updated. name_update.md Update mode reworded to match (git 4a6deff).

DELTA REFRESH RETIRED (Kilian 2026-11-04 11:02am ET "can we just call it a model update"): material news and 2-sigma moves on held names start a model update (name_update.py start SYM D --why "news: ..."/"2-sigma move: ..."); structural news or no gate-clean round -> full run with his approval. HOURLY tier 2 + NIGHTLY step 4 edited, adhoc/delta_refresh.md is a stub, git 1e09a01, math v83, How It Works doc row removed.

## guidance-check
Kilian 2026-10-21 18:38Z: "make the agents stop taking management at face value on guidance".

Rule (live from the next full run or model update): every model_inputs set and the supervisor's reconciled set carry `guidance_check`, one entry per guided metric feeding the model and per published long-term target: current guide (cited), the company's record on its own guidance (last 4-8 periods, FIRST guide for each period vs the reported actual, from 8-K ex 99.1, 10-K/10-Q and call transcripts), consensus, what the drivers imply, and the agent's own value with position above | inside | below the range and why. Record-adjusted guide = midpoint x (1 + median actual/mid - 1) is a cross-check, not a rule. Basis "guidance" only quotes the guide; a forecast set from it is "estimate". Judgment calls are NOT sized by their distance from the guide: see [[judgment-calls-vs-evidence-alternatives]] (Kilian 11-09).

Where: agents/model_inputs.md (schema), forecaster.md step 3, supervisor.md step 1, model_supervisor.md, revise.md step 4, playbooks checklist item 8, citation_gate.md scope. Code: run_digest.py (digest shows each check or MISSING; gate lists guides, past guide/actual pairs, consensus, arithmetic), model_engine.py guidance_note (check prints GUIDANCE:, run writes guidance_notes). Backups *.bak-guidance. Values unchanged (ABT 107.24 on a copy). METHOD.md section "Guidance is one input"; master doc and math page section 11 updated.

Post-earnings model updates: the new guide enters through guidance_check, not copied into the set (tell rerun threads). Example of the old habit: ABT 10-20 agent_5 "FY2026 adjusted EPS anchor = $5.50-5.55 guide (basis guidance)".

Untested: no backtest of record-adjusted guidance yet (I/B/E/S guidance via WRDS could test it).

Model-first prep (Kilian 18:38Z "dont have to build this fully now but do any easy prep work"; he will look again when the 1-month scores land, check scheduled 2026-10-30 13:00Z in thread "Model-first research rounds"): model_engine.py run writes model_engine.json `model_ladder` (weight 0, supervisor set's scenario mix at the research strikes) for later CRPS scoring vs the agents' ladders. UPDATE 10-30: model_ladder is the research distribution (since 10-28) and the agents' 12M ladder is dropped (Kilian card 10-30); model_engine.py takes strikes from priors/DATE/SYM.json when no agent ladder exists. See [[post-print-report-rule]], [[standard-model-and-token-cuts]].
- Kilian 2026-11-04 00:51Z on "apply the size of a past miss instead of the range low end" (after MOD Q2 DC margin 15.4% vs CFO 19-20%): "no ...

## drivers-economic-not-segments
Kilian 2026-11-04 8:54am ET (AMBQ thread cmsg_01HdhANNPxz1f5xqDwR22cfLBtQqP4UduztDhLjzkDqyuj), after AMBQ's set used revenue by customer HQ (US/China/RoW) as drivers: "this is fine for ambiq but generally be more creative about drivers than just taking the disclosed revenue segments, you should take the drivers and then map them to how they feed revenue by segment/margins/etc. unless the segments themselves have informative value. an example ... expected military spending by the US and European NATO members as part of defense rearmament and mapping that to KEYS' ADG revenues."

**Why:** a disclosed segment line is an output, not a cause; forecasting it directly hides what moves it and can't be checked against outside evidence.
**How to apply:** in every driver set (QBRIEF/BRIEF builds, full runs, updates), pick external/economic drivers first (end-market spend, unit markets, budgets, capex series, customer volumes) with cited forecasts, then a capture/share or sensitivity term mapping each into segment revenue and margin. Use a disclosed segment as a driver only when the segment itself is informative (e.g. KEYS optics market x wl_capture is the good pattern; AMBQ by-HQ split was accepted as-is). See [[driver-led-models]], [[no-carried-driver-paths]].

LIVE in briefs 11-04 (git ad80e31, fd1873a): BRIEF/QBRIEF "What a driver is", model_inputs "Economic drivers first" + "Approval before build", name_update, how_it_works, math.html.
APPROVAL (Kilian 2026-11-04 8:57am ET): "always have me approve driver sets before building going forward". Every new/rebuilt driver set, and any added/replaced driver in an update, goes to Kilian as a decision card (modeler writes driver_models/SYM/proposal.md and stops) before the model is built.

## seasonal-shapes-multiyear
Kilian 2026-11-09 11:58am ET (thread cmsg_01HdhANNPxz1f5xqDwR22cfLUFPzZYMfiBHzvrShwpQbLi): "q3 retail was hugely off are you sure nothing was missed" and "have you fixed any other mistakes you made for the future".

Cause: VST quarterly set split FY retail EBITDA by FY2025's quarter shape only. Q3 2025 retail was 37 (2.3% of FY 1,622), the lowest since 2022. Q3 Retail Adj. EBITDA history (8-K Ex.99.1 releases): 2022 -2, 2023 173, 2024 102, 2025 37, 2026 98. FY: 2022 923, 2023 1,105, 2024 1,463, 2025 1,622. Q3 is the summer supply-cost squeeze quarter (CFO), so it is a small residual with a wide range. Gen spread had the same flaw (old FY guide spread evenly, not the hedge book).

**Why:** a one-year shape turns normal noise into a "miss" and hides whether the annual view was wrong.
**How to apply:** coded 11-09 in agents/name_update.md (Quarterly sets bullet) and driver_models/QBRIEF.md (backups *.bak-season1109): mean share over >=3 filed years, years named; hedge book / forward curve / guide wins; small residual quarters carry the past range. VST forward quarters (FY2027-29) still on the FY2025 shape: re-shape in the Q3 10-Q pass (no target effect: years fixed). Related [[post-print-report-rule]], [[vst-moratorium-update-1104]].

## every-assumption-sourced
Kilian (2026-09-28) saw assumptions in the Excel models with no source: "That shouldn't happen."

**Why:** forecasters only listed sources per name, not per input, and the supervisor's aggregation allowed empty source lists.

**How to apply:** agents/forecaster.md now requires `inputs_detail` with basis + source ids for every method input (estimates cite the facts they are built from); agents/model_assumptions.md forbids empty sources (map to the agent's list, else find and add one as `added_sources`, else flag "unsourced:"). The 2026-09-25 round was backfilled (0 unsourced). model_xlsx.py shows basis per agent and red "no source found" if any slip through. See [[valuation-excel-models]].

## primary-sources-not-relays
Kilian 2026-11-04 2:26pm ET (MOD moratorium driver, thread cmsg_01HdhANNPxz1f5xqDwR22cfL9CmwQGCU7dzWf2ufLC3EBG): "don't cite stuff like unite.ai citing cnbc citing wells fargo, find the cnbc directly at least, even better wells fargo".

**Why:** each relay hop can distort the figure and hides its basis (GW vs counts, date, scope).
**How to apply:** for every cited figure, go to the originator (company filing, regulator, data tracker, broker note). If it is not reachable, use the direct reporter, never an aggregator of a report. If the original is blocked or paywalled (CNBC returns 403; Wells Fargo notes aren't public), say so and switch to a primary dataset. Example: Cleanview's state tracker (cleanview.co/data-centers/us) gives counts; its GW tables are paid. Never work around paywalls or bot blocks. Related: [[every-assumption-sourced]], [[event-risk-check-by-exposure]].

UPDATE Kilian 2026-11-05 (rules thread): "you can use relay sites but primary sources are preferred". Try the original first; a relay is acceptable, say it's a relay.

## peer-comps-rule
Kilian (2026-10-03, thread "Meta and Tesla price targets rerun"): forecasters should use at least 10-12 high-quality comparable companies (fewer fine if not that many exist) for any multiple, or rigorously justify why the name will keep trading at a premium/discount to peers. "Highly important", because analyst predictions of within-sector outperformance were found unreliable (see [[weighted-analyst-consensus]]).

**Why:** before this, agents picked a "justified multiple" from own history, consensus or a few peers, with no required peer set; supervisors didn't force a peer check.

**How to apply:** agents/forecaster.md step 3 now requires `comps` + `comps_summary`; agents/supervisor.md step 2 requires spot-checking >=3 peer multiples per agent and `comps_review`; METHOD.md "Peer comparables". Backups of the old briefs in that session's scratchpad (agents_bak_1003). First used on LITE/STM/MTRN revision round (runs/2026-10-02). See [[valuation-agents]].

UPDATE Kilian 2026-10-26 04:59Z (T thread): "10-12 good peers if you could find them, but less than that was fine if there weren't enough, just flag it". Quality before count: never pad (distressed, holdco, off-model); fewer -> comps_summary/comps_review.peer_count_flag; foreign peers fine on same basis (IFRS 16 after-lease EBITDA; parent consolidating a peer counted once); segment-only comps value that segment only. Written into METHOD.md Peer comparables, REFRESH 1p, agents/forecaster.md, agents/supervisor.md (backups *.bak-peers1026), master doc (Supervisor bullet + change log row). Coordinator asked to check held names' peer sets.
Kilian 06:07Z: "apply all peer sets now; googl should have a p/e and sotp leg like amzn; if there is a structural country/regulatory distortion exclude in all cases" -> China/HK, Korea, India names excluded from every peer set (TSM, MELI, SE, Japan/Europe kept, reason stated). Package valuation/peer_refresh_2026-10-26/README.md; coordinator asked for one name-update thread per held name.

EPS BASIS GOTCHA (BKNG peer refresh 2026-10-26): before restating a consensus, find its basis by comparing Zacks' reported actual (api.nasdaq.com/api/company/SYM/earnings-surprise) with the company's release. Zacks EXPE = adjusted with SBC EXPENSED (Q4-25 $3.10 = $3.78 adj less ~$0.66 after-tax SBC), so no SBC restatement is needed (a double deduction gave 17.2x on Kilian's card; corrected to 14.5x). Zacks BKNG = company adjusted; ABNB/UBER = GAAP (UBER includes marks). MarketScreener EPS = reported IFRS (Amadeus 2025 3.01 vs adjusted 3.20). The gate fails an unevidenced basis as ...

## judgment-calls-vs-evidence-alternatives
Kilian 2026-11-09 (VST thread, "why was this not originally flagged as a >5% decision" -> "yes make that rule change").

Old rule: card a judgment call only if its departure from the guide midpoint moved the research target (12m) >5%, sized against options the modeler listed. Missed VST: FY2027 = midpoint x 1.019 (2.9% off the guide), but the hedge-book build moves the target about -7%; 2028 hedge prices alone span 131-158 a share.

Rule: for EVERY forecast driver whose level rests on judgment (basis not "reported") and every inputs_detail row with basis "judgment", list the evidence-based ways to build it (filings/record, hedge books, forward curves, contracts, capacity/ramp dates, peer data, outside forecasts from web search), each with a source. Size each with the engine. Card any alternative that moves the target >5%. Never size against the guide midpoint, never only against the modeler's own shortlist. Reports say "none of the evidence-based alternatives moves the target >5%" with what was sized, never a looser claim ("no departure from the guide moves >5%").

**Why:** a guide-anchored level hid a ~7% call; the guide distance is not the uncertainty.

**How to apply:**
- supervisor.json `judgment_alternatives` [{item, booked, alternatives:[{build, source, patch}], why_none}]; `python3 valuation/judgment_check.py size D SYM` writes engine-sized fv_effect_pct (stale if the set changes after); `check` refuses unlisted items, unsourced/unsized/stale alternatives, uncarded >5%, cards without `item` or with a non-engine fv_effect_pct, loose guide-distance claims; `statement` prints the reply sentence.
- name_update.py gate + finish refuse on any problem; override only `--why-judgment` (logged). finish prints judgment_statement.
- Gate text agent checks each alternative's source and records `missing_alternative` when cited evidence supports an unlisted build. gate_fix adds + sizes it.
- Briefs: name_update.md, model_supervisor.md, model_inputs.md, gate_text.md, gate_fix.md (backups *.bak-judgalt1109).
See [[guidance-check]], [[no-solving-drivers-to-target]], [[rules-in-code-1105]], [[vst-hedgebook-rebuild-1109]].
- Kilian 11-18 22:11Z (NVDA supply floor at the history ratio, ~$1.6T FY28 = 2x guide): "why is this even suggested if it's not remotely plausible". An alternative far outside every independent anchor (guide, consensus, buyer build) is recorded under judgment_alternatives[].rejected_alternatives with a reason, never carded. Built 11-18 at 2.0x (Kilian card): [[plausibility-screen-1118]].

## valuation-cards-full-context
Kilian 2026-11-10 00:03Z: "when you give me cards relevant to valuations i need you to give full context as well as the soures + reasoning supporting each. this helps me make informed decisions and see where your ideas actually come from."

**Why:** decision cards hold only one short line per option, so he could not see where an option came from or judge it.

**How to apply:**
- Any card touching a valuation (judgment calls, driver sets, leg weights, rebuild choices): beside the card, post a message with the context (what the input is, what is booked and on what evidence, why it is a call) and, for EACH option, its reasoning and clickable source links. Never a bare card.
- supervisor.json judgment_calls_for_kilian entries: {item, question, context, options:[{label, reasoning, sources, research_target, fv_effect_pct}], recommendation, why, fv_effect_pct}. sources = URLs or src ids that resolve to URLs in `sources`.
- valuation/judgment_check.py check refuses (gate + finish): context under 120 chars, fewer than 2 options, bare string options, an option with no reasoning (under 40 chars) or no link. `judgment_check.py cards D SYM` prints the Markdown to post beside the card; name_update.py finish prints cards_note.
- Gate text agent opens each option's links and checks they show what the reasoning says.
See [[judgment-calls-vs-evidence-alternatives]], [[rules-basics]].

