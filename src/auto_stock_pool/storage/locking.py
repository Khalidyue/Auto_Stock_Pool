from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterator


@contextmanager
def file_lock(path: Path, *, timeout_seconds: float = 5.0, retry_interval: float = 0.1) -> Iterator[None]:
    lock_path = path.with_suffix(path.suffix + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + timeout_seconds
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            if time.time() >= deadline:
                raise TimeoutError(f"Timed out waiting for lock: {lock_path}")
            time.sleep(retry_interval)
    try:
        yield
    finally:
        if lock_path.exists():
            lock_path.unlink()


def atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    use_lock: bool = True,
    timeout_seconds: float = 5.0,
    retry_interval: float = 0.1,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    manager = file_lock(path, timeout_seconds=timeout_seconds, retry_interval=retry_interval) if use_lock else _noop()
    with manager:
        with NamedTemporaryFile(delete=False, dir=path.parent) as handle:
            temp_path = Path(handle.name)
            handle.write(data)
        deadline = time.time() + timeout_seconds
        while True:
            try:
                temp_path.replace(path)
                break
            except PermissionError:
                if time.time() >= deadline:
                    raise
                time.sleep(retry_interval)


@contextmanager
def _noop() -> Iterator[None]:
    yield
