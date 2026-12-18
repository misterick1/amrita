import os, json, time, uuid, base64, requests
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding

api_key = os.getenv("MAINNET_API_KEY", "").strip()
entity_secret_hex = os.getenv("ENTITY_SECRET", "").strip()
tg_token = os.getenv("TG_TOKEN", "").strip()
tg_chat = os.getenv("TG_CHAT_ID", "").strip()
wallet_set_id = os.getenv("WALLET_SET_ID", "").strip()
mode = os.getenv("MODE", "DRY_RUN").strip()
sol_amount = float(os.getenv("SOL_PER_TOKEN", "0.01"))
lamports = int(sol_amount * 1_000_000_000)

SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
RPC_URL = os.getenv("SOLANA_RPC_URL", "").strip() or ("https://api.mainnet-beta." + "solana.com")

SOURCE_WALLETS = [
    "BDsJXoNQvdpHkqDE627pJyj3n5dJ8hcLVnkWVEDRLsnF",
    "9Aec1AoursVaC9AFTrSabHSxvmrvWaGTZqjwdp8WZj58"
]

CIRCLE_BASE = "https://api." + "circle.com"
JUP_BASE = "https://lite-api." + "jup.ag"
PUMP_BASE = "https://" + "pumpportal.fun"
TG_BASE = "https://api." + "telegram.org"
SCAN_BASE = "https://" + "solscan.io/tx/"
HEADERS = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "Accept": "application/json"}

def send_tg(text):
    if tg_token and tg_chat:
        try:
            tok = tg_token.split("/bot")[-1].lstrip("/")
            requests.post(f"{TG_BASE}/bot{tok}/sendMessage", json={"chat_id": tg_chat, "text": text}, timeout=10)
        except Exception as e:
            print("TG skip:", e)

def get_sol_balance(pubkey):
    try:
        r = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [pubkey]}, timeout=15).json()
        return r.get("result", {}).get("value", 0) / 1_000_000_000
    except Exception:
        return 0.0

def fetch_mints(owner, include_zero=False):
    mints = []
    for prog in ["TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"]:
        try:
            r = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "getTokenAccountsByOwner", "params": [owner, {"programId": prog}, {"encoding": "jsonParsed"}]}, timeout=15).json()
            for item in r.get("result", {}).get("value", []):
                info = item["account"]["data"]["parsed"]["info"]
                m, amt = info["mint"], float(info["tokenAmount"]["uiAmount"] or 0)
                if m not in (SOL_MINT, USDC_MINT) and (amt > 0 or include_zero) and m not in mints:
                    mints.append(m)
        except Exception as e:
            print(f"RPC warn {owner}: {e}")
    return mints

def pick_wallet():
    urls = ([f"{CIRCLE_BASE}/v1/w3s/wallets?walletSetId={wallet_set_id}"] if wallet_set_id else []) + [f"{CIRCLE_BASE}/v1/w3s/wallets"]
    wallets = []
    for u in urls:
        resp = requests.get(u, headers=HEADERS, timeout=15)
        if resp.status_code == 200 and resp.json().get("data", {}).get("wallets"):
            wallets = resp.json()["data"]["wallets"]
            break
    sol_w = [w for w in wallets if "SOL" in w.get("blockchain", "").upper()] or wallets
    for w in sol_w:
        if "agent" in w.get("name", "").lower():
            return w
    return sol_w[2] if len(sol_w) >= 3 else sol_w[-1]

def build_swap(out_mint, buyer):
    q = requests.get(f"{JUP_BASE}/swap/v1/quote?inputMint={SOL_MINT}&outputMint={out_mint}&amount={lamports}&slippageBps=500", timeout=15)
    if q.status_code == 200:
        s = requests.post(f"{JUP_BASE}/swap/v1/swap", json={"quoteResponse": q.json(), "userPublicKey": buyer, "wrapAndUnwrapSol": True, "dynamicComputeUnitLimit": True, "prioritizationFeeLamports": "auto"}, timeout=15)
        if s.status_code == 200:
            return s.json()["swapTransaction"], "Jupiter"
    p = requests.post(f"{PUMP_BASE}/api/trade-local", json={"publicKey": buyer, "action": "buy", "mint": out_mint, "denominatedInSol": "true", "amount": sol_amount, "slippage": 15, "priorityFee": 0.0002, "pool": "auto"}, timeout=15)
    if p.status_code == 200 and len(p.content) > 50:
        return base64.b64encode(p.content).decode("utf-8"), "PumpFun"
    raise RuntimeError(f"No route (Jup={q.status_code}, Pump={p.status_code})")

