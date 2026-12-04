"""Central configuration: paths, sample definitions, variable lists, raw-file map.

Every hard-coded choice in the pipeline lives here so that the build and
analysis scripts never duplicate a constant.
"""
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RAW_IPEDS = RAW / "ipeds"                     # downloaded by 00_download_ipeds.py (gitignored)
INTERMEDIATE = ROOT / "data" / "intermediate" # rebuilt by 01-05 (gitignored)
ANALYSIS = ROOT / "data" / "analysis"         # analysis-ready panels (gitignored)
TABLES = ROOT / "output" / "tables"
FIGURES = ROOT / "output" / "figures"

for _p in (RAW_IPEDS, INTERMEDIATE, ANALYSIS, TABLES, FIGURES):
    _p.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Sample
# ---------------------------------------------------------------------------
# 22 jurisdictions in the main sample (Table 1, "In Sample" = yes).
MAIN_STATES = [
    "AK", "AR", "CT", "DC", "DE", "HI", "LA", "MD", "ME", "MS", "NC",
    "NE", "NH", "NJ", "NV", "OR", "PA", "SC", "VA", "VT", "WI", "WV",
]
# Added back only in the Table A1 robustness columns.
ROBUSTNESS_STATES = ["ND", "TN"]
BUILD_STATES = MAIN_STATES + ROBUSTNESS_STATES

# Institutions dropped by hand in the original Stata build ("brute forcing the
# last universities that didn't match" between completions and enrollments).
DROP_UNITIDS = [221856, 186371, 233602, 233912, 216524,
                128902, 211440, 128780, 181428, 413723]

YEARS = list(range(2008, 2021))
EVEN_YEARS = [2008, 2010, 2012, 2014, 2016, 2018, 2020]
ENROLLMENT_YEARS = [2008, 2010, 2012, 2014, 2016, 2018]   # biennial EF-CIP panel
TREATMENT_YEAR = 2013                                      # Praxis Core roll-out
EVENT_REF_YEAR = 2012                                      # omitted event-study period

# Bachelor's (5) and master's (7) awards.
AWARD_LEVELS = [5, 7]

# Teacher-preparation CIP codes (Kraft et al. 2020, Appendix C), 6-digit ints.
TPP_CIP_RANGES = [
    (130101, 130101), (130201, 130299), (130301, 130301), (131001, 131099),
    (131201, 131299), (131301, 131399), (131401, 131499), (139999, 139999),
]

# Selectivity: 25th pct SAT verbal (2010) above the in-sample median, or, for
# ACT-only schools, 25th pct ACT composite >= 19.  The enrollment panel uses
# 440 and the graduation panel 430 -- exactly as in the original do-files
# ("selective2" vs "selective"), which reproduces the paper's sub-sample Ns.
SAT_CUTOFF_ENROLLMENT = 440
SAT_CUTOFF_GRADUATION = 430
ACT_CUTOFF = 19

# ---------------------------------------------------------------------------
# Treatment overrides applied at the regression stage (referee revisions)
# ---------------------------------------------------------------------------
# CT dropped Praxis Core as a requirement in Sept 2016 -> TDI missing after 2017.
CT_DROP_AFTER = 2017
# SC lowered math/writing scores in June 2017 (retroactive to Sept 2016).
SC_TDI_AFTER_2017 = -0.6576

# ---------------------------------------------------------------------------
# Controls (equation 1)
# ---------------------------------------------------------------------------
STATE_ECON = ["real_income", "unemployment_rate"]
STATE_POLICY = [
    "passevals", "implementevals", "eliminate_tenure", "increase_probationary_period",
    "weaken_bargaining", "eliminate_union_dues", "won_race_top", "common_core", "edtpa",
]
UNIV_CONTROLS = [
    "test_optional", "satpct2", "actpct2", "satvr25_2", "satvr75_2", "satmt25_2",
    "satmt75_2", "actcm25_2", "actcm75_2", "pell_percent2", "pell_amount2",
    "loan_percent2", "loan_average2", "enrollment_total2",
]
STATE_CONTROLS = STATE_ECON + STATE_POLICY
ALL_CONTROLS = STATE_CONTROLS + UNIV_CONTROLS

# CPI-U annual averages used to deflate ACS median household income to 2019 $.
CPI = {2008: 215.3, 2009: 214.5, 2010: 218.1, 2011: 224.9, 2012: 229.6,
       2013: 233.0, 2014: 236.7, 2015: 237.0, 2016: 240.0, 2017: 245.1,
       2018: 251.1, 2019: 255.7}
CPI_BASE_YEAR = 2019

# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------
BOOT_REPS = 1000
BOOT_SEED = 12345

# ---------------------------------------------------------------------------
# Raw IPEDS files: (zip on NCES, member csv used by the original build).
# The member choice (revised "_rv" vs. final) mirrors the files the authors
# used; 00_download_ipeds.py verifies each against its recorded MD5.
# ---------------------------------------------------------------------------
IPEDS_URL = "https://nces.ed.gov/ipeds/datacenter/data/{}_Data_Stata.zip"


def _rv(name, rv=True):
    """CSV member inside NCES's *_Data_Stata.zip (revised '_rv' or final)."""
    return f"{name.lower()}{'_rv' if rv else ''}_data_stata.csv"


IPEDS_FILES = {
    # Institutional directory (name, state, Carnegie).
    "hd": {y: (f"HD{y}", _rv(f"HD{y}", rv=False)) for y in YEARS},
    # Completions by 6-digit CIP x award level (teacher-prep graduates, placebos).
    "c": {y: (f"C{y}_A", _rv(f"C{y}_A", rv=(y != 2020))) for y in YEARS},
    # Completions used for the university-level control file (2020 revised).
    "c_controls": {y: (f"C{y}_A", _rv(f"C{y}_A")) for y in YEARS},
    # Fall enrollment by major field (CIP 13 = education); even years only.
    "efcp": {y: (f"EF{y}CP", _rv(f"EF{y}CP", rv=(y != 2020))) for y in EVEN_YEARS},
    # Fall enrollment totals (university size control).
    "efa": {y: (f"EF{y}A", _rv(f"EF{y}A", rv=(y != 2020))) for y in YEARS},
    # Admissions / test scores: in IC through 2013, ADM from 2014.
    "adm": {y: ((f"IC{y}", _rv(f"IC{y}", rv=(y != 2009))) if y <= 2013
                else (f"ADM{y}", _rv(f"ADM{y}", rv=(y != 2020)))) for y in YEARS},
    # Student financial aid; IPEDS year t = academic year (t-1)-(t).
    "sfa": {y: (f"SFA{str(y-1)[2:]}{str(y)[2:]}",
                _rv(f"SFA{str(y-1)[2:]}{str(y)[2:]}", rv=(y != 2020))) for y in YEARS},
}
