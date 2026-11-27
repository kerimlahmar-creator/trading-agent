"""Risk audit of the live Alpaca paper portfolio (broker_state/state.json) and today's market state.

- Per-stock: volatility, beta, momentum, extension above the 200-day average, and the probability
  that the agent's fixed -20% stop is hit within 3 months by noise alone (first-passage math).
- Portfolio: ex-ante volatility, beta, correlation structure, risk contribution by theme,
  one-day VaR / expected shortfall from a backcast of today's weights, and replays of past shock days.
- Market: SPY trend, breadth, realized volatility, momentum gap, how extended winners are vs history.

Usage: .venv/bin/python research/current_portfolio.py  -> research/results/current_portfolio.md
"""
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
from stats_utils import norm_cdf  # noqa: E402

from data import load_universe  # noqa: E402

OUT = HERE / "results"
THEMES = {"AI hardware: memory/storage/compute": ["SNDK", "MU", "STX", "DELL", "AMD"],
          "AI power": ["BE"], "Managed care": ["HUM", "CNC"],
          "Other health care": ["HAE", "CORT", "ILMN"], "Other": ["ATI", "DINO", "ROKU", "SN"]}
SHOCKS = {"2020-03-16": "COVID crash day", "2022-09-13": "hot CPI print", "2024-08-05": "yen carry unwind",
          "2025-01-27": "DeepSeek AI selloff", "2025-04-03": "tariff shock day 1", "2025-04-04": "tariff shock day 2"}


def p_hit(b, sigma, T, mu=0.0):
    """P(log price falls by b at any time within T years), GBM with arithmetic drift mu.
    X_t = nu t + sigma W_t, nu = mu - sigma^2/2. Reflection-principle first-passage formula."""
    nu = mu - sigma ** 2 / 2
    s = sigma * math.sqrt(T)
    return norm_cdf((-b - nu * T) / s) + math.exp(-2 * nu * b / sigma ** 2) * norm_cdf((-b + nu * T) / s)


