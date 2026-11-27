# RECOMMENDATION: Which beat-SPMO candidate to build first

**Recommendation:** Build nothing yet. First ask the user three questions:
1. May the account hold ETFs?
2. Does the 30% drawdown limit apply to an SPMO holding?
3. May a stock picker hold about 100 names?

Then run **one** branch, capped at 2 trials, and end the beat-SPMO line:
- **ETFs allowed:** gated #1 (vol-targeted SPMO), judged against SPMO held at a fixed fraction.
- **ETFs not allowed:** one #2 (residual momentum) trial in a tradeable form, against a 2-seat dissent that says stop.

#3, #4 and #5 are dropped.

**Council vote:** option D, 3 of 6 seats, weighted 3 of 6; no majority by letter.
- Option D: 3 of 6 seats (researcher, operator, risk); weighted 3 of 6.
- Option A: 2 of 6 (statistician, data).
- Other ("D-prime", D with stop instead of branch B): 1 of 6 (skeptic).
- No option has a majority by letter. On the substance:
  - **ask the user the ETF question now:** 5 of 6 (the statistician in parallel with a gate that needs no answer; the data seat would ask only before deployment);
  - **#1 gated on a "yes":** 6 of 6;
  - **#2 on a "no":** 4 of 6 (researcher, operator, risk, data);
  - **stop on a "no":** 2 of 6 (statistician, skeptic);
  - **at most 2 trials, then end the line:** 6 of 6.

