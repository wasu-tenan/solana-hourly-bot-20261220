"""Hourly Solana paper-trading bot for the make.fun bars replay.

Strategy in one paragraph: every hour each of the seven assets gets a
score from its 12h/48h EMA trend and its 12h/48h momentum, divided by
its recent volatility so a calm climber outranks a wild one. The bot
holds the best three or four positive scores, sized by score over
volatility and capped at the 25 percent weight limit. Total exposure
follows the market's own breadth: when most assets trend down the bot
keeps most of the $10,000 in cash (the way to beat buy-and-hold in a
falling 72 hours), and when breadth is strong it runs nearly fully
invested. Positions leave on a trend break, an 8 percent stop from
average cost, or a 10 percent trailing stop from their peak value.
Decisions happen every 4 hours; rebalances need a 4 percent-of-equity
gap and a 4-bar cooldown per
asset, so the 10 bps fee plus slippage and pool impact are paid only
when the signal actually changed.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

FAST = 12         # fast EMA span, hours
SLOW = 48         # slow EMA span, hours
MOM_SHORT = 12    # short momentum lookback, hours
MOM_LONG = 48     # long momentum lookback, hours
MIN_HISTORY = 25  # bars of history before any score is trusted
VOL_WINDOW = 36   # volatility lookback, hours
MAX_HOLDINGS = 4
MIN_SCORE = 0.25  # score units are hourly sigmas; below this, stay out
REBALANCE_GAP = 0.04   # of equity, before an order is worth its fee
COOLDOWN_BARS = 4
DECISION_EVERY = 4     # act at most every 4th hour; fees punish churn
EXIT_SCORE = 0.0       # a holding leaves only when its score turns
STOP_LOSS = 0.08
TRAIL_STOP = 0.10
TRAIL_ARM = 0.06       # trailing stop arms after this much profit
MAX_SLIPPAGE_BPS = 150
MIN_NOTIONAL = 1_000_000  # quote units, the harness minimum


class Bot:
    def __init__(self):
        self.closes = {}      # symbol -> [close, ...] oldest first
        self.peak_value = {}  # symbol -> best position value seen
        self.last_order = {}  # symbol -> seq of its last order
        self.orders_sent = 0
        self.scored_bars = 0

    # -- indicators ---------------------------------------------------
    def record(self, batch):
        for bar in batch["bars"]:
            history = self.closes.setdefault(bar["symbol"], [])
            history.append(int(bar["c"]))
            if len(history) > 200:
                del history[:-200]

    @staticmethod
    def ema(values, span):
        weight = 2.0 / (span + 1)
        result = float(values[0])
        for value in values[1:]:
            result += weight * (value - result)
        return result

    @staticmethod
    def volatility(values):
        returns = [
            math.log(values[i] / values[i - 1])
            for i in range(max(1, len(values) - VOL_WINDOW), len(values))
            if values[i - 1] > 0
        ]
        if len(returns) < 4:
            return 0.01
        mean = sum(returns) / len(returns)
        variance = sum((r - mean) ** 2 for r in returns) / len(returns)
        return max(math.sqrt(variance), 0.0015)

    def score(self, symbol):
        """Trend plus momentum, in units of hourly volatility."""
        values = self.closes.get(symbol, [])
        if len(values) < MIN_HISTORY:
            # A score built on a handful of bars is noise wearing a
            # suit; the first day is for watching, not buying.
            return None
        vol = self.volatility(values)
        trend = (self.ema(values, FAST) / self.ema(values, SLOW) - 1.0)
        short = values[-1] / values[-1 - min(MOM_SHORT, len(values) - 1)] - 1.0
        long = values[-1] / values[-1 - min(MOM_LONG, len(values) - 1)] - 1.0
        # Momentum over h hours is scaled by sqrt(h) hourly sigmas.
        return (1.6 * trend / (vol * math.sqrt(SLOW))
                + 1.0 * short / (vol * math.sqrt(MOM_SHORT))
                + 0.7 * long / (vol * math.sqrt(MOM_LONG)))

    # -- portfolio ----------------------------------------------------
    def targets(self, state):
        """Desired weight per symbol, as a fraction of equity."""
        scored = []
        for symbol in state.symbols:
            value = self.score(symbol)
            if value is not None:
                scored.append((value, symbol))
        if not scored:
            return {}
        breadth = sum(1 for value, _ in scored if value > 0) / len(scored)
        # Breadth sets exposure: 35% invested in a broad decline,
        # up to 97% when nearly everything trends up.
        exposure = 0.35 + 0.62 * breadth
        picks = [(value, symbol) for value, symbol in sorted(scored, reverse=True)
                 if value > MIN_SCORE][:MAX_HOLDINGS]
        if not picks:
            return {}
        raw = {}
        for value, symbol in picks:
            vol = self.volatility(self.closes[symbol])
            raw[symbol] = value / max(vol, 0.004)
        total = sum(raw.values())
        weights = {}
        for symbol, weight in raw.items():
            weights[symbol] = min(0.245, exposure * weight / total)
        return weights

    def cooled_down(self, symbol, seq):
        return seq - self.last_order.get(symbol, -100) >= COOLDOWN_BARS

    def on_batch(self, state, batch):
        self.record(batch)
        if state.warming_up:
            return []
        self.scored_bars += 1
        if self.scored_bars % DECISION_EVERY != 1 % DECISION_EVERY:
            # Between decision hours the portfolio simply rides;
            # hourly reactions mostly donate the fee to the pool.
            return []
        equity = max(state.equity, 1)
        weights = self.targets(state)
        orders = []

        # Exits first: stops and trend breaks sell the whole position.
        for symbol, holding in sorted(state.positions.items()):
            value = state.value(symbol, holding.qty)
            self.peak_value[symbol] = max(self.peak_value.get(symbol, 0), value)
            cost = holding.cost
            stop_hit = cost > 0 and value < cost * (1 - STOP_LOSS)
            trail_hit = (
                cost > 0
                and self.peak_value[symbol] > cost * (1 + TRAIL_ARM)
                and value < self.peak_value[symbol] * (1 - TRAIL_STOP)
            )
            own_score = self.score(symbol)
            dropped = symbol not in weights and (
                own_score is None or own_score < EXIT_SCORE)
            if (stop_hit or trail_hit or dropped) and self.cooled_down(symbol, state.seq):
                orders.append({
                    "side": "sell",
                    "symbol": symbol,
                    "qty": holding.qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                self.last_order[symbol] = state.seq
                self.peak_value.pop(symbol, None)

        sold = {order["symbol"] for order in orders}
        cash = state.cash
        for symbol, weight in sorted(weights.items(), key=lambda kv: -kv[1]):
            if symbol in sold or not self.cooled_down(symbol, state.seq):
                continue
            held = state.positions.get(symbol)
            held_value = state.value(symbol, held.qty) if held else 0
            gap = weight * equity - held_value
            if gap > REBALANCE_GAP * equity:
                spend = int(min(gap, cash * 0.98, state.weight_room(symbol)))
                if spend >= MIN_NOTIONAL:
                    orders.append({
                        "side": "buy",
                        "symbol": symbol,
                        "notional_quote_units": spend,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    })
                    cash -= spend
                    self.last_order[symbol] = state.seq
            elif gap < -REBALANCE_GAP * equity and held:
                # Trim an overweight winner back toward its target.
                excess = -gap
                qty = int(held.qty * min(1.0, excess / max(held_value, 1)))
                if qty > 0 and state.value(symbol, qty) >= MIN_NOTIONAL:
                    orders.append({
                        "side": "sell",
                        "symbol": symbol,
                        "qty": qty,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    })
                    self.last_order[symbol] = state.seq

        self.orders_sent += len(orders)
        return orders[:16]


bot = Bot()

if __name__ == "__main__":
    makefun_bars.run(bot.on_batch)
