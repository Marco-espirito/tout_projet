import csv

import pytest

from ml.dataset import LABEL_COLUMN, load_csv_dataset
from ml.features import FEATURE_NAMES


def write_dataset(path, size=100, missing_column=None):
    columns = [column for column in [*FEATURE_NAMES, LABEL_COLUMN] if column != missing_column]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for index in range(size):
            row = {column: 1 for column in columns}
            if LABEL_COLUMN in row:
                row[LABEL_COLUMN] = index % 2
            writer.writerow(row)


def test_csv_dataset_is_loaded(tmp_path):
    path = tmp_path / "transactions.csv"
    write_dataset(path)
    features, labels = load_csv_dataset(path)
    assert len(features) == 100
    assert set(labels) == {0, 1}


def test_csv_dataset_rejects_missing_columns(tmp_path):
    path = tmp_path / "transactions.csv"
    write_dataset(path, missing_column="merchant_risk")
    with pytest.raises(ValueError, match="merchant_risk"):
        load_csv_dataset(path)

