"""Strategy engine - decides which signals to act on and executes trades."""

import logging
from dataclasses import dataclass, field

from polybot.analysis.signals import Signal, SignalType
from polybot.client.clob import ClobClient
from polybot.client.models import Order, Side, Position
from polybot.risk.manager import RiskManager
from polybot.config import StrategyConfig

logger = logging.getLogger(__name__)


@dataclass
class TradeResult:
    signal: Signal
    order: Order | None = None
    executed: bool = False
    reason: str = ""
    size_usdc: float = 0.0


class StrategyEngine:
    """Converts signals into executed trades with risk management."""

    def __init__(
        self,
        client: ClobClient,
        risk_manager: RiskManager,
        config: StrategyConfig,
    ):
        self.client = client
        self.risk = risk_manager
        self.config = config
        self._recent_trades: list[TradeResult] = []

    def execute_signals(self, signals: list[Signal]) -> list[TradeResult]:
        """Process signals and execute trades that pass risk checks."""
        results = []

        for signal in signals:
            result = self._process_signal(signal)
            results.append(result)
            if result.executed:
                self._recent_trades.append(result)

        executed = [r for r in results if r.executed]
        logger.info(
            "Executed %d/%d signals",
            len(executed),
            len(signals),
        )
        return results

    def handle_stop_losses(self, positions: dict[str, Position]) -> list[TradeResult]:
        """Close positions that have hit stop-loss levels."""
        self.risk.update_positions(positions)
        to_close = self.risk.check_stop_losses()
        results = []

        for token_id in to_close:
            pos = positions[token_id]
            try:
                # Place a market-like sell order (at best bid - 1 cent)
                book = self.client.get_orderbook(token_id)
                sell_price = max(0.01, book.best_bid - 0.01)

                order = self.client.place_order(
                    token_id=token_id,
                    side=Side.SELL,
                    price=sell_price,
                    size=pos.size,
                )
                pnl = (sell_price - pos.avg_price) * pos.size
                self.risk.record_trade(pnl)

                results.append(TradeResult(
                    signal=Signal(
                        market_id=pos.market_id,
                        token_id=token_id,
                        question=pos.question,
                        side=Side.SELL,
                        outcome=pos.outcome,
                        price=sell_price,
                        fair_value=sell_price,
                        edge=0,
                        confidence=1.0,
                        signal_type=SignalType.VALUE,
                        reason=f"Stop-loss triggered (P&L: {pos.pnl_pct:.1f}%)",
                    ),
                    order=order,
                    executed=True,
                    reason="stop_loss",
                    size_usdc=sell_price * pos.size,
                ))
                logger.warning(
                    "Stop-loss exit: %s (P&L: $%.2f)",
                    pos.question[:40],
                    pnl,
                )
            except Exception as e:
                logger.error("Stop-loss execution failed for %s: %s", token_id[:8], e)

        return results

    def _process_signal(self, signal: Signal) -> TradeResult:
        """Evaluate a single signal and execute if it passes all checks."""
        # Calculate position size
        size_usdc = self.risk.calculate_position_size(
            edge=signal.edge,
            price=signal.price,
            confidence=signal.confidence,
        )

        if size_usdc < 1.0:  # Minimum $1 trade
            return TradeResult(
                signal=signal,
                executed=False,
                reason="Position size too small",
                size_usdc=size_usdc,
            )

        # Calculate number of shares
        if signal.price <= 0:
            return TradeResult(signal=signal, executed=False, reason="Invalid price")

        size_shares = size_usdc / signal.price

        # Risk check
        ok, reason = self.risk.check_order(
            token_id=signal.token_id,
            side=signal.side,
            price=signal.price,
            size=size_shares,
        )
        if not ok:
            return TradeResult(
                signal=signal,
                executed=False,
                reason=reason,
                size_usdc=size_usdc,
            )

        # Deduplicate: don't trade same token twice in one cycle
        if any(
            t.signal.token_id == signal.token_id and t.executed
            for t in self._recent_trades[-20:]
        ):
            return TradeResult(
                signal=signal,
                executed=False,
                reason="Already traded this token recently",
                size_usdc=size_usdc,
            )

        # Execute
        try:
            order = self.client.place_order(
                token_id=signal.token_id,
                side=signal.side,
                price=signal.price,
                size=round(size_shares, 2),
            )
            logger.info(
                "Trade: %s %s %.2f shares @ %.4f ($%.2f) | Edge: %.1f%% | %s",
                signal.side.value,
                signal.outcome,
                size_shares,
                signal.price,
                size_usdc,
                signal.edge_pct,
                signal.question[:50],
            )
            return TradeResult(
                signal=signal,
                order=order,
                executed=True,
                reason="OK",
                size_usdc=size_usdc,
            )
        except Exception as e:
            logger.error("Order failed: %s", e)
            return TradeResult(
                signal=signal,
                executed=False,
                reason=f"Execution error: {e}",
                size_usdc=size_usdc,
            )

    def clear_recent_trades(self) -> None:
        """Reset the recent trades buffer (call at start of each cycle)."""
        self._recent_trades.clear()
