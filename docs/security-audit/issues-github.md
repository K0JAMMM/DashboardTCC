# Issues de segurança — Dashboard de Automação HVAC (TCC)

Gerado em 21/09/2026 a partir de dados_auditoria.py. Cada bloco entre `--- ISSUE n ---` e `--- FIM ISSUE n ---` é uma issue.

--- ISSUE 1 ---

**Título:** [Segurança] Backend sem autenticação e autorização: qualquer cliente lê, comanda equipamentos e altera dados

**Labels sugeridas:** `security`, `severity: crítica`

**Achados cobertos:** F-01, F-02, F-05, F-06

## Descrição do problema

O backend Express não possui nenhuma camada de autenticação ou autorização: os únicos middlewares são `cors()` e `express.json()`. Todas as rotas (leitura, comando de VAV/climatizador, CRUD das 7 tabelas, provisionamento e telemetria) respondem a qualquer chamador, e o frontend também não envia credencial nem tem gates de papel. Não há isolamento por dono/tenant na DER. É explorável por qualquer cliente com alcance à porta 3001 (o servidor escuta em todas as interfaces) e, com o CORS `*`, por qualquer página web aberta no navegador de um operador.

## Evidência

- `backend/server.js:25-26`

```js
app.use(cors());
app.use(express.json());
```

- `backend/server.js:123-127`

```js
app.put("/api/climatizadores/:id", (req, res) => {
  const r = setClimatizador(req.params.id, req.body);
  ...
```

- `src/api/client.js:8-11`

```js
const res = await fetch(`${BASE}${path}`, {
  headers: { "Content-Type": "application/json" },
```

- `Verificação dinâmica`

```text
PUT /api/climatizadores/1 {"ligado":false} (Origin: https://evil.example) -> 200, ligado:0 gravado
```

## Impacto

Um atacante na rede (ou uma página maliciosa) pode desligar climatizadores, fechar VAVs, alterar setpoints, apagar/silenciar alertas e ler todo o estado operacional. Em ambiente hospitalar isso afeta temperatura, umidade e renovação de ar de áreas controladas e destrói a confiabilidade dos registros.

## Sugestão de correção

1. Adicionar middleware de autenticação global (JWT/sessão) antes de todas as rotas; `/api/health` pode ficar público.
2. Definir papéis (ex.: `viewer` só GET; `operator` ações de VAV/climatizador/alertas; `admin` CRUD/provisionamento; `device` telemetria) e autorizar por rota no servidor.
3. Proteger a rota de demonstração `PUT /api/salas/:id/vav/falha` (somente `admin` ou `NODE_ENV !== 'production'`).
4. Enviar a credencial em `src/api/client.js` (header `Authorization`) e tratar 401/403; esconder UI por papel é só conveniência.
5. Registrar o usuário autenticado nas ações (base para a trilha de auditoria).

## Critérios de aceite

- [ ] Requisição sem credencial a qualquer rota (exceto `/api/health`) retorna 401.
- [ ] Usuário `viewer` recebe 403 em qualquer PUT/POST/DELETE.
- [ ] Teste automatizado cobre 401/403/200 para cada grupo de rotas.
- [ ] A rota `vav/falha` não responde 200 em produção para usuário sem papel `admin`.
- [ ] O frontend em modo real envia a credencial e trata 401 redirecionando ao login.

--- FIM ISSUE 1 ---

--- ISSUE 2 ---

**Título:** [Segurança] CORS aberto (*) e servidor escutando em todas as interfaces

**Labels sugeridas:** `security`, `severity: alta`

**Achados cobertos:** F-03, F-13

## Descrição do problema

`cors()` sem opções responde `Access-Control-Allow-Origin: *` e aprova preflight para PUT/PATCH/DELETE, de modo que qualquer site aberto por um operador consegue ler e comandar o backend (drive-by). Além disso `app.listen(PORT)` sem host escuta em 0.0.0.0/::, e a resposta expõe `X-Powered-By: Express`.

## Evidência

- `backend/server.js:25`

```js
app.use(cors());
```

- `backend/server.js:181`

```js
app.listen(PORT, () => {
```

- `Verificação dinâmica`

```text
OPTIONS + Origin https://evil.example -> 204, Access-Control-Allow-Origin: *, Allow-Methods GET,HEAD,PUT,PATCH,POST,DELETE; netstat: 0.0.0.0:3901 e [::]:3901
```

## Impacto

Qualquer página web deixa de estar isolada do backend; sem autenticação isso equivale a controle remoto do HVAC.

## Sugestão de correção

