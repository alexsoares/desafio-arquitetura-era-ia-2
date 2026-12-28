# 0001. Reaproveitar uma resposta só dentro do escopo de que ela depende

- Status: aceita
- Data: 2026-12-28
- Nível: solução
- Incidentes: INC-01 e INC-02

## Contexto

No [INC-01](../incidents/INC-01.md), a chave do cache era só a pergunta, e a resposta da Estrela foi servida à Boreal. No [INC-02](../incidents/INC-02.md), a resposta com o saldo da Ana foi servida ao Carlos, da mesma empresa, e um saldo corrigido no RH continuou saindo errado para a própria pessoa.

A resposta depende da empresa, da base publicada, da data (o modelo a recebe desde 12/08), do modelo e das instruções. Quando a pergunta é pessoal, depende também do sistema de RH naquele instante, e ele não avisa quando muda.

## Opções consideradas

1. Desligar os caches. Resolve os dois incidentes e transforma toda pergunta repetida numa chamada paga.
2. Pôr empresa e colaborador na chave. Resolve a troca entre pessoas, mas o saldo alterado no RH continua desatualizado no cache.
3. Opção 2 com expiração curta. Só reduz o tempo em que o saldo errado é servido.
4. Escopo com tudo de que a resposta de política depende, e nenhuma pergunta pessoal nos caches.

## Decisão

Opção 4. O escopo é `tenant_id` mais `context`, texto no formato `base=<versão> dia=<data> ia=<hash do modelo e do manual>`. Ele faz parte da chave do cache exato e é filtro obrigatório do semântico.

Pergunta pessoal (`hr.is_personal`) não lê nem grava cache. A decisão usa a pergunta, e não a presença de dados do colaborador, para valer também quando o cadastro não é encontrado.

O escopo é lido antes da busca de trechos. Se a base mudar no meio da requisição, a resposta fica guardada na versão velha, que ninguém mais consulta.

## Consequências

- Melhora: o vazamento entre empresas deixa de depender de similaridade ou de sorte na ordem das perguntas.
- Piora: toda pergunta pessoal custa uma chamada ao modelo. Com o [ADR 0003](0003-prompt-estavel-primeiro-para-o-cache-do-provider.md), a maior parte da entrada dela é cobrada a 10%.
- Piora: a primeira ocorrência de cada pergunta no dia chama o modelo.
- A detecção de pergunta pessoal continua sendo por palavras. "Posso vender minhas férias?" perde o cache sem precisar. "Quantos dias de férias tenho?" não é detectada, mas também não recebe dado pessoal no contexto, então não há o que vazar.
- O esquema das tabelas mudou. Uma instalação existente precisa subir com o volume limpo.

## Evidência

- Itens `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-parafraseado`, `inc01-operadora-estrela-depois-da-boreal`, `inc02-saldo-de-cada-um`, `inc02-saldo-parafraseado` e `inc02-saldo-atualizado`: falham na baseline e passam agora.
- `chk-cache-exato-na-empresa` e `chk-cache-semantico-na-empresa`: a segunda pergunta vem do cache, com zero chamadas `answer` novas em `/admin/calls`.
- `docker compose exec -T postgres psql -U vereda -c "SELECT tenant_id, context, question FROM answer_cache"` mostra o escopo e nenhuma pergunta pessoal.
