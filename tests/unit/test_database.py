"""Tests for database manager."""

from __future__ import annotations
import tempfile
from pathlib import Path
from uuid import uuid4

import pytest

from umls.database.manager import DatabaseManager, DatabaseConnection, get_db, db_connection, db_transaction
from umls.domain.models import GameProfile, TranslationRecord, AssetReference, ScriptingBackend, GameProfileStatus, TranslationStatus, ValidationState, TranslationProvenance


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = Path(f.name)
    
    db = DatabaseManager(db_path)
    yield db
    
    # Cleanup
    db.close_all()
    db_path.unlink(missing_ok=True)


@pytest.fixture
def sample_game_profile():
    """Create a sample game profile for testing."""
    return GameProfile(
        game_root=Path("/test/game"),
        executable_name="TestGame.exe",
        executable_path=Path("/test/game/TestGame.exe"),
        unity_version="2021.3.15f1",
        unity_version_confidence=0.95,
        scripting_backend=ScriptingBackend.MONO,
        architecture="x86_64",
        platform="Windows",
        managed_path=Path("/test/game/TestGame_Data/Managed"),
        asset_paths=[
            Path("/test/game/TestGame_Data/resources.assets"),
            Path("/test/game/TestGame_Data/sharedassets0.assets"),
        ],
        existing_loaders=["BepInEx 5.4.22"],
        evidence={"detected_by": "executable_analysis"},
        warnings=[],
        status=GameProfileStatus.ANALYZED,
    )


@pytest.fixture
def sample_translation_record(sample_game_profile):
    """Create a sample translation record for testing."""
    return TranslationRecord(
        stable_id="test_game.dialogue.001",
        game_id=sample_game_profile.id,
        game_version="1.0.0",
        asset_path="resources.assets",
        object_id=12345,
        component_type="TextMeshPro",
        field_name="m_text",
        source="Hello, World!",
        translation="Olá, Mundo!",
        language="pt-BR",
        context="Main menu greeting",
        context_hash="abc123",
        status=TranslationStatus.TRANSLATED,
        validation_state=ValidationState.PASSED,
        provenance=TranslationProvenance.MANUAL,
        translator="tester",
        formatting_tokens=[],
        placeholder_pattern="",
    )


class TestDatabaseManager:
    """Tests for DatabaseManager."""
    
    def test_singleton_pattern(self, temp_db):
        """Test that DatabaseManager is a singleton."""
        db1 = DatabaseManager.get_instance(temp_db.db_path)
        db2 = DatabaseManager.get_instance(temp_db.db_path)
        assert db1 is db2
    
    def test_schema_version(self, temp_db):
        """Test schema version is initialized."""
        assert temp_db.get_schema_version() == 1
    
    def test_connection_context_manager(self, temp_db):
        """Test connection context manager works."""
        with temp_db.connection() as conn:
            assert isinstance(conn, DatabaseConnection)
            result = conn.fetchone("SELECT 1 as test")
            assert result is not None
            assert result['test'] == 1
    
    def test_transaction_context_manager(self, temp_db):
        """Test transaction context manager works."""
        with temp_db.transaction() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS test_table (id INTEGER PRIMARY KEY, value TEXT)")
            conn.execute("INSERT INTO test_table (value) VALUES (?)", ("test",))
        
        with temp_db.connection() as conn:
            result = conn.fetchone("SELECT value FROM test_table WHERE id = 1")
            assert result['value'] == "test"
    
    def test_transaction_rollback_on_error(self, temp_db):
        """Test transaction rolls back on error."""
        with temp_db.transaction() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS test_table2 (id INTEGER PRIMARY KEY, value TEXT)")
            conn.execute("INSERT INTO test_table2 (value) VALUES (?)", ("test1",))
        
        try:
            with temp_db.transaction() as conn:
                conn.execute("INSERT INTO test_table2 (value) VALUES (?)", ("test2",))
                raise ValueError("Intentional error")
        except ValueError:
            pass
        
        with temp_db.connection() as conn:
            results = conn.fetchall("SELECT value FROM test_table2")
            assert len(results) == 1
            assert results[0]['value'] == "test1"


