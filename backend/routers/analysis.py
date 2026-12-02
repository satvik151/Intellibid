"""Phase 2 FastAPI endpoints for tender extraction, criteria review, and evaluation."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from backend.database import get_db
from backend.dependencies import (
    get_app_settings,
    get_llm_client,
    get_session_factory,
    get_vector_store,
)
from backend.services import analysis_service
from core.config import Settings
from core.contracts_v2_eval import (
    AnalysisProgress,
    AnalysisResult,
    ConflictPatchRequest,
    ContractorEvaluation,
    CriterionCreateManualRequest,
    CriterionPatchRequest,
    FindingReviewRequest,
    FindingReviewResponse,
    FormulaEvaluateRequest,
    FormulaEvaluationResult,
    ProjectHistoryResponse,
    RiskFinding,
    TenderAnalysisRecord,
)
from core.llm.base import LLMClient
from core.matching.vector_store import ContractorVectorStore

router = APIRouter(tags=["analysis"])


class EvaluateProjectRequest(BaseModel):
    """Optional request body specifying which approved tender analysis to evaluate against."""

    tender_analysis_id: str | None = None


@router.post(
    "/api/v2/projects/{project_id}/tender-analysis",
    response_model=TenderAnalysisRecord,
    status_code=status.HTTP_201_CREATED,
)
def start_tender_analysis(
    project_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    llm_client: LLMClient = Depends(get_llm_client),
) -> TenderAnalysisRecord:
    """Extract tender metadata, BOQ items, and draft criteria from tender documents."""
    return analysis_service.run_tender_analysis(db, project_id, settings, llm_client)


@router.get("/api/v2/projects/{project_id}/tender-analysis", response_model=TenderAnalysisRecord)
def get_project_tender_analysis(
    project_id: str,
    db: Session = Depends(get_db),
) -> TenderAnalysisRecord:
    """Retrieve the latest tender analysis and criteria for a project."""
    return analysis_service.get_latest_tender_analysis(db, project_id)


@router.get("/api/v2/tender-analyses/{analysis_id}", response_model=TenderAnalysisRecord)
def get_tender_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
) -> TenderAnalysisRecord:
    """Retrieve a specific tender analysis record by ID."""
    return analysis_service.get_tender_analysis_by_id(db, analysis_id)


@router.patch(
    "/api/v2/tender-analyses/{analysis_id}/criteria/{criterion_id}",
    response_model=TenderAnalysisRecord,
)
def update_criterion(
    analysis_id: str,
    criterion_id: str,
    payload: CriterionPatchRequest,
    db: Session = Depends(get_db),
) -> TenderAnalysisRecord:
    """Edit or remove an extracted tender criterion during human review."""
    return analysis_service.patch_criterion(db, analysis_id, criterion_id, payload)


@router.post(
    "/api/v2/tender-analyses/{analysis_id}/criteria",
    response_model=TenderAnalysisRecord,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_criterion(
    analysis_id: str,
    payload: CriterionCreateManualRequest,
    db: Session = Depends(get_db),
) -> TenderAnalysisRecord:
    """Add a manual evaluation criterion during human review."""
    return analysis_service.add_manual_criterion(db, analysis_id, payload)


@router.post("/api/v2/tender-analyses/{analysis_id}/approve", response_model=TenderAnalysisRecord)
def approve_criteria(
    analysis_id: str,
    db: Session = Depends(get_db),
) -> TenderAnalysisRecord:
    """Approve the reviewed criteria set so contractor evaluation can proceed."""
    return analysis_service.approve_tender_analysis(db, analysis_id)


@router.post(
    "/api/v2/projects/{project_id}/evaluate",
    response_model=AnalysisProgress,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_project_evaluation(
    project_id: str,
    background_tasks: BackgroundTasks,
    payload: EvaluateProjectRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    session_factory: sessionmaker[Session] = Depends(get_session_factory),
    llm_client: LLMClient = Depends(get_llm_client),
    vector_store: ContractorVectorStore | None = Depends(get_vector_store),
) -> AnalysisProgress:
    """Start sequential background evaluation across all contractors in a project."""
    tender_analysis_id = payload.tender_analysis_id if payload else None
    progress = analysis_service.create_evaluation_run(
        db, project_id, tender_analysis_id=tender_analysis_id, settings=settings
    )
    background_tasks.add_task(
        analysis_service.execute_evaluation_run,
        progress.analysis_id,
        session_factory,
        settings,
        llm_client,
        vector_store,
    )
    return progress


@router.get("/api/v2/analyses/{analysis_id}", response_model=AnalysisResult)
def get_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
) -> AnalysisResult:
    """Retrieve full persisted evaluation results for an analysis run."""
    return analysis_service.get_analysis_result(db, analysis_id)


@router.get("/api/v2/analyses/{analysis_id}/progress", response_model=AnalysisProgress)
def get_analysis_progress(
    analysis_id: str,
    db: Session = Depends(get_db),
) -> AnalysisProgress:
    """Retrieve live or final progress telemetry for an evaluation run."""
    return analysis_service.get_analysis_progress(db, analysis_id)


@router.get("/api/v2/analyses/{analysis_id}/comparison")
def get_analysis_comparison(
    analysis_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return structured cross-contractor financial and criterion comparison data."""
    result = analysis_service.get_analysis_result(db, analysis_id)
    return {
        "analysis_id": result.analysis_id,
        "project_id": result.project_id,
        "status": result.status,
        "tender_summary": result.tender_summary.model_dump(mode="json"),
        "financial_comparison": [f.model_dump(mode="json") for f in result.financial_comparison],
        "comparison_rows": result.comparison_rows,
        "risk_summary": result.risk_summary,
    }


