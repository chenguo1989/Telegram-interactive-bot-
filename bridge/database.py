from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from bridge.models import Base

_engine = None
_SessionLocal = None


def init_db(database_url: str) -> sessionmaker[Session]:
    global _engine, _SessionLocal
    if database_url.startswith("sqlite:///./"):
        Path("data").mkdir(parents=True, exist_ok=True)
    _engine = create_engine(database_url, echo=False, future=True)
    Base.metadata.create_all(_engine)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _SessionLocal


@contextmanager
def get_session() -> Session:
    if _SessionLocal is None:
        raise RuntimeError("数据库未初始化，请先调用 init_db")
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
