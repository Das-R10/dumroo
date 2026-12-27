# FactorLens Backtest Report — SPY (US Equities (NYSE Arca))

- **Generated (UTC):** `2026-12-27T13:57:56.995535+00:00`
- **Snapshot SHA-256:** `8c8f8a4d36222ef8`
- **Config SHA-256 (Locked):** `adc7df114d21ddf8`
- **Position Mode:** `long_only` | **Initial Capital:** `$100,000`
- **Data Span:** `2018-09-04` → `2026-12-24` (2089 SPY trading days; 2019 warm-up + 7 evaluated years)
- **News Uncertainty Coverage (F5 AADI / FRED `USEPUINDXD`):** `100.0%` (mode: `fred_usepuindxd`)

> **Honesty Note:** All fills occur at `t+1` Open with dynamic ATR slippage, IBKR Pro-style commissions, and sell-side regulatory fees. Idle cash earns `0.0%` by default. Unseen Holdout (`2025-07-01` → `2026-12-24`) was sealed until one single audit-logged evaluation (`data/runs/holdout_runs.log`).

## 1. Headline Performance Across Splits

| Metric | Validation (`2024-01`–`2025-06`) | **Locked Holdout (`2025-07`–`2026-12`)** | Full Evaluated (`2020-01`–`2026-12`) |
| :--- | :---: | :---: | :---: |
| Total Return | +6.06% | **+2.46%** | +12.58% |
| CAGR | +4.05% | **+1.65%** | +1.72% |
| Sharpe Ratio (`rf=0`) | 1.154 | **0.506** | 0.557 |
| Sortino Ratio | 0.868 | **0.376** | 0.378 |
| Calmar Ratio (`CAGR / |MaxDD|`) | 1.602 | **0.588** | 0.249 |
| Max Drawdown (Duration) | -2.52% (138d) | **-2.80% (158d)** | -6.89% (649d) |
| Annualized Volatility | 3.49% | **3.34%** | 3.15% |
| Win Rate (Trades) | 57.1% (7) | **71.4% (7)** | 51.4% (37) |
| Profit Factor | 2.786 | **2.601** | 1.818 |
| Avg R-Multiple | +0.60R | **+0.32R** | +0.31R |
| Total Trading Costs | $103.37 | **$93.59** | $472.61 |
| Days Invested / Avg Exposure | 238/374 (24.4%) | **225/375 (24.0%)** | 930/1755 (18.9%) |
| Avg Position Size When Invested | 38.4% | **40.1%** | 35.6% |
| Accounting Reconcile Diff | $0.01 | **$-0.01** | $0.02 |

## 2. Benchmark Comparisons (Return, Sharpe, Calmar & Max Drawdown)

| System | Holdout Return | HO Sharpe | HO Max DD | HO Calmar | Full Return | Full Sharpe | Full Max DD | Full Calmar |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **FactorLens (5F)** | **+2.46%** | **0.506** | **-2.80%** | **0.588** | **+12.58%** | **0.557** | **-6.89%** | **0.249** |
| SPY Buy & Hold | +21.98% | 1.004 | -11.57% | 1.235 | +151.97% | 0.762 | -33.62% | 0.422 |
| 60/40 SPY-IEF (Qtrly) | +13.53% | 1.007 | -6.80% | 1.308 | +79.99% | 0.767 | -21.23% | 0.415 |
| SMA 50/200 Baseline | +21.71% | 0.997 | -11.52% | 1.225 | +78.65% | 0.576 | -33.48% | 0.260 |

### Why Raw CAGR Trails Buy-and-Hold (Capital-Utilization Context)

During Holdout, the strategy was in the market **60.0%** of trading days (`225/375`), yet average portfolio exposure was **24.0%** (**~40.1%** deployed when holding a position). Full-period figures are **53.0%** days invested, **18.9%** avg exposure (**~35.6%** when invested). Because the risk cap (`1.5% / (2.5 × ATR)`) binds conservatively and idle cash earns **0.0%** (no T-bill interest credited), realized portfolio volatility was only **3.15%** vs. `SPY`'s much higher volatility — cutting full-period Max Drawdown by **4.9×** (`-6.89%` vs. `-33.62%`) and Holdout Max Drawdown by **4.1×** (`-2.80%` vs. `-11.57%`).

## 3. Results Against Profit Targets & Risk Limits

