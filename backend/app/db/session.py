"""SQLAlchemy engine and the per-request session dependency."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

# One engine per process; SQLAlchemy pools connections internally, so this
# is created once at import time and reused for every request.
engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that hands each request its own database session.

    Commits when the route handler returns normally -- so e.g. a new
    forecast-cache row actually persists past the request, not just
    within it -- rolls back if it raised, and always closes the session
    either way.
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
