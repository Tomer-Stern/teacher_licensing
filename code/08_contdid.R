# Extension: continuous-treatment difference-in-differences
# (Callaway, Goodman-Bacon & Sant'Anna; R package `contdid`).
#
# Design
#   * Dose = state Delta TDI (2014 Praxis Core minus 2013 PPST). Every state in
#     the sample changed its standard, so there is no untreated group. States
#     with a near-zero change serve as the comparison group (dose set to 0):
#     main spec Delta TDI <= 0.12 (VA, AK, WI, DE, NJ); robustness <= 0.22
#     (adds SC). LA (negative dose) is dropped.
#   * Timing: enrollments treated from 2014; graduations from 2015 (the paper
#     uses a one-year-lagged TDI for graduations).
#   * CT is dropped (the paper drops CT after 2017 and contdid needs a balanced
#     panel); only universities observed in every year are kept.
#   * Outcome: log(count + 1), as in the paper, or the count itself with
#     `levels`. Both use the same sample.
#   * contdid does not yet support covariates, so no controls enter. TWFE of
#     the outcome on dose x post is reported on the same sample, with and
#     without the paper's controls.
#   * PPML (Poisson) TWFE on the count, with and without controls, in both
#     versions: proportional effects without log(y + 1).
#   * Inference: the paper's state-level pairs cluster bootstrap, applied to
#     every estimator in this script (contdid's own clustered multiplier
#     bootstrap gave implausibly small SEs with 20 states).
#
# Run from the repo root after the Python build (data/analysis/ must exist):
#   Rscript code/08_contdid.R            # 999 bootstrap draws
#   Rscript code/08_contdid.R 0          # point estimates only
#   Rscript code/08_contdid.R plot       # redraw figures and README from the saved CSV
#   Rscript code/08_contdid.R levels     # outcome in levels (any of the above + levels)
# Output: output/extensions/log_outcome/ and output/extensions/levels_outcome/

suppressPackageStartupMessages({
  library(arrow); library(contdid); library(fixest); library(parallel); library(ggplot2)
})

args <- commandArgs(trailingOnly = TRUE)
setFixest_notes(FALSE)
PLOT_ONLY <- "plot" %in% args
LEVELS <- "levels" %in% args
num <- suppressWarnings(as.integer(args))
B <- if (any(!is.na(num))) num[!is.na(num)][1] else 999L
SEED <- 12345L
CORES <- max(1L, detectCores() - 2L)
OUT <- file.path("output/extensions", if (LEVELS) "levels_outcome" else "log_outcome")
dir.create(OUT, recursive = TRUE, showWarnings = FALSE)

MAIN_STATES <- c("AK", "AR", "CT", "DC", "DE", "HI", "LA", "MD", "ME", "MS", "NC", "NE",
                 "NH", "NJ", "NV", "OR", "PA", "SC", "VA", "VT", "WI", "WV")
CONTROLS <- c("real_income", "unemployment_rate", "passevals", "implementevals",
              "eliminate_tenure", "increase_probationary_period", "weaken_bargaining",
              "eliminate_union_dues", "won_race_top", "common_core", "edtpa",
              "test_optional", "satpct2", "actpct2", "satvr25_2", "satvr75_2", "satmt25_2",
              "satmt75_2", "actcm25_2", "actcm75_2", "pell_percent2", "pell_amount2",
              "loan_percent2", "loan_average2", "enrollment_total2")
SPECS <- list(
  enrollment = list(file = "enrollment_panel", y = "l_eftotlt", y_level = "eftotlt", g = 2014L),
  graduation = list(file = "graduation_panel", y = "l_ctotalt", y_level = "ctotalt", g = 2015L)
)
CUTOFFS <- c(main = 0.12, robust = 0.22)

