"""What the agents remember between panels: offers that were really launched, and what each agent did then.

A panel is a rehearsal: ten hypothetical prices must not leave ten memories. So nothing is remembered until a HUMAN
marks one variant of a finished panel as launched. From then on every later panel on the same society (same seed and
operator) shows each agent its own past decisions, and agents who were not in that panel the plain fact of the launch.

The memory text is built by code from the offer and the agent's recorded decision; the agent's own reason is quoted as
text. Stored in data/generated/society/memory.sqlite (not in git, wiped with the folder).
"""

from __future__ import annotations

import hashlib
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from ..schemas import SocietyLaunch, SocietyOffer, SocietyPanelVariant
from . import model as m
from .voices import toman

SHOWN = 3  # an agent is reminded of at most this many launches, the latest ones
DID_FA = {"buy": "آن را خریدی", "stay": "نخریدی و با بسته خودت ماندی", "unsure": "مطمئن نبودی و نخریدی"}


def gb_fa(x: float) -> str:
    return m.fa(f"{x:.1f}".removesuffix(".0")).replace(".", "٫")


def offer_line(o: SocietyOffer) -> str:
    return f"بسته «{o.name}» ({gb_fa(o.data_gb)} گیگ، {m.fa(o.days)} روزه، {toman(o.price_irr)} تومان)"


class Recall:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), timeout=30, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS launches (launch_id INTEGER PRIMARY KEY AUTOINCREMENT, seed INTEGER NOT NULL, operator TEXT NOT NULL,"
            " panel_id TEXT NOT NULL, variant_label TEXT NOT NULL, offer TEXT NOT NULL, n_agents INTEGER NOT NULL, n_bought INTEGER NOT NULL,"
            " actor TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE (panel_id, variant_label))")
        self._db.execute("CREATE TABLE IF NOT EXISTS mem (launch_id INTEGER NOT NULL, agent_id INTEGER NOT NULL, text_fa TEXT NOT NULL,"
                         " PRIMARY KEY (launch_id, agent_id))")
        self._lock = threading.Lock()

    def launches(self, seed: int, operator: str) -> list[SocietyLaunch]:
        with self._lock:
            rows = self._db.execute(
                "SELECT launch_id, panel_id, variant_label, offer, n_agents, n_bought, actor, created_at FROM launches"
                " WHERE seed = ? AND operator = ? ORDER BY launch_id", (seed, operator)).fetchall()
        return [SocietyLaunch(launch_id=r[0], panel_id=r[1], variant_label=r[2], offer=SocietyOffer.model_validate_json(r[3]),
                              n_agents=r[4], n_bought=r[5], actor=r[6], created_at=datetime.fromisoformat(r[7])) for r in rows]

    def commit(self, seed: int, panel_id: str, v: SocietyPanelVariant, actor: str) -> bool:
        """Remember this variant as launched. False if it already was (the same launch is never remembered twice)."""
        with self._lock:
            if self._db.execute("SELECT 1 FROM launches WHERE panel_id = ? AND variant_label = ?", (panel_id, v.label)).fetchone():
                return False
            self._db.execute("BEGIN")
            try:
                cur = self._db.execute(
                    "INSERT INTO launches (seed, operator, panel_id, variant_label, offer, n_agents, n_bought, actor, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (seed, v.offer.operator, panel_id, v.label, v.offer.model_dump_json(), len(v.agents),
                     sum(a.decision == "buy" for a in v.agents), actor, datetime.now(UTC).isoformat()))
                line = offer_line(v.offer)
                self._db.executemany("INSERT INTO mem (launch_id, agent_id, text_fa) VALUES (?,?,?)", [
                    (cur.lastrowid, a.agent_id,
                     f"{line} قبلاً عرضه شد و تو {DID_FA[a.decision]}." + (f" دلیلت آن موقع: «{a.reason_fa.strip()}»" if a.reason_fa.strip() else ""))
                    for a in v.agents])
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return True

    def version(self, seed: int, operator: str) -> str:
        """Changes whenever the society's memory changes, so a panel run before a launch is not mistaken for one after."""
        ids = ",".join(str(x.launch_id) for x in self.launches(seed, operator))
        return hashlib.sha256(ids.encode()).hexdigest()[:12] if ids else ""

    def for_agents(self, seed: int, operator: str, agent_ids: list[int]) -> tuple[dict[int, list[str]], list[SocietyLaunch]]:
        """Each agent's reminders, oldest first: its own past decision, or the bare fact of the launch if it was not asked then."""
        recent = self.launches(seed, operator)[-SHOWN:]
        out: dict[int, list[str]] = {i: [] for i in agent_ids}
        for launch in recent:
            with self._lock:
                own = dict(self._db.execute("SELECT agent_id, text_fa FROM mem WHERE launch_id = ?", (launch.launch_id,)).fetchall())
            fact = f"{offer_line(launch.offer)} قبلاً عرضه شده است."
            for i in agent_ids:
                out[i].append(own.get(i, fact))
        return out, recent

    def clear(self, seed: int, operator: str) -> int:
        with self._lock:
            ids = [r[0] for r in self._db.execute("SELECT launch_id FROM launches WHERE seed = ? AND operator = ?", (seed, operator)).fetchall()]
            for i in ids:
                self._db.execute("DELETE FROM mem WHERE launch_id = ?", (i,))
                self._db.execute("DELETE FROM launches WHERE launch_id = ?", (i,))
        return len(ids)
