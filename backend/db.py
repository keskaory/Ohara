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
