class ProviderUnavailable(RuntimeError):
    """A required external provider is not configured or has failed."""


class ProviderRateLimited(ProviderUnavailable):
    def __init__(
        self,
        provider: str,
        daily: bool = False,
        retry_after: int | None = None,
        limit: str | None = None,
    ):
        self.provider = provider
        self.daily = daily
        self.retry_after = retry_after if not daily else None
        if daily:
            quota = f" ({limit} requêtes)" if limit and limit.isdecimal() else ""
            message = (
                f"Quota quotidien {provider} atteint{quota}. "
                "Attendez la réinitialisation du quota ou vérifiez les limites "
                "et la facturation dans Google AI Studio."
            )
        else:
            delay = f" dans {retry_after} secondes" if retry_after else " plus tard"
            message = (
                f"{provider} limite temporairement les requêtes. Réessayez{delay}."
            )
        super().__init__(message)


class EditorialError(ValueError):
    """An editorial guard or structured evidence check rejected the operation."""
