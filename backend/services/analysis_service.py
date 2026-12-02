"""Phase 2 orchestration service for tender analysis, criteria review, and evaluation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.errors import AppError
from backend.models import (
    Project,
    V2Contractor,
    V2ContractorEvaluation,
    V2EvaluationCriterion,
    V2EvaluationRun,
    V2ParsedDocument,
    V2ReviewEvent,
    V2StageLock,
    V2TenderAnalysis,
    V2UploadedDocument,
)
from backend.services.storage import resolve_safe_storage_path, save_parsed_artifact
from core.config import Settings
from core.contracts_v2 import ParsedDocument
from core.contracts_v2_eval import (
    AnalysisProgress,
    AnalysisResult,
    ConflictPatchRequest,
    ContractorEvaluation,
    ContractorFinancialSummary,
    ContractorProfile,
    CriterionCreateManualRequest,
    CriterionPatchRequest,
    EvaluationCriterion,
    FindingReviewRequest,
    FindingReviewResponse,
    FormulaEvaluateRequest,
    FormulaEvaluationResult,
    FormulaSpec,
    ProjectHistoryResponse,
    RiskFinding,
    TenderAnalysisRecord,
    TenderSummary,
)
from core.evaluation.engine import evaluate_contractor
from core.evaluation.formulas import FormulaValidationError, evaluate_formula_spec
from core.extraction.contractor_extractor import extract_contractor_profile
from core.extraction.tender_extractor import extract_tender_summary
from core.llm.base import (
    LLMClient,
    LLMError,
    LLMModelMissingError,
    LLMTimeoutError,
    LLMUnavailableError,
    LLMValidationError,
)
from core.matching.vector_store import ContractorVectorStore
from core.parsing.document_parser import parse_document


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _detect_embedding_backend(vector_store: ContractorVectorStore | None) -> str:
    """Identify the active local embedding runtime backend accurately."""
    if vector_store is None:
        return "unconfigured"
    emb = vector_store.embedder
    mdl = getattr(emb, "_model", None)
    mdl_cls = type(mdl).__name__ if mdl is not None else type(emb).__name__
    if "Onnx" in mdl_cls:
        return "onnxruntime"
    if "Fake" in type(emb).__name__:
        return "fake_test_embedder"
    if mdl is not None:
        return "sentence_transformers"
    return type(emb).__name__


def _map_llm_error(exc: LLMError) -> AppError:
    """Translate core LLM exceptions into structured API errors without leaking secrets."""
    if isinstance(exc, LLMModelMissingError):
        return AppError(400, "MODEL_NOT_INSTALLED", str(exc))
    if isinstance(exc, LLMUnavailableError):
        return AppError(503, "AI_SERVICE_UNAVAILABLE", str(exc))
    if isinstance(exc, LLMTimeoutError):
        return AppError(504, "AI_TIMEOUT", str(exc))
    if isinstance(exc, LLMValidationError):
        return AppError(502, "AI_INVALID_OUTPUT", str(exc))
    return AppError(502, "AI_PROVIDER_ERROR", str(exc))


def _require_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise AppError(404, "PROJECT_NOT_FOUND", f"Project '{project_id}' was not found.")
    return project


def _load_parsed_docs(
    db: Session,
    project_id: str,
    *,
    doc_types: set[str],
    contractor_id: str | None = None,
) -> list[ParsedDocument]:
    """Load persisted ParsedDocument payloads for a project or specific contractor."""
    stmt = (
        select(V2UploadedDocument, V2ParsedDocument)
        .outerjoin(V2ParsedDocument, V2UploadedDocument.id == V2ParsedDocument.document_id)
        .where(
            V2UploadedDocument.project_id == project_id,
            V2UploadedDocument.document_type.in_(doc_types),
        )
        .order_by(V2UploadedDocument.created_at.asc())
    )
    if contractor_id is None:
        stmt = stmt.where(V2UploadedDocument.contractor_id.is_(None))
    else:
        stmt = stmt.where(V2UploadedDocument.contractor_id == contractor_id)

    lock = db.get(V2StageLock, project_id)
    locked_ids = (
        set(lock.stage_payload.get("restricted_document_ids", []))
        if lock is not None and not lock.financial_stage_unlocked
        else set()
    )

    results: list[ParsedDocument] = []
    for up_doc, parsed_row in db.execute(stmt).all():
        if up_doc.id in locked_ids:
            continue
        if parsed_row is not None:
            results.append(ParsedDocument.model_validate(parsed_row.parsed_payload))
        else:
            results.append(
                ParsedDocument(
                    document_id=up_doc.id,
                    content_hash=up_doc.content_hash,
                    text_segments=[],
                    warnings=[up_doc.error_message or f"Document '{up_doc.id}' not parsed."],
                    parser_version="unparsed",
                    processing_status=up_doc.processing_status,  # type: ignore[arg-type]
                )
            )
    return results


def _to_tender_record(row: V2TenderAnalysis) -> TenderAnalysisRecord:
    payload = row.summary_payload
    summary = TenderSummary.model_validate(payload["tender_summary"])
    updated_at_raw = payload.get("updated_at")
    updated_at = (
        datetime.fromisoformat(updated_at_raw)
        if isinstance(updated_at_raw, str)
        else row.created_at
    )
    return TenderAnalysisRecord(
        tender_analysis_id=row.id,
        project_id=row.project_id,
        status=row.status,  # type: ignore[arg-type]
        criteria_version=int(payload.get("criteria_version", 1)),
        tender_summary=summary,
        model_metadata=dict(payload.get("model_metadata", {})),
        warnings=list(summary.warnings),
        created_at=row.created_at,
        updated_at=updated_at,
    )


def _sync_criteria_rows(
    db: Session,
    project_id: str,
    tender_analysis_id: str,
    criteria: list[EvaluationCriterion],
) -> None:
    """Persist reviewable EvaluationCriterion records in v2_evaluation_criteria."""
    existing = db.scalars(
        select(V2EvaluationCriterion).where(V2EvaluationCriterion.project_id == project_id)
    ).all()
    by_crit_id = {str(row.criterion_payload.get("criterion_id")): row for row in existing}
    for crit in criteria:
        payload = {
            "tender_analysis_id": tender_analysis_id,
            **crit.model_dump(mode="json"),
        }
        row = by_crit_id.get(crit.criterion_id)
        if row is None:
            db.add(
                V2EvaluationCriterion(
                    id=f"evc_{uuid.uuid4().hex[:12]}",
                    project_id=project_id,
                    criterion_payload=payload,
                )
            )
        else:
            row.criterion_payload = payload


def run_tender_analysis(
    db: Session,
    project_id: str,
    settings: Settings,
    llm_client: LLMClient,
) -> TenderAnalysisRecord:
    """Extract tender requirements and dynamic criteria from tender & BOQ documents."""
    project = _require_project(db, project_id)
    tender_docs = _load_parsed_docs(db, project_id, doc_types={"tender", "boq"}, contractor_id=None)
    if not tender_docs:
        raise AppError(
            400,
            "NO_TENDER_DOCUMENTS",
            "Upload at least one tender or BOQ document before running tender analysis.",
        )

    try:
        llm_client.check_availability(settings.llm_model)
        tender_summary, metadata = extract_tender_summary(
            parsed_docs=tender_docs,
            project_title=project.name,
            project_category=project.category,
            currency=project.currency,
            llm_client=llm_client,
            model=settings.llm_model,
            context_size=settings.llm_context_size,
        )
    except LLMError as exc:
        raise _map_llm_error(exc) from exc

    now = _utcnow()
    ta_id = f"ta_{uuid.uuid4().hex[:12]}"
    payload = {
        "criteria_version": 1,
        "tender_summary": tender_summary.model_dump(mode="json"),
        "model_metadata": {
            "provider": settings.llm_provider,
            **metadata,
        },
        "updated_at": now.isoformat(),
    }
    record = V2TenderAnalysis(
        id=ta_id,
        project_id=project_id,
        status="awaiting_review",
        summary_payload=payload,
        created_at=now,
    )
    db.add(record)
    _sync_criteria_rows(db, project_id, ta_id, tender_summary.criteria)
    db.commit()
    db.refresh(record)
    return _to_tender_record(record)


def get_latest_tender_analysis(db: Session, project_id: str) -> TenderAnalysisRecord:
    """Fetch the latest tender analysis record for a project."""
    _require_project(db, project_id)

    active_run = db.scalar(
        select(V2EvaluationRun)
        .where(
            V2EvaluationRun.project_id == project_id,
            V2EvaluationRun.status.in_(["queued", "evaluating"]),
        )
        .limit(1)
    )
    if active_run is not None:
        raise AppError(
            409,
            "EVALUATION_ALREADY_RUNNING",
            f"Evaluation run '{active_run.id}' is already in progress for this project.",
        )
    stmt = (
        select(V2TenderAnalysis)
        .where(V2TenderAnalysis.project_id == project_id)
        .order_by(V2TenderAnalysis.created_at.desc())
        .limit(1)
    )
    row = db.scalar(stmt)
    if row is None:
        raise AppError(404, "TENDER_ANALYSIS_NOT_FOUND", "No tender analysis exists for project.")
    return _to_tender_record(row)


def get_tender_analysis_by_id(db: Session, analysis_id: str) -> TenderAnalysisRecord:
    """Fetch a tender analysis record by ID."""
    row = db.get(V2TenderAnalysis, analysis_id)
    if row is None:
        raise AppError(
            404, "TENDER_ANALYSIS_NOT_FOUND", f"Tender analysis '{analysis_id}' was not found."
        )
    return _to_tender_record(row)


def patch_criterion(
    db: Session,
    analysis_id: str,
    criterion_id: str,
    patch: CriterionPatchRequest,
) -> TenderAnalysisRecord:
    """Modify or mark-removed a criterion on a tender analysis and log a review event."""
    row = db.get(V2TenderAnalysis, analysis_id)
    if row is None:
        raise AppError(
            404, "TENDER_ANALYSIS_NOT_FOUND", f"Tender analysis '{analysis_id}' was not found."
        )

    payload = dict(row.summary_payload)
    summary = TenderSummary.model_validate(payload["tender_summary"])

    target: EvaluationCriterion | None = None
    for crit in summary.criteria:
        if crit.criterion_id == criterion_id:
            target = crit
            break
    if target is None:
        raise AppError(404, "CRITERION_NOT_FOUND", f"Criterion '{criterion_id}' was not found.")

    before_snapshot = target.model_dump(mode="json")
    updates = patch.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(target, field, val)
    if "review_status" not in updates and target.review_status != "removed":
        target.review_status = "modified"

    now = _utcnow()
    payload["criteria_version"] = int(payload.get("criteria_version", 1)) + 1
    payload["tender_summary"] = summary.model_dump(mode="json")
    payload["updated_at"] = now.isoformat()
    row.summary_payload = payload

    _sync_criteria_rows(db, row.project_id, row.id, summary.criteria)
    db.add(
        V2ReviewEvent(
            id=f"rev_{uuid.uuid4().hex[:12]}",
            project_id=row.project_id,
            event_type="criterion_edited",
            event_payload={
                "tender_analysis_id": analysis_id,
                "criterion_id": criterion_id,
                "before": before_snapshot,
                "after": target.model_dump(mode="json"),
            },
            created_at=now,
        )
    )
    db.commit()
    db.refresh(row)
    return _to_tender_record(row)


def add_manual_criterion(
    db: Session,
    analysis_id: str,
    req: CriterionCreateManualRequest,
) -> TenderAnalysisRecord:
    """Append a human-authored criterion to a tender analysis and log a review event."""
    row = db.get(V2TenderAnalysis, analysis_id)
    if row is None:
        raise AppError(
            404, "TENDER_ANALYSIS_NOT_FOUND", f"Tender analysis '{analysis_id}' was not found."
        )

    payload = dict(row.summary_payload)
    summary = TenderSummary.model_validate(payload["tender_summary"])
    new_crit = EvaluationCriterion(
        criterion_id=f"crit_{uuid.uuid4().hex[:10]}",
        category=req.category,
        title=req.title.strip(),
        description=req.description.strip(),
        mandatory=req.mandatory,
        criterion_type=req.criterion_type,
        expected_value=req.expected_value,
        expected_unit=req.expected_unit,
        comparison_operator=req.comparison_operator,
        weight=req.weight,
        review_status="manual",
        user_notes=req.user_notes,
    )
    summary.criteria.append(new_crit)

    now = _utcnow()
    payload["criteria_version"] = int(payload.get("criteria_version", 1)) + 1
    payload["tender_summary"] = summary.model_dump(mode="json")
    payload["updated_at"] = now.isoformat()
    row.summary_payload = payload

    _sync_criteria_rows(db, row.project_id, row.id, summary.criteria)
    db.add(
        V2ReviewEvent(
            id=f"rev_{uuid.uuid4().hex[:12]}",
            project_id=row.project_id,
            event_type="criterion_added",
            event_payload={
                "tender_analysis_id": analysis_id,
                "criterion": new_crit.model_dump(mode="json"),
            },
            created_at=now,
        )
    )
    db.commit()
    db.refresh(row)
    return _to_tender_record(row)


def approve_tender_analysis(db: Session, analysis_id: str) -> TenderAnalysisRecord:
    """Approve extracted/edited criteria so contractor evaluation can begin."""
    row = db.get(V2TenderAnalysis, analysis_id)
    if row is None:
        raise AppError(
            404, "TENDER_ANALYSIS_NOT_FOUND", f"Tender analysis '{analysis_id}' was not found."
        )

    payload = dict(row.summary_payload)
    summary = TenderSummary.model_validate(payload["tender_summary"])
    for crit in summary.criteria:
        if crit.review_status == "draft":
            crit.review_status = "approved"
    summary.review_status = "approved"

    now = _utcnow()
    payload["tender_summary"] = summary.model_dump(mode="json")
    payload["updated_at"] = now.isoformat()
    row.status = "completed"
    row.summary_payload = payload

    _sync_criteria_rows(db, row.project_id, row.id, summary.criteria)
    db.add(
        V2ReviewEvent(
            id=f"rev_{uuid.uuid4().hex[:12]}",
            project_id=row.project_id,
            event_type="criteria_approved",
            event_payload={
                "tender_analysis_id": analysis_id,
                "criteria_version": payload.get("criteria_version", 1),
                "approved_count": sum(1 for c in summary.criteria if c.review_status != "removed"),
            },
            created_at=now,
        )
    )
    db.commit()
    db.refresh(row)
    return _to_tender_record(row)


def _build_comparison_rows(
    tender_summary: TenderSummary,
    evaluations: list[ContractorEvaluation],
) -> tuple[list[ContractorFinancialSummary], list[dict[str, Any]], dict[str, int]]:
    """Build deterministic financial comparison, matrix rows, and risk severity counts."""
    financial_comparison = [ev.financial_summary for ev in evaluations]
    risk_summary: dict[str, int] = {"informational": 0, "low": 0, "medium": 0, "high": 0}
    for ev in evaluations:
        for risk in ev.risks:
            risk_summary[risk.severity] = risk_summary.get(risk.severity, 0) + 1

    comparison_rows: list[dict[str, Any]] = []
    for crit in tender_summary.criteria:
        if crit.review_status == "removed":
            continue
        row_entry: dict[str, Any] = {
            "criterion_id": crit.criterion_id,
            "category": crit.category,
            "title": crit.title,
            "mandatory": crit.mandatory,
            "expected_value": crit.expected_value,
            "contractors": {},
        }
        for ev in evaluations:
            matched = next(
                (f for f in ev.criterion_findings if f.criterion_id == crit.criterion_id),
                None,
            )
            row_entry["contractors"][ev.contractor_id] = (
                {
                    "finding_id": matched.finding_id,
                    "status": matched.status,
                    "observed_value": matched.observed_value,
                    "requires_human_review": matched.requires_human_review,
                }
                if matched
                else {"status": "Unavailable", "requires_human_review": True}
            )
        comparison_rows.append(row_entry)
    return financial_comparison, comparison_rows, risk_summary


def create_evaluation_run(
    db: Session,
    project_id: str,
    tender_analysis_id: str | None = None,
    settings: Settings | None = None,
) -> AnalysisProgress:
    """Validate approved criteria and create a queued V2EvaluationRun snapshot."""
    _require_project(db, project_id)

    active_run = db.scalar(
        select(V2EvaluationRun)
        .where(
            V2EvaluationRun.project_id == project_id,
            V2EvaluationRun.status.in_(["queued", "evaluating"]),
        )
        .limit(1)
    )
    if active_run is not None:
        raise AppError(
            409,
            "EVALUATION_ALREADY_RUNNING",
            f"Evaluation run '{active_run.id}' is already in progress for this project.",
        )

    if tender_analysis_id:
        ta_row = db.get(V2TenderAnalysis, tender_analysis_id)
        if ta_row is None or ta_row.project_id != project_id:
            raise AppError(
                404,
                "TENDER_ANALYSIS_NOT_FOUND",
                "Specified tender analysis does not exist for this project.",
            )
    else:
        ta_row = db.scalar(
            select(V2TenderAnalysis)
            .where(V2TenderAnalysis.project_id == project_id)
            .order_by(V2TenderAnalysis.created_at.desc())
            .limit(1)
        )
        if ta_row is None:
            raise AppError(
                400,
                "CRITERIA_NOT_APPROVED",
                "Run and approve tender analysis before starting contractor evaluation.",
            )

    tender_summary = TenderSummary.model_validate(ta_row.summary_payload["tender_summary"])
    if tender_summary.review_status != "approved":
        raise AppError(
            409,
            "CRITERIA_NOT_APPROVED",
            "Tender criteria must be approved before starting contractor evaluation.",
        )

    contractors = db.scalars(
        select(V2Contractor)
        .where(V2Contractor.project_id == project_id)
        .order_by(V2Contractor.created_at.asc())
    ).all()
    if not contractors:
        raise AppError(400, "NO_CONTRACTORS", "Add at least one contractor before evaluation.")

    now = _utcnow()
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    progress = AnalysisProgress(
        analysis_id=run_id,
        project_id=project_id,
        status="queued",
        total_contractors=len(contractors),
        completed_contractors=0,
        failed_contractors=0,
        current_stage="queued",
        updated_at=now,
    )
    run_payload = {
        "tender_analysis_id": ta_row.id,
        "criteria_version": ta_row.summary_payload.get("criteria_version", 1),
        "tender_summary": tender_summary.model_dump(mode="json"),
        "progress": progress.model_dump(mode="json"),
        "financial_comparison": [],
        "comparison_rows": [],
        "risk_summary": {},
        "warnings": [],
        "model_metadata": {
            "provider": settings.llm_provider if settings else "ollama",
            "model": settings.llm_model if settings else "qwen3:4b",
        },
        "completed_at": None,
    }
    db.add(
        V2EvaluationRun(
            id=run_id,
            project_id=project_id,
            status="queued",
            progress_payload=run_payload,
            created_at=now,
        )
    )
    db.commit()
    return progress


def _contractor_doc_hashes(docs: list[ParsedDocument]) -> dict[str, str]:
    """Build deterministic content-hash signature for a contractor's documents."""
    return {d.document_id: d.content_hash for d in sorted(docs, key=lambda item: item.document_id)}


