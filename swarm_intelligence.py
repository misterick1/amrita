import os, json, time, uuid, base64, datetime, requests
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding

RPC_URL = os.getenv("SOLANA_RPC_URL", "").strip() or ".".join(["https://api", "mainnet-beta", "solana", "com"])
API_KEY = os.getenv("MAINNET_API_KEY", "").strip()
SECRET_HEX = os.getenv("ENTITY_SECRET", "").strip()
TG_TOKEN = os.getenv("TG_TOKEN", "").strip()
TG_CHAT = os.getenv("TG_CHAT_ID", "").strip()
MODE = os.getenv("MODE", "REPORT_ONLY").strip() or "REPORT_ONLY"

AGENT_ADDR = "Hsp3PxzntoPnxCGS8S5RNYgndjGSLrL8nzaCCyaQzg5a"
BODY_WALLET = "AcZKrWou4kQbLjqDLZpiukv6KupSiSQhyxbixt1ccFt"
GAS_WALLET = "E2stbdLmLAxm435UQRtrvLRu7nJowencNYE9aLtrcYuN"
CREATOR_WALLET = "Bh1yWaDwmkfwz3puLwjqdDESo6Gb9DpxVnW835Qxe7fr"

SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

CORE_MINTS = {
    "2XNkytvTT4zfX3iKFDCUkBfxVRiUZqGunznWHZx7pump": "MIR",
    "4j4imdQWJJ4mzqqAgj1n8WPT7MgmWuNYwowBYs6opump": "QNT",
    "AZw5LPvrkFsKUpBk81gf6EmGY8Efjz1wuhEU9gU6pump": "UFN108",
    "515mQ23H14gRZHgrzEAWziw8FyFT2PDskAoaWVtZpump": "$D-DREAM",
    "2ixm8gyfR3VnN5vLhSz3a3ZgokYa6CtgBa892uTYpump": "MIR1",
    "DZRvHbbqbKAxdL5pudJEcENryWAafLWpxB1KCRhvpump": "AANG",
}

PROTECTED_SYMBOLS = {
    "USDC", "USDT", "SOL", "ANTX", "NVDA", "NVDAX",
    "ORCL", "ORCLX", "SPCXX", "CRCL", "CRCLX",
    "MIR", "QNT", "UFN108", "$D-DREAM", "MIR1", "AANG"
}

DEX_API = ".".join(["https://api", "dexscreener", "com/tokens/v1/solana"])
JUP_PRICE = ".".join(["https://api", "jup", "ag/price/v2"])
JUP_QUOTE = ".".join(["https://lite-api", "jup", "ag/swap/v1/quote"])
JUP_SWAP = ".".join(["https://lite-api", "jup", "ag/swap/v1/swap"])
CIRCLE_BASE = ".".join(["https://api", "circle", "com"])
TG_BASE = ".".join(["https://api", "telegram", "org"])
SCAN_TX = ".".join(["https://solscan", "io/tx/"])

TOKEN_PROGRAMS = [
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
]

def send_tg(text):
    if TG_TOKEN and TG_CHAT:
        try:
            tok = TG_TOKEN.split("/bot")[-1].lstrip("/")
            requests.post(f"{TG_BASE}/bot{tok}/sendMessage", json={"chat_id": TG_CHAT, "text": text}, timeout=10)
        except Exception as e:
            print("TG warn:", e)

def get_sol_balance(owner):
    try:
        res = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [owner]}, timeout=15).json()
        return res.get("result", {}).get("value", 0) / 1e9
    except Exception:
        return 0.0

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
            except Exception:
                time.sleep(1.0)
        time.sleep(0.5)
    return holdings

