"""Synthetic society prototype: deterministic numbers, sane economics, honest sources, LLM only for voices."""

from __future__ import annotations

import csv
from dataclasses import replace

from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app import main
from app.llm import LLMResult
from app.schemas import SocietyOffer, SocietyRunRequest, SocietyVoicesRequest
from app.society import model
from app.society.voices import VoiceAnswer, agrees, pick, voices

OFFER = SocietyOffer(name="۴۸ گیگ ۶ ماهه", data_gb=48, days=180, price_irr=5_600_000)


def req(**kw) -> SocietyRunRequest:
    return SocietyRunRequest(offer=kw.pop("offer", OFFER), n_agents=kw.pop("n_agents", 400), **kw)


def test_every_param_is_sourced_or_marked_as_assumption():
    rows = list(csv.DictReader(model.PARAMS_CSV.open(encoding="utf-8-sig")))
    assert rows
    for r in rows:
        assert r["status"] in {"sourced", "derived", "assumption"}, r["param"]
        if r["status"] == "sourced":
            assert r["source_url"].startswith("https://"), r["param"]
    adult = sum(model.pf(k) for k in ("age_share_0_14", "age_share_15_29", "age_share_30_64", "age_share_65_plus"))
    assert adult == 100


def test_same_seed_same_numbers_and_different_seed_differs():
    a, b = model.run(req(seed=7)), model.run(req(seed=7))
    assert a == b
    assert model.run(req(seed=8)).base.agents != a.base.agents


def test_population_follows_the_public_shares():
    people = model.population(5000, 1)
    urban = sum(p.area == "urban" for p in people) / len(people)
    young = sum(p.age_group == "15-29" for p in people) / len(people)
    assert abs(urban - model.pf("urban_share") / 100) < 0.03
    expected_young = model.pf("age_share_15_29") / (100 - model.pf("age_share_0_14"))
    assert abs(young - expected_young) < 0.03
    assert all(1 <= p.decile <= 10 and p.budget_irr > 0 and p.need_gb > 0 for p in people)