def _find_reusable_contractor_profile(
    db: Session,
    project_id: str,
    contractor_id: str,
    doc_hashes: dict[str, str],
    model_name: str,
) -> ContractorProfile | None:
    """Reuse prior validated ContractorProfile when docs and model are unchanged."""
    stmt = (
        select(V2ContractorEvaluation)
        .join(V2EvaluationRun, V2ContractorEvaluation.run_id == V2EvaluationRun.id)
        .where(
            V2EvaluationRun.project_id == project_id,
            V2ContractorEvaluation.contractor_id == contractor_id,
        )
        .order_by(V2ContractorEvaluation.created_at.desc())
        .limit(5)
    )
    for row in db.scalars(stmt).all():
        payload = row.evaluation_payload
        if payload.get("evaluation_status") != "completed":
            continue
        meta = payload.get("_cache_meta") or {}
        if meta.get("doc_hashes") == doc_hashes and meta.get("model") == model_name:
            try:
                return ContractorProfile.model_validate(payload["contractor_profile"])
            except Exception:
                continue
    return None


def _run_contractor_inference(
    *,
    project_id: str,
    contractor_id: str,
    contractor_name: str,
    docs: list[ParsedDocument],
    cached_profile: ContractorProfile | None,
    tender_summary: TenderSummary,
    settings: Settings,
    llm_client: LLMClient,
    vector_store: ContractorVectorStore | None,
) -> ContractorEvaluation:
    """Run extraction + hybrid retrieval evaluation with zero open DB transactions."""
    try:
        profile = cached_profile or extract_contractor_profile(
            contractor_id=contractor_id,
            contractor_name=contractor_name,
            parsed_docs=docs,
            llm_client=llm_client,
            model=settings.llm_model,
            default_currency=tender_summary.currency,
            context_size=settings.llm_context_size,
        )
        return evaluate_contractor(
            contractor_profile=profile,
            contractor_docs=docs,
            tender_summary=tender_summary,
            llm_client=llm_client,
            model=settings.llm_model,
            project_id=project_id,
            vector_store=vector_store,
            batch_semantic_criteria=True,
            context_size=settings.llm_context_size,
        )
    except Exception as exc:
        failed_profile = ContractorProfile(
            contractor_id=contractor_id,
            contractor_name=contractor_name,
            currency=tender_summary.currency,
            warnings=[str(exc)],
        )
        return ContractorEvaluation(
            contractor_id=contractor_id,
            contractor_profile=failed_profile,
            financial_summary=ContractorFinancialSummary(
                contractor_id=contractor_id,
                currency=tender_summary.currency,
                warnings=[str(exc)],
            ),
            evaluation_status="failed",
            error_message=str(exc),
            warnings=[str(exc)],
        )


