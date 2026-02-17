/* PolyBot Web Dashboard - Frontend Logic */

const API = {
    status: "/api/status",
    start: "/api/start",
    stop: "/api/stop",
    scan: "/api/scan",
    logs: "/api/logs",
    config: "/api/config",
};

let pollInterval = null;
let isRunning = false;

/* ── Initialization ────────────────────────────────────────── */

document.addEventListener("DOMContentLoaded", () => {
    fetchStatus();
    fetchLogs();
    // Poll every 3 seconds
    pollInterval = setInterval(() => {
        fetchStatus();
        fetchLogs();
    }, 3000);
});

/* ── API Calls ─────────────────────────────────────────────── */

async function fetchStatus() {
    try {
        const resp = await fetch(API.status);
        const data = await resp.json();
        updateDashboard(data);
    } catch (err) {
        console.error("Failed to fetch status:", err);
    }
}

async function fetchLogs() {
    try {
        const resp = await fetch(API.logs);
        const data = await resp.json();
        updateLogs(data.logs);
    } catch (err) {
        console.error("Failed to fetch logs:", err);
    }
}

async function startBot() {
    const btn = document.getElementById("btn-start");
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>Starting...';

    try {
        const resp = await fetch(API.start, { method: "POST" });
        const data = await resp.json();
        if (!resp.ok) {
            alert("Failed to start: " + (data.error || "Unknown error"));
        }
    } catch (err) {
        alert("Network error: " + err.message);
    }

    btn.innerHTML = "Start Bot";
    setTimeout(fetchStatus, 500);
}

async function stopBot() {
    const btn = document.getElementById("btn-stop");
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>Stopping...';

    try {
        const resp = await fetch(API.stop, { method: "POST" });
        const data = await resp.json();
        if (!resp.ok) {
            alert("Failed to stop: " + (data.error || "Unknown error"));
        }
    } catch (err) {
        alert("Network error: " + err.message);
    }

    btn.innerHTML = "Stop Bot";
    setTimeout(fetchStatus, 500);
}

async function runScan() {
    const btn = document.getElementById("btn-scan");
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>Scanning...';

    const statusBadge = document.getElementById("bot-status");
    statusBadge.className = "status-badge status-scanning";
    statusBadge.textContent = "Scanning";

    try {
        const resp = await fetch(API.scan, { method: "POST" });
        const data = await resp.json();

        if (resp.ok) {
            updateMarkets(data.markets || []);
            updateSignals(data.signals || []);
        } else {
            alert("Scan failed: " + (data.error || "Unknown error"));
        }
    } catch (err) {
        alert("Network error: " + err.message);
    }

    btn.disabled = false;
    btn.innerHTML = "Scan Markets";
    fetchStatus();
    fetchLogs();
}

/* ── Dashboard Updates ─────────────────────────────────────── */

function updateDashboard(data) {
    isRunning = data.running || false;

    // Status badge
    const badge = document.getElementById("bot-status");
    if (isRunning) {
        badge.className = "status-badge status-running";
        badge.textContent = "Running";
    } else {
        badge.className = "status-badge status-stopped";
        badge.textContent = "Stopped";
    }

    // Buttons
    document.getElementById("btn-start").disabled = isRunning;
    document.getElementById("btn-stop").disabled = !isRunning;

    // Stats
    document.getElementById("stat-cycle").textContent = data.cycle || 0;

    // Config
    if (data.config) {
        const c = data.config;
        setText("cfg-max-pos", "$" + fmt(c.max_position_size));
        setText("cfg-max-exp", "$" + fmt(c.max_total_exposure));
        setText("cfg-max-loss", "$" + fmt(c.max_daily_loss));
        setText("cfg-sl", c.stop_loss_pct + "%");
        setText("cfg-edge", c.min_edge_pct + "%");
        setText("cfg-liq", "$" + fmt(c.min_liquidity));
        setText("cfg-interval", c.rebalance_interval + "s");
        setText("cfg-conf", c.confidence_threshold);
    }

    // Risk & Portfolio
    if (data.risk) {
        const r = data.risk;
        setText("stat-positions", data.portfolio ? data.portfolio.num_positions : 0);
        setStatValue("stat-exposure", "$" + fmt(r.total_exposure), r.total_exposure);
        setStatValue("stat-daily-pnl", "$" + fmt(r.daily_pnl), r.daily_pnl);
        setStatValue("stat-unrealized", "$" + fmt(r.unrealized_pnl), r.unrealized_pnl);
        setText("stat-trades", r.trades_today);
        setText("stat-winrate", Math.round(r.win_rate * 100) + "%");
    }

    // Positions
    if (data.portfolio && data.portfolio.positions) {
        updatePositions(data.portfolio.positions);
    }

    // Timestamp
    document.getElementById("last-update").textContent =
        "Last update: " + new Date().toLocaleTimeString();
}

