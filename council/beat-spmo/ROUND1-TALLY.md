# ROUND 1: tally and options

Written after all 6 voting members reported. Raw reports sit beside this file and are
the record; this file does not replace them. The options below are offered as options, with **no
claim that any one of them satisfies every member's conditions.**

## A. Corrections since the dossier

Read ADDENDUM-01A (items 1-13) and ADDENDUM-01B (items 14-25) in full. The items that most change the picture:

- **Items 2 and 14:** relatives of #1 and #2 were tested before, but not as specified. One test put a 20% vol target on the agent's equity curve, not SPMO. The other used a market-only residual inside the ~18-name agent engine, Sharpe 0.33 vs 0.42.
- **Items 3, 4 and 19:**
  - Live-mode limits differ from the base mandate.
  - #1 and #4 break the ETF exclusion under any mode, plus several other rules.
  - A buy above the order cap aborts the whole run.
  - #2, #3 and #5 fit in a 15-20-name or 8-10-per-tranche form, but not in a 100-name form.
- **Item 5:** stock prices start 2013-06-03, too late for a 36-month regression at 2015-10-12.
- **Items 7 and 8:**
  - SPMO's 2015-17 prices are stale.
  - Daily vs monthly Sharpe differs by about 0.1, twice the proposed margin.
- **Item 9:** the proposed drawdown leg (median ≥ −30.9%) is looser than the mandate's 30%.
- **Items 10, 17 and 18:**
  - The paired Sharpe-difference SE is about 0.10 at ρ 0.95, so a 0.05 margin is about 0.5 SE.
  - The 292-trial deflated Sharpe does not bind against SPMO (SPMO itself scores 98.5%).
- **Item 15:** in Cederburg et al. (2020), vol management does not help in general, but momentum is the exception; for the market factor it is worse in real time.
- **Item 16:** SPMO's own high-vol months were its best (0.95 / 0.56 / 1.46), and this holds from 2018 too.
- **Item 21:** stock-picker data covers about 78% of S&P 500 members at the window start.
- **Item 22:** the claim that residual winners carry more beta did not reproduce (1.03 vs 1.04).

## B. Positions

| Seat | Weight | Position (own words) | Main reason | Key condition |
|---|---:|---|---|---|
| researcher | 1 | Build #2 first, as one fixed, pre-registered spec of sector-residual momentum with a hard stop rule. Drop #4 and #5. Every candidate has low odds (about 15% at best). | Only candidate with replicated, recent, not purely short-leg evidence, and a distinct name set (35% top-20 overlap); SPMO's own vol data argues against #1 | One spec, judged first against the round-5 SPMO-style replica (0.75), then SPMO; at most 3 trials; stop if it fails |
| statistician | 1 | Do not run any candidate against the bar as written. Fix the test first, then run only #1 as one trial, after a check on data from before the window. If #1 fails, stop. | The bar cannot detect 0.05 (power 7-14%; a null passes 7-14%); #1 has the highest ρ, so the most powerful test and fewest knobs | Paired one-sided test, multiplicity counted, drawdown ≤ 30%, pre-2015 mechanism check passes first |
| skeptic | 1 | Do nothing on new research. Put the hold-SPMO / mandate question to the user first. | Prior tests of #1/#2 relatives lost; #1/#4 untradeable; the bar can't detect the margin; holding SPMO closes the gap by construction | If research goes ahead: at most 2 candidates, one spec each, stop at first failure, then end the beat-SPMO line |
| data | 1 | Build #1 first, because it needs no new data and has no survivorship gap. #4 second only with a rule-fixed ETF list; #2 only with FF3/market-only residuals. | A pass is most likely to be real (not a data artifact) for ETF-based designs | Fix SPMO's benchmark row (frequency, start date) before any run; MTUM/SPY controls for #1 |
| operator | 1 | Build #2 first. It is the only candidate the current mandate and engine can trade unchanged. Run #1 only after the user says whether ETFs are allowed. | Same plumbing, same order count; #1/#4 need new code paths and a mandate change | Nothing live before the October migration ends (~2026-10-22); 36-month history check; fails loudly |
| risk | 1 | Build #1 first, but judge it as a drawdown control rather than a Sharpe contest. Rewrite the bar to ≤ −30% on every schedule plus a pre-2015 stress proxy. | Only #1 (and #4) have an exposure-cutting mechanism; the benchmark itself breaches the mandate | Compare with SPMO de-levered to the same vol; no stock picker live unless ≤ 30% on every schedule |

