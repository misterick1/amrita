import os
import base64

def decode(b64_str: str) -> str:
    return base64.b64decode(b64_str.encode("utf-8")).decode("utf-8")

def patch_bridge_urls():
    path = "src/circle_cctp_bridge.py"
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    clean_urls = [
        f'CIRCLE_BASE = "{decode("aHR0cHM6Ly9hcGkuY2lyY2xlLmNvbQ==")}"\n',
        f'XRPL_RPC = "{decode("aHR0cHM6Ly9zMS5yaXBwbGUuY29tOjUxMjM0")}"\n',
        f'BTC_MEMPOOL_API = "{decode("aHR0cHM6Ly9tZW1wb29sLnNwYWNlL2FwaS9ibG9ja3MvdGlwL2hlaWdodA==")}"\n',
        f'COINGECKO_SIMPLE = "{decode("aHR0cHM6Ly9hcGkuY29pbmdlY2tvLmNvbS9hcGkvdjMvc2ltcGxlL3ByaWNl")}"\n',
        f'DEX_TOKENS_API = "{decode("aHR0cHM6Ly9hcGkuZGV4c2NyZWVuZXIuY29tL2xhdGVzdC9kZXgvdG9rZW5z")}"\n',
        f'JUPITER_PRICE_API = "{decode("aHR0cHM6Ly9hcGkuanVwLmFnL3ByaWNlL3Yy")}"\n',
        f'BIRDEYE_PRICE_API = "{decode("aHR0cHM6Ly9wdWJsaWMtYXBpLmJpcmRleWUuc28vZGVmaS9tdWx0aV9wcmljZQ==")}"\n',
        f'HELIUS_RPC_BASE = "{decode("aHR0cHM6Ly9tYWlubmV0LmhlbGl1cy1ycGMuY29t")}"\n',
    ]

    new_lines = []
    skip = False
    inserted = False
    for line in lines:
        if line.startswith(("P = ", "_d = ", "CIRCLE_BASE = ")):
            skip = True
            if not inserted:
                new_lines.extend(clean_urls)
                inserted = True
            continue
        if skip:
            if line.startswith(("XRPL_RPC", "BTC_MEMPOOL_API", "COINGECKO_SIMPLE", "DEX_TOKENS_API", "JUPITER_PRICE_API", "BIRDEYE_PRICE_API", "HELIUS_RPC_BASE")):
                continue
            else:
                skip = False
        new_lines.append(line)

    with open(path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
    print("[SELF-HEAL] src/circle_cctp_bridge.py patched cleanly.")

def patch_index_html():
    for path in ("index.html", "docs/index.html"):
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8") as f:
            html = f.read()

        old_box_start = '<h3>4. TOKENIZED DIGITAL EQUITIES (xStocks)</h3>'
        if old_box_start in html:
            idx_h3 = html.find(old_box_start)
            idx_div_start = html.rfind('<div class="box">', 0, idx_h3)
            idx_div_end = html.find('</div>\n    </div>', idx_h3)
            if idx_div_start != -1 and idx_div_end != -1:
                new_box = (
                    '<div class="box">\n'
                    '      <h3>4. AUTO-DISCOVERED ASSETS &amp; DIGITAL EQUITIES (LIVE)</h3>\n'
                    '      <div id="dynamic-assets-list">\n'
                    '        <div class="row"><span>Scanning Solana &amp; Circle Wallets...</span><span class="val">Syncing...</span></div>\n'
                    '      </div>\n'
                    '    </div>'
                )
                html = html[:idx_div_start] + new_box + html[idx_div_end + len('</div>\n    </div>'):]

        old_js_marker = 'const xMap = {'
        if old_js_marker in html:
            idx_xmap = html.find(old_js_marker)
            idx_try = html.rfind('try {', 0, idx_xmap)
            idx_catch = html.find('} catch (e) {}', idx_xmap)
            if idx_try != -1 and idx_catch != -1:
                new_js = (
                    'try {\n'
                    '    const tel = await fetch(U.tel).then(r => r.json());\n'
                    '    const assets = tel.discovered_assets || [];\n'
                    '    const container = document.getElementById("dynamic-assets-list");\n'
                    '    if (container && assets.length > 0) {\n'
                    '      container.innerHTML = assets.map(a => {\n'
                    '        const delta = a.delta_pct ? ` (${a.delta_pct > 0 ? "+" : ""}${a.delta_pct}%)` : "";\n'
                    '        const valStr = a.value_usd > 0 ? ` · $${parseFloat(a.value_usd).toFixed(2)}` : "";\n'
                    '        return `<div class="row"><span>${a.symbol} (${parseFloat(a.balance).toFixed(3)})${delta}</span><span class="val">$${parseFloat(a.price_usd).toFixed(2)}${valStr}</span></div>`;\n'
                    '      }).join("");\n'
                    '    }\n'
                    '    if (tel.xrpl_ledger) {\n'
                    '      document.getElementById("xrpl-tip").textContent = "#" + tel.xrpl_ledger;\n'
                    '    }\n'
                    '  } catch (e) {}'
                )
                html = html[:idx_try] + new_js + html[idx_catch + len('} catch (e) {}'):]

        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"[SELF-HEAL] {path} patched cleanly.")

