"""CLI entry point for perp-audit v0.1."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from . import __version__
from .hyperliquid import (
    HYPERLIQUID_INFO_URL,
    HyperliquidReport,
    analyze_hyperliquid,
    fetch_hyperliquid_live,
    load_hyperliquid_file,
)
from .polymarket import (
    POLYMARKET_ACTIVITY_URL,
    PolymarketReport,
    analyze_polymarket,
    fetch_polymarket_live,
    load_polymarket_file,
)
from .safety import LEGAL_DISCLAIMER, SafetyError, SchemaDriftError

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
PRO_WAITLIST_URL = "https://github.com/den0nb0ot/perp-audit/issues/new?title=Pro+Kit+Early+Access+Waitlist"


def _fmt_money(val: float) -> str:
    if val < 0:
        return f"-${abs(val):,.2f} USDC"
    if val > 0:
        return f"+${val:,.2f} USDC"
    return "$0.00 USDC"


def render_text_report(hl: HyperliquidReport | None, pm: PolymarketReport | None) -> str:
    lines: list[str] = []
    lines.append("=" * 74)
    lines.append(f"  perp-audit v{__version__} — Local-Only Read-Only Reconciliation & Fee-Drag X-Ray")
    lines.append("=" * 74)
    lines.append(f"  {LEGAL_DISCLAIMER}")
    lines.append("-" * 74)

    total_anomalies = 0

    if hl is not None:
        lines.append(f"\n[Hyperliquid] Address: {hl.address}  (source: {hl.source})")
        lines.append(
            f"  Fills: {hl.fills_count} (Maker: {hl.maker_fills_count} / Taker: {hl.taker_fills_count}) | "
            f"Funding events: {hl.funding_events_count} | Ledger events: {hl.ledger_events_count}"
        )
        lines.append("  --- True Net Realized PnL X-Ray ---")
        lines.append(f"  Gross Closed PnL       : {_fmt_money(hl.gross_closed_pnl_usdc)}")
        lines.append(f"  Trading Fees Paid      : -${hl.fees_paid_usdc:,.2f} USDC")
        lines.append(f"  Maker Rebates Earned   : +${hl.maker_rebates_usdc:,.2f} USDC")
        lines.append(f"  Net Funding Payments   : {_fmt_money(hl.net_funding_usdc)}")
        lines.append(f"  TRUE NET REALIZED PNL  : {_fmt_money(hl.true_net_realized_pnl_usdc)}")
        if hl.fee_and_funding_drag_pct is not None:
            if hl.fee_and_funding_drag_pct >= 0:
                lines.append(f"  Fee + Funding Drag     : {hl.fee_and_funding_drag_pct:.2f}% of gross profit")
            else:
                lines.append(
                    f"  Fee + Funding Tailwind : +{abs(hl.fee_and_funding_drag_pct):.2f}% of gross profit (net rebate/funding gain)"
                )

        if hl.anomalies:
            lines.append(f"\n  Reconciliation Anomalies Flagged ({len(hl.anomalies)}):")
            for a in hl.anomalies:
                total_anomalies += int(a["count"])
                lines.append(f"    [{a['severity']}] {a['code']} ({a['count']}): {a['title']}")
                lines.append(f"        -> {a['detail']}")
        else:
            lines.append("\n  Reconciliation Anomalies Flagged: 0")

    if pm is not None:
        lines.append(f"\n[Polymarket] Proxy Wallet: {pm.address}  (source: {pm.source})")
        lines.append(
            f"  Total Activities: {pm.activities_count} | Trades: {pm.trades_count} | "
            f"Breakdown: {pm.activity_type_counts}"
        )
        lines.append("  --- Cashflow & CTF Activity X-Ray ---")
        lines.append(f"  Trade Buys (Outflow)   : -${pm.buy_usdc:,.2f} USDC")
        lines.append(f"  Trade Sells (Inflow)   : +${pm.sell_usdc:,.2f} USDC")
        lines.append(f"  Redeems + Rewards      : +${(pm.redeem_usdc + pm.reward_usdc):,.2f} USDC")
        lines.append(f"  CTF Splits / Merges    : -${pm.split_usdc:,.2f} / +${pm.merge_usdc:,.2f} USDC")
        lines.append(f"  NET REALIZED CASHFLOW  : {_fmt_money(pm.net_cashflow_usdc)}")
        lines.append(
            f"  Est. Dynamic Taker Drag: ~${pm.est_dynamic_taker_fee_drag_usdc:,.2f} USDC "
            "(upper-bound estimate assuming 2% feeRate * p * (1-p))"
        )

        if pm.anomalies:
            lines.append(f"\n  Reconciliation Anomalies Flagged ({len(pm.anomalies)}):")
            for a in pm.anomalies:
                total_anomalies += int(a["count"])
                lines.append(f"    [{a['severity']}] {a['code']} ({a['count']}): {a['title']}")
                lines.append(f"        -> {a['detail']}")
        else:
            lines.append("\n  Reconciliation Anomalies Flagged: 0")

    lines.append("\n" + "-" * 74)
    lines.append(f"  Summary: {total_anomalies} total anomalous/reconciliation items flagged across scanned venues.")
    lines.append("  Free MIT Core = Diagnose & X-Ray. Need automated local archival & repair?")
    lines.append("  Pro Kit ($29 one-time, Early Access Waitlist — NOT live for payment yet):")
    lines.append("    • Scheduled incremental SQLite/Parquet archiver (protects future fills past 10k)")
    lines.append("    • Multi-wallet & sub-account consolidation + deterministic bridge/CTF pairing")
    lines.append("    • Clean pre-import CSV adapters (Koinly Universal / RP2) & offline HTML audit report")
    lines.append(f"    -> Join Waitlist: {PRO_WAITLIST_URL}")
    lines.append("=" * 74)
    return "\n".join(lines)


def run_doctor() -> int:
    print(f"perp-audit v{__version__} — Environment & Endpoint Diagnostics (`doctor`)")
    print(f"  Python      : {platform.python_version()} ({platform.system()} {platform.machine()})")
    print("  Dependencies: 0 third-party packages (100% Python stdlib)")
    print("  Telemetry   : NONE (Zero analytics, zero key storage, read-only public endpoints only)")
    print("  Endpoints   :")
    print(f"    1. Hyperliquid Info API : {HYPERLIQUID_INFO_URL}")
    print(f"    2. Polymarket Data API  : {POLYMARKET_ACTIVITY_URL}")

    # Probe Hyperliquid public meta endpoint (no user address needed)
    try:
        req = urllib.request.Request(
            HYPERLIQUID_INFO_URL,
            data=json.dumps({"type": "meta"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "perp-audit/0.1"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            meta = json.loads(r.read().decode("utf-8"))
        universe = len(meta.get("universe", [])) if isinstance(meta, dict) else 0
        print(f"  [OK] Hyperliquid Info API reachable (universe markets: {universe})")
    except Exception as exc:
        print(f"  [WARN] Hyperliquid Info API check failed: {exc}")

    # Probe Polymarket public Data API
    try:
        req = urllib.request.Request(
            f"{POLYMARKET_ACTIVITY_URL}?user=0x0000000000000000000000000000000000000000&limit=1",
            headers={"User-Agent": "perp-audit/0.1"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            _ = r.read(128)
        print("  [OK] Polymarket Data API reachable")
    except Exception as exc:
        print(f"  [WARN] Polymarket Data API check failed: {exc}")
        print(
            "         Hint: Some regions/ISPs block or TLS-intercept polymarket.com. "
            "You can still audit offline via `perp-audit scan --offline --pm-file <export.json>`."
        )

    print("\n  Important Usage Reminders:")
    print("    • Polymarket uses a Polygon Gnosis Safe Proxy Wallet (from your Polymarket profile),")
    print("      NOT your MetaMask EOA address. Passing an EOA usually returns 0 activities.")
    print("    • Hyperliquid standard Info API retains up to 10,000 recent fills.")
    print("    • NEVER paste private keys, seed phrases, or exchange API secrets — perp-audit aborts if detected.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="perp-audit",
        description="Local-only, read-only Hyperliquid & Polymarket fee-drag X-ray and reconciliation CLI.",
    )
    parser.add_argument("--version", action="version", version=f"perp-audit {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="Check connectivity, zero-telemetry status, and common wallet pitfalls")

    scan = sub.add_parser("scan", help="Run read-only fee-drag X-ray and reconciliation anomaly scan")
    scan.add_argument("--hl", help="Public Hyperliquid EVM wallet address (0x...)")
    scan.add_argument("--pm", help="Public Polymarket Polygon Proxy Wallet address (0x...)")
    scan.add_argument("--offline", action="store_true", help="Strict offline mode (zero network requests)")
    scan.add_argument("--sample", action="store_true", help="Run on bundled anonymized sample fixtures (offline)")
    scan.add_argument("--hl-file", type=Path, help="Path to local Hyperliquid JSON fixture/export")
    scan.add_argument("--pm-file", type=Path, help="Path to local Polymarket activity JSON fixture/export")
    scan.add_argument("--json", dest="json_out", type=Path, help="Write structured JSON report to path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "doctor":
        return run_doctor()

    if args.command == "scan":
        hl_report: HyperliquidReport | None = None
        pm_report: PolymarketReport | None = None

        try:
            if args.sample:
                hl_data = load_hyperliquid_file(SAMPLES_DIR / "hyperliquid_sample.json")
                pm_data = load_polymarket_file(SAMPLES_DIR / "polymarket_sample.json")
                hl_report = analyze_hyperliquid(hl_data, source="offline:sample")
                pm_report = analyze_polymarket(pm_data, source="offline:sample")
            else:
                if args.offline and (args.hl or args.pm):
                    raise SafetyError("Cannot use --hl / --pm live fetch with --offline. Pass --hl-file / --pm-file or --sample.")
                if not any([args.hl, args.pm, args.hl_file, args.pm_file]):
                    parser.error("Provide at least one of --hl, --pm, --hl-file, --pm-file, or --sample.")

                if args.hl_file:
                    hl_report = analyze_hyperliquid(load_hyperliquid_file(args.hl_file), source=f"offline:{args.hl_file.name}")
                elif args.hl:
                    hl_report = analyze_hyperliquid(fetch_hyperliquid_live(args.hl), source="live:hyperliquid-info")

                if args.pm_file:
                    pm_report = analyze_polymarket(load_polymarket_file(args.pm_file), source=f"offline:{args.pm_file.name}")
                elif args.pm:
                    pm_report = analyze_polymarket(fetch_polymarket_live(args.pm), source="live:polymarket-data-api")

        except (SafetyError, SchemaDriftError, RuntimeError, FileNotFoundError, json.JSONDecodeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        print(render_text_report(hl_report, pm_report))

        if args.json_out:
            payload: dict[str, Any] = {
                "tool": "perp-audit",
                "version": __version__,
                "disclaimer": LEGAL_DISCLAIMER,
                "hyperliquid": hl_report.to_dict() if hl_report else None,
                "polymarket": pm_report.to_dict() if pm_report else None,
            }
            args.json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(f"[JSON report saved: {args.json_out}]")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
