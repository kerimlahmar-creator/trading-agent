# ROUND 1: Quant researcher (momentum) (researcher)

**Dossier:** DOSSIER-01-beat-spmo.md. **Addenda read:** none (I checked: no ADDENDUM-01* file exists in the folder on 2026-10-01).
**Round 1, independent:** no other member's report was read before this one was written.

**Position:** Build #2 first, as one fixed, pre-registered spec of sector-residual momentum with a hard stop rule. Do not believe the "#1 has the best odds" claim, because the data on disk point the other way. Drop #4 and #5. Every candidate has low odds (about 15% at best), and none can be traded under the current mandate as the dossier describes them.
**Confidence:** medium on the ranking; low (below 20%) that any candidate passes the bar.

## 1. Position and why

**Ranking (highest chance of passing the bar honestly, after weighing cost):**

| Rank | Option | My estimated chance of passing the bar (estimate, judgement from the evidence below) | Cost |
|---:|---|---|---|
| 1 | #2 Residual momentum (sector-plus-market residual, one spec) | about 10-15% in the 100-name research form; under 5% in a 15-20-name mandate form | 1-2 days, data mostly on disk |
| 2 | #1 Vol-targeted SPMO (capped at 1.0) | about 5-10% | hours |
| 3 | Do nothing | 0% by definition, at zero cost and zero extra trials | 0 |
| 4 | #3 Quality-momentum | about 5-10% | 2-4 days plus EDGAR fundamentals |
| 5 | #5 Earnings + price momentum | about 5% | 3-5 days, the riskiest data |
| 6 | #4 Factor-ETF rotation | under 5% | hours, but the mechanism is weak |

1. **#2 is the only candidate where the published evidence is replicated, survived after publication and is not mainly a small-cap or short-leg effect.**
   - Blitz, Huij & Martens (2011, JEF) find that residual momentum earns about twice the risk-adjusted return of total-return momentum.
   - Blitz, Hanauer & Vidojevic (2020, IREF) confirm it across developed and emerging markets.
   - Hanauer & Windmüller (2023, JBF) rate idiosyncratic momentum among the best "enhanced momentum" variants, and its alpha is separate from volatility scaling.
   - Israel & Moskowitz (2013, JFE) find that about half of momentum profits come from the long side and that momentum profits have no reliable relation with firm size. So long-only momentum in large caps is not ruled out in principle.
   - **The caveat that cuts my own case:** the "twice the Sharpe" mostly comes from halving the volatility of a long-short portfolio. The return is not much higher. A long-only top-N portfolio keeps its market beta: on disk, the top 100 by residual momentum has a median beta of 1.08 against 1.04 for SPMO-style picks. So most of the doubling will not carry over.
   - What can carry over is a different set of names: the sector-residual top 20 shares only 35% of its names with an SPMO-style top 20 (section 3). That is why #2 ranks first, but at modest odds.
2. **#1 is cheap and the test has power, but the evidence points to failure.** The facilitator called it "the best odds". I checked this on disk and disagree.
   - In SPMO's own history (2015-2026), the months that followed the **highest-volatility third** had the **highest** next-month Sharpe (1.46), against 0.95 for the lowest third. Cutting exposure when volatility is high therefore cuts the best months.
   - SPY over 2003-2026 shows no predictability: the correlation between lagged volatility and the next month's excess return is 0.01.
   - The published momentum result does not hold up recently. In the Fama-French momentum factor, the pattern is strong for 1927-2011 (Sharpe 1.22 in the lowest-volatility third against 0.19 in the highest) and gone in 2012-2026 (0.44 / −0.26 / 0.53).
   - The published gains come from (a) long-short momentum, whose crashes come from the short leg, and (b) leverage in calm periods, which a cap at 1.0 forbids. Cederburg et al. (2020, JFE) find that volatility management fails out of sample across a broad set of portfolios.
   - **COVID case:** SPMO's 63-day volatility was only 15.4% on 2020-02-28, after SPMO had already fallen 12.4%. So an 18% target stays fully invested through the first leg of the crash. Volatility then stayed at 52-63% through the trough and May, so the target holds only about 30-35% exposure while SPMO rebounds +45% from 2020-03-23 to 2020-07-08.
   - I still rank #1 second because it costs hours, adds one trial and has the highest test power of the five. It is worth running only to close the volatility-management question, and only if the user would ever hold an ETF.
3. **#3's mechanism is mostly a short-leg story.**
   - E3, "momentum crashes concentrate in low-quality/high-beta stocks", describes the loser portfolio rebounding in a recovery (Daniel & Moskowitz 2016, from my recollection, not checked here). A long-only account does not hold losers.
   - Within S&P 500 winners over 2015-2026, a gross-profitability screen will probably keep the same high-margin technology leaders that drove SPMO (an assumption).
   - It needs 2-4 days of EDGAR fundamentals work, with tag-coverage risk on gross profit.