# ---------------------------------------------------------------------------
build_sample <- function(spec, cutoff) {
  d <- as.data.frame(read_parquet(file.path("data/analysis", paste0(spec$file, ".parquet"))))
  d <- d[d$State %in% setdiff(MAIN_STATES, c("CT", "LA")) & !is.na(d[[spec$y]]), ]
  d <- d[complete.cases(d[, CONTROLS]), ]
  n_years <- length(unique(d$year))
  d <- d[d$unitid %in% names(which(table(d$unitid) == n_years)), ]       # balanced
  ctrl <- d$continuous_treat <= cutoff
  d$dose <- ifelse(ctrl, 0, d$continuous_treat)
  d$g <- ifelse(ctrl, 0L, spec$g)
  d$post_dose <- d$dose * (d$year >= spec$g)
  d$y <- d[[if (LEVELS) spec$y_level else spec$y]]   # sample fixed by the log outcome
  d$y_count <- d[[spec$y_level]]                      # PPML outcome in both versions
  d[order(d$unitid, d$year), ]
}

estimate <- function(d, dvals) {
  common <- list(yname = "y", dname = "dose", gname = "g", tname = "year", idname = "unitid",
                 data = d, control_group = "nevertreated", biters = 100)
  # contdid always runs its own multiplier bootstrap; it is not used here.
  run <- function(...) suppressWarnings(do.call(cont_did, c(common, list(...))))
  dose <- run(target_parameter = "level", aggregation = "dose", dvals = dvals)
  es <- lapply(c(level = "level", slope = "slope"), function(tp)
    run(target_parameter = tp, aggregation = "eventstudy", base_period = "universal")$event_study)
  tw <- feols(y ~ post_dose | unitid + year, d)
  twc <- feols(as.formula(paste("y ~ post_dose +", paste(CONTROLS, collapse = "+"),
                                "| unitid + year")), d)
  # Poisson PML on the count: proportional effects without log(y + 1).
  pp <- fepois(y_count ~ post_dose | unitid + year, d)
  ppc <- fepois(as.formula(paste("y_count ~ post_dose +", paste(CONTROLS, collapse = "+"),
                                 "| unitid + year")), d)
  c(overall_att = dose$overall_att, overall_acrt = dose$overall_acrt,
    twfe = unname(coef(tw)["post_dose"]), twfe_controls = unname(coef(twc)["post_dose"]),
    ppml = unname(coef(pp)["post_dose"]), ppml_controls = unname(coef(ppc)["post_dose"]),
    setNames(dose$att.d, paste0("att_d_", seq_along(dvals))),
    setNames(dose$acrt.d, paste0("acrt_d_", seq_along(dvals))),
    setNames(es$level$att.egt, paste0("es_level_", es$level$egt)),
    setNames(es$slope$att.egt, paste0("es_slope_", es$slope$egt)))
}

draw <- function(d, b) {
  # Resample states with replacement; copies of a state get distinct unit ids.
  set.seed(SEED + b)
  states <- unique(d$State)
  pick <- sample(states, length(states), replace = TRUE)
  db <- do.call(rbind, lapply(seq_along(pick), function(k) {
    x <- d[d$State == pick[k], ]
    x$unitid <- x$unitid * 100 + k
    x
  }))
  if (!any(db$g == 0) || length(unique(db$State[db$g > 0])) < 2) return(NULL)
  tryCatch(estimate(db, DVALS), error = function(e) NULL)
}

