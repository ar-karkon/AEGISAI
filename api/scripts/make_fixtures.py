"""Generate contracts/fixtures/*.json from the Pydantic contracts.

Every fixture is built from a real model instance, so a fixture that no longer matches
api/app/schemas.py fails here instead of silently breaking the web app.
The numbers are the demo story from docs/PLAN.md (synthetic data, seed 42); anything
that must come from a real run is left null.

Run: make fixtures
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.schemas import (
    AgentStep,
    Alert,
    AlertState,
    AuditEvent,
    Clause,
    ComplaintCluster,
    Cond,
    Document,
    Evidence,
    FaultResult,
    Health,
    Hypothesis,
    Incident,
    IncidentState,
    Job,
    JobState,
    ProposedTest,
    Readiness,
    RehearsalReport,
    Rule,
    RuleSet,
    RuleStatus,
    ServiceHealth,
    Severity,
    Signal,
    SourceRef,
    SutVersion,
    TestCase,
    TestOutcome,
    TestResult,
    TestValidation,
)

OUT = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"
T0 = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)
DOC = "CIRC-1405-07"


def dump(name: str, obj) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    data = obj.model_dump(mode="json", by_alias=True, exclude_none=True) if hasattr(obj, "model_dump") \
        else [o.model_dump(mode="json", by_alias=True, exclude_none=True) for o in obj]
    (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    # sample circular (team-written, synthetic). Clauses 4, 6 and 8 give the F3, F4 and F5 rules of WS1's
    # demo ruleset a source clause. Offsets are those of the text joined with "\n" (demo_circular recomputes them).
    texts = [
        ("2", "قیمت هر گیگابایت بسته‌های اینترنت باید در بازه کف و سقف مصوب تعرفه باشد.", []),
        ("3", "قیمت بسته ۴۸ گیگابایت شش‌ماهه ۱٬۱۵۰٬۰۰۰ ریال تعیین می‌شود.", []),
        ("4", "تمدید بسته، حتی پیش از پایان اعتبار، به قیمت فهرست انجام می‌شود و تخفیف خرید اول فقط در نخستین خرید اعمال می‌شود.", []),
        ("5", "ترافیک سرویس‌های داخلی ثبت‌شده با ضریب تعرفه داخلی محاسبه می‌شود.", []),
        ("6", "برای هر پرداخت فقط یک بار وجه از حساب مشترک کسر می‌شود، حتی اگر تأییدیه درگاه پرداخت بیش از یک بار برسد.", []),
        ("7", "مشترکان خاص تا پایان روز از تخفیف ویژه بهره‌مند می‌شوند.", ["مشترکان خاص", "پایان روز"]),
        ("8", "تعرفه جدید از تاریخ اجرا در همه کانال‌های فروش، شامل اپلیکیشن، کد دستوری، وب‌سایت و نمایندگی، اعمال می‌شود.", []),
    ]
    clauses, offset = [], 0
    for no, text, ambiguous in texts:
        clauses.append(Clause(no=no, text=text, start_offset=offset, end_offset=offset + len(text), ambiguous_terms=ambiguous))
        offset += len(text) + 1
    dump("document", Document(id=DOC, title="بخشنامه بسته ۴۸ گیگ شش‌ماهه · نسخه ۳", sha256="9f3c…a71e", clauses=clauses, uploaded_at=T0 - timedelta(hours=11)))

    rules = [
        Rule(rule_id="R-PRICE-BAND", description="قیمت هر گیگ بسته داده در بازه مصوب",
             when=Cond(eq=["item.kind", "standard"]),
             assert_=Cond(and_=[Cond(gte=["item.price_per_gb_irr", "band.floor_per_gb_irr"]), Cond(lte=["item.price_per_gb_irr", "band.ceiling_per_gb_irr"])]),
             severity=Severity.block, source=SourceRef(document_id=DOC, clause_no="2"), status=RuleStatus.approved, confidence_bp=9600),
        Rule(rule_id="R-BUNDLE-PRICE", description="قیمت بسته ۴۸ گیگ شش‌ماهه ۱٬۱۵۰٬۰۰۰ ریال",
             when=Cond(eq=["item.sku", "DATA-48G-180D"]), assert_=Cond(eq=["item.price_irr", 1150000]),
             severity=Severity.block, source=SourceRef(document_id=DOC, clause_no="3"), status=RuleStatus.approved, confidence_bp=9800),
        Rule(rule_id="R-DOMESTIC-RATE", description="سرویس داخلی ثبت‌شده با ضریب داخلی",
             when=Cond(in_=["event.service_id", "registry.domestic"]), assert_=Cond(eq=["charge.rate", "tariff.domestic_rate"]),
             severity=Severity.block, source=SourceRef(document_id=DOC, clause_no="5"), status=RuleStatus.draft, confidence_bp=9300),
    ]
    dump("ruleset", RuleSet(id="RS-07-v3", document_id=DOC, version=3, rules=rules, locked=False))

    fail = TestResult(test_id="T-R-PB-0412", rule_id="R-BUNDLE-PRICE", outcome=TestOutcome.failed, expected=1150000, actual=115000,
                      delta_irr=-1035000, source=SourceRef(document_id=DOC, clause_no="3"), trace_id="tr_8812")
    dump("rehearsal_report_buggy", RehearsalReport(rehearsal_id="RH-9131", ruleset_id="RS-07-v3", sut_version=SutVersion.buggy, readiness=Readiness.blocked,
         counts={TestOutcome.passed: 1201, TestOutcome.failed: 2, TestOutcome.unknown: 43, TestOutcome.error: 2}, failures=[fail],
         unresolved_clauses=["7"], memory_tests_run=68, duration_ms=None))
    dump("rehearsal_report_fixed", RehearsalReport(rehearsal_id="RH-9132", ruleset_id="RS-07-v3", sut_version=SutVersion.fixed, readiness=Readiness.ready,
         counts={TestOutcome.passed: 1202, TestOutcome.failed: 0, TestOutcome.unknown: 44, TestOutcome.error: 2}, failures=[],
         unresolved_clauses=["7"], memory_tests_run=68, duration_ms=None))

    alert = Alert(alert_id="ALR-0142", title="ترافیک داخلی «جشنواره پاییز» با تعرفه بین‌الملل کسر می‌شود", metric="mismatch_rate",
                  campaign_id="CIRC-1405-06", started_at=T0 + timedelta(minutes=15), detected_at=T0 + timedelta(minutes=38),
                  state=AlertState.investigating, severity="critical", impact_irr=910_000_000, affected_events=3482,
                  signals=[Signal(kind="deterministic", summary="مبلغ کسرشده ≠ حجم × ضریب داخلی مصوب"),
                           Signal(kind="statistical", summary="robust z بالای ۴ در دو پنجره", robust_z=7.8, windows=2),
                           Signal(kind="complaints", summary="خوشه «ترافیک داخلی حساب شد» ۱۴ برابر شد")],
                  merged_alert_ids=["ALR-0143"])
    dump("alerts", [alert])
    dump("complaint_clusters", [ComplaintCluster(cluster_id="C1", label_fa="ترافیک داخلی حساب شد", size=168, growth_ratio=14.0),
                                ComplaintCluster(cluster_id="C2", label_fa="حجم بسته زود تمام شد", size=41, growth_ratio=1.2)])

    ev = [Evidence(evidence_id="ev_12", tool="diff_expected_actual", summary="ضریب بین‌الملل به‌جای داخلی؛ قیمت بسته درست", rows=50),
          Evidence(evidence_id="ev_15", tool="domestic_service_registry", summary="«ویدیو ایکس» در فهرست ترجیحی نیست", rows=1),
          Evidence(evidence_id="ev_19", tool="catalog_changes", summary="سرویس جدید ۲۱:۰۰ اضافه شد", rows=1),
          Evidence(evidence_id="ev_21", tool="search_tickets", summary="۱۶۸ تیکت در یک خوشه", rows=12),
          Evidence(evidence_id="ev_07", tool="query_metric", summary="نرخ مغایرت در همه کانال‌ها برابر", rows=4),
          Evidence(evidence_id="ev_03", tool="query_metric", summary="تأخیر ورود رخداد عادی", rows=4)]
    hyps = [Hypothesis(rank=1, cause="سرویس داخلی جدید در فهرست تعرفه ترجیحی ثبت نشده", supporting=["ev_12", "ev_15", "ev_19", "ev_21"], verdict="supported"),
            Hypothesis(rank=2, cause="خطای ضریب در یک کانال فروش", contradicting=["ev_07"], verdict="rejected"),
            Hypothesis(rank=3, cause="تأخیر در ثبت رخداد مصرف", missing=["ev_03"], verdict="insufficient")]
    steps = [AgentStep(n=1, phase="triage", call='get_alert("ALR-0142")', summary="پنجره ۲۱:۱۵ به بعد، فقط ترافیک داخلی", latency_ms=400),
             AgentStep(n=2, phase="plan", call="plan → 3 hypotheses", summary="سه فرضیه اولیه", latency_ms=6100, tokens=2310),
             AgentStep(n=3, phase="tool", call="diff_expected_actual(txn_ids[50])", summary="اختلاف فقط در ضریب", latency_ms=1200, evidence_ids=["ev_12"])]
    dump("incident", Incident(incident_id="INC-0142", alert_id="ALR-0142", state=IncidentState.investigating, hypotheses=hyps, evidence=ev, steps=steps, tool_calls_used=7))

    test = TestCase(test_id="T-1248", title="هر سرویس داخلی جدید باید در فهرست ترجیحی باشد",
                    given={"service.domestic": True, "service.activated_before_event": True}, when={"event.kind": "usage"},
                    expect=Cond(and_=[Cond(in_=["service.id", "registry.domestic"]), Cond(eq=["charge.rate", "tariff.domestic_rate"])]),
                    origin="incident", origin_ref="INC-0142", scope={"product_family": "data"}, kind="regression", status="draft")
    dump("proposed_test", ProposedTest(incident_id="INC-0142", test=test,
         validation=TestValidation(buggy=TestOutcome.failed, fixed=TestOutcome.passed, normal=TestOutcome.passed, attempts=2)))

    dump("fault_result", FaultResult(fault_id="FX-001", detected=True, where="rehearsal", correct_cause_rank=1, time_to_detect_s=None))
    dump("audit", [AuditEvent(at=T0 + timedelta(minutes=47), actor="human:sales_expert", action="incident.confirm", object_ref="INC-0142",
                              detail={"rank": 1}, prev_hash="c41d", hash="0a8f"),
                   AuditEvent(at=T0 + timedelta(minutes=43), actor="model:qwen3-30b-a3b", action="llm.call", object_ref="investigate",
                              tokens_in=15200, tokens_out=3200, cost_irr=86000, prev_hash="72be", hash="c41d")])
    dump("jobs", [Job(job_id="job_9131", type="rehearsal.run", state=JobState.done, progress_bp=10000, attempts=1, worker="worker-1", result_ref="RH-9131")])
    dump("health", Health(ok=True, version="0.1.0", services=[ServiceHealth(name="api", ok=True), ServiceHealth(name="db", ok=True),
                                                               ServiceHealth(name="arvan_gateway", ok=True, latency_ms=412)]))
    print(f"fixtures written to {OUT}")


if __name__ == "__main__":
    main()