4. **#5 is close to ruled out by the literature for this universe.** Martineau (2022, Critical Finance Review): post-earnings-announcement drift has been **non-existent for large stocks since 2006**. The candidate rests on a mechanism that is documented as gone in exactly the S&P 500 names, and it has the highest data cost.
5. **#4 has the weakest mechanism for this setting.**
   - Ehsani & Linnainmaa (2022, JF) document factor momentum mainly as time-series autocorrelation of long-short factors.
   - Long-only style ETFs are mostly market beta: their monthly correlations with SPMO run from 0.71 to 0.95 on the five on-disk ETFs I checked, which is the range of the proposed basket.
   - Over the window, only QQQ comes close to SPMO (Sharpe 0.84 against 0.85). The others are at 0.42-0.75 (section 3).
   - A top-2 rotation that includes SPMO can only win by switching into funds that were worse on average at the right moments.
6. **What my seat gains or loses:** I am credited for a strategy that works, and I lose nothing by trying. So I am biased towards building. That is why I would accept only one spec of #2 with a stop rule. If #2 fails, "do nothing" (rank 3) should win over spending days on #3 or #5.

## 2. Where the dossier is wrong, incomplete or mis-posed

- **Mis-posed: no candidate is tradeable under the current mandate as described.**
  - The dossier says only #1 and #4 need a mandate change (section 6). But `mandate.yaml` also sets `positions: {min: 15, max: 20}`, `max_weight: 0.08`, sector at most 25%, at least 5 sectors, at most 5 new positions a month, and 20%/25% stops.
  - #2, #3 and #5 written as "hold the top names" in the style of round 5's 100-name design break the 15-20 position rule.
  - The 15-20-name form is what the live agent already is, and its Sharpe is about 0.51 (F9). The council should decide which form is being tested: the research form (needs a mandate change) or the mandate form (odds near zero against a Sharpe of 0.85).
- **Incomplete: the rebuild penalty is missing from the bar discussion.**
  - F7 shows that a stock-built copy of SPMO trails SPMO by about 0.10 Sharpe at a correlation of 0.96, from costs, weighting and timing.
  - A stock-picking candidate in the same backtester therefore needs about +0.15 Sharpe from its signal alone to clear "SPMO + 0.05". The fair first comparison for #2, #3 and #5 is against the round-5 SPMO-style result (0.75), with weighting and costs held fixed, and then against SPMO.
