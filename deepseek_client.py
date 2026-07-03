"""
Core async HTTP client for communicating with DeepSeek API.

Uses a shared httpx.AsyncClient singleton with connection pooling
for maximum throughput under concurrent load.

httpx 0.13.3 compatibility notes:
- Uses PoolLimits (not Limits) for connection pool configuration
- Uses client.aclose() for shutdown (same as modern httpx)
- resp.json() is synchronous after the response is received
- client.stream() + aiter_bytes() for SSE streaming
"""
import asyncio
import logging
from typing import AsyncIterator, Optional, Dict, Any

import httpx

from config import settings
from errors import DeepSeekAPIError, DeepSeekTimeoutError

logger = logging.getLogger("ds_proxy")

# Retry configuration
MAX_RETRIES = 2
RETRY_STATUSES = {429, 500, 502, 503, 504}

# Module-level client singleton
_client: Optional[httpx.AsyncClient] = None


def get_client() -> httpx.AsyncClient:
    """Get or create the shared httpx AsyncClient singleton.

    Connection pool is shared across all concurrent requests,
    enabling TCP connection reuse to DeepSeek API.
    """
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            base_url=settings.deepseek_base_url,
            timeout=httpx.Timeout(
                connect_timeout=10.0,   # connection timeout
                read_timeout=120.0,     # read timeout (long for streaming)
                write_timeout=30.0,     # write timeout
                pool_timeout=5.0,       # pool timeout
            ),
            pool_limits=httpx.PoolLimits(
                max_keepalive=20,     # max idle connections to keep alive
                max_connections=100,  # max total connections
            ),
            headers={
                "Authorization": f"Bearer {settings.deepseek_api_key}",
                "Content-Type": "application/json",
            },
        )
        logger.info("DeepSeek HTTP client initialized (pool: max_conn=100, keepalive=20)")
    return _client


async def close_client() -> None:
    """Gracefully close the shared httpx client."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
        logger.info("DeepSeek HTTP client closed")


async def chat_completion(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Send a non-streaming chat completion request to DeepSeek.

    Args:
        payload: The full request body as a dict.

    Returns:
        The JSON response from DeepSeek as a dict.

    Raises:
        DeepSeekAPIError: If DeepSeek returns an error status.
        DeepSeekTimeoutError: If the request times out.
    """
    client = get_client()
    resp = await client.post("/chat/completions", json=payload)
    resp.raise_for_status()
    return resp.json()


async def chat_completion_stream(payload: Dict[str, Any]) -> AsyncIterator[bytes]:
    """Send a streaming chat completion request to DeepSeek.

    Args:
        payload: The full request body as a dict (stream=True will be set).

    Yields:
        Raw bytes chunks from the SSE stream.
    """
    client = get_client()
    async with client.stream("POST", "/chat/completions", json=payload) as response:
        response.raise_for_status()
        async for chunk in response.aiter_bytes():
            yield chunk


async def chat_completion_with_retry(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Non-streaming chat completion with automatic retry on transient errors.

    Retries on: 429 (rate limit), 5xx (server errors), and timeouts.
    Uses exponential backoff: 1s, 2s.

    Args:
        payload: The full request body as a dict.

    Returns:
        The JSON response from DeepSeek as a dict.
    """
    last_exc: Optional[Exception] = None

    for attempt in range(MAX_RETRIES + 1):
        try:
            return await chat_completion(payload)
        except httpx.HTTPError as e:
            status_code = e.response.status_code if hasattr(e, 'response') and e.response is not None else 0
            if status_code in RETRY_STATUSES and attempt < MAX_RETRIES:
                delay = 2 ** attempt  # 1s, 2s
                logger.warning(
                    f"Retry {attempt + 1}/{MAX_RETRIES} after {delay}s "
                    f"(HTTP {status_code})"
                )
                await asyncio.sleep(delay)
                last_exc = e
                continue
            raise DeepSeekAPIError(status=status_code, detail=str(e))
        except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.PoolTimeout) as e:
            if attempt < MAX_RETRIES:
                delay = 2 ** attempt
                logger.warning(
                    f"Retry {attempt + 1}/{MAX_RETRIES} after {delay}s (timeout)"
                )
                await asyncio.sleep(delay)
                last_exc = e
                continue
            raise DeepSeekTimeoutError(detail=str(e))
        except (httpx.NetworkError, httpx.ProtocolError) as e:
            # Network errors (DNS, connection refused, etc.) — don't retry
            raise DeepSeekAPIError(status=0, detail=f"Request failed: {e}")

    # Should not reach here, but just in case
    raise last_exc or DeepSeekAPIError(status=0, detail="Unknown retry error")
