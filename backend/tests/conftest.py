import pytest

from app.db.session import SessionLocal


@pytest.fixture
def db_session():
    """Yield a database session and roll back uncommitted changes at teardown.

    Tests using this fixture must not commit; API fixtures override get_db
    to use this session instead of the normal committing request dependency.
    """
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()
