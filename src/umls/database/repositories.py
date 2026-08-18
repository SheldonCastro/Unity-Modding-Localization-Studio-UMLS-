"""Repository layer for GameProfile domain model."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from umls.database.manager import DatabaseManager, get_db
from umls.domain.models import (
    AssetReference,
    GameProfile,
    GameProfileStatus,
    GlossaryEntry,
    ScriptingBackend,
    TranslationMemoryEntry,
    TranslationProvenance,
    TranslationRecord,
    TranslationStatus,
    ValidationState,
)


@dataclass
class GameProfileRepository:
    """Repository for GameProfile persistence and queries."""

    db: DatabaseManager

    @classmethod
    def create(cls, db: DatabaseManager | None = None) -> GameProfileRepository:
        """Factory method to create repository with database."""
        if db is None:
            db = get_db()
        return cls(db)

    def save(self, profile: GameProfile) -> GameProfile:
        """Insert or update a game profile."""
        with self.db.transaction() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO game_profiles (
                    id, game_root, executable_name, executable_path,
                    unity_version, unity_version_confidence, scripting_backend,
                    architecture, platform, managed_path, il2cpp_path,
                    asset_paths, streaming_assets_path, existing_loaders,
                    evidence, warnings, status, detected_at, analyzed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, self._to_row(profile))
        return profile

    def get_by_id(self, profile_id: UUID) -> GameProfile | None:
        """Get game profile by ID."""
        with self.db.connection() as conn:
            row = conn.fetchone("SELECT * FROM game_profiles WHERE id = ?", (str(profile_id),))
            return self._from_row(row) if row else None

    def get_by_executable(self, executable_path: Path) -> GameProfile | None:
        """Get game profile by executable path."""
        with self.db.connection() as conn:
            row = conn.fetchone("SELECT * FROM game_profiles WHERE executable_path = ?", (str(executable_path),))
            return self._from_row(row) if row else None

    def get_all(self) -> list[GameProfile]:
        """Get all game profiles."""
        with self.db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM game_profiles ORDER BY detected_at DESC")
            return [self._from_row(row) for row in rows]

    def get_by_status(self, status: GameProfileStatus) -> list[GameProfile]:
        """Get game profiles by status."""
        with self.db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM game_profiles WHERE status = ? ORDER BY detected_at DESC", (status.value,))
            return [self._from_row(row) for row in rows]

    def get_by_scripting_backend(self, backend: ScriptingBackend) -> list[GameProfile]:
        """Get game profiles by scripting backend."""
        with self.db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM game_profiles WHERE scripting_backend = ? ORDER BY detected_at DESC", (backend.value,))
            return [self._from_row(row) for row in rows]

    def update_status(self, profile_id: UUID, status: GameProfileStatus) -> bool:
        """Update game profile status."""
        with self.db.transaction() as conn:
            cursor = conn.execute("UPDATE game_profiles SET status = ? WHERE id = ?", (status.value, str(profile_id)))
            return cursor.rowcount > 0

    def update_analysis(self, profile_id: UUID, unity_version: str, confidence: float,
                       backend: ScriptingBackend, architecture: str, platform: str,
                       managed_path: Path | None, il2cpp_path: Path | None,
                       asset_paths: list[Path], streaming_assets_path: Path | None,
                       existing_loaders: list[str], evidence: dict, warnings: list[str]) -> bool:
        """Update game profile with analysis results."""
        with self.db.transaction() as conn:
            cursor = conn.execute("""
                UPDATE game_profiles SET
                    unity_version = ?, unity_version_confidence = ?, scripting_backend = ?,
                    architecture = ?, platform = ?, managed_path = ?, il2cpp_path = ?,
                    asset_paths = ?, streaming_assets_path = ?, existing_loaders = ?,
                    evidence = ?, warnings = ?, status = ?, analyzed_at = datetime('now')
                WHERE id = ?
            """, (
                unity_version, confidence, backend.value,
                architecture, platform,
                str(managed_path) if managed_path else None,
                str(il2cpp_path) if il2cpp_path else None,
                json.dumps([str(p) for p in asset_paths]),
                str(streaming_assets_path) if streaming_assets_path else None,
                json.dumps(existing_loaders),
                json.dumps(evidence),
                json.dumps(warnings),
                GameProfileStatus.ANALYZED.value,
                str(profile_id)
            ))
            return cursor.rowcount > 0

    def delete(self, profile_id: UUID) -> bool:
        """Delete a game profile."""
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM game_profiles WHERE id = ?", (str(profile_id),))
            return cursor.rowcount > 0

    def _to_row(self, profile: GameProfile) -> tuple:
        """Convert GameProfile to database row tuple."""
        return (
            str(profile.id),
            str(profile.game_root),
            profile.executable_name,
            str(profile.executable_path),
            profile.unity_version,
            profile.unity_version_confidence,
            profile.scripting_backend.value,
            profile.architecture,
            profile.platform,
            str(profile.managed_path) if profile.managed_path else None,
            str(profile.il2cpp_path) if profile.il2cpp_path else None,
            json.dumps([str(p) for p in profile.asset_paths]),
            str(profile.streaming_assets_path) if profile.streaming_assets_path else None,
            json.dumps(profile.existing_loaders),
            json.dumps(profile.evidence),
            json.dumps(profile.warnings),
            profile.status.value,
            profile.detected_at.isoformat(),
            profile.analyzed_at.isoformat() if profile.analyzed_at else None,
        )

    def _from_row(self, row) -> GameProfile:
        """Convert database row to GameProfile."""
        return GameProfile(
            id=UUID(row['id']),
            game_root=Path(row['game_root']),
            executable_name=row['executable_name'],
            executable_path=Path(row['executable_path']),
            unity_version=row['unity_version'],
            unity_version_confidence=row['unity_version_confidence'],
            scripting_backend=ScriptingBackend(row['scripting_backend']),
            architecture=row['architecture'],
            platform=row['platform'],
            managed_path=Path(row['managed_path']) if row['managed_path'] else None,
            il2cpp_path=Path(row['il2cpp_path']) if row['il2cpp_path'] else None,
            asset_paths=[Path(p) for p in json.loads(row['asset_paths'])] if row['asset_paths'] else [],
            streaming_assets_path=Path(row['streaming_assets_path']) if row['streaming_assets_path'] else None,
            existing_loaders=json.loads(row['existing_loaders']) if row['existing_loaders'] else [],
            evidence=json.loads(row['evidence']) if row['evidence'] else {},
            warnings=json.loads(row['warnings']) if row['warnings'] else [],
            status=GameProfileStatus(row['status']),
            detected_at=row['detected_at'],
            analyzed_at=row['analyzed_at'] if row['analyzed_at'] else None,
        )


# ============================================================================
# Translation Repository
# ============================================================================

@dataclass
class TranslationRepository:
    """Repository for TranslationRecord persistence and queries."""

    db: DatabaseManager

    @classmethod
    def create(cls, db: DatabaseManager | None = None) -> TranslationRepository:
        if db is None:
            db = get_db()
        return cls(db)

    def save(self, record: TranslationRecord) -> TranslationRecord:
        """Insert or update a translation record."""
        with self.db.transaction() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO translation_records (
                    id, stable_id, game_id, game_version, asset_path, object_id,
                    component_type, field_name, source, translation, language,
                    context, context_hash, status, validation_state, provenance,
                    translator, translation_memory_id, glossary_entries,
                    created_at, updated_at, reviewed_at,
                    previous_stable_ids, migration_notes, formatting_tokens, placeholder_pattern
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, self._to_row(record))
        return record

    def save_many(self, records: list[TranslationRecord]) -> int:
        """Bulk insert/update translation records."""
        if not records:
            return 0
        with self.db.transaction() as conn:
            conn.executemany("""
                INSERT OR REPLACE INTO translation_records (
                    id, stable_id, game_id, game_version, asset_path, object_id,
                    component_type, field_name, source, translation, language,
                    context, context_hash, status, validation_state, provenance,
                    translator, translation_memory_id, glossary_entries,
                    created_at, updated_at, reviewed_at,
                    previous_stable_ids, migration_notes, formatting_tokens, placeholder_pattern
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, [self._to_row(r) for r in records])
        return len(records)

    def get_by_id(self, record_id: UUID) -> TranslationRecord | None:
        """Get translation record by ID."""
        with self.db.connection() as conn:
            row = conn.fetchone("SELECT * FROM translation_records WHERE id = ?", (str(record_id),))
            return self._from_row(row) if row else None

    def get_by_stable_id(self, stable_id: str) -> TranslationRecord | None:
        """Get translation record by stable ID (for update survival)."""
        with self.db.connection() as conn:
            row = conn.fetchone("SELECT * FROM translation_records WHERE stable_id = ?", (stable_id,))
            return self._from_row(row) if row else None

    def get_by_game(self, game_id: UUID, language: str | None = None) -> list[TranslationRecord]:
        """Get all translations for a game, optionally filtered by language."""
        with self.db.connection() as conn:
            if language:
                rows = conn.fetchall(
                    "SELECT * FROM translation_records WHERE game_id = ? AND language = ? ORDER BY created_at",
                    (str(game_id), language)
                )
            else:
                rows = conn.fetchall(
                    "SELECT * FROM translation_records WHERE game_id = ? ORDER BY created_at",
                    (str(game_id),)
                )
            return [self._from_row(row) for row in rows]

    def get_by_status(self, game_id: UUID, status: TranslationStatus, language: str | None = None) -> list[TranslationRecord]:
        """Get translations by status."""
        with self.db.connection() as conn:
            if language:
                rows = conn.fetchall(
                    "SELECT * FROM translation_records WHERE game_id = ? AND status = ? AND language = ?",
                    (str(game_id), status.value, language)
                )
            else:
                rows = conn.fetchall(
                    "SELECT * FROM translation_records WHERE game_id = ? AND status = ?",
                    (str(game_id), status.value)
                )
            return [self._from_row(row) for row in rows]

    def get_untranslated(self, game_id: UUID, language: str) -> list[TranslationRecord]:
        """Get untranslated records for a game/language."""
        with self.db.connection() as conn:
            rows = conn.fetchall(
                "SELECT * FROM translation_records WHERE game_id = ? AND language = ? AND (translation = '' OR translation IS NULL) ORDER BY created_at",
                (str(game_id), language)
            )
            return [self._from_row(row) for row in rows]

    def get_needing_review(self, game_id: UUID, language: str | None = None) -> list[TranslationRecord]:
        """Get translations needing review."""
        with self.db.connection() as conn:
            if language:
                rows = conn.fetchall(
                    "SELECT * FROM translation_records WHERE game_id = ? AND status = ? AND language = ?",
                    (str(game_id), TranslationStatus.NEEDS_REVIEW.value, language)
                )
            else:
                rows = conn.fetchall(
                    "SELECT * FROM translation_records WHERE game_id = ? AND status = ?",
                    (str(game_id), TranslationStatus.NEEDS_REVIEW.value)
                )
            return [self._from_row(row) for row in rows]

    def search(self, game_id: UUID, query: str, language: str | None = None, limit: int = 50) -> list[TranslationRecord]:
        """Search translations by source text."""
        with self.db.connection() as conn:
            if language:
                rows = conn.fetchall(
                    "SELECT * FROM translation_records WHERE game_id = ? AND language = ? AND source LIKE ? ORDER BY created_at LIMIT ?",
                    (str(game_id), language, f"%{query}%", limit)
                )
            else:
                rows = conn.fetchall(
                    "SELECT * FROM translation_records WHERE game_id = ? AND source LIKE ? ORDER BY created_at LIMIT ?",
                    (str(game_id), f"%{query}%", limit)
                )
            return [self._from_row(row) for row in rows]

    def count_by_game(self, game_id: UUID) -> int:
        """Count total translations for a game."""
        with self.db.connection() as conn:
            row = conn.fetchone("SELECT COUNT(*) as count FROM translation_records WHERE game_id = ?", (str(game_id),))
            return row['count'] if row else 0

    def count_by_status(self, game_id: UUID, status: TranslationStatus) -> int:
        """Count translations by status for a game."""
        with self.db.connection() as conn:
            row = conn.fetchone(
                "SELECT COUNT(*) as count FROM translation_records WHERE game_id = ? AND status = ?",
                (str(game_id), status.value)
            )
            return row['count'] if row else 0

    def delete(self, record_id: UUID) -> bool:
        """Delete a translation record."""
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM translation_records WHERE id = ?", (str(record_id),))
            return cursor.rowcount > 0

    def delete_by_game(self, game_id: UUID) -> int:
        """Delete all translations for a game."""
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM translation_records WHERE game_id = ?", (str(game_id),))
            return cursor.rowcount

    def _to_row(self, record: TranslationRecord) -> tuple:
        return (
            str(record.id),
            record.stable_id,
            str(record.game_id),
            record.game_version,
            record.asset_path,
            record.object_id,
            record.component_type,
            record.field_name,
            record.source,
            record.translation,
            record.language,
            record.context,
            record.context_hash,
            record.status.value,
            record.validation_state.value,
            record.provenance.value,
            record.translator,
            str(record.translation_memory_id) if record.translation_memory_id else None,
            json.dumps(record.glossary_entries),
            record.created_at.isoformat(),
            record.updated_at.isoformat(),
            record.reviewed_at.isoformat() if record.reviewed_at else None,
            json.dumps(record.previous_stable_ids),
            record.migration_notes,
            json.dumps(record.formatting_tokens),
            record.placeholder_pattern,
        )

    def _from_row(self, row) -> TranslationRecord:
        return TranslationRecord(
            id=UUID(row['id']),
            stable_id=row['stable_id'],
            game_id=UUID(row['game_id']),
            game_version=row['game_version'],
            asset_path=row['asset_path'],
            object_id=row['object_id'],
            component_type=row['component_type'],
            field_name=row['field_name'],
            source=row['source'],
            translation=row['translation'],
            language=row['language'],
            context=row['context'],
            context_hash=row['context_hash'],
            status=TranslationStatus(row['status']),
            validation_state=ValidationState(row['validation_state']),
            provenance=TranslationProvenance(row['provenance']),
            translator=row['translator'],
            translation_memory_id=UUID(row['translation_memory_id']) if row['translation_memory_id'] else None,
            glossary_entries=json.loads(row['glossary_entries']) if row['glossary_entries'] else [],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            reviewed_at=row['reviewed_at'] if row['reviewed_at'] else None,
            previous_stable_ids=json.loads(row['previous_stable_ids']) if row['previous_stable_ids'] else [],
            migration_notes=row['migration_notes'],
            formatting_tokens=json.loads(row['formatting_tokens']) if row['formatting_tokens'] else [],
            placeholder_pattern=row['placeholder_pattern'],
        )


