# 0003. Montar o prompt do que não muda para o que muda

- Status: aceita
- Data: 2026-12-28
- Nível: software
- Incidente: INC-04

## Contexto

O provider cobra a 10% a entrada que repete o prefixo de uma chamada recente, a partir de 1.024 tokens. A feature de 12/08 colocou a data e a hora no início das instruções, e o aproveitamento foi a zero ([INC-04](../incidents/INC-04.md)). O manual, igual para todas as empresas, tem cerca de 1.400 tokens dos 1.650 de uma chamada típica.

## Opções consideradas

1. Retirar a data e a hora. Desfaz uma feature que o produto pediu.
2. Arredondar o horário para a hora ou o dia. O prefixo ainda quebra a cada virada, e o modelo deixa de receber a hora atual.
3. Data e hora na mensagem do usuário. Funciona, mas mistura informação da plataforma com pergunta e documentos, que não são confiáveis.
4. Data e hora no fim da mensagem de sistema, depois do manual.

## Decisão

Opção 4. A ordem é manual, data e hora, pergunta, empresa e contexto.

## Consequências

- Melhora: o prefixo é o mesmo para todas as empresas, então uma pergunta da Estrela aquece o cache para a Boreal.
- O manual precisa continuar sem nada variável e com pelo menos 1.024 tokens. `tests/test_prompt.py` verifica as duas coisas.
- O cache do provider dura 5 minutos: a primeira chamada depois de um intervalo maior paga o preço cheio.

## Evidência

- Item `inc04-prefixo-no-cache-do-provider`: `cached_tokens` era 0 na baseline e agora é 1.408.
- Mesma pergunta, em `/admin/calls`: de US$ 0,0045175 para US$ 0,001347 por chamada, e de 1.369 ms para 804 ms.
- A data e a hora continuam chegando ao modelo: em `development`, `inc06-captura-por-ambiente` as procura no trace.
