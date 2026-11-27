# ROUND 1: Statistician (overfitting) (statistician)

**Dossier:** DOSSIER-01-beat-spmo.md. **Addenda read:** none (none existed when I listed the folder on 2026-10-01).
**Round 1, independent:** no other member's report was read before this one was written.

**Position:** Do not run any candidate against the bar as written: it cannot tell a 0.05 Sharpe edge from noise, yet a candidate with no edge still passes it about 1 time in 10. Fix the test first. Then run only #1, as one trial with its settings fixed from the literature and checked first on data from before the window. Run nothing else; if #1 fails, stop.
**Confidence:** high (on the power arithmetic and the defects in the bar); medium (on the order of the candidates).

## 1. Position and why

1. **An 11-year backtest cannot detect the proposed 0.05 Sharpe margin for any of the five candidates.** The standard error of the Sharpe difference between a candidate and SPMO is about √(2(1−ρ)/T), with ρ the monthly correlation and T = 10.94 years. A block bootstrap on real ETF pairs confirms it (section 3). Even at ρ = 0.95 (as close to SPMO as MTUM is) the SE is about 0.10, twice the margin. The smallest gain a one-sided 5% test detects with 80% power is about 0.24 at ρ = 0.95, 0.34 at ρ = 0.90 and 0.58 at ρ = 0.70. Showing a true 0.05 gain at t = 2 would take about 160 years of data at ρ = 0.95 and about 32 years at ρ = 0.99. The dossier asks (Q2) whether 11 years can detect 0.05. The answer is no, by a factor of 3 to 10.
2. **The bar fails in both directions at once.** I simulated the whole proposed bar 1,500 times per cell: a full-window Sharpe at least 0.05 higher, a Sharpe from July 2019 not lower, the same two with curves cut at 2025-12-31, and a drawdown no deeper than SPMO's. Each simulated candidate was SPMO's realised path plus independent noise. A candidate with **no** true edge passed 7-14% of the time. A candidate with a true **+0.10** edge passed only 16-52% of the time. With 5 candidates, each with 2-4 knobs, the chance that at least one edge-less candidate passes is about 40% or more (estimate: 1 − 0.9⁵, before counting knob variants). That is the outcome this seat is here to prevent.
3. **The 292-trial deflated-Sharpe penalty, as computed, does nothing for this question.** It tests Sharpe against zero. The expected best-of-292 luck-only Sharpe is 0.185, and SPMO's own deflated-Sharpe probability is about 100%. Any candidate with a Sharpe near 0.85 clears it trivially. The question is relative, so the deflation belongs on the *paired difference*. The family to count is every design tested against SPMO, which is 5 so far (rounds 5-6) plus whatever runs now, not the 292 variants of the agent.
4. **#1 is the only candidate whose test is reasonably powerful and cheap to keep honest, but its expected gain is small.** It is a scaled copy of SPMO, so ρ will be very high and the paired test is at its most powerful. It has the fewest knobs. Its mechanism can also be checked on data from **before** 2015-10-12 without spending the evaluation window. My out-of-window check (section 3) shows the mechanism clearly in the long-short momentum factor: lagged-volatility terciles give Sharpe 1.17 / 0.58 / 0.24 over 1927-2015, and the pattern holds in both halves. It does **not** show up in long-only SPY over 2002-2015 (0.26 / 1.61 / 0.35, noise). The published study across 103 strategies found that volatility management does not systematically beat the unmanaged versions in real time (Cederburg, O'Doherty, Wang & Yan 2020). #1 is also capped at 1.0x and cannot add exposure when volatility is low, which the headline Barroso & Santa-Clara (2015) result relies on. My prior is that #1 most likely shows "no detectable difference". It is still the only candidate where that result would mean something.
5. **#2, #3 and #5 start about 0.10 Sharpe behind, and their tests are weak.** The in-house SPMO-style replica already trails SPMO by 0.10 (F7: 0.75 vs 0.85, 0 of 6 schedules). A stock-picking signal has to beat that replica by about 0.15 just to reach SPMO + 0.05. At an expected ρ of about 0.85-0.90 with SPMO, the smallest detectable gain is about 0.35-0.40. Each has 3-4 stated knobs and more data-construction choices that are not counted. #4's ETF list was picked with hindsight: QQQ and SPMO are known winners of exactly this window. With only about 8 assets switching monthly, it makes few independent bets.
6. **What this seat gains and loses.** I lose nothing if #2-#5 are never run. I am blamed if a lucky one goes live. The user's hope that one of the five will "beat SPMO" is a hope this data cannot confirm at a 0.05 margin, whatever gets built. I would rather say so now than after 10 more trials.

