"""Application settings. Everything is configurable through environment variables / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR", ROOT / "data")))
    cors_origins: list[str] = field(default_factory=lambda: [
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
    ])
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "60"))

    # --- LLM (answer generation only; never used to decide maintenance status) ---
    llm_provider: str = os.getenv("LLM_PROVIDER", "ollama")          # ollama | anthropic | none
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
    llm_timeout_s: float = float(os.getenv("LLM_TIMEOUT_S", "120"))

    # --- Embeddings / reranker ---
    embedding_provider: str = os.getenv("EMBEDDING_PROVIDER", "sentence_transformers")  # sentence_transformers | tfidf
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    embedding_allow_fallback: bool = _bool("EMBEDDING_ALLOW_FALLBACK", True)
    reranker_enabled: bool = _bool("RERANKER_ENABLED", False)
    reranker_model: str = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")

    # --- Retrieval ---
    top_k: int = int(os.getenv("TOP_K", "6"))
    candidates: int = int(os.getenv("CANDIDATES", "30"))
    rrf_k: int = int(os.getenv("RRF_K", "60"))

    # --- Maintenance engine (application assumptions, NOT manufacturer values) ---
    upcoming_days: int = int(os.getenv("UPCOMING_DAYS", "60"))
    upcoming_km: int = int(os.getenv("UPCOMING_KM", "1000"))

    @property
    def source_dir(self) -> Path: return self.data_dir / "source"
    @property
    def processed_dir(self) -> Path: return self.data_dir / "processed"
    @property
    def indexes_dir(self) -> Path: return self.data_dir / "indexes"
    @property
    def extracted_dir(self) -> Path: return self.data_dir / "extracted"
    @property
    def db_path(self) -> Path: return self.data_dir / "brake_poc.db"

    def ensure_dirs(self) -> None:
        for d in (self.source_dir, self.processed_dir, self.indexes_dir, self.extracted_dir):
            d.mkdir(parents=True, exist_ok=True)


VEHICLE_NAME = "Aston Martin V8 Vantage"
SYSTEM_NAME = "Brake System"
