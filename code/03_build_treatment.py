"""Construct the Test Difficulty Index (TDI) from ETS Praxis passing scores.

For each state-year and subject s in {math, reading, writing}:
    z_s  = (passing score_s - national mean_s) / national SD_s
    TDI  = (z_math + z_read + z_write) / 3
Delta TDI (`continuous_treat`) = TDI(2014, first Praxis Core year) - TDI(2013, PPST).
Pass scores are recorded every other year; odd years are copied from a
neighbouring even year.

Two constructions are produced, each mirroring the original script that fed
the paper:

1. `tdi_composite` (Tables 4, 5, 7, A1, A2; Figures 1-7) -- from
   `create composite treatment data.do`. Uses each state's *effective* minimum
   (composite-loophole states: ETS score - 3).
   `tdi_composite_uncorrected` is the same index without the later HI/NH PPST
   correction. Several published outputs were estimated before that correction
   (Table 4, Table A2 / Figures 3-4, Table 7, Figure A2); see docs/replication_notes.md.
2. `tdi_by_subject` / `tdi_binding` (Table 6) -- from
   `clean test by test ets.R`, which applies a slightly different set of
   state-specific fixes (noted inline).

Outputs: data/intermediate/tdi_composite.parquet, tdi_composite_uncorrected.parquet,
         tdi_by_subject.parquet, tdi_binding.parquet
"""
import numpy as np
import pandas as pd

from common import save
from config import RAW, TREATMENT_YEAR

SUBJECTS = ["math", "read", "write"]


def load_scores():
    ets = pd.read_csv(RAW / "ets/praxis_passing_scores.csv")
    ets["z_score"] = (ets.passingscore - ets.test_mean) / ets.test_sd
    return ets


def copy_year(df, src, dst):
    return df[df.year == src].assign(year=dst)


def finish_treatment(panel, value_col, by=("State",)):
    """Delta = value(2014) - value(2013), constant within state; event time."""
    panel = panel.sort_values([*by, "year"]).copy()
    prev = panel.groupby(list(by))[value_col].shift(1)
    delta = (panel[value_col] - prev).where(panel.year == 2014)
    return panel.assign(_d=delta).groupby(list(by))["_d"].transform(
        lambda s: s.ffill().bfill())


