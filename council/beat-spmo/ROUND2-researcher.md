# ROUND 2: Quant researcher (momentum) (researcher)

**Read:** ROUND1-TALLY.md, ADDENDUM-01A and ADDENDUM-01B, all six Round 1 reports, VERIFICATION.md (the verdicts that concern this seat and the candidates), and `research/results/factor_tests.md` (outside the council folder; read-only).

**Vote:** D
**Changed from round 1:** yes: from B (#2 first) to D (ask the mandate question first, then one branch). Three things changed it:
- the statistician's power analysis, as corrected in ADDENDUM-01B item 17;
- the residual-momentum signal test that ADDENDUM-01A item 2 / 01B item 14 cite (V44), read in full in `research/results/factor_tests.md`;
- the data gaps for #2 in ADDENDUM-01A item 5 and 01B item 21.

**Confidence:** medium

## 1. Vote and reason

The new evidence weakened my Round 1 case. #2 is still the best-grounded stock-picking idea, but it no longer looks like a way to beat SPMO. #1 is still a weak way to beat SPMO; its only defensible use is as a drawdown overlay on an SPMO holding.

So the research choice should follow what the account can hold. That is a free question for the user, and it decides which comparison is the right one. That is option D, with two conditions.

1. **My case for "#2 beats SPMO" is weaker than I argued in Round 1.**
   - **The signal test.** `research/results/factor_tests.md` (fact) gives the top-quintile-minus-equal-weight spread in 2014-21 for this universe:
     - residual 12-1: −0.01%/month (t −0.03);
     - risk-adjusted 12-1 (SPMO's own signal type): −0.02% (t −0.12);
     - plain 12-1: +0.14% (t 0.80).
     
     In 2022-26, residual is the strongest by t-stat (+0.40%, t 1.51), but nothing is significant.
   - **What that means (estimate).** Residual momentum is not worse than SPMO-style momentum here; the skeptic's "already lost" overstates it (V43). More importantly, no equal-weighted stock-level momentum spread can be detected in this universe in 2014-21, yet SPMO earned a Sharpe of 0.85.
   - **So SPMO's edge over this window probably comes from cap-weighted mega-cap and sector trends (estimate, inference).** That is not a cross-sectional signal a 20-name picker can rebuild. Residual momentum removes market and sector components, which is exactly what SPMO profited from.
   - **Power (item 17).** At ρ 0.85-0.90, the smallest gain a test could detect is about 0.35-0.40 Sharpe. My Round 1 chance of about 10-15% that #2 beats SPMO by the bar falls to about 5% (estimate). Any pass at that level would be mostly noise.
2. **#1 also fails on beating SPMO.**
   - SPMO's own high-vol months were its best (item 16, robust from 2018: 1.14 / 0.24 / 1.45).
   - The statistician's own pre-2015 SPY check shows no pattern (0.26 / 1.61 / 0.35, V48). So the out-of-window check the statistician proposes for A is close to answered already: on SPY it will most likely fail.
   - #1's only legitimate case is the risk seat's: a drawdown overlay on an SPMO holding. That matters only if the user allows ETFs.
3. **D puts the free question first and gives each answer the comparison it can actually support.**
   - **If ETFs are allowed:** holding SPMO meets the user's goal by construction, at zero trials. Running A then means one trial of #1 as a drawdown overlay, behind the statistician's pre-2015 check. I expect it to stop at that check.
   - **If ETFs are not allowed:** SPMO is a reference, not an achievable target. The useful question becomes whether #2 improves what the account can hold.
     - My condition for this branch: judge #2 first against the live agent's signal in the same engine and mode. Same plumbing, ρ likely 0.8 or higher (assumption), so the test has some power, and the result can be deployed.
     - Also report it against the round-5 SPMO-style replica and against SPMO.
4. **What my seat gives up.** I am credited for something that works. D may end with nothing new built (ETF branch, check fails) or with a #2 that improves the agent but still trails SPMO. I accept that. Backing B as a "beat SPMO" attempt would mean arguing for a test that, by the statistician's arithmetic and the signal data above, cannot produce a pass I would trust.

**Answers to the tally's section G:**

- **Q1 (#1 or #2 first).**
  - For beating SPMO: neither, honestly.
  - For a first build: #2 if ETFs are not allowed, #1 (gated) if they are.
  - Reasons that no longer hold:
    - my own "the residual top 100 carries similar beta, so the long-short gain won't transfer" survives in a stronger form (item 22, below);
    - the risk seat's "residual winners draw down less" does **not** hold (item 22);
    - the skeptic's "#2 already lost" is weaker than stated (V43 and the signal-test table above).
- **Q2 (the bar I would sign).** Written down before any run:
  1. **Comparator by branch.**
     - ETF branch: the candidate against SPMO, and against SPMO de-levered to the same volatility.
     - Stock branch: the candidate against the live-agent signal in the same engine (primary), the round-5 SPMO-style replica, and SPMO (reported).
  2. **Test.** One-sided paired test of the Sharpe difference: daily excess returns, stationary block bootstrap, p < 0.10.
     - The critical value is raised for the number of designs tested against that comparator.
     - The smallest detectable gain at the observed ρ is stated in the first line of the result.
     - If the gain cannot be detected, the report says "no detectable difference", not "fail" and not "pass".
  3. **Sharpe frequency.** Daily excess Sharpe, the project convention. Candidate and comparator run through the same code on the same start date (item 8).
  4. **Drawdown.** Worst drawdown ≤ 30% on **every** schedule, reported with and without the ladder (items 9 and 23).
  5. **Sub-periods.** July-2019 onward and cut-at-2025-12-31 serve as vetoes only: a pass is vetoed if the sign of the difference flips in either.

  For the account, I also sign the risk seat's second verdict, labelled separately as **"mandate-compliant substitute"**, not "beats SPMO":
  - Sharpe within 0.10 of SPMO;
  - drawdown ≤ 30% on every schedule;
  - better than de-levered SPMO at the same volatility.
- **Q3 (mandate question).** Before research. It costs nothing, and it decides which comparator and which candidate make sense.
- **Q4 (if #2 is built).** This changes from Round 1:
  - **Model: FF3 residuals**, the published Blitz-Huij-Martens design: 36 months, 12-1 residual sum ÷ residual standard deviation. I withdraw the sector-plus-market spec, for two reasons:
    - the sector labels are not point-in-time (item 6);
    - more importantly, I chose the sector version after measuring its overlap with SPMO-style picks on in-window data. That is the forking path the statistician warned about.
  - **Data start:** start the evaluation in 2016-07 using on-disk prices, with SPMO re-measured from the same date. Do not refetch, and do not shorten the regression window.
  - **FF3 file:** frozen with its CRSP vintage.
  - **Live use:** would need the operator's history-length check and a stated factor lag.
- **Q5 (trial budget and stop rule).** At most 2 trials in total for the chosen branch. The beat-SPMO line ends after it, whatever the result.
- **Q6 (if every candidate fails).** Put three options to the user, each with the mandate change it needs:
  - keep the agent (Sharpe ≈ 0.51; fits the mandate);
  - hold SPMO (0.85; needs the ETF, position and weight changes);
  - the 70/30 SPMO-agent blend, which passed its round-2 bar (item 1; 0.80, −27.2%).
  
  My research view: holding SPMO beats rebuilding it.

## 2. Response to other members

| Member | Point | Agree / disagree | Why |
|---|---|---|---|
| statistician | At ρ 0.85-0.95 a 0.05 margin is about 0.5 SE; the smallest detectable gain for a stock picker is about 0.35-0.40 | Agree | Confirmed by item 17. This is the main reason I no longer back #2 as a beat-SPMO test. |
| statistician | Forking paths: candidates were designed after seeing the sample | Agree, and it applies to me | My sector-residual choice was informed by in-window overlap numbers. Hence FF3 (Q4). |
| statistician | Run #1 first because its test is the most powerful | Disagree in part | A powerful test of a mechanism whose own data point the wrong way buys a confident "no". The statistician's own SPY 2002-15 terciles (V48) already suggest the pre-2015 check will fail. I accept the check as the gate. I reject running #1 inside the window before the user says ETFs are allowed. |
| skeptic | Hold-SPMO is option zero; the mandate question is free and comes first | Agree | It is the core of D. |
| skeptic | #2 "already tested twice and lost" | Disagree | V43: the tests were relatives (market-only residual inside an 18-name engine; a signal test on today's survivorship-biased universe), inside the timing noise band. In the same signal test, SPMO-style risk-adjusted momentum also showed nothing in 2014-21 (−0.02%, t −0.12). The data show that no stock-level momentum signal can be detected here, not that residual is worse. That supports the skeptic's wider conclusion more than the narrow one. |
| risk | The drawdown leg should be ≤ 30% on every schedule; compare any drawdown win with de-levered SPMO | Agree | Adopted in my Q2 bar. |
| risk | Residual winners carry less beta, so #2 draws down less | Disagree | Labelled as an assumption in the risk seat's report. Neither my computation (mean beta 1.08 vs 1.04) nor the verifier's (median 1.03 vs 1.04, item 22) shows lower beta. #2 has no drawdown mechanism, as the risk seat's own point 2 says of all stock pickers. |
| risk | Cederburg et al. (2020): momentum is the exception to vol management failing | Agree on the fact; disagree on applying it to #1 | Those are long-short portfolios scaled with leverage (item 15). A long-only overlay capped at 1.0x on SPMO (ρ 0.85 with SPY) sits closer to their market-factor case, which is worse in real time (0.42 vs 0.46). |
| data | FF3 or market-only, never sector, for #2 | Agree (changed) | Labels are not point-in-time, and the published design is FF3. See Q4. |
| data | Recompute SPMO's benchmark row under the judging rules before any run | Agree | The frequency choice alone moves Sharpe by 0.1 (item 8). This is a step-zero for either branch. |
| data | #4 second, with a rule-fixed list | Disagree | The data seat itself says the list's hindsight cannot be removed by data work. Factor momentum is documented in long-short factors (Ehsani & Linnainmaa 2022), not in near-beta-1 long-only style ETFs. |
| operator | #2 fits the existing engine; the 550-day cache would quietly starve a 36-month regression; nothing live before about 2026-10-22 | Agree | All confirmed (item 20). These become build conditions in the stock branch. |

## 3. Corrections accepted or disputed

- **Item 22 (my beta claim did not reproduce). Accepted.**
  - **Mislabel:** my Round 1 called the figures "median beta". They were the median across dates of each date's **mean** top-100 beta (`.mean()` in my scratch script). The verifier's median of medians gives 1.03 vs 1.04. Both reproduce under their own definitions; the mean is pulled up by a high-beta tail among residual winners.
  - **Does it matter?** It strengthens my point rather than weakening it: under either definition, long-only residual winners do not carry less beta than SPMO-style winners. So the long-short "half the volatility" gain does not transfer.
  - **Who it hurts:** the risk seat's assumption that #2 draws down less, not my argument.
- **Item 16 (my 2012-2026 factor claim). Accepted.**
  - **Retraction:** I withdraw "the pattern is gone". It depends on tercile cut-offs set within the period. With full-sample cut-offs, 2012-26 gives 0.63 / 0.05 / 0.18, so low-vol months still beat high-vol months in the long-short factor.
  - **Does it matter?** Little. The evidence relevant to a long-only overlay capped at 1.0x is SPMO's own pattern (confirmed, robust from 2018) and SPY's (no pattern). The risk seat's replication (item 23) shows the post-2012 gain from vol-scaling the factor is small even with 2x leverage (0.18 → 0.24).
- **Items 2 / 14 (relatives already tested). Accepted, with the reading in section 2:** they lower #2's prior, but they do not single residual momentum out as worse.
- **Item 5 (data start 2013-06). Accepted.** I propose a stated 2016-07 start.
- **Item 6 (sector labels are current Yahoo labels). Accepted.** I move to FF3.
- **Item 15 (momentum is Cederburg's exception). Accepted as fact; disputed as applying to #1** (section 2).
- **Item 19 (fit depends on the number of names). Accepted.** It confirms my Round 1 point that no candidate as described could be traded.
- **Item 21 (78% coverage at the window start). Accepted.** The gap falls on 2015-19. A later start (2016-07) reduces but does not remove it. A coverage-by-year table must accompany any stock-picker result.
- **Item 24 (V88, the "about half the volatility" attribution unverified). Accepted as unverified.** Blitz, Hanauer & Vidojevic (2020) is cited correctly. The volatility attribution came from a web-search summary. `research/REPORT.md` line 158 makes the same claim for Blitz-Huij-Martens (2011) ("similar return at about 45% lower volatility"), but that is the project's own summary, not a primary check.
- **Item 25 (38.2%, not 37%). Accepted.**

## 4. What would reverse this vote

- **To B (#2 first, regardless of the mandate):** a published long-only, large-cap (S&P 500 or similar) residual-momentum result showing a Sharpe gain of 0.2 or more over total-return momentum, out of sample after publication. I searched abstracts only and found none; that is not proof none exists.
- **To C (do nothing):** any one of these:
  - the user says no to ETFs, and the council will not accept the live agent as #2's primary comparator (then a #2 run is a beat-SPMO test it cannot pass detectably);
  - an FF3-residual top-20 overlap with SPMO-style picks above 60% at the median, found before the run (then #2 is not a distinct idea);
  - the 36-month history check finds more than 15% of members ineligible on a typical date (the operator's threshold).
- **To A (#1 first, without the mandate question):** the statistician's pre-2015 check passing clearly. That means the capped long-only rule raising Sharpe by 0.15 or more in both halves of the French top-momentum-decile history and not lowering it on SPY. I would then accept running it even before the user answers, since a real mechanism would be worth knowing.

## 5. Dissent to record

The vote is not yet tallied, so this is recorded in case D and my conditions are in the minority. The strongest form:

- **No stock picker can honestly beat SPMO here.** This universe shows no detectable equal-weighted momentum spread in 2014-21 for any momentum signal, the SPMO-style one included. A stock-built portfolio starts about 0.10 Sharpe behind. The smallest gain the test could detect is about 0.35-0.40. So no stock picker (#2, #3, #5) can produce a beat-SPMO pass that means anything. Running one as a beat-SPMO test is a trial spent to create a possible false win.
- **#1 should not run inside the window before the user allows ETFs.** Its own history says it cuts SPMO's best months, and its out-of-window check on SPY is already pointing to failure.
- **The only research with real decision value is #2 against the live agent's signal**, and only if the account cannot hold SPMO. Everything else is the user's mandate decision, not a research question.