def _persist_contractor_evaluation(
    db: Session,
    *,
    run_id: str,
    contractor_id: str,
    evaluation: ContractorEvaluation,
    doc_hashes: dict[str, str],
    model_name: str,
    criteria_version: int,
) -> None:
    """Persist contractor evaluation and cache metadata in a short DB transaction."""
    existing_row = db.scalar(
        select(V2ContractorEvaluation).where(
            V2ContractorEvaluation.run_id == run_id,
            V2ContractorEvaluation.contractor_id == contractor_id,
        )
    )
    ev_dict = evaluation.model_dump(mode="json")
    ev_dict["_cache_meta"] = {
        "doc_hashes": doc_hashes,
        "model": model_name,
        "criteria_version": criteria_version,
    }
    if existing_row is None:
        db.add(
            V2ContractorEvaluation(
                id=f"ce_{uuid.uuid4().hex[:12]}",
                run_id=run_id,
                contractor_id=contractor_id,
                evaluation_payload=ev_dict,
                created_at=_utcnow(),
            )
        )
    else:
        existing_row.evaluation_payload = ev_dict
    db.commit()


def _recompute_run_aggregates(db: Session, run_row: V2EvaluationRun) -> None:
    """Recompute progress, comparison rows, and final status from saved contractor rows."""
    payload = dict(run_row.progress_payload)
    tender_summary = TenderSummary.model_validate(payload["tender_summary"])
    ce_rows = db.scalars(
        select(V2ContractorEvaluation)
        .where(V2ContractorEvaluation.run_id == run_row.id)
        .order_by(V2ContractorEvaluation.created_at.asc())
    ).all()
    evaluations = [ContractorEvaluation.model_validate(r.evaluation_payload) for r in ce_rows]

    completed_count = sum(1 for ev in evaluations if ev.evaluation_status == "completed")
    failed_count = sum(1 for ev in evaluations if ev.evaluation_status == "failed")
    total = int(payload["progress"].get("total_contractors", len(evaluations)))

    if failed_count == 0 and completed_count >= total:
        final_stage = "completed"
    elif completed_count > 0 and failed_count > 0:
        final_stage = "partial_success"
    elif failed_count > 0 and completed_count == 0:
        final_stage = "failed"
    else:
        final_stage = "partial_success"

    fin_cmp, cmp_rows, risk_summary = _build_comparison_rows(tender_summary, evaluations)
    now = _utcnow()
    progress = AnalysisProgress.model_validate(payload["progress"])
    progress.status = final_stage  # type: ignore[assignment]
    progress.completed_contractors = completed_count
    progress.failed_contractors = failed_count
    progress.current_stage = final_stage
    progress.current_contractor_id = None
    progress.current_contractor_name = None
    progress.updated_at = now

    payload["progress"] = progress.model_dump(mode="json")
    payload["financial_comparison"] = [f.model_dump(mode="json") for f in fin_cmp]
    payload["comparison_rows"] = cmp_rows
    payload["risk_summary"] = risk_summary
    payload["completed_at"] = now.isoformat()
    run_row.status = final_stage
    run_row.progress_payload = payload
    db.commit()


