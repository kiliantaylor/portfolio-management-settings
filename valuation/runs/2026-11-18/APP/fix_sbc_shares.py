"""APP 2026-11-18 fix: tie the share count (driver dil_sh, shares.buyback) to Kilian's 11-24 SBC pick ('New grant cycle',
$131.7M a quarter from Q1 FY2027). Before this fix dil_sh netted a flat 0.4M shares a quarter of award issuance (FY2025: 6.4M
repurchased + withheld vs a 5.0M fall in the diluted average) whatever SBC did.

Method (each input from a filing, numbers read below):
  - Diluted shares from RSUs (treasury-stock method) rise by the expense recognized / grant-date price, so the shares new awards
    add each quarter = share-creating SBC / price. Price = the set's own buyback ref_price ($311.44, September 2026 average
    repurchase price, 10-Q Item 2, src 47), so buyback_reprice.py re-prices the issuance with the buybacks (shares.buyback.retired
    is now net of this price-scaled issuance, as model_engine.py's spec defines it).
  - Share-creating SBC = the picked SBC row less the October 2025 market-cap-milestone PSU amortization: 920,526 PSUs, grant-date
    fair value $410.5M, first milestone $300.0B market cap over 30 trading days (FY2025 10-K Note 11, src 16). Contingently
    issuable shares stay out of diluted shares until the milestone is met. Its quarterly amortization is estimated at the Q4-25
    SBC step it caused, 80.5 - 33.8 = 46.7 (src 14, 13), until the $410.5M is used up (8 full quarters Q4-25..Q3-27, the
    remainder in Q4-27). Cross-check: Q4-26 then adds 0.12M + ESPP, against the filed Q1-Q3 FY2026 award issuance of
    214K / 143K / 116K shares (10-Q equity statement, src 47).
  - ESPP: 91,645 shares purchased in FY2025 (10-K Note 11, src 16; its expense is not material, so it sits outside the SBC row),
    a quarter of that each quarter. Estimate: FY2025 is the only filed year of the continuing business after the Apps sale.
  - Tax withholding is NOT netted: the set's buyback budget (85% of FCF) already includes withholding payments (9M FY2026
    repurchases 2,811.2 + withholding 55.8 = 2,867.0, XBRL PaymentsForRepurchaseOfCommonStock and
    PaymentsRelatedToTaxWithholdingForShareBasedCompensation, src 47), so shares withheld are retired out of that budget; the
    gross count vested is what adds shares.
Gross buyback shares per quarter are backed out of the current dil_sh averages (fall in the end count + the old 0.4M), not read
from shares.buyback.retired: the 12-10 quarter re-spread moved the dil_sh quarters (same yearly totals) but left retired on the
old spread. They are kept in shares.buyback.gross, and retired is rewritten from them, so the two agree again."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, 'supervisor.json')
PSU_FV, PSU_Q = 410.5, 80.524 - 33.767      # 10-K Note 11 (src 16); Q4-25 minus Q3-25 SBC (src 14, 13)
ESPP_Q = 0.091645 / 4                       # M shares a quarter, 10-K Note 11 (src 16)
START = 331.322 + 1.141                     # 9-30 outstanding + dilution gap (src 46), as the set's derivation


def _h(q): import hashlib; return hashlib.md5(json.dumps([round(float(x), 3) for x in q]).encode()).hexdigest()[:10]


def build(S, dry=False):
    mi = S['model']['reconciled_inputs']; D = {d['id']: d for d in mi['drivers']}
    sbc, dil, bb = D['sbc'], D['dil_sh'], mi['shares']['buyback']
    Q = mi['quarters']; na = int(Q['actual']); labels = Q['labels']
    ref = bb['ref_price']
    # shares bought each quarter = fall in the end count implied by the current averages + the issuance that path assumed:
    # this build's own issuance when dil_sh is still the path it wrote (re-run), else the old flat 0.4M (path rebuilt by the old method)
    mine = bb.get('issuance_path_hash') == _h(dil['quarters'])
    prev = bb.get('issuance') if mine else None
    gross, end = [], START
    for k, a in enumerate(dil['quarters'][na:]):
        e = 2 * float(a) - end; gross.append(round(end - e + (prev[k] if prev else 0.4), 3)); end = e
    left, psu = PSU_FV, {}
    for j in range(3, len(labels)):  # PSU amortization from Q4-25 (index 3) on
        a = min(PSU_Q, max(left, 0.0)); psu[j] = a; left -= a
    issue, end, avg, rows = [], START, [], []
    for k, j in enumerate(range(na, len(labels))):
        share_sbc = float(sbc['quarters'][j]) - psu[j]
        i_q = share_sbc / ref + ESPP_Q
        net = gross[k] - i_q
        e = end - net; avg.append(round((end + e) / 2, 3)); end = e
        issue.append(round(i_q, 3))
        rows.append((labels[j], round(float(sbc['quarters'][j]), 1), round(psu[j], 1), round(share_sbc, 1), round(i_q, 3), gross[k], round(net, 3), avg[-1]))
    old = [float(x) for x in dil['quarters'][na:]]
    if dry: return rows, old, avg
    bb['gross'] = gross; bb['issuance'] = issue
    for k, r in enumerate(bb['retired']): r['shares'] = round(gross[k] - issue[k], 3)
    dil['quarters'] = [float(x) for x in dil['quarters'][:na]] + avg
    bb['issuance_path_hash'] = _h(dil['quarters'])
    yrs = [round(sum(dil['quarters'][4 * y:4 * y + 4]) / 4, 3) for y in range(1, len(dil['quarters']) // 4)]
    dil['years'] = yrs
    iss = {y: round(sum(r[4] for r in rows if r[0].endswith(str(y))), 2) for y in (2027, 2028, 2029)}
    head, _, tail = dil['derivation'].partition(' less 0.4M a quarter net RSU issuance')
    keep = tail[tail.find('The $3.6B authorization'):] if 'The $3.6B authorization' in tail else ''
    dil['derivation'] = head + (
        f", less award issuance tied to the SBC row (fix 2026-12-10): shares added = share-creating SBC / ${ref} + ESPP. Share-creating SBC"
        f" = SBC less the October 2025 market-cap-milestone PSU amortization (920,526 PSUs, $410.5M grant-date fair value, first milestone"
        f" $300.0B market cap, 10-K Note 11, src 16; contingent, so out of diluted shares until met), estimated at the Q4-25 step it caused"
        f" ({PSU_Q:.1f} a quarter, src 14, 13) until the $410.5M is used up in Q4 FY2027. ESPP: 91,645 shares in FY2025 (src 16), a quarter of"
        f" that each quarter. Issuance Q4-26 {rows[0][4]}M (filed Q1-Q3 FY2026 award issuance 0.214 / 0.143 / 0.116M, src 47), FY2027 {iss[2027]}M,"
        f" FY2028 {iss[2028]}M, FY2029 {iss[2029]}M (was 0.4M a quarter flat). Withholding is not netted: the 85% budget already includes it"
        f" (9M FY2026 repurchases 2,811.2 + withholding 55.8 = 2,867.0, src 47), so the gross count vested adds shares."
        f" Start: 331.3M outstanding + 1.1M dilution gap at 9-30. Q4-26 {avg[0]}M, FY averages {' / '.join(str(round(y, 1)) for y in yrs)}. ") + keep
    bb['basis'] = (f"driver dil_sh derivation: buybacks at 85% of FCF retired at ${ref}, the September 2026 average repurchase price (10-Q Item 2,"
                   f" src 47), held flat; gross = shares bought each span (the fall in the end count plus 0.4M, re-run 2026-11-24); retired = gross"
                   f" less award issuance tied to the SBC row at the same price (fix 2026-12-10), so the re-price scales both")
    return rows, old, avg


if __name__ == '__main__':
    S = json.load(open(P))
    dry = '--dry' in sys.argv
    rows, old, avg = build(S, dry=dry)
    print('quarter sbc psu share_sbc issue_M gross_buyback net_retired dil_avg_new dil_avg_old')
    for r, o in zip(rows, old): print(*r, o)
    if not dry: json.dump(S, open(P, 'w'), indent=1)
