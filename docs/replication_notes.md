# Replication notes

## What was verified

**Datasets.** Each intermediate dataset was compared cell by cell with the
authors' originals (`JHR R and R/data/...`):

- IPEDS extracts and university controls;
- state controls (match within float32 rounding);
- composite, subject and binding TDI;
- enrollment and graduation panels (3,201 and 6,384 rows);
- placebo outcomes;
- the state-year treatment file;
- the Title II program file (12,326 rows);
- teacher-shortage counts.

All of them match.

**Regressions.** Each regression was compared with the published table and
with the authors' saved Stata output (`JHR R and R/results/`). Point estimates
and Ns match exactly except where noted below. Standard errors come from a
state-level pairs cluster bootstrap (1,000 draws, seed 12345). They differ
slightly from the published ones because Stata's random-number stream cannot
be reproduced.

## The published tables mix two versions of the code

Late in the revision, the HI and NH PPST effective minimum scores were
corrected in `create composite treatment data.do`. That correction raised HI's
ΔTDI from 0.87 to 1.10 and NH's from 0.75 to 0.94. Some published outputs were
estimated before the correction; the rest after it. `03_build_treatment.py`
builds both versions: `tdi_composite` (corrected) and
`tdi_composite_uncorrected`.

| Output | TDI version in the published paper | Other differences from the final do-file |
|---|---|---|
| Table 4 | uncorrected | SAT cut 430 (the final do-file uses 440). White = `log(efwhitt+1)`; non-white = `log(eftotlt−efwhitt+1)`. All years (the final do-file uses white+Asian vs URM, 2012+) |
| Table 5 | corrected | Col 6: the non-white count is not floored at zero (published N 4,309) |
| Table 6, A1, Figures 5–7 | corrected | — |
| Table A2, Figures 3–4 | uncorrected | — |
| Table 7, Figure A2 (Title II) | uncorrected (the Title II file was assembled before the correction) | — |

The default run (`run_all.py`) reproduces the published numbers.
`--final-code` runs every table as the final do-files specify, using the
corrected TDI. It writes `output/tables/*_final_code.csv`.

Effect of the differences (point estimates):

| | Published | Final code |
|---|---|---|
| Table 4 (2) All | −0.158 | −0.145 |
| Table 4 (3) / (4) Less / more selective | −0.267 (N 1,313) / −0.075 (N 1,583) | −0.209 (N 1,538) / −0.061 (N 1,358) |
| Table 4 (5) / (6) White / non-white | −0.311 / −0.097 (N 2,896) | −0.137 / −0.037 (N 1,920) |
| Table 4 (7) / (8) Shrinking / growing | −0.162 / −0.116 | −0.145 / −0.138 |
| Table 5 (6) Non-white | −0.183 (N 4,309; published −0.19) | −0.176 (N 4,325) |
| Table A2, graduations 2019 | −0.389 | −0.382 |

## Remaining published-vs-code differences

- **Table 5, col 6:** the published N (4,309) is reproduced, but the coefficient
  is −0.183, not −0.19.
- **Table 6, Panel B, binding test:** published −0.29; the code (and the
  authors' saved output) gives −0.20. The −0.29 came from an earlier, weighted
  run.
- **Table 6, Panel A, ETS minimum:** N is 2,896. The paper prints 2,880, the N
  of the other columns.
- **Table A2:** the graduation N is 5,780, which is also what the authors' Stata
  output reports. The paper prints 5,784.
- **Table A1, col 1, enrollments:** published −0.16 is copied from Table 4. Run
  alongside cols 2–5, the code gives −0.145.
- **Table 3, NC row:** the published row (173/176/173, TDI −0.52, ΔTDI 0.11) does
  not match the passing scores used in every regression (170/173/170, TDI −1.10,
  ΔTDI 0.69). The published "Average" row (ΔTDI 0.41) uses the printed NC row;
  the regression sample's average is 0.43. The MS raw scores in Table 3 are also
  inconsistent with its z-scores. The z-scores and TDI shown match the data.
- **Table 2:** descriptive statistics are close but not identical. The published
  table appears to come from an earlier sample.
- **Table 7, "Number of programs":** the code gives 667 programs in the
  Traditional sample; the paper prints 847.
- **Table 1** is documentary (state adoption dates and requirements) and is not
  generated.

## Original-code quirks kept on purpose

These are reproduced because they affect the published numbers.

- **Literal Stata semantics.** `replace x = x[_n-1] if …` cascades in the current
  sort order. `egen … if` drops are row-level. `collapse (sum)` treats missing
  as zero. `merge` keeps unmatched master rows.
- **TDI patches differ by script.** Every script handles CT/AR/DE 2018 and the
  SC and CT post-2017 overrides in its own way. Each do-file's sequence is
  encoded in `panels.RULES`.
- **Two SAT selectivity cuts.** The graduation scripts split at 430; the final
  enrollment script splits at 440.
- **Enrollment controls.** `enrollment_total` is first-time full-time freshmen
  (EF-A level 24), as in the control file the authors used. The archived
  cleaning do-file reads level 1, all students.
- **Title II combining.** Programs are combined by name across program types.
  Program FE are by name, so a few same-named programs in two states share one
  FE.
- **Title II enrollment regressions.** They use the TDI of the completion year
  and FE for the enrollment year.
