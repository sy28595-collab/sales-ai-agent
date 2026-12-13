"""SQLite database connection and SQLAlchemy session management."""

import os
from collections.abc import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine, event, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

load_dotenv()

DEFAULT_DATABASE_URL = "sqlite:///./sales_ai_agent.db"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def _ensure_sqlite_folder(url: str) -> None:
    """Create the folder for the SQLite file if it does not exist."""
    database = make_url(url).database

    if url.startswith("sqlite") and database and database != ":memory:":
        folder = os.path.dirname(os.path.abspath(database))
        os.makedirs(folder, exist_ok=True)


def _make_engine(url: str):
    if not url.startswith("sqlite"):
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)

        return create_engine(
            url,
            pool_pre_ping=True
        )

    _ensure_sqlite_folder(url)

    # FastAPI may use the same connection from different threads.
    connect_args = {"check_same_thread": False}
    database = make_url(url).database

    if database and database != ":memory:":
        # Open a fresh connection per session.
        return create_engine(
            url,
            connect_args=connect_args,
            poolclass=NullPool
        )

    return create_engine(url, connect_args=connect_args)


engine = _make_engine(DATABASE_URL)


if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def init_db() -> None:
    """Create all registered tables if they do not already exist."""
    import backend.models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and always close it."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        # Never leave a half-finished write behind if the request fails.
        db.rollback()
        raise
    finally:
        db.close()
