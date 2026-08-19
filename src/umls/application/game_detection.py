"""Game detection service for identifying Unity games and their properties."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from umls.database.repositories import GameProfileRepository
from umls.domain.models import GameProfile, GameProfileStatus, ScriptingBackend
from umls.runtimes.interfaces import RuntimeAdapterFactory


@dataclass
class DetectionEvidence:
    """Evidence collected during game detection."""
    has_managed_dir: bool = False
    has_game_assembly: bool = False
    has_global_metadata: bool = False
    has_mono_bleeding_edge: bool = False
    has_unity_player_dll: bool = False
    managed_dll_count: int = 0
    asset_files: list[str] = field(default_factory=list)
    app_info_content: str = ""
    boot_config_content: str = ""
    executable_name: str = ""
    executable_size: int = 0
    warnings: list[str] = field(default_factory=list)


@dataclass
class GameDetectionResult:
    """Result of game detection."""
    profile: GameProfile
    evidence: DetectionEvidence
    confidence: float
    warnings: list[str]


class GameDetectionService:
    """Service for detecting and analyzing Unity games."""

    # Known Unity version patterns in assets
    UNITY_VERSION_PATTERNS = [
        r'Unity version: (\d+\.\d+\.\w+)',
        r'unity_(\d+_\d+_\w+)',
        r'version: (\d{4}\.\d+\.\w+)',
    ]

    # Common Unity executable names
    UNITY_EXECUTABLE_PATTERNS = [
        r'.*\.exe$',
        r'.*\.app$',
        r'^.*$',  # Linux executables (no extension)
    ]

    def __init__(self, repository: GameProfileRepository | None = None):
        self.repository = repository or GameProfileRepository.create()

    def detect_game(self, game_path: Path) -> GameDetectionResult:
        """Detect a Unity game at the given path."""
        game_path = game_path.resolve()

        if not game_path.exists():
            raise ValueError(f"Game path does not exist: {game_path}")

        # Find executable
        executable = self._find_executable(game_path)
        if not executable:
            raise ValueError(f"No executable found in: {game_path}")

        # Collect evidence
        evidence = self._collect_evidence(game_path, executable)

        # Determine scripting backend
        backend = self._determine_backend(evidence, game_path)

        # Detect Unity version
        unity_version, version_confidence = self._detect_unity_version(evidence, game_path)

        # Determine architecture/platform
        architecture, platform = self._detect_architecture_platform(executable, evidence)

        # Find asset paths
        asset_paths = self._find_asset_paths(game_path)

        # Find managed/il2cpp paths
        managed_path, il2cpp_path = self._find_runtime_paths(game_path, backend)

        # Find streaming assets
        streaming_assets_path = self._find_streaming_assets(game_path)

        # Detect existing loaders
        existing_loaders = self._detect_existing_loaders(game_path)

        # Create profile
        profile = GameProfile(
            game_root=game_path,
            executable_name=executable.name,
            executable_path=executable,
            unity_version=unity_version,
            unity_version_confidence=version_confidence,
            scripting_backend=backend,
            architecture=architecture,
            platform=platform,
            managed_path=managed_path,
            il2cpp_path=il2cpp_path,
            asset_paths=asset_paths,
            streaming_assets_path=streaming_assets_path,
            existing_loaders=existing_loaders,
            evidence=self._evidence_to_dict(evidence),
            warnings=evidence.warnings if hasattr(evidence, 'warnings') else [],
            status=GameProfileStatus.DETECTED,
        )

        # Calculate overall confidence
        confidence = self._calculate_confidence(evidence, unity_version != "", backend != ScriptingBackend.UNKNOWN)

        return GameDetectionResult(
            profile=profile,
            evidence=evidence,
            confidence=confidence,
            warnings=profile.warnings,
        )

    def detect_and_save(self, game_path: Path) -> GameProfile:
        """Detect game and save profile to database."""
        result = self.detect_game(game_path)

        # Check if profile already exists
        existing = self.repository.get_by_executable(result.profile.executable_path)
        if existing:
            # Create new profile with existing ID and detected_at
            profile = GameProfile(
                id=existing.id,
                game_root=result.profile.game_root,
                executable_name=result.profile.executable_name,
                executable_path=result.profile.executable_path,
                unity_version=result.profile.unity_version,
                unity_version_confidence=result.profile.unity_version_confidence,
                scripting_backend=result.profile.scripting_backend,
                architecture=result.profile.architecture,
                platform=result.profile.platform,
                managed_path=result.profile.managed_path,
                il2cpp_path=result.profile.il2cpp_path,
                asset_paths=result.profile.asset_paths,
                streaming_assets_path=result.profile.streaming_assets_path,
                existing_loaders=result.profile.existing_loaders,
                evidence=result.profile.evidence,
                warnings=result.profile.warnings,
                status=result.profile.status,
                detected_at=existing.detected_at,
                analyzed_at=result.profile.analyzed_at,
            )
        else:
            profile = result.profile

        saved = self.repository.save(profile)
        return saved

    def analyze_game(self, profile: GameProfile) -> GameProfile:
        """Perform deep analysis using runtime adapters."""
        adapter = RuntimeAdapterFactory.detect_and_get_adapter(profile)
        if adapter:
            analyzed = adapter.analyze(profile)
            self.repository.save(analyzed)
            return analyzed

        # Fallback: basic analysis - create new profile with updated status
        analyzed = GameProfile(
            id=profile.id,
            game_root=profile.game_root,
            executable_name=profile.executable_name,
            executable_path=profile.executable_path,
            unity_version=profile.unity_version,
            unity_version_confidence=profile.unity_version_confidence,
            scripting_backend=profile.scripting_backend,
            architecture=profile.architecture,
            platform=profile.platform,
            managed_path=profile.managed_path,
            il2cpp_path=profile.il2cpp_path,
            asset_paths=profile.asset_paths,
            streaming_assets_path=profile.streaming_assets_path,
            existing_loaders=profile.existing_loaders,
            evidence=profile.evidence,
            warnings=profile.warnings,
            status=GameProfileStatus.ANALYZED,
            detected_at=profile.detected_at,
            analyzed_at=datetime.now(),
        )
        self.repository.save(analyzed)
        return analyzed

    def _find_executable(self, game_path: Path) -> Path | None:
        """Find the game executable."""
        # Check for .exe files (Windows)
        exes = list(game_path.glob("*.exe"))
        if exes:
            # Prefer non-CrashHandler, non-UnityPlayer
            for exe in exes:
                if "CrashHandler" not in exe.name and "UnityPlayer" not in exe.name:
                    return exe
            return exes[0]

        # Check for .app bundles (macOS)
        apps = list(game_path.glob("*.app"))
        if apps:
            return apps[0]

        # Check for Linux executables (no extension, executable bit)
        for item in game_path.iterdir():
            if item.is_file() and item.stat().st_mode & 0o111:
                # Heuristic: not a known data file
                if not any(item.name.endswith(ext) for ext in ['.dll', '.so', '.dat', '.assets', '.resS', '.resource', '.unity3d', '.json', '.txt', '.lnk']):
                    return item

        return None

    def _collect_evidence(self, game_path: Path, executable: Path) -> DetectionEvidence:
        """Collect evidence from game directory."""
        evidence = DetectionEvidence()
        evidence.executable_name = executable.name
        evidence.executable_size = executable.stat().st_size

        data_dir = game_path / f"{executable.stem}_Data"
        if not data_dir.exists():
            # Try common alternative
            data_dirs = list(game_path.glob("*_Data"))
            if data_dirs:
                data_dir = data_dirs[0]

        if data_dir.exists():
            # Check Managed directory
            managed_dir = data_dir / "Managed"
            evidence.has_managed_dir = managed_dir.exists()
            if evidence.has_managed_dir:
                dlls = list(managed_dir.glob("*.dll"))
                evidence.managed_dll_count = len(dlls)

            # Check for MonoBleedingEdge
            evidence.has_mono_bleeding_edge = (data_dir / "MonoBleedingEdge").exists()
            if not evidence.has_mono_bleeding_edge:
                evidence.has_mono_bleeding_edge = (game_path / "MonoBleedingEdge").exists()

            # Check for IL2CPP files
            evidence.has_game_assembly = (data_dir / "GameAssembly.dll").exists() or (data_dir / "GameAssembly.so").exists()
            # Also check game root for GameAssembly (some games put it there)
            if not evidence.has_game_assembly:
                evidence.has_game_assembly = (game_path / "GameAssembly.dll").exists() or (game_path / "GameAssembly.so").exists()
            evidence.has_global_metadata = (data_dir / "il2cpp_data" / "Metadata" / "global-metadata.dat").exists()

            # Check UnityPlayer.dll
            evidence.has_unity_player_dll = (data_dir / "UnityPlayer.dll").exists()

            # Collect asset files
            asset_extensions = ['.assets', '.resS', '.resource', '.unity3d', '.dat']
            for ext in asset_extensions:
                evidence.asset_files.extend([f.name for f in data_dir.glob(f"*{ext}")])

            # Read app.info
            app_info = data_dir / "app.info"
            if app_info.exists():
                evidence.app_info_content = app_info.read_text(encoding='utf-8', errors='ignore').strip()

            # Read boot.config
            boot_config = data_dir / "boot.config"
            if boot_config.exists():
                evidence.boot_config_content = boot_config.read_text(encoding='utf-8', errors='ignore').strip()

        return evidence

    def _determine_backend(self, evidence: DetectionEvidence, game_path: Path) -> ScriptingBackend:
        """Determine scripting backend from evidence."""
        # Strong indicators for IL2CPP
        if evidence.has_game_assembly and evidence.has_global_metadata:
            return ScriptingBackend.IL2CPP

        # Strong indicators for Mono
        if evidence.has_managed_dir and evidence.managed_dll_count > 0:
            return ScriptingBackend.MONO

        # Check for MonoBleedingEdge (Mono)
        if evidence.has_mono_bleeding_edge:
            return ScriptingBackend.MONO

        # Check data directory structure
        data_dir = game_path / f"{Path(evidence.executable_name).stem}_Data"
        if data_dir.exists():
            if (data_dir / "Managed").exists() and any((data_dir / "Managed").glob("*.dll")):
                return ScriptingBackend.MONO
            if (data_dir / "il2cpp_data").exists():
                return ScriptingBackend.IL2CPP

        return ScriptingBackend.UNKNOWN

    def _detect_unity_version(self, evidence: DetectionEvidence, game_path: Path) -> tuple[str, float]:
        """Detect Unity version from evidence."""
        # Try app.info first
        if evidence.app_info_content:
            version = self._extract_version_from_text(evidence.app_info_content)
            if version:
                return version, 0.9

        # Try boot.config
        if evidence.boot_config_content:
            version = self._extract_version_from_text(evidence.boot_config_content)
            if version:
                return version, 0.7

        # Try reading from assets (would need asset reader)
        # For now, return unknown
        return "", 0.0

    def _extract_version_from_text(self, text: str) -> str | None:
        """Extract Unity version from text using patterns."""
        for pattern in self.UNITY_VERSION_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                version = match.group(1)
                # Normalize version format
                version = version.replace('_', '.')
                return version
        return None

    def _detect_architecture_platform(self, executable: Path, evidence: DetectionEvidence) -> tuple[str, str]:
        """Detect architecture and platform."""
        # Platform detection
        if executable.suffix == '.exe':
            platform = "Windows"
        elif executable.suffix == '.app':
            platform = "macOS"
        else:
            platform = "Linux"

        # Architecture detection (heuristic)
        # For now, assume x86_64 for 64-bit
        architecture = "x86_64"

        # Could check PE/ELF headers for more accuracy
        return architecture, platform

    def _find_asset_paths(self, game_path: Path) -> list[Path]:
        """Find all asset file paths."""
        asset_paths = []
        data_dirs = list(game_path.glob("*_Data"))

        for data_dir in data_dirs:
            for ext in ['.assets', '.resS', '.resource', '.unity3d']:
                asset_paths.extend(data_dir.glob(f"*{ext}"))

        return sorted(asset_paths)

    def _find_runtime_paths(self, game_path: Path, backend: ScriptingBackend) -> tuple[Path | None, Path | None]:
        """Find managed and il2cpp paths."""
        data_dirs = list(game_path.glob("*_Data"))
        if not data_dirs:
            return None, None

        data_dir = data_dirs[0]

        if backend == ScriptingBackend.MONO:
            managed = data_dir / "Managed"
            return managed if managed.exists() else None, None

        if backend == ScriptingBackend.IL2CPP:
            il2cpp = data_dir / "il2cpp_data"
            return None, il2cpp if il2cpp.exists() else None

        # Unknown - check both
        managed = data_dir / "Managed"
        il2cpp = data_dir / "il2cpp_data"
        return (
            managed if managed.exists() else None,
            il2cpp if il2cpp.exists() else None
        )

    def _find_streaming_assets(self, game_path: Path) -> Path | None:
        """Find StreamingAssets directory."""
        data_dirs = list(game_path.glob("*_Data"))
        for data_dir in data_dirs:
            streaming = data_dir / "StreamingAssets"
            if streaming.exists():
                return streaming
        return None

    def _detect_existing_loaders(self, game_path: Path) -> list[str]:
        """Detect existing mod loaders."""
        loaders = []
        data_dirs = list(game_path.glob("*_Data"))

        for data_dir in data_dirs:
            # BepInEx
            if (data_dir / "BepInEx").exists() or (game_path / "BepInEx").exists():
                loaders.append("BepInEx")

            # MelonLoader
            if (data_dir / "MelonLoader").exists() or (game_path / "MelonLoader").exists():
                loaders.append("MelonLoader")

            # Check for doorstop (BepInEx IL2CPP)
            if (data_dir / "doorstop_config.ini").exists():
                if "BepInEx" not in loaders:
                    loaders.append("BepInEx (doorstop)")

        return loaders

    def _evidence_to_dict(self, evidence: DetectionEvidence) -> dict[str, Any]:
        """Convert evidence to dictionary for storage."""
        return {
            "has_managed_dir": evidence.has_managed_dir,
            "has_game_assembly": evidence.has_game_assembly,
            "has_global_metadata": evidence.has_global_metadata,
            "has_mono_bleeding_edge": evidence.has_mono_bleeding_edge,
            "has_unity_player_dll": evidence.has_unity_player_dll,
            "managed_dll_count": evidence.managed_dll_count,
            "asset_files": evidence.asset_files,
            "app_info_content": evidence.app_info_content,
            "boot_config_content": evidence.boot_config_content,
            "executable_name": evidence.executable_name,
            "executable_size": evidence.executable_size,
        }

    def _calculate_confidence(self, evidence: DetectionEvidence, has_version: bool, has_backend: bool) -> float:
        """Calculate overall detection confidence."""
        confidence = 0.0

        # Base confidence from backend detection
        if has_backend:
            confidence += 0.4

        # Version detection
        if has_version:
            confidence += 0.3

        # Evidence quality
        if evidence.has_managed_dir and evidence.managed_dll_count > 10:
            confidence += 0.15

        if evidence.has_game_assembly and evidence.has_global_metadata:
            confidence += 0.15

        return min(confidence, 1.0)


def detect_game_at_path(game_path: Path) -> GameDetectionResult:
    """Convenience function to detect a game."""
    service = GameDetectionService()
    return service.detect_game(game_path)


def detect_and_save_game(game_path: Path) -> GameProfile:
    """Convenience function to detect and save a game."""
    service = GameDetectionService()
    return service.detect_and_save(game_path)
