"""Read-only Polymarket Data API fetcher and CTF activity/anomaly analyzer."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .safety import SchemaDriftError, assert_required_keys, validate_public_address

POLYMARKET_ACTIVITY_URL = "https://data-api.polymarket.com/activity"
REQUIRED_ACTIVITY_KEYS = ("type", "timestamp", "usdcSize")


@dataclass
class PolymarketReport:
    address: str
    source: str
    activities_count: int = 0
    trades_count: int = 0
    buy_usdc: float = 0.0
    sell_usdc: float = 0.0
    redeem_usdc: float = 0.0
    reward_usdc: float = 0.0
    split_usdc: float = 0.0
    merge_usdc: float = 0.0
    net_cashflow_usdc: float = 0.0
    est_dynamic_taker_fee_drag_usdc: float = 0.0
    activity_type_counts: dict[str, int] = field(default_factory=dict)
    anomalies: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue": "polymarket",
            "address": self.address,
            "source": self.source,
            "counts": {
                "total_activities": self.activities_count,
                "trades": self.trades_count,
                "by_type": self.activity_type_counts,
            },
            "cashflow_xray_usdc": {
                "trade_buys": round(self.buy_usdc, 6),
                "trade_sells": round(self.sell_usdc, 6),
                "redeems": round(self.redeem_usdc, 6),
                "rewards": round(self.reward_usdc, 6),
                "splits": round(self.split_usdc, 6),
                "merges": round(self.merge_usdc, 6),
                "net_cashflow": round(self.net_cashflow_usdc, 6),
                "est_max_dynamic_taker_fee_drag": round(self.est_dynamic_taker_fee_drag_usdc, 6),
            },
            "anomalies": self.anomalies,
        }


def fetch_polymarket_live(address: str, page_size: int = 500, max_pages: int = 10) -> dict[str, Any]:
    """Read-only fetch of Polymarket public Data API activity for a proxyWallet address."""
    addr = validate_public_address(address, "Polymarket proxyWallet address")
    activities: list[dict[str, Any]] = []
    for page in range(max_pages):
        qs = urllib.parse.urlencode({"user": addr, "limit": page_size, "offset": page * page_size})
        url = f"{POLYMARKET_ACTIVITY_URL}?{qs}"
        req = urllib.request.Request(url, headers={"User-Agent": "perp-audit/0.1 (read-only)"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                batch = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Failed to reach Polymarket Data API ({POLYMARKET_ACTIVITY_URL}): {exc}. "
                "If your region/ISP blocks or intercepts polymarket.com, export your activity JSON "
                "or use `--offline --pm-file <path>`. Run `perp-audit doctor` for diagnostics."
            ) from exc
        if not isinstance(batch, list):
            raise SchemaDriftError(
                f"Expected list from Polymarket /activity, got {type(batch).__name__}."
            )
        if not batch:
            break
        activities.extend(batch)
        if len(batch) < page_size:
            break
    return {"address": addr, "activities": activities}


def load_polymarket_file(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        addr = (
            str(raw[0].get("proxyWallet"))
            if raw and isinstance(raw[0], dict) and raw[0].get("proxyWallet")
            else "0x0000000000000000000000000000000000000000"
        )
        return {"address": addr.lower(), "activities": raw}
    if isinstance(raw, dict):
        assert_required_keys(raw, ("address", "activities"), f"offline file {path.name}")
        validate_public_address(str(raw["address"]), "offline Polymarket address")
        return {"address": str(raw["address"]).lower(), "activities": raw["activities"]}
    raise SchemaDriftError("Offline Polymarket JSON must be an array of activities or {address, activities}.")


def analyze_polymarket(
    data: dict[str, Any],
    source: str = "live",
    assumed_taker_fee_rate: float = 0.02,
) -> PolymarketReport:
    addr = validate_public_address(str(data["address"]), "Polymarket proxyWallet address")
    activities = data.get("activities", [])

    report = PolymarketReport(address=addr, source=source, activities_count=len(activities))

    if not activities:
        report.anomalies.append(
            {
                "code": "PM-01",
                "severity": "HIGH",
                "count": 1,
                "title": "Zero Polymarket Activities Found (Check EOA vs Proxy Wallet)",
                "detail": (
                    "Polymarket executes trades from a Polygon Gnosis Safe Proxy Wallet, NOT your MetaMask EOA. "
                    "Verify you passed your Polymarket Profile / Proxy address. Run `perp-audit doctor` for help."
                ),
            }
        )
        return report

    ctf_complex_count = 0
    condition_entries: dict[str, int] = {}
    condition_exits: dict[str, int] = {}
    missing_tx_hash_count = 0

    for row in activities:
        assert_required_keys(row, REQUIRED_ACTIVITY_KEYS, "Polymarket /activity")
        atype = str(row["type"]).upper()
        usdc = float(row["usdcSize"])
        cond = str(row.get("conditionId") or "")
        report.activity_type_counts[atype] = report.activity_type_counts.get(atype, 0) + 1

        if not row.get("transactionHash"):
            missing_tx_hash_count += 1

        if atype == "TRADE":
            report.trades_count += 1
            side = str(row.get("side") or "").upper()
            if side == "BUY":
                report.buy_usdc += usdc
                if cond:
                    condition_entries[cond] = condition_entries.get(cond, 0) + 1
            elif side == "SELL":
                report.sell_usdc += usdc
                if cond:
                    condition_exits[cond] = condition_exits.get(cond, 0) + 1
            # Polymarket dynamic taker fee formula upper-bound estimate: C * feeRate * p * (1 - p)
            price = row.get("price")
            size = row.get("size")
            if price is not None and size is not None:
                p = float(price)
                c = float(size)
                if 0.0 < p < 1.0 and c > 0.0:
                    report.est_dynamic_taker_fee_drag_usdc += c * assumed_taker_fee_rate * p * (1.0 - p)
        elif atype == "REDEEM":
            report.redeem_usdc += usdc
            if cond:
                condition_exits[cond] = condition_exits.get(cond, 0) + 1
        elif atype == "REWARD":
            report.reward_usdc += usdc
        elif atype == "SPLIT":
            report.split_usdc += usdc
            ctf_complex_count += 1
            if cond:
                condition_entries[cond] = condition_entries.get(cond, 0) + 1
        elif atype == "MERGE":
            report.merge_usdc += usdc
            ctf_complex_count += 1
            if cond:
                condition_exits[cond] = condition_exits.get(cond, 0) + 1
        elif atype == "CONVERSION":
            ctf_complex_count += 1

    # Cashflow: inflows (sell + redeem + merge + reward) - outflows (buy + split)
    report.net_cashflow_usdc = (
        report.sell_usdc + report.redeem_usdc + report.merge_usdc + report.reward_usdc
    ) - (report.buy_usdc + report.split_usdc)

    orphan_conditions = [c for c in condition_entries if c not in condition_exits]

    if ctf_complex_count > 0:
        report.anomalies.append(
            {
                "code": "PM-02",
                "severity": "HIGH",
                "count": ctf_complex_count,
                "title": "CTF SPLIT / MERGE / CONVERSION Events Detected",
                "detail": (
                    f"{ctf_complex_count} Conditional Token Framework mint/merge/conversion event(s) found. "
                    "Standard CSV/tax importers misclassify collateral splits/merges as taxable disposals or broken basis."
                ),
            }
        )

    if orphan_conditions:
        report.anomalies.append(
            {
                "code": "PM-03",
                "severity": "MEDIUM",
                "count": len(orphan_conditions),
                "title": "Markets Without Recorded Exit/Redeem (Open or Expired-to-Zero Orphans)",
                "detail": (
                    f"{len(orphan_conditions)} market conditionId(s) have BUY/SPLIT entries with no matching SELL/MERGE/REDEEM. "
                    "Resolved losing shares expire at $0 without emitting a REDEEM event and require explicit reconciliation."
                ),
            }
        )

    if missing_tx_hash_count > 0:
        report.anomalies.append(
            {
                "code": "PM-04",
                "severity": "LOW",
                "count": missing_tx_hash_count,
                "title": "Activities Missing On-Chain transactionHash",
                "detail": f"{missing_tx_hash_count} record(s) lack a Polygon transactionHash for on-chain audit linkage.",
            }
        )

    return report