1. Configurar `cors({ origin: [<origens do dashboard>], credentials: false })` com allowlist vinda de variável de ambiente.
2. Escutar apenas em interface interna (`app.listen(PORT, HOST)`) e publicar atrás de proxy reverso com TLS.
3. Desabilitar `X-Powered-By` (`app.disable('x-powered-by')`) e adicionar `helmet`.

## Critérios de aceite

- [ ] Preflight com `Origin` fora da allowlist não recebe `Access-Control-Allow-Origin`.
- [ ] O servidor não aceita conexões em interfaces não configuradas (verificado com netstat).
- [ ] Respostas não trazem o header `X-Powered-By`.

--- FIM ISSUE 2 ---

--- ISSUE 3 ---

**Título:** [Segurança] Ingestão de telemetria (REST) sem autenticação nem validação permite forjar leituras

**Labels sugeridas:** `security`, `severity: alta`

**Achados cobertos:** F-08

## Descrição do problema

`POST /api/telemetria` grava leituras e dispara alertas/ntfy para qualquer chamador. O contrato recomenda `X-Device-Token`, mas não foi implementado, e `valor` não é validado (string aceita; objeto gera 500). É explorável por chamada direta, sem pré-condição.

## Evidência

- `backend/server.js:172-175`

```js
app.post("/api/telemetria", (req, res) => {
  const r = inserirLeitura(req.body);
  res.status(r.ok ? 201 : 400).json(r);
});
```

- `backend/logic.js:12-19`

```js
export function inserirLeitura({ id_sensor, valor, qualidade = null }) {
  ...
    .run(valor, data_hora, qualidade, id_sensor);
```

- `Verificação dinâmica`

```text
POST {"id_sensor":1,"valor":"999"} -> 201 e alerta crítico 'temperatura = 999C fora da faixa'
```

## Impacto

Mascarar uma condição crítica real (enviando valores normais), gerar alarmes/notificações falsos e inflar o banco com leituras inválidas.

## Sugestão de correção

1. Exigir token por dispositivo (ex.: `X-Device-Token`, comparado em tempo constante) e associá-lo ao(s) sensor(es) permitidos.
2. Validar o corpo com schema (`id_sensor` inteiro, `valor` número finito, faixa plausível por tipo).
3. Aplicar rate limit por dispositivo.

## Critérios de aceite

- [ ] Chamada sem token válido retorna 401; token de um dispositivo não grava em sensor de outro (403).
- [ ] `valor` não numérico/NaN/objeto retorna 400 sem stack trace.
- [ ] Teste automatizado cobre token ausente, inválido, sensor não autorizado e valor inválido.

--- FIM ISSUE 3 ---

--- ISSUE 4 ---

**Título:** [Segurança] Trilha de auditoria pode ser apagada anonimamente e alertas reconhecidos por qualquer um

**Labels sugeridas:** `security`, `severity: alta`

**Achados cobertos:** F-07

## Descrição do problema

O `crud()` genérico expõe `DELETE /api/leituras/:id` e `DELETE /api/alertas/:id`; `DELETE /api/alertas/reconhecidos` apaga em lote e `POST /api/alertas/:id/reconhecer` silencia alarmes. O projeto apresenta esses registros como rastreabilidade exigida (NBR 7256/PMOC, `docs/API_CONTRACT.md`), mas nenhuma rota exige autenticação e não há soft-delete.

## Evidência

- `backend/server.js:67-70`

```js
app.delete(`/api/${rota}/:id`, (req, res) => {
  db.prepare(`DELETE FROM ${tabela} WHERE "${pk}" = ?`).run(req.params.id);
  res.status(204).end();
});
```

- `backend/server.js:135-145`

```js
app.post("/api/alertas/:id/reconhecer", ...
app.delete("/api/alertas/reconhecidos", ...
```

- `Verificação dinâmica`

```text
DELETE /api/leituras/1 -> 204; GET /api/leituras -> []
```

## Impacto

Perda/adulteração de registros de rastreabilidade e supressão de alarmes críticos sem deixar rastro.

## Sugestão de correção

1. Remover DELETE de `LEITURA_SENSOR` e `ALERTA` da API (registros append-only); usar arquivamento/soft-delete com retenção definida.
2. Reconhecimento restrito a `operator`/`admin`, gravando usuário e data/hora (colunas novas em ALERTA).
3. Substituir a limpeza em lote por arquivamento (`arquivado = 1`), nunca `DELETE`.

## Critérios de aceite

