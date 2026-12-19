import os, json, time, uuid, base64, datetime, requests
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding

RPC_URL = os.getenv("SOLANA_RPC_URL", "").strip() or ("https://api.mainnet-beta." + "solana.com")
API_KEY = os.getenv("MAINNET_API_KEY", "").strip()
SECRET_HEX = os.getenv("ENTITY_SECRET", "").strip()
TG_TOKEN = os.getenv("TG_TOKEN", "").strip()
TG_CHAT = os.getenv("TG_CHAT_ID", "").strip()
MODE = os.getenv("MODE", "REPORT_ONLY").strip()

AGENT_ADDR = "Hsp3PxzntoPnxCGS8S5RNYgndjGSLrL8nzaCCyaQzg5a"
BODY_WALLET = "Bh1yWaDwmkfwz3puLwjqdDESo6Gb9DpxVnW835Qxe7fr"
SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

DEX_API = "https://api." + "https://dexscreener.com"
JUP_PRICE = "https://api." + "jup.ag/price/v2"
JUP_SWAP = "https://lite-api." + "jup.ag/swap/v1"
CIRCLE_BASE = "https://api." + "circle.com"
TG_BASE = "https://api." + "telegram.org"
SCAN_ACC = "https://" + "solscan.io/account/" + AGENT_ADDR
SCAN_TX = "https://" + "solscan.io/tx/"

def send_tg(text):
    if TG_TOKEN and TG_CHAT:
        try:
            tok = TG_TOKEN.split("/bot")[-1].lstrip("/")
            requests.post(f"{TG_BASE}/bot{tok}/sendMessage", json={"chat_id": TG_CHAT, "text": text}, timeout=10)
        except Exception as e:
            print("TG warn:", e)

def get_holdings(owner):
    holdings = {}
    for prog in ["TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"]:
        try:
            r = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "getTokenAccountsByOwner", "params": [owner, {"programId": prog}, {"encoding": "jsonParsed"}]}, timeout=15).json()
            for item in r.get("result", {}).get("value", []):
                info = item["account"]["data"]["parsed"]["info"]
                mint = info["mint"]
                raw_amt = int(info["tokenAmount"]["amount"] or 0)
                ui_amt = float(info["tokenAmount"]["uiAmount"] or 0)
                if mint not in (SOL_MINT, USDC_MINT) and ui_amt > 0:
                    holdings[mint] = {"ui": ui_amt, "raw": raw_amt}
        except Exception as e:
            print(f"RPC warn {owner}: {e}")
    return holdings

def fetch_market_data(mints):
    prices = {}
    symbols = {}
    # 1. DexScreener batch lookup (30 tokens per call, supports Pump.fun & Raydium)
    for i in range(0, len(mints), 30):
        chunk = ",".join(mints[i:i + 30])
        try:
            res = requests.get(f"{DEX_API}/{chunk}", timeout=15)
            if res.status_code == 200 and isinstance(res.json(), list):
                for pair in res.json():
                    base = pair.get("baseToken", {})
                    m = base.get("address")
                    p_usd = float(pair.get("priceUsd") or 0)
                    sym = base.get("symbol", "")
                    if m and p_usd > 0:
                        if m not in prices:
                            prices[m] = p_usd
                        if sym and m not in symbols:
                            symbols[m] = sym
        except Exception as e:
            print("DexScreener warn:", e)
        time.sleep(0.3)

    # 2. Jupiter Price v2 fallback for any remaining tokens
    missing = [m for m in mints if m not in prices]
    for i in range(0, len(missing), 50):
        chunk = ",".join(missing[i:i + 50])
        try:
            r = requests.get(f"{JUP_PRICE}?ids={chunk}", timeout=12).json()
            for m, pdata in r.get("data", {}).items():
                if pdata and pdata.get("price"):
                    prices[m] = float(pdata["price"])
        except Exception as e:
            print("Jupiter price warn:", e)
    return prices, symbols

def sell_wing_to_sol(mint, raw_amount, wallet_id, cipher_fn, headers):
    q = requests.get(f"{JUP_SWAP}/quote?inputMint={mint}&outputMint={SOL_MINT}&amount={raw_amount}&slippageBps=500", timeout=15)
    if q.status_code != 200:
        return None
    s = requests.post(f"{JUP_SWAP}/swap", json={"quoteResponse": q.json(), "userPublicKey": AGENT_ADDR, "wrapAndUnwrapSol": True, "dynamicComputeUnitLimit": True, "prioritizationFeeLamports": "auto"}, timeout=15)
    if s.status_code != 200:
        return None
    raw_tx = s.json()["swapTransaction"]
    c = requests.post(f"{CIRCLE_BASE}/v1/w3s/developer/sign/transaction", json={"idempotencyKey": str(uuid.uuid4()), "entitySecretCiphertext": cipher_fn(), "walletId": wallet_id, "rawTransaction": raw_tx}, headers=headers, timeout=20)
    if c.status_code not in (200, 201):
        return None
    signed = c.json().get("data", {}).get("signedTransaction")
    res = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "sendTransaction", "params": [signed, {"encoding": "base64", "skipPreflight": False, "maxRetries": 3}]}, timeout=20).json()
    return res.get("result")

