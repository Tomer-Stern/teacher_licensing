"""Regression-stage treatment rules and estimation samples.

The regression do-files patch the TDI before estimating. Those patches are
reproduced here literally, including Stata's row-order semantics, because the
patched values differ across scripts:

  * `replace x = x[_n-1] if cond` runs top to bottom, so a fill cascades through
    consecutive rows that satisfy `cond` (see `fill_from_previous_row`);
  * CT's Praxis Core scores after 2017 are treated as unknown (dropped from the
    estimation sample); SC's 2018+ index is set to its post-reform value -0.6576
    (SC lowered its writing score in 2019).
"""
import numpy as np
import pandas as pd

from common import load, load_analysis
from config import CT_DROP_AFTER, EVENT_REF_YEAR, MAIN_STATES, SC_TDI_AFTER_2017


def fill_from_previous_row(df, col, cond):
    """Stata `replace col = col[_n-1] if cond`, in the frame's current row order."""
    x = df[col].to_numpy(dtype=float).copy()
    for i in np.flatnonzero(cond.to_numpy()):
        if i > 0:
            x[i] = x[i - 1]
    df[col] = x
    return df


def stata_lag(df, unit, col):
    """Stata `L.col` under `xtset unit year`: value at year-1 of the same unit
    (missing if that year is absent), falling back to the current value."""
    prev = df[[unit, "year", col]].assign(year=df.year + 1)
    lag = df[[unit, "year"]].merge(prev, on=[unit, "year"], how="left")[col].to_numpy()
    return pd.Series(np.where(np.isnan(lag), df[col], lag), index=df.index)


# --- Rule sequences ---------------------------------------------------------
# Each regression do-file applies its own sequence of these steps to the TDI
# column before estimating. Steps:
#   ("sort", unit)                     sort by [unit, year]
#   ("fill", states, year, only_na)    replace x = x[_n-1] if year==.. & State in ..
#                                      [& x==.]; states=None means all states
#   ("ct",)                            CT after 2017 -> missing
#   ("sc",)                            SC after 2017 -> -0.6576
_FILL_CT_AR_IF_NA = [("fill", ("CT",), 2018, True), ("fill", ("AR",), 2018, True)]
_FILL_2020_IF_NA = [("fill", None, 2020, True)]
_FILL_CT_AR_DE = [("fill", (s,), 2018, False) for s in ("CT", "AR", "DE")]

RULES = {
    # composite graduations revised.do (also the license / shortage do-files)
    "graduation": [("sort", "State"), *_FILL_CT_AR_IF_NA, *_FILL_2020_IF_NA * 2,
                   ("sort", "unit"), *_FILL_CT_AR_DE, ("ct",), ("sc",)],
    # composite enrollment revised.do
    "enrollment": [("sort", "unit"), *_FILL_CT_AR_DE, ("ct",), ("sc",),
                   ("sort", "State"), *_FILL_CT_AR_IF_NA, *_FILL_2020_IF_NA * 2],
    # test by test regressions.do (Table 6)
    "graduation_math": [("sort", "unit"), *_FILL_CT_AR_IF_NA, *_FILL_2020_IF_NA, ("ct",)],
    "graduation_read": [("sort", "unit"), *_FILL_CT_AR_IF_NA, *_FILL_2020_IF_NA,
                        *_FILL_CT_AR_DE, ("ct",)],
    "graduation_write": [("sort", "unit"), *_FILL_CT_AR_DE, ("ct",)],
    "graduation_binding": [("sort", "unit"), *_FILL_CT_AR_IF_NA, *_FILL_2020_IF_NA,
                           *_FILL_CT_AR_DE, ("ct",)],
    "graduation_ets_min": [("sort", "State"), *_FILL_CT_AR_IF_NA, *_FILL_2020_IF_NA * 2,
                           ("sort", "unit"), *_FILL_CT_AR_DE, ("ct",)],
    "enrollment_subject": [("sort", "unit"), *_FILL_CT_AR_DE, ("ct",)],
    "enrollment_ets_min": [("sort", "unit"), *_FILL_CT_AR_DE, ("ct",), ("sc",),
                           ("sort", "State"), *_FILL_CT_AR_IF_NA, *_FILL_2020_IF_NA * 2],
}