- [ ] `DELETE /api/leituras/:id` e `DELETE /api/alertas/:id` retornam 404/405 (rota inexistente).
- [ ] Reconhecer alerta exige autenticação e grava quem reconheceu e quando.
- [ ] Teste automatizado garante que nenhuma rota remove linhas de LEITURA_SENSOR/ALERTA.

--- FIM ISSUE 4 ---

--- ISSUE 5 ---

**Título:** [Segurança] Defaults públicos de MQTT e ntfy.sh (broker aberto, tópicos previsíveis) sem validação na inicialização

**Labels sugeridas:** `security`, `severity: alta`

**Achados cobertos:** F-09, F-10

## Descrição do problema

A ponte MQTT usa por padrão `mqtt://broker.hivemq.com:1883` (público, sem credenciais nem TLS) e o tópico `tcc-hvac-kaue/airquality`; os alertas usam o tópico público `tcc-hvac-alertas` no ntfy.sh. Esses valores estão no código, no `.env.example`, na documentação e no bundle do frontend. Quem conhece os tópicos pode publicar leituras falsas (que a ponte grava em LEITURA_SENSOR e que geram alertas) e ler/forjar as notificações. Nada na inicialização rejeita os defaults.

## Evidência

- `backend/mqttBridge.js:10-12`

```js
const MQTT_URL = process.env.MQTT_URL || "mqtt://broker.hivemq.com:1883";
const MQTT_TOPIC = process.env.MQTT_TOPIC || "tcc-hvac-kaue/airquality";
```

- `backend/logic.js:7-9`

```js
const NTFY_SERVER = process.env.NTFY_SERVER || "https://ntfy.sh";
const NTFY_TOPIC = process.env.NTFY_TOPIC || "tcc-hvac-alertas";
```

- `src/api/mqttLive.js:3,6 e src/api/mockBackend.js:22`

```js
export const DEFAULT_URL = "wss://broker.hivemq.com:8884/mqtt";
export const DEFAULT_TOPIC = "tcc-hvac-kaue/airquality";
topic: "tcc-hvac-alertas",
```

## Impacto

Falsificação de dados de sensores, alarmes falsos, mascaramento de condições reais e vazamento do conteúdo dos alertas.

## Sugestão de correção

1. Usar broker MQTT próprio com TLS, usuário/senha por dispositivo e ACL por tópico; credenciais só via variáveis de ambiente.
2. Usar ntfy com autenticação (ou tópico longo e aleatório gerado por instalação) e nunca embutir tópicos no bundle do frontend.
3. Falhar a inicialização quando `MQTT_URL`, `MQTT_TOPIC` ou `NTFY_TOPIC` estiverem ausentes ou iguais aos defaults públicos (fail-fast).
4. Validar o payload MQTT (tipos, faixas) antes de `inserirLeitura`.

## Critérios de aceite

- [ ] O backend não sobe com `MQTT_URL`/`NTFY_TOPIC` ausentes ou iguais aos defaults (mensagem de erro clara).
- [ ] A conexão MQTT usa TLS e credenciais; publicação sem credencial é negada pelo broker.
- [ ] O bundle de produção não contém o tópico ntfy nem o tópico MQTT (grep no `dist/`).
- [ ] `.env.example` traz apenas placeholders (`change-me`), nunca valores reais.

--- FIM ISSUE 5 ---

--- ISSUE 6 ---

**Título:** [Segurança] CRUD genérico contorna validações e permite mass assignment de colunas e chaves estrangeiras

**Labels sugeridas:** `security`, `severity: média`

**Achados cobertos:** F-04, F-06

## Descrição do problema

As validações de negócio (abertura 0–100, modo auto|manual, setpoint 16–30) existem apenas nas rotas dedicadas de `acoes.js` e na UI (slider de insuflamento 12–20 °C). O `crud()` genérico aceita qualquer valor em qualquer coluna não-PK — inclusive FKs (`id_sala`, `id_sensor`, `id_climatizador`) — e `tempInsuflamento` só é checado como número. Nenhum handler por ID verifica posse/escopo.

## Evidência

- `backend/server.js:33-36, 58-64`

```js
const editaveis = cols.filter((c) => c !== pk); // nunca deixa alterar a PK
...
const keys = editaveis.filter((k) => k in req.body);
```

- `backend/acoes.js:80-84`

```js
const valor = Number(patch.tempInsuflamento);
if (Number.isNaN(valor)) return { ok: false, ... };
```

- `Verificação dinâmica`

```text
PUT /api/vavs/1 {"abertura":9999,"modo":"xyz","status":"qualquer"} -> 200 gravado; PUT /api/salas/1 {"setpoint":-500} -> gravado
```