@router.get(
    "/api/v2/analyses/{analysis_id}/contractors/{contractor_id}",
    response_model=ContractorEvaluation,
)
def get_contractor_analysis(
    analysis_id: str,
    contractor_id: str,
    db: Session = Depends(get_db),
) -> ContractorEvaluation:
    """Retrieve detailed evaluation results for one contractor."""
    return analysis_service.get_contractor_evaluation(db, analysis_id, contractor_id)


@router.get("/api/v2/analyses/{analysis_id}/risks", response_model=list[RiskFinding])
def get_analysis_risks(
    analysis_id: str,
    db: Session = Depends(get_db),
) -> list[RiskFinding]:
    """List all structured procurement risks generated in an analysis run."""
    return analysis_service.get_analysis_risks(db, analysis_id)


@router.post(
    "/api/v2/analyses/{analysis_id}/retry/{contractor_id}",
    response_model=ContractorEvaluation,
)
def retry_contractor(
    analysis_id: str,
    contractor_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    llm_client: LLMClient = Depends(get_llm_client),
    vector_store: ContractorVectorStore | None = Depends(get_vector_store),
) -> ContractorEvaluation:
    """Retry evaluation for a single failed or incomplete contractor."""
    return analysis_service.retry_contractor_evaluation(
        db, analysis_id, contractor_id, settings, llm_client, vector_store=vector_store
    )


@router.post("/api/v2/findings/{finding_id}/review", response_model=FindingReviewResponse)
def review_finding(
    finding_id: str,
    payload: FindingReviewRequest,
    db: Session = Depends(get_db),
) -> FindingReviewResponse:
    """Record human reviewer override or notes on an individual criterion finding."""
    return analysis_service.review_finding(db, finding_id, payload)


@router.get("/api/v2/projects/{project_id}/history", response_model=ProjectHistoryResponse)
def get_project_history(
    project_id: str,
    db: Session = Depends(get_db),
) -> ProjectHistoryResponse:
    """Return historical tender analyses, evaluation runs, and human review events."""
    return analysis_service.get_project_history(db, project_id)


@router.get("/api/v2/projects/{project_id}/stages")
def get_project_stages(
    project_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return stage-gate status and restricted financial document lock state."""
    return analysis_service.get_stage_status(db, project_id)


@router.post("/api/v2/projects/{project_id}/stages/unlock-financial")
def unlock_financial_stage(
    project_id: str,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    """Authorize transition from technical evaluation to financial bid opening (workflow gate)."""
    return analysis_service.unlock_financial_stage(db, project_id, payload, settings)


@router.patch(
    "/api/v2/tender-analyses/{analysis_id}/conflicts/{conflict_id}",
    response_model=TenderAnalysisRecord,
)
def review_tender_conflict(
    analysis_id: str,
    conflict_id: str,
    payload: ConflictPatchRequest,
    db: Session = Depends(get_db),
) -> TenderAnalysisRecord:
    """Persist human conflict review decision, optional selected value, and audit event."""
    return analysis_service.patch_tender_conflict(db, analysis_id, conflict_id, payload)


@router.post(
    "/api/v2/analyses/{analysis_id}/contractors/{contractor_id}/formulas/{formula_id}/evaluate",
    response_model=FormulaEvaluationResult,
)
def evaluate_contractor_formula(
    analysis_id: str,
    contractor_id: str,
    formula_id: str,
    payload: FormulaEvaluateRequest,
    db: Session = Depends(get_db),
) -> FormulaEvaluationResult:
    """Safely evaluate a tender formula using Decimal AST inputs and persist result."""
    return analysis_service.evaluate_contractor_formula(
        db, analysis_id, contractor_id, formula_id, payload
    )
