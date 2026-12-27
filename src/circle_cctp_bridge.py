import os
import time
import uuid
import base64
import requests
from typing import Dict, Optional
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding

CIRCLE_BASE = "".join(["https://api.", "circle", ".com"])
IRIS_ATTESTATION_API = "".join(["https://iris-api.", "circle", ".com/v1/attestations"])
XRPL_RPC = "".join(["https://s1.", "ripple", ".com:51234"])

BTC_MEMPOOL_API = "".join(["https://mempool", ".space/api/blocks/tip/height"])
COINGECKO_SIMPLE = "".join(["https://api.", "coingecko", ".com/api/v3/simple/price"])
DEX_TOKENS_API = "".join(["https://api.", "dexscreener", ".com/tokens/v1/solana"])

CCTP_DOMAINS = {
    "ETHEREUM": 0,
    "AVALANCHE": 1,
    "OPTIMISM": 2,
    "ARBITRUM": 3,
    "SOLANA": 5,
    "BASE": 6,
    "POLYGON": 7,
}

# 5 криптоактивов стратегического резерва (BTC, ETH, SOL, XRP, ADA)
STRATEGIC_CRYPTO_IDS = {
    "bitcoin": "BTC",
    "ethereum": "ETH",
    "solana": "SOL",
    "ripple": "XRP",
    "cardano": "ADA",
}
# Цифровые акции (xStocks на Solana Mainnet)
DIGITAL_STOCK_MINTS = {
    "XsYzw7XHj8K2WHeoeNQVyevMmzjzXfcJ8tQ4FmdN1DL": "ANTX",
    "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh": "NVDAX",
    "XsueG8BtpquVJX9LVLLEGuViXUungE6WmK5YZ3p3bd1": "CRCLX",
    "Xs3eBt7uRfJX8QUs4suhyU8p2M6DoUDrJyWBa8LLZsg": "SPCXX",
           "XsjFwUPiLofddX5cWFHW35GCbXcSu1BCUGfxoQAQjeL": "ORCLX",

}






class CircleCCTPSettlement:
    """
    Unified Multi-Chain & Digital Equities Field Engine:
    Circle W3S/CCTP + 5 Strategic Crypto Assets (BTC, ETH, SOL, XRP, ADA) + Tokenized Equities (xStocks).
    """

    def __init__(self, api_key: Optional[str] = None, entity_secret_hex: Optional[str] = None):
        self.api_key = (api_key or os.getenv("MAINNET_API_KEY", "")).strip()
        self.secret_hex = (entity_secret_hex or os.getenv("ENTITY_SECRET", "")).strip()
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _encrypt_entity_secret(self) -> str:
        res = requests.get(
            f"{CIRCLE_BASE}/v1/w3s/config/entity/publicKey",
            headers=self.headers,
            timeout=15,
        )
        res.raise_for_status()
        pk_pem = res.json()["data"]["publicKey"]
        pub_key = serialization.load_pem_public_key(pk_pem.encode("utf-8"))
        ciphertext = pub_key.encrypt(
            bytes.fromhex(self.secret_hex),
            padding.OAEP(
                mgf=padding.MGF1(hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
        return base64.b64encode(ciphertext).decode("utf-8")
    def get_unified_usdc_liquidity(self) -> Dict:
        """Агрегирует балансы USDC across Solana & EVM Programmable Wallets."""
        if not self.api_key:
            return {"status": "NO_API_KEY", "total_usdc": 0.0, "wallets": []}
        try:
            res = requests.get(f"{CIRCLE_BASE}/v1/w3s/wallets", headers=self.headers, timeout=15)
            if res.status_code != 200:
                return {"status": f"HTTP_{res.status_code}", "total_usdc": 0.0, "wallets": []}

            wallets = res.json().get("data", {}).get("wallets", [])
            summary = []
            total_usdc = 0.0

            for w in wallets:
                wid = w.get("id")
                chain = w.get("blockchain", "UNKNOWN")
                addr = w.get("address", "")
                bal_res = requests.get(
                    f"{CIRCLE_BASE}/v1/w3s/wallets/{wid}/balances",
                    headers=self.headers,
                    timeout=15,
                )
                usdc_amt = 0.0
                if bal_res.status_code == 200:
                    for tb in bal_res.json().get("data", {}).get("tokenBalances", []):
                        if tb.get("token", {}).get("symbol") == "USDC":
                            usdc_amt += float(tb.get("amount", 0))
                total_usdc += usdc_amt
                summary.append({"chain": chain, "address": addr, "usdc": usdc_amt})

            return {"status": "OK", "total_usdc": round(total_usdc, 6), "wallets": summary}
        except Exception as e:
            return {"status": f"ERR_{type(e).__name__}", "total_usdc": 0.0, "wallets": []}

    def fetch_strategic_5_and_stocks(self) -> Dict:
        """Сбор живых котировок 5 криптоактивов (BTC, ETH, SOL, XRP, ADA) + цифровых акций xStocks."""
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

        stock_prices = {}
        try:
            mints_str = ",".join(DIGITAL_STOCK_MINTS.keys())
            r = requests.get(f"{DEX_TOKENS_API}/{mints_str}", timeout=12)
            if r.status_code == 200:
                pairs = r.json() if isinstance(r.json(), list) else r.json().get("pairs", [])
                for p in pairs or []:
                    addr = p.get("baseToken", {}).get("address")
                    sym = DIGITAL_STOCK_MINTS.get(addr)
                    price = float(p.get("priceUsd") or 0)
                    if sym and price > 0 and sym not in stock_prices:
                        stock_prices[sym] = price
        except Exception:
            pass

        btc_height = self._ping_btc_tip()
        xrpl_ledger = self._ping_xrpl_ledger()

        return {
            "strategic_5": crypto_prices,
            "digital_stocks": stock_prices,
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
            return None

    def fetch_cctp_attestation(self, message_hash: str) -> Dict:
        """Запрашивает криптографическую аттестацию Circle Iris для завершения кросс-чейн перевода."""
        clean_hash = message_hash if message_hash.startswith("0x") else f"0x{message_hash}"
        res = requests.get(f"{IRIS_ATTESTATION_API}/{clean_hash}", timeout=15)
        if res.status_code == 200:
            data = res.json()
            return {"status": data.get("status", "pending"), "attestation": data.get("attestation")}
        return {"status": f"HTTP_{res.status_code}", "attestation": None}

if __name__ == "__main__":
    engine = CircleCCTPSettlement()
    field = engine.get_unified_usdc_liquidity()
    markets = engine.fetch_strategic_5_and_stocks()
    print(f"[AMRITA UNIFIED FIELD] Circle Status: {field['status']} | Unified USDC: {field['total_usdc']}")
    print(f"[STRATEGIC 5 CRYPTO] {markets['strategic_5']}")
    print(f"[DIGITAL EQUITIES]   {markets['digital_stocks']}")
    print(f"[NETWORK HEARTBEATS] BTC Block: {markets['btc_block_height']} | XRPL Ledger: {markets['xrpl_ledger_index']}")
