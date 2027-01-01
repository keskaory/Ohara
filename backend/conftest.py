import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine

from backend import db


@pytest.fixture(autouse=True)
def isolated_library(tmp_path, monkeypatch):
    monkeypatch.setenv("OHARA_PROVIDER", "openai")
    monkeypatch.delenv("OHARA_LOCAL_RANKING", raising=False)
    for name in ("OPENAI_API_KEY", "OHARA_CURATOR_MODEL", "OHARA_PLANNER_MODEL", "MAX_SEARCH_COST_USD"):
        monkeypatch.delenv(name, raising=False)
    for name in ("OHARA_ANALYST_MODEL", "OHARA_SYNTHESIS_MODEL", "OHARA_GUIDE_MODEL"):
        monkeypatch.delenv(name, raising=False)
    for stage in ("PLANNER", "CURATOR", "ANALYST", "SYNTHESIS", "GUIDE"):
        monkeypatch.delenv(f"OHARA_OLLAMA_{stage}_MODEL", raising=False)
    engine = create_engine(f"sqlite:///{tmp_path / 'library.db'}")
    monkeypatch.setattr(db, "engine", engine)
    command.upgrade(Config(str(db.ROOT / "alembic.ini")), "head")
    yield
    engine.dispose()
