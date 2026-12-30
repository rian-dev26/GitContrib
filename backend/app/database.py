"""Database connection and session management."""

from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
import os
import time
import logging

logger = logging.getLogger(__name__)

# Resolve absolute path to gitcontrib.db
DEFAULT_DB_FILE = (Path(__file__).resolve().parent.parent / "gitcontrib.db").resolve()
SQLITE_URL = f"sqlite:///{DEFAULT_DB_FILE.as_posix()}"
MYSQL_LOCAL_URL = "mysql+pymysql://root:@localhost:3306/gitcontrib"

# Check environment variable first
ENV_DB_URL = os.getenv("DATABASE_URL")
_last_reconnect_attempt = 0.0
_RECONNECT_COOLDOWN_SEC = 5.0


def _try_connect(label: str, target_url: str):
    if target_url.startswith("postgresql://") and not target_url.startswith("postgresql+"):
        target_url = target_url.replace("postgresql://", "postgresql+psycopg2://", 1)

    connect_args = {"check_same_thread": False} if "sqlite" in target_url else {}
    engine_kwargs = {"connect_args": connect_args}
    if "mysql" in target_url:
        engine_kwargs.update({"pool_pre_ping": True, "pool_recycle": 3600})

    test_engine = create_engine(target_url, **engine_kwargs)
    with test_engine.connect():
        pass
    logger.info(f"Connected to database via {label} ({target_url.split('@')[-1] if '@' in target_url else target_url})")
    return test_engine, target_url


def create_db_engine():
    """Create database engine with priority to MySQL (XAMPP), falling back to SQLite."""
    candidates = []
    if ENV_DB_URL:
        candidates.append(("DATABASE_URL", ENV_DB_URL))
    candidates.append(("MySQL Local (XAMPP)", MYSQL_LOCAL_URL))

    for label, target_url in candidates:
        try:
            return _try_connect(label, target_url)
        except Exception as e:
            logger.warning(f"Failed to connect to {label} ({e}).")

    # Fallback: SQLite
    engine = create_engine(
        SQLITE_URL,
        connect_args={"check_same_thread": False},
    )
    logger.info(f"Using fallback SQLite database at {DEFAULT_DB_FILE}")
    return engine, SQLITE_URL


engine, DATABASE_URL = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _promote_to_primary_if_available():
    """If currently running on fallback SQLite (e.g. MySQL started after API), switch to MySQL once available."""
    global engine, DATABASE_URL, SessionLocal, _last_reconnect_attempt
    if DATABASE_URL != SQLITE_URL:
        return
    now = time.monotonic()
    if now - _last_reconnect_attempt < _RECONNECT_COOLDOWN_SEC:
        return
    _last_reconnect_attempt = now

    candidates = []
    if ENV_DB_URL:
        candidates.append(("DATABASE_URL", ENV_DB_URL))
    candidates.append(("MySQL Local (XAMPP)", MYSQL_LOCAL_URL))

    for label, target_url in candidates:
        if target_url == SQLITE_URL:
            continue
        try:
            new_engine, new_url = _try_connect(label, target_url)
            engine = new_engine
            DATABASE_URL = new_url
            SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
            init_db()
            logger.info("Promoted database session from SQLite fallback to primary database.")
            return
        except Exception:
            pass


def get_db() -> Session:
    """Dependency for database session."""
    _promote_to_primary_if_available()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Initialize database tables and ensure lightweight column migrations."""
    from sqlalchemy import inspect, text
    from app.models import Base

    Base.metadata.create_all(bind=engine)

    # Ensure user_id column exists on analysis_jobs & analysis_results for per-user isolation
    try:
        inspector = inspect(engine)
        for table_name in ("analysis_jobs", "analysis_results"):
            if inspector.has_table(table_name):
                cols = {c["name"] for c in inspector.get_columns(table_name)}
                if "user_id" not in cols:
                    with engine.begin() as conn:
                        conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN user_id VARCHAR(64) NULL"))
                    logger.info(f"Added user_id column to {table_name}")

        # Ensure file-category feature columns exist on commits table for ML quality classification
        if inspector.has_table("commits"):
            commit_cols = {c["name"] for c in inspector.get_columns("commits")}
            new_commit_cols = (
                "has_code_files",
                "num_code_files",
                "has_test_files",
                "num_test_files",
                "has_doc_files",
                "num_doc_files",
                "has_config_files",
                "num_config_files",
                "has_generated_files",
                "num_generated_files",
                "is_whitespace_or_comment_only",
            )
            for col_name in new_commit_cols:
                if col_name not in commit_cols:
                    with engine.begin() as conn:
                        conn.execute(text(f"ALTER TABLE commits ADD COLUMN {col_name} INTEGER DEFAULT 0"))
                    logger.info(f"Added {col_name} column to commits")
    except Exception as e:
        logger.warning(f"Column migration check skipped: {e}")
