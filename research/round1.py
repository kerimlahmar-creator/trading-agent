"""Round 1 experiments (2026-10-01): four one-change versions of Focused, 4 tranches, graded against it on a pass
bar written down before the runs (journey/journey.yaml, "Round 1 pre-registered"; risk_modes.yaml, experiments).

A variant passes only if all four hold:
  1. Schedules: higher Sharpe than the baseline on at least 4 of the 5 rebalance schedules (tranche days shifted 0-4).
  2. Walk-forward: out-of-sample Sharpe from mid-2019 (the 12-setting grid re-tuned around the variant) not lower.
  3. Drawdown: median worst drawdown across the 5 schedules no deeper.
  4. Without 2026: tests 1-3 also pass with every curve cut at 2025-12-31.
Sharpe is on excess returns over T-bills. Every run uses the same frozen inputs (research/data/round1_inputs.pkl:
prices through 2026-09-29, point-in-time membership, benchmarks), so the live agent's data refresh can't move them.

  .venv/bin/python research/round1.py schedules NAME...   the 5 rebalance schedules, 2015-01 to 2026-09
  .venv/bin/python research/round1.py walkforward NAME    walk-forward from 2018-07-01 (first blind test mid-2019)
  .venv/bin/python research/round1.py trials NAME         full-sample Sharpe of the 12 grid settings (trial variance)
  .venv/bin/python research/round1.py grade               apply the bar; writes backtest_results/round1.{json,md}
NAME: focused_t4 (the baseline) or r1_sp500, r1_stop_rank, r1_trend_hold, r1_spy_sweep.
"""
import copy
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from backtest import simulate_book  # noqa: E402
from data import pit_eligible, risk_free_daily  # noqa: E402
from evaluation import grade, performance  # noqa: E402
from mandate import load_mandate  # noqa: E402
import modes as risk_modes  # noqa: E402
from strategy import compute_features, load_params, schedule  # noqa: E402
from walkforward import build_grid, make_folds, run_walk_forward  # noqa: E402

INPUTS = HERE / "data" / "round1_inputs.pkl"
RESULTS = HERE.parent / "backtest_results"
OUT = RESULTS / "round1"
BASELINE = "focused_t4"
VARIANTS = ["r1_sp500", "r1_stop_rank", "r1_trend_hold", "r1_spy_sweep"]
START, CUT, WF_START = "2015-01-01", "2025-12-31", "2018-07-01"
MIXES = ["Raw momentum 60/40", "Risk-adjusted 60/40", "6-1 heavy 30/70"]
OLD_TRIALS = {"count": 103, "pool": 93, "variance": 0.0052}   # journey.yaml before round 1
CAPITAL = 100_000


def inputs():
    return pd.read_pickle(INPUTS)


def setup(name, S):
    p, m = load_params(name), load_mandate(name)
    feat = compute_features(S["close"], S["volume"], p, opens=S.get("opens"))
    return p, m, feat, pit_eligible(S["membership"], m, S.get("by_index"))


def grid_for(p):
    s = p["selection"]["target_positions"] / 18          # same grid as walkforward.py's command line
    return build_grid(MIXES, [int(round(50 * s)), int(round(100 * s))], [True, False])


def metrics(eq, bench):
    rf = risk_free_daily(bench, eq.index)
    out = performance(eq, rf)
    out["Worst month"] = eq.resample("ME").last().pct_change().min()
    return out


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, pd.Timestamp):
        return x.date().isoformat()
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def trade_stats(trades, eq, sweep):
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    is_sweep = trades["reason"].eq("cash_sweep")
    stock = trades[~is_sweep]
    sells = stock[stock["action"].isin(["sell", "trim"])]
    exits = stock[stock["action"] == "sell"]["reason"].str.split(":").str[0].value_counts()
    return {"turnover": sells["value"].abs().sum() / eq.mean() / years,
            "sweep_turnover": trades[is_sweep]["value"].abs().sum() / eq.mean() / years if sweep else 0.0,
            "buys_per_year": (stock["action"] == "buy").sum() / years,
            "exits_per_year": {k: v / years for k, v in exits.items()}}


