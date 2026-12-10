## Peer comps table (peers.py; cite figures by id in `fact_ids`)

Trailing columns come from SEC filings (secfacts.py) and the last close; NTM columns are price or filings EV over
consensus from a saved snapshot (Bigdata.com company tearsheet, analyst_estimates (provider FMP consensus), https://bigdata.com; or Alpha Vantage EARNINGS_ESTIMATES where the row notes say so). Basis for NTM figures is "estimate" (consensus), never "reported".
In each comps entry put the ids you used in `fact_ids` (e.g. ["FAST.pe_ntm", "FAST.ev_ebitda_ntm", "FAST.eps_growth_fwd"]);
the gate checks them by script. A peer that is not in this table, or a figure this table lacks, you source yourself:
trailing from `python3 secfacts.py peers SYM`, forward as price / consensus EPS with basis "estimate" and the consensus
page cited; never cite an aggregator page for a figure it does not show.

| peer | price | EV $B | EV/EBITDA ttm | EV/EBITDA NTM | P/E ttm | P/E NTM | EV/sales NTM | EPS growth fwd | rev growth fwd | notes |
|---|---|---|---|---|---|---|---|---|---|---|
| GOOGL | 320.21 | 3,799.2 | n/a | n/a | 16.1x | 18.0x | n/a | -27.1% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| MSFT | 524.51 | 3,858.2 | n/a | n/a | 29.1x | 26.7x | n/a | +18.3% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| AMZN | 248.00 | 2,685.3 | 15.9x | n/a | 19.8x | 26.6x | n/a | +32.8% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| AAPL | 347.73 | 5,096.7 | 30.3x | n/a | 39.4x | 37.1x | n/a | +9.7% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| NFLX | 65.85 | 277.3 | 17.4x | n/a | 18.3x | 17.8x | n/a | +4.7% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| PINS | 22.32 | n/a | n/a | n/a | 50.5x | 35.8x | n/a | +35.8% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| SNAP | 6.34 | 11.6 | n/a | n/a | n/a | 214.3x | n/a | n/a | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| RDDT | 144.25 | n/a | n/a | n/a | 33.5x | 23.7x | n/a | +31.7% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| TTD | 13.00 | n/a | n/a | n/a | 15.0x | 25.7x | n/a | -2.0% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| APP | 260.25 | 88.2 | 16.3x | n/a | 19.9x | 14.6x | n/a | +27.0% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |
| ORCL | 126.16 | n/a | n/a | n/a | 20.2x | 17.2x | n/a | +36.1% | n/a | consensus from Alpha Vantage (fiscal-year blend; no EBITDA consensus, so no EV/EBITDA NTM) |

Ids per peer: `.price .mcap .ev .ev_ebitda_ttm .ev_sales_ttm .pe_ttm .eps_ntm .ebitda_ntm .revenue_ntm .pe_ntm
.ev_ebitda_ntm .ev_sales_ntm .eps_growth_fwd .revenue_growth_fwd` (only those shown with a value exist).
