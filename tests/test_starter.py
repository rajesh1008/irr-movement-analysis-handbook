import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(rel):
    return subprocess.run([sys.executable, str(ROOT / rel)], capture_output=True, text=True, check=True).stdout


def test_starter_reference_output():
    assert _run("starter.py") == "Unexplained change: -0.4 million\n"


def test_advanced_interaction_reference_output():
    assert _run("labs/advanced_interaction.py").splitlines() == [
        "balance: 0.8000 to 1.1000, mean 0.9467",
        "rate: 1.0000 to 1.3200, mean 1.1567",
        "fx: 0.4000 to 0.6000, mean 0.4967",
    ]


def test_starter_hand_trace():
    from decimal import Decimal as D
    assert D("9") - D("12") - (D("-5") + D("2")) == 0
    assert D("8.6") - D("12") - (D("-5") + D("2")) == D("-0.4")
