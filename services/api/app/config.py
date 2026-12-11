import re
from email.utils import parseaddr
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The most dimensions each known embedding model makes. OpenAI's embeddings
# guide, read 10 December 2026.
MODEL_DIMENSIONS = {
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
}


class Settings(BaseSettings):
    """Typed settings, read from VELORAUG_* environment variables.

    A .env file is not loaded, because no env_file is configured here. Under
    Docker Compose, Compose passes the file's values as environment variables.
    """

    # An empty variable, such as KEY="" in a Compose env file, counts as unset.
    # Errors never quote a value, because the database URL holds a password.
    model_config = SettingsConfigDict(
        env_prefix="VELORAUG_", env_ignore_empty=True, hide_input_in_errors=True
    )

    environment: Literal["development", "production"] = "development"
    allowed_origins: list[str] = ["http://localhost:8765"]

    # Sign-in. None of these is secret. All three are needed together.
    neon_auth_url: str | None = None
    api_resource: str | None = None
    neon_auth_client_ids: list[str] = []

    # Secret. The pooled connection as veloraug_app. SecretStr keeps it out of
    # reprs, logs and error messages.
    database_url: SecretStr | None = None

    # Secret. veloraug_editor's pooled connection string, for the admin
    # routes, Step 9C. Without it, they answer 503.
    editor_database_url: SecretStr | None = None

    # Secret. TMDB's read access token, for refreshing movie details. Without
    # it, the catalogue serves the details it already has.
    tmdb_read_access_token: SecretStr | None = None

    # Playback, Step 8B. Both or neither. The key is secret, and shared with
    # the Worker in services/media_gateway/. The gateway's address isn't.
    playback_signing_key: SecretStr | None = None
    media_gateway_url: str | None = None

    # Account deletion from the app. Off until the owner has approved the
    # deletion and retention rules and the identity provider can delete a
    # sign-in account: see docs/viewer-app-upgrade.md. Even
    # on, it needs an identity deleter, which this build doesn't have yet.
    account_deletion_enabled: bool = False

    # Passes, Step 10B. Off: any signed-in viewer may watch, as before. On:
    # viewers who aren't admins need a running pass.
    passes_required: bool = False

    # Pesapal, Step 10B. The keys are secret. All four, or none; without
    # them, buying a pass answers 503. The public API address is where
    # Pesapal sends the viewer back, to /api/v1/passes/return.
    pesapal_consumer_key: SecretStr | None = None
    pesapal_consumer_secret: SecretStr | None = None
    pesapal_ipn_id: str | None = None
    pesapal_environment: Literal["sandbox", "live"] = "sandbox"
    # A payment still started or pending this long after it began is
    # settled: Pesapal is asked, and if it wasn't paid it is given up on
    # ("expired"). Paid later after all, it is still honoured.
    payment_timeout_minutes: int = Field(default=60, ge=5, le=1440)
    public_api_url: str | None = None
    payment_queue_path: Path | None = None

    # Gift vouchers' emails, sent with Resend. The key is secret. All three,
    # or none; without them, vouchers are still made and redeemed in the
    # app, and their emails wait until email is set up. The From address
    # must be on a domain verified with Resend, such as
    # "VeloraUG <noreply@veloraug.com>". The app's address is where the
    # email's button goes: https://app.veloraug.com.
    resend_api_key: SecretStr | None = None
    email_from: str | None = None
    public_app_url: str | None = None

    # AI search, docs/ai-search/. Off: search works exactly as before, and
    # nothing is sent to OpenAI. The indexer can be turned on first, so the
    # catalogue's embeddings exist before search uses them. Either needs the
    # key, which is secret and stays on the server.
    semantic_search_enabled: bool = False
    semantic_search_indexer_enabled: bool = False
    semantic_search_mode: Literal["lexical", "semantic", "hybrid"] = "hybrid"
    # Shorter queries are searched by title and VJ name only.
    semantic_search_min_length: int = Field(default=4, ge=2, le=80)
    # How alike, by cosine similarity from 0 to 1, a title's embedding and
    # the query's must be for the title to be found by meaning. A first
    # guess: Phase 10 measures it on real queries.
    semantic_search_min_similarity: float = Field(default=0.25, ge=0, le=1)
    # Query embeddings kept in memory. 0 turns the cache off.
    semantic_search_cache_size: int = Field(default=2000, ge=0, le=50_000)
    openai_api_key: SecretStr | None = None
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimensions: int = Field(default=1536, ge=64, le=3072)
    embedding_batch_size: int = Field(default=32, ge=1, le=256)
    # A viewer waits for a query's embedding, so it gets one short try and
    # then plain search. The indexer can wait longer, and retry.
    embedding_query_timeout_seconds: float = Field(default=1.5, ge=0.2, le=10)
    embedding_index_timeout_seconds: float = Field(default=10, ge=1, le=60)
    embedding_max_retries: int = Field(default=2, ge=0, le=5)
    # How often the indexer looks for new or changed titles. Each look is
    # one small query; only new or changed text is sent to OpenAI.
    semantic_search_index_interval_seconds: int = Field(default=300, ge=60, le=86_400)
    # Hard limits on what the app spends with OpenAI, and the price it
    # counts with: USD per million input tokens, checked 10 December 2026.
    ai_daily_budget_usd: float = Field(default=0.25, ge=0, le=100)
    ai_monthly_budget_usd: float = Field(default=5.00, ge=0, le=1000)
    openai_price_per_mtok_usd: float = Field(default=0.02, gt=0, le=10)

    @field_validator("pesapal_ipn_id")
    @classmethod
    def require_ipn_id(cls, ipn_id: str | None) -> str | None:
        if ipn_id is not None and not re.fullmatch(r"[0-9A-Za-z-]{8,64}", ipn_id):
            raise ValueError(
                "pesapal_ipn_id must be the ID register-ipn printed, such as "
                "a1b2c3d4-..."
            )
        return ipn_id

    @field_validator("public_api_url")
    @classmethod
    def require_api_origin(cls, url: str | None) -> str | None:
        if url is None:
            return None
        parts = urlsplit(url)
        loopback = parts.hostname in ("127.0.0.1", "localhost")
        if (
            not parts.hostname
            or parts.scheme not in ("http", "https")
            or (parts.scheme == "http" and not loopback)
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
            or parts.username
        ):
            raise ValueError(
                "public_api_url must look like https://host, with no path. "
                "Plain http is allowed for 127.0.0.1 and localhost only"
            )
        return url.rstrip("/")

    @field_validator("allowed_origins")
    @classmethod
    def require_exact_origins(cls, origins: list[str]) -> list[str]:
        # Browsers send an origin as scheme://host[:port]. Anything else, such
        # as a trailing slash, would never match. Wildcards are not allowed.
        for origin in origins:
            parts = urlsplit(origin)
            is_exact = (
                parts.scheme in ("http", "https")
                and parts.hostname
                and re.fullmatch(r"[a-zA-Z0-9.\-:\[\]]+", parts.netloc)
                and parts.port != 0
                and origin == f"{parts.scheme}://{parts.netloc}"
                and not (parts.path or parts.query or parts.fragment)
            )
            if not is_exact:
                raise ValueError(
                    f"{origin!r} must look like http://host:port, with no "
                    "wildcard or path"
                )
        return origins

    @field_validator("neon_auth_url")
    @classmethod
    def require_https_issuer(cls, url: str | None) -> str | None:
        # Tokens are checked for an exact issuer match, so a trailing slash or
        # a missing path would refuse every real token.
        if url is None:
            return None
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or not parts.netloc
            or url.endswith("/")
            or parts.query
            or parts.fragment
        ):
            raise ValueError(
                "neon_auth_url must be the exact https Auth URL from the Neon "
                "Console, with no trailing slash"
            )
        return url

    @field_validator("api_resource")
    @classmethod
    def require_resource(cls, resource: str | None) -> str | None:
        if resource is not None and not resource.strip():
            raise ValueError("api_resource can't be empty")
        return resource

    @field_validator("neon_auth_client_ids")
    @classmethod
    def require_client_ids(cls, client_ids: list[str]) -> list[str]:
        if any(not client_id.strip() for client_id in client_ids):
            raise ValueError("neon_auth_client_ids can't contain an empty ID")
        return client_ids

    @field_validator("database_url")
    @classmethod
    def require_app_role(cls, url: SecretStr | None) -> SecretStr | None:
        # The messages never quote the value: it holds a password.
        if url is None:
            return None
        parts = urlsplit(url.get_secret_value())
        if parts.scheme not in ("postgresql", "postgres") or not parts.hostname:
            raise ValueError("database_url must be a postgresql:// connection string")
        if unquote(parts.username or "") != "veloraug_app":
            raise ValueError(
                "database_url must use the veloraug_app role. The owner role "
                "bypasses row-level security"
            )
        return url

    @field_validator("editor_database_url")
    @classmethod
    def require_editor_role(cls, url: SecretStr | None) -> SecretStr | None:
        # The messages never quote the value: it holds a password.
        if url is None:
            return None
        parts = urlsplit(url.get_secret_value())
        if parts.scheme not in ("postgresql", "postgres") or not parts.hostname:
            raise ValueError(
                "editor_database_url must be a postgresql:// connection string"
            )
        if unquote(parts.username or "") != "veloraug_editor":
            raise ValueError("editor_database_url must use the veloraug_editor role")
        return url

    @field_validator("tmdb_read_access_token")
    @classmethod
    def require_token(cls, token: SecretStr | None) -> SecretStr | None:
        # The message never quotes the value.
        if token is not None and not token.get_secret_value().strip():
            raise ValueError("tmdb_read_access_token can't be blank")
        return token

    @field_validator("playback_signing_key")
    @classmethod
    def require_long_key(cls, key: SecretStr | None) -> SecretStr | None:
        # The message never quotes the value.
        if key is not None and len(key.get_secret_value().strip()) < 32:
            raise ValueError(
                "playback_signing_key must be at least 32 characters. Make one "
                'with: python -c "import secrets; print(secrets.token_urlsafe(32))"'
            )
        return key

    @field_validator("media_gateway_url")
    @classmethod
    def require_gateway_origin(cls, url: str | None) -> str | None:
        if url is None:
            return None
        parts = urlsplit(url)
        loopback = parts.hostname in ("127.0.0.1", "localhost")
        if (
            not parts.hostname
            or parts.scheme not in ("http", "https")
            or (parts.scheme == "http" and not loopback)
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
            or parts.username
        ):
            raise ValueError(
                "media_gateway_url must look like https://host, with no path. "
                "Plain http is allowed for 127.0.0.1 and localhost only"
            )
        return url.rstrip("/")

    @property
    def playback_configured(self) -> bool:
        return (
            self.playback_signing_key is not None and self.media_gateway_url is not None
        )

    @property
    def pesapal_configured(self) -> bool:
        return (
            self.pesapal_consumer_key is not None
            and self.pesapal_consumer_secret is not None
            and self.pesapal_ipn_id is not None
            and self.public_api_url is not None
        )

    @field_validator("email_from")
    @classmethod
    def require_from_address(cls, sender: str | None) -> str | None:
        # An address, or a name and an address in angle brackets: one line.
        if sender is None:
            return None
        sender = sender.strip()
        _, address = parseaddr(sender)
        name = sender[: sender.find("<")].strip() if "<" in sender else ""
        written = f"{name} <{address}>" if name else address
        if (
            "\r" in sender
            or "\n" in sender
            or not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[A-Za-z]{2,}", address)
            or sender != written
        ):
            raise ValueError('email_from must be an address, or "Name <address>"')
        return sender

    @field_validator("public_app_url")
    @classmethod
    def require_app_origin(cls, url: str | None) -> str | None:
        if url is None:
            return None
        parts = urlsplit(url)
        local = parts.hostname in ("127.0.0.1", "localhost")
        if (
            not parts.hostname
            or (parts.scheme != "https" and not (local and parts.scheme == "http"))
            or parts.path.strip("/")
            or parts.query
            or parts.fragment
            or parts.username
        ):
            raise ValueError(
                "public_app_url must look like https://host, with no path. "
                "Plain http is allowed for 127.0.0.1 and localhost only"
            )
        return url.rstrip("/")

    @property
    def email_configured(self) -> bool:
        return (
            self.resend_api_key is not None
            and self.email_from is not None
            and self.public_app_url is not None
        )

    @field_validator("openai_api_key")
    @classmethod
    def require_openai_key(cls, key: SecretStr | None) -> SecretStr | None:
        # The message never quotes the value.
        if key is not None and not key.get_secret_value().strip():
            raise ValueError("openai_api_key can't be blank")
        return key

    @field_validator("openai_embedding_model")
    @classmethod
    def require_model_name(cls, model: str) -> str:
        if not re.fullmatch(r"[a-z0-9][a-z0-9.\-]{0,63}", model):
            raise ValueError(
                "openai_embedding_model must be a model name, such as "
                "text-embedding-3-small"
            )
        return model

    @property
    def embeddings_configured(self) -> bool:
        return self.openai_api_key is not None

    @property
    def embeddings_needed(self) -> bool:
        """Whether anything switched on asks OpenAI. Lexical search with the
        indexer off never does, so it needs no key."""
        return self.semantic_search_indexer_enabled or (
            self.semantic_search_enabled and self.semantic_search_mode != "lexical"
        )

    @property
    def sign_in_configured(self) -> bool:
        return bool(
            self.neon_auth_url and self.api_resource and self.neon_auth_client_ids
        )

    @model_validator(mode="after")
    def require_complete_sign_in(self) -> "Settings":
        given = [
            self.neon_auth_url is not None,
            self.api_resource is not None,
            bool(self.neon_auth_client_ids),
        ]
        if any(given) and not all(given):
            raise ValueError(
                "Set VELORAUG_NEON_AUTH_URL, VELORAUG_API_RESOURCE and "
                "VELORAUG_NEON_AUTH_CLIENT_IDS together, or none of them"
            )
        if self.environment == "production" and not self.sign_in_configured:
            raise ValueError("Production needs the sign-in settings")
        if self.environment == "production" and self.database_url is None:
            raise ValueError("Production needs VELORAUG_DATABASE_URL")
        if (self.playback_signing_key is None) != (self.media_gateway_url is None):
            raise ValueError(
                "Set VELORAUG_PLAYBACK_SIGNING_KEY and VELORAUG_MEDIA_GATEWAY_URL "
                "together, or neither"
            )
        # The keys come first: register-ipn needs only them, and prints the
        # IPN ID. Buying a pass needs all four.
        if (self.pesapal_consumer_key is None) != (
            self.pesapal_consumer_secret is None
        ):
            raise ValueError(
                "Set VELORAUG_PESAPAL_CONSUMER_KEY and "
                "VELORAUG_PESAPAL_CONSUMER_SECRET together, or neither"
            )
        if self.pesapal_ipn_id is not None and self.pesapal_consumer_key is None:
            raise ValueError("VELORAUG_PESAPAL_IPN_ID needs the Pesapal keys too")
        if self.environment == "production" and not self.playback_configured:
            raise ValueError(
                "Production needs VELORAUG_PLAYBACK_SIGNING_KEY and "
                "VELORAUG_MEDIA_GATEWAY_URL"
            )
        if (
            self.environment == "production"
            and "passes_required" not in self.model_fields_set
        ):
            raise ValueError(
                "Production needs an explicit VELORAUG_PASSES_REQUIRED setting"
            )
        if self.embeddings_needed and not self.embeddings_configured:
            raise ValueError(
                "AI search needs VELORAUG_OPENAI_API_KEY. Set it, turn "
                "VELORAUG_SEMANTIC_SEARCH_ENABLED and "
                "VELORAUG_SEMANTIC_SEARCH_INDEXER_ENABLED off, or set "
                "VELORAUG_SEMANTIC_SEARCH_MODE to lexical"
            )
        limit = MODEL_DIMENSIONS.get(self.openai_embedding_model)
        if limit is not None and self.openai_embedding_dimensions > limit:
            raise ValueError(
                f"{self.openai_embedding_model} makes at most {limit} "
                "dimensions: lower VELORAUG_OPENAI_EMBEDDING_DIMENSIONS"
            )
        if self.ai_daily_budget_usd > self.ai_monthly_budget_usd:
            raise ValueError(
                "VELORAUG_AI_DAILY_BUDGET_USD can't be more than "
                "VELORAUG_AI_MONTHLY_BUDGET_USD"
            )
        return self
