import csv

from ml.paysim import PAYSIM_FEATURE_NAMES, behavioral_features, load_paysim_full, load_paysim_splits, paysim_row_to_features, update_profile


def test_paysim_feature_shape():
    row = {"step": "25", "trans_type": "TRANSFER", "amount": "100", "old_balance_orig": "150", "new_balance_orig": "50", "old_balance_dest": "20", "new_balance_dest": "120"}
    vector = paysim_row_to_features(row)
    assert len(vector) == len(PAYSIM_FEATURE_NAMES)
    assert vector[4] == 1


def test_paysim_splits_are_joined_by_transaction_id(tmp_path):
    fields = ["transaction_id", "step", "trans_type", "amount", "old_balance_orig", "new_balance_orig", "old_balance_dest", "new_balance_dest"]
    with (tmp_path / "transactions.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
        for index in range(6): writer.writerow({"transaction_id": index, "step": index, "trans_type": "TRANSFER", "amount": 100, "old_balance_orig": 100, "new_balance_orig": 0, "old_balance_dest": 0, "new_balance_dest": 100})
    for split in ("train", "val", "test"):
        with (tmp_path / f"{split}.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=["transaction_id", "is_fraud"]); writer.writeheader(); writer.writerow({"transaction_id": 0, "is_fraud": 0}); writer.writerow({"transaction_id": 1, "is_fraud": 1})
    splits = load_paysim_splits(tmp_path)
    assert len(splits["train"][0]) == 2
    assert set(splits["val"][1]) == {0, 1}


def test_full_paysim_is_split_chronologically(tmp_path):
    path = tmp_path / "full.csv"
    fields = ["step", "type", "amount", "oldbalanceOrg", "newbalanceOrig", "nameOrig", "nameDest", "oldbalanceDest", "newbalanceDest", "isFraud", "isFlaggedFraud"]
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
        for step in range(1, 11):
            for label in (0, 1):
                writer.writerow({"step": step, "type": "TRANSFER", "amount": 100, "oldbalanceOrg": 100, "newbalanceOrig": 0, "nameOrig": "C1", "nameDest": "C2", "oldbalanceDest": 0, "newbalanceDest": 100, "isFraud": label, "isFlaggedFraud": 0})
    splits, metadata = load_paysim_full(path, legitimate_rate=1)
    assert metadata["source_rows"] == 20
    assert metadata["source_frauds"] == 10
    assert all(len(labels) > 0 for _, labels in splits.values())
    assert metadata["profiled_accounts"] > 0


def test_behavioral_features_only_use_prior_history():
    first = {"step": "10", "type": "TRANSFER", "amount": "100", "nameDest": "C2"}
    second = {"step": "13", "type": "CASH_OUT", "amount": "300", "nameDest": "C3"}
    profile = update_profile(None, first)
    features = behavioral_features(profile, second)
    assert features[0] > 0
    assert features[1] == 3
    assert features[2] > 0
    assert features[3] == 1


def test_velocity_hour_pattern_and_transfer_cash_out_are_detected():
    transfer = {"step": "10", "type": "TRANSFER", "amount": "100", "nameDest": "C2"}
    profile = update_profile(None, transfer)
    cash_out = {"step": "11", "type": "CASH_OUT", "amount": "120", "nameDest": "C3"}
    features = behavioral_features(profile, cash_out, last_incoming_transfer=10)
    assert features[6] == 0
    assert features[7] == 1
    assert features[8] > 0
    assert features[9] == 1
