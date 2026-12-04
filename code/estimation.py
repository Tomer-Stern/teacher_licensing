"""Two-way fixed-effects OLS with a state-level pairs cluster bootstrap.

Replicates the Stata call used throughout the paper:

    bootstrap _b, reps(1000) seed(12345) cluster(state) idcluster(...): ///
        reghdfe y x controls, absorb(unit year)

* Unit FE are absorbed by within-unit demeaning; year FE enter as dummies
  (Frisch-Waugh-Lovell makes this identical to absorbing both).
* As in reghdfe, singleton units/years are dropped iteratively, so the reported
  N matches Stata's.
* Bootstrap: states are drawn with replacement; the SE is the standard
  deviation of the replicate coefficients. Stata's random-number stream cannot
  be reproduced, so bootstrap SEs differ slightly from the published ones
  (point estimates and Ns are exact).
* Collinear regressors are handled by a minimum-norm least-squares solve;
  coefficients on the reported regressors are unaffected.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import BOOT_REPS, BOOT_SEED


@dataclass
class Result:
    coef: pd.Series
    se: pd.Series
    n: int
    n_units: int
    n_clusters: int
    ymean: float
    sample: pd.DataFrame          # estimation-sample rows of the input frame


def drop_singletons(df, fe):
    """reghdfe: iteratively drop observations alone in any FE group."""
    while True:
        keep = np.ones(len(df), dtype=bool)
        for f in fe:
            keep &= df.groupby(f)[f].transform("size").to_numpy() > 1
        if keep.all():
            return df
        df = df[keep]


def _demean(M, codes, n_groups):
    counts = np.bincount(codes, minlength=n_groups)
    means = np.stack([np.bincount(codes, weights=M[:, j], minlength=n_groups)
                      for j in range(M.shape[1])], axis=1) / counts[:, None]
    return M - means[codes]


def _solve(M, codes, n_groups):
    """M = [y | X]; returns OLS coefficients of y on X after within-unit demeaning."""
    Z = _demean(M, codes, n_groups)
    return np.linalg.lstsq(Z[:, 1:], Z[:, 0], rcond=None)[0]


def twfe(df, y, x, controls=(), unit="unitid", time="year", cluster="State",
         reps=BOOT_REPS, seed=BOOT_SEED):
    """Estimate y on x (+controls) with unit and time FE; bootstrap SEs by cluster."""
    x = [x] if isinstance(x, str) else list(x)
    regs = x + list(controls)
    # log(0) and log(<0) are missing in Stata.
    cols = list(dict.fromkeys([y] + regs + [unit, time, cluster]))   # unit may equal cluster
    d = df[cols].replace([np.inf, -np.inf], np.nan).dropna()
    d = drop_singletons(d, [unit, time])
    sample = df.loc[d.index]
    d = d.reset_index(drop=True)

    years = pd.get_dummies(d[time], prefix="_t", drop_first=True, dtype=float)
    M = np.column_stack([d[[y] + regs].to_numpy(dtype=float), years.to_numpy()])
    names = regs
    ucodes, uniq = pd.factorize(d[unit])
    beta = _solve(M, ucodes, len(uniq))[: len(names)]
    coef = pd.Series(beta, index=names)

    se = pd.Series(np.nan, index=names)
    if reps:
        se = pd.Series(_bootstrap(d, M, ucodes, cluster, len(names), reps, seed), index=names)
    return Result(coef=coef, se=se, n=len(d), n_units=len(uniq),
                  n_clusters=d[cluster].nunique(), ymean=float(d[y].mean()), sample=sample)


def _bootstrap(d, M, ucodes, cluster, k, reps, seed):
    rng = np.random.default_rng(seed)
    groups = [np.flatnonzero(g) for g in
              (d[cluster].to_numpy()[:, None] == d[cluster].unique()[None, :]).T]
    G = len(groups)
    draws = np.empty((reps, k))
    for b in range(reps):
        pick = rng.integers(0, G, G)
        idx = np.concatenate([groups[g] for g in pick])
        # Copies of a resampled state keep their unit ids (as with absorb(unitid)
        # in Stata); identical copies sharing one FE leave the estimate unchanged.
        codes, uniq = pd.factorize(ucodes[idx])
        Mb = M[idx]
        # Year dummies absent from the draw are all-zero columns: lstsq's
        # minimum-norm solution handles them.
        draws[b] = _solve(Mb, codes, len(uniq))[:k]
    return draws.std(axis=0, ddof=1)


def event_study(df, y, years, controls=(), unit="unitid", time="year", cluster="State",
                reps=BOOT_REPS, seed=BOOT_SEED, ref=2012):
    """Coefficients on Delta TDI x 1[year = t] (2012 omitted)."""
    x = [f"year_{t}" for t in years if t != ref]
    r = twfe(df, y, x, controls, unit=unit, time=time, cluster=cluster, reps=reps, seed=seed)
    out = pd.DataFrame({"coef": r.coef[x], "se": r.se[x]})
    out.index = [int(v.split("_")[1]) for v in x]
    out.loc[ref] = [0.0, 0.0]
    out = out.sort_index()
    out.index.name = "year"
    out.attrs["n"] = r.n
    return out
