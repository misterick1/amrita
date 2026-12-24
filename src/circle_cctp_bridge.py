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

# Официальные CCTP Domain IDs (Circle Cross-Chain Transfer Protocol)
CCTP_DOMAINS = {
    "ETHEREUM": 0,
    "AVALANCHE": 1,
    "OPTIMISM": 2,
    "ARBITRUM": 3,
    "SOLANA": 5,
    "BASE": 6,
    "POLYGON": 7,
}

class CircleCCTPSettlement:
    """
    Unified Cross-Chain Liquidity Field Engine (Circle W3S + CCTP + Arc Layer).
    Orchestrates native USDC burn-and-mint transfers between Solana and EVM/Banking rails.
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
    print(f"[AMRITA CCTP / ARC FIELD] Status: {field['status']} | Unified USDC: {field['total_usdc']}")
    for w in field["wallets"]:
        print(f"  - {w['chain']} ({w['address'][:8]}...): {w['usdc']} USDC")