# ---------------------------------------------------------------- runs

def cmd_schedules(names, out=None):
    out = out or OUT
    S = inputs()
    out.mkdir(parents=True, exist_ok=True)
    for name in names:
        p, m, feat, eligible = setup(name, S)
        sweep = m["portfolio"]["cash"].get("sweep")
        n = len(schedule(m))
        runs, curves = [], {}
        for shift in (range(10) if n == 1 else range(20 // n)):
            c, tr, book = simulate_book(feat, S["sectors"], eligible, p, copy.deepcopy(m), START, day_shift=shift)
            eq = c["equity"]
            on = c["risk_on"] & ~c["halted"].astype(bool)
            held = [st["positions"].get(sweep, {}).get("shares", 0) * st["positions"].get(sweep, {}).get("last_price", 0)
                    for st in book] if sweep else []
            runs.append({"shift": shift, "days": schedule(m, shift), "full": metrics(eq, S["bench"]),
                         "to_2025": metrics(eq.loc[:CUT], S["bench"]), "avg_invested": c["invested"].mean(),
                         "invested_risk_on": c.loc[on, "invested"].mean(), "avg_positions": c["positions"].mean(),
                         "stop_vetoes": sum(st.get("stop_vetoes", 0) for st in book),
                         "sweep_at_end": sum(held) / eq.iloc[-1] if sweep else 0.0,
                         **trade_stats(tr, eq, sweep)})
            curves[shift] = eq
            if shift == 0:
                tr.to_csv(out / f"{name}_trades_live.csv", index=False)
                c.to_csv(out / f"{name}_curve_live.csv")
        pd.DataFrame(curves).to_csv(out / f"{name}_equity_schedules.csv")
        (out / f"{name}_schedules.json").write_text(json.dumps(clean(runs), indent=1))
        print(name, "schedules done", file=sys.stderr)


def cmd_walkforward(name, out=None):
    out = out or OUT
    S = inputs()
    out.mkdir(parents=True, exist_ok=True)
    p, m, feat, eligible = setup(name, S)
    folds = make_folds(S["close"].index, WF_START, S["close"].index[-1])
    res = run_walk_forward(feat, S["sectors"], p, m, folds, grid_for(p), CAPITAL, carry=True, universe_fn=eligible)
    # The baseline's saved walk-forward stays untouched; its re-run is written beside the round's files to check
    # that the shared code still reproduces it.
    tag = out / "walkforward_focused_t4_rerun" if name == BASELINE else RESULTS / f"walkforward_{WF_START}_{name}"
    pd.DataFrame({k: v for k, v in res["curves"].items() if v is not None}).to_csv(f"{tag}_equity.csv")
    res["folds"].to_csv(f"{tag}_folds.csv", index=False)
    res["trades"].to_csv(f"{tag}_trades.csv", index=False)
    print(name, "walk-forward done", file=sys.stderr)


def cmd_trials(name, out=None):
    out = out or OUT
    S = inputs()
    out.mkdir(parents=True, exist_ok=True)
    p, m, feat, eligible = setup(name, S)
    rows = []
    for c in grid_for(p):
        cur, _, _ = simulate_book(feat, S["sectors"], eligible, c.apply(p, m), copy.deepcopy(m), START)
        rows.append({"mode": name, "combo": c.label, "Sharpe": metrics(cur["equity"], S["bench"])["Sharpe"]})
    (out / f"{name}_trials.json").write_text(json.dumps(clean(rows), indent=1))
    print(name, "trials done", file=sys.stderr)


# ---------------------------------------------------------------- grading

def wf_paths(name):
    if name == BASELINE:
        return RESULTS / f"walkforward_{WF_START}_{BASELINE}_equity.csv", RESULTS / f"walkforward_{WF_START}_{BASELINE}_folds.csv"
    return RESULTS / f"walkforward_{WF_START}_{name}_equity.csv", RESULTS / f"walkforward_{WF_START}_{name}_folds.csv"


def walkforward_stats(name, bench):
    eq_path, fold_path = wf_paths(name)
    oos = pd.read_csv(eq_path, index_col=0, parse_dates=True)["Walk-forward OOS"].dropna()
    folds = pd.read_csv(fold_path)
    return {"full": metrics(oos, bench), "to_2025": metrics(oos.loc[:CUT], bench),
            "beat_spy": int((folds["Test return"] > folds["SPY test return"]).sum()), "folds": len(folds),
            "worst_quarter": folds["Test return"].min(),
            "chosen": folds["Chosen parameters"].value_counts().to_dict(),
            "span": [oos.index[0].date().isoformat(), oos.index[-1].date().isoformat()]}


def trial_pool():
    """Trial count and cross-trial Sharpe variance after round 1: the 93-value pool behind journey.yaml's 0.0052
    (summarized by its variance, with its mean taken from trial_sharpes.json, the part that is on file) plus this
    round's 4 variants and their 48 grid settings."""
    new = []
    for v in VARIANTS:
        new += [r["Sharpe"] for r in json.loads((OUT / f"{v}_trials.json").read_text())]
        new.append(json.loads((OUT / f"{v}_schedules.json").read_text())[0]["full"]["Sharpe"])
    old_mean = float(np.mean([r["Sharpe"] for r in json.loads((RESULTS / "trial_sharpes.json").read_text())]))
    n0, v0, n1 = OLD_TRIALS["pool"], OLD_TRIALS["variance"], len(new)
    m1, v1 = float(np.mean(new)), float(np.var(new, ddof=1))
    mean = (n0 * old_mean + n1 * m1) / (n0 + n1)
    pooled = ((n0 - 1) * v0 + (n1 - 1) * v1 + n0 * (old_mean - mean) ** 2 + n1 * (m1 - mean) ** 2) / (n0 + n1 - 1)
    return {"count": OLD_TRIALS["count"] + n1, "variance": pooled, "pool": n0 + n1, "new_mean": m1, "new_variance": v1,
            "new_sharpes": new}


def yearly(name, out=None, start=None):
    """Median calendar-year return across the 5 schedules (2015 starts on its first trading day, or on `start`)."""
    eq = pd.read_csv((out or OUT) / f"{name}_equity_schedules.csv", index_col=0, parse_dates=True)
    eq = eq.loc[start:] if start is not None else eq
    ends = pd.concat([eq.iloc[[0]], eq.resample("YE").last()])
    yr = ends.pct_change().iloc[1:]
    yr.index = yr.index.year
    return yr.median(axis=1)


def cmd_grade():
    S = inputs()
    bench = S["bench"]
    sched = {n: json.loads((OUT / f"{n}_schedules.json").read_text()) for n in [BASELINE] + VARIANTS}
    wf = {n: walkforward_stats(n, bench) for n in [BASELINE] + VARIANTS}
    trials = trial_pool()

    # The shared code must reproduce the baseline's saved results exactly.
    saved = json.loads((RESULTS / "robustness_modes.json").read_text())["runs"]
    saved = [r for r in saved if r["mode"] == BASELINE]
    checks = {"schedules_max_sharpe_diff": max(abs(a["full"]["Sharpe"] - b["Sharpe"]) for a, b in zip(sched[BASELINE], saved)),
              "schedules_max_cagr_diff": max(abs(a["full"]["CAGR"] - b["CAGR"]) for a, b in zip(sched[BASELINE], saved))}
    rerun = OUT / "walkforward_focused_t4_rerun_equity.csv"
    if rerun.exists():
        a = pd.read_csv(rerun, index_col=0, parse_dates=True)["Walk-forward OOS"]
        b = pd.read_csv(wf_paths(BASELINE)[0], index_col=0, parse_dates=True)["Walk-forward OOS"]
        checks["walkforward_max_equity_diff"] = float((a - b.reindex(a.index)).abs().max())

    def med(rows, period, key):
        return float(np.median([r[period][key] for r in rows]))

    base = sched[BASELINE]
    out = {"baseline": BASELINE, "inputs_end": S["close"].index[-1].date().isoformat(), "cut": CUT,
           "checks": checks, "trials": {k: v for k, v in trials.items() if k != "new_sharpes"}, "variants": {}}
    for name in [BASELINE] + VARIANTS:
        rows, info = sched[name], risk_modes.mode_info(name)
        eq = pd.read_csv(OUT / f"{name}_curve_live.csv", index_col=0, parse_dates=True)["equity"]
        g = grade(eq, bench, risk_free_daily(bench, eq.index), n_trials=trials["count"], trial_var=trials["variance"])
        res = {"label": info.get("label", name), "description": info.get("description", ""), "version": info.get("version"),
               "runs": rows, "walkforward": wf[name],
               "median": {p: {k: med(rows, p, k) for k in ("CAGR", "Sharpe", "Max drawdown", "Volatility", "Worst month")}
                          for p in ("full", "to_2025")},
               "live": {"grade": {"sharpe": g["sharpe"]["sharpe"], "se": g["sharpe"]["se"], "dsr": g["sharpe"].get("dsr"),
                                  "sr0": g["sharpe"].get("sr0"),
                                  "ir": {b: v["ir"] for b, v in g["vs"].items()},
                                  "active": {b: v["active"] for b, v in g["vs"].items()}}},
               "yearly": {int(y): float(v) for y, v in yearly(name).items()},
               "exits_per_year": pd.DataFrame([r["exits_per_year"] for r in rows]).fillna(0).median().to_dict(),
               "turnover": float(np.median([r["turnover"] for r in rows])),
               "invested_risk_on": float(np.median([r["invested_risk_on"] for r in rows])),
               "avg_positions": float(np.median([r["avg_positions"] for r in rows]))}
        if name != BASELINE:
            tests = {}
            for p in ("full", "to_2025"):
                wins = sum(r[p]["Sharpe"] > b[p]["Sharpe"] for r, b in zip(rows, base))
                tests[p] = {"sharpe_wins": int(wins), "schedules_pass": wins >= 4,
                            "walkforward_sharpe": wf[name][p]["Sharpe"], "baseline_walkforward_sharpe": wf[BASELINE][p]["Sharpe"],
                            "walkforward_pass": wf[name][p]["Sharpe"] >= wf[BASELINE][p]["Sharpe"],
                            "median_drawdown": med(rows, p, "Max drawdown"), "baseline_median_drawdown": med(base, p, "Max drawdown"),
                            "drawdown_pass": med(rows, p, "Max drawdown") >= med(base, p, "Max drawdown")}
            res["tests"] = tests
            res["passes"] = all(t["schedules_pass"] and t["walkforward_pass"] and t["drawdown_pass"] for t in tests.values())
            res["sharpe_diff"] = {p: [r[p]["Sharpe"] - b[p]["Sharpe"] for r, b in zip(rows, base)] for p in ("full", "to_2025")}
        out["variants"][name] = res
    (RESULTS / "round1.json").write_text(json.dumps(clean(out), indent=1))
    (RESULTS / "round1.md").write_text(report(out))
    print(report(out))


def report(o):
    v, b = o["variants"], o["variants"][o["baseline"]]
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    lines = [f"# Round 1: one change at a time to Focused, 4 tranches (prices through {o['inputs_end']})", "",
             "Pre-registered bar (journey.yaml, 2026-10-01): a variant passes only if (1) its Sharpe beats the baseline on "
             "at least 4 of the 5 rebalance schedules, (2) its walk-forward Sharpe is not lower, (3) its median worst "
             "drawdown is no deeper, and (4) all three also hold on 2015-2025 alone. Sharpe is on excess returns over T-bills.",
             "", "| Variant | Sharpe wins (full / to 2025) | Walk-forward Sharpe (full / to 2025) | Median worst drawdown (full / to 2025) | Passes |",
             "|---|---|---|---|---|",
             f"| Baseline: Focused, 4 tranches | | {b['walkforward']['full']['Sharpe']:.2f} / {b['walkforward']['to_2025']['Sharpe']:.2f} | "
             f"{pct(b['median']['full']['Max drawdown'])} / {pct(b['median']['to_2025']['Max drawdown'])} | |"]
    for n in VARIANTS:
        t = v[n]["tests"]
        mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
        lines.append(f"| {v[n]['label']} | {t['full']['sharpe_wins']}/5 {mark(t['full']['schedules_pass'])} · "
                     f"{t['to_2025']['sharpe_wins']}/5 {mark(t['to_2025']['schedules_pass'])} | "
                     f"{t['full']['walkforward_sharpe']:.2f} {mark(t['full']['walkforward_pass'])} · "
                     f"{t['to_2025']['walkforward_sharpe']:.2f} {mark(t['to_2025']['walkforward_pass'])} | "
                     f"{pct(t['full']['median_drawdown'])} {mark(t['full']['drawdown_pass'])} · "
                     f"{pct(t['to_2025']['median_drawdown'])} {mark(t['to_2025']['drawdown_pass'])} | "
                     f"**{'yes' if v[n]['passes'] else 'no'}** |")
    lines += ["", "## Medians across the 5 schedules", "",
              "| Variant | CAGR | Sharpe | Volatility | Worst drawdown | Worst month | CAGR to 2025 | Sharpe to 2025 | "
              "Turnover | Invested (normal markets) | Walk-forward CAGR | Deflated Sharpe (live schedule) |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n in [o["baseline"]] + VARIANTS:
        x = v[n]
        mf, m25 = x["median"]["full"], x["median"]["to_2025"]
        lines.append(f"| {x['label'] if n != o['baseline'] else 'Baseline: Focused, 4 tranches'} | {pct(mf['CAGR'])} | "
                     f"{mf['Sharpe']:.2f} | {pct(mf['Volatility'])} | {pct(mf['Max drawdown'])} | {pct(mf['Worst month'])} | "
                     f"{pct(m25['CAGR'])} | {m25['Sharpe']:.2f} | {x['turnover']:.0%} | {x['invested_risk_on']:.1%} | "
                     f"{pct(x['walkforward']['full']['CAGR'])} | {x['live']['grade']['dsr']:.0%} |")
    years = sorted(b["yearly"])
    lines += ["", "## Calendar years (median across the 5 schedules): baseline return, then each variant minus the baseline", "",
              "| Year | Baseline | " + " | ".join(v[n]["label"] for n in VARIANTS) + " |",
              "|---|---|" + "---|" * len(VARIANTS)]
    for y in years:
        lines.append(f"| {y} | {b['yearly'][y]:+.1%} | " + " | ".join(f"{v[n]['yearly'][y] - b['yearly'][y]:+.1%}" for n in VARIANTS) + " |")
    kinds = sorted({k for n in [o["baseline"]] + VARIANTS for k in v[n]["exits_per_year"]})
    lines += ["", "## Sales per year by reason (median across the 5 schedules; stock trades only)", "",
              "| Reason | Baseline | " + " | ".join(v[n]["label"] for n in VARIANTS) + " |", "|---|---|" + "---|" * len(VARIANTS)]
    for k in kinds:
        lines.append(f"| {k} | " + " | ".join(f"{v[n]['exits_per_year'].get(k, 0):.1f}" for n in [o["baseline"]] + VARIANTS) + " |")
    t = o["trials"]
    lines += ["", f"Trials: {t['count']} after this round (4 variants + 48 walk-forward settings); cross-trial Sharpe "
              f"variance {t['variance']:.4f} over {t['pool']} values. Checks: the baseline's 5 schedules reproduce "
              f"robustness_modes.json to {o['checks']['schedules_max_sharpe_diff']:.1e} Sharpe"
              + (f"; its walk-forward re-run matches the saved one to ${o['checks']['walkforward_max_equity_diff']:.2f}"
                 if "walkforward_max_equity_diff" in o["checks"] else "") + "."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    {"schedules": lambda: cmd_schedules(args or [BASELINE] + VARIANTS), "walkforward": lambda: cmd_walkforward(args[0]),
     "trials": lambda: cmd_trials(args[0]), "grade": cmd_grade}[cmd]()
