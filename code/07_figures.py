"""Figures 1-7, A2 and A3 (PNG plus the plotted coefficients as CSV).

    python 07_figures.py             # 1,000 bootstrap replications for the CIs
    python 07_figures.py --reps 0    # point estimates only (no CIs)
    python 07_figures.py --final-code  # Figures 3-4 with the corrected TDI

Specifications follow the original scripts: Figures 3-4 = Table A2
(composite {enrollment,graduations} revised.do); 5A-5C placebo_event_study.do;
6 state_license_regressions.do; 7 shortage_regerssions.do ("All States (log)");
A2 title_II_completers.do (Combined programs); 1, 2, A3 the R plot scripts.
"""
import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import load, load_analysis  # noqa: E402
from config import (ALL_CONTROLS, BOOT_REPS, BUILD_STATES, FIGURES,  # noqa: E402
                    MAIN_STATES, STATE_CONTROLS, TREATMENT_YEAR)
from estimation import event_study  # noqa: E402
from panels import enrollment_sample, graduation_sample  # noqa: E402

REPS = BOOT_REPS
FINAL_CODE = False
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                     "savefig.facecolor": "white", "axes.spines.top": False,
                     "axes.spines.right": False, "font.size": 10})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIGURES / f"{name}.png", dpi=200)
    plt.close(fig)


def plot_event_study(es, name, title, ylabel):
    es.to_csv(FIGURES / f"{name}.csv")
    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.axhline(0, color="black", lw=0.8)
    ax.axvline(TREATMENT_YEAR, color="grey", ls="--", lw=0.8)
    if es.se.notna().any():
        ax.errorbar(es.index, es.coef, yerr=1.96 * es.se, fmt="o", color="#1f4e79",
                    ecolor="#1f4e79", capsize=3, lw=1)
    else:
        ax.plot(es.index, es.coef, "o", color="#1f4e79")
    ax.set_xticks(es.index)
    ax.set_xlabel("Year")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.text(0.99, 0.02, f"N = {es.attrs['n']:,}", transform=ax.transAxes, ha="right", fontsize=8)
    save(fig, name)


def scatter(df, x, y, name, xlabel, ylabel):
    df.to_csv(FIGURES / f"{name}.csv", index=False)
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.scatter(df[x], df[y], color="#1f4e79", s=18)
    for _, r in df.iterrows():
        ax.annotate(r.State, (r[x], r[y]), fontsize=7, xytext=(3, 2), textcoords="offset points")
    b = np.polyfit(df[x], df[y], 1)
    grid = np.linspace(df[x].min(), df[x].max(), 50)
    ax.plot(grid, np.polyval(b, grid), color="#b2182b", lw=1)
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    save(fig, name)


def pct_change(panel, value, states):
    s = panel[panel.State.isin(states)].groupby(["State", "year"])[value].sum().unstack()
    treat = panel.groupby("State").continuous_treat.first()
    return pd.DataFrame({"State": s.index, "continuous_treat": treat[s.index].to_numpy(),
                         "pct_change": ((s[2016] - s[2012]) / s[2012] * 100).to_numpy()})


# ---------------------------------------------------------------------------
def figure1():
    """TDI by state, 2008-2018 (test index plot.R)."""
    t = load("tdi_composite")[["State", "year", "test_index"]]
    t = t[(t.State != "ND") & t.year.between(2008, 2018)].sort_values(["State", "year"])
    prev = t.groupby("State").test_index.shift(1)
    t["test_index"] = t.test_index.mask(t.State.isin(["CT", "AR", "DE"]) & (t.year == 2018), prev)
    t.loc[(t.State == "PA") & (t.year == 2016), "test_index"] = -0.543
    t.loc[(t.State == "SC") & (t.year == 2017), "test_index"] = -0.658
    t.loc[(t.State == "CT") & (t.year > 2017), "test_index"] = np.nan
    t.to_csv(FIGURES / "figure1.csv", index=False)
    fig, ax = plt.subplots(figsize=(7, 5))
    for st, d in t.groupby("State"):
        ax.plot(d.year, d.test_index, lw=1, alpha=0.8)
        last = d.dropna().iloc[-1]
        ax.annotate(st, (last.year, last.test_index), fontsize=7, xytext=(3, 0), textcoords="offset points")
    ax.axvline(TREATMENT_YEAR + 0.5, color="grey", ls="--", lw=0.8)
    ax.set_xlabel("Year")
    ax.set_ylabel("Test Difficulty Index")
    save(fig, "figure1")


