"""Configuration management for UMLS."""

from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import toml


@dataclass
class DatabaseConfig:
    """Database configuration."""
    path: Path = field(default_factory=lambda: Path("data/umls.db"))
    connection_pool_size: int = 5
    enable_wal: bool = True
    foreign_keys: bool = True


@dataclass
class LoggingConfig:
    """Logging configuration."""
    level: str = "INFO"
    file_path: Optional[Path] = field(default_factory=lambda: Path("logs/umls.log"))
    max_file_size_mb: int = 10
    backup_count: int = 5
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    console_output: bool = True


@dataclass
class UIConfig:
    """UI configuration."""
    theme: str = "system"  # system, light, dark
    language: str = "pt-BR"
    window_width: int = 1400
    window_height: int = 900
    remember_geometry: bool = True
    font_family: str = "JetBrains Mono"
    font_size: int = 10
    enable_animations: bool = True


@dataclass
class GamePathsConfig:
    """Game paths configuration."""
    default_game_dirs: list[Path] = field(default_factory=list)
    recent_games: list[Path] = field(default_factory=list)
    max_recent: int = 10


@dataclass
class ToolsConfig:
    """External tools configuration."""
    uabea_path: Optional[Path] = None
    assetstudio_path: Optional[Path] = None
    il2cppdumper_path: Optional[Path] = None
    dnspy_path: Optional[Path] = None
    ilspy_path: Optional[Path] = None
    bepinex_path: Optional[Path] = None
    melonloader_path: Optional[Path] = None
    use_wine: bool = False
    wine_prefix: Optional[Path] = None


@dataclass
class LocalizationConfig:
    """Localization configuration."""
    default_mode: str = "Auto"  # Auto, Asset, Runtime, Hybrid
    default_language: str = "pt-BR"
    supported_languages: list[str] = field(default_factory=lambda: ["pt-BR", "en-US", "es-ES", "fr-FR", "de-DE", "ja-JP", "zh-CN"])
    preserve_formatting: bool = True
    validate_placeholders: bool = True
    max_translation_length_ratio: float = 2.0


@dataclass
class ModLoaderConfig:
    """Mod loader configuration."""
    preferred_loader: str = "BepInEx"  # BepInEx, MelonLoader
    auto_install: bool = False
    backup_originals: bool = True
    verify_installation: bool = True


@dataclass
class NetworkConfig:
    """Network configuration."""
    timeout_seconds: int = 30
    max_retries: int = 3
    user_agent: str = "UMLS/0.1.0"
    proxy: Optional[str] = None


@dataclass
class UMLSConfig:
    """Main configuration container."""
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    ui: UIConfig = field(default_factory=UIConfig)
    game_paths: GamePathsConfig = field(default_factory=GamePathsConfig)
    tools: ToolsConfig = field(default_factory=ToolsConfig)
    localization: LocalizationConfig = field(default_factory=LocalizationConfig)
    mod_loader: ModLoaderConfig = field(default_factory=ModLoaderConfig)
    network: NetworkConfig = field(default_factory=NetworkConfig)
    
    # Internal
    config_dir: Path = field(default_factory=lambda: Path.home() / ".config" / "umls")
    config_file: Path = field(default_factory=lambda: Path.home() / ".config" / "umls" / "config.toml")
    
    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> UMLSConfig:
        """Load configuration from file."""
        config = cls()
        
        if config_path is None:
            config_path = config.config_file
        
        if config_path.exists():
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    data = toml.load(f)
                config._apply_dict(data)
            except Exception as e:
                # Log error but continue with defaults
                print(f"Warning: Failed to load config from {config_path}: {e}")
        
        return config
    
    def save(self, config_path: Optional[Path] = None) -> None:
        """Save configuration to file."""
        if config_path is None:
            config_path = self.config_file
        
        config_path.parent.mkdir(parents=True, exist_ok=True)
        
        data = self._to_dict()
        with open(config_path, 'w', encoding='utf-8') as f:
            toml.dump(data, f)
    
    def _to_dict(self) -> dict:  # type: ignore[return-value]
        """Convert config to dictionary for serialization."""
        def convert(obj):
            if isinstance(obj, Path):
                return str(obj)
            elif hasattr(obj, '__dataclass_fields__'):
                result = {}
                for field_name, field_def in obj.__dataclass_fields__.items():
                    value = getattr(obj, field_name)
                    # Skip internal fields
                    if field_name in ('config_dir', 'config_file'):
                        continue
                    result[field_name] = convert(value)
                return result
            elif isinstance(obj, list):
                return [convert(item) for item in obj]
            elif isinstance(obj, dict):
                return {k: convert(v) for k, v in obj.items()}
            else:
                return obj
        
        return convert(self)
    
    def _apply_dict(self, data: dict) -> None:
        """Apply dictionary values to config."""
        def set_nested(obj, path: str, value):
            parts = path.split('.')
            for part in parts[:-1]:
                obj = getattr(obj, part)
            setattr(obj, parts[-1], value)
        
        for key, value in data.items():
            if isinstance(value, dict):
                for sub_key, sub_value in value.items():
                    full_key = f"{key}.{sub_key}"
                    if isinstance(sub_value, dict):
                        for sub_sub_key, sub_sub_value in sub_value.items():
                            full_sub_key = f"{full_key}.{sub_sub_key}"
                            if isinstance(sub_sub_value, dict):
                                continue  # Too deep, skip
                            try:
                                set_nested(self, full_sub_key, sub_sub_value)
                            except AttributeError:
                                pass
                    else:
                        try:
                            set_nested(self, full_key, sub_value)
                        except AttributeError:
                            pass


# Global config instance
_config: Optional[UMLSConfig] = None


def get_config() -> UMLSConfig:
    """Get the global configuration instance."""
    global _config
    if _config is None:
        _config = UMLSConfig.load()
    return _config


def set_config(config: UMLSConfig) -> None:
    """Set the global configuration instance."""
    global _config
    _config = config


def reset_config() -> None:
    """Reset to default configuration."""
    global _config
    _config = UMLSConfig()