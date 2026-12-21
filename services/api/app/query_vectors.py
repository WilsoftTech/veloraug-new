"""Guards in front of a query's embedding: Phase 5 of docs/ai-search/.

Before a viewer's search is sent to OpenAI, it passes, in this order:

1. personal: a query that looks like an email address or a phone number
   is never sent. It is searched by title and words only.
2. short: shorter than VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH.
3. title: the query is exactly a published title or a VJ's name, so the
   exact tier already answers it. Nothing is paid for.
4. cache: the same query, from anyone, in the last 24 hours.
5. circuit: OpenAI failed 5 times in a minute, so for a minute nobody waits
   on it, then one search tries it again.
6. shared: the same query is being embedded for someone else right now, so
   this one waits for that answer instead of paying again.

Only then is OpenAI asked. Every step that doesn't ask gives no vector or a
stored one, and search answers as it would without AI.

Everything here lives in the API's memory, for one process. The cache key is
a SHA-256 of the query, so the cache holds no query text, only vectors.
Nothing here logs a query.
"""

import hashlib
import re
import threading
import time
import unicodedata
from array import array
from collections import OrderedDict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass

# How long a cached query vector is used. A model doesn't change its
# vectors, so this only bounds memory and how long a removed model lingers.
CACHE_TTL_SECONDS = 24 * 3600

# The circuit breaker: this many failures within WINDOW open it for OPEN_FOR.
BREAKER_FAILURES = 5
BREAKER_WINDOW_SECONDS = 60.0
BREAKER_OPEN_SECONDS = 60.0

# Failures that are about the request or our own budget, not the provider's
# health, don't count towards opening the circuit.
NOT_PROVIDER_FAULTS = frozenset({"invalid_input", "budget"})

# How long the names for the title bypass are kept before reading them again.
NAMES_TTL_SECONDS = 300.0


@dataclass(frozen=True)
class QueryVector:
    """A query's embedding, and what made it: only rows embedded by the same
    model at the same length can be compared with it."""

    vector: list[float]
    model: str
    dimensions: int


def as_float32(vector) -> list[float]:
    """Rounded to 32-bit floats, as OpenAI sends them, pgvector stores them
    and the cache keeps them: a cached vector equals the one first used."""
    return array("f", vector).tolist()


# --- Text ----

_SPACES = re.compile(r"\s+")
_NOT_ALNUM = re.compile(r"[\W_]+")


def normalise_query(text: str) -> str:
    """The form that is cached and embedded: compatibility characters
    unified (NFKC), case folded, spaces collapsed. "Prison  BREAK" and
    "prison break" are one query, with one vector."""
    return _SPACES.sub(" ", unicodedata.normalize("NFKC", text).casefold()).strip()


def normalise_name(text: str | None) -> str:
    """As search.py's _norm in SQL: lower case, every run of characters that
    aren't letters or digits one space."""
    if not text:
        return ""
    return _NOT_ALNUM.sub(" ", text.lower()).strip()


_VJ_PREFIX = re.compile(r"^\s*vj\s+", re.IGNORECASE)


def name_forms(title_or_vj: str | None, *, vj: bool = False) -> set[str]:
    forms = {normalise_name(title_or_vj)}
    if vj and title_or_vj:
        forms.add(normalise_name(_VJ_PREFIX.sub("", title_or_vj)))
    return {form for form in forms if form}


# --- Personal details ----

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
# Nine digits or more, allowing the spaces, dashes, dots and brackets people
# type in phone and ID numbers: "0772 123 456", "+256 (772) 123-456".
_LONG_NUMBER = re.compile(r"(?:\d[\s\-.()/]*){9,}")


def looks_personal(text: str) -> bool:
    """An email address or a long number: a phone, an ID or an account.
    Never sent to OpenAI (audit, section 8)."""
    return bool(_EMAIL.search(text) or _LONG_NUMBER.search(text))


# --- The cache ----


def cache_key(model: str, dimensions: int, query: str) -> bytes:
    """A SHA-256, so the cache holds no viewer's text."""
    return hashlib.sha256(f"{model}\0{dimensions}\0{query}".encode()).digest()