def execute_evaluation_run(
    run_id: str,
    session_factory: sessionmaker[Session],
    settings: Settings,
    llm_client: LLMClient,
    vector_store: ContractorVectorStore | None = None,
) -> None:
    """Background worker evaluating each contractor sequentially without long DB locks."""
    with session_factory() as db:
        run_row = db.get(V2EvaluationRun, run_id)
        if run_row is None:
            return
        project_id = run_row.project_id
        payload = dict(run_row.progress_payload)
        criteria_version = int(payload.get("criteria_version", 1))
        tender_summary = TenderSummary.model_validate(payload["tender_summary"])
        contractor_ids = [
            c.id
            for c in db.scalars(
                select(V2Contractor)
                .where(V2Contractor.project_id == project_id)
                .order_by(V2Contractor.created_at.asc())
            ).all()
        ]
        run_row.status = "evaluating"
        progress = AnalysisProgress.model_validate(payload["progress"])
        progress.status = "evaluating"
        progress.current_stage = "evaluating"
        progress.updated_at = _utcnow()
        payload["progress"] = progress.model_dump(mode="json")
        run_row.progress_payload = payload
        db.commit()

    completed_count = 0
    failed_count = 0

    for cid in contractor_ids:
        # Phase 1 (short read transaction): load contractor docs & reusable cached profile.
        with session_factory() as read_db:
            contractor = read_db.get(V2Contractor, cid)
            run_row = read_db.get(V2EvaluationRun, run_id)
            if contractor is None or run_row is None:
                continue
            contractor_name = contractor.name
            docs = _load_parsed_docs(
                read_db,
                project_id,
                doc_types={"tender", "boq", "bid", "supporting"},
                contractor_id=cid,
            )
            doc_hashes = _contractor_doc_hashes(docs)
            cached_profile = _find_reusable_contractor_profile(
                read_db, project_id, cid, doc_hashes, settings.llm_model
            )

            step_payload = dict(run_row.progress_payload)
            prog = AnalysisProgress.model_validate(step_payload["progress"])
            prog.current_contractor_id = cid
            prog.current_contractor_name = contractor_name
            prog.updated_at = _utcnow()
            step_payload["progress"] = prog.model_dump(mode="json")
            run_row.progress_payload = step_payload
            read_db.commit()

        # Phase 2 (no DB transaction open): FAISS indexing, LLM inference, and deterministic math.
        ev = _run_contractor_inference(
            project_id=project_id,
            contractor_id=cid,
            contractor_name=contractor_name,
            docs=docs,
            cached_profile=cached_profile,
            tender_summary=tender_summary,
            settings=settings,
            llm_client=llm_client,
            vector_store=vector_store,
        )
        if ev.evaluation_status == "completed":
            completed_count += 1
        else:
            failed_count += 1

        # Phase 3 (short write transaction): persist result and update live progress.
        with session_factory() as write_db:
            _persist_contractor_evaluation(
                write_db,
                run_id=run_id,
                contractor_id=cid,
                evaluation=ev,
                doc_hashes=doc_hashes,
                model_name=settings.llm_model,
                criteria_version=criteria_version,
            )
            run_row = write_db.get(V2EvaluationRun, run_id)
            if run_row is not None:
                upd_payload = dict(run_row.progress_payload)
                upd_prog = AnalysisProgress.model_validate(upd_payload["progress"])
                upd_prog.completed_contractors = completed_count
                upd_prog.failed_contractors = failed_count
                upd_prog.metrics = llm_client.metrics
                upd_prog.metrics.evaluated_contractor_count = completed_count
                upd_prog.updated_at = _utcnow()
                upd_payload["progress"] = upd_prog.model_dump(mode="json")
                upd_payload["model_metadata"] = {
                    **dict(upd_payload.get("model_metadata", {})),
                    "embedding_backend": _detect_embedding_backend(vector_store),
                    "metrics": llm_client.metrics.model_dump(mode="json"),
                }
                run_row.progress_payload = upd_payload
                write_db.commit()

    with session_factory() as final_db:
        final_run = final_db.get(V2EvaluationRun, run_id)
        if final_run is not None:
            _recompute_run_aggregates(final_db, final_run)


