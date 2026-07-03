"""
Configuration management using python-dotenv.
Loads settings from .env file, with validation on startup.
"""
import os
import sys
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    deepseek_api_key: str
    deepseek_base_url: str
    proxy_api_key: str
    server_host: str = "0.0.0.0"
    server_port: int = 8000
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        deepseek_base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip().rstrip("/")
        proxy_api_key = os.getenv("PROXY_API_KEY", "").strip()
        server_host = os.getenv("SERVER_HOST", "0.0.0.0").strip()
        server_port_str = os.getenv("SERVER_PORT", "8000").strip()
        log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper()

        # Validation
        errors = []
        if not deepseek_api_key:
            errors.append("DEEPSEEK_API_KEY is required. Set it in .env file or environment variable.")
        if not proxy_api_key:
            errors.append("PROXY_API_KEY is required. Set it in .env file or environment variable.")

        try:
            server_port = int(server_port_str)
        except ValueError:
            errors.append(f"SERVER_PORT must be an integer, got: {server_port_str}")

        if log_level not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            errors.append(f"LOG_LEVEL must be one of DEBUG/INFO/WARNING/ERROR/CRITICAL, got: {log_level}")

        if errors:
            for err in errors:
                print(f"[CONFIG ERROR] {err}", file=sys.stderr)
            sys.exit(1)

        return cls(
            deepseek_api_key=deepseek_api_key,
            deepseek_base_url=deepseek_base_url,
            proxy_api_key=proxy_api_key,
            server_host=server_host,
            server_port=server_port,
            log_level=log_level,
        )


# Module-level singleton
settings = Settings.from_env()