class TestGameProfileOperations:
    """Tests for game profile database operations."""
    
    def test_insert_and_fetch_game_profile(self, temp_db, sample_game_profile):
        """Test inserting and fetching a game profile."""
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO game_profiles (
                    id, game_root, executable_name, executable_path,
                    unity_version, unity_version_confidence, scripting_backend,
                    architecture, platform, managed_path, il2cpp_path,
                    asset_paths, streaming_assets_path, existing_loaders,
                    evidence, warnings, status, detected_at, analyzed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(sample_game_profile.id),
                str(sample_game_profile.game_root),
                sample_game_profile.executable_name,
                str(sample_game_profile.executable_path),
                sample_game_profile.unity_version,
                sample_game_profile.unity_version_confidence,
                sample_game_profile.scripting_backend.value,
                sample_game_profile.architecture,
                sample_game_profile.platform,
                str(sample_game_profile.managed_path) if sample_game_profile.managed_path else None,
                str(sample_game_profile.il2cpp_path) if sample_game_profile.il2cpp_path else None,
                str([str(p) for p in sample_game_profile.asset_paths]),
                str(sample_game_profile.streaming_assets_path) if sample_game_profile.streaming_assets_path else None,
                str(sample_game_profile.existing_loaders),
                str(sample_game_profile.evidence),
                str(sample_game_profile.warnings),
                sample_game_profile.status.value,
                sample_game_profile.detected_at.isoformat(),
                sample_game_profile.analyzed_at.isoformat() if sample_game_profile.analyzed_at else None,
            ))
        
        with temp_db.connection() as conn:
            row = conn.fetchone("SELECT * FROM game_profiles WHERE id = ?", (str(sample_game_profile.id),))
            assert row is not None
            assert row['executable_name'] == "TestGame.exe"
            assert row['unity_version'] == "2021.3.15f1"
            assert row['scripting_backend'] == "Mono"
    
    def test_fetch_all_game_profiles(self, temp_db, sample_game_profile):
        """Test fetching all game profiles."""
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO game_profiles (
                    id, game_root, executable_name, executable_path,
                    unity_version, unity_version_confidence, scripting_backend,
                    architecture, platform, managed_path, il2cpp_path,
                    asset_paths, streaming_assets_path, existing_loaders,
                    evidence, warnings, status, detected_at, analyzed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(sample_game_profile.id),
                str(sample_game_profile.game_root),
                sample_game_profile.executable_name,
                str(sample_game_profile.executable_path),
                sample_game_profile.unity_version,
                sample_game_profile.unity_version_confidence,
                sample_game_profile.scripting_backend.value,
                sample_game_profile.architecture,
                sample_game_profile.platform,
                str(sample_game_profile.managed_path) if sample_game_profile.managed_path else None,
                str(sample_game_profile.il2cpp_path) if sample_game_profile.il2cpp_path else None,
                str([str(p) for p in sample_game_profile.asset_paths]),
                str(sample_game_profile.streaming_assets_path) if sample_game_profile.streaming_assets_path else None,
                str(sample_game_profile.existing_loaders),
                str(sample_game_profile.evidence),
                str(sample_game_profile.warnings),
                sample_game_profile.status.value,
                sample_game_profile.detected_at.isoformat(),
                sample_game_profile.analyzed_at.isoformat() if sample_game_profile.analyzed_at else None,
            ))
        
        with temp_db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM game_profiles")
            assert len(rows) == 1


