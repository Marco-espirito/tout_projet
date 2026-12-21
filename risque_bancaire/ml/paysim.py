from __future__ import annotations

import csv
from math import atan2, cos, log1p, pi, sin
from pathlib import Path
from random import Random

PAYSIM_FEATURE_NAMES = [
    "log_amount", "log_origin_balance", "log_destination_balance", "origin_balance_ratio",
    "is_transfer", "is_cash_out", "is_payment", "is_debit", "is_cash_in", "hour_sin", "hour_cos",
    "history_count_log", "amount_to_history_mean", "steps_since_previous_log",
    "new_destination", "cash_out_share", "transfer_share",
    "velocity_same_hour", "velocity_24h", "hour_pattern_deviation", "transfer_then_cash_out",
]

TRANSACTION_COLUMNS = {
    "transaction_id", "step", "trans_type", "amount", "old_balance_orig",
    "new_balance_orig", "old_balance_dest", "new_balance_dest",
}


def paysim_row_to_features(row: dict, behavioral: list[float] | None = None) -> list[float]:
    amount = float(row["amount"])
    old_origin = float(row["old_balance_orig"])
    old_dest = float(row["old_balance_dest"])
    transaction_type = row["trans_type"].upper()
    hour = int(float(row["step"])) % 24
    return [
        log1p(max(amount, 0)),
        log1p(max(old_origin, 0)),
        log1p(max(old_dest, 0)),
        amount / max(old_origin, 1),
        float(transaction_type == "TRANSFER"),
        float(transaction_type == "CASH_OUT"),
        float(transaction_type == "PAYMENT"),
        float(transaction_type == "DEBIT"),
        float(transaction_type == "CASH_IN"),
        sin(2 * pi * hour / 24),
        cos(2 * pi * hour / 24),
        *(behavioral or [0.0] * 10),
    ]


def behavioral_features(profile: dict | None, row: dict, last_incoming_transfer: int | None = None) -> list[float]:
    if profile is None:
        base = [0.0, 1.0, 0.0, 1.0, 0.0, 0.0]
        count = 0
    else:
        count = profile["count"]
        base = [
            log1p(count),
            float(row["amount"]) / max(profile["total_amount"] / count, 1) if count else 1.0,
            log1p(max(0, int(row["step"]) - profile["previous_step"])) if count else 0.0,
            float(row["nameDest"] not in profile["destinations"]),
            profile["cash_outs"] / count if count else 0.0,
            profile["transfers"] / count if count else 0.0,
        ]
    amount = float(row["amount"])
    transaction_type = row["type"].upper()
    step = int(row["step"])
    recent_steps = profile["recent_steps"] if profile else []
    same_hour = sum(previous == step for previous in recent_steps)
    last_24h = sum(0 <= step - previous <= 24 for previous in recent_steps)
    hour = step % 24
    if profile and count:
        usual_angle = atan2(profile["hour_sin"], profile["hour_cos"])
        current_angle = 2 * pi * hour / 24
        angle_difference = abs((current_angle - usual_angle + pi) % (2 * pi) - pi) / pi
    else:
        angle_difference = 0.0
    rapid_cash_out = float(
        transaction_type == "CASH_OUT"
        and last_incoming_transfer is not None
        and 0 <= step - last_incoming_transfer <= 1
    )
    return [*base, float(same_hour), float(last_24h), angle_difference, rapid_cash_out]


def update_profile(profile: dict | None, row: dict) -> dict:
    transaction_type = row["type"].upper()
    step = int(row["step"])
    if profile is None:
        profile = {"count": 0, "total_amount": 0.0, "previous_step": step, "destinations": set(), "cash_outs": 0, "transfers": 0, "recent_steps": [], "hour_sin": 0.0, "hour_cos": 0.0}
    profile["count"] += 1
    profile["total_amount"] += float(row["amount"])
    profile["previous_step"] = step
    if len(profile["destinations"]) < 50:
        profile["destinations"].add(row["nameDest"])
    profile["cash_outs"] += transaction_type == "CASH_OUT"
    profile["transfers"] += transaction_type == "TRANSFER"
    profile["recent_steps"] = [previous for previous in profile["recent_steps"] if step - previous <= 24]
    profile["recent_steps"].append(step)
    hour_angle = 2 * pi * (step % 24) / 24
    profile["hour_sin"] += sin(hour_angle)
    profile["hour_cos"] += cos(hour_angle)
    return profile


