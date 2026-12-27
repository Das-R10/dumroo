# FactorLens — 5-Factor Quantitative Trading Decision System

**Dumroo Hackathon 2026 · Problem 1 (Finance)**

FactorLens is a deterministic, explainable, leak-free **5-factor daily trading decision and backtesting workbench** for **SPDR S&P 500 ETF Trust (`SPY`, US Equities — NYSE Arca)**, defaulting to **`long_only`** (`BUY` / `SELL` / `STAY OUT`) with capital preservation as the primary objective.

> **Disclaimer:** Historical research/simulation tool only — zero real money, zero live broker execution, zero guarantee of future profitability.

---

## Five Orthogonal Factors (`[-1, +1]`, Strictly Causal)

| ID | Factor | Dimension | Data Source | Weight | VIF (Train) |
| :--- | :--- | :--- | :--- | :---: | :---: |
| **F1** | Risk-Adjusted Trend Efficiency | Trend & Persistence | `SPY` Adj. OHLCV (`EMA50/200`, `ATR14`, `sER20`) | 25% | 1.64 |
| **F2** | Short-Horizon Exhaustion | Short-Term Mean Reversion | `SPY` Adj. Close (`5d` log-ret `shift(1)` 60d z-score) | 15% | 1.16 |
| **F3** | Volatility Term Structure | Options-Implied Risk | CBOE `^VIX` & `^VIX3M` (252d causal z-scores) | 25% | 1.86 |
| **F4** | Cross-Asset Credit Appetite | Institutional Credit Liquidity | `HYG` / `IEF` Adj. Close ratio (20d Δ, 126d z-score) | 20% | 1.06 |
| **F5** | **AADI** — Attention–Adoption Divergence ★ | **Original Alternative Media Data** | FRED `USEPUINDXD` (**strict `t−1` day lag**) + `SPY` | 15% | **1.03** |

★ **Original Factor (`AADI`):** Inspired by separating fast viral attention spikes from fatigue-decayed persistent adoption (`A_t = (1 − γ)A_{t−1} + γ S_t`, `γ = 0.15`), implemented deterministically on the peer-reviewed Baker–Bloom–Davis daily US newspaper policy-uncertainty index (`USEPUINDXD`, 100% coverage, 0 NaNs). A price-non-confirmation gate `(1 − |C_px|)` disables the contrarian buzz term during active price breakdowns.

---

## Key Architecture & Integrity Guarantees

- **Zero Look-Ahead / Zero Leakage:** Signals computed at close `t` execute at **`t+1` Open**. Rolling z-scores use `shift(1)` windows. `USEPUINDXD` is aligned strictly to date `<= t−1`. Enforced by automated **truncation invariance (`1e−12`)** and **`1e6` future-poison tests**.
- **Realistic Costs:** IBKR Pro-style commissions (`max($1, $0.005/sh)`), sell-side SEC/FINRA regulatory fees, and dynamic ATR-scaled slippage. Idle cash earns **`0.0%`** conservatively.
- **Conservative Stops:** Gap-down opens below stop fill at **`Open − slippage`** (worse than stop); dual-touch bars fill **stop-loss first**.
- **Locked Unseen Holdout:** `2025-07-01 → 2026-12-24` is sealed behind `--unlock-holdout` / `unlock_holdout=true` and audit-logged in `data/runs/holdout_runs.log` (single locked run hash: `adc7df114d21ddf8`).
- **Offline Reproducible Snapshot:** Frozen Parquet files (`2018-09-01 → 2026-12-24`) + SHA-256 `data/raw/manifest.json` (`8c8f8a4d36222ef8`) are committed in the repo — runs identically with zero internet access.

---

## Quick Setup & Run Instructions

### Prerequisites
- Python **3.11+**
- Node.js **18+** (tested on Node v24.14.0)

### 1. Backend Setup & Tests
```bash
git clone https://github.com/Das-R10/dumroo.git
cd dumroo/backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
pip install -r requirements.txt

# Run full unit, anti-leakage, accounting, and API contract test suite (19 tests)
pytest

# Start FastAPI server (http://127.0.0.1:8000 · Swagger at /docs)
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend Setup
```bash
cd dumroo/frontend
npm install
npm run dev
# Open http://localhost:5173
```

### 3. CLI Backtest & Data Refresh (Optional)
```bash
# Re-fetch frozen snapshot from Yahoo Finance & FRED (not required; already bundled)
python scripts/fetch_data.py

# Explore Train + Validation without touching Holdout
python scripts/run_backtest.py --mode explore --weight-preset prior

# Re-run final locked Holdout evaluation & regenerate docs/backtest_report.md
python scripts/run_backtest.py --mode holdout-report --unlock-holdout
```

---

## Headline Results (Snapshot `8c8f8a4d36222ef8` · Locked Config `adc7df114d21ddf8`)

| Split | Return | Sharpe (rf=0) | Max DD | Win Rate (Trades) | Profit Factor |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Validation (`2024-01`–`2025-06`) | +6.06% | 1.154 | −2.52% | 57.1% (7) | 2.786 |
| **Locked Holdout (`2025-07`–`2026-12`)** | **+2.46%** | **0.506** | **−2.80%** | **71.4% (7)** | **2.601** |
| Full 7y (`2020-01`–`2026-12`) | +12.58% | 0.557 | −6.89% | 51.4% (37) | 1.818 |
| *SPY Buy & Hold (Full 7y)* | *+151.97%* | *0.762* | *−33.62%* | *—* | *—* |

See [`docs/backtest_report.md`](docs/backtest_report.md) for full **monthly & yearly** periodic returns, target audits, benchmarks (incl. Calmar), factor ablation, cost sensitivity (`0–20 bps`), walk-forward comparison (`prior` vs `equal` vs `adaptive IC shrinkage`: `+7.49%`, Sharpe `0.479`), `VIX(t−1)` lag check, and random-entry null test. See [`docs/one_page_design_and_ai_log.pdf`](docs/one_page_design_and_ai_log.pdf) (source: [`.md`](docs/one_page_design_and_ai_log.md)) for the strict one-page design, limits, exclusions, and honest AI log.

---

## Project Layout & Easy Live-Round Modifications

- **Add/swap a factor:** add 1 file in `backend/app/factors/` + register in `registry.py` + add weight in `config/strategy_default.yaml`.
- **Edit decision / hysteresis / veto logic:** `backend/app/engine/decision_engine.py`.
- **Edit stop-loss / sizing / drawdown limits:** `backend/app/engine/risk_engine.py`.
- **Edit commission / slippage schedule (e.g., switch to NSE STT):** `backend/app/engine/cost_model.py`.
