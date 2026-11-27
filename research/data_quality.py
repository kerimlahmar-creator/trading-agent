"""Phase 2: data-quality audit of the price data the agent trades on.

Checks: coverage/history, missing values inside a series, suspicious jumps (bad split adjustments),
stale prices, the cached backtest file vs a fresh download, and survivorship bias measured
against survivorship-free equal-weight ETFs (RSP for the S&P 500, an S&P 400 proxy for mid caps).

Usage: .venv/bin/python research/data_quality.py   -> research/results/data_quality.md
"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from data import load_universe  # noqa: E402

D, OUT = Path(__file__).with_name("data"), Path(__file__).with_name("results")


def cagr(s):
    s = s.dropna()
    return (s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1


def main():
    OUT.mkdir(exist_ok=True)
    uni = load_universe()
    ohlcv = pd.read_pickle(D / "ohlcv.pkl")
    close, opn = ohlcv["Close"], ohlcv["Open"]
    etf = pd.read_pickle(D / "etfs.pkl")
    cached, _ = pd.read_pickle(ROOT / "data" / "prices.pkl")
    lines = ["# Phase 2: data-quality audit", ""]

    # 1. Coverage
    tick = [t for t in uni["ticker"] if t in close.columns]
    missing = sorted(set(uni["ticker"]) - set(close.columns))
    first = close[tick].apply(lambda s: s.first_valid_index())
    late = first[first > pd.Timestamp("2015-01-02")]
    lines += ["## 1. Coverage",
              f"- Universe: {len(uni)} tickers (S&P 500 + S&P 400 as listed on Wikipedia today); "
              f"{len(tick)} have Yahoo prices; missing: {', '.join(missing) or 'none'}",
              f"- {len(late)} tickers ({len(late) / len(tick):.0%}) start trading after 2015-01-02 "
              f"(IPOs/spin-offs that only exist in the backtest because they are in today's index)",
              ""]

    # 2. Gaps inside a series
    inner_nan = {}
    for t in tick:
        s = close[t]
        s = s.loc[s.first_valid_index(): s.last_valid_index()]
        n = int(s.isna().sum())
        if n:
            inner_nan[t] = n
    lines += ["## 2. Missing values inside a series",
              f"- Tickers with interior gaps: {len(inner_nan)}"
              + (f" (worst: {', '.join(f'{k} {v}d' for k, v in sorted(inner_nan.items(), key=lambda x: -x[1])[:8])})"
                 if inner_nan else ""), ""]

    # 3. Suspicious jumps: |daily return| > 50%, flag when it reverses the next day (bad adjustment)
    r = close[tick].pct_change(fill_method=None)
    big = r.stack()
    big = big[big.abs() > 0.5]
    rev = []
    for (d, t), v in big.items():
        i = r.index.get_loc(d)
        if i + 1 < len(r):
            nxt = r[t].iloc[i + 1]
            if pd.notna(nxt) and (1 + v) * (1 + nxt) - 1 < 0.15 and abs(nxt) > 0.3:
                rev.append((d.date(), t, v, nxt))
    lines += ["## 3. Extreme moves",
              f"- Daily moves beyond ±50%: {len(big)} across {big.index.get_level_values(1).nunique()} tickers "
              f"(largest: {', '.join(f'{t} {d.date()} {v:+.0%}' for (d, t), v in big.abs().sort_values().tail(5)[::-1].items())})",
              f"- Moves that reverse the next day (signature of a bad split adjustment): {len(rev)}"
              + (": " + "; ".join(f"{t} {d} {a:+.0%}/{b:+.0%}" for d, t, a, b in rev[:6]) if rev else ""), ""]

    # 4. Stale prices: 5+ consecutive zero returns while volume is reported
    stale = (r == 0).rolling(5).sum().eq(5).any()
    lines += ["## 4. Stale prices",
              f"- Tickers with 5+ consecutive unchanged closes: {int(stale.sum())}"
              + (f" ({', '.join(stale[stale].index[:10])})" if stale.any() else ""), ""]

    # 5. Bad opens (needed for the fill test): open outside [low, high] or zero
    hi, lo = ohlcv["High"][tick], ohlcv["Low"][tick]
    bad_open = ((opn[tick] > hi * 1.001) | (opn[tick] < lo * 0.999) | (opn[tick] <= 0)).sum().sum()
    lines += ["## 5. Open prices",
              f"- Opens outside the day's high-low range or non-positive: {int(bad_open)} of "
              f"{int(opn[tick].notna().sum().sum()):,} observations", ""]

    # 6. Cached backtest prices vs fresh download (adjusted prices are rescaled after every dividend,
    # so compare RETURNS, not levels)
    common = cached.columns.intersection(close.columns)
    end = cached.index[-1]
    a = cached[common].loc["2015":end].pct_change(fill_method=None)
    b = close[common].loc["2015":end].pct_change(fill_method=None)
    diff = (a - b).abs()
    lines += ["## 6. Cached data vs fresh download",
              f"- Daily returns differ by more than 0.5% on {(diff > 0.005).sum().sum():,} of "
              f"{int(a.notna().sum().sum()):,} ticker-days ({(diff > 0.005).sum().sum() / a.notna().sum().sum():.3%}); "
              f"mean absolute difference {np.nanmean(diff.values):.5%}", ""]

    # 7. Survivorship bias: equal-weight today's members vs survivorship-free equal-weight ETFs
    span = slice("2015-01-01", None)
    rows = []
    for idx, etf_t in (("sp500", "RSP"), ("sp400", "IJH")):
        mem = [t for t in uni.loc[uni["index"] == idx, "ticker"] if t in close.columns]
        rets = close[mem].loc[span].pct_change(fill_method=None)
        # daily rebalanced equal weight of names trading that day (approximation of RSP's quarterly rebalance)
        ew = (1 + rets.mean(axis=1).fillna(0)).cumprod()
        rows.append({"Index": idx, "EW of TODAY'S members": cagr(ew), "Real ETF": etf_t,
                     "ETF CAGR": cagr(etf[etf_t].loc[span]),
                     "Bias (pts/yr)": cagr(ew) - cagr(etf[etf_t].loc[span])})
    sb = pd.DataFrame(rows)
    lines += ["## 7. Survivorship / look-ahead bias in the universe",
              "Equal-weighting today's constituents back to 2015 vs. survivorship-free equal-weight funds "
              "(RSP = equal-weight S&P 500; IJH is cap-weighted S&P 400, so its row is an approximation; "
              "fund fees ~0.2%/yr explain a small part of the gap):", "",
              sb.to_markdown(index=False, floatfmt=".1%"), ""]
    (OUT / "data_quality.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
