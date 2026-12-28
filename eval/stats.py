"""Small-sample statistics. Standard library only, every random step has a fixed seed."""
import math
import random

SEED = 20261228


def wilson(k, n, z=1.959964):
    """95% interval for k out of n independent yes/no results."""
    if n == 0:
        return (0.0, 1.0)
    p, d = k / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z / d * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (0.0 if k == 0 else max(0.0, mid - half), 1.0 if k == n else min(1.0, mid + half))


def binom_cdf(k, n, p):
    """P(X <= k)"""
    if k >= n or p <= 0:
        return 1.0
    if p >= 1 or k < 0:
        return 0.0
    logs = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p)
            for i in range(k + 1)]
    top = max(logs)
    return min(1.0, math.exp(top) * sum(math.exp(x - top) for x in logs))


def upper_bound(k, n, conf=0.95):
    """Exact one-sided upper limit (Clopper-Pearson) for an error rate, after k errors in n."""
    if n == 0 or k >= n:
        return 1.0
    if k == 0:
        return 1 - (1 - conf) ** (1 / n)
    lo, hi = k / n, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if binom_cdf(k, n, mid) > 1 - conf else (lo, mid)
    return hi


def fields_needed(target, errors=0, conf=0.95):
    """Smallest n for which `errors` errors still keep the upper limit within the target."""
    n = errors + 1
    while upper_bound(errors, n, conf) > target:
        n += 1
    return n


def bootstrap(clusters, stat, rounds=2000, seed=SEED):
    """95% interval from resampling whole clusters (source PDFs). clusters: list of lists of rows, stat: rows -> number or None."""
    if len(clusters) < 2:
        return None
    rng, out = random.Random(seed), []
    for _ in range(rounds):
        rows = [r for c in rng.choices(clusters, k=len(clusters)) for r in c]
        v = stat(rows)
        if v is not None:
            out.append(v)
    if len(out) < rounds / 2:
        return None
    out.sort()
    return (out[int(0.025 * (len(out) - 1))], out[math.ceil(0.975 * (len(out) - 1))])


def bootstrap_ratio(pairs, rounds=2000, seed=SEED):
    """The same for a plain ratio, much faster. pairs: one (numerator, denominator) per cluster."""
    if len(pairs) < 2:
        return None
    rng, out = random.Random(seed), []
    for _ in range(rounds):
        pick = rng.choices(pairs, k=len(pairs))
        den = sum(d for _, d in pick)
        if den:
            out.append(sum(n for n, _ in pick) / den)
    if len(out) < rounds / 2:
        return None
    out.sort()
    return (out[int(0.025 * (len(out) - 1))], out[math.ceil(0.975 * (len(out) - 1))])


def mcnemar(only_a, only_b):
    """Exact two-sided p for paired yes/no results that differ: only_a against only_b."""
    n = only_a + only_b
    return 1.0 if n == 0 else min(1.0, 2 * binom_cdf(min(only_a, only_b), n, 0.5))


def aurc(points):
    """(AURC, AUGRC) from [(confidence, wrong)] over every item, most confident first. Items with equal confidence stand in no order,
    so both numbers are the average over all orders of such a group. The order of the documents then plays no part."""
    n = len(points)
    if not n:
        return None
    groups = {}
    for conf, wrong in points:
        g = groups.setdefault(conf, [0, 0])
        g[0] += 1
        g[1] += bool(wrong)
    seen = bad = 0
    risk = general = 0.0
    for conf in sorted(groups, reverse=True):
        size, wrong = groups[conf]
        for k in range(1, size + 1):
            expected = bad + wrong * k / size
            risk += expected / (seen + k) / n
            general += expected / n / n
        seen, bad = seen + size, bad + wrong
    return risk, general


def surest(points, size):
    """How many are wrong among the `size` items of highest confidence. points: [(confidence, wrong)]. When items of equal confidence
    stand at the cut, the average over all ways to choose among them, so the order of the documents plays no part."""
    left, bad = size, 0.0
    groups = {}
    for conf, wrong in points:
        g = groups.setdefault(conf, [0, 0])
        g[0] += 1
        g[1] += bool(wrong)
    for conf in sorted(groups, reverse=True):
        n, wrong = groups[conf]
        take = min(n, left)
        bad, left = bad + wrong * take / n, left - take
        if not left:
            break
    return bad
