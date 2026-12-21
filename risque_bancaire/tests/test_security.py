import pytest

from app.security import validate_password


def test_password_policy_accepts_a_strong_password():
    validate_password("Long-Password-2026!")


@pytest.mark.parametrize("password", ["short", "lowercase-only-password", "NOLOWERCASE-2026!", "NoNumberPassword!", "NoSpecialPassword2026"])
def test_password_policy_rejects_weak_passwords(password):
    with pytest.raises(ValueError):
        validate_password(password)
