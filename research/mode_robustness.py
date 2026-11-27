"""Are the risk modes really different from Standard, or is it rebalance-timing luck?

Runs every risk mode in risk_modes.yaml on the point-in-time universe through the production backtest loop.
A one-tranche mode rebalances on trading day k = 1..10 of each month (k = 1 is the live agent's schedule); a
tranched mode shifts its whole schedule (days 1/6/11/16 -> 2/7/12/17 ...) by 0..4 days, which covers every day.
Writes backtest_results/robustness_modes.json (read by journey.py) plus a markdown table.

Usage: .venv/bin/python research/mode_robustness.py
"""
import json
import math
import sys
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from backtest import simulate_book  # noqa: E402

from data import load_backtest_data, load_benchmarks, pit_eligible, risk_free_daily  # noqa: E402
import modes as risk_modes  # noqa: E402
from evaluation import performance  # noqa: E402
from mandate import load_mandate  # noqa: E402
from strategy import compute_features, load_params, schedule  # noqa: E402

OUT = HERE.parent / "backtest_results"


def main():
    close, volume, sectors, mem = load_backtest_data()
    bench = load_benchmarks()
    rows = []
    names = list(risk_modes.modes())
    for mode in names:
        p, m = load_params(mode), load_mandate(mode)
        feat = compute_features(close, volume, p)
        n = len(schedule(m))
        shifts = range(10) if n == 1 else range(20 // n)
        for k, shift in enumerate(shifts, start=1):
            c, tr, _ = simulate_book(feat, sectors, pit_eligible(mem, m), p, m, "2015-01-01", day_shift=shift)
            eq = c["equity"]
            perf = performance(eq, risk_free_daily(bench, eq.index))
            rows.append({"mode": mode, "k": k, "days": schedule(m, shift), **perf})
        print(mode, "done", file=sys.stderr)
    df = pd.DataFrame(rows)
    piv = {c: df.pivot(index="k", columns="mode", values=c) for c in ("CAGR", "Sharpe", "Max drawdown", "Volatility")}
    summary = {"vs_standard": {}}
    for mode in names:
        g = df[df["mode"] == mode].set_index("k")
        summary[mode] = {f"{c} {s}": float(getattr(g[c], s)()) for c in ("CAGR", "Sharpe", "Max drawdown", "Volatility")
                         for s in ("min", "median", "max")}
        summary[mode].update({f"{c} live schedule": float(g.loc[1, c]) for c in ("CAGR", "Sharpe", "Max drawdown")})
        summary[mode].update({"CAGR spread": float(g["CAGR"].max() - g["CAGR"].min()), "CAGR std": float(g["CAGR"].std()),
                              "schedules": int(len(g)), "tranches": len(schedule(load_mandate(mode)))})
        if mode == "standard":
            continue
        d_sharpe = (piv["Sharpe"][mode] - piv["Sharpe"]["standard"]).dropna()
        d_cagr = (piv["CAGR"][mode] - piv["CAGR"]["standard"]).dropna()
        summary["vs_standard"][mode] = {
            "sharpe_higher_in": int((d_sharpe > 0).sum()), "cagr_higher_in": int((d_cagr > 0).sum()), "runs": int(len(d_sharpe)),
            "mean_sharpe_diff": float(d_sharpe.mean()),
            "t_sharpe_diff": float(d_sharpe.mean() / (d_sharpe.std(ddof=1) / math.sqrt(len(d_sharpe)))),
            "mean_cagr_diff": float(d_cagr.mean()),
        }
    OUT.mkdir(exist_ok=True)
    (OUT / "robustness_modes.json").write_text(json.dumps({"summary": summary, "runs": rows}, indent=1, default=float))
    lines = ["# Risk modes: rebalance-day robustness (point-in-time, 2015-01 on, k = 1..10; k = 1 is the live schedule)", "",
             pd.DataFrame({k: summary[k] for k in names}).T.to_markdown(floatfmt=".3f"), ""]
    for mode, v in summary["vs_standard"].items():
        lines.append(f"- {mode} vs standard: higher Sharpe in {v['sharpe_higher_in']} of {v['runs']} runs (mean difference "
                     f"{v['mean_sharpe_diff']:+.3f}, paired t {v['t_sharpe_diff']:+.2f}; runs overlap in time, so t is "
                     f"optimistic), higher CAGR in {v['cagr_higher_in']} of {v['runs']} (mean {v['mean_cagr_diff']:+.1%}).")
    (OUT / "robustness_modes.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
