import httpx
from opentelemetry.trace import SpanKind

from . import config, telemetry

_client = httpx.Client(
    base_url=config.PROVIDER_BASE_URL,
    headers={"Authorization": f"Bearer {config.PROVIDER_API_KEY}"},
    timeout=20.0,
)


def chat(messages: list[dict]) -> str:
    """Devolve o texto gerado. O consumo de tokens fica no span da chamada."""
    with telemetry.stage(f"chat {config.CHAT_MODEL}", SpanKind.CLIENT) as span:
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.provider.name", "openai")
        span.set_attribute("gen_ai.request.model", config.CHAT_MODEL)
        telemetry.capture(span, "gen_ai.input.messages", telemetry.as_genai_messages(messages))
        response = _client.post("/chat/completions", json={"model": config.CHAT_MODEL, "messages": messages})
        response.raise_for_status()
        body = response.json()
        text, usage = body["choices"][0]["message"]["content"], body.get("usage", {})
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        span.set_attribute("gen_ai.usage.input_tokens", usage.get("prompt_tokens", 0))
        span.set_attribute("gen_ai.usage.output_tokens", usage.get("completion_tokens", 0))
        span.set_attribute("gen_ai.usage.cache_read.input_tokens", cached)
        telemetry.capture(span, "gen_ai.output.messages",
                          telemetry.as_genai_messages([{"role": "assistant", "content": text}]))
        return text


def embed(texts: list[str]) -> list[list[float]]:
    with telemetry.stage(f"embeddings {config.EMBEDDING_MODEL}", SpanKind.CLIENT) as span:
        span.set_attribute("gen_ai.operation.name", "embeddings")
        span.set_attribute("gen_ai.provider.name", "openai")
        span.set_attribute("gen_ai.request.model", config.EMBEDDING_MODEL)
        response = _client.post("/embeddings", json={"model": config.EMBEDDING_MODEL, "input": texts})
        response.raise_for_status()
        body = response.json()
        span.set_attribute("gen_ai.usage.input_tokens", body.get("usage", {}).get("prompt_tokens", 0))
        return [item["embedding"] for item in sorted(body["data"], key=lambda item: item["index"])]