def retry_contractor_evaluation(
    db: Session,
    analysis_id: str,
    contractor_id: str,
    settings: Settings,
    llm_client: LLMClient,
    *,
    vector_store: ContractorVectorStore | None = None,
) -> ContractorEvaluation:
    """Retry a failed or pending contractor within an existing evaluation run."""
    run_row = db.get(V2EvaluationRun, analysis_id)
    if run_row is None:
        raise AppError(404, "ANALYSIS_NOT_FOUND", f"Analysis '{analysis_id}' was not found.")
    contractor = db.get(V2Contractor, contractor_id)
    if contractor is None or contractor.project_id != run_row.project_id:
        raise AppError(
            404,
            "CONTRACTOR_NOT_FOUND",
            f"Contractor '{contractor_id}' not found in this analysis project.",
        )

    tender_summary = TenderSummary.model_validate(run_row.progress_payload["tender_summary"])
    criteria_version = int(run_row.progress_payload.get("criteria_version", 1))
    docs = _load_parsed_docs(
        db,
        run_row.project_id,
        doc_types={"tender", "boq", "bid", "supporting"},
        contractor_id=contractor.id,
    )
    doc_hashes = _contractor_doc_hashes(docs)
    ev = _run_contractor_inference(
        project_id=run_row.project_id,
        contractor_id=contractor.id,
        contractor_name=contractor.name,
        docs=docs,
        cached_profile=None,
        tender_summary=tender_summary,
        settings=settings,
        llm_client=llm_client,
        vector_store=vector_store,
    )
    _persist_contractor_evaluation(
        db,
        run_id=analysis_id,
        contractor_id=contractor.id,
        evaluation=ev,
        doc_hashes=doc_hashes,
        model_name=settings.llm_model,
        criteria_version=criteria_version,
    )
    _recompute_run_aggregates(db, run_row)
    return ev


