from __future__ import annotations

from enum import Enum
from typing import Dict
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProvider(str, Enum):
    DETERMINISTIC = "deterministic"
    GEMINI = "gemini"
    OPENAI = "openai"


class DocumentCategory(str, Enum):
    EXAMINATION_SCHEDULES = "Examination schedules"
    PLACEMENT_NOTICES = "Placement notices"
    EVENT_ANNOUNCEMENTS = "Event announcements"
    ASSIGNMENT_DEADLINES = "Assignment deadlines"
    REGISTRATION_NOTICES = "Registration notices"
    COLLEGE_POLICIES = "College policies"
    GENERAL_ANNOUNCEMENTS = "General announcements"


DEFAULT_FRESHNESS_HOURS: Dict[str, float] = {
    DocumentCategory.EVENT_ANNOUNCEMENTS.value: 24.0,
    DocumentCategory.REGISTRATION_NOTICES.value: 6.0,
    DocumentCategory.EXAMINATION_SCHEDULES.value: 24.0,
    DocumentCategory.PLACEMENT_NOTICES.value: 24.0,
    DocumentCategory.ASSIGNMENT_DEADLINES.value: 12.0,
    DocumentCategory.COLLEGE_POLICIES.value: 720.0,  # 30 days
    DocumentCategory.GENERAL_ANNOUNCEMENTS.value: 168.0,  # 7 days
}

DEFAULT_WEIGHTS: Dict[str, float] = {
    "volatility": 0.20,
    "decision_impact": 0.35,
    "age_risk": 0.25,
    "uncertainty": 0.20,
}

DEFAULT_BUDGETS: Dict[str, int] = {
    "max_claims_to_verify": 5,
    "max_llm_calls": 4,
    "max_tokens": 8000,
    "max_external_calls": 2,
}

AUTHORITY_LABELS: Dict[int, str] = {
    1: "Level 1 — Official Institution Website / Signed Notice",
    2: "Level 2 — Official Department / Verified Communication",
    3: "Level 3 — Trusted Secondary Source",
    4: "Level 4 — Unknown / Unverified Source",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    datapulse_llm_provider: str = LLMProvider.DETERMINISTIC.value
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    search_api_key: str = ""
    search_provider: str = "none"
    database_url: str = "sqlite:///./datapulse.db"
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


settings = Settings()
