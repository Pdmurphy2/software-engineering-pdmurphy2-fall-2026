import pytest

from app.db.session import SessionLocal


@pytest.fixture
def db_session():
    """A DB session for integration tests. Nothing gets committed, so
    whatever a test does is rolled back automatically at teardown — no
    manual cleanup, and no risk of one test's data leaking into another.
    """
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()