def get_analysis_progress(db: Session, analysis_id: str) -> AnalysisProgress:
    """Return current progress snapshot for an evaluation run."""
    run_row = db.get(V2EvaluationRun, analysis_id)
    if run_row is None:
        raise AppError(404, "ANALYSIS_NOT_FOUND", f"Analysis '{analysis_id}' was not found.")
    return AnalysisProgress.model_validate(run_row.progress_payload["progress"])


def get_analysis_result(db: Session, analysis_id: str) -> AnalysisResult:
    """Return full persisted AnalysisResult without requiring live LLM access."""
    run_row = db.get(V2EvaluationRun, analysis_id)
    if run_row is None:
        raise AppError(404, "ANALYSIS_NOT_FOUND", f"Analysis '{analysis_id}' was not found.")

    payload = run_row.progress_payload
    ce_rows = db.scalars(
        select(V2ContractorEvaluation)
        .where(V2ContractorEvaluation.run_id == analysis_id)
        .order_by(V2ContractorEvaluation.created_at.asc())
    ).all()
    evaluations = [ContractorEvaluation.model_validate(r.evaluation_payload) for r in ce_rows]
    fin_cmp = [
        ContractorFinancialSummary.model_validate(item)
        for item in payload.get("financial_comparison", [])
    ]
    completed_at_raw = payload.get("completed_at")
    completed_at = (
        datetime.fromisoformat(completed_at_raw) if isinstance(completed_at_raw, str) else None
    )

    return AnalysisResult(
        analysis_id=run_row.id,
        project_id=run_row.project_id,
        tender_analysis_id=str(payload.get("tender_analysis_id", "")),
        status=run_row.status,  # type: ignore[arg-type]
        tender_summary=TenderSummary.model_validate(payload["tender_summary"]),
        contractor_evaluations=evaluations,
        financial_comparison=fin_cmp,
        comparison_rows=list(payload.get("comparison_rows", [])),
        risk_summary=dict(payload.get("risk_summary", {})),
        warnings=list(payload.get("warnings", [])),
        model_metadata=dict(payload.get("model_metadata", {})),
        stage_state=get_stage_status(db, run_row.project_id),
        created_at=run_row.created_at,
        completed_at=completed_at,
    )


def get_contractor_evaluation(
    db: Session,
    analysis_id: str,
    contractor_id: str,
) -> ContractorEvaluation:
    """Return evaluation details for a single contractor within an analysis run."""
    run_row = db.get(V2EvaluationRun, analysis_id)
    if run_row is None:
        raise AppError(404, "ANALYSIS_NOT_FOUND", f"Analysis '{analysis_id}' was not found.")
    ce_row = db.scalar(
        select(V2ContractorEvaluation).where(
            V2ContractorEvaluation.run_id == analysis_id,
            V2ContractorEvaluation.contractor_id == contractor_id,
        )
    )
    if ce_row is None:
        raise AppError(
            404,
            "CONTRACTOR_EVALUATION_NOT_FOUND",
            f"Evaluation for contractor '{contractor_id}' not found in analysis '{analysis_id}'.",
        )
    return ContractorEvaluation.model_validate(ce_row.evaluation_payload)


def get_analysis_risks(db: Session, analysis_id: str) -> list[RiskFinding]:
    """Aggregate all RiskFinding items across contractors in an analysis run."""
    result = get_analysis_result(db, analysis_id)
    return [risk for ev in result.contractor_evaluations for risk in ev.risks]


def review_finding(
    db: Session,
    finding_id: str,
    req: FindingReviewRequest,
) -> FindingReviewResponse:
    """Apply human review override/notes to a persisted CriterionFinding and log event."""
    ce_rows = db.scalars(select(V2ContractorEvaluation)).all()
    for ce_row in ce_rows:
        ev = ContractorEvaluation.model_validate(ce_row.evaluation_payload)
        for finding in [*ev.criterion_findings, *ev.equipment_findings, *ev.personnel_findings]:
            if finding.finding_id != finding_id:
                continue
            before = finding.model_dump(mode="json")
            if req.status is not None:
                finding.status = req.status
            if req.requires_human_review is not None:
                finding.requires_human_review = req.requires_human_review
            if req.clarification_question is not None:
                finding.clarification_question = req.clarification_question
            if req.reviewer_notes:
                finding.reason = f"{finding.reason} [Reviewer Note: {req.reviewer_notes}]"

            ce_row.evaluation_payload = ev.model_dump(mode="json")
            run_row = db.get(V2EvaluationRun, ce_row.run_id)
            if run_row is not None:
                _recompute_run_aggregates(db, run_row)
                now = _utcnow()
                db.add(
                    V2ReviewEvent(
                        id=f"rev_{uuid.uuid4().hex[:12]}",
                        project_id=run_row.project_id,
                        event_type="finding_reviewed",
                        event_payload={
                            "analysis_id": run_row.id,
                            "finding_id": finding_id,
                            "before": before,
                            "after": finding.model_dump(mode="json"),
                            "reviewer_notes": req.reviewer_notes,
                        },
                        created_at=now,
                    )
                )
                db.commit()
                return FindingReviewResponse(
                    finding_id=finding.finding_id,
                    status=finding.status,
                    requires_human_review=finding.requires_human_review,
                    reviewer_notes=req.reviewer_notes,
                    reviewed_at=now,
                )

    raise AppError(404, "FINDING_NOT_FOUND", f"Finding '{finding_id}' was not found.")


