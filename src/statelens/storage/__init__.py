"""Storage backends for StateLens sessions.

`SessionStorage` is the abstract contract; `JSONSessionStorage` and
`SQLiteSessionStorage` are the two shipped implementations. New backends
(e.g. a future Postgres or remote object-store backend) only need to
implement the same interface to work with the CLI, replay engine, and report
generator unmodified.
"""

from statelens.storage.base import SessionMetadata, SessionStorage
from statelens.storage.json_storage import JSONSessionStorage
from statelens.storage.sqlite_storage import SQLiteSessionStorage

__all__ = [
    "JSONSessionStorage",
    "SQLiteSessionStorage",
    "SessionMetadata",
    "SessionStorage",
    "storage_for_path",
]


def storage_for_path(path: str) -> SessionStorage:
    """Pick a storage backend based on file extension.

    `.json` -> JSONSessionStorage, `.db`/`.sqlite`/`.sqlite3` -> SQLiteSessionStorage.
    This is the single place that maps "a path the user typed" to a concrete
    backend, so the CLI and any future entry point stay in sync.
    """
    lowered = path.lower()
    if lowered.endswith((".db", ".sqlite", ".sqlite3")):
        return SQLiteSessionStorage(path)
    return JSONSessionStorage(path)