def load_transactions(path: Path) -> dict[str, dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = TRANSACTION_COLUMNS.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Colonnes PaySim manquantes : {', '.join(sorted(missing))}")
        return {row["transaction_id"]: row for row in reader}


def load_labeled_split(transactions: dict[str, dict], labels_path: Path) -> tuple[list[list[float]], list[int]]:
    features, labels = [], []
    with labels_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"transaction_id", "is_fraud"}.issubset(reader.fieldnames or []):
            raise ValueError(f"Fichier d'étiquettes invalide : {labels_path.name}")
        for label_row in reader:
            transaction = transactions.get(label_row["transaction_id"])
            if transaction is None:
                continue
            features.append(paysim_row_to_features(transaction))
            labels.append(int(label_row["is_fraud"]))
    if not features or len(set(labels)) != 2:
        raise ValueError(f"Le split {labels_path.name} doit contenir les deux classes")
    return features, labels


def load_paysim_splits(directory: str | Path) -> dict[str, tuple[list[list[float]], list[int]]]:
    root = Path(directory)
    transactions = load_transactions(root / "transactions.csv")
    return {
        split: load_labeled_split(transactions, root / f"{split}.csv")
        for split in ("train", "val")
    }


def normalize_full_row(row: dict) -> dict:
    return {
        "step": row["step"],
        "trans_type": row["type"],
        "amount": row["amount"],
        "old_balance_orig": row["oldbalanceOrg"],
        "new_balance_orig": row["newbalanceOrig"],
        "old_balance_dest": row["oldbalanceDest"],
        "new_balance_dest": row["newbalanceDest"],
    }


def load_paysim_full(
    path: str | Path,
    legitimate_rate: float = 0.02,
    seed: int = 2026,
) -> tuple[dict[str, tuple[list[list[float]], list[int]]], dict]:
    """Lit PaySim complet en streaming et conserve toutes les fraudes.

    Les opérations légitimes sont échantillonnées de manière reproductible afin
    de limiter la mémoire. La séparation est strictement chronologique.
    """
    if not 0 < legitimate_rate <= 1:
        raise ValueError("legitimate_rate doit être compris entre 0 et 1")
    raw_path = Path(path)
    total = fraud_total = max_step = 0
    required = {"step", "type", "amount", "nameOrig", "nameDest", "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest", "isFraud"}
    selected_accounts: set[str] = set()
    selection_rng = Random(seed)
    with raw_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Colonnes PaySim manquantes : {', '.join(sorted(missing))}")
        for row in reader:
            total += 1
            label = int(row["isFraud"])
            fraud_total += label
            max_step = max(max_step, int(row["step"]))
            selected = bool(label) or selection_rng.random() <= legitimate_rate
            if selected:
                selected_accounts.add(row["nameOrig"])

    train_end, validation_end = max_step * 0.60, max_step * 0.80
    splits = {name: ([], []) for name in ("train", "val", "test")}
    sampled_legitimate = sampled_fraud = 0
    rng = Random(seed)
    profiles: dict[str, dict] = {}
    incoming_transfers: dict[str, int] = {}
    with raw_path.open("r", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            label = int(row["isFraud"])
            selected = bool(label) or rng.random() <= legitimate_rate
            origin = row["nameOrig"]
            profile = profiles.get(origin) if origin in selected_accounts else None
            if selected:
                step = int(row["step"])
                split = "train" if step <= train_end else "val" if step <= validation_end else "test"
                behavior = behavioral_features(profile, row, incoming_transfers.get(origin))
                splits[split][0].append(paysim_row_to_features(normalize_full_row(row), behavior))
                splits[split][1].append(label)
                sampled_fraud += label
                sampled_legitimate += 1 - label
            if origin in selected_accounts:
                profiles[origin] = update_profile(profile, row)
            if row["type"].upper() == "TRANSFER" and row["nameDest"] in selected_accounts:
                incoming_transfers[row["nameDest"]] = int(row["step"])

    for name, (_, labels) in splits.items():
        if len(set(labels)) != 2:
            raise ValueError(f"Le split temporel {name} ne contient pas les deux classes")
    metadata = {
        "source_rows": total,
        "source_frauds": fraud_total,
        "source_fraud_rate": fraud_total / total,
        "sampled_rows": sampled_legitimate + sampled_fraud,
        "sampled_frauds": sampled_fraud,
        "legitimate_sampling_rate": legitimate_rate,
        "max_step": max_step,
        "profiled_accounts": len(selected_accounts),
        "behavioral_features": PAYSIM_FEATURE_NAMES[-10:],
    }
    return splits, metadata