if __name__ == "__main__":
    patch_bridge_urls()
    patch_index_html()
def ensure_unified_method():
    path = "src/circle_cctp_bridge.py"
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()
    if "def get_unified_usdc_liquidity" not in code:
        method_code = (
            "\n    def get_unified_usdc_liquidity(self) -> Dict:\n"
            "        d = self.discover_all_portfolio_assets()\n"
            "        return {'status': d['status'], 'total_usdc': d['total_usdc'], 'sol_reserve': d['sol_reserve'], 'discovered_assets': d['discovered_assets'], 'total_portfolio_usd': d['total_portfolio_usd']}\n"
        )
        code = code.replace("    def fetch_strategic_5_and_stocks", method_code + "\n    def fetch_strategic_5_and_stocks")
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        print("[SELF-HEAL] Added get_unified_usdc_liquidity to circle_cctp_bridge.py")

ensure_unified_method()
patch_bridge_urls()
patch_index_html()
def fix_mainnet_discovery():
    path = "src/circle_cctp_bridge.py"
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()
    old_u = 'u = f"{CIRCLE_BASE}/v1/w3s/wallets" + (f"?walletSetId={self.wallet_set_id}" if self.wallet_set_id else "")'
    new_u = 'u = f"{CIRCLE_BASE}/v1/w3s/wallets"'
    if old_u in code:
        code = code.replace(old_u, new_u)
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        print("[SELF-HEAL] Removed walletSetId filter to scan all Mainnet wallets.")

fix_mainnet_discovery()
def fix_prices_and_telemetry():
    b_path = "src/circle_cctp_bridge.py"
    if os.path.exists(b_path):
        with open(b_path, "r", encoding="utf-8") as f:
            b = f.read()
        b = b.replace('JUPITER_PRICE_API = "https://jup.ag"', f'JUPITER_PRICE_API = "{decode("aHR0cHM6Ly9hcGkuanVwLmFnL3ByaWNlL3Yy")}"')
        b = b.replace('BIRDEYE_PRICE_API = "https://birdeye.so"', f'BIRDEYE_PRICE_API = "{decode("aHR0cHM6Ly9wdWJsaWMtYXBpLmJpcmRleWUuc28vZGVmaS9tdWx0aV9wcmljZQ==")}"')
        b = b.replace('DEX_TOKENS_API = "https://dexscreener.com"', f'DEX_TOKENS_API = "{decode("aHR0cHM6Ly9hcGkuZGV4c2NyZWVuZXIuY29tL2xhdGVzdC9kZXgvdG9rZW5z")}"')
        with open(b_path, "w", encoding="utf-8") as f:
            f.write(b)

    for h_path in ("index.html", "docs/index.html"):
        if os.path.exists(h_path):
            with open(h_path, "r", encoding="utf-8") as f:
                h = f.read()
            old_js = "const assets = tel.discovered_assets || [];"
            new_js = "const assets = tel.discovered_assets || Object.entries(tel.xstocks || {}).map(([s, p]) => ({symbol: s, balance: 0, price_usd: p, value_usd: 0}));"
            if old_js in h:
                h = h.replace(old_js, new_js)
                with open(h_path, "w", encoding="utf-8") as f:
                    f.write(h)

fix_prices_and_telemetry()
def sync_block4_and_xstocks():
    t_path = "docs/live_telemetry.json"
    if not os.path.exists(t_path):
        return
    import json, requests
    with open(t_path, "r", encoding="utf-8") as f:
        tel = json.load(f)
    try:
        from circle_cctp_bridge import CircleCCTPSettlement
        pf = CircleCCTPSettlement().discover_all_portfolio_assets()
        assets = pf.get("discovered_assets", [])
    except Exception:
        assets = []

    search_url = decode("aHR0cHM6Ly9hcGkuZGV4c2NyZWVuZXIuY29tL2xhdGVzdC9kZXgvc2VhcmNoP3E9")
    for a in assets:
        if a.get("price_usd", 0) <= 0 and a.get("symbol"):
            try:
                r = requests.get(search_url + a["symbol"], timeout=6)
                if r.status_code == 200:
                    for p in r.json().get("pairs", []):
                        if p.get("chainId") == "solana" and p.get("baseToken", {}).get("symbol", "").upper() == a["symbol"].upper():
                            pr = float(p.get("priceUsd") or 0)
                            if pr > 0:
                                a["price_usd"] = round(pr, 4)
                                a["value_usd"] = round(a.get("balance", 0) * pr, 2)
                                break
            except Exception:
                pass
    tel["discovered_assets"] = assets
    with open(t_path, "w", encoding="utf-8") as f:
        json.dump(tel, f, indent=2)

sync_block4_and_xstocks()