def get_project_history(db: Session, project_id: str) -> ProjectHistoryResponse:
    """Return historical tender analyses, evaluation runs, and review events for a project."""
    _require_project(db, project_id)
    ta_rows = db.scalars(
        select(V2TenderAnalysis)
        .where(V2TenderAnalysis.project_id == project_id)
        .order_by(V2TenderAnalysis.created_at.desc())
    ).all()
    run_rows = db.scalars(
        select(V2EvaluationRun)
        .where(V2EvaluationRun.project_id == project_id)
        .order_by(V2EvaluationRun.created_at.desc())
    ).all()
    rev_rows = db.scalars(
        select(V2ReviewEvent)
        .where(V2ReviewEvent.project_id == project_id)
        .order_by(V2ReviewEvent.created_at.desc())
    ).all()

    return ProjectHistoryResponse(
        project_id=project_id,
        tender_analyses=[
            {
                "tender_analysis_id": r.id,
                "status": r.status,
                "criteria_version": r.summary_payload.get("criteria_version", 1),
                "created_at": r.created_at.isoformat(),
            }
            for r in ta_rows
        ],
        evaluation_runs=[
            {
                "analysis_id": r.id,
                "status": r.status,
                "progress": r.progress_payload.get("progress", {}),
                "created_at": r.created_at.isoformat(),
            }
            for r in run_rows
        ],
        review_events=[
            {
                "review_event_id": r.id,
                "event_type": r.event_type,
                "event_payload": r.event_payload,
                "created_at": r.created_at.isoformat(),
            }
            for r in rev_rows
        ],
    )


def recover_interrupted_runs(session_factory: sessionmaker[Session]) -> None:
    """Mark any in-flight evaluation runs from a prior process crash as recoverable."""
    with session_factory() as db:
        stale_runs = db.scalars(
            select(V2EvaluationRun).where(V2EvaluationRun.status.in_(["queued", "evaluating"]))
        ).all()
        for run_row in stale_runs:
            payload = dict(run_row.progress_payload)
            prog = AnalysisProgress.model_validate(payload["progress"])
            new_status = "partial_success" if prog.completed_contractors > 0 else "failed"
            prog.status = new_status  # type: ignore[assignment]
            prog.current_stage = new_status
            prog.error_message = (
                "Evaluation interrupted by server restart; retry pending or failed contractors."
            )
            prog.updated_at = _utcnow()
            payload["progress"] = prog.model_dump(mode="json")
            run_row.status = new_status
            run_row.progress_payload = payload
        db.commit()


def get_stage_status(db: Session, project_id: str) -> dict[str, Any]:
    """Return current application workflow stage gate & restricted financial doc IDs."""
    _require_project(db, project_id)
    lock = db.get(V2StageLock, project_id)
    if lock is None:
        return {
            "project_id": project_id,
            "current_stage": "technical_review",
            "financial_stage_unlocked": False,
            "restricted_document_ids": [],
            "gate_notice": (
                "Application workflow gate only; does not establish legal tender custody."
            ),
        }
    return {
        "project_id": project_id,
        "current_stage": lock.current_stage,
        "financial_stage_unlocked": lock.financial_stage_unlocked,
        "restricted_document_ids": list(lock.stage_payload.get("restricted_document_ids", [])),
        "gate_notice": ("Application workflow gate only; does not establish legal tender custody."),
    }


