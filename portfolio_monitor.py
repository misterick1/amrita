import os, requests

RPC_URL = os.getenv("SOLANA_RPC_URL", "").strip() or ("https://api.mainnet-beta." + "solana.com")
TG_TOKEN = os.getenv("TG_TOKEN", "").strip()
TG_CHAT = os.getenv("TG_CHAT_ID", "").strip()
AGENT_ADDR = "Hsp3PxzntoPnxCGS8S5RNYgndjGSLrL8nzaCCyaQzg5a"
SOL_MINT = "So11111111111111111111111111111111111111112"
SCAN_URL = "https://" + "solscan.io/account/" + AGENT_ADDR
TG_BASE = "https://api." + "telegram.org"

def main():
    sol_res = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [AGENT_ADDR]}, timeout=15).json()
    sol_bal = sol_res.get("result", {}).get("value", 0) / 1_000_000_000

    active_tokens = 0
    for prog in ["TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"]:
        r = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": "getTokenAccountsByOwner", "params": [AGENT_ADDR, {"programId": prog}, {"encoding": "jsonParsed"}]}, timeout=15).json()
        for item in r.get("result", {}).get("value", []):
            info = item["account"]["data"]["parsed"]["info"]
            if info["mint"] != SOL_MINT and float(info["tokenAmount"]["uiAmount"] or 0) > 0:
                active_tokens += 1

    msg = (
        f"AMRITA SWARM DAILY PULSE\n"
        f"Node: Agent Node 01 ({AGENT_ADDR[:6]}...{AGENT_ADDR[-4:]})\n"
        f"Active Tokens Held: {active_tokens}\n"
        f"Gas Reserve: {sol_bal:.4f} SOL\n"
        f"Explorer: {SCAN_URL}"
    )
    print(msg)
    if TG_TOKEN and TG_CHAT:
        tok = TG_TOKEN.split("/bot")[-1].lstrip("/")
        requests.post(f"{TG_BASE}/bot{tok}/sendMessage", json={"chat_id": TG_CHAT, "text": msg}, timeout=10)

if __name__ == "__main__":
    main()
