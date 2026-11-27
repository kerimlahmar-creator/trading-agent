"""Round 2 experiments (2026-10-01): the rest of groups A-C from the 2026-10-01 list, graded against Focused, 4 tranches
on round 1's bar and round 1's frozen data (journey/journey.yaml, "Round 2 pre-registered").

  #4       r2_size_weight     new buys weighted by momentum score x company size
  #9       r2_account_ladder  one account-wide drawdown ladder whose -30% step moves to cash
  #2a + #9 r2_stops_ladder    round 1's ranking-confirmed stops with #9's ladder
  #10      r2_spmo_50/_70     the baseline's results blended with SPMO (50/50 and 70/30), rebalanced monthly

A variant passes only if all four hold: (1) higher Sharpe than the baseline on at least 4 of the 5 rebalance schedules,
(2) walk-forward Sharpe not lower, (3) median worst drawdown no deeper, (4) tests 1-3 again on 2015-2025. #10 is
judged from SPMO's first day (2015-10-09) against the baseline over the same window.

  .venv/bin/python research/round2.py schedules NAME...   the 5 rebalance schedules (baseline and rule changes)
  .venv/bin/python research/round2.py walkforward NAME    walk-forward from 2018-07-01
  .venv/bin/python research/round2.py trials NAME         full-sample Sharpe of the 12 grid settings
  .venv/bin/python research/round2.py blend               #10, from the baseline's schedules and walk-forward
  .venv/bin/python research/round2.py grade               writes backtest_results/round2.{json,md}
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
from mandate import load_mandate  # noqa: E402
import modes as risk_modes  # noqa: E402

RESULTS, BASELINE, CUT, WF_START = R1.RESULTS, R1.BASELINE, R1.CUT, R1.WF_START
OUT = RESULTS / "round2"
ENGINE = ["r2_size_weight", "r2_account_ladder", "r2_stops_ladder"]
BLENDS = {"r2_spmo_50": 0.5, "r2_spmo_70": 0.7}          # SPMO's share
BLEND_INFO = {
    "r2_spmo_50": {"label": "#10 SPMO plus the agent, 50/50", "version": "r2-10a"},
    "r2_spmo_70": {"label": "#10 SPMO plus the agent, 70/30", "version": "r2-10b"},
}
VARIANTS = ENGINE + list(BLENDS)


def cost_per_side():
    c = load_mandate(BASELINE)["costs"]
    return (c.get("exchange_fee_bps", 0) + c["assumed_slippage_bps"]) / 10_000


def blend_curve(agent, spmo, share, cost):
    """`share` in SPMO and the rest in the agent, rebalanced at the close of each month's first trading day, paying
    `cost` per side on the amount moved. Starts on SPMO's first day with data."""
    s = spmo.dropna()
    idx = agent.dropna().index
    idx = idx[idx >= s.index[0]]
    a, s = agent.reindex(idx), s.reindex(idx).ffill()
    ra, rs = a.pct_change().fillna(0.0).to_numpy(), s.pct_change().fillna(0.0).to_numpy()
    first = ~idx.to_period("M").duplicated()
    va, vs = (1 - share) * R1.CAPITAL, share * R1.CAPITAL
    out = np.empty(len(idx))
    for k in range(len(idx)):
        if k:
            va, vs = va * (1 + ra[k]), vs * (1 + rs[k])
            if first[k]:
                tot = va + vs
                tot -= 2 * cost * abs(vs - share * tot)
                va, vs = (1 - share) * tot, share * tot
        out[k] = va + vs
    return pd.Series(out, index=idx)


