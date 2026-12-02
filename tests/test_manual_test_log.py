import csv

import pytest

from handwave.diagnostics.manual_test_log import next_test_column, read_log, record_test_column


def _rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))


def test_each_run_adds_the_next_test_column(tmp_path):
    path = tmp_path / "nested" / "log.csv"
    assert record_test_column(path, {("normal", "Open Palm"): "PASS 0.80s"}) == "test_1"
    assert record_test_column(path, {("normal", "Open Palm"): "FAIL (saw Fist)", ("low", "Fist"): "SKIP"}) == "test_2"
    rows = _rows(path)
    assert rows[0] == ["lighting", "gesture", "test_1", "test_2"]
    assert rows[1] == ["normal", "Open Palm", "PASS 0.80s", "FAIL (saw Fist)"]
    assert rows[2] == ["low", "Fist", "", "SKIP"]


def test_column_numbers_continue_after_gaps_and_keep_order(tmp_path):
    path = tmp_path / "log.csv"
    path.write_text("lighting,gesture,test_3,test_10\nnormal,Fist,a,b\n", encoding="utf-8")
    assert record_test_column(path, {("normal", "Fist"): "c"}) == "test_11"
    assert _rows(path)[0] == ["lighting", "gesture", "test_3", "test_10", "test_11"]
    assert next_test_column(["lighting", "gesture"]) == "test_1"


def test_a_foreign_csv_is_not_overwritten(tmp_path):
    path = tmp_path / "other.csv"
    path.write_text("name,score\nx,1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        record_test_column(path, {("normal", "Fist"): "PASS"})
    assert path.read_text(encoding="utf-8") == "name,score\nx,1\n"
    assert read_log(tmp_path / "missing.csv") == (["lighting", "gesture"], [])