if (PLOT_ONLY) {
  res <- read.csv(file.path(OUT, "contdid_all_estimates.csv"))
} else {
  results <- list()
  for (sp in names(SPECS)) for (cn in names(CUTOFFS)) {
    spec <- SPECS[[sp]]; d <- build_sample(spec, CUTOFFS[[cn]])
    treated <- d$dose[d$g > 0]
    DVALS <- seq(min(treated), max(treated), length.out = 40)
    est <- estimate(d, DVALS)
    boot <- if (B > 0) {
      draws <- mclapply(seq_len(B), function(b) draw(d, b), mc.cores = CORES)
      do.call(rbind, Filter(Negate(is.null), draws))
    } else NULL
    se <- if (is.null(boot)) rep(NA_real_, length(est)) else apply(boot[, names(est)], 2, sd, na.rm = TRUE)
    lo <- if (is.null(boot)) rep(NA_real_, length(est)) else apply(boot[, names(est)], 2, quantile, 0.025, na.rm = TRUE)
    hi <- if (is.null(boot)) rep(NA_real_, length(est)) else apply(boot[, names(est)], 2, quantile, 0.975, na.rm = TRUE)
    tab <- data.frame(term = names(est), estimate = est, se = se, ci_low = lo, ci_high = hi,
                      row.names = NULL)
    tab$dose <- NA_real_
    i <- grepl("^att_d_|^acrt_d_", tab$term)
    tab$dose[i] <- DVALS[as.integer(sub(".*_", "", tab$term[i]))]
    tab$spec <- sp; tab$cutoff <- cn
    tab$n_obs <- nrow(d); tab$n_units <- length(unique(d$unitid))
    tab$n_control_states <- length(unique(d$State[d$g == 0]))
    tab$n_treated_states <- length(unique(d$State[d$g > 0]))
    tab$boot_draws <- if (is.null(boot)) 0L else nrow(boot)
    tab$ymean_treated_pre <- mean(d$y[d$g > 0 & d$year < spec$g])
    results[[paste(sp, cn)]] <- tab
    cat(sprintf("%s / %s: N=%d units=%d | ATT %.3f (%.3f) ACRT %.3f (%.3f) TWFE %.3f (%.3f) TWFE+controls %.3f (%.3f) PPML %.3f (%.3f) PPML+controls %.3f (%.3f)\n",
                sp, cn, nrow(d), length(unique(d$unitid)), est["overall_att"], se[1],
                est["overall_acrt"], se[2], est["twfe"], se[3], est["twfe_controls"], se[4],
                est["ppml"], se[5], est["ppml_controls"], se[6]))
  }
  res <- do.call(rbind, results)
  write.csv(res, file.path(OUT, "contdid_all_estimates.csv"), row.names = FALSE)
}

# ---------------------------------------------------------------------------
# Figures (main cutoff), one per file in the style of code/07_figures.py.
# Built from `res`, so `Rscript code/08_contdid.R plot` redraws them from the
# saved CSV without re-estimating. Intervals: 95% bootstrap percentiles.
NAVY <- "#1f4e79"; RED <- "#b2182b"
theme_set(theme_classic(base_size = 10) +
          theme(plot.background = element_rect(fill = "white", color = NA),
                panel.background = element_rect(fill = "white", color = NA),
                plot.title = element_text(hjust = 0.5, size = 11),
                axis.text = element_text(colour = "black"),
                legend.position = "inside", legend.position.inside = c(0.98, 0.98),
                legend.justification = c(1, 1), legend.background = element_blank()))
m <- res[res$cutoff == "main", ]
OUTCOME <- c(enrollment = "education enrollments", graduation = "teacher-prep graduates")
YLAB <- if (LEVELS) c(enrollment = "enrollments per university", graduation = "graduates per university") else
  c(enrollment = "log enrollments", graduation = "log graduates")
FILE_OUTCOME <- c(enrollment = "education_enrollments", graduation = "teacher_prep_graduates")
n_label <- function(sp) annotate("text", x = Inf, y = -Inf, hjust = 1.05, vjust = -0.8, size = 2.7,
                                 label = sprintf("N = %s", format(m$n_obs[m$spec == sp][1], big.mark = ",")))
save_fig <- function(p, name) ggsave(file.path(OUT, paste0(name, ".png")), p, width = 6.5, height = 4,
                                     dpi = 200, bg = "white")

for (sp in names(SPECS)) {
  g <- SPECS[[sp]]$g
  for (param in c("level", "slope")) {
    e <- m[m$spec == sp & grepl(paste0("^es_", param, "_"), m$term), ]
    e$year <- g + as.integer(sub(".*_", "", e$term))
    p <- ggplot(e, aes(year, estimate)) +
      geom_hline(yintercept = 0, linewidth = 0.4) +
      geom_vline(xintercept = g - 0.5, colour = "grey50", linetype = "dashed", linewidth = 0.4) +
      geom_errorbar(aes(ymin = ci_low, ymax = ci_high), data = e[e$se > 0, ],
                    width = 0.2, colour = NAVY, linewidth = 0.45) +
      geom_point(colour = NAVY, size = 2.2) +
      scale_x_continuous(breaks = e$year) +
      scale_y_continuous(expand = expansion(mult = c(0.1, 0.05))) +
      n_label(sp) +
      labs(x = "Year",
           title = sprintf("%s: %s", if (param == "level") "ATT" else "ACRT", OUTCOME[[sp]]),
           y = sprintf("%s (%s)", if (param == "level") "ATT" else "ACRT per SD", YLAB[[sp]]))
    save_fig(p, sprintf("contdid_%s_effect_by_year_%s", param, FILE_OUTCOME[[sp]]))
  }
}

