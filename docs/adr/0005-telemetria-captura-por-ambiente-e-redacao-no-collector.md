# 0005. Capturar conteúdo só em development e redigir dado pessoal no Collector

- Status: aceita
- Data: 2026-12-28
- Nível: corporativa
- Incidente: INC-06

## Contexto

O DPO encontrou CPF e salário nos traces de produção, que toda a engenharia lê ([INC-06](../incidents/INC-06.md)). O suporte precisa ver o que o assistente recebeu. A aplicação exportava direto para o Jaeger, com o prompt inteiro num único span. Qualquer outro sistema da Vereda que use IA terá o mesmo conflito, por isso a decisão vale além deste.

## Opções consideradas

1. Não capturar conteúdo em ambiente nenhum. Atende o DPO e deixa o suporte sem investigação.
2. Redigir só na aplicação. Cada sistema precisaria acertar sozinho, e um atributo novo esquecido vaza.
3. Redigir só no Collector. A pergunta e a resposta de produção continuariam no Jaeger, e nem todo dado pessoal tem formato reconhecível.
4. A aplicação decide o que capturar, pelo ambiente, e o Collector redige tudo antes de exportar.

## Decisão

Opção 4.

- **Captura:** `APP_ENV` é a única configuração. `development` captura pergunta, mensagens e resposta. Qualquer outro valor não captura nada. `telemetry.capture` é o único caminho para pôr conteúdo num span. De uma exceção, só o tipo é registrado, porque a mensagem pode trazer conteúdo.
- **Redação:** `otel/collector.yaml` troca CPF, o valor que acompanha a palavra salário e qualquer valor a partir de R$ 1.000,00, em atributos de spans e de eventos. Listas são achatadas antes, porque a substituição só alcança textos.
- **Falha fechada:** com `error_mode: propagate`, um erro na redação descarta o lote.
- **Caminho único:** a aplicação só conhece o Collector, e só o Collector conhece o Jaeger.
- **Etapas:** um span por etapa, com atributos operacionais que existem nos dois ambientes (acerto de cache, documentos recuperados, tokens).

## Consequências

- Em `production`, o suporte vê o caminho da resposta (origem, documentos usados, bloqueios, tokens), mas não o texto. Para ver o que o modelo recebeu, reproduz a pergunta em `development`.
- Valores de benefício a partir de R$ 1.000,00 também aparecem redigidos. É o preço de não depender da palavra salário por perto.
- `app.employee_id` continua no span. É um identificador interno, necessário para atender uma reclamação, mas ainda se refere a uma pessoa: o acesso ao Jaeger segue sendo controlado.
- Nome, saldo e benefícios aparecem no trace em `development`. Esse ambiente não deve receber dados de colaboradores reais.
- A redação não alcança nomes de spans, mensagens de status nem atributos de recurso. A aplicação só põe valores fixos ali.
- O Collector vira ponto único dos traces. Se ele parar, a aplicação continua respondendo e os traces se perdem.

## Evidência

- Itens `inc06-sem-cpf-e-salario`, `inc06-captura-por-ambiente` e `inc06-trace-por-etapa`: falham na baseline e passam agora. O CI os roda em `production` e em `development`. Em `development`, o primeiro também exige a marca `[REDIGIDO`.
- Com o `app/` da v1, que captura tudo, e o Collector da `main`, `inc06-sem-cpf-e-salario` passa: a redação protege do que a aplicação captura por engano.
- `docker compose config` mostra `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318`.
