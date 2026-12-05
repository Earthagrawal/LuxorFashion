import os
import logging
import threading
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

NEO4J_URI      = os.getenv("NEO4J_URI",      "bolt://localhost:7687")
NEO4J_USER     = os.getenv("NEO4J_USER",     "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

# ---------------------------------------------------------------------------
# Connection Pool Configuration
# ---------------------------------------------------------------------------
# The neo4j Driver object *is* the connection pool — GraphDatabase.driver()
# creates a pool of Bolt connections that sessions borrow and return.
# We tune it explicitly rather than relying on defaults.

_POOL_SIZE               = int(os.getenv("NEO4J_POOL_SIZE",    "150"))   # max concurrent conns
_CONN_LIFETIME_S         = int(os.getenv("NEO4J_CONN_TTL",   "60"))     # recycle after 60s to avoid firewall drop
_CONN_ACQUISITION_TIMEOUT= int(os.getenv("NEO4J_ACQ_TIMEOUT",   "30"))  # wait max 30 s for slot

# ---------------------------------------------------------------------------
# Thread-safe lazy singleton
# ---------------------------------------------------------------------------

_driver      = None
_driver_lock = threading.Lock()


def get_driver():
    """Return the shared Neo4j Driver (connection pool).

    Uses double-checked locking so only the first call pays the init cost;
    subsequent calls are a near-zero global read.

    Pool behaviour (configured above):
      - ``max_connection_pool_size``     — hard cap on simultaneous Bolt connections.
      - ``max_connection_lifetime``      — stale connections recycled automatically;
        eliminates the need for manual ``RETURN 1`` warmup pings.
      - ``connection_acquisition_timeout`` — raises instead of hanging forever
        when the pool is exhausted.
      - ``keep_alive``                   — sends TCP keep-alive probes so idle
        connections survive NAT/firewall timeouts (important for Aura).
    """
    global _driver
    if _driver is None:                          # fast-path: no lock after first init
        with _driver_lock:
            if _driver is None:                  # double-checked — only one thread creates
                try:
                    _driver = GraphDatabase.driver(
                        NEO4J_URI,
                        auth=(NEO4J_USER, NEO4J_PASSWORD),
                        max_connection_pool_size=_POOL_SIZE,
                        max_connection_lifetime=_CONN_LIFETIME_S,
                        connection_acquisition_timeout=_CONN_ACQUISITION_TIMEOUT,
                        keep_alive=True,         # TCP keep-alive for Aura / cloud instances
                    )
                    _driver.verify_connectivity()
                    logger.info(
                        f"[NEO4J] Driver connected: {NEO4J_URI} "
                        f"(pool_size={_POOL_SIZE}, ttl={_CONN_LIFETIME_S}s)"
                    )
                except Exception as e:
                    logger.error(f"[NEO4J] Failed to connect to {NEO4J_URI}: {e}")
                    raise
    return _driver


def health_check() -> bool:
    """Ping Neo4j and return True if reachable; resets the singleton on failure.

    Call this from a startup probe or readiness endpoint.
    """
    global _driver
    try:
        get_driver().verify_connectivity()
        return True
    except Exception as e:
        logger.warning(f"[NEO4J] Health check failed ({e}). Resetting driver singleton.")
        with _driver_lock:
            if _driver is not None:
                try:
                    _driver.close()
                except Exception:
                    pass
                _driver = None
        return False


def close_driver(driver=None):
    """Cleanly close the Neo4j driver / connection pool."""
    global _driver
    target = driver or _driver
    if target:
        target.close()
        logger.info("[NEO4J] Driver (connection pool) closed.")
        if target is _driver:
            with _driver_lock:
                _driver = None

