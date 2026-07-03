"""
DeepSeek Q&A Proxy Service — FastAPI Application.

A high-performance async proxy that:
- Accepts OpenAI-compatible chat completion requests
- Authenticates clients via API key
- Forwards requests to DeepSeek API with connection pooling
- Supports both streaming (SSE) and non-streaming responses
"""
import time
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

from config import settings
from logger import setup_logging
from routes import router
from errors import ProxyError
from deepseek_client import close_client

# Module-level logger (initialized during lifespan startup)
logger = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle.

    - On startup: set up logging, initialize HTTP client
    - On shutdown: gracefully close the HTTP client connection pool
    """
    global logger
    logger = setup_logging(settings.log_level)
    logger.info("=" * 50)
    logger.info(f"DeepSeek Q&A Proxy starting on {settings.server_host}:{settings.server_port}")
    logger.info(f"DeepSeek base URL: {settings.deepseek_base_url}")
    logger.info(f"Log level: {settings.log_level}")
    logger.info("=" * 50)
    yield
    logger.info("Shutting down...")
    await close_client()
    logger.info("Shutdown complete")


app = FastAPI(
    title="DeepSeek Q&A Proxy",
    description="High-performance async proxy for DeepSeek API with API key authentication",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — permissive for LAN self-use
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log each request with method, path, status code, and duration."""
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start
    if logger:
        logger.info(
            f"{request.method} {request.url.path} -> {response.status_code} ({duration:.3f}s)"
        )
    return response


# Exception handler for custom proxy errors
@app.exception_handler(ProxyError)
async def proxy_error_handler(request: Request, exc: ProxyError):
    """Convert ProxyError exceptions to proper JSON error responses."""
    if logger:
        logger.warning(f"ProxyError: {exc.status_code} — {exc.detail}")
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


# Include routes
app.include_router(router)


# ── Entrypoint ──────────────────────────────────────────────────────
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.server_host,
        port=settings.server_port,
        log_level=settings.log_level.lower(),
    )