def cmd_blend():
    S = R1.inputs()
    spmo, cost = S["bench"]["SPMO"], cost_per_side()
    base_runs = json.loads((OUT / f"{BASELINE}_schedules.json").read_text())
    base_eq = pd.read_csv(OUT / f"{BASELINE}_equity_schedules.csv", index_col=0, parse_dates=True)
    wf_eq = pd.read_csv(RESULTS / f"walkforward_{WF_START}_{BASELINE}_equity.csv", index_col=0, parse_dates=True)
    wf_folds = pd.read_csv(RESULTS / f"walkforward_{WF_START}_{BASELINE}_folds.csv")
    for name, share in BLENDS.items():
        runs, curves = [], {}
        for col, br in zip(base_eq.columns, base_runs):
            agent = base_eq[col]
            b = blend_curve(agent, spmo, share, cost)
            base = agent.loc[b.index[0]:]
            runs.append({"shift": br["shift"], "days": br["days"], "window_start": b.index[0].date().isoformat(),
                         "full": R1.metrics(b, S["bench"]), "to_2025": R1.metrics(b.loc[:CUT], S["bench"]),
                         "base_full": R1.metrics(base, S["bench"]), "base_to_2025": R1.metrics(base.loc[:CUT], S["bench"]),
                         "avg_invested": None, "invested_risk_on": None, "avg_positions": None, "stop_vetoes": 0,
                         "turnover": None, "sweep_turnover": 0.0, "buys_per_year": None, "exits_per_year": {}})
            curves[col] = b
        pd.DataFrame(curves).to_csv(OUT / f"{name}_equity_schedules.csv")
        curves[base_eq.columns[0]].rename("equity").to_frame().to_csv(OUT / f"{name}_curve_live.csv")
        (OUT / f"{name}_schedules.json").write_text(json.dumps(R1.clean(runs), indent=1))
        # walk-forward: the baseline's blind-test results blended with SPMO, scored on the same quarters
        oos = blend_curve(wf_eq["Walk-forward OOS"], spmo, share, cost)
        pd.DataFrame({"Walk-forward OOS": oos, "SPY buy & hold": wf_eq["SPY buy & hold"].reindex(oos.index)}).to_csv(
            RESULTS / f"walkforward_{WF_START}_{name}_equity.csv")
        folds = wf_folds.copy()
        for k, test in folds["Test"].items():
            t0, t1 = (pd.Timestamp(x.strip()) for x in test.split("→"))
            before = oos.loc[:t0 - pd.Timedelta(days=1)]
            folds.loc[k, "Test return"] = oos.loc[:t1].iloc[-1] / before.iloc[-1] - 1
        folds["Chosen parameters"] = f"SPMO {share:.0%} + " + folds["Chosen parameters"]
        folds.to_csv(RESULTS / f"walkforward_{WF_START}_{name}_folds.csv", index=False)
        print(name, "blend done", file=sys.stderr)


