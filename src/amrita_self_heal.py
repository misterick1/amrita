import os
import json
import base64
import requests

def decode(b64_str: str) -> str:
    return base64.b64decode(b64_str.encode("utf-8")).decode("utf-8")

def fetch_all_solana_tokens(wallet: str):
    helius_key = os.getenv("HELIUS_API_KEY", "").strip()
    sol_rpc = os.getenv("SOLANA_RPC_URL", "").strip()
    birdeye_key = os.getenv("BIRDEYE_API_KEY", "").strip()
    pub_rpc = decode("aHR0cHM6Ly9hcGkubWFpbm5ldC1iZXRhLnNvbGFuYS5jb20=")

    endpoints = []
    if helius_key:
        if helius_key.startswith("http"):
            endpoints.append((helius_key, {}))
        else:
            endpoints.append((decode("aHR0cHM6Ly9tYWlubmV0LmhlbGl1cy1ycGMuY29tLw=="), {"api-key": helius_key}))
    if sol_rpc and sol_rpc.startswith("http"):
        endpoints.append((sol_rpc, {}))
    endpoints.append((pub_rpc, {}))

    programs = [
        "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
    ]
    items = []
    for prog in programs:
        for url, qparams in endpoints:
            try:
                payload = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "getTokenAccountsByOwner",
                    "params": [wallet, {"programId": prog}, {"encoding": "jsonParsed"}]
                }
                r = requests.post(url, params=qparams, json=payload, timeout=12)
                if r.status_code == 200 and "result" in r.json():
                    for acc in r.json()["result"].get("value", []):
                        info = acc.get("account", {}).get("data", {}).get("parsed", {}).get("info", {})
                        mint = info.get("mint", "")
                        amt = float(info.get("tokenAmount", {}).get("uiAmount") or 0)
                        if mint and amt > 0:
                            items.append({"mint": mint, "balance": amt, "price_usd": 0.0, "symbol": ""})
                    break
            except Exception:
                continue

    if not items and birdeye_key:
        try:
            be_url = decode("aHR0cHM6Ly9wdWJsaWMtYXBpLmJpcmRleWUuc28vdjEvd2FsbGV0L3Rva2VuX2xpc3Q=")
            hr = requests.get(be_url, params={"wallet": wallet}, headers={"X-API-KEY": birdeye_key, "x-chain": "solana"}, timeout=12)
            if hr.status_code == 200:
                for it in hr.json().get("data", {}).get("items", []):
                    amt = float(it.get("uiAmount") or 0)
                    if amt > 0:
                        items.append({
                            "mint": it.get("address", ""),
                            "balance": amt,
                            "price_usd": float(it.get("priceUsd") or 0),
                            "symbol": it.get("symbol") or ""
                        })
        except Exception:
            pass

    return items

