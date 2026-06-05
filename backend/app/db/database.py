"""
app/db/database.py
------------------
SQLAlchemy database configuration for Neon PostgreSQL.

Provides:
  - engine        : SQLAlchemy async-compatible engine
  - SessionLocal  : Session factory for dependency injection
  - Base          : Declarative base shared by all ORM models
  - get_db()      : FastAPI dependency that yields a DB session
"""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from app.core.config import settings


# ── Engine ────────────────────────────────────────────────────────────────────
# pool_pre_ping=True ensures stale connections are dropped before use
# (important for serverless/Neon which may close idle connections)
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    echo=settings.DEBUG,          # SQL logging in development only
    connect_args={"sslmode": "require"},
)


# ── Session factory ───────────────────────────────────────────────────────────
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
)


# ── Declarative Base ──────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    """
    Shared declarative base for all SQLAlchemy ORM models.
    All model classes must inherit from this Base.
    """
    pass


# ── FastAPI dependency ────────────────────────────────────────────────────────
def get_db():
    """
    Yields a SQLAlchemy session and guarantees it is closed after the request,
    even if an exception is raised.

    Usage in a route:
        from app.db.database import get_db
        from sqlalchemy.orm import Session
        from fastapi import Depends

        def my_endpoint(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Connectivity helper ───────────────────────────────────────────────────────
def check_db_connection() -> bool:
    """
    Executes a lightweight SELECT 1 to verify the database is reachable.
    Returns True on success, raises on failure.
    """
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return True
