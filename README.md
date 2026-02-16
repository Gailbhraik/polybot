# PolyBot - Autonomous Polymarket Trading Bot

Autonomous trading bot for [Polymarket](https://polymarket.com) prediction markets. Uses the CLOB (Central Limit Order Book) API to analyze markets, manage risk, and execute trades.

## Features

- **Market Analysis**: Scans active markets, evaluates liquidity and spread
- **Signal Generation**: Identifies mispriced markets based on configurable edge thresholds
- **Risk Management**: Position sizing, stop-losses, daily loss limits, exposure caps
- **Portfolio Tracking**: Real-time P&L, position monitoring, auto-rebalancing
- **Autonomous Operation**: Runs continuously with configurable intervals

## Architecture

```
polybot/
├── client/          # Polymarket CLOB API client
├── analysis/        # Market analysis & signal generation
├── strategy/        # Trading strategy engine
├── risk/            # Risk management module
├── portfolio/       # Portfolio & position tracking
├── bot.py           # Main orchestrator
└── config.py        # Configuration
```

## Setup

1. Clone and install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure environment:
```bash
cp .env.example .env
# Edit .env with your credentials
```

3. Run the bot:
```bash
python -m polybot.main
```

## Configuration

All settings are configured via `.env` file or environment variables. See `.env.example` for available options.

## Risk Management

- **Position limits**: Max size per trade and total exposure
- **Stop-loss**: Automatic exit when position drops below threshold
- **Daily loss limit**: Bot pauses trading when daily loss cap is reached
- **Kelly criterion**: Position sizing based on estimated edge

## Disclaimer

This bot is for educational purposes. Trading on prediction markets involves risk. Use at your own risk.