def trial_pool():
    """Round 1's pool (count, variance, and its mean rebuilt the way round 1 built it) plus this round's 41 Sharpe
    ratios: the three rule changes, their 36 grid settings, and the two blends on the live schedule."""
    r1 = json.loads((RESULTS / "round1.json").read_text())["trials"]
    first_mean = float(np.mean([r["Sharpe"] for r in json.loads((RESULTS / "trial_sharpes.json").read_text())]))
    n0, v0 = r1["pool"], r1["variance"]
    m0 = (R1.OLD_TRIALS["pool"] * first_mean + (n0 - R1.OLD_TRIALS["pool"]) * r1["new_mean"]) / n0
    new = []
    for v in ENGINE:
        new += [r["Sharpe"] for r in json.loads((OUT / f"{v}_trials.json").read_text())]
    for v in VARIANTS:
        new.append(json.loads((OUT / f"{v}_schedules.json").read_text())[0]["full"]["Sharpe"])
    n1, m1, v1 = len(new), float(np.mean(new)), float(np.var(new, ddof=1))
    mean = (n0 * m0 + n1 * m1) / (n0 + n1)
    pooled = ((n0 - 1) * v0 + (n1 - 1) * v1 + n0 * (m0 - mean) ** 2 + n1 * (m1 - mean) ** 2) / (n0 + n1 - 1)
    return {"count": r1["count"] + n1, "variance": pooled, "pool": n0 + n1, "new_mean": m1, "new_variance": v1}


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

    def medof(rows, key):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return float(np.median(vals)) if vals else None

    out = {"round": 2, "baseline": BASELINE, "inputs_end": S["close"].index[-1].date().isoformat(), "cut": CUT,
           "checks": checks, "trials": trials, "variants": {}}
    base_yearly = R1.yearly(BASELINE, OUT)
    for name in names:
        rows = sched[name]
        info = BLEND_INFO.get(name) or risk_modes.mode_info(name)
        blend = name in BLENDS
        eq = pd.read_csv(OUT / f"{name}_curve_live.csv", index_col=0, parse_dates=True)["equity"]
        g = grade(eq, bench, risk_free_daily(bench, eq.index), n_trials=trials["count"], trial_var=trials["variance"])
        start = rows[0].get("window_start")
        yr = R1.yearly(name, OUT)
        res = {"label": info.get("label", name), "version": info.get("version"),
               "description": info.get("description") or (
                   f"{BLENDS[name]:.0%} in SPMO and {1 - BLENDS[name]:.0%} in Focused, 4 tranches, rebalanced on the first "
                   "trading day of each month at 0.15% per side on the amount moved. Judged from SPMO's first day "
                   "(Oct 2015) against the baseline over the same window." if blend else ""),
               "window_start": start, "runs": rows, "walkforward": wf[name],
               "median": {p: {k: med(rows, p, k) for k in ("CAGR", "Sharpe", "Max drawdown", "Volatility", "Worst month")}
                          for p in ("full", "to_2025")},
               "live": {"grade": {"sharpe": g["sharpe"]["sharpe"], "se": g["sharpe"]["se"], "dsr": g["sharpe"].get("dsr"),
                                  "sr0": g["sharpe"].get("sr0"), "ir": {b: v["ir"] for b, v in g["vs"].items()},
                                  "active": {b: v["active"] for b, v in g["vs"].items()}}},
               "yearly": {int(y): float(v) for y, v in yr.items()},
               "exits_per_year": pd.DataFrame([r["exits_per_year"] for r in rows]).fillna(0).median().to_dict() if not blend else {},
               "turnover": medof(rows, "turnover"), "invested_risk_on": medof(rows, "invested_risk_on"),
               "avg_positions": medof(rows, "avg_positions")}
        if name != BASELINE:
            base_rows = ([{"full": r["base_full"], "to_2025": r["base_to_2025"]} for r in rows] if blend else sched[BASELINE])
            if blend:     # the baseline's calendar years over the blend's window (its first year starts in October)
                res["base_yearly"] = {int(y): float(v) for y, v in R1.yearly(BASELINE, OUT, start).items()}
                res["base_median"] = {p: {k: med(base_rows, p, k) for k in ("CAGR", "Sharpe", "Max drawdown")}
                                      for p in ("full", "to_2025")}
            tests = {}
            for p in ("full", "to_2025"):
                wins = sum(r[p]["Sharpe"] > b[p]["Sharpe"] for r, b in zip(rows, base_rows))
                tests[p] = {"sharpe_wins": int(wins), "schedules_pass": wins >= 4,
                            "walkforward_sharpe": wf[name][p]["Sharpe"], "baseline_walkforward_sharpe": wf[BASELINE][p]["Sharpe"],
                            "walkforward_pass": wf[name][p]["Sharpe"] >= wf[BASELINE][p]["Sharpe"],
                            "median_drawdown": med(rows, p, "Max drawdown"), "baseline_median_drawdown": med(base_rows, p, "Max drawdown"),
                            "drawdown_pass": med(rows, p, "Max drawdown") >= med(base_rows, p, "Max drawdown")}
            res["tests"] = tests
            res["passes"] = all(t["schedules_pass"] and t["walkforward_pass"] and t["drawdown_pass"] for t in tests.values())
            res["sharpe_diff"] = {p: [r[p]["Sharpe"] - b[p]["Sharpe"] for r, b in zip(rows, base_rows)] for p in ("full", "to_2025")}
        out["variants"][name] = res
    out["variants"][BASELINE]["yearly"] = {int(y): float(v) for y, v in base_yearly.items()}
    (RESULTS / "round2.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round2.md").write_text(report(out))
    print(report(out))


