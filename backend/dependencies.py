"""Shared FastAPI dependencies for IntelliBid V2 routers."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from backend.database import create_db_engine, create_session_factory
from core.config import Settings, get_settings
from core.llm.base import LLMClient, create_llm_client
from core.matching.embeddings import SentenceTransformerEmbedder
from core.matching.vector_store import ContractorVectorStore


def get_app_settings(request: Request) -> Settings:
    """Return Settings attached to app.state or fallback to cached global settings."""
    settings = getattr(request.app.state, "settings", None)
    return settings if isinstance(settings, Settings) else get_settings()


def get_session_factory(request: Request) -> sessionmaker[Session]:
    """Return bound sessionmaker attached to app.state or create one from settings."""
    factory = getattr(request.app.state, "session_factory", None)
    if factory is not None:
        return factory
    engine = create_db_engine(get_app_settings(request).database_url)
    factory = create_session_factory(engine)
    request.app.state.engine = engine
    request.app.state.session_factory = factory
    return factory


def get_session(request: Request) -> Generator[Session, None, None]:
    """Yield a SQLAlchemy Session, reusing app.state.session_factory when configured."""
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is not None:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()
        return

    engine = create_db_engine(get_app_settings(request).database_url)
    local_factory = create_session_factory(engine)
    session = local_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def get_llm_client(request: Request) -> LLMClient:
    """Return configured LLMClient (Ollama by default), overridable in tests."""
    cached = getattr(request.app.state, "llm_client", None)
    if isinstance(cached, LLMClient):
        return cached
    return create_llm_client(get_app_settings(request))


def get_vector_store(request: Request) -> ContractorVectorStore | None:
    """Return project/contractor-isolated FAISS vector store when embeddings are available."""
    override = getattr(request.app.state, "vector_store", None)
    if isinstance(override, ContractorVectorStore):
        return override
    settings = get_app_settings(request)
    try:
        embedder = SentenceTransformerEmbedder(device="cpu", cache_dir=settings.cache_dir)
        store = ContractorVectorStore(storage_root=settings.storage_root, embedder=embedder)
        request.app.state.vector_store = store
        return store
    except Exception:
        return None
