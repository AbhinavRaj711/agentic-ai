from __future__ import annotations

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


def _resolve_db_url(url: str) -> str:
    if os.environ.get("VERCEL") and url == "sqlite:///./datapulse.db":
        return "sqlite:////tmp/datapulse.db"
    return url


def _make_engine(url: str):
    resolved = _resolve_db_url(url)
    connect_args = {"check_same_thread": False} if resolved.startswith("sqlite") else {}
    return create_engine(resolved, connect_args=connect_args, future=True)


engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
_INITIALIZED = False


class Base(DeclarativeBase):
    pass


def ensure_initialized():
    global _INITIALIZED
    if _INITIALIZED:
        return
    init_db()
    from .seed import seed_demo_data
    s = SessionLocal()
    try:
        seed_demo_data(s)
    finally:
        s.close()
    _INITIALIZED = True


def get_db():
    ensure_initialized()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
