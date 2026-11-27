"""Small statistics helpers (numpy only; no scipy in the project venv)."""
import math

import numpy as np
import pandas as pd


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def norm_ppf(p):
    """Inverse normal CDF (Acklam's rational approximation, |error| < 1.2e-9)."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    lo, hi = 0.02425, 1 - 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > hi:
        return -norm_ppf(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
        (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def nw_tstat(x, lags=3):
    """t-statistic of the mean with Newey-West (Bartlett) standard errors."""
    x = np.asarray(pd.Series(x).dropna(), dtype=float)
    n = len(x)
    if n < 3:
        return np.nan
    e = x - x.mean()
    s = e @ e / n
    for L in range(1, lags + 1):
        s += 2 * (1 - L / (lags + 1)) * (e[L:] @ e[:-L]) / n
    return x.mean() / math.sqrt(s / n)


def ols(y, X):
    """OLS with an intercept. Returns (coefs, t-stats [NW 3 lags on residual-weighted scores], r2)."""
    y = np.asarray(y, float)
    X = np.column_stack([np.ones(len(y)), np.asarray(X, float)])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    n, k = X.shape
    XtX_inv = np.linalg.inv(X.T @ X)
    # Newey-West HAC covariance
    u = X * resid[:, None]
    S = u.T @ u / n
    for L in range(1, 4):
        w = 1 - L / 4
        G = u[L:].T @ u[:-L] / n
        S += w * (G + G.T)
    cov = n * XtX_inv @ S @ XtX_inv
    t = beta / np.sqrt(np.diag(cov))
    r2 = 1 - resid @ resid / ((y - y.mean()) @ (y - y.mean()))
    return beta, t, r2


def sharpe(r, periods=252, rf=None):
    r = pd.Series(r).dropna()
    if rf is not None:
        r = r - pd.Series(rf).reindex(r.index).fillna(0)
    return r.mean() / r.std() * math.sqrt(periods)


def sharpe_stats(r, periods=252, n_trials=1, var_trials_sr=None):
    """Annualized Sharpe, its standard error (Lo 2002 / Mertens, with skew & kurtosis),
    probabilistic Sharpe vs 0, and the deflated Sharpe (Bailey & Lopez de Prado 2014)."""
    r = pd.Series(r).dropna()
    n = len(r)
    sr = r.mean() / r.std()                      # per-period
    g3 = ((r - r.mean()) ** 3).mean() / r.std(ddof=0) ** 3
    g4 = ((r - r.mean()) ** 4).mean() / r.std(ddof=0) ** 4
    se = math.sqrt((1 - g3 * sr + (g4 - 1) / 4 * sr ** 2) / (n - 1))
    psr0 = norm_cdf(sr / se)
    out = {"SR_ann": sr * math.sqrt(periods), "SE_ann": se * math.sqrt(periods), "t": sr / se,
           "PSR(SR>0)": psr0, "skew": g3, "kurtosis": g4, "n": n}
    if n_trials > 1 and var_trials_sr is not None:
        emc = 0.5772156649
        v = var_trials_sr / periods                 # variance of per-period SR across trials
        sr0 = math.sqrt(v) * ((1 - emc) * norm_ppf(1 - 1 / n_trials) + emc * norm_ppf(1 - 1 / (n_trials * math.e)))
        out["SR0_ann (expected max of trials)"] = sr0 * math.sqrt(periods)
        out["DSR"] = norm_cdf((sr - sr0) / se)
    return out
