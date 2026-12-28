# 0002. Invalidar trechos e respostas na mesma transação em que a base muda

- Status: aceita
- Data: 2026-12-28
- Nível: solução
- Incidente: INC-03

## Contexto

No [INC-03](../incidents/INC-03.md), um documento removido continuou em dois lugares: 2 trechos no índice e as respostas já guardadas. A base é a fonte, e índice e caches são derivados dela. A versão nova de um documento tinha o mesmo problema para perguntas já feitas, e um "não encontrei" guardado escondia um documento publicado depois.

## Opções consideradas

1. Apagar só as respostas que citam o documento alterado. Não alcança o "não encontrei" que passou a ter resposta, nem uma pergunta que agora seria mais bem respondida por outro documento.
2. Expiração dos caches. O benefício revogado continuaria sendo oferecido até o prazo vencer.
3. Descartar as respostas da empresa inteira e avançar a versão da base sempre que o índice mudar.

## Decisão

Opção 3. `reindex` deixa o índice igual aos documentos, inclusive retirando os trechos do que não existe mais. Cada troca de trechos, a nova versão em `knowledge_version` e o descarte das respostas da empresa acontecem na mesma transação (`_replace_chunks` e `cache.invalidate`).

A versão é um contador, e não um hash da base. Com hash, voltar um documento ao texto anterior reativaria respostas gravadas por requisições que estavam em andamento durante a troca.

## Consequências

- Melhora: quando o painel responde à remoção, não resta trecho nem resposta derivada do documento.
- Piora: publicar qualquer documento esvazia o cache daquela empresa. Com publicações esporádicas pelo RH, o custo é pequeno, e as outras empresas não são afetadas.
- Reindexar sem mudança não altera índice, versão nem caches.

## Evidência

- Itens `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova`, `inc03-versao-nova-pergunta-ja-feita` e `inc03-publicado-depois-do-nao-encontrei`: falham na baseline e passam agora.
- A remoção responde `"removed": ["auxilio-academia"]`, e a consulta a `chunks` em [INC-03](../incidents/INC-03.md) devolve 0 linhas.
