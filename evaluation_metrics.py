"""Shared metrics for relative orientation drift."""
from math import isfinite


def role(test, method):
    if test == 'gravity' and method in ('C0', 'C'):
        return 'Fixed Control'
    return dict(A='Camera baseline', B='Gravity baseline', C0='Geometry ablation',
                C='Geometry', D0='Hybrid ablation', D='Hybrid', E='Fallback')[method]


def counts(test, method, total, valid, stable):
    if not 0 <= stable <= valid <= total:
        raise ValueError('Inconsistent counts')
    def pct(a, b):
        return round(100*a/b, 6) if b else None
    return dict(role=role(test, method), no_output=total-valid, stable=stable,
                unstable=valid-stable, coverage_pct=pct(valid,total),
                conditional_stability_pct=pct(stable,valid),
                overall_stability_pct=pct(stable,total))


def metrics(test, method, rows, field, threshold, available=True):
    vals = [float(r[field]) for r in rows if r[field] not in ('', None)]
    vals = [v for v in vals if isfinite(v)]
    result = counts(test, method, len(rows), len(vals),
                    sum(v <= threshold+1e-9 for v in vals))
    if not available:
        result = {k:v if k=='role' else None for k,v in result.items()}
    return dict(result, threshold_deg=threshold)