# ============================================================================
# Asset Repository
# ============================================================================

@dataclass
class AssetRepository:
    """Repository for AssetReference persistence and queries."""

    db: DatabaseManager

    @classmethod
    def create(cls, db: DatabaseManager | None = None) -> AssetRepository:
        if db is None:
            db = get_db()
        return cls(db)

    def save(self, asset: AssetReference) -> AssetReference:
        """Insert or update an asset reference."""
        with self.db.transaction() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO asset_references (
                    id, game_id, file_path, file_type, asset_type,
                    object_count, translatable_count, size_bytes,
                    unity_version, platform, checksum,
                    indexed, indexed_at, extraction_errors
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, self._to_row(asset))
        return asset

    def get_by_id(self, asset_id: UUID) -> AssetReference | None:
        """Get asset reference by ID."""
        with self.db.connection() as conn:
            row = conn.fetchone("SELECT * FROM asset_references WHERE id = ?", (str(asset_id),))
            return self._from_row(row) if row else None

    def get_by_game(self, game_id: UUID) -> list[AssetReference]:
        """Get all assets for a game."""
        with self.db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM asset_references WHERE game_id = ? ORDER BY file_path", (str(game_id),))
            return [self._from_row(row) for row in rows]

    def get_unindexed(self, game_id: UUID) -> list[AssetReference]:
        """Get assets that haven't been indexed yet."""
        with self.db.connection() as conn:
            rows = conn.fetchall("SELECT * FROM asset_references WHERE game_id = ? AND indexed = 0", (str(game_id),))
            return [self._from_row(row) for row in rows]

    def mark_indexed(self, asset_id: UUID, object_count: int, translatable_count: int, extraction_errors: list[str]) -> bool:
        """Mark asset as indexed with counts."""
        with self.db.transaction() as conn:
            cursor = conn.execute("""
                UPDATE asset_references SET
                    indexed = 1,
                    indexed_at = datetime('now'),
                    object_count = ?,
                    translatable_count = ?,
                    extraction_errors = ?
                WHERE id = ?
            """, (object_count, translatable_count, json.dumps(extraction_errors), str(asset_id)))
            return cursor.rowcount > 0

    def _to_row(self, asset: AssetReference) -> tuple:
        return (
            str(asset.id),
            str(asset.game_id),
            asset.file_path,
            asset.file_type,
            asset.asset_type,
            asset.object_count,
            asset.translatable_count,
            asset.size_bytes,
            asset.unity_version,
            asset.platform,
            asset.checksum,
            1 if asset.indexed else 0,
            asset.indexed_at.isoformat() if asset.indexed_at else None,
            json.dumps(asset.extraction_errors),
        )

    def _from_row(self, row) -> AssetReference:
        return AssetReference(
            id=UUID(row['id']),
            game_id=UUID(row['game_id']),
            file_path=row['file_path'],
            file_type=row['file_type'],
            asset_type=row['asset_type'],
            object_count=row['object_count'],
            translatable_count=row['translatable_count'],
            size_bytes=row['size_bytes'],
            unity_version=row['unity_version'],
            platform=row['platform'],
            checksum=row['checksum'],
            indexed=bool(row['indexed']),
            indexed_at=row['indexed_at'] if row['indexed_at'] else None,
            extraction_errors=json.loads(row['extraction_errors']) if row['extraction_errors'] else [],
        )


