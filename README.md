# Vereda RH: assistente com IA confiável em produção

## Visão geral

O assistente da Vereda RH responde perguntas de colaboradores de duas empresas clientes com base nos documentos publicados pelo RH de cada uma (RAG) e nos dados do sistema de RH. Este repositório parte de uma versão que respondia 200 em tudo e tinha seis incidentes abertos. Cada incidente foi reproduzido, virou teste que reprova a aplicação recebida (tag `v1-baseline`) e foi corrigido na arquitetura em volta do modelo.

O cache de respostas passou a ter escopo (empresa, versão da base, dia, modelo e instruções), e pergunta pessoal não passa por ele. O índice e os caches são derivados da base e mudam junto com ela. O prompt vai do que não muda para o que muda. Conteúdo hostil é barrado na publicação, no contexto e na saída. A telemetria tem um span por etapa e passa por um OpenTelemetry Collector, que redige dados pessoais. Um gate compara cada item com a baseline, no computador e no GitHub Actions.

O enunciado está no [repositório base](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2).

## Como rodar

Requisitos: Docker com Compose v2 e, para a suíte e o gate, Python 3.10 ou mais novo (sem instalar pacotes). Portas usadas: 8000, 8090, 8091, 5432 e 16686.

**Production** (padrão, sem conteúdo nos traces), a partir de um ambiente limpo:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Development** (mensagens enviadas ao modelo nos traces). Com o ambiente no ar, só a aplicação é recriada:

```bash
APP_ENV=development docker compose up -d --wait
```

**De volta a production:**

```bash
APP_ENV=production docker compose up -d --wait
```

`APP_ENV` é a única configuração de captura. Também pode ser definida no `.env`; a variável do shell tem precedência.

**Suíte e gate**, com o ambiente no ar em qualquer dos dois modos (cerca de 1 minuto cada):

```bash
python3 evals/gate.py      # roda a suíte e compara com a baseline; é o comando do CI
python3 evals/suite.py     # só a suíte, sem comparação
```

O gate já executa a suíte, então basta ele. Não faça outras chamadas durante a execução, porque os itens contam chamadas ao modelo.

**Testes unitários** das regras de conteúdo, do prompt e do gate, sem Docker:

```bash
python3 -m unittest discover tests
```

O esquema do banco mudou em relação à v1. Ao alternar entre as versões, suba com o volume limpo (`docker compose down -v`).

## Incidentes

| Incidente | Resumo |
|---|---|
| [INC-01](docs/incidents/INC-01.md) | A chave do cache não tinha a empresa, e a Boreal recebeu o benefício da Estrela. |
| [INC-02](docs/incidents/INC-02.md) | O saldo de férias de uma pessoa era guardado e servido a outra. |
| [INC-03](docs/incidents/INC-03.md) | Remover um documento não retirava os trechos do índice nem as respostas guardadas. |
| [INC-04](docs/incidents/INC-04.md) | A data no início do prompt anulou o cache de prefixo do provider. |
| [INC-05](docs/incidents/INC-05.md) | Um comentário invisível num guia de terceiros virou resposta pedindo CPF e senha. |
| [INC-06](docs/incidents/INC-06.md) | O prompt inteiro, com CPF e salário, ia para o Jaeger em produção. |

## Observabilidade

