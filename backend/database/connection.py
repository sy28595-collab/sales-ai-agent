"""
SQLite database connection and session management.

Owner: Yeshna (Database & Lead Management)

Every backend module gets a database session from here:

    from backend.database import get_db          # FastAPI dependency
    from backend.database import SessionLocal    # scripts / background work

The database location is read from the DATABASE_URL environment variable.
If it is not set, a local SQLite file `sales_ai_agent.db` is created in the
project root (it is git-ignored via `*.db`).
"""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

DEFAULT_DATABASE_URL = "sqlite:///./sales_ai_agent.db"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def _make_engine(url: str):
    connect_args = {}
    if url.startswith("sqlite"):
        # FastAPI may use the same connection from different threads.
        connect_args["check_same_thread"] = False
    return create_engine(url, connect_args=connect_args)


engine = _make_engine(DATABASE_URL)


@event.listens_for(engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    """SQLite does not enforce foreign keys unless this pragma is on."""
    if DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class for all ORM models (see backend/models/)."""


def init_db() -> None:
    """Create all tables if they do not exist yet. Safe to call many times."""
    # Importing the models registers them on Base.metadata.
    import backend.models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db():
    """
    FastAPI dependency that yields a session and always closes it.

        @router.get("/leads")
        def list_leads(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
