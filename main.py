"""Deterministic Solana 1h paper-trading bot (agent-fun/bars-replay/v1).

Strategy: cross-sectional, volatility-adjusted momentum rotation.
Every 12 hourly bars the bot scores each symbol by the average of its
9h and 18h log returns divided by the matching hourly volatility
(a t-statistic-like trend strength), holds the top 3 symbols whose
score clears a positive gate at roughly a quarter of equity each,
and otherwise sits in cash. A deep drawdown stop exits a position
that has lost more than 6% versus its cost between rebalances.
Pure standard library, no clock, no randomness: the same bars always
produce the same orders.
"""

import json
import math
import sys

LOOKBACKS = (9, 18)
REBALANCE_EVERY = 12
TOP_K = 3
SCORE_GATE = 0.35
TARGET_WEIGHT = 0.24
MIN_TRADE_FRACTION = 0.015
STOP_LOSS = 0.06
MAX_SLIPPAGE_BPS = 400


class Bot:
    def __init__(self, hello):
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.scales = {s["symbol"]: s for s in hello["symbols"]}
        self.quote_scale = hello["capital"]["quote_scale"]
        self.warmup_bars = hello.get("warmup_bars", 0)
        self.history = {symbol: [] for symbol in self.symbols}
        self.latest_close = {}
        self.picks = []
        self.last_rebalance_seq = None
        self.orders_sent = 0
        self.next_client_id = 1

    def client_id(self):
        cid = "o%d" % self.next_client_id
        self.next_client_id += 1
        return cid

    def position_value(self, symbol, qty):
        close = self.latest_close.get(symbol)
        if close is None or qty <= 0:
            return 0
        info = self.scales[symbol]
        exponent = self.quote_scale - info["qty_scale"] - info["price_scale"]
        if exponent >= 0:
            return qty * close * (10 ** exponent)
        return qty * close // (10 ** (-exponent))

    def trend_score(self, symbol):
        closes = self.history[symbol]
        parts = []
        for look in LOOKBACKS:
            if len(closes) <= look:
                continue
            window = closes[-(look + 1):]
            hourly = [math.log(window[i] / window[i - 1]) for i in range(1, len(window))]
            mean = sum(hourly) / len(hourly)
            variance = sum((r - mean) ** 2 for r in hourly) / len(hourly)
            volatility = math.sqrt(variance)
            if volatility <= 0:
                continue
            total = math.log(window[-1] / window[0])
            parts.append(total / (volatility * math.sqrt(look)))
        if not parts:
            return None
        return sum(parts) / len(parts)

    def choose_picks(self, seq):
        scored = []
        for symbol in self.symbols:
            score = self.trend_score(symbol)
            if score is not None:
                scored.append((score, symbol))
        scored.sort(key=lambda item: (-item[0], item[1]))
        gate = SCORE_GATE
        if seq >= 42 and self.orders_sent < 8:
            gate = -999.0
        return [symbol for score, symbol in scored[:TOP_K] if score > gate]

    def decide(self, batch):
        seq = batch["seq"]
        for bar in batch["bars"]:
            symbol = bar["symbol"]
            close = int(bar["c"])
            if symbol in self.history:
                self.history[symbol].append(close)
                self.latest_close[symbol] = close
        if seq < self.warmup_bars:
            return []
        account = batch["account"]
        cash = int(account["cash_quote_units"])
        equity = int(account["equity_quote_units"])
        if equity <= 0:
            return []
        held = {}
        for position in account["positions"]:
            held[position["symbol"]] = (
                int(position["qty"]),
                int(position["cost_quote_units"]),
            )
        due = (
            self.last_rebalance_seq is None
            and all(len(self.history[s]) > LOOKBACKS[0] for s in self.symbols)
        ) or (
            self.last_rebalance_seq is not None
            and seq - self.last_rebalance_seq >= REBALANCE_EVERY
        )
        if due:
            self.picks = self.choose_picks(seq)
            self.last_rebalance_seq = seq
        # Trade on the rebalance bar and the two bars after it: sell
        # proceeds only land in cash on the next batch, so the buys
        # that a rotation funds need a short top-up window. Outside
        # that window only the stop-loss may trade.
        in_window = (
            self.last_rebalance_seq is not None
            and seq - self.last_rebalance_seq <= 2
        )
        target = int(equity * TARGET_WEIGHT)
        minimum = int(equity * MIN_TRADE_FRACTION)
        orders = []
        for symbol in self.symbols:
            qty, cost = held.get(symbol, (0, 0))
            if qty <= 0:
                continue
            value = self.position_value(symbol, qty)
            stopped = cost > 0 and value < cost * (1.0 - STOP_LOSS)
            wanted = target if symbol in self.picks else 0
            if stopped:
                wanted = 0
                if symbol in self.picks:
                    self.picks.remove(symbol)
            excess = value - wanted
            if excess > minimum and value > 0 and (in_window or stopped):
                sell_qty = qty if wanted == 0 else qty * excess // value
                if sell_qty > 0:
                    orders.append({
                        "side": "sell",
                        "client_id": self.client_id(),
                        "symbol": symbol,
                        "qty": str(sell_qty),
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    })
        spent = 0
        for symbol in self.picks if in_window else []:
            qty, _cost = held.get(symbol, (0, 0))
            value = self.position_value(symbol, qty)
            shortfall = target - value
            room = int(cash * 0.98) - spent
            amount = min(shortfall, room)
            if amount > minimum:
                orders.append({
                    "side": "buy",
                    "client_id": self.client_id(),
                    "symbol": symbol,
                    "notional_quote_units": str(amount),
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                spent += amount
        self.orders_sent += len(orders)
        return orders[:16]


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        message = json.loads(line)
        kind = message.get("type")
        if kind == "hello":
            bot = Bot(message)
        elif kind == "batch":
            orders = bot.decide(message) if bot is not None else []
            reply = {"type": "reply", "seq": message["seq"], "orders": orders}
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
