import os, json, time, uuid, base64, datetime, requests
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding

RPC_URL = os.getenv("SOLANA_RPC_URL", "").strip() or "https://solana.com"
API_KEY = os.getenv("MAINNET_API_KEY", "").strip()
SECRET_HEX = os.getenv("ENTITY_SECRET", "").strip()
TG_TOKEN = os.getenv("TG_TOKEN", "").strip()
TG_CHAT = os.getenv("TG_CHAT_ID", "").strip()
MODE = os.getenv("MODE", "REPORT_ONLY").strip() or "REPORT_ONLY"

AGENT_ADDR = "Hqg9PzcntoPnacG585RNVgndjG5LrL3nzaCCyaQzg5a"
BODY_WALLET = "8HiyHwAmkfmzJpuLacqB3Eeb6bD3PoVhN8535Qxe7fr"
SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

DEX_API = "https://dexscreener.com"
JUP_PRICE = "https://jup.ag"
JUP_SWAP = "https://jup.ag"
CIRCLE_BASE = "https://circle.com"
TG_BASE = "https://telegram.org"
SCAN_ACC = f"https://solscan.io{AGENT_ADDR}"
SCAN_TX = "https://solscan.io"

TOKEN_PROGRAMS = [
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",  # Classic SPL Token
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",  # Token-2022 (pump.fun / RWA / xStocks)
]


def send_tg(text):
    if TG_TOKEN and TG_CHAT:
        try:
            tok = TG_TOKEN.split("/bot")[-1].lstrip("/")
            requests.post(f"{TG_BASE}/bot{tok}/sendMessage", json={"chat_id": TG_CHAT, "text": text}, timeout=10)
        except Exception as e:
            print("TG warn:", e)


def get_holdings(owner):
    holdings = {}
    for prog in TOKEN_PROGRAMS:
        for attempt in range(3):
            try:
                payload = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "getTokenAccountsByOwner",
                    "params": [owner, {"programId": prog}, {"encoding": "jsonParsed"}],
                }
                res = requests.post(RPC_URL, json=payload, timeout=20)
                if res.status_code == 429:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                r = res.json()
                if "error" in r:
                    print(f"RPC error ({owner[:6]} / {prog[:6]}):", r["error"])
                    time.sleep(1.0)
                    continue
                for item in r.get("result", {}).get("value", []):
                    info = item["account"]["data"]["parsed"]["info"]
                    mint = info["mint"]
                    raw_amt = int(info["tokenAmount"]["amount"] or 0)
                    ui_amt = float(info["tokenAmount"]["uiAmount"] or 0)
                    if mint != SOL_MINT and (ui_amt > 0 or raw_amt > 0):
                        if mint in holdings:
                            holdings[mint]["ui"] += ui_amt
                            holdings[mint]["raw"] += raw_amt
                        else:
                            holdings[mint] = {"ui": ui_amt, "raw": raw_amt}
                break
            except Exception as e:
                print(f"RPC warn ({owner[:6]} / {prog[:6]}):", e)
                time.sleep(1.0)
        time.sleep(0.4)
    return holdings


def fetch_market_data(mints):
    prices = {USDC_MINT: 1.0}
    symbols = {SOL_MINT: "SOL", USDC_MINT: "USDC"}

    unique_mints = list(dict.fromkeys(mints))

    # 1. DexScreener batch lookup (30 tokens per call, supports Pump.fun, Raydium & Token-2022)
    for i in range(0, len(unique_mints), 30):
        chunk = ",".join(unique_mints[i : i + 30])
        try:
            res = requests.get(f"{DEX_API}/{chunk}", timeout=15)
            if res.status_code == 200:
                data = res.json()
                pairs = data if isinstance(data, list) else data.get("pairs", [])
                for pair in pairs or []:
                    base = pair.get("baseToken", {})
                    m = base.get("address")
                    p_usd = float(pair.get("priceUsd") or 0)
                    sym = base.get("symbol", "")
                    if m and p_usd > 0:
                        if m not in prices:
                            prices[m] = p_usd
                        if sym and m not in symbols:
                            symbols[m] = sym
            else:
                print(f"DexScreener HTTP {res.status_code}")
        except Exception as e:
            print("DexScreener warn:", e)
        time.sleep(0.35)

    # 2. Jupiter Price v2 fallback for any remaining tokens (including SOL & xStocks)
    missing = [m for m in unique_mints if m not in prices]
    for i in range(0, len(missing), 50):
        chunk = ",".join(missing[i : i + 50])
        try:
            res = requests.get(f"{JUP_PRICE}?ids={chunk}", timeout=12)
            if res.status_code == 200:
                r = res.json()
                for m, pdata in (r.get("data") or {}).items():
                    if pdata and pdata.get("price"):
                        prices[m] = float(pdata["price"])
        except Exception as e:
            print("Jupiter price warn:", e)

    # 3. Direct Jupiter Quote fallback for SOL price if still missing
    if SOL_MINT not in prices or prices[SOL_MINT] <= 0:
        try:
            q = requests.get(
                f"{JUP_SWAP}/quote?inputMint={SOL_MINT}&outputMint={USDC_MINT}&amount=1000000000&slippageBps=50",
                timeout=10,
            )
            if q.status_code == 200:
                out_amt = int(q.json().get("outAmount", 0))
                if out_amt > 0:
                    prices[SOL_MINT] = out_amt / 1e6
        except Exception as e:
            print("SOL quote price warn:", e)

    return prices, symbols


