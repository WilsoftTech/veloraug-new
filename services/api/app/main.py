import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import audit, request_ids
from app.account import IdentityDeleter
from app.account_routes import router as account_router
from app.admin import router as admin_router
from app.admin_billing import router as billing_router
from app.admin_media import router as admin_media_router
from app.ai_budget import make_ledger
from app.auth import TokenVerifier
from app.catalogue import Refresher
from app.config import Settings
from app.db import Database, DatabaseUnavailable
from app.device_routes import router as device_router
from app.embeddings import EmbeddingProvider, UsageCounter, make_provider
from app.mailer import Mailer
from app.pass_routes import _check_by_tracking
from app.pass_routes import router as pass_router
from app.payment_queue import PaymentQueue
from app.pesapal import PesapalClient
from app.playback import Granter
from app.ratelimit import RateLimiter
from app.request_budget import RequestBudget
from app.routes import router
from app.search import Searcher, read_names
from app.search_index import Indexer
from app.settings_routes import router as settings_router
from app.tmdb import TmdbClient
from app.viewer_routes import router as viewer_router
from app.voucher_routes import admin_router as voucher_admin_router
from app.voucher_routes import router as voucher_router

logger = logging.getLogger("veloraug.db")
catalogue_logger = logging.getLogger("veloraug.catalogue")


def _names_reader(database: Database):
    """Published titles and VJ names, for search's title bypass. Read as
    the API's role: published only."""

    def read() -> set[str]:
        with database.anonymous() as conn:
            return read_names(conn)

    return read


