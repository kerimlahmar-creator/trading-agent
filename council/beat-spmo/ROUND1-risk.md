# ROUND 1: Risk manager (mandate) (risk)

**Dossier:** DOSSIER-01-beat-spmo.md. **Addenda read:** none (no ADDENDUM-01* file existed in the folder when this was written).
**Round 1, independent:** no other member's report was read before this one was written.

**Position:** Build #1 (vol-targeted SPMO) first, but judge it as a drawdown control rather than a Sharpe contest. First rewrite the bar: worst drawdown no deeper than −30% on every schedule (not "median no deeper than SPMO's −30.9%"), plus a stress test outside the window. No stock picker (#2, #3, #5) goes live unless it clears −30% on every schedule.
**Confidence:** medium

## 1. Position and why

1. **The benchmark fails this account's own mandate, so the drawdown leg of the bar is mis-posed.** SPMO's worst drawdown in the window is −30.9% (F1). The mandate's limit is 30% (`mandate.yaml` `risk.max_drawdown_hard: 0.30`). The proposed bar ("median worst drawdown no deeper than −30.9%") would let a candidate through with a drawdown deeper than the mandate allows. Because it uses the median across schedules, it would also let a candidate through whose worst schedules are deeper still. My seat speaks for the account owner's written tolerance, and that tolerance is 30%, not "whatever SPMO did".

2. **The live agent already meets the limit; most candidates have no reason to.** v1.6 (inverse-vol) has a worst drawdown of −28.1% to −29.6% on all five schedules (fact: `backtest_results/round4.json`, `r4_inv_vol/runs[0..4]`). That leaves only 0.4 to 1.9 points of headroom, but it is inside the limit. #2, #3 and #5 are fully invested long-only stock pickers. None has a mechanism that cuts exposure in a bear market. Their drawdown will be roughly market beta times the next bear market. Only #1 (vol target) and #4 (T-bills when everything trails T-bills) contain an exposure-cutting mechanism.

3. **#1 is the only candidate whose mechanism is aimed at what my seat cares about, and the mechanism check is favourable for fast crashes.** I did not compute the strategy curve; this is a check on SPMO's own data. SPMO's 63-day volatility was 8.6% at the 2020-02-19 peak. It crossed 18% on 2020-03-02, when SPMO was down 7.6%, and 25% on 2020-03-10, when SPMO was down 11.1%. The trough of −30.9% came on 2020-03-23. With target vol 18%, exposure would have been below 1.0 for most of the fall. Published evidence supports volatility management for momentum specifically: Barroso and Santa-Clara (2015) report Sharpe 0.53 → 0.97 and much lower crash risk, and Cederburg et al. (2020) find vol management helps momentum, profitability and BAB, though not most other factors.

   **Caveat:** SPMO behaves largely like the market (monthly correlation with SPY 0.85, F4). Out-of-sample vol timing of the market is weak in that same literature. For a slow bear, look at SPY: its 63-day volatility crossed 25% only on 2008-09-18, when it was already down 22.1%. The 2022 bear (SPMO −22.7%) began from 15.8% volatility, so the overlay would have done little there.

4. **The win my seat wants may not show up in an 11-year Sharpe test, so a Sharpe-only verdict would wrongly kill #1.** My rough check on the French momentum factor (monthly, 6-month vol scaling, leverage capped at 2x) gave these results:
   - 1927–2011: Sharpe 0.49 → 0.79, worst drawdown −78% → −46%.
   - 2012–2026: Sharpe 0.18 → 0.24, drawdown about the same (−25% → −24%).

   The benefit is concentrated in crash eras, and this window has only one fast crash. #1 should therefore be judged on drawdown on every schedule plus a pre-2015 stress proxy, not only on "Sharpe +0.05".

5. **This conflicts with the user's hope.** For this account I would accept a strategy with Sharpe near SPMO's (within about 0.05) and a worst drawdown of about −25% over one that beats SPMO's Sharpe by 0.05 with a −31% drawdown. "Beating SPMO" is the wrong headline goal. The goal should be "best return subject to max drawdown ≤ 30% on every schedule, with SPMO as the reference". My seat's blind spot is real: a candidate can "win" on drawdown just by sitting in cash. So any drawdown win should also be compared with SPMO de-levered to the same volatility (SPMO plus T-bills), which costs nothing to compute.

