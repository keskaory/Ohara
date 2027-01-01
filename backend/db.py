import hashlib
import json
import os
from pathlib import Path
from threading import Lock
from weakref import WeakValueDictionary

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
path = Path(os.environ.get("OHARA_DB") or ROOT / "data/ohara.sqlite3")
path.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(URL.create("sqlite", database=str(path)))


_locks = WeakValueDictionary()
_guard = Lock()


def key_lock(key):
    with _guard:
        return _locks.setdefault(key, Lock())


def model_key(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def cached_model(key):
    with engine.connect() as conn:
        return conn.exec_driver_sql("SELECT result FROM model_cache WHERE key=?", (key,)).scalar()


def save_model(key, result):
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT OR REPLACE INTO model_cache VALUES (?, ?)", (key, result))
