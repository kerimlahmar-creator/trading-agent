# ROUND 2: Statistician (overfitting) (statistician)

**Read:** ROUND1-TALLY.md, every ADDENDUM-01* (01A items 1-13, 01B items 14-25), all Round 1 reports (researcher, statistician, skeptic, data, operator, risk), and the statistician lines of VERIFICATION.md (V48, V50, V52, V54, V57-V59, V78, V79, V82, V92).

**Vote:** A, with two amendments. (1) The mandate question goes to the user now, in parallel, at no cost. If the user rules out ETFs, the fallback is **C**, not B. (2) The out-of-window gate supplies the evidence. The 2015-2026 run is only a non-inferiority check, and a pass is never labelled "beats SPMO".
**Changed from round 1:** no. My prior for #1 is lower after ADDENDUM-01B items 15 and 16 and the 2020 exposure path (operator §3, researcher §1.2), but nothing in them changes which test is worth running. One threshold is refined, with the reason given in §1b: the gate's per-half bar is now a single +0.10 cut. In Round 1 it had a grey zone between 0.10 and 0.15.
**Confidence:** high that no in-window test can certify a gain over SPMO. Medium that A is better than C, because the gate will most likely end in C anyway.

## 1. Vote and reason

1. **Only one test in this whole question has real power, and it is outside the window.**
   - In window (2015-2026, T ≈ 10.9 years) the paired standard error of the Sharpe difference is about 0.10 at ρ 0.95 (item 17, V54).
   - On the Ken French top-momentum decile, 1927-07 to 2015-09 (T ≈ 88 years), the same formula gives about 0.034. The smallest gain detectable at one-sided α = 0.01 with 80% power is then about 0.11, against about 0.31 in window (estimate, √(2(1−ρ)/T) at ρ 0.95).
   - This long history is free, survivorship-free, never looked at against #1's rule, and covers 1929-32, 1987, 2000-02 and 2008. That is where an honest "yes" or "no" on #1's mechanism can come from. No stock picker has an equivalent: all stock prices on disk start 2013-06-03 (item 5, V78), so #2 can only ever be judged on about 10 noisy years.
2. **Option A is "test the one claim that can be tested, then stop".** The gate (stage 0) costs about 2 hours and 1 trial. I expect it to fail more often than not (estimate; reasons below). It would then end the beat-SPMO line cleanly with a result that means something. That is better value per trial than C (no information) or B (a test that cannot see less than about 0.45 Sharpe).
   - **Reasons the prior for #1 is low:**
     - Cederburg et al. find the vol-managed market factor worse in real time (item 15).
     - My pre-2015 SPY terciles show nothing (V48).
     - #1 sat at about 30% invested through the 2020 rebound (operator §3; researcher §1.2).
3. **Why not B.** At ρ 0.85-0.90, B's smallest detectable gain is about 0.43-0.53 at the corrected α. The 100-name research form also carries a 0.10 rebuild penalty (F7). A market-only relative already lost inside the agent engine (item 14). The council cannot even agree on the residual model (01B disagreement 1), and that choice is a knob. A B "pass" under any bar I would sign is about as likely to be luck as skill.
4. **Why not D as composed.** D's "no ETFs" branch runs B. My red line is no test that cannot tell its target from noise unless it says so up front, and B is that test. If ETFs are ruled out, the statistically correct move is C.
5. **What this seat gains and loses.** I gain a decision based on a powerful test or on none. I lose nothing if #1 dies at the gate. The user should hear plainly that the honest finding is probably "no candidate is shown to beat SPMO; hold it or keep the agent".

### 1a. Q1: #1 or #2 first, after items 14-16, 19 and 22?

