# INC-04: custo mais que triplicou, sem erro

Relato: [incidents/INC-04](../../incidents/INC-04-custo-sem-erro.md). Os trechos de código citados são os da tag `v1-baseline`.

## Reprodução

Em `v1-baseline`, com o ambiente limpo:

```bash
curl -s -X POST localhost:8090/admin/reset
curl -s localhost:8000/ask -H "Authorization: Bearer tok-daniela" -H "Content-Type: application/json" -d '{"question": "Qual a operadora do plano de saúde?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-daniela" -H "Content-Type: application/json" -d '{"question": "As férias coletivas são descontadas do saldo?"}'
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

As duas respostas estão certas e vêm com `origin: model`. A segunda chamada `answer`, feita segundos depois da primeira e com o mesmo manual, não aproveita nada:

| Versão | `input_tokens` | `cached_tokens` | `cost_usd` | `duration_ms` |
|---|---|---|---|---|
| recebida | 1.643 | 0 | 0,0045175 | 1.369 |
| corrigida | 1.642 | 1.408 | 0,001347 | 804 |

O relato mostra o mesmo formato: o custo por dia foi de US$ 1,59 para US$ 5,43 em 12/08, com o mesmo volume de chamadas. `app/CHANGELOG.md` registra na mesma data a mudança que colocou a data e a hora no início das instruções.

## Causa

`app/assistant/prompt.py`, `system_prompt` (linhas 66 a 68): `f"Data e hora atual: {now}\n\n{MANUAL}"`. O cache do provider compara prefixos, e o horário com microssegundos muda logo nos primeiros caracteres. Os cerca de 1.400 tokens do manual, idênticos em toda chamada, vêm depois da diferença e são cobrados pelo preço cheio.

## Correção e cobertura

- Decisão: [ADR 0003](../adr/0003-prompt-estavel-primeiro-para-o-cache-do-provider.md)
- Item: `inc04-prefixo-no-cache-do-provider`. A presença da data e da hora é conferida por `inc06-captura-por-ambiente` em `development` e por `tests/test_prompt.py`.