def main():
    OUT.mkdir(exist_ok=True)
    st = json.loads((ROOT / "broker_state" / "state.json").read_text())
    o = pd.read_pickle(HERE / "data" / "ohlcv.pkl")
    close = o["Close"]
    uni = load_universe()
    sectors = uni.set_index("ticker")["sector"]
    pos = st["positions"]
    tick = list(pos)
    last = close.iloc[-1]
    val = pd.Series({t: pos[t]["shares"] * last[t] for t in tick})
    equity = val.sum() + st["cash"]
    w = val / equity
    r = close.pct_change(fill_method=None)
    win = r.iloc[-252:]
    spy = win["SPY"]

    rows = []
    for t in tick:
        s = win[t].dropna()
        sig = s.std() * math.sqrt(252)
        beta = s.cov(spy.reindex(s.index)) / spy.reindex(s.index).var()
        mom = close[t].iloc[-22] / close[t].iloc[-253] - 1 if close[t].iloc[-253:].notna().all() else np.nan
        ext = last[t] / close[t].iloc[-200:].mean() - 1
        stop_b = -math.log(0.8)
        rows.append({"ticker": t, "sector": sectors.get(t), "weight": w[t], "vol": sig, "beta": beta,
                     "12-1 mom": mom, "above 200d": ext,
                     "1-sigma 3m move": sig * math.sqrt(0.25),
                     "P(-20% stop in 3m), zero drift": p_hit(stop_b, sig, 0.25, 0.0),
                     "P(stop), +50%/yr drift": p_hit(stop_b, sig, 0.25, 0.5)})
    tab = pd.DataFrame(rows).set_index("ticker").sort_values("vol", ascending=False)

    # covariance / risk
    cov = win[tick].cov() * 252
    corr = win[tick].corr()
    port_vol = math.sqrt(w.values @ cov.values @ w.values)
    port_beta = float((w * tab["beta"].reindex(w.index)).sum())
    mrc = (cov.values @ w.values) * w.values / port_vol
    rc = pd.Series(mrc / port_vol, index=tick)
    theme_rows = []
    for th, names in THEMES.items():
        names = [n for n in names if n in tick]
        theme_rows.append({"theme": th, "names": ", ".join(names), "weight": w[names].sum(),
                           "share of portfolio risk": rc[names].sum()})
    themes = pd.DataFrame(theme_rows).set_index("theme")
    iu = np.triu_indices(len(tick), 1)
    avg_corr = corr.values[iu].mean()
    pairs = corr.where(np.triu(np.ones(corr.shape, bool), 1)).stack().sort_values(ascending=False)
    ai = THEMES["AI hardware: memory/storage/compute"]
    ai_corr = corr.loc[ai, ai].values[np.triu_indices(len(ai), 1)].mean()

    # backcast today's weights over the last year (names without full history renormalized)
    bc = (win[tick].fillna(0) * w).sum(axis=1)
    var95, es95 = -bc.quantile(0.05), -bc[bc <= bc.quantile(0.05)].mean()
    shock_rows = []
    for d, lab in SHOCKS.items():
        d = pd.Timestamp(d)
        if d not in r.index:
            continue
        rr = r.loc[d, tick].dropna()
        cover = w[rr.index].sum()
        shock_rows.append({"date": d.date(), "event": lab, "portfolio (scaled to 76% invested)": (rr * w[rr.index]).sum() / cover * w.sum(),
                           "SPY": r.loc[d, "SPY"], "names with data": f"{len(rr)}/{len(tick)}"})
    shocks = pd.DataFrame(shock_rows)

    # market state
    elig_close = close[[t for t in uni["ticker"] if t in close.columns]]
    sma200 = elig_close.rolling(200).mean()
    breadth = (elig_close.iloc[-1] > sma200.iloc[-1]).mean()
    breadth_hist = (elig_close > sma200).mean(axis=1).iloc[260:]
    spy_c = close["SPY"]
    spy_ext = spy_c.iloc[-1] / spy_c.iloc[-200:].mean() - 1
    spy_dd = spy_c.iloc[-1] / spy_c.cummax().iloc[-1] - 1
    spy_rv = r["SPY"].iloc[-21:].std() * math.sqrt(252)
    rv_hist = r["SPY"].rolling(21).std() * math.sqrt(252)
    fac = pd.read_pickle(OUT / "factor_tests.pkl")
    gap = fac["gap"]
    mom = elig_close.shift(21) / elig_close.shift(252) - 1
    ext_all = elig_close / sma200 - 1
    # extension of the top-20 momentum names at each month-end vs history
    me = elig_close.index.to_series().groupby(elig_close.index.to_period("M")).last().values
    me = [d for d in me if d >= pd.Timestamp("2014-06-30")]
    top_ext = pd.Series({d: ext_all.loc[d, mom.loc[d].dropna().nlargest(20).index].median() for d in me})
    top_mom = pd.Series({d: mom.loc[d].dropna().nlargest(20).median() for d in me})

    fmt = {c: "{:.1%}" for c in tab.columns if c not in ("sector", "beta")}
    fmt["beta"] = "{:.2f}"
    tab_s = tab.copy()
    for c, f in fmt.items():
        tab_s[c] = tab_s[c].map(lambda v: f.format(v) if pd.notna(v) else "")
    lines = [f"# Live portfolio and market risk audit (prices through {close.index[-1].date()})", "",
             f"Equity ${equity:,.0f}; invested {w.sum():.0%} in {len(tick)} names; cash ${st['cash']:,.0f}.", "",
             "## Holdings", tab_s.to_markdown(), "",
             "P(stop) uses the first-passage probability for geometric Brownian motion: "
             "P = N((-b - νT)/(σ√T)) + exp(-2νb/σ²)·N((-b + νT)/(σ√T)), with b = -ln(0.8) = 0.223, "
             "ν = μ - σ²/2, T = 0.25 years.", "",
             "## Portfolio risk",
             f"- Ex-ante annualized volatility (1-year covariance): **{port_vol:.1%}** (SPY realized 1-year: "
             f"{spy.std() * math.sqrt(252):.1%})",
             f"- Portfolio beta to SPY: **{port_beta:.2f}**",
             f"- Average pairwise correlation: {avg_corr:.2f} overall; **{ai_corr:.2f} within the 5 AI-hardware names**",
             f"- Most correlated pairs: {', '.join(f'{a}/{b} {v:.2f}' for (a, b), v in pairs.head(5).items())}",
             f"- One-day loss at 95% confidence (backcast of today's weights, last 252 days): {var95:.1%}; "
             f"expected loss on the worst 5% of days: {es95:.1%}; worst backcast day: {bc.min():.1%} ({bc.idxmin().date()})", "",
             "### Risk concentration by theme", themes.to_markdown(floatfmt=".1%"), "",
             "### Replaying past shock days on today's holdings", shocks.to_markdown(index=False, floatfmt=".1%"), "",
             "## Market state",
             f"- SPY {spy_c.iloc[-1]:.2f}: {spy_ext:+.1%} vs its 200-day average; {spy_dd:.1%} from its high; "
             f"21-day realized vol {spy_rv:.1%} (percentile {(rv_hist.dropna() < spy_rv).mean():.0%} since 2013)",
             f"- Breadth: {breadth:.0%} of universe stocks above their 200-day average "
             f"(percentile {(breadth_hist < breadth).mean():.0%} since 2014; median {breadth_hist.median():.0%})",
             f"- Momentum gap (90th-10th pct of 12-1 returns): {gap.iloc[-1]:.0%}, percentile {(gap < gap.iloc[-1]).mean():.0%} since 2014",
             f"- Median 12-1 return of the top-20 momentum names: {top_mom.iloc[-1]:.0%} "
             f"(percentile {(top_mom < top_mom.iloc[-1]).mean():.0%}; median since 2014 {top_mom.median():.0%})",
             f"- Median extension of the top-20 momentum names above their 200-day average: {top_ext.iloc[-1]:.0%} "
             f"(percentile {(top_ext < top_ext.iloc[-1]).mean():.0%}; median since 2014 {top_ext.median():.0%})", ""]
    text = "\n".join(lines)
    (OUT / "current_portfolio.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
