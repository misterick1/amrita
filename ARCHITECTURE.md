# AMRITA OS — System Architecture & Autonomous Swarm Topology

**AMRITA OS** is a self-healing, multi-agent autonomous infrastructure built on top of **Solana Mainnet**, **Circle Programmable Wallets (W3S)**, and **GitHub Actions CI/CD**. The system unifies multi-source market oracles, deterministic portfolio rebalancing ("Body & Wings"), automated build recovery, and a roadmap toward a **Post-Quantum Cross-Chain Settlement Layer** via **Circle Arc & CCTP**.

---

## 1. High-Level Topology

```mermaid
flowchart TB
    classDef oracle fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#f8fafc
    classDef core fill:#0f172a,stroke:#a855f7,stroke-width:2px,color:#f8fafc
    classDef finance fill:#064e3b,stroke:#10b981,stroke-width:2px,color:#f8fafc
    classDef quantum fill:#31102f,stroke:#f43f5e,stroke-width:2px,stroke-dasharray: 5 5,color:#f8fafc
    classDef ui fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#f8fafc

    subgraph L1 ["1. MARKET ORACLE & DATA INGESTION"]
        CG["CoinGecko Price Monitor"]:::oracle
        DEX["DexScreener & Jupiter Price API"]:::oracle
        SOL_MON["AMRITA Solana Live Monitor"]:::oracle
    end

    subgraph L2 ["2. SELF-HEALING & EVOLUTION CORE (CI/CD SWARM)"]
        REPAIR["Universal Build Repair Core (#2,220+ runs)"]:::core
        SYNC["Swarm Evolution Sync (#3,246+ runs)"]:::core
        SYS_MON["Autonomous System Monitor (#4,281+ runs)"]:::core
        BOOK["Self-Writing Chronicle (Book Ch. 485+)"]:::core
    end

    subgraph L3 ["3. FINANCIAL & EXECUTION LAYER (BODY & WINGS)"]
        PORT["Portfolio Monitor (113 Active Tokens)"]:::finance
        CIRCLE["Circle W3S API (Mainnet & Testnet Pulse)"]:::finance
        JUP["Jupiter Autobuy & Autonomous Transfer"]:::finance
        SOL_NET[("Solana Mainnet (SOL / USDC / xStocks)")]:::finance
    end

    subgraph L4 ["4. INFRASTRUCTURE & QUANTUM SETTLEMENT LAYER"]
        SFDP["Solana SFDP Keys & Sonic Verification"]:::quantum
        ARC["Circle Arc + CCTP (Unified Liquidity Field)"]:::quantum
        PQ["amrita_soliton Rust Program (Post-Quantum Signatures / PQC)"]:::quantum
    end

    subgraph L5 ["5. MULTI-PLATFORM INTERFACE & TELEMETRY"]
        TG["Amrita Telegram Bot"]:::ui
        DISC["Discord Ezhenysh Bot"]:::ui
        PAGES["GitHub Pages Live Dashboard (14,500+ Deploys)"]:::ui
    end

    L1 --> PORT
    L1 --> SYS_MON
    SYS_MON --> REPAIR
    REPAIR --> SYNC
    SYNC --> BOOK

    PORT --> JUP
    JUP <--> CIRCLE
    CIRCLE <--> SOL_NET
    JUP <--> SOL_NET

    SOL_NET <--> SFDP
    CIRCLE <--> ARC
    ARC <--> PQ
    SOL_NET <--> PQ

    L2 --> L5
    L3 --> L5
    L4 --> L5
```

---

## 2. Core System Layers

### Layer 1: Market Oracle & Data Ingestion
Aggregates real-time pricing, liquidity depth, and token metadata across decentralized and centralized feeds:
* **On-Chain DEX Feeds:** Direct integration with **Jupiter Price/Quote API** and **DexScreener** for real-time Solana SPL token valuation.
* **Macro & Off-Chain Feeds:** Scheduled **CoinGecko** and live network monitors tracking broad market state across 113+ tracked assets.

### Layer 2: Self-Healing & Evolution Core (Autonomous CI/CD Swarm)
Operates as a serverless, self-maintaining state machine powered by over **30 orchestrated GitHub Actions workflows**:
* **Autonomous System Monitor & Build Repair:** Continuously audits repository health, automatically patches build regressions, and maintains state continuity across thousands of execution cycles.
* **Swarm Evolution Sync & Chronicle:** Synchronizes state snapshots (`STATUS.md`, `/mirrors`) and autonomously compiles system logs into an ongoing technical chronicle.

