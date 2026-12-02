"""Tests for centralized configuration in core.config."""

from pathlib import Path

from core.config import Settings, get_settings


def test_settings_defaults(monkeypatch) -> None:
    """Verify recommended Ollama and Phase 2 defaults when optional env vars are unset."""
    for key in [
        "DATABASE_URL",
        "STORAGE_ROOT",
        "CACHE_DIR",
        "MAX_FILE_SIZE_BYTES",
        "MAX_PROJECT_UPLOAD_BYTES",
        "MAX_CONTRACTORS_PER_PROJECT",
        "ALLOWED_EXTENSIONS",
        "FRONTEND_ORIGIN",
        "API_HOST",
        "API_PORT",
        "LLM_PROVIDER",
        "LLM_API_KEY",
        "LLM_MODEL",
        "LLM_BASE_URL",
        "LLM_TIMEOUT_SECONDS",
        "LLM_MAX_RETRIES",
        "LLM_TEMPERATURE",
        "LLM_CACHE_ENABLED",
        "LLM_CONTEXT_SIZE",
    ]:
        monkeypatch.delenv(key, raising=False)

    settings = Settings.from_env(load_dotenv_file=False)
    assert settings.max_contractors_per_project == 25
    assert settings.max_file_size_bytes == 25 * 1024 * 1024
    assert settings.api_host == "127.0.0.1"
    assert settings.api_port == 8000
    assert settings.frontend_origin == "http://127.0.0.1:5173"
    assert settings.allowed_extensions == (".pdf", ".xlsx", ".xls", ".csv")
    assert settings.storage_root == Path("storage")
    assert settings.cache_dir == Path("storage/cache")
    assert settings.llm_provider == "ollama"
    assert settings.llm_model == "qwen3:4b"
    assert settings.llm_base_url == "http://127.0.0.1:11434"
    assert settings.llm_requires_api_key is False
    assert settings.llm_timeout_seconds == 300
    assert settings.llm_max_retries == 2
    assert settings.llm_temperature == 0.0
    assert settings.llm_cache_enabled is True
    assert settings.llm_context_size == 8192


def test_settings_redacts_secrets(monkeypatch) -> None:
    """Verify that diagnostics and string representations never leak secrets."""
    monkeypatch.setenv("LLM_API_KEY", "super-secret-llm-key-12345")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://intellibid:super-secret-db-pass@127.0.0.1:5432/intellibid",
    )

    settings = Settings.from_env(load_dotenv_file=False)
    diag = settings.safe_diagnostics()

    assert "super-secret-llm-key-12345" not in repr(settings)
    assert "super-secret-llm-key-12345" not in str(diag)
    assert "super-secret-db-pass" not in str(diag)
    assert diag["llm_api_key_configured"] is True


def test_get_settings_returns_settings_instance() -> None:
    """Verify get_settings returns a valid Settings instance."""
    settings = get_settings()
    assert isinstance(settings, Settings)
    assert settings.max_contractors_per_project == 25
