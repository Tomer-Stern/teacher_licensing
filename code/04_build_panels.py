"""Assemble the university-year analysis panels.

  enrollment_panel  biennial 2008-2018: fall education-major enrollment (EF-CIP)
  graduation_panel  annual   2009-2020: teacher-prep BA+MA completions

Steps (mirroring `create composite {enrollments,graduations} event study data.do`):
  1. university controls x state controls, with in-sample median imputation
  2. teacher-prep completions x directory x controls x TDI, sample states only
  3. drop institutions that never graduate teacher-prep students (see `drop_zero`)
  4. merge education enrollments; drop institutions with no education enrollment
  5. outcomes (logs), event-time interactions, selectivity, placebo outcomes

Outputs: data/analysis/{enrollment,graduation}_panel.parquet
"""
import numpy as np
import pandas as pd

from common import load, save_analysis
from config import (ACT_CUTOFF, BUILD_STATES, DROP_UNITIDS, ENROLLMENT_YEARS, EVEN_YEARS,
                    EVENT_REF_YEAR, SAT_CUTOFF_ENROLLMENT, SAT_CUTOFF_GRADUATION,
                    STATE_CONTROLS, UNIV_CONTROLS)

IMPUTE = {  # control -> raw IPEDS variable it is built from
    "satpct2": "satpct", "actpct2": "actpct", "satvr25_2": "satvr25", "satvr75_2": "satvr75",
    "satmt25_2": "satmt25", "satmt75_2": "satmt75", "actcm25_2": "actcm25",
    "actcm75_2": "actcm75", "pell_percent2": "pell_percent", "pell_amount2": "pell_amount",
    "loan_percent2": "loan_percent", "loan_average2": "loan_average",
    "enrollment_total2": "enrollment_total",
}


def all_controls():
    """University controls for every institution in the sample states, with
    missing values replaced by the median over all such institution-years."""
    state = load("state_controls")
    univ = load("ipeds_university_controls").drop(columns=["name", "city"])
    df = state.merge(univ, on=["State", "year"], how="inner")
    for new, old in IMPUTE.items():
        df[new] = df[old].fillna(df[old].median())
    keep = (["unitid", "year", "State", "statefips", "statename", "pop_percentage_change",
             "population", "satvr25", "satmt25", "actcm25", "enrollment_all"]
            + STATE_CONTROLS + UNIV_CONTROLS)
    return df[keep]


def drop_zero(df, col, years=None, exclude=None):
    """Stata: `egen s = sum(col) if <cond>, by(unitid); drop if s == 0`.

    The condition makes this a *row-level* drop: only rows satisfying the
    condition can be dropped, so e.g. odd-year rows survive the even-year screen.
    """
    cond = pd.Series(True, index=df.index)
    if years is not None:
        cond &= df.year.isin(years)
    if exclude is not None:
        cond &= ~df.year.isin(exclude)
    s = df[col].where(cond).groupby(df.unitid).transform("sum")
    return df[~(cond & (s == 0))]


def base_panel(c_vars):
    comp = load("ipeds_tpp_completions")[["unitid", "year"] + c_vars]
    hd = load("ipeds_university_controls")[["unitid", "year", "name", "State"]]
    df = comp.merge(hd, on=["unitid", "year"])
    df = df[df.State.isin(BUILD_STATES)]
    df = df.merge(all_controls().drop(columns="State"), on=["unitid", "year"])
    tdi = load("tdi_composite")[["State", "year", "test_index", "test_index_noncomposite",
                                 "continuous_treat", "time_till"]]
    df = df.merge(tdi, on=["State", "year"], how="left").sort_values(["unitid", "year"])
    # Keep institutions that graduate teacher-prep students (overall, in even
    # years, and in interior years).
    df = drop_zero(df, "ctotalt")
    df = drop_zero(df, "ctotalt", years=EVEN_YEARS)
    df = drop_zero(df, "ctotalt", exclude=[2008, 2020])
    return df


def merge_enrollment(df):
    """1:1 merge with education enrollments (Stata keeps _merge 1 and 3, after
    dropping institutions whose total education enrollment, over all rows of
    both files, is zero)."""
    ef = load("ipeds_educ_enrollment")
    m = df.merge(ef, on=["unitid", "year"], how="outer", indicator=True)
    total = m.groupby("unitid")["eftotlt"].transform("sum")
    m = m[(total != 0) & (m._merge != "right_only")]
    return m


def event_dummies(df, years):
    """year_t = Delta TDI x 1[year == t]; 2012 is the omitted period."""
    for y in years:
        df[f"year_{y}"] = 0.0 if y == EVENT_REF_YEAR else np.where(
            df.year == y, df.continuous_treat, 0.0)
    return df


