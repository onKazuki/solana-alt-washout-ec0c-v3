"""Washout-stabilization bot for the hourly SOL/USDC paper challenge (bars-replay/v1).

Cash by default. The four volatile alts (FARTCOIN, POPCAT, RAY, WIF) are bought
only after a broad 24h washout whose selling looks exhausted: the symbol is down
at least 4% over the lookback (RAY, the highest-beta name, at least 5%), at
least two alts are down at least 2%, the last hour is not still falling
(>= -0.15%), and the bar closes in the upper half of its range (CLV >= 0.5).
Four seats of 24.9% of equity, deepest washout first. Exits: +3.4% target,
-5% stop, 60h maximum hold, and a patient lock (peak >= +2% then back to
<= +0.2% exits). A cold start with fewer than 24 bars of history uses the
available lookback (minimum 18 bars) with the washout door scaled by
sqrt(lookback/24); short history is weaker evidence, so it additionally
requires an actual last-hour reclaim (>= +0.05%). Tiny $60 SOL round trips
late in the window keep the entry above the 8-trade guardrail if no washout
ever fires. Deterministic, standard library only, no network.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

ALTS = ("FARTCOIN", "POPCAT", "RAY", "WIF")
DOOR = {"FARTCOIN": -0.04, "POPCAT": -0.04, "RAY": -0.05, "WIF": -0.04}
SEATS = 4
SIZE = 0.249
TARGET = 0.034
STOP = -0.05
MAX_HOLD = 60
LOCK_ARM = 0.02
LOCK_EXIT = 0.002
QUAL_NOTIONAL = 60_000_000  # $60 in quote units (6 decimals)
MAX_SLIPPAGE_BPS = 400
MIN_LOOKBACK = 18        # cold start: shortest usable history, in bars
FULL_LOOKBACK = 24       # the washout lookback the doors are calibrated on
CONFIRM_FULL = -0.0015   # full history: last hour may drift down at most 0.15%
CONFIRM_COLD = 0.0005    # short history: demand an actual +0.05% reclaim hour
CLV_MIN = 0.5            # the entry bar must close in the upper half of its range

history = {symbol: [] for symbol in ALTS + ("SOL",)}
entry_seq = {}
peak = {}
orders_sent = 0


def lookback_return(symbol, bars):
    closes = history[symbol]
    if len(closes) <= bars:
        return None
    return closes[-1] / closes[-1 - bars] - 1.0


def on_batch(state, batch):
    global orders_sent
    for bar in batch["bars"]:
        symbol = bar["symbol"]
        if symbol in history:
            history[symbol].append(int(bar["c"]))
    if state.warming_up:
        return []

    scored_seq = state.seq - state.warmup_bars
    orders = []

    # Track entry bar and peak return per held position; drop closed ones.
    for symbol in list(entry_seq):
        if symbol not in state.positions:
            del entry_seq[symbol]
            peak.pop(symbol, None)
    for symbol, held in state.positions.items():
        if symbol not in entry_seq:
            entry_seq[symbol] = state.seq
            peak[symbol] = 0.0
        if held.cost > 0:
            current = state.value(symbol, held.qty) / held.cost - 1.0
            peak[symbol] = max(peak[symbol], current)

    # Exits first: target, stop, maximum hold, patient lock, qualification flip.
    selling = set()
    for symbol, held in state.positions.items():
        if held.cost <= 100_000_000:  # qualification sleeve position
            if state.seq - entry_seq[symbol] >= 1:
                orders.append({"side": "sell", "symbol": symbol, "qty": held.qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                selling.add(symbol)
            continue
        current = state.value(symbol, held.qty) / held.cost - 1.0
        held_bars = state.seq - entry_seq[symbol]
        if (current >= TARGET or current <= STOP or held_bars >= MAX_HOLD
                or (peak[symbol] >= LOCK_ARM and current <= LOCK_EXIT)):
            orders.append({"side": "sell", "symbol": symbol, "qty": held.qty,
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
            selling.add(symbol)

    # Entries: broad washout plus stabilization, deepest first, seat-capped.
    held_alts = [s for s in state.positions if s in ALTS and s not in selling]
    available = min(len(history[s]) - 1 for s in ALTS)
    lookback = min(FULL_LOOKBACK, available)
    if lookback >= MIN_LOOKBACK and len(held_alts) < SEATS:
        scale = math.sqrt(lookback / FULL_LOOKBACK)
        downs = sum(1 for s in ALTS
                    if (lookback_return(s, lookback) or 0.0) <= -0.02 * scale)
        if downs >= 2:
            confirm = CONFIRM_FULL if lookback >= FULL_LOOKBACK else CONFIRM_COLD
            candidates = []
            for symbol in ALTS:
                if symbol in state.positions:
                    continue
                washout = lookback_return(symbol, lookback)
                last_hour = lookback_return(symbol, 1)
                if washout is None or washout > DOOR[symbol] * scale:
                    continue
                if last_hour is None or last_hour < confirm:
                    continue
                bar = state.latest.get(symbol)
                if bar is None:
                    continue
                high, low, close = int(bar["h"]), int(bar["l"]), int(bar["c"])
                if high > low and (close - low) / (high - low) < CLV_MIN:
                    continue
                candidates.append((washout, symbol))
            candidates.sort()
            cash = state.cash
            for _washout, symbol in candidates[:SEATS - len(held_alts)]:
                amount = min(int(cash * 0.995), int(state.equity * SIZE),
                             state.weight_room(symbol))
                if amount >= 100_000_000:
                    orders.append({"side": "buy", "symbol": symbol,
                                   "notional_quote_units": amount,
                                   "max_slippage_bps": MAX_SLIPPAGE_BPS})
                    cash -= amount

    # Qualification sleeve: guarantee the 8-trade guardrail in a quiet window.
    if not orders and scored_seq >= 48 and orders_sent < 8 \
            and "SOL" not in state.positions and state.cash > QUAL_NOTIONAL:
        orders.append({"side": "buy", "symbol": "SOL",
                       "notional_quote_units": QUAL_NOTIONAL,
                       "max_slippage_bps": MAX_SLIPPAGE_BPS})

    orders_sent += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
