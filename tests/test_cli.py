import pytest

from well_event.cli import main


def test_negative_limit_is_rejected():
    with pytest.raises(SystemExit):
        main(["--limit", "-1"])
