# Frequently Asked Questions & Troubleshooting

## 1. Why did Polymarket return 0 activities (`PM-01`)?
Polymarket executes trades through a **Polygon Gnosis Safe Proxy Wallet**, not your MetaMask/Rabby EOA signing address.
- Open your Polymarket profile page and copy your **Polymarket Proxy Address** (shown in profile / deposit settings), then pass that address to `--pm`.

## 2. Why did `perp-audit doctor` warn about `data-api.polymarket.com` SSL / connection errors?
Some ISPs or jurisdictions block or TLS-intercept `polymarket.com`. `perp-audit` never weakens TLS verification. If you cannot reach `data-api.polymarket.com` directly from your machine, export your Polymarket activity JSON from an unrestricted environment and audit locally with:
```bash
perp-audit scan --offline --pm-file polymarket_activity.json
```

## 3. Can `perp-audit` recover Hyperliquid fills older than 10,000 fills?
**No — and we will never claim otherwise.** Hyperliquid's standard public Info API (`userFillsByTime`) enforces a hard ceiling of 10,000 recent fills. Any fills older than that require historical node/S3 archive data. Running a local incremental archiver protects **future** fills before they age past 10,000.

## 4. What is `SchemaDriftError`? {#schema-drift}
Exchange and data APIs change field names occasionally. Rather than silently treating missing fields as `$0.00` and giving you wrong numbers, `perp-audit` intentionally **fails loud** and prints the exact missing and observed keys. Please open a GitHub Issue with the printed field list (never paste private keys!).

## 5. Why did `perp-audit` abort with `SAFETY ABORT`?
You accidentally passed a 64-hex string (like a private key or transaction hash) or a 12/24-word seed phrase where a 42-character public `0x...` wallet address is required. `perp-audit` immediately exits without writing your input to disk or logs.

## 6. Is `perp-audit` tax advice or tax filing software?
**No.** Perpetual futures and prediction markets have unsettled tax treatment across jurisdictions. `perp-audit` only reconciles raw fills, fees, funding, and ledger anomalies so you or your CPA have clean source data.
