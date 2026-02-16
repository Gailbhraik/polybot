"""Data models for Polymarket entities."""

from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class Outcome(str, Enum):
    YES = "Yes"
    NO = "No"


@dataclass
class Token:
    token_id: str
    outcome: str
    price: float = 0.0
    winner: bool = False


@dataclass
class Market:
    condition_id: str
    question: str
    slug: str
    tokens: list[Token] = field(default_factory=list)
    active: bool = True
    closed: bool = False
    end_date: str = ""
    volume: float = 0.0
    liquidity: float = 0.0
    spread: float = 0.0
    category: str = ""

    @property
    def yes_price(self) -> float:
        for t in self.tokens:
            if t.outcome == Outcome.YES.value:
                return t.price
        return 0.0

    @property
    def no_price(self) -> float:
        for t in self.tokens:
            if t.outcome == Outcome.NO.value:
                return t.price
        return 0.0

    @property
    def yes_token_id(self) -> str:
        for t in self.tokens:
            if t.outcome == Outcome.YES.value:
                return t.token_id
        return ""

    @property
    def no_token_id(self) -> str:
        for t in self.tokens:
            if t.outcome == Outcome.NO.value:
                return t.token_id
        return ""


@dataclass
class OrderBookLevel:
    price: float
    size: float


@dataclass
class OrderBook:
    market_id: str
    token_id: str
    bids: list[OrderBookLevel] = field(default_factory=list)
    asks: list[OrderBookLevel] = field(default_factory=list)
    timestamp: float = 0.0

    @property
    def best_bid(self) -> float:
        return self.bids[0].price if self.bids else 0.0

    @property
    def best_ask(self) -> float:
        return self.asks[0].price if self.asks else 1.0

    @property
    def mid_price(self) -> float:
        return (self.best_bid + self.best_ask) / 2

    @property
    def spread(self) -> float:
        return self.best_ask - self.best_bid

    @property
    def bid_depth(self) -> float:
        return sum(level.size for level in self.bids)

    @property
    def ask_depth(self) -> float:
        return sum(level.size for level in self.asks)


@dataclass
class Order:
    order_id: str = ""
    market_id: str = ""
    token_id: str = ""
    side: Side = Side.BUY
    price: float = 0.0
    size: float = 0.0
    filled: float = 0.0
    status: str = "open"
    timestamp: float = 0.0


@dataclass
class Trade:
    trade_id: str = ""
    market_id: str = ""
    token_id: str = ""
    side: Side = Side.BUY
    price: float = 0.0
    size: float = 0.0
    timestamp: float = 0.0


@dataclass
class Position:
    market_id: str = ""
    token_id: str = ""
    outcome: str = ""
    question: str = ""
    size: float = 0.0
    avg_price: float = 0.0
    current_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0

    @property
    def market_value(self) -> float:
        return self.size * self.current_price

    @property
    def cost_basis(self) -> float:
        return self.size * self.avg_price

    @property
    def pnl_pct(self) -> float:
        if self.cost_basis == 0:
            return 0.0
        return ((self.market_value - self.cost_basis) / self.cost_basis) * 100
