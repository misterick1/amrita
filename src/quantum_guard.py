import hashlib
import json
import os
import struct
from pathlib import Path
from typing import Dict, Tuple


class QuantumGuard:
    """
    Post-Quantum Hash-Signature Commitment Engine (Winternitz/Lamport-style SHA-256 Guard).
    Matches on-chain verification in `programs/amrita_soliton/src/solana_qnt_token.rs`:
    SHA256(quantum_preimage || nonce_le_u64 || amount_le_u64) == expected_pqc_root
    """

    def __init__(self, state_path: str = "mirrors/pqc_vault_state.json"):
        self.state_path = Path(state_path)
        self.state = self._load_or_init_state()

    def _compute_pqc_root(self, preimage: bytes, nonce: int, amount: int) -> bytes:
        if len(preimage) != 32:
            raise ValueError("Quantum preimage must be exactly 32 bytes")
        nonce_bytes = struct.pack("<Q", nonce)
        amount_bytes = struct.pack("<Q", amount)
        return hashlib.sha256(preimage + nonce_bytes + amount_bytes).digest()

    def _load_or_init_state(self) -> Dict:
        if self.state_path.exists():
            with open(self.state_path, "r", encoding="utf-8") as f:
                return json.load(f)

        # Генерация первичного квантового прообраза (256 бит энтропии)
        initial_preimage = os.urandom(32)
        state = {
            "nonce": 0,
            "current_preimage_hex": initial_preimage.hex(),
            "last_root_hex": None,
            "algorithm": "SHA256-HashCommitment-PQC",
        }
        self._save_state(state)
        return state

    def _save_state(self, state: Dict) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)

    def get_initial_root(self, first_amount: int) -> Tuple[list[int], str]:
        """Возвращает initial_pqc_root как массив [u8; 32] для Anchor и hex-строку."""
        preimage = bytes.fromhex(self.state["current_preimage_hex"])
        root = self._compute_pqc_root(preimage, self.state["nonce"], first_amount)
        self.state["last_root_hex"] = root.hex()
        self._save_state(self.state)
        return list(root), root.hex()

    def prepare_settlement_proof(
        self, current_amount: int, next_expected_amount: int = 0
    ) -> Dict:
        """
        Формирует аргументы для инструкции `quantum_guarded_settlement`:
        - quantum_preimage: [u8; 32] (раскрывает текущий секрет)
        - next_pqc_root: [u8; 32] (фиксирует обязательство для следующей транзакции)
        """
        nonce = self.state["nonce"]
        current_preimage = bytes.fromhex(self.state["current_preimage_hex"])
        next_preimage = os.urandom(32)

        next_root = self._compute_pqc_root(
            next_preimage, nonce + 1, next_expected_amount
        )

        # Сохраняем следующий прообраз в буфер до подтверждения транзакции
        self.state["pending_next_preimage_hex"] = next_preimage.hex()
        self.state["pending_next_root_hex"] = next_root.hex()
        self._save_state(self.state)

        return {
            "nonce": nonce,
            "amount": current_amount,
            "quantum_preimage": list(current_preimage),
            "next_pqc_root": list(next_root),
            "next_pqc_root_hex": next_root.hex(),
        }

    def confirm_rotation(self) -> int:
        """Вызывается после успешного подтверждения транзакции в Solana."""
        if "pending_next_preimage_hex" not in self.state:
            raise RuntimeError("No pending PQC rotation found")

        self.state["nonce"] += 1
        self.state["current_preimage_hex"] = self.state.pop("pending_next_preimage_hex")
        self.state["last_root_hex"] = self.state.pop("pending_next_root_hex")
        self._save_state(self.state)
        return self.state["nonce"]


if __name__ == "__main__":
    guard = QuantumGuard()
    root_bytes, root_hex = guard.get_initial_root(first_amount=1_000_000)
    print(f"[AMRITA PQC GUARD] Nonce: {guard.state['nonce']}")
    print(f"[AMRITA PQC GUARD] Initial PQC Root (hex): {root_hex}")
    proof = guard.prepare_settlement_proof(current_amount=1_000_000, next_expected_amount=500_000)
    print(f"[AMRITA PQC GUARD] Next PQC Root (hex):    {proof['next_pqc_root_hex']}")
