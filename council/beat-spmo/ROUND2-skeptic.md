# ROUND 2: Sceptical reviewer (do nothing) (skeptic)

**Read:** ROUND1-TALLY.md, every ADDENDUM-01*, and all Round 1 reports.

**Vote:** Other: D without branch B ("D-prime"). Ask the user the ETF / mandate question first, before any build.
- **If the user allows ETFs:** treat holding SPMO as the baseline, and allow at most one gated #1 trial under option A's protocol, judged as a drawdown overlay.
- **If the user does not allow ETFs:** stop. No #2, and no further beat-SPMO research (option C).
- My second choice is C. I oppose B, and I oppose A when it runs before the mandate answer.

**Changed from round 1:** no. My Round 1 ranking already put #1 second, "only if the user first amends the mandate", as one pre-registered drawdown trial. This vote states that ranking as a branch. One secondary item changed: I withdraw the later #3 signal test I offered in Round 1, because of ADDENDUM-01B item 21 and the data seat's §2.5 (the frames API has no filing date, and gross profit is tagged for about 37% of members). ADDENDUM-01B item 14 narrows my "already tested and lost" claim. I accept that, and §3 says why it does not move the vote.
**Confidence:** high that the mandate question must come first and that #2 should not be built. Medium on whether the single #1 trial is worth running even after a "yes".

## 1. Vote and reason

1. **The cheapest decisive step is still unasked, and it costs nothing.** All six seats agree that #1 and #4 cannot go live without the ETF decision (tally C). The split is only on whether to ask before or after research. Asking first costs about ten minutes and no trials.
   - **If the answer is "yes":** holding SPMO matches SPMO by construction (Sharpe 0.85, F1). The only question left is whether a drawdown overlay is worth adding. That is hours of work and one trial.
   - **If the answer is "no":** no tested or proposed design that the account can trade has come within 0.10 Sharpe of SPMO (V95: round-5/6 medians −0.104 and −0.105). The goal should then be restated against the live agent, not SPMO. Building first inverts the order of a free decision and a costly one.
   - **There is no time pressure (fact).** The operator seat says nothing can go live before the October tranche migration ends (about 2026-10-22, estimate).
2. **The council already agrees on the facts that make research a poor bet.** Every seat puts the odds of an honest pass low (tally C: "All six seats put the odds of any candidate passing honestly as low"). No #1 backer expects it to beat SPMO's Sharpe. The bar cannot detect 0.05:
   - the paired SE is about 0.10 at ρ 0.95 (ADDENDUM-01B item 17);
   - t = 2 on a true +0.05 needs about 160 years.

   A design run under these conditions has two likely outcomes: "no detectable difference", or a lucky pass that no paper record can falsify for decades. The statistician's Monte Carlo has a null candidate passing the whole bar 7-14% of the time and a true +0.10 candidate passing only 16-52% (estimate, statistician §3).
3. **Branch B (#2 if no ETFs) is the part of D I reject.** By its own sponsor's estimate, #2 has "under 5%" odds in the mandate form the account could trade (researcher §1 table). It has 10-15% odds in the 100-name research form, which is a "winner the account cannot hold" (researcher §4, own words). On top of that, #2 carries:
   - the rebuild penalty (about 0.10, F7);
   - a 78% survivorship coverage gap at the window start (ADDENDUM-01B item 21);
   - a price window that is too short for a 36-month regression (item 5);
   - today's sector labels used as a regressor (item 6);
   - a market-only relative that already scored 0.33 vs 0.42 (item 14).

   With the cost (1-3 days and 1-2 trials) set against those odds, this seat expects the build to return nothing (estimate).
4. **Why I accept one #1 trial after a "yes" and not before.**
   - **Tradability is my red line**, and a "yes" removes it.
   - **Item 14 is fair.** The earlier vol-target test (V41) was applied to the agent's own equity curve, not to SPMO, so vol-targeting SPMO is untested in the narrow sense. That meets my card's "would change its mind" condition (cheap, data on disk, an untested application) better than I credited in Round 1.
   - **The trial must be framed honestly.** My expectation is a lower CAGR with a drawdown win that rests on one event:
     - SPMO's high-vol months were its best, and still are from 2018 (item 16: 1.14 / 0.24 / 1.45);
     - the 2020 path holds about 30% exposure through a +45% rebound (V83);
     - the 2022 bear started from 15.8% vol, so the overlay barely acts (risk §1.3).

   So the trial should be judged on drawdown at nearly SPMO's Sharpe, against SPMO de-levered to the same average exposure, as risk proposes. It should not be sold as "beating SPMO".
5. **The beat-SPMO line ends after this branch, whatever happens.** If the gated #1 trial fails, or the answer is "no", the council's finding should be the one the project already wrote down: "holding SPMO beats rebuilding it". The account decision is then holding SPMO versus keeping the agent, a choice between drawdown and Sharpe (§2, Q6). It is not another research round.

## 2. Response to other members

| Member | Point | Agree / disagree | Why |
|---|---|---|---|
| statistician | The bar cannot detect 0.05. The deflated Sharpe does not bind against SPMO. The candidates were designed after seeing the sample. "Do nothing" is the null hypothesis, not the winner. | **Agree** | Settled by ADDENDUM-01B items 17-18 and V56/V58. Forking paths are the strongest reason to refuse a run whose settings are not fixed from outside the window. |
| statistician | Run #1 as one trial after a pre-2015 gate, ranked above "do nothing" | **Partly disagree** | A null result is informative only if a decision depends on it. If the user will not allow ETFs, no decision depends on #1's result, so the gate and trial come **after** the mandate answer. Also, the statistician's own pre-2015 SPY tercile check found no pattern (0.26 / 1.61 / 0.35, statistician §3). The gate it proposes includes "does not lower it on SPY", which that check already hints #1 will fail. I support the gate as the first step after a "yes", and I hold the statistician to its stated rule: if the gate fails, run nothing. |
| researcher | SPMO's own vol data argues against #1; #4 and #5 should be dropped (Martineau 2022) | **Agree** | Confirmed (V45-V46, item 16, item 24). |
| researcher | Build #2 first as one frozen spec | **Disagree** | The researcher's own odds are under 5% in the tradable form, and a research-form pass needs a mandate change the user has not been asked about. Item 22 removes the researcher's beta caveat (1.03 vs 1.04, not 1.08), so residual picks are not riskier. But the only argument left for #2 is "different names" (35% top-20 overlap), and different names are not an expected edge. The researcher also says: "If #2 fails, 'do nothing' should win." I ask the council to apply that answer now, since no stated evidence makes the pass likely. |
| operator | Ask the ETF question before #1; nothing live before the migration ends; the live quality screen was never backtested | **Agree** | The order-size abort and the missing order splitting (item 20) mean #1 or #4 need new code paths that a "no" would waste. The operator and I are the only seats asking the question first, and the operator's evidence is the stronger part of that case. |
| operator | #2 first because it is the only one tradable unchanged | **Disagree** | The operator's own rule ranks by "chance × tradability". Tradable times under 5% is not better than not building. That #2 would fit the plumbing is a reason it would be cheap to deploy, not a reason it would win. |
| risk | Rewrite the drawdown leg to ≤ −30% on every schedule. Compare #1 with SPMO de-levered to the same volatility. The ladder's high-water-mark reset means 30% is not hard. | **Agree** | These are the right corrections to the bar (items 9, 23). I adopt them in Q2. |
| risk | #1 first as a drawdown control | **Partly disagree** | Risk's own French-factor check gives 2012-26 Sharpe 0.18 → 0.24 with drawdown −25% → −24%, about no change. The drawdown win in this window rests on one 23-day crash (statistician §2). v1.6 already sits at −28.1% to −29.1% on every schedule (item 23), so the account already has a drawdown-compliant option. #1 is only relevant if the user chooses SPMO, which is my point about order. |
| data | SPMO's 2015-17 prices are stale; daily vs monthly Sharpe differs by about 0.1; stock pickers have a 78% coverage gap | **Agree** | Items 7, 8, 21 are confirmed. They make every stock-picker "pass" harder to trust, and they mean any #1 run must fix its frequency and start date before it is run. |
| data | #4 second, with a rule-fixed ETF list | **Disagree** | A rule-fixed list removes the hindsight in the list but not in the mechanism. Under any mode it is still untradable (item 19). It belongs to the timing family that failed (round 5 #2a: 0.67 vs 0.85). SPMO also has no 12-month return until 2016-10 (item 12). |

## 3. Corrections accepted or disputed

- **Item 14 / V43 ("MISLEADING"): accepted.** My Round 1 headline, "#1 and #2 have already been tested in this project and lost", overstated it. My §2.1 noted that the design differed, but the position line did not.
  - The correct statement: close relatives were tested and fell inside the noise band. These were a vol cap on the agent's own equity, capped at 95%, and a same-window market-only residual in the 18-name engine.
  - **Does it matter to me?** For #1, yes, a little: applying vol targeting to SPMO is untested, which is why I now accept one gated trial after a "yes". For #2, not much: the case against it now rests on odds, data and tradability (§1.3), not on the earlier test.
- **Item 15 (Cederburg et al., momentum is the exception): accepted.** It corrects the impression my Round 1 citation left. Two points still bound it: every case in the paper is a long-short factor scaled with leverage, and the market factor got worse in real time (0.42 vs 0.46). SPMO has ρ 0.85 with SPY (F4) and is long-only with a 1.0x cap, so the paper does not settle which history applies (item 25, disagreement 2). It is a reason to let the pre-2015 gate decide, not a reason to expect a win.
- **Item 16 and V46: accepted.** My exact tercile values differ from the verifier's (excess 12.5 / 10.0 / 29.7%; Sharpe 0.95 / 0.56 / 1.46). My method was monthly sums of daily excess return times 12, over the monthly standard deviation of daily returns. That is a different but legitimate construction. The ordering is the same, and it holds from 2018, clear of the stale prices.
- **Item 17: accepted.** My SEs (0.088 at ρ 0.96, 0.17 at 0.85, 0.24 at 0.70) agree with the revised figures. I replace my rough "30-60% that one of five null candidates passes" with the statistician's Monte Carlo per-candidate rate (7-14%). For five candidates that gives roughly 30-50% (estimate: 1 − 0.9⁵ to 1 − 0.86⁵, before knob variants).
- **Item 3 (live mode overrides): accepted.** It corrects my Round 1 statement that #1 and #4 break "15-20 positions, 8% max weight". Under the live mode the limits are 8-10 positions and 16% maximum weight. #1 and #4 still break both, plus the ETF exclusion, which no mode overrides (items 4, 19). My conclusion stands.
- **Item 12: accepted.** The live v1.6 deflated Sharpe is 86%, not 85%.
- **V82: accepted.** 38.2% of days above 18% vol, not 37%.
- **Disputed: nothing on the evidence.** I dispute one inference in the tally's option D: that choosing by tradability "couples the research choice to tradability rather than to expected edge". With every seat putting expected edge low, tradability and cost are the only things that separate the options. Coupling to them is the right design, not a flaw.

**Answers to the tally's section G:**

- **Q1 (#1 or #2):** #1, but only after a "yes" on ETFs. It is cheaper, uses clean data (no survivorship gap), gives the highest-power test, and can be gated on pre-2015 data first. None of #2's Round 1 reasons survive the addenda in a form that raises its odds:
  - the beta caveat is gone (item 22);
  - the data gaps are confirmed (items 5, 21);
  - the sponsor gives it under 5% in the tradable form.
- **Q2 (the bar I would sign):**
  - The first line of any report states the smallest gain detectable at the realised ρ.
  - Sharpe: a one-sided paired test against SPMO (block bootstrap on daily excess returns), with p counted over every design ever tested against SPMO (5 so far plus new ones).
  - Drawdown: ≤ −30% on **every** schedule.
  - Sharpe computed from daily data, with SPMO and the candidate through the same code and the same start date.
  - For #1 specifically, a "win" means all three of:
    - drawdown ≤ 30% on every schedule;
    - a paired Sharpe difference vs SPMO not significantly negative;
    - higher Sharpe or shallower drawdown than SPMO de-levered by a static mix to the same average exposure.

    If it only matches the static mix, the overlay adds nothing that a fixed SPMO/T-bill split would not.
- **Q3 (mandate before research or before deployment): before research.**
  - Zero cost and no deadline.
  - A "no" kills #1 and #4 and turns "beat SPMO" into the wrong goal for the account.
  - A "yes" makes holding SPMO the baseline and shrinks the research question to one overlay.

  I would drop this condition only if the user says plainly that they want #1 run for learning value regardless of tradability. That is their call, and it is not one this council can make for them.
- **Q4 (#2 residual model):** not applicable, since I oppose building it. If the council overrules me, I back the data seat: FF3 or market-only residuals, never today's sector labels, and prices refetched to about 2012-10 rather than a shortened window. Any shortened window counts as a trial.
- **Q5 (budget and stop rule):** at most 2 trials:
  - the statistician's pre-2015 gate, counted in `journey.yaml` even though it uses out-of-window data;
  - one #1 run.

  If the gate fails, run nothing. **Yes, the beat-SPMO line ends after this branch, whatever the result.** Reopening it should need all of the following:
  - a mechanism not tested in rounds 1-6 or in this council;
  - a written pre-registration;
  - the user's explicit request.
- **Q6 (if every candidate fails):** put hold-SPMO to the user, framed as the real trade-off rather than "SPMO wins":
  - **SPMO:** Sharpe 0.85, but a −30.9% worst drawdown that breaks the 30% limit once in 11 years, by 0.9 points (F1, F2).
  - **The live agent:** Sharpe 0.51, deflated Sharpe 86% (below the project's own 95%), and a worst drawdown of −28.1% to −29.1% that stays inside the limit (item 23).

  The council should present that choice, not decide it. It should state that further research has not shown a way to close the 0.34 Sharpe gap and that the test cannot detect a 0.05 one.

## 4. What would reverse this vote

- **To A (run #1 before the mandate answer):** the user says they want #1 researched regardless of tradability.
- **To C outright (no #1 even after a "yes"):** the statistician's pre-2015 gate fails, by the statistician's own rule decided in advance. The rule: the capped long-only rule raises Sharpe by less than 0.10 in either half of the French top-momentum-decile history, or lowers it on SPY 1993/2002-2015.
- **To accept a single #2 trial (B):** a pre-registered **signal-only** test (counted as a trial) in the existing `factor_tests.py` framework passes.
  - Setup: FF3 or market-only 36-month residual 12-1, on the **point-in-time** S&P 500 universe, prices refetched to 2012.
  - Pass: top quintile minus equal-weight shows Newey-West **t ≥ 2.0 in both** 2014-21 and 2022-26, and beats plain 12-1 in both periods.
  - No signal in REPORT.md H1 met that bar, which is why I expect it to fail.
- **No addendum or seat argument has moved the vote.** Item 14 and item 15 shift my reading of #1 slightly towards one gated trial. That shift is already in this vote.

## 5. Dissent to record

This seat is in the minority (Round 1: 1 of 6 for doing nothing). For the recommendation, unweakened:

> The council is about to spend trials on a question it has shown it cannot answer. All six seats agree the bar cannot detect the 0.05 margin. A true +0.05 needs about 160 years at ρ 0.95, and a no-edge candidate passes the whole bar 7-14% of the time. All six put the odds of an honest pass low, and no seat backs any candidate because it expects it to beat SPMO's Sharpe. The two front-runners have these problems:
> - **#1** cannot be traded without a mandate change, and SPMO's own data (high-vol months best, also from 2018) says it would cut the rebounds.
> - **#2** is given under 5% by its own sponsor in the only form the account can hold.
>
> The one action that reaches SPMO's performance by construction, holding SPMO, costs zero trials. It waits on a ten-minute decision that nobody has put to the user. There is no deadline, because nothing can go live before the migration ends.
>
> Running research before that question puts the order backwards:
> - On a "yes", what is left is one hours-long drawdown overlay.
> - On a "no", "beat SPMO" is out of reach for this account, and the research is aimed at the wrong benchmark.
>
> Every trial run now raises the hurdle for any future good idea. The likeliest positive result is a lucky pass that no paper record can disprove for decades.
>
> **Recommendation this seat would sign:**
> - Ask the user first.
> - Build nothing until they answer.
> - On a "yes", run at most the pre-2015 gate plus one frozen #1 trial, judged as a drawdown overlay against de-levered SPMO.
> - On a "no", stop.
> - In either case, close the beat-SPMO line, and present the account decision as SPMO's higher Sharpe against the agent's compliance with the 30% limit.
