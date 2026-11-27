"""Round 11 (2026-10-01): hold momentum winners overnight only (journey/journey.yaml, "Round 11 pre-registered").

On trading day k (1..5) of each month pick the top 100 point-in-time S&P 500 members by risk-adjusted 12-1 momentum
(equal weight; the pick is used from the next day). Every day buy them at the close and sell at the next open, 0.15% per
side. Gate 2003-01..2013-05 vs the same winners held around the clock; window 2015-10..2026-09 vs SPMO.
Info: results before costs and the break-even cost per side.

Data fix found after the first run: opens more than 2x or under half the same day's close are data errors (GR's opens
in 2003-2006 are about 10x its close) and are blanked, so those stock-nights drop out. The first run's gate on the raw
opens is kept in the results for the record; the verdict uses the fixed opens. Info: the gate again on 2007-2013.

  .venv/bin/python research/round11.py run
  .venv/bin/python research/round11.py costs   # info: the same tests at 0-15 basis points per side
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402
import round5 as R5  # noqa: E402
from data import pit_eligible, risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
COST, N = 0.0015, 100
GATE = ("2003-01-01", "2013-05-31")
LATE = ("2007-01-01", "2013-05-31")
WINDOW = ("2015-10-13", "2026-09-29")


def picks(close, members, k):
    """{decision date: list of tickers} on trading day k of each month."""
    rets = close.pct_change(fill_method=None)
    mom = close.shift(21) / close.shift(252) - 1
    sig = rets.rolling(252, min_periods=200).std()
    hist = close.notna().cumsum()
    md = month_day(close.index)
    out = {}
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({"c": close.iloc[i][m], "mom": mom.iloc[i][m], "sig": sig.iloc[i][m], "h": hist.iloc[i][m]})
        row = row[(row["c"] >= 5) & (row["h"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) >= N:
            out[d] = list((row["mom"] / row["sig"]).sort_values(ascending=False).index[:N])
    return out


def clean_opens(close, opens, lo=0.5, hi=2.0):
    """Blank opens outside [lo, hi] x the same day's close (data errors); returns (opens, {ticker: count})."""
    ratio = opens / close
    bad = (ratio < lo) | (ratio > hi)
    per = bad.sum()
    return opens.mask(bad), {t: int(n) for t, n in per[per > 0].sort_values(ascending=False).items()}


def simulate(close, opens, members, k):
    """Gross daily returns of the overnight-only portfolio and of the same picks held around the clock, plus the held
    portfolio's trading on each rebalance day (in units of one side's cost)."""
    p = picks(close, members, k)
    dates = close.index
    on_ret = (opens.shift(-1) / close - 1)          # close t -> open t+1, booked on day t+1
    cc_ret = close.pct_change(fill_method=None)       # close t-1 -> close t
    hold, prev = None, set()
    on, held, trades = {}, {}, {}
    pending = None
    for i in range(len(dates) - 1):
        d = dates[i]
        if pending is not None:                       # yesterday's pick takes effect at today's close
            new = set(pending)
            trades[d] = 2 * len(new ^ prev) / (2 * N) if prev else 1.0
            hold, prev, pending = list(new), new, None
            held[d] = held.get(d, 0.0)
        if d in p:
            pending = p[d]
        if hold is None:
            continue
        nxt = dates[i + 1]
        r_on = on_ret.loc[d, hold].dropna()
        on[nxt] = float(r_on.mean()) if len(r_on) else 0.0
        r_cc = cc_ret.loc[nxt, hold].dropna()
        held[nxt] = held.get(nxt, 0.0) + (float(r_cc.mean()) if len(r_cc) else 0.0)
    return pd.Series(on).sort_index(), pd.Series(held).sort_index(), pd.Series(trades, dtype=float)


def net(on, held, trades, cost):
    """Overnight pays two sides every day; held pays on its rebalance trading."""
    return on - 2 * cost, held - cost * trades.reindex(held.index, fill_value=0.0)


def grow(r):
    return (1 + r).cumprod() * 100_000


def breakeven(gross_on, target_cagr):
    """Cost per side at which the overnight portfolio's CAGR equals target_cagr."""
    yrs = (gross_on.index[-1] - gross_on.index[0]).days / 365.25
    lo, hi = 0.0, 0.01
    for _ in range(60):
        c = (lo + hi) / 2
        cagr = float(np.prod(1 + gross_on - 2 * c) ** (1 / yrs) - 1)
        lo, hi = (c, hi) if cagr > target_cagr else (lo, c)
    return (lo + hi) / 2


