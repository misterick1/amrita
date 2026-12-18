import os
import json
import time
import uuid
import base64
import requests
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
DEFAULT_RPC = "https://api.mainnet-beta." + "solana.com"
RPC_URL = os.getenv("SOLANA_RPC_URL", "").strip() or DEFAULT_RPC

BODY_WALLET = "Bh1yWaDwmkfwz3puLwjqdDESo6Gb9DpxVnW835Qxe7fr"
WING_WALLETS = [
    "BDsJXoNQvdpHkqDE627pJyj3n5dJ8hcLVnkWVEDRLsnF",
    "8hdEZFFGYrNsTGv8Hmg8PEXcRkMWJmVYitDDGrATTCWA",
    "E6tJG3xxxGoTkvRKUS9CjrFppybDAyLWxznz6BiopZox",
    "9Aec1AoursVaC9AFTrSabHSxvmrvWaGTZqjwdp8WZj58"
]

if not api_key or not entity_secret_hex:
    print("ERROR: Missing MAINNET_API_KEY or ENTITY_SECRET")
    exit(1)

CIRCLE_BASE = "https://api." + "circle.com"
JUP_BASE = "https://lite-api." + "jup.ag"
PUMP_BASE = "https://" + "pumpportal.fun"
TG_BASE = "https://api." + "telegram.org"
SCAN_BASE = "https://" + "solscan.io/tx/"

headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json",
    "Accept": "application/json"
}

def send_tg(text):
    if not tg_token or not tg_chat:
        return
    try:
        clean_token = tg_token.split("/bot")[-1].lstrip("/")
        requests.post(
            f"{TG_BASE}/bot{clean_token}/sendMessage",
            json={"chat_id": tg_chat, "text": text},
            timeout=10
        )
    except Exception as e:
        print("TG skip:", e)

def get_sol_balance(pubkey):
    payload = {"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [pubkey]}
    try:
        r = requests.post(RPC_URL, json=payload, timeout=15).json()
        return r.get("result", {}).get("value", 0) / 1_000_000_000
    except Exception:
        return 0.0

def fetch_mints(owner_address, include_zero=False):
    mints = []
    programs = [
        "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
    ]
    for prog in programs:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "getTokenAccountsByOwner",
            "params": [
                owner_address,
                {"programId": prog},
                {"encoding": "jsonParsed"}
            ]
        }
        try:
            r = requests.post(RPC_URL, json=payload, timeout=15).json()
            if "error" in r:
                print(f"RPC error for {owner_address}: {r['error']}")
                continue
            for item in r.get("result", {}).get("value", []):
                info = item["account"]["data"]["parsed"]["info"]
                mint = info["mint"]
                amt = float(info["tokenAmount"]["uiAmount"] or 0)
                if mint in (SOL_MINT, USDC_MINT):
                    continue
                if amt > 0 or include_zero:
                    if mint not in mints:
                        mints.append(mint)
        except Exception as e:
            print(f"RPC warn for {owner_address}: {e}")
    return mints

def pick_executor_wallet():
    urls = []
    if wallet_set_id:
        urls.append(f"{CIRCLE_BASE}/v1/w3s/wallets?walletSetId={wallet_set_id}")
    urls.append(f"{CIRCLE_BASE}/v1/w3s/wallets")
    wallets = []
    for u in urls:
        resp = requests.get(u, headers=headers, timeout=15)
        if resp.status_code == 200:
            found = resp.json().get("data", {}).get("wallets", [])
            if found:
                wallets = found
                break
    if not wallets:
        print("ERROR: No wallets found in Circle Mainnet account!")
        exit(1)
    sol_wallets = [w for w in wallets if "SOL" in w.get("blockchain", "").upper()] or wallets
    for w in sol_wallets:
        if "agent" in w.get("name", "").lower():
            return w
    return sol_wallets[2] if len(sol_wallets) >= 3 else sol_wallets[-1]

def build_raw_swap_tx(out_mint, buyer_addr):
    q_url = f"{JUP_BASE}/swap/v1/quote?inputMint={SOL_MINT}&outputMint={out_mint}&amount={lamports}&slippageBps=500"
    q_resp = requests.get(q_url, timeout=15)
    if q_resp.status_code == 200:
        swap_payload = {
            "quoteResponse": q_resp.json(),
            "userPublicKey": buyer_addr,
            "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True,
            "prioritizationFeeLamports": "auto"
        }
        s_resp = requests.post(f"{JUP_BASE}/swap/v1/swap", json=swap_payload, timeout=15)
        if s_resp.status_code == 200:
            return s_resp.json()["swapTransaction"], "Jupiter"
    pump_payload = {
        "publicKey": buyer_addr,
        "action": "buy",
        "mint": out_mint,
        "denominatedInSol": "true",
        "amount": sol_amount,
        "slippage": 15,
        "priorityFee": 0.0002,
        "pool": "auto"
    }
    p_resp = requests.post(f"{PUMP_BASE}/api/trade-local", json=pump_payload, timeout=15)
    if p_resp.status_code == 200 and len(p_resp.content) > 50:
        raw_b64 = base64.b64encode(p_resp.content).decode("utf-8")
        return raw_b64, "PumpFun"
    raise RuntimeError(f"Route unavailable (Jup={q_resp.status_code}, Pump={p_resp.status_code})")

