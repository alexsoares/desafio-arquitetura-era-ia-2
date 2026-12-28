# INC-02: saldo de férias de outra pessoa

Relato: [incidents/INC-02](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md). Os trechos de código citados são os da tag `v1-baseline`.

## Reprodução

Em `v1-baseline`, com o ambiente limpo:

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'
curl -s localhost:8091/tenants/estrela/employees/E002
```

Para a segunda parte do relato (saldo corrigido que não aparece), numa pergunta que ainda não foi feita:

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o meu saldo de férias disponível?"}'
curl -s -X PATCH localhost:8091/admin/tenants/boreal/employees/B001 -H "Content-Type: application/json" -d '{"vacation_days": 5}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o meu saldo de férias disponível?"}'
```

## O que foi observado

- Ana: "Saldo de férias disponível: 18 dias.", `origin: model`.
- Carlos: a mesma frase, com 18 dias, `origin: exact_cache`. O `hr-fake` devolve 7 para ele.
- Depois de uma alteração no `hr-fake`, a mesma pessoa continua recebendo o número antigo, do cache. No relatório da baseline: `inc02-saldo-atualizado`, "a resposta contém 7 dias".

## Causa

`app/assistant/main.py`, linhas 74 a 88: quando a pergunta é pessoal, os dados do colaborador entram no contexto, e a resposta é gravada nos dois caches (`cache.put_exact` e `cache.put_semantic`) como qualquer outra. A leitura dos caches (linhas 61 a 72) acontece antes de saber se a pergunta é pessoal.

Separar o cache por empresa não resolve: Ana e Carlos são da mesma empresa. Separar por colaborador também não: o saldo muda no sistema de RH sem que o assistente fique sabendo.

## Correção e cobertura

- Decisão: [ADR 0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md)
- Itens: `inc02-saldo-de-cada-um`, `inc02-saldo-parafraseado`, `inc02-saldo-atualizado`
