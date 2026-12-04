"""Build university-year IPEDS extracts from the raw NCES survey files.

Outputs (data/intermediate/):
  ipeds_tpp_completions     teacher-prep (Kraft CIP list) BA+MA completions, by race/sex
  ipeds_other_ed_completions  other CIP-13 (non teacher-prep) BA+MA completions  [Fig 5C]
  ipeds_completions_by_cip2   BA+MA completions by 2-digit CIP, incl. grand total [Fig 5B]
  ipeds_educ_enrollment     fall enrollment in education majors (CIP 13), even years
  ipeds_university_controls directory + admissions + total enrollment + aid + completions
"""
import pandas as pd

from common import in_ranges, read_ipeds, save
from config import AWARD_LEVELS, EVEN_YEARS, TPP_CIP_RANGES, YEARS

C_VARS = ["ctotalt", "ctotalm", "ctotalw", "casiat", "cbkaat", "cbkaam", "cbkaaw",
          "chispt", "chispm", "chispw", "cwhitt", "cwhitm", "cwhitw", "c2mort", "cunknt"]
EF_VARS = ["eftotlt", "eftotlm", "eftotlw", "efbkaat", "efbkaam", "efbkaaw", "efhispt",
           "efhispm", "efhispw", "efwhitt", "efwhitm", "efwhitw", "efaiant", "efasiat",
           "ef2mort", "efunknt"]


def completions(component):
    """All BA/MA completion rows 2008-2020 with a 2-digit CIP string."""
    frames = []
    for y in YEARS:
        df = read_ipeds(component, y, ["unitid", "cipcode", "majornum", "awlevel"] + C_VARS)
        frames.append(df[df.awlevel.isin(AWARD_LEVELS)])
    c = pd.concat(frames, ignore_index=True)
    c["cipcode"] = c["cipcode"].astype(int)
    # 6-digit codes lose their leading zero on import; 99 is the grand total.
    c["cip2"] = c["cipcode"].where(c["cipcode"] < 100, c["cipcode"] // 10000).astype(str).str.zfill(2)
    return c


def collapse(df, vars_, by=("unitid", "year")):
    # Stata `collapse (sum)` treats missing as 0.
    return df.groupby(list(by), as_index=False)[vars_].sum(min_count=0)


def main():
    # --- Completions: teacher-prep programs and placebo fields ---------------
    c = completions("c")
    is_ed = c["cip2"] == "13"
    is_tpp = in_ranges(c["cipcode"], TPP_CIP_RANGES)
    save(collapse(c[is_tpp], C_VARS), "ipeds_tpp_completions")
    other_ed = collapse(c[is_ed & ~is_tpp], ["ctotalt"]).rename(columns={"ctotalt": "non_kraft_completions"})
    save(other_ed, "ipeds_other_ed_completions")

    # Completions by 2-digit CIP from the revised files used for the controls.
    cc = completions("c_controls")
    by_cip = collapse(cc, ["ctotalt"], by=("unitid", "year", "cip2"))
    wide = by_cip.pivot_table(index=["unitid", "year"], columns="cip2", values="ctotalt",
                              aggfunc="sum").add_prefix("ctotalt_").reset_index()
    wide["all_completions"] = wide["ctotalt_99"]
    wide["education_completions"] = wide["ctotalt_13"]
    wide["noneducation_completions"] = wide["all_completions"] - wide["education_completions"]
    save(wide[["unitid", "year", "all_completions", "education_completions",
               "noneducation_completions"]], "ipeds_completions_by_cip2")
    # University-wide (grand-total) completions, carried into the control file.
    univ_c = collapse(cc[cc.cip2 == "99"], ["ctotalt", "casiat", "cbkaat", "chispt", "cwhitt", "c2mort"])
    univ_c = univ_c.rename(columns=lambda v: v if v in ("unitid", "year") else f"university_{v}")

    # --- Fall enrollment in education majors (EF-CIP, CIP 13.0000) -----------
    frames = []
    for y in EVEN_YEARS:
        ef = read_ipeds("efcp", y, ["unitid", "cipcode", "lstudy"] + EF_VARS)
        frames.append(ef[(ef.cipcode == 130000) & ef.lstudy.isin([2, 12])])  # undergrad + grad
    save(collapse(pd.concat(frames), EF_VARS), "ipeds_educ_enrollment")

    # --- University controls --------------------------------------------------
    hd = pd.concat([read_ipeds("hd", y, ["unitid", "instnm", "city", "stabbr", "ccbasic", "carnegie"])
                    for y in YEARS]).rename(columns={"instnm": "name", "stabbr": "State"})
    adm = pd.concat([read_ipeds("adm", y, ["unitid", "satnum", "satpct", "actnum", "actpct", "satvr25",
                                           "satvr75", "satmt25", "satmt75", "actcm25", "actcm75"])
                     for y in YEARS])
    efa = []
    for y in YEARS:
        d = read_ipeds("efa", y, ["unitid", "efalevel", "eftotlt"]).set_index(["unitid", "year"])
        efa.append(pd.DataFrame({
            # efalevel 24 = first-time, full-time degree-seeking undergraduates
            # ("total freshmen enrollment", Table 2). The archived cleaning do-file
            # reads efalevel 1, but the file that fed the paper's panels used 24.
            "enrollment_total": d.loc[d.efalevel == 24, "eftotlt"],
            # efalevel 1 = all students; used only for the non-education
            # enrollment placebo (Figure 5A).
            "enrollment_all": d.loc[d.efalevel == 1, "eftotlt"],
        }).reset_index())
    efa = pd.concat(efa)
    sfa = pd.concat([read_ipeds("sfa", y, ["unitid", "anyaidn", "anyaidp", "pgrnt_n", "pgrnt_p",
                                           "pgrnt_a", "loan_n", "loan_p", "loan_a"]) for y in YEARS])
    sfa = sfa.rename(columns={"anyaidn": "aid_number", "anyaidp": "aid_percent",
                              "pgrnt_n": "pell_number", "pgrnt_p": "pell_percent",
                              "pgrnt_a": "pell_amount", "loan_n": "loan_number",
                              "loan_p": "loan_percent", "loan_a": "loan_average"})

    univ = hd
    for other in (adm, efa, sfa, univ_c):        # Stata `merge 1:1` keeps all rows
        univ = univ.merge(other, on=["unitid", "year"], how="outer")
    univ["test_optional"] = univ["satpct"].isna().astype(int)
    save(univ, "ipeds_university_controls")

    print("01_build_ipeds: done "
          f"(tpp rows={len(c[is_tpp])}, university-years={len(univ)})")


if __name__ == "__main__":
    main()