def test_one_zero_missing_sells_more_and_loses_revenue():
    r = model.run(req(alt_price_irr=OFFER.price_irr // 10))
    assert r.alt is not None
    assert r.alt.adoption_bp > r.base.adoption_bp
    assert r.alt.revenue_delta_irr_per_agent < r.base.revenue_delta_irr_per_agent


@settings(max_examples=25, deadline=None)
@given(st.integers(min_value=200_000, max_value=50_000_000), st.integers(min_value=110, max_value=300))
def test_adoption_never_rises_with_price(price, pct):
    cheap = model.run(req(n_agents=150, offer=OFFER.model_copy(update={"price_irr": price})))
    dear = model.run(req(n_agents=150, offer=OFFER.model_copy(update={"price_irr": price * pct // 100})))
    assert dear.base.adoption_bp <= cheap.base.adoption_bp


def test_shares_and_curve_are_consistent():
    s = model.run(req()).base
    assert 0 <= s.adoption_bp <= 10000
    assert sum(x.n_agents for x in s.by_decile) == 400 == sum(x.n_agents for x in s.by_age)
    curve = [p.cumulative_adoption_bp for p in s.diffusion]
    assert curve == sorted(curve) and curve[-1] <= s.adoption_bp
    offer_row = [x for x in s.shifts if x.package.endswith("(پیشنهاد)")]
    assert offer_row and offer_row[0].share_before_bp == 0
    assert abs(offer_row[0].share_after_bp - s.adoption_bp) <= 1


def test_an_offer_nobody_takes_changes_nothing():
    """The effect of an offer is with-offer minus without-offer under the same model: no adopters, no revenue change."""
    s = model.run(req(offer=OFFER.model_copy(update={"price_irr": OFFER.price_irr * 1000}))).base
    assert s.adoption_bp == 0
    assert s.revenue_delta_irr_per_agent == 0 and s.revenue_delta_irr_scaled == 0
    assert all(x.share_before_bp == x.share_after_bp for x in s.shifts)
    assert s.sensitivity is not None
    assert s.sensitivity.revenue_min_irr_scaled == 0 == s.sensitivity.revenue_max_irr_scaled


@settings(max_examples=25, deadline=None)
@given(st.floats(min_value=0.5, max_value=500), st.integers(min_value=1, max_value=365), st.integers(min_value=50_000, max_value=100_000_000))
def test_revenue_change_is_only_what_the_adopters_bring(gb, days, price):
    """Per agent: P(offer) × (offer's monthly cost − what the agent was expected to pay without it); others only lose share."""
    people = model.population(120, 3)
    pkgs = model.catalog("همراه اول")
    new = model.offer_package(SocietyOffer(name="x", data_gb=gb, days=days, price_irr=price))
    expected = 0.0
    for person in people:
        cur, without, with_offer = model.choice(person, pkgs, new)
        assert cur == model.current_package(person, pkgs)
        assert abs(sum(without) - 1) < 1e-9 and abs(sum(with_offer) - 1) < 1e-9
        assert all(w <= b + 1e-12 for b, w in zip(without, with_offer[:-1], strict=True))
        expected += with_offer[-1] * (new.cost_month_irr - model.expected_cost(pkgs, without))
    adoption, delta = model.headline(people, pkgs, new)
    assert 0 <= adoption <= 1
    assert abs(delta - expected / len(people)) <= 1e-6 * max(1.0, abs(delta))


def test_sensitivity_covers_every_assumed_number_and_contains_the_headline():
    r = model.run(req(alt_price_irr=OFFER.price_irr // 10))
    assumed = [p.param for p in model.load_params() if p.status == "assumption"]
    for s in (r.base, r.alt):
        g = s.sensitivity
        own = [p for p in assumed if p != "decile_multipliers" and not p.startswith(("persona_", "panel_"))]
        assert [x.param for x in g.rows] == model.assumed_scalars() == own
        assert all((x.low_factor, x.high_factor) == model.SENSITIVITY_FACTORS for x in g.rows)
        assert g.adoption_min_bp <= s.adoption_bp <= g.adoption_max_bp
        assert g.revenue_min_irr_scaled <= s.revenue_delta_irr_scaled <= g.revenue_max_irr_scaled
        assert g.adoption_min_bp == min(s.adoption_bp, *(v for x in g.rows for v in (x.adoption_at_low_bp, x.adoption_at_high_bp)))
        assert g.revenue_max_irr_scaled == max(s.revenue_delta_irr_scaled, *(v for x in g.rows for v in (x.revenue_at_low_irr_scaled, x.revenue_at_high_irr_scaled)))
    inertia = next(x for x in r.base.sensitivity.rows if x.param == "inertia")
    assert inertia.adoption_at_high_bp < r.base.adoption_bp < inertia.adoption_at_low_bp  # more habit, fewer switchers


def test_sensitivity_leaves_the_parameters_untouched():
    before = model.pf("inertia")
    a = model.run(req())
    assert model.pf("inertia") == before and model.run(req()) == a
    with model.assuming("inertia", before * 2):
        assert model.pf("inertia") == before * 2
    assert model.pf("inertia") == before


def test_scaled_revenue_uses_operator_subscribers():
    r = model.run(req())
    assert r.scaled_subscribers == round(model.pf("mobile_internet_users") * 0.54)
    assert abs(r.base.revenue_delta_irr_scaled - r.base.revenue_delta_irr_per_agent * r.scaled_subscribers) <= r.scaled_subscribers


def fake_complete(decision="buy"):
    calls = []

    def complete(task, messages, schema):
        assert schema is VoiceAnswer
        calls.append(messages)
        return LLMResult(value=VoiceAnswer(decision=decision, reason_fa="قیمتش برای من مناسب است."), model="m",
                         tokens_in=10, tokens_out=5, cost_irr=7, latency_ms=1, calls=1, mode="json_schema")

    complete.calls = calls
    return complete


def test_voices_are_stratified_and_never_change_the_numbers():
    sim = model.run(req())
    picked = pick(sim.base.agents, 5)
    ps = [a.p_offer_bp for a in picked]
    assert ps == sorted(ps) and ps[0] == min(a.p_offer_bp for a in sim.base.agents)
    f = fake_complete()
    v = voices(SocietyVoicesRequest(offer=OFFER, n_agents=400, n_voices=5), complete=f)
    assert len(v.voices) == 5 and len(f.calls) == 5 and v.cost_irr == 35
    assert "قیمت‌ها را خودت حساب نکن" in f.calls[0][0]["content"]
    assert model.run(req()) == sim  # asking the model changed nothing in the simulation
    assert v.agreement_bp == round(10000 * sum(x.agrees for x in v.voices) / 5)


def test_agreement_rule():
    assert agrees("buy", 5000) and not agrees("buy", 100)
    assert agrees("no", 100) and not agrees("no", 8000)
    assert agrees("maybe", 3000) and not agrees("maybe", 9000)


def test_api_runs_and_voices_without_gateway_say_503(monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, api_key=""))
    c = TestClient(main.app)
    r = c.post("/api/v1/society/runs", json={"offer": OFFER.model_dump(), "n_agents": 200, "alt_price_irr": 560_000})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["alt"]["adoption_bp"] > body["base"]["adoption_bp"] and body["caveats"]
    assert c.get("/api/v1/society/params").status_code == 200

    def broken(*a, **k):
        raise RuntimeError("ARVAN_BASE_URL / ARVAN_API_KEY not set")

    monkeypatch.setattr("app.society.voices.llm.complete_json_with_usage", broken)
    r = c.post("/api/v1/society/voices", json={"offer": OFFER.model_dump(), "n_agents": 200, "n_voices": 2})
    assert r.status_code == 503 and "درگاه مدل" in r.json()["detail"]