function updatePositions(positions) {
    const tbody = document.getElementById("positions-body");
    if (!positions.length) {
        tbody.innerHTML = '<tr class="empty-row"><td colspan="7">No open positions</td></tr>';
        return;
    }

    tbody.innerHTML = positions.map(p => `
        <tr>
            <td title="${esc(p.question)}">${esc(p.question)}</td>
            <td><span class="tag tag-${p.outcome.toLowerCase()}">${esc(p.outcome)}</span></td>
            <td>${fmt(p.size)}</td>
            <td>${p.avg_price.toFixed(4)}</td>
            <td>${p.current_price.toFixed(4)}</td>
            <td class="${p.pnl >= 0 ? 'positive' : 'negative'}">$${fmt(p.pnl)}</td>
            <td class="${p.pnl_pct >= 0 ? 'positive' : 'negative'}">${p.pnl_pct.toFixed(1)}%</td>
        </tr>
    `).join("");
}

function updateSignals(signals) {
    const tbody = document.getElementById("signals-body");
    if (!signals.length) {
        tbody.innerHTML = '<tr class="empty-row"><td colspan="8">No signals found</td></tr>';
        return;
    }

    tbody.innerHTML = signals.map(s => `
        <tr>
            <td title="${esc(s.question)}">${esc(s.question)}</td>
            <td><span class="tag tag-${s.type}">${esc(s.type)}</span></td>
            <td class="side-${s.side.toLowerCase()}">${s.side}</td>
            <td>${s.price.toFixed(4)}</td>
            <td>${s.edge_pct.toFixed(2)}%</td>
            <td>${s.confidence.toFixed(1)}%</td>
            <td>$${fmt(s.suggested_size)}</td>
            <td title="${esc(s.reason)}">${esc(s.reason)}</td>
        </tr>
    `).join("");
}

function updateMarkets(markets) {
    const tbody = document.getElementById("markets-body");
    if (!markets.length) {
        tbody.innerHTML = '<tr class="empty-row"><td colspan="8">No markets found</td></tr>';
        return;
    }

    tbody.innerHTML = markets.map(m => `
        <tr>
            <td title="${esc(m.question)}">${esc(m.question.substring(0, 60))}</td>
            <td>${esc(m.category || "—")}</td>
            <td>$${fmtK(m.volume)}</td>
            <td>$${fmtK(m.liquidity)}</td>
            <td>${m.yes_mid.toFixed(4)}</td>
            <td>${m.no_mid.toFixed(4)}</td>
            <td>${m.yes_spread.toFixed(4)}</td>
            <td class="${m.mispriced ? 'mispriced-yes' : 'mispriced-no'}">${m.mispriced ? "YES" : "no"}</td>
        </tr>
    `).join("");
}

function updateLogs(logs) {
    const container = document.getElementById("log-container");
    if (!logs || !logs.length) return;

    container.innerHTML = logs.map(l => {
        const cls = l.level === "ERROR" ? "log-error" :
                    l.level === "WARNING" ? "log-warning" : "log-info";
        return `<div class="log-entry ${cls}"><span class="log-time">${esc(l.time)}</span>${esc(l.message)}</div>`;
    }).join("");

    // Auto-scroll to bottom
    container.scrollTop = container.scrollHeight;
}

/* ── Helpers ────────────────────────────────────────────────── */

function setText(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
}

function setStatValue(id, text, value) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
    el.className = "stat-value" + (value > 0 ? " positive" : value < 0 ? " negative" : "");
}

function fmt(n) {
    if (n === undefined || n === null) return "0.00";
    return Number(n).toFixed(2);
}

function fmtK(n) {
    if (!n) return "0";
    if (n >= 1000000) return (n / 1000000).toFixed(1) + "M";
    if (n >= 1000) return (n / 1000).toFixed(1) + "K";
    return Number(n).toFixed(0);
}

function esc(str) {
    if (!str) return "";
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}