- **Wrong or incomplete (F13, and the cost for #2 in section 1):** "needs sector ETF or sector-return data" overstates the problem.
  - Sector labels for 1,144 of the 1,146 tickers are already on disk in `research/data/round1_inputs.pkl` (`sectors`), and in `research/data/pit_prices.pkl` for the 243 tickers stored there.
  - Equal-weighted sector returns can be built from constituents. I did this in my overlap check.
  - Assumption: the labels are current GICS, not point-in-time (for example the 2018 Communication Services reshuffle). The data seat should confirm.
- **The facilitator's claim that #2 is "least like SPMO" is only partly true.** In my check, market-only residual momentum keeps 67% of the SPMO-style top 100 and 45% of the top 20. Only the sector-residual version is clearly different: 56% of the top 100 and 35% of the top 20. The dossier should name which version is meant.
- **E1 is half right.**
  - The "0.5 to 1.0" figure matches Barroso & Santa-Clara (2015, JFE) for long-short WML, 1927-2011 (my recollection of their numbers; not checked against the paper).
  - The out-of-sample failure is confirmed by Cederburg et al. (2020, JFE), which I checked by web search.
  - The E1 falsifier ("SPMO's own volatility-return relationship shows no predictability") is met, and in the wrong direction (section 3).
- **E5 is outdated for this universe.** Earnings momentum explains much of price momentum historically (Chan, Jegadeesh & Lakonishok 1996; Chordia & Shivakumar 2006; from recollection), but the drift is gone in large caps since 2006 (Martineau 2022, verified).
- **E4 omits that the ETF set has one real rival.** Only QQQ is comparable to SPMO over the window. A rotation mostly decides when to hold weaker funds.
- **E8 understates the power problem.** Using the Jobson-Korkie / Memmel approximation, the standard error of the Sharpe difference over 11 years is:
  - about 0.17 at a correlation of 0.90;
  - about 0.08 at 0.98.
  
  A 0.05 gap is about 0.3 standard errors for #2, #3 and #5, and about 0.6 standard errors even for #1. A pass on any candidate will be mostly luck unless the true gain is much larger than 0.05.
- **Checked and correct:**
  - F1: SPMO CAGR 19.1%, Sharpe 0.85, worst drawdown −30.9%.
  - F4: correlations with SPMO of MTUM 0.95, SPY 0.85, QQQ 0.83, RSP 0.73.
  - F5: SPMO's 63-day volatility minimum 5.3%, median 15.5%, maximum 63.7%.
  
  All recomputed from `research/data/etfs.pkl`.
- **Missing fact:** with an 18% target, SPMO's 63-day volatility was above 18% on 37% of days from Oct 2015, so #1 is partly in T-bills more than a third of the time during a strong bull market.

## 3. Evidence

| Claim | Type | Source or method |
|---|---|---|
| SPMO next-month annualized Sharpe by lagged 63-day volatility third (2015-10 to 2026-09, n=128): low 0.95, middle 0.56, high 1.46. Correlation of lagged volatility with next-month excess return +0.19. Cut at 2025-12: 0.81 / 0.56 / 1.55. | fact (computed) | `research/data/etfs.pkl`: month-end 63-day realized volatility lagged one month, next-month excess return over ^IRX, split into thirds. Script in the session scratchpad; read-only. |
| SPY 2003-2026 (n=285), same split: 0.29 / 1.68 / 0.47; correlation 0.01. MTUM 2015-2026: 1.38 / −0.07 / 1.26. | fact (computed) | `research/data/round5_funds.pkl`, `etfs.pkl`, same method |
| Fama-French momentum factor (long-short), lagged 6-month volatility thirds. Sharpe 1927-2011: 1.22 / 0.65 / 0.19. 2012-2026: 0.44 / −0.26 / 0.53. | fact (computed) | `research/data/french/F-F_Momentum_Factor.csv`, monthly. Crude monthly volatility proxy, not the daily volatility the paper uses. |
| SPMO 63-day volatility: 8.6% on 2020-02-19, 15.4% on 02-28, 24.8% on 03-09, 52.4% on 03-23, 63.1% on 04-30, 62.5% on 05-29, 25.3% on 07-08. SPMO −12.4% from 02-19 to 02-28; +45.1% from 03-23 to 07-08. | fact (computed) | `etfs.pkl` |
| Share of days SPMO's 63-day volatility was above 18%: 37% | fact (computed) | `etfs.pkl` |
| PIT S&P 500, 41 quarter-ends (2016-09 to 2026-09): residual momentum (CAPM, 36-month, 12-1 residual sum ÷ residual standard deviation) against SPMO-style risk-adjusted 12-1 momentum. Median rank correlation 0.80; top-100 overlap 68%. Median beta of top 100: 1.08 (residual) against 1.04 (SPMO-style). | fact (computed) | `round1_inputs.pkl` close prices, `pit_membership.pkl` m500, SPY from `etfs.pkl`. Signals only: no portfolio returns were computed, so no trial was added. |
| Same, 21 March/September dates, adding the equal-weighted sector return as a regressor: rank correlation 0.68; top-100 overlap 56%; top-20 overlap 35% (market-only version 45%). | fact (computed) | same; sectors from `round1_inputs.pkl` |
| ETF CAGR / Sharpe / worst drawdown, 2015-10-12 to 2026-09-29: SPMO 19.1% / 0.85 / −30.9%; QQQ 20.1% / 0.84 / −35.1%; SPY 14.8% / 0.75; MTUM 16.0% / 0.70; RSP 11.4% / 0.57; IJH 10.4% / 0.47; MDY 10.2% / 0.46; IWM 9.8% / 0.42 | fact (computed) | `etfs.pkl`, daily excess over ^IRX |
| Residual momentum has about twice the risk-adjusted profit of total-return momentum (Fama-French 3-factor residuals) | fact (published) | Blitz, Huij & Martens (2011), JEF 18(3), checked by web search |
| The gain comes mostly from about half the volatility with little loss of return; it is robust internationally | fact (published) | Blitz, Hanauer & Vidojevic (2020), IREF, checked by web search (summary level) |
| Idiosyncratic momentum is among the best enhanced momentum strategies; its alpha is separate from volatility scaling | fact (published) | Hanauer & Windmüller (2023), JBF 148, checked by web search (working-paper summary) |
| About half of momentum profits come from long positions; no reliable relation with firm size | fact (published) | Israel & Moskowitz (2013), JFE 108(2), checked by web search |
| Volatility-managed portfolios fail out of sample (estimation error) | fact (published) | Cederburg, O'Doherty, Wang & Yan (2020), JFE 138(1), checked by web search |
| Post-earnings-announcement drift non-existent for large stocks since 2006 | fact (published) | Martineau (2022), Critical Finance Review 11, checked by web search |
| Factor momentum is mostly time-series autocorrelation of long-short factors | fact (published) | Ehsani & Linnainmaa (2022), JF 77(3), checked by web search |
| Barroso & Santa-Clara (2015) report about 0.53 to 0.97 Sharpe for scaled WML; momentum crashes come from the loser leg (Daniel & Moskowitz 2016) | fact, recollection only | not checked against the papers in this session |
| Standard error of the 11-year Sharpe difference: about 0.17 at a correlation of 0.90, about 0.08 at 0.98 (Sharpe ratios about 0.85) | estimate | Jobson-Korkie with Memmel (2003) correction: Var ≈ [2−2ρ + (SR₁²+SR₂²−2ρ²SR₁SR₂)/2]/T, T=11 years |
| Rebuild penalty of about 0.10 Sharpe for stock-built portfolios against SPMO | estimate | F7: SPMO-style 0.75 against SPMO 0.85 at correlation 0.96 |
| Chances of passing in the section 1 table | estimate | judgement from the above; no candidate was backtested |
| Sector labels are current, not point-in-time | assumption | not verified |

I searched only via the web-search tool and recollection. I did **not** find a published study of residual momentum restricted to long-only S&P 500 portfolios. That means my search did not find one, not that none exists.

## 4. Risks from this seat

- **#2:** the quiet failure is a pass that comes from sector timing luck or from the 2026 rally, with a Sharpe edge well inside one standard error (about 0.17). A noisier failure is that the 100-name research version passes but the 15-20-name mandate version collapses towards the agent's 0.51. That is a "winner" the account cannot hold.
- **#1:** the quiet failure is a slightly lower drawdown with lower CAGR, presented as a "risk win" when it mostly reflects missing the 2020 and 2025 rebounds. The obvious failure is a lower Sharpe.
- **#3 and #5:** days of fundamentals and EDGAR work, with look-ahead risk from filing dates, aimed at mechanisms that in long-only large caps are weak (#3) or documented as gone (#5). The quiet risk is a filing-date leak that makes the result look good.
- **#4:** a result driven by one switch (into or out of QQQ) that cannot be repeated. It also needs ETF permission.
- **Do nothing:** loses the one remaining well-grounded idea (#2) untested. The research memory then stays "nothing beats SPMO" without having tested the most distinct signal.
- **Every option:** each trial raises the deflation hurdle for every later candidate, including any future good idea.

## 5. The cheapest decisive step

**Step:** run #2 once, in the existing round-5 target-weight backtester (`research/round5.py`). Keep everything from the round-5 SPMO-style design (100 names, keep while in the top 120, score × size weights, 9% cap, six schedules, 0.15% per side) and change only the ranking signal. The new signal is the 12-1 residual from a 36-month regression on SPY and the stock's equal-weighted sector return, divided by residual volatility, with no other knob. This is one trial and about a day of work, and it isolates the signal from the rebuild penalty.

**Decided now:**
- If its median Sharpe is **below 0.85** (no better than SPMO, that is, under +0.10 over the 0.75 SPMO-style version), or its correlation with SPMO is above 0.93, I drop #2. I then move "do nothing" to first place in my ranking and recommend against #3 and #5.
- If it reaches **0.90 or more** on at least two-thirds of schedules with the worst drawdown no deeper than −30.9% and it holds up with 2026 removed, I would back a second and final trial: the 15-20-name mandate form in the agent engine.

For #1, the cheapest decisive step is already partly done (the volatility-third check above). One run at a fixed 18% target and 63-day window would close it. A median Sharpe of 0.90 or more for #1 would make me rank it first.

## 6. Conditions and red lines

- **Conditions for supporting any build:**
  - one pre-registered spec per candidate, with knobs fixed from the published defaults (36-month regression, 12-1 window, residual-volatility scaling);
  - every run counted as a trial;
  - the bar judged against both SPMO and the round-5 SPMO-style result;
  - a stop rule that ends the stock-picking line if #2 fails.
- **Trial budget:** at most 3 new trials in total (#2 research form, #2 mandate form only if the first passes, #1 once). No tuning sweeps.
- **I will not back:**
  - #5, while the large-cap drift is documented as gone;
  - #4, because there is no mechanism in long-only ETFs and it is untradeable;
  - any candidate whose pass depends on 2026 or on one regime;
  - any "win" from the 100-name research form presented as tradeable without a mandate change approved by the user.

## 7. One line

Residual momentum (#2) is the only candidate with replicated, recent and not purely short-leg evidence, so build it first as one fixed spec with a hard stop. The volatility-targeted SPMO "best odds" claim fails a simple check on disk, and #4 and #5 should be dropped.
