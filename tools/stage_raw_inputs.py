"""One-time provenance script: copy the hand-collected raw inputs from the
authors' original project folder into data/raw/ in plain, documented formats.

Not part of the replication run -- data/raw/ is committed. Kept so that every
committed raw file can be traced back to its original source file. Only
format conversions (Stata/Excel -> CSV) and column/sheet subsetting happen
here; every substantive transformation lives in code/01-05.

    python tools/stage_raw_inputs.py "/path/to/Teacher Licensing"
"""
import gzip
import re
import shutil
import sys
from pathlib import Path

import pandas as pd
import pyreadstat

REPO = Path(__file__).resolve().parents[1]
RAW = REPO / "data" / "raw"


def main(src: Path):
    jhr = src / "JHR R and R"

    # --- ETS Praxis passing scores (PPST 2008-2012, Core 2014-2020) -----------
    # Hand-collected from ETS state requirement pages, cross-checked against state
    # DOE sites. `passingscore_composite` = effective minimum in states with a
    # composite-score loophole (ETS score - 3). ND, OR, TN were collected later.
    main = pd.read_stata(src / "Praxis Data/state_year_test/cleaned ppst and core and composite.dta")
    extra = pd.read_stata(src / "Praxis Data/States that we add back in/states_we_add_back_in.dta")
    ets = pd.concat([main, extra], ignore_index=True)
    ets = ets.rename(columns={"time": "era"})[
        ["State", "year", "test", "subject", "era", "test_mean", "test_sd",
         "passingscore", "passingscore_composite"]]
    ets["year"] = ets["year"].astype(int)
    ets["test"] = ets["test"].astype(int)
    for c in ("test_mean", "test_sd"):           # stored as float32 in Stata
        ets[c] = ets[c].astype(float).round(1)
    (RAW / "ets").mkdir(parents=True, exist_ok=True)
    ets.sort_values(["State", "year", "test"]).to_csv(RAW / "ets/praxis_passing_scores.csv", index=False)

    # --- ACS 1-year state estimates (tidycensus::get_acs output, 2008-2019) ----
    acs, _ = pyreadstat.read_dta(str(src / "Control Variables/Census/census_data.dta"))
    (RAW / "census").mkdir(parents=True, exist_ok=True)
    acs.to_csv(RAW / "census/acs1_state_2008_2019.csv.gz", index=False)

    # --- State name / abbreviation / FIPS crosswalk ---------------------------
    xw = pd.read_stata(src / "Control Variables/BLS local area unemployment/state_fips_crosswalk.dta")
    xw.rename(columns={"state_name": "statename"}).to_csv(RAW / "census/state_crosswalk.csv", index=False)

    # --- BLS LAUS, all states, not seasonally adjusted (la.data.2.AllStatesU) --
    (RAW / "bls").mkdir(parents=True, exist_ok=True)
    with open(src / "Control Variables/BLS local area unemployment/allstatesU.txt", "rb") as f_in, \
            gzip.open(RAW / "bls/la.data.2.AllStatesU.txt.gz", "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)

    # --- New teacher licenses by state-year (Kraft & Lyon 2024) ---------------
    lic = pd.read_stata(jhr / "data/state licenses/stateyrlicensetradalt.dta")
    (RAW / "licenses").mkdir(parents=True, exist_ok=True)
    lic.to_csv(RAW / "licenses/kraft_lyon_state_licenses.csv", index=False)

    # --- Teacher Shortage Area reports (tsa.ed.gov), one xlsx per state -------
    (RAW / "shortages").mkdir(parents=True, exist_ok=True)
    for f in sorted((jhr / "Teacher Shortages").glob("ViewTSAReport*.xlsx")):
        shutil.copy2(f, RAW / "shortages" / f.name)

    # --- Title II HEA reports: 'Program' sheet of each AllStates workbook ------
    keep = ["State", "ReportYear", "ProgramCode", "Program", "ProgramType"]
    frames = []
    for f in sorted((jhr / "data/Title II").glob("AllStates*.xlsx")):
        df = pd.read_excel(f, sheet_name="Program")
        cols = [c for c in df.columns if c in keep
                or any(k in c.lower() for k in ("completer", "enrollment", "ugmingpaentry"))]
        df = df[cols].copy()
        df["source_file"] = f.name
        frames.append(df)
    t2 = pd.concat(frames, ignore_index=True)
    (RAW / "title_ii").mkdir(parents=True, exist_ok=True)
    t2.to_csv(RAW / "title_ii/title_ii_program_sheets.csv.gz", index=False)

    # --- State education-policy reform timing (Kraft, Papay & Chi 2020; edTPA) --
    # Transcribed from the hard-coded `replace <reform> = 1 if State == "XX" &
    # year >= YYYY` lines of the original do-file. basic_skills is not used.
    do = (src / "Control Variables/coding up kraft policy controls.do").read_text()
    pat = r'^replace (\w+) = 1 if State == "(\w\w)" & year >= (\d{4})'   # skips *commented lines
    pol = pd.DataFrame(re.findall(pat, do, flags=re.M), columns=["reform", "State", "first_year"])
    pol = pol[pol.reform != "basic_skills"].astype({"first_year": int})
    pol = pol.groupby(["State", "reform"], as_index=False).first_year.min()
    (RAW / "policy").mkdir(parents=True, exist_ok=True)
    pol.sort_values(["reform", "State"])[["State", "reform", "first_year"]].to_csv(
        RAW / "policy/kraft_state_reforms.csv", index=False)

    print("Staged raw inputs into", RAW)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
