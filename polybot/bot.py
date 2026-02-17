"""Main bot orchestrator - runs the autonomous trading loop."""

import logging
import signal
import time
from datetime import datetime

from polybot.analysis.scanner import MarketScanner
from polybot.analysis.signals import SignalGenerator
from polybot.client.clob import ClobClient
from polybot.client.demo import DemoClobClient
from polybot.config import Config
from polybot.portfolio.manager import PortfolioManager
from polybot.risk.manager import RiskManager
from polybot.strategy.engine import StrategyEngine

logger = logging.getLogger(__name__)


class PolyBot:
    """Autonomous Polymarket trading bot."""

    def __init__(self, config: Config):
        self.config = config
        self._running = False
        self._demo = config.demo.enabled

        # Core components
        if self._demo:
            self.client = DemoClobClient(config, config.demo.starting_balance_usdc)
        else:
            self.client = ClobClient(config)
        self.risk = RiskManager(config.risk)
        self.portfolio = PortfolioManager(self.client)
        self.scanner = MarketScanner(self.client, config.strategy)
        self.signals = SignalGenerator(config.strategy)
        self.strategy = StrategyEngine(self.client, self.risk, config.strategy)

        self._cycle_count = 0

    def start(self) -> None:
        """Connect and start the trading loop."""
        logger.info("=" * 60)
        if self._demo:
            logger.info("PolyBot starting up [DEMO MODE - virtual money]")
        else:
            logger.info("PolyBot starting up")
        logger.info("=" * 60)

        # Validate config
        errors = self.config.validate()
        if errors:
            for e in errors:
                logger.error("Config error: %s", e)
            raise SystemExit(1)

        # Connect to API
        self.client.connect()
        logger.info("Connected to Polymarket")

        # Set up graceful shutdown
        self._running = True
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)

        self._log_config()
        self._run_loop()

    def _run_loop(self) -> None:
        """Main trading loop."""
        interval = self.config.strategy.rebalance_interval_seconds

        while self._running:
            self._cycle_count += 1
            cycle_start = time.time()

            try:
                logger.info("── Cycle %d ─────────────────────────────", self._cycle_count)
                self._execute_cycle()
            except KeyboardInterrupt:
                break
            except Exception as e:
                logger.error("Cycle error: %s", e, exc_info=True)

            elapsed = time.time() - cycle_start
            sleep_time = max(0, interval - elapsed)
            if self._running and sleep_time > 0:
                logger.info("Next cycle in %.0fs", sleep_time)
                time.sleep(sleep_time)

        self._shutdown()

    def _execute_cycle(self) -> None:
        """Execute one trading cycle: scan → analyze → trade → manage."""
        # 1. Reset cycle state
        self.strategy.clear_recent_trades()
        self.risk.reset_daily_stats_if_needed()

        # 2. Check if we can trade
        can_trade, reason = self.risk.can_trade()
        if not can_trade:
            logger.warning("Trading paused: %s", reason)
            self._log_status()
            return

        # 3. Update portfolio prices
        self.portfolio.refresh_prices()
        self.risk.update_positions(self.portfolio.active_positions)

        # 4. Handle stop-losses first
        stop_results = self.strategy.handle_stop_losses(self.portfolio.active_positions)
        for result in stop_results:
            if result.executed and result.order:
                self.portfolio.update_from_order(result.order, result.signal.question)

        # 5. Scan markets
        snapshots = self.scanner.scan()
        if not snapshots:
            logger.info("No tradeable markets found")
            self._log_status()
            return

        # 6. Generate signals
        signals = self.signals.generate(snapshots)
        if not signals:
            logger.info("No signals above threshold")
            self._log_status()
            return

        # 7. Execute trades
        results = self.strategy.execute_signals(signals)
        for result in results:
            if result.executed and result.order:
                self.portfolio.update_from_order(result.order, result.signal.question)

        # 8. Log status
        self._log_status()

    def _log_status(self) -> None:
        risk_status = self.risk.get_status()
        portfolio_summary = self.portfolio.get_summary()

        if self._demo:
            demo_client: DemoClobClient = self.client  # type: ignore[assignment]
            logger.info(
                "[DEMO] Balance: $%.2f | Total P&L: $%.2f",
                demo_client.balance,
                demo_client.total_pnl,
            )

        logger.info(
            "Status: %d positions | Exposure: $%.2f (%.0f%%) | "
            "Daily P&L: $%.2f | Unrealized: $%.2f | Trades: %d (%.0f%% win)",
            portfolio_summary["num_positions"],
            risk_status["total_exposure"],
            risk_status["exposure_pct"],
            risk_status["daily_pnl"],
            risk_status["unrealized_pnl"],
            risk_status["trades_today"],
            risk_status["win_rate"] * 100,
        )

        for pos in portfolio_summary["positions"]:
            logger.info(
                "  [%s] %s: %.2f @ %.4f → %.4f (P&L: $%.2f / %.1f%%)",
                pos["outcome"],
                pos["question"],
                pos["size"],
                pos["avg_price"],
                pos["current_price"],
                pos["pnl"],
                pos["pnl_pct"],
            )

    def _log_config(self) -> None:
        logger.info("Configuration:")
        if self._demo:
            logger.info("  Mode: DEMO (paper trading)")
            logger.info("  Starting balance: $%.2f", self.config.demo.starting_balance_usdc)
        logger.info("  Max position size: $%.2f", self.config.risk.max_position_size_usdc)
        logger.info("  Max total exposure: $%.2f", self.config.risk.max_total_exposure_usdc)
        logger.info("  Max daily loss: $%.2f", self.config.risk.max_daily_loss_usdc)
        logger.info("  Stop-loss: %.1f%%", self.config.risk.stop_loss_pct)
        logger.info("  Min edge: %.1f%%", self.config.strategy.min_edge_pct)
        logger.info("  Min liquidity: $%.0f", self.config.strategy.min_liquidity_usdc)
        logger.info("  Rebalance interval: %ds", self.config.strategy.rebalance_interval_seconds)

    def _handle_shutdown(self, signum, frame) -> None:
        logger.info("Shutdown signal received")
        self._running = False

    def _shutdown(self) -> None:
        logger.info("Shutting down...")
        try:
            self.client.cancel_all_orders()
            logger.info("Cancelled all open orders")
        except Exception as e:
            logger.error("Error cancelling orders: %s", e)

        summary = self.portfolio.get_summary()
        logger.info("Final portfolio: %d positions, $%.2f unrealized, $%.2f realized",
                     summary["num_positions"],
                     summary["unrealized_pnl"],
                     summary["realized_pnl"])

        if self._demo:
            demo_client: DemoClobClient = self.client  # type: ignore[assignment]
            logger.info(
                "[DEMO] Final balance: $%.2f (started: $%.2f, P&L: $%.2f)",
                demo_client.balance,
                demo_client.starting_balance,
                demo_client.total_pnl,
            )

        logger.info("PolyBot shut down cleanly")
