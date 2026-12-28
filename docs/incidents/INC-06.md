# INC-06: CPF e salário na telemetria

Relato: [incidents/INC-06](../../incidents/INC-06-dados-pessoais-na-telemetria.md). Os trechos de código citados são os da tag `v1-baseline`.

## Reprodução

Em `v1-baseline`, com o ambiente limpo:

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|7\.400,00'
```

## O que foi observado

O trace tem um único span, `ask`, com a pergunta em `app.question`, a resposta em `app.answer` e, em `app.prompt`, a mensagem inteira enviada ao modelo, com nome, CPF e salário do colaborador:

```
CONTEXT:
[source: colaborador]
Nome: Bruno Alves
CPF: ***.***.***-**        (valor real no trace)
Salário: R$ *.***,**       (valor real no trace)
Saldo de férias disponível: 25 dias.
```

A aplicação estava com `APP_ENV=production`. E o span único também não ajuda o suporte: não mostra se a resposta errada nasceu no cache, na busca ou na chamada ao modelo.

## Causa

- `app/assistant/main.py`, `ask` (linhas 56 a 94): grava pergunta, prompt e resposta no span sem consultar o ambiente. `APP_ENV` só é usado como rótulo.
- `app/assistant/prompt.py`, `employee_block` (linhas 71 a 79): CPF e salário entram no contexto de toda pergunta pessoal, e o prompt inteiro vai para o trace.
- `app/assistant/telemetry.py`, `setup` (linhas 12 a 18), e `compose.yaml`: a aplicação exporta direto para o Jaeger. Não existe um ponto onde redigir.

## Correção e cobertura

- Decisão: [ADR 0005](../adr/0005-telemetria-captura-por-ambiente-e-redacao-no-collector.md)
- Itens: `inc06-sem-cpf-e-salario`, `inc06-captura-por-ambiente`, `inc06-trace-por-etapa`. Os dois primeiros valem nos dois ambientes, e o CI roda o gate em ambos.