def main():
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sol_res = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [AGENT_ADDR]}, timeout=15).json()
    sol_bal = sol_res.get("result", {}).get("value", 0) / 1e9

    body_set = set(get_holdings(BODY_WALLET).keys())
    agent_holdings = get_holdings(AGENT_ADDR)
    all_mints = list(agent_holdings.keys())
    prices, symbols = fetch_market_data(all_mints + [SOL_MINT])
    sol_price = prices.get(SOL_MINT, 0.0)

    body_val, wings_val = 0.0, 0.0
    scored_wings = []
    for m, info in agent_holdings.items():
        usd = info["ui"] * prices.get(m, 0.0)
        label = symbols.get(m) or f"{m[:5]}..{m[-4:]}"
        if m in body_set:
            body_val += usd
        else:
            wings_val += usd
            scored_wings.append((usd, label, m, info["raw"]))

    scored_wings.sort(reverse=True)
    total_usd = sol_bal * sol_price + body_val + wings_val

    top_lines = []
    for rank, (usd, label, _, _) in enumerate(scored_wings[:3], 1):
        top_lines.append(f"#{rank} `${label}` (~${usd:.2f})")
    top_str = " | ".join(top_lines) if top_lines else "Indexing liquidity"

    rebalance_logs = []
    if MODE == "REBALANCE" and API_KEY and SECRET_HEX:
        headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json", "Accept": "application/json"}
        pk_pem = requests.get(f"{CIRCLE_BASE}/v1/w3s/config/entity/publicKey", headers=headers, timeout=15).json()["data"]["publicKey"]
        pub_key = serialization.load_pem_public_key(pk_pem.encode("utf-8"))
        sec_bytes = bytes.fromhex(SECRET_HEX)
        cipher_fn = lambda: base64.b64encode(pub_key.encrypt(sec_bytes, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode("utf-8")
        w_list = requests.get(f"{CIRCLE_BASE}/v1/w3s/wallets", headers=headers, timeout=15).json().get("data", {}).get("wallets", [])
        sol_w = [w for w in w_list if w.get("address") == AGENT_ADDR]
        if sol_w:
            wid = sol_w[0]["id"]
            for usd, label, m, raw_amt in scored_wings:
                if usd >= 1.50 and raw_amt > 10:
                    tx = sell_wing_to_sol(m, raw_amt // 2, wid, cipher_fn, headers)
                    if tx:
                        rebalance_logs.append(f"Harvested 50% of ${label} -> {SCAN_TX}{tx}")
                        time.sleep(3)

    status_md = f"""# AMRITA-MIR — Live Mainnet Swarm Telemetry

*Last Autonomous Sync:* **{now_utc}**

| Metric | Live Mainnet Value |
| :--- | :--- |
| **Executor Node** | [`{AGENT_ADDR}`]({SCAN_ACC}) |
| **Active Token Nodes** | **{len(all_mints)}** (`{len(body_set)}` Body Core + `{max(0, len(all_mints) - len(body_set))}` Wings) |
| **SOL Gas Reserve** | **{sol_bal:.4f} SOL** (~${sol_bal * sol_price:.2f}) |
| **Body Core Value** | **~${body_val:.2f} USDC** |
| **Wings Swarm Value** | **~${wings_val:.2f} USDC** |
| **Total Portfolio Value** | **~${total_usd:.2f} USDC** |
| **Top 3 Wing Leaders** | {top_str} |
| **Execution Mode** | `{MODE}` |

> *Updated automatically via GitHub Actions, Circle Mainnet API & DexScreener Market Engine.*
"""
    with open("STATUS.md", "w", encoding="utf-8") as f:
        f.write(status_md)

    tg_msg = (
        f"AMRITA SWARM INTELLIGENCE REPORT\n"
        f"Time: {now_utc}\n"
        f"Active Nodes: {len(all_mints)} tokens\n"
        f"Gas Reserve: {sol_bal:.4f} SOL (~${sol_bal * sol_price:.2f})\n"
        f"Total Portfolio: ~${total_usd:.2f}\n"
        f"Top Wings: {top_str.replace('`', '')}\n"
        f"STATUS.md updated in GitHub!"
    )
    if rebalance_logs:
        tg_msg += "\nRebalance:\n" + "\n".join(rebalance_logs)

    print(tg_msg)
    send_tg(tg_msg)

if __name__ == "__main__":
    main()