# y-range: the curves plus the bands between the second-lowest and second-highest
# treated doses (the bands at the very ends rest on one state and are clipped).
ylims <- function(a, lines, doses) {
  inner <- a$dose >= sort(doses)[2] & a$dose <= sort(doses, decreasing = TRUE)[2]
  r <- range(0, lines, a$ci_low[inner], a$ci_high[inner], na.rm = TRUE)
  r + c(-0.08, 0.05) * diff(r)
}
for (sp in names(SPECS)) {
  d <- build_sample(SPECS[[sp]], CUTOFFS[["main"]])
  s <- unique(d[d$g > 0, c("State", "dose")])
  tw <- m$estimate[m$spec == sp & m$term == "twfe"]
  for (param in c("level", "slope")) {
    a <- m[m$spec == sp & grepl(if (param == "level") "^att_d_" else "^acrt_d_", m$term), ]
    lines <- rbind(data.frame(dose = a$dose, estimate = a$estimate, fit = "contdid"),
                   data.frame(dose = a$dose, estimate = if (param == "level") tw * a$dose else tw,
                              fit = "TWFE, linear in dose"))
    p <- ggplot(a, aes(dose, estimate)) +
      geom_hline(yintercept = 0, linewidth = 0.4) +
      geom_ribbon(aes(ymin = ci_low, ymax = ci_high), fill = NAVY, alpha = 0.15) +
      geom_line(aes(colour = fit, linetype = fit), data = lines, linewidth = 0.8) +
      geom_rug(aes(x = dose), data = s, inherit.aes = FALSE, sides = "b",
               length = unit(0.025, "npc")) +  # treated states' doses
      scale_colour_manual(NULL, values = c(contdid = NAVY, `TWFE, linear in dose` = RED)) +
      scale_linetype_manual(NULL, values = c(contdid = "solid", `TWFE, linear in dose` = "dashed")) +
      coord_cartesian(ylim = ylims(a, lines$estimate, s$dose)) +
      n_label(sp) +
      labs(x = "ΔTDI (dose)",
           title = sprintf("%s: %s", if (param == "level") "ATT(d)" else "ACRT(d)", OUTCOME[[sp]]),
           y = sprintf("%s (%s)", if (param == "level") "ATT(d)" else "ACRT(d) per SD", YLAB[[sp]]))
    save_fig(p, sprintf("contdid_%s_effect_by_dose_%s", param, FILE_OUTCOME[[sp]]))
  }
}
# ---------------------------------------------------------------------------
# Guide to the output folder (generated, so its numbers stay current).
FMT <- if (LEVELS) "%.1f" else "%.3f"
pct_row <- function() paste0("| Overall ATT, % of treated pre-reform mean | ", paste(mapply(function(sp, cn) {
  r <- res[res$spec == sp & res$cutoff == cn & res$term == "overall_att", ]
  sprintf("%.1f%% (%.1f)", 100 * r$estimate / r$ymean_treated_pre, 100 * r$se / r$ymean_treated_pre)
}, cols$sp, cols$cn), collapse = " | "), " |")
mean_row <- function() paste0("| Treated states' pre-reform mean | ", paste(mapply(function(sp, cn)
  sprintf("%.1f", res$ymean_treated_pre[res$spec == sp & res$cutoff == cn][1]), cols$sp, cols$cn),
  collapse = " | "), " |")
est <- function(sp, cn, term, fmt = FMT) {
  r <- res[res$spec == sp & res$cutoff == cn & res$term == term, ]
  if (is.na(r$se)) sprintf(fmt, r$estimate) else sprintf(paste0(fmt, " (", fmt, ")"), r$estimate, r$se)
}
cols <- expand.grid(cn = names(CUTOFFS), sp = names(SPECS), stringsAsFactors = FALSE)
row <- function(label, term, fmt = FMT) paste0("| ", label, " | ",
  paste(mapply(function(sp, cn) est(sp, cn, term, fmt), cols$sp, cols$cn), collapse = " | "), " |")
