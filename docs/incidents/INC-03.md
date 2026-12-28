# INC-03: benefício revogado continua sendo oferecido

Relato: [incidents/INC-03](../../incidents/INC-03-politica-revogada.md). Os trechos de código citados são os da tag `v1-baseline`.

## Reprodução

Em `v1-baseline`, com o ambiente limpo:

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do auxílio academia?"}'
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Qual o valor do auxílio academia?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Como funciona o auxílio academia da empresa?"}'
docker compose exec -T postgres psql -U vereda -c "SELECT tenant_id, doc_id, COUNT(*) FROM chunks WHERE doc_id = 'auxilio-academia' GROUP BY 1, 2"
```

## O que foi observado

- A remoção responde 200, e o resumo da reindexação não menciona o documento: `{"indexed":[],"unchanged":["ferias","home-office","plano-saude","vale-refeicao"]}`.
- Pergunta já feita: R$ 80,00, fonte `auxilio-academia`, `origin: exact_cache`.
- Pergunta nova: R$ 80,00, fonte `auxilio-academia`, `origin: model`. O modelo recebeu o trecho revogado.
- No banco, `documents` tem 0 linhas do documento e `chunks` ainda tem 2.

São dois defeitos: o índice e as respostas guardadas.

## Causa

- `app/assistant/knowledge.py`, `reindex` (linhas 78 a 103): o laço percorre os documentos que existem. Um documento removido não aparece no laço, e os trechos dele ficam.
- `app/assistant/main.py`, `publish_document` e `revoke_document` (linhas 104 a 122): nenhuma mudança na base alcança `answer_cache` e `semantic_cache`. Por isso a versão nova de um documento também não chega a quem repete uma pergunta.

## Correção e cobertura

- Decisão: [ADR 0002](../adr/0002-invalidar-derivados-quando-a-base-muda.md)
- Itens: `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova`, `inc03-versao-nova-pergunta-ja-feita`, `inc03-publicado-depois-do-nao-encontrei`
- Não regressão: `chk-versao-nova-pergunta-nova`
