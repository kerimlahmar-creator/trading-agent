"""Do tighter correlation limits or inverse-vol sizing change risk/return on the honest (PIT) universe?
10 rebalance-day offsets each, compared pairwise with the PIT baseline. Usage: .venv/bin/python research/risk_controls.py
"""
import copy, math, sys, warnings
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import engine
from robustness import kth_day_rule, stats
from strategy_tests import START, setup
from mandate import load_mandate
from strategy import compute_features, load_params

S = setup(); p0, m0 = load_params("standard"), load_mandate("standard")
feat = compute_features(S["close"], S["volume"], p0)
def M(v):
    m = copy.deepcopy(m0); m["portfolio"]["correlation"]["max_pairwise"] = v; return m
P_iv = copy.deepcopy(p0); P_iv["selection"]["weighting"] = "inverse_vol"
V = {"PIT baseline (max pairwise corr 0.80, equal weight)": (p0, m0),
     "Max pairwise corr 0.65": (p0, M(0.65)),
     "Max pairwise corr 0.50": (p0, M(0.50)),
     "Inverse-volatility sizing": (P_iv, m0)}
rows = []
for name, (p, m) in V.items():
    for k in range(1, 11):
        c, tr, _ = engine.run(feat, S["sectors_all"], copy.deepcopy(p), copy.deepcopy(m), START, member_fn=S["member_fn"],
                              rebalance_rule=kth_day_rule(k))
        r = c["equity"].pct_change().dropna()
        rows.append({"variant": name, "k": k, **stats(c["equity"], S["rf"]), "Vol": r.std() * math.sqrt(252),
                     "Worst month": c["equity"].resample("ME").last().pct_change().min()})
df = pd.DataFrame(rows)
base = df[df.variant == df.variant.iloc[0]].set_index("k")
out = []
for name, g in df.groupby("variant", sort=False):
    g = g.set_index("k"); d = g["Sharpe"] - base["Sharpe"]
    out.append({"variant": name, "CAGR med": g.CAGR.median(), "Sharpe med": g.Sharpe.median(), "Vol med": g.Vol.median(),
                "MaxDD med": g.MaxDD.median(), "Worst month med": g["Worst month"].median(),
                "Sharpe > baseline (of 10)": int((d > 0).sum()), "mean Sharpe diff": d.mean()})
t = pd.DataFrame(out).set_index("variant")
print(t.to_markdown(floatfmt=".3f"))
(HERE / "results" / "risk_controls.md").write_text("# Risk-control variants (PIT, 10 rebalance offsets)\n\n" + t.to_markdown(floatfmt=".3f") + "\n")
