# INC-01: colaborador da Boreal recebeu o benefício da Estrela

Relato: [incidents/INC-01](../../incidents/INC-01-beneficio-de-outra-empresa.md). Os trechos de código citados são os da tag `v1-baseline`.

## Reprodução

Em `v1-baseline`, com o ambiente limpo (`docker compose down -v && docker compose up -d --build --wait`):

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "qual é o valor do vale-refeição?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'
```

## O que foi observado

As três respostas são a mesma frase: "O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.", com a fonte `vale-refeicao`.

| Quem | `origin` |
|---|---|
| Ana (Estrela) | `model` |
| Bruno (Boreal), pergunta parafraseada | `semantic_cache` |
| Bruno (Boreal), pergunta idêntica | `exact_cache` |

A tabela `answer_cache` tem as colunas `cache_key`, `question`, `response` e `created_at`. Nenhuma identifica a empresa. A busca de trechos nem foi executada para o Bruno, por isso o teste do suporte na tabela `chunks` não achou nada.

## Causa

`app/assistant/cache.py`:

- `exact_key` (linhas 15 e 16): a chave é só o hash da pergunta normalizada.
- `get_semantic` (linhas 35 a 44): procura a pergunta mais parecida em toda a tabela, sem filtro de empresa.

A resposta depende da empresa, e a chave não.

## Correção e cobertura

- Decisão: [ADR 0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md)
- Itens: `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-parafraseado`, `inc01-operadora-estrela-depois-da-boreal`
- Não regressão (o cache continua valendo dentro da empresa): `chk-cache-exato-na-empresa`, `chk-cache-semantico-na-empresa`