## Impacto

Estados inconsistentes/perigosos gravados no banco e reatribuição de sensores/VAVs entre salas.

## Sugestão de correção

1. Restringir o `crud()` a leitura (ou a recursos administrativos) e rotear toda escrita operacional pelas rotas dedicadas.
2. Quando mantido, usar allowlist explícita de colunas por recurso (sem FKs) e validação central (zod/ajv) com os mesmos limites da UI.
3. Validar `tempInsuflamento` (12–20 °C) e rejeitar alteração com o climatizador desligado, se essa for a regra.
4. Após implementar autenticação, escopar cada consulta por dono/tenant.

## Critérios de aceite

- [ ] `PUT /api/vavs/:id` com `abertura` fora de 0–100 ou `modo` inválido retorna 400.
- [ ] Nenhuma rota permite alterar colunas de FK via corpo.
- [ ] `PUT /api/climatizadores/:id` com `tempInsuflamento` fora de 12–20 retorna 400.
- [ ] Testes automatizados cobrem cada limite de negócio no servidor.

--- FIM ISSUE 6 ---

--- ISSUE 7 ---

**Título:** [Segurança] Tratamento de erros e validação de entrada: stack traces expostos e tipos não validados

**Labels sugeridas:** `security`, `severity: baixa`

**Achados cobertos:** F-12, F-13

## Descrição do problema

Não há middleware de erro nem validação de corpo. Entradas malformadas geram exceções não tratadas e o Express responde HTML com stack completo e caminhos absolutos da máquina. Também não há rate limit nem paginação (`SELECT *` sem LIMIT).

## Evidência

- `backend/server.js:26`

```js
app.use(express.json());
// nenhum middleware de erro registrado
```

- `backend/logic.js:12-19`

```js
export function inserirLeitura({ id_sensor, valor, qualidade = null }) {
  ... // sem validação de tipo
```

- `Verificação dinâmica`

```text
POST /api/telemetria {valor:{a:1}} -> 500 + stack; POST /api/salas '{bad' -> 400 + stack; DELETE /api/salas/1 -> 500 'FOREIGN KEY constraint failed' + stack (C:\Users\...)
```

## Impacto

Vazamento de estrutura interna e caminhos; superfície maior para abuso e negação de serviço.

## Sugestão de correção

1. Registrar middleware de erro global que responda JSON genérico (sem stack) e logue o detalhe no servidor; definir `NODE_ENV=production`.
2. Validar corpo/params com schema (zod/ajv) e responder 400.
3. Mapear violações de FK (`SqliteError`) para 409/400.
4. Adicionar `express-rate-limit` e paginação (`LIMIT/OFFSET`) nas listagens.

## Critérios de aceite

- [ ] Nenhuma resposta de erro contém stack trace ou caminho de arquivo.
- [ ] Entradas inválidas retornam 400 com JSON `{ erro }`.
- [ ] Listagens aceitam `limit` (máx. definido) e retornam 429 sob excesso de requisições.

--- FIM ISSUE 7 ---

--- ISSUE 8 ---

**Título:** [Segurança] Exportação CSV vulnerável a injeção de fórmula

**Labels sugeridas:** `security`, `severity: baixa`

**Achados cobertos:** F-11

## Descrição do problema

`esc()` em `LogsPage.jsx` apenas duplica aspas. Células iniciadas por `=`, `+`, `-`, `@`, TAB ou CR são interpretadas como fórmula ao abrir o CSV no Excel/LibreOffice. As células incluem `descricao`, `salaId` e campos de identificação. Hoje o dado vem do simulador; passa a ser explorável quando o backend implementar `/api/eventos`, pois nomes de sala e mensagens de alerta são graváveis anonimamente.

## Evidência

- `src/pages/LogsPage.jsx:31`

```js
const esc = (c) => `"${String(c ?? "").replace(/"/g, '""')}"`;
```

## Impacto

Execução de fórmulas (exfiltração/comandos, conforme o leitor de planilha) na máquina de quem abrir o relatório.

## Sugestão de correção

1. Prefixar com apóstrofo (`'`) qualquer célula de texto iniciada por `=`, `+`, `-`, `@`, TAB ou CR antes de aplicar as aspas.
2. Aplicar a mesma regra aos campos de identificação (`ident.*`).

## Critérios de aceite

- [ ] Uma descrição `=HYPERLINK("http://x")` é exportada como texto literal (`'=HYPERLINK...`).
- [ ] Teste unitário de `esc()` cobre `= + - @ TAB CR` e valores normais.

--- FIM ISSUE 8 ---
