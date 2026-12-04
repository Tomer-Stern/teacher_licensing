"""Tables 2-7, A1 and A2.

Each regression mirrors one `bootstrap: reghdfe` call in the original do-files
(cited per table). Output: output/tables/<table>.csv and output/tables/tables.md

    python 06_tables.py              # 1,000 bootstrap replications (paper)
    python 06_tables.py --reps 0     # point estimates and Ns only (seconds)
    python 06_tables.py --final-code # specifications of the final do-files

By default the published tables are reproduced. Some of them (Table 4, Table
A2) were estimated before the HI/NH PPST correction to the TDI and with earlier
outcome definitions; `--final-code` instead runs every table as the final
do-files specify. docs/replication_notes.md compares the two.
"""
import argparse

import numpy as np
import pandas as pd

from common import load, load_analysis
from config import ALL_CONTROLS, BOOT_REPS, BUILD_STATES, MAIN_STATES, STATE_CONTROLS, TABLES
from estimation import event_study, twfe
from panels import apply_rules, enrollment_sample, graduation_sample

REPS = BOOT_REPS
FINAL_CODE = False
UNCORRECTED = "tdi_composite_uncorrected"   # TDI before the HI/NH PPST correction


def column(df, y, x, level, controls=ALL_CONTROLS, unit="unitid", time="year", label=None):
    """One table column: coefficient on `x`, bootstrap SE, N, mean of the outcome
    in levels, number of units, and the average effect (coef x mean Delta TDI
    across the states in the estimation sample)."""
    r = twfe(df, y, x, controls, unit=unit, time=time, reps=REPS)
    s = r.sample
    dtdi = s.groupby("State").continuous_treat.first().mean()
    return pd.Series({"TDI": r.coef[x], "SE": r.se[x], "Observations": r.n,
                      "Mean (levels)": s[level].mean(), "Units": r.n_units,
                      "Average effect": r.coef[x] * dtdi}, name=label)


def table(cols):
    return pd.concat(cols, axis=1)


# ---------------------------------------------------------------------------
def table2():
    """Summary statistics: graduation panel (graduates, controls) and enrollment
    panel (enrollments), by 2010 selectivity (SAT verbal 25th pct > 430)."""
    g, e = graduation_sample(), enrollment_sample()
    for d in (g, e):
        d["group"] = np.where(d.selective_430 == 1, "More selective", "Less selective")
    rows = [(e, "eftotlt", "Education fall enrollments"),
            (e, "ef_white_asian", "White education fall enrollments"),
            (e, "ef_urm", "Non-white education fall enrollments"),
            (g, "ctotalt", "Teacher preparation graduates"),
            (g, "c_white_asian", "White teacher preparation graduates"),
            (g, "c_urm", "Non-white teacher preparation graduates"),
            (g, "enrollment_total2", "Total freshmen enrollment"),
            (g, "satpct2", "SAT submission rate"), (g, "actpct2", "ACT submission rate"),
            (g, "satmt25_2", "SAT math 25th percentile"), (g, "satvr25_2", "SAT verbal 25th percentile"),
            (g, "actcm25_2", "ACT composite 25th percentile"), (g, "pell_amount2", "Pell grant (dollars)"),
            (g, "pell_percent2", "Pell grant (% students)"), (g, "loan_average2", "Loan (dollars)"),
            (g, "loan_percent2", "Loan (% students)")]
    out = {}
    for d, v, lab in rows:
        for grp, sub in [("All", d), *d.groupby("group")]:
            out[(lab, "mean", grp)] = sub[v].mean()
            out[(lab, "sd", grp)] = sub[v].std()
    t = pd.Series(out).unstack(level=2)[["All", "More selective", "Less selective"]]
    n = g.groupby("group").unitid.nunique()
    t.loc[("Number of universities", ""), :] = [g.unitid.nunique(), n["More selective"], n["Less selective"]]
    return t.reindex([r[2] for r in rows] + ["Number of universities"], level=0)


def table3():
    """PPST effective passing scores (2013), z-scores, TDI and Delta TDI."""
    t = load("tdi_composite")
    t = t[(t.year == 2013) & t.State.isin(MAIN_STATES)].set_index("State")
    cols = {}
    for s, lab in [("math", "Math"), ("read", "Reading"), ("write", "Writing")]:
        cols[f"{lab} raw score"] = t[f"passingscore_composite_{s}"]
        cols[f"{lab} z-score"] = t[f"z_score_composite_{s}"]
    cols["TDI"], cols["Delta TDI"] = t.test_index, t.continuous_treat
    out = pd.DataFrame(cols).sort_index()
    out.loc["Average"] = out.mean()
    return out