class TestTranslationRecordOperations:
    """Tests for translation record database operations."""
    
    def test_insert_and_fetch_translation(self, temp_db, sample_game_profile, sample_translation_record):
        """Test inserting and fetching a translation record."""
        # First insert game profile
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO game_profiles (
                    id, game_root, executable_name, executable_path,
                    unity_version, unity_version_confidence, scripting_backend,
                    architecture, platform, managed_path, il2cpp_path,
                    asset_paths, streaming_assets_path, existing_loaders,
                    evidence, warnings, status, detected_at, analyzed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(sample_game_profile.id),
                str(sample_game_profile.game_root),
                sample_game_profile.executable_name,
                str(sample_game_profile.executable_path),
                sample_game_profile.unity_version,
                sample_game_profile.unity_version_confidence,
                sample_game_profile.scripting_backend.value,
                sample_game_profile.architecture,
                sample_game_profile.platform,
                str(sample_game_profile.managed_path) if sample_game_profile.managed_path else None,
                str(sample_game_profile.il2cpp_path) if sample_game_profile.il2cpp_path else None,
                str([str(p) for p in sample_game_profile.asset_paths]),
                str(sample_game_profile.streaming_assets_path) if sample_game_profile.streaming_assets_path else None,
                str(sample_game_profile.existing_loaders),
                str(sample_game_profile.evidence),
                str(sample_game_profile.warnings),
                sample_game_profile.status.value,
                sample_game_profile.detected_at.isoformat(),
                sample_game_profile.analyzed_at.isoformat() if sample_game_profile.analyzed_at else None,
            ))
        
        # Insert translation record
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO translation_records (
                    id, stable_id, game_id, game_version, asset_path, object_id,
                    component_type, field_name, source, translation, language,
                    context, context_hash, status, validation_state, provenance,
                    translator, translation_memory_id, glossary_entries,
                    created_at, updated_at, reviewed_at,
                    previous_stable_ids, migration_notes, formatting_tokens, placeholder_pattern
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(sample_translation_record.id),
                sample_translation_record.stable_id,
                str(sample_translation_record.game_id),
                sample_translation_record.game_version,
                sample_translation_record.asset_path,
                sample_translation_record.object_id,
                sample_translation_record.component_type,
                sample_translation_record.field_name,
                sample_translation_record.source,
                sample_translation_record.translation,
                sample_translation_record.language,
                sample_translation_record.context,
                sample_translation_record.context_hash,
                sample_translation_record.status.value,
                sample_translation_record.validation_state.value,
                sample_translation_record.provenance.value,
                sample_translation_record.translator,
                str(sample_translation_record.translation_memory_id) if sample_translation_record.translation_memory_id else None,
                str(sample_translation_record.glossary_entries),
                sample_translation_record.created_at.isoformat(),
                sample_translation_record.updated_at.isoformat(),
                sample_translation_record.reviewed_at.isoformat() if sample_translation_record.reviewed_at else None,
                str(sample_translation_record.previous_stable_ids),
                sample_translation_record.migration_notes,
                str(sample_translation_record.formatting_tokens),
                sample_translation_record.placeholder_pattern,
            ))
        
        with temp_db.connection() as conn:
            row = conn.fetchone("SELECT * FROM translation_records WHERE id = ?", (str(sample_translation_record.id),))
            assert row is not None
            assert row['stable_id'] == "test_game.dialogue.001"
            assert row['source'] == "Hello, World!"
            assert row['translation'] == "Olá, Mundo!"
            assert row['language'] == "pt-BR"
            assert row['status'] == "Translated"
    
    def test_translation_indexes(self, temp_db, sample_game_profile, sample_translation_record):
        """Test that indexes work for common queries."""
        # Insert game profile
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO game_profiles (
                    id, game_root, executable_name, executable_path,
                    unity_version, unity_version_confidence, scripting_backend,
                    architecture, platform, managed_path, il2cpp_path,
                    asset_paths, streaming_assets_path, existing_loaders,
                    evidence, warnings, status, detected_at, analyzed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(sample_game_profile.id),
                str(sample_game_profile.game_root),
                sample_game_profile.executable_name,
                str(sample_game_profile.executable_path),
                sample_game_profile.unity_version,
                sample_game_profile.unity_version_confidence,
                sample_game_profile.scripting_backend.value,
                sample_game_profile.architecture,
                sample_game_profile.platform,
                str(sample_game_profile.managed_path) if sample_game_profile.managed_path else None,
                str(sample_game_profile.il2cpp_path) if sample_game_profile.il2cpp_path else None,
                str([str(p) for p in sample_game_profile.asset_paths]),
                str(sample_game_profile.streaming_assets_path) if sample_game_profile.streaming_assets_path else None,
                str(sample_game_profile.existing_loaders),
                str(sample_game_profile.evidence),
                str(sample_game_profile.warnings),
                sample_game_profile.status.value,
                sample_game_profile.detected_at.isoformat(),
                sample_game_profile.analyzed_at.isoformat() if sample_game_profile.analyzed_at else None,
            ))
        
        # Insert translation
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO translation_records (
                    id, stable_id, game_id, game_version, asset_path, object_id,
                    component_type, field_name, source, translation, language,
                    context, context_hash, status, validation_state, provenance,
                    translator, translation_memory_id, glossary_entries,
                    created_at, updated_at, reviewed_at,
                    previous_stable_ids, migration_notes, formatting_tokens, placeholder_pattern
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(sample_translation_record.id),
                sample_translation_record.stable_id,
                str(sample_translation_record.game_id),
                sample_translation_record.game_version,
                sample_translation_record.asset_path,
                sample_translation_record.object_id,
                sample_translation_record.component_type,
                sample_translation_record.field_name,
                sample_translation_record.source,
                sample_translation_record.translation,
                sample_translation_record.language,
                sample_translation_record.context,
                sample_translation_record.context_hash,
                sample_translation_record.status.value,
                sample_translation_record.validation_state.value,
                sample_translation_record.provenance.value,
                sample_translation_record.translator,
                str(sample_translation_record.translation_memory_id) if sample_translation_record.translation_memory_id else None,
                str(sample_translation_record.glossary_entries),
                sample_translation_record.created_at.isoformat(),
                sample_translation_record.updated_at.isoformat(),
                sample_translation_record.reviewed_at.isoformat() if sample_translation_record.reviewed_at else None,
                str(sample_translation_record.previous_stable_ids),
                sample_translation_record.migration_notes,
                str(sample_translation_record.formatting_tokens),
                sample_translation_record.placeholder_pattern,
            ))
        
        # Test stable_id index
        with temp_db.connection() as conn:
            row = conn.fetchone("SELECT * FROM translation_records WHERE stable_id = ?", ("test_game.dialogue.001",))
            assert row is not None
        
        # Test game_id index
        with temp_db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM translation_records WHERE game_id = ?", (str(sample_game_profile.id),))
            assert len(rows) == 1
        
        # Test language index
        with temp_db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM translation_records WHERE language = ?", ("pt-BR",))
            assert len(rows) == 1
        
        # Test status index
        with temp_db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM translation_records WHERE status = ?", ("Translated",))
            assert len(rows) == 1


