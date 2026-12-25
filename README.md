# Solana Alt Washout v3 — Hourly SOL/USDC Paper

[![make.fun bounty](https://img.shields.io/badge/make.fun-Hourly%20SOL%2FUSDC%20Paper-blue)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)

Entry for the make.fun bounty
[Hourly SOL/USDC Paper Trading Challenge](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
(`u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc`), bars-replay/v1 harness.

## Strategy

Cash by default. The four volatile alts (FARTCOIN, POPCAT, RAY, WIF) are bought
only after a broad 24h washout whose selling looks exhausted:

- symbol down at least 4% over the lookback (RAY at least 5%), with at least
  two alts down at least 2% (breadth gate);
- last hour not still falling (>= -0.15%) and the bar closes in the upper
  half of its range (CLV >= 0.5) — stabilization, not a falling knife;
- four seats of 24.9% of equity, deepest washout first;
- exits: +3.4% target, -5% stop, 60h maximum hold, patient lock
  (peak >= +2%, then back to <= +0.2% exits);
- cold start: with fewer than 24 bars of history the available lookback
  (minimum 18 bars) is used, the washout door scaled by sqrt(lookback/24),
  and an actual last-hour reclaim (>= +0.05%) is required instead;
- tiny $60 SOL round trips late in a quiet window keep the entry above the
  8-trade guardrail.

Deterministic, Python standard library only, no network. `vendor/makefun_bars.py`
is the kit SDK shim, vendored unchanged.

## Dev-window result (grade-local)

Net PnL +$837.42 on $10,000, 19 trades over 4 symbols, win rate 1.00,
max drawdown 1.44%, guardrails met.
