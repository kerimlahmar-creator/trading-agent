# DOSSIER 01: Which beat-SPMO candidate to build first

**Convened:** 2026-10-01. **Question:** Which of five proposed strategies, if any, should be built and backtested first as an attempt to beat SPMO, and in what order?

This is the identical factual record every member works from. **Check it and report where it is
wrong, incomplete or mis-posed.** Later numbered addenda (ADDENDUM-01A, 01B, ...) win where
they conflict with this file.

Project folder: `trading-agent` (paths below are relative to it). Members may read any file in the project and run read-only analyses with `.venv/bin/python` on data already on disk. Do not run backtests of the five candidates themselves (that is the work being decided), do not change any file outside this council folder, and do not touch trading state.

## 0. The question in one line

Which one of candidates #1-#5 (or none) has the best chance of beating SPMO honestly, and so should be built first?

## 1. Options on the table

| Option | What it means | Reversible? | Rough cost / time (facilitator estimate, E6) |
|---|---|---|---|
| Do nothing | No new research. Keep the live agent (v1.6 Focused T4, inverse-vol) as is. The separate open decision of holding SPMO stays with the user. | Yes | 0 |
| #1 Vol-targeted SPMO | Hold SPMO; exposure = min(1.0, target vol ÷ SPMO's 63-day realized vol); the rest in T-bills. Target vol about 18%. | Yes | Hours; data on disk |
| #2 Residual momentum | PIT S&P 500 (+400); rank on 12-1 residual return after regressing each stock on the market and its sector over about 36 months, divided by residual volatility; hold the top names. | Yes | 1-2 days; needs sector ETF or sector-return data |
| #3 Quality-momentum | Momentum ranking restricted to profitable firms (gross profits ÷ assets, top half), fundamentals from SEC EDGAR. | Yes | 2-4 days; fundamentals not on disk |
| #4 Factor-ETF rotation | Monthly: hold the top 2 of about 8 style ETFs (SPMO, QUAL, USMV, VLUE, RSP, QQQ, IJH, IWM) by 12-month return; T-bills if all trail T-bills. | Yes | Hours; 3-4 ETFs not on disk |
| #5 Earnings + price momentum | Blend 12-1 price momentum with the stock's return around recent earnings announcements (dates from EDGAR 8-K item 2.02). | Yes | 3-5 days; announcement dates not on disk |

These five were proposed by the facilitator (Claude) earlier on 2026-10-01 in reply to the user's request for "5 likely candidates for an effective strategy other than the current one that can beat the spmo". Members may propose a different option, a combination, or an order.

## 2. Domain

- Long-only US equities and ETFs, Alpaca **paper** account (no real money), `mandate.yaml`.
- The live strategy is a cross-sectional momentum stock picker ("the agent"), mode `focused_t4_iv` (v1.6), live since 2026-10-01.
- SPMO (Invesco S&P 500 Momentum ETF) is the benchmark the user named. MTUM (iShares MSCI USA Momentum Factor ETF) is a second momentum benchmark in the mandate.
- Results so far are recorded in `backtest_results/round1.md` … `round6.md`, `journey/journey.yaml`, and `research/REPORT.md`.

## 3. Goal, constraints and success measures

- **Goal:** a strategy that beats SPMO honestly.
- **Proposed measure of success (a position to test, not settled):** over Oct 2015 – Sep 2026, versus SPMO over the same window: median Sharpe higher by at least 0.05 and higher on at least two-thirds of rebalance schedules; median worst drawdown no deeper than −30.9%; Sharpe from July 2019 not lower; all again with curves cut at 2025-12-31. This mirrors round 5's bar (F14) plus a 0.05 margin.
- **Constraints:** `mandate.yaml` (F11); free data only; one researcher; each backtested variant adds to the trial count (F10); live trading changes only on the user's explicit request.
- **Who decides, and by when:** the user. No date is set.

## 4. Facts

