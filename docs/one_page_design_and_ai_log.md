# FactorLens — One-Page Design, Limitations & AI Usage Log
*Dumroo Hackathon 2026 · Problem 1: 5-Factor Trading Decision System · Snapshot `8c8f8a4d36222ef8` · Locked Config `adc7df114d21ddf8`*

## 1. System Design
**Market & Product:** `SPY` (US Equity ETF, NYSE Arca), `long_only` default (`BUY` / `SELL` / `STAY OUT`), `$100,000` initial capital, `2018-09-04 → 2026-12-24` (2019 warm-up + 7 evaluated years; **1.5-yr Holdout `2025-07-01 → 2026-12-24` sealed until one audit-logged run**). `SPY` eliminates single-stock survivorship bias, earnings gaps, and missing FX volume, and pairs free options-vol (`^VIX`/`^VIX3M`), credit (`HYG`/`IEF`), and newspaper-uncertainty (`USEPUINDXD`) data on one calendar.

**Five Orthogonal Factors (Train VIF `1.03–1.86`, all bounded `[-1, +1]`):**
- **F1 Trend Efficiency (`25%`):** ATR-normalized `EMA50−EMA200` spread + signed 20d Kaufman Efficiency Ratio (primary directional anchor).
- **F2 Short-Horizon Exhaustion (`15%`):** Inverted `tanh` of 5d log-return `shift(1)` 60d z-score (mean-reversion timing inside trends).
- **F3 Volatility Term Structure (`25%`):** `VIX/VIX3M` contango/backwardation ratio & VIX level 252d causal z-scores; hard veto above `1.05`.
- **F4 Credit Appetite (`20%`):** 20d shift in `log(HYG/IEF)` total-return ratio vs. lagged 126d baseline (fixed-income stress confirmation).
- **F5 AADI ★ (`15%`, Original):** Inspired by separating fast viral attention spikes from fatigue-decayed persistent adoption (`A_t = (1−γ)A_{t−1} + γS_t`, `γ=0.15`), built deterministically on **FRED `USEPUINDXD`** (Baker–Bloom–Davis Daily News-Based Economic Policy Uncertainty, strict `t−1` lag, 100% coverage, **VIF `1.03`**). Price-non-confirmation gate `(1−|C_px|)` turns off contrarian buzz divergence during active crashes.

**Decision & Risk Engine:** `C_t = Σ w_i S_i`, smoothed by continuous opposing-weight damping (`κ ∈ [0.60, 1.00]`) and an `F1 vs F3` conflict veto. Hysteresis (`+0.18` BUY entry, `−0.05` LONG exit) reduces churn. Sizing: `min(1.5%-risk / 2.5×ATR, 12%-vol target, 95% cap) × conviction`. Stops ratchet upward (`3.5×ATR`, tightened to `2.0×ATR` after `+2%` monthly gain); gap-downs fill at `Open − slippage`; dual-touch bars fill stop first. Breakers: `−2%` daily halt, `−3.5%` weekly halt, `−6%` soft throttle (**192 days exercised in 2022–2023**), `−10%` hard DD liquidation + 20d lock.