def figure2():
    e, g = load_analysis("enrollment_panel"), load_analysis("graduation_panel")
    scatter(pct_change(e, "eftotlt", BUILD_STATES), "continuous_treat", "pct_change", "figure2a",
            "Change in Test Difficulty Index", "% change in education enrollments (2012-2016)")
    scatter(pct_change(g, "ctotalt", BUILD_STATES), "continuous_treat", "pct_change", "figure2b",
            "Change in Test Difficulty Index", "% change in teacher-prep graduates (2012-2016)")


def figures3_4():
    tdi = "tdi_composite" if FINAL_CODE else "tdi_composite_uncorrected"   # as published
    plot_event_study(event_study(enrollment_sample(tdi=tdi), "l_eftotlt", range(2008, 2019, 2),
                                 ALL_CONTROLS, reps=REPS),
                     "figure3", "Education major enrollments", "Coefficient (log enrollments)")
    plot_event_study(event_study(graduation_sample(tdi=tdi), "l_ctotalt", range(2009, 2021),
                                 ALL_CONTROLS, reps=REPS),
                     "figure4", "Teacher preparation program graduations", "Coefficient (log graduates)")


def figure5():
    e, g = enrollment_sample(), graduation_sample()
    plot_event_study(event_study(e, "l_non_ed_enrollment", range(2008, 2019, 2), ALL_CONTROLS, reps=REPS),
                     "figure5a", "Enrollment in non-education majors", "Coefficient (log enrollments)")
    plot_event_study(event_study(g, "l_all_other", range(2009, 2021), ALL_CONTROLS, reps=REPS),
                     "figure5b", "Non-education graduations", "Coefficient (log graduates)")
    plot_event_study(event_study(g, "l_nonkraft", range(2009, 2021), ALL_CONTROLS, reps=REPS),
                     "figure5c", "Other education graduations", "Coefficient (log graduates)")


def license_panel(fig):
    """The license data are not public (see README); skip its figures without them."""
    try:
        return load_analysis("license_panel")
    except FileNotFoundError:
        print(f"07_figures: {fig} skipped, no license panel")
        return None


def figure6():
    lic = license_panel("figure6")
    if lic is None:
        return
    plot_event_study(event_study(lic, "log_licenses", range(2010, 2020), STATE_CONTROLS,
                                 unit="statefips", cluster="statename", reps=REPS),
                     "figure6", "New teacher licenses", "Coefficient (log licenses)")


def figure7():
    s = load_analysis("shortage_panel")
    plot_event_study(event_study(s, "ln_shortages", range(2009, 2021), STATE_CONTROLS,
                                 unit="State", reps=REPS),
                     "figure7", "Teacher shortage areas", "Coefficient (log shortage areas)")


def figureA2():
    t = load_analysis("title_ii_panel")
    plot_event_study(event_study(t[t.programtype == "Combined"], "log_completerscurrent",
                                 range(2011, 2021), STATE_CONTROLS, unit="program",
                                 time="ipeds_completion_year", reps=REPS),
                     "figureA2", "Title II graduations", "Coefficient (log completers)")


def figureA3():
    lic = license_panel("figureA3")
    if lic is None:
        return
    scatter(pct_change(lic, "licenses", MAIN_STATES), "continuous_treat", "pct_change", "figureA3",
            "Change in Test Difficulty Index", "% change in new teacher licenses (2012-2016)")


FIGS = {"figure1": figure1, "figure2": figure2, "figures3_4": figures3_4, "figure5": figure5,
        "figure6": figure6, "figure7": figure7, "figureA2": figureA2, "figureA3": figureA3}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=BOOT_REPS)
    ap.add_argument("--final-code", action="store_true")
    ap.add_argument("figures", nargs="*")
    a = ap.parse_args()
    REPS, FINAL_CODE = a.reps, a.final_code
    for name, fn in FIGS.items():
        if not a.figures or name in a.figures:
            fn()
            print(f"07_figures: {name} done")
