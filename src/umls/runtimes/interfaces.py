"""Runtime abstraction interfaces for Mono and IL2CPP.

These interfaces define the contract that runtime adapters must implement.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from uuid import UUID

from umls.domain.models import GameProfile, ScriptingBackend


@dataclass(frozen=True)
class AssemblyInfo:
    """Information about a managed assembly."""
    name: str
    path: Path
    size_bytes: int
    is_unity_engine: bool = False
    is_game_assembly: bool = False
    references: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TypeInfo:
    """Information about a type in an assembly."""
    full_name: str
    namespace: str
    name: str
    is_monoBehaviour: bool = False
    is_scriptableObject: bool = False
    is_serializable: bool = False
    fields: list['FieldInfo'] = field(default_factory=list)
    methods: list['MethodInfo'] = field(default_factory=list)


@dataclass(frozen=True)
class FieldInfo:
    """Information about a field."""
    name: str
    type_name: str
    is_public: bool
    is_static: bool
    is_serializable: bool
    attributes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MethodInfo:
    """Information about a method."""
    name: str
    return_type: str
    parameters: list['ParameterInfo']
    is_public: bool
    is_static: bool
    is_virtual: bool
    attributes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ParameterInfo:
    """Information about a method parameter."""
    name: str
    type_name: str


@dataclass(frozen=True)
class IL2CPPMetadataInfo:
    """Information extracted from IL2CPP metadata."""
    metadata_version: int
    type_count: int
    method_count: int
    field_count: int
    property_count: int
    string_literal_count: int
    image_count: int
    assembly_count: int


class IRuntimeAdapter(ABC):
    """Base interface for runtime-specific adapters."""
    
    @property
    @abstractmethod
    def scripting_backend(self) -> ScriptingBackend:
        """Returns the scripting backend this adapter handles."""
        pass
    
    @abstractmethod
    def detect(self, game_profile: GameProfile) -> bool:
        """Detect if this runtime adapter can handle the given game."""
        pass
    
    @abstractmethod
    def analyze(self, game_profile: GameProfile) -> GameProfile:
        """Analyze the game and enrich the profile with runtime-specific information."""
        pass
    
    @abstractmethod
    def get_assemblies(self, game_profile: GameProfile) -> list[AssemblyInfo]:
        """Get all managed assemblies for the game."""
        pass
    
    @abstractmethod
    def get_types(self, assembly_path: Path) -> list[TypeInfo]:
        """Get all types in an assembly."""
        pass
    
    @abstractmethod
    def find_localization_candidates(self, game_profile: GameProfile) -> list[TypeInfo]:
        """Find types/fields that are likely to contain localizable text."""
        pass
    
    @abstractmethod
    def validate_installation(self, game_profile: GameProfile) -> tuple[bool, list[str]]:
        """Validate that the runtime environment is properly set up.
        
        Returns:
            Tuple of (is_valid, list_of_issues)
        """
        pass


class IMonoRuntimeAdapter(IRuntimeAdapter):
    """Interface for Mono runtime operations."""
    
    @property
    def scripting_backend(self) -> ScriptingBackend:
        return ScriptingBackend.MONO
    
    @abstractmethod
    def get_mono_version(self, game_profile: GameProfile) -> str:
        """Get the Mono runtime version used by the game."""
        pass
    
    @abstractmethod
    def get_managed_directory(self, game_profile: GameProfile) -> Path:
        """Get the path to the Managed directory."""
        pass
    
    @abstractmethod
    def extract_assembly_metadata(self, assembly_path: Path) -> dict:
        """Extract detailed metadata from a managed assembly using Mono.Cecil."""
        pass
    
    @abstractmethod
    def supports_harmony(self, game_profile: GameProfile) -> bool:
        """Check if Harmony runtime patching is supported."""
        pass
    
    @abstractmethod
    def get_bepinex_compatibility(self, game_profile: GameProfile) -> dict:
        """Get BepInEx compatibility information for this game."""
        pass
    
    @abstractmethod
    def get_melonloader_compatibility(self, game_profile: GameProfile) -> dict:
        """Get MelonLoader compatibility information for this game."""
        pass


class IIL2CPPRuntimeAdapter(IRuntimeAdapter):
    """Interface for IL2CPP runtime operations."""
    
    @property
    def scripting_backend(self) -> ScriptingBackend:
        return ScriptingBackend.IL2CPP
    
    @abstractmethod
    def get_game_assembly_path(self, game_profile: GameProfile) -> Path:
        """Get the path to the GameAssembly native binary."""
        pass
    
    @abstractmethod
    def get_metadata_path(self, game_profile: GameProfile) -> Path:
        """Get the path to global-metadata.dat."""
        pass
    
    @abstractmethod
    def get_metadata_info(self, game_profile: GameProfile) -> IL2CPPMetadataInfo:
        """Get information about the IL2CPP metadata."""
        pass
    
    @abstractmethod
    def dump_metadata(self, game_profile: GameProfile, output_dir: Path) -> bool:
        """Dump IL2CPP metadata to pseudo-assemblies for analysis."""
        pass
    
    @abstractmethod
    def get_dummy_assemblies(self, game_profile: GameProfile) -> list[Path]:
        """Get paths to dumped dummy assemblies."""
        pass
    
    @abstractmethod
    def get_il2cpp_version(self, game_profile: GameProfile) -> str:
        """Get the IL2CPP version used by the game."""
        pass
    
    @abstractmethod
    def supports_il2cppinterop(self, game_profile: GameProfile) -> bool:
        """Check if Il2CppInterop is supported for this game."""
        pass
    
    @abstractmethod
    def get_bepinex_il2cpp_compatibility(self, game_profile: GameProfile) -> dict:
        """Get BepInEx IL2CPP compatibility information."""
        pass
    
    @abstractmethod
    def get_melonloader_il2cpp_compatibility(self, game_profile: GameProfile) -> dict:
        """Get MelonLoader IL2CPP compatibility information."""
        pass


class RuntimeAdapterFactory:
    """Factory for creating runtime adapters."""
    
    _mono_adapter: Optional[IMonoRuntimeAdapter] = None
    _il2cpp_adapter: Optional[IIL2CPPRuntimeAdapter] = None
    
    @classmethod
    def register_mono_adapter(cls, adapter: IMonoRuntimeAdapter) -> None:
        cls._mono_adapter = adapter
    
    @classmethod
    def register_il2cpp_adapter(cls, adapter: IIL2CPPRuntimeAdapter) -> None:
        cls._il2cpp_adapter = adapter
    
    @classmethod
    def get_mono_adapter(cls) -> Optional[IMonoRuntimeAdapter]:
        return cls._mono_adapter
    
    @classmethod
    def get_il2cpp_adapter(cls) -> Optional[IIL2CPPRuntimeAdapter]:
        return cls._il2cpp_adapter
    
    @classmethod
    def get_adapter_for_backend(cls, backend: ScriptingBackend) -> Optional[IRuntimeAdapter]:
        if backend == ScriptingBackend.MONO:
            return cls._mono_adapter
        elif backend == ScriptingBackend.IL2CPP:
            return cls._il2cpp_adapter
        return None
    
    @classmethod
    def detect_and_get_adapter(cls, game_profile: GameProfile) -> Optional[IRuntimeAdapter]:
        """Detect the game's scripting backend and return the appropriate adapter."""
        # Try IL2CPP first (more specific detection)
        if cls._il2cpp_adapter and cls._il2cpp_adapter.detect(game_profile):
            return cls._il2cpp_adapter
        # Then Mono
        if cls._mono_adapter and cls._mono_adapter.detect(game_profile):
            return cls._mono_adapter
        return None