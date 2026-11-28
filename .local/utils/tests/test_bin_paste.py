import argparse

import pytest

from scripts.bin_paste import BIN, curl_cmd, expiry


def test_expiry() -> None:
    assert expiry("3600") == "3600"
    assert expiry("never") == "never"
    for bad in ("0", "-5", "1h", ""):
        with pytest.raises(argparse.ArgumentTypeError):
            _ = expiry(bad)


def test_curl_cmd() -> None:
    assert curl_cmd(None) == ["curl", "-sS", "--fail-with-body", "-F", "file=@-", BIN]
    assert curl_cmd("60")[-3:] == ["--form-string", "expires_in=60", BIN]
