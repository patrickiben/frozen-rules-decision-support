"""Single-writer local persistence with an atomic authoritative commit.

state.json commits learning and processed IDs together. The other files are
inspectable mirrors only; a failed mirror write cannot split that transaction.
High/session working memory is deliberately omitted.
"""
import json
import os
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

_LOCKS = {}


@contextmanager
def state_lock(directory):
    key = str(Path(directory).resolve()) if directory else None
    lock = _LOCKS.setdefault(key, threading.RLock()) if key else threading.RLock()
    with lock:
        if directory is None:
            yield
            return
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        # fcntl is unavailable in Pyodide. The browser instance is single-writer.
        try:
            import fcntl
        except ImportError:
            yield
            return
        with (path / '.state.lock').open('a') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('w', encoding='utf-8') as handle:
            handle.write(text)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass  # Browser-backed filesystems may not expose fsync.
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def json_text(data):
    return json.dumps(data, indent=2, sort_keys=True, allow_nan=False)
