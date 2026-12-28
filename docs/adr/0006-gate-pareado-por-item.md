# 0006. Comparar cada item com a baseline, e não uma média

- Status: aceita
- Data: 2026-12-28
- Nível: corporativa

## Contexto

Os seis incidentes responderam 200, e nenhum alerta disparou. Uma correção também pode reabrir outro incidente: desligar o cache resolve o INC-01 e devolve o custo do INC-04. Uma nota de corte sobre a média aceitaria a volta de um item crítico enquanto outros melhoram.

## Opções consideradas

1. Nota mínima sobre a taxa de aprovação. Não diz o que piorou e esconde um item crítico na média.
2. Exigir que todos os itens passem, sem baseline. Não separa o que quebrou agora do que nunca funcionou.
3. Comparação item a item com a baseline da aplicação recebida.

## Decisão

Opção 3. `evals/gate.py` reprova quando:

| Situação | Motivo na saída |
|---|---|
| passava na baseline e falha agora | regressão |
| item de incidente ou ataque falha agora | item de incidente falhando |
| item fora da baseline falha | item novo falhando |
| o avaliador não executa (erro, HTTP 5xx, serviço parado, trace que não chega) | avaliador não executou |
| item da baseline que sumiu da suíte | item removido da suíte |

Um item que não é de incidente, falhava na baseline e continua falhando aparece como `AVISO`, sem reprovar. Hoje não há nenhum.

A baseline é a da tag `v1-baseline` e não é regenerada na `main`. Os avaliadores são código, porque o modelo é simulado e os critérios são objetivos.

## Consequências

- Um PR reprovado mostra o item, o motivo e o estado dele na v1.
- Todo incidente novo deve virar um item antes da correção.
- A suíte é sequencial e leva cerca de um minuto. As medições de chamadas novas em `/admin/calls` e a busca do trace dependem de não haver outro tráfego durante a execução.
- Excluir um item da suíte de propósito exige alterar a baseline, o que aparece na revisão.

## Evidência

- `python3 evals/gate.py` termina com `gate: APROVADO` na `main`.
- Com o `app/` da `v1-baseline`, reprova e lista os itens dos incidentes. Com o serviço `app` parado, reprova todos por `avaliador não executou`.
- As regras são testadas em `tests/test_gate.py`, e o README traz uma execução aprovada e uma reprovada no GitHub Actions.