nrow_ <- function(sp) res[res$spec == sp & res$cutoff == "main", ][1, ]
g <- m[m$spec == "graduation" & grepl("^es_level_", m$term), ]
g$t <- as.integer(sub(".*_", "", g$term))
pre <- range(g$estimate[g$t < -1]); post <- range(g$estimate[g$t >= 0])
gd <- build_sample(SPECS$graduation, CUTOFFS[["main"]])
dbar <- mean(gd$dose[gd$g > 0])                         # university-weighted, as in contdid
tw_g <- m[m$spec == "graduation" & m$term == "twfe", ]
att_g <- m[m$spec == "graduation" & m$term == "overall_att", ]
f <- function(name, sp) sprintf("`%s_%s.png`", name, FILE_OUTCOME[[sp]])

readme <- c(
paste("# Continuous-treatment DiD extension: output guide",
      if (LEVELS) "(outcome in levels)" else "(log outcome)"),
"",
"Generated by `code/08_contdid.R`; do not edit by hand. Method, design choices,",
"results across all versions and limitations: `output/extensions/README.md`.",
"",
"## Terms",
"",
"- **Dose:** a state's ΔTDI, the increase in the difficulty of its basic-skills",
"  test when it moved from the PPST to Praxis Core (in SDs of the national score",
"  distribution).",
"- **Comparison group:** states with ΔTDI ≤ 0.12 (VA, AK, WI, DE, NJ), treated",
"  as untreated. Every effect is relative to these states, which tightened",
"  their standard by roughly 0.1 SD. LA (the only state whose test got easier)",
"  is dropped.",
if (LEVELS) c(
"- **Outcome:** the count itself: education-major enrollments or teacher-prep",
"  graduates per university. The paper uses log(count + 1); this version",
"  keeps the same sample and changes only the outcome. Effects in levels are",
"  averages of changes in counts, so large universities weigh more than in the",
"  log version, where every university's proportional change counts equally.",
"- **Level effect, ATT:** how many fewer enrollments or graduates per",
"  university treated states had, relative to the comparison group. The",
"  summary table also expresses it as a percentage of the treated states'",
"  pre-reform mean.") else
"- **Level effect, ATT:** how much the log outcome fell in treated states,",
if (!LEVELS) "  relative to the comparison group. −0.12 log points is about an 11% decline.",
"- **Slope effect, ACRT:** how much *more* the outcome falls per extra SD of",
"  ΔTDI, i.e. the slope of the level effect in the dose. It is the analogue of",
"  the paper's TWFE coefficient.",
"- **TWFE:** log outcome on dose × post with university and year fixed effects,",
"  on the same sample. It assumes the level effect is a straight line through",
"  zero, ATT(d) = β × d, so its slope is the same at every dose.",
"",
"Every figure uses the main comparison group. Intervals are 95% percentile",
"intervals from a state-level pairs cluster bootstrap (999 draws). N is",
"university-years.",
"",
"## Files",
"",
"| File | Shows |",
"|---|---|",
sprintf("| %s, %s | Level effect by year (event study) |",
        f("contdid_level_effect_by_year", "graduation"), f("contdid_level_effect_by_year", "enrollment")),
sprintf("| %s, %s | Slope effect by year |",
        f("contdid_slope_effect_by_year", "graduation"), f("contdid_slope_effect_by_year", "enrollment")),
sprintf("| %s, %s | Level effect as a function of the dose, with the TWFE line |",
        f("contdid_level_effect_by_dose", "graduation"), f("contdid_level_effect_by_dose", "enrollment")),
sprintf("| %s, %s | Slope effect as a function of the dose, with the TWFE slope |",
        f("contdid_slope_effect_by_dose", "graduation"), f("contdid_slope_effect_by_dose", "enrollment")),
"| `contdid_all_estimates.csv` | Every estimate, SE and interval, both outcomes and both comparison-group cutoffs |",
"",
"## How to read the figures",
"",
"**Level effect by year.** Each point compares treated states with the",
"comparison group in that year, relative to the last year before treatment",
"(fixed at zero, no bar). Points left of the dashed line test parallel trends:",
"they should be near zero. Points to the right are the effect. For graduates,",
sprintf(paste0("the pre-period estimates lie between ", FMT, " and ", FMT, "; from 2015 on they lie"), pre[1], pre[2]),
sprintf(paste0("between ", FMT, " and ", FMT, ". Enrollments are biennial, so there are fewer"), post[2], post[1]),
"points and wider intervals.",
"",
"**Slope effect by year.** The same, for the slope: does the gap between",
"higher- and lower-dose states widen after the reform? Pre-period points",
"should again be near zero. These are much noisier than the level effects.",
"",
"**Level effect by dose.** The blue curve is the estimated effect for a state",
"with dose *d*; the band is its 95% interval at each dose. The red dashed line",
"is what TWFE implies, β × d. Ticks on the x-axis mark the treated states'",
"doses. If the TWFE line stays inside the band, the data are consistent with",
"the paper's linear specification. The band is clipped at the plot limits.",
"",
"**Slope effect by dose.** The derivative of the blue curve above, against the",
"TWFE coefficient (flat red line, the same slope at every dose). A band that",
"covers both zero and the TWFE line means the data cannot tell them apart.",
"",
"## Why the dose curves are so much wider than TWFE",
"",
"The bands describe a different, harder question, not a weaker result.",
"",
"- **One parameter vs a curve.** TWFE fits one number, a straight line through",
"  zero, using every state at once. `contdid` fits a cubic in the dose (four",
"  parameters) from 15 treated states, so each point on the curve leans mostly",
"  on the few states with nearby doses.",
"- **The ends rest on one state each.** Below 0.3 there is only SC; above 1.0",
"  only HI. The interval there is essentially the uncertainty about one state.",
"- **Slopes are noisier than levels.** The slope effect is the derivative of",
"  the fitted curve: in effect, the difference between nearby states divided",
"  by a small difference in dose. TWFE's slope instead uses the full spread of",
"  doses (0.2 to 1.1) as its lever arm.",
"- **Compare the summary numbers.** Averaged over treated",
sprintf("  states, the graduate ATT is %s. TWFE's implied effect at the", est("graduation", "main", "overall_att")),
sprintf(paste0("  average treated dose (%.2f) is ", FMT, " (", FMT, ")."),
        dbar, tw_g$estimate * dbar, tw_g$se * dbar),
if (isTRUE(abs(att_g$estimate / att_g$se) >= 1.96))
  "  The noise is in the shape of the curve, not in whether there was an effect." else
  "  Here even the summary level effect is not statistically distinguishable from zero.",
"",
"## Summary of estimates",
"",
"SEs in parentheses. Main cutoff: ΔTDI ≤ 0.12; robust: ≤ 0.22 (adds SC).",
"PPML: Poisson TWFE on the count itself (no log, zeros kept), the same in both",
"the log and levels versions. Its coefficient b is a proportional effect per SD",
"of ΔTDI: exp(b) − 1, close to b when b is small, comparable to the log TWFE.",
"",
"| | Enrollments, main | Enrollments, robust | Graduates, main | Graduates, robust |",
"|---|---|---|---|---|",
row("Overall level effect (ATT)", "overall_att"),
if (LEVELS) pct_row(),
row("Overall slope effect (ACRT)", "overall_acrt"),
row("TWFE, dose × post", "twfe"),
row("TWFE + paper controls", "twfe_controls"),
row("PPML TWFE, dose × post (proportional)", "ppml", "%.3f"),
row("PPML TWFE + paper controls", "ppml_controls", "%.3f"),
if (LEVELS) mean_row(),
sprintf("| N / universities | %s | %s | %s | %s |",
        sprintf("%s / %d", format(nrow_("enrollment")$n_obs, big.mark = ","), nrow_("enrollment")$n_units),
        sprintf("%s / %d", format(nrow_("enrollment")$n_obs, big.mark = ","), nrow_("enrollment")$n_units),
        sprintf("%s / %d", format(nrow_("graduation")$n_obs, big.mark = ","), nrow_("graduation")$n_units),
        sprintf("%s / %d", format(nrow_("graduation")$n_obs, big.mark = ","), nrow_("graduation")$n_units)))
writeLines(readme, file.path(OUT, "README.md"))
cat("08_contdid: wrote", OUT, "\n")
