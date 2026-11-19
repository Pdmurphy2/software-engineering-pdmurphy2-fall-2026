"""Check that the API can execute a database query."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter()


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    """Report whether the app and its database connection are both up."""
    # Execute a query so success confirms database connectivity too.
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