def gate(close, opens, members, rf, span=GATE):
    """Overnight-only vs the same winners held around the clock, medians over decision days 1-5."""
    rows = []
    for k in R5.DAYS:
        on0, held0, tr = simulate(close, opens, members, k)
        on, held = net(on0, held0, tr, COST)
        a, z = span
        series = {n: x.loc[a:z] for n, x in (("overnight", on), ("held", held), ("overnight_gross", on0), ("held_gross", held0))}
        st = {n: R5.stats(grow(x), rf) for n, x in series.items()}
        st["breakeven_vs_held"] = breakeven(series["overnight_gross"], st["held"]["CAGR"])
        rows.append({"k": k, **st})
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")}
           for n in ("overnight", "held", "overnight_gross", "held_gross")}
    checks = {"sharpe>=held+0.05": med["overnight"]["Sharpe"] >= med["held"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["overnight"]["Max drawdown"] >= med["held"]["Max drawdown"]}
    return {"span": list(span), "median": med, "runs": rows, "checks": checks, "passes": all(checks.values()),
            "breakeven_vs_held_median": float(np.median([r["breakeven_vs_held"] for r in rows]))}


def cmd_run():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    S = R1.inputs()
    sp = S["by_index"]["sp500"]

    # gate: as first run on the raw opens (for the record), then on the fixed opens (the verdict)
    G = pd.read_pickle(D / "round11_gate_prices.pkl")
    gc, go = G["close"], G["open"]
    go_fixed, gate_bad = clean_opens(gc, go)
    as_run = gate(gc, go, sp.members_on, rf)
    g = gate(gc, go_fixed, sp.members_on, rf)
    late = gate(gc, go_fixed, sp.members_on, rf, LATE)
    g.update(blanked_opens=gate_bad, late=late)

    # window
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    spmo = F["SPMO"].dropna()
    wc, wo = S["close"], S["opens"]
    wo, window_bad = clean_opens(wc, wo)
    curves, curves0, be = [], [], []
    for k in R5.DAYS:
        on0, held0, tr = simulate(wc, wo, members, k)
        on, _ = net(on0, held0, tr, COST)
        a, z = WINDOW
        curves.append(grow(on.loc[a:z]))
        curves0.append(grow(on0.loc[a:z]))
        be.append(breakeven(on0.loc[a:z], R5.stats(spmo.loc[a:z], rf)["CAGR"]))
    res = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
    gross = R5.judge(curves0, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: res["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in res["runs"]])) for p in ("full", "to_2025")}
    w_ok = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
            (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", res["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", res["tests"][p]["drawdown_pass"]))}
    out = {"round": 11, "gate_as_run": as_run, "gate": g,
           "window": {"median": res["median"], "gross_median": gross["median"], "gap": gap, "tests": res["tests"], "checks": w_ok,
                      "passes": all(w_ok.values()), "spmo": R5.stats(spmo.loc[WINDOW[0]:], rf),
                      "breakeven_vs_spmo_median": float(np.median(be)), "blanked_opens": window_bad}}
    out["passes"] = out["gate"]["passes"] and out["window"]["passes"]
    (RESULTS / "round11.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round11.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w, a = o["gate"], o["window"], o["gate_as_run"]

    def table(x):
        rows = ["| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for n, lab in (("overnight", "Overnight only, 0.15% per side"), ("held", "Same winners held around the clock"),
                       ("overnight_gross", "Overnight only, before costs (info)"), ("held_gross", "Held, before costs (info)")):
            m = x["median"][n]
            rows.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        return rows

    bad = ", ".join(f"{t} {n}" for t, n in g["blanked_opens"].items())
    late = g["late"]["median"]
    lines = ["# Round 11: momentum winners held overnight only", "",
             f"## Gate, 2003-01 to 2013-05 (bad opens removed): {'PASSES' if g['passes'] else 'fails'}", ""] + table(g) + [
             "", f"- Break-even cost per side to match the held portfolio's return: {g['breakeven_vs_held_median'] * 1e4:.1f} basis points "
             f"(the test uses {COST * 1e4:.0f})", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()),
             f"- 2007-01 to 2013-05 alone (info): overnight before costs {pct(late['overnight_gross']['CAGR'])} a year "
             f"(Sharpe {late['overnight_gross']['Sharpe']:.2f}) vs held {pct(late['held']['CAGR'])} ({late['held']['Sharpe']:.2f}) after costs", "",
             "### Data problem found after the first run", "",
             f"The first run used the raw opens and showed a huge overnight edge. Nearly all of it came from opens far from the "
             f"same day's close, almost all one stock: GR (Goodrich), whose 2003-2006 opens are about 10x its close. Opens more "
             f"than 2x or under half the same day's close were removed ({bad}); the rule and the bar are unchanged. "
             f"First run on the raw opens, for the record ({'passes' if a['passes'] else 'fails'}):", ""] + table(a) + [
             "", f"## Window, 2015-10 to 2026-09 (vs SPMO): {'PASSES' if w['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Worst drawdown |", "|---|---|---|---|",
             f"| Overnight only, 0.15% per side (median) | {pct(w['median']['full']['CAGR'])} | {w['median']['full']['Sharpe']:.2f} | {pct(w['median']['full']['Max drawdown'])} |",
             f"| Overnight only, before costs (info) | {pct(w['gross_median']['full']['CAGR'])} | {w['gross_median']['full']['Sharpe']:.2f} | {pct(w['gross_median']['full']['Max drawdown'])} |",
             f"| SPMO | {pct(w['spmo']['CAGR'])} | {w['spmo']['Sharpe']:.2f} | {pct(w['spmo']['Max drawdown'])} |", "",
             f"- Break-even cost per side to match SPMO's return: {w['breakeven_vs_spmo_median'] * 1e4:.1f} basis points",
             f"- Same bad-open rule applied: {sum(w['blanked_opens'].values())} of about 3.5 million opens removed",
             "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), "",
             f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window)."]
    return "\n".join(lines) + "\n"


def cmd_costs():
    """Info (asked 2026-10-01): the gate and window at lower costs per side; same rule, same bars."""
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    S = R1.inputs()
    sp = S["by_index"]["sp500"]
    G = pd.read_pickle(D / "round11_gate_prices.pkl")
    gate_sims = [simulate(G["close"], clean_opens(G["close"], G["open"])[0], sp.members_on, k) for k in R5.DAYS]
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    win_sims = [simulate(S["close"], clean_opens(S["close"], S["opens"])[0], members, k) for k in R5.DAYS]
    spmo = F["SPMO"].dropna()
    md = lambda xs, m: float(np.median([x[m] for x in xs]))  # noqa: E731
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    lines = ["# Round 11 cost check: overnight momentum at lower trading costs (info)", "",
             "Same rule and bars as round 11; only the cost per side changes. The gate charges the held portfolio the same cost.", "",
             "| Cost per side | Gate: overnight | Gate: held | Gate | Window: overnight | Window checks passed |",
             "|---|---|---|---|---|---|"]
    for c in (0, 0.0001, 0.0002, 0.0003, 0.0005, 0.0010, COST):
        on_s, h_s = [], []
        for on0, h0, tr in gate_sims:
            on, h = net(on0, h0, tr, c)
            on_s.append(R5.stats(grow(on.loc[GATE[0]:GATE[1]]), rf))
            h_s.append(R5.stats(grow(h.loc[GATE[0]:GATE[1]]), rf))
        g_ok = md(on_s, "Sharpe") >= md(h_s, "Sharpe") + 0.05 and md(on_s, "Max drawdown") >= md(h_s, "Max drawdown")
        curves = [grow(net(on0, h0, tr, c)[0].loc[WINDOW[0]:WINDOW[1]]) for on0, h0, tr in win_sims]
        res = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
        oks = []
        for p_ in ("full", "to_2025"):
            gap = res["median"][p_]["Sharpe"] - float(np.median([r["bench_" + p_]["Sharpe"] for r in res["runs"]]))
            oks += [gap >= 0.05, res["tests"][p_]["sharpe_wins"] >= 4, res["tests"][p_]["drawdown_pass"]]
        w = res["median"]["full"]
        lines.append(f"| {c * 1e4:.0f} bp | {pct(md(on_s, 'CAGR'))}, Sharpe {md(on_s, 'Sharpe'):.2f}, DD {pct(md(on_s, 'Max drawdown'))} "
                     f"| {pct(md(h_s, 'CAGR'))}, Sharpe {md(h_s, 'Sharpe'):.2f} | {'passes' if g_ok else 'fails'} "
                     f"| {pct(w['CAGR'])}, Sharpe {w['Sharpe']:.2f}, DD {pct(w['Max drawdown'])} | {sum(oks)} of 6 |")
    sp_ = R5.stats(spmo.loc[WINDOW[0]:], rf)
    lines += ["", f"SPMO over the window: {pct(sp_['CAGR'])}, Sharpe {sp_['Sharpe']:.2f}, volatility {pct(sp_['Volatility'])}, "
              f"DD {pct(sp_['Max drawdown'])}. Overall pass needs the gate and all 6 window checks."]
    (RESULTS / "round11_costs.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    {"run": cmd_run, "costs": cmd_costs}[sys.argv[1]]()
