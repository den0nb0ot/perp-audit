"""Safety guardrails, legal disclaimers, secret rejection, and fail-loud schema checks."""

from __future__ import annotations

import re
from typing import Iterable, Mapping

LEGAL_DISCLAIMER = (
    "DISCLAIMER: perp-audit is a local data reconciliation, fee-drag analysis, and "
    "pre-import hygiene utility ONLY. It is NOT tax, legal, accounting, or financial advice. "
    "Always verify reconciled records with a qualified professional before filing."
)

EVM_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
HEX_64_RE = re.compile(r"^(0x)?[0-9a-fA-F]{64}$")
SEED_WORDS_RE = re.compile(r"^[a-z]+(\s+[a-z]+){11,23}$")


class SafetyError(ValueError):
    """Raised when a user accidentally passes a private key, seed phrase, or invalid input."""


class SchemaDriftError(RuntimeError):
    """Raised fail-loud when upstream API or local file schema changes unexpectedly."""


def validate_public_address(raw: str, label: str = "wallet address") -> str:
    """
    Strictly accepts ONLY a public 40-hex EVM address (0x...).
    Immediately aborts without echoing secret material if a 64-hex private key,
    12/24-word mnemonic, or API secret-like string is detected.
    """
    if not isinstance(raw, str):
        raise SafetyError(f"Invalid {label}: expected a 0x... public EVM address.")
    val = raw.strip()
    if not val:
        raise SafetyError(f"Empty {label}: expected a 0x... public EVM address.")

    if HEX_64_RE.match(val):
        raise SafetyError(
            f"SAFETY ABORT: Detected a 64-hex string in {label} (looks like a private key or tx hash). "
            "perp-audit is 100% READ-ONLY and NEVER accepts private keys. Input was NOT logged."
        )

    if SEED_WORDS_RE.match(val.lower()):
        raise SafetyError(
            f"SAFETY ABORT: Detected a multi-word phrase in {label} (looks like a seed phrase/mnemonic). "
            "perp-audit NEVER accepts seed phrases. Input was NOT logged."
        )

    if not EVM_ADDRESS_RE.match(val):
        raise SafetyError(
            f"Invalid {label}: expected a public 42-character EVM address (0x + 40 hex chars). "
            "Do NOT pass API secrets, private keys, or ENS names."
        )

    return val.lower()


def assert_required_keys(
    record: Mapping[str, object],
    required_keys: Iterable[str],
    source: str,
) -> None:
    """Fail-loud schema validator so upstream API/file drift never silently corrupts numbers."""
    missing = [k for k in required_keys if k not in record]
    if missing:
        found = sorted(record.keys())
        raise SchemaDriftError(
            f"SCHEMA DRIFT DETECTED in {source}: missing required field(s) {missing}. "
            f"Observed keys: {found}. "
            "Refusing to compute silent/wrong totals. See FAQ.md#schema-drift or run `perp-audit doctor`."
        )
