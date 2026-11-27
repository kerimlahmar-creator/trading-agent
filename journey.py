"""Build the strategy journey dashboard.

Reads journey/journey.yaml (the log of every change) and risk_modes.yaml (the agent's risk modes), backtests
EVERY mode on the point-in-time universe, grades each against SPY / SPMO / MTUM, adds the saved walk-forward
and rebalance-day robustness results, the live Alpaca paper account (broker_state/), and writes:
  journey/journey.json          the dashboard's data
  journey/dashboard.html        the page to publish (an Artifact page fragment, data embedded)
  journey/dashboard_local.html  the same page as a standalone file for a local browser

The first time a mode's version is built its numbers are frozen in journey/snapshots/<version>.json, so the
scoreboard keeps each version's results after the code moves on. If a mode's trading rules change but its
version in risk_modes.yaml doesn't, the build warns.

Walk-forward and robustness results are read from backtest_results/ (they take minutes to compute):
  .venv/bin/python walkforward.py --start 2018-07-01 --mode <mode>
  .venv/bin/python research/mode_robustness.py

Usage: .venv/bin/python journey.py
       .venv/bin/python journey.py --restamp "why"   after a code change verified NOT to change any mode's trades:
                                                     records the new fingerprint (and the reason) on frozen snapshots
"""
import hashlib
import inspect
import json
import math
import sys
import warnings
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

warnings.filterwarnings("ignore")
import backtest  # noqa: E402
import modes as risk_modes  # noqa: E402
import tranche_ledger  # noqa: E402
import strategy  # noqa: E402
from data import DATA_DIR, load_benchmarks, risk_free_daily  # noqa: E402
from evaluation import grade, load_trials, performance  # noqa: E402
from mandate import load_mandate  # noqa: E402

ROOT = Path(__file__).parent
JOURNEY = ROOT / "journey"
SNAPSHOTS = JOURNEY / "snapshots"
STATE_DIR = ROOT / "broker_state"
RESULTS = ROOT / "backtest_results"
TEMPLATE = JOURNEY / "dashboard_template.html"
TRADING_SECTIONS = ("universe", "portfolio", "risk", "horizon", "exits", "tax", "costs")
BENCH = ("SPY", "SPMO", "MTUM")
WF_START = "2018-07-01"


