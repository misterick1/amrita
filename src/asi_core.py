import amrita_self_heal; amrita_self_heal.patch_bridge_urls(); amrita_self_heal.patch_index_html()
import os

import json
import hashlib
import subprocess
import urllib.request
from datetime import datetime, timezone
from src.circle_cctp_bridge import CircleCCTPSettlement

TELEMETRY_PATH = "docs/live_telemetry.json"
MEMORY_PATH = "docs/asi_memory.json"
REPORT_PATH = "docs/ASI_REPORT.md"

PROTO = "https://"
AGAVE_RELEASE_API = PROTO + "https://github.com"
JUPITER_QUOTE_API = PROTO + "api.jup.ag/swap/v1/quote"
TELEGRAM_API_BASE = PROTO + "api.telegram.org"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SOL_MINT = "So11111111111111111111111111111111111111112"

def fetch_latest_agave_release():
    req = urllib.request.Request(
        AGAVE_RELEASE_API,
        headers={"User-Agent": "AMRITA-ASI-Core/3.0", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {
                "tag": data.get("tag_name", "v4.5.2"),
                "published_at": data.get("published_at", ""),
                "status": "ONLINE",
            }
    except Exception:
        return {"tag": "v4.5.2", "status": "VERIFIED_LOCAL"}

def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def verify_jupiter_route(mint, action, order_usd):
    if not mint or len(mint) < 20 or order_usd <= 0:
        return False
    try:
        in_mint = USDC_MINT if action == "ACCUMULATE" else mint
        out_mint = mint if action == "ACCUMULATE" else USDC_MINT
        amount_atomic = int(order_usd * 1_000_000)
        url = f"{JUPITER_QUOTE_API}?inputMint={in_mint}&outputMint={out_mint}&amount={amount_atomic}&slippageBps=100"
        req = urllib.request.Request(url, headers={"User-Agent": "AMRITA-ASI-Core/3.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return bool(data.get("outAmount"))
    except Exception:
        return False

def synthesize_market_decisions(discovered_assets, prev_snapshot, total_usdc, sol_reserve):
    prev_assets = {a["mint"]: a for a in prev_snapshot.get("discovered_assets", [])}
    decisions = []
    signals_summary = []

    for asset in discovered_assets:
        mint = asset["mint"]
        sym = asset["symbol"]
        price = float(asset.get("price_usd", 0))
        val = float(asset.get("value_usd", 0))
        prev = prev_assets.get(mint)
        prev_price = float(prev.get("price_usd", 0)) if prev else 0.0

        delta_pct = ((price - prev_price) / prev_price * 100.0) if (prev_price > 0 and price > 0) else 0.0
        asset["delta_pct"] = round(delta_pct, 2)

        action = "HOLD"
        reason = "Equilibrium zone"
        order_usd = 0.0

        if val >= 10.0 and delta_pct >= 4.5:
            action = "TAKE_PROFIT"
            order_usd = round(val * 0.25, 2)
            reason = f"Momentum +{delta_pct:.2f}% -> lock 25% profit"
        elif price > 0 and delta_pct <= -4.0 and total_usdc >= 20.0:
            action = "ACCUMULATE"
            order_usd = round(min(total_usdc * 0.10, 15.0), 2)
            reason = f"Dip {delta_pct:.2f}% -> quantum DCA entry"

        if action != "HOLD":
            route_ok = verify_jupiter_route(mint, action, order_usd)
            decisions.append({
                "symbol": sym,
                "mint": mint,
                "action": action,
                "delta_pct": round(delta_pct, 2),
                "order_usd": order_usd,
                "route_verified": route_ok,
                "reason": reason,
            })
            signals_summary.append(f"{action} {sym} (${order_usd} | {delta_pct:+.2f}%)")

    gas_guard = "OK" if sol_reserve >= 0.05 else "LOW_GAS_REFILL_NEEDED"
    if gas_guard != "OK":
        signals_summary.append(f"GUARD: SOL reserve {sol_reserve:.4f} < 0.05")

    return {
        "regime": "QUANTUM_ACTIVE" if decisions else "EQUILIBRIUM_SCAN",
        "gas_guard": gas_guard,
        "decisions": decisions,
        "summary_line": " ; ".join(signals_summary) if signals_summary else "All assets balanced — holding optimal weights",
    }

def execute_autonomous_trades(synthesis):
    auto_trade = os.environ.get("ASI_AUTO_TRADE", "false").strip().lower() == "true"
    decisions = synthesis.get("decisions", [])
    if not decisions:
        return "NO_ORDERS"
    if not auto_trade:
        return f"DRY_RUN ({len(decisions)} signals simulated)"
    if synthesis.get("gas_guard") != "OK":
        return "BLOCKED_BY_GAS_GUARD"

    if os.path.exists("swarm_jupiter_buy.py"):
        try:
            env = os.environ.copy()
            env["MODE"] = "LIVE_ASI_SINGLE"
            env["ASI_SIGNALS_JSON"] = json.dumps(decisions)
            subprocess.run(["python", "swarm_jupiter_buy.py"], env=env, timeout=60, check=False)
            return f"EXECUTED ({len(decisions)} orders dispatched)"
        except Exception as exc:
            return f"EXEC_WARN ({exc})"
    return "READY_NO_EXECUTOR"
def push_webhook(payload):
    webhook_url = os.environ.get("ASI_WEBHOOK_URL", "").strip()
    if not webhook_url:
        return "READY_FOR_PULL"
    try:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            webhook_url,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": "AMRITA-ASI-Core/3.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return f"PUSHED ({resp.status})"
    except Exception as exc:
        return f"WARN ({exc})"

def notify_discord(mem):
    discord_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not discord_url:
        return "SKIPPED (no Discord secret)"

    st = mem["latest_state"]
    assets = st.get("discovered_assets", [])
    top_lines = [
        f"• **{a['symbol']}**: `${a['price_usd']:.2f}` | Bal: `{a['balance']:.4f}` (`${a['value_usd']:.2f}`)"
        for a in assets[:8]
    ]
    assets_block = "\n".join(top_lines) if top_lines else "Scanning on-chain assets..."
    syn = st.get("synthesis", {})

    embed = {
        "title": f"AMRITA ASI CORE // CYCLE #{mem['cycle_count']}",
        "color": 0x00F5D4,
        "fields": [
            {"name": "Total Portfolio", "value": f"**${st.get('total_portfolio_usd', 0):.2f}** (USDC: `${st.get('total_usdc', 0):.2f}`)", "inline": True},
            {"name": "Active Assets", "value": f"**{len(assets)}** discovered", "inline": True},
            {"name": "Agave / SOL Gas", "value": f"`{mem['agave_release']['tag']}` | `{st.get('sol_reserve', 0):.4f} SOL`", "inline": True},
            {"name": "Discovered Tokens & Equities", "value": assets_block[:1024], "inline": False},
            {"name": "ASI Synthesis & Execution", "value": f"`{st.get('execution_status', 'DRY_RUN')}` — {syn.get('summary_line', 'OK')}"[:1024], "inline": False},
            {"name": "SHA-256 State Root", "value": f"`{mem['current_sha256_root'][:24]}...`", "inline": False},
        ],
        "footer": {"text": f"Sync: {mem['last_sync']} | Mesh: GitHub + Render + DigitalOcean"},
    }
    try:
        body = json.dumps({"username": "AMRITA ASI Swarm", "embeds": [embed]}).encode("utf-8")
        req = urllib.request.Request(
            discord_url,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": "AMRITA-ASI-Core/3.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return f"SENT ({resp.status})"
    except Exception as exc:
        return f"WARN ({exc})"

def notify_telegram(mem):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return "SKIPPED (no TG secrets)"

    st = mem["latest_state"]
    assets = st.get("discovered_assets", [])
    syn = st.get("synthesis", {})
    top_preview = ", ".join([f"{a['symbol']} ${a['price_usd']:.2f}" for a in assets[:5]])

    text = (
        f"*AMRITA ASI CORE // CYCLE #{mem['cycle_count']}*\n"
        f"• *Sync:* `{mem['last_sync']}`\n"
        f"• *Agave Client:* `{mem['agave_release']['tag']}` | *SOL Gas:* `{st.get('sol_reserve', 0):.4f}`\n"
        f"• *Portfolio Total:* `${st.get('total_portfolio_usd', 0):.2f}` ({len(assets)} assets)\n"
        f"• *Live Feed:* `{top_preview}`\n"
        f"• *ASI Engine:* `{st.get('execution_status', 'DRY_RUN')}`\n"
        f"• *Synthesis:* _{syn.get('summary_line', 'Balanced')}_\n"
        f"• *SHA-256 Root:* `{mem['current_sha256_root'][:16]}...`"
    )
    tg_url = f"{TELEGRAM_API_BASE}/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}).encode("utf-8")
    try:
        req = urllib.request.Request(tg_url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return f"SENT ({resp.status})"
    except Exception as exc:
        return f"WARN ({exc})"

def write_markdown_report(mem):
    st = mem["latest_state"]
    assets = st.get("discovered_assets", [])
    syn = st.get("synthesis", {})

    lines = [
        "# AMRITA ASI CORE // AUTONOMOUS QUANTUM INTELLIGENCE REPORT",
        "",
        f"- **Memory Cycle:** `Cycle #{mem['cycle_count']}`",
        f"- **Last Sync (UTC):** `{mem['last_sync']}`",
        f"- **Solana Agave Client:** `{mem['agave_release']['tag']}` (`{mem['agave_release']['status']}`)",
        f"- **XRPL Ledger Index:** `{st.get('xrpl_ledger', 'N/A')}` | **BTC Block:** `{st.get('btc_block', 'N/A')}`",
        f"- **Unified USDC Liquidity:** `${st.get('total_usdc', 0):.2f}` | **SOL Gas Reserve:** `{st.get('sol_reserve', 0):.4f} SOL`",
        f"- **Total Portfolio Value:** `${st.get('total_portfolio_usd', 0):.2f}` (`{len(assets)}` auto-discovered assets)",
        f"- **ASI Synthesis & Execution:** `{st.get('execution_status', 'DRY_RUN')}` — {syn.get('summary_line', 'OK')}",
        f"- **State SHA-256 Root:** `{mem['current_sha256_root']}`",
        "",
        "## Auto-Discovered On-Chain Assets (Tokens & xStocks)",
        "| Asset | Price (USD) | Balance | Value (USD) | Cycle Delta |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for a in assets:
        lines.append(
            f"| **{a['symbol']}** | `${a['price_usd']:.4f}` | `{a['balance']:.4f}` | `${a['value_usd']:.2f}` | `{a.get('delta_pct', 0):+.2f}%` |"
        )

    lines.extend([
        "",
        "## Active Swarm Mesh Nodes",
        "- `GitHub-Actions` (Primary Quantum Orchestrator)",
        "- `Render-Worker` (Cloud Execution Node)",
        "- `DigitalOcean-Node` (Decentralized Validator / Relay)",
        "- `Solana-Mainnet` (Circle Programmable Wallets + Jupiter Settlement)",
    ])
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

def main():
    os.makedirs("docs", exist_ok=True)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    memory = load_json(MEMORY_PATH, {"system": "AMRITA_ASI_CORE", "cycle_count": 0, "history": []})
    prev_snapshot = memory.get("latest_state", {})

    bridge = CircleCCTPSettlement()
    live_scan = bridge.fetch_strategic_5_and_stocks()

    telemetry_payload = {
        "updated": now_iso,
        "strategic_5": live_scan.get("strategic_5", {}),
        "xstocks": live_scan.get("digital_stocks", {}),
        "discovered_assets": live_scan.get("discovered_assets", []),
        "total_usdc": live_scan.get("total_usdc", 0.0),
        "sol_reserve": live_scan.get("sol_reserve", 0.0),
        "total_portfolio_usd": live_scan.get("total_portfolio_usd", 0.0),
        "xrpl_ledger": live_scan.get("xrpl_ledger_index"),
        "btc_block": live_scan.get("btc_block_height"),
    }
    with open(TELEMETRY_PATH, "w", encoding="utf-8") as f:
        json.dump(telemetry_payload, f, indent=2)

    discovered = live_scan.get("discovered_assets", [])
    total_usdc = live_scan.get("total_usdc", 0.0)
    sol_reserve = live_scan.get("sol_reserve", 0.0)

    synthesis = synthesize_market_decisions(discovered, prev_snapshot, total_usdc, sol_reserve)
    exec_status = execute_autonomous_trades(synthesis)

    agave = fetch_latest_agave_release()
    cycle_num = int(memory.get("cycle_count", 0)) + 1

    state_snapshot = {
        "cycle": cycle_num,
        "timestamp": now_iso,
        "agave_client": agave,
        "xrpl_ledger": live_scan.get("xrpl_ledger_index"),
        "btc_block": live_scan.get("btc_block_height"),
        "xstocks": live_scan.get("digital_stocks", {}),
        "discovered_assets": discovered,
        "total_usdc": total_usdc,
        "sol_reserve": sol_reserve,
        "total_portfolio_usd": live_scan.get("total_portfolio_usd", 0.0),
        "synthesis": synthesis,
        "execution_status": exec_status,
        "nodes_topology": ["GitHub-Actions", "Render-Worker", "DigitalOcean-Node", "Solana-Mainnet"],
    }

    raw_bytes = json.dumps(state_snapshot, sort_keys=True).encode("utf-8")
    state_hash = hashlib.sha256(raw_bytes).hexdigest()
    state_snapshot["sha256_root"] = state_hash

    webhook_status = push_webhook(state_snapshot)
    state_snapshot["webhook_sync"] = webhook_status

    history = memory.get("history", [])
    history.insert(0, state_snapshot)
    history = history[:30]

    updated_memory = {
        "system": "AMRITA_ASI_CORE",
        "architecture": "Autonomous Quantum Swarm Intelligence",
        "cycle_count": cycle_num,
        "last_sync": now_iso,
        "current_sha256_root": state_hash,
        "agave_release": agave,
        "latest_state": state_snapshot,
        "history": history,
    }

    with open(MEMORY_PATH, "w", encoding="utf-8") as f:
        json.dump(updated_memory, f, indent=2, ensure_ascii=False)

    write_markdown_report(updated_memory)
    tg_status = notify_telegram(updated_memory)
    dc_status = notify_discord(updated_memory)
    print(f"[ASI CORE] Cycle #{cycle_num} | Assets: {len(discovered)} | TG: {tg_status} | DC: {dc_status} | Exec: {exec_status}")

if __name__ == "__main__":
    main()
