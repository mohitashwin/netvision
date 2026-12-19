"""Application settings.

Loads .env into the process environment early so that libraries which read
os.environ directly (notably psycopg looking up NV_PG_LIB_DIR / PATH) see it
before any database import happens.
"""

from __future__ import annotations

import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root = backend/app/core/../../..
_REPO_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(_REPO_ROOT / ".env")

# Smart App Control on this Windows host blocks the unsigned psycopg binary
# extension. The pure-Python psycopg implementation finds libpq via PATH, so we
# expose the (opt-in) NV_PG_LIB_DIR directory. Linux containers never set this.
_pg_lib_dir = os.environ.get("NV_PG_LIB_DIR", "").strip()
if _pg_lib_dir and sys.platform == "win32":
    if _pg_lib_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = _pg_lib_dir + os.pathsep + os.environ.get("PATH", "")

# psycopg's async mode requires selector-based socket readiness; the Windows
# default ProactorEventLoop cannot provide it. Set once at import so CLI entry
# points, tests and uvicorn all get a compatible loop. The policy is deprecated
# in 3.15 / removed in 3.16 — revisit with loop_factory when upgrading.
if sys.platform == "win32":
    import asyncio
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

_NAME_RE = re.compile(r"^[a-z_][a-z0-9_]*$")


class Settings(BaseSettings):
    """Environment-driven configuration (NV_ prefix)."""

    model_config = SettingsConfigDict(env_prefix="NV_", extra="ignore")

    environment: str = Field(default="development")
    log_level: str = Field(default="INFO")

    db_host: str = Field(default="127.0.0.1")
    db_port: int = Field(default=5433)
    db_name: str = Field(default="netvision")
    db_user: str = Field(default="netvision_app")
    db_password: str = Field(default="")

    # Separate migration role: only Alembic uses these credentials.
    migration_db_user: str = Field(default="netvision_migrator")
    migration_db_password: str = Field(default="")

    seed_demo_users: bool = Field(default=False)
    demo_user_password: str = Field(default="")

    # --- Security (Phase 3) ---
    jwt_secret: str = Field(default="")
    jwt_issuer: str = Field(default="netvision-backend")
    jwt_audience: str = Field(default="netvision-api")
    access_token_minutes: int = Field(default=30)
    refresh_token_days: int = Field(default=7)
    cookie_secure: bool = Field(default=False)
    cors_origins: str = Field(default="http://localhost:5174")
    login_max_attempts: int = Field(default=5)
    login_window_minutes: int = Field(default=15)
    login_cooldown_minutes: int = Field(default=15)
    min_password_length: int = Field(default=12)
    # In production /metrics stays hidden unless explicitly published.
    metrics_public: bool = Field(default=False)

    # --- Telemetry (Phase 5) ---
    # Fixed sampling interval for synthetic telemetry (seconds).
    telemetry_interval_seconds: int = Field(default=60)
    # Raw samples older than this many days are eligible for retention/rollup.
    telemetry_retention_days: int = Field(default=7)

    # --- Observability & scheduler (Phase 8) ---
    # HTTP bind address for `python -m app.main` (containers use 0.0.0.0).
    bind_host: str = Field(default="127.0.0.1")
    bind_port: int = Field(default=8001)
    # Background alert-evaluation ticker: OFF by default so tests and ad-hoc
    # runs never race the in-process generate path. Also settable via the
    # alias SIMULATION_SCHEDULER_ENABLED (translated above).
    scheduler_enabled: bool = Field(default=False)
    scheduler_interval_seconds: int = Field(default=60)

    @field_validator("db_port", "bind_port")
    @classmethod
    def _port_range(cls, v: int) -> int:
        if not 1 <= v <= 65535:
            raise ValueError("port must be between 1 and 65535")
        return v

    @field_validator("db_name", "db_user", "migration_db_user")
    @classmethod
    def _ident(cls, v: str) -> str:
        if not _NAME_RE.match(v):
            raise ValueError("must match ^[a-z_][a-z0-9_]*$")
        return v

    @field_validator("environment")
    @classmethod
    def _env_known(cls, v: str) -> str:
        if v not in {"development", "test", "production"}:
            raise ValueError("environment must be development|test|production")
        return v

    @field_validator(
        "access_token_minutes",
        "refresh_token_days",
        "login_max_attempts",
        "login_window_minutes",
        "login_cooldown_minutes",
        "telemetry_interval_seconds",
        "telemetry_retention_days",
        "scheduler_interval_seconds",
    )
    @classmethod
    def _positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError("must be >= 1")
        return v

    @field_validator("min_password_length")
    @classmethod
    def _min_pw(cls, v: int) -> int:
        if v < 8:
            raise ValueError("min_password_length must be >= 8")
        return v

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def metrics_exposed(self) -> bool:
        return self.environment != "production" or self.metrics_public

    def validate_security(self) -> None:
        """Fail fast at startup when the JWT configuration is unusable."""
        if len(self.jwt_secret) < 32:
            raise RuntimeError(
                "NV_JWT_SECRET must be set to at least 32 characters "
                '(generate with: python -c "import secrets; print(secrets.token_hex(32))")'
            )
        if self.jwt_secret.lower().startswith(("changeme", "change_me", "placeholder")):
            raise RuntimeError("NV_JWT_SECRET is a placeholder value; generate a random secret")

    @property
    def database_url(self) -> str:
        return self._url(self.db_user, self.db_password)

    @property
    def migration_database_url(self) -> str:
        return self._url(self.migration_db_user, self.migration_db_password)

    def _url(self, user: str, password: str) -> str:
        return (
            f"postgresql+psycopg://{quote_plus(user)}:{quote_plus(password)}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


def _as_bool(value: str) -> bool:
    """Explicit boolean parsing for the SIMULATION_SCHEDULER_ENABLED alias."""
    lowered = value.strip().lower()
    if lowered in ("1", "true", "yes", "on"):
        return True
    if lowered in ("0", "false", "no", "off", ""):
        return False
    raise ValueError(f"invalid boolean value for scheduler flag: {value!r}")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    # Phase 8 alias: the brief's SIMULATION_SCHEDULER_ENABLED enables the
    # scheduler when the canonical NV_SCHEDULER_ENABLED is not set (an
    # explicit NV_ value always wins). Passed as an init kwarg so the
    # environment itself is never mutated.
    alias = os.environ.get("SIMULATION_SCHEDULER_ENABLED")
    if alias is not None and "NV_SCHEDULER_ENABLED" not in os.environ:
        return Settings(scheduler_enabled=_as_bool(alias))
    return Settings()


def reset_settings_cache() -> None:
    """Test helper: clear the cached settings after env changes."""
    get_settings.cache_clear()
