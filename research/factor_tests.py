"""Phase 3: do the agent's signals (and published alternatives) predict returns in THIS universe?

Monthly cross-sectional tests. At each month-end m, rank eligible stocks (price >= $5,
30-day dollar volume >= $20M, >= 273 days of history: the agent's filters) on a signal and
measure the next month's return.

Reported per signal, separately for development (2014-07 to 2021-12) and holdout (2022-01 on):
  - Top-quintile minus universe equal-weight (what a long-only book can earn), Newey-West t
  - Top minus bottom quintile spread (classic factor test), Newey-West t
  - Rank IC: Spearman correlation of signal with next-month return; mean, t, IC information ratio

Usage: .venv/bin/python research/factor_tests.py   -> research/results/factor_tests.md
"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stats_utils import nw_tstat, ols  # noqa: E402

from data import load_universe  # noqa: E402

D, OUT = Path(__file__).with_name("data"), Path(__file__).with_name("results")
DEV_END = "2021-12-31"


def load():
    uni = load_universe()
    o = pd.read_pickle(D / "ohlcv.pkl")
    tick = [t for t in uni["ticker"] if t in o["Close"].columns]
    return uni.set_index("ticker").loc[tick], o["Close"][tick], o["Volume"][tick], o["Close"]["SPY"], o


def signals(close, volume, spy):
    r = close.pct_change(fill_method=None)
    m = spy.pct_change()
    lag = close.shift(21)
    s = {}
    s["MOM 12-1"] = lag / close.shift(252) - 1
    s["MOM 6-1"] = lag / close.shift(126) - 1
    vol = r.rolling(252, min_periods=200).std() * np.sqrt(252)
    s["Risk-adj MOM 12-1"] = s["MOM 12-1"] / vol
    s["52-week-high proximity"] = close / close.rolling(252).max()
    # Frog-in-the-pan information discreteness over the 12-1 window: sign(PRET) * (%neg - %pos).
    # Lower ID = continuous ("smooth") momentum. Signal = -ID so higher is better.
    win = r.shift(21)
    pos = (win > 0).rolling(231).mean()
    neg = (win < 0).rolling(231).mean()
    s["Smoothness (-FIP ID)"] = -np.sign(s["MOM 12-1"]) * (neg - pos)
    # Beta-adjusted residual momentum over the 12-1 window (market model, no intercept removed)
    w = 231
    mm = m.shift(21)
    mean_x, mean_m = win.rolling(w).mean(), mm.rolling(w).mean()
    cov = win.mul(mm, axis=0).rolling(w).mean() - mean_x.mul(mean_m, axis=0)
    var_m = mm.rolling(w).var(ddof=0)
    beta = cov.div(var_m, axis=0)
    resid_sum = win.rolling(w).sum() - beta.mul(mm.rolling(w).sum(), axis=0)
    resid_sd = np.sqrt((win.rolling(w).var(ddof=0) - beta ** 2 * var_m.values[:, None]).clip(lower=1e-12))
    s["Residual MOM 12-1"] = resid_sum / (resid_sd * np.sqrt(w))
    s["Low volatility"] = -vol
    s["1-month return (reversal)"] = close / close.shift(21) - 1
    s["Distance above 200d SMA"] = close / close.rolling(200).mean() - 1
    elig = ((close >= 5) & ((close * volume).rolling(30, min_periods=20).mean() >= 20e6)
            & (close.notna().cumsum() >= 273))
    return s, elig, vol


def zs(x, cap=3.0):
    return ((x - x.mean()) / x.std(ddof=0)).clip(-cap, cap)


def month_ends(idx):
    return pd.Series(idx, index=idx).groupby(idx.to_period("M")).last().values


def cross_section_tests(sig, close, elig, dates, extra=None):
    """Return a DataFrame of monthly stats for one signal."""
    rows = []
    for a, b in zip(dates[:-1], dates[1:]):
        fwd = close.loc[b] / close.loc[a] - 1
        x = sig.loc[a]
        ok = elig.loc[a] & x.notna() & fwd.notna()
        if extra is not None:
            ok &= extra.loc[a]
        x, f = x[ok], fwd[ok]
        if len(x) < 100:
            continue
        q = pd.qcut(x.rank(method="first"), 5, labels=False)
        top, bot = f[q == 4].mean(), f[q == 0].mean()
        ic = x.rank().corr(f.rank())
        rows.append({"date": b, "top": top, "bottom": bot, "ew": f.mean(), "ic": ic, "n": len(x)})
    return pd.DataFrame(rows).set_index("date")


def summarize(df):
    out = {}
    for name, part in (("Dev 2014-21", df.loc[:DEV_END]), ("Holdout 2022-26", df.loc[DEV_END:])):
        tx = part["top"] - part["ew"]
        ls = part["top"] - part["bottom"]
        out[name] = {
            "Top-EW %/mo": tx.mean() * 100, "t(Top-EW)": nw_tstat(tx),
            "Q5-Q1 %/mo": ls.mean() * 100, "t(Q5-Q1)": nw_tstat(ls),
            "IC": part["ic"].mean(), "t(IC)": nw_tstat(part["ic"]),
            "ICIR (ann.)": part["ic"].mean() / part["ic"].std() * np.sqrt(12),
            "months": len(part),
        }
    return out


def main():
    OUT.mkdir(exist_ok=True)
    uni, close, volume, spy, o = load()
    s, elig, vol = signals(close, volume, spy)
    s["Agent composite (0.6 z12-1 + 0.4 z6-1)"] = None  # filled per date below
    dates = month_ends(close.index)
    dates = dates[dates >= pd.Timestamp("2014-06-30")]

    # composite needs a per-date z-score over eligible names
    comp = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for a in dates:
        ok = elig.loc[a] & s["MOM 12-1"].loc[a].notna() & s["MOM 6-1"].loc[a].notna()
        comp.loc[a, ok[ok].index] = (0.6 * zs(s["MOM 12-1"].loc[a][ok]) + 0.4 * zs(s["MOM 6-1"].loc[a][ok]))
    s["Agent composite (0.6 z12-1 + 0.4 z6-1)"] = comp

    results, monthly = {}, {}
    for name, sig in s.items():
        df = cross_section_tests(sig, close, elig, dates)
        monthly[name] = df
        results[name] = summarize(df)

    lines = ["# Phase 3: cross-sectional signal tests", "",
             f"Universe: today's S&P 500+400 with the agent's liquidity filters. Month-end signals, next-month "
             f"equal-weight returns. Dev = 2014-07..2021-12, holdout = 2022-01..{close.index[-1].date()}. "
             "t-stats are Newey-West (3 lags). Survivorship bias inflates the LEVEL of all returns; "
             "spreads (top vs EW, top vs bottom) are less affected because both legs share it.", ""]
    for period in ("Dev 2014-21", "Holdout 2022-26"):
        tab = pd.DataFrame({k: v[period] for k, v in results.items()}).T
        lines += [f"## {period}", tab.to_markdown(floatfmt=".2f"), ""]

    # --- Conditional tests on the agent's composite ------------------------------------------------
    comp_m = monthly["Agent composite (0.6 z12-1 + 0.4 z6-1)"]
    ls = comp_m["top"] - comp_m["bottom"]
    tx = comp_m["top"] - comp_m["ew"]

    # (a) Momentum gap (Huang 2022): P90-P10 of 12-1 returns among eligible stocks at formation
    gap = pd.Series({a: s["MOM 12-1"].loc[a][elig.loc[a]].quantile(0.9) - s["MOM 12-1"].loc[a][elig.loc[a]].quantile(0.1)
                     for a in dates})
    g = gap.shift(1).reindex(comp_m.index)  # gap known at the start of each return month
    keep = g.notna()
    b, t, r2 = ols(tx[keep].values, g[keep].values)
    bl, tl, r2l = ols(ls[keep].values, g[keep].values)
    now_gap = gap.iloc[-1]
    pct = (gap < now_gap).mean()
    hi = g > g.quantile(0.8)
    lines += ["## Conditional test A: momentum gap (formation-period dispersion)",
              f"- Gap = 90th minus 10th percentile of 12-1 returns across eligible stocks. Now: {now_gap:.0%} "
              f"(percentile {pct:.0%} of {len(gap)} month-ends since 2014; median {gap.median():.0%}).",
              f"- Regression of next-month Top-EW on the gap: slope {b[1] * 100:+.2f} %/mo per 1.0 gap, t = {t[1]:.2f}, R² = {r2:.3f}",
              f"- Regression of next-month Q5-Q1 on the gap: slope {bl[1] * 100:+.2f} %/mo per 1.0 gap, t = {tl[1]:.2f}, R² = {r2l:.3f}",
              f"- Top-EW when gap in top 20%: {tx[hi].mean() * 100:+.2f}%/mo (n={int(hi.sum())}, t={nw_tstat(tx[hi]):.2f}); "
              f"otherwise {tx[~hi & keep].mean() * 100:+.2f}%/mo (t={nw_tstat(tx[~hi & keep]):.2f})", ""]

    # (b) Market state (Daniel & Moskowitz 2016): bear = SPY trailing 24-month return < 0; also SPY < 200d SMA
    spy_m = spy.reindex(dates)
    bear = (spy_m / spy.shift(504).reindex(dates) - 1 < 0).shift(1).reindex(comp_m.index).fillna(False).astype(bool)
    below = (spy < spy.rolling(200).mean()).reindex(dates).shift(1).reindex(comp_m.index).fillna(False).astype(bool)
    mkt_next = (spy_m.shift(-1) / spy_m - 1).shift(1).reindex(comp_m.index)
    lines += ["## Conditional test B: market state",
              "| state | months | Top-EW %/mo | t | Q5-Q1 %/mo | t | Top quintile raw %/mo |",
              "|---|---|---|---|---|---|---|"]
    for lab, mask in (("SPY above 200d (start of month)", ~below), ("SPY below 200d", below),
                      ("Bear: SPY 24m return < 0", bear), ("Not bear", ~bear)):
        lines.append(f"| {lab} | {int(mask.sum())} | {tx[mask].mean() * 100:+.2f} | {nw_tstat(tx[mask]):.2f} | "
                     f"{ls[mask].mean() * 100:+.2f} | {nw_tstat(ls[mask]):.2f} | {comp_m['top'][mask].mean() * 100:+.2f} |")
    # rebound months: SPY below 200d AND next month market up strongly (ex-post, for description only)
    lines += ["", f"- Correlation of monthly Q5-Q1 with the same month's SPY return when SPY started below its 200d: "
              f"{ls[below].corr(mkt_next[below]):+.2f} (negative = the long-short momentum book loses in rebounds)", ""]

    # (c) Overextension: within top-quintile composite, sort by distance above 200d SMA
    rows = []
    for a, bdate in zip(dates[:-1], dates[1:]):
        x = comp.loc[a]
        ok = elig.loc[a] & x.notna()
        x = x[ok]
        if len(x) < 100:
            continue
        top = x[x >= x.quantile(0.8)].index
        dist = s["Distance above 200d SMA"].loc[a, top]
        fwd1 = close.loc[bdate, top] / close.loc[a, top] - 1
        ew = (close.loc[bdate] / close.loc[a] - 1)[ok].mean()
        hi_ext = dist >= dist.median()
        rows.append({"date": bdate, "extended": fwd1[hi_ext].mean() - ew, "less_extended": fwd1[~hi_ext].mean() - ew,
                     "very_ext": fwd1[dist > 0.5].mean() - ew if (dist > 0.5).sum() >= 3 else np.nan})
    ex = pd.DataFrame(rows).set_index("date")
    lines += ["## Conditional test C: overextension within the top quintile",
              f"- Top-quintile names MORE extended above their 200d SMA (above median): {ex['extended'].mean() * 100:+.2f}%/mo vs EW "
              f"(t={nw_tstat(ex['extended']):.2f})",
              f"- Top-quintile names LESS extended (below median): {ex['less_extended'].mean() * 100:+.2f}%/mo vs EW "
              f"(t={nw_tstat(ex['less_extended']):.2f})",
              f"- Top-quintile names > 50% above their 200d SMA (months with 3+ such names, n={int(ex['very_ext'].notna().sum())}): "
              f"{ex['very_ext'].mean() * 100:+.2f}%/mo vs EW (t={nw_tstat(ex['very_ext']):.2f})", ""]

    # (d) The agent's +40% one-month spike filter: do top-quintile names with ret_1m > 40% underperform?
    rows = []
    for a, bdate in zip(dates[:-1], dates[1:]):
        x = comp.loc[a]
        ok = elig.loc[a] & x.notna()
        x = x[ok]
        if len(x) < 100:
            continue
        top = x[x >= x.quantile(0.8)].index
        r1 = s["1-month return (reversal)"].loc[a, top]
        fwd1 = close.loc[bdate, top] / close.loc[a, top] - 1
        ew = (close.loc[bdate] / close.loc[a] - 1)[ok].mean()
        rows.append({"date": bdate, "spike": (fwd1[r1 > 0.4] - ew).mean() if (r1 > 0.4).any() else np.nan,
                     "n_spike": int((r1 > 0.4).sum()), "rest": (fwd1[r1 <= 0.4] - ew).mean()})
    sp = pd.DataFrame(rows).set_index("date")
    lines += ["## Conditional test D: the +40% one-month spike filter",
              f"- Top-quintile names up >40% in the prior month: {sp['spike'].mean() * 100:+.2f}%/mo vs EW over "
              f"{int(sp['n_spike'].sum())} stock-months (t={nw_tstat(sp['spike']):.2f}); the rest: "
              f"{sp['rest'].mean() * 100:+.2f}%/mo (t={nw_tstat(sp['rest']):.2f})", ""]

    # (e) Overnight vs intraday for top-composite stocks during the following month (Lou-Polk-Skouras)
    opn = o["Open"][close.columns]
    on = opn / close.shift(1) - 1
    intra = close / opn - 1
    rows = []
    for a, bdate in zip(dates[:-1], dates[1:]):
        x = comp.loc[a]
        ok = elig.loc[a] & x.notna()
        x = x[ok]
        if len(x) < 100:
            continue
        top = x[x >= x.quantile(0.8)].index
        bot = x[x <= x.quantile(0.2)].index
        span = (close.index > a) & (close.index <= bdate)
        rows.append({"date": bdate,
                     "top_on": np.log1p(on.loc[span, top]).sum().mean(), "top_id": np.log1p(intra.loc[span, top]).sum().mean(),
                     "bot_on": np.log1p(on.loc[span, bot]).sum().mean(), "bot_id": np.log1p(intra.loc[span, bot]).sum().mean(),
                     "all_on": np.log1p(on.loc[span, x.index]).sum().mean(), "all_id": np.log1p(intra.loc[span, x.index]).sum().mean()})
    oi = pd.DataFrame(rows).set_index("date")
    lines += ["## Conditional test E: where momentum returns are earned (overnight vs intraday)",
              "Average monthly log return per stock, split into overnight (prior close to open) and intraday (open to close):", "",
              "| group | overnight %/mo | intraday %/mo |", "|---|---|---|"]
    for g_, lab in (("top", "Top quintile (winners)"), ("bot", "Bottom quintile (losers)"), ("all", "All eligible")):
        lines.append(f"| {lab} | {oi[g_ + '_on'].mean() * 100:+.2f} (t={nw_tstat(oi[g_ + '_on']):.1f}) | "
                     f"{oi[g_ + '_id'].mean() * 100:+.2f} (t={nw_tstat(oi[g_ + '_id']):.1f}) |")
    d_on = oi["top_on"] - oi["all_on"]
    d_id = oi["top_id"] - oi["all_id"]
    lines += ["", f"- Winners minus all, overnight: {d_on.mean() * 100:+.2f}%/mo (t={nw_tstat(d_on):.2f}); "
              f"intraday: {d_id.mean() * 100:+.2f}%/mo (t={nw_tstat(d_id):.2f})", ""]

    text = "\n".join(lines)
    (OUT / "factor_tests.md").write_text(text)
    pd.to_pickle({"monthly": monthly, "gap": gap}, OUT / "factor_tests.pkl")
    print(text)


if __name__ == "__main__":
    main()
