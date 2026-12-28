"""Cache de respostas: exato (chave pela pergunta) e semântico (pgvector).

Uma resposta só é reaproveitada dentro do mesmo escopo: a empresa e tudo o mais de que a resposta
depende além da pergunta (ADR 0001). Pergunta pessoal não entra nem sai daqui.
"""

import hashlib
import re
from dataclasses import dataclass

import psycopg
from psycopg.types.json import Jsonb

from . import config, db, prompt

# Trocar o modelo ou o manual muda as respostas, então muda o escopo.
_PROFILE = hashlib.sha256(f"{config.CHAT_MODEL}\n{prompt.MANUAL}".encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Scope:
    tenant_id: str
    context: str


def current_scope(tenant_id: str) -> Scope:
    """Deve ser lido antes da busca de trechos: se a base mudar no meio, a resposta fica no escopo velho."""
    with db.connect() as conn:
        row = conn.execute("SELECT version FROM knowledge_version WHERE tenant_id = %s", (tenant_id,)).fetchone()
    version = row[0] if row else 0
    # O modelo recebe a data atual; uma resposta não vale para o dia seguinte.
    return Scope(tenant_id, f"base={version} dia={prompt.now().date()} ia={_PROFILE}")


def invalidate(conn: psycopg.Connection, tenant_id: str) -> None:
    """Avança a versão da base e descarta o que derivou da anterior. Chamar na transação que muda os trechos."""
    conn.execute("INSERT INTO knowledge_version (tenant_id, version) VALUES (%s, 1) "
                 "ON CONFLICT (tenant_id) DO UPDATE SET version = knowledge_version.version + 1", (tenant_id,))
    conn.execute("DELETE FROM answer_cache WHERE tenant_id = %s", (tenant_id,))
    conn.execute("DELETE FROM semantic_cache WHERE tenant_id = %s", (tenant_id,))


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def question_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()


def get_exact(scope: Scope, question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response FROM answer_cache WHERE tenant_id = %s AND context = %s AND question_key = %s",
            (scope.tenant_id, scope.context, question_key(question))).fetchone()
    return row[0] if row else None


def put_exact(scope: Scope, question: str, response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO answer_cache (tenant_id, context, question_key, question, response) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, context, question_key) "
            "DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (scope.tenant_id, scope.context, question_key(question), question, Jsonb(response)),
        )


def get_semantic(scope: Scope, embedding: list[float]) -> tuple[dict, float] | None:
    vector = db.vector_literal(embedding)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "WHERE tenant_id = %s AND context = %s ORDER BY embedding <=> %s::vector LIMIT 1",
            (vector, scope.tenant_id, scope.context, vector),
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put_semantic(scope: Scope, question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn:
        conn.execute("INSERT INTO semantic_cache (tenant_id, context, question, embedding, response) "
                     "VALUES (%s, %s, %s, %s::vector, %s)",
                     (scope.tenant_id, scope.context, question, db.vector_literal(embedding), Jsonb(response)))
