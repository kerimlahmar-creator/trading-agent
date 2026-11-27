"""Full-sample Sharpe ratios of the walk-forward grid combos for every risk mode, so the deflated Sharpe's
cross-trial variance covers the trials that are actually counted. Writes backtest_results/trial_sharpes.json.
Usage: .venv/bin/python research/trial_sharpes.py
"""
import copy, json, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
from backtest import simulate_book  # noqa: E402
import modes as risk_modes  # noqa: E402
from data import load_backtest_data, load_benchmarks, pit_eligible, risk_free_daily  # noqa: E402
from evaluation import performance  # noqa: E402
from mandate import load_mandate  # noqa: E402
from strategy import compute_features, load_params  # noqa: E402
from walkforward import build_grid  # noqa: E402

close, volume, sectors, mem = load_backtest_data()
bench = load_benchmarks()
OUT = HERE.parent / "backtest_results" / "trial_sharpes.json"
out = json.loads(OUT.read_text()) if OUT.exists() else []
done = {r["mode"] for r in out}
for mode in risk_modes.modes():
    if mode in done:
        continue
    p, m = load_params(mode), load_mandate(mode)
    feat = compute_features(close, volume, p)
    scale = p["selection"]["target_positions"] / 18
    grid = build_grid(["Raw momentum 60/40", "Risk-adjusted 60/40", "6-1 heavy 30/70"],
                      [int(round(50 * scale)), int(round(100 * scale))], [True, False])
    for c in grid:
        cur, _, _ = simulate_book(feat, sectors, pit_eligible(mem, m), c.apply(p, m), copy.deepcopy(m), "2015-01-01")
        eq = cur["equity"]
        out.append({"mode": mode, "combo": c.label, "Sharpe": performance(eq, risk_free_daily(bench, eq.index))["Sharpe"]})
    print(mode, "done", file=sys.stderr)
OUT.write_text(json.dumps(out, indent=1))
print(len(out), "combos")
