"""Simulated sales system (WS1). `make_sut("buggy")` -> SalesSystem with fault switches from sim/faults.py."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from app.schemas import FaultFamily, SutVersion
from sim.faults import for_version

from .system import ChargeResult, SalesSystem


def make_sut(version: SutVersion | str, faults: Iterable[FaultFamily | str] | None = None,
             targets: Mapping[FaultFamily | str, str] | None = None) -> SalesSystem:
    return SalesSystem(for_version(version, faults, targets))


__all__ = ["ChargeResult", "SalesSystem", "make_sut"]
