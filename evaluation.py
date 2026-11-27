"""How the agent is graded: statistics that separate skill from luck.

Replaces "beat SPY by 5 points over a rolling 12 months" as the yardstick (research/REPORT.md, section 6):
  - Sharpe ratio on excess returns over T-bills, with its standard error (Lo 2002; Mertens 2002):
        SE(SR) = sqrt((1 - skew*SR + (kurt - 1)/4 * SR^2) / (n - 1)),  SR per period
  - Deflated Sharpe ratio (Bailey & Lopez de Prado 2014): the probability the true Sharpe is above
    what the luckiest of N skill-less variants would show,
        SR0 = sqrt(V) * ((1 - g) * Z(1 - 1/N) + g * Z(1 - 1/(N e))),  g = 0.5772,  DSR = Phi((SR - SR0) / SE)
  - Information ratio vs SPY and the real momentum ETFs (SPMO, MTUM), and the years of data needed to
    show it is not luck at t = 2: years ~ (2 / IR)^2.
N and V come from journey/journey.yaml (`trials`), which counts every variant ever backtested.
"""
import math
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

JOURNEY_PATH = Path(__file__).with_name("journey") / "journey.yaml"
EULER_GAMMA = 0.5772156649


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def norm_ppf(p):
    """Inverse normal CDF (Acklam's approximation, |error| < 1.2e-9)."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    if p < 0.02425:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - 0.02425:
        return -norm_ppf(1 - p)
    q, r = p - 0.5, (p - 0.5) ** 2
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
        (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def load_trials(path=JOURNEY_PATH):
    """(number of variants tested, variance of their annualized Sharpe ratios) from the journey log."""
    try:
        t = yaml.safe_load(path.read_text())["trials"]
        return int(t["count"]), float(t["sharpe_variance"])
    except Exception:
        return 1, None


def sharpe_stats(excess, periods=252, n_trials=None, trial_var=None):
    """Annualized Sharpe of excess returns, its standard error, t, and the deflated Sharpe probability."""
    r = pd.Series(excess).dropna()
    n = len(r)
    if n < 3 or r.std() == 0:
        return {"sharpe": np.nan, "se": np.nan, "t": np.nan, "dsr": np.nan, "n": n}
    sr = r.mean() / r.std()
    skew = ((r - r.mean()) ** 3).mean() / r.std(ddof=0) ** 3
    kurt = ((r - r.mean()) ** 4).mean() / r.std(ddof=0) ** 4
    se = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr ** 2, 1e-12) / (n - 1))
    out = {"sharpe": sr * math.sqrt(periods), "se": se * math.sqrt(periods), "t": sr / se, "n": n,
           "skew": skew, "kurtosis": kurt}
    if n_trials is None:
        n_trials, trial_var = load_trials()
    if n_trials > 1 and trial_var:
        v = trial_var / periods
        sr0 = math.sqrt(v) * ((1 - EULER_GAMMA) * norm_ppf(1 - 1 / n_trials)
                              + EULER_GAMMA * norm_ppf(1 - 1 / (n_trials * math.e)))
        out.update(sr0=sr0 * math.sqrt(periods), dsr=norm_cdf((sr - sr0) / se), trials=n_trials)
    else:
        out["dsr"] = norm_cdf(sr / se)   # no trial count: probabilistic Sharpe vs zero
    return out


def active_stats(returns, bench_returns, periods=252):
    """Active return vs a benchmark: annualized mean, tracking error, information ratio, t, and the
    years of data needed for the information ratio to reach t = 2."""
    a = (pd.Series(returns) - pd.Series(bench_returns)).dropna()
    if len(a) < 3 or a.std() == 0:
        return {"active": np.nan, "te": np.nan, "ir": np.nan, "t": np.nan, "years_needed": np.nan}
    ir = a.mean() / a.std() * math.sqrt(periods)
    years = len(a) / periods
    return {"active": a.mean() * periods, "te": a.std() * math.sqrt(periods), "ir": ir,
            "t": ir * math.sqrt(years), "years_needed": (2 / ir) ** 2 if ir > 0 else np.inf}


def performance(equity, rf_daily):
    """CAGR, volatility, Sharpe (excess of T-bills) and max drawdown of an equity curve."""
    eq = pd.Series(equity).dropna()
    r = eq.pct_change().dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    ex = r - rf_daily.reindex(r.index).fillna(0)
    return {"CAGR": (eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1 if years > 0 else np.nan,
            "Volatility": r.std() * math.sqrt(252),
            "Sharpe": ex.mean() / ex.std() * math.sqrt(252) if ex.std() > 0 else np.nan,
            "Max drawdown": (eq / eq.cummax() - 1).min()}


def grade(equity, bench, rf_daily, names=("SPY", "SPMO", "MTUM"), n_trials=None, trial_var=None):
    """Everything the grading needs for one equity curve. bench: DataFrame of benchmark closes."""
    eq = pd.Series(equity).dropna()
    r = eq.pct_change().dropna()
    out = {"years": (eq.index[-1] - eq.index[0]).days / 365.25,
           "sharpe": sharpe_stats(r - rf_daily.reindex(r.index).fillna(0), n_trials=n_trials,
                                  trial_var=trial_var),
           "vs": {}}
    for b in names:
        if b not in bench:
            continue
        br = bench[b].reindex(eq.index).pct_change()
        overlap = br.dropna().index.intersection(r.index)
        if len(overlap) > 20:
            out["vs"][b] = {**active_stats(r.loc[overlap], br.loc[overlap]), "from": overlap[0]}
    return out


def grade_lines(g, label="Strategy"):
    """Markdown lines summarizing grade() output."""
    s = g["sharpe"]
    lines = [f"- {label}: Sharpe {s['sharpe']:.2f} ± {s['se']:.2f} (1 standard error), t = {s['t']:.2f} "
             f"over {g['years']:.1f} years"]
    if "sr0" in s:
        lines.append(f"- Deflated Sharpe: {s['dsr']:.0%} probability the true Sharpe beats the best of "
                     f"{s['trials']} skill-less variants (expected luck-only Sharpe {s['sr0']:.2f}); "
                     "95% is the usual bar")
    for b, a in g["vs"].items():
        yrs = a["years_needed"]
        need = ("never (no edge)" if not np.isfinite(yrs) else
                "more than 1,000 years (essentially no edge)" if yrs > 1000 else f"~{yrs:.0f} years")
        lines.append(f"- vs {b} (from {a['from'].date()}): active {a['active']:+.1%}/yr, tracking error "
                     f"{a['te']:.1%}, information ratio {a['ir']:+.2f} (t = {a['t']:+.2f}); "
                     f"to confirm at t = 2: {need}")
    return lines
