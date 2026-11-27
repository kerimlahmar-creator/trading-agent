"""Round 3 experiments (2026-10-01): the signal item (#6) alone and with size-weighting (#4), graded against Focused,
4 tranches on round 1's bar and frozen data (journey/journey.yaml, "Round 3 pre-registered").

  #6a      r3_vol_score   both momentum legs divided by volatility (as MTUM)
  #6b      r3_skip2       the 6-month leg skips months t-1 and t-2
  #4 + #6a r3_size_vol    with round 2's size-weighted positions
  #4 + #6b r3_size_skip2  with round 2's size-weighted positions

  .venv/bin/python research/round3.py schedules NAME...   the 5 rebalance schedules (baseline and variants)
  .venv/bin/python research/round3.py walkforward NAME    walk-forward from 2018-07-01
  .venv/bin/python research/round3.py trials NAME         full-sample Sharpe of the 12 grid settings
  .venv/bin/python research/round3.py grade               writes backtest_results/round3.{json,md}
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402  (shared runners, frozen inputs, metrics)
from data import risk_free_daily  # noqa: E402
from evaluation import grade  # noqa: E402
import modes as risk_modes  # noqa: E402

RESULTS, BASELINE, CUT = R1.RESULTS, R1.BASELINE, R1.CUT
ROUND = 3
OUT = RESULTS / "round3"
VARIANTS = ["r3_vol_score", "r3_skip2", "r3_size_vol", "r3_size_skip2"]
TITLE = "the signal (#6) alone and with size-weighting (#4)"


def pool_mean_after(round_no):
    """Mean of the cross-trial Sharpe pool after a given round, rebuilt the way each round pooled it."""
    m = float(np.mean([r["Sharpe"] for r in json.loads((RESULTS / "trial_sharpes.json").read_text())]))
    n = R1.OLD_TRIALS["pool"]
    for k in range(1, round_no + 1):
        t = json.loads((RESULTS / f"round{k}.json").read_text())["trials"]
        added = t["pool"] - n
        m, n = (n * m + added * t["new_mean"]) / t["pool"], t["pool"]
    return m


def trial_pool():
    prev = json.loads((RESULTS / f"round{ROUND - 1}.json").read_text())["trials"]
    n0, v0, m0 = prev["pool"], prev["variance"], pool_mean_after(ROUND - 1)
    new = []
    for v in VARIANTS:
        new += [r["Sharpe"] for r in json.loads((OUT / f"{v}_trials.json").read_text())]
        new.append(json.loads((OUT / f"{v}_schedules.json").read_text())[0]["full"]["Sharpe"])
    n1, m1, v1 = len(new), float(np.mean(new)), float(np.var(new, ddof=1))
    mean = (n0 * m0 + n1 * m1) / (n0 + n1)
    pooled = ((n0 - 1) * v0 + (n1 - 1) * v1 + n0 * (m0 - mean) ** 2 + n1 * (m1 - mean) ** 2) / (n0 + n1 - 1)
    return {"count": prev["count"] + n1, "variance": pooled, "pool": n0 + n1, "new_mean": m1, "new_variance": v1}


def cmd_grade():
    S = R1.inputs()
    bench = S["bench"]
    names = [BASELINE] + VARIANTS
    sched = {n: json.loads((OUT / f"{n}_schedules.json").read_text()) for n in names}
    wf = {n: R1.walkforward_stats(n, bench) for n in names}
    trials = trial_pool()
    r1base = json.loads((RESULTS / "round1" / f"{BASELINE}_schedules.json").read_text())
    checks = {"schedules_max_sharpe_diff": max(abs(a["full"]["Sharpe"] - b["full"]["Sharpe"]) for a, b in zip(sched[BASELINE], r1base))}

    def med(rows, period, key):
        return float(np.median([r[period][key] for r in rows]))

    base = sched[BASELINE]
    out = {"round": ROUND, "baseline": BASELINE, "inputs_end": S["close"].index[-1].date().isoformat(), "cut": CUT,
           "checks": checks, "trials": trials, "variants": {}}
    for name in names:
        rows, info = sched[name], risk_modes.mode_info(name)
        eq = pd.read_csv(OUT / f"{name}_curve_live.csv", index_col=0, parse_dates=True)["equity"]
        g = grade(eq, bench, risk_free_daily(bench, eq.index), n_trials=trials["count"], trial_var=trials["variance"])
        res = {"label": info.get("label", name), "version": info.get("version"), "description": info.get("description", ""),
               "runs": rows, "walkforward": wf[name],
               "median": {p: {k: med(rows, p, k) for k in ("CAGR", "Sharpe", "Max drawdown", "Volatility", "Worst month")}
                          for p in ("full", "to_2025")},
               "live": {"grade": {"sharpe": g["sharpe"]["sharpe"], "se": g["sharpe"]["se"], "dsr": g["sharpe"].get("dsr"),
                                  "sr0": g["sharpe"].get("sr0"), "ir": {b: v["ir"] for b, v in g["vs"].items()},
                                  "active": {b: v["active"] for b, v in g["vs"].items()}}},
               "yearly": {int(y): float(v) for y, v in R1.yearly(name, OUT).items()},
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
    (RESULTS / f"round{ROUND}.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / f"round{ROUND}.md").write_text(report(out))
    print(report(out))


def report(o):
    v, b = o["variants"], o["variants"][o["baseline"]]
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    lines = [f"# Round {ROUND}: {TITLE} (prices through {o['inputs_end']})", "",
             "Pre-registered bar (journey.yaml, 2026-10-01, the same as rounds 1-2): a variant passes only if (1) its Sharpe "
             "beats the baseline on at least 4 of the 5 rebalance schedules, (2) its walk-forward Sharpe is not lower, (3) its "
             "median worst drawdown is no deeper, and (4) all three also hold on 2015-2025 alone.", "",
             "| Variant | Sharpe wins (full / to 2025) | Walk-forward Sharpe (full / to 2025) | Median worst drawdown (full / to 2025) | Passes |",
             "|---|---|---|---|---|",
             f"| Baseline: Focused, 4 tranches | | {b['walkforward']['full']['Sharpe']:.2f} / {b['walkforward']['to_2025']['Sharpe']:.2f} | "
             f"{pct(b['median']['full']['Max drawdown'])} / {pct(b['median']['to_2025']['Max drawdown'])} | |"]
    for n in VARIANTS:
        t = v[n]["tests"]
        lines.append(f"| {v[n]['label']} | {t['full']['sharpe_wins']}/5 {mark(t['full']['schedules_pass'])} · "
                     f"{t['to_2025']['sharpe_wins']}/5 {mark(t['to_2025']['schedules_pass'])} | "
                     f"{t['full']['walkforward_sharpe']:.2f} {mark(t['full']['walkforward_pass'])} · "
                     f"{t['to_2025']['walkforward_sharpe']:.2f} {mark(t['to_2025']['walkforward_pass'])} | "
                     f"{pct(t['full']['median_drawdown'])} {mark(t['full']['drawdown_pass'])} · "
                     f"{pct(t['to_2025']['median_drawdown'])} {mark(t['to_2025']['drawdown_pass'])} | "
                     f"**{'yes' if v[n]['passes'] else 'no'}** |")
    lines += ["", "## Medians across the 5 schedules", "",
              "| Variant | CAGR | Sharpe | Volatility | Worst drawdown | Worst month | CAGR to 2025 | Sharpe to 2025 | Turnover | "
              "Walk-forward CAGR | Deflated Sharpe (live schedule) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for n in [o["baseline"]] + VARIANTS:
        x = v[n]
        mf, m25 = x["median"]["full"], x["median"]["to_2025"]
        label = "Baseline: Focused, 4 tranches" if n == o["baseline"] else x["label"]
        lines.append(f"| {label} | {pct(mf['CAGR'])} | {mf['Sharpe']:.2f} | {pct(mf['Volatility'])} | {pct(mf['Max drawdown'])} | "
                     f"{pct(mf['Worst month'])} | {pct(m25['CAGR'])} | {m25['Sharpe']:.2f} | {x['turnover']:.0%} | "
                     f"{pct(x['walkforward']['full']['CAGR'])} | {x['live']['grade']['dsr']:.0%} |")
    lines += ["", "## Calendar years (median across the 5 schedules): baseline return, then each variant minus the baseline", "",
              "| Year | Baseline | " + " | ".join(v[n]["label"] for n in VARIANTS) + " |", "|---|---|" + "---|" * len(VARIANTS)]
    for y in sorted(b["yearly"]):
        lines.append(f"| {y} | {b['yearly'][y]:+.1%} | " + " | ".join(f"{v[n]['yearly'][y] - b['yearly'][y]:+.1%}" for n in VARIANTS) + " |")
    kinds = sorted({k for n in [o["baseline"]] + VARIANTS for k in v[n]["exits_per_year"]})
    lines += ["", "## Sales per year by reason (median across the 5 schedules)", "",
              "| Reason | Baseline | " + " | ".join(v[n]["label"] for n in VARIANTS) + " |", "|---|---|" + "---|" * len(VARIANTS)]
    for k in kinds:
        lines.append(f"| {k} | " + " | ".join(f"{v[n]['exits_per_year'].get(k, 0):.1f}" for n in [o["baseline"]] + VARIANTS) + " |")
    t = o["trials"]
    lines += ["", f"Trials: {t['count']} after this round ({len(VARIANTS)} variants + {12 * len(VARIANTS)} walk-forward settings); cross-trial Sharpe variance "
              f"{t['variance']:.4f} over {t['pool']} values. Check: the baseline's 5 schedules reproduce round 1's to "
              f"{o['checks']['schedules_max_sharpe_diff']:.1e} Sharpe."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    {"schedules": lambda: R1.cmd_schedules(args or [BASELINE] + VARIANTS, out=OUT),
     "walkforward": lambda: R1.cmd_walkforward(args[0], out=OUT),
     "trials": lambda: R1.cmd_trials(args[0], out=OUT),
     "grade": cmd_grade}[cmd]()
