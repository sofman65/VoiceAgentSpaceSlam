class ConfigurationError(RuntimeError):
    """Raised when the service is missing required environment variables."""


class ProviderServiceError(RuntimeError):
    """Raised when an upstream provider call fails."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code
