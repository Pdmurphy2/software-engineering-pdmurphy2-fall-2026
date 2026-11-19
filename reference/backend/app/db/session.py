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
    """Provide one session, committing on success and rolling back on exceptions.

    The session is always closed after use.

    Yields:
        The request's database session, with automatic query-time flushing disabled.

    Raises:
        Exception: An exception from the request or commit is re-raised after rollback.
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
