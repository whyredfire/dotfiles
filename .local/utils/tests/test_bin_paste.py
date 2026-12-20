import argparse
import json

import pytest

from scripts.bin_paste import expiry, payload


def test_expiry() -> None:
    assert expiry("3600") == 3600
    for bad in ("0", "-5", "1h", "never", ""):
        with pytest.raises(argparse.ArgumentTypeError):
            _ = expiry(bad)


def test_payload() -> None:
    assert json.loads(payload("hi", None, None)) == {"text": "hi"}
    assert json.loads(payload("hi", "py", 60)) == {
        "text": "hi",
        "extension": "py",
        "expires": 60,
    }