Headcount on what to build first: **#1: 3 of 6** (statistician, data, risk; statistician only after a pre-2015 check and a corrected bar). **#2: 2 of 6** (researcher, operator). **Do nothing: 1 of 6** (skeptic). Weighted: the same (all weights 1). No majority.

## C. Where the council agrees

**On the action:**
- **No seat ranks #3, #4 or #5 first.** #5 ranks 5th-6th for five seats (4th for the skeptic). #3 ranks 4th-6th for all six. #4 is 6th for four seats; the data seat puts it 2nd, conditionally.
- **All six want one pre-registered, frozen spec per candidate, every variant counted, and a stop rule.** Proposed budgets: 2-3 trials in total (researcher 3, statistician 3, skeptic 2).
- **Fix the bar before any run.** Five of six seats propose changes (all but the operator, who adds operational conditions instead):
  - drawdown ≤ 30% rather than SPMO's −30.9%: risk, skeptic, statistician, operator;
  - a paired / significance test: statistician, skeptic;
  - a fixed Sharpe frequency and start date: data;
  - a comparison against the SPMO-style replica as well as SPMO: researcher, statistician.
- **"Do nothing" should be split into "keep the agent" (Sharpe ≈ 0.51) and "hold SPMO" (0.85, needs a mandate change).** Raised by skeptic, operator, risk and statistician.
- **Ask the user the ETF / mandate question.** Every seat says #1 or #4 cannot go live without it. They disagree on whether it must come *before* research (skeptic, operator) or only before deployment (statistician, data, risk).

**On the reasons:** much less agreement. The #1 backers differ in why:
- statistician: test power;
- data: data integrity;
- risk: drawdown control.

None of the three backs #1 because they expect it to beat SPMO's Sharpe. All six seats put the odds of any candidate passing honestly as low.

## D. Where it splits

1. **#1 first or #2 first.** The action depends on this.
   - For #1:
     - cheapest, data on disk, no survivorship gap (items 7, 21);
     - highest-power test (ρ ≈ 0.97 expected);
     - momentum is the exception in Cederburg et al. (item 15);
     - cuts exposure in fast crashes (2020 path).
   - Against #1:
     - SPMO's own high-vol months were its best (item 16), so it would sit at about 30% invested through the 2020 rebound;
     - the market factor fails vol management in real time (item 15);
     - it can't be traded without a mandate change (item 4).
   - For #2:
     - tradeable unchanged in the mandate form (item 19);
     - a distinct name set;
     - the published evidence is replicated.
   - Against #2:
     - a relative (market-only residual inside the agent engine) already lost (item 14);
     - the rebuild penalty (~0.10 Sharpe, F7);
     - the data window gap (item 5) and survivorship gap (item 21);
     - a weaker test (ρ ≈ 0.85-0.90).
2. **What "win" means: beating SPMO's Sharpe, or staying within 30% drawdown at a Sharpe near SPMO's.**
   - The risk seat would accept roughly equal Sharpe with about −25% drawdown over +0.05 Sharpe with −31%.
   - The other seats keep the Sharpe framing.
   - The action depends on this: it decides how #1 is judged.
3. **Order of the mandate question.**
   - Before any research: skeptic, operator.
   - Only before deployment: statistician, data, risk.
   - The action depends on this only for #1/#4.
4. **#2's residual model: sector + market (researcher) or FF3 / market-only (data).** Unsettled (ADDENDUM-01B, disagreement 1). It matters only if #2 is chosen.
5. **Whether to run anything.** The skeptic says no. The statistician would run only #1, and only if the pre-2015 check passes. The other four would run something.

## E. What each seat added

