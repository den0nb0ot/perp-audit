# perp-audit

**100% local, zero-dependency, read-only Hyperliquid & Polymarket fee/funding-drag X-ray and reconciliation anomaly detector — available both as a 3-second zero-install Browser X-Ray and a Python CLI.**

👉 **[Launch 3-Second Browser X-Ray (Zero Install, 100% Client-Side)](https://den0nb0ot.github.io/perp-audit/)** · 📊 **[Read Our Empirical Hyperliquid Leaderboard Study](docs/research/hyperliquid-top30-study.md)**

![Reconciliation Traps Chart](docs/research/hyperliquid-traps-chart.svg)

> **IMPORTANT DISCLAIMER**: `perp-audit` is a local **Data Reconciliation, Fee-Drag X-Ray & Pre-Import Hygiene Utility** ONLY. It is **NOT tax, legal, accounting, or financial advice**. Always verify records with a qualified professional before filing.

---

## Why `perp-audit` Exists

Active Hyperliquid and Polymarket traders routinely hit four painful reconciliation traps:

1. **Gross PnL Illusion**: Dashboard PnL obscures cumulative trading fees, hourly funding rate drag, and Polymarket's dynamic taker fee formula (`C * feeRate * p * (1 - p)`). Many "profitable" wallets are actually net negative after fees + funding.
2. **Hyperliquid's 10,000-Fill API Cutoff**: The standard public Hyperliquid Info API retains only up to 10,000 recent fills (2,000 per single call). Naive importers silently truncate history.
3. **Broken Cloud Importers**: Sub-account transfers (`subAccountTransfer`), negative maker rebates (`fee < 0`), Arbitrum↔Hyperliquid bridge deposits/withdrawals, and Polymarket Conditional Token Framework (`SPLIT` / `MERGE` / expired-to-zero losing shares) routinely create phantom `$0`-basis gains or crash open-source importers.
4. **Privacy & Zero Key Exposure**: You should never have to upload your full wallet graph or exchange API keys to a $179–$999/yr cloud SaaS just to diagnose reconciliation gaps.

---

## Quickstart (30 Seconds, Zero Dependencies)

Requires Python 3.9+ (uses **0 third-party packages** — pure Python standard library).

```bash
# Install locally from source
git clone https://github.com/den0nb0ot/perp-audit.git
cd perp-audit
pip install -e .

# 1. Run environment & endpoint diagnostics
perp-audit doctor

# 2. Try an instant offline demo on bundled sample data (0 network calls)
perp-audit scan --offline --sample

# 3. Scan a public Hyperliquid address (READ-ONLY)
perp-audit scan --hl 0xYOUR_PUBLIC_ADDRESS

# 4. Scan both Hyperliquid + Polymarket Proxy Wallet and export JSON
perp-audit scan --hl 0xYOUR_HL_ADDRESS --pm 0xYOUR_POLYMARKET_PROXY_WALLET --json audit.json
```

---

## 30-Second Security Self-Audit Checklist

We know crypto traders rightfully distrust unfamiliar CLIs. You can audit the entire codebase in 30 seconds:

- **Zero obfuscation, zero third-party dependencies**: All logic is ~500 lines of plain Python stdlib in `perp_audit/`.
- **Hard private-key & mnemonic rejection** (`perp_audit/safety.py`): Passing a 64-hex private key or 12/24-word seed phrase causes an immediate abort without logging the input.
- **Zero telemetry**: No analytics, no crash reporters, no hidden beacons.
- **Exact complete list of network endpoints** (only called when NOT in `--offline` / `--sample` mode):
  1. `POST https://api.hyperliquid.xyz/info` (read-only public `meta`, `userFillsByTime`, `userFunding`, `userNonFundingLedgerUpdates`)
  2. `GET https://data-api.polymarket.com/activity` (read-only public user activity)
- **Strict `--offline` mode**: Audit local JSON files with zero sockets opened (`perp-audit scan --offline --hl-file hl.json --pm-file pm.json`).

---

## What Free MIT Core Diagnoses (`v0.1.0`)

- **Hyperliquid True Net Realized PnL X-Ray**: Gross Closed PnL, Paid Fees, Negative Maker Rebates (properly separated), Net Funding, True Net Realized PnL, and Fee + Funding Drag %.
- **Hyperliquid Anomaly Flags**:
  - `HL-01`: Exceeded 2,000 single-call limit or approaching/hitting the **10,000-fill hard API cutoff** *(honest note: local archiving protects future fills and cannot backfill already-expired history)*.
  - `HL-02`: Negative maker rebate fills (`fee < 0`).
  - `HL-03`: `subAccountTransfer` / `internalTransfer` / `spotTransfer` / `send` events that cloud importers misclassify.
  - `HL-04`: Arbitrum ↔ Hyperliquid `deposit` / `withdraw` bridge events.
  - `HL-05`: TWAP child fills (`twapId != null`).
  - `HL-07`: Gross profit flipped to net loss after fees & funding.
- **Polymarket Cashflow & CTF Anomaly Flags**:
  - `PM-01`: Zero activities warning (EOA vs. Polygon Gnosis Safe Proxy Wallet check).
  - `PM-02`: CTF `SPLIT` / `MERGE` / `CONVERSION` event count.
  - `PM-03`: Unredeemed / expired-to-zero orphan market `conditionId` count.
  - Upper-bound dynamic taker fee-drag estimate (`C * feeRate * p * (1 - p)`).
- **Fail-Loud Schema Protection**: If an upstream API changes a required field, `perp-audit` aborts loudly with a diff instead of silently outputting wrong numbers.

---

## Troubleshooting & FAQ

See [FAQ.md](FAQ.md) or run `perp-audit doctor` for help with Polymarket Proxy Wallets, regional ISP blocks, schema drift, and offline exports.

---

## Early Access Waitlist: `perp-audit Pro Kit` ($29 One-Time, Planned)

The MIT CLI above stays free forever for diagnosing fee-drag and reconciliation gaps. If enough traders want automated **remediation & local archival**, we are gauging demand for a one-time **$29 Pro Kit** (self-serve private repo access — *not accepting payments yet during validation*):

- Scheduled incremental local **SQLite / Parquet fill archiver** (protects future Hyperliquid fills before they roll off the 10,000-fill cliff)
- Multi-wallet & sub-account consolidation + deterministic bridge & CTF `SPLIT/MERGE/REDEEM` pairing rules
- Clean pre-import CSV normalizers (**Koinly Universal CSV**, **RP2 CSV**) & offline interactive HTML audit report

Interested? Drop a comment or thumbs-up on our [Pro Kit Early Access Waitlist (#1)](https://github.com/den0nb0ot/perp-audit/issues/1) (zero obligation, zero spam).

## License

MIT — see [LICENSE](LICENSE).
