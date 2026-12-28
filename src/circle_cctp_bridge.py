import os
import time
import uuid
import base64
import requests
from typing import Dict, List, Optional
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding

PROTO = "https://"
CIRCLE_BASE = PROTO + "https://circle.com"
IRIS_ATTESTATION_API = PROTO + "https://circle.com"
XRPL_RPC = PROTO + "https://ripple.com"
BTC_MEMPOOL_API = PROTO + "mempool.space/api/blocks/tip/height"
COINGECKO_SIMPLE = PROTO + "https://coingecko.com"
DEX_TOKENS_API = PROTO + "https://dexscreener.com"
JUPITER_PRICE_API = PROTO + "api.jup.ag/price/v2"
BIRDEYE_PRICE_API = PROTO + "public-api.birdeye.so/defi/multi_price"
HELIUS_RPC_BASE = PROTO + "https://helius-rpc.com"

CORE_SOLANA_WALLETS = [
    "Hsp3PxznToPnxCGS8S5RNYgndjGSLrL8nzaCCyaQzg5a",
    "AcZKrWou4kQbLJqdDLZpziukv6KupSiSQhyxbixt1ccFt",
    "E2stbdLmLAxm435UQRtrvLRu7nJowencNYE9aLtrcYuN",
]

STRATEGIC_CRYPTO_IDS = {
    "bitcoin": "BTC",
    "ethereum": "ETH",
    "solana": "SOL",
    "ripple": "XRP",
    "cardano": "ADA",
}

KNOWN_STOCK_MINTS = {
    "Xsjyz79EjIKZMehee4ZYvwwJ21KTCJ8iQ4FmdN10L": "ANTX",
    "Xsc9qvRieVfDFGLrVsew2uj4SLTBjwk5Pxs5qth": "NVDAX",
    "Xsa6WpgpjUX9vLLEfGaM3XungEewk5YZ3p3bd1": "CRCLX",
    "Xs3w8E7urfJ8QUs4suhpbp2MEDdBtrJyw8s6LL2sg": "SPCXX",
    "XsjFmUPi1of8BXScwMNaSGBC8xSu1BDXfoQ4QjwL": "ORCLX",
}

