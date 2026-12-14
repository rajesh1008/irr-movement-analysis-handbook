"""Chapter 1 §1.6 four-corner interaction verification (Rajesh Ranjan Mahapatra)."""
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def interaction(e: D, a: D, base: D = D("9.0"), both: D = D("8.6")) -> D:
    return both - e - a + base


def test_four_corner_counterexamples():
    # Additive pair: neither reaches 9.0 or 8.6 yet interaction is exactly zero
    assert interaction(D("8.9"), D("8.7")) == D("0.0")
    # Zero effect on old assumptions, material -0.3 effect on new assumptions
    assert interaction(D("9.0"), D("8.9")) == D("-0.3")
    # Assumptions alone hit 8.6, yet engine-first moves +0.2 -> interaction -0.2
    assert interaction(D("9.2"), D("8.6")) == D("-0.2")


def test_ch01_manuscript_contains_four_corner_formula():
    import pytest
    if not (ROOT / "manuscript").exists():
        pytest.skip("manuscript text is outside public code repo")
    txt = (ROOT / "manuscript" / "part1" / "ch01_opening_bridge.md").read_text(encoding="utf-8")
    assert "8.6 - E - A + 9.0" in txt or "8.6 − E − A + 9.0" in txt
    assert "what the brief asks" not in txt.lower()