# ---------------------------------------------------------------------------
# 1. Composite TDI  (create composite treatment data.do)
# ---------------------------------------------------------------------------
def tdi_composite(ets, ppst_fix=True):
    e = ets.copy()
    # Maine's loophole is coded separately below; Core-era composite = ETS score.
    e.loc[(e.State == "ME") & (e.year > 2013), "passingscore_composite"] = e.passingscore
    # Odd years. NB: 2019 is copied from 2016 here (2018 in the Table 6 script).
    e = pd.concat([e] + [copy_year(e, s, d) for s, d in
                         [(2008, 2009), (2010, 2011), (2010, 2013), (2016, 2015),
                          (2016, 2017), (2016, 2019)]], ignore_index=True)
    sc19w = (e.State == "SC") & (e.year == 2019) & (e.subject == "write")
    e.loc[sc19w, "passingscore_composite"] = 158                  # SC lowered writing score
    me16 = (e.State == "ME") & (e.year >= 2016)
    e.loc[me16, "passingscore_composite"] -= 3                     # ME adds composite rule in 2016
    pa17m = (e.State == "PA") & (e.year == 2017) & (e.subject == "math")
    e.loc[pa17m, "passingscore_composite"] = 142                   # PA lowers math (Sept 2016)
    # Corrected PPST effective minimums for HI and NH (ppst_fix=False reproduces
    # the index used before this correction).
    fixes = [("HI", "read", 169), ("HI", "write", 168),
             ("NH", "math", 169), ("NH", "write", 169), ("NH", "read", 171)]
    for st, subj, val in fixes if ppst_fix else []:
        e.loc[(e.State == st) & (e.era == "old") & (e.subject == subj), "passingscore_composite"] = val
    e["z_score_composite"] = (e.passingscore_composite - e.test_mean) / e.test_sd

    # Stata: running sum over (math, read, write) treats a missing z as 0, but the
    # index is missing whenever the writing z is missing.
    w = e.pivot_table(index=["State", "year"], columns="subject",
                      values=["z_score_composite", "z_score", "passingscore_composite"], dropna=False)
    out = pd.DataFrame(index=w.index)
    for col, name in [("z_score_composite", "test_index"), ("z_score", "test_index_noncomposite")]:
        z = w[col].reindex(columns=SUBJECTS)
        out[name] = (z.fillna(0).sum(axis=1) / 3).where(z["write"].notna())
        for s in SUBJECTS:
            out[f"{col}_{s}"] = z[s]
    for s in SUBJECTS:   # effective passing scores (Table 3)
        out[f"passingscore_composite_{s}"] = w["passingscore_composite"].reindex(columns=SUBJECTS)[s]
    out = out.reset_index()
    out["continuous_treat"] = finish_treatment(out, "test_index")
    out["time_till"] = out.year - TREATMENT_YEAR
    return out.sort_values(["State", "year"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 2. Subject-specific and binding-test TDI  (clean test by test ets.R)
# ---------------------------------------------------------------------------
def tdi_by_subject(ets):
    e = ets.copy()
    pam = (e.State == "PA") & (e.subject == "math")
    for col in ("passingscore", "passingscore_composite"):
        e.loc[pam & (e.year >= 2016), col] = 150
        e.loc[pam & (e.year >= 2017), col] = 142
    # AR, CT, DE: 2018 and 2020 scores missing in the source -> carry 2016.
    for st in ("AR", "CT", "DE"):
        base = e[(e.State == st) & (e.year == 2016)].set_index("test")
        for col in ("passingscore", "passingscore_composite"):
            m = (e.State == st) & e.year.isin([2018, 2020])
            e.loc[m, col] = e.loc[m, "test"].map(base[col])
    e["z_score"] = (e.passingscore - e.test_mean) / e.test_sd
    odd = [copy_year(e, s, d) for s, d in [(2008, 2009), (2010, 2011), (2010, 2013),
                                           (2016, 2015), (2016, 2017), (2018, 2019)]]
    e = pd.concat([e] + odd, ignore_index=True)
    pa17m = (e.State == "PA") & (e.year == 2017) & (e.subject == "math")
    e.loc[pa17m, ["passingscore", "passingscore_composite"]] = 142
    # As in the original script, this SC fix is not restricted to the writing test.
    e.loc[(e.State == "SC") & (e.year == 2019), "passingscore_composite"] = 158
    e["z_score_composite"] = (e.passingscore_composite - e.test_mean) / e.test_sd

    e = e.sort_values(["State", "subject", "year"]).reset_index(drop=True)
    e["continuous_treat"] = finish_treatment(e, "z_score", by=("State", "subject"))
    e["continuous_composite_treat"] = finish_treatment(e, "z_score_composite", by=("State", "subject"))
    e["time_till"] = e.year - TREATMENT_YEAR
    return e[["State", "year", "subject", "era", "z_score", "z_score_composite",
              "continuous_treat", "continuous_composite_treat", "time_till"]]


def tdi_binding(by_subject):
    """Each state's binding test = subject with the largest 2014 increase in z
    (ties broken math < read < write)."""
    s14 = by_subject[by_subject.year == 2014].copy()
    s14["order"] = s14.subject.map({s: i for i, s in enumerate(SUBJECTS)})
    s14["neg"] = -s14.continuous_treat
    key = (s14.sort_values(["State", "neg", "order"], na_position="last")
           .groupby("State").head(1)[["State", "subject"]])
    return by_subject.merge(key, on=["State", "subject"]).sort_values(["State", "year"])


def main():
    ets = load_scores()
    comp = tdi_composite(ets)
    subj = tdi_by_subject(ets)
    bind = tdi_binding(subj)
    save(comp, "tdi_composite")
    save(tdi_composite(ets, ppst_fix=False), "tdi_composite_uncorrected")
    save(subj, "tdi_by_subject")
    save(bind, "tdi_binding")
    d = comp[comp.year == 2014].set_index("State")["continuous_treat"]
    print(f"03_build_treatment: {comp.State.nunique()} states; mean Delta TDI "
          f"(main sample) = {d.drop(['ND', 'TN']).mean():.3f}")


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