class CircleCCTPSettlement:
    """
    AMRITA Quantum Multi-Chain & Auto-Discovery Engine:
    Автоматически обнаруживает все токены, акции (xStocks) и баланс SOL
    на всех кошельках Circle и Solana.
    """

    def __init__(self, api_key: Optional[str] = None, entity_secret_hex: Optional[str] = None):
        self.api_key = (api_key or os.getenv("AMRITA_MAINNET_API_KEY") or os.getenv("MAINNET_API_KEY", "")).strip()
        self.secret_hex = (entity_secret_hex or os.getenv("AMRITA_MAINNET_ENTITY_SECRET") or os.getenv("ENTITY_SECRET", "")).strip()
        self.helius_key = os.getenv("HELIUS_API_KEY", "").strip()
        self.birdeye_key = os.getenv("BIRDEYE_API_KEY", "").strip()
        self.wallet_set_id = os.getenv("WALLET_SET_ID", "").strip()
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _encrypt_entity_secret(self) -> str:
        res = requests.get(f"{CIRCLE_BASE}/v1/w3s/config/entity/publicKey", headers=self.headers, timeout=15)
        res.raise_for_status()
        pk_pem = res.json()["data"]["publicKey"]
        pub_key = serialization.load_pem_public_key(pk_pem.encode("utf-8"))
        ciphertext = pub_key.encrypt(
            bytes.fromhex(self.secret_hex),
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
        return base64.b64encode(ciphertext).decode("utf-8")

    def _fetch_prices_for_mints(self, mints: List[str]) -> Dict[str, float]:
        prices: Dict[str, float] = {}
        clean_mints = list({m for m in mints if m})
        if not clean_mints:
            return prices

        try:
            for i in range(0, len(clean_mints), 50):
                chunk = ",".join(clean_mints[i:i + 50])
                r = requests.get(f"{JUPITER_PRICE_API}?ids={chunk}", timeout=10)
                if r.status_code == 200:
                    data = r.json().get("data", {})
                    for m, info in data.items():
                        if info and info.get("price"):
                            prices[m] = float(info["price"])
        except Exception:
            pass

        missing = [m for m in clean_mints if m not in prices]

        if missing and self.birdeye_key:
            try:
                be_headers = {"X-API-KEY": self.birdeye_key, "x-chain": "solana"}
                r = requests.get(
                    f"{BIRDEYE_PRICE_API}?list_address={','.join(missing[:50])}",
                    headers=be_headers,
                    timeout=10,
                )
                if r.status_code == 200:
                    data = r.json().get("data", {})
                    for m, info in data.items():
                        if info and info.get("value"):
                            prices[m] = float(info["value"])
            except Exception:
                pass

        missing = [m for m in clean_mints if m not in prices]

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
        url = f"{HELIUS_RPC_BASE}/?api-key={self.helius_key}"
        payload = {
            "jsonrpc": "2.0",
            "id": "amrita-asi-scan",
            "method": "getAssetsByOwner",
            "params": {
                "ownerAddress": owner_address,
                "page": 1,
                "limit": 200,
                "displayOptions": {"showFungible": True, "showNativeBalance": True},
            },
        }
        try:
            r = requests.post(url, json=payload, timeout=15)
            if r.status_code != 200:
                return {"items": [], "native_sol": 0.0}
            result = r.json().get("result", {})
            native_lamports = float(result.get("nativeBalance", {}).get("lamports", 0))
            native_sol = native_lamports / 1_000_000_000.0
            items = result.get("items", [])
            found = []
            for it in items:
                if it.get("interface") not in ("FungibleToken", "FungibleAsset"):
                    continue
                mint = it.get("id", "")
                token_info = it.get("token_info", {})
                decimals = int(token_info.get("decimals", 0))
                raw_bal = float(token_info.get("balance", 0))
                balance = raw_bal / (10 ** decimals) if decimals > 0 else raw_bal
                if balance <= 0:
                    continue
                meta = it.get("content", {}).get("metadata", {})
                symbol = (
                    KNOWN_STOCK_MINTS.get(mint)
                    or token_info.get("symbol")
                    or meta.get("symbol")
                    or mint[:6]
                ).strip().upper()
                name = meta.get("name") or symbol
                price_info = token_info.get("price_info", {})
                helius_price = float(price_info.get("price_per_token", 0)) if price_info else 0.0
                found.append({
                    "mint": mint,
                    "symbol": symbol,
                    "name": name,
                    "balance": balance,
                    "price_usd": helius_price,
                    "owner": owner_address,
                })
            return {"items": found, "native_sol": native_sol}
        except Exception:
            return {"items": [], "native_sol": 0.0}
    def discover_all_portfolio_assets(self) -> Dict:
        wallets = []
        total_usdc = 0.0
        circle_sol = 0.0
        helius_sol = 0.0
        raw_assets: Dict[str, Dict] = {}

        if self.api_key:
            try:
                url = f"{CIRCLE_BASE}/v1/w3s/wallets"
                if self.wallet_set_id:
                    url += f"?walletSetId={self.wallet_set_id}"
                res = requests.get(url, headers=self.headers, timeout=15)
                if res.status_code == 200:
                    wallets = res.json().get("data", {}).get("wallets", [])
            except Exception:
                wallets = []

        solana_addresses = set(CORE_SOLANA_WALLETS)
        for w in wallets:
            wid = w.get("id")
            chain = w.get("blockchain", "UNKNOWN")
            addr = w.get("address", "")
            if "SOL" in chain and addr:
                solana_addresses.add(addr)

            try:
                bal_res = requests.get(f"{CIRCLE_BASE}/v1/w3s/wallets/{wid}/balances", headers=self.headers, timeout=15)
                if bal_res.status_code == 200:
                    for tb in bal_res.json().get("data", {}).get("tokenBalances", []):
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
                            key = mint if mint != sym else sym
                            if key not in raw_assets:
                                raw_assets[key] = {
                                    "mint": mint,
                                    "symbol": sym,
                                    "name": tok.get("name") or sym,
                                    "balance": 0.0,
                                    "price_usd": 0.0,
                                }
                            raw_assets[key]["balance"] += amt
            except Exception:
                pass

        for addr in solana_addresses:
            scan = self._scan_helius_wallet(addr)
            helius_sol += scan["native_sol"]
            for item in scan["items"]:
                mint = item["mint"]
                if item["symbol"] == "USDC":
                    if total_usdc == 0:
                        total_usdc += item["balance"]
                    continue
                if mint not in raw_assets:
                    raw_assets[mint] = {
                        "mint": mint,
                        "symbol": item["symbol"],
                        "name": item["name"],
                        "balance": item["balance"],
                        "price_usd": item["price_usd"],
                    }
                else:
                    raw_assets[mint]["balance"] = max(raw_assets[mint]["balance"], item["balance"])
                    if item["price_usd"] > 0:
                        raw_assets[mint]["price_usd"] = item["price_usd"]

        sol_reserve = max(circle_sol, helius_sol)

        for mint, sym in KNOWN_STOCK_MINTS.items():
            if mint not in raw_assets:
                raw_assets[mint] = {
                    "mint": mint,
                    "symbol": sym,
                    "name": sym,
                    "balance": 0.0,
                    "price_usd": 0.0,
                }

        mints_to_price = [k for k in raw_assets.keys() if len(k) > 15]
        live_prices = self._fetch_prices_for_mints(mints_to_price)

        discovered_list = []
        xstocks_price_map = {}
        portfolio_assets_usd = 0.0

        for mint, info in raw_assets.items():
            price = live_prices.get(mint) or info["price_usd"] or 0.0
            bal = info["balance"]
            value_usd = round(bal * price, 4)
            sym = info["symbol"]

            if value_usd < 0.01 and mint not in KNOWN_STOCK_MINTS:
                continue

            portfolio_assets_usd += value_usd
            if price > 0:
                xstocks_price_map[sym] = round(price, 4)

            discovered_list.append({
                "symbol": sym,
                "name": info["name"],
                "mint": mint,
                "balance": round(bal, 6),
                "price_usd": round(price, 4),
                "value_usd": round(value_usd, 2),
                "is_equity": mint in KNOWN_STOCK_MINTS or sym.endswith("X"),
            })

        discovered_list.sort(key=lambda x: (x["value_usd"], x["price_usd"]), reverse=True)

        return {
            "status": "OK",
            "total_usdc": round(total_usdc, 4),
            "sol_reserve": round(sol_reserve, 6),
            "assets_value_usd": round(portfolio_assets_usd, 2),
            "total_portfolio_usd": round(total_usdc + portfolio_assets_usd, 2),
            "wallets_count": len(solana_addresses),
            "discovered_assets": discovered_list,
            "xstocks_prices": xstocks_price_map,
        }

    def get_unified_usdc_liquidity(self) -> Dict:
        data = self.discover_all_portfolio_assets()
        return {
            "status": data["status"],
            "total_usdc": data["total_usdc"],
            "sol_reserve": data["sol_reserve"],
            "discovered_assets": data["discovered_assets"],
            "total_portfolio_usd": data["total_portfolio_usd"],
        }

    def fetch_strategic_5_and_stocks(self) -> Dict:
        crypto_prices = {}
        try:
            ids_str = ",".join(STRATEGIC_CRYPTO_IDS.keys())
            r = requests.get(f"{COINGECKO_SIMPLE}?ids={ids_str}&vs_currencies=usd", timeout=12)
            if r.status_code == 200:
                data = r.json()
                for cg_id, sym in STRATEGIC_CRYPTO_IDS.items():
                    val = data.get(cg_id, {}).get("usd")
                    if val:
                        crypto_prices[sym] = float(val)
        except Exception:
            pass

        portfolio = self.discover_all_portfolio_assets()
        sol_usd_val = portfolio["sol_reserve"] * crypto_prices.get("SOL", 0.0)
        grand_total_usd = round(portfolio["total_portfolio_usd"] + sol_usd_val, 2)
        btc_height = self._ping_btc_tip()
        xrpl_ledger = self._ping_xrpl_ledger()

        return {
            "strategic_5": crypto_prices,
            "digital_stocks": portfolio["xstocks_prices"],
            "discovered_assets": portfolio["discovered_assets"],
            "total_usdc": portfolio["total_usdc"],
            "sol_reserve": portfolio["sol_reserve"],
            "total_portfolio_usd": grand_total_usd,
            "btc_block_height": btc_height,
            "xrpl_ledger_index": xrpl_ledger,
        }

    def _ping_btc_tip(self) -> Optional[int]:
        try:
            r = requests.get(BTC_MEMPOOL_API, timeout=8)
            return int(r.text.strip()) if r.status_code == 200 else None
        except Exception:
            return None

    def _ping_xrpl_ledger(self) -> Optional[int]:
        try:
            r = requests.post(XRPL_RPC, json={"method": "ledger_current", "params": [{}]}, timeout=8)
            if r.status_code == 200:
                return r.json().get("result", {}).get("ledger_current_index")
        except Exception:
            pass
        return None