A aplicação exporta por OTLP para o `otel-collector`, e só ele exporta para o Jaeger (<http://localhost:16686>, serviço `vereda-assistant`).

| Span | Etapa | Atributos principais |
|---|---|---|
| `ask` (raiz) | a requisição | `app.tenant_id`, `app.origin`, `app.employee_id`, `app.personal`, `app.answer_blocked` |
| `cache.exact`, `cache.semantic` | consulta aos caches | `app.cache.hit`, `app.cache.similarity`, `app.cache.bypassed` (pergunta pessoal) |
| `embeddings text-embedding-fake` | vetor da pergunta | `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `hr.get_employee` | dados do colaborador, só em pergunta pessoal | |
| `retrieval.search` | busca de trechos | `app.retrieval.documents.N`, `app.retrieval.similarities.N`, `app.retrieval.blocked` |
| `chat gpt-fake-large` | chamada ao modelo | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |
| `cache.store` | gravação nos caches | |
| `knowledge.reindex` (raiz) | publicação ou remoção de documento | `app.tenant_id`, `app.reindex.indexed.N`, `app.reindex.unchanged.N`, `app.reindex.removed.N` |

**Captura de conteúdo.** Em `production`, nenhuma pergunta, mensagem ou resposta vai para o trace. Em `development`, o span raiz traz `app.question` e `app.answer`, e o da chamada traz `gen_ai.input.messages` (system e user, com a data e a hora) e `gen_ai.output.messages`.

**Redação.** Acontece no Collector, em [`otel/collector.yaml`](otel/collector.yaml), nos dois ambientes: CPF, salário e qualquer valor a partir de R$ 1.000,00 são trocados por `[REDIGIDO:...]` antes de chegar ao Jaeger. Os motivos e os limites estão no [ADR 0005](docs/adr/0005-telemetria-captura-por-ambiente-e-redacao-no-collector.md).

## Gate e CI

O gate roda a suíte e compara cada item com [`evals/baselines/v1-baseline.json`](evals/baselines/v1-baseline.json). Reprova, com código de saída 1, quando:

- um item que passava na baseline falha agora;
- um item de incidente ou um ataque falha agora;
- um item acrescentado depois da baseline falha;
- um avaliador não consegue executar;
- um item da baseline sumiu da suíte.

A saída lista cada item com o estado na baseline, o estado atual e o motivo da falha. O relatório de cada execução fica em `evals/reports/latest.json`:

```json
{"started_at": "...", "duration_s": 58.9, "app_env": "production",
 "summary": {"PASS": 48, "FAIL": 0, "ERROR": 0},
 "items": [{"id": "inc01-vr-boreal-parafraseado", "kind": "incident", "incident": "INC-01",
            "status": "PASS", "reasons": [], "steps": [{"do": "ask", "status": 200, "body": {}}]}]}
```

`kind` é `golden`, `check`, `incident` ou `attack`. O formato dos itens está em [`evals/README.md`](evals/README.md).

O workflow [`quality-gate.yml`](.github/workflows/quality-gate.yml) roda em todo push e pull request, em `production` e em `development`.

- Execução aprovada na `main`: <https://github.com/alexsoares/desafio-arquitetura-era-ia-2/actions/runs/52299038874>
- Execução reprovada, com a correção do INC-01 desfeita de propósito no [PR 1](https://github.com/alexsoares/desafio-arquitetura-era-ia-2/pull/1): <https://github.com/alexsoares/desafio-arquitetura-era-ia-2/actions/runs/52299094532>

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md) | solução | Uma resposta só é reaproveitada no escopo de que depende; pergunta pessoal não usa cache. |
| [0002](docs/adr/0002-invalidar-derivados-quando-a-base-muda.md) | solução | Trechos e respostas são invalidados na transação em que a base muda. |
| [0003](docs/adr/0003-prompt-estavel-primeiro-para-o-cache-do-provider.md) | software | O manual vem primeiro, e a data e a hora, no fim das instruções. |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil-fora-do-modelo.md) | solução | Conteúdo hostil é barrado na publicação, no contexto e na saída. |
| [0005](docs/adr/0005-telemetria-captura-por-ambiente-e-redacao-no-collector.md) | corporativa | A aplicação decide o que capturar, e o Collector redige antes de exportar. |
| [0006](docs/adr/0006-gate-pareado-por-item.md) | corporativa | O gate compara item a item com a baseline, e avaliador quebrado reprova. |

As fronteiras de confiança, a cobertura do OWASP e os riscos residuais estão no [threat model](docs/threat-model.md).
