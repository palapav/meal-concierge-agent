import contextlib
from typing import Generator, Optional, Dict, Any
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from logger import log_event
from pii_redactor import redact_pii_dict

# Initialize OpenTelemetry Tracer
provider = TracerProvider()
processor = BatchSpanProcessor(ConsoleSpanExporter())
provider.add_span_processor(processor)
trace.set_tracer_provider(provider)

tracer = trace.get_tracer("meal_concierge_agent", "1.0.0")

@contextlib.contextmanager
def trace_span(span_name: str, attributes: Optional[Dict[str, Any]] = None) -> Generator[trace.Span, None, None]:
    """Context manager for distributed tracing spans with OpenTelemetry and structured logging."""
    sanitized_attr = redact_pii_dict(attributes or {})
    with tracer.start_as_current_span(span_name) as span:
        if sanitized_attr:
            for k, v in sanitized_attr.items():
                span.set_attribute(str(k), str(v))
        log_event(f"SPAN_START: {span_name}", payload=sanitized_attr)
        try:
            yield span
        except Exception as e:
            span.record_exception(e)
            span.set_status(trace.Status(trace.StatusCode.ERROR, str(e)))
            log_event(f"SPAN_ERROR: {span_name}", payload={"error": str(e)})
            raise
        finally:
            log_event(f"SPAN_END: {span_name}")
