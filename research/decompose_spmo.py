"""Why did SPMO (S&P 500 momentum ETF) beat the agent? Decompose with an SPMO-like rule on the PIT universe.

SPMO methodology (S&P 500 Momentum Index): ~100 S&P 500 names by risk-adjusted 12-1 momentum, weighted by
market cap x momentum score, rebalanced semi-annually (March/September). We cannot cap-weight (no historical
market caps), so this EQUAL-weight version isolates the momentum-selection part; the remaining gap to SPMO
is mostly the large-cap weighting. Usage: .venv/bin/python research/decompose_spmo.py
"""
import copy, math, sys, warnings
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import engine
from robustness import stats
from strategy_tests import START, no_stop_fn, setup
from mandate import load_mandate
from strategy import compute_features, load_params

def semiannual(dates, i):
    d = dates[i]
    return d.month in (3, 9) and (i == 0 or dates[i - 1].month != d.month)

S = setup()
p, m = load_params("standard"), load_mandate("standard")
p["signals"].update(risk_adjust_long=True, weights={"long_momentum": 1.0, "mid_momentum": 0.0, "low_volatility": 0.0})
p["regime"]["risk_off_invested"] = 0.95
p["selection"].update(target_positions=50, entry_rank_max=50, hold_rank_max=50)
m["portfolio"]["positions"] = {"min": 45, "max": 50}
m["portfolio"]["position_size"].update(min_weight=0.005, max_weight=0.05, default_weight=0.019)
m["portfolio"]["sector"]["max_weight"] = 0.40
m["risk"]["max_new_positions_per_month"] = 50
m["horizon"]["min_hold_days"] = 0
m["tax"]["defer_window_days"] = 0
m500 = S["m500"]
def sp500(d):
    k = m500.index.searchsorted(d, side="right") - 1
    return m500.iloc[k]
feat = compute_features(S["close"], S["volume"], p)
feat["sma"] = feat["close"] * 0   # no 200-day filter (SPMO has none)
c, tr, _ = engine.run(feat, S["sectors_all"], p, m, START, stop_fn=no_stop_fn, member_fn=sp500,
                      rebalance_rule=semiannual)
eq = c["equity"]
etf = S["etf"]
out = {"SPMO-like, equal weight, PIT S&P 500 (2015-10 on)": eq.loc["2015-10-12":],
       "SPMO actual (2015-10 on)": etf["SPMO"].reindex(eq.index).ffill().loc["2015-10-12":],
       "RSP equal-weight S&P 500 (2015-10 on)": etf["RSP"].reindex(eq.index).ffill().loc["2015-10-12":],
       "SPY (2015-10 on)": etf["SPY"].reindex(eq.index).ffill().loc["2015-10-12":]}
rows = {k: stats(v, S["rf"]) for k, v in out.items()}
df = pd.DataFrame(rows).T
print(df.to_markdown(floatfmt=".3f"))
(HERE / "results" / "decompose_spmo.md").write_text("# SPMO decomposition\n\n" + df.to_markdown(floatfmt=".3f") + "\n")
