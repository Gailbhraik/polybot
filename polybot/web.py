"""Flask web application for PolyBot dashboard."""

import logging
import threading
import time
from datetime import datetime

from flask import Flask, render_template, jsonify, request

from polybot.config import Config
from polybot.bot import PolyBot

logger = logging.getLogger(__name__)

app = Flask(
    __name__,
    template_folder="templates",
    static_folder="static",
)

# ── Global state ──────────────────────────────────────────────────────
_bot: PolyBot | None = None
_bot_thread: threading.Thread | None = None
_config: Config = Config()
_activity_log: list[dict] = []
_MAX_LOG_ENTRIES = 200


def _add_log(level: str, message: str) -> None:
    _activity_log.append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "level": level,
        "message": message,
    })
    if len(_activity_log) > _MAX_LOG_ENTRIES:
        _activity_log.pop(0)


# ── Web logging handler ──────────────────────────────────────────────
class WebLogHandler(logging.Handler):
    """Captures log messages for the web dashboard."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            _add_log(record.levelname, msg)
        except Exception:
            pass


# ── Routes: Pages ─────────────────────────────────────────────────────

@app.route("/")
def dashboard():
    return render_template("dashboard.html")


# ── Routes: API ───────────────────────────────────────────────────────

@app.route("/api/status")
def api_status():
    """Return current bot status."""
    if _bot is None:
        return jsonify({
            "running": False,
            "cycle": 0,
            "config": _get_config_dict(),
        })

    risk_status = _bot.risk.get_status()
    portfolio_summary = _bot.portfolio.get_summary()

    return jsonify({
        "running": _bot._running,
        "cycle": _bot._cycle_count,
        "config": _get_config_dict(),
        "risk": risk_status,
        "portfolio": portfolio_summary,
    })


@app.route("/api/start", methods=["POST"])
def api_start():
    """Start the bot in a background thread."""
    global _bot, _bot_thread, _config

    if _bot is not None and _bot._running:
        return jsonify({"error": "Bot is already running"}), 400

    try:
        _config = Config()
        errors = _config.validate()
        if errors:
            return jsonify({"error": "Config errors", "details": errors}), 400

        _bot = PolyBot(_config)
        _bot._running = True

        def _run():
            try:
                _add_log("INFO", "PolyBot starting up...")
                _bot.client.connect()
                _add_log("INFO", "Connected to Polymarket API")
                _bot._run_loop()
            except Exception as e:
                _add_log("ERROR", f"Bot crashed: {e}")
                logger.error("Bot thread error: %s", e, exc_info=True)
            finally:
                if _bot:
                    _bot._running = False
                _add_log("INFO", "Bot stopped")

        _bot_thread = threading.Thread(target=_run, daemon=True)
        _bot_thread.start()
        _add_log("INFO", "Bot started successfully")
        return jsonify({"status": "started"})

    except Exception as e:
        _add_log("ERROR", f"Failed to start bot: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/stop", methods=["POST"])
def api_stop():
    """Stop the running bot."""
    global _bot

    if _bot is None or not _bot._running:
        return jsonify({"error": "Bot is not running"}), 400

    _bot._running = False
    _add_log("INFO", "Stop signal sent to bot")
    return jsonify({"status": "stopping"})


@app.route("/api/scan", methods=["POST"])
def api_scan():
    """Run a single market scan (dry-run mode)."""
    try:
        config = Config()
        errors = config.validate()
        if errors:
            return jsonify({"error": "Config errors", "details": errors}), 400

        from polybot.client.clob import ClobClient
        from polybot.analysis.scanner import MarketScanner
        from polybot.analysis.signals import SignalGenerator
        from polybot.risk.manager import RiskManager

        client = ClobClient(config)
        client.connect()

        scanner = MarketScanner(client, config.strategy)
        signal_gen = SignalGenerator(config.strategy)
        risk = RiskManager(config.risk)

        _add_log("INFO", "Scanning markets (dry-run)...")
        snapshots = scanner.scan()

        markets = []
        for snap in snapshots:
            markets.append({
                "question": snap.market.question,
                "category": snap.market.category,
                "volume": snap.market.volume,
                "liquidity": snap.market.liquidity,
                "yes_mid": round(snap.yes_mid, 4),
                "no_mid": round(snap.no_mid, 4),
                "yes_spread": round(snap.yes_spread, 4),
                "mispriced": snap.is_mispriced,
                "total_depth": round(snap.total_depth, 2),
            })

        signals = signal_gen.generate(snapshots)
        signal_list = []
        for sig in signals:
            size = risk.calculate_position_size(sig.edge, sig.price, sig.confidence)
            signal_list.append({
                "question": sig.question[:80],
                "side": sig.side.value,
                "outcome": sig.outcome,
                "price": round(sig.price, 4),
                "fair_value": round(sig.fair_value, 4),
                "edge_pct": round(sig.edge_pct, 2),
                "confidence": round(sig.confidence * 100, 1),
                "type": sig.signal_type.value,
                "reason": sig.reason,
                "suggested_size": round(size, 2),
            })

        _add_log("INFO", f"Scan complete: {len(markets)} markets, {len(signals)} signals")
        return jsonify({
            "markets": markets,
            "signals": signal_list,
        })

    except Exception as e:
        _add_log("ERROR", f"Scan failed: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/logs")
def api_logs():
    """Return recent activity logs."""
    return jsonify({"logs": _activity_log[-50:]})


@app.route("/api/config", methods=["GET"])
def api_get_config():
    """Return current configuration."""
    return jsonify(_get_config_dict())


# ── Helpers ───────────────────────────────────────────────────────────

def _get_config_dict() -> dict:
    return {
        "api_url": _config.api.base_url,
        "max_position_size": _config.risk.max_position_size_usdc,
        "max_total_exposure": _config.risk.max_total_exposure_usdc,
        "max_daily_loss": _config.risk.max_daily_loss_usdc,
        "stop_loss_pct": _config.risk.stop_loss_pct,
        "min_edge_pct": _config.strategy.min_edge_pct,
        "min_liquidity": _config.strategy.min_liquidity_usdc,
        "rebalance_interval": _config.strategy.rebalance_interval_seconds,
        "confidence_threshold": _config.strategy.confidence_threshold,
    }


# ── Entry point ───────────────────────────────────────────────────────

def create_app() -> Flask:
    """Application factory."""
    # Attach web log handler to capture polybot logs
    web_handler = WebLogHandler()
    web_handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
    logging.getLogger("polybot").addHandler(web_handler)
    logging.getLogger("polybot").setLevel(logging.INFO)

    _add_log("INFO", "PolyBot Web Dashboard initialized")
    return app


def main():
    """Run the web server."""
    import sys

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    application = create_app()
    print(f"PolyBot Dashboard running at http://localhost:{port}")
    application.run(host="0.0.0.0", port=port, debug=False)


if __name__ == "__main__":
    main()
