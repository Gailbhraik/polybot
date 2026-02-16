"""Signal generation - identifies trading opportunities."""

import logging
from dataclasses import dataclass
from enum import Enum

from polybot.analysis.scanner import MarketSnapshot
from polybot.client.models import Side
from polybot.config import StrategyConfig

logger = logging.getLogger(__name__)


class SignalType(str, Enum):
    MISPRICING = "mispricing"
    SPREAD_CAPTURE = "spread_capture"
    MOMENTUM = "momentum"
    VALUE = "value"


@dataclass
class Signal:
    """A trading signal with associated metadata."""
    market_id: str
    token_id: str
    question: str
    side: Side
    outcome: str
    price: float
    fair_value: float
    edge: float
    confidence: float
    signal_type: SignalType
    reason: str

    @property
    def edge_pct(self) -> float:
        return self.edge * 100


class SignalGenerator:
    """Generates trading signals from market snapshots."""

    def __init__(self, config: StrategyConfig):
        self.config = config

    def generate(self, snapshots: list[MarketSnapshot]) -> list[Signal]:
        """Analyze snapshots and produce ranked signals."""
        signals: list[Signal] = []

        for snap in snapshots:
            signals.extend(self._check_mispricing(snap))
            signals.extend(self._check_value(snap))
            signals.extend(self._check_spread(snap))

        # Filter by minimum edge
        min_edge = self.config.min_edge_pct / 100
        signals = [s for s in signals if s.edge >= min_edge]

        # Filter by confidence
        signals = [s for s in signals if s.confidence >= self.config.confidence_threshold]

        # Rank by edge * confidence
        signals.sort(key=lambda s: s.edge * s.confidence, reverse=True)

        logger.info("Generated %d signals above threshold", len(signals))
        return signals

    def _check_mispricing(self, snap: MarketSnapshot) -> list[Signal]:
        """Detect when YES + NO deviates from 1.0 (arbitrage-like)."""
        signals = []
        total = snap.yes_mid + snap.no_mid

        if total > 1.03:
            # Overpriced: sell the more expensive side
            if snap.yes_mid > snap.no_mid:
                edge = (total - 1.0) / 2
                signals.append(Signal(
                    market_id=snap.market.condition_id,
                    token_id=snap.market.yes_token_id,
                    question=snap.market.question,
                    side=Side.SELL,
                    outcome="Yes",
                    price=snap.yes_mid,
                    fair_value=snap.yes_mid - edge,
                    edge=edge,
                    confidence=min(0.9, edge * 5),
                    signal_type=SignalType.MISPRICING,
                    reason=f"YES+NO={total:.3f}, selling overpriced YES",
                ))
        elif total < 0.97:
            # Underpriced: buy the cheaper side
            if snap.yes_mid < snap.no_mid:
                edge = (1.0 - total) / 2
                signals.append(Signal(
                    market_id=snap.market.condition_id,
                    token_id=snap.market.yes_token_id,
                    question=snap.market.question,
                    side=Side.BUY,
                    outcome="Yes",
                    price=snap.yes_mid,
                    fair_value=snap.yes_mid + edge,
                    edge=edge,
                    confidence=min(0.9, edge * 5),
                    signal_type=SignalType.MISPRICING,
                    reason=f"YES+NO={total:.3f}, buying underpriced YES",
                ))
            else:
                edge = (1.0 - total) / 2
                signals.append(Signal(
                    market_id=snap.market.condition_id,
                    token_id=snap.market.no_token_id,
                    question=snap.market.question,
                    side=Side.BUY,
                    outcome="No",
                    price=snap.no_mid,
                    fair_value=snap.no_mid + edge,
                    edge=edge,
                    confidence=min(0.9, edge * 5),
                    signal_type=SignalType.MISPRICING,
                    reason=f"YES+NO={total:.3f}, buying underpriced NO",
                ))

        return signals

    def _check_value(self, snap: MarketSnapshot) -> list[Signal]:
        """Detect value opportunities where price seems off based on book imbalance."""
        signals = []

        for outcome, book, token_id in [
            ("Yes", snap.yes_book, snap.market.yes_token_id),
            ("No", snap.no_book, snap.market.no_token_id),
        ]:
            if book.bid_depth == 0 or book.ask_depth == 0:
                continue

            # Order flow imbalance as a proxy for direction
            imbalance = (book.bid_depth - book.ask_depth) / (book.bid_depth + book.ask_depth)

            # Strong bid imbalance → price likely to go up
            if imbalance > 0.3:
                edge = imbalance * 0.1  # Conservative edge estimate
                signals.append(Signal(
                    market_id=snap.market.condition_id,
                    token_id=token_id,
                    question=snap.market.question,
                    side=Side.BUY,
                    outcome=outcome,
                    price=book.mid_price,
                    fair_value=book.mid_price + edge,
                    edge=edge,
                    confidence=min(0.8, abs(imbalance)),
                    signal_type=SignalType.VALUE,
                    reason=f"Bid imbalance {imbalance:.2f} for {outcome}",
                ))
            # Strong ask imbalance → price likely to go down
            elif imbalance < -0.3:
                edge = abs(imbalance) * 0.1
                signals.append(Signal(
                    market_id=snap.market.condition_id,
                    token_id=token_id,
                    question=snap.market.question,
                    side=Side.SELL,
                    outcome=outcome,
                    price=book.mid_price,
                    fair_value=book.mid_price - edge,
                    edge=edge,
                    confidence=min(0.8, abs(imbalance)),
                    signal_type=SignalType.VALUE,
                    reason=f"Ask imbalance {imbalance:.2f} for {outcome}",
                ))

        return signals

    def _check_spread(self, snap: MarketSnapshot) -> list[Signal]:
        """Detect wide spreads where we can capture the spread as market maker."""
        signals = []

        for outcome, book, token_id in [
            ("Yes", snap.yes_book, snap.market.yes_token_id),
            ("No", snap.no_book, snap.market.no_token_id),
        ]:
            spread = book.spread
            if spread > 0.06:  # Wide spread (>6 cents)
                edge = spread * 0.3  # Capture ~30% of spread
                signals.append(Signal(
                    market_id=snap.market.condition_id,
                    token_id=token_id,
                    question=snap.market.question,
                    side=Side.BUY,
                    outcome=outcome,
                    price=book.best_bid + 0.01,
                    fair_value=book.mid_price,
                    edge=edge,
                    confidence=0.5,
                    signal_type=SignalType.SPREAD_CAPTURE,
                    reason=f"Wide spread {spread:.3f} on {outcome}",
                ))

        return signals
