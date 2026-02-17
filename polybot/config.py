"""Configuration loaded from environment variables."""

import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class APIConfig:
    base_url: str = os.getenv("POLYMARKET_API_URL", "https://clob.polymarket.com")
    ws_url: str = os.getenv("POLYMARKET_WS_URL", "wss://ws-subscriptions-clob.polymarket.com/ws")
    chain_id: int = 137  # Polygon


@dataclass
class WalletConfig:
    private_key: str = os.getenv("PRIVATE_KEY", "")
    rpc_url: str = os.getenv("POLYGON_RPC_URL", "https://polygon-rpc.com")


@dataclass
class RiskConfig:
    max_position_size_usdc: float = float(os.getenv("MAX_POSITION_SIZE_USDC", "100"))
    max_total_exposure_usdc: float = float(os.getenv("MAX_TOTAL_EXPOSURE_USDC", "500"))
    max_loss_per_trade_pct: float = float(os.getenv("MAX_LOSS_PER_TRADE_PCT", "5"))
    max_daily_loss_usdc: float = float(os.getenv("MAX_DAILY_LOSS_USDC", "50"))
    stop_loss_pct: float = float(os.getenv("STOP_LOSS_PCT", "10"))


@dataclass
class StrategyConfig:
    min_edge_pct: float = float(os.getenv("MIN_EDGE_PCT", "3.0"))
    min_liquidity_usdc: float = float(os.getenv("MIN_LIQUIDITY_USDC", "1000"))
    rebalance_interval_seconds: int = int(os.getenv("REBALANCE_INTERVAL_SECONDS", "300"))
    confidence_threshold: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))


@dataclass
class DemoConfig:
    enabled: bool = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")
    starting_balance_usdc: float = float(os.getenv("DEMO_BALANCE_USDC", "1000"))


@dataclass
class Config:
    api: APIConfig = field(default_factory=APIConfig)
    wallet: WalletConfig = field(default_factory=WalletConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    demo: DemoConfig = field(default_factory=DemoConfig)
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    def validate(self) -> list[str]:
        errors = []
        if not self.demo.enabled and not self.wallet.private_key:
            errors.append("PRIVATE_KEY is required (or use --demo for paper trading)")
        if self.risk.max_position_size_usdc <= 0:
            errors.append("MAX_POSITION_SIZE_USDC must be positive")
        if self.risk.max_total_exposure_usdc <= 0:
            errors.append("MAX_TOTAL_EXPOSURE_USDC must be positive")
        if not 0 < self.strategy.min_edge_pct < 100:
            errors.append("MIN_EDGE_PCT must be between 0 and 100")
        if self.demo.enabled and self.demo.starting_balance_usdc <= 0:
            errors.append("DEMO_BALANCE_USDC must be positive")
        return errors