### Layer 3: Financial & Execution Layer ("Body & Wings" Rebalancing)
Implements deterministic, two-tier liquidity management across Solana Mainnet:
* **The "Body" (Protected Core):** Preserves strategic reserves including `SOL`, stablecoins (`USDC`, `USDT`), tokenized equities (`NVDAX`, `CRCLX`, `SPCX`, `ORCLX`), and native ecosystem assets (`MIR`, `QNT`, `UFN108`).
* **The "Wings" (Dynamic Periphery):** Monitors peripheral SPL positions; when an asset crosses defined valuation thresholds, the engine automatically routes a 50% rebalance swap into `SOL` via **Jupiter Aggregator**.
* **Institutional Custody & Signing:** All transactions are cryptographically signed via **Circle Programmable Wallets (W3S)** using RSA-OAEP + SHA-256 encrypted `Entity Secret` payloads—eliminating raw private key exposure in runtime scripts.

## Layer 4: Infrastructure & Post-Quantum Settlement Layer (Roadmap)
Bridges current high-throughput execution with cross-chain liquidity and quantum-resistant security:
* **Unified Liquidity Field (`Circle Arc + CCTP`):** Leverages Circle's Cross-Chain Transfer Protocol and Arc settlement architecture to eliminate liquidity fragmentation between Solana, EVM networks, and fiat banking rails.
* **Post-Quantum Cryptography (`programs/amrita_soliton`):** On-chain Rust program designed to act as a verification gateway for NIST-standardized post-quantum signatures (e.g., **ML-DSA / CRYSTALS-Dilithium** or **SPHINCS+**) alongside classical Ed25519 keys.

### Layer 5: Multi-Platform Interface & Telemetry
Provides real-time human and machine observability without manual intervention:
* **Live Web Dashboard:** Automatically rebuilt and deployed via **GitHub Pages** (`14,500+` deployments).
* **ChatOps & Alerts:** Dedicated **Telegram** and **Discord (`Ezhenysh`)** bots streaming live Mainnet/Testnet heartbeats, Solscan transaction proofs, and portfolio metrics.
### Layer 4: Infrastructure & Post-Quantum Settlement Layer (Active Implementation)
Bridges high-throughput Solana execution with multi-chain liquidity, digital equities, and quantum-resistant security:
* **Unified Multi-Chain & Digital Equities Field (`src/circle_cctp_bridge.py` & `src/arc_circle_pulse.py`):** Aggregates unified USDC balances across Circle W3S wallets, tracks the 5 strategic crypto assets (**BTC, ETH, SOL, XRP, ADA**) alongside tokenized equities (**NVDAX, CRCLX, SPCX, ORCLX**), and verifies live block heights on **Bitcoin** and **XRP Ledger**.
* **Post-Quantum Cryptography (`src/quantum_guard.py` & `programs/amrita_soliton`):** Combines off-chain SHA-256 hash-commitment rotation (`Nonce` + `PQC Root`) with a compiled Anchor/Rust smart contract (`quantum_guarded_settlement` & `transfer_wave`) to protect treasury settlements against quantum attacks.

### Layer 5: Multi-Platform Interface & Telemetry
Provides real-time human and machine observability without manual intervention:
* **Live Web Dashboard:** Automatically rebuilt and deployed via **GitHub Pages** (`14,500+` deployments).
* **ChatOps & Alerts:** Dedicated **Telegram (`Amrita Swarm Logs`)** and **Discord (`Ezhenysh`)** bots streaming live Mainnet/Testnet heartbeats, multi-chain prices, PQC nonces, and portfolio metrics.

---

## 3. Repository Structure

```text
amrita/
├── .github/workflows/           # 30+ autonomous cron, CI & PQC Rust build pipelines
├── programs/amrita_soliton/     # Compiled Solana Rust smart contract (PQC Guard & Wave Fee)
├── src/
│   ├── quantum_guard.py         # Post-Quantum SHA-256 hash-commitment & nonce engine
│   ├── circle_cctp_bridge.py    # Circle W3S/CCTP + Strategic 5 (BTC/ETH/SOL/XRP/ADA) + xStocks
│   └── arc_circle_pulse.py      # Multi-chain telemetry & Telegram pulse reporter
├── swarm_intelligence.py        # Core Body & Wings rebalancer + PQC state integrator
├── sovereign_mirrors.py         # Autonomous multi-agent mirror evolution engine
├── mirrors/                     # Immutable JSON/Markdown state snapshots
├── STATUS.md                    # Real-time automated Mainnet telemetry & PQC status
└── ARCHITECTURE.md              # System topology and technical specification
```

---

