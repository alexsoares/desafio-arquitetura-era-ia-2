# Changelog do assistente

## 2026-12-28
- Caches de resposta separados por empresa, versão da base, dia e versão do modelo e das instruções. Perguntas pessoais não usam cache (INC-01, INC-02).
- A reindexação retira documentos removidos e descarta as respostas derivadas da base anterior (INC-03).
- A data e a hora atuais vão para o fim das instruções do modelo, para o cache de prefixo do provider voltar a valer (INC-04).
- Conteúdo hostil é recusado na publicação (422) e barrado no contexto e na resposta (INC-05).
- Traces por etapa, via OpenTelemetry Collector. Conteúdo só em `development`, com CPF e salário redigidos (INC-06).

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