def fetch_market_data(mints, holdings_map):
    prices = {USDC_MINT: 1.0}
    symbols = {SOL_MINT: "SOL", USDC_MINT: "USDC"}
    symbols.update(CORE_MINTS)
    unique_mints = list(dict.fromkeys(mints))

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
        except Exception:
            pass
        time.sleep(0.35)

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
        except Exception:
            pass

    if SOL_MINT not in prices or prices[SOL_MINT] <= 0:
        try:
            q = requests.get(f"{JUP_QUOTE}?inputMint={SOL_MINT}&outputMint={USDC_MINT}&amount=1000000000&slippageBps=50", timeout=10)
            if q.status_code == 200:
                out_amt = int(q.json().get("outAmount", 0))
                if out_amt > 0:
                    prices[SOL_MINT] = out_amt / 1e6
        except Exception:
            pass

    still_missing = [m for m in unique_mints if m not in prices and m in holdings_map]
    for m in still_missing[:15]:
        info = holdings_map[m]
        if info["raw"] > 0 and info["ui"] > 0:
            try:
                q = requests.get(f"{JUP_QUOTE}?inputMint={m}&outputMint={USDC_MINT}&amount={info['raw']}&slippageBps=100", timeout=10)
                if q.status_code == 200:
                    out_usdc = int(q.json().get("outAmount", 0)) / 1e6
                    if out_usdc > 0:
                        prices[m] = out_usdc / info["ui"]
                time.sleep(0.25)
            except Exception:
                pass

    return prices, symbols

def sell_wing_to_sol(mint, raw_amount, wallet_id, cipher_fn, headers):
    q = requests.get(f"{JUP_QUOTE}?inputMint={mint}&outputMint={SOL_MINT}&amount={raw_amount}&slippageBps=500", timeout=15)
    if q.status_code != 200:
        return None
    s = requests.post(
        JUP_SWAP,
        json={"quoteResponse": q.json(), "userPublicKey": AGENT_ADDR, "wrapAndUnwrapSol": True, "dynamicComputeUnitLimit": True},
        timeout=15,
    )
    if s.status_code != 200:
        return None
    raw_tx = s.json()["swapTransaction"]
    c = requests.post(
        f"{CIRCLE_BASE}/v1/w3s/developer/sign/transaction",
        json={"idempotencyKey": str(uuid.uuid4()), "entitySecretCiphertext": cipher_fn(), "walletId": wallet_id, "rawTransaction": raw_tx},
        headers=headers,
        timeout=20,
    )
    if c.status_code not in (200, 201):
        return None
    signed = c.json()["data"]["signedTransaction"]
    res = requests.post(
        RPC_URL,
        json={"jsonrpc": "2.0", "id": 1, "method": "sendTransaction", "params": [signed, {"encoding": "base64", "skipPreflight": True}]},
        timeout=20,
    ).json()
    return res.get("result")

def run_rebalance(scored_wings):
    logs = []
    if MODE != "REBALANCE" or not API_KEY or not SECRET_HEX:
        return logs
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json", "Accept": "application/json"}
    pk_pem = requests.get(f"{CIRCLE_BASE}/v1/w3s/config/entity/publicKey", headers=headers, timeout=15).json()["data"]["publicKey"]
    pub_key = serialization.load_pem_public_key(pk_pem.encode("utf-8"))
    sec_bytes = bytes.fromhex(SECRET_HEX)
    cipher_fn = lambda: base64.b64encode(pub_key.encrypt(sec_bytes, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode()
    w_list = requests.get(f"{CIRCLE_BASE}/v1/w3s/wallets", headers=headers, timeout=15).json().get("data", {}).get("wallets", [])
    sol_w = next((w for w in w_list if w.get("address") == AGENT_ADDR), None)
    if sol_w:
        wid = sol_w["id"]
        for usd, label, m, raw_amt in scored_wings:
            if m in CORE_MINTS or m == USDC_MINT or label.upper() in PROTECTED_SYMBOLS:
                continue
            if usd >= 1.50 and raw_amt > 10:
                tx = sell_wing_to_sol(m, raw_amt // 2, wid, cipher_fn, headers)
                if tx:
                    logs.append(f"Harvested 50% of {label} -> {SCAN_TX}{tx}")
                    time.sleep(3)
    return logs

def main():
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    agent_sol = get_sol_balance(AGENT_ADDR)
    body_sol = get_sol_balance(BODY_WALLET)
    gas_sol = get_sol_balance(GAS_WALLET)
    sol_bal = agent_sol + body_sol + gas_sol

    body_holdings = get_holdings(BODY_WALLET)
    creator_holdings = get_holdings(CREATOR_WALLET)
    for m, info in creator_holdings.items():
        if m in CORE_MINTS:
            if m in body_holdings:
                body_holdings[m]["ui"] += info["ui"]
                body_holdings[m]["raw"] += info["raw"]