**Ranking, by the chance of producing a result that can be trusted rather than a false win:**

1. **#1 Vol-targeted SPMO.** Conditions: settings fixed in advance (63-day volatility, 18% target, 1.0x cap, T-bill remainder, monthly rebalance, no threshold), mechanism checked on pre-2015 data first, run on 2015-2026 as one trial, judged by the corrected bar in section 6.
2. **Do nothing** (no new candidate research). This is statistically safest, and it beats every candidate below on expected value of information per trial.
3. **#2 Residual momentum.** It has the strongest published effect (Blitz, Huij & Martens 2011). Against that: the data on disk cannot support a 36-month regression at the window start (section 2), it has 4 or more knobs, it starts about 0.10 behind, and its test is weak.
4. **#3 Quality-momentum.** Weak test (lower ρ), fundamentals still to be built, and filing-date choices that are not counted as trials.
5. **#5 Earnings + price momentum.** The most knobs, plus choices in building announcement dates from 8-K item 2.02.
6. **#4 Factor-ETF rotation.** Its menu was picked with hindsight, it makes few independent bets, and it contains SPMO itself.

## 2. Where the dossier is wrong, incomplete or mis-posed

- **Success measure (section 3), mis-posed.** The bar compares point estimates and has no sampling-error term. The +0.05 margin is about half of one standard error even at ρ = 0.95. The conditions it adds (July 2019 onward, cut at 2025, 2/3 of schedules) are **nested in the same sample** and highly correlated with the main test. They cut power far more than they cut false passes (my simulation: false-pass rate 7-14%, true-+0.10 pass rate 16-52%). The rebalance schedules measure timing luck, not sampling error. For #1 they barely apply.
- **The deflated-Sharpe penalty (sections 1 and 3, F10), mis-posed.** The penalty is computed against zero (SR0 = 0.185 from N = 292 and V = 0.0041), so it never binds for a candidate near SPMO's 0.85. V = 0.0041 is measured across near-duplicate variants of the agent engine. New designs from different families would have a larger cross-trial variance, so even the zero-based penalty understates luck for them. The right family size is the number of designs tested against SPMO, not 292.
- **E8, incomplete.** "For a paired difference … it is much smaller" is true but leaves out the size: about 0.10 at ρ = 0.95 and about 0.04 at ρ = 0.99. That is still at or above the 0.05 margin. The formula √((1+SR²/2)/T) is the annual-sampling one (0.35 here). With daily data the SR² term vanishes, and the Mertens SE in `evaluation.py` gives 0.307. The 0.30 value is right; the formula shown is not the one that produces it.
- **E1 and E2, now partly checked.** Barroso & Santa-Clara (2015) report 0.53 → 0.97, and Blitz, Huij & Martens (2011) report residual-momentum risk-adjusted profits about twice those of total-return momentum. Both match the dossier (web search, section 3). Two caveats are missing. Barroso & Santa-Clara scale a long-short factor to a constant 12% volatility, which lets exposure go above 1.0x; #1 cannot. Blitz et al. use Fama-French 3-factor residuals; the dossier's #2 uses market plus sector, which is a different model and an extra knob.
- **Data window for #2, not mentioned.** Every stock price file on disk starts **2013-06-03** (`data/prices.pkl`, `data/prices_removed.pkl`, `research/data/ohlcv.pkl`, checked). A 36-month residual regression therefore has only about 28 months of data at 2015-10-12. #2 cannot start the evaluation window as specified without fetching earlier prices or shortening the window, and shortening the window is itself a knob.
- **F13, incomplete.** Sector ETFs are not on disk, but sector **labels** are: `data/universe.csv` covers 903 current names and `research/data/pit_prices.pkl['sectors']` covers 241 removed names. Sector returns could be built from the constituents. The labels are current, not point-in-time (for example, the 2018 creation of Communication Services), so they carry their own look-ahead risk.
- **F12, minor.** `research/data/etfs.pkl` runs to 2026-09-30, not 09-29.
- **The options, mis-posed.** "Do nothing" bundles keeping the live agent (Sharpe about 0.51, deflated-Sharpe probability 85%, failing the project's own 95% bar) with "no research". Statistically, the best-supported action against SPMO is to hold SPMO, which costs no trials and whose gap to SPMO is zero by definition. The dossier parks that as a separate decision. The council should at least say it is the null hypothesis every candidate is tested against.
- **The drawdown condition is a test of a single event.** SPMO's −30.9% comes from one 23-trading-day crash (F2). "No deeper than SPMO" is therefore one observation, and #1 reduces exposure in exactly that kind of event by design. That condition is close to built into #1, not evidence for it. It also allows a drawdown beyond the mandate's 30% hard limit (F11).
- **The candidates were designed after seeing the sample.** All five were proposed after rounds 1-6 showed how SPMO behaved in 2015-2026 (dossier section 1). That is a forking-path problem the trial count does not capture. It is the main reason I want any confirmatory test to have its settings fixed from the literature or from pre-2015 data, not from this window.
- **Checked and found correct:** F1 (SPMO Sharpe 0.854, volatility 20.4%, drawdown −30.9%, Sharpe cut at 2025 0.822, from July 2019 0.844), F4 (monthly correlations MTUM 0.951, SPY 0.85, QQQ 0.83, RSP 0.733) and F5 (median 63-day volatility 15.5%). Recomputed from `research/data/etfs.pkl`.

## 3. Evidence

| Claim | Type | Source or method |
|---|---|---|
| SPMO 2015-10-12 to 2026-09-29: excess Sharpe 0.854, volatility 20.4%, max drawdown −30.9%; Sharpe cut at 2025-12-31 0.822; from July 2019 0.844 | fact | Recomputed from `research/data/etfs.pkl`, daily, ^IRX/252 as the T-bill rate |
| SE of SPMO's 11-year Sharpe = 0.307 (Mertens, daily) | fact (computed) | Same data; formula as in `evaluation.py` |
| SE of the Sharpe difference ≈ √(2(1−ρ_monthly)/T): MTUM 0.095 vs bootstrap 0.089; SPY 0.166 vs 0.142; QQQ 0.176 vs 0.151; RSP 0.221 vs 0.195 | estimate | Analytic formula against a stationary block bootstrap (mean block 21 days, 2,000 resamples) on real ETF pairs. The formula is slightly conservative. Daily ρ understates co-movement, so the monthly ρ is the right input. |
| Smallest gain detectable (80% power, one-sided 5%): 0.58 / 0.41 / 0.34 / 0.24 / 0.15 / 0.11 at ρ = 0.70 / 0.85 / 0.90 / 0.95 / 0.98 / 0.99 | estimate | 2.486 × SE from the row above |
| Years needed for t = 2 on a 0.05 gain ≈ 3200(1−ρ): 160 at ρ = 0.95, 32 at ρ = 0.99 | estimate | Same formula |
| Chance a no-edge candidate's point estimate beats SPMO by at least 0.05: 0.38 at ρ = 0.85, 0.30 at ρ = 0.95, 0.12 at ρ = 0.99 | estimate | Normal approximation with the SEs above |
| Whole proposed bar (single schedule) pass rates: true gain 0 → 0.10 / 0.14 / 0.07; true +0.10 → 0.16 / 0.33 / 0.52 (at ρ = 0.85 / 0.95 / 0.99) | estimate | Monte Carlo, 1,500 draws per cell: SPMO's realised daily excess returns plus independent normal noise set to the target ρ and true Sharpe. The noise model adds volatility, so it makes the drawdown condition harder than it would be for a volatility-reducing design like #1. |
| Best-of-292 luck-only Sharpe SR0 = 0.185; SPMO's deflated-Sharpe probability ≈ 1.00 | fact (computed) | `evaluation.py` formula with N = 292 and V = 0.0041 from `journey/journey.yaml` |
| SPMO's 63-day volatility is above 18% on 37% of days | fact (computed) | `etfs.pkl`. #1 would hold less than 100% SPMO about a third of the time, so it is not "nearly SPMO". |
| Long-short momentum factor, 1927-07 to 2015-09, next-month Sharpe by lagged 6-month volatility tercile (low / mid / high): 1.17 / 0.58 / 0.24; 1927-69: 1.19 / 0.64 / 0.19; 1970-2015: 1.16 / 0.50 / 0.30 | fact (computed) | `research/data/french/F-F_Momentum_Factor.csv`, all data before the evaluation window |
| Long-only SPY, 2002-10 to 2015-10, next-month Sharpe by lagged 63-day volatility tercile: 0.26 / 1.61 / 0.35 (excluding Jul 2008 - Jun 2009, high tercile 1.03) | fact (computed) | `research/data/round5_funds.pkl`, data before 2015-10-09 only. About 53 months per tercile, so each Sharpe has an SE of about 0.5: no detectable pattern. |
| Volatility-managed portfolios do not systematically beat unmanaged ones in real time across 103 equity strategies | fact (published) | Cederburg, O'Doherty, Wang & Yan (2020), JFE 138(1):95-117, abstract via web search ([RePEc](https://ideas.repec.org/a/eee/jfinec/v138y2020i1p95-117.html)) |
| Risk-managed momentum (long-short, constant 12% volatility target, exposure can go above 1.0x) raises Sharpe from 0.53 to 0.97 | fact (published) | Barroso & Santa-Clara (2015), JFE 116(1), via web search ([ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0304405X14002566)) |
| Residual momentum earns risk-adjusted profits about twice those of total-return momentum | fact (published) | Blitz, Huij & Martens (2011), J. Empirical Finance 18(3), via web search ([RePEc](https://econpapers.repec.org/RePEc:eee:empfin:v:18:y:2011:i:3:p:506-521)). I did not check whether the edge is in the long leg or in large caps; I searched only abstracts. |
| A paper exists on how leverage constraints affect risk-managed momentum | fact (it exists); contents not read | Search result titled "Risk-Managed Momentum: the Effect of Leverage Constraints" ([GARP](https://www.garp.org/hubfs/Whitepapers/a1Z1W0000054xSXUAY.pdf)). I did not read it, so I make no claim about its findings. |
| Robust paired Sharpe-difference tests exist (HAC or studentised bootstrap) | assumption (from my own recollection, not checked) | Ledoit & Wolf (2008), J. Empirical Finance |
| All stock price files on disk start 2013-06-03 | fact | `data/prices.pkl`, `data/prices_removed.pkl`, `research/data/ohlcv.pkl`, `research/data/pit_prices.pkl` inspected |
| Sector labels exist for 903 current and 241 removed names, not point-in-time | fact | `data/universe.csv`; `research/data/pit_prices.pkl['sectors']` |
| The in-house SPMO-style replica trails SPMO by about 0.10 Sharpe | fact | `backtest_results/round5.md`, `round6.md` (F7) |
| Expected ρ with SPMO: #1 about 0.97 or higher; #2, #3, #5 about 0.85-0.90; #4 about 0.80-0.90 | estimate | Analogy: F7's replica is at 0.95 to 0.96; MTUM 0.95; QQQ 0.83; RSP 0.73. Not measured, and the candidates are not run. |
| Hidden knobs not in E7: #1 cash instrument, rebalance frequency or threshold, volatility estimator, cap; #2 residual model (market plus sector vs FF3), weighting, start-date handling; #4 the ETF menu itself | estimate | My own count from the candidate descriptions |

## 4. Risks from this seat

- **The quiet failure:** one of #2-#5 clears the point-estimate bar by luck. It looks like a researched, pre-registered win and goes live. Nothing in 1-2 years of paper trading can reveal it: a 1-year track record has a Sharpe SE of about 1.0. This is the most likely bad outcome if several candidates are run under the current bar, and nobody would notice.
- **Uncounted variants.** "Let's just try a 15% target" or "use FF3 instead of sector residuals" each count as a trial. They are especially dangerous here, because the noise of a single run (SE about 0.1-0.2) is larger than the gap being chased. The count in journey.yaml must rise for every one.
- **#1 passes only because of its structure.** Its drawdown condition is decided mostly by one event (2020), which the design targets. A pass on drawdown with a Sharpe gap inside one SE is not evidence of skill.
- **"Do nothing" carries its own quiet risk.** It keeps a live agent whose deflated-Sharpe probability (85%) fails the project's own 95% bar and whose Sharpe trails SPMO by about 0.34. That is outside this seat's question, but the council should not count "do nothing" as statistically validated. It is the null hypothesis, not the winner.
- **The obvious failure, and a low-cost one:** #1 shows "no detectable difference". That costs hours and one trial, and it is informative.

## 5. The cheapest decisive step

**Check #1's mechanism, long-only and capped at 1.0x, on data from before 2015-10-12, before spending the evaluation window.** Freeze the rule now (63-day volatility, 18% target, 1.0x cap, T-bills otherwise, monthly). Apply it to (a) SPY from 1993 to 2015-10-09 and (b) the value-weighted top-momentum-decile portfolio from Kenneth French's free "10 portfolios formed on momentum" file, 1927-2015, split at 1970. Neither touches the 2015-2026 data the candidate will be judged on. Estimated time: under 2 hours. The dataset is free and point-in-time by construction.

Decided now:
- **If** the capped long-only rule raises Sharpe by less than 0.10 in either half of the momentum-decile history, or does not raise it on SPY: I move "do nothing" to first and recommend running **no** candidate.
- **If** it raises Sharpe by at least 0.15 in both halves and does not lower it on SPY: run #1 on 2015-2026 as **one** confirmatory trial under the corrected bar below. I would then support adopting it if it passes.
- Before then, the facilitator should state the expected ρ between #1 and SPMO. If the actual run shows ρ below 0.95, the test is weaker than planned, and I would say so in advance rather than reinterpret the result.

## 6. Conditions and red lines

Conditions for supporting any run:
1. **A corrected bar, written down before any run:**
   - a one-sided paired test of the Sharpe difference against SPMO (block bootstrap on daily excess returns, or a HAC test), at p < 0.10;
   - the critical value raised for the number of designs tested against SPMO in this line of research (5 so far plus the new ones);
   - the smallest detectable gain at the expected ρ, stated in writing;
   - worst drawdown at most 30% (the mandate), not "no deeper than SPMO's −30.9%".
   The July 2019 and 2025-cut checks become sanity checks that can veto a pass, not conditions a candidate needs to pass.
2. **One run per candidate, all settings frozen.** Each knob change is a new trial, added to `journey.yaml`. Budget for this question: at most 3 pre-registered trials in total. Stop rule: stop after the first confirmatory failure, or when the budget is spent.
3. **For #2, #3 or #5 (if anyone insists):** judge them first against the in-house SPMO-style replica, which isolates the signal with higher correlation, and only then against SPMO. Report the smallest detectable gain before the run. The start-of-window data gap for #2 must be fixed by fetching earlier prices, not by shortening the window after the fact.

Red lines:
- No candidate judged by a bar that cannot, even in principle, tell its target from noise, unless the report says so in its first line.
- No variant that is not counted. No re-running "with a better setting" after seeing the 2015-2026 result.
- No adoption based on a drawdown pass that rests on one event while the Sharpe gap is inside one SE.

## 7. One line

No 11-year test can see a 0.05 Sharpe edge over SPMO, so fix the bar into a counted paired test, check #1 once on data from before 2015 and then run it as one trial on 2015-2026, and if it fails, stop and build nothing else.