def sign_send(raw_b64, wid, cipher_fn):
    r = requests.post(f"{CIRCLE_BASE}/v1/w3s/developer/sign/transaction", json={"idempotencyKey": str(uuid.uuid4()), "entitySecretCiphertext": cipher_fn(), "walletId": wid, "rawTransaction": raw_b64}, headers=HEADERS, timeout=20)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Circle {r.status_code}: {r.text[:200]}")
    d = r.json().get("data", {})
    signed = d.get("signedTransaction") or d.get("rawTransaction")
    res = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "sendTransaction", "params": [signed, {"encoding": "base64", "skipPreflight": False, "maxRetries": 3}]}, timeout=20).json()
    if "error" in res:
        raise RuntimeError(f"RPC error: {res['error']}")
    return res.get("result", "")

def main():
    pk_pem = requests.get(f"{CIRCLE_BASE}/v1/w3s/config/entity/publicKey", headers=HEADERS, timeout=15).json()["data"]["publicKey"]
    pub_key = serialization.load_pem_public_key(pk_pem.encode("utf-8"))
    sec_bytes = bytes.fromhex(entity_secret_hex)
    cipher_fn = lambda: base64.b64encode(pub_key.encrypt(sec_bytes, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode("utf-8")

    node = pick_wallet()
    wid, addr = node["id"], node["address"]
    bal = get_sol_balance(addr)
    already_owned = set(fetch_mints(addr, True))
    print(f"Executor: {addr} | Balance: {bal:.4f} SOL | Already owned: {len(already_owned)}")

    wings = []
    for w in SOURCE_WALLETS:
        for m in fetch_mints(w, False):
            if m not in already_owned and m not in wings:
                wings.append(m)
    if len(wings) < 72:
        for m in fetch_mints(SOURCE_WALLETS[-1], True):
            if m not in already_owned and m not in wings:
                wings.append(m)
            if len(wings) >= 72:
                break

    max_affordable = max(0, int((bal - 0.03) / (sol_amount + 0.0024)))
    wings = wings[:min(72, max_affordable)]
    print(f"Wave 2 Wings to buy: {len(wings)}")

    if mode == "DRY_RUN":
        wings = wings[:1]

    if not wings:
        send_tg(f"WAVE 2: No new tokens or low SOL ({bal:.4f} SOL).")
        exit(0)

    send_tg(f"AMRITA CIRCLE MAINNET WAVE 2 STARTED\nMode: {mode}\nExecutor: {addr[:6]}...{addr[-4:]}\nBalance: {bal:.4f} SOL\nTargets: {len(wings)} WINGS x {sol_amount} SOL")
    ok = 0
    for i, mint in enumerate(wings, 1):
        lbl = f"WING_{45 + i}"
        print(f"[{i}/{len(wings)}] Buying {lbl} ({mint})...")
        try:
            raw, dex = build_swap(mint, addr)
            tx = sign_send(raw, wid, cipher_fn)
            ok += 1
            msg = f"[{i}/{len(wings)}] BOUGHT {lbl} via {dex}\nMint: {mint[:6]}...{mint[-4:]}\nSpent: {sol_amount} SOL\nSolscan: {SCAN_BASE}{tx}"
            print(msg); send_tg(msg)
            time.sleep(3.5)
        except Exception as e:
            print(f"Failed {lbl}: {e}")
            time.sleep(2.0)
    send_tg(f"AMRITA CIRCLE MAINNET WAVE 2 FINISHED\nCompleted: {ok}/{len(wings)} buys.")

if __name__ == "__main__":
    main()
