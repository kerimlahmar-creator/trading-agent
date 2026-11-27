"""Download the extra data the research needs (cached under research/data/).

- OHLCV for the strategy universe (opens are needed to test open-vs-close fills).
- Survivorship-free benchmarks: RSP (equal-weight S&P 500), IJH/MDY (S&P 400),
  MTUM / SPMO (real momentum ETFs), SPY/QQQ, and ^IRX (13-week T-bill yield, risk-free rate).

Usage: .venv/bin/python research/fetch_data.py
"""
import sys
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import yfinance as yf  # noqa: E402

from data import load_universe  # noqa: E402

OUT = Path(__file__).with_name("data")
ETFS = ["SPY", "QQQ", "RSP", "IJH", "MDY", "MTUM", "SPMO", "IWM", "^IRX"]


def main():
    OUT.mkdir(exist_ok=True)
    uni = load_universe()
    raw = yf.download(sorted(uni["ticker"]) + ["SPY", "QQQ"], start="2013-06-01", auto_adjust=True,
                      progress=False, threads=True, group_by="column")
    ohlcv = {k: raw[k].dropna(axis=1, how="all") for k in ("Open", "High", "Low", "Close", "Volume")}
    pd.to_pickle(ohlcv, OUT / "ohlcv.pkl")
    print("universe OHLCV:", ohlcv["Close"].shape, ohlcv["Close"].index[0].date(), ohlcv["Close"].index[-1].date())

    etf = yf.download(ETFS, start="2013-06-01", auto_adjust=True, progress=False, threads=True,
                      group_by="column")["Close"]
    etf.to_pickle(OUT / "etfs.pkl")
    print("ETFs:", {c: str(etf[c].first_valid_index().date()) for c in etf.columns})


if __name__ == "__main__":
    main()
