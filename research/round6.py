"""Round 6 (2026-10-01): round 5's SPMO-style agent with point-in-time market caps instead of dollar volume
(journey/journey.yaml, "Round 6 pre-registered"). Everything else is identical to round 5's #1.

Market cap on a date = shares outstanding known by then x the split-adjusted close, both on today's share basis:
  - shares: SEC XBRL frames (data.sec.gov). The cover-page EntityCommonStockSharesOutstanding (as of `end`, usable 15
    days later, preferred while under 200 days old); otherwise diluted weighted-average shares for the quarter or year
    ending `end` (usable 75 days later, under 400 days old). Counts are moved to today's basis with Yahoo's split
    history: splits after `end` for the cover page, after end + 45 days for the weighted average (filings restate it
    for splits made before they are filed). Tickers sharing one SEC company (GOOG/GOOGL) split its value equally.
  - ticker -> CIK(s) from Wikipedia's S&P 500 list at yearly revisions since 2014 (research/data/round6_cik.pkl); a
    ticker that changed SEC company (Google Inc -> Alphabet) uses the most recent filing of either.
  - where a cap is missing, or more than 8x away from what that day's cross-section predicts from a year of dollar
    volume (e.g. share units that don't match the traded class), the prediction is used instead.

  .venv/bin/python research/round6.py caps   build and check the market-cap panel (research/data/round6_caps.pkl)
  .venv/bin/python research/round6.py run    the backtest and grade -> backtest_results/round6.{json,md}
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
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D = HERE / "data"
RESULTS = R1.RESULTS
OUT = RESULTS / "round6"
DEI, DIL = "EntityCommonStockSharesOutstanding", "WeightedAverageNumberOfDilutedSharesOutstanding"
OUTLIER = math.log(8)


def shares_panel(dates):
    frames, cik = pd.read_pickle(D / "round6_frames.pkl"), pd.read_pickle(D / "round6_cik.pkl")
    sp = pd.read_pickle(D / "round6_splits.pkl")
    splits, tickers = sp["splits"], [t for t in sp["tickers"] if t in cik and t in sp["close_split"].columns
                                      and sp["close_split"][t].notna().any()]
    frames = frames[frames["cik"].isin({c for t in tickers for c in cik[t]})].copy()
    frames["end"] = pd.to_datetime(frames["end"])
    sharing = pd.Series([c for t in tickers for c in cik[t]]).value_counts()     # tickers per SEC company
    out = {}
    for t in tickers:
        f = frames[frames["cik"].isin(cik[t])]   # every SEC company this ticker has belonged to (Google Inc -> Alphabet)
        sv = splits[t][splits[t] > 0] if t in splits else pd.Series(dtype=float)
        after = lambda d: float(np.prod(sv[sv.index > d].to_numpy())) if len(sv) else 1.0  # noqa: E731
        series = []
        for tag, lag, restate, fresh in ((DEI, 15, 0, 200), (DIL, 75, 45, 400)):
            g = f[f["tag"] == tag].sort_values("end").drop_duplicates("end", keep="last")
            if g.empty:
                series.append(None)
                continue
            vals = pd.Series([v * after(e + pd.Timedelta(days=restate)) for e, v in zip(g["end"], g["val"])],
                             index=g["end"] + pd.Timedelta(days=lag))
            ends = pd.Series(g["end"].to_numpy(), index=vals.index)
            vals, ends = vals[~vals.index.duplicated(keep="last")], ends[~ends.index.duplicated(keep="last")]
            v = vals.reindex(dates.union(vals.index)).ffill().reindex(dates)
            age = (dates - pd.DatetimeIndex(ends.reindex(dates.union(ends.index)).ffill().reindex(dates))).days
            series.append(v.where(pd.Series(age, index=dates) <= fresh))
        dei, dil = series
        if dei is None and dil is None:
            continue
        s = dei if dil is None else (dil if dei is None else dei.fillna(dil))
        out[t] = s / max(sharing[c] for c in cik[t])
    return pd.DataFrame(out), sp["close_split"]


def cmd_caps():
    S = R1.inputs()
    dates = S["close"].index
    shares, cs = shares_panel(dates)
    cap = shares * cs.reindex(index=dates, columns=shares.columns)
    pd.to_pickle(cap, D / "round6_caps_raw.pkl")
    checks = [("AAPL", "2019-06-28", 910e9), ("MSFT", "2019-06-28", 1030e9), ("AMZN", "2018-12-31", 734e9),
              ("NVDA", "2016-12-30", 57e9), ("META", "2020-12-31", 778e9), ("TSLA", "2021-06-30", 655e9),
              ("JPM", "2017-12-29", 371e9), ("NVDA", "2024-06-28", 3040e9), ("GOOGL", "2023-12-29", 1750e9 / 2)]
    for t, d, known in checks:
        v = cap.at[pd.Timestamp(d), t] if t in cap else float("nan")
        print(f"{t:6s} {d}: {v / 1e9:8.0f}bn vs about {known / 1e9:6.0f}bn ({v / known - 1:+.0%})")
    mem = S["membership"]
    cover = [len(set(cap.columns[cap.loc[d].notna()]) & mem.members_on(d) & S["by_index"]["sp500"].members_on(d)) /
             max(len(mem.members_on(d) & S["by_index"]["sp500"].members_on(d)), 1) for d in dates[::63]]
    print(f"S&P 500 members with a market cap from filings: median {np.median(cover):.0%} of the index (min {min(cover):.0%})")


def size_panel(S, P):
    """Market caps on every signal date (trading day 15, and the start), missing or implausible ones predicted from
    a year of dollar volume in that day's cross-section of S&P 500 members."""
    cap = pd.read_pickle(D / "round6_caps_raw.pkl")
    dates = P["close"].index
    md = month_day(dates)
    i0 = dates.searchsorted(pd.Timestamp(R5.START1))
    want = [i for i in range(i0, len(dates)) if md[i] == 15 or i == i0]     # only the signal dates the backtest uses
    size = pd.DataFrame(np.nan, index=dates, columns=P["close"].columns)
    stats = []
    for i in want:
        d = dates[i]
        members = sorted((S["membership"].members_on(d) & S["by_index"]["sp500"].members_on(d)) & set(P["close"].columns))
        dv = P["size"].iloc[i].reindex(members)
        c = cap.loc[d].reindex(members) if d in cap.index else pd.Series(np.nan, index=members)
        ok = c.notna() & (c > 0) & dv.notna() & (dv > 0)
        x, y = np.log(dv[ok]), np.log(c[ok])
        b, a = np.polyfit(x, y, 1)
        resid = y - (a + b * x)
        good = ok.copy().astype(bool)
        good[ok] = (resid.abs() <= OUTLIER).to_numpy()
        pred = np.exp(a + b * np.log(dv.where(dv > 0)))
        size.loc[d, members] = c.where(good, pred).to_numpy()
        stats.append({"date": d, "members": len(members), "from_filings": int(good.sum()), "outliers": int((ok & ~good).sum())})
    return size, pd.DataFrame(stats)


