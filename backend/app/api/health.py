from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter()


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    """Report whether the app and its database connection are both up."""
    # A real query, not just "the process is alive" -- this only succeeds
    # if the database connection actually works.
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
