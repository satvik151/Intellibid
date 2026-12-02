"""Local Ollama model benchmark comparing accuracy, grounding, latency, and tokens."""

from __future__ import annotations

import json
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

from core.config import get_settings
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.evaluation.engine import evaluate_contractor
from core.extraction.contractor_extractor import extract_contractor_profile
from core.extraction.evidence import validate_source_references
from core.extraction.tender_extractor import extract_tender_summary
from core.llm.base import LLMError
from core.llm.ollama_client import OllamaClient
from eval.dev_fixtures import (
    build_financial_dev_cases,
    build_sample_tender_for_benchmark,
    build_scope_and_tech_dev_cases,
)


def _ollama_version(base_url: str) -> str:
    try:
        r = httpx.get(f"{base_url.rstrip('/')}/api/version", timeout=5.0)
        if r.status_code == 200:
            return str(r.json().get("version", "unknown"))
    except Exception:
        pass
    return "unknown"


def benchmark_model(model_name: str, *, base_url: str, context_size: int = 8192) -> dict[str, Any]:
    """Run standardized development benchmark cases against a single local Ollama model."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        client = OllamaClient(
            base_url=base_url,
            model=model_name,
            timeout_seconds=300,
            max_retries=2,
            temperature=0.0,
            context_size=context_size,
            cache_dir=Path(tmp_dir) / "bench_cache",
            cache_enabled=False,
        )
        avail = client.check_availability(model_name)

        latencies: list[float] = []
        raw_money_correct = 0
        grounded_money_correct = 0
        money_cases = build_financial_dev_cases()

        # 1. Tender + Contractor Financial Grounding cases
        for case in money_cases:
            t_start = time.perf_counter()
            try:
                if case.concept == "estimated_budget":
                    summary, _ = extract_tender_summary(
                        parsed_docs=case.docs,
                        project_title="Benchmark Financial",
                        project_category="Bridges",
                        currency="INR",
                        llm_client=client,
                        model=model_name,
                        context_size=context_size,
                    )
                    grounded_val = summary.estimated_budget
                    # Check raw ungrounded LLM output in warnings if corrected
                    corrected = any(
                        "corrected" in w.lower() or "recovered" in w.lower()
                        for w in summary.warnings
                    )
                    if grounded_val == case.expected_value:
                        grounded_money_correct += 1
                        if not corrected:
                            raw_money_correct += 1
                else:
                    profile = extract_contractor_profile(
                        contractor_id=f"ctr_{case.case_id}",
                        contractor_name="Benchmark Contractor",
                        parsed_docs=case.docs,
                        llm_client=client,
                        model=model_name,
                        context_size=context_size,
                    )
                    grounded_val = (
                        profile.quoted_amount
                        if case.concept == "quoted_total"
                        else profile.annual_turnover
                    )
                    corrected = any(
                        "corrected" in w.lower() or "recovered" in w.lower()
                        for w in profile.warnings
                    )
                    if grounded_val == case.expected_value:
                        grounded_money_correct += 1
                        if not corrected:
                            raw_money_correct += 1
            except LLMError:
                pass
            latencies.append(time.perf_counter() - t_start)

        # 2. Tender extraction + Technical deviation + Scope + Timeline + Contradiction
        tender_summary, tender_doc = build_sample_tender_for_benchmark()
        t_start = time.perf_counter()
        tender_extracted_ok = False
        try:
            ext_summary, _ = extract_tender_summary(
                parsed_docs=[tender_doc],
                project_title="NHAI Benchmark Culvert",
                project_category="Bridges",
                currency="INR",
                llm_client=client,
                model=model_name,
                context_size=context_size,
            )
            tender_extracted_ok = len(ext_summary.criteria) >= 1
        except LLMError:
            pass
        latencies.append(time.perf_counter() - t_start)

        # 3. Scope + Technical evaluation cases
        scope_cases = build_scope_and_tech_dev_cases()
        scope_correct = 0
        total_evidence_refs = 0
        valid_evidence_refs = 0

        tech_bid_doc = ParsedDocument(
            document_id="bench_bid_tech",
            content_hash="bench_bt",
            parser_version="1.0",
            processing_status="completed",
            text_segments=[
                ParsedSegment(
                    segment_id="bt_b1",
                    text=(
                        "Quoted Total: Rs. 1,10,00,000 (GST included). "
                        "Proposed completion: 24 months. "
                        "Concrete grade M25 proposed instead of M30. "
                        "Temporary traffic diversion signage is excluded by others."
                    ),
                    kind="paragraph",
                    source=SourceReference(
                        document_id="bench_bid_tech",
                        filename="bid_tech.pdf",
                        page_no=1,
                        source_text=(
                            "Concrete grade M25 proposed instead of M30. "
                            "Temporary traffic diversion signage is excluded by others."
                        ),
                    ),
                )
            ],
        )

        t_start = time.perf_counter()
        tech_deviation_ok = False
        timeline_deviation_ok = False
        try:
            prof = extract_contractor_profile(
                contractor_id="ctr_bench",
                contractor_name="Bench Infra",
                parsed_docs=[tech_bid_doc],
                llm_client=client,
                model=model_name,
                context_size=context_size,
            )
            ev = evaluate_contractor(
                contractor_profile=prof,
                contractor_docs=[tech_bid_doc],
                tender_summary=tender_summary,
                llm_client=client,
                model=model_name,
                project_id="proj_bench",
                batch_semantic_criteria=False,
                context_size=context_size,
            )
            for f in ev.criterion_findings:
                total_evidence_refs += len(f.evidence)
                valid_refs, _ = validate_source_references(f.evidence, [tech_bid_doc])
                valid_evidence_refs += len(valid_refs)
                if f.criterion_id == "b_tech" and f.status == "Deviation":
                    tech_deviation_ok = True
            for s in ev.scope_findings:
                if s.criterion_id == "b_scope" and s.status == "Excluded":
                    scope_correct += 1
            timeline_deviation_ok = prof.proposed_duration == 24
        except LLMError:
            pass
        latencies.append(time.perf_counter() - t_start)

        # Additional scope cases
        for sc in scope_cases[:3]:
            t_start = time.perf_counter()
            try:
                single_summary = tender_summary.model_copy(
                    update={"criteria": [sc.criterion], "review_status": "approved"}
                )
                prof_sc = extract_contractor_profile(
                    contractor_id=f"ctr_{sc.case_id}",
                    contractor_name="Scope Bench",
                    parsed_docs=sc.docs,
                    llm_client=client,
                    model=model_name,
                    context_size=context_size,
                )
                ev_sc = evaluate_contractor(
                    contractor_profile=prof_sc,
                    contractor_docs=sc.docs,
                    tender_summary=single_summary,
                    llm_client=client,
                    model=model_name,
                    project_id="proj_bench_sc",
                    batch_semantic_criteria=False,
                    context_size=context_size,
                )
                if ev_sc.scope_findings and ev_sc.scope_findings[0].status == sc.expected_status:
                    scope_correct += 1
            except LLMError:
                pass
            latencies.append(time.perf_counter() - t_start)

        m = client.metrics
        valid_json_rate = (
            (m.inference_requests - m.failed_requests) / m.inference_requests
            if m.inference_requests > 0
            else 0.0
        )
        sorted_lat = sorted(latencies)
        p95_idx = max(0, int(round(0.95 * (len(sorted_lat) - 1)))) if sorted_lat else 0

        return {
            "model": model_name,
            "model_digest": avail.get("model_digest", "unknown"),
            "ollama_version": _ollama_version(base_url),
            "context_size": context_size,
            "sample_tasks": len(latencies),
            "raw_monetary_accuracy": f"{raw_money_correct}/{len(money_cases)}",
            "grounded_monetary_accuracy": f"{grounded_money_correct}/{len(money_cases)}",
            "tender_extraction_ok": tender_extracted_ok,
            "technical_deviation_ok": tech_deviation_ok,
            "timeline_extracted_ok": timeline_deviation_ok,
            "scope_accuracy": f"{scope_correct}/{len(scope_cases[:3]) + 1}",
            "valid_structured_output_rate": round(valid_json_rate, 4),
            "unsupported_evidence_rate": (
                round(1.0 - (valid_evidence_refs / total_evidence_refs), 4)
                if total_evidence_refs > 0
                else 0.0
            ),
            "median_task_seconds": round(statistics.median(latencies), 2) if latencies else 0.0,
            "p95_task_seconds": round(sorted_lat[p95_idx], 2) if sorted_lat else 0.0,
            "inference_requests": m.inference_requests,
            "failed_requests": m.failed_requests,
            "total_load_seconds": round(m.total_load_duration_seconds, 2),
            "total_prompt_eval_seconds": round(m.total_prompt_eval_seconds, 2),
            "total_eval_seconds": round(m.total_eval_seconds, 2),
            "total_prompt_tokens": m.total_prompt_tokens,
            "total_completion_tokens": m.total_completion_tokens,
        }


def main() -> None:
    """Run local Ollama benchmark across available models and persist JSON report."""
    settings = get_settings()
    candidates = ["qwen3:4b", "qwen3:8b"]
    results: list[dict[str, Any]] = []

    for model_name in candidates:
        try:
            res = benchmark_model(
                model_name,
                base_url=settings.llm_base_url,
                context_size=settings.llm_context_size,
            )
            results.append(res)
            print("BENCHMARK_MODEL_DONE:", json.dumps(res))
        except LLMError as exc:
            results.append({"model": model_name, "error": str(exc)})
            print("BENCHMARK_MODEL_SKIPPED:", model_name, str(exc))

    out_dir = settings.storage_root / "benchmarks"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "model_benchmark.json"
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("BENCHMARK_SAVED:", out_file)


if __name__ == "__main__":
    main()
