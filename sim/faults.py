"""Fault switches F1..F5 for the simulated sales system (docs/PLAN.md «پنج خانواده خطا»).

The SUT (`sim/sut/`) reads a FaultConfig and nothing else to decide whether to misbehave: the
`buggy` version is the same code as `normal` with one or more switches on. `fixed` is `buggy`
after the patch: same code, switches off (sim/sut/system.py).

Default targets mirror the two reconstructed incidents and the generator's conventions (WS4):
- F1 DATA-48G-180D: Irancell 1397, «یک صفر جا افتاد» (INC-PUB-01)
- F2 DS-MSG-NEW: a newly launched domestic messenger left out of the preferential registry (INC-PUB-02/03)
- F5 dealer: the tariff change of 1405-08-01 is not applied in one sales channel (INC-PUB-04)

`buggy` with no explicit selection turns on ALL five switches, so that one `buggy` build fails every
regression test whatever family it came from (WS2 validates incident tests against it). Pass
`active={...}` to isolate one family (fault panel, unit tests).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from app.schemas import FaultFamily, SutVersion


@dataclass(frozen=True)
class FaultSpec:
    family: FaultFamily
    key: str
    title_fa: str
    default_target: str | None
    found_by: str  # where AEGIS is expected to find it: "rehearsal" | "monitor"


FAULTS: Mapping[FaultFamily, FaultSpec] = MappingProxyType({
    FaultFamily.F1: FaultSpec(FaultFamily.F1, "price_missing_zero", "یک صفر از قیمت بسته جدید جا افتاده است",
                              "DATA-48G-180D", "rehearsal"),
    FaultFamily.F2: FaultSpec(FaultFamily.F2, "domestic_service_unregistered",
                              "سرویس داخلی جدید در فهرست تعرفه ترجیحی اپراتور ثبت نمی‌شود", "DS-MSG-NEW", "monitor"),
    FaultFamily.F3: FaultSpec(FaultFamily.F3, "first_purchase_discount_on_renewal",
                              "تخفیف خرید اول در تمدید زودهنگام دوباره اعمال می‌شود", None, "monitor"),
    FaultFamily.F4: FaultSpec(FaultFamily.F4, "duplicate_payment_callback",
                              "callback تکراری پرداخت دوباره مبلغ را کسر می‌کند", None, "rehearsal"),
    FaultFamily.F5: FaultSpec(FaultFamily.F5, "tariff_change_missing_in_channel",
                              "تغییر تعرفه در یک کانال فروش اعمال نمی‌شود", "dealer", "monitor"),
})


@dataclass(frozen=True)
class FaultConfig:
    version: SutVersion
    active: frozenset[FaultFamily] = frozenset()
    targets: Mapping[FaultFamily, str | None] = field(default_factory=dict)

    def on(self, family: FaultFamily) -> bool:
        return family in self.active

    def target(self, family: FaultFamily) -> str | None:
        return self.targets.get(family, FAULTS[family].default_target)


def for_version(version: SutVersion | str, active: Iterable[FaultFamily | str] | None = None,
                targets: Mapping[FaultFamily | str, str] | None = None) -> FaultConfig:
    """Switch set for a SUT version. Switches can only be turned on in `buggy`."""
    version = SutVersion(version)
    fams = frozenset(FaultFamily(f) for f in active) if active is not None else None
    tg = {FaultFamily(k): v for k, v in (targets or {}).items()}
    if version != SutVersion.buggy:
        if fams:
            raise ValueError(f"faults can only be active in the buggy version, not {version.value}")
        return FaultConfig(version, frozenset(), tg)
    return FaultConfig(version, frozenset(FAULTS) if fams is None else fams, tg)