class QueryCache:
    """Least recently used, with an age limit, safe across threads. Size 0
    keeps nothing."""

    def __init__(
        self,
        size: int,
        *,
        ttl_seconds: float = CACHE_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.size = size
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        # Vectors are kept packed, 4 bytes a number: 6 KB at 1,536
        # dimensions, against about 48 KB as a list of Python floats.
        self._items: OrderedDict[bytes, tuple[float, str, int, array]] = OrderedDict()

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def get(self, key: bytes) -> QueryVector | None:
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            stored_at, model, dimensions, packed = item
            if self._clock() - stored_at > self.ttl_seconds:
                del self._items[key]
                return None
            self._items.move_to_end(key)
        return QueryVector(packed.tolist(), model, dimensions)

    def put(self, key: bytes, vector: QueryVector) -> None:
        if self.size <= 0:
            return
        with self._lock:
            self._items[key] = (
                self._clock(),
                vector.model,
                vector.dimensions,
                array("f", vector.vector),
            )
            self._items.move_to_end(key)
            while len(self._items) > self.size:
                self._items.popitem(last=False)


# --- The circuit breaker ----


class CircuitBreaker:
    """Closed: requests go through, and failures are counted. After
    BREAKER_FAILURES within BREAKER_WINDOW it opens: nothing goes through
    for BREAKER_OPEN. Then it is half open: one request is let through. If
    it works the circuit closes; if it fails it opens again.

    So during an outage viewers wait for OpenAI's timeout a handful of times
    a minute, not on every search."""

    def __init__(
        self,
        *,
        failures: int = BREAKER_FAILURES,
        window_seconds: float = BREAKER_WINDOW_SECONDS,
        open_seconds: float = BREAKER_OPEN_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        on_change: Callable[[str], None] | None = None,
    ) -> None:
        # Told "opened" or "closed" when the circuit does so, outside the
        # lock: Phase 7 logs these as events.
        self.on_change = on_change
        self.failures = failures
        self.window_seconds = window_seconds
        self.open_seconds = open_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._recent: deque[float] = deque()
        self._open_until: float | None = None
        self._trial = False

    @property
    def state(self) -> str:
        with self._lock:
            if self._open_until is None:
                return "closed"
            return "open" if self._clock() < self._open_until else "half_open"

    def allow(self) -> bool:
        """Whether a request may go now. In half open, only the first caller
        gets True, until it reports back."""
        with self._lock:
            if self._open_until is None:
                return True
            if self._clock() < self._open_until or self._trial:
                return False
            self._trial = True
            return True

    def success(self) -> None:
        with self._lock:
            closed = self._open_until is not None
            self._recent.clear()
            self._open_until = None
            self._trial = False
        if closed:
            self._notify("closed")

    def _notify(self, change: str) -> None:
        if self.on_change is not None:
            self.on_change(change)

    def release(self) -> None:
        """A request ended without telling anything about the provider (our
        own budget refused it, say). A half-open trial is handed back, so the
        next request can try; nothing else changes."""
        with self._lock:
            self._trial = False

    def failure(self) -> None:
        opened = False
        with self._lock:
            now = self._clock()
            if self._trial or self._open_until is not None:
                # The half-open trial failed, or a request sent before the
                # circuit opened: open (again) from now. Only a failed trial
                # is news; the circuit was already open otherwise.
                opened = self._trial
                self._open_until = now + self.open_seconds
                self._trial = False
            else:
                self._recent.append(now)
                while self._recent and now - self._recent[0] > self.window_seconds:
                    self._recent.popleft()
                if len(self._recent) >= self.failures:
                    self._open_until = now + self.open_seconds
                    self._recent.clear()
                    opened = True
        if opened:
            self._notify("opened")


# --- Identical requests at the same time ----


class _Call:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.result: QueryVector | None = None


class InFlight:
    """When the same query is already being embedded, later callers wait for
    that one answer instead of sending their own. They get None if it fails
    or takes longer than `wait_seconds`, and are never sent themselves."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._calls: dict[bytes, _Call] = {}

    def __len__(self) -> int:
        with self._lock:
            return len(self._calls)

    def join(self, key: bytes) -> tuple[_Call, bool]:
        """The call for `key`, and whether this caller leads it (and so must
        finish it)."""
        with self._lock:
            call = self._calls.get(key)
            if call is not None:
                return call, False
            call = self._calls[key] = _Call()
            return call, True

    def finish(self, key: bytes, call: _Call, result: QueryVector | None) -> None:
        call.result = result
        with self._lock:
            if self._calls.get(key) is call:
                del self._calls[key]
        call.done.set()


# --- Names, for the title bypass ----


class NameBook:
    """Every published title and VJ name, normalised, read again every
    NAMES_TTL. A query that is exactly one of them needs no embedding.

    A stale book costs at most an extra embedding, or one search without
    AI's extra results: never a wrong or hidden title, because what is shown
    is decided by the database, not by this."""

    def __init__(
        self,
        load: Callable[[], Iterable[str]],
        *,
        ttl_seconds: float = NAMES_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._load = load
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._names: frozenset[str] = frozenset()
        self._loaded_at: float | None = None

    def __contains__(self, query: str) -> bool:
        return normalise_name(query) in self._current()

    def _current(self) -> frozenset[str]:
        with self._lock:
            fresh = (
                self._loaded_at is not None
                and self._clock() - self._loaded_at < self.ttl_seconds
            )
            if fresh:
                return self._names
            # Marked loaded first, so a failing database is asked once per
            # TTL, not on every search.
            self._loaded_at = self._clock()
        try:
            names = frozenset(self._load())
        except Exception:  # The bypass is an optimisation; search goes on.
            return self._names
        with self._lock:
            self._names = names
        return names
