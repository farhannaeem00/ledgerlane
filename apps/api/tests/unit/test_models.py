from sqlalchemy.orm import configure_mappers

import app.models  # noqa: F401
from app.db.session import Base


def test_all_tables_are_registered() -> None:
    configure_mappers()
    assert set(Base.metadata.tables) == {
        "agent_runs",
        "customers",
        "invoices",
        "organizations",
        "reminders",
        "users",
    }