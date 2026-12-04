"""Read-only Hyperliquid Info API fetcher and fee/funding-drag + anomaly analyzer."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .safety import SchemaDriftError, assert_required_keys, validate_public_address

HYPERLIQUID_INFO_URL = "https://api.hyperliquid.xyz/info"
HL_SINGLE_CALL_LIMIT = 2000
HL_HARD_HISTORY_LIMIT = 10000

REQUIRED_FILL_KEYS = ("coin", "px", "sz", "side", "time", "closedPnl", "fee")
REQUIRED_FUNDING_KEYS = ("time", "delta")
REQUIRED_LEDGER_KEYS = ("time", "delta")

INTERNAL_LEDGER_TYPES = {
    "subAccountTransfer",
    "internalTransfer",
    "spotTransfer",
    "send",
    "vaultDeposit",
    "vaultWithdraw",
    "vaultCreate",
}
BRIDGE_LEDGER_TYPES = {"deposit", "withdraw"}


@dataclass
class HyperliquidReport:
    address: str
    source: str
    fills_count: int = 0
    funding_events_count: int = 0
    ledger_events_count: int = 0
    gross_closed_pnl_usdc: float = 0.0
    fees_paid_usdc: float = 0.0
    maker_rebates_usdc: float = 0.0
    net_fees_usdc: float = 0.0
    net_funding_usdc: float = 0.0
    true_net_realized_pnl_usdc: float = 0.0
    fee_and_funding_drag_pct: float | None = None
    maker_fills_count: int = 0
    taker_fills_count: int = 0
    anomalies: list[dict[str, Any]] = field(default_factory=list)
    by_coin: dict[str, dict[str, float]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue": "hyperliquid",
            "address": self.address,
            "source": self.source,
            "counts": {
                "fills": self.fills_count,
                "funding_events": self.funding_events_count,
                "ledger_events": self.ledger_events_count,
                "maker_fills": self.maker_fills_count,
                "taker_fills": self.taker_fills_count,
            },
            "pnl_xray_usdc": {
                "gross_closed_pnl": round(self.gross_closed_pnl_usdc, 6),
                "fees_paid": round(self.fees_paid_usdc, 6),
                "maker_rebates": round(self.maker_rebates_usdc, 6),
                "net_fees": round(self.net_fees_usdc, 6),
                "net_funding": round(self.net_funding_usdc, 6),
                "true_net_realized_pnl": round(self.true_net_realized_pnl_usdc, 6),
                "fee_and_funding_drag_pct": (
                    round(self.fee_and_funding_drag_pct, 2)
                    if self.fee_and_funding_drag_pct is not None
                    else None
                ),
            },
            "anomalies": self.anomalies,
            "by_coin": self.by_coin,
        }


def _post_info(payload: dict[str, Any], timeout: int = 20) -> Any:
    req = urllib.request.Request(
        HYPERLIQUID_INFO_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "perp-audit/0.1 (read-only)"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Failed to reach Hyperliquid public Info API ({HYPERLIQUID_INFO_URL}): {exc}. "
            "Run `perp-audit doctor` or use `--offline --hl-file <path>`."
        ) from exc


def fetch_hyperliquid_live(address: str, max_pages: int = 6) -> dict[str, Any]:
    """Read-only fetch of Hyperliquid fills (paginated forward up to 10k cliff), funding, and ledger."""
    addr = validate_public_address(address, "Hyperliquid address")

    # Hyperliquid userFillsByTime returns ascending chronological batches from startTime (2,000/call, 10,000 max).
    fills: list[dict[str, Any]] = []
    seen_tids: set[Any] = set()
    start_time = 0
    for _ in range(max_pages):
        batch = _post_info({"type": "userFillsByTime", "user": addr, "startTime": start_time})
        if not isinstance(batch, list):
            raise SchemaDriftError(
                f"Expected list from Hyperliquid userFillsByTime, got {type(batch).__name__}."
            )
        if not batch:
            break
        added = 0
        max_time = None
        for row in batch:
            tid = row.get("tid") or (row.get("hash"), row.get("time"), row.get("oid"))
            if tid not in seen_tids:
                seen_tids.add(tid)
                fills.append(row)
                added += 1
            t = row.get("time")
            if isinstance(t, int) and (max_time is None or t > max_time):
                max_time = t
        if len(batch) < HL_SINGLE_CALL_LIMIT or added == 0 or max_time is None:
            break
        start_time = max_time + 1

    # Paginate userFunding forward (500/call cap) up to 10 pages for accurate funding-drag accounting.
    funding: list[dict[str, Any]] = []
    seen_funding: set[tuple[Any, Any, Any]] = set()
    f_start = 0
    for _ in range(10):
        f_batch = _post_info({"type": "userFunding", "user": addr, "startTime": f_start})
        if not isinstance(f_batch, list):
            raise SchemaDriftError(f"Expected list from Hyperliquid userFunding, got {type(f_batch).__name__}.")
        if not f_batch:
            break
        f_added = 0
        f_max = None
        for row in f_batch:
            delta = row.get("delta") if isinstance(row.get("delta"), dict) else {}
            key = (row.get("time"), delta.get("coin"), delta.get("usdc"))
            if key not in seen_funding:
                seen_funding.add(key)
                funding.append(row)
                f_added += 1
            t = row.get("time")
            if isinstance(t, int) and (f_max is None or t > f_max):
                f_max = t
        if len(f_batch) < 500 or f_added == 0 or f_max is None:
            break
        f_start = f_max + 1

    ledger = _post_info({"type": "userNonFundingLedgerUpdates", "user": addr, "startTime": 0})
    if not isinstance(ledger, list):
        raise SchemaDriftError(
            f"Expected list from Hyperliquid userNonFundingLedgerUpdates, got {type(ledger).__name__}."
        )

    return {"address": addr, "fills": fills, "funding": funding, "ledger": ledger}


def load_hyperliquid_file(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise SchemaDriftError("Offline Hyperliquid JSON must be an object with keys: address, fills, funding, ledger.")
    assert_required_keys(raw, ("address", "fills"), f"offline file {path.name}")
    validate_public_address(str(raw["address"]), "offline Hyperliquid address")
    return {
        "address": str(raw["address"]).lower(),
        "fills": raw.get("fills", []),
        "funding": raw.get("funding", []),
        "ledger": raw.get("ledger", []),
    }


def analyze_hyperliquid(data: dict[str, Any], source: str = "live") -> HyperliquidReport:
    addr = validate_public_address(str(data["address"]), "Hyperliquid address")
    fills = data.get("fills", [])
    funding = data.get("funding", [])
    ledger = data.get("ledger", [])

    report = HyperliquidReport(
        address=addr,
        source=source,
        fills_count=len(fills),
        funding_events_count=len(funding),
        ledger_events_count=len(ledger),
    )

    neg_fee_count = 0
    twap_count = 0
    non_usdc_fee_count = 0
    by_coin: dict[str, dict[str, float]] = {}

    for row in fills:
        assert_required_keys(row, REQUIRED_FILL_KEYS, "Hyperliquid userFills")
        coin = str(row["coin"])
        closed_pnl = float(row["closedPnl"])
        fee = float(row["fee"])
        crossed = row.get("crossed")

        report.gross_closed_pnl_usdc += closed_pnl
        if fee < 0:
            neg_fee_count += 1
            report.maker_rebates_usdc += abs(fee)
        else:
            report.fees_paid_usdc += fee

        if crossed is True:
            report.taker_fills_count += 1
        elif crossed is False:
            report.maker_fills_count += 1

        if row.get("twapId") is not None:
            twap_count += 1
        fee_token = row.get("feeToken")
        if fee_token and str(fee_token).upper() != "USDC":
            non_usdc_fee_count += 1

        bucket = by_coin.setdefault(
            coin, {"fills": 0.0, "gross_pnl": 0.0, "net_fees": 0.0, "funding": 0.0}
        )
        bucket["fills"] += 1.0
        bucket["gross_pnl"] += closed_pnl
        bucket["net_fees"] += fee

    for row in funding:
        assert_required_keys(row, REQUIRED_FUNDING_KEYS, "Hyperliquid userFunding")
        delta = row["delta"]
        if not isinstance(delta, dict):
            raise SchemaDriftError("Hyperliquid userFunding.delta must be an object.")
        assert_required_keys(delta, ("coin", "usdc"), "Hyperliquid userFunding.delta")
        usdc = float(delta["usdc"])
        coin = str(delta["coin"])
        report.net_funding_usdc += usdc
        bucket = by_coin.setdefault(
            coin, {"fills": 0.0, "gross_pnl": 0.0, "net_fees": 0.0, "funding": 0.0}
        )
        bucket["funding"] += usdc

    internal_transfer_count = 0
    bridge_event_count = 0
    ledger_type_counts: dict[str, int] = {}
    for row in ledger:
        assert_required_keys(row, REQUIRED_LEDGER_KEYS, "Hyperliquid userNonFundingLedgerUpdates")
        delta = row["delta"]
        if not isinstance(delta, dict) or "type" not in delta:
            raise SchemaDriftError("Hyperliquid ledger delta missing 'type'.")
        ltype = str(delta["type"])
        ledger_type_counts[ltype] = ledger_type_counts.get(ltype, 0) + 1
        if ltype in INTERNAL_LEDGER_TYPES:
            internal_transfer_count += 1
        if ltype in BRIDGE_LEDGER_TYPES:
            bridge_event_count += 1

    report.net_fees_usdc = report.fees_paid_usdc - report.maker_rebates_usdc
    report.true_net_realized_pnl_usdc = (
        report.gross_closed_pnl_usdc - report.net_fees_usdc + report.net_funding_usdc
    )

    total_drag = report.net_fees_usdc - report.net_funding_usdc  # positive means net cost drag
    if report.gross_closed_pnl_usdc > 0:
        report.fee_and_funding_drag_pct = (total_drag / report.gross_closed_pnl_usdc) * 100.0

    # Round per-coin summary
    report.by_coin = {
        c: {
            "fills": int(v["fills"]),
            "gross_pnl": round(v["gross_pnl"], 4),
            "net_fees": round(v["net_fees"], 4),
            "funding": round(v["funding"], 4),
            "true_net_pnl": round(v["gross_pnl"] - v["net_fees"] + v["funding"], 4),
        }
        for c, v in sorted(by_coin.items(), key=lambda kv: abs(kv[1]["gross_pnl"]), reverse=True)
    }

    # --- CRO Guardrail #3: Diagnose & Expose Anomaly Counts (Free MIT Core) ---
    if report.fills_count >= 9000:
        report.anomalies.append(
            {
                "code": "HL-01",
                "severity": "HIGH",
                "count": report.fills_count,
                "title": "High-Volume Fill History Hit API / Scan-Window Ceiling",
                "detail": (
                    f"Fetched {report.fills_count} fills (standard single-window API cutoff: {HL_HARD_HISTORY_LIMIT}). "
                    "High-frequency wallets rapidly roll past standard Info API retention windows. "
                    "Note: Local incremental archiving protects FUTURE fills from loss; it cannot backfill already-expired history."
                ),
            }
        )
    elif report.fills_count >= HL_SINGLE_CALL_LIMIT:
        report.anomalies.append(
            {
                "code": "HL-01",
                "severity": "MEDIUM",
                "count": report.fills_count,
                "title": "Exceeded Single-Call 2,000-Fill Limit",
                "detail": (
                    f"Wallet has {report.fills_count} fills; naive single-call importers silently truncate at 2,000 fills."
                ),
            }
        )

    if neg_fee_count > 0:
        report.anomalies.append(
            {
                "code": "HL-02",
                "severity": "MEDIUM",
                "count": neg_fee_count,
                "title": "Negative Maker Rebate Fees Detected",
                "detail": (
                    f"{neg_fee_count} fill(s) carry negative fees (total rebate: +${report.maker_rebates_usdc:.4f} USDC). "
                    "Many CSV/open-source importers (e.g., RP2) crash or mis-sign negative fees."
                ),
            }
        )

    if internal_transfer_count > 0:
        internal_breakdown = {
            k: ledger_type_counts[k] for k in sorted(ledger_type_counts) if k in INTERNAL_LEDGER_TYPES
        }
        report.anomalies.append(
            {
                "code": "HL-03",
                "severity": "HIGH",
                "count": internal_transfer_count,
                "title": "Sub-Account / Internal Transfers Need Non-Disposal Pairing",
                "detail": (
                    f"{internal_transfer_count} internal/sub-account ledger transfer(s) detected "
                    f"({internal_breakdown}). "
                    "Cloud importers frequently misclassify these as $0-basis disposals."
                ),
            }
        )

    if bridge_event_count > 0:
        report.anomalies.append(
            {
                "code": "HL-04",
                "severity": "MEDIUM",
                "count": bridge_event_count,
                "title": "Arbitrum <-> Hyperliquid USDC Bridge Events Detected",
                "detail": (
                    f"{bridge_event_count} deposit/withdraw bridge event(s) require cross-chain pairing "
                    "to prevent phantom zero-basis gains."
                ),
            }
        )

    if twap_count > 0:
        report.anomalies.append(
            {
                "code": "HL-05",
                "severity": "LOW",
                "count": twap_count,
                "title": "TWAP Sliced Fills Present",
                "detail": (
                    f"{twap_count} TWAP child fill(s) detected; high-frequency TWAP slicing rapidly consumes "
                    "both the 10,000-fill API window and cloud SaaS per-transaction pricing tiers."
                ),
            }
        )

    if non_usdc_fee_count > 0:
        report.anomalies.append(
            {
                "code": "HL-06",
                "severity": "LOW",
                "count": non_usdc_fee_count,
                "title": "Non-USDC Fee Token Fills Detected",
                "detail": f"{non_usdc_fee_count} fill(s) paid fees in a non-USDC token; verify spot FX conversion.",
            }
        )

    if report.gross_closed_pnl_usdc > 0 and report.true_net_realized_pnl_usdc <= 0:
        report.anomalies.append(
            {
                "code": "HL-07",
                "severity": "HIGH",
                "count": 1,
                "title": "Gross Profit Flipped to Net Loss After Fees & Funding",
                "detail": (
                    f"Gross closed PnL (+${report.gross_closed_pnl_usdc:.2f}) became net "
                    f"${report.true_net_realized_pnl_usdc:.2f} after net fees (${report.net_fees_usdc:.2f}) "
                    f"and funding (${report.net_funding_usdc:+.2f})."
                ),
            }
        )

    return report
