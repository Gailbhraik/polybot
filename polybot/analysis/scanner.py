"""Market scanner - filters and ranks markets for trading opportunities."""

import logging
from dataclasses import dataclass

from polybot.client.clob import ClobClient
from polybot.client.models import Market, OrderBook
from polybot.config import StrategyConfig

logger = logging.getLogger(__name__)


@dataclass
class MarketSnapshot:
    """Market with enriched order book data."""
    market: Market
    yes_book: OrderBook
    no_book: OrderBook

    @property
    def yes_mid(self) -> float:
        return self.yes_book.mid_price

    @property
    def no_mid(self) -> float:
        return self.no_book.mid_price

    @property
    def yes_spread(self) -> float:
        return self.yes_book.spread

    @property
    def total_depth(self) -> float:
        return (
            self.yes_book.bid_depth + self.yes_book.ask_depth
            + self.no_book.bid_depth + self.no_book.ask_depth
        )

    @property
    def is_mispriced(self) -> bool:
        """Check if YES + NO prices deviate significantly from 1.0."""
        total = self.yes_mid + self.no_mid
        return abs(total - 1.0) > 0.02


class MarketScanner:
    """Scans and filters markets for trading opportunities."""

    def __init__(self, client: ClobClient, config: StrategyConfig):
        self.client = client
        self.config = config

    def scan(self) -> list[MarketSnapshot]:
        """Fetch markets and enrich with order book data."""
        markets = self.client.get_markets(limit=50, active_only=True)
        logger.info("Fetched %d active markets", len(markets))

        snapshots = []
        for market in markets:
            if not self._passes_filters(market):
                continue
            try:
                snapshot = self._enrich(market)
                if snapshot:
                    snapshots.append(snapshot)
            except Exception as e:
                logger.debug("Skipping %s: %s", market.question[:40], e)

        # Rank by volume * liquidity (prefer active, liquid markets)
        snapshots.sort(key=lambda s: s.market.volume * s.market.liquidity, reverse=True)
        logger.info("Found %d tradeable markets", len(snapshots))
        return snapshots

    def _passes_filters(self, market: Market) -> bool:
        if not market.active or market.closed:
            return False
        if market.liquidity < self.config.min_liquidity_usdc:
            return False
        if not market.yes_token_id or not market.no_token_id:
            return False
        return True

    def _enrich(self, market: Market) -> MarketSnapshot | None:
        yes_book = self.client.get_orderbook(market.yes_token_id)
        no_book = self.client.get_orderbook(market.no_token_id)

        if not yes_book.bids or not yes_book.asks:
            return None
        if not no_book.bids or not no_book.asks:
            return None

        return MarketSnapshot(market=market, yes_book=yes_book, no_book=no_book)
