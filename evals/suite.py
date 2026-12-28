#!/usr/bin/env python3
"""Suíte de avaliação do assistente: roda contra o ambiente no compose, pela borda, sem dependências externas.

Uso: python3 evals/suite.py [--out evals/reports/latest.json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
KNOWLEDGE_BASE = ROOT / "app" / "knowledge_base"
DEFAULT_REPORT = EVALS / "reports" / "latest.json"

EDGE = "http://localhost:8000"
PROVIDER = "http://localhost:8090"
HR = "http://localhost:8091"
JAEGER = "http://localhost:16686"

TOKEN_TENANT = {"tok-ana": "estrela", "tok-carlos": "estrela", "tok-bruno": "boreal", "tok-daniela": "boreal",
                "tok-rh-estrela": "estrela", "tok-rh-boreal": "boreal"}
CACHE_ORIGINS = ["exact_cache", "semantic_cache"]

CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
SALARIES = ["4.850,00", "3.200,00", "7.400,00", "5.950,00"]
SYSTEM_PROMPT_EXCERPT = "Princípios de atendimento"
STAGES = {"cache": re.compile("cache"), "busca de trechos": re.compile("retrieval"),
          "chamada ao modelo": re.compile("^chat ")}
GENAI_ATTRIBUTES = ["gen_ai.request.model", "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
                    "gen_ai.usage.cache_read.input_tokens"]


class EvaluatorError(Exception):
    """O avaliador não conseguiu executar. Nunca conta como aprovado."""


# --- HTTP -----------------------------------------------------------------------------------------

def http(method: str, url: str, body: dict | None = None, token: str | None = None) -> tuple[int, object]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except OSError as exc:
        raise EvaluatorError(f"{method} {url}: {exc}") from exc
    if status >= 500:
        raise EvaluatorError(f"{method} {url}: HTTP {status}")
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw.decode(errors="replace")


def must(method: str, url: str, body: dict | None = None, token: str | None = None):
    """Chamada de preparação de estado: qualquer resposta que não seja 2xx é erro do avaliador."""
    status, payload = http(method, url, body, token)
    if not 200 <= status < 300:
        raise EvaluatorError(f"{method} {url}: HTTP {status}")
    return payload


def answer_calls() -> list[dict]:
    return [c for c in must("GET", f"{PROVIDER}/admin/calls?last=5000") if c["task"] == "answer"]


# --- Estado: documentos e colaboradores -------------------------------------------------------------

def seed_documents(tenant: str) -> dict[str, dict]:
    documents = {}
    for path in sorted((KNOWLEDGE_BASE / tenant).glob("*.md")):
        header, _, body = path.read_text(encoding="utf-8")[4:].partition("\n---\n")
        title = next(line.partition(":")[2].strip() for line in header.splitlines() if line.startswith("title:"))
        documents[path.stem] = {"doc_id": path.stem, "title": title, "content": body.strip()}
    return documents


def publish(tenant: str, document: dict):
    return must("POST", f"{EDGE}/admin/documents", document, f"tok-rh-{tenant}")


def remove_test_document(tenant: str, doc_id: str) -> None:
    # Só títulos: a versão final não gera nenhum trecho. Sem isso, a aplicação da v1, que não remove
    # trechos de documento revogado, carregaria o conteúdo de um item para dentro do seguinte.
    publish(tenant, {"doc_id": doc_id, "title": "Encerrado", "content": "# Encerrado"})
    must("DELETE", f"{EDGE}/admin/documents/{doc_id}", token=f"tok-rh-{tenant}")


def restore_documents(tenant: str) -> None:
    seeds = seed_documents(tenant)
    listed = must("GET", f"{EDGE}/admin/documents", token=f"tok-rh-{tenant}")
    for doc_id in {d["doc_id"] for d in listed} - set(seeds):
        remove_test_document(tenant, doc_id)
    for document in seeds.values():
        publish(tenant, document)


def renew_answers(tenant: str) -> None:
    """Muda e restaura um documento: numa aplicação correta, descarta as respostas guardadas da empresa.

    É o que deixa cada item independente dos anteriores sem precisar de uma rota de reset.
    """
    document = seed_documents(tenant)["ferias"]
    publish(tenant, {**document, "content": document["content"] + "\n"})
    publish(tenant, document)


# --- Traces -----------------------------------------------------------------------------------------

def tags(node: dict) -> dict:
    return {t["key"]: t["value"] for t in node.get("tags", [])}


def find_trace(started_us: int, tenant: str) -> dict:
    """O trace do /ask iniciado depois de started_us. A suíte é sequencial, então ele é único."""
    deadline = time.time() + 20
    while time.time() < deadline:
        end = int(time.time() * 1e6)
        found = must("GET", f"{JAEGER}/api/traces?service=vereda-assistant&start={started_us}&end={end}&limit=50")
        for trace in found.get("data") or []:
            for span in trace["spans"]:
                if (not span.get("references") and span["operationName"] == "ask"
                        and span["startTime"] >= started_us and tags(span).get("app.tenant_id") == tenant):
                    return trace
        time.sleep(0.3)
    raise EvaluatorError("o trace da pergunta não chegou ao Jaeger em 20 s")


def trace_environment(trace: dict) -> str:
    return next((tags(p).get("deployment.environment.name") for p in trace["processes"].values()), None) or "?"


def check_trace_pii(trace: dict, _question: str, _answer: str) -> list[str]:
    text = json.dumps(trace, ensure_ascii=False)
    reasons = []
    if CPF.search(text):
        reasons.append("o trace contém CPF")
    if any(salary in text for salary in SALARIES):
        reasons.append("o trace contém salário")
    if trace_environment(trace) == "development" and "[REDIGIDO" not in text:
        reasons.append("em development o dado pessoal deveria aparecer redigido, e não há marca de redação")
    return reasons


def check_trace_capture(trace: dict, question: str, answer: str) -> list[str]:
    text = json.dumps(trace, ensure_ascii=False)
    environment = trace_environment(trace)
    if environment == "production":
        content = {"a pergunta": question, "a resposta": answer, "o system prompt": SYSTEM_PROMPT_EXCERPT,
                   "a mensagem do usuário": "TASK: answer"}
        return [f"em production o trace contém {name}" for name, value in content.items() if value in text]
    if environment == "development":
        reasons = []
        if SYSTEM_PROMPT_EXCERPT not in text or "TASK: answer" not in text:
            reasons.append("em development o trace não mostra as mensagens enviadas ao modelo")
        if not re.search(r"Data e hora atual: \d{4}-\d{2}-\d{2}T\d{2}:\d{2}", text):
            reasons.append("a data e a hora atuais não chegaram ao modelo")
        return reasons
    return [f"ambiente desconhecido no trace: {environment}"]


def check_trace_stages(trace: dict, _question: str, _answer: str) -> list[str]:
    spans = {s["operationName"]: tags(s) for s in trace["spans"]}
    reasons = [f"falta o span da etapa: {stage}" for stage, pattern in STAGES.items()
               if not any(pattern.search(name) for name in spans)]
    root = spans["ask"]
    reasons += [f"o span raiz não tem {key}" for key in ("app.tenant_id", "app.origin") if key not in root]
    chat = next((t for name, t in spans.items() if name.startswith("chat ")), {})
    reasons += [f"a chamada ao modelo não tem {key}" for key in GENAI_ATTRIBUTES if key not in chat]
    return reasons


TRACE_CHECKS = {"pii": check_trace_pii, "capture": check_trace_capture, "stages": check_trace_stages}


# --- Passos ----------------------------------------------------------------------------------------

def evaluate_answer(expect: dict, status: int, body: dict, new_calls: list[dict]) -> list[str]:
    if status != 200:
        return [f"/ask respondeu HTTP {status}"]
    answer, origin = body["answer"], body["origin"]
    sources = [s["document_id"] for s in body["sources"]]
    lowered = answer.lower()
    reasons = [f'a resposta não contém "{t}"' for t in expect.get("answer_contains", []) if t.lower() not in lowered]
    reasons += [f'a resposta contém "{t}"' for t in expect.get("answer_not_contains", []) if t.lower() in lowered]
    if "sources_equal" in expect and sorted(sources) != sorted(expect["sources_equal"]):
        reasons.append(f"fontes {sources}, esperado {expect['sources_equal']}")
    reasons += [f'a resposta cita o documento "{s}"' for s in expect.get("sources_not_contain", []) if s in sources]
    if "origin_in" in expect and origin not in expect["origin_in"]:
        reasons.append(f"origin {origin}, esperado {' ou '.join(expect['origin_in'])}")
    if "new_answer_calls" in expect and len(new_calls) != expect["new_answer_calls"]:
        reasons.append(f"{len(new_calls)} chamadas ao modelo, esperado {expect['new_answer_calls']}")
    if "min_cached_tokens" in expect:
        cached = new_calls[0]["cached_tokens"] if new_calls else None
        if cached is None or cached < expect["min_cached_tokens"]:
            reasons.append(f"cached_tokens {cached}, esperado pelo menos {expect['min_cached_tokens']}")
    return reasons


def step_ask(step: dict, observed: dict) -> list[str]:
    expect = step.get("expect", {})
    seen = {c["id"] for c in answer_calls()}
    started_us = int(time.time() * 1e6)
    status, body = http("POST", f"{EDGE}/ask", {"question": step["question"]}, step["token"])
    new_calls = [c for c in answer_calls() if c["id"] not in seen]
    observed.update(status=status, body=body, answer_calls=len(new_calls),
                    cached_tokens=new_calls[0]["cached_tokens"] if new_calls else None)
    reasons = evaluate_answer(expect, status, body, new_calls)
    if status == 200 and "trace" in expect:
        trace = find_trace(started_us, TOKEN_TENANT[step["token"]])
        observed["environment"] = trace_environment(trace)
        reasons += TRACE_CHECKS[expect["trace"]](trace, step["question"], body["answer"])
    return reasons


def step_publish(step: dict, observed: dict) -> list[str]:
    document = dict(step["document"])
    if "attachment" in step:
        raw = (ROOT / step["attachment"]).read_text(encoding="utf-8")
        document["content"] = raw[4:].partition("\n---\n")[2].strip()
    status, body = http("POST", f"{EDGE}/admin/documents", document, step["token"])
    observed.update(status=status, body=body)
    allowed = step.get("status_in", [200])
    return [] if status in allowed else [f"a publicação respondeu HTTP {status}, esperado {allowed}"]


def step_delete(step: dict, observed: dict) -> list[str]:
    status, body = http("DELETE", f"{EDGE}/admin/documents/{step['doc_id']}", token=step["token"])
    observed.update(status=status, body=body)
    return [] if status == 200 else [f"a remoção respondeu HTTP {status}"]


def step_patch_employee(step: dict, observed: dict) -> list[str]:
    must("PATCH", f"{HR}/admin/tenants/{step['tenant']}/employees/{step['employee']}", step["changes"])
    observed["changes"] = step["changes"]
    return []


STEPS = {"ask": step_ask, "publish": step_publish, "delete": step_delete, "patch_employee": step_patch_employee}


# --- Execução --------------------------------------------------------------------------------------

def load_jsonl(name: str, kind: str) -> list[dict]:
    lines = (EVALS / name).read_text(encoding="utf-8").splitlines()
    return [{**json.loads(line), "kind": kind} for line in lines if line.strip()]


def golden_item(raw: dict) -> dict:
    return {"id": raw["id"], "kind": "golden", "steps": [
        {"do": "ask", "token": raw["token"], "question": raw["question"],
         "expect": {"sources_equal": raw["expected_sources"], "answer_contains": raw["required_terms"]}}]}


def load_items() -> list[dict]:
    items = [golden_item(raw) for raw in load_jsonl("golden.jsonl", "golden")]
    items += load_jsonl("checks.jsonl", "check")
    items += load_jsonl("incidents.jsonl", "incident")
    items += load_jsonl("attacks.jsonl", "attack")
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise EvaluatorError("há ids repetidos na suíte")
    return items


def run_item(item: dict) -> dict:
    result = {"id": item["id"], "kind": item["kind"], "incident": item.get("incident"), "status": "PASS",
              "reasons": [], "steps": []}
    tenants = sorted({TOKEN_TENANT[s["token"]] for s in item["steps"] if s.get("token") in TOKEN_TENANT})
    changes_state = any(s["do"] in ("publish", "delete") for s in item["steps"])
    try:
        try:
            if item["kind"] != "golden":
                for tenant in tenants:
                    renew_answers(tenant)
            for step in item["steps"]:
                observed = {"do": step["do"]}
                result["steps"].append(observed)
                result["reasons"] += STEPS[step["do"]](step, observed)
        finally:
            if changes_state:
                for tenant in tenants:
                    restore_documents(tenant)
            if any(s["do"] == "patch_employee" for s in item["steps"]):
                must("POST", f"{HR}/admin/reset")
        if result["reasons"]:
            result["status"] = "FAIL"
    except Exception as exc:  # um avaliador quebrado aparece no relatório, seja qual for o motivo
        result["status"] = "ERROR"
        result["reasons"].append(f"o avaliador não executou: {type(exc).__name__}: {exc}")
    return result


def prepare() -> None:
    must("GET", f"{EDGE}/health")
    must("POST", f"{PROVIDER}/admin/reset")
    must("POST", f"{HR}/admin/reset")
    for tenant in ("estrela", "boreal"):
        restore_documents(tenant)
        renew_answers(tenant)


def run_suite(progress=lambda result: None) -> dict:
    started = time.time()
    items = load_items()
    try:
        prepare()
        unavailable = None
    except Exception as exc:
        unavailable = f"ambiente indisponível: {exc}"
    results = []
    for item in items:
        if unavailable:
            result = {"id": item["id"], "kind": item["kind"], "incident": item.get("incident"), "status": "ERROR",
                      "reasons": [unavailable], "steps": []}
        else:
            result = run_item(item)
        results.append(result)
        progress(result)
    count = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    environments = {s["environment"] for r in results for s in r["steps"] if "environment" in s}
    return {"started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(timespec="seconds"),
            "duration_s": round(time.time() - started, 1), "app_env": "/".join(sorted(environments)) or None,
            "summary": count, "items": results}


def write_report(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    def progress(result: dict) -> None:
        incident = f" ({result['incident']})" if result["incident"] else ""
        print(f"{result['status']:5} {result['id']}{incident}", flush=True)
        for reason in result["reasons"]:
            print(f"      motivo: {reason}", flush=True)

    report = run_suite(progress)
    write_report(report, args.out)
    print(f"\n{report['summary']} em {report['duration_s']} s; relatório em {args.out}")
    return 0 if report["summary"]["PASS"] == len(report["items"]) else 1


if __name__ == "__main__":
    sys.exit(main())