**Dissent:** statistician and skeptic (the "no" branch should stop, not build #2); data (run #1 now, ask only before deployment).

**Confidence:** high that no candidate can be shown to beat SPMO on this data. Medium on the branch plan.

**Decision owner:** the user. The council is a simulation that advises; it does not decide. This is a research plan for a paper-trading project, not investment advice.

## 0. The direct answer to "which one will be most effective"

**Probably none of the five, as a way to beat SPMO.** The council found three reasons:
- **The test can't see the margin.** Over 11 years the standard error of a Sharpe difference against SPMO is about 0.10, even for a near-copy (ρ 0.95). The smallest gain an honest test can detect is about 0.31 Sharpe for #1 and 0.43-0.53 for the stock pickers. A candidate with no edge would pass the dossier's original bar 7-14% of the time (ADDENDUM-01A item 10, 01B item 17, 01C item 32; statistician R1 §3).
- **The two front-runners' evidence points the wrong way here.**
  - SPMO's own high-volatility months were its best, also from 2018 on (01B item 16). So #1 would have cut the rebounds. It sat at about 30% invested from late March to mid-June 2020 (operator R1 §3).
  - Stock-built momentum portfolios start about 0.10 Sharpe behind SPMO (F7). On this project's (survivorship-biased) signal tests, none of the 12-1 momentum spreads was detectable in 2014-21 (01C item 28).
- **The other three are worse.**
  - #5 rests on a drift documented as gone in large caps since 2006 (01B item 24).
  - #3's data has no filing dates, and gross profit is tagged for only about 37% of members (01B item 21).
  - #4's ETF list was chosen in hindsight and can't be traded (01A item 4; data R1 §2.6).

**The most effective way to get SPMO's result is to hold SPMO.** That needs a mandate change, not research. Holding about 90% SPMO and 10% T-bills kept SPMO's 0.85 Sharpe with a −28.1% worst drawdown in 2015-2026, inside the 30% limit (01C item 27, in-sample; the equal Sharpe is true by construction). Of the five, **#1 is the one worth one gated test if ETFs are allowed**, and **#2 is the one worth one test if they are not**.

## 1. What to do

**Step 0: the user answers, at zero trials.** Suggested wording, drawn from operator R2 §1.3 and risk R2 §1.3:
1. "May the account hold ETFs (SPMO, and a T-bill ETF or idle cash) as one position up to 100%? Never / only if a backtest keeps drawdown within 30% / yes."
2. "If yes, does the 30% drawdown limit apply to an SPMO holding?"
3. "May a stock picker hold about 100 names at about 1% each, with orders split over several days?"

**Before any run (all branches):**
- Write the corrected bar into `journey/journey.yaml` (section 2).
- Recompute SPMO's benchmark row on the same code path, frequency and start date the candidate will use (data R1 §5, R2 §1.4).
- Count every run, the gate included, as a trial.

**If ETFs are allowed: branch A.**
1. **Gate (1 trial, about 2 hours, out-of-window).** The rule is frozen now: exposure = min(1, 0.18 ÷ 63-day realized vol), the rest at the risk-free rate.
   - Apply it to the Ken French **daily** top-momentum decile, 1927-07 to 2015-09, and to SPY 2002-2015 (`round5_funds.pkl`).
   - Proceed only if all of these hold:
     - full-sample one-sided bootstrap p < 0.01;
     - ΔSharpe ≥ +0.10 in each half (1927-69, 1970-2015);
     - SPY ΔSharpe ≥ −0.05.
   - Also report worst drawdown and 2007-09 drawdown against a static allocation at the same average exposure (statistician R2 §1b; risk R2 §2).
2. **In-window check (1 trial), only if the gate passes.** Run #1 on SPMO, 2016-01-12 to 2026-09-29, under the corrected bar. Pass means all of:
   - non-inferior to SPMO;
   - worst drawdown ≤ 30% on every schedule;
   - a CAGR that beats SPMO held statically at #1's own worst drawdown.

   A pass is labelled "adopted on out-of-window evidence; in-window consistent", **never "beats SPMO"**.
3. If the gate fails, stop. The decision is then hold SPMO (100% or about 90%) vs. keep the agent.

**If ETFs are not allowed: branch B.** This is the majority view; the dissent is in section 3.
- **One frozen #2 spec:**
  - PIT S&P 500;
  - prices refetched from 2012-01, or a fixed fallback start of 2016-06-30 with SPMO re-measured on the same date;
  - the residual model picked before the run (FF3 or market + remapped sector; 01B disagreement 1);
  - 36-month regression ending t−2.
- **Judging:**
  - in the tradeable form (8-10 per tranche, or 15-20 names), against the live agent's signal in the same engine (primary), then the round-5 SPMO-style replica, then SPMO (researcher R2 Q2; operator R2 §2);
  - drawdown ≤ 30% on every schedule, with and without the ladder;
  - results also reported from 2018-01-02, and a coverage-by-year table attached (data R2 §5).
- The report's first line states the smallest gain the test can detect, about 0.45 Sharpe (statistician R2 §1d).
- At most 2 trials.

**Either way:** the beat-SPMO line ends after the branch. Reopening it needs all three of:
- a mechanism not tested in rounds 1-6 or here;
- a written out-of-window plan;
- the user's request (skeptic R2 Q5; statistician R2 Q5).

Nothing changes in live trading before the v1.6 migration ends on trading day 16, about 2026-10-22 (operator).

## 2. Why

1. **The test cannot certify a win, so the first move should be the one that costs nothing.**
   - A 0.05 Sharpe margin is about half a standard error, and t = 2 on it needs about 160 years at ρ 0.95 (01B item 17; statistician R1 §1).
   - The user's ETF answer costs no trials, decides which family is worth even one, and has no deadline: nothing goes live before 2026-10-22 (skeptic R1 §5; operator R2 §1; risk R2 §1.3).
2. **A plain fixed allocation already does what #1 was supposed to do in this window.**
   - SPMO at about 90% stays inside 30% at the same Sharpe (01C item 27).
   - So #1 has to beat that static line at matched drawdown, not SPMO at 100%.
   - The only place it could still earn its keep is a slow, 2008-type bear, which only the pre-2015 gate can test (risk R2 §1; statistician R2 §1).
3. **Each branch tests what the account could actually hold, at most twice.**
   - #1 and #4 break the ETF exclusion under every mode (01A items 3-4).
   - #2's 100-name form breaks position limits and the 25-orders-per-run cap (01B item 19; operator R2 §1.2).
   - Any buy over the order cap aborts the whole run, and no order splitting exists (01B item 20).
   - An untradeable pass still adds a trial and a chance of a false win (statistician R1 §4).

## 3. Dissent

| Seat | Dissent in its strongest form | What would prove it right |
|---|---|---|
| statistician | "Grading a stock picker against SPMO on 2015-2026 alone cannot separate skill from luck." At ρ 0.85-0.90 the smallest gain an honest test detects is about 0.45-0.53 Sharpe, and a no-edge candidate passes a point-estimate bar about 1 time in 10. A market-only relative of #2 already lost (01B item 14), the residual model is still an open knob, and there is no stock data before 2013-06 for an out-of-window check. A B "pass" would be "a lucky backtest promoted to live trading", which 1-2 years of paper results can never expose. If ETFs are refused, do **C**. (statistician R2 §5) | A #2 run whose paired test is significant at α = 0.05/K. That is about 10% likely even if it has a real +0.10 edge, so a pass would mostly be luck. |
| skeptic | "The council is about to spend trials on a question it has shown it cannot answer." All six seats agree the bar can't detect the margin and put the odds of an honest pass low. #2's own sponsor gave it under 5% in the only form the account can hold. Holding SPMO reaches SPMO's result at zero trials and waits only on a ten-minute question. Ask first, build nothing until the user answers, and on a "no" stop. Present the account decision as SPMO's higher Sharpe against the agent's compliance with the 30% limit. (skeptic R2 §5) | A pre-registered #2 **signal** test on the PIT universe (FF3 or market-only, prices from 2012) that fails t ≥ 2 in both periods; the skeptic expects it to fail. |
| data | Run A now. The mandate question is not a data question and should come before deployment, not research. #1's data is clean, frozen and survivorship-free, and its result tells the user what an ETF answer would buy. If #2 runs, it must be judged on a window where its survivorship gap is shown: 16-22% of PIT S&P 500 members had no price in 2015-17. A pass that vanishes from 2018-01-02 should count as a fail. (data R2 §1.5, §5) | The user would have answered the ETF question differently with #1's gate result in hand. |

## 4. Risks and mitigations

| Risk | Who raised it | Likelihood / impact | Mitigation or early warning |
|---|---|---|---|
| A lucky pass is promoted to live, and no paper record can expose it for years | statistician, skeptic | Medium / high | Paired test with K counted; the label "beats SPMO" is forbidden without significance; at most 2 trials; the line ends |
| #1's in-window drawdown "win" rests on one event (2020) and on cutting the rebounds | statistician, researcher, risk | High / medium | Gate on 1927-2015 and SPY 2002-15; judge against static SPMO at matched drawdown |
| #2's result driven by the survivorship gap (78% coverage in 2015) | data | Medium / high | Coverage table; report from 2018-01-02; a pass that vanishes there is a fail |
| A data choice moves Sharpe more than the margin (daily vs monthly about 0.1; stale SPMO prices in 2015-17) | data | High / medium | Fix frequency and start date in the bar; SPMO through the same code; sensitivity row from 2018 |
| The 30% limit is not hard: the ladder's high-water-mark reset; the window has no 2008. SPY was −55% over 2002-26 | risk | Medium / high | Tell the user that no long-only, at-least-85%-invested option, including v1.6 and static SPMO, can promise 30% in a 2008 repeat |
| A live #2 silently scores on too little history (550-day load; the cache never checks its start date) | operator | High if built / medium | Load at least 40 months; assert the cache start date and the factor-file coverage; abort loudly |
| Order-size abort on any ETF position | operator | Certain if deployed as-is / high | Order splitting and an ETF target-weight path built before any ETF deployment |
| Live is already not the backtested strategy: the Yahoo quality screen runs live only | operator | Already true / unknown | Ask the user to switch it off or accept it (separate from this decision) |

## 5. Open questions

- **Which residual model for #2: FF3, or market + remapped sector (01B disagreement 1)?** Remapping the labels changes at most 2 of the top 20 names (01C item 29). FF3 is the published design but lags 1-2 months live. The model must be picked before the run; the other would be a second trial.
- **Which history applies to a long-only, capped SPMO overlay (01B disagreement 2)?** The long-short factor shows the classic pattern. SPMO's own months and SPY show none, and the market factor gets worse under vol management. Only the gate settles this.
- **Does the cost assumption hold live?** The live-vs-backtest cost gap is unmeasured: the first fills were at the open, not the scheduled run (01C item 30).
- **Not answered by anyone:** whether Alpaca paper cash earns T-bill interest. That decides how the T-bill sleeve is modelled for #1 and for static SPMO.

## 6. Next steps

| Step | Owner | Cost / time | Result that would change the decision |
|---|---|---|---|
| 1. Answer the three mandate questions (section 1, step 0) | user | 10 minutes | "Never" to ETFs and "no" to 100 names makes B's only deployable trial a low-odds one; the statistician's and skeptic's C becomes the stronger case |
| 2. Write the corrected bar and SPMO's re-measured benchmark row into journey.yaml | facilitator / researcher | 1 hour | If SPMO's row moves by 0.05 or more across the data choices, the bar must be fixed to one convention before any run |
| 3a. (ETF branch) Pre-2015 gate on the French daily decile and SPY | researcher | about 2 hours, 1 trial | Any gate condition fails → stop; put hold-SPMO (100% or about 90%) vs. agent to the user |
| 3b. (no-ETF branch) Refetch prices from 2012-01 and run the reconciliation gate; then one frozen #2 run | researcher / data | 1-3 days, 1-2 trials | Refetch fails and the fallback start leaves under 85% of members eligible → data seat moves to C. No significant gain against the agent's signal → stop |
| 4. Whatever the result: put the account decision to the user | user | — | SPMO 100% (0.85, −30.9%) vs. about 90% SPMO + T-bills (0.85, −28.1%, needs mandate changes and order splitting) vs. keep v1.6 (0.51, −28.1% to −29.6%) |
| 5. Separately: decide on the live quality screen that was never backtested | user | minutes | — |

## 7. What changed during the session

- **Corrections that mattered:**
  - Close relatives of #1 and #2 had already been tested, though not as specified (01A item 2, 01B item 14).
  - The live mode overrides the base mandate's limits (01A item 3).
  - #1 and #4 break the ETF rule under every mode (01A item 4).
  - Stock data starts 2013 (01A item 5).
  - SPMO's 2015-17 prices are stale (01A item 7).
  - Daily vs monthly Sharpe differs by 0.1 (01A item 8).
  - The drawdown leg admitted a mandate breach (01A item 9).
  - The deflated Sharpe doesn't bind against SPMO (01B item 18).
  - Cederburg et al.: momentum is the exception, the market factor is worse (01B item 15).
  - Fixed-fraction SPMO stays inside 30% (01C item 27).
  - Facilitator errors withdrawn: rounds 1-4 had 2 passes, not 0 (01A item 1); the v1.6 drawdown range (01C item 26).
- **Votes that moved:**
  - **researcher, B → D.** Causes: the power analysis (01B item 17); the factor_tests signal table; the data gaps (01A item 5, 01B item 21).
    - 01C item 28, published after the vote, qualifies the second cause: that file uses today's universe, and MOM 6-1 reached t 1.72.
  - **risk, A → D.** Causes: SPMO's best months were high-vol (01B item 16), plus the operator's 2020 exposure path; the skeptic's "the question is free" (R1 §5); its own fixed-fraction check (01C item 27).
- **Conditions relaxed:**
  - The data seat withdrew "never sector residuals" after measuring the label look-ahead (01C item 29).
  - The skeptic withdrew the later #3 signal test (01B item 21).

## 8. Limits of this council

- **Simulated perspectives.** These are archetypes, not real stakeholders. The one real stakeholder, the account owner, has not been asked anything yet, and step 1 fixes that.
- **Mode.** Parallel: one subagent per seat in Round 1, the same agents resumed for Round 2. Round 2 agents carried their own Round 1 context.
- **Unverified claims (VERIFICATION.md §2):**
  - GrossProfit coverage at 37% (V73);
  - "−40.8% from the 2018 peak" (memory file only);
  - the "half the volatility" attribution (V88);
  - Barroso & Santa-Clara's 12% target (V92);
  - whether paper cash earns interest.
- **Estimates.** The statistician's Monte Carlo (7-14% false passes) is an estimate, not re-run by the verifier. Every candidate's odds are judgement; no candidate was backtested.
- **Window.** Every in-window number covers 2015-2026: one fast crash, no 2008, and a period in which SPMO was the best ETF on disk. SPMO was chosen as the benchmark on 2026-09-30, after it had won (01A item 13).
- **Facilitator.** The facilitator proposed the five candidates and earlier recommended #1 and #2. The council tested that leaning and largely did not support it as a way to beat SPMO.
- **Real-world checks that should follow:**
  - the user's mandate answers;
  - a few months of live-vs-backtest fills;
  - for any ETF holding, the order-splitting code and a dry run of one full tranche cycle.
- **Not investment advice.** Decisions about real money belong with the user and, if real money is ever involved, a licensed adviser.
