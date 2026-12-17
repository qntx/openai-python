"""Fail-closed guards for the SVM extra's solana bound.

x402 2.21 ``ExactSvmScheme`` does ``from solana.rpc.api import Client`` at
module import time; ``solana.rpc.api`` was removed in solana 0.40. An
incompatible resolution must fail here instead of skipping silently.
"""

from __future__ import annotations

import importlib.metadata
import tomllib
from pathlib import Path

import pytest

pytest.importorskip("solana", reason="x402-openai[svm] extra not installed")


def test_solana_rpc_api_client_importable() -> None:
    from solana.rpc.api import Client

    assert Client is not None


def test_locked_solana_is_below_0_40() -> None:
    major, minor = (int(part) for part in importlib.metadata.version("solana").split(".")[:2])
    assert (major, minor) < (0, 40)


def test_exact_svm_scheme_constructs() -> None:
    from solders.keypair import Keypair
    from x402.mechanisms.svm import KeypairSigner
    from x402.mechanisms.svm.exact import ExactSvmScheme

    scheme = ExactSvmScheme(KeypairSigner(Keypair()))
    assert scheme.scheme == "exact"


def test_uv_lock_solana_specifier_matches_pyproject() -> None:
    root = Path(__file__).resolve().parent.parent
    pyproject = tomllib.loads((root / "pyproject.toml").read_text())
    lock = tomllib.loads((root / "uv.lock").read_text())

    (declared,) = (
        dep
        for dep in pyproject["project"]["optional-dependencies"]["svm"]
        if dep.startswith("solana")
    )
    package = next(pkg for pkg in lock["package"] if pkg["name"] == "x402-openai")
    (locked,) = (
        r["specifier"]
        for r in package["metadata"]["requires-dist"]
        if r["name"] == "solana" and r.get("marker") == "extra == 'svm'"
    )
    assert locked == declared.removeprefix("solana")
