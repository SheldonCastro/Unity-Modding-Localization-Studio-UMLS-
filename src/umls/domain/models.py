"""Core domain models for UMLS.

These are the fundamental data structures that represent the domain concepts.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional
from uuid import UUID, uuid4


class ScriptingBackend(Enum):
    """Unity scripting backend type."""
    MONO = "Mono"
    IL2CPP = "IL2CPP"
    UNKNOWN = "Unknown"


class LocalizationMode(Enum):
    """Localization strategy mode."""
    ASSET = "Asset"
    RUNTIME = "Runtime"
    HYBRID = "Hybrid"
    AUTO = "Auto"


class GameProfileStatus(Enum):
    """Game detection/analysis status."""
    DETECTED = "Detected"
    ANALYZING = "Analyzing"
    ANALYZED = "Analyzed"
    ERROR = "Error"
    UNSUPPORTED = "Unsupported"


class TranslationStatus(Enum):
    """Translation record status."""
    NEW = "New"
    TRANSLATED = "Translated"
    NEEDS_REVIEW = "NeedsReview"
    APPROVED = "Approved"
    REJECTED = "Rejected"
    OUTDATED = "Outdated"


class TranslationProvenance(Enum):
    """Source of translation."""
    MANUAL = "Manual"
    IMPORTED = "Imported"
    MACHINE = "Machine"
    LLM = "LLM"
    MEMORY = "Memory"
    INHERITED = "Inherited"


class ValidationState(Enum):
    """Translation validation state."""
    PENDING = "Pending"
    PASSED = "Passed"
    FAILED = "Failed"
    WARNING = "Warning"
    SKIPPED = "Skipped"


@dataclass(frozen=True)
class GameProfile:
    """Represents a detected Unity game with its properties."""
    
    id: UUID = field(default_factory=uuid4)
    game_root: Path = field(default_factory=Path)
    executable_name: str = ""
    executable_path: Path = field(default_factory=Path)
    
    # Unity identification
    unity_version: str = ""
    unity_version_confidence: float = 0.0
    scripting_backend: ScriptingBackend = ScriptingBackend.UNKNOWN
    
    # Architecture/Platform
    architecture: str = ""  # x86, x86_64, arm64
    platform: str = ""      # Windows, Linux, macOS
    
    # Paths to key directories/files
    managed_path: Optional[Path] = None
    il2cpp_path: Optional[Path] = None
    asset_paths: list[Path] = field(default_factory=list)
    streaming_assets_path: Optional[Path] = None
    
    # Existing mod loaders
    existing_loaders: list[str] = field(default_factory=list)
    
    # Evidence and diagnostics
    evidence: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    
    # Status
    status: GameProfileStatus = GameProfileStatus.DETECTED
    detected_at: datetime = field(default_factory=datetime.now)
    analyzed_at: Optional[datetime] = None
    
    def __post_init__(self):
        # Convert string paths to Path objects
        if isinstance(self.game_root, str):
            object.__setattr__(self, 'game_root', Path(self.game_root))
        if isinstance(self.executable_path, str):
            object.__setattr__(self, 'executable_path', Path(self.executable_path))
        if isinstance(self.managed_path, str):
            object.__setattr__(self, 'managed_path', Path(self.managed_path))
        if isinstance(self.il2cpp_path, str):
            object.__setattr__(self, 'il2cpp_path', Path(self.il2cpp_path))
        if isinstance(self.streaming_assets_path, str):
            object.__setattr__(self, 'streaming_assets_path', Path(self.streaming_assets_path))
        if isinstance(self.asset_paths, list) and self.asset_paths:
            object.__setattr__(self, 'asset_paths', [Path(p) if isinstance(p, str) else p for p in self.asset_paths])


@dataclass(frozen=True)
class TranslationRecord:
    """A single translation entry with full provenance and context."""
    
    # Identity
    id: UUID = field(default_factory=uuid4)
    stable_id: str = ""  # Stable identifier across game versions
    
    # Game context
    game_id: UUID = field(default_factory=uuid4)
    game_version: str = ""
    
    # Source location
    asset_path: str = ""
    object_id: int = 0
    component_type: str = ""
    field_name: str = ""
    source: str = ""
    
    # Translation
    translation: str = ""
    language: str = "pt-BR"
    
    # Context for disambiguation
    context: str = ""
    context_hash: str = ""
    
    # Metadata
    status: TranslationStatus = TranslationStatus.NEW
    validation_state: ValidationState = ValidationState.PENDING
    provenance: TranslationProvenance = TranslationProvenance.MANUAL
    
    # Provenance details
    translator: str = ""
    translation_memory_id: Optional[UUID] = None
    glossary_entries: list[str] = field(default_factory=list)
    
    # Timestamps
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    reviewed_at: Optional[datetime] = None
    
    # Update survival
    previous_stable_ids: list[str] = field(default_factory=list)
    migration_notes: str = ""
    
    # Formatting preservation
    formatting_tokens: list[str] = field(default_factory=list)
    placeholder_pattern: str = ""


@dataclass(frozen=True)
class AssetReference:
    """Reference to a Unity asset containing translatable content."""
    
    id: UUID = field(default_factory=uuid4)
    game_id: UUID = field(default_factory=uuid4)
    file_path: str = ""
    file_type: str = ""  # assets, resS, resource, unity3d, AssetBundle
    asset_type: str = ""  # TextMeshPro, Text, ScriptableObject, MonoBehaviour, etc.
    
    # Content info
    object_count: int = 0
    translatable_count: int = 0
    size_bytes: int = 0
    
    # Metadata
    unity_version: str = ""
    platform: str = ""
    checksum: str = ""
    
    # Status
    indexed: bool = False
    indexed_at: Optional[datetime] = None
    extraction_errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GlossaryEntry:
    """A glossary term with translation."""
    
    id: UUID = field(default_factory=uuid4)
    source_term: str = ""
    translation: str = ""
    language: str = "pt-BR"
    context: str = ""
    notes: str = ""
    case_sensitive: bool = False
    match_whole_word: bool = True
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    usage_count: int = 0


@dataclass(frozen=True)
class TranslationMemoryEntry:
    """Translation memory entry for reuse."""
    
    id: UUID = field(default_factory=uuid4)
    source_text: str = ""
    translation: str = ""
    language: str = "pt-BR"
    context: str = ""
    quality_score: float = 1.0
    usage_count: int = 0
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    game_ids: list[UUID] = field(default_factory=list)
    provenance: TranslationProvenance = TranslationProvenance.MANUAL


# Type aliases for clarity
GameId = UUID
TranslationId = UUID
AssetId = UUID
GlossaryId = UUID
MemoryId = UUID