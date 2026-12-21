from __future__ import annotations

from random import Random

FEATURE_NAMES = [
    "amount_ratio", "transactions_10m", "new_device", "foreign_country",
    "distance_from_home_km", "merchant_risk", "night_transaction", "card_not_present",
]


def transaction_to_features(transaction: dict) -> list[float]:
    average = max(float(transaction.get("customer_average", 1)), 1)
    return [
        float(transaction.get("amount", 0)) / average,
        float(transaction.get("transactions_10m", 0)),
        float(bool(transaction.get("new_device", False))),
        float(bool(transaction.get("foreign_country", False))),
        float(transaction.get("distance_from_home_km", 0)),
        float(transaction.get("merchant_risk", 0)),
        float(int(transaction.get("hour", 12)) <= 5),
        float(not bool(transaction.get("card_present", True))),
    ]


def generate_training_data(size: int = 12_000, seed: int = 2026) -> tuple[list[list[float]], list[int]]:
    """Produit un dataset pédagogique déséquilibré avec du bruit réaliste."""
    rng = Random(seed)
    rows, labels = [], []
    for _ in range(size):
        fraud_profile = rng.random() < 0.035
        row = [
            rng.lognormvariate(2.0 if fraud_profile else -0.05, 0.72 if fraud_profile else 0.55),
            rng.randint(3, 12) if fraud_profile else min(6, int(rng.expovariate(0.95))),
            float(rng.random() < (0.68 if fraud_profile else 0.07)),
            float(rng.random() < (0.56 if fraud_profile else 0.08)),
            rng.uniform(650, 7200) if fraud_profile else min(1500, rng.expovariate(1 / 95)),
            rng.betavariate(5, 1.7) if fraud_profile else rng.betavariate(1.5, 4.5),
            float(rng.random() < (0.48 if fraud_profile else 0.12)),
            float(rng.random() < (0.82 if fraud_profile else 0.34)),
        ]
        label = int(fraud_profile)
        if rng.random() < 0.07:
            label = 1 - label
        rows.append(row)
        labels.append(label)
    return rows, labels

