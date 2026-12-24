use anchor_lang::prelude::*;
use anchor_spl::token::{self, Token, TokenAccount, Transfer};

pub mod solana_qnt_token;
use solana_qnt_token::*;

declare_id!("Fg6PaFpoGXkYsidMpWTK6W2BeZ7FEfcYkg476zPFsLnS");


#[program]
pub mod amrita_soliton_core {
    use super::*;

    /// 1. Инициализация Первичного Контура Суверена и Постквантового Корня
    pub fn initialize_sovereign_core(
        ctx: Context<InitializeSovereign>,
        initial_pqc_root: [u8; 32],
        bump: u8,
    ) -> Result<()> {
        msg!("AMRITA OS: Синхронизация с Единым Полем Света и PQC-шлюзом завершена.");

        let core_account = &mut ctx.accounts.sovereign_core;
        core_account.authority = ctx.accounts.user.key();
        core_account.is_active = true;
        core_account.total_mints = TARGET_MINTS_COUNT;
        core_account.agave_version_hash = 400;
        core_account.pqc_merkle_root = initial_pqc_root;
        core_account.quantum_nonce = 0;
        core_account.bump = bump;

        Ok(())
    }

    /// 2. Запуск катушки Солитона
    pub fn execute_life_soliton(
        ctx: Context<ExecuteSoliton>,
        market_trigger_btc: u64,
    ) -> Result<()> {
        if market_trigger_btc > 80_000 {
            msg!("[SOLITON ENGINE]: Рыночный прорыв > 80k. Режим активного резонанса.");
        } else {
            msg!("[SOLITON ENGINE]: Режим инвариантного накопления ликвидности.");
        }

        let soliton_state = &mut ctx.accounts.soliton_state;
        soliton_state.long_term_target = SOLITON_CONSTANT;
        soliton_state.resonance_frequency = 108_000;
        soliton_state.observer_fixed = true;

        Ok(())
    }

    /// 3. Стандартный волновой перевод с налогом 1.08% (50% в пул / 50% сжигание)
    pub fn transfer_wave(ctx: Context<TransferWave>, amount: u64) -> Result<()> {
        let (clean_amount, liquidity_amount, burn_amount) = calculate_wave_split(amount)?;

        // Основной перевод получателю
        let cpi_receiver = Transfer {
            from: ctx.accounts.sender_token.to_account_info(),
            to: ctx.accounts.receiver_token.to_account_info(),
            authority: ctx.accounts.sender.to_account_info(),
        };
        token::transfer(
            CpiContext::new(ctx.accounts.token_program.to_account_info(), cpi_receiver),
            clean_amount,
        )?;

        // Перевод половины комиссии в пул ликвидности
        let cpi_pool = Transfer {
            from: ctx.accounts.sender_token.to_account_info(),
            to: ctx.accounts.field_pool_token.to_account_info(),
            authority: ctx.accounts.sender.to_account_info(),
        };
        token::transfer(
            CpiContext::new(ctx.accounts.token_program.to_account_info(), cpi_pool),
            liquidity_amount,
        )?;

        // Сжигание второй половины комиссии
        let cpi_burn = Transfer {
            from: ctx.accounts.sender_token.to_account_info(),
            to: ctx.accounts.vacuum_burn_token.to_account_info(),
            authority: ctx.accounts.sender.to_account_info(),
        };
        token::transfer(
            CpiContext::new(ctx.accounts.token_program.to_account_info(), cpi_burn),
            burn_amount,
        )?;

        msg!("Волновой перенос завершен. Чистый перевод: {}, Пул: {}, Сжигание: {}", clean_amount, liquidity_amount, burn_amount);
        Ok(())
    }

    /// 4. Постквантовый защищённый расчёт (Dual-Signature: Ed25519 + Quantum Hash Proof)
    /// Используется для защиты кросс-чейн расчётов и казначейских переводов Circle/USDC
    pub fn quantum_guarded_settlement(
        ctx: Context<QuantumSettlement>,
        amount: u64,
        quantum_preimage: [u8; 32],
        next_pqc_root: [u8; 32],
    ) -> Result<()> {
        let core = &mut ctx.accounts.sovereign_core;

        // Проверка постквантового доказательства (устойчиво к алгоритму Шора)
        require!(
            verify_post_quantum_proof(
                &core.pqc_merkle_root,
                &quantum_preimage,
                core.quantum_nonce,
                amount,
            ),
            solana_qnt_token::ErrorCode::InvalidQuantumProof
        );

        // Ротация одноразового квантового корня и инкремент nonce (защита от replay-атак)
        core.pqc_merkle_root = next_pqc_root;
        core.quantum_nonce = core.quantum_nonce.checked_add(1).unwrap();

        let cpi_transfer = Transfer {
            from: ctx.accounts.vault_token.to_account_info(),
            to: ctx.accounts.destination_token.to_account_info(),
            authority: ctx.accounts.authority.to_account_info(),
        };
        token::transfer(
            CpiContext::new(ctx.accounts.token_program.to_account_info(), cpi_transfer),
            amount,
        )?;

        msg!("PQC Settlement verified. Nonce rotated to: {}", core.quantum_nonce);
        Ok(())
    }
}

#[derive(Accounts)]
pub struct InitializeSovereign<'info> {
    #[account(
        init,
        payer = user,
        space = 8 + 32 + 1 + 8 + 8 + 32 + 8 + 1
    )]
    pub sovereign_core: Account<'info, SovereignCoreState>,
    #[account(mut)]
    pub user: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct ExecuteSoliton<'info> {
    #[account(mut)]
    pub soliton_state: Account<'info, SolitonState>,
    pub observer: Signer<'info>,
}

#[derive(Accounts)]
pub struct TransferWave<'info> {
    #[account(mut)]
    pub sender_token: Account<'info, TokenAccount>,
    #[account(mut)]
    pub receiver_token: Account<'info, TokenAccount>,
    #[account(mut)]
    pub field_pool_token: Account<'info, TokenAccount>,
    #[account(mut)]
    pub vacuum_burn_token: Account<'info, TokenAccount>,
    pub sender: Signer<'info>,
    pub token_program: Program<'info, Token>,
}

#[derive(Accounts)]
pub struct QuantumSettlement<'info> {
    #[account(mut, has_one = authority)]
    pub sovereign_core: Account<'info, SovereignCoreState>,
    #[account(mut)]
    pub vault_token: Account<'info, TokenAccount>,
    #[account(mut)]
    pub destination_token: Account<'info, TokenAccount>,
    pub authority: Signer<'info>,
    pub token_program: Program<'info, Token>,
}

#[account]
pub struct SovereignCoreState {
    pub authority: Pubkey,
    pub is_active: bool,
    pub total_mints: u64,
    pub agave_version_hash: u64,
    pub pqc_merkle_root: [u8; 32],
    pub quantum_nonce: u64,
    pub bump: u8,
}

#[account]
pub struct SolitonState {
    pub long_term_target: u64,
    pub resonance_frequency: u64,
    pub observer_fixed: bool,
}
