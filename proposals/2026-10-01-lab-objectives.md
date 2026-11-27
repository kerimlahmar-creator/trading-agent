# New goals for the research lab (applied 2026-10-01)

**Status:** applied 2026-10-01 at your request (journey entry "Mandate goals reset for the research lab").
**Why now:** on 2026-10-01 you decided the agent is a research lab: v1.6 runs as an honest experiment graded against SPMO. The mandate's goals still describe a strategy that beats the market by a wide margin, which no honest test here has supported. Every report grades the agent against goals it was never built to meet.

## What the goals say today

```yaml
objectives:
  target_annual_return: 0.30   # aspiration, not a constraint
  benchmark: SPY
  secondary_benchmark: QQQ
  factor_benchmarks: [SPMO, MTUM]
  success_criteria:            # rolling 12 months
    beat_benchmark_by: 0.05    # at least 5 pts over SPY after costs
    min_sharpe: 0.8
  grading:
    min_years: 3
    benchmarks: [SPY, SPMO, MTUM]
  review_cadence: quarterly
```

These goals don't fit the lab:

| Goal | Evidence after 302 trials |
|---|---|
| 30% a year | v1.6 backtests at 10.0%/yr (walk-forward 15.5%); the best design tested made 17.8%. A +30% year happens about 1 year in 5 by chance. |
| Beat SPY by 5 points over 12 months | A 12-month window can't separate skill from luck. v1.6 trailed SPY's 13.7%/yr in the backtest. |
| Sharpe at least 0.8 | v1.6 is at 0.51; only SPMO itself (0.85) cleared 0.8. |
| SPY as the main yardstick | The real alternative is SPMO, the fund running the same idea. |

## Proposed goals

```yaml
objectives:
  purpose: research_lab        # decided 2026-10-01: learn how a systematic strategy behaves, honestly graded
  benchmark: SPMO              # the yardstick: the investable fund running the same idea
  secondary_benchmarks: [SPY, MTUM]
  # Planning numbers from the point-in-time backtest of v1.6 (2015-2026). Expectations, not targets.
  expectation:
    annual_return: 0.10
    sharpe: 0.5
    worst_drawdown: -0.30
  # The lab is graded on process every quarter, and on performance only over min_years.
  success_criteria:
    process:
      - every trade follows the written rules (the report, ledger and broker agree)
      - the worst drawdown stays inside risk.max_drawdown_hard
      - fills average no worse than the backtest's 0.15% cost budget
      - every change and every backtest is logged, with its bar written before the run
    performance:               # reported every quarter; judged only after min_years
      vs: SPMO
      measures: [information_ratio, sharpe_difference, worst_drawdown]
  grading:
    min_years: 3
    benchmarks: [SPMO, SPY, MTUM]
  review_cadence: quarterly
```

## What would change if applied

No trading rule changes: the goals don't feed into any buy or sell decision. Four places in the code and reports would be updated in the same change:

| Where | Today | After |
|---|---|---|
| `mandate.yaml` `objectives` | the goals above | the proposed goals |
| `journey.py` and the dashboard caption | "Mandate targets: 30% a year, beat SPY by 5% over 12 months, Sharpe at least 0.8" | "Lab expectations: about 10% a year, Sharpe about 0.5, drawdown inside 30%; graded against SPMO over 3+ years" |
| `mandate.py` rules check | warns that a 30% target with a 30% drawdown cap is hard | checks that `benchmark` is one of the grading benchmarks; drops the return-target warning |
| `backtest.py` report, "Mandate checks" | years at or above 30%; 12-month windows beating SPY by 5+ points | years beating SPMO; 12-month windows beating SPMO; worst drawdown vs the 30% limit |

The quarterly lab scorecard (backlog item LAB) would use the `success_criteria` above as its checklist.

## What stays the same

- `risk.max_drawdown_hard: 0.30` and the drawdown ladder. v1.6 was chosen because it stays inside them.
- The deflated Sharpe, the information ratios and the 3-year minimum before judging skill.
- The live mode (v1.6) and everything it trades.

## To apply

Tell me to apply it. I'll make the four changes above, check that the rules check and tests still pass, log a journey entry, and republish the dashboard.
