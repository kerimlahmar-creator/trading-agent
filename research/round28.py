"""Round 28 (2026-10-02, one-off lab round the user asked for): the avoid list, i.e. the market minus unprofitable
companies and aggressive asset-growers (journey/journey.yaml, "Round 28 pre-registered").

  Gate (monthly, Ken French 32 portfolios on size x operating profitability x investment, 2x4x4, before costs): keep
  every portfolio except the lowest OP quartile and the highest INV quartile (18 of 32), combined by market value
  (firms x average market cap, previous month). Universe = all 32 combined the same way. The previous-month weights
  make 1963-08 the first month. Checks: (1) Sharpe >= universe + 0.05, (2) worst drawdown no deeper than the
  universe's, (3) gain over the universe > 0 in 1963-08..1989-08 and 1989-09..2015-09, (4) Sharpe >= BIG HiPRIOR +
  0.05, (5) worst drawdown no deeper than BIG HiPRIOR's.
  Info: univariate exclusions within each French file (NI Hi 20, AC Hi 20, OP Lo 20, INV Hi 20), the avoided slice,
  and the universe's correlation with the Fama-French market.
  Window, only if the gate passes: an SEC-built point-in-time S&P 500 version, as pre-registered. It isn't built yet:
  if the gate passes it is written to that specification before it is run.

  .venv/bin/python research/round28.py run
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402
from round9 import read_monthly  # noqa: E402
from round10 import mstats  # noqa: E402

FR, RESULTS = HERE / "data" / "french", R1.RESULTS
GATE = ("1963-08", "2015-09")
HALVES = [("1963-08", "1989-08"), ("1989-09", "2015-09")]
TRIPLE = FR / "32_Portfolios_ME_OP_INV_2x4x4.csv"
UNIVARIATE = {   # file, returns header, size header, universe columns, excluded column, label
    "issuers": ("Portfolios_Formed_on_NI.csv", "Value Weighted Returns -- Monthly", "Average Firm Size",
                ["< 0", "ZERO", "Lo 20", "Qnt 2", "Qnt 3", "Qnt 4", "Hi 20"], "Hi 20", "top 20% share issuers"),
    "accruals": ("Portfolios_Formed_on_AC.csv", "Value Weighted Returns -- Monthly", "Average Firm Size",
                 ["Lo 20", "Qnt 2", "Qnt 3", "Qnt 4", "Hi 20"], "Hi 20", "top 20% accruals"),
    "unprofitable": ("Portfolios_Formed_on_OP.csv", "Value Weight Returns -- Monthly", "Average Firm Size",
                     ["Lo 20", "Qnt 2", "Qnt 3", "Qnt 4", "Hi 20"], "Lo 20", "bottom 20% profitability"),
    "investment": ("Portfolios_Formed_on_INV.csv", "Value Weight Returns -- Monthly", "Average Firm Size",
                   ["Lo 20", "Qnt 2", "Qnt 3", "Qnt 4", "Hi 20"], "Hi 20", "top 20% investment (asset growth)"),
}


def read_raw(path, header):
    """A monthly French section without the percent scaling (firm counts, average sizes); -99.99 / -999 = missing."""
    lines = Path(path).read_text().splitlines()
    start = next(i for i, l in enumerate(lines) if header in l)
    if "," not in lines[start]:
        start += 1
    rows = []
    for l in lines[start + 1:]:
        s = l.strip()
        if not s or not s[0].isdigit() or len(s.split(",")[0].strip()) != 6:
            break
        rows.append(l)
    cols = [c.strip() for c in lines[start].split(",")]
    df = pd.DataFrame([[x.strip() for x in r.split(",")] for r in rows], columns=["date"] + cols[1:])
    df.index = pd.PeriodIndex(pd.to_datetime(df.pop("date"), format="%Y%m"), freq="M")
    df = df.astype(float)
    return df.where(df > -99.99)


def combine(rets, caps, cols):
    """Value-weighted return of the union of `cols`, using the previous month's market values."""
    w = caps[cols].shift(1)
    r = rets[cols]
    w = w.where(r.notna() & w.notna(), 0.0)
    return (r.fillna(0.0) * w).sum(axis=1) / w.sum(axis=1).where(lambda x: x > 0)


def span(x, a, z):
    return x.loc[pd.Period(a, "M"):pd.Period(z, "M")]


