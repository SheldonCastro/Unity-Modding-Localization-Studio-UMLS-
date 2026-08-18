"""SQLite database layer for UMLS."""

from __future__ import annotations
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Generator, Any
import sqlite3
import threading
from uuid import UUID

from umls.core.config import get_config


@dataclass
class DatabaseConnection:
    """Wrapper for SQLite connection with convenience methods."""
    connection: sqlite3.Connection
    
    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        return self.connection.execute(sql, params)
    
    def executemany(self, sql: str, params_list: list[tuple]) -> sqlite3.Cursor:
        return self.connection.executemany(sql, params_list)
    
    def fetchone(self, sql: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        cursor = self.execute(sql, params)
        return cursor.fetchone()
    
    def fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        cursor = self.execute(sql, params)
        return cursor.fetchall()
    
    def commit(self) -> None:
        self.connection.commit()
    
    def rollback(self) -> None:
        self.connection.rollback()
    
    def close(self) -> None:
        self.connection.close()


class DatabaseManager:
    """Manages SQLite database connections and schema."""
    
    _instance: Optional[DatabaseManager] = None
    _lock = threading.Lock()
    
    def __init__(self, db_path: Optional[Path] = None):
        if db_path is None:
            config = get_config()
            db_path = config.database.path
        
        # Ensure db_path is a Path object
        if isinstance(db_path, str):
            db_path = Path(db_path)
        
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._initialize_schema()
    
    @classmethod
    def get_instance(cls, db_path: Optional[Path] = None) -> DatabaseManager:
        """Get or create the singleton database manager."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls(db_path)
        return cls._instance
    
    @classmethod
    def reset_instance(cls) -> None:
        """Reset the singleton instance (for testing)."""
        with cls._lock:
            if cls._instance is not None:
                cls._instance.close_all()
                cls._instance = None
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get a thread-local database connection."""
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
            )
            conn.row_factory = sqlite3.Row
            
            # Enable foreign keys
            config = get_config()
            if config.database.foreign_keys:
                conn.execute("PRAGMA foreign_keys = ON")
            
            # Enable WAL mode for better concurrency
            if config.database.enable_wal:
                conn.execute("PRAGMA journal_mode = WAL")
            
            self._local.connection = conn
        
        return self._local.connection
    
    @contextmanager
    def connection(self) -> Generator[DatabaseConnection, None, None]:
        """Context manager for database connections."""
        conn = self._get_connection()
        db_conn = DatabaseConnection(conn)
        try:
            yield db_conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    
    @contextmanager
    def transaction(self) -> Generator[DatabaseConnection, None, None]:
        """Explicit transaction context manager."""
        conn = self._get_connection()
        db_conn = DatabaseConnection(conn)
        try:
            yield db_conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    
    def close_all(self) -> None:
        """Close all connections."""
        if hasattr(self._local, 'connection') and self._local.connection is not None:
            self._local.connection.close()
            self._local.connection = None
    
    def _initialize_schema(self) -> None:
        """Create database schema if it doesn't exist."""
        with self.connection() as db:
            # Game profiles table
            db.execute("""
                CREATE TABLE IF NOT EXISTS game_profiles (
                    id TEXT PRIMARY KEY,
                    game_root TEXT NOT NULL,
                    executable_name TEXT NOT NULL,
                    executable_path TEXT NOT NULL,
                    unity_version TEXT DEFAULT '',
                    unity_version_confidence REAL DEFAULT 0.0,
                    scripting_backend TEXT NOT NULL,
                    architecture TEXT DEFAULT '',
                    platform TEXT DEFAULT '',
                    managed_path TEXT,
                    il2cpp_path TEXT,
                    asset_paths TEXT DEFAULT '[]',
                    streaming_assets_path TEXT,
                    existing_loaders TEXT DEFAULT '[]',
                    evidence TEXT DEFAULT '{}',
                    warnings TEXT DEFAULT '[]',
                    status TEXT NOT NULL,
                    detected_at TEXT NOT NULL,
                    analyzed_at TEXT
                )
            """)
            
            # Translation records table
            db.execute("""
                CREATE TABLE IF NOT EXISTS translation_records (
                    id TEXT PRIMARY KEY,
                    stable_id TEXT NOT NULL,
                    game_id TEXT NOT NULL,
                    game_version TEXT DEFAULT '',
                    asset_path TEXT DEFAULT '',
                    object_id INTEGER DEFAULT 0,
                    component_type TEXT DEFAULT '',
                    field_name TEXT DEFAULT '',
                    source TEXT NOT NULL,
                    translation TEXT DEFAULT '',
                    language TEXT DEFAULT 'pt-BR',
                    context TEXT DEFAULT '',
                    context_hash TEXT DEFAULT '',
                    status TEXT NOT NULL,
                    validation_state TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    translator TEXT DEFAULT '',
                    translation_memory_id TEXT,
                    glossary_entries TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    reviewed_at TEXT,
                    previous_stable_ids TEXT DEFAULT '[]',
                    migration_notes TEXT DEFAULT '',
                    formatting_tokens TEXT DEFAULT '[]',
                    placeholder_pattern TEXT DEFAULT '',
                    FOREIGN KEY (game_id) REFERENCES game_profiles (id)
                )
            """)
            
            # Create index for stable_id lookups
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_translation_stable_id 
                ON translation_records (stable_id)
            """)
            
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_translation_game_id 
                ON translation_records (game_id)
            """)
            
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_translation_language 
                ON translation_records (language)
            """)
            
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_translation_status 
                ON translation_records (status)
            """)
            
            # Asset references table
            db.execute("""
                CREATE TABLE IF NOT EXISTS asset_references (
                    id TEXT PRIMARY KEY,
                    game_id TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    file_type TEXT DEFAULT '',
                    asset_type TEXT DEFAULT '',
                    object_count INTEGER DEFAULT 0,
                    translatable_count INTEGER DEFAULT 0,
                    size_bytes INTEGER DEFAULT 0,
                    unity_version TEXT DEFAULT '',
                    platform TEXT DEFAULT '',
                    checksum TEXT DEFAULT '',
                    indexed INTEGER DEFAULT 0,
                    indexed_at TEXT,
                    extraction_errors TEXT DEFAULT '[]',
                    FOREIGN KEY (game_id) REFERENCES game_profiles (id)
                )
            """)
            
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_asset_game_id 
                ON asset_references (game_id)
            """)
            
            # Glossary entries table
            db.execute("""
                CREATE TABLE IF NOT EXISTS glossary_entries (
                    id TEXT PRIMARY KEY,
                    source_term TEXT NOT NULL,
                    translation TEXT NOT NULL,
                    language TEXT DEFAULT 'pt-BR',
                    context TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    case_sensitive INTEGER DEFAULT 0,
                    match_whole_word INTEGER DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    usage_count INTEGER DEFAULT 0
                )
            """)
            
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_glossary_source_term 
                ON glossary_entries (source_term)
            """)
            
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_glossary_language 
                ON glossary_entries (language)
            """)
            
            # Translation memory table
            db.execute("""
                CREATE TABLE IF NOT EXISTS translation_memory (
                    id TEXT PRIMARY KEY,
                    source_text TEXT NOT NULL,
                    translation TEXT NOT NULL,
                    language TEXT DEFAULT 'pt-BR',
                    context TEXT DEFAULT '',
                    quality_score REAL DEFAULT 1.0,
                    usage_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    game_ids TEXT DEFAULT '[]',
                    provenance TEXT NOT NULL
                )
            """)
            
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_tm_source_text 
                ON translation_memory (source_text)
            """)
            
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_tm_language 
                ON translation_memory (language)
            """)
            
            # Schema version table for migrations
            db.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL,
                    description TEXT DEFAULT ''
                )
            """)
            
            # Insert initial schema version
            db.execute("""
                INSERT OR IGNORE INTO schema_version (version, applied_at, description)
                VALUES (1, datetime('now'), 'Initial schema')
            """)
    
    def get_schema_version(self) -> int:
        """Get current schema version."""
        with self.connection() as db:
            row = db.fetchone("SELECT MAX(version) as version FROM schema_version")
            return row['version'] if row and row['version'] is not None else 0
    
    def migrate(self, target_version: int) -> None:
        """Run migrations to target version."""
        current = self.get_schema_version()
        if current >= target_version:
            return
        
        # Migration functions would go here
        # For now, just update version
        with self.connection() as db:
            db.execute("""
                INSERT INTO schema_version (version, applied_at, description)
                VALUES (?, datetime('now'), ?)
            """, (target_version, f"Migration to version {target_version}"))


# Convenience functions
def get_db() -> DatabaseManager:
    """Get the global database manager instance."""
    return DatabaseManager.get_instance()


def db_connection() -> Generator[DatabaseConnection, None, None]:
    """Get a database connection from the global manager."""
    return get_db().connection()


def db_transaction() -> Generator[DatabaseConnection, None, None]:
    """Get a database transaction from the global manager."""
    return get_db().transaction()


# UUID helper functions for SQLite
def uuid_to_str(uuid_obj: UUID) -> str:
    """Convert UUID to string for storage."""
    return str(uuid_obj)


def str_to_uuid(uuid_str: str) -> UUID:
    """Convert string to UUID."""
    return UUID(uuid_str)


def register_uuid_adapters() -> None:
    """Register UUID adapters for sqlite3."""
    sqlite3.register_adapter(UUID, uuid_to_str)
    sqlite3.register_converter("UUID", lambda s: str_to_uuid(s.decode()))


# Initialize UUID adapters
register_uuid_adapters()