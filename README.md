# Teacher Testing Standards and the New Teacher Pipeline — replication

Replication package for Law, Marks and Stern, "Teacher Testing Standards and
the New Teacher Pipeline", *Journal of Human Resources* (accepted 2026; NBER
WP 32117). Python scripts rebuild every analysis dataset from raw public files
and reproduce the paper's tables and figures. An R script adds robustness
checks with newer difference-in-differences methods (`output/extensions/`).

```bash
pip install -r requirements.txt
python run_all.py                # downloads IPEDS (311 MB), builds everything, ~5 min after download
python run_all.py --reps 0       # point estimates and Ns only, seconds
python run_all.py --final-code   # tables/figures as the final do-files specify (see Fidelity)
```

## Directory structure

```
teacher_licensing/
├── README.md                  this file
├── requirements.txt           Python dependencies
├── run_all.py                 runs code/00–07 in order
├── code/
│   ├── config.py              paths, state samples, constants
│   ├── common.py              I/O helpers
│   ├── panels.py              regression-stage TDI rules of each do-file, applied literally
│   ├── estimation.py          two-way FE OLS, reghdfe-style singleton dropping,
│   │                          state-level pairs cluster bootstrap (1,000 reps, seed 12345)
│   ├── 00_download_ipeds.py   download IPEDS and verify MD5s
│   ├── 01_build_ipeds.py      completions, enrollments, university controls
│   ├── 02_build_state_controls.py   income, unemployment, population, policy reforms
│   ├── 03_build_treatment.py  Test Difficulty Index (TDI) from Praxis passing scores
│   ├── 04_build_panels.py     university-year enrollment and graduation panels
│   ├── 05_build_state_panels.py     Title II programs, licenses, teacher shortages
│   ├── 06_tables.py           Tables 2–7, A1, A2
│   ├── 07_figures.py          Figures 1–7, A2, A3
│   └── 08_contdid.R           extensions: continuous DiD, levels, PPML (R)
├── data/
│   ├── raw/                   committed inputs (see Data sources)
│   │   ├── ipeds/             downloaded by 00 (git-ignored)
│   │   ├── ipeds_md5.json     checksums of the IPEDS files the authors used
│   │   ├── licenses/          Kraft & Lyon license counts (not committed; see Data sources)
│   │   └── ets/ census/ bls/ policy/ shortages/ title_ii/
│   ├── intermediate/          built by 01–03 (git-ignored)
│   └── analysis/              panels built by 04–05 (git-ignored)
├── output/
│   ├── tables/                one CSV per table and tables.md (all tables);
│   │                          *_final_code.* with --final-code
│   ├── figures/               figureN.png plus the plotted values as figureN.csv
│   └── extensions/            continuous DiD, levels and PPML results
│       ├── README.md          summary of the extensions (start here)
│       ├── log_outcome/       outcome log(count + 1), as in the paper
│       └── levels_outcome/    outcome as the count itself
├── docs/
│   └── replication_notes.md   what was verified, published-vs-code differences, quirks
└── tools/
    └── stage_raw_inputs.py    one-time provenance script for the committed raw files
```

## Pipeline

| Script | Does | Output |
|---|---|---|
| `00_download_ipeds.py` | Downloads 72 NCES IPEDS `*_Data_Stata.zip` files and verifies each member's MD5 against `data/raw/ipeds_md5.json` (byte-identical to the files the authors used) | `data/raw/ipeds/` |
| `01_build_ipeds.py` | Teacher-prep (Kraft CIP list) BA+MA completions, other-education and non-education completions, education-major fall enrollment (EF-CIP), university controls (directory, admissions, enrollment, aid) | `data/intermediate/ipeds_*.parquet` |
| `02_build_state_controls.py` | Real median income (ACS-1, 2019 $), unemployment (BLS LAUS), 5–17 population change 2008–18, education-policy reform indicators | `state_controls.parquet` |
| `03_build_treatment.py` | Test Difficulty Index from Praxis passing scores: composite TDI (corrected and pre-correction), subject-specific and binding-test TDI | `tdi_*.parquet` |
| `04_build_panels.py` | University-year panels: enrollments (biennial 2008–18) and graduates (2009–20), sample screens, outcomes, selectivity, placebo outcomes | `data/analysis/{enrollment,graduation}_panel.parquet` |
| `05_build_state_panels.py` | Title II program panel, state license panel, teacher-shortage panel | `data/analysis/{title_ii,license,shortage}_panel.parquet` |
| `06_tables.py` | Tables 2–7, A1, A2 | `output/tables/` |
| `07_figures.py` | Figures 1–7, A2, A3 | `output/figures/` |
| `08_contdid.R` | Extensions (R, run separately) | `output/extensions/` |

## Outputs

**Tables** (`output/tables/`; `tables.md` shows them all):

| File | Content |
|---|---|
| `table2` | Summary statistics, by university selectivity |
| `table3` | Praxis passing scores, TDI and ΔTDI by state |
| `table4` | Education-major enrollments: main result and heterogeneity (selectivity, race, growth) |
| `table5` | Teacher-prep graduates: main result and heterogeneity |
| `table6` | Subject-specific and binding-test TDI |
| `table7` | Title II program completers |
| `tableA1` | Robustness to the state sample: adding ND or TN, dropping LA, passing-score fixes |
| `tableA2` | Event-study coefficients behind Figures 3–4 |

**Figures** (`output/figures/`):

| File | Content |
|---|---|
| `figure1` | Test Difficulty Index by state and year |
| `figure2a`, `figure2b` | Change in enrollments / graduates against ΔTDI, by state |
| `figure3`, `figure4` | Event studies: education-major enrollments, teacher-prep graduates |
| `figure5a`–`figure5c` | Placebo event studies: non-education enrollments, non-education graduates, other education graduates |
| `figure6` | Event study: new teacher licenses |
| `figure7` | Event study: teacher shortage areas |
| `figureA2` | Event study: Title II completers |
| `figureA3` | Change in licenses against ΔTDI, by state |

## Data sources (`data/raw/`)

| File | Source |
|---|---|
| `ipeds/` (downloaded) | NCES IPEDS: HD, C (completions), EF-A, EF-CP, IC/ADM, SFA, 2008–2020 |
| `ets/praxis_passing_scores.csv` | State Praxis PPST / Core passing scores and national means/SDs, hand-collected from ETS and state DOE sites |
| `census/acs1_state_2008_2019.csv.gz` | ACS 1-year state estimates (median household income, population by age) |
| `bls/la.data.2.AllStatesU.txt.gz` | BLS Local Area Unemployment Statistics |
| `policy/kraft_state_reforms.csv` | Reform timing from Kraft, Papay & Chi (2020); edTPA adoption (Chung & Zou 2023) |
| `licenses/kraft_lyon_state_licenses.csv` | New teacher licenses by state-year (Kraft & Lyon 2024). **Not in the repository**: it was shared privately, so request it from those authors. Without it, the pipeline skips Figures 6 and A3 and the committed versions remain. |
| `shortages/ViewTSAReport*.xlsx` | Teacher Shortage Area reports, tsa.ed.gov |
| `title_ii/title_ii_program_sheets.csv.gz` | Title II HEA reports, "Program" sheet of each AllStates workbook, 2012–2022 |

`tools/stage_raw_inputs.py` documents how each committed raw file was extracted
from the authors' original project folder (format conversion only).

## Fidelity

Every intermediate dataset was checked against the authors' originals, and
every regression against both the published tables and the authors' saved
Stata output. Point estimates and Ns are reproduced exactly; bootstrap
standard errors differ slightly because Stata's random-number stream cannot be
reproduced. The published tables were not all produced by the same version of
the code. `docs/replication_notes.md` lists the differences, the switch that
reproduces each version (`--final-code`), and the original-code quirks that are
kept on purpose.

## Extensions

`code/08_contdid.R` re-estimates the main enrollment and graduation results
three ways:

- the continuous-treatment DiD of Callaway, Goodman-Bacon & Sant'Anna (R
  package [`contdid`](https://bcallaway11.github.io/contdid/));
- with the outcome in levels instead of log(count + 1);
- with Poisson (PPML) TWFE on the count.

The graduate decline holds up: about −11% against near-zero-change states
under `contdid`, and about −24% per SD under PPML. The per-SD dose-response
is not precisely identified. Run after `run_all.py`:

```bash
Rscript -e 'install.packages(c("contdid", "arrow", "fixest", "ggplot2"))'
Rscript code/08_contdid.R          # log outcome
Rscript code/08_contdid.R levels   # outcome in levels
```

Design, results and how to read every figure: `output/extensions/README.md`.