# ============================================================================
# Glossary Repository
# ============================================================================

@dataclass
class GlossaryRepository:
    """Repository for GlossaryEntry persistence and queries."""

    db: DatabaseManager

    @classmethod
    def create(cls, db: DatabaseManager | None = None) -> GlossaryRepository:
        if db is None:
            db = get_db()
        return cls(db)

    def save(self, entry: GlossaryEntry) -> GlossaryEntry:
        """Insert or update a glossary entry."""
        with self.db.transaction() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO glossary_entries (
                    id, source_term, translation, language, context,
                    notes, case_sensitive, match_whole_word,
                    created_at, updated_at, usage_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, self._to_row(entry))
        return entry

    def get_by_id(self, entry_id: UUID) -> GlossaryEntry | None:
        """Get glossary entry by ID."""
        with self.db.connection() as conn:
            row = conn.fetchone("SELECT * FROM glossary_entries WHERE id = ?", (str(entry_id),))
            return self._from_row(row) if row else None

    def get_by_source_term(self, source_term: str, language: str) -> GlossaryEntry | None:
        """Get glossary entry by source term and language."""
        with self.db.connection() as conn:
            row = conn.fetchone(
                "SELECT * FROM glossary_entries WHERE source_term = ? AND language = ?",
                (source_term, language)
            )
            return self._from_row(row) if row else None

    def get_all(self, language: str | None = None) -> list[GlossaryEntry]:
        """Get all glossary entries, optionally filtered by language."""
        with self.db.connection() as conn:
            if language:
                rows = conn.fetchall("SELECT * FROM glossary_entries WHERE language = ? ORDER BY source_term", (language,))
            else:
                rows = conn.fetchall("SELECT * FROM glossary_entries ORDER BY source_term")
            return [self._from_row(row) for row in rows]

    def search(self, query: str, language: str | None = None, limit: int = 50) -> list[GlossaryEntry]:
        """Search glossary entries by source term."""
        with self.db.connection() as conn:
            if language:
                rows = conn.fetchall(
                    "SELECT * FROM glossary_entries WHERE language = ? AND source_term LIKE ? ORDER BY source_term LIMIT ?",
                    (language, f"%{query}%", limit)
                )
            else:
                rows = conn.fetchall(
                    "SELECT * FROM glossary_entries WHERE source_term LIKE ? ORDER BY source_term LIMIT ?",
                    (f"%{query}%", limit)
                )
            return [self._from_row(row) for row in rows]

    def increment_usage(self, entry_id: UUID) -> bool:
        """Increment usage count for an entry."""
        with self.db.transaction() as conn:
            cursor = conn.execute("UPDATE glossary_entries SET usage_count = usage_count + 1 WHERE id = ?", (str(entry_id),))
            return cursor.rowcount > 0

    def delete(self, entry_id: UUID) -> bool:
        """Delete a glossary entry."""
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM glossary_entries WHERE id = ?", (str(entry_id),))
            return cursor.rowcount > 0

    def _to_row(self, entry: GlossaryEntry) -> tuple:
        return (
            str(entry.id),
            entry.source_term,
            entry.translation,
            entry.language,
            entry.context,
            entry.notes,
            1 if entry.case_sensitive else 0,
            1 if entry.match_whole_word else 0,
            entry.created_at.isoformat(),
            entry.updated_at.isoformat(),
            entry.usage_count,
        )

    def _from_row(self, row) -> GlossaryEntry:
        return GlossaryEntry(
            id=UUID(row['id']),
            source_term=row['source_term'],
            translation=row['translation'],
            language=row['language'],
            context=row['context'],
            notes=row['notes'],
            case_sensitive=bool(row['case_sensitive']),
            match_whole_word=bool(row['match_whole_word']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            usage_count=row['usage_count'],
        )


# ============================================================================
# Translation Memory Repository
# ============================================================================

@dataclass
class TranslationMemoryRepository:
    """Repository for TranslationMemoryEntry persistence and queries."""

    db: DatabaseManager

    @classmethod
    def create(cls, db: DatabaseManager | None = None) -> TranslationMemoryRepository:
        if db is None:
            db = get_db()
        return cls(db)

    def save(self, entry: TranslationMemoryEntry) -> TranslationMemoryEntry:
        """Insert or update a translation memory entry."""
        with self.db.transaction() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO translation_memory (
                    id, source_text, translation, language, context,
                    quality_score, usage_count, created_at, updated_at,
                    game_ids, provenance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, self._to_row(entry))
        return entry

    def get_by_id(self, entry_id: UUID) -> TranslationMemoryEntry | None:
        """Get TM entry by ID."""
        with self.db.connection() as conn:
            row = conn.fetchone("SELECT * FROM translation_memory WHERE id = ?", (str(entry_id),))
            return self._from_row(row) if row else None

    def get_by_source(self, source_text: str, language: str) -> list[TranslationMemoryEntry]:
        """Get TM entries by exact source text match."""
        with self.db.connection() as conn:
            rows = conn.fetchall(
                "SELECT * FROM translation_memory WHERE source_text = ? AND language = ? ORDER BY quality_score DESC, usage_count DESC",
                (source_text, language)
            )
            return [self._from_row(row) for row in rows]

    def search(self, query: str, language: str, limit: int = 20, min_quality: float = 0.0) -> list[TranslationMemoryEntry]:
        """Search TM entries by source text (fuzzy-like search via LIKE)."""
        with self.db.connection() as conn:
            rows = conn.fetchall(
                "SELECT * FROM translation_memory WHERE language = ? AND source_text LIKE ? AND quality_score >= ? ORDER BY quality_score DESC, usage_count DESC LIMIT ?",
                (language, f"%{query}%", min_quality, limit)
            )
            return [self._from_row(row) for row in rows]

    def get_all(self, language: str | None = None) -> list[TranslationMemoryEntry]:
        """Get all TM entries, optionally filtered by language."""
        with self.db.connection() as conn:
            if language:
                rows = conn.fetchall("SELECT * FROM translation_memory WHERE language = ? ORDER BY created_at DESC", (language,))
            else:
                rows = conn.fetchall("SELECT * FROM translation_memory ORDER BY created_at DESC")
            return [self._from_row(row) for row in rows]

    def increment_usage(self, entry_id: UUID) -> bool:
        """Increment usage count for a TM entry."""
        with self.db.transaction() as conn:
            cursor = conn.execute("UPDATE translation_memory SET usage_count = usage_count + 1 WHERE id = ?", (str(entry_id),))
            return cursor.rowcount > 0

    def delete(self, entry_id: UUID) -> bool:
        """Delete a TM entry."""
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM translation_memory WHERE id = ?", (str(entry_id),))
            return cursor.rowcount > 0

    def _to_row(self, entry: TranslationMemoryEntry) -> tuple:
        return (
            str(entry.id),
            entry.source_text,
            entry.translation,
            entry.language,
            entry.context,
            entry.quality_score,
            entry.usage_count,
            entry.created_at.isoformat(),
            entry.updated_at.isoformat(),
            json.dumps([str(g) for g in entry.game_ids]),
            entry.provenance.value,
        )

    def _from_row(self, row) -> TranslationMemoryEntry:
        return TranslationMemoryEntry(
            id=UUID(row['id']),
            source_text=row['source_text'],
            translation=row['translation'],
            language=row['language'],
            context=row['context'],
            quality_score=row['quality_score'],
            usage_count=row['usage_count'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            game_ids=[UUID(g) for g in json.loads(row['game_ids'])] if row['game_ids'] else [],
            provenance=TranslationProvenance(row['provenance']),
        )