def gate():
    rets = read_monthly(TRIPLE, "Average Value Weighted Returns -- Monthly")
    caps = read_raw(TRIPLE, "Number of Firms in Portfolios") * read_raw(TRIPLE, "Average Market Cap")
    cols = list(rets.columns)
    assert len(cols) == 32
    keep = [cols[s * 16 + (o - 1) * 4 + (i - 1)] for s in (0, 1) for o in (2, 3, 4) for i in (1, 2, 3)]
    avoid = [c for c in cols if c not in keep]
    pri = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    rf = ff["RF"]
    series = {"screen": combine(rets, caps, keep), "universe": combine(rets, caps, cols), "momentum": pri["BIG HiPRIOR"],
              "market": ff["Mkt-RF"] + ff["RF"], "avoided": combine(rets, caps, avoid)}
    series = {n: span(s, *GATE) for n, s in series.items()}
    assert all(s.notna().all() and len(s) == len(series["screen"]) for s in series.values()), "gaps in the gate data"
    full = {n: mstats(s, rf) for n, s in series.items()}
    halves = []
    for a, z in HALVES:
        h = {n: mstats(span(s, a, z), rf) for n, s in series.items()}
        h["gain_vs_universe"] = h["screen"]["Sharpe"] - h["universe"]["Sharpe"]
        h["gain_vs_momentum"] = h["screen"]["Sharpe"] - h["momentum"]["Sharpe"]
        halves.append({"span": [a, z], **h})
    checks = {"sharpe>=universe+0.05": full["screen"]["Sharpe"] >= full["universe"]["Sharpe"] + 0.05,
              "dd_no_deeper_than_universe": full["screen"]["Max drawdown"] >= full["universe"]["Max drawdown"],
              "gain_vs_universe_both_halves": all(h["gain_vs_universe"] > 0 for h in halves),
              "sharpe>=momentum+0.05": full["screen"]["Sharpe"] >= full["momentum"]["Sharpe"] + 0.05,
              "dd_no_deeper_than_momentum": full["screen"]["Max drawdown"] >= full["momentum"]["Max drawdown"]}
    share = caps[avoid].shift(1).sum(axis=1) / caps[cols].shift(1).sum(axis=1)
    info = {}
    for key, (fname, rh, sh, uni, out, label) in UNIVARIATE.items():
        r = read_monthly(FR / fname, rh)
        c = read_raw(FR / fname, "Number of Firms in Portfolios") * read_raw(FR / fname, sh)
        u, k = span(combine(r, c, uni), *GATE), span(combine(r, c, [x for x in uni if x != out]), *GATE)
        su, sk = mstats(u, rf), mstats(k, rf)
        info[key] = {"label": label, "universe": su, "kept": sk, "gain": sk["Sharpe"] - su["Sharpe"],
                     "excluded": mstats(span(r[out], *GATE), rf)}
    return {"full": full, "halves": halves, "checks": checks,
            "part1_beats_market": all(v for k, v in checks.items() if "universe" in k),
            "part2_beats_momentum": all(v for k, v in checks.items() if "momentum" in k),
            "passes": all(checks.values()), "avoided_share_of_value": float(span(share, *GATE).mean()),
            "corr_universe_ff_market": float(series["universe"].corr(series["market"])),
            "corr_screen_momentum": float(series["screen"].corr(series["momentum"])),
            "months": len(series["screen"]), "univariate": info}


def cmd_run():
    g = gate()
    out = {"round": 28, "gate": g, "window": None}
    if g["passes"]:
        sys.exit("The gate passed: build the pre-registered SEC window before running it (see the journey entry).")
    out["passes"] = False
    (RESULTS / "round28.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round28.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    g = o["gate"]
    lines = ["# Round 28: the avoid list (the market minus unprofitable companies and aggressive asset-growers)", "",
             f"## Gate, 1963-08 to 2015-09 (monthly, Ken French, before trading costs): {'PASSES' if g['passes'] else 'fails'}", "",
             f"- Part 1, does avoiding them beat the market? {'yes' if g['part1_beats_market'] else 'no'}. "
             f"Part 2, does it beat momentum? {'yes' if g['part2_beats_momentum'] else 'no'}.", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("screen", "Avoid list: all except lowest-profitability and highest-investment quartiles (18 of 32)"),
                   ("universe", "Universe: all 32 portfolios"), ("momentum", "Large-cap momentum (BIG HiPRIOR, SPMO stand-in)"),
                   ("market", "Info: Fama-French market"), ("avoided", "Info: the avoided slice (14 of 32)")):
        lines.append(row(lab, g["full"][n]))
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: avoid list Sharpe {h['screen']['Sharpe']:.2f} vs universe "
                     f"{h['universe']['Sharpe']:.2f} (gain {h['gain_vs_universe']:+.2f}) and momentum {h['momentum']['Sharpe']:.2f} "
                     f"(gain {h['gain_vs_momentum']:+.2f}); avoided slice {h['avoided']['Sharpe']:.2f}" for h in g["halves"]]
    lines += [f"- The avoided slice was {g['avoided_share_of_value']:.0%} of the universe's market value on average; universe "
              f"vs Fama-French market correlation {g['corr_universe_ff_market']:.3f}; avoid list vs momentum correlation "
              f"{g['corr_screen_momentum']:.2f}; {g['months']} months",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), "",
              "### Info: one exclusion at a time (each within its own French file)", "",
              "| Drop | Sharpe without them | Sharpe of the file's universe | Gain | The dropped group alone: CAGR, Sharpe |",
              "|---|---|---|---|---|"]
    for v in g["univariate"].values():
        lines.append(f"| {v['label']} | {v['kept']['Sharpe']:.2f} | {v['universe']['Sharpe']:.2f} | {v['gain']:+.2f} | "
                     f"{pct(v['excluded']['CAGR'])}, {v['excluded']['Sharpe']:.2f} |")
    lines += ["", "## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", "",
              f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
