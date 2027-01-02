from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend import db, main


def test_health_requires_migrations(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(db, "engine", engine)
    client = TestClient(main.app)
    url = "/api/v1/health"
    assert client.get(url).status_code == 503
    config = Config(str(db.ROOT / "alembic.ini"))
    command.upgrade(config, "001")
    assert client.get(url).status_code == 503
    command.upgrade(config, "002")
    assert client.get(url).status_code == 503
    command.upgrade(config, "003")
    assert client.get(url).status_code == 503
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    assert client.get(url).json() == {"status": "ok"}
    engine.dispose()
