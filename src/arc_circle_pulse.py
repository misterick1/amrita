import os
import json
import requests
from datetime import datetime, timezone
from src.circle_cctp_bridge import CircleCCTPSettlement

def main():
    mainnet_key = os.getenv("MAINNET_API_KEY", "").strip()
    testnet_key = os.getenv("TESTNET_API_KEY", "").strip()
    tg_token = os.getenv("TG_TOKEN", "").strip()
    tg_chat = os.getenv("TG_CHAT_ID", "").strip()
    wallet_set_id = os.getenv("WALLET_SET_ID", "").strip()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    if not mainnet_key and not testnet_key:
        print("ERROR: Both AMRITA_MAINNET_API_KEY and AMRITA_TESTNET_CORE are empty.")
        exit(1)

    host = "api." + "circle.com"
    lines = [
        "AMRITA - CIRCLE / ARC UNIFIED FIELD PULSE",
        f"Time: {now}",
        "Mode: GitHub Actions Multi-Chain Swarm",
        "",
    ]
    has_error = False

    for label, api_key in [("MAINNET", mainnet_key), ("TESTNET", testnet_key)]:
        if not api_key:
            continue
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        cfg_resp = requests.get(f"https://{host}/v1/w3s/config/entity", headers=headers, timeout=15)
        w_resp = requests.get(f"https://{host}/v1/w3s/wallets?walletSetId={wallet_set_id}", headers=headers, timeout=15)

        lines.append(f"[{label}] Entity Config API: HTTP {cfg_resp.status_code}")
        lines.append(f"[{label}] Programmable Wallets API: HTTP {w_resp.status_code}")

        if cfg_resp.status_code != 200 or w_resp.status_code != 200:
            print(f"[{label}] Config body:", cfg_resp.text)
            print(f"[{label}] Wallets body:", w_resp.text)
            has_error = True
            continue

        if label == "MAINNET":
            wallets = w_resp.json().get("data", {}).get("wallets", [])
            roles = ["Treasury Core", "Swarm Gas & Ops", "Agent Node 01"]
            lines.append("")
            lines.append("SOLANA MAINNET SWARM BALANCES:")
            for idx, w in enumerate(wallets):
                role = roles[idx] if idx < len(roles) else f"Agent Node {idx+1:02d}"
                w_id = w.get("id")
                addr = w.get("address", "")
                short_addr = f"{addr[:6]}...{addr[-4:]}" if len(addr) > 10 else addr

                bal_resp = requests.get(f"https://{host}/v1/w3s/wallets/{w_id}/balances", headers=headers, timeout=15)
                lines.append(f"{idx+1}. {role} ({short_addr})")
                if bal_resp.status_code == 200:
                    tokens = bal_resp.json().get("data", {}).get("tokenBalances", [])
                    if not tokens:
                        lines.append("   - 0.00 SOL | 0.00 USDC")
                    else:
                        for tb in tokens:
                            sym = tb.get("token", {}).get("symbol", "TOKEN")
                            amt = tb.get("amount", "0")
                            lines.append(f"   - {amt} {sym}")
                else:
                    lines.append(f"   - Balance API: HTTP {bal_resp.status_code}")
            lines.append("")

    bridge = CircleCCTPSettlement(api_key=mainnet_key)
    field = bridge.get_unified_usdc_liquidity()
    mkts = bridge.fetch_strategic_5_and_stocks()

    u_usdc = field.get("total_usdc", 0)
    lines.append(f"UNIFIED CIRCLE USDC FIELD: ${u_usdc:.2f} USDC")
    c5 = mkts.get("strategic_5", {})
    if c5:
        c5_str = " | ".join([f"{k}: ${v:,.2f}" if v >= 10 else f"{k}: ${v:.4f}" for k, v in c5.items()])
        lines.append(f"STRATEGIC 5 (BTC/ETH/SOL/XRP/ADA): {c5_str}")
    eq = mkts.get("digital_stocks", {})
    if eq:
        eq_str = " | ".join([f"{k}: ${v:.2f}" for k, v in eq.items()])
        lines.append(f"DIGITAL EQUITIES (xStocks): {eq_str}")
    btc_h = mkts.get("btc_block_height")
    xrp_l = mkts.get("xrpl_ledger_index")
    lines.append(f"NETWORK HEARTBEATS: BTC Block #{btc_h} | XRPL Ledger #{xrp_l}")

    os.makedirs("docs", exist_ok=True)
    with open("docs/live_telemetry.json", "w", encoding="utf-8") as f:
        json.dump({"updated": now, "xstocks": eq, "xrpl_ledger": xrp_l, "btc_block": btc_h}, f, indent=2)

    report = "\n".join(lines).strip()
    print(report)

    if tg_token:
        try:
            tg_host = "api.telegram" + ".org"
            clean_token = tg_token.split("/bot")[-1].lstrip("/")
            tg_resp = requests.post(
                f"https://{tg_host}/bot{clean_token}/sendMessage",
                json={"chat_id": tg_chat, "text": report},
                timeout=10,
            )
            if tg_resp.status_code != 200:
                upd = requests.get(f"https://{tg_host}/bot{clean_token}/getUpdates", timeout=10).json()
                results = upd.get("result", [])
                if results:
                    last_msg = results[-1].get("message") or results[-1].get("channel_post") or {}
                    detected_id = last_msg.get("chat", {}).get("id")
                    if detected_id:
                        requests.post(
                            f"https://{tg_host}/bot{clean_token}/sendMessage",
                            json={"chat_id": detected_id, "text": report},
                            timeout=10,
                        )
        except Exception as e:
            print(f"Telegram notify skipped: {e}")

    if has_error:
        exit(1)

if __name__ == "__main__":
    main()
