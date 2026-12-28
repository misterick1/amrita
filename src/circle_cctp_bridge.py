import os, base64, requests
from typing import Dict, List, Optional
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding

CIRCLE_BASE = "https://api.circle.com"
XRPL_RPC = "https://s1.ripple.com:51234"
BTC_MEMPOOL_API = "https://mempool.space/api/blocks/tip/height"
COINGECKO_SIMPLE = "https://api.coingecko.com/api/v3/simple/price"
DEX_TOKENS_API = "https://api.dexscreener.com/latest/dex/tokens"
JUPITER_PRICE_API = "https://api.jup.ag/price/v2"
BIRDEYE_PRICE_API = "https://public-api.birdeye.so/defi/multi_price"
HELIUS_RPC_BASE = "https://mainnet.helius-rpc.com"

STRATEGIC_CRYPTO_IDS = {"bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL", "ripple": "XRP", "cardano": "ADA"}
KNOWN_STOCK_MINTS = {
    "Xsjyz79EjIKZMehee4ZYvwwJ21KTCJ8iQ4FmdN10L": "ANTX",
    "Xsc9qvRieVfDFGLrVsew2uj4SLTBjwk5Pxs5qth": "NVDAX",
    "Xsa6WpgpjUX9vLLEfGaM3XungEewk5YZ3p3bd1": "CRCLX",
    "Xs3w8E7urfJ8QUs4suhpbp2MEDdBtrJyw8s6LL2sg": "SPCXX",
    "XsjFmUPi1of8BXScwMNaSGBC8xSu1BDXfoQ4QjwL": "ORCLX",
}

