"""One way to say two figures are the same (RULES 54): exact equality, after putting both through the same rounding when one
side is a printed figure. No tolerance anywhere.

  printed(x, dec)            x rounded half-up to `dec` decimals, as a Decimal (the way a filing or page prints it)
  decimals(x)                the decimals x is written with ('64282.75' -> 2, 64283.0 -> 1, 55192 -> 0, 1e-05 -> 5)
  same_printed(a, b, dec)    a and b print the same at `dec` decimals (default: the coarser of the two as written)
  same_rounded(ours, shown)  `ours` printed at the decimals `shown` is written with equals `shown` exactly
  is_rounding_of(v, a)       v is a rounded copy of a (at v's decimals, or a's significant digits)
  exact_sum / exact          sums and ratios of written figures as exact fractions
  float_eq(a, b)             one formula, two arithmetic engines (Sheet vs engine): 64 ulp, the only float bound allowed
Tests: python3 valuation/test_tolerance_check.py
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation


def _d(x):
    if isinstance(x, Decimal): return x
    if isinstance(x, int) and not isinstance(x, bool): return Decimal(x)
    try: return Decimal(x.strip().replace(',', '')) if isinstance(x, str) else Decimal(repr(float(x)))
    except (InvalidOperation, ValueError, TypeError): raise ValueError(f'not a number: {x!r}')


def decimals(x):
    e = _d(x).as_tuple().exponent  # as written: a string keeps its zeros, a float its repr (64283.0 -> 1, 55192 -> 0)
    return max(0, -e) if isinstance(e, int) else 0


def printed(x, dec):
    return _d(x).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP)


def same_printed(a, b, dec=None):
    if dec is None: dec = min(decimals(a), decimals(b))
    return printed(a, dec) == printed(b, dec)


def same_rounded(ours, shown):
    return printed(ours, decimals(shown)) == _d(shown)


def sig(x, n):
    """x rounded half-up to n significant digits, as a Decimal."""
    d = _d(x)
    if d == 0: return d
    return d.quantize(Decimal(1).scaleb(d.adjusted() - n + 1), rounding=ROUND_HALF_UP)


def is_rounding_of(v, a, min_sig=3):
    """v as written is a rounded copy of a: a printed at v's own written decimals, or a at some n >= min_sig significant digits,
    equals v exactly. Exact equality of the same rounding, never a band (RULES 54)."""
    dv = _d(v)
    if printed(a, decimals(v)) == dv: return True
    return any(sig(a, n) == dv for n in range(min_sig, 18))


def exact_sum(xs):
    """The sum of figures as written (Fractions of their decimal text): 0.1 + 0.2 + 0.7 == 1 exactly."""
    from fractions import Fraction
    return sum((Fraction(str(_d(x))) for x in xs), Fraction(0))


def exact(x):
    """x as written, as an exact Fraction (for exact ratios of written figures)."""
    from fractions import Fraction
    return Fraction(str(_d(x)))



EPS = 2.220446049250313e-16  # sys.float_info.epsilon: one unit in the last place of a double at 1.0


def float_eq(a, b):
    """The same formula evaluated by two arithmetic engines (a LibreOffice recalculation vs the Python engine): equal but for
    the order of floating-point operations, i.e. within 64 units in the last place (1.4e-14 relative; 0.0000000035 cents on
    a $250 target). Not a figure tolerance: two engines cannot round each operation identically. Use only across two engines."""
    a, b = float(a), float(b)
    return a == b or abs(a - b) <= 64 * EPS * max(abs(a), abs(b))  # tol-ok: float two engines' operation-order rounding, 64 ulp


def rounds_to_parts(total, parts, dec, fixed=0):
    """True when `total` can be the exact sum of values that print as `parts` at `dec` decimals: it lies in the exact
    interval [sum(part - half unit), sum(part + half unit)], in fractions. Each stored part is a printed figure, so
    this is the set of totals those prints allow, not a tolerance (RULES 54)."""
    from fractions import Fraction
    h = Fraction(1, 2 * 10 ** dec)
    s = sum((exact(p) for p in parts), Fraction(0)) + fixed   # fixed: the exact part of the total with no rounding (reported quarters)
    return s - len(parts) * h <= exact(total) <= s + len(parts) * h


def printed_range(x):
    """(lo, hi) exact Fractions: every value that prints as x at the decimals x is written with (half-up)."""
    from fractions import Fraction
    h = Fraction(1, 2 * 10 ** decimals(x))
    return exact(x) - h, exact(x) + h


def parts_add_up(total, parts):
    """Stored (printed) parts can add to a stored (printed) total: the exact range of each, summed, meets the total's range."""
    lo = sum(printed_range(p)[0] for p in parts); hi = sum(printed_range(p)[1] for p in parts)
    tl, th = printed_range(total)
    return tl <= hi and lo <= th
