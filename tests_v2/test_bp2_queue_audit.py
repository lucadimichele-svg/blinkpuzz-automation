import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bp2_queue_audit import queue_rows


def test_read_only_snapshot():
    post = {
        "id": "a",
        "status": "scheduled",
        "dueAt": "2026-11-29T12:00:00+01:00",
        "text": "Hello\nChallenge ID: BP1",
    }
    assert queue_rows([post]) == [
        {
            "id": "a",
            "status": "scheduled",
            "active": True,
            "due": "2026-11-29T11:00:00+00:00",
            "marker": "BP1",
        }
    ]
    for bad in [
        dict(post, dueAt=None),
        dict(post, dueAt="2026-11-29T12:00"),
        dict(post, status="new"),
        dict(post, text="Challenge ID: ONE\nChallenge ID: TWO"),
    ]:
        with pytest.raises(ValueError):
            queue_rows([bad])
    with pytest.raises(ValueError):
        queue_rows([post, post])
