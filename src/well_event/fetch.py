"""Download public 3W recordings into a local folder.

The pinned demo is checked against its SHA-256. Other files are fetched by
name; a failed download is skipped and reported, never retried in a loop.
"""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
from pathlib import Path

from well_event.catalog import DATASET_URL, DEMO_FILE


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


def dataset_url(name: str, event_code: str) -> str:
    return f"{DATASET_URL}/{event_code}/{name}"


def fetch_dataset_file(name: str, event_code: str, directory: Path) -> Path | None:
    """Return the local file, downloading it first if needed. None if that failed."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / name
    if destination.exists():
        return destination
    tmp = destination.with_suffix(destination.suffix + ".partial")
    try:
        urllib.request.urlretrieve(dataset_url(name, event_code), tmp)
    except (OSError, ValueError, urllib.error.URLError) as error:
        tmp.unlink(missing_ok=True)
        print(f"skipped {name}: download failed ({error})")
        return None
    tmp.replace(destination)
    return destination
