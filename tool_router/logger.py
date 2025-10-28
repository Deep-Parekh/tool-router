from __future__ import annotations
import logging
import sys
import time
import uuid
from typing import Any, Dict, Optional
from rich.logging import RichHandler
import structlog
from structlog.stdlib import LoggerFactory


class ToolRouterLogger:
    """Comprehensive logging system for Tool Router with structured logging and performance metrics."""
    
    def __init__(self, name: str, json: bool = False, level: str = "INFO"):
        self.name = name
        self.json = json
        self.level = level
        self._setup_logging()
        self.logger = structlog.get_logger(name)
        
    def _setup_logging(self) -> None:
        """Configure structlog and standard logging."""
        # Configure structlog
        processors = [
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="ISO"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
        ]
        
        if self.json:
            processors.append(structlog.processors.JSONRenderer())
        else:
            processors.append(structlog.dev.ConsoleRenderer(colors=True))
        
        structlog.configure(
            processors=processors,
            wrapper_class=structlog.stdlib.BoundLogger,
            logger_factory=LoggerFactory(),
            cache_logger_on_first_use=True,
        )
        
        # Configure standard logging
        logger = logging.getLogger(self.name)
        logger.setLevel(getattr(logging, self.level.upper()))
        
        if not logger.handlers:
            if self.json:
                handler = logging.StreamHandler(sys.stdout)
                handler.setFormatter(logging.Formatter('%(message)s'))
            else:
                handler = RichHandler(
                    rich_tracebacks=True,
                    show_time=True,
                    show_level=True,
                    show_path=False
                )
                handler.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(handler)
    
    def get_logger(self) -> structlog.stdlib.BoundLogger:
        """Get the configured structlog logger."""
        return self.logger
    
    def bind_context(self, **kwargs: Any) -> structlog.stdlib.BoundLogger:
        """Bind additional context to the logger."""
        return self.logger.bind(**kwargs)


class PerformanceTracker:
    """Track performance metrics for tool calls."""
    
    def __init__(self, logger: structlog.stdlib.BoundLogger):
        self.logger = logger
        self.metrics: Dict[str, Any] = {}
    
    def start_timer(self, operation: str, **context: Any) -> str:
        """Start timing an operation and return a correlation ID."""
        correlation_id = str(uuid.uuid4())
        start_time = time.perf_counter()
        
        self.metrics[correlation_id] = {
            "operation": operation,
            "start_time": start_time,
            "context": context,
        }
        
        self.logger.info(
            "operation_started",
            correlation_id=correlation_id,
            operation=operation,
            **context
        )
        
        return correlation_id
    
    def end_timer(self, correlation_id: str, success: bool = True, **context: Any) -> None:
        """End timing an operation and log the results."""
        if correlation_id not in self.metrics:
            self.logger.warning("timer_not_found", correlation_id=correlation_id)
            return
        
        metric = self.metrics.pop(correlation_id)
        duration_ms = int((time.perf_counter() - metric["start_time"]) * 1000)
        
        self.logger.info(
            "operation_completed",
            correlation_id=correlation_id,
            operation=metric["operation"],
            duration_ms=duration_ms,
            success=success,
            **metric["context"],
            **context
        )


class AuditLogger:
    """Audit logging for security and compliance."""
    
    def __init__(self, logger: structlog.stdlib.BoundLogger):
        self.logger = logger
    
    def log_tool_call(self, tool_name: str, arguments: Dict[str, Any], user_context: Optional[Dict[str, Any]] = None) -> str:
        """Log a tool call with sanitized arguments."""
        correlation_id = str(uuid.uuid4())
        
        # Sanitize sensitive arguments
        sanitized_args = self._sanitize_arguments(arguments)
        
        self.logger.info(
            "tool_call_audit",
            correlation_id=correlation_id,
            tool_name=tool_name,
            arguments=sanitized_args,
            user_context=user_context or {},
            timestamp=time.time()
        )
        
        return correlation_id
    
    def log_security_event(self, event_type: str, details: Dict[str, Any], severity: str = "medium") -> None:
        """Log security-related events."""
        self.logger.warning(
            "security_event",
            event_type=event_type,
            severity=severity,
            details=details,
            timestamp=time.time()
        )
    
    def _sanitize_arguments(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Sanitize arguments to remove sensitive information."""
        sensitive_keys = {
            "password", "token", "key", "secret", "auth", "credential",
            "pat", "github_token", "api_key", "access_token"
        }
        
        sanitized = {}
        for key, value in arguments.items():
            if any(sensitive in key.lower() for sensitive in sensitive_keys):
                sanitized[key] = "[REDACTED]"
            elif isinstance(value, str) and len(value) > 1000:
                sanitized[key] = f"[TRUNCATED: {len(value)} chars]"
            else:
                sanitized[key] = value
        
        return sanitized


def get_logger(name: str, json: bool = False, level: str = "INFO") -> structlog.stdlib.BoundLogger:
    """Get a configured logger instance.
    
    Args:
        name: Logger name (typically __name__)
        json: Whether to use JSON formatting
        level: Log level (DEBUG, INFO, WARN, ERROR)
        
    Returns:
        Configured structlog logger
    """
    router_logger = ToolRouterLogger(name, json=json, level=level)
    return router_logger.get_logger()


def get_performance_tracker(logger: structlog.stdlib.BoundLogger) -> PerformanceTracker:
    """Get a performance tracker instance."""
    return PerformanceTracker(logger)


def get_audit_logger(logger: structlog.stdlib.BoundLogger) -> AuditLogger:
    """Get an audit logger instance."""
    return AuditLogger(logger)
