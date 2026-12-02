from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers every table)
from app.agents.drafting import TemplateDraftEngine
from app.api.deps import get_draft_engine
from app.core.config import get_settings
from app.db.session import Base, get_db
from app.main import app

TEST_DATABASE_NAME = "ledgerlane_test"


@pytest.fixture(scope="session")
def engine() -> Generator[Engine, None, None]:
    """A separate database, so tests never touch development data."""
    url = make_url(get_settings().database_url).set(database=TEST_DATABASE_NAME)
    test_engine = create_engine(url)
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    yield test_engine
    Base.metadata.drop_all(test_engine)
    test_engine.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Generator[Session, None, None]:
    """Each test runs inside a transaction that is rolled back afterwards."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    # Tests always use the fixed templates, so they never call a real AI service.
    app.dependency_overrides[get_draft_engine] = lambda: TemplateDraftEngine()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()