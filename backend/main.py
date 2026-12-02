"""FastAPI application entrypoint for IntelliBid 2.0 (single-user local MVP)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import create_db_engine, create_session_factory, get_db, init_db
from backend.dependencies import get_app_settings
from backend.errors import AppError
from backend.routers import analysis, contractors, documents, projects
from backend.services.analysis_service import recover_interrupted_runs
from core.config import Settings, get_settings
from core.contracts_v2 import ErrorDetail, ErrorResponse, HealthResponse


def create_app(
    *,
    settings_override: Settings | None = None,
    init_database_on_startup: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = settings_override or get_settings()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        """Manage database engine lifecycle and non-destructive schema initialization."""
        app_instance.state.settings = settings
        if init_database_on_startup:
            engine = create_db_engine(settings.database_url)
            init_db(engine)
            session_factory = create_session_factory(engine)
            recover_interrupted_runs(session_factory)
            app_instance.state.engine = engine
            app_instance.state.session_factory = session_factory
        try:
            yield
        finally:
            engine = getattr(app_instance.state, "engine", None)
            if engine is not None:
                engine.dispose()

    app = FastAPI(
        title="IntelliBid 2.0 API",
        version="2.0.0-phase1",
        description=(
            "Decision-support API for construction tender analysis and bid evaluation. "
            "Single-user local MVP: do not expose publicly without authentication."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        """Serialize domain AppError into standard structured error envelope."""
        payload = ErrorResponse(error=ErrorDetail(code=exc.code, message=exc.message))
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Serialize Pydantic/FastAPI request validation failures cleanly."""
        first_err = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(part) for part in first_err.get("loc", []))
        msg = first_err.get("msg", "Invalid request payload.")
        detail_msg = f"{loc}: {msg}" if loc else msg
        payload = ErrorResponse(error=ErrorDetail(code="VALIDATION_ERROR", message=detail_msg))
        return JSONResponse(status_code=422, content=payload.model_dump())

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        """Normalize FastAPI HTTPException responses into the standard error envelope."""
        payload = ErrorResponse(
            error=ErrorDetail(
                code="HTTP_ERROR",
                message=str(exc.detail) if exc.detail else "Request failed.",
            )
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.get("/api/v2/health", response_model=HealthResponse, tags=["health"])
    def health_check(
        db: Session = Depends(get_db),
        app_settings: Settings = Depends(get_app_settings),
    ) -> HealthResponse:
        """Check API availability, database connectivity, OCR, Ollama, and embedding status."""
        import importlib.util

        import httpx

        db_ok = False
        try:
            db.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False

        ollama_ok: bool | None = None
        if app_settings.llm_provider.strip().lower() == "ollama":
            try:
                resp = httpx.get(
                    f"{app_settings.llm_base_url.rstrip('/')}/api/tags",
                    timeout=1.0,
                )
                ollama_ok = resp.status_code == 200
            except Exception:
                ollama_ok = False

        emb_backend = "unavailable"
        if importlib.util.find_spec("sentence_transformers") is not None:
            emb_backend = "sentence_transformers"
        elif importlib.util.find_spec("onnxruntime") is not None:
            emb_backend = "onnxruntime"

        return HealthResponse(
            status="ok" if db_ok else "degraded",
            database_connected=db_ok,
            ocr_available=app_settings.ocr_available,
            max_contractors_per_project=app_settings.max_contractors_per_project,
            allowed_extensions=list(app_settings.allowed_extensions),
            llm_model=app_settings.llm_model,
            ollama_available=ollama_ok,
            embedding_backend=emb_backend,
        )

    app.include_router(projects.router)
    app.include_router(contractors.router)
    app.include_router(documents.router)
    app.include_router(analysis.router)

    return app


app = create_app()