def cmd_run():
    S = R1.inputs()
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    OUT.mkdir(parents=True, exist_ok=True)
    P = R5.panels(S)
    P["size"], st = size_panel(S, P)
    st.to_csv(OUT / "size_coverage.csv", index=False)
    curves = {m: R5.spmo_style(S, P, m) for m in R5.MONTHS}
    pd.DataFrame({f"{a}/{b}": c for (a, b), c in curves.items()}).to_csv(OUT / "spmo_caps_schedules.csv")
    spmo = F["SPMO"].dropna()
    res = R5.judge(list(curves.values()), spmo, rf, [list(m) for m in R5.MONTHS])
    corr = [c.resample("ME").last().pct_change().corr(spmo.reindex(c.index).ffill().resample("ME").last().pct_change())
            for c in curves.values()]
    gap = res["median"]["full"]["Sharpe"] - float(np.median([x["bench_full"]["Sharpe"] for x in res["runs"]]))
    res["replication"] = {"median_sharpe_gap": gap, "monthly_correlation": float(np.median(corr)),
                          "matches": gap >= -0.10 and float(np.median(corr)) >= 0.90}
    r5 = json.loads((RESULTS / "round5.json").read_text())["variants"]
    prev = r5["r5_spmo_style"]
    trials = json.loads((RESULTS / "round5.json").read_text())["trials"]
    cov = float((st["from_filings"] / st["members"]).median())
    out = {"round": 6, "baseline": "SPMO", "baseline_label": "SPMO, the momentum fund", "inputs_end": "2026-09-29", "cut": R5.CUT,
           "labels": {"schedules": "Higher Sharpe than SPMO on", "walkforward": "Sharpe from Jul 2019"},
           "note": ("Round 5's SPMO-style agent with market caps from SEC filings in place of a year of dollar volume; "
                    f"{cov:.0%} of S&P 500 members had a cap from filings on a typical signal date, the rest were estimated "
                    "from dollar volume. Judged against SPMO on round 5's bar."),
           "trials": {**trials, "count": trials["count"] + 1},
           "variants": {"SPMO": r5["SPMO"],
                        "r6_spmo_caps": {"label": "#1 SPMO-style agent, real market caps",
                                         "description": "Round 5's #1 with point-in-time market caps (SEC shares outstanding x price) as the size in score x size.",
                                         **res}},
           "previous": {"label": prev["label"], "median": prev["median"], "replication": prev["replication"]}}
    rep = res["replication"]
    out["findings"] = (f"With real market caps: {res['median']['full']['CAGR']:.1%} a year, Sharpe {res['median']['full']['Sharpe']:.2f}, "
                       f"worst drawdown {res['median']['full']['Max drawdown']:.1%}, monthly correlation with SPMO "
                       f"{rep['monthly_correlation']:.2f}, Sharpe gap {rep['median_sharpe_gap']:+.3f} "
                       f"({'matches' if rep['matches'] else 'does not match'} SPMO by the 0.10 rule). With dollar volume (round 5): "
                       f"{prev['median']['full']['CAGR']:.1%}, Sharpe {prev['median']['full']['Sharpe']:.2f}, gap {prev['replication']['median_sharpe_gap']:+.3f}.")
    (RESULTS / "round6.json").write_text(json.dumps(R1.clean(out), indent=1))
    lines = ["# Round 6: SPMO-style agent with real market caps, judged against SPMO (prices through 2026-09-29)", "", out["note"], "",
             "| Design | Higher Sharpe than SPMO (full / to 2025) | Median Sharpe from Jul 2019 (full / to 2025) | Median worst drawdown (full / to 2025) | Passes |",
             "|---|---|---|---|---|"]
    t = res["tests"]
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    lines.append(f"| SPMO-style, real market caps | {t['full']['sharpe_wins']}/6 {mark(t['full']['schedules_pass'])} · "
                 f"{t['to_2025']['sharpe_wins']}/6 {mark(t['to_2025']['schedules_pass'])} | {t['full']['walkforward_sharpe']:.2f} vs "
                 f"{t['full']['baseline_walkforward_sharpe']:.2f} {mark(t['full']['walkforward_pass'])} · {t['to_2025']['walkforward_sharpe']:.2f} vs "
                 f"{t['to_2025']['baseline_walkforward_sharpe']:.2f} {mark(t['to_2025']['walkforward_pass'])} | {t['full']['median_drawdown']:.1%} vs "
                 f"{t['full']['baseline_median_drawdown']:.1%} {mark(t['full']['drawdown_pass'])} · {t['to_2025']['median_drawdown']:.1%} vs "
                 f"{t['to_2025']['baseline_median_drawdown']:.1%} {mark(t['to_2025']['drawdown_pass'])} | **{'yes' if res['passes'] else 'no'}** |")
    lines += ["", "| Schedule | CAGR | Sharpe | SPMO Sharpe | Worst drawdown |", "|---|---|---|---|---|"]
    for x in res["runs"]:
        lines.append(f"| months {x['days'][0]}/{x['days'][1]} | {x['full']['CAGR']:.1%} | {x['full']['Sharpe']:.2f} | {x['bench_full']['Sharpe']:.2f} | {x['full']['Max drawdown']:.1%} |")
    lines += ["", out["findings"], "", f"Trials: {out['trials']['count']} after this round."]
    (RESULTS / "round6.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    {"caps": cmd_caps, "run": cmd_run}[sys.argv[1]]()
