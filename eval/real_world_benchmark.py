"""Real-world hospital tender (65SBD.pdf + BOQ_164128.xls) end-to-end measurement & benchmark."""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Any

from core.config import get_settings
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import EvaluationCriterion, TenderSummary
from core.evaluation.engine import evaluate_contractor
from core.extraction.boq_extractor import extract_boq_items_from_documents
from core.extraction.boq_specs import summarize_boq_technical_specs
from core.extraction.contractor_extractor import extract_contractor_profile
from core.extraction.tender_extractor import extract_tender_summary
from core.extraction.tender_rules import enrich_tender_summary_with_rules
from core.financial.normalization import normalize_monetary_text
from core.llm.ollama_client import OllamaClient
from core.matching.embeddings import SentenceTransformerEmbedder
from core.matching.vector_store import ContractorVectorStore
from core.parsing.document_parser import parse_document


def run_real_world_benchmark() -> dict[str, Any]:
    """Run full real-world pipeline audit, FAISS timing, and live Ollama excerpt benchmark."""
    settings = get_settings()
    t_total_start = time.perf_counter()

    pdf_path = Path("data/real_world/JSBCCL_65_2026_27/65SBD.pdf")
    xls_path = Path("data/real_world/JSBCCL_65_2026_27/BOQ_164128.xls")

    # 1. PDF Parsing (with configured Tesseract OCR)
    t0 = time.perf_counter()
    pdf_out = parse_document(
        pdf_path,
        "rw_pdf",
        pdf_path.name,
        "rw_pdf_hash",
        ocr_available=settings.ocr_available,
        tesseract_cmd=settings.tesseract_cmd,
    )
    pdf_dt = time.perf_counter() - t0
    pd_pdf = pdf_out.parsed_document

    # 2. XLS Parsing & BOQ classification + specs
    t1 = time.perf_counter()
    xls_out = parse_document(
        xls_path,
        "rw_xls",
        xls_path.name,
        "rw_xls_hash",
        max_spreadsheet_rows=settings.max_spreadsheet_rows,
        max_spreadsheet_cells=settings.max_spreadsheet_cells,
    )
    xls_dt = time.perf_counter() - t1
    pd_xls = xls_out.parsed_document

    boq_items, _ = extract_boq_items_from_documents([pd_xls])
    work_items = [i for i in boq_items if i.row_classification == "work_item"]
    headings = [i for i in boq_items if i.row_classification == "section_heading"]
    ambiguous_rows = [i for i in boq_items if i.row_classification == "requires_review"]
    spec_stats = summarize_boq_technical_specs([pd_xls])

    # 3. Deterministic Tender Rule Extraction across full PDF + XLS
    base_summary = TenderSummary(
        project_title="SNMMCH Redevelopment Dhanbad",
        project_category="Hospitals",
    )
    enriched = enrich_tender_summary_with_rules(base_summary, [pd_pdf, pd_xls])

    # 4. Real ONNX Embeddings + FAISS Indexing + Warm Cache Reload Timing
    with tempfile.TemporaryDirectory() as tmp_vec:
        vec_root = Path(tmp_vec)
        embedder = SentenceTransformerEmbedder(device="cpu", cache_dir=vec_root / "emb_cache")
        store = ContractorVectorStore(storage_root=vec_root / "vec_store", embedder=embedder)

        t_emb0 = time.perf_counter()
        loaded = store.build_or_load(
            project_id="rw_bench",
            contractor_id="rw_pdf_idx",
            docs=[pd_pdf],
        )
        emb_faiss_dt = time.perf_counter() - t_emb0

        t_reload0 = time.perf_counter()
        reloaded = store.load(
            project_id="rw_bench",
            contractor_id="rw_pdf_idx",
            docs=[pd_pdf],
        )
        reload_dt = time.perf_counter() - t_reload0
        idx_file = store.index_dir("rw_bench", "rw_pdf_idx") / "index.faiss"
        idx_bytes = idx_file.stat().st_size if idx_file.is_file() else 0

    # 5. Live Ollama Excerpt Extraction Benchmark + Amendment #1 Regression Check
    client = OllamaClient(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        temperature=0.0,
        context_size=settings.llm_context_size,
        cache_dir=settings.cache_dir / "rw_bench_cache",
        cache_enabled=True,
    )
    client.check_availability(settings.llm_model)

    # Select genuine hospital tender excerpt pages covering IFB, Cl. 4.5/4.7, Cl. 13/23, Appendix
    excerpt_pages = {4, 5, 14, 15, 19, 29, 30}
    excerpt_doc = ParsedDocument(
        document_id="rw_pdf_excerpts",
        content_hash="rw_excerpts_h",
        parser_version=pd_pdf.parser_version,
        processing_status="completed",
        text_segments=[s for s in pd_pdf.text_segments if s.source.page_no in excerpt_pages],
    )

    t_llm0 = time.perf_counter()
    llm_summary, llm_meta = extract_tender_summary(
        parsed_docs=[excerpt_doc, pd_xls],
        project_title="SNMMCH Redevelopment Dhanbad",
        project_category="Hospitals",
        currency="INR",
        llm_client=client,
        model=settings.llm_model,
        context_size=settings.llm_context_size,
        max_chunks=3,
    )

    # Verify complex 100+ Cr / 1000+ Cr Indian formatting normalization directly on real strings
    indian_money_checks = {
        "page4_891cr": str(normalize_monetary_text("Rs. 8,91,99,96,721/-").value),
        "page5_851cr": str(normalize_monetary_text("851,74,29,356.00").value),
        "page29_1277cr": str(normalize_monetary_text("Rs. 1277,61,44,034.00").value),
        "page30_170cr": str(
            normalize_monetary_text("Rs.170,34,85,871..00".replace("..", ".")).value
        ),
    }

    # Amendment #1 check with live Qwen3 4B: M25 vs M30 must evaluate to Deviation cleanly
    tech_bid_doc = ParsedDocument(
        document_id="rw_tech_chk",
        content_hash="rw_tc",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="tc_1",
                text="Concrete grade M25 proposed instead of M30.",
                kind="paragraph",
                source=SourceReference(
                    document_id="rw_tech_chk",
                    filename="synth_tech.pdf",
                    page_no=1,
                    source_text="Concrete grade M25 proposed instead of M30.",
                ),
            )
        ],
    )
    prof_tech = extract_contractor_profile(
        contractor_id="ctr_tech_chk",
        contractor_name="Tech Check Infra",
        parsed_docs=[tech_bid_doc],
        llm_client=client,
        model=settings.llm_model,
        context_size=settings.llm_context_size,
    )
    ev_tech = evaluate_contractor(
        contractor_profile=prof_tech,
        contractor_docs=[tech_bid_doc],
        tender_summary=TenderSummary(
            project_title="Tech Check",
            project_category="Hospitals",
            review_status="approved",
            criteria=[
                EvaluationCriterion(
                    criterion_id="tc_m30",
                    category="technical",
                    title="Concrete Grade",
                    description="Structural concrete grade M30 required",
                    mandatory=True,
                    criterion_type="text",
                    expected_value="M30",
                    comparison_operator="equal",
                    review_status="approved",
                )
            ],
        ),
        llm_client=client,
        model=settings.llm_model,
        context_size=settings.llm_context_size,
    )
    llm_dt = time.perf_counter() - t_llm0

    # Measure cache reuse pass on identical excerpt doc
    t_cache0 = time.perf_counter()
    req_before_cache = client.metrics.inference_requests
    _, _ = extract_tender_summary(
        parsed_docs=[excerpt_doc, pd_xls],
        project_title="SNMMCH Redevelopment Dhanbad",
        project_category="Hospitals",
        currency="INR",
        llm_client=client,
        model=settings.llm_model,
        context_size=settings.llm_context_size,
        max_chunks=3,
    )
    cache_reuse_dt = time.perf_counter() - t_cache0
    new_reqs_on_cache_pass = client.metrics.inference_requests - req_before_cache

    report: dict[str, Any] = {
        "model": settings.llm_model,
        "embedding_backend": type(embedder._model).__name__,
        "pdf": {
            "total_pages": pdf_out.page_count,
            "extracted_pages": pd_pdf.parse_coverage.get("extracted_pages"),
            "ocr_applied_pages": len(pd_pdf.parse_coverage.get("ocr_applied_pages", [])),
            "ocr_required_pages_remaining": pd_pdf.parse_coverage.get("ocr_required_pages", []),
            "blank_pages": pd_pdf.parse_coverage.get("blank_pages", []),
            "total_segments": len(pd_pdf.text_segments),
            "table_row_count": pd_pdf.parse_coverage.get("table_row_count"),
            "duration_seconds": round(pdf_dt, 3),
        },
        "xls": {
            "detected_format": pd_xls.detected_format,
            "document_role": pd_xls.document_role,
            "sheet_names": pd_xls.workbook_summary.sheet_names if pd_xls.workbook_summary else [],
            "total_rows": pd_xls.workbook_summary.total_rows if pd_xls.workbook_summary else 0,
            "work_item_count": len(work_items),
            "section_heading_count": len(headings),
            "ambiguous_row_count": len(ambiguous_rows),
            "hidden_column_count": (
                pd_xls.workbook_summary.hidden_column_count if pd_xls.workbook_summary else 0
            ),
            "boq_spec_stats": spec_stats,
            "duration_seconds": round(xls_dt, 3),
        },
        "tender_rules": {
            "conflicts_detected": len(enriched.tender_conflicts),
            "conflict_topics": [c.topic for c in enriched.tender_conflicts],
            "formulas": [f.expression for f in enriched.formulas],
            "equipment_requirements": len(enriched.equipment_requirements),
            "personnel_requirements": len(enriched.personnel_requirements),
            "pricing_rules": [r.rule_type for r in enriched.pricing_rules],
            "evaluation_stages": [s.stage_name for s in enriched.evaluation_stages],
            "incomplete_cross_refs": sum(1 for c in enriched.criteria if c.is_incomplete_reference),
            "llm_criteria_extracted_from_excerpts": len(llm_summary.criteria),
        },
        "indian_money_verification": indian_money_checks,
        "amendment_1_m25_vs_m30_final_status": ev_tech.criterion_findings[0].status,
        "amendment_1_flags": ev_tech.criterion_findings[0].rule_flags,
        "vector_index": {
            "embedding_dim": loaded.metadata.embedding_dim,
            "indexed_vectors": loaded.index.ntotal,
            "index_size_bytes": idx_bytes,
            "embed_and_build_seconds": round(emb_faiss_dt, 3),
            "warm_reload_seconds": round(reload_dt, 4),
            "reload_verified": reloaded is not None
            and reloaded.index.ntotal == loaded.index.ntotal,
        },
        "ollama_inference": {
            "inference_requests": client.metrics.inference_requests,
            "cache_hits": client.metrics.cache_hits,
            "cache_reuse_pass_new_requests": new_reqs_on_cache_pass,
            "cache_reuse_pass_seconds": round(cache_reuse_dt, 4),
            "failed_requests": client.metrics.failed_requests,
            "total_prompt_tokens": client.metrics.total_prompt_tokens,
            "total_completion_tokens": client.metrics.total_completion_tokens,
            "total_inference_seconds": round(llm_dt, 2),
        },
        "total_pipeline_seconds": round(time.perf_counter() - t_total_start, 2),
    }
    return report


def main() -> None:
    """Execute real-world benchmark and persist JSON output under storage/benchmarks/."""
    settings = get_settings()
    report = run_real_world_benchmark()
    out_dir = settings.storage_root / "benchmarks"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "real_world_benchmark.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("REAL_WORLD_BENCHMARK_SAVED:", out_file)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
