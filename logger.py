import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from pii_redactor import redact_pii_dict

class StructuredJsonFormatter(logging.Formatter):
    """Custom logging formatter that outputs log records as structured JSON with PII redaction."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "line": record.lineno,
        }

        # Include extra payload if present
        if hasattr(record, "payload") and isinstance(record.payload, dict):
            log_entry["payload"] = record.payload

        if hasattr(record, "trace_id"):
            log_entry["trace_id"] = record.trace_id

        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        # Apply PII Redaction across all logged fields
        sanitized_entry = redact_pii_dict(log_entry)
        return json.dumps(sanitized_entry)


def get_logger(name: str = "meal_concierge") -> logging.Logger:
    """Configures and returns a structured JSON logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        handler = logging.StreamHandler()
        handler.setFormatter(StructuredJsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    return logger

logger = get_logger()

def log_event(event_name: str, payload: Optional[Dict[str, Any]] = None, level: int = logging.INFO, trace_id: Optional[str] = None):
    """Helper function to log structured events with PII redaction."""
    extra = {"payload": payload or {}, "trace_id": trace_id or "default_trace"}
    logger.log(level, f"EVENT: {event_name}", extra=extra)
