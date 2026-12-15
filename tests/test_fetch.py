from pathlib import Path

import pytest

from well_event.fetch import ensure_demo, sha256_file


def test_sha256_of_known_bytes(tmp_path: Path):
    path = tmp_path / "blob.bin"
    path.write_bytes(b"well")
    assert sha256_file(path) == "a7722b765d15608d5d24a319140e6665cb361a0758285125722a2d5aece38808"


def test_ensure_demo_rejects_a_bad_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def fake_download(url: str, destination: Path) -> None:
        Path(destination).write_bytes(b"not the recording")

    monkeypatch.setattr("well_event.fetch.urllib.request.urlretrieve", fake_download)
    with pytest.raises(RuntimeError, match="hash"):
        ensure_demo(tmp_path)
    assert list(tmp_path.iterdir()) == []
