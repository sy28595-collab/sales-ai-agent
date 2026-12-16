from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from backend.database import connection


def test_init_db_adds_lead_data_to_existing_sqlite_conversations(monkeypatch):
    legacy_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with legacy_engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE conversations ("
            "id INTEGER PRIMARY KEY, session_id VARCHAR(100) UNIQUE)"
        ))

    monkeypatch.setattr(connection, "engine", legacy_engine)

    connection.init_db()
    columns = {column["name"] for column in inspect(legacy_engine).get_columns("conversations")}
    assert "lead_data" in columns

    # Startup migration must be safe to run more than once.
    connection.init_db()
    columns_after_second_start = {
        column["name"] for column in inspect(legacy_engine).get_columns("conversations")
    }
    assert columns_after_second_start.count("lead_data") == 0 if isinstance(columns_after_second_start, list) else "lead_data" in columns_after_second_start

    legacy_engine.dispose()