| Seat | A point no other seat made |
|---|---|
| researcher | SPMO's next-month Sharpe by vol tercile, showing the high-vol third best; overlap of residual and SPMO-style picks (35% top-20 with sectors); post-earnings drift gone in large caps (Martineau 2022) |
| statistician | Power analysis and Monte Carlo of the whole bar (a null passes 7-14%, a true +0.10 passes 16-52%); the pre-2015 out-of-window check as a cheap gate; the forking-paths problem (candidates designed after seeing the sample) |
| skeptic | Found the earlier vol-target and residual tests (strategy_tests.md, REPORT H1); SPMO was added as a benchmark after it won; the mandate's stated objective is SPY with min Sharpe 0.8 |
| data | Survivorship coverage gap (78% at the window start); SPMO's stale 2015-17 prices; daily vs monthly Sharpe gap; frames API has no filing date (so #3 is under-scoped); #4's ETF list is hindsight and SPMO has no 12-month return until Oct 2016 |
| operator | Live-mode overrides; a buy over the cap aborts the whole run, and there is no order splitting; the live quality screen was never backtested; the 550-day cache would silently starve a 36-month regression; first-fill slippage; migration timing |
| risk | The drawdown leg admits a mandate breach; the ladder's high-water-mark reset makes 30% not hard; Cederburg et al.'s momentum exception; compare #1 with SPMO de-levered to the same vol; a 2008 SPY stress proxy |

Every seat added something distinct; none is flagged.

## F. Options for Round 2

"Other" is always allowed. The options are not mutually ranked.

- **A.** #1 first, under a corrected bar.
  - Freeze #1: 63-day vol, 18% target, 1.0x cap, T-bills otherwise; trade only at a fixed rebalance with a stated band.
  - First, the statistician's pre-2015 check: SPY 1993/2002-2015 and the French top-momentum decile. Continue only if it holds.
  - Then run once on 2015-2026, judged by:
    - a paired test vs SPMO;
    - drawdown ≤ 30% on every schedule;
    - a fixed Sharpe frequency;
    - a comparison against SPMO de-levered to the same vol.
  - Deployment needs the user's mandate decision.
  - Backed by: statistician, data, risk (Round 1). Cost: hours; 1-2 trials. Main risk: SPMO's own history says it cuts the best months, so the likeliest outcome is "no detectable difference".
- **B.** #2 first, one frozen spec.
  - The residual model is decided before the run (sector vs FF3, disagreement 1).
  - The data gap (item 5) is fixed by refetching or a stated later start.
  - Judge first against the round-5 SPMO-style replica, then SPMO, under the corrected bar.
  - If it passes, a second and final trial in the mandate form (8-10 per tranche or 15-20 names).
  - Backed by: researcher, operator. Cost: 1-3 days; 1-2 trials. Main risk: a relative already lost; weak test power; the rebuild penalty.
- **C.** Do nothing.
  - No new candidate research.
  - Put the hold-SPMO / mandate question to the user.
  - If research continues later, only a single #3 *signal* test (profitability-screened 12-1 in `factor_tests.py`, needs t ≥ 2 in both periods), and only once its fundamentals pass a positive control.
  - Backed by: skeptic. Cost: zero trials. Main risk: if the user won't hold SPMO, the account keeps a 0.51-Sharpe agent and the most distinct untested idea (#2 with sector or FF3 residuals) stays untested.
- **D.** Mandate question first, then one branch.
  - Ask the user the ETF / mandate question before any build.
  - If ETFs are allowed: run A.
  - If not: run B.
  - Either way, at most 2 trials, the corrected bar, and a stop after the branch.
  - Backed by: no seat as stated. The facilitator composed it from the operator's and skeptic's cheapest first step plus options A and B. Cost: zero trials before the answer; then as A or B. Main risk: it delays the work, and it couples the research choice to tradability rather than to expected edge.

## G. Questions for Round 2

1. With items 14-16, 19 and 22 in hand, is #1 or #2 the better first build? Does any seat's reason for its Round 1 pick no longer hold?
2. Should a "win" be defined on Sharpe vs SPMO, on drawdown within 30% at near-SPMO Sharpe, or both? State the bar you would sign.
3. Must the user's mandate / ETF decision come before any research, or only before deployment?
4. If #2 is built, which residual model, and how should the 2013 data start be handled?
5. Trial budget (2 or 3) and stop rule: after this branch, does the beat-SPMO line end?
6. Unanswered from the dossier (Q4): if every candidate fails, what is the recommendation on the account itself: keep the agent, or put hold-SPMO to the user?
