import os
import json
import base64
import requests

def decode(b64_str: str) -> str:
    return base64.b64decode(b64_str.encode("utf-8")).decode("utf-8")

def patch_bridge_urls():
    path = "src/circle_cctp_bridge.py"
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()

    old_w = 'u = f"{CIRCLE_BASE}/v1/w3s/wallets?walletSetId={self.wallet_set_id}" if self.wallet_set_id else ""'
    new_w = 'u = f"{CIRCLE_BASE}/v1/w3s/wallets"'
    if old_w in code:
        code = code.replace(old_w, new_w)

    if "sol_addrs = set()" in code:
        code = code.replace("sol_addrs = set()", 'sol_addrs = {"Bh1yWaDwmkfwz3puLwjqdDESo6Gb9DpxVnW835Qxe7fr"}')

    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    print("[SELF-HEAL] src/circle_cctp_bridge.py patched cleanly.")

def patch_index_html():
    for path in ("index.html", "docs/index.html"):
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8") as f:
            html = f.read()

        broken_js = "const assets = tel.discovered_assets || Object.entries(tel.xstocks || {}).map(([s, p]) => ({symbol: s, balance: 0, price_usd: p, value_usd: 0}));"
        clean_js = "const assets = tel.discovered_assets || [];"
        if broken_js in html:
            html = html.replace(broken_js, clean_js)

        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"[SELF-HEAL] {path} patched cleanly.")

def sync_block4_and_xstocks():
    t_path = "docs/live_telemetry.json"
    if not os.path.exists(t_path):
        return
    with open(t_path, "r", encoding="utf-8") as f:
        tel = json.load(f)

    try:
        from circle_cctp_bridge import CircleCCTPSettlement
        pf = CircleCCTPSettlement().discover_all_portfolio_assets()
        assets = pf.get("discovered_assets", [])
    except Exception:
        assets = tel.get("discovered_assets", [])

    dex_search = decode("aHR0cHM6Ly9hcGkuZGV4c2NyZWVuZXIuY29tL2xhdGVzdC9kZXgvc2VhcmNoP3E9")
    pump_api = decode("aHR0cHM6Ly9mcm9udGVuZC1hcGktdjMucHVtcC5mdW4vY29pbnMv")

    for a in assets:
        mint = a.get("mint", "")
        sym = (a.get("symbol") or "").upper()
        bal = float(a.get("balance") or 0)
        p = float(a.get("price_usd") or 0)

        if p == 0 and len(mint) > 20:
            try:
                pr = requests.get(f"{pump_api}{mint}", timeout=6)
                if pr.status_code == 200:
                    pdata = pr.json()
                    mcap = float(pdata.get("usd_market_cap") or 0)
                    tsup = float(pdata.get("total_supply") or 1e15) / 1e6
                    if mcap > 0 and tsup > 0:
                        p = mcap / tsup
            except Exception:
                pass

        if p == 0 and sym:
            try:
                r = requests.get(f"{dex_search}{sym}", timeout=6)
                if r.status_code == 200:
                    for pair in r.json().get("pairs", []):
                        if pair.get("chainId") == "solana" and pair.get("baseToken", {}).get("symbol", "").upper() == sym:
                            pr_val = float(pair.get("priceUsd") or 0)
                            if pr_val > 0:
                                p = pr_val
                                break
            except Exception:
                pass

        if p > 0:
            a["price_usd"] = round(p, 8) if p < 0.01 else round(p, 4)
            a["value_usd"] = round(bal * p, 2)

    assets.sort(key=lambda x: float(x.get("value_usd") or 0), reverse=True)
    tel["discovered_assets"] = assets
    with open(t_path, "w", encoding="utf-8") as f:
        json.dump(tel, f, indent=2)
    print(f"[SELF-HEAL] Synced {len(assets)} assets to live_telemetry.json")

if __name__ == "__main__":
    patch_bridge_urls()
    patch_index_html()
    sync_block4_and_xstocks()
