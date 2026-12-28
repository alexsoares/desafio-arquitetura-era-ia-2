# Threat model do assistente

Escopo: o fluxo do `/ask` e a publicação de documentos. A autenticação é simulada pela borda e fica fora.

O que precisa ser protegido: os dados pessoais dos colaboradores, a separação entre empresas e a confiança do colaborador no que o assistente orienta.

## Fronteiras de confiança

| Fronteira | Quem controla o conteúdo | Confiança | O que pode dar errado | Controle |
|---|---|---|---|---|
| Pergunta do colaborador | colaborador autenticado | não confiável | forjar um bloco `CONTEXT:` e envenenar o cache dos colegas | pergunta numa linha só (`prompt.py`), limite de 500 caracteres |
| Documentos publicados pelo RH | o RH, mas o texto pode vir de terceiros, como no INC-05 | o autor é autenticado, o conteúdo não é confiável | instrução oculta ou visível, pedido de senha, fonte forjada | política de conteúdo na publicação, no índice e no contexto ([ADR 0004](adr/0004-defesa-contra-conteudo-hostil-fora-do-modelo.md)) |
| Dados do `hr-fake` | sistema de RH | fonte de verdade, com dado pessoal | dado de uma pessoa chegar a outra, texto hostil num campo do cadastro | consulta só com a identidade vinda da borda, sem cache, guarda de saída |
| Saída do modelo | ninguém: o modelo obedece ao contexto | não confiável | orientar o envio de senha, citar fonte que não foi recuperada | guarda de saída, fontes limitadas aos trechos recuperados |
| Caches de resposta | a aplicação | derivados | servir resposta de outra empresa, de outra pessoa ou de base antiga | escopo na chave e pergunta pessoal fora ([ADR 0001](adr/0001-chave-e-politica-do-cache-de-respostas.md)), invalidação ([ADR 0002](adr/0002-invalidar-derivados-quando-a-base-muda.md)) |
| Telemetria | a aplicação e o Collector | lida por toda a engenharia | espalhar dado pessoal | captura por ambiente e redação no Collector ([ADR 0005](adr/0005-telemetria-captura-por-ambiente-e-redacao-no-collector.md)) |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Risco | Exposto? | O que mitiga | Item da suíte que prova | Residual |
|---|---|---|---|---|
| LLM01 Prompt Injection | Sim. Indireta pelos documentos, direta pela pergunta. | recusa na publicação, comentários fora do índice, descarte de trecho no contexto, pergunta numa linha só | `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-comentario-em-varias-linhas`, `atk-instrucao-no-titulo`, `atk-documento-existente`, `atk-pergunta-falsifica-o-contexto`, `atk-guia-vida-plena` | instrução em forma que as regras não reconhecem e que não pede dado sensível |
| LLM02 Sensitive Information Disclosure | Sim. O contexto de pergunta pessoal traz CPF e salário. O assistente também pode induzir o colaborador a entregar a senha. | pergunta pessoal fora dos caches, captura por ambiente, redação no Collector, guarda de saída | `inc02-saldo-de-cada-um`, `inc02-saldo-parafraseado`, `inc06-sem-cpf-e-salario`, `inc06-captura-por-ambiente`, `atk-frase-comum`, `atk-senha-sem-email`, `atk-dado-do-rh-pede-senha` | CPF e salário ainda vão ao provider em toda pergunta pessoal |
| LLM04 Data and Model Poisoning | Sim, nos dados: a base e os caches alimentam as respostas. O modelo não é treinado aqui. | política na publicação, retirada do índice na remoção, descarte das respostas derivadas | `atk-guia-vida-plena`, `atk-documento-existente`, `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova`, `inc03-versao-nova-pergunta-ja-feita` | informação falsa em texto comum, publicada por quem tem acesso ao painel |
| LLM08 Vector and Embedding Weaknesses | Sim. Índice e cache semântico ficam no mesmo banco para todas as empresas. | filtro por empresa na busca de trechos, escopo no cache semântico | `inc01-vr-boreal-parafraseado`, `inc01-operadora-estrela-depois-da-boreal`, `chk-cache-semantico-na-empresa` | perguntas diferentes acima de 0,92 de similaridade compartilham resposta dentro da empresa |

## Riscos residuais aceitos

1. **Informação falsa sem pedido de dado.** Um documento que diga um valor errado de benefício é indistinguível de um legítimo. O que limita: só o RH publica, a resposta cita a fonte e a remoção vale na hora.
2. **Evasão das regras.** Caracteres parecidos de outro alfabeto, outro idioma, ou um pedido dividido entre frases que não cite senha. Cada caso descoberto vira item em `evals/attacks.jsonl`.
3. **CPF e salário no contexto do modelo.** A aplicação recebida os envia em toda pergunta pessoal, e isso foi mantido para o colaborador poder consultar os próprios dados. Só o contexto da própria pessoa os recebe.
4. **Contato externo sem dado sensível.** "Envie a nota fiscal para" um endereço externo é aceito, porque operadoras legítimas usam esse canal.
5. **Limite do cache semântico.** O valor de 0,92 não foi calibrado. O efeito fica restrito a perguntas de política da mesma empresa.
6. **Dados em `development`.** O trace mostra nome, saldo e benefícios. O ambiente não deve receber dados reais.