| Control / Target | Locked Holdout (`2025-07`–`2026-12`) | Full Evaluated (`2020-01`–`2026-12`) |
| :--- | :---: | :---: |
| Daily Soft Target (`+0.5%`) | 6/375 days (**1.6%**) | 29/1755 days (**1.65%**) |
| Weekly Soft Target (`+1.0%`) | 1/78 wks (**1.28%**) | 7/365 wks (**1.92%**) |
| Monthly Target (`+2.0%`, triggers profit protection) | 0/18 mos (**0.0%**) | 2/84 mos (**2.38%**) |
| Monthly Profit-Protection Days (`tightened 2.0×ATR trail`) | `0` | `30` |
| Monthly Hard-Cap Days (`+3.5%` blocks new entries) | `0` | `0` |
| Soft-DD Throttle Days (`≤ -6.0%` halves risk) | `0` | `192` |
| Hard-DD Liquidation Events (`≤ -10.0%` + 20d lock) | `0` | `0` |

*(Target Realism Note: A `+2.0%/month` target assumes roughly `12%+` annualized portfolio volatility; because conservative risk-cap sizing held realized vol to `~3.2–3.3%`, hitting `+2.0%` in a single month occurred only `2/84` full-period months and `0/18` Holdout months.)*

## 4. Profit by Period (Monthly & Yearly, Full Evaluated Period)

### Monthly Net Returns (%)

| Year | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Full Yr |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **2020** | +1.86 | +0.00 | +0.00 | +0.00 | +0.00 | -0.70 | +0.83 | +1.80 | -1.43 | -1.12 | +0.14 | +0.94 | **+2.29%** |
| **2021** | +0.17 | +0.05 | -0.02 | +1.53 | -0.65 | +1.27 | -0.35 | -0.33 | -2.30 | +1.78 | +0.38 | +0.41 | **+1.90%** |
| **2022** | -2.19 | +0.00 | -0.47 | -1.77 | +0.00 | +0.00 | +0.00 | -0.34 | +0.00 | +0.00 | +0.00 | +0.00 | **-4.69%** |
| **2023** | +0.00 | -0.46 | -0.10 | +0.17 | +0.08 | +1.17 | +0.62 | +1.08 | -1.40 | +0.00 | +1.04 | +2.05 | **+4.30%** |
| **2024** | +0.34 | +2.74 | +1.76 | -1.50 | +0.95 | +1.30 | +0.34 | +0.17 | -0.95 | -0.30 | +1.98 | -1.56 | **+5.30%** |
| **2025** | -0.43 | +0.01 | +0.00 | +0.00 | +0.21 | +1.06 | +0.50 | +0.42 | +1.71 | -0.73 | -1.12 | +0.17 | **+1.77%** |
| **2026** | +0.52 | -0.53 | +0.00 | +0.60 | +1.81 | -0.94 | +0.17 | +0.90 | -1.40 | +0.30 | +0.00 | +0.00 | **+1.39%** |

### Yearly Summary

| Year | Return % | PnL (USD) | End Equity |
| :---: | :---: | :---: | :---: |
| 2020 | +2.29% | $+2,292.35 | $102,292.35 |
| 2021 | +1.90% | $+1,944.36 | $104,236.71 |
| 2022 | -4.69% | $-4,893.79 | $99,342.92 |
| 2023 | +4.30% | $+4,273.86 | $103,616.78 |
| 2024 | +5.30% | $+5,494.03 | $109,110.81 |
| 2025 | +1.77% | $+1,926.74 | $111,037.55 |
| 2026 | +1.39% | $+1,543.61 | $112,581.16 |

## 5. Factor Ablation (Did Each Factor Help?)

### Validation Split (`2024-01`–`2025-06`, Pre-Lock Selection)

