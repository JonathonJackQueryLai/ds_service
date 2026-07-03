"""
Custom exceptions and error handling for the proxy service.
"""


class ProxyError(Exception):
    """Base exception for the proxy service."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class DeepSeekAPIError(ProxyError):
    """Raised when DeepSeek API returns an error response."""

    def __init__(self, status: int, detail: str):
        super().__init__(status_code=502, detail=f"DeepSeek API error (HTTP {status}): {detail}")


class DeepSeekTimeoutError(ProxyError):
    """Raised when a request to DeepSeek times out."""

    def __init__(self, detail: str):
        super().__init__(status_code=504, detail=f"DeepSeek timeout: {detail}")


class AuthenticationError(ProxyError):
    """Raised when client authentication fails."""

    def __init__(self, detail: str = "Authentication failed"):
        super().__init__(status_code=401, detail=detail)