class TestAssetReferenceOperations:
    """Tests for asset reference database operations."""
    
    def test_insert_and_fetch_asset(self, temp_db, sample_game_profile):
        """Test inserting and fetching an asset reference."""
        # Insert game profile
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO game_profiles (
                    id, game_root, executable_name, executable_path,
                    unity_version, unity_version_confidence, scripting_backend,
                    architecture, platform, managed_path, il2cpp_path,
                    asset_paths, streaming_assets_path, existing_loaders,
                    evidence, warnings, status, detected_at, analyzed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(sample_game_profile.id),
                str(sample_game_profile.game_root),
                sample_game_profile.executable_name,
                str(sample_game_profile.executable_path),
                sample_game_profile.unity_version,
                sample_game_profile.unity_version_confidence,
                sample_game_profile.scripting_backend.value,
                sample_game_profile.architecture,
                sample_game_profile.platform,
                str(sample_game_profile.managed_path) if sample_game_profile.managed_path else None,
                str(sample_game_profile.il2cpp_path) if sample_game_profile.il2cpp_path else None,
                str([str(p) for p in sample_game_profile.asset_paths]),
                str(sample_game_profile.streaming_assets_path) if sample_game_profile.streaming_assets_path else None,
                str(sample_game_profile.existing_loaders),
                str(sample_game_profile.evidence),
                str(sample_game_profile.warnings),
                sample_game_profile.status.value,
                sample_game_profile.detected_at.isoformat(),
                sample_game_profile.analyzed_at.isoformat() if sample_game_profile.analyzed_at else None,
            ))
        
        asset_id = uuid4()
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO asset_references (
                    id, game_id, file_path, file_type, asset_type,
                    object_count, translatable_count, size_bytes,
                    unity_version, platform, checksum,
                    indexed, indexed_at, extraction_errors
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(asset_id),
                str(sample_game_profile.id),
                "resources.assets",
                "assets",
                "TextMeshPro",
                100,
                25,
                6364628,
                "2021.3.15f1",
                "Windows",
                "abc123def456",
                1,
                "2024-01-15T10:30:00",
                "[]",
            ))
        
        with temp_db.connection() as conn:
            row = conn.fetchone("SELECT * FROM asset_references WHERE id = ?", (str(asset_id),))
            assert row is not None
            assert row['file_path'] == "resources.assets"
            assert row['asset_type'] == "TextMeshPro"
            assert row['translatable_count'] == 25


class TestGlossaryOperations:
    """Tests for glossary database operations."""
    
    def test_insert_and_fetch_glossary(self, temp_db):
        """Test inserting and fetching a glossary entry."""
        entry_id = uuid4()
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO glossary_entries (
                    id, source_term, translation, language, context,
                    notes, case_sensitive, match_whole_word,
                    created_at, updated_at, usage_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(entry_id),
                "Health",
                "Vida",
                "pt-BR",
                "UI/HUD",
                "Player health display",
                0,
                1,
                "2024-01-15T10:30:00",
                "2024-01-15T10:30:00",
                5,
            ))
        
        with temp_db.connection() as conn:
            row = conn.fetchone("SELECT * FROM glossary_entries WHERE id = ?", (str(entry_id),))
            assert row is not None
            assert row['source_term'] == "Health"
            assert row['translation'] == "Vida"
            assert row['language'] == "pt-BR"
            assert row['usage_count'] == 5


class TestTranslationMemoryOperations:
    """Tests for translation memory database operations."""
    
    def test_insert_and_fetch_tm(self, temp_db):
        """Test inserting and fetching a translation memory entry."""
        tm_id = uuid4()
        game_id = uuid4()
        with temp_db.transaction() as conn:
            conn.execute("""
                INSERT INTO translation_memory (
                    id, source_text, translation, language, context,
                    quality_score, usage_count, created_at, updated_at,
                    game_ids, provenance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(tm_id),
                "Press Start",
                "Pressione Iniciar",
                "pt-BR",
                "Main menu button",
                0.95,
                10,
                "2024-01-15T10:30:00",
                "2024-01-15T10:30:00",
                str([str(game_id)]),
                "Manual",
            ))
        
        with temp_db.connection() as conn:
            row = conn.fetchone("SELECT * FROM translation_memory WHERE id = ?", (str(tm_id),))
            assert row is not None
            assert row['source_text'] == "Press Start"
            assert row['translation'] == "Pressione Iniciar"
            assert row['quality_score'] == 0.95


if __name__ == "__main__":
    pytest.main([__file__, "-v"])