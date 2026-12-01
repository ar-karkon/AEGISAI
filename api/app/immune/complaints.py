"""Complaint clustering: embed each ticket, assign it online to the nearest cluster (cosine), and
watch clusters that grow suddenly.

Embedding: `app.llm.embed` (BGE-M3 via WS2) when it exists and the gateway is configured;
otherwise a local, deterministic hashed character n-gram vector. The local embedder is a
fallback for development and offline bench runs, and is reported as such.
"""

from __future__ import annotations

import bisect
import hashlib
import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np

from app import schemas

log = logging.getLogger(__name__)
DIM = 1024
_NORM = str.maketrans({"ي": "ی", "ك": "ک", "‌": " ", **{c: "0" for c in "۰۱۲۳۴۵۶۷۸۹0123456789"}})


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_NORM)).strip()


def local_embed(texts: Sequence[str]) -> list[list[float]]:
    out = []
    for text in texts:
        v = np.zeros(DIM)
        s = f" {_normalize(text)} "
        for n in (3, 4):
            for i in range(len(s) - n + 1):
                h = int.from_bytes(hashlib.blake2b(s[i:i + n].encode(), digest_size=4).digest(), "little")
                v[h % DIM] += 1.0
        norm = np.linalg.norm(v)
        out.append((v / norm if norm else v).tolist())
    return out


def pick_embedder() -> tuple[Callable[[Sequence[str]], list[list[float]]], str]:
    try:
        from app import llm
        from app.settings import settings

        if hasattr(llm, "embed") and settings.arvan_api_key:
            return llm.embed, settings.model_embed
    except Exception as e:  # noqa: BLE001 - any failure falls back to the local embedder
        log.warning("llm.embed unavailable (%s); using local embedder", e)
    return local_embed, "local-hashed-ngram"


@dataclass
class Cluster:
    cid: str
    centroid: np.ndarray
    times: list[datetime] = field(default_factory=list)
    ticket_ids: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    campaigns: dict[str, int] = field(default_factory=dict)
    peak_growth: float = 0.0
    alerted_at: datetime | None = None

    def count(self, start: datetime, end: datetime) -> int:
        return bisect.bisect_right(self.times, end) - bisect.bisect_right(self.times, start)


@dataclass
class ComplaintParams:
    similarity: float = 0.8  # PLAN: cosine > 0.8 (BGE-M3)
    local_similarity: float = 0.55  # the hashed n-gram space is less dense; tuned on test templates
    window_h: int = 24
    history_days: int = 7
    baseline_floor_per_day: float = 1.0
    growth_alert: float = 4.0
    min_size_alert: int = 15


class ComplaintWatcher:
    def __init__(self, embed: Callable[[Sequence[str]], list[list[float]]], embedder_name: str,
                 params: ComplaintParams | None = None):
        self.embed = embed
        self.embedder_name = embedder_name
        self.p = params or ComplaintParams()
        self.threshold = self.p.local_similarity if embedder_name.startswith("local") else self.p.similarity
        self.clusters: list[Cluster] = []
        self.first_ticket_at: datetime | None = None

    def add_batch(self, tickets: Sequence[schemas.Ticket]) -> None:
        if not tickets:
            return
        vecs = self.embed([t.text_fa for t in tickets])
        for t, v in zip(tickets, vecs, strict=True):
            self._add(t, np.asarray(v, dtype=float))

    def _add(self, t: schemas.Ticket, v: np.ndarray) -> None:
        self.first_ticket_at = self.first_ticket_at or t.created_at
        best, best_sim = None, -1.0
        for c in self.clusters:
            sim = float(v @ c.centroid / (np.linalg.norm(c.centroid) or 1.0))
            if sim > best_sim:
                best, best_sim = c, sim
        if best is None or best_sim < self.threshold:
            best = Cluster(cid=f"C{len(self.clusters) + 1}", centroid=np.zeros_like(v))
            self.clusters.append(best)
        best.centroid = best.centroid + v
        best.times.append(t.created_at)
        best.ticket_ids.append(t.ticket_id)
        best.texts.append(t.text_fa)
        if t.campaign_id:
            best.campaigns[t.campaign_id] = best.campaigns.get(t.campaign_id, 0) + 1

    def evaluate(self, now: datetime) -> list[tuple[Cluster, int, float]]:
        """Clusters that just started a sudden growth: [(cluster, size in window, growth ratio)]."""
        if self.first_ticket_at is None or now - self.first_ticket_at < timedelta(days=self.p.history_days):
            return []
        fired = []
        w = timedelta(hours=self.p.window_h)
        for c in self.clusters:
            recent = c.count(now - w, now)
            if not recent:
                continue
            prev = c.count(now - w - timedelta(days=self.p.history_days), now - w)
            growth = recent / max(prev / self.p.history_days, self.p.baseline_floor_per_day)
            c.peak_growth = max(c.peak_growth, growth)
            quiet = c.alerted_at is None or now - c.alerted_at > timedelta(days=self.p.history_days)
            if growth >= self.p.growth_alert and recent >= self.p.min_size_alert and quiet:
                c.alerted_at = now
                fired.append((c, recent, growth))
        return fired

    def label(self, c: Cluster) -> str:
        """The ticket closest to the centroid, shortened. No model writes this label."""
        vecs = np.asarray(self.embed(c.texts[-50:]))
        i = int(np.argmax(vecs @ c.centroid))
        text = c.texts[-50:][i]
        return text if len(text) <= 60 else text[:59] + "…"

    def snapshot(self) -> list[schemas.ComplaintCluster]:
        out = [schemas.ComplaintCluster(cluster_id=c.cid, label_fa=self.label(c), size=len(c.times),
                                        growth_ratio=round(c.peak_growth, 1), sample_ticket_ids=c.ticket_ids[-5:])
               for c in self.clusters]
        return sorted(out, key=lambda c: (-c.growth_ratio, -c.size, c.cluster_id))