class CircleCCTPSettlement:
    def __init__(self, api_key: Optional[str] = None, entity_secret_hex: Optional[str] = None):
        self.api_key = (api_key or os.getenv("MAINNET_API_KEY") or os.getenv("AMRITA_MAINNET_API_KEY", "")).strip()
        self.secret_hex = (entity_secret_hex or os.getenv("ENTITY_SECRET") or os.getenv("AMRITA_MAINNET_ENTITY_SECRET", "")).strip()
        self.helius_key = os.getenv("HELIUS_API_KEY", "").strip()
        self.birdeye_key = os.getenv("BIRDEYE_API_KEY", "").strip()
        self.wallet_set_id = os.getenv("WALLET_SET_ID", "").strip()
        self.headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json", "Accept": "application/json"}

    def _fetch_prices_for_mints(self, mints: List[str]) -> Dict[str, float]:
        prices: Dict[str, float] = {}
        clean = list({m for m in mints if m})
        if not clean:
            return prices
        try:
            for i in range(0, len(clean), 50):
                r = requests.get(f"{JUPITER_PRICE_API}?ids={','.join(clean[i:i+50])}", timeout=10)
                if r.status_code == 200:
                    for m, info in r.json().get("data", {}).items():
                        if info and info.get("price"):
                            prices[m] = float(info["price"])
        except Exception:
            pass
        missing = [m for m in clean if m not in prices]
        if missing and self.birdeye_key:
            try:
                r = requests.get(f"{BIRDEYE_PRICE_API}?list_address={','.join(missing[:50])}", headers={"X-API-KEY": self.birdeye_key, "x-chain": "solana"}, timeout=10)
                if r.status_code == 200:
                    for m, info in r.json().get("data", {}).items():
                        if info and info.get("value"):
                            prices[m] = float(info["value"])
            except Exception:
                pass
        missing = [m for m in clean if m not in prices]
        if missing:
            try:
                r = requests.get(f"{DEX_TOKENS_API}/{','.join(missing[:30])}", timeout=12)
                if r.status_code == 200:
                    pairs = r.json() if isinstance(r.json(), list) else r.json().get("pairs", [])
                    for p in pairs or []:
                        addr = p.get("baseToken", {}).get("address")
                        price = float(p.get("priceUsd") or 0)
                        if addr and price > 0 and addr not in prices:
                            prices[addr] = price
            except Exception:
                pass
        return prices

    def _scan_helius_wallet(self, owner_address: str) -> Dict:
        if not self.helius_key or not owner_address:
            return {"items": [], "native_sol": 0.0}
        try:
            r = requests.post(f"{HELIUS_RPC_BASE}/?api-key={self.helius_key}", json={"jsonrpc": "2.0", "id": "asi", "method": "getAssetsByOwner", "params": {"ownerAddress": owner_address, "page": 1, "limit": 200, "displayOptions": {"showFungible": True, "showNativeBalance": True}}}, timeout=15)
            if r.status_code != 200:
                return {"items": [], "native_sol": 0.0}
            res = r.json().get("result", {})
            native_sol = float(res.get("nativeBalance", {}).get("lamports", 0)) / 1e9
            found = []
            for it in res.get("items", []):
                if it.get("interface") not in ("FungibleToken", "FungibleAsset"):
                    continue
                mint = it.get("id", "")
                ti = it.get("token_info", {})
                dec = int(ti.get("decimals", 0))
                bal = float(ti.get("balance", 0)) / (10 ** dec) if dec > 0 else float(ti.get("balance", 0))
                if bal <= 0:
                    continue
                meta = it.get("content", {}).get("metadata", {})
                sym = (KNOWN_STOCK_MINTS.get(mint) or ti.get("symbol") or meta.get("symbol") or mint[:6]).strip().upper()
                hp = float(ti.get("price_info", {}).get("price_per_token", 0)) if ti.get("price_info") else 0.0
                found.append({"mint": mint, "symbol": sym, "name": meta.get("name") or sym, "balance": bal, "price_usd": hp})
            return {"items": found, "native_sol": native_sol}
        except Exception:
            return {"items": [], "native_sol": 0.0}

    def discover_all_portfolio_assets(self) -> Dict:
        wallets, total_usdc, circle_sol, helius_sol, raw = [], 0.0, 0.0, 0.0, {}
        if self.api_key:
            try:
                u = f"{CIRCLE_BASE}/v1/w3s/wallets" + (f"?walletSetId={self.wallet_set_id}" if self.wallet_set_id else "")
                r = requests.get(u, headers=self.headers, timeout=15)
                if r.status_code == 200:
                    wallets = r.json().get("data", {}).get("wallets", [])
            except Exception:
                pass
        sol_addrs = set()
        for w in wallets:
            wid, chain, addr = w.get("id"), w.get("blockchain", ""), w.get("address", "")
            if "SOL" in chain and addr:
                sol_addrs.add(addr)
            try:
                br = requests.get(f"{CIRCLE_BASE}/v1/w3s/wallets/{wid}/balances", headers=self.headers, timeout=15)
                if br.status_code == 200:
                    for tb in br.json().get("data", {}).get("tokenBalances", []):
                        tok = tb.get("token", {})
                        sym = (tok.get("symbol") or "UNKNOWN").upper()
                        amt = float(tb.get("amount", 0))
                        mint = tok.get("tokenAddress") or sym
                        if amt <= 0:
                            continue
                        if sym == "USDC":
                            total_usdc += amt
                        elif sym == "SOL":
                            circle_sol += amt
                        else:
                            k = mint if mint != sym else sym
                            raw.setdefault(k, {"mint": mint, "symbol": sym, "name": tok.get("name") or sym, "balance": 0.0, "price_usd": 0.0})
                            raw[k]["balance"] += amt
            except Exception:
                pass
        for addr in sol_addrs:
            scan = self._scan_helius_wallet(addr)
            helius_sol += scan["native_sol"]
            for it in scan["items"]:
                m = it["mint"]
                if it["symbol"] == "USDC":
                    if total_usdc == 0:
                        total_usdc += it["balance"]
                    continue
                if m not in raw:
                    raw[m] = it
                else:
                    raw[m]["balance"] = max(raw[m]["balance"], it["balance"])
                    if it["price_usd"] > 0:
                        raw[m]["price_usd"] = it["price_usd"]
        sol_reserve = max(circle_sol, helius_sol)
        for m, sym in KNOWN_STOCK_MINTS.items():
            raw.setdefault(m, {"mint": m, "symbol": sym, "name": sym, "balance": 0.0, "price_usd": 0.0})
        prices = self._fetch_prices_for_mints([k for k in raw if len(k) > 15])
        disc, xmap, assets_usd = [], {}, 0.0
        for m, info in raw.items():
            p = prices.get(m) or info["price_usd"] or 0.0
            val = round(info["balance"] * p, 4)
            if val < 0.01 and m not in KNOWN_STOCK_MINTS:
                continue
            assets_usd += val
            if p > 0:
                xmap[info["symbol"]] = round(p, 4)
            disc.append({"symbol": info["symbol"], "name": info["name"], "mint": m, "balance": round(info["balance"], 6), "price_usd": round(p, 4), "value_usd": round(val, 2)})
        disc.sort(key=lambda x: (x["value_usd"], x["price_usd"]), reverse=True)
        return {"status": "OK", "total_usdc": round(total_usdc, 4), "sol_reserve": round(sol_reserve, 6), "total_portfolio_usd": round(total_usdc + assets_usd, 2), "discovered_assets": disc, "xstocks_prices": xmap}


    def get_unified_usdc_liquidity(self) -> Dict:
        d = self.discover_all_portfolio_assets()
        return {'status': d['status'], 'total_usdc': d['total_usdc'], 'sol_reserve': d['sol_reserve'], 'discovered_assets': d['discovered_assets'], 'total_portfolio_usd': d['total_portfolio_usd']}

    def fetch_strategic_5_and_stocks(self) -> Dict:
        cp = {}
        try:
            r = requests.get(f"{COINGECKO_SIMPLE}?ids={','.join(STRATEGIC_CRYPTO_IDS.keys())}&vs_currencies=usd", timeout=12)
            if r.status_code == 200:
                for cid, sym in STRATEGIC_CRYPTO_IDS.items():
                    if r.json().get(cid, {}).get("usd"):
                        cp[sym] = float(r.json()[cid]["usd"])
        except Exception:
            pass
        pf = self.discover_all_portfolio_assets()
        try:
            btc = int(requests.get(BTC_MEMPOOL_API, timeout=8).text.strip())
        except Exception:
            btc = None
        try:
            xrpl = requests.post(XRPL_RPC, json={"method": "ledger_current", "params": [{}]}, timeout=8).json().get("result", {}).get("ledger_current_index")
        except Exception:
            xrpl = None
        return {"strategic_5": cp, "digital_stocks": pf["xstocks_prices"], "discovered_assets": pf["discovered_assets"], "total_usdc": pf["total_usdc"], "sol_reserve": pf["sol_reserve"], "total_portfolio_usd": round(pf["total_portfolio_usd"] + pf["sol_reserve"] * cp.get("SOL", 0.0), 2), "btc_block_height": btc, "xrpl_ledger_index": xrpl}