def sell_wing_to_sol(mint, raw_amount, wallet_id, cipher_fn, headers):
    q = requests.get(
        f"{JUP_SWAP}/quote?inputMint={mint}&outputMint={SOL_MINT}&amount={raw_amount}&slippageBps=500",
        timeout=15,
    )
    if q.status_code != 200:
        return None
    s = requests.post(
        f"{JUP_SWAP}/swap",
        json={
            "quoteResponse": q.json(),
            "userPublicKey": AGENT_ADDR,
            "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True,
            "prioritizationFeeLamports": "auto",
        },
        timeout=15,
    )
    if s.status_code != 200:
        return None
    raw_tx = s.json()["swapTransaction"]
    c = requests.post(
        f"{CIRCLE_BASE}/v1/w3s/developer/sign/transaction",
        json={
            "idempotencyKey": str(uuid.uuid4()),
            "entitySecretCiphertext": cipher_fn(),
            "walletId": wallet_id,
            "rawTransaction": raw_tx,
        },
        headers=headers,
        timeout=20,
    )
    if c.status_code not in (200, 201):
        return None
    signed = c.json()["data"]["signedTransaction"]
    res = requests.post(
        RPC_URL,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "sendTransaction",
            "params": [signed, {"encoding": "base64", "skipPreflight": False, "maxRetries": 3}],
        },
        timeout=20,
    ).json()
    return res.get("result")


def main():
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sol_res = requests.post(
        RPC_URL,
        json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [AGENT_ADDR]},
        timeout=15,
    ).json()
    sol_bal = sol_res.get("result", {}).get("value", 0) / 1e9

    body_holdings = get_holdings(BODY_WALLET)
    body_set = set(body_holdings.keys())

    agent_holdings = get_holdings(AGENT_ADDR)
    all_mints = list(agent_holdings.keys())

    prices, symbols = fetch_market_data(list(set(all_mints + list(body_set) + [SOL_MINT])))
    sol_price = prices.get(SOL_MINT, 0.0)

    body_val, wings_val = 0.0, 0.0
    body_count, wings_count = 0, 0
    scored_wings = []

    for m, info in agent_holdings.items():
        usd = info["ui"] * prices.get(m, 0.0)
        label = symbols.get(m) or f"{m[:5]}..{m[-4:]}"
        if m in body_set:
            body_val += usd
            body_count += 1
        else:
            wings_val += usd
            wings_count += 1
            scored_wings.append((usd, label, m, info["raw"]))

    scored_wings.sort(reverse=True)
    total_usd = sol_bal * sol_price + body_val + wings_val

    top_lines = []
    for rank, (usd, label, _, _) in enumerate(scored_wings[:3], 1):
        top_lines.append(f"#{rank} {label} (~${usd:.2f})")
    top_str = " | ".join(top_lines) if top_lines else "Indexing liquidity"

    rebalance_logs = []
    if MODE == "REBALANCE" and API_KEY and SECRET_HEX:
        headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        pk_pem = requests.get(f"{CIRCLE_BASE}/v1/w3s/config/entity/publicKey", headers=headers, timeout=15).json()["data"]["publicKey"]
        pub_key = serialization.load_pem_public_key(pk_pem.encode("utf-8"))
        sec_bytes = bytes.fromhex(SECRET_HEX)
        cipher_fn = lambda: base64.b64encode(
            pub_key.encrypt(
                sec_bytes,
                padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
            )
        ).decode("utf-8")
        w_list = requests.get(f"{CIRCLE_BASE}/v1/w3s/wallets", headers=headers, timeout=15).json().get("data", {}).get("wallets", [])
        sol_w = [w for w in w_list if w.get("address") == AGENT_ADDR]
        if sol_w:
            wid = sol_w[0]["id"]
            for usd, label, m, raw_amt in scored_wings:
                if m == USDC_MINT:
                    continue
                if usd >= 1.50 and raw_amt > 10:
                    tx = sell_wing_to_sol(m, raw_amt // 2, wid, cipher_fn, headers)
                    if tx:
                        rebalance_logs.append(f"Harvested 50% of {label} -> {SCAN_TX}{tx}")
                        time.sleep(3)

