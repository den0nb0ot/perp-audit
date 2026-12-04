"""Comprehensive unit tests for perp-audit v0.1 including all CRO guardrails."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from perp_audit.cli import main, render_text_report
from perp_audit.hyperliquid import analyze_hyperliquid, load_hyperliquid_file
from perp_audit.polymarket import analyze_polymarket, load_polymarket_file
from perp_audit.safety import LEGAL_DISCLAIMER, SafetyError, SchemaDriftError, validate_public_address

SAMPLES = Path(__file__).resolve().parent.parent / "perp_audit" / "samples"


class TestSafetyGuardrails(unittest.TestCase):
    def test_valid_evm_address_normalized(self) -> None:
        addr = validate_public_address("0xAbCdEf0123456789012345678901234567890aBc")
        self.assertEqual(addr, "0xabcdef0123456789012345678901234567890abc")

    def test_rejects_64_hex_private_key_with_0x(self) -> None:
        fake_pk = "0x" + "a" * 64
        with self.assertRaises(SafetyError) as ctx:
            validate_public_address(fake_pk)
        self.assertIn("SAFETY ABORT", str(ctx.exception))
        self.assertNotIn(fake_pk, str(ctx.exception))

    def test_rejects_64_hex_private_key_without_0x(self) -> None:
        fake_pk = "b" * 64
        with self.assertRaises(SafetyError) as ctx:
            validate_public_address(fake_pk)
        self.assertIn("SAFETY ABORT", str(ctx.exception))
        self.assertNotIn(fake_pk, str(ctx.exception))

    def test_rejects_mnemonic_seed_phrase(self) -> None:
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        with self.assertRaises(SafetyError) as ctx:
            validate_public_address(seed)
        self.assertIn("SAFETY ABORT", str(ctx.exception))
        self.assertNotIn("abandon", str(ctx.exception))


class TestHyperliquidAnalyzer(unittest.TestCase):
    def test_sample_flips_gross_profit_to_net_loss_and_flags_anomalies(self) -> None:
        data = load_hyperliquid_file(SAMPLES / "hyperliquid_sample.json")
        rep = analyze_hyperliquid(data, source="offline:sample")

        # Gross: 420.50 - 180.00 + 95.00 = 335.50
        self.assertAlmostEqual(rep.gross_closed_pnl_usdc, 335.50, places=4)
        # Paid fees: 4.85 + 1.8375 = 6.6875; Maker rebate: 0.682 -> Net fees: 6.0055
        self.assertAlmostEqual(rep.fees_paid_usdc, 6.6875, places=4)
        self.assertAlmostEqual(rep.maker_rebates_usdc, 0.682, places=4)
        self.assertAlmostEqual(rep.net_fees_usdc, 6.0055, places=4)
        # Funding: -48.20 - 294.50 = -342.70
        self.assertAlmostEqual(rep.net_funding_usdc, -342.70, places=4)
        # True net: 335.50 - 6.0055 - 342.70 = -13.2055 (flipped!)
        self.assertAlmostEqual(rep.true_net_realized_pnl_usdc, -13.2055, places=4)

        codes = {a["code"] for a in rep.anomalies}
        self.assertTrue({"HL-02", "HL-03", "HL-04", "HL-05", "HL-07"}.issubset(codes))

    def test_schema_drift_fails_loud(self) -> None:
        bad_data = {
            "address": "0x1111111111111111111111111111111111111111",
            "fills": [{"coin": "BTC", "px": "50000"}],  # missing sz, side, time, closedPnl, fee
            "funding": [],
            "ledger": [],
        }
        with self.assertRaises(SchemaDriftError) as ctx:
            analyze_hyperliquid(bad_data)
        self.assertIn("SCHEMA DRIFT DETECTED", str(ctx.exception))


class TestPolymarketAnalyzer(unittest.TestCase):
    def test_sample_detects_ctf_splits_merges_and_orphan_condition(self) -> None:
        data = load_polymarket_file(SAMPLES / "polymarket_sample.json")
        rep = analyze_polymarket(data, source="offline:sample")

        self.assertEqual(rep.activities_count, 5)
        self.assertEqual(rep.trades_count, 2)
        # Inflows: redeem 500 + merge 300 = 800; Outflows: buy (260+192) + split 300 = 752 -> Net +48
        self.assertAlmostEqual(rep.net_cashflow_usdc, 48.0, places=4)
        self.assertGreater(rep.est_dynamic_taker_fee_drag_usdc, 0.0)

        codes = {a["code"] for a in rep.anomalies}
        self.assertTrue({"PM-02", "PM-03"}.issubset(codes))

    def test_empty_activities_triggers_proxy_wallet_hint(self) -> None:
        rep = analyze_polymarket(
            {"address": "0x2222222222222222222222222222222222222222", "activities": []}
        )
        self.assertEqual(len(rep.anomalies), 1)
        self.assertEqual(rep.anomalies[0]["code"], "PM-01")
        self.assertIn("Proxy Wallet", rep.anomalies[0]["detail"])


class TestCLIAndReport(unittest.TestCase):
    def test_report_contains_mandatory_disclaimer(self) -> None:
        hl = analyze_hyperliquid(load_hyperliquid_file(SAMPLES / "hyperliquid_sample.json"))
        pm = analyze_polymarket(load_polymarket_file(SAMPLES / "polymarket_sample.json"))
        text = render_text_report(hl, pm)
        self.assertIn(LEGAL_DISCLAIMER, text)
        self.assertNotIn("Tax-Ready", text)

    def test_cli_offline_sample_and_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_json = Path(td) / "audit.json"
            rc = main(["scan", "--offline", "--sample", "--json", str(out_json)])
            self.assertEqual(rc, 0)
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(payload["disclaimer"], LEGAL_DISCLAIMER)
            self.assertEqual(payload["hyperliquid"]["counts"]["fills"], 3)
            self.assertEqual(payload["polymarket"]["counts"]["total_activities"], 5)

    def test_cli_rejects_private_key_argument(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "perp_audit", "scan", "--hl", "0x" + "f" * 64],
            capture_output=True,
            text=True,
            cwd=str(Path(__file__).resolve().parent.parent),
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("SAFETY ABORT", proc.stderr)


if __name__ == "__main__":
    unittest.main()
