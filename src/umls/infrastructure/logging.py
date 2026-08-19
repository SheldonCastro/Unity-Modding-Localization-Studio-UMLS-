"""Structured logging infrastructure for UMLS."""

from __future__ import annotations

import json
import logging
import logging.handlers
import sys
import threading
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path

from umls.core.config import get_config


class LogFormat(Enum):
    """Log output format."""
    TEXT = "text"
    JSON = "json"


class LogLevel(Enum):
    """Log levels matching stdlib logging."""
    DEBUG = logging.DEBUG
    INFO = logging.INFO
    WARNING = logging.WARNING
    ERROR = logging.ERROR
    CRITICAL = logging.CRITICAL


# Context variables for structured logging
_game_id_var: ContextVar[str | None] = ContextVar("game_id", default=None)
_operation_var: ContextVar[str | None] = ContextVar("operation", default=None)
_correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)


@dataclass
class LogContext:
    """Context for structured logging."""
    game_id: str | None = None
    operation: str | None = None
    correlation_id: str | None = None
    extra: dict = field(default_factory=dict)

    def __enter__(self):
        self._tokens = []
        if self.game_id:
            self._tokens.append(_game_id_var.set(self.game_id))
        if self.operation:
            self._tokens.append(_operation_var.set(self.operation))
        if self.correlation_id:
            self._tokens.append(_correlation_id_var.set(self.correlation_id))
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        for token in self._tokens:
            if token.var is _game_id_var:
                _game_id_var.reset(token)
            elif token.var is _operation_var:
                _operation_var.reset(token)
            elif token.var is _correlation_id_var:
                _correlation_id_var.reset(token)


class JsonFormatter(logging.Formatter):
    """JSON formatter for structured logs."""

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Add context variables
        game_id = _game_id_var.get()
        operation = _operation_var.get()
        correlation_id = _correlation_id_var.get()

        if game_id:
            log_data["game_id"] = game_id
        if operation:
            log_data["operation"] = operation
        if correlation_id:
            log_data["correlation_id"] = correlation_id

        # Add extra fields from record
        for key, value in record.__dict__.items():
            if key not in {
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "lineno", "funcName", "created",
                "msecs", "relativeCreated", "thread", "threadName",
                "processName", "process", "message", "exc_info", "exc_text",
                "stack_info", "getMessage"
            }:
                log_data[key] = value

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """Human-readable text formatter with context."""

    def __init__(self, fmt: str | None = None):
        if fmt is None:
            fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        super().__init__(fmt, datefmt="%Y-%m-%d %H:%M:%S")

    def format(self, record: logging.LogRecord) -> str:
        # Add context to message
        parts = []

        game_id = _game_id_var.get()
        operation = _operation_var.get()
        correlation_id = _correlation_id_var.get()

        if game_id:
            parts.append(f"game_id={game_id}")
        if operation:
            parts.append(f"op={operation}")
        if correlation_id:
            parts.append(f"corr={correlation_id}")

        if parts:
            context_str = " [" + " ".join(parts) + "]"
            record.msg = f"{record.getMessage()}{context_str}"

        return super().format(record)


class LoggingManager:
    """Manages logging configuration and handlers."""

    _instance: LoggingManager | None = None
    _lock = threading.Lock()

    def __init__(self):
        self._configured = False
        self._handlers: list[logging.Handler] = []

    @classmethod
    def get_instance(cls) -> LoggingManager:
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        with cls._lock:
            if cls._instance is not None:
                cls._instance.shutdown()
                cls._instance = None

    def configure(self, config=None) -> None:
        """Configure logging from UMLSConfig."""
        if config is None:
            config = get_config()

        log_config = config.logging

        # Clear existing handlers
        self.shutdown()

        # Root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(getattr(logging, log_config.level.upper()))

        # Console handler
        if log_config.console_output:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(getattr(logging, log_config.level.upper()))
            console_handler.setFormatter(TextFormatter())
            root_logger.addHandler(console_handler)
            self._handlers.append(console_handler)

        # File handler with rotation
        if log_config.file_path:
            file_path = Path(log_config.file_path)
            file_path.parent.mkdir(parents=True, exist_ok=True)

            file_handler = logging.handlers.RotatingFileHandler(
                log_config.file_path,
                maxBytes=log_config.max_file_size_mb * 1024 * 1024,
                backupCount=log_config.backup_count,
                encoding="utf-8"
            )
            file_handler.setLevel(getattr(logging, log_config.level.upper()))

            # Use JSON format for file logs
            file_handler.setFormatter(JsonFormatter())
            root_logger.addHandler(file_handler)
            self._handlers.append(file_handler)

        # Suppress noisy third-party loggers
        logging.getLogger("urllib3").setLevel(logging.WARNING)
        logging.getLogger("PIL").setLevel(logging.WARNING)
        logging.getLogger("PySide6").setLevel(logging.WARNING)

        self._configured = True

    def get_logger(self, name: str) -> logging.Logger:
        """Get a logger instance."""
        if not self._configured:
            self.configure()
        return logging.getLogger(name)

    def shutdown(self) -> None:
        """Shutdown all handlers."""
        for handler in self._handlers:
            handler.close()
        self._handlers.clear()
        self._configured = False

    def set_level(self, level: LogLevel | str) -> None:
        """Change log level for all handlers."""
        if isinstance(level, str):
            level = LogLevel[level.upper()]
        numeric_level = level.value

        root_logger = logging.getLogger()
        root_logger.setLevel(numeric_level)
        for handler in self._handlers:
            handler.setLevel(numeric_level)


# Convenience functions
def get_logger(name: str) -> logging.Logger:
    """Get a logger instance."""
    return LoggingManager.get_instance().get_logger(name)


def log_context(
    game_id: str | None = None,
    operation: str | None = None,
    correlation_id: str | None = None,
    **extra
) -> LogContext:
    """Create a logging context."""
    return LogContext(
        game_id=game_id,
        operation=operation,
        correlation_id=correlation_id,
        extra=extra
    )


def configure_logging(config=None) -> None:
    """Configure logging system."""
    LoggingManager.get_instance().configure(config)


def shutdown_logging() -> None:
    """Shutdown logging system."""
    LoggingManager.get_instance().shutdown()


# Auto-configure on import
configure_logging()