**Honest Results (`t+1` Open fills, IBKR-style fees + dynamic ATR slippage, `0%` idle cash):**
- **Full 7y (`2020–2026`):** `+12.58%` (`3.15%` vol, `18.9%` avg exposure / `35.6%` when invested), **Max DD `−6.89%`** vs. `SPY` `−33.62%` (`4.9×` smaller) and `60/40` `−21.23%`; positive 6/7 years (`2022: −4.69%`). Positive at `20 bps` RT cost (`+8.79%`, `Sh 0.417`).
- **Locked Holdout (`2025-07 → 2026-12`, single run):** `+2.46%`, Sharpe `0.506`, **Max DD `−2.80%`** vs. `SPY −11.57%` (`4.1×` smaller), WR `71.4%` (`7` trades, PF `2.601`), recon diff `$−0.01`. `VIX(t−1)` check: `+2.90%` (`Sh 0.596`), ruling out 4:15 PM close-offset leakage.
- **Ablation & Walk-Forward:** `F1` (`ΔSh −1.20` Val / `−0.44` HO) and `F4` (`ΔSh −0.51` Val / `−0.38` HO) helped consistently. `F3` helped Train (`−0.24`) and HO (`−0.18`). `F5 AADI` helped turbulent 2020–2023 (`ΔSh −0.16`, smaller DD) but slightly dragged calm 2024–2026 bulls (`+0.07` Val / `+0.07` HO when dropped). 10-fold walk-forward OOS: `equal` `+2.05%` (`Sh 0.138`), `prior` `+5.48%` (`Sh 0.331`), `adaptive IC shrinkage` `+7.49%` (`Sh 0.479`).

## 2. Limitations & What We Left Out (and Why)
- **Limits:** (1) Risk-cap sizing (`1.5% / 2.5×ATR`) deployed only `~40.1%` when invested on Holdout (`24.0%` avg exposure, `3.34%` vol) with `0%` cash yield — trailing `SPY`'s bull CAGR and missing the `+2%/mo` target (`0/18` HO mos, `2/84` full mos). (2) Small Holdout sample (`7` trades). (3) Full-period random-entry null rank was `60.2%` (`Sh 0.557` vs. median `0.470`, not significant at `p < 0.05`). (4) `HYG/IEF` carries mild duration mismatch in rate shocks (2022). (5) Daily stops cannot cap overnight gap losses past `−10%`.
- **Left Out & Why:** **LLMs / multi-agent personas** (non-deterministic, slow, pretraining look-ahead leakage); **options/futures/intraday** (cost, roll/IV complexity outside 24h scope); **shorting by default** (borrow fees/negative skew); **Postgres/Redis/live broker API** (zero quant value; live trading barred); **NSE delivery** (`~23+ bps` RT STT/stamp/DP drag vs. `SPY`'s `~2–5 bps`).

## 3. AI Usage Log (What AI Helped With, Got Wrong, & What We Changed)
| Area | AI Assistance Used | What AI Got Wrong / Failed | What We Changed or Rejected |
| :--- | :--- | :--- | :--- |
| **Alt-Data (`F5`)** | Drafted GDELT DOC 2.0 direct-HTTP quarterly chunker + backoff. | Failed `0/68` chunks (`HTTP 429`: `1 req / 5s` shared limit). | Pivoted pre-backtest (zero peeking) to **FRED `USEPUINDXD`** (0 NaNs, 0.5s fetch); kept GDELT optional. |
| **Calibration** | Proposed `+0.30` entry, `0.50` conviction floor, unscaled `F5`. | Orthogonal 5F Train `std=0.235` (only `19.7%` days `≥0.30`) & `F5 std=0.164` (`3×` smaller than `F2–F4`), muting exposure & `F5`. | Scale-matched on **Train-only** dispersion (`+0.18/−0.05`, `vel_scale=2.0`, `div_scale=1.2`, `2.5×ATR`) before locking. |
| **Code & Report** | Generated modular FastAPI/React/pytest codebase & report script. | Caught `pd.concat(ignore_index=False)`, missing `vite-env.d.ts`, unused import, stale `F5` UI labels, and missing monthly table in Markdown report. | Fixed all issues, added monthly table + exposure math in report, and verified **19 tests** (`1e−12` truncation, `1e6` poison, `t−1` lag, gap/dual-touch stops, recon `≤ $0.02`). |
| **Scope / Claims** | Earlier plan considered Butterfly-style narrative engine & bold targets. | Rejected importing Butterfly LLM/agent code (`3,480`-line bloat) and avoided promising profitability or hiding modest stats. | Built pure deterministic core; reported `60.2%` null rank, `0/18` monthly target hits, and Holdout limits candidly. |
