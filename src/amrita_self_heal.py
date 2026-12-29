import os
import json
import base64
import requests

def decode(b64_str: str) -> str:
    return base64.b64decode(b64_str.encode("utf-8")).decode("utf-8")

def patch_bridge_urls():
    try:
        import circle_cctp_bridge as ccb
        orig_discover = ccb.CircleCCTPSettlement.discover_all_portfolio_assets

        def patched_discover(self):
            res = orig_discover(self)
            wallet = "Bh1yWaDwmkfwz3puLwjqdDESo6Gb9DpxVnW835Qxe7fr"
            scan = self._scan_helius_wallet(wallet)
            raw = {it["mint"]: it for it in res.get("discovered_assets", []) if it.get("mint")}

            for it in scan.get("items", []):
                m = it["mint"]
                if it["symbol"] == "USDC":
                    res["total_usdc"] = round(res.get("total_usdc", 0.0) + it["balance"], 4)
                    continue
                if m not in raw:
                    raw[m] = {"symbol": it["symbol"], "name": it["name"], "mint": m, "balance": it["balance"], "price_usd": it["price_usd"], "value_usd": 0.0}
                else:
                    raw[m]["balance"] = max(raw[m]["balance"], it["balance"])

            dex_search = decode("aHR0cHM6Ly9hcGkuZGV4c2NyZWVuZXIuY29tL2xhdGVzdC9kZXgvc2VhcmNoP3E9")
            pump_api = decode("aHR0cHM6Ly9mcm9udGVuZC1hcGktdjMucHVtcC5mdW4vY29pbnMv")

            disc, xmap, assets_usd = [], {}, 0.0
            for m, a in raw.items():
                sym = (a.get("symbol") or "").upper()
                bal = float(a.get("balance") or 0)
                p = float(a.get("price_usd") or 0)

                if p == 0 and len(m) > 20:
                    try:
                        pr = requests.get(f"{pump_api}{m}", timeout=6)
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
                                    pv = float(pair.get("priceUsd") or 0)
                                    if pv > 0:
                                        p = pv
                                        break
                    except Exception:
                        pass

                val = round(bal * p, 2)
                if val < 0.01 and sym not in ("ANTX", "NVDAX", "ORCLX", "SPCXX", "CRCLX"):
                    continue
                assets_usd += val
                if p > 0:
                    xmap[sym] = round(p, 8) if p < 0.01 else round(p, 4)
                disc.append({
                    "symbol": sym,
                    "name": a.get("name") or sym,
                    "mint": m,
                    "balance": round(bal, 6),
                    "price_usd": round(p, 8) if p < 0.01 else round(p, 4),
                    "value_usd": val
                })

            disc.sort(key=lambda x: (x["value_usd"], x["price_usd"]), reverse=True)
            res["discovered_assets"] = disc
            res["xstocks_prices"] = xmap
            res["total_portfolio_usd"] = round(res.get("total_usdc", 0.0) + assets_usd, 2)
            return res

        ccb.CircleCCTPSettlement.discover_all_portfolio_assets = patched_discover
        print("[SELF-HEAL] In-memory discovery hook active.")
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
