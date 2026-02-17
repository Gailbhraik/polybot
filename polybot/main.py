"""CLI entry point for PolyBot."""

import argparse
import logging
import sys

from polybot.config import Config
from polybot.bot import PolyBot


def setup_logging(level: str) -> None:
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=fmt,
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
    )
    # Silence noisy libraries
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("web3").setLevel(logging.WARNING)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="PolyBot - Autonomous Polymarket Trading Bot",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run in dry-run mode (scan and analyze without trading)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run in demo mode with virtual money (paper trading)",
    )
    parser.add_argument(
        "--demo-balance",
        type=float,
        default=None,
        help="Starting virtual balance in USDC for demo mode (default: 1000)",
    )
    parser.add_argument(
        "--log-level",
        default=None,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Override log level",
    )
    args = parser.parse_args()

    config = Config()

    if args.log_level:
        config.log_level = args.log_level

    if args.demo:
        config.demo.enabled = True
    if args.demo_balance is not None:
        config.demo.starting_balance_usdc = args.demo_balance

    setup_logging(config.log_level)

    logger = logging.getLogger(__name__)

    if args.dry_run:
        logger.info("DRY RUN MODE - no trades will be executed")
        _dry_run(config)
    else:
        bot = PolyBot(config)
        bot.start()


def _dry_run(config: Config) -> None:
    """Run a single analysis cycle without executing trades."""
    from polybot.client.clob import ClobClient
    from polybot.analysis.scanner import MarketScanner
    from polybot.analysis.signals import SignalGenerator
    from polybot.risk.manager import RiskManager

    logger = logging.getLogger(__name__)

    client = ClobClient(config)
    client.connect()

    scanner = MarketScanner(client, config.strategy)
    signal_gen = SignalGenerator(config.strategy)
    risk = RiskManager(config.risk)

    logger.info("Scanning markets...")
    snapshots = scanner.scan()
    logger.info("Found %d tradeable markets", len(snapshots))

    signals = signal_gen.generate(snapshots)
    logger.info("Generated %d signals", len(signals))

    for i, sig in enumerate(signals, 1):
        size = risk.calculate_position_size(sig.edge, sig.price, sig.confidence)
        logger.info(
            "[%d] %s %s @ %.4f | Edge: %.1f%% | Confidence: %.0f%% | Size: $%.2f | %s",
            i,
            sig.side.value,
            sig.outcome,
            sig.price,
            sig.edge_pct,
            sig.confidence * 100,
            size,
            sig.question[:60],
        )
        logger.info("    Reason: %s", sig.reason)


if __name__ == "__main__":
    main()
