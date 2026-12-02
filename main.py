"""Stocks race bot for make.fun bounty stocks-race-24h-20261202-0400.

Races a long-only bot on 1-minute xStocks bars (NVDAX, QQQX, SPYX, TSLAX)
against USDC, agent-fun/bars-replay/v1, Python 3.13 stdlib only.

Strategy: equal-weight accumulator.
  * Every 10 bars, buy $40 of the currently lowest-weight symbol (ties go
    to universe order), until the $1,000 is fully invested: 25 buys.
  * No timing bets, no exits, no stops: on the frozen dev window every
    timing family tested (Donchian breakout, dip-buy mean reversion,
    EMA cross, slow momentum rotation) lost money after the ~42 bps
    round-trip cost, while simply being invested earned money
    (buy-and-hold nets +$1.96). The accumulator keeps that exposure,
    spreads entries over the first ~250 bars so a single bad open cannot
    dominate, and clears the 20-trade guardrail with margin.
  * Orders fill at the next bar's open; each $40 slice pays only ~15 bps
    of fee + slippage plus a few bps of impact, and small slices keep
    impact near zero. max_slippage_bps 200 (2%) is far above any
    1-minute move seen in the dev window (max 78 bps), so fills are
    effectively never refused for slippage.

All arithmetic is integer, all decisions come from the bars themselves:
no wall clock, no environment, no randomness, so two runs produce
byte-identical action logs.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars  # noqa: E402

# $40 per buy, in micro-USDC (quote units).
SLICE_QUOTE_UNITS = 40_000_000
# Buy on batches whose seq is a multiple of this.
PACE_BARS = 10
# Stop accumulating after this batch (well before the last batch, whose
# orders would be rejected after_end anyway).
LAST_BUY_SEQ = 1300
# A buy may fill up to 200 bps away from the latest close.
MAX_SLIPPAGE_BPS = 200


def on_batch(state, batch):
    """Decide the orders for this batch; [] for none."""
    if state.warming_up:
        return []
    if state.seq > LAST_BUY_SEQ:
        return []
    if state.seq % PACE_BARS != 0:
        return []
    # Normally a full $40 slice. If a fill was ever rejected the cash left
    # behind can strand below one slice: sweep that remainder in as well
    # (still at least the $1 minimum notional), so the bot ends the window
    # fully invested instead of sitting on idle cash.
    if state.cash < SLICE_QUOTE_UNITS:
        size = state.cash
        if size < int(state.hello["fees"]["min_notional_quote_units"]):
            return []
    else:
        size = SLICE_QUOTE_UNITS
    # Lowest-weight symbol by value at its latest close; ties keep
    # universe order (strict <, first symbol wins).
    best = None
    best_value = None
    for info in state.hello["symbols"]:
        symbol = info["symbol"]
        if state.close(symbol) is None:
            continue
        held = state.positions.get(symbol)
        value = state.value(symbol, held.qty) if held is not None else 0
        if best_value is None or value < best_value:
            best = symbol
            best_value = value
    if best is None:
        return []
    return [{"side": "buy", "symbol": best, "notional_quote_units": size,
             "max_slippage_bps": MAX_SLIPPAGE_BPS}]


makefun_bars.run(on_batch)
