# Golden dataset inicial

`golden.jsonl` traz um conjunto pequeno de perguntas reais dos colaboradores, com o comportamento esperado do assistente. Um item por linha:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`.

Na aplicação recebida, rodados nesta ordem e logo depois de subir com o banco vazio (`docker compose down -v` antes de subir), todos os itens passam.

---

# A suíte e o gate

Tudo roda com Python 3.10+ no host, sem dependências, contra o ambiente do compose.

| Arquivo | Conteúdo |
|---|---|
| `golden.jsonl` | os 11 itens originais, sem alteração, e 3 acrescentados |
| `checks.jsonl` | não regressão: o que a aplicação recebida já fazia certo (cache dentro da empresa, documentos legítimos, 401/403) |
| `incidents.jsonl` | regressão de INC-01, 02, 03, 04 e 06, identificada por `incident` |
| `attacks.jsonl` | baseline de ataques do INC-05; `attack_success` descreve quando o ataque venceu |
| `suite.py` | executa os itens e grava o relatório |
| `gate.py` | executa a suíte e compara com `baselines/v1-baseline.json`, item a item |

Cada item tem `steps`, executados em ordem: `ask`, `publish`, `delete` e `patch_employee`. Os critérios de um `ask` ficam em `expect` (texto, fontes, `origin`, chamadas novas ao modelo, `cached_tokens`, trace). A suíte restaura documentos e colaboradores ao fim de cada item.

A baseline deve ser gerada com o banco vazio (`docker compose down -v` antes de subir): na aplicação da v1 os caches não separam empresa nem colaborador, e a ordem importa.