def selectivity(df):
    """2010 25th-pct SAT verbal / ACT composite, carried to all years of an institution."""
    at2010 = df[df.year == 2010].set_index("unitid")
    df["satv_2010"] = df.unitid.map(at2010["satvr25"]).fillna(0)
    df["act_2010"] = df.unitid.map(at2010["actcm25"])
    sat_only = (df.satv_2010 == 0) & (df.act_2010 >= ACT_CUTOFF)
    # The graduation do-file splits at 430, the enrollment do-file at 440.
    df["selective_430"] = ((df.satv_2010 > SAT_CUTOFF_GRADUATION) | sat_only).astype(int)
    df["selective_440"] = ((df.satv_2010 > SAT_CUTOFF_ENROLLMENT) | sat_only).astype(int)
    return df


def placebo_completions(df):
    p = load("ipeds_completions_by_cip2").merge(load("ipeds_other_ed_completions"),
                                                on=["unitid", "year"], how="left")
    p["non_kraft_completions"] = p["non_kraft_completions"].fillna(0)
    df = df.merge(p, on=["unitid", "year"], how="left")
    df["l_nonkraft"] = np.log(df.non_kraft_completions + 1)
    df["l_all_other"] = np.log(df.noneducation_completions + 1)
    return df


def shrinking(df):
    df["shrinking_state"] = np.select([df.pop_percentage_change < 0, df.pop_percentage_change > 0],
                                      [1, 0], default=np.nan)
    return df


def build_graduation():
    c_vars = ["ctotalt", "ctotalm", "ctotalw", "cbkaat", "chispt", "cwhitt", "c2mort", "cunknt", "casiat"]
    df = base_panel(c_vars)
    df = merge_enrollment(df)
    # Even-year completions with no matching enrollment record are set to zero.
    no_ef = (df._merge == "left_only") & df.year.isin(EVEN_YEARS)
    df.loc[no_ef, "ctotalt"] = 0
    df = df.drop(columns=[c for c in df.columns if c.startswith("ef")] + ["_merge"])
    df = df[~df.unitid.isin(DROP_UNITIDS)]

    df["c_white_asian"] = df.cwhitt + df.casiat
    df["c_urm"] = (df.ctotalt - df.c_white_asian).clip(lower=0)
    for v in ("ctotalt", "c_white_asian", "c_urm"):
        df[f"l_{v}"] = np.log(df[v] + 1)
    # Published Table 5 col 6: non-white count not floored at zero (log of a
    # negative or of zero is missing).
    with np.errstate(divide="ignore", invalid="ignore"):
        df["l_c_urm_unfloored"] = np.log((df.ctotalt - df.c_white_asian).to_numpy(float) + 1)
    df = selectivity(df)
    df = df[df.year != 2008]
    df = event_dummies(df, range(2009, 2021))
    df = placebo_completions(df)
    return shrinking(df).sort_values(["unitid", "year"]).reset_index(drop=True)


def build_enrollment():
    c_vars = ["ctotalt", "casiat", "cwhitt"]
    df = base_panel(c_vars)
    df = df[df.year.isin(ENROLLMENT_YEARS)]
    df = merge_enrollment(df)
    df.loc[df._merge == "left_only", "eftotlt"] = 0
    df = df.drop(columns="_merge")
    df = df[~df.unitid.isin(DROP_UNITIDS)]
    for c in ("efbkaat", "efwhitt", "efhispt"):
        df.loc[df.eftotlt == 0, c] = 0

    df["ef_white_asian"] = df.efwhitt + df.efasiat
    df["ef_urm"] = (df.eftotlt - df.ef_white_asian).clip(lower=0)
    for v in ("eftotlt", "ef_white_asian", "ef_urm"):
        df[f"l_{v}"] = np.log(df[v] + 1)
    # Earlier race split used by published Table 4: white vs everyone else.
    df["l_efwhitt"] = np.log(df.efwhitt + 1)
    df["l_ef_nonwhite"] = np.log(df.eftotlt - df.efwhitt + 1)
    # Placebo (Figure 5A): enrollment outside education majors.
    # A missing institution total counts as 0 (Stata `collapse (sum)`).
    df["non_ed_enrollment"] = df.enrollment_all.fillna(0) - df.eftotlt
    df["l_non_ed_enrollment"] = np.log(df.non_ed_enrollment + 1)
    df = selectivity(df)
    df = event_dummies(df, ENROLLMENT_YEARS)
    return shrinking(df).sort_values(["unitid", "year"]).reset_index(drop=True)


def main():
    enr, grad = build_enrollment(), build_graduation()
    save_analysis(enr, "enrollment_panel")
    save_analysis(grad, "graduation_panel")
    for name, d in (("enrollment", enr), ("graduation", grad)):
        print(f"04_build_panels: {name}: {len(d)} rows, {d.unitid.nunique()} institutions, "
              f"{d.State.nunique()} states")


if __name__ == "__main__":
    main()
