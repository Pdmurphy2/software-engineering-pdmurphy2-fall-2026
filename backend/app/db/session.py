from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

# one engine per process; SQLAlchemy pools connections internally, so this
# is created once at import time and reused for every request
engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    # FastAPI dependency: hands each request its own session, always closes
    # it afterward even if the request raised
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
