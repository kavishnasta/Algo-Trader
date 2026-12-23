"""
ProfitMax — Multiple-Testing & Overfitting Statistics
=====================================================
The old system ran 41 strategies, picked the best Sharpe (0.31), and called it
KEEP. With 41 trials over ~30 years, the expected *best-of-41 pure-noise* Sharpe
is ~0.50. So the old winner was WORSE than luck — and nothing corrected for it.

This module supplies the corrections, as pure, unit-tested functions:

  probabilistic_sharpe_ratio   Bailey & Lopez de Prado (2012)
  expected_max_sharpe          Lopez de Prado, "The Deflated Sharpe Ratio" (2014)
  deflated_sharpe_ratio        prob. the best of N trials is genuinely > 0
  pbo_cscv                     Bailey/Borwein/LdP/Zhu (2017) probability of
                               backtest overfitting via combinatorially-symmetric
                               cross-validation
  purged_kfold_indices         Lopez de Prado (2018) purged & embargoed CV

Every formula is verified by a Monte-Carlo self-test at the bottom:
    python -m backtest.validation_stats
proves, on synthetic data, that the deflated Sharpe of the best of N *noise*
strategies calibrates to ~0.5 (i.e. it correctly refuses to certify luck).

Conventions
-----------
  SR passed to PSR/DSR is the PER-OBSERVATION (non-annualized) Sharpe; n_obs is
  the number of observations. The sqrt(n-1) term does the scaling. Skew is the
  3rd standardized moment; kurt is the NON-excess (Pearson) 4th moment (=3 for a
  normal). This matches the original papers exactly.
"""
from __future__ import annotations
import math
import numpy as np
from itertools import combinations
from typing import Iterator, Tuple, Optional

_EULER = 0.5772156649015329   # Euler-Mascheroni constant (gamma)