def patch_bridge_urls():
    try:
        import circle_cctp_bridge as ccb
        orig_fetch = ccb.CircleCCTPSettlement.fetch_strategic_5_and_stocks
        known_stocks = getattr(ccb, "KNOWN_STOCK_MINTS", {})

        def patched_fetch(self):
            data = orig_fetch(self)
            wallet = "Bh1yWaDwmkfwz3puLwjqdDESo6Gb9DpxVnW835Qxe7fr"
            raw = {it["mint"]: it for it in data.get("discovered_assets", []) if it.get("mint")}

            for m, sym in known_stocks.items():
                raw.setdefault(m, {"symbol": sym, "name": sym, "mint": m, "balance": 0.0, "price_usd": 0.0, "value_usd": 0.0})

            toks = fetch_all_solana_tokens(wallet)
            print(f"[SELF-HEAL] Raw SPL+2022 tokens fetched: {len(toks)}")
            for tok in toks:
                m = tok["mint"]
                if m == "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v":
                    data["total_usdc"] = round(data.get("total_usdc", 0.0) + tok["balance"], 4)
                    continue
                if m not in raw:
                    sym = known_stocks.get(m) or tok.get("symbol") or m[:6]
                    raw[m] = {"symbol": sym, "name": sym, "mint": m, "balance": tok["balance"], "price_usd": tok.get("price_usd", 0.0), "value_usd": 0.0}
                else:
                    raw[m]["balance"] = max(raw[m]["balance"], tok["balance"])
                    if tok.get("price_usd", 0) > 0:
                        raw[m]["price_usd"] = tok["price_usd"]

            mints = [m for m in raw.keys() if len(m) > 20]
            jup_prices = {}
            try:
                jup_url = decode("aHR0cHM6Ly9hcGkuanVwLmFnL3ByaWNlL3YyP2lkcz0=")
                for i in range(0, len(mints), 50):
                    chunk = ",".join(mints[i:i+50])
                    jr = requests.get(jup_url + chunk, timeout=8)
                    if jr.status_code == 200:
                        for km, v in jr.json().get("data", {}).items():
                            if v and v.get("price"):
                                jup_prices[km] = float(v["price"])
            except Exception:
                pass

            pump_api = decode("aHR0cHM6Ly9mcm9udGVuZC1hcGktdjMucHVtcC5mdW4vY29pbnMv")
            dex_tok = decode("aHR0cHM6Ly9hcGkuZGV4c2NyZWVuZXIuY29tL2xhdGVzdC9kZXgvdG9rZW5zLw==")

            disc, xmap, assets_usd = [], {}, 0.0
            for m, a in raw.items():
                bal = float(a.get("balance") or 0)
                sym = known_stocks.get(m) or a.get("symbol") or m[:6]
                p = jup_prices.get(m) or float(a.get("price_usd") or 0)

                if (p == 0 or sym == m[:6]) and len(m) > 20 and (bal > 0 or m in known_stocks):
                    try:
                        dr = requests.get(dex_tok + m, timeout=5)
                        if dr.status_code == 200:
                            pairs = dr.json().get("pairs") or []
                            if pairs:
                                if sym == m[:6]:
                                    sym = pairs[0].get("baseToken", {}).get("symbol") or sym
                                if p == 0:
                                    p = float(pairs[0].get("priceUsd") or 0)
                    except Exception:
                        pass

                if (p == 0 or sym == m[:6]) and len(m) > 20 and bal > 0:
                    try:
                        pr = requests.get(pump_api + m, timeout=5)
                        if pr.status_code == 200:
                            pdata = pr.json()
                            if sym == m[:6] and pdata.get("symbol"):
                                sym = pdata["symbol"]
                            mcap = float(pdata.get("usd_market_cap") or 0)
                            tsup = float(pdata.get("total_supply") or 1e15) / 1e6
                            if p == 0 and mcap > 0 and tsup > 0:
                                p = mcap / tsup
                    except Exception:
                        pass

                val = round(bal * p, 2)
                if val < 0.01 and m not in known_stocks:
                    continue
                assets_usd += val
                if p > 0:
                    xmap[sym] = round(p, 8) if p < 0.01 else round(p, 4)
                disc.append({
                    "symbol": sym,
                    "name": sym,
                    "mint": m,
                    "balance": round(bal, 6),
                    "price_usd": round(p, 8) if p < 0.01 else round(p, 4),
                    "value_usd": val
                })

            disc.sort(key=lambda x: (x["value_usd"], x["price_usd"]), reverse=True)
            data["discovered_assets"] = disc
            data["digital_stocks"] = xmap
            sol_usd = data.get("sol_reserve", 0.0) * data.get("strategic_5", {}).get("SOL", 0.0)
            data["total_portfolio_usd"] = round(data.get("total_usdc", 0.0) + assets_usd + sol_usd, 2)
            print(f"[SELF-HEAL] Discovered {len(disc)} valued assets | Total: ${data['total_portfolio_usd']}")
            return data

        ccb.CircleCCTPSettlement.fetch_strategic_5_and_stocks = patched_fetch
        print("[SELF-HEAL] fetch_strategic_5_and_stocks hook active.")
    except Exception as e:
        print(f"[SELF-HEAL] Hook warn: {e}")

def patch_index_html():
    new_block = """const listEl = document.getElementById("dynamic-assets-list");
    const assets = Array.isArray(tel.discovered_assets) ? tel.discovered_assets : [];
    if (listEl && assets.length > 0) {
      listEl.innerHTML = assets.slice(0, 25).map(a => {
        const s = a.symbol || "TOKEN";
        const b = Number(a.balance || 0).toFixed(4);
        const p = Number(a.price_usd || 0) < 0.01 ? Number(a.price_usd || 0).toFixed(6) : Number(a.price_usd || 0).toFixed(2);
        const v = Number(a.value_usd || 0).toFixed(2);
        return `<div class="row"><span><strong>${s}</strong> (${b} @ $${p})</span><span class="val">$${v}</span></div>`;
      }).join("");
    }"""

    for path in ("index.html", "docs/index.html"):
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8") as f:
            html = f.read()
        target = 'const eq = tel.xstocks || {};'
        if target in html and "dynamic-assets-list" in html and "assets.slice(0, 25)" not in html:
            html = html.replace(target, new_block + "\n    " + target)
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            print(f"[SELF-HEAL] Updated {path}")
