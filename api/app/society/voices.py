"""Illustrative reactions of a few synthetic subscribers, written by the language model (Qwen3 on the Arvan gateway).

The model plays one agent at a time from its persona (age group, area, decile, need, budget, current package) and the
offer. Its answer is text for people to read; it is compared with the logit model's probability for that agent but is
never counted in any number on the page. Agents are picked by stratified, seeded sampling across the logit's
probability range, so the readers see likely buyers and likely refusers, not only one kind.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from pydantic import Field

from .. import llm
from ..llm import LLMResult
from ..schemas import Model, SocietyOffer, SocietyRunRequest, SocietyVoice, SocietyVoices, SocietyVoicesRequest
from .model import fa, run

Complete = Callable[..., LLMResult]


class VoiceAnswer(Model):
    decision: Literal["buy", "maybe", "no"]
    reason_fa: str = Field(max_length=300)
    question_fa: str = Field(default="", max_length=200)


AREA_FA = {"urban": "شهر", "rural": "روستا"}
AGE_FA = {"15-29": "۱۵ تا ۲۹ ساله", "30-64": "۳۰ تا ۶۴ ساله", "65+": "۶۵ ساله یا بیشتر"}

SYSTEM = (
    "تو نقش یک مشترک اینترنت همراه در ایران را بازی می‌کنی که فقط با مشخصات داده‌شده تعریف شده است. "
    "به یک بسته تازه واکنش کوتاه و طبیعی فارسی بده، همان‌طور که این آدم در زندگی واقعی می‌گوید. "
    "قیمت‌ها را خودت حساب نکن؛ فقط با عددهای داده‌شده مقایسه کن. "
    "خروجی فقط JSON با کلیدهای decision (یکی از buy، maybe، no)، reason_fa (حداکثر دو جمله) و "
    "question_fa (سؤالی که از پشتیبانی می‌پرسد، یا خالی) باشد."
)


def toman(irr: int) -> str:
    return fa(f"{round(irr / 10):,}").replace(",", "٬")


def persona(a, offer: SocietyOffer) -> str:  # a: SocietyAgent
    return (f"{AGE_FA[a.age_group]}، ساکن {AREA_FA[a.area]}، دهک هزینه‌ای {fa(a.decile)} از ۱۰؛ "
            f"حدود {fa(round(a.need_gb))} گیگ در ماه اینترنت لازم دارد و ماهانه حدود {toman(a.budget_irr)} تومان برای آن کنار می‌گذارد؛ "
            f"بسته فعلی: {a.current_package}.")


def offer_text(o: SocietyOffer) -> str:
    return f"{o.name} از {o.operator}: {fa(o.data_gb)} گیگ، {fa(o.days)} روزه، قیمت {toman(o.price_irr)} تومان."


def pick(agents: list, k: int) -> list:
    """Stratified by the logit probability: sort and take evenly spaced agents (deterministic for a given run)."""
    ordered = sorted(agents, key=lambda a: (a.p_offer_bp, a.id))
    if k >= len(ordered):
        return ordered
    step = (len(ordered) - 1) / (k - 1) if k > 1 else 0
    return [ordered[round(i * step)] for i in range(k)]


def agrees(decision: str, p_bp: int) -> bool:
    if decision == "buy":
        return p_bp >= 3000
    if decision == "no":
        return p_bp < 3000
    return 1000 <= p_bp <= 6000


def voices(req: SocietyVoicesRequest, complete: Complete | None = None) -> SocietyVoices:
    complete = complete or llm.complete_json_with_usage
    sim = run(SocietyRunRequest(offer=req.offer, n_agents=req.n_agents, seed=req.seed), with_sensitivity=False)  # only the agents are needed
    picked = pick(sim.base.agents, req.n_voices)

    def ask(a) -> tuple[object, LLMResult]:
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": f"مشخصات تو: {persona(a, req.offer)}\nبسته تازه: {offer_text(req.offer)}\nواکنشت چیست؟"}]
        return a, complete(f"society/voice/{a.id}", messages, VoiceAnswer)

    with ThreadPoolExecutor(max_workers=4) as pool:  # a few gateway calls at once; order kept by map
        answers = list(pool.map(ask, picked))
    out: list[SocietyVoice] = []
    tin = tout = 0
    cost: int | None = 0
    model = ""
    for a, r in answers:
        v = r.value
        model, tin, tout = r.model, tin + r.tokens_in, tout + r.tokens_out
        cost = None if cost is None or r.cost_irr is None else cost + r.cost_irr
        out.append(SocietyVoice(agent_id=a.id, persona_fa=persona(a, req.offer), decision=v.decision, reason_fa=v.reason_fa,
                                question_fa=v.question_fa, model_p_offer_bp=a.p_offer_bp, agrees=agrees(v.decision, a.p_offer_bp)))
    agreement = round(10000 * sum(v.agrees for v in out) / len(out)) if out else 0
    return SocietyVoices(voices=out, model=model, tokens_in=tin, tokens_out=tout, cost_irr=cost, agreement_bp=agreement)
