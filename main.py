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
    impact near zero. max_slippage_bps 100 (1%) is above any
    1-minute move seen in the dev window (max 78 bps), so fills are
    effectively never refused for slippage, while a wild race-day bar
    cannot fill far away from the last close.
  * Downside protection (audit fix, 2 Dec 2026): the bot tracks peak
    equity. A drawdown over 5% from the peak halts new buys until the
    portfolio recovers to within 3% of the peak; a drawdown over 12%
    flattens every position to cash and stops trading for the rest of
    the window, well below the 25% max-drawdown guardrail. On the dev
    window the deepest drawdown is 1.44%, so this never triggers there.
  * The buy window runs to near the end of the race (audit fix):
    LAST_BUY_SEQ 1430 of 1,440 bars, so cash stranded by a rejected
    fill can still be swept in late instead of sitting idle.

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
# Stop accumulating after this batch. The window is 1,440 bars (seq
# 0..1439); orders decided on the last batch are rejected after_end, so
# 1430 leaves a 9-bar margin while letting a late remainder sweep still
# invest stranded cash instead of leaving it idle for hours.
LAST_BUY_SEQ = 1430
# A buy may fill up to 100 bps away from the latest close (audit fix:
# was 200 bps; the largest 1-minute move on the dev window is 78 bps).
MAX_SLIPPAGE_BPS = 100
# Downside protection (audit fix): halt buys past a 5% drawdown from
# peak equity, resume under 3%; flatten everything past a 12% drawdown.
HALT_DD_BPS = 500
RESUME_DD_BPS = 300
FLATTEN_DD_BPS = 1200

# Peak equity seen so far, and the downside-protection latches. All of
# this is derived from the bars alone, so two runs stay byte-identical.
_peak_equity = 0
_halted = False
_flattened = False


def on_batch(state, batch):
    """Decide the orders for this batch; [] for none."""
    global _peak_equity, _halted, _flattened
    if state.warming_up:
        return []
    # Downside protection: track the equity peak, halt buys on a deep
    # drawdown, flatten everything on a severe one.
    if state.equity > _peak_equity:
        _peak_equity = state.equity
    dd_bps = ((_peak_equity - state.equity) * 10_000 // _peak_equity
              if _peak_equity else 0)
    if dd_bps >= FLATTEN_DD_BPS or _flattened:
        held = [(s, h) for s, h in state.positions.items() if h.qty > 0]
        if not held:
            _flattened = True
            return []
        _flattened = True
        return [{"side": "sell", "symbol": s, "qty": h.qty,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS} for s, h in held]
    if dd_bps >= HALT_DD_BPS:
        _halted = True
    elif dd_bps <= RESUME_DD_BPS:
        _halted = False
    if _halted:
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
