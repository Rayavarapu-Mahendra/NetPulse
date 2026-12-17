import pytest
from sqlalchemy.orm import Session, sessionmaker

from saga_pattern.database import make_session_factory


@pytest.fixture
def sessions() -> sessionmaker[Session]:
    engine, factory = make_session_factory("sqlite+pysqlite:///:memory:")
    yield factory
    engine.dispose()