## Peer comps table (peers.py; cite figures by id in `fact_ids`)

Trailing columns come from SEC filings (secfacts.py) and the last close; NTM columns are price or filings EV over
consensus from a saved snapshot (Zacks EPS via Nasdaq.com and Zacks sales via zacks.com, nasdaq_est.py; older rows: Bigdata.com company tearsheet, analyst_estimates (provider FMP consensus), https://bigdata.com). Basis for NTM figures is "estimate" (consensus), never "reported".
In each comps entry put the ids you used in `fact_ids` (e.g. ["FAST.pe_ntm", "FAST.ev_sales_ntm", "FAST.revenue_growth_fwd"])
and copy the table value (rounding fine) into the matching field (fwd_pe, ev_ebitda_fwd, ev_sales_ntm, growth_next_yr); a figure the
table lacks is null, never 0.0. The gate checks every field against its cited id by script and sends only the
fields without a table id to a page checker. A peer that is not in this table, or a figure this table lacks, you source yourself:
trailing from `python3 secfacts.py peers SYM`, forward as price / consensus EPS with basis "estimate" and the consensus
page cited; never cite an aggregator page for a figure it does not show.

| peer | price | EV $B | EV/EBITDA ttm | EV/EBITDA NTM | P/E ttm | P/E NTM | EV/sales NTM | EPS growth fwd | rev growth fwd | notes |
|---|---|---|---|---|---|---|---|---|---|---|
| META | 597.60 | 1,538.8 | 14.8x | n/a | 20.4x | 17.9x | 5.00x | +16.0% | +22.4% | consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| GOOGL | 282.10 | 3,350.0 | n/a | n/a | 14.8x | 18.3x | 5.99x | +16.5% | +32.2% | forward revenue growth +32.2% looks odd: check before using; consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| U | 47.48 | n/a | n/a | n/a | n/a | 26.2x | n/a | +51.3% | +32.5% | forward revenue growth +32.5% looks odd: check before using; consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| TTD | 14.06 | n/a | n/a | n/a | 20.1x | 22.3x | n/a | +1.1% | -5.8% | forward revenue growth -5.8% looks odd: check before using; EPS growth fwd leans on thin out-year estimates: FY ending 2028-12-31 (2); consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| MGNI | 26.27 | 3.7 | 18.8x | n/a | 20.9x | 29.6x | 4.33x | -3.6% | +11.3% | EPS growth fwd leans on thin out-year estimates: FY ending 2028-12-31 (1); consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| PUBM | 20.14 | n/a | n/a | n/a | n/a | 57.6x | n/a | +54.3% | +8.8% | EPS growth fwd leans on thin out-year estimates: FY ending 2028-12-31 (2); consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| APPS | 6.35 | 1.1 | 7.7x | n/a | n/a | 8.6x | 1.48x | +29.0% | +10.5% | consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| CRTO | 18.10 | n/a | n/a | n/a | 12.3x | 6.1x | n/a | +14.5% | +1.0% | thin coverage: 2 EPS estimates; EPS growth fwd leans on thin out-year estimates: FY ending 2027-12-31 (2), FY ending 2028-12-31 (1); consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| DV | 13.58 | n/a | n/a | n/a | 32.8x | 19.0x | n/a | -13.2% | +8.8% | EPS growth fwd leans on thin out-year estimates: FY ending 2028-12-31 (1); consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| ZETA | 32.43 | 8.5 | 57.0x | n/a | 216.0x | 55.6x | 3.99x | +78.0% | +16.8% | EPS growth fwd leans on thin out-year estimates: FY ending 2028-12-31 (1); consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| PINS | 16.90 | n/a | n/a | n/a | 55.2x | 27.4x | n/a | +105.9% | +12.2% | consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |
| RDDT | 88.76 | n/a | n/a | n/a | 18.1x | 13.5x | n/a | +25.3% | +28.8% | consensus from Zacks fiscal years (EPS via Nasdaq.com; sales via zacks.com; calendar NTM from the price date; no EBITDA consensus, so no EV/EBITDA NTM) |

Ids per peer: `.price .mcap .ev .ev_ebitda_ttm .ev_sales_ttm .pe_ttm .eps_ntm .ebitda_ntm .revenue_ntm .pe_ntm
.ev_ebitda_ntm .ev_sales_ntm .eps_growth_fwd .revenue_growth_fwd` (only those shown with a value exist).