def table4():
    """composite enrollment revised.do. The published table predates the final
    do-file: uncorrected TDI, SAT cut 430, white = white only, all years."""
    if FINAL_CODE:
        e = enrollment_sample()
        sel, race = "selective_440", e[e.year >= 2012]
        white, nonwhite = ("l_ef_white_asian", "ef_white_asian"), ("l_ef_urm", "ef_urm")
    else:
        e = enrollment_sample(tdi=UNCORRECTED)
        sel, race = "selective_430", e
        e["ef_nonwhite"] = e.eftotlt - e.efwhitt
        white, nonwhite = ("l_efwhitt", "efwhitt"), ("l_ef_nonwhite", "ef_nonwhite")
    return table([
        column(e, "l_eftotlt", "test_index", "eftotlt", controls=[], label="(1) All, no controls"),
        column(e, "l_eftotlt", "test_index", "eftotlt", label="(2) All"),
        column(e[e[sel] == 0], "l_eftotlt", "test_index", "eftotlt", label="(3) Less selective"),
        column(e[e[sel] == 1], "l_eftotlt", "test_index", "eftotlt", label="(4) More selective"),
        column(race, white[0], "test_index", white[1], label="(5) White"),
        column(race, nonwhite[0], "test_index", nonwhite[1], label="(6) Non-white"),
        column(e[e.shrinking_state == 1], "l_eftotlt", "test_index", "eftotlt", label="(7) Shrinking state"),
        column(e[e.shrinking_state == 0], "l_eftotlt", "test_index", "eftotlt", label="(8) Growing state"),
    ])


def table5():
    """composite graduations revised.do"""
    g = graduation_sample()
    late = g[g.year >= 2012]
    x = "test_index_lag"
    return table([
        column(g, "l_ctotalt", x, "ctotalt", controls=[], label="(1) All, no controls"),
        column(g, "l_ctotalt", x, "ctotalt", label="(2) All"),
        column(g[g.selective_430 == 0], "l_ctotalt", x, "ctotalt", label="(3) Less selective"),
        column(g[g.selective_430 == 1], "l_ctotalt", x, "ctotalt", label="(4) More selective"),
        column(late, "l_c_white_asian", x, "c_white_asian", label="(5) White"),
        # Published: non-white count not floored at zero (N 4,309).
        column(late, "l_c_urm" if FINAL_CODE else "l_c_urm_unfloored", x, "c_urm", label="(6) Non-white"),
        column(g[g.shrinking_state == 1], "l_ctotalt", x, "ctotalt", label="(7) Shrinking state"),
        column(g[g.shrinking_state == 0], "l_ctotalt", x, "ctotalt", label="(8) Growing state"),
    ])


def alt_tdi_sample(panel, measure):
    """Panel with an alternative TDI (test by test regressions.do). Returns the
    frame and the name of the treatment column."""
    d = load_analysis(f"{panel}_panel")
    if measure == "ets_min":
        col = "test_index_noncomposite"
    else:
        src = load("tdi_binding") if measure == "binding" else \
            load("tdi_by_subject").query("subject == @measure")
        d = d.drop(columns="test_index").merge(src[["State", "year", "z_score_composite"]],
                                               on=["State", "year"], how="left")
        col = "z_score_composite"
    if panel == "enrollment":
        rules = "enrollment_ets_min" if measure == "ets_min" else "enrollment_subject"
    else:
        rules = f"graduation_{measure}"
    d = apply_rules(d, rules, col=col, lag=panel == "graduation")
    return d[d.State.isin(MAIN_STATES)], col


def table6():
    cols = []
    for panel, y, level in [("enrollment", "l_eftotlt", "eftotlt"), ("graduation", "l_ctotalt", "ctotalt")]:
        for m, lab in [("math", "Math"), ("read", "Reading"), ("write", "Writing"),
                       ("binding", "Binding test"), ("ets_min", "ETS min scores")]:
            d, col = alt_tdi_sample(panel, m)
            x = f"{col}_lag" if panel == "graduation" else col
            cols.append(column(d, y, x, level, label=f"{panel.title()}: {lab}"))
    return table(cols)


def table7():
    """title_II_completers.do: program and year FE, state controls only.
    Enrollments use the contemporaneous TDI, completers the lagged TDI."""
    t = load_analysis("title_ii_panel")
    trad, alt = t[t.programtype == "Traditional"], t[t.programtype == "Alternative"]
    kw = dict(controls=STATE_CONTROLS, unit="program")
    cols = []
    for panel, x, time, outcomes in [
        ("Enrollments", "test_index", "ipeds_enrollment_year",
         ("log_enrollment", "log_white_enrollment", "log_nonwhite_enrollment", "totalenrollment")),
        ("Graduations", "test_index_lag", "ipeds_completion_year",
         ("log_completerscurrent", "log_whitecompleters", "log_nonwhite_completers", "completerscurrent")),
    ]:
        tot, white, nonwhite, level = outcomes
        for lab, d, y in [("(1) All", trad, tot),
                          ("(2) Shrinking state", trad[trad.shrinking_state == 1], tot),
                          ("(3) Growing state", trad[trad.shrinking_state == 0], tot),
                          ("(4) White", trad, white), ("(5) Non-white", trad, nonwhite),
                          ("(6) Alternative", alt, tot)]:
            cols.append(column(d, y, x, level, time=time, label=f"{panel}: {lab}", **kw))
    return table(cols)


