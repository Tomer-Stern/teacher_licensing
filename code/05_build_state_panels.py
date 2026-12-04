"""Build the program- and state-level panels used for Section 6.3.

  title_ii_panel   Title II teacher-prep programs x completion year, 2011-2020
                   (Traditional / Alternative / Combined)          [Table 7, Fig A2]
  license_panel    new teacher licenses by state-year, 2010-2019   [Fig 6, Fig A3]
  shortage_panel   designated teacher-shortage areas by state-year [Fig 7]

Outputs: data/analysis/{title_ii,license,shortage}_panel.parquet
"""
import numpy as np
import pandas as pd

from common import load_analysis, save_analysis
from config import MAIN_STATES, RAW
from panels import graduation_tdi, state_year_treatment

T2_SUMS = ["maleenrollment", "femaleenrollment", "totalenrollment", "hispanicenrollment",
           "asianenrollment", "blackenrollment", "whiteenrollment", "completerscurrent",
           "malecompleters", "femalecompleters", "asiancompleters", "blackcompleters",
           "hispaniccompleters", "whitecompleters"]


# ---------------------------------------------------------------------------
# Title II (clean_titleII.R + titleII_regression_new.R)
# ---------------------------------------------------------------------------
def title_ii():
    t = pd.read_csv(RAW / "title_ii/title_ii_program_sheets.csv.gz", low_memory=False)
    t.columns = t.columns.str.lower()
    for c in T2_SUMS + ["ugmingpaentry"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    # A report year covers completers of the prior academic year and enrollees
    # of the year before that.
    t["ipeds_completion_year"] = t.reportyear - 1
    t["ipeds_enrollment_year"] = t.reportyear - 2
    t["programtype"] = np.where(t.programtype == "Traditional", "Traditional", "Alternative")
    keys = ["state", "program", "programtype", "ipeds_completion_year", "ipeds_enrollment_year"]
    prog = t.groupby(keys, as_index=False)[T2_SUMS].sum()
    # Lowest undergraduate entry GPA a program ever reports (negative = missing).
    gpa = t.groupby("program").ugmingpaentry.min()
    prog["min_ugmingpaentry"] = prog.program.map(gpa.where(gpa >= 0))

    # Treatment by completion year. The Title II file was assembled before the
    # HI/NH PPST correction, so it uses that TDI vintage.
    st = state_year_treatment("tdi_composite_uncorrected")
    st = st[st.State.isin(MAIN_STATES)].drop(columns=["year_2009", "year_2010"])
    df = prog.merge(st, left_on=["state", "ipeds_completion_year"],
                    right_on=["statename", "year"]).drop(columns=["statename", "year"])
    df["nonwhite_completers"] = df.completerscurrent - df.whitecompleters

    # "Combined": all programs with the same name in a completion year.
    sums = T2_SUMS + ["nonwhite_completers"]
    firsts = [c for c in df.columns if c not in sums + ["program", "programtype",
                                                         "ipeds_completion_year", "min_ugmingpaentry"]]
    g = df.groupby(["ipeds_completion_year", "program"], as_index=False)
    comb = g[sums].sum().merge(g[firsts].first(), on=["ipeds_completion_year", "program"])
    df = pd.concat([df, comb.assign(programtype="Combined")], ignore_index=True)

    # log(x + 1); a few raw counts are negative (e.g. white enrollment -6) and,
    # as in Stata, their logs are missing.
    for name, x in [("log_completerscurrent", df.completerscurrent),
                    ("log_whitecompleters", df.whitecompleters),
                    ("log_nonwhite_completers", df.nonwhite_completers),
                    ("log_enrollment", df.totalenrollment),
                    ("log_white_enrollment", df.whiteenrollment),
                    ("log_nonwhite_enrollment", df.totalenrollment - df.whiteenrollment)]:
        with np.errstate(invalid="ignore"):
            df[name] = np.log(x.to_numpy(dtype=float) + 1)
    return df.sort_values(["state", "program", "programtype", "ipeds_completion_year"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# New teacher licenses (state_license_regressions.do)
# ---------------------------------------------------------------------------
LICENSES = RAW / "licenses/kraft_lyon_state_licenses.csv"   # not public; see README


def licenses():
    g = graduation_tdi(load_analysis("graduation_panel"))
    g = g[g.State.isin(MAIN_STATES)]
    st = (g.groupby(["statename", "year"], as_index=False)
          .agg(State=("State", "first"), statefips=("statefips", "first"),
               state_graduates=("ctotalt", "sum"), test_index_lag=("test_index_lag", "first"),
               continuous_treat=("continuous_treat", "first")))
    lic = pd.read_csv(LICENSES)
    df = st.merge(lic, on=["statename", "year"])
    df = df[df.year.between(2010, 2019)].copy()
    for c in ("state_graduates", "licenses"):
        df[f"log_{c.replace('state_', '')}"] = np.log(df[c])
    return _add_state_controls(df)


# ---------------------------------------------------------------------------
# Teacher shortage areas (shortage_regerssions.do)
# ---------------------------------------------------------------------------
def shortages():
    rows = []
    for f in sorted((RAW / "shortages").glob("ViewTSAReport*.xlsx")):
        x = pd.read_excel(f)
        x.columns = x.columns.str.replace(" ", "")
        rows.append(x[["SchoolYear", "State"]])
    tsa = pd.concat(rows)
    # Each row of the TSA report is one designated shortage area.
    n = tsa.groupby(["State", "SchoolYear"]).size().rename("num_shortages").reset_index()
    n["year"] = n.SchoolYear.str.extract(r"\d{4}_(\d{4})", expand=False).astype(int)  # spring year
    n = n.rename(columns={"State": "statename"}).drop(columns="SchoolYear")
    n["ln_shortages"] = np.log(n.num_shortages)

    st = state_year_treatment().drop(columns="test_index_lag")
    st = graduation_tdi(st, unit="State")
    df = st.merge(n, on=["statename", "year"])
    return df[df.year.between(2009, 2020)].reset_index(drop=True)


def _add_state_controls(df):
    st = state_year_treatment()
    ctrl = [c for c in st.columns if c not in df.columns or c in ("statename", "year")]
    return df.merge(st[ctrl], on=["statename", "year"], how="left")


def main():
    for name, fn in (("title_ii", title_ii), ("license", licenses), ("shortage", shortages)):
        if name == "license" and not LICENSES.exists():
            print(f"05_build_state_panels: license: skipped, {LICENSES.relative_to(RAW)} not found")
            continue
        d = fn()
        save_analysis(d, f"{name}_panel")
        print(f"05_build_state_panels: {name}: {len(d)} rows")


if __name__ == "__main__":
    main()