def sign_and_broadcast_circle(raw_tx_b64, wallet_id, cipher_fn):
    payload = {
        "idempotencyKey": str(uuid.uuid4()),
        "entitySecretCiphertext": cipher_fn(),
        "walletId": wallet_id,
        "rawTransaction": raw_tx_b64
    }
    resp = requests.post(
        f"{CIRCLE_BASE}/v1/w3s/developer/sign/transaction",
        json=payload,
        headers=headers,
        timeout=20
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"Circle sign/transaction {resp.status_code}: {resp.text[:250]}")
    data = resp.json().get("data", {})
    signed_tx_b64 = data.get("signedTransaction") or data.get("rawTransaction")
    if not signed_tx_b64:
        raise RuntimeError(f"No signedTransaction returned: {json.dumps(data)[:200]}")
    rpc_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "sendTransaction",
        "params": [
            signed_tx_b64,
            {"encoding": "base64", "skipPreflight": False, "maxRetries": 3}
        ]
    }
    rpc_res = requests.post(RPC_URL, json=rpc_payload, timeout=20).json()
    if "error" in rpc_res:
        raise RuntimeError(f"Solana RPC sendTransaction error: {rpc_res['error']}")
    return rpc_res.get("result", "")

def main():
    pk_resp = requests.get(f"{CIRCLE_BASE}/v1/w3s/config/entity/publicKey", headers=headers, timeout=15)
    pk_resp.raise_for_status()
    public_key_pem = pk_resp.json()["data"]["publicKey"]
    pub_key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    secret_bytes = bytes.fromhex(entity_secret_hex)
    def fresh_ciphertext():
        enc = pub_key.encrypt(
            secret_bytes,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        return base64.b64encode(enc).decode("utf-8")
    agent_node = pick_executor_wallet()
    agent_id = agent_node["id"]
    agent_addr = agent_node["address"]
    sol_bal = get_sol_balance(agent_addr)
    print(f"Circle Mainnet Executor (Agent Node 01): {agent_addr} | Balance: {sol_bal:.4f} SOL")
    body_mints = fetch_mints(BODY_WALLET, include_zero=False)[:7]
    wing_mints = []
    for w in WING_WALLETS:
        found = fetch_mints(w, include_zero=False)
        for m in found:
            if m not in body_mints and m not in wing_mints:
                wing_mints.append(m)
    if len(wing_mints) < 110:
        for m in fetch_mints(WING_WALLETS[-1], include_zero=True):
            if m not in body_mints and m not in wing_mints:
                wing_mints.append(m)
            if len(wing_mints) >= 110:
                break
    wing_mints = wing_mints[:110]
    print(f"Discovered Body tokens: {len(body_mints)}, Wing tokens: {len(wing_mints)}")
    if mode == "DRY_RUN":
        body_mints = body_mints[:1]
        wing_mints = wing_mints[:1]
    tasks = [("BODY", m) for m in body_mints] + [("WING", m) for m in wing_mints]
    needed_sol = round(len(tasks) * (sol_amount + 0.0024) + 0.02, 2)
    if sol_bal < needed_sol:
        warn_msg = (
            f"LOW SOL BALANCE ON AGENT NODE 01\n"
            f"Address: {agent_addr}\n"
            f"Current: {sol_bal:.4f} SOL\n"
            f"Required for {len(tasks)} buys: ~{needed_sol} SOL\n"
            f"Please top up Agent Node 01 and re-run!"
        )
        print(warn_msg)
        send_tg(warn_msg)
        exit(1)
    send_tg(
        f"AMRITA CIRCLE MAINNET SWARM STARTED\n"
        f"Mode: {mode}\n"
        f"Executor: Agent Node 01 ({agent_addr[:6]}...{agent_addr[-4:]})\n"
        f"Balance: {sol_bal:.4f} SOL\n"
        f"Targets: {len(body_mints)} BODY + {len(wing_mints)} WINGS x {sol_amount} SOL"
    )
    success_count = 0
    for idx, (layer, out_mint) in enumerate(tasks, start=1):
        label = f"{layer}_{idx}"
        print(f"\n[{idx}/{len(tasks)}] Buying {label} ({out_mint})...")
        try:
            raw_tx_b64, dex_name = build_raw_swap_tx(out_mint, agent_addr)
            tx_hash = sign_and_broadcast_circle(raw_tx_b64, agent_id, fresh_ciphertext)
            success_count += 1
            msg = (
                f"[{idx}/{len(tasks)}] BOUGHT {label} via {dex_name}\n"
                f"Mint: {out_mint[:6]}...{out_mint[-4:]}\n"
                f"Spent: {sol_amount} SOL\n"
