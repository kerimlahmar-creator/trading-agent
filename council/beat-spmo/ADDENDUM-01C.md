# ADDENDUM 01C: corrections to DOSSIER 01

**Wins over DOSSIER-01-beat-spmo.md and earlier addenda where they conflict.** Corrections and
measurements only. No member's position, vote or reasoning appears here.

Items are numbered on from ADDENDUM-01B (items 14-25). This addendum covers the verifier's third pass on new facts in the Round 2 reports (VERIFICATION.md §1c, V98-V110; 13 of 13 checked), and one error in ADDENDUM-01B that the facilitator withdraws. It was published after Round 2 voting and before the recommendation.

## 26. ADDENDUM-01B item 23's v1.6 drawdown range is withdrawn

- **01B item 23 said:** v1.6 per-schedule worst drawdowns are −28.1% to −29.1%, and "the dossier's −29.6% upper figure is from a different run".
- **Correct:** −29.12, −28.75, −29.57, −28.31 and −28.06%, a range of **−28.1% to −29.6%**. The −29.6% figure is from the same run. The facilitator transcribed item 23 incorrectly, and its own source (V86) says otherwise. The headroom to −30% is 0.4 points on the worst schedule.
- **Source:** V86; `backtest_results/round4.json` `variants/r4_inv_vol/runs`.
- **Found by:** risk seat (ROUND2-risk §3).

## 27. SPMO held at a fixed fraction plus T-bills (in-sample, 2015-10-12 to 2026-09-29)

- **Measured:** exposure → CAGR / worst drawdown:
  - 100% → 19.1% / −30.9%
  - 95% → 18.3% / −29.5%
  - 90% → 17.5% / −28.1%
  - 85% → 16.7% / −26.7%
  - 80% → 15.9% / −25.2%

  Excess Sharpe is 0.85 at every level. SPMO's Calmar ratio is 0.62.
- **Caveats:**
  - The equal Sharpe is true by construction (a fixed share of one asset plus T-bills), so it is not evidence of anything.
  - It assumes free daily rebalancing and T-bill interest on the cash.
  - A 90% SPMO holding still breaks the ETF exclusion, the position count and the max-weight rules (items 4, 19).
  - v1.6's drawdown figures start 2015-01, SPMO's 2015-10.
- **Source:** V98-V100; recomputed from `research/data/etfs.pkl`.
- **Found by:** risk seat; verifier.

## 28. What `research/results/factor_tests.md` covers

- **Measured:**
  - The file was run on **today's** S&P 500+400 members (survivorship-biased, per its header), not the point-in-time universe.
  - 2014-21 top-quintile-minus-equal-weight spreads: residual 12-1 −0.01%/mo (t −0.03), risk-adjusted 12-1 −0.02% (t −0.12), plain 12-1 +0.14% (t 0.80), MOM 6-1 +0.28% (t 1.72).
  - 2022-26: residual +0.40% (t 1.51). No momentum spread reaches |t| 2. The only |t| > 2 is low-vol Q5-Q1 at t −2.24.
  - The same file's conditional tests over 2014-26 are significant: more-extended names t 2.19, names more than 50% above their 200-day average t 2.58, winners' overnight return t 6.04.
  - "No momentum spread is detectable in 2014-21" is accurate for the 12-1 spreads. It is not accurate for every momentum-related test in the file.
- **Source:** V101-V103.
- **Found by:** researcher seat (citation); verifier (universe and omitted rows).

## 29. Data seat's Round 2 measurements

- Share of priced PIT S&P 500 members with fewer than 36 monthly returns on disk, at quarter-ends 2016-06 to 2026-06: **0.6-2.4%** (2018-06: 1.4%, not 0.9%). Before 2016-06 every member falls short, because disk data starts 2013-06.
- The French momentum factor file ends at 2026-08.
- Remapping the 23 S&P 500 names that GICS moved in 2018 and 2023 back to their pre-change sectors changes the sector-residual top 20 by at most 2 names. Top-20 overlap: median 0.95 (not 1.00), minimum 0.90. Top-100: 0.985. Overlap with the SPMO-style top 20 stays at 0.30 under both labelings.
- **Source:** V104-V106.
- **Found by:** data seat; verifier.

## 30. Live fills and caches

- The first 15 fills came at the **2026-09-30 open**, from orders placed off the 2026-09-29 close. So the +1.08% vs close and +0.34% vs open (item 20) do not measure the scheduled 12:04 PT run's cost. The live-vs-backtest cost gap is unmeasured.
- `data/prices_recent.pkl` starts 2025-03-31.
- **Source:** V107-V108.
- **Found by:** operator seat; verifier.

## 31. Designs graded against SPMO so far

- **Correct:** 4 (round 5 #1, #2a and #2b; round 6's rebuild). #2c was ungraded. The statistician's Round 1 "5 so far" is superseded. Running one new design makes K = 5.
- **Source:** V109; `backtest_results/round5.md`, `round6.md`.
- **Found by:** verifier.

## 32. Minimum detectable gain arithmetic

- **Confirmed:** at one-sided α = 0.01 with 80% power, SE ≈ √(2(1−ρ)/T), T ≈ 10.9 years, the minimum detectable gain is 0.23 at ρ 0.97, 0.31 at 0.95, 0.43 at 0.90 and 0.53 at 0.85. Power against a true +0.10 at ρ 0.95 is about 10%.
- **Source:** V110.

## Disagreements recorded, not adjudicated

None new. The two disagreements in ADDENDUM-01B remain open.

## Standing instruction

Check this record too. Report anything further, and prefer checking a source or running the
analysis over arguing about it.
