from __future__ import annotations

from pathlib import Path

import pytest

from golden.optim._path_guard import GoldenPathLeakError, assert_not_golden

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "path, should_raise",
    [
        (REPO_ROOT / "data" / "train" / "foo.jsonl", False),
        (REPO_ROOT / "data" / "golden" / "v0.1" / "foo.jsonl", True),
        (REPO_ROOT / "data" / "golden", True),
        (Path("/tmp/outside/foo.jsonl"), False),
        (REPO_ROOT / "data" / "golden" / "v0.1", True),
    ],
)
def test_path_guard(path: Path, should_raise: bool) -> None:
    if should_raise:
        with pytest.raises(GoldenPathLeakError):
            assert_not_golden(path)
    else:
        assert_not_golden(path)
