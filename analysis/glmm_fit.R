# Mixed (multilevel) negative binomial model for the Melbourne heat x footpath canopy association,
# to cross-check the Poisson fixed-effects model.
#
# Usage: Rscript analysis/glmm_fit.R <glmm_data.csv.gz> <out_dir>
#
# M1 (spline):  count ~ heat x canopy spline (four-knot RCS, knots 2.5/10/20/40%) + heat x cafe seats + heat x building
#               cover + weather + weekday + hour
#               + (1 + heat | sensor)   random intercept and random heat slope per sensor
#               + (1 | ym) + (1 | date_id)  crossed random intercepts for year-month and day
# M2 (binary):  same with heat x bare (< 10% canopy) instead of the spline.
# Family: negative binomial (nbinom2). Reported: fixed-effect heat effect by canopy (grid), Wald test for
# nonlinearity, SD of the random heat slope (between-sensor heterogeneity), and the share of that variance
# explained by canopy (comparison with a model without canopy terms).
suppressMessages(library(glmmTMB))
args <- commandArgs(trailingOnly = TRUE)
d <- read.csv(gzfile(args[1]))
out <- args[2]
dir.create(out, showWarnings = FALSE, recursive = TRUE)
d$sensor <- factor(d$sensor); d$date_id <- factor(d$date_id)
d$ym <- factor(d$ym); d$wd <- factor(d$wd); d$hour <- factor(d$hour)
cat(nrow(d), "rows\n")
ctl <- glmmTMBControl(parallel = 4, optCtrl = list(iter.max = 5000, eval.max = 10000))
base <- "count ~ heat + heat:log_seats + heat:bld_10 + log_seats + bld_10 + prec + wind + rela + wd + hour + (1 + heat | sensor) + (1 | ym) + (1 | date_id)"

t0 <- Sys.time()
m0 <- glmmTMB(as.formula(base), data = d, family = nbinom2, control = ctl)
cat("M0 (no canopy) done", format(Sys.time() - t0), "\n")
m1 <- glmmTMB(as.formula(sub("heat \\+", "heat * (s0 + s1 + s2) +", base)), data = d, family = nbinom2, control = ctl)
cat("M1 (spline) done", format(Sys.time() - t0), "\n")
m2 <- glmmTMB(as.formula(sub("heat \\+", "heat * bare +", base)), data = d, family = nbinom2, control = ctl)
cat("M2 (binary) done", format(Sys.time() - t0), "\n")

rcs <- function(x, k = c(2.5, 10, 20, 40)) {
  p3 <- function(u) pmax(u, 0)^3
  cbind(x / 10, sapply(1:(length(k) - 2), function(j)
    (p3(x - k[j]) - p3(x - k[length(k) - 1]) * (k[length(k)] - k[j]) / (k[length(k)] - k[length(k) - 1]) +
       p3(x - k[length(k)]) * (k[length(k) - 1] - k[j]) / (k[length(k)] - k[length(k) - 1])) / (k[length(k)] - k[1])^2))
}
b <- fixef(m1)$cond; V <- vcov(m1)$cond
nm <- c("heat", "heat:s0", "heat:s1", "heat:s2")
grid <- c(0, 5, 10, 15, 20, 30, 45)
X <- cbind(1, rcs(grid))
est <- X %*% b[nm]; se <- sqrt(diag(X %*% V[nm, nm] %*% t(X)))
curve <- data.frame(canopy = grid, pct = 100 * (exp(est) - 1), lo = 100 * (exp(est - 1.96 * se) - 1),
                    hi = 100 * (exp(est + 1.96 * se) - 1))
write.csv(curve, file.path(out, "glmm_canopy_curve.csv"), row.names = FALSE)
print(round(curve, 1))
nl <- c("heat:s1", "heat:s2")
w <- as.numeric(t(b[nl]) %*% solve(V[nl, nl]) %*% b[nl])
d020 <- X[5, ] - X[1, ]
g <- sum(d020 * b[nm]); gse <- sqrt(as.numeric(t(d020) %*% V[nm, nm] %*% d020))
b2 <- fixef(m2)$cond; V2 <- vcov(m2)$cond
sd_slope <- function(m) attr(VarCorr(m)$cond$sensor, "stddev")[["heat"]]
res <- data.frame(
  quantity = c("nonlinearity Wald chi2 (df 2)", "nonlinearity p", "gain 0 to 20% canopy (log-points)", "gain p",
               "heat x bare (log-points)", "heat x bare p", "SD random heat slope, no canopy (log-points)",
               "SD random heat slope, with canopy spline", "share of slope variance explained by canopy",
               "mean heat effect, no canopy terms (%)", "AIC M0", "AIC M1", "AIC M2"),
  value = c(w, 1 - pchisq(w, 2), 100 * g, 2 * pnorm(-abs(g / gse)),
            100 * b2[["heat:bare"]], 2 * pnorm(-abs(b2[["heat:bare"]] / sqrt(V2["heat:bare", "heat:bare"]))),
            100 * sd_slope(m0), 100 * sd_slope(m1), 1 - sd_slope(m1)^2 / sd_slope(m0)^2,
            100 * (exp(fixef(m0)$cond[["heat"]]) - 1), AIC(m0), AIC(m1), AIC(m2)))
write.csv(res, file.path(out, "glmm_summary.csv"), row.names = FALSE)
print(res, digits = 4)
conv <- data.frame(model = c("M0", "M1", "M2"),
                   optimizer_code = sapply(list(m0, m1, m2), function(m) m$fit$convergence),
                   pdHess = sapply(list(m0, m1, m2), function(m) m$sdr$pdHess))
write.csv(conv, file.path(out, "glmm_convergence.csv"), row.names = FALSE)
print(conv)
saveRDS(list(m0 = summary(m0), m1 = summary(m1), m2 = summary(m2)), file.path(out, "glmm_summaries.rds"))
cat("saved\n")