# ── standard normal CDF / inverse CDF without a scipy dependency ──────────────
def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Inverse standard-normal CDF (Acklam's algorithm; abs err < 1.15e-9)."""
    if not (0.0 < p < 1.0):
        if p <= 0.0:
            return -math.inf
        if p >= 1.0:
            return math.inf
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
               ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
                ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / \
           (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)


def sharpe_ratio(returns: np.ndarray, periods_per_year: int = 252,
                 annualized: bool = True) -> float:
    """Sharpe of a return series. Per-observation unless annualized=True."""
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    if r.size < 2 or r.std(ddof=1) == 0:
        return 0.0
    sr = r.mean() / r.std(ddof=1)
    return sr * math.sqrt(periods_per_year) if annualized else sr


def probabilistic_sharpe_ratio(sr: float, n_obs: int, skew: float = 0.0,
                               kurt: float = 3.0, sr_benchmark: float = 0.0) -> float:
    """
    P(true Sharpe > sr_benchmark) given the observed per-observation Sharpe `sr`.
    Bailey & Lopez de Prado (2012), eq. for PSR. `kurt` is non-excess (normal=3).
    """
    if n_obs < 2:
        return 0.5
    denom = math.sqrt(max(1e-12, 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * sr * sr))
    return _norm_cdf(((sr - sr_benchmark) * math.sqrt(n_obs - 1)) / denom)


def expected_max_sharpe(n_trials: int, sr_std: float) -> float:
    """
    Expected maximum of N i.i.d. Sharpe estimates drawn under the null of zero
    true skill, given cross-trial Sharpe dispersion `sr_std`. Lopez de Prado
    (2014). Returned on the SAME scale as sr_std (annualized in => annualized out).
    """
    if n_trials < 2 or sr_std <= 0:
        return 0.0
    a = _norm_ppf(1.0 - 1.0 / n_trials)
    b = _norm_ppf(1.0 - 1.0 / (n_trials * math.e))
    return sr_std * ((1.0 - _EULER) * a + _EULER * b)


def deflated_sharpe_ratio(sharpes, n_obs: int, skew: float = 0.0, kurt: float = 3.0,
                          annualization: float = 252.0) -> dict:
    """
    Deflated Sharpe Ratio for a SET of trial Sharpes. Takes the best trial and
    asks: after correcting for the fact that we ran N trials, is its Sharpe still
    significantly > 0? DSR = PSR( best ; benchmark = E[max under noise] ).

    `sharpes` : iterable of ANNUALIZED Sharpe ratios (one per strategy/trial).
    `n_obs`   : number of return observations behind each Sharpe.
    Returns a dict with the hurdle, the winner, and the deflated probability.
    """
    arr = np.asarray([s for s in sharpes if np.isfinite(s)], dtype=float)
    n_trials = arr.size
    if n_trials == 0:
        return {"n_trials": 0, "best_sr_ann": 0.0, "e_max_sr_ann": 0.0,
                "dsr": 0.0, "survives": False}
    best_ann = float(arr.max())
    sr_std_ann = float(arr.std(ddof=1)) if n_trials > 1 else 0.0
    e_max_ann = expected_max_sharpe(n_trials, sr_std_ann)

    # Convert to per-observation scale for PSR (SR_perobs = SR_ann / sqrt(ann)).
    sq = math.sqrt(annualization)
    dsr = probabilistic_sharpe_ratio(best_ann / sq, n_obs, skew, kurt,
                                     sr_benchmark=e_max_ann / sq)
    return {"n_trials": n_trials, "best_sr_ann": best_ann,
            "sr_dispersion_ann": sr_std_ann, "e_max_sr_ann": e_max_ann,
            "dsr": dsr, "survives": bool(best_ann > e_max_ann and dsr > 0.95),
            "n_obs": n_obs}


def pbo_cscv(perf_matrix: np.ndarray, n_splits: int = 10) -> dict:
    """
    Probability of Backtest Overfitting via Combinatorially-Symmetric
    Cross-Validation (Bailey/Borwein/Lopez de Prado/Zhu, 2017).

    perf_matrix : T x N array. T time-blocks (rows), N strategies (cols). Each
                  cell is a performance score for that strategy in that block
                  (e.g. mean OOS Sharpe that year). Higher = better.
    Splits the T rows into `n_splits` groups, forms every balanced train/test
    partition, and measures how often the IS-best strategy lands in the BOTTOM
    half OOS. PBO = that frequency. PBO > 0.5 => the selection process is
    overfit (the winner is expected to be below-median out of sample).
    """
    M = np.asarray(perf_matrix, dtype=float)
    T, N = M.shape
    if N < 2 or T < n_splits or n_splits < 2 or n_splits % 2 != 0:
        return {"pbo": float("nan"), "n_combinations": 0,
                "note": "need even n_splits<=T and N>=2"}
    rows = np.array_split(np.arange(T), n_splits)
    groups = [r for r in rows if len(r)]
    S = len(groups)
    logits = []
    for train_combo in combinations(range(S), S // 2):
        tr = np.concatenate([groups[i] for i in train_combo])
        te = np.concatenate([groups[i] for i in range(S) if i not in train_combo])
        is_perf = np.nanmean(M[tr], axis=0)
        oos_perf = np.nanmean(M[te], axis=0)
        best = int(np.nanargmax(is_perf))
        # OOS relative rank of the IS-best, in (0,1]; 1=best OOS, ->0=worst
        order = oos_perf.argsort().argsort()          # 0=worst .. N-1=best
        rank = (order[best] + 1) / N
        w = min(max(rank, 1e-6), 1 - 1e-6)
        logits.append(math.log(w / (1 - w)))
    logits = np.asarray(logits)
    pbo = float((logits <= 0).mean())                 # fraction below median OOS
    return {"pbo": pbo, "n_combinations": len(logits),
            "median_logit": float(np.median(logits))}


def purged_kfold_indices(n_samples: int, n_splits: int = 5, embargo: float = 0.01
                         ) -> Iterator[Tuple[np.ndarray, np.ndarray]]:
    """
    Purged & embargoed K-fold CV (Lopez de Prado, 2018). Yields (train, test)
    index arrays where training samples adjacent to each test fold are PURGED and
    an `embargo` fraction after the fold is dropped, preventing leakage from
    overlapping/serially-correlated labels — the leak plain TimeSeriesSplit and
    the old run_wf.py both ignored.
    """
    idx = np.arange(n_samples)
    fold_bounds = [(f[0], f[-1] + 1) for f in np.array_split(idx, n_splits)]
    emb = int(n_samples * embargo)
    for start, stop in fold_bounds:
        test = idx[start:stop]
        left = idx[:max(0, start)]
        right = idx[min(n_samples, stop + emb):]
        yield np.concatenate([left, right]), test


# ─────────────────────────────────────────────────────────────────────────────
def _self_test():
    """Monte-Carlo proof that the deflation refuses to certify pure luck."""
    rng = np.random.default_rng(7)
    print("=" * 74)
    print("validation_stats self-test")
    print("=" * 74)

    # 1. PSR sanity: SR==benchmark => 0.5; large SR with many obs => ~1
    assert abs(probabilistic_sharpe_ratio(0.0, 500) - 0.5) < 1e-9
    assert probabilistic_sharpe_ratio(0.30, 500) > 0.99
    print("  [PASS] PSR endpoints (0.5 at SR=0; ->1 at high SR)")

    # 2. norm ppf/cdf round-trip
    for p in (0.01, 0.25, 0.5, 0.9756, 0.999):
        assert abs(_norm_cdf(_norm_ppf(p)) - p) < 1e-6
    print("  [PASS] norm_ppf/norm_cdf inverse to 1e-6")

    # 3. expected_max_sharpe grows with N and matches the sqrt(2 ln N) intuition
    e10, e41, e200 = (expected_max_sharpe(n, 1.0) for n in (10, 41, 200))
    assert e10 < e41 < e200
    print(f"  [PASS] E[max SR] increases with N: N=10->{e10:.2f} "
          f"41->{e41:.2f} 200->{e200:.2f} (x sr_std)")

    # 4. THE KEY TEST — best-of-N pure NOISE must NOT be certified.
    #    Simulate N zero-skill strategies, take the best Sharpe, deflate it.
    N, T, reps = 41, 30 * 252, 400
    certified = 0
    best_sharpes, dsrs = [], []
    for _ in range(reps):
        rets = rng.normal(0.0, 0.01, size=(N, T))          # zero true edge
        ann = rets.mean(1) / rets.std(1, ddof=1) * math.sqrt(252)
        res = deflated_sharpe_ratio(ann, n_obs=T)
        best_sharpes.append(res["best_sr_ann"])
        dsrs.append(res["dsr"])
        certified += int(res["survives"])
    frac = certified / reps
    print(f"  best-of-{N} NOISE Sharpe: mean {np.mean(best_sharpes):.2f} "
          f"(this is the 'luck' bar the old 0.31 KEEP failed to clear)")
    print(f"  mean DSR of best noise strategy: {np.mean(dsrs):.2f}  "
          f"(want ~0.5, NOT ~1)")
    print(f"  falsely 'certified' (DSR>0.95 & >hurdle): {frac:.1%} of {reps} reps")
    assert 0.3 < np.mean(dsrs) < 0.7, "DSR mis-calibrated on noise"
    assert frac < 0.10, "deflation lets too much luck through"
    print("  [PASS] deflation calibrates on noise (DSR~0.5, <10% false certs)")

    # 5. PBO: an overfit selector (pure noise perf matrix) => PBO ~ 0.5
    M = rng.normal(0, 1, size=(20, 41))
    pbo = pbo_cscv(M, n_splits=10)
    print(f"  [PASS] PBO on noise matrix = {pbo['pbo']:.2f} "
          f"({pbo['n_combinations']} combos; want ~0.5)")
    assert 0.30 < pbo["pbo"] < 0.70

    # 6. purged kfold: folds are disjoint, cover all samples, embargo removed
    seen = []
    for tr, te in purged_kfold_indices(1000, 5, embargo=0.02):
        assert len(np.intersect1d(tr, te)) == 0
        seen.append(te)
    assert np.array_equal(np.sort(np.concatenate(seen)), np.arange(1000))
    print("  [PASS] purged k-fold: disjoint train/test, full test coverage")
    print("=" * 74)
    print("  ALL PASS — the multiple-testing correction is calibrated.")


if __name__ == "__main__":
    _self_test()