def unlock_financial_stage(
    db: Session,
    project_id: str,
    payload: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    """Authorize financial stage unlocking, parse locked bids, and log an audit event."""
    _require_project(db, project_id)
    confirmed = bool(payload.get("technical_responsiveness_confirmed"))
    notes = str(payload.get("reviewer_notes") or "").strip()
    if not confirmed or not notes:
        raise AppError(
            400,
            "STAGE_AUTHORIZATION_REQUIRED",
            "Unlocking the financial stage requires technical_responsiveness_confirmed=true "
            "and non-empty reviewer_notes.",
        )

    lock = db.get(V2StageLock, project_id)
    if lock is None:
        lock = V2StageLock(
            project_id=project_id,
            current_stage="financial_unlocked",
            financial_stage_unlocked=True,
            stage_payload={"restricted_document_ids": [], "reviewer_notes": notes},
        )
        db.add(lock)
    else:
        lock.current_stage = "financial_unlocked"
        lock.financial_stage_unlocked = True
        lock.stage_payload = {**lock.stage_payload, "reviewer_notes": notes}

    restricted_ids = list(lock.stage_payload.get("restricted_document_ids", []))
    for doc_id in restricted_ids:
        up_doc = db.get(V2UploadedDocument, doc_id)
        if up_doc is None:
            continue
        abs_path = resolve_safe_storage_path(settings.storage_root, up_doc.storage_path)
        if not abs_path.is_file():
            continue
        outcome = parse_document(
            file_path=abs_path,
            document_id=up_doc.id,
            filename=up_doc.original_filename,
            content_hash=up_doc.content_hash,
            ocr_available=settings.ocr_available,
            tesseract_cmd=settings.tesseract_cmd,
            max_spreadsheet_rows=settings.max_spreadsheet_rows,
            max_spreadsheet_cells=settings.max_spreadsheet_cells,
        )
        parsed_doc = outcome.parsed_document
        save_parsed_artifact(settings.storage_root, up_doc.project_id, up_doc.id, parsed_doc)
        now = _utcnow()
        existing = db.scalar(
            select(V2ParsedDocument).where(V2ParsedDocument.document_id == up_doc.id)
        )
        if existing is None:
            db.add(
                V2ParsedDocument(
                    id=f"prs_{uuid.uuid4().hex[:12]}",
                    document_id=up_doc.id,
                    content_hash=up_doc.content_hash,
                    parser_version=parsed_doc.parser_version,
                    processing_status=parsed_doc.processing_status,
                    parsed_payload=parsed_doc.model_dump(mode="json"),
                    warnings=list(parsed_doc.warnings),
                    created_at=now,
                    updated_at=now,
                )
            )
        up_doc.processing_status = parsed_doc.processing_status
        up_doc.page_count = outcome.page_count
        up_doc.updated_at = now

    db.add(
        V2ReviewEvent(
            id=f"rev_{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            event_type="financial_stage_unlocked",
            event_payload={
                "reviewer_notes": notes,
                "unlocked_document_ids": restricted_ids,
            },
            created_at=_utcnow(),
        )
    )
    db.commit()
    return get_stage_status(db, project_id)


def patch_tender_conflict(
    db: Session,
    analysis_id: str,
    conflict_id: str,
    req: ConflictPatchRequest,
) -> TenderAnalysisRecord:
    """Persist human resolution or reopening of a tender inconsistency."""
    row = db.get(V2TenderAnalysis, analysis_id)
    if row is None:
        raise AppError(
            404, "TENDER_ANALYSIS_NOT_FOUND", f"Tender analysis '{analysis_id}' was not found."
        )

    payload = dict(row.summary_payload)
    summary = TenderSummary.model_validate(payload["tender_summary"])
    target = next((c for c in summary.tender_conflicts if c.conflict_id == conflict_id), None)
    if target is None:
        raise AppError(404, "CONFLICT_NOT_FOUND", f"Conflict '{conflict_id}' was not found.")

    if req.selected_value is not None and target.values and req.selected_value not in target.values:
        raise AppError(
            400,
            "INVALID_CONFLICT_SELECTION",
            f"Selected value '{req.selected_value}' must match one of {target.values}.",
        )

    before = target.model_dump(mode="json")
    target.resolution_status = req.resolution_status
    target.requires_human_review = req.resolution_status != "resolved"

    if req.resolution_status == "resolved" and req.selected_value:
        topic_l = target.topic.lower()
        if "budget" in topic_l or "cost" in topic_l:
            try:
                summary.estimated_budget = Decimal(req.selected_value)
            except InvalidOperation:
                pass
        elif "date" in topic_l or "deadline" in topic_l:
            summary.bid_submission_deadline = req.selected_value

    now = _utcnow()
    payload["criteria_version"] = int(payload.get("criteria_version", 1)) + 1
    payload["tender_summary"] = summary.model_dump(mode="json")
    payload["updated_at"] = now.isoformat()
    row.summary_payload = payload

    db.add(
        V2ReviewEvent(
            id=f"rev_{uuid.uuid4().hex[:12]}",
            project_id=row.project_id,
            event_type="conflict_reviewed",
            event_payload={
                "tender_analysis_id": analysis_id,
                "conflict_id": conflict_id,
                "selected_value": req.selected_value,
                "reviewer_notes": req.reviewer_notes,
                "before": before,
                "after": target.model_dump(mode="json"),
            },
            created_at=now,
        )
    )
    db.commit()
    db.refresh(row)
    return _to_tender_record(row)


def evaluate_contractor_formula(
    db: Session,
    analysis_id: str,
    contractor_id: str,
    formula_id: str,
    req: FormulaEvaluateRequest,
) -> FormulaEvaluationResult:
    """Safely evaluate a tender formula with Decimal inputs and persist result + review event."""
    run_row = db.get(V2EvaluationRun, analysis_id)
    if run_row is None:
        raise AppError(404, "ANALYSIS_NOT_FOUND", f"Analysis '{analysis_id}' was not found.")
    ce_row = db.scalar(
        select(V2ContractorEvaluation).where(
            V2ContractorEvaluation.run_id == analysis_id,
            V2ContractorEvaluation.contractor_id == contractor_id,
        )
    )
    if ce_row is None:
        raise AppError(
            404,
            "CONTRACTOR_EVALUATION_NOT_FOUND",
            f"Evaluation for contractor '{contractor_id}' not found in analysis '{analysis_id}'.",
        )

    tender_summary = TenderSummary.model_validate(run_row.progress_payload["tender_summary"])
    spec: FormulaSpec | None = next(
        (f for f in tender_summary.formulas if f.formula_id == formula_id), None
    )
    if spec is None:
        raise AppError(404, "FORMULA_NOT_FOUND", f"Formula '{formula_id}' was not found.")

    parsed_inputs: dict[str, Decimal | None] = {}
    for var_name, raw in req.inputs.items():
        if raw is None or str(raw).strip() == "":
            parsed_inputs[var_name] = None
            continue
        try:
            parsed_inputs[var_name] = Decimal(str(raw).strip())
        except InvalidOperation as exc:
            raise AppError(
                400,
                "INVALID_FORMULA_INPUT",
                f"Variable '{var_name}' value '{raw}' is not a valid decimal number.",
            ) from exc

    parsed_threshold: Decimal | None = None
    if req.threshold is not None and str(req.threshold).strip() != "":
        try:
            parsed_threshold = Decimal(str(req.threshold).strip())
        except InvalidOperation as exc:
            raise AppError(
                400,
                "INVALID_FORMULA_INPUT",
                f"Threshold '{req.threshold}' is not a valid decimal number.",
            ) from exc

    try:
        result = evaluate_formula_spec(spec, inputs=parsed_inputs, threshold=parsed_threshold)
    except FormulaValidationError as exc:
        raise AppError(400, "INVALID_FORMULA_SPEC", str(exc)) from exc

    ev = ContractorEvaluation.model_validate(ce_row.evaluation_payload)
    ev.formula_results = [r for r in ev.formula_results if r.formula_id != formula_id] + [result]
    ce_row.evaluation_payload = ev.model_dump(mode="json")

    now = _utcnow()
    db.add(
        V2ReviewEvent(
            id=f"rev_{uuid.uuid4().hex[:12]}",
            project_id=run_row.project_id,
            event_type="formula_evaluated",
            event_payload={
                "analysis_id": analysis_id,
                "contractor_id": contractor_id,
                "formula_id": formula_id,
                "inputs": req.inputs,
                "threshold": req.threshold,
                "reviewer_notes": req.reviewer_notes,
                "result": result.model_dump(mode="json"),
            },
            created_at=now,
        )
    )
    db.commit()
    return result
