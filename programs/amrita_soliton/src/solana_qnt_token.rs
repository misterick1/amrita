use anchor_lang::prelude::*;
use anchor_lang::solana_program::hash::hashv;

/// Константы протокола AMRITA
pub const WAVE_FEE_BPS: u64 = 108; // 1.08% комиссия
pub const BPS_DENOMINATOR: u64 = 10_000;
pub const TARGET_MINTS_COUNT: u64 = 109;
pub const SOLITON_CONSTANT: u64 = 108;

/// Чистый расчёт распределения комиссии (50% в пул ликвидности, 50% на сжигание)
pub fn calculate_wave_split(amount: u64) -> Result<(u64, u64, u64)> {
    let total_fee = amount
        .checked_mul(WAVE_FEE_BPS)
        .ok_or(ErrorCode::MathOverflow)?
        .checked_div(BPS_DENOMINATOR)
        .ok_or(ErrorCode::MathOverflow)?;

    let burn_amount = total_fee / 2;
    let liquidity_amount = total_fee.saturating_sub(burn_amount);
    let clean_amount = amount
        .checked_sub(total_fee)
        .ok_or(ErrorCode::MathOverflow)?;

    Ok((clean_amount, liquidity_amount, burn_amount))
}

/// Постквантовая верификация (Hash-Based Commitment / One-Time Quantum Guard)
/// Проверяет, что SHA-256(quantum_preimage || nonce || amount) совпадает с зафиксированным квантовым корнем
pub fn verify_post_quantum_proof(
    expected_pqc_root: &[u8; 32],
    quantum_preimage: &[u8; 32],
    nonce: u64,
    amount: u64,
) -> bool {
    let nonce_bytes = nonce.to_le_bytes();
    let amount_bytes = amount.to_le_bytes();
    let computed_hash = hashv(&[quantum_preimage, &nonce_bytes, &amount_bytes]);
    computed_hash.to_bytes() == *expected_pqc_root
}

#[error_code]
pub enum ErrorCode {
    #[msg("Arithmetic overflow in wave fee calculation")]
    MathOverflow,
    #[msg("Post-Quantum cryptographic proof verification failed")]
    InvalidQuantumProof,
    #[msg("Replay attack detected: quantum nonce mismatch")]
    InvalidQuantumNonce,
}