All performance numbers: Sharpe is excess over T-bills (the project's convention); "medians" are across rebalance schedules. Window Oct 2015 – Sep 2026 unless stated.

| # | Fact | Source | Date of source |
|---|---|---|---|
| F1 | SPMO from 2015-10-12 to 2026-09-29: CAGR 19.1%, Sharpe 0.85, volatility 20.4%, worst drawdown −30.9%, worst month −11.0%. With curves cut at 2025-12-31: 17.8%, Sharpe 0.82. Sharpe from July 2019: 0.84 (0.79 to 2025). | `backtest_results/round5.md` | 2026-10-01 |
| F2 | SPMO's −30.9% drawdown: peak 2020-02-19, trough 2020-03-23, back to the peak 2020-07-08. | Computed from `research/data/etfs.pkl` (adjusted closes) | 2026-10-01 |
| F3 | SPMO calendar-year returns: 2016 7.2%, 2017 27.8%, 2018 −0.9%, 2019 25.9%, 2020 27.8%, 2021 22.5%, 2022 −10.5%, 2023 17.6%, 2024 45.8%, 2025 26.6%, 2026 YTD (to Sep 29) 27.8%. | Computed from `research/data/etfs.pkl` | 2026-10-01 |
| F4 | Monthly return correlation with SPMO, Oct 2015 – Sep 2026: MTUM 0.95, SPY 0.85, QQQ 0.83, RSP 0.73. | Computed from `research/data/etfs.pkl` | 2026-10-01 |
| F5 | SPMO's 63-day realized volatility (annualized), Oct 2015 – Sep 2026: minimum 5.3%, median 15.5%, maximum 63.7%. | Computed from `research/data/etfs.pkl` | 2026-10-01 |
| F6 | Rounds 1-4 (rule changes to the live agent, judged against the agent itself): 16 variants, 0 passed their pre-registered bar. They included stop-rule changes, idle cash in SPY, size weighting, a volatility-adjusted score, skip-2 momentum, next-open fills, 7 names per tranche, inverse-vol sizing. | `backtest_results/round1.md`-`round4.md` | 2026-10-01 |
| F7 | Round 5 #1 "SPMO-style agent" (PIT S&P 500, top 100 by risk-adjusted 12-1 momentum, score × dollar-volume weights, max 9%, twice a year): CAGR 17.8%, Sharpe 0.75, worst drawdown −32.3%, monthly correlation with SPMO 0.95. Round 6 with real market caps from SEC: 16.4%, Sharpe 0.75, −32.0%, correlation 0.96. Both failed the bar against SPMO (0 of 6 schedules higher). | `backtest_results/round5.md`, `round6.md` | 2026-10-01 |
| F8 | Round 5 #2a "SPMO, switching to bonds" (hold SPMO while its 12-month return beats T-bills, else IEF; checked monthly): CAGR 14.8%, Sharpe 0.67, worst drawdown −30.9%. Failed. Long-history check on SPY from 2003: Sharpe 0.61 vs 0.57 held, drawdown −33.7% vs −55.2%, CAGR −1 pt. | `backtest_results/round5.md` | 2026-10-01 |
| F9 | Round 4 #8 inverse-vol position sizing on the agent: Sharpe 0.51 (same as baseline), volatility 17.9%, worst drawdown −28.8%, CAGR 10.0% vs baseline about 11.9%. Now live as v1.6. | `backtest_results/round4.md`; `risk_modes.yaml` | 2026-10-01 |
| F10 | Trials counted so far: 292. Cross-trial Sharpe variance used for the deflated Sharpe: 0.0041. The live mode's deflated Sharpe probability: 85% (below a 95% bar). | `journey/journey.yaml`; memory of the research state | 2026-10-01 |
| F11 | Mandate: the stock universe excludes ETFs (`universe.exclude.security_types` includes `etf`); `execution.max_gross_exposure: 1.00` ("never use margin"); `portfolio.leverage: none`; `shorting: false`; `risk.max_drawdown_hard: 0.30`; positions 15-20, max weight 8%, sector max 25%; costs 10 bps fee + 5 bps slippage per side; max 25 orders per run, max 10% of equity per order. | `mandate.yaml` | last reviewed 2026-09-29 |
| F12 | Data on disk: daily prices for PIT S&P 500 and S&P 400 members (`research/data/pit_prices.pkl`, `pit_membership.pkl`, `data/membership_by_index.pkl` with keys sp500, sp400); OHLCV (`research/data/ohlcv.pkl`); ETFs IJH, IWM, MDY, MTUM, QQQ, RSP, SPMO, SPY and ^IRX from 2013-06-03 (`research/data/etfs.pkl`); IEF, SPMO, SPY, ^IRX from 2002-07-01 (`research/data/round5_funds.pkl`); SEC frames with only share-count tags (EntityCommonStockSharesOutstanding, WeightedAverageNumberOfDilutedSharesOutstanding), CY2013 – CY2026Q3 (`research/data/round6_frames.pkl`); the Fama-French momentum factor only (`research/data/french/`). | Directory listing and file inspection | 2026-10-01 |
| F13 | Not on disk: sector ETF prices; QUAL, USMV, VLUE, SIZE prices; gross profit or total assets; earnings announcement dates; Fama-French 3/5-factor returns. | Same inspection | 2026-10-01 |
| F14 | Round 5's bar against SPMO: higher Sharpe on at least two-thirds of schedules, median Sharpe from July 2019 higher, median worst drawdown no deeper, and all three again with curves cut at 2025-12-31. | `research/round5.py` docstring; `backtest_results/round5.md` | 2026-10-01 |
| F15 | Round 2 #10 blends of SPMO and the agent: 70/30 made 17.5%, Sharpe 0.80, drawdown −27.2%; 50/50 made 16.2%, Sharpe 0.73, −27.7%. For a strategy to add value when blended with SPMO, its Sharpe must exceed SPMO's Sharpe × its correlation with SPMO; the agent's 0.50 was below the 0.56 required. | `backtest_results/round2.md`; research memory | 2026-10-01 |
| F16 | A research target-weight backtester exists for designs outside the agent engine (`research/round5.py`), with frozen inputs and schedule/cut-date judging. | `research/round5.py` | 2026-10-01 |

## 5. Estimates and assumptions

| # | Estimate or assumption | Basis or method | What would falsify it |
|---|---|---|---|
| E1 | Volatility-managed momentum: published work reports large Sharpe gains for the long-short momentum factor when scaled by its own recent volatility (often cited as roughly 0.5 → roughly 1.0 over 1927-2011). Later out-of-sample work across many factors found volatility management does not reliably help. The long-only, single-ETF effect over 2015-2026 is unknown. | Facilitator's recollection of the literature; **not checked against the papers** | The papers say otherwise; or a check of SPMO's own volatility-return relationship shows no predictability |
| E2 | Residual (idiosyncratic) momentum: published long-short results report roughly double the risk-adjusted return of total-return momentum and smaller crashes. The long-only S&P 500 effect is unknown. | Recollection of the literature; not checked | Literature shows the edge is in small caps or the short leg |
| E3 | Momentum crashes concentrate in low-quality / high-beta stocks; a profitability screen reduces crash exposure. | Recollection of the literature; not checked | Published long-only quality-momentum results show no gain |
| E4 | Factor momentum (factors' own returns persist) is documented for long-short academic factors; it is unknown for long-only style ETFs over 11 years. | Recollection; not checked | — |
| E5 | Earnings momentum (surprises, announcement returns) is documented to explain much of price momentum. | Recollection; not checked | — |
| E6 | Build times in section 1. | Facilitator estimate from the size of round 5/6 scripts and data fetches | Actual build takes much longer |
| E7 | Free tuning knobs per candidate: #1 about 2 (target vol, lookback); #2 about 3-4 (regression window, factors, ranking window, number held); #3 about 3 (quality measure, cut, momentum settings); #4 about 3 (ETF list, lookback, number held); #5 about 4 (window, blend weight, data choices). | Facilitator count | — |
| E8 | The standard error of an 11-year Sharpe ratio is roughly 1/√11 ≈ 0.30 per strategy; for a paired difference between highly correlated strategies it is much smaller. | Standard approximation (SE ≈ √((1 + SR²/2)/T)) | — |

## 6. What is not known

- No candidate has been backtested. Nobody knows their Sharpe on this window.
- ETF inception dates for QUAL, USMV, VLUE, SIZE were not checked (F13); whether they cover Oct 2015 is unverified.
- Whether the user would amend the mandate to let the account hold ETFs (needed for #1 and #4 as written) is unknown. Round 2 recorded that holding SPMO "would change what the account trades, so it's the user's call", and it is still an open decision.
- Whether margin above 100% could ever be allowed for #1: the mandate says no (F11); the user has not been asked.
- Where looked: the project directory and `mandate.yaml` only. No web search has been done for this dossier.

## 7. Positions already held

- **Facilitator's recommendation (position to test):** earlier on 2026-10-01 the facilitator recommended running #1 and #2 first: #1 as "a cheap overlay with the best odds", #2 as "the strongest stock-picking idea and the least like SPMO". The council should test this, not assume it.
- **Prior research conclusion (from rounds 5-6, a finding not a vote):** "holding SPMO beats rebuilding it."
- **The user's leaning:** none stated beyond asking which candidate will be most effective.

## 8. What the council is asked

1. Which candidate has the highest probability of passing the bar against SPMO, and why? Rank all five plus "do nothing".
2. Is the proposed bar the right one for this account (Sharpe vs return vs drawdown; the 30% limit; the 292-trial penalty), and can an 11-year test detect a 0.05 Sharpe gain at all?
3. Which candidates can the account actually trade under the current mandate? If a winner would need a mandate change, does that change the ranking?
4. What order and trial budget should the research follow, and what stop rule (when to give up)?
5. What is the cheapest step that would settle the biggest open question, and what result, stated now, would change the decision?
