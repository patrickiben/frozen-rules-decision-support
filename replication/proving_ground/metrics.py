"""Metrics and paired, cluster-level bootstrap comparisons. Pure numpy."""
import numpy as np

N_BOOT = 2000


def accuracy(p, y):
    return float(np.mean((np.asarray(p) >= 0.5) == np.asarray(y).astype(bool)))


def brier(p, y):
    return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2))


def ece(p, y, bins=10):
    p, y = np.asarray(p, float), np.asarray(y, float)
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for low, high in zip(edges[:-1], edges[1:]):
        inside = (p >= low) & (p < high) if high < 1 else (p >= low) & (p <= high)
        if inside.any():
            total += inside.mean() * abs(p[inside].mean() - y[inside].mean())
    return float(total)


def ndcg_at(scores, gains, k=3):
    order = np.argsort(-np.asarray(scores, float), kind="stable")[:k]
    g = np.asarray(gains, float)
    discounts = 1 / np.log2(np.arange(2, k + 2))
    dcg = float((((2 ** g[order]) - 1) * discounts[:len(order)]).sum())
    ideal_order = np.sort(g)[::-1][:k]
    idcg = float((((2 ** ideal_order) - 1) * discounts[:len(ideal_order)]).sum())
    return dcg / idcg if idcg > 0 else None


def ndcg_per_problem(rows, scores, k=3):
    by = {}
    for row, score in zip(rows, scores):
        by.setdefault(row["problem_id"], []).append((score, row["gain"]))
    out = {}
    for pid, entries in by.items():
        value = ndcg_at([e[0] for e in entries], [e[1] for e in entries], k)
        if value is not None:
            out[pid] = value
    return out


def _cluster_indices(groups):
    clusters = {}
    for index, group in enumerate(groups):
        clusters.setdefault(group, []).append(index)
    return [np.asarray(v) for v in clusters.values()]


def boot_ci(values, groups, seed=7, n_boot=N_BOOT):
    """Percentile CI for a per-unit mean, resampling whole problem groups."""
    values = np.asarray(values, float)
    clusters = _cluster_indices(groups)
    sums = np.array([values[c].sum() for c in clusters])
    counts = np.array([len(c) for c in clusters])
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(clusters), size=(n_boot, len(clusters)))
    stats = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    return float(values.mean()), float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))


def paired_boot(a, b, groups, seed=11, n_boot=N_BOOT):
    """Mean of a-b with a 95% CI and a two-sided bootstrap p value, by problem group."""
    diff = np.asarray(a, float) - np.asarray(b, float)
    clusters = _cluster_indices(groups)
    sums = np.array([diff[c].sum() for c in clusters])
    counts = np.array([len(c) for c in clusters])
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(clusters), size=(n_boot, len(clusters)))
    stats = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    tail = min((stats <= 0).mean(), (stats >= 0).mean())
    return {"diff": float(diff.mean()), "low": float(np.percentile(stats, 2.5)), "high": float(np.percentile(stats, 97.5)),
            "p": float(min(1.0, 2 * tail + 1 / n_boot)), "n_units": len(diff), "n_clusters": len(clusters)}


def holm(pvalues):
    """Holm-adjusted p values, same order as the input."""
    order = np.argsort(pvalues)
    adjusted = np.zeros(len(pvalues))
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, (len(pvalues) - rank) * pvalues[index])
        adjusted[index] = min(1.0, running)
    return adjusted.tolist()


def platt_fit(p, y):
    """One-dimensional logistic recalibration on the logit; fit on dev only."""
    from sklearn.linear_model import LogisticRegression
    x = _logit(p).reshape(-1, 1)
    if len(set(np.asarray(y).tolist())) < 2:
        return (0.0, 1.0)
    model = LogisticRegression(C=1e4).fit(x, y)
    return float(model.intercept_[0]), float(model.coef_[0, 0])


def platt_apply(params, p):
    a, b = params
    return 1 / (1 + np.exp(-(a + b * _logit(p))))


def _logit(p):
    p = np.clip(np.asarray(p, float), 1e-5, 1 - 1e-5)
    return np.log(p / (1 - p))
