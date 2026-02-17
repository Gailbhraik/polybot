"""Demo (paper-trading) client - simulates order execution with virtual money.

Uses real market data from the Polymarket CLOB API but never places real
orders.  All fills are simulated locally and tracked against a virtual
USDC balance.
"""

import logging
import time
import uuid
from typing import Optional

import requests

from polybot.client.clob import ClobClient
from polybot.client.models import (
    Market, Order, OrderBook, Side,
)
from polybot.config import Config

logger = logging.getLogger(__name__)


class DemoClobClient(ClobClient):
    """Drop-in replacement for ClobClient that paper-trades."""

    def __init__(self, config: Config, starting_balance: float = 1000.0):
        super().__init__(config)
        self._balance = starting_balance
        self._starting_balance = starting_balance
        self._virtual_orders: dict[str, Order] = {}

    # ── Connection (no wallet needed) ────────────────────────────

    def connect(self) -> None:
        """Set up HTTP session for market data only - no wallet auth."""
        self._session = requests.Session()
        logger.info(
            "Connected to Polymarket in DEMO mode (virtual balance: $%.2f)",
            self._balance,
        )

    # ── Trading (simulated) ──────────────────────────────────────

    def place_order(
        self,
        token_id: str,
        side: Side,
        price: float,
        size: float,
    ) -> Order:
        """Simulate placing a limit order.

        In demo mode we assume immediate fill at the requested price,
        which is a reasonable approximation for small sizes.
        """
        order_value = price * size

        if side == Side.BUY:
            if order_value > self._balance:
                raise RuntimeError(
                    f"Insufficient virtual balance: need ${order_value:.2f}, "
                    f"have ${self._balance:.2f}"
                )
            self._balance -= order_value
        else:
            self._balance += order_value

        order_id = f"demo-{uuid.uuid4().hex[:12]}"
        order = Order(
            order_id=order_id,
            token_id=token_id,
            side=side,
            price=price,
            size=size,
            filled=size,  # instant fill
            status="filled",
            timestamp=time.time(),
        )
        self._virtual_orders[order_id] = order

        logger.info(
            "[DEMO] %s %s: %.2f shares @ %.4f ($%.2f) | Balance: $%.2f",
            side.value,
            token_id[:8],
            size,
            price,
            order_value,
            self._balance,
        )
        return order

    def cancel_order(self, order_id: str) -> bool:
        order = self._virtual_orders.pop(order_id, None)
        if order:
            logger.info("[DEMO] Cancelled virtual order %s", order_id)
            return True
        return False

    def cancel_all_orders(self) -> bool:
        count = len(self._virtual_orders)
        self._virtual_orders.clear()
        logger.info("[DEMO] Cancelled %d virtual orders", count)
        return True

    def get_open_orders(self) -> list[Order]:
        return [
            o for o in self._virtual_orders.values() if o.status == "open"
        ]

    # ── Balance helpers ──────────────────────────────────────────

    @property
    def balance(self) -> float:
        return self._balance

    @property
    def starting_balance(self) -> float:
        return self._starting_balance

    @property
    def total_pnl(self) -> float:
        return self._balance - self._starting_balance
