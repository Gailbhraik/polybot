"""Polymarket CLOB API client wrapper."""

import logging
import time
from typing import Optional

import requests
from eth_account import Account
from py_clob_client.client import ClobClient as _PyClobClient
from py_clob_client.clob_types import OrderArgs, OrderType

from polybot.config import Config
from polybot.client.models import (
    Market, Token, OrderBook, OrderBookLevel, Order, Side, Position, Trade,
)

logger = logging.getLogger(__name__)


class ClobClient:
    """High-level wrapper around the Polymarket CLOB API."""

    def __init__(self, config: Config):
        self.config = config
        self._session = requests.Session()
        self._base_url = config.api.base_url
        self._client: Optional[_PyClobClient] = None

    def connect(self) -> None:
        """Initialize the CLOB client with wallet credentials."""
        key = self.config.wallet.private_key
        if not key:
            raise ValueError("PRIVATE_KEY not configured")

        self._client = _PyClobClient(
            self._base_url,
            key=key,
            chain_id=self.config.api.chain_id,
        )
        creds = self._client.create_or_derive_api_creds()
        self._client.set_api_creds(creds)
        logger.info("Connected to Polymarket CLOB API")

    # ── Market data ──────────────────────────────────────────────

    def get_markets(self, limit: int = 100, active_only: bool = True) -> list[Market]:
        """Fetch available markets from the CLOB API."""
        params = {"limit": limit}
        if active_only:
            params["active"] = "true"

        resp = self._get("/markets", params=params)
        markets = []
        for item in resp.get("data", resp) if isinstance(resp, dict) else resp:
            markets.append(self._parse_market(item))
        return markets

    def get_market(self, condition_id: str) -> Market:
        """Fetch a single market by condition ID."""
        resp = self._get(f"/markets/{condition_id}")
        return self._parse_market(resp)

    def get_orderbook(self, token_id: str) -> OrderBook:
        """Fetch the order book for a token."""
        resp = self._get("/book", params={"token_id": token_id})
        bids = [
            OrderBookLevel(price=float(b["price"]), size=float(b["size"]))
            for b in resp.get("bids", [])
        ]
        asks = [
            OrderBookLevel(price=float(a["price"]), size=float(a["size"]))
            for a in resp.get("asks", [])
        ]
        # Sort: bids descending, asks ascending
        bids.sort(key=lambda x: x.price, reverse=True)
        asks.sort(key=lambda x: x.price)
        return OrderBook(
            market_id="",
            token_id=token_id,
            bids=bids,
            asks=asks,
            timestamp=time.time(),
        )

    def get_midpoint(self, token_id: str) -> float:
        """Get the midpoint price for a token."""
        resp = self._get("/midpoint", params={"token_id": token_id})
        return float(resp.get("mid", 0.0))

    def get_price(self, token_id: str, side: str = "BUY") -> float:
        """Get the current price for a token."""
        resp = self._get("/price", params={"token_id": token_id, "side": side})
        return float(resp.get("price", 0.0))

    # ── Trading ──────────────────────────────────────────────────

    def place_order(
        self,
        token_id: str,
        side: Side,
        price: float,
        size: float,
    ) -> Order:
        """Place a limit order on the CLOB."""
        if not self._client:
            raise RuntimeError("Client not connected. Call connect() first.")

        order_args = OrderArgs(
            token_id=token_id,
            price=price,
            size=size,
            side=side.value,
        )

        signed = self._client.create_order(order_args)
        resp = self._client.post_order(signed, OrderType.GTC)

        order = Order(
            order_id=resp.get("orderID", resp.get("id", "")),
            token_id=token_id,
            side=side,
            price=price,
            size=size,
            status="open",
            timestamp=time.time(),
        )
        logger.info("Placed %s order: %s @ %.4f (size=%.2f)", side.value, token_id[:8], price, size)
        return order

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order."""
        if not self._client:
            raise RuntimeError("Client not connected.")
        try:
            self._client.cancel(order_id)
            logger.info("Cancelled order %s", order_id)
            return True
        except Exception as e:
            logger.error("Failed to cancel order %s: %s", order_id, e)
            return False

    def cancel_all_orders(self) -> bool:
        """Cancel all open orders."""
        if not self._client:
            raise RuntimeError("Client not connected.")
        try:
            self._client.cancel_all()
            logger.info("Cancelled all open orders")
            return True
        except Exception as e:
            logger.error("Failed to cancel all orders: %s", e)
            return False

    def get_open_orders(self) -> list[Order]:
        """Fetch all open orders."""
        if not self._client:
            raise RuntimeError("Client not connected.")
        resp = self._client.get_orders()
        orders = []
        for item in resp:
            orders.append(Order(
                order_id=item.get("id", ""),
                token_id=item.get("asset_id", ""),
                side=Side(item.get("side", "BUY")),
                price=float(item.get("price", 0)),
                size=float(item.get("original_size", 0)),
                filled=float(item.get("size_matched", 0)),
                status=item.get("status", "open"),
                timestamp=float(item.get("created_at", 0)),
            ))
        return orders

    # ── Helpers ───────────────────────────────────────────────────

    def _get(self, path: str, params: Optional[dict] = None) -> dict:
        url = f"{self._base_url}{path}"
        resp = self._session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _parse_market(data: dict) -> Market:
        tokens = []
        for t in data.get("tokens", []):
            tokens.append(Token(
                token_id=t.get("token_id", ""),
                outcome=t.get("outcome", ""),
                price=float(t.get("price", 0)),
                winner=t.get("winner", False),
            ))
        return Market(
            condition_id=data.get("condition_id", ""),
            question=data.get("question", ""),
            slug=data.get("market_slug", data.get("slug", "")),
            tokens=tokens,
            active=data.get("active", True),
            closed=data.get("closed", False),
            end_date=data.get("end_date_iso", ""),
            volume=float(data.get("volume", 0)),
            liquidity=float(data.get("liquidity", 0)),
            spread=float(data.get("spread", 0)),
            category=data.get("category", ""),
        )