def tableA1():
    """robustness check optional states.do"""
    e = enrollment_sample(states=BUILD_STATES)
    g = graduation_sample(states=BUILD_STATES)
    samples = [("(1) Main sample", MAIN_STATES), ("(2) Include ND", MAIN_STATES + ["ND"]),
               ("(3) Include TN", MAIN_STATES + ["TN"]),
               ("(4) Exclude LA", [s for s in MAIN_STATES if s != "LA"])]
    cols = []
    for lab, states in samples:
        cols.append(column(e[e.State.isin(states)], "l_eftotlt", "test_index", "eftotlt",
                           label=f"Enrollments: {lab}"))
    # (5) Drops the post-reform years in which ME, SC and PA changed their
    # passing scores (2018 in the enrollment panel, 2020 in the graduation panel).
    fixes = e.State.isin(["ME", "SC", "PA"]) & (e.year >= 2018)
    cols.append(column(e[e.State.isin(MAIN_STATES) & ~fixes], "l_eftotlt", "test_index", "eftotlt",
                       label="Enrollments: (5) Fixes ME, SC, PA"))
    for lab, states in samples:
        cols.append(column(g[g.State.isin(states)], "l_ctotalt", "test_index_lag", "ctotalt",
                           label=f"Graduations: {lab}"))
    fixes = g.State.isin(["ME", "SC", "PA"]) & (g.year >= 2020)
    cols.append(column(g[g.State.isin(MAIN_STATES) & ~fixes], "l_ctotalt", "test_index_lag", "ctotalt",
                       label="Graduations: (5) Fixes ME, SC, PA"))
    return table(cols)


def tableA2():
    """Event studies behind Figures 3 and 4 (published: uncorrected TDI)."""
    tdi = "tdi_composite" if FINAL_CODE else UNCORRECTED
    enr = event_study(enrollment_sample(tdi=tdi), "l_eftotlt", range(2008, 2019, 2),
                      ALL_CONTROLS, reps=REPS)
    grad = event_study(graduation_sample(tdi=tdi), "l_ctotalt", range(2009, 2021),
                       ALL_CONTROLS, reps=REPS)
    t = pd.concat({"Enrollments": enr, "Graduations": grad}, axis=1).sort_index()
    t.index = t.index.astype(str)
    t.loc["Observations"] = [enr.attrs["n"], np.nan, grad.attrs["n"], np.nan]
    return t


TABLES_ = {"table2": table2, "table3": table3, "table4": table4, "table5": table5,
           "table6": table6, "table7": table7, "tableA1": tableA1, "tableA2": tableA2}


def to_markdown(name, t):
    t = t.copy()
    if name in ("table4", "table5", "table6", "table7", "tableA1"):
        t = t.T
        t["TDI"] = [f"{c:.3f}" + (f" ({s:.3f})" if pd.notna(s) else "") for c, s in zip(t.TDI, t.SE)]
        t = t.drop(columns="SE")
        for c in ("Observations", "Units"):
            t[c] = t[c].map("{:,.0f}".format)
        for c in ("Mean (levels)", "Average effect"):
            t[c] = t[c].map("{:.2f}".format)
    return f"## {name}\n\n" + t.to_markdown(floatfmt=".3f") + "\n"


def main(only=None):
    global SUFFIX
    SUFFIX = "_final_code" if FINAL_CODE else ""
    md = []
    for name, fn in TABLES_.items():
        if only and name not in only:
            continue
        t = fn()
        t.to_csv(TABLES / f"{name}{SUFFIX}.csv")
        md.append(to_markdown(name, t))
        print(f"06_tables: {name} done")
    if not only:
        (TABLES / f"tables{SUFFIX}.md").write_text(
            "# Replicated tables\n\nGenerated by `code/06_tables.py` "
            f"({REPS} bootstrap replications"
            f"{'; final do-file specifications' if FINAL_CODE else ''}).\n\n" + "\n".join(md))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=BOOT_REPS)
    ap.add_argument("--final-code", action="store_true")
    ap.add_argument("tables", nargs="*", help="subset, e.g. table4 table5")
    a = ap.parse_args()
    REPS, FINAL_CODE = a.reps, a.final_code
    np.seterr(all="ignore")
    main(a.tables)