6. **Ranking** (my seat's order: chance of a mandate-compliant improvement, then cost and trials):

   | Rank | Option | Why |
   |---|---|---|
   | 1 | #1 Vol-targeted SPMO | Only candidate with a direct drawdown mechanism. 2 knobs, data on disk, about 1 trial if pre-registered. Needs a mandate change to trade (section 2). |
   | 2 | Do nothing (keep v1.6) | Already inside 30% on every schedule (thin headroom). Its Sharpe (0.51) is far below SPMO, but it meets the mandate today. |
   | 3 | #4 Factor-ETF rotation | Has an absolute-momentum exit for slow bears. Round 5 #2a shows a 12-month switch did not soften 2020 (F8). All 8 ETFs are equity, so it is near beta 1. Needs a mandate change and has ETF inception-date risk. |
   | 4 | #2 Residual momentum | Ranking on residuals strips some market and sector beta from the winners. That is a plausible but unproven crash-exposure reduction, and it stays fully invested. Fits the current mandate. |
   | 5 | #3 Quality-momentum | Profitability screen is a weaker crash-exposure mechanism. Fundamentals bring look-ahead risk. Fits the current mandate. |
   | 6 | #5 Earnings + price momentum | No drawdown mechanism, most knobs (about 4), most data risk. |

## 2. Where the dossier is wrong, incomplete or mis-posed

1. **The drawdown bar permits a mandate breach.** Section 3 sets "median worst drawdown no deeper than −30.9%", which is looser than the mandate's 0.30. Being a median, it also ignores the worst schedule. It should read "no deeper than −30% on every schedule", and arguably −28% to leave headroom for a window with no 2008.

2. **The "30% hard limit" is not hard, and the dossier treats it as if it were.** The mandate implements it as a ladder: review at 15%, cut to 75% invested at 22%, halt to 50% at 30%. After the halt the high-water mark resets (`reset_high_water_mark: true`), so the drawdown from the original peak can exceed 30%. Evidence:
   - The baseline Focused T4 with the ladder had a −36.5% median worst drawdown (fact: `backtest_results/round4.md`).
   - The round 2 account-wide ladder reached −39% median and −40.8% from the 2018 peak (fact: research memory `momentum-agent-research-state.md`, line 54).

3. **Mixed risk regimes between baselines.** `research/round5.py`, the backtester the dossier offers for #1 and #4 (F16), runs with "no stops, trend filter or ladder" (fact: its docstring, lines 5 and 42). The live agent runs with the ladder. If a candidate were deployed, the ladder would apply and change its path. Example: SPMO spent 15 trading days below −22% in 2020, which would have triggered the 75% cap; it spent 1 day below −30% (fact: computed from `research/data/etfs.pkl`). The dossier does not say which regime the bar is judged under.

4. **The mandate obstacles to #1 and #4 are under-listed.** Section 6 names only the ETF exclusion and margin. Holding one ETF also breaks these rules:
   - `positions: min 15`
   - `max_weight: 0.08`
   - `cash.max_normal: 0.15`. A vol target at 18% would often hold more than 15% T-bills (SPMO's median 63-day volatility is 15.5% and its max is 63.7%, F5).
   - The execution guardrail `max_order_pct_equity: 0.10`, which means a 100% SPMO position needs at least 10 orders.

   #2, #3 and #5 fit the current mandate as written.

5. **The window understates drawdown risk, and the dossier does not say so.** SPY's worst drawdown was −33.7% over Oct 2015 – Sep 2026 against −55.2% over 2002–2026 (fact: computed from `research/data/round5_funds.pkl`). All stock-level price data on disk starts 2013-06-03 (fact: `round1_inputs.pkl`, `ohlcv.pkl`, `pit_prices.pkl` indexes). SPMO starts 2015-10-12. So #2, #3 and #5 cannot be stress-tested on a 2008-type bear with data on disk. Only overlays can get an SPY-based proxy, as round 5 #2c did.

6. **E1 is checked, and one point is missing.**
   - Barroso and Santa-Clara (2015, JFE): 0.53 → 0.97, confirmed via the paper's abstract and listings (web search).
   - Cederburg, O'Doherty, Wang and Yan (2020, JFE): out-of-sample vol management usually fails, but it does help momentum, profitability and BAB.

   The dossier's "does not reliably help" leaves out that momentum is one of the exceptions. Against that, SPMO is not the long-short momentum factor. It is largely market beta.

7. **F12 may cite the wrong file.** `research/data/pit_prices.pkl` holds 243 tickers. `research/data/round1_inputs.pkl` holds 1,146 tickers plus a membership object and a 1,144-ticker sector series (fact: shapes inspected). I did not check which file rounds 5 and 6 used; I flag this for the data seat. The on-disk sector labels also mean sector returns for #2 could be built from member stocks without sector ETFs, if the labels are point-in-time (not checked).

8. **F9 shows only the median drawdown of the live mode.** The per-schedule range (−28.1% to −29.6%) is what matters for a 30% limit (fact: `round4.json`). The figure "168 days below −30%" on my persona card belongs to an earlier mode with a −42% drawdown (research memory, line 92), not to v1.6.

9. **"Do nothing" bundles two different risk positions.** Keeping v1.6 is inside the mandate in backtest. Holding SPMO is outside it twice: it is an ETF, and its drawdown is −30.9%. These should be separate rows.

## 3. Evidence

| Claim | Type | Source or method |
|---|---|---|
| Mandate drawdown limit 0.30, applied as a ladder (15/22/30) with high-water-mark reset; cash max_normal 0.15; positions 15–20; max weight 8%; max order 10% of equity; ETFs excluded | fact | `mandate.yaml` (last_reviewed 2026-09-29) |
| SPMO worst drawdown −30.9% on 2020-03-23; trading days below −30%: 1; below −22%: 15; below −15%: 158 | fact | Computed from `research/data/etfs.pkl`, 2015-10-12 to 2026-09-29 |
| SPMO's yearly worst drawdowns: 2018 −23.4%, 2020 −30.9%, 2022 −22.7%, 2025 −20.1% | fact | Same computation |
| SPMO 63-day volatility 8.6% at 2020-02-19; crossed 18% on 2020-03-02 (SPMO down 7.6%), 25% on 03-10 (−11.1%), 30% on 03-12 (−22.2%) | fact | Same file, 63-day std of daily returns × √252 |
| SPMO 63-day volatility 15.8% at 2021-12-31, before the 2022 drawdown of −22.7% | fact | Same |
| A vol overlay would have cut SPMO's exposure before most of the 2020 fall, and done little in 2022 | estimate | Inferred from the volatility path above; strategy curve not computed (forbidden) |
| SPY worst drawdown −33.7% (2015–2026) vs −55.2% (2002–2026); in 2008 SPY's 63-day volatility crossed 25% only on 2008-09-18 at −22.1% drawdown | fact | Computed from `research/data/round5_funds.pkl` |
| Live v1.6 worst drawdown per schedule: −29.1%, −28.8%, −29.6%, −28.3%, −28.1% | fact | `backtest_results/round4.json`, `variants/r4_inv_vol/runs` |
| Baseline Focused T4 (with ladder) median worst drawdown −36.5% | fact | `backtest_results/round4.md` |
| Research backtester applies no stops, trend filter or ladder | fact | `research/round5.py` docstring |
| Vol scaling on the momentum factor: 1927–2011 Sharpe 0.49 → 0.79, drawdown −78% → −46%; 2012–2026 Sharpe 0.18 → 0.24, drawdown −25% → −24% | estimate | My rough replication on `research/data/french/F-F_Momentum_Factor.csv` (monthly, 6-month trailing volatility, 12% target, leverage capped at 2x). Long-short factor, not tradable here |
| Risk-managed momentum Sharpe 0.53 → 0.97, crashes largely removed | fact (published) | Barroso and Santa-Clara (2015), JFE 116(1), via web search of the abstract |
| Out-of-sample vol management fails for most factors but helps momentum, profitability, BAB | fact (published) | Cederburg, O'Doherty, Wang and Yan (2020), JFE 138(1), via web search of the abstract |
| No stock-level price data before 2013-06-03 on disk | fact | Indexes of `round1_inputs.pkl`, `ohlcv.pkl`, `pit_prices.pkl` |
| Residual-momentum winners carry less market beta than total-return winners, so they draw down less | assumption | Mechanism argument; not checked in the long-only S&P 500 setting |
| A pre-2015 bear deeper than 2020 or 2022 will recur within the account's life | assumption | 2002–2026 SPY record; not a forecast |
| I searched the project and two web queries for published long-only, large-cap drawdown results for #2–#5 | not found by me | That does not mean they do not exist; I did not search further |

## 4. Risks from this seat

- **Do nothing:** a quiet risk. v1.6 has only 0.4–1.9 points of headroom in a window with no 2008-type bear. Since the ladder resets its high-water mark, the "hard" limit will not hold in a deep bear. Nothing in the current research plan tests this.
- **#1:**
  - It is not tradable without amending four mandate rules (ETF exclusion, minimum positions, max weight, cash cap).
  - It lags in slow bears: the 2008 SPY proxy shows the volatility signal arriving late.
  - After a V-shaped crash it sits partly in cash during the rebound. SPMO recovered its 2020 peak by 2020-07-08, while 63-day volatility stayed high. That costs return and may fail the Sharpe leg.
  - The quiet failure is tuning the target vol to the single 2020 crash. With one crash in sample, any tuned target is fitted to it.
- **#4:** ETF histories starting after Oct 2015 could be spliced without anyone noticing. The 12-month absolute-momentum exit did not soften the 2020 crash in round 5. It is concentrated in 2 ETFs, all of them equity.
- **#2, #3, #5:** they stay fully invested and their drawdown is untestable pre-2013 with data on disk. A backtest drawdown under 30% in 2015–2026 would give false comfort. The quiet failure is a −30% to −32% result that passes a median-based bar and is then carried live.
- **Any option:** the bar is judged without the ladder in the research engine and with it in the live engine. A candidate could pass in research and then behave differently live.

## 5. The cheapest decisive step

Run #1 exactly as pre-registered (target 18%, 63-day lookback, no other values) in the existing research backtester on 2015–2026 across the round 5 schedules. Report the worst drawdown per schedule, not just the median. Also run one ungraded stress proxy: the same rule on SPY over 2002–2026, using on-disk `round5_funds.pkl`, exactly as round 5's #2c. Cost: hours; it counts as 1–2 trials.

Results that would change my position, stated now:

- **Drop #1 below "do nothing"** if any of these holds:
  - its worst drawdown is deeper than −25% on any SPMO schedule;
  - the SPY proxy's 2007–2009 drawdown is deeper than −35%;
  - its CAGR is more than 4 points a year below SPMO, which would mean it wins only by holding cash.
- **Rank a stock picker first** if #2, run once with pre-registered settings, shows a worst drawdown no deeper than −30% on every schedule and a median Sharpe no lower than SPMO's.

## 6. Conditions and red lines

- **Red lines:**
  - No candidate whose backtest worst drawdown is deeper than −30% on any schedule.
  - No margin, no shorting, and no exposure above 100% for #1.
  - No tuning of #1's target vol or lookback after seeing results.
- **Conditions for #1 to go live:**
  - the user explicitly amends the mandate (ETF exclusion, minimum positions, max weight, cash cap, order size);
  - the drawdown test passes on every schedule;
  - the SPY stress proxy is reported;
  - it is compared with SPMO de-levered to the same volatility, so a cash-holding "win" is visible.
- **Conditions for #2, #3, #5:**
  - drawdown at or under 30% on every schedule;
  - the result is reported both with and without the mandate ladder;
  - an explicit statement that no pre-2013 stress test was possible.
- **The bar itself:** I support replacing "median drawdown no deeper than −30.9%" with "every schedule no deeper than −30%". The Sharpe margin of +0.05 matters less to this seat than the drawdown leg.

## 7. One line

Beating SPMO's Sharpe is the wrong goal for an account whose limit SPMO itself breaks: test #1 first, as a drawdown control judged on every schedule and a pre-2015 stress proxy, and let no fully invested stock picker go live without proving it stays inside −30% everywhere.
