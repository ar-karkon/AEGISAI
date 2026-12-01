"""Rehearsal (WS1, except extract.py which is WS2): test generation, runner, readiness report.

Public interface (docs/TEAM.md «رابط‌ها»): `run_tests(tests, sut_version) -> list[TestResult]`.
"""

from .generator import generate_tests
from .runner import rehearse, run_rehearsal, run_tests

__all__ = ["generate_tests", "rehearse", "run_rehearsal", "run_tests"]