def apply_rules(df, rules, col="test_index", unit="unitid", lag=True):
    """Apply a rule sequence to `col`; optionally add `{col}_lag` (Stata L. with
    fallback to the current value). Returns the frame sorted by [unit, year]."""
    for step in RULES[rules]:
        kind = step[0]
        if kind == "sort":
            by = unit if step[1] == "unit" else step[1]
            df = df.sort_values([by, "year"], kind="stable").reset_index(drop=True)
        elif kind == "fill":
            _, states, year, only_na = step
            cond = df.year == year
            if states is not None:
                cond &= df.State.isin(states)
            if only_na:
                cond &= df[col].isna()
            df = fill_from_previous_row(df, col, cond)
        elif kind == "ct":
            df.loc[(df.State == "CT") & (df.year > CT_DROP_AFTER), col] = np.nan
        elif kind == "sc":
            df.loc[(df.State == "SC") & (df.year > CT_DROP_AFTER), col] = SC_TDI_AFTER_2017
    df = df.sort_values([unit, "year"], kind="stable").reset_index(drop=True)
    if lag:
        df[f"{col}_lag"] = stata_lag(df, unit, col)
    return df


def graduation_tdi(df, unit="unitid"):
    """TDI after the main graduation rules, plus its one-year lag."""
    return apply_rules(df, "graduation", unit=unit)


def enrollment_tdi(df):
    """TDI after the main enrollment rules (contemporaneous TDI)."""
    return apply_rules(df, "enrollment", lag=False)


def with_tdi(df, tdi_name):
    """Swap in another TDI version (test_index, Delta TDI, event-time terms)."""
    if tdi_name == "tdi_composite":
        return df
    tdi = load(tdi_name)[["State", "year", "test_index", "continuous_treat"]]
    df = df.drop(columns=["test_index", "continuous_treat"]).merge(tdi, on=["State", "year"], how="left")
    for c in [c for c in df.columns if c.startswith("year_")]:
        df[c] = np.where(df.year == int(c[5:]), df.continuous_treat, 0.0)
    df[f"year_{EVENT_REF_YEAR}"] = 0.0
    return df


def graduation_sample(states=MAIN_STATES, tdi="tdi_composite"):
    df = graduation_tdi(with_tdi(load_analysis("graduation_panel"), tdi))
    return df[df.State.isin(states)].reset_index(drop=True)


def enrollment_sample(states=MAIN_STATES, tdi="tdi_composite"):
    df = enrollment_tdi(with_tdi(load_analysis("enrollment_panel"), tdi))
    return df[df.State.isin(states)].reset_index(drop=True)


def state_year_treatment(tdi_name="tdi_composite"):
    """One row per state-year (2009-2020) carrying the graduation panel's state
    variables. Built as the R scripts do (`group_by(statename, year) |> slice(1)`
    on the graduation panel) so that it matches `state_treatment.dta`.

    `tdi_name` swaps in another TDI vintage (see 03_build_treatment)."""
    g = with_tdi(load_analysis("graduation_panel"), tdi_name)
    # R (dplyr): within State, fill a missing CT/AR 2018 and any missing 2020
    # value from the previous row -- `lag()` does not cascade.
    g = g.sort_values(["State", "year"], kind="stable").reset_index(drop=True)
    prev = g.groupby("State").test_index.shift(1)
    g["test_index"] = g.test_index.mask((g.year == 2018) & g.State.isin(["CT", "AR"]) & g.test_index.isna(), prev)
    prev = g.groupby("State").test_index.shift(1)
    g["test_index"] = g.test_index.mask((g.year == 2020) & g.test_index.isna(), prev)
    # Lag by row within university, falling back to the current value.
    g["test_index_lag"] = g.groupby("unitid").test_index.shift(1).fillna(g.test_index)
    keep = (["year", "State", "statename", "statefips", "shrinking_state", "pop_percentage_change",
             "real_income", "unemployment_rate", "passevals", "implementevals", "eliminate_tenure",
             "increase_probationary_period", "weaken_bargaining", "eliminate_union_dues",
             "won_race_top", "common_core", "edtpa", "time_till", "test_index", "test_index_lag",
             "continuous_treat"] + [c for c in g.columns if c.startswith("year_")])
    return g.groupby(["statename", "year"], as_index=False).first()[keep]
