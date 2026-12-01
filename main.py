"""Long-only trend bot for agent-fun/bars-replay/v1 (single asset: CBBTC vs USDC).

Idea: 1-minute bars are noisy and every round trip pays roughly 25-35 bps in
fees, modelled slippage and price impact, so the bot trades rarely and only
when several slow signals agree that an uptrend is actually in force:

- regime: a fast EMA above a slow EMA and the close above the slow EMA;
- trend strength: the slow EMA's own slope over the last half hour clears a
  minimum in bps, so flat directionless regimes do not trigger entries;
- momentum: the trailing one-hour return is clearly positive;
- calm tape: recent one-minute volatility sits in a middle band (neither a
  dead flat pool nor a disorderly spike).

While holding, it leaves on the first of: regime break (fast EMA back under
the slow one), a trailing stop from the best close seen since entry (which
tightens once the position is meaningfully in profit, locking in winners
without choking early noise), a hard stop under cost, or a time stop on a
position that has gone nowhere for eight hours. After any exit it sits out a cooldown so a single choppy patch
cannot churn the account through repeated fee-paying round trips.

Sizing is impact-aware: the spend is capped so the estimated price impact
against the latest close depth stays near a dozen bps, which keeps small
pools from taxing the entry. Everything is plain float arithmetic on the bar
closes in arrival order: no clock, no randomness, no files, no network, so
two runs over the same hello/batch stream produce the same orders.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

FAST_SPAN = 60
SLOW_SPAN = 240
MOMENTUM_BARS = 60
VOL_BARS = 60
MIN_MOMENTUM_BPS = 30.0
VOL_MIN_BPS = 2.0
VOL_MAX_BPS = 20.0
TRAIL_STOP_BPS = 150.0
HARD_STOP_BPS = 150.0
PROFIT_LOCK_TRIGGER_BPS = 150.0
PROFIT_LOCK_TRAIL_BPS = 90.0
TIME_STOP_BARS = 480
COOLDOWN_BARS = 90
SLOPE_BARS = 30
MIN_SLOPE_BPS = 5.0
IMPACT_CAP_BPS = 12
MAX_SLIPPAGE_BPS = 150
BPS = 10000.0


class Ema:
    """Exponential moving average seeded with the mean of its first span."""

    def __init__(self, span):
        self.span = span
        self.alpha = 2.0 / (span + 1)
        self.seed_sum = 0.0
        self.seed_n = 0
        self.value = None

    def step(self, x):
        if self.value is None:
            self.seed_sum += x
            self.seed_n += 1
            if self.seed_n == self.span:
                self.value = self.seed_sum / self.span
            return
        self.value += self.alpha * (x - self.value)


class Bot:
    def __init__(self):
        self.symbol = None
        self.fast = Ema(FAST_SPAN)
        self.slow = Ema(SLOW_SPAN)
        self.closes = []
        self.slow_hist = []
        self.bars_seen = 0
        self.cooldown_until = -1
        self.entry_seq = None
        self.peak_close = None
        self.was_holding = False

    def on_hello(self, state):
        symbols = state.hello.get("symbols") or []
        self.symbol = symbols[0]["symbol"] if symbols else "CBBTC"

    def _volatility_bps(self):
        """Population stdev of the last VOL_BARS one-minute returns, in bps."""
        if len(self.closes) < VOL_BARS + 1:
            return None
        window = self.closes[-(VOL_BARS + 1):]
        rets = []
        for i in range(1, len(window)):
            prev = window[i - 1]
            if prev > 0:
                rets.append((window[i] / prev - 1.0) * BPS)
        if len(rets) < VOL_BARS // 2:
            return None
        mean = sum(rets) / len(rets)
        var = sum((r - mean) * (r - mean) for r in rets) / len(rets)
        return var ** 0.5

    def _momentum_bps(self):
        if len(self.closes) < MOMENTUM_BARS + 1:
            return None
        base = self.closes[-(MOMENTUM_BARS + 1)]
        if base <= 0:
            return None
        return (self.closes[-1] / base - 1.0) * BPS

    def _entry_ok(self, state, close):
        if self.fast.value is None or self.slow.value is None:
            return False
        if self.bars_seen < SLOW_SPAN + 5:
            return False
        if state.seq <= self.cooldown_until:
            return False
        if not (self.fast.value > self.slow.value):
            return False
        if not (close > self.slow.value):
            return False
        if len(self.slow_hist) < SLOPE_BARS + 1:
            return False
        # Entry refinement: require a minimum slow-EMA slope (not just any
        # rise) so flat, directionless regimes do not trigger entries that
        # only pay fees. Slope is measured over SLOPE_BARS in bps.
        slope_base = self.slow_hist[-(SLOPE_BARS + 1)]
        if slope_base <= 0:
            return False
        if (self.slow.value / slope_base - 1.0) * BPS < MIN_SLOPE_BPS:
            return False
        mom = self._momentum_bps()
        if mom is None or mom <= MIN_MOMENTUM_BPS:
            return False
        vol = self._volatility_bps()
        if vol is None or vol < VOL_MIN_BPS or vol > VOL_MAX_BPS:
            return False
        return True

    def _exit_reason(self, state, held, close):
        if self.fast.value is not None and self.slow.value is not None:
            if self.fast.value < self.slow.value:
                return True
        value = state.value(self.symbol, held.qty)
        # Profit-lock: once the position is meaningfully in profit, tighten
        # the trailing stop so a winner gives back at most ~60 bps from its
        # peak instead of the full 150 bps. Early noise keeps the wide stop.
        trail_bps = TRAIL_STOP_BPS
        if held.cost > 0:
            gain_bps = (value / held.cost - 1.0) * BPS
            if gain_bps >= PROFIT_LOCK_TRIGGER_BPS:
                trail_bps = PROFIT_LOCK_TRAIL_BPS
        if self.peak_close is not None and self.peak_close > 0:
            if (close / self.peak_close - 1.0) * BPS <= -trail_bps:
                return True
        if held.cost > 0 and value * 10000 <= held.cost * (10000 - int(HARD_STOP_BPS)):
            return True
        if self.entry_seq is not None and state.seq - self.entry_seq >= TIME_STOP_BARS:
            if value <= held.cost:
                return True
        return False

    def _buy_amount(self, state):
        spend = state.cash
        room = state.weight_room(self.symbol)
        if room < spend:
            spend = room
        if spend <= 0:
            return 0
        impact = state.impact_bps(self.symbol, spend)
        if impact is not None and impact > IMPACT_CAP_BPS and impact > 0:
            # Impact grows linearly in size for a single hop; scale to the cap.
            spend = spend * IMPACT_CAP_BPS // impact
        fees = state.hello.get("fees") or {}
        minimum = int(fees.get("min_notional_quote_units", 1000000))
        if spend < minimum:
            return 0
        return spend

    def on_batch(self, state, batch):
        fresh = False
        close = None
        for bar in batch["bars"]:
            if bar["symbol"] != self.symbol:
                continue
            fresh = True
            close = float(int(bar["c"]))
            self.closes.append(close)
            if len(self.closes) > 600:
                del self.closes[: len(self.closes) - 600]
            self.fast.step(close)
            self.slow.step(close)
            if self.slow.value is not None:
                self.slow_hist.append(self.slow.value)
                if len(self.slow_hist) > 600:
                    del self.slow_hist[: len(self.slow_hist) - 600]
            self.bars_seen += 1
        if not fresh or close is None:
            return []
        if state.warming_up:
            return []

        held = state.positions.get(self.symbol)
        holding = held is not None and held.qty > 0
        if holding and not self.was_holding:
            self.entry_seq = state.seq
            self.peak_close = close
        if holding:
            if self.peak_close is None or close > self.peak_close:
                self.peak_close = close
        self.was_holding = holding

        if holding:
            if self._exit_reason(state, held, close):
                self.cooldown_until = state.seq + COOLDOWN_BARS
                self.entry_seq = None
                self.peak_close = None
                return [{
                    "side": "sell",
                    "symbol": self.symbol,
                    "qty": held.qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }]
            return []

        if self._entry_ok(state, close):
            amount = self._buy_amount(state)
            if amount > 0:
                return [{
                    "side": "buy",
                    "symbol": self.symbol,
                    "notional_quote_units": amount,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }]
        return []


_bot = Bot()
makefun_bars.run(_bot.on_batch, on_hello=_bot.on_hello)
