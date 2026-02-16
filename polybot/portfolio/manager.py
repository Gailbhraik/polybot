"""Portfolio manager - tracks positions, P&L, and balances."""

import logging
from dataclasses import dataclass, field

from polybot.client.clob import ClobClient
from polybot.client.models import Position, Order, Side

logger = logging.getLogger(__name__)


class PortfolioManager:
    """Tracks and manages the trading portfolio."""

    def __init__(self, client: ClobClient):
        self.client = client
        self._positions: dict[str, Position] = {}
        self._total_realized_pnl: float = 0.0

    @property
    def positions(self) -> dict[str, Position]:
        return self._positions

    @property
    def active_positions(self) -> dict[str, Position]:
        return {k: v for k, v in self._positions.items() if v.size > 0}

    @property
    def total_exposure(self) -> float:
        return sum(p.market_value for p in self._positions.values() if p.size > 0)

    @property
    def total_unrealized_pnl(self) -> float:
        return sum(p.unrealized_pnl for p in self._positions.values())

    @property
    def total_realized_pnl(self) -> float:
        return self._total_realized_pnl

    def update_from_order(self, order: Order, market_question: str = "") -> None:
        """Update portfolio state based on a filled order."""
        token_id = order.token_id
        pos = self._positions.get(token_id)

        if pos is None:
            pos = Position(
                token_id=token_id,
                market_id=order.market_id,
                question=market_question,
                size=0,
                avg_price=0,
            )
            self._positions[token_id] = pos

        if order.side == Side.BUY:
            # Weighted average price
            total_cost = pos.avg_price * pos.size + order.price * order.size
            pos.size += order.size
            if pos.size > 0:
                pos.avg_price = total_cost / pos.size
        else:  # SELL
            if pos.size > 0:
                pnl = (order.price - pos.avg_price) * min(order.size, pos.size)
                self._total_realized_pnl += pnl
                pos.realized_pnl += pnl
            pos.size -= order.size
            if pos.size <= 0:
                pos.size = 0
                pos.avg_price = 0

    def refresh_prices(self) -> None:
        """Update current prices for all positions."""
        for token_id, pos in self._positions.items():
            if pos.size <= 0:
                continue
            try:
                price = self.client.get_midpoint(token_id)
                if price > 0:
                    pos.current_price = price
                    pos.unrealized_pnl = (price - pos.avg_price) * pos.size
            except Exception as e:
                logger.debug("Price refresh failed for %s: %s", token_id[:8], e)

    def get_summary(self) -> dict:
        """Return a portfolio summary."""
        active = self.active_positions
        return {
            "num_positions": len(active),
            "total_exposure": self.total_exposure,
            "unrealized_pnl": self.total_unrealized_pnl,
            "realized_pnl": self.total_realized_pnl,
            "positions": [
                {
                    "question": p.question[:60],
                    "outcome": p.outcome,
                    "size": p.size,
                    "avg_price": p.avg_price,
                    "current_price": p.current_price,
                    "pnl": p.unrealized_pnl,
                    "pnl_pct": p.pnl_pct,
                }
                for p in active.values()
            ],
        }
