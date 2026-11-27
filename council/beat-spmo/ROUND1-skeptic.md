# ROUND 1: Sceptical reviewer (do nothing) (skeptic)

**Dossier:** DOSSIER-01-beat-spmo.md. **Addenda read:** none (no ADDENDUM-01*.md existed when this was written).
**Round 1, independent:** no other member's report was read before this one was written.

**Position:** Do nothing on new research. Put the hold-SPMO / mandate question to the user first. Two of the five candidates (#1 vol-targeting, #2 residual momentum) have already been tested in this project and lost. Two more (#1, #4) cannot be traded under the mandate even if they win. The proposed bar cannot tell a 0.05 Sharpe gain from noise.
**Confidence:** high

## 1. Position and why

**Ranking, best first (as research to spend time on):**

| Rank | Option | One-line reason |
|---|---|---|
| 1 | **Do nothing** (no new research). Instead, ask the user to decide on holding SPMO | Adds zero trials. It is the only option whose result against SPMO is known in advance: a gap of zero minus tracking costs. |
| 2 | #1 Vol-targeted SPMO, **only if** the user first amends the mandate to hold SPMO | Cheap and uses data on disk, but this mechanism has already lost here, and SPMO's own data points the wrong way (see points 2 and 3). Worth at most one pre-registered trial, framed as a drawdown tool for an SPMO holding, not as a way to beat SPMO. |
| 3 | #3 Quality-momentum | The only mechanism the project has not touched that the account could trade. But it is 2-4 days of EDGAR work, and the S&P 500 already screens for profits (assumption, see §3). |
| 4 | #5 Earnings + price momentum | An untested mechanism the account could trade, but it is the most expensive (3-5 days), has the most knobs (about 4), and 8-K timing adds look-ahead risk. |
| 5 | #2 Residual momentum | **Already tested twice in this project and it lost.** The dossier misses this (§2). |
| 6 | #4 Factor-ETF rotation | Not tradable (ETFs, 2 positions at 50% each). The ETF list was picked with hindsight. It belongs to the timing family that already failed (round 5 #2a). |

Points:

1. **The project's own record answers "can we beat SPMO by building something?"** Every design judged against SPMO trailed it:
   - The SPMO-style agent: Sharpe 0.75 vs 0.85, in both round 5 and round 6.
   - SPMO switching to bonds: 0.67.
   - Agent-engine variants on the point-in-time universe: Sharpe 0.33-0.49 (`research/results/strategy_tests.md`).

   No design has come within 0.10 of SPMO. A new candidate first has to close a structural gap of about 0.10-0.40 before the 0.05 margin even starts. Holding SPMO closes the gap by construction. My seat gains if the time is saved and loses nothing real: the account is paper.
2. **#1 and #2 are not new mechanisms. The dossier presents them as if they were.**
   - Residual 12-1 as the agent's signal returned Sharpe 0.33 against the point-in-time baseline's 0.42 (variant 14).
   - Residual momentum's top quintile minus the equal-weight universe: −0.01%/month, t = −0.03, in 2014-21 (`research/REPORT.md` H1).
   - A 20% portfolio vol target returned 0.39 against 0.42 (variant 9). Inverse-vol sizing (round 4 #8) left Sharpe unchanged.
   - A timing overlay on SPMO itself (round 5 #2a) cut Sharpe from 0.85 to 0.67.

   My card's condition for changing my mind is "a mechanism the failed rounds did not test". #1 and #2 fail it.
3. **SPMO's own data argues against #1.** I sorted SPMO's months by the prior month-end 63-day volatility. The high-vol third of months had the **highest** next-month excess return (30% annualized) and the best return-to-volatility ratio (1.38, against 1.05 for the low third). Volatility targeting gains only when high-vol periods pay less per unit of risk. Here it would mostly cut the rebounds. In 2020, 63-day vol first crossed 18% on 2020-03-02, when SPMO was already 7.6% down. The trough came on 03-23. Caveats: this is an estimate from 43 months per bucket, and it is a partial look at #1's data, which should count against any later #1 trial.
4. **Two candidates break my red line: they cannot be traded under the mandate even if they win.**
   - #1 and #4 hold ETFs, which `universe.exclude.security_types` forbids.
   - #1 holds one position at up to 100% and #4 holds two at 50%. The mandate requires 15-20 positions with an 8% maximum weight.
   - The "T-bills" leg needs either a T-bill ETF (excluded again) or idle cash.

   Building them before the user decides on the mandate wastes the build if the answer is no. That decision is free and comes first.
5. **The bar cannot detect what it asks for (estimate, method in §3).** The standard error of the Sharpe gap between a candidate and SPMO over these 131 months is about 0.09 at correlation 0.96 and about 0.24 at 0.70. The chance of detecting a true +0.05 gain is 7-14%. A candidate with **zero** true edge clears the "+0.05 at the median" leg 28-42% of the time. Five candidates, each with 2-4 knobs, make it likely that at least one passes by luck. More research raises the chance of a false win at least as much as the chance of a real one.
6. **What I give up by arguing this.** Learning value: a researcher who builds #3 learns EDGAR fundamentals. If the user refuses to hold SPMO, "do nothing" leaves the live agent, which trails SPMO by about 0.34 Sharpe in backtest (F9 vs F1). That is a real cost, but research does not fix it. The comparison that matters then is against the live agent, not against SPMO.

## 2. Where the dossier is wrong, incomplete or mis-posed

1. **Wrong by omission: #2 and #1 have been tested before.** F6 lists only rounds 1-4. It leaves out the Phase 3 tests in `research/results/strategy_tests.md` and `research/REPORT.md` §5:
   - Variant 14, residual 12-1 signal: CAGR 6.4%, Sharpe 0.33, against baseline 9.1% / 0.42.
   - Variant 9, portfolio vol target 20%: Sharpe 0.39.
   - Factor test, residual 12-1: dev −0.01%/month (t −0.03), holdout +0.40% (t 1.51).
   - REPORT.md: residual momentum and vol-targeting "each come out *inside* the noise band".

   The facilitator's case that #2 is "the strongest stock-picking idea and the least like SPMO" ignores that this signal has already lost in this universe. To be fair, it was the market-only (beta-adjusted) residual inside the agent's 15-20-name engine, not a sector-neutral top-N version. A new version would be a re-test with extra knobs, not a new mechanism.
2. **The deflated-Sharpe penalty in §1/§3 does not apply to "beating SPMO".** `evaluation.sharpe_stats` tests a strategy's **absolute** Sharpe against a luck-only hurdle of sr0 ≈ 0.19 (292 trials, variance 0.0041). Run on SPMO itself, it gives DSR = 98.5%. Any equity strategy with Sharpe ≈ 0.7+ clears it, so the "292-trial penalty" adds nothing to the SPMO comparison. A relevant test would deflate the **paired difference** against SPMO, and that test is close to impossible to pass (point 5 above).
3. **The bar's drawdown leg allows a breach of the mandate.** "No deeper than −30.9%" is looser than `risk.max_drawdown_hard: 0.30`. SPMO itself breaches the mandate's hard limit (−30.9%), and the mandate ladder would force cuts at −22% and −30%. A mandate-run SPMO is not SPMO.
4. **The benchmark was picked with hindsight.** SPMO joined `factor_benchmarks` on 2026-09-30 (mandate comment), after it had won. On this window it beats every ETF on disk: SPMO Sharpe 0.85, QQQ 0.84, SPY 0.75, MTUM 0.70, RSP 0.57, IJH 0.48, MDY 0.47, IWM 0.43 (computed, §3). Beating the ex-post best fund over its own lucky decade is a harder and less meaningful test than "a better strategy ex ante". The mandate's stated objective is SPY with `min_sharpe: 0.8`, not SPMO.
5. **#4's ETF list carries look-ahead.** The two best ETFs of this window (SPMO, QQQ) are both on the list. The other style ETFs were chosen knowing how 2015-2026 went.
6. **"Do nothing" bundles two different things.** One is "keep the live agent" (backtest Sharpe ≈ 0.51). The other is "hold SPMO" (0.85). The option that answers the user's goal is the second, and it needs a mandate decision, not research. The dossier calls this "the separate open decision" and leaves it out of the ranking. It should be option zero.
7. **Tradability is missing from §1.** The table marks every option "Reversible: yes" but does not say that #1 and #4 break three mandate rules each: the ETF exclusion, 15-20 positions, and the 8% maximum weight.
8. **E1 and E2 are now partly checked (literature, §3).**
   - E1: Cederburg, O'Doherty, Wang and Yan (2020, JFE) find that across 103 equity strategies, real-time out-of-sample vol-managed versions do not systematically beat the unmanaged ones. Daniel and Moskowitz (2016, JFE) trace momentum crashes mainly to the **loser (short) leg**, so a long-only fund gains less from vol-scaling than the long-short results suggest.
   - E2: Blitz, Huij and Martens (2011) report risk-adjusted profits about twice those of total-return momentum and near-neutral size exposure, so the edge is not a small-cap artifact. That supports the idea in general, but this project's own test above is the more relevant evidence.
9. **#2's data need is overstated.** Sector returns can be built from point-in-time member prices already on disk (`pit_prices.pkl` carries a `sectors` series). Those labels are **today's** Yahoo sectors, not point-in-time (`research/pit_universe.py` lines 105-110), so 2015-2018 classifications are anachronistic. This is a data-seat issue, not a cost issue.
10. **F13 / §6 ETF inceptions:** web search results quoting SEC 424B2 filings give QUAL 2013-07-16 and VLUE 2013-04-16. Both cover a 12-month lookback before Oct 2015. USMV (I believe Oct 2011) and SIZE were not confirmed: the search summary was garbled. Searched: web only. "Not confirmed" is not "not covered".
11. **Live cost is understated for the stock-picking candidates (#2, #3, #5).** REPORT.md §1 point 4: the first live fills cost +0.34% against the open, against a 0.15% budget. That is one day of data, but the extra cost goes against stock pickers and barely touches an ETF holding.

## 3. Evidence

| Claim | Type | Source or method |
|---|---|---|
| SPMO 2015-10-12 to 2026-09-29: CAGR 19.1%, Sharpe 0.854, vol 20.4%, max DD −30.9% (dossier F1 reproduced) | fact | Computed by me from `research/data/etfs.pkl`, excess over ^IRX/252, the same convention as `research/robustness.py` |
| Same window, Sharpe: QQQ 0.84, SPY 0.75, MTUM 0.70, RSP 0.57, IJH 0.48, MDY 0.47, IWM 0.43; SPMO is best | fact | Same computation |
| SPMO's DSR under the project's own function = 98.5% (sr0 0.185, 292 trials) | fact | `evaluation.sharpe_stats` called on SPMO daily excess returns |
| SE of the annual Sharpe gap vs SPMO (131 months): MTUM 0.099 (ρ 0.95), SPY 0.17 (ρ 0.85), QQQ 0.18 (ρ 0.83), RSP 0.23 (ρ 0.73) | estimate | Jobson-Korkie/Memmel variance of the Sharpe difference on monthly excess returns, annualized ×√12 |
| Power to detect a true +0.05 gain (one-sided 5%): 14% at ρ 0.96, 9% at ρ 0.85, 8% at ρ 0.70. Gain needed for 80% power: 0.22 / 0.42 / 0.60 | estimate | Same formula, both Sharpes 0.85, T = 131 months, normal approximation |
| A zero-edge candidate's point estimate exceeds +0.05 with probability 28% / 38% / 42% (SE 0.088 / 0.17 / 0.24) | estimate | P(Z > 0.05/SE) |
| Chance that at least one of five null candidates passes the whole bar by luck is high (very roughly 30-60%) | estimate | Rough combination of the 28-42% Sharpe-leg pass rate with correlated drawdown and sub-period legs. Not simulated. Treat as an order of magnitude |
| Residual 12-1 on the agent engine (point-in-time): Sharpe 0.33 vs baseline 0.42; vol target 20%: 0.39 | fact | `research/results/strategy_tests.md`, variants 9 and 14 |
| Residual 12-1 top quintile minus EW: −0.01%/month (t −0.03) dev 2014-21; +0.40% (t 1.51) holdout | fact | `research/REPORT.md` §5 H1 |
| SPMO months sorted by prior 63-day vol (terciles, 43/42/43 months): next-month excess return 12.5% / 11.1% / 30.2% annualized; return/vol 1.05 / 0.61 / 1.38 | estimate (small sample) | My computation from `etfs.pkl`, non-overlapping months. Partly looks at #1's mechanism, so it should be counted as a peek |
| 63-day vol first > 18%: 2020-03-02 (DD −7.6%, trough 03-23 at −30.9%); 2022-01-31 (DD −7.8%); 2018-10-24 (DD −12.9%) | fact | Same data |
| SPMO's 63-day vol was > 18% on 37% of days and > 25% on 14% | fact | Same data |
| Vol-managed portfolios do not systematically beat unmanaged ones out of sample (103 strategies) | fact (published) | Cederburg, O'Doherty, Wang & Yan (2020), JFE 138(1):95-117, via web search abstract |
| Momentum crash asymmetry comes mainly from the past-loser (short) leg | fact (published) | Daniel & Moskowitz (2016), JFE, via web search summary and `research/REPORT.md` §4.4 |
| Residual momentum: about 2× risk-adjusted profit, near size-neutral | fact (published) | Blitz, Huij & Martens (2011), J. Empirical Finance 18(3):506-521, via web search abstract |
| Mandate excludes ETFs, requires 15-20 positions, 8% maximum weight, no margin, 30% hard DD | fact | `mandate.yaml` (read in full for these keys) |
| SPMO was added to `factor_benchmarks` on 2026-09-30 | fact | `mandate.yaml` comment |
| QUAL inception 2013-07-16, VLUE 2013-04-16 | fact (secondary) | Web search summary of SEC 424B2 filings; not opened directly |
| S&P 500 additions require positive trailing GAAP earnings, so a profitability screen overlaps the universe | assumption | My recollection of S&P index methodology; not checked this session |
| Alpaca paper cash earns no T-bill yield, so the T-bill leg of #1/#4 would be overstated in paper trading unless a T-bill ETF is used | assumption | Not checked |
| The SPMO-style rebuilds in rounds 5/6 (100 names, 9% maximum) were not mandate-compliant | fact | F7 compared with F11 |
| Searched `research/*.py`, `backtest_results/round*.md`, `REPORT.md`, `journey.yaml` for quality, profitability, earnings and rotation tests | found nothing | grep. Nothing found in these files is not proof no such test exists elsewhere |

## 4. Risks from this seat

- **Research options (any of #1-#5): a quiet false win.** With 7-14% power and a 28-42% luck pass rate on the Sharpe leg, the likeliest "success" is a lucky one. It would then go live and trail SPMO for years before anyone could tell, because detecting a 0.1-0.2 Sharpe shortfall at these standard errors takes decades. This is the quiet failure. A loud failure (the candidate plainly loses) costs only time.
- **#1 / #4: build waste.** If the user does not amend the mandate, a winning #1 or #4 can never trade. The work is wasted and the trial count still rises.
- **#2: repeated testing.** Re-running a signal that already lost, with new knobs (sector factors, 36-month window, residual-vol scaling, number held), is how specification search turns a dead idea into a fluke.
- **#3 / #5: data-build risk.** Fundamentals or 8-K dates with a wrong filing lag give silent look-ahead. That is 2-5 days of work before a single honest number exists.
- **Do nothing: the real cost.** If the user will not hold SPMO, the account keeps a strategy that trails SPMO by about 0.34 Sharpe in backtest, and nobody learns anything new. I accept this cost because research has shown no path to closing that gap. Holding SPMO closes it.
- **Every option: drawdown.** SPMO itself sits just past the 30% hard limit. "Beat SPMO" and "stay inside the mandate" can conflict. Nobody has decided which one wins.

## 5. The cheapest decisive step

**Step (zero trials, about ten minutes of the user's time):** put one question to the user. "Will you amend the mandate so the account may hold SPMO, and possibly a T-bill ETF, as a single position above 8%?"
- **If no:** #1 and #4 drop out, SPMO stops being an achievable target, and the goal should be restated against the live agent.
- **If yes:** holding SPMO meets "match SPMO" by construction, and the only research question left is whether one pre-registered overlay keeps drawdown under 30%.

**For the research question, the cheapest decisive step** is a single pre-registered **signal test**, not a portfolio backtest: profitability-screened 12-1 momentum (#3, the one untested tradable mechanism) in the existing `factor_tests.py` framework.
- It needs only gross profit and assets with filing dates, about 1-2 days to fetch.
- Count it as one trial.

**Result stated now that would change my position:** I would support building #3 as a full strategy if its top quintile minus the equal-weight universe has Newey-West **t ≥ 2.0 in both** 2014-21 and 2022-26, and beats plain 12-1 momentum in both periods. No signal in REPORT.md H1 reached that. If it falls short, I support stopping the beat-SPMO line for good.

I would also move #1 up to first among the research options if, after a "yes" on the mandate, a single pre-registered spec (target 18%, 63-day lookback, no tuning) shows a worst drawdown under 30% on every schedule while keeping at least 90% of SPMO's Sharpe. That would be a drawdown win, not a beat-SPMO win.

## 6. Conditions and red lines

- **Red lines:**
  - No trial without a pre-registered bar written down first.
  - No building #1 or #4 before the user decides on the mandate.
  - No re-testing #2 with new knobs unless the council first explains why variant 14 and the H1 factor test do not already answer it.
  - No candidate whose "pass" is just a point estimate above +0.05. A pass should require a paired-difference t-statistic (or say plainly that significance cannot be shown and the decision rests on drawdown and simplicity).
- **If the council overrules me and research goes ahead, I ask for:**
  - At most 2 candidates, one fixed specification each, with no knob sweeps beyond the schedule robustness already built into the bar.
  - Every variant counted.
  - Stop at the first failure.
  - A hard stop for the whole beat-SPMO line once those two are done.
  - The drawdown leg judged against the mandate's 30%, not SPMO's 30.9%.
- **What I would support:** any option that is cheap (under a day), uses data on disk, tests a mechanism the project has not already tested, and could be traded under the mandate (or the user has already said the mandate will change). No candidate meets all four today.

## 7. One line

Stop building: this project has already tested and lost with #1's and #2's mechanisms, #1 and #4 cannot be traded under the mandate, the bar cannot detect a 0.05 edge, so the first move is to ask the user whether the account may simply hold SPMO.
