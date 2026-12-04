"""Runtime settings, resolved from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

try:  # python-dotenv is optional
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:  # pragma: no cover
    pass


@dataclass(frozen=True)
class Settings:
    runbook_dir: Path
    db_path: Path
    index_dir: Path
    embedder: str = "hashing"
    llm_provider: str = "mock"
    retrieval_mode: str = "hybrid"
    top_k: int = 5

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            runbook_dir=Path(os.getenv("TRIAGE_RUNBOOK_DIR", PROJECT_ROOT / "data" / "runbooks")),
            db_path=Path(os.getenv("TRIAGE_DB_PATH", PROJECT_ROOT / "data" / "logs.db")),
            index_dir=Path(os.getenv("TRIAGE_INDEX_DIR", PROJECT_ROOT / ".index")),
            embedder=os.getenv("TRIAGE_EMBEDDER", "hashing"),
            llm_provider=os.getenv("TRIAGE_LLM_PROVIDER", "mock"),
            retrieval_mode=os.getenv("TRIAGE_RETRIEVAL_MODE", "hybrid"),
            top_k=int(os.getenv("TRIAGE_TOP_K", "5")),
        )
