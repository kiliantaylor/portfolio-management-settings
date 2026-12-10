"""APP 2026-11-18 fix (RULES 49 hit pick-dated-contradiction|driver ad_rev|Q1 FY2027): the FY2027-29 ad_rev quarters were re-spread on
two engines (gaming on the filed FY2023-25 quarter pattern, consumer on Census e-commerce seasonality), Kilian's picked totals held, and
re-checked by pick_check.py (all 4 changed rows supported). This step corrects the gaming pattern's label: FY2025 already carried
consumer revenue (~10-12% on the set's split), so FY2023-25 are the years before consumer scaled, not gaming-only years."""
import json
P = 'supervisor.json'
S = json.load(open(P)); D = {d['id']: d for d in S['model']['reconciled_inputs']['drivers']}
q = D['ad_rev']['quarter_derivation']; a = 'the gaming-only years'
assert a in q
D['ad_rev']['quarter_derivation'] = q.replace(a, "the years before consumer scaled (consumer ~10-12% of FY2025 on the set's split)")
json.dump(S, open(P, 'w'), indent=1)
