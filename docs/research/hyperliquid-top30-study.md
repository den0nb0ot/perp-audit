# Empirical Study: Auditing Top 22 High-Volume Public Hyperliquid Wallets

> **Methodology**: 100% reproducible read-only audit run on `2026-12-04` via [`den0nb0ot/perp-audit`](https://github.com/den0nb0ot/perp-audit) against the public Hyperliquid Mainnet Leaderboard (`stats-data.hyperliquid.xyz/Mainnet/leaderboard`) and `api.hyperliquid.xyz/info`. Addresses are anonymized (`0x1234...abcd`). **NOT tax, legal, or financial advice.**

![Reconciliation Traps Chart](hyperliquid-traps-chart.svg)

## Headline Findings

- **Wallets audited**: `22` top all-time volume public Hyperliquid wallets (`41,194` fills scanned in their recent API window).
- **Exceeded 2,000-fill single-call limit**: **`19/22` (86%)** — naive single-call importers silently truncate these wallets.
- *(Rate-limit methodology note: this batch scan intentionally used `max_pages=1` [2,000 fills/wallet] to respect public API limits; single-wallet CLI/Web scans paginate up to the 10,000-fill window.)*
- **Negative maker rebate fills (`HL-02`, `fee < 0`)**: **`10/22` (45%)** — total rebates observed: **`+$3,320.41 USDC`** vs. paid fees **`-$63,411.79 USDC`**.
- **Sub-account / internal transfers (`HL-03`)**: **`22/22` (100%)** — high risk of `$0`-basis disposal misclassification in generic tax importers.
- **Arbitrum <-> Hyperliquid bridge events (`HL-04`)**: **`19/22` (86%)**.
- **Gross closed PnL flipped to net loss after fees + funding (`HL-07`)**: **`2/22` (9%)**.

## Sample Anonymized Wallet Table (Top 15 by Volume)

| Rank | Wallet | Fills Scanned | Gross Closed PnL | Net Fees (Paid − Rebates) | Net Funding | True Net Realized PnL | Flags |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| 1 | `0x85ec...2052` | 2,000 | $+74,960 | $-665 | $+4,629 | **$+80,254** | `HL-01, HL-02, HL-03, HL-04` |
| 2 | `0xf5d8...ad53` | 2,000 | $-1,376 | $+220 | $+24,335 | **$+22,739** | `HL-01, HL-02, HL-03, HL-04` |
| 3 | `0x3999...3336` | 2,000 | $+272 | $+103 | $+287 | **$+456** | `HL-01, HL-02, HL-03, HL-04, HL-06` |
| 4 | `0x7839...9916` | 2,000 | $+1,776 | $-57 | $+2,035 | **$+3,868** | `HL-01, HL-02, HL-03, HL-04` |
| 5 | `0x8c62...c974` | 1,071 | $-6,170 | $+247 | $-256 | **$-6,673** | `HL-03, HL-06` |
| 7 | `0xdf9e...7ab1` | 2,000 | $-208,186 | $-8 | $+221,249 | **$+13,071** | `HL-01, HL-02, HL-03, HL-04, HL-06` |
| 8 | `0xc926...98d3` | 2,000 | $-1,192 | $-4 | $+168,645 | **$+167,457** | `HL-01, HL-02, HL-03, HL-04` |
| 9 | `0xecb6...2b00` | 2,000 | $+30,394 | $-293 | $+3,012,780 | **$+3,043,467** | `HL-01, HL-02, HL-03, HL-04, HL-06` |
| 10 | `0xff4c...463c` | 2,000 | $+165 | $-97 | $+86,475 | **$+86,737** | `HL-01, HL-02, HL-03, HL-04` |
| 11 | `0x1f25...f925` | 2,000 | $+2,023 | $+13,576 | $-5,651,246 | **$-5,662,800** | `HL-01, HL-03, HL-04, HL-07` |
| 12 | `0x7b7f...dee2` | 2,000 | $-2,925 | $+240 | $-126,867 | **$-130,032** | `HL-01, HL-02, HL-03, HL-04, HL-06` |
| 13 | `0x4656...debd` | 2,000 | $+126,944 | $+7,331 | $-58,298 | **$+61,316** | `HL-01, HL-03, HL-04, HL-06` |
| 14 | `0xf6d9...3e13` | 2,000 | $-30 | $+28 | $-1 | **$-58** | `HL-01, HL-03` |
| 15 | `0xbc1b...8d1b` | 2,000 | $-52,054 | $+312 | $-186,280 | **$-238,647** | `HL-01, HL-03, HL-04, HL-06` |
| 16 | `0x1367...560e` | 2,000 | $-21,432 | $+4,676 | $-1,340,658 | **$-1,366,766** | `HL-01, HL-03, HL-04` |

## Reproduce or Audit Your Own Public Address (Zero Install)

- **Instant Browser X-Ray (100% client-side, zero backend, no wallet connect)**: https://den0nb0ot.github.io/perp-audit/
- **Local Zero-Dependency MIT CLI**: `git clone https://github.com/den0nb0ot/perp-audit && cd perp-audit && python3 -m perp_audit scan --hl 0xYOUR_PUBLIC_ADDRESS`
