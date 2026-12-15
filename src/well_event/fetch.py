"""Download the pinned demo recording and check its hash before use."""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

from well_event.catalog import DEMO_FILE


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_demo(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / DEMO_FILE["name"]
    expected = DEMO_FILE["sha256"]
    if destination.exists() and sha256_file(destination) == expected:
        return destination
    tmp = destination.with_suffix(destination.suffix + ".partial")
    urllib.request.urlretrieve(DEMO_FILE["url"], tmp)
    actual = sha256_file(tmp)
    if actual != expected:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"demo file hash {actual} did not match {expected}")
    tmp.replace(destination)
    return destination
