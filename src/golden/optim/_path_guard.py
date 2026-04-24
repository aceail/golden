from __future__ import annotations

from pathlib import Path

GOLDEN_PREFIX = (Path(__file__).resolve().parents[3] / "data" / "golden").resolve()


class GoldenPathLeakError(RuntimeError):
    pass


def assert_not_golden(path: str | Path) -> None:
    """Assert that `path` does NOT resolve under the protected Golden directory.

    Raises GoldenPathLeakError if the path is (or is under) the Golden directory.
    Use at every optimizer data-loading entrypoint.
    """
    p = Path(path).resolve()
    try:
        p.relative_to(GOLDEN_PREFIX)
    except ValueError:
        return
    raise GoldenPathLeakError(f"Refusing to load Golden-path into optimizer: {p}")
