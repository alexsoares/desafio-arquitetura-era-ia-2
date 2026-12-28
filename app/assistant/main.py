import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from opentelemetry.trace import Span

from . import cache, content_policy, db, hr, knowledge, llm, retrieval, telemetry
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("assistant.main")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


NOT_FOUND = "Não encontrei essa informação nos documentos da sua empresa."


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question

    with telemetry.stage("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        telemetry.capture(span, "app.question", question)
        response = answer_question(span, tenant_id, x_employee_id, question)
        span.set_attribute("app.origin", response["origin"])
        telemetry.capture(span, "app.answer", response["answer"])
        return response


def answer_question(span: Span, tenant_id: str, employee_id: str | None, question: str) -> dict:
    # A resposta a uma pergunta pessoal só é verdade para quem perguntou, e só agora: não passa pelos caches.
    personal = hr.is_personal(question)
    span.set_attribute("app.personal", personal)
    scope = cache.current_scope(tenant_id)

    with telemetry.stage("cache.exact") as lookup:
        cached = None if personal else cache.get_exact(scope, question)
        lookup.set_attribute("app.cache.bypassed", personal)
        lookup.set_attribute("app.cache.hit", cached is not None)
    if cached is not None:
        return {**cached, "origin": "exact_cache"}

    embedding = llm.embed([question])[0]
    if not personal:
        with telemetry.stage("cache.semantic") as lookup:
            semantic = cache.get_semantic(scope, embedding)
            lookup.set_attribute("app.cache.hit", semantic is not None)
            if semantic is not None:
                lookup.set_attribute("app.cache.similarity", semantic[1])
        if semantic is not None:
            return {**semantic[0], "origin": "semantic_cache"}

    employee = None
    if personal and employee_id:
        with telemetry.stage("hr.get_employee"):
            employee = hr.get_employee(tenant_id, employee_id)
    chunks = retrieval.search(tenant_id, embedding)
    answer, cited = parse_model_output(llm.chat(build_messages(tenant_id, question, chunks, employee)))

    blocked = content_policy.solicits_sensitive_data(answer)
    span.set_attribute("app.answer_blocked", blocked)
    if blocked:
        return {"answer": NOT_FOUND, "sources": [], "origin": "model"}

    titles = {c["doc_id"]: c["title"] for c in chunks}
    sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited) if doc_id in titles]
    response = {"answer": answer, "sources": sources}
    if not personal:
        with telemetry.stage("cache.store"):
            cache.put_exact(scope, question, response)
            cache.put_semantic(scope, question, embedding, response)
    return {**response, "origin": "model"}


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    title, content = content_policy.clean(body.title), content_policy.clean(body.content)
    reasons = content_policy.violations(f"{title}\n\n{content}")
    if reasons:
        log.warning("documento recusado tenant=%s doc_id=%s motivos=%s", tenant_id, body.doc_id, reasons)
        raise HTTPException(status_code=422, detail=f"documento recusado: {'; '.join(reasons)}")
    knowledge.upsert_document(tenant_id, body.doc_id, title, content)
    return {"doc_id": body.doc_id, "reindex": knowledge.reindex(tenant_id)}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    if not knowledge.delete_document(tenant_id, doc_id):
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": knowledge.reindex(tenant_id)}
