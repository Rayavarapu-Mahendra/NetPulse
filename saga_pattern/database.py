import os

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from saga_pattern.models import Base


def make_session_factory(
    database_url: str | None = None,
) -> tuple[Engine, sessionmaker[Session]]:
    url = database_url or os.getenv(
        "SAGA_DATABASE_URL", "sqlite+pysqlite:///./saga_pattern.db"
    )
    engine_options: dict[str, object] = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        engine_options["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            engine_options["poolclass"] = StaticPool
    engine = create_engine(url, **engine_options)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)