- **#1, gated.** My Round 1 reason (highest ρ, fewest knobs, an out-of-window test exists) still holds.
- **Item 14** removes the skeptic's "already lost" for #1: that test put the vol target on the agent's own equity curve, not on SPMO.
- **Item 16** (SPMO's own terciles 0.95 / 0.56 / 1.46) is in window and noisy. It is also a peek.
  - Each tercile has about 43 months, so each tercile Sharpe has an SE of about √(12/43) ≈ 0.53. The high-vs-low gap of 0.51 has an SE of about 0.75 (t ≈ 0.7).
  - The tercile pattern also changes with the cut-off choice (01B item 16).
  - So it neither supports nor refutes #1, and it should not decide the order.
- **Item 22** removes one of the researcher's arguments for #2 being different in risk (beta 1.03 vs 1.04).

### 1b. Q2: the bar I would sign

There are two bars. The general one answers "does X beat SPMO?". I state it so the council sees that it is practically unpassable in 11 years. The two-stage one is what A actually uses, and it carries a different label.

**General bar: a claim that a candidate beats SPMO**

| Element | Exact specification |
|---|---|
| Statistic | ΔSR = Sharpe(candidate) − Sharpe(SPMO), on **monthly** excess returns over ^IRX, annualized ×√12. Both series go through the same code. |
| Window | Common start = the later of the two warm-up dates. For #1 that is the first month after 2016-01-12; SPMO is re-measured on the same months. Ends 2026-09-29. A run from 2018-01 (clear of SPMO's stale prices, item 7) is reported but not graded. |
| Schedules | The test object is the **equal-weighted average of all schedules' return series** (a tranche-averaged portfolio), not the median of per-schedule Sharpes. The per-schedule spread is reported. |
| Test | One-sided H0: ΔSR ≤ 0. Studentized circular block bootstrap on the paired monthly series (Ledoit & Wolf 2008 style; block length 6 months; 10,000 resamples). |
| α and multiplicity | One-sided α = 0.05 / K, where K counts the designs graded against SPMO in this line. Rounds 5-6 graded 4 (#1, #2a and #2b in round 5; the round-6 rebuild); #2c was ungraded. Running only #1 now makes K = 5, so **α = 0.01**. Every further graded design adds 1 to K. |
| Margin | **No point-estimate +0.05 margin.** It is about 0.5 SE (item 17); the significance test replaces it. |
| Smallest detectable gain (80% power, α = 0.01, SE ≈ √(2(1−ρ)/T)) | ρ 0.97: 0.23; **ρ 0.95: 0.31**; ρ 0.90: 0.43; ρ 0.85: 0.53. Expected ρ (estimate, by analogy with F4 and F7; not measured): #1 about 0.95-0.97; #2, #3 and #5 about 0.85-0.90. Power against a true +0.10 at ρ 0.95 is about 10%. |
| Drawdown leg | Worst peak-to-trough on daily equity no deeper than **−30.0% on every schedule**, judged without the ladder (research engine). The with-ladder figure is reported too. A drawdown improvement counts only if it also beats SPMO statically de-levered to the candidate's average exposure (risk seat's control); otherwise it is just holding cash. |
| Sub-periods | July 2019 onward, and curves cut at 2025-12-31: **vetoes only**. A point ΔSR below −0.10 in either one fails the candidate. These samples are nested in the main test, so making them pass conditions destroys power (my Round 1 Monte Carlo, V57). |
| Trials | Every run, including the gate, is added to `journey.yaml`. The 292-trial deflated Sharpe is reported but has no role in grading (item 18). |

**Two-stage bar for option A: "#1 adopted on out-of-window evidence; in-window non-inferior"**

- **Stage 0, the gate (1 trial).**
  - Rule frozen now: exposure = min(1, 0.18 ÷ 63-day realized vol). Vol comes from the daily returns of the Ken French top prior-12-2 decile, set at month-end and applied to the next month's return of the monthly-formed value-weighted top decile. The remainder earns the French risk-free rate. No costs, no band.
  - Sample: 1927-07 to 2015-09, plus SPY 2002-07 to 2015-10-09 from `round5_funds.pkl`. The French file vintage is frozen to a dated pickle.
  - **Proceed only if all three hold:**
    1. full-sample one-sided bootstrap p < 0.01 (12-month blocks);
    2. point ΔSR ≥ +0.10 in **each** half (1927-1969 and 1970-2015-09);
    3. SPY point ΔSR ≥ −0.05 (a no-harm check; theory predicts no gain on the market).
  - Max drawdown and the crash-episode list for both series are reported. That is the drawdown evidence the risk seat needs, because the window holds only one fast crash.
  - **Refinement from Round 1 and why:** in Round 1 I asked for +0.15 in each half. At 44 years the per-half SE is about 0.048, so the smallest detectable gain per half at α = 0.01 is about 0.15. A +0.15 cut would therefore reject a true +0.15 effect about half the time in each half. The full-sample test carries the significance; the halves only check stability. Anything that fails these rules means stop, so no grey zone is left.
- **Stage 1, in window (1 trial), only if stage 0 passes and the user has not ruled out ETFs.**
  - The same frozen rule on SPMO under the general bar's window, frequency, schedules and drawdown leg.
  - Pass = **non-inferiority**: the one-sided 90% lower confidence bound of ΔSR is above −0.15. At SE 0.10 that is roughly a point estimate of at least −0.02.
  - Also required: drawdown ≥ −30% on every schedule, a better drawdown than SPMO statically de-levered to the same average exposure, and the vetoes above.
  - The result is labelled "adopted on out-of-window evidence; in-window consistent". It is never labelled "beats SPMO".

**On "win = Sharpe or drawdown":** both, in the roles above. Drawdown is a constraint in window (−30% on every schedule). It is evidence only on the long history, because in window it rests on one event (2020).

### 1c. Q3: mandate before research?

Ask now, in parallel: the question costs nothing and the gate does not need the answer. If the answer is **no ETFs**, skip both stages and go to C. A tradability "no" makes the gate pointless, not B worthwhile.

### 1d. Q4: if #2 is built anyway

- Use the published FF3 residual (Blitz, Huij & Martens 2011), not market plus sector. The paper's model is the one with out-of-sample evidence, and today's sector labels carry look-ahead (item 6, V79).
- Fix the data start by refetching prices to 2012-10, not by shortening the window after the fact.
- Grade it under the general bar with K = 6 (α ≈ 0.0083). State the smallest detectable gain (about 0.45 or more) **in the first line of the report**.

### 1e. Q5: trial budget and stop rule

- **Budget: 2 trials** (gate + stage 1). No third.
- **Stop rule:**
  - A gate failure ends the beat-SPMO line.
  - A stage 1 failure ends the line.
  - A stage 1 pass also ends the line: there is no tuning of the target, lookback or cap afterwards, and the deployment decision goes to the user.
- **Does the line end after this branch? Yes.** Any future idea opens a new line only with an out-of-window test plan written first. It also inherits K: the next design graded against SPMO is tested at α = 0.05 / (K + 1).

### 1f. Q6: if everything fails

Statistically, the live agent has not shown skill on the project's own test: its deflated-Sharpe probability is 86% (item 12) against a 95% bar, and it trails SPMO by about 0.34 Sharpe. Holding SPMO has a gap of zero by definition and costs no trials. The council should put hold-SPMO to the user as the default. The open question there is the mandate (−30.9% vs the 30% limit), not the statistics.

## 2. Response to other members

| Member | Point | Agree / disagree | Why |
|---|---|---|---|
| researcher | SPMO's own vol terciles (0.95 / 0.56 / 1.46) show #1 cutting the best months, so the "best odds" claim fails | Partly agree | Right that the prior for #1 is low, and the 2020 path (about 30% invested through the rebound) is a concrete mechanism cost. Wrong to treat the terciles as a test. The high-vs-low gap has an SE of about 0.75 (t ≈ 0.7). It is in window, so it is a peek, and its pattern moves with the cut-off choice (item 16). The long-history test decides this, not 43 months per bucket. |
| researcher | Build #2 first; about 10-15% chance of passing; judge against the replica at ≥ 0.90 | Disagree | The researcher's 0.90 / 2-of-3 schedules rule is again a point-estimate bar, with a false-pass rate of about 10% (V57). At ρ about 0.85-0.90, a significance test cannot see less than about 0.45. The beta argument did not reproduce (item 22). The annual-sampling SEs were too high (item 17), but the conclusion that a 0.05 margin is undetectable stands either way. |
| skeptic | Deflated Sharpe does not bind; the bar needs a paired test; count the tercile peek as a trial | Agree | Confirmed (V58, item 18). The peek point applies to the researcher's and the skeptic's own tercile checks: neither should move the decision. |
| skeptic | #1 and #2 "already tested and lost" | Disagree for #1, partly agree for #2 | Item 14: the vol target was on the agent's equity curve, not SPMO, so #1's mechanism is untested here. For #2 the market-only residual lost inside the agent engine. That lowers its prior, and a new residual model adds a knob. |
| skeptic | Later, only a #3 signal test with Newey-West t ≥ 2 in both periods | Agree on the form, disagree on readiness | The bar is the right kind: pre-registered, t-based, two periods. But the frames API has no filing dates (item 21), so a t ≥ 2 could be a look-ahead artifact. I would not sign it until the data seat's 20-firm positive control passes. |
| risk | Judge #1 on drawdown on every schedule, with a pre-2015 stress proxy and a de-levered SPMO control | Agree on the leg, disagree on the role | The −30% every-schedule leg and the de-levered control are in my bar. But a drawdown "win" in 2015-2026 is one event (n = 1). It can only be a constraint there. Drawdown evidence must come from the 1927-2015 gate. The risk seat's own replication (2012-26 Sharpe 0.18 → 0.24, item 23) shows the effect shrinking recently, which argues for a significance test, not against one. |
| data | Fix the frequency and start date first; use MTUM and SPY controls for #1 | Agree on frequency; partly on controls | Adopted: monthly, a common start, the same code (item 8). An in-window MTUM control is not independent confirmation (ρ with SPMO 0.95; same years). Only pre-2015 SPY and the French decile count as independent. |
| operator | #2 first because the account can trade it unchanged | Disagree | Being tradeable does not make a test powerful. A tradeable false winner is worse for this account than an untradeable null. Your point that nothing goes live before the migration ends (about 2026-10-22) is compatible with A and costs it nothing. |

## 3. Corrections accepted or disputed

- **Item 8 (frequency moves Sharpe by about 0.1): accepted.** It is the main reason my bar fixes monthly returns and one code path. Monthly also limits the effect of SPMO's stale 2015-17 daily closes (item 7).
- **Item 9 (drawdown leg looser than the mandate; July 2019 leg weaker than round 5's): accepted.** I go further: the July 2019 and 2025-cut legs become vetoes, not conditions, because they are nested samples.
- **Items 10 and 17 (paired SE): accepted as revised.** About 0.10 at ρ 0.95; the first-pass 0.13 was corrected (V54).
- **Item 15 (Cederburg et al.: momentum is the exception; market factor worse; all long-short and leveraged): accepted.** It is exactly why #1 needs a long-only, capped-at-1.0x out-of-window check rather than a literature argument.
- **Item 16 (SPMO terciles; cut-off sensitivity): accepted as numbers.** Disputed as evidence for the decision, for the SE reasons in §1a.
- **Item 18 (deflated Sharpe 98.5% for SPMO): accepted.** My "≈1.00" was rounded (V58).
- **Item 25 (38.2%, not 37%): accepted.**
- **V57 (my Monte Carlo is an estimate, with a noise model biased against de-risking designs): accepted.** That bias is why the bar above does not lean on the in-window drawdown leg as evidence.
- **V92 (12% target in Barroso & Santa-Clara unverified; the scaling uncapped): accepted.** It does not affect the argument: the published scaling allows leverage, and #1 does not.

## 4. What would reverse this vote

- **To C:** the user rules out ETFs, or the gate fails any of its three conditions. Either one ends the line.
- **To B (or an Other with #2):** the council supplies a pre-2015 point-in-time stock panel, so #2 can get its own out-of-window gate. Or someone shows that #2's expected ρ with SPMO is at least 0.97 and its published long-only large-cap gain is at least 0.3 Sharpe, so that the in-window test has at least 50% power. I searched abstracts for long-only S&P 500 residual-momentum results and found none; that is not proof that none exist.
- **Towards abandoning the significance requirement:** only if the user explicitly says the goal is a drawdown control for an SPMO holding, not beating SPMO. Even then, the drawdown evidence would have to come from the long history, not from 2020 alone.

## 5. Dissent to record

If the council chooses B, or D with its B branch, record this unweakened:

> Grading a stock picker against SPMO on 2015-2026 alone cannot separate skill from luck. At the expected ρ of 0.85-0.90 the smallest gain an honest test detects is about 0.45-0.53 Sharpe. Under the dossier's point-estimate bar, a candidate with no edge passes about 1 time in 10 (7-14%, Monte Carlo, V57). The market-only relative of #2 has already lost in this project (item 14). The residual model is still an open knob. There is no stock data before 2013-06 for an out-of-window check. A B "pass" would therefore be the quiet failure this seat exists to prevent: a lucky backtest promoted to live trading, where 1-2 years of paper results (Sharpe SE about 1.0 per year) can never expose it. If B runs anyway, its report must say in the first line that the test cannot detect gains below about 0.45 Sharpe, and it must count toward K.

If A or C wins: none.
