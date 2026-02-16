"""Risk management engine.

Enforces position limits, stop-losses, daily loss caps, and uses
Kelly criterion for optimal position sizing.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, date

from polybot.config import RiskConfig
from polybot.client.models import Position, Side

logger = logging.getLogger(__name__)


@dataclass
class DailyStats:
    date: date = field(default_factory=date.today)
    realized_pnl: float = 0.0
    trades_count: int = 0
    wins: int = 0
    losses: int = 0


class RiskManager:
    """Manages trading risk across the portfolio."""

    def __init__(self, config: RiskConfig):
        self.config = config
        self.daily_stats = DailyStats()
        self._positions: dict[str, Position] = {}

    def reset_daily_stats_if_needed(self) -> None:
        today = date.today()
        if self.daily_stats.date != today:
            logger.info(
                "New trading day. Yesterday P&L: $%.2f (%d trades)",
                self.daily_stats.realized_pnl,
                self.daily_stats.trades_count,
            )
            self.daily_stats = DailyStats(date=today)

    def update_positions(self, positions: dict[str, Position]) -> None:
        self._positions = positions

    # ── Pre-trade checks ─────────────────────────────────────────

    def can_trade(self) -> tuple[bool, str]:
        """Check if trading is allowed based on daily limits."""
        self.reset_daily_stats_if_needed()

        if self.daily_stats.realized_pnl <= -self.config.max_daily_loss_usdc:
            return False, f"Daily loss limit reached (${self.daily_stats.realized_pnl:.2f})"

        return True, "OK"

    def check_order(
        self,
        token_id: str,
        side: Side,
        price: float,
        size: float,
    ) -> tuple[bool, str]:
        """Validate an order against risk limits."""
        can, reason = self.can_trade()
        if not can:
            return False, reason

        order_value = price * size

        # Check position size limit
        if order_value > self.config.max_position_size_usdc:
            return False, f"Order value ${order_value:.2f} exceeds max position size ${self.config.max_position_size_usdc:.2f}"

        # Check total exposure
        total_exposure = sum(p.market_value for p in self._positions.values())
        if side == Side.BUY and total_exposure + order_value > self.config.max_total_exposure_usdc:
            return False, f"Total exposure would exceed ${self.config.max_total_exposure_usdc:.2f}"

        # Check max loss per trade
        max_loss = order_value * (self.config.max_loss_per_trade_pct / 100)
        if max_loss > self.config.max_daily_loss_usdc - abs(self.daily_stats.realized_pnl):
            return False, "Potential loss would breach remaining daily loss budget"

        return True, "OK"

    # ── Position sizing ──────────────────────────────────────────

    def calculate_position_size(
        self,
        edge: float,
        price: float,
        confidence: float,
    ) -> float:
        """Calculate optimal position size using fractional Kelly criterion.

        Args:
            edge: Expected edge as a decimal (e.g., 0.05 for 5%)
            price: Current market price (0-1)
            confidence: Confidence in the edge estimate (0-1)

        Returns:
            Position size in USDC.
        """
        if edge <= 0 or price <= 0 or price >= 1:
            return 0.0

        # Kelly fraction: f* = (p * b - q) / b
        # where p = implied prob + edge, b = (1/price - 1), q = 1 - p
        prob = price + edge
        prob = max(0.01, min(0.99, prob))
        odds = (1 / price) - 1

        if odds <= 0:
            return 0.0

        kelly = (prob * odds - (1 - prob)) / odds

        # Fractional Kelly (half-Kelly scaled by confidence)
        fraction = 0.5 * confidence
        adjusted_kelly = max(0, kelly * fraction)

        # Cap at max position size
        bankroll = self.config.max_total_exposure_usdc
        size_usdc = min(
            adjusted_kelly * bankroll,
            self.config.max_position_size_usdc,
        )

        return round(size_usdc, 2)

    # ── Stop-loss checks ─────────────────────────────────────────

    def check_stop_losses(self) -> list[str]:
        """Return token IDs of positions that should be closed due to stop-loss."""
        to_close = []
        for token_id, pos in self._positions.items():
            if pos.size <= 0:
                continue
            if pos.pnl_pct <= -self.config.stop_loss_pct:
                logger.warning(
                    "Stop-loss triggered for %s (P&L: %.1f%%)",
                    pos.question[:40],
                    pos.pnl_pct,
                )
                to_close.append(token_id)
        return to_close

    # ── Record keeping ───────────────────────────────────────────

    def record_trade(self, pnl: float) -> None:
        """Record a completed trade's P&L."""
        self.daily_stats.realized_pnl += pnl
        self.daily_stats.trades_count += 1
        if pnl >= 0:
            self.daily_stats.wins += 1
        else:
            self.daily_stats.losses += 1

    @property
    def win_rate(self) -> float:
        total = self.daily_stats.trades_count
        if total == 0:
            return 0.0
        return self.daily_stats.wins / total

    def get_status(self) -> dict:
        total_exposure = sum(p.market_value for p in self._positions.values())
        total_unrealized = sum(p.unrealized_pnl for p in self._positions.values())
        return {
            "daily_pnl": self.daily_stats.realized_pnl,
            "unrealized_pnl": total_unrealized,
            "total_exposure": total_exposure,
            "exposure_pct": (total_exposure / self.config.max_total_exposure_usdc * 100)
                if self.config.max_total_exposure_usdc > 0 else 0,
            "trades_today": self.daily_stats.trades_count,
            "win_rate": self.win_rate,
            "can_trade": self.can_trade()[0],
        }