| Variant | Return % | Sharpe | Δ Sharpe | Max DD % | Trades |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Full 5-Factor | +6.06% | 1.154 | +0.000 | -2.52% | 7 |
| Equal Weight (1/5 each) | +4.79% | 0.892 | -0.262 | -3.74% | 9 |
| Drop F1 (Risk-Adjusted Trend Efficiency) | -0.23% | -0.044 | -1.198 | -3.04% | 9 |
| Drop F2 (Short-Horizon Exhaustion) | +6.98% | 1.352 | +0.198 | -2.55% | 9 |
| Drop F3 (Volatility Term Structure) | +10.54% | 1.835 | +0.681 | -2.39% | 11 |
| Drop F4 (Cross-Asset Credit Appetite) | +3.25% | 0.642 | -0.512 | -4.73% | 8 |
| Drop F5 (Attention–Adoption Divergence (AADI)) | +6.58% | 1.227 | +0.073 | -2.24% | 7 |
| Only F1 (Risk-Adjusted Trend Efficiency) | +9.45% | 1.385 | +0.231 | -3.17% | 10 |
| Only F2 (Short-Horizon Exhaustion) | +0.95% | 0.177 | -0.977 | -6.42% | 29 |
| Only F3 (Volatility Term Structure) | +0.20% | 0.062 | -1.092 | -3.44% | 18 |
| Only F4 (Cross-Asset Credit Appetite) | +4.11% | 0.799 | -0.355 | -2.70% | 11 |
| Only F5 (Attention–Adoption Divergence (AADI)) | +1.17% | 0.257 | -0.897 | -3.55% | 28 |

**Variance Inflation Factors (Validation):** `F1: 1.5`, `F2: 1.44`, `F3: 1.92`, `F4: 1.08`, `F5: 1.03`

### Holdout Ablation Check (Post-Lock Diagnostic Only — Never Used for Tuning)

| Variant | Return % | Sharpe | Δ Sharpe | Max DD % | Trades |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Full 5-Factor | +2.46% | 0.506 | +0.000 | -2.80% | 7 |
| Equal Weight (1/5 each) | +2.08% | 0.442 | -0.064 | -2.84% | 7 |
| Drop F1 (Risk-Adjusted Trend Efficiency) | +0.27% | 0.070 | -0.436 | -3.04% | 12 |
| Drop F2 (Short-Horizon Exhaustion) | +2.24% | 0.473 | -0.033 | -2.70% | 8 |
| Drop F3 (Volatility Term Structure) | +1.63% | 0.327 | -0.179 | -2.96% | 10 |
| Drop F4 (Cross-Asset Credit Appetite) | +0.56% | 0.123 | -0.383 | -3.24% | 8 |
| Drop F5 (Attention–Adoption Divergence (AADI)) | +2.80% | 0.572 | +0.066 | -2.80% | 7 |
| Only F1 (Risk-Adjusted Trend Efficiency) | +0.80% | 0.132 | -0.374 | -3.82% | 11 |

## 6. Cost Sensitivity Sweep (Full Period)

| Round-Trip Cost (bps) | Total Return % | CAGR % | Sharpe | Max DD % | Total Costs |
| :---: | :---: | :---: | :---: | :---: | :---: |
| 0 | +13.42% | +1.82% | 0.582 | -6.49% | $0.00 |
| 2 | +12.75% | +1.74% | 0.564 | -6.85% | $282.25 |
| 5 | +12.38% | +1.69% | 0.548 | -6.94% | $704.68 |
| 10 | +11.78% | +1.61% | 0.522 | -7.07% | $1,406.80 |
| 20 | +8.79% | +1.22% | 0.417 | -7.04% | $2,781.40 |

## 7. Walk-Forward Validation Comparison (10 Folds: 2y Train → 6m OOS)

| Weighting Mode | Stitched OOS Return | OOS Sharpe | OOS Max DD | Trades | Positive Folds |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Locked Prior (`0.25/0.15/0.25/0.20/0.15`) | +5.48% | 0.331 | -6.69% | 24 | 5/10 |
| Equal Weight (`0.20` each) | +2.05% | 0.138 | -6.83% | 26 | 6/10 |
| Adaptive IC Shrinkage (`60% eq + 40% IC`) | +7.49% | 0.479 | -6.32% | 52 | 6/10 |

## 8. Integrity Checks: Close-Offset Lag & Random-Entry Null

- **CBOE `VIX(t−1)` Extra-Lag Check (Holdout):** Return `+2.90%`, Sharpe `0.596`, Max DD `-2.83%` (`7` trades) vs. baseline `+2.46%` (`Sh 0.506`) — lagging `VIX`/`VIX3M` an extra day did **not** degrade results, ruling out 4:15 PM ET close-offset leakage.
- **Random-Entry Null Timing Test (Full Period, `500` trials):** Observed Sharpe **0.557** vs. Null Median `0.47`, Null 95th pct `1.033` → **Percentile Rank: `60.2%`** (above random median, **not** statistically significant at `p < 0.05`).
