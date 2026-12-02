# makefun-stocks-race-24h

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/Muspinku/makefun-stocks-race-24h/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/Muspinku/makefun-stocks-race-24h/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

A long-only tokenized-stocks trading bot for the [make.fun 24-hour stocks race](https://make.fun/bounty/stocks-race-24h-20261202-0400): it trades NVDAX, QQQX, SPYX and TSLAX against USDC on 1-minute on-chain bars (`agent-fun/bars-replay/v1`), starting from $1,000 of paper USDC, and races live for 24 hours. Pure Python 3.13 standard library plus a vendored protocol shim — no network, no wall clock, all integer arithmetic, fully deterministic (two executions produce byte-identical action logs).

## Strategy

**Equal-weight accumulator — be invested, don't time.** On the frozen dev window the market is a slow overnight drift (whole-day returns only +21 to +133 bps per asset) punctuated by bursts in US hours, and every timing family tested lost money after the ~42 bps round-trip cost:

- Donchian breakout (K 30–120, exits 30–240, TP/SL/trailing variants): best +$1.21 with 18 trades, most configs negative; the kit's momentum baseline scores −$36.40 with 75 trades.
- Dip-buy mean reversion: best −$0.44.
- Slow momentum rotation: −$15 to +$17, unstable, and the +$16.94 outlier used only 3 trades (fails the 20-trade guardrail).
- Buy-and-hold nets +$1.96 with 4 trades.

So the bot takes the exposure and spends its trading budget on getting invested well instead of on timing:

- **25 paced buys of $40, one every 10 bars**, each into the currently lowest-weight symbol (ties go to universe order), until the $1,000 is fully invested by ~bar 250. Spreading entries over the first ~4 hours means no single open can dominate the result, and the lowest-weight rule keeps the four positions near equal weight as prices move.
- **Small slices keep impact near zero**: a $40 fill moves its own price ~0.5 bps at the dev window's depth, versus ~6 bps for a $500 fill.
- **Downside protection**: the bot tracks peak equity. A drawdown over 5% from the peak halts new buys until the portfolio recovers to within 3% of the peak; a drawdown over 12% flattens every position to cash and stops trading for the rest of the window, well below the 25% max-drawdown guardrail. On the dev window the deepest drawdown is 1.44%, so this never triggers there — it is insurance for a falling race day, not a timing bet.
- **Guardrails**: every order caps slippage at 100 bps from the latest close (max 1-minute move seen in the dev window: 78 bps); a buy is never larger than $40, far under the 50%-of-equity cap; if a fill is ever rejected, the leftover cash is swept in on later pace bars (even below $40, down to the $1 minimum notional) — and the buy window now runs to bar 1430 of 1,440, so a late rejected fill can still be swept in instead of sitting idle for hours.

## Backtest (frozen 24-hour dev window, 1,440 bars)

Official local grade with the kit's replay harness (fees + slippage + price impact included):

| | |
|---|---|
| **Net P&L** | **+$4.66 USDC** (+0.47% on $1,000) |
| **Trades** | 25 filled orders, 0 rejected |
| **Max drawdown** | 1.44% (limit 25%) |
| **Fees paid** | $2.01 (net P&L at 2x fees: +$2.65) |
| **Sharpe (per bar)** | 0.01 |
| **Determinism** | 2 runs, 1,440 replies each, byte-identical action logs (`action_log_sha256 986da53f…`, L1 regrade reproduced byte for byte) |

Robustness: pace 8–15 bars and slice $33–$50 all score +$4.2 to +$4.7 with 20–30 trades; round-robin and lowest-weight selection agree within $0.1 — a plateau, not a knife edge. The dev gate (+$4.66 > $0) passes with margin, and the 25 trades clear the 20-trade guardrail with 5 trades to spare. The edge is small and the race window is a different day — this is a disciplined accumulator, not a guarantee.
