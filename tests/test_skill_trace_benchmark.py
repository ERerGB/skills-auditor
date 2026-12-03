"""Include the synthetic journey fixtures and graders in ordinary source discovery."""
from pathlib import Path
import unittest


def load_tests(loader, tests, pattern):
    benchmark = Path(__file__).resolve().parents[1] / "experiments" / "skill-trace-journey"
    return unittest.TestLoader().discover(str(benchmark), pattern="test_*.py")
