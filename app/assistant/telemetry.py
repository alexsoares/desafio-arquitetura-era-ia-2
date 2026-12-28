"""Traces da aplicação, exportados por OTLP/HTTP para o Collector."""

import json
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from . import config


def setup() -> None:
    resource = Resource.create({"service.name": config.OTEL_SERVICE_NAME,
                                "deployment.environment.name": config.APP_ENV})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=f"{config.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces")
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=1000))
    trace.set_tracer_provider(provider)


tracer = trace.get_tracer("assistant")


@contextmanager
def stage(name: str, kind: SpanKind = SpanKind.INTERNAL, **attributes):
    """Um span por etapa. A mensagem de uma exceção pode trazer conteúdo, então só o tipo dela é registrado."""
    with tracer.start_as_current_span(name, kind=kind, record_exception=False, set_status_on_exception=False) as span:
        try:
            yield span
        except Exception as exc:
            span.set_attribute("error.type", type(exc).__name__)
            span.set_status(Status(StatusCode.ERROR))
            raise


def capture(span: Span, key: str, content: str) -> None:
    """Único caminho para pôr conteúdo (pergunta, mensagens, resposta) num trace. O ambiente decide."""
    if config.CAPTURE_CONTENT:
        span.set_attribute(key, content)


def as_genai_messages(messages: list[dict]) -> str:
    return json.dumps([{"role": m["role"], "parts": [{"type": "text", "content": m["content"]}]} for m in messages],
                      ensure_ascii=False)