def create_app(
    settings: Settings | None = None,
    token_verifier: TokenVerifier | None = None,
    database: Database | None = None,
    refresher: Refresher | None = None,
    granter: Granter | None = None,
    editor_database: Database | None = None,
    tmdb: TmdbClient | None = None,
    pesapal: PesapalClient | None = None,
    rate_limiter: RateLimiter | None = None,
    identity_deleter: IdentityDeleter | None = None,
    mailer: Mailer | None = None,
    embeddings: EmbeddingProvider | None = None,
) -> FastAPI:
    """Build the application. Tests pass their own settings, verifier,
    databases, TMDB refresher and client, playback granter, Pesapal and
    embedding provider."""
    settings = settings or Settings()
    audit.configure_logging()
    if pesapal is None and settings.pesapal_configured:
        pesapal = PesapalClient(
            settings.pesapal_consumer_key.get_secret_value(),
            settings.pesapal_consumer_secret.get_secret_value(),
            environment=settings.pesapal_environment,
            status_cooldown=2 if settings.payment_queue_path is not None else 0,
        )
    if mailer is None and settings.email_configured:
        mailer = Mailer(settings.resend_api_key.get_secret_value(), settings.email_from)
    if editor_database is None and settings.editor_database_url is not None:
        editor_database = Database(
            settings.editor_database_url.get_secret_value(), max_size=2
        )
    if tmdb is None and settings.tmdb_read_access_token is not None:
        # The admin routes' own client, for searches, separate from the
        # refresher's.
        tmdb = TmdbClient(settings.tmdb_read_access_token.get_secret_value())
    if granter is None and settings.playback_configured:
        granter = Granter(
            key=settings.playback_signing_key.get_secret_value().encode(),
            gateway_url=settings.media_gateway_url,
        )
    if token_verifier is None and settings.sign_in_configured:
        token_verifier = TokenVerifier(
            issuer=settings.neon_auth_url,
            audience=settings.api_resource,
            client_ids=settings.neon_auth_client_ids,
        )
    if database is None and settings.database_url is not None:
        database = Database(settings.database_url.get_secret_value())
    if (
        refresher is None
        and database is not None
        and settings.tmdb_read_access_token is not None
    ):
        refresher = Refresher(
            database, TmdbClient(settings.tmdb_read_access_token.get_secret_value())
        )

    # AI search, docs/ai-search/. The indexer (03-embedding-pipeline.md) is
    # off unless VELORAUG_SEMANTIC_SEARCH_INDEXER_ENABLED; hybrid search
    # (04-hybrid-search.md) unless VELORAUG_SEMANTIC_SEARCH_ENABLED. Both
    # share one provider, made only when one of them asks OpenAI.
    usage = UsageCounter(settings.openai_price_per_mtok_usd)
    # Every request to OpenAI is reserved against the budget first
    # (06-budget.md). Without a database nothing can be reserved, so no
    # provider is made: AI search stays off.
    ledger = make_ledger(settings, database, also=usage) if database else None
    if settings.embeddings_needed and ledger is not None:
        embeddings = embeddings or make_provider(settings, ledger)
    indexer = None
    if settings.semantic_search_indexer_enabled and database is not None:
        if embeddings is not None:
            indexer = Indexer(
                database,
                embeddings,
                batch_size=settings.embedding_batch_size,
                interval_seconds=settings.semantic_search_index_interval_seconds,
                price_per_mtok_usd=settings.openai_price_per_mtok_usd,
            )

    searcher = None
    if settings.semantic_search_enabled:
        searcher = Searcher(
            embeddings if settings.semantic_search_mode != "lexical" else None,
            mode=settings.semantic_search_mode,
            min_length=settings.semantic_search_min_length,
            min_similarity=settings.semantic_search_min_similarity,
            cache_size=settings.semantic_search_cache_size,
            names=_names_reader(database) if database is not None else None,
            # A search waiting on someone else's identical query waits no
            # longer than its own request to OpenAI would have.
            shared_wait_seconds=settings.embedding_query_timeout_seconds + 0.5,
        )

    queue = None
    if (
        settings.payment_queue_path is not None
        and database is not None
        and pesapal is not None
    ):
        queue = PaymentQueue(
            settings.payment_queue_path,
            lambda tracking_id: (
                _check_by_tracking(database, pesapal, tracking_id, notified=True)
                is not None
            ),
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if database is not None:
            database.open()
        if editor_database is not None:
            editor_database.open()
        if database is not None and refresher is None:
            catalogue_logger.warning(
                "VELORAUG_TMDB_READ_ACCESS_TOKEN isn't set: the catalogue serves "
                "the details it has, and none are refreshed"
            )
        if queue is not None:
            queue.thread.start()
        if indexer is not None:
            indexer.start()
        try:
            yield
        finally:
            if indexer is not None:
                indexer.close()
            if queue is not None:
                queue.close()
            if refresher is not None:
                refresher.close()
            if tmdb is not None:
                tmdb.close()
            if pesapal is not None:
                pesapal.close()
            if mailer is not None:
                mailer.close()
            if database is not None:
                database.close()
            if editor_database is not None:
                editor_database.close()

    # Production has no documentation pages: decision 7 of
    # docs/step-11a-pilot-deployment-plan.md. Development keeps them.
    production = settings.environment == "production"
    app = FastAPI(
        title="VeloraUG API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
        openapi_url=None if production else "/openapi.json",
    )
    app.state.settings = settings
    app.state.payment_queue = queue
    # None unless the indexer is switched on. ai_usage counts what it spends
    # in this process; the budget that enforces limits is Phase 6.
    app.state.search_indexer = indexer
    app.state.ai_usage = usage
    # The shared budget, in ai_usage_days. None without a database.
    app.state.ai_budget = ledger
    # None while VELORAUG_SEMANTIC_SEARCH_ENABLED is off: search is then
    # viewer.list_editions, as before AI search.
    app.state.searcher = searcher
    # None when sign-in or the database isn't configured. Only development
    # allows that, and the routes that need them answer 503.
    app.state.token_verifier = token_verifier
    app.state.database = database
    # None without a database or a TMDB token. The catalogue still works,
    # without refreshing.
    app.state.refresher = refresher
    # None without the playback settings. Granting a viewing answers 503.
    app.state.granter = granter
    # None without the editor's settings. The admin routes answer 503.
    app.state.editor_database = editor_database
    # None without a TMDB token. TMDB searches answer 503.
    app.state.tmdb = tmdb
    # None without the Pesapal settings. Buying a pass answers 503.
    app.state.pesapal = pesapal
    # None without the email settings. Vouchers are still made and redeemed;
    # their emails wait.
    app.state.mailer = mailer
    # Per account: checkouts, payment checks, devices and playback.
    app.state.rate_limiter = rate_limiter or RateLimiter()
    # None: no identity provider can delete a sign-in account yet, so
    # deleting an account from the app answers 503 whatever the settings.
    app.state.identity_deleter = identity_deleter
    if settings.passes_required and pesapal is None:
        logger.warning(
            "VELORAUG_PASSES_REQUIRED is on, but Pesapal isn't set up: "
            "viewers without a pass can't buy one"
        )
    app.add_middleware(RequestBudget)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        # No cookies are used: the app sends its token in a header.
        allow_credentials=False,
        allow_methods=["GET", "PATCH", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Velora-Device"],
        # So the web app can read it, to quote it in a problem report.
        expose_headers=[request_ids.HEADER],
    )
    # Outermost, so every answer, even CORS's and errors, carries the ID.
    app.add_middleware(request_ids.RequestIds)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault(
            "Content-Security-Policy", "frame-ancestors 'none'; object-src 'none'"
        )
        if request.url.path != "/api/v1/passes/return":
            response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    @app.exception_handler(DatabaseUnavailable)
    def database_unavailable(request: Request, error: DatabaseUnavailable):
        logger.warning("Database unavailable: %s", error)
        return JSONResponse(
            status_code=503,
            content={"detail": "The service is busy. Try again shortly."},
        )

    app.include_router(router)
    app.include_router(viewer_router)
    app.include_router(admin_router)
    app.include_router(pass_router)
    app.include_router(device_router)
    app.include_router(billing_router)
    app.include_router(account_router)
    app.include_router(settings_router)
    app.include_router(voucher_admin_router)
    app.include_router(voucher_router)
    app.include_router(admin_media_router)
    return app