def report(o):
    v, b = o["variants"], o["variants"][o["baseline"]]
    pct = lambda x: "–" if x is None else f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    lines = [f"# Round 2: Focused, 4 tranches against four more ideas (prices through {o['inputs_end']})", "",
             "Pre-registered bar (journey.yaml, 2026-10-01, the same as round 1): a variant passes only if (1) its Sharpe beats "
             "the baseline on at least 4 of the 5 rebalance schedules, (2) its walk-forward Sharpe is not lower, (3) its "
             "median worst drawdown is no deeper, and (4) all three also hold on 2015-2025 alone. #10 is measured from "
             "SPMO's first day (2015-10-09) against the baseline over the same window.", "",
             "| Variant | Sharpe wins (full / to 2025) | Walk-forward Sharpe (full / to 2025) | Median worst drawdown (full / to 2025) | Passes |",
             "|---|---|---|---|---|",
             f"| Baseline: Focused, 4 tranches | | {b['walkforward']['full']['Sharpe']:.2f} / {b['walkforward']['to_2025']['Sharpe']:.2f} | "
             f"{pct(b['median']['full']['Max drawdown'])} / {pct(b['median']['to_2025']['Max drawdown'])} | |"]
    for n in VARIANTS:
        t = v[n]["tests"]
        base_dd = (f" (baseline {pct(t['full']['baseline_median_drawdown'])})" if n in BLENDS else "")
        lines.append(f"| {v[n]['label']} | {t['full']['sharpe_wins']}/5 {mark(t['full']['schedules_pass'])} · "
                     f"{t['to_2025']['sharpe_wins']}/5 {mark(t['to_2025']['schedules_pass'])} | "
                     f"{t['full']['walkforward_sharpe']:.2f} {mark(t['full']['walkforward_pass'])} · "
                     f"{t['to_2025']['walkforward_sharpe']:.2f} {mark(t['to_2025']['walkforward_pass'])} | "
                     f"{pct(t['full']['median_drawdown'])} {mark(t['full']['drawdown_pass'])} · "
                     f"{pct(t['to_2025']['median_drawdown'])} {mark(t['to_2025']['drawdown_pass'])}{base_dd} | "
                     f"**{'yes' if v[n]['passes'] else 'no'}** |")
    lines += ["", "## Medians across the 5 schedules", "",
              "| Variant | CAGR | Sharpe | Volatility | Worst drawdown | Worst month | CAGR to 2025 | Sharpe to 2025 | Turnover | "
              "Walk-forward CAGR | Deflated Sharpe (live schedule) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for n in [o["baseline"]] + VARIANTS:
        x = v[n]
        mf, m25 = x["median"]["full"], x["median"]["to_2025"]
        label = "Baseline: Focused, 4 tranches" if n == o["baseline"] else x["label"]
        lines.append(f"| {label} | {pct(mf['CAGR'])} | {mf['Sharpe']:.2f} | {pct(mf['Volatility'])} | {pct(mf['Max drawdown'])} | "
                     f"{pct(mf['Worst month'])} | {pct(m25['CAGR'])} | {m25['Sharpe']:.2f} | "
                     f"{'–' if x['turnover'] is None else format(x['turnover'], '.0%')} | {pct(x['walkforward']['full']['CAGR'])} | "
                     f"{x['live']['grade']['dsr']:.0%} |")
    for n in BLENDS:
        bm = v[n]["base_median"]["full"]
        lines.append(f"| ↳ baseline over #10's window (from {v[n]['window_start']}) | {pct(bm['CAGR'])} | {bm['Sharpe']:.2f} | | "
                     f"{pct(bm['Max drawdown'])} | | | | | | |")
        break
    years = sorted(b["yearly"])
    lines += ["", "## Calendar years (median across the 5 schedules): baseline return, then each variant minus the baseline", "",
              "| Year | Baseline | " + " | ".join(v[n]["label"] for n in VARIANTS) + " |", "|---|---|" + "---|" * len(VARIANTS)]
    for y in years:
        cells = []
        for n in VARIANTS:
            base_y = v[n].get("base_yearly", b["yearly"]).get(y)
            cells.append("–" if y not in v[n]["yearly"] or base_y is None else f"{v[n]['yearly'][y] - base_y:+.1%}")
        lines.append(f"| {y} | {b['yearly'][y]:+.1%} | " + " | ".join(cells) + " |")
    kinds = sorted({k for n in [o["baseline"]] + ENGINE for k in v[n]["exits_per_year"]})
    lines += ["", "## Sales per year by reason (median across the 5 schedules; stock trades only)", "",
              "| Reason | Baseline | " + " | ".join(v[n]["label"] for n in ENGINE) + " |", "|---|---|" + "---|" * len(ENGINE)]
    for k in kinds:
        lines.append(f"| {k} | " + " | ".join(f"{v[n]['exits_per_year'].get(k, 0):.1f}" for n in [o["baseline"]] + ENGINE) + " |")
    t = o["trials"]
    lines += ["", f"Trials: {t['count']} after this round (5 variants + 36 walk-forward settings); cross-trial Sharpe variance "
              f"{t['variance']:.4f} over {t['pool']} values. Check: the baseline's 5 schedules reproduce round 1's to "
              f"{o['checks']['schedules_max_sharpe_diff']:.1e} Sharpe. #10's 2015 row covers October to December only."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    {"schedules": lambda: R1.cmd_schedules(args or [BASELINE] + ENGINE, out=OUT),
     "walkforward": lambda: R1.cmd_walkforward(args[0], out=OUT),
     "trials": lambda: R1.cmd_trials(args[0], out=OUT),
     "blend": cmd_blend, "grade": cmd_grade}[cmd]()
