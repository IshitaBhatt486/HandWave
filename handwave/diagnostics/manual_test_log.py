"""CSV log for manual gesture tests: one column per test run.

Layout (every run adds the next ``test_n`` column; rows are shared)::

    lighting,gesture,test_1,test_2
    normal,Open Palm,PASS 0.84s,PASS 0.61s
    low,Open Palm,FAIL (saw Fist),PASS 1.20s
    normal,_brightness,118,121
    normal,_score,12/14,13/14
    _run,started,2026-11-15 14:03,2026-11-16 09:12

Rows whose gesture starts with ``_`` are per-run summaries, not gestures.
"""

from __future__ import annotations

import csv
import os
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path

from handwave.config.atomic_write import atomic_replace

KEY_COLUMNS = ("lighting", "gesture")
_TEST_COLUMN = re.compile(r"test_(\d+)")


def _test_number(column: str) -> int | None:
    match = _TEST_COLUMN.fullmatch(column)
    return int(match.group(1)) if match else None


def read_log(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    """Return ``(header, rows)``; an absent file is an empty log."""
    path = Path(path)
    if not path.exists():
        return list(KEY_COLUMNS), []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        header = list(reader.fieldnames or KEY_COLUMNS)
        rows = [{key: value or "" for key, value in row.items() if key is not None} for row in reader]
    missing = [column for column in KEY_COLUMNS if column not in header]
    if missing:
        raise ValueError(f"{path} is not a gesture test log (missing columns: {', '.join(missing)})")
    return header, rows


def next_test_column(header: list[str]) -> str:
    numbers = [number for number in map(_test_number, header) if number is not None]
    return f"test_{max(numbers, default=0) + 1}"


def record_test_column(path: str | Path, results: Mapping[tuple[str, str], str]) -> str:
    """Write ``results`` (keyed by ``(lighting, gesture)``) as a new ``test_n`` column.

    Existing columns and rows are kept; new rows are appended. The file is
    replaced atomically so an interrupted write never loses earlier runs.
    Returns the new column's name.
    """
    path = Path(path)
    header, rows = read_log(path)
    column = next_test_column(header)
    index = {(row.get("lighting", ""), row.get("gesture", "")): row for row in rows}
    for (lighting, gesture), value in results.items():
        row = index.get((lighting, gesture))
        if row is None:
            row = {"lighting": lighting, "gesture": gesture}
            rows.append(row)
            index[(lighting, gesture)] = row
        row[column] = value

    tests = sorted((name for name in header if _test_number(name) is not None), key=_test_number)
    others = [name for name in header if name not in KEY_COLUMNS and _test_number(name) is None]
    fieldnames = [*KEY_COLUMNS, *others, *tests, column]

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, restval="")
            writer.writeheader()
            writer.writerows(rows)
        atomic_replace(Path(temporary), path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return column
