# PolyBot - Autonomous Polymarket Trading Bot

Autonomous trading bot for [Polymarket](https://polymarket.com) prediction markets. Uses the CLOB (Central Limit Order Book) API to analyze markets, manage risk, and execute trades.

Available as both a **CLI tool** and a **web dashboard**.

## Features

- **Market Analysis**: Scans active markets, evaluates liquidity and spread
- **Signal Generation**: Identifies mispriced markets based on configurable edge thresholds
- **Risk Management**: Position sizing, stop-losses, daily loss limits, exposure caps
- **Portfolio Tracking**: Real-time P&L, position monitoring, auto-rebalancing
- **Autonomous Operation**: Runs continuously with configurable intervals
- **Web Dashboard**: Real-time browser interface to monitor and control the bot

## Architecture

```
polybot/
├── client/          # Polymarket CLOB API client
├── analysis/        # Market analysis & signal generation
├── strategy/        # Trading strategy engine
├── risk/            # Risk management module
├── portfolio/       # Portfolio & position tracking
├── templates/       # Web dashboard HTML templates
├── static/          # CSS & JS assets
├── bot.py           # Main orchestrator
├── web.py           # Flask web application
├── config.py        # Configuration
└── main.py          # CLI entry point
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

3. Run the bot (CLI mode):
```bash
python -m polybot.main
```

4. Run the web dashboard:
```bash
python -m polybot.web
```

The dashboard will be available at `http://localhost:5000`.

You can specify a custom port:
```bash
python -m polybot.web 8080
```

## Web Dashboard

The web dashboard provides:

- **Bot Controls**: Start/stop the trading bot, run manual market scans
- **Live Stats**: Cycle count, exposure, daily P&L, win rate
- **Configuration View**: Current risk and strategy parameters
- **Open Positions**: Real-time position tracking with P&L
- **Trading Signals**: Scanned signals with edge, confidence, and suggested size
- **Market Overview**: Filtered markets with volume, liquidity, and mispricing detection
- **Activity Log**: Live log stream from the bot

## Configuration

All settings are configured via `.env` file or environment variables. See `.env.example` for available options.

## Risk Management

- **Position limits**: Max size per trade and total exposure
- **Stop-loss**: Automatic exit when position drops below threshold
- **Daily loss limit**: Bot pauses trading when daily loss cap is reached
- **Kelly criterion**: Position sizing based on estimated edge

## Disclaimer

This bot is for educational purposes. Trading on prediction markets involves risk. Use at your own risk.
