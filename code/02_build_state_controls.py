"""Build state-year controls (2008-2020) for the sample states.

  real_income            ACS-1 median household income, 2019 dollars (2020 = 2019; no ACS-1 in 2020)
  unemployment_rate      BLS LAUS annual average (period M13), not seasonally adjusted
  pop_percentage_change  % change in the 5-17 population, 2008 -> 2018 (defines shrinking states)
  policy indicators      Kraft, Papay & Chi (2020) reform timing; edTPA (Chung & Zou 2023)

Output: data/intermediate/state_controls.parquet
"""
import pandas as pd

from common import save
from config import BUILD_STATES, CPI, CPI_BASE_YEAR, RAW, STATE_POLICY, YEARS

AGE_CELLS = [f"{sex}_{age}" for sex in ("male", "female") for age in ("5_to_9", "10_to_14", "15_to_17")]


def census():
    acs = pd.read_csv(RAW / "census/acs1_state_2008_2019.csv.gz", dtype={"GEOID": str})
    w = acs.pivot_table(index=["year", "GEOID", "NAME"], columns="variable", values="estimate").reset_index()
    w = w.rename(columns={"NAME": "statename", "GEOID": "statefips"})
    w["statefips"] = w["statefips"].astype(int)
    w = w[w.statename != "Puerto Rico"]
    w["real_income"] = w["median_income"] / (w["year"].map(CPI) / CPI[CPI_BASE_YEAR])
    w["pop_5_17"] = w[AGE_CELLS].sum(axis=1)
    w["population"] = w["total_pop"]
    # No ACS 1-year release for 2020: carry 2019 forward.
    w = pd.concat([w, w[w.year == 2019].assign(year=2020)], ignore_index=True)
    base = w.pivot(index="statefips", columns="year", values="pop_5_17")
    pct = ((base[2018] - base[2008]) / base[2008] * 100).rename("pop_percentage_change")
    w = w.merge(pct, on="statefips")
    return w[["year", "statefips", "statename", "real_income", "population", "pop_5_17",
              "pop_percentage_change"]]


def unemployment():
    bls = pd.read_csv(RAW / "bls/la.data.2.AllStatesU.txt.gz", sep="\t", dtype=str)
    bls.columns = bls.columns.str.strip()
    bls = bls.apply(lambda s: s.str.strip())
    bls = bls[(bls.series_id.str[-2:] == "03") & (bls.period == "M13")]   # rate, annual avg
    bls["year"] = bls["year"].astype(int)
    bls = bls[bls.year.between(min(YEARS), max(YEARS)) & (bls.value != "-")]
    bls = bls[bls.series_id.str.startswith("LAUST")]                       # statewide series
    bls["statefips"] = bls.series_id.str[5:7].astype(int)
    bls["unemployment_rate"] = bls["value"].astype(float)
    return bls[["statefips", "year", "unemployment_rate"]]


def policy(states):
    events = pd.read_csv(RAW / "policy/kraft_state_reforms.csv")
    grid = pd.MultiIndex.from_product([states, YEARS], names=["State", "year"]).to_frame(index=False)
    for reform in STATE_POLICY:
        first = events[events.reform == reform].set_index("State")["first_year"]
        grid[reform] = (grid["year"] >= grid["State"].map(first)).astype(int)  # NaN -> 0
    return grid


def main():
    xw = pd.read_csv(RAW / "census/state_crosswalk.csv")
    out = (census().merge(unemployment(), on=["statefips", "year"], how="left")
           .merge(xw[["statefips", "State"]], on="statefips"))
    out = out[out.State.isin(BUILD_STATES) & out.year.isin(YEARS)]
    out = out.merge(policy(BUILD_STATES), on=["State", "year"], how="left")
    out = out.sort_values(["State", "year"]).reset_index(drop=True)
    assert len(out) == len(BUILD_STATES) * len(YEARS)
    save(out, "state_controls")
    print(f"02_build_state_controls: {out.State.nunique()} states x {out.year.nunique()} years")


if __name__ == "__main__":
    main()
