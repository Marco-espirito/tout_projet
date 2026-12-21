from dataclasses import dataclass
from math import exp


@dataclass(frozen=True)
class Signal:
    code: str
    label: str
    contribution: int
    detail: str


def score_transaction(transaction: dict) -> tuple[int, str, list[dict]]:
    signals: list[Signal] = []

    def add(condition: bool, code: str, label: str, points: int, detail: str) -> None:
        if condition:
            signals.append(Signal(code, label, points, detail))

    amount = float(transaction["amount"])
    average = max(float(transaction.get("customer_average", 1)), 1)
    ratio = amount / average
    velocity = int(transaction.get("transactions_10m", 0))
    distance = float(transaction.get("distance_from_home_km", 0))
    merchant_risk = float(transaction.get("merchant_risk", 0))
    hour = int(transaction.get("hour", 12))

    add(ratio >= 8, "amount_spike", "Montant inhabituel", 28, f"{ratio:.1f}× la moyenne du client")
    add(4 <= ratio < 8, "amount_spike", "Montant élevé", 17, f"{ratio:.1f}× la moyenne du client")
    add(velocity >= 5, "velocity", "Rafale de paiements", 23, f"{velocity} opérations en 10 min")
    add(bool(transaction.get("new_device")), "device", "Nouvel appareil", 15, "Appareil jamais utilisé par ce client")
    add(bool(transaction.get("foreign_country")), "country", "Pays inhabituel", 18, "Paiement hors du pays habituel")
    add(distance >= 1000, "distance", "Distance incohérente", 14, f"{distance:.0f} km du domicile")
    add(merchant_risk >= 0.7, "merchant", "Commerçant à risque", 16, f"Indice commerçant {merchant_risk:.2f}")
    add(hour <= 5, "night", "Horaire atypique", 7, f"Transaction à {hour:02d} h")
    add(bool(transaction.get("card_present")) is False, "remote", "Carte absente", 5, "Paiement à distance")

    raw = sum(signal.contribution for signal in signals)
    calibrated = round(100 / (1 + exp(-0.065 * (raw - 43))))
    score = max(1, min(99, calibrated))
    level = "critical" if score >= 80 else "high" if score >= 60 else "medium" if score >= 35 else "low"
    ordered = sorted(signals, key=lambda signal: signal.contribution, reverse=True)
    return score, level, [signal.__dict__ for signal in ordered]
