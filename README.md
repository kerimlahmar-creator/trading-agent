# trading-agent

A research and **paper-trading** agent for US stocks, built with Claude Code. It runs two strategies on
Alpaca paper accounts, and has backtesting, walk-forward tests and a research log that checks its own
backtests for bias.

> This is a personal research project on simulated money. It is not investment advice, and nothing here is a
> recommendation to buy or sell any security. Past backtest results do not predict future returns.

## What's here

| Part | Files |
|---|---|
| Strategy A: trend-filtered momentum with a quality screen | `strategy.py`, `strategy.yaml`, `mandate.yaml`, `risk_modes.yaml` |
| Strategy B: insider buying + innovation + founder-led (forward test, no backtest) | `insider_founder/` |
| Backtest and walk-forward | `backtest.py`, `walkforward.py`, `evaluation.py`, `compare_variants.py` |
| Paper trading on Alpaca | `broker.py`, `trade_alpaca.py`, `trade_alpaca_b.py`, `paper.py`, `tranche_ledger.py` |
| Dashboard (Streamlit) | `app.py`, `journey.py` |
| Research rounds and the main report | `research/` (start with `research/REPORT.md`) |
| Decision councils on strategy changes | `council/` |
| Tests | `tests/` |

The main research finding: the first backtest was inflated by look-ahead bias (it traded only stocks in the
index *today*). Rerun on a point-in-time universe, the edge mostly disappears. See `research/REPORT.md`.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**Alpaca paper keys** are read from environment variables, or from the macOS Keychain. They are never stored
in this repo.

```bash
export ALPACA_PAPER_KEY=...
export ALPACA_PAPER_SECRET=...
```

**SEC EDGAR** (strategy B) requires a contact address in the User-Agent. Set `SEC_USER_AGENT`, or copy
`insider_founder/config.example.yaml` to `insider_founder/config.yaml` (git-ignored) and fill it in.

Market data caches, account state, fills and reports are git-ignored. They are rebuilt when you run the code.

## Licence

MIT. See [LICENSE](LICENSE).