def rules_hash(params, mandate):
    """Fingerprint of everything that changes what a mode trades (labels and versions excluded)."""
    blob = json.dumps({"params": {k: v for k, v in params.items() if k != "_mode"},
                       "mandate": {k: mandate[k] for k in TRADING_SECTIONS},
                       "code": inspect.getsource(strategy)}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def clean(x):
    """JSON-safe: NaN/inf -> None, numpy -> python, dates -> ISO strings."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (pd.Timestamp, datetime)):
        return x.date().isoformat()
    if isinstance(x, date):
        return x.isoformat()
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def monthly(series):
    s = series.dropna()
    m = s.resample("ME").last()
    m.iloc[-1] = s.iloc[-1]
    m.index = list(m.index[:-1]) + [s.index[-1]]
    return [[d.date().isoformat(), round(float(v), 2)] for d, v in m.items()]


def worst_month(eq):
    return eq.resample("ME").last().pct_change().min()


def mode_backtest(mode, bench, rf):
    curve, trades, _, _ = backtest.run("2015-01-01", universe="pit", mode=mode)
    eq = curve["equity"]
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    sells = trades[trades["action"].isin(["sell", "trim"])]
    return eq, {"perf": {**performance(eq, rf), "Worst month": worst_month(eq)},
                "grade": grade(eq, bench, rf),
                "turnover": sells["value"].abs().sum() / eq.mean() / years,
                "avg_positions": curve["positions"].mean(),
                "avg_invested": curve["invested"].mean()}


def walkforward_section(mode, rf):
    tag = f"walkforward_{WF_START}" + ("" if mode == "standard" else f"_{mode}")
    eq_path, fold_path = RESULTS / f"{tag}_equity.csv", RESULTS / f"{tag}_folds.csv"
    if not eq_path.exists() or not fold_path.exists():
        return None
    curves = pd.read_csv(eq_path, index_col=0, parse_dates=True)
    folds = pd.read_csv(fold_path)
    oos = curves["Walk-forward OOS"].dropna()
    fixed_col = next((c for c in curves if c.startswith("Fixed")), None)
    spy = curves["SPY buy & hold"].dropna()
    out = {"span": [oos.index[0], oos.index[-1]], "oos": performance(oos, rf), "spy": performance(spy, rf),
           "fixed": performance(curves[fixed_col].dropna(), rf) if fixed_col else None,
           "folds": len(folds), "beat_spy": int((folds["Test return"] > folds["SPY test return"]).sum()),
           "best": folds["Test return"].max(), "worst": folds["Test return"].min(),
           "top_params": folds["Chosen parameters"].value_counts().head(3).to_dict(),
           "distinct_params": int(folds["Chosen parameters"].nunique()),
           "curve": monthly(oos / oos.iloc[0] * 100_000), "spy_curve": monthly(spy / spy.iloc[0] * 100_000)}
    return out


def live_section(bench, live_mode):
    path = STATE_DIR / "equity.csv"
    if not path.exists():
        return None
    eq = pd.read_csv(path, parse_dates=["date"]).drop_duplicates("date", keep="last").set_index("date")
    series = eq["broker_equity"].astype(float)
    # the first row is the starting snapshot (before any trade), so trading days = rows - 1
    _, since, before = risk_modes.active_history()
    out = {"mode": live_mode, "mode_since": since, "previous_mode": before,
           "previous_label": risk_modes.mode_info(before).get("label") if before else None,
           "start": series.index[0], "days": len(series) - 1, "equity": series.iloc[-1],
           "start_equity": series.iloc[0], "return": series.iloc[-1] / series.iloc[0] - 1,
           "series": {"standard": [[d.date().isoformat(), v] for d, v in series.items()]}, "vs": {}}
    for b in BENCH:
        px = bench[b].reindex(series.index).ffill()
        if px.notna().all():
            out["series"][b] = [[d.date().isoformat(), round(float(v), 2)] for d, v in (series.iloc[0] * px / px.iloc[0]).items()]
            out["vs"][b] = px.iloc[-1] / px.iloc[0] - 1
    raw = tranche_ledger.load(STATE_DIR / "state.json")
    state = tranche_ledger.merge(raw) if raw.get("format") == "tranches" else raw
    if raw.get("format") == "tranches":
        out["tranches"] = [{"tranche": j + 1, "day": d, "positions": len(st["positions"]),
                            "switched": not st.get("transition"),
                            "last_rebalance": st.get("last_rebalance")}
                           for j, (d, st) in enumerate(zip(raw["tranche_days"], raw["tranches"]))]
    close, _ = pd.read_pickle(DATA_DIR / "prices_recent.pkl")
    last = close.iloc[-1]
    sectors = pd.read_csv(DATA_DIR / "universe.csv").set_index("ticker")["sector"]
    mandate = load_mandate(live_mode)
    excluded = strategy.excluded_tickers(mandate, close.index[-1])
    price = lambda t, p: float(last.get(t, p.get("last_price", p["avg_cost"])))  # noqa: E731
    total = state["cash"] + sum(p["shares"] * price(t, p) for t, p in state["positions"].items())
    holdings = []
    for t, p in state["positions"].items():
        px = price(t, p)
        stop = max(p["avg_cost"] * (1 - mandate["risk"]["position_stop_loss"]),
                   p["high"] * (1 - mandate["risk"]["position_trailing_stop"]))
        holdings.append({"ticker": t, "sector": sectors.get(t, "?"), "weight": p["shares"] * px / total,
                         "pnl": px / p["avg_cost"] - 1, "stop_gap": px / stop - 1, "since": str(p["entry_date"])[:10],
                         "note": f"sell at next run: {excluded[t]}" if t in excluded else ""})
    out.update(holdings=sorted(holdings, key=lambda h: -h["weight"]), cash_weight=state["cash"] / total,
               prices_as_of=close.index[-1])
    fills = STATE_DIR / "fills.csv"
    if fills.exists():
        f = pd.read_csv(fills)
        by = f.groupby("session").agg(n=("ticker", "size"), vs_open=("vs_open", "mean"), vs_close=("vs_close", "mean"),
                                      overnight=("overnight", "mean")).reset_index()
        out["execution"] = {"n": len(f), "vs_open": f["vs_open"].mean(), "vs_close": f["vs_close"].mean(),
                            "overnight": f["overnight"].mean(), "sessions": by.to_dict("records")}
    costs = mandate["costs"]
    out["cost_budget"] = (costs.get("exchange_fee_bps", 0) + costs["assumed_slippage_bps"]) / 10_000
    return out


def rules_summary(mode):
    """The risk parameters that differ between modes, for the side-by-side table."""
    m, p = load_mandate(mode), strategy.load_params(mode)
    ladder = m["risk"]["drawdown_ladder"]
    return {"max_drawdown": m["risk"]["max_drawdown_hard"], "ladder": [s["at"] for s in ladder],
            "stop_loss": m["risk"]["position_stop_loss"], "trailing_stop": m["risk"]["position_trailing_stop"],
            "positions": [m["portfolio"]["positions"]["min"], m["portfolio"]["positions"]["max"]],
            "target_positions": p["selection"]["target_positions"],
            "max_weight": m["portfolio"]["position_size"]["max_weight"],
            "sector_max": m["portfolio"]["sector"]["max_weight"],
            "risk_off_invested": p["regime"]["risk_off_invested"],
            "entry_hold": [p["selection"]["entry_rank_max"], p["selection"]["hold_rank_max"]],
            "tranche_days": strategy.schedule(m)}


def snapshot(info, rules, res):
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    version = info["version"]
    path = SNAPSHOTS / f"{version}.json"
    if path.exists():
        snap = json.loads(path.read_text())
        if snap.get("rules_hash") not in (rules, "pre-journey"):
            print(f"WARNING: the {info['name']} mode's trading rules changed since {version} was frozen. Bump its "
                  "version in risk_modes.yaml and add a journey entry describing the change.", file=sys.stderr)
        return snap
    a, g = res["perf"], res["grade"]
    snap = clean({"version": version, "mode": info["name"], "mode_label": info.get("label", info["name"]),
                  "frozen": datetime.now(ZoneInfo("America/Los_Angeles")).date(), "rules_hash": rules,
                  "cagr": a["CAGR"], "sharpe": a["Sharpe"], "sharpe_se": g["sharpe"]["se"], "dsr": g["sharpe"].get("dsr"),
                  "max_drawdown": a["Max drawdown"], "volatility": a["Volatility"],
                  "ir": {b: v["ir"] for b, v in g["vs"].items()}, "trials": g["sharpe"].get("trials")})
    path.write_text(json.dumps(snap, indent=2))
    return snap


def restamp(reason):
    """Accept a verified behavior-preserving code change: update each frozen snapshot's fingerprint, keep a record."""
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    for name, info in risk_modes.modes().items():
        path = SNAPSHOTS / f"{info.get('version')}.json"
        if not path.exists():
            continue
        snap = json.loads(path.read_text())
        new = rules_hash(strategy.load_params(name), load_mandate(name))
        if snap.get("rules_hash") not in (new, "pre-journey"):
            snap.setdefault("restamped", []).append({"date": today, "from": snap["rules_hash"], "to": new, "reason": reason})
            snap["rules_hash"] = new
            path.write_text(json.dumps(snap, indent=2))
            print(f"re-stamped {info['version']} ({name}): {reason}")


def build():
    log = yaml.safe_load((JOURNEY / "journey.yaml").read_text())
    live_mode = risk_modes.active_mode()
    bench = load_benchmarks()
    rf = risk_free_daily(bench, bench.index)
    mode_data, curves = {}, {}
    for name, info in risk_modes.modes().items():
        info = {"name": name, **info}
        eq, res = mode_backtest(name, bench, rf)
        curves[name] = eq
        res.update(info={k: info.get(k) for k in ("name", "version", "label", "description")},
                   live=name == live_mode, rules=rules_summary(name),
                   walkforward=walkforward_section(name, rf))
        snapshot(info, rules_hash(strategy.load_params(name), load_mandate(name)), res)
        mode_data[name] = res
    std = curves["standard"]
    biased, _, _, _ = backtest.run("2015-01-01", universe="today", mode="standard")
    bench_perf = {}
    for b in ("SPY", "SPMO", "MTUM", "RSP"):
        s = bench[b].reindex(std.index).ffill().dropna()
        bench_perf[b] = {**performance(s, rf), "Worst month": worst_month(s), "from": s.index[0]}
    start = max(std.index[0], bench["SPMO"].dropna().index[0])
    growth = {k: monthly(v.loc[start:] / v.loc[start:].iloc[0] * 100_000) for k, v in curves.items()}
    for b in BENCH:
        s = bench[b].reindex(std.index).ffill().loc[start:]
        growth[b] = monthly(s / s.iloc[0] * 100_000)
    dd = {k: monthly((v / v.cummax() - 1) * 100) for k, v in curves.items()}
    spy = bench["SPY"].reindex(std.index).ffill()
    dd["SPY"] = monthly((spy / spy.cummax() - 1) * 100)
    robust = RESULTS / "robustness_modes.json"
    snaps = sorted((json.loads(p.read_text()) for p in SNAPSHOTS.glob("*.json")),
                   key=lambda s: [int(x) for x in s["version"].lstrip("v").split(".")])
    n_trials, trial_var = load_trials()
    rounds = sorted(RESULTS.glob("round[0-9]*.json"))   # research/round<N>.py: one-change trials on the live mode
    data = clean({
        "built": datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d %H:%M PT"),
        "strategy": strategy.load_params("standard")["name"], "live_mode": live_mode,
        "mandate": {k: v for k, v in {
            "purpose": load_mandate(live_mode)["objectives"].get("purpose"),
            "benchmark": load_mandate(live_mode)["objectives"]["benchmark"],
            "expectation": load_mandate(live_mode)["objectives"].get("expectation", {}),
            "process": load_mandate(live_mode)["objectives"].get("success_criteria", {}).get("process", []),
            "min_years": load_mandate(live_mode)["objectives"].get("grading", {}).get("min_years", 3)}.items()},
        "trials": {"count": n_trials, "variance": trial_var, "note": log["trials"].get("note", "")},
        "span": [std.index[0], std.index[-1]], "modes": mode_data, "bench_perf": bench_perf,
        "biased_perf": performance(biased["equity"], rf), "growth_start": start, "growth": growth, "drawdown": dd,
        "robustness": json.loads(robust.read_text())["summary"] if robust.exists() else None,
        "robustness_runs": json.loads(robust.read_text())["runs"] if robust.exists() else [],
        "live": live_section(bench, live_mode), "snapshots": snaps,
        "experiments": [x for x in (json.loads(r.read_text()) for r in rounds) if "variants" in x] or None,   # gate-style rounds are logged only
        "entries": log["entries"], "backlog": log.get("backlog", []),
    })
    (JOURNEY / "journey.json").write_text(json.dumps(data, indent=1))
    page = TEMPLATE.read_text().replace("/*__JOURNEY_DATA__*/null", json.dumps(data).replace("</", "<\\/"))
    (JOURNEY / "dashboard.html").write_text(page)
    (JOURNEY / "dashboard_local.html").write_text(
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        "</head><body>\n" + page + "\n</body></html>\n")
    for name, res in mode_data.items():
        g, wf = res["grade"], res["walkforward"]
        print(f"{name} ({res['info']['version']}{', live' if res['live'] else ''}): backtest CAGR {res['perf']['CAGR']:.1%}, "
              f"Sharpe {g['sharpe']['sharpe']:.2f} ± {g['sharpe']['se']:.2f}, deflated {g['sharpe'].get('dsr', float('nan')):.0%}"
              + (f"; walk-forward CAGR {wf['oos']['CAGR']:.1%}, beat SPY in {wf['beat_spy']}/{wf['folds']} quarters" if wf else
                 "; no walk-forward results yet"))
    print("Built journey/dashboard.html" + (f"; live day {data['live']['days']}" if data["live"] else ""))
    if log.get("dashboard_url"):
        print(f"Republish to keep the shared page current: {log['dashboard_url']}")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--restamp":
        restamp(" ".join(sys.argv[2:]))
    build()
