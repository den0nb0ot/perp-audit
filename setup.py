from setuptools import find_packages, setup

setup(
    name="perp-audit",
    version="0.1.0",
    description="100% local, read-only Hyperliquid & Polymarket fee-drag X-ray and reconciliation CLI.",
    packages=find_packages(include=["perp_audit*"]),
    package_data={"perp_audit": ["samples/*.json"]},
    python_requires=">=3.9",
    entry_points={"console_scripts": ["perp-audit=perp_audit.cli:main"]},
)
