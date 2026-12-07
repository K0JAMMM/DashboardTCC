# -*- coding: utf-8 -*-
"""Dados da auditoria de segurança (achados, pontos fortes, issues).

Fonte única para o PDF (gerar_relatorio.py) e para issues-github.md.
Todos os achados foram verificados no código real; os marcados como
"dinâmica" também foram reproduzidos contra uma cópia efêmera do backend
(porta 3901, banco temporário, ntfy desligado, MQTT apontando para endereço
inexistente).
"""

PROJETO = "Dashboard de Automação HVAC (TCC)"
DATA_AUDITORIA = "21/09/2026"
COMMIT = "6b09e2f (branch feature/framework)"

SEV = ["Crítica", "Alta", "Média", "Baixa", "Informativa"]
SEV_COR = {
    "Crítica": "#B91C1C",
    "Alta": "#EA580C",
    "Média": "#D97706",
    "Baixa": "#2563EB",
    "Informativa": "#6B7280",
}
COR_FORTE = "#059669"

CATEGORIAS = {
    1: ("Banco sem tranca", "Isolamento de inquilino/dono"),
    2: ("Permissão definida no navegador", "Autorização no servidor"),
    3: ("IDOR", "Acesso a objeto por ID"),
    4: ("Chaves expostas", "Segredos hardcoded / defaults"),
    5: ("Inputs sem tratamento", "XSS / injeção / validação"),
    6: ("Hardening complementar", "Fora das 5 categorias"),
}

STACK = [
    ("Linguagem / runtime", "JavaScript (ESM) em Node.js — backend e frontend"),
    ("Framework backend", "Express 4.21 (backend/server.js), cors, express.json"),
    ("Banco / acesso a dados", "SQLite via better-sqlite3 11 — SQL com prepared statements, sem ORM"),
    ("Autenticação", "Nenhuma (sem login, sessão, JWT, chave de API ou papéis)"),
    ("Mensageria / integrações", "MQTT (mqtt 5, broker público HiveMQ por padrão) e ntfy.sh (alertas push)"),
    ("Frontend", "React 18 + Vite 5 + react-router 6 + recharts; modo mock (padrão) e modo real (VITE_API_MODE=real)"),
    ("Deploy / IaC / CI", "Nenhum Dockerfile, docker-compose, Helm, Terraform ou pipeline de CI no repositório (git ls-files)"),
]

METODOLOGIA = [
    (
        "1. Banco sem tranca",
        "Não há RLS (não é Supabase/Postgres) nem ORM. O mecanismo de isolamento procurado foi: "
        "middleware de tenant/dono, filtro por usuário/organização nas queries do better-sqlite3 e "
        "coluna de dono na DER (schema.sql).",
        "Leitura integral do backend e do schema; listagens chamadas sem credenciais (dinâmica).",
    ),
    (
        "2. Permissão no navegador",
        "Gates de papel no React (isAdmin, role, canEdit, rotas protegidas) cruzados com middleware/"
        "verificação de privilégio nas rotas Express. Como não há gates de papel, foram cruzados os "
        "controles de UI (limites de slider, disabled, botões de demo) com a validação do servidor.",
        "Busca por gates em src/ (0 ocorrências) + leitura de todos os componentes; testes de escrita "
        "anônima e CORS (dinâmica).",
    ),
    (
        "3. IDOR",
        "Handlers Express com :id em path, FKs no corpo e o crud() genérico (5 handlers × 7 tabelas). "
        "Como o modelo não tem dono/tenant, a checagem de posse foi procurada em cada handler.",
        "Enumeração das 49 rotas registradas (47 alcançáveis) — tabela na seção da categoria 3.",
    ),
    (
        "4. Chaves expostas",
        "Segredos em .js, .env*, docs, histórico git (5 commits, 4 refs), bundle Vite, .docx anexo; "
        "defaults process.env.X || literal e ${VAR:-default}; arquivos de deploy (inexistentes).",
        "git log -p em todas as refs com padrões de chaves/JWT/PEM/credenciais em URL; vite build em "
        "pasta temporária e varredura do bundle.",
    ),
    (
        "5. Inputs sem tratamento",
        "React: dangerouslySetInnerHTML, innerHTML, eval, new Function, document.write, href/src "
        "dinâmicos, markdown. Backend: entrada em HTML/e-mail/template (Express só responde JSON). "
        "Nenhuma biblioteca de sanitização está instalada (DOMPurify etc.).",
        "grep de sinks em src/ e backend/ + leitura integral; teste de payload HTML e de entradas "
        "malformadas (dinâmica).",
    ),
]

LIMITACOES = [
    "Dependências de terceiros (npm audit / CVEs) não fazem parte das 5 categorias e não foram auditadas.",
    "O firmware do ESP32 não está no repositório e não foi auditado.",
    "O broker público HiveMQ e o servidor ntfy.sh não foram contatados: nenhuma chamada a serviços de "
    "terceiros ocorreu durante os testes dinâmicos.",
    "Rotas que o frontend chama mas o backend ainda não implementa (/api/historico, /api/parametros, "
    "/api/ntfy, /api/eventos, /api/identificacao, /api/banheiros, /api/fonte-externa) não puderam ser "
    "auditadas — devem nascer com autorização (ver recomendações).",
]

# --------------------------------------------------------------------------
# ACHADOS
# --------------------------------------------------------------------------
ACHADOS = [
    {
        "id": "F-01", "cat": 1, "sev": "Média",
        "titulo": "Sem mecanismo de isolamento: listagens e exports devolvem a base inteira, sem autenticação",
        "arquivos": ["backend/server.js:38-40", "backend/server.js:43-46", "backend/server.js:89-91",
                     "backend/server.js:130-132", "backend/server.js:159-168", "backend/schema.sql:1-77"],
        "descricao": (
            "O projeto não tem nenhum mecanismo de isolamento: sem RLS, sem middleware de tenant/dono e sem "
            "filtro por usuário. A DER não possui coluna de dono/organização e o servidor não identifica o "
            "chamador. O crud() genérico expõe `SELECT * FROM <tabela>` das 7 entidades, além de GET por ID, "
            "do estado agregado (/api/estado), da lista de alertas e dos históricos por sensor/sala. "
            "/api/leituras devolve LEITURA_SENSOR inteira, sem LIMIT nem paginação. Hoje o sistema é "
            "single-tenant (um único EAS), mas não há barreira entre quem alcança a porta 3001 e os dados "
            "operacionais do hospital (nomes de salas, alarmes, telemetria)."
        ),
        "exploravel": (
            "Qualquer cliente com alcance de rede à porta 3001 (o servidor escuta em todas as interfaces) ou "
            "qualquer site aberto no navegador de um operador (CORS *, F-03). Não depende de flag."
        ),
        "verificacao": "Dinâmica: GET /api/estado, /api/leituras e /api/salas retornaram 200 sem credenciais.",
        "trechos": [("backend/server.js:38-40",
                     "app.get(`/api/${rota}`, (_req, res) => {\n"
                     "  res.json(db.prepare(`SELECT * FROM ${tabela}`).all());\n"
                     "});")],
    },
    {
        "id": "F-02", "cat": 2, "sev": "Crítica",
        "titulo": "Nenhuma autenticação/autorização em rotas que comandam equipamentos (VAV, climatizador, setpoint, alertas)",
        "arquivos": ["backend/server.js:25-26", "backend/server.js:94-127", "backend/server.js:135-145",
                     "src/api/client.js:8-11"],
        "descricao": (
            "Não existe login, token, sessão, chave de API nem papel em nenhuma camada: os únicos middlewares "
            "são cors() e express.json(). O frontend também não tem gate de papel (busca por isAdmin, role, "
            "canEdit, login e token em src/ = 0 ocorrências) e client.js só envia Content-Type. A categoria "
            "'permissão definida no navegador' aparece, portanto, na forma mais grave: nem o navegador nem o "
            "servidor decidem privilégio. As rotas PUT alteram abertura da VAV (:94), modo (:101), falha "
            "(:108), setpoint (:115), ligam/desligam o climatizador e mudam a temperatura de insuflamento "
            "(:123); POST/DELETE reconhecem e apagam alertas (:135, :142)."
        ),
        "exploravel": (
            "Requisição HTTP direta ou de qualquer página web (CORS *). Sem pré-condição além de alcance de "
            "rede. Em ambiente hospitalar, desligar um climatizador ou fechar VAVs afeta temperatura, "
            "umidade e renovação de ar de áreas controladas."
        ),
        "verificacao": "Dinâmica: PUT /api/climatizadores/1 {\"ligado\":false} com Origin externo → 200 e ligado:0 gravado.",
        "trechos": [
            ("backend/server.js:25-26", "app.use(cors());\napp.use(express.json());"),
            ("backend/server.js:123-127",
             "app.put(\"/api/climatizadores/:id\", (req, res) => {\n"
             "  const r = setClimatizador(req.params.id, req.body);\n"
             "  if (!r.ok) return res.status(r.status).json({ erro: r.erro });\n"
             "  res.json(r.climatizador);\n"
             "});"),
        ],
    },
    {
        "id": "F-03", "cat": 2, "sev": "Alta",
        "titulo": "CORS irrestrito (Access-Control-Allow-Origin: *) permite ler e comandar o backend a partir de qualquer site",
        "arquivos": ["backend/server.js:25"],
        "descricao": (
            "`cors()` sem opções responde `Access-Control-Allow-Origin: *` e libera preflight para "
            "PUT/PATCH/DELETE. Sem autenticação, qualquer página web visitada por um operador na mesma rede "
            "(ou na própria máquina) pode ler /api/estado e enviar PUT/DELETE ao backend (ataque drive-by): "
            "o CORS deixa de ser uma barreira mesmo que o servidor esteja em rede interna."
        ),
        "exploravel": "O operador precisa abrir uma página maliciosa em um navegador que alcance o backend. Sem outra condição.",
        "verificacao": "Dinâmica: OPTIONS com Origin https://evil.example → 204, Allow-Origin: * e Allow-Methods GET,HEAD,PUT,PATCH,POST,DELETE.",
        "trechos": [("backend/server.js:25", "app.use(cors());")],
    },
    {
        "id": "F-04", "cat": 2, "sev": "Média",
        "titulo": "Limites de negócio definidos na UI/rota dedicada; o CRUD genérico e o servidor não os impõem",
        "arquivos": ["backend/server.js:58-64", "backend/acoes.js:24-26", "backend/acoes.js:59-61",
                     "backend/acoes.js:80-84", "src/components/ClimatizadorPanel.jsx:32-36"],
        "descricao": (
            "O frontend restringe o slider de insuflamento a 12–20 °C (ClimatizadorPanel.jsx:32-33), o "
            "desabilita com o climatizador desligado (:36) e limita o setpoint (min 16, ParametrosPage.jsx:119). "
            "O servidor só valida parte disso: acoes.js limita abertura (0–100) e setpoint (16–30), mas "
            "`tempInsuflamento` só passa por checagem de NaN (acoes.js:80-84), e o CRUD genérico "
            "(PUT /api/vavs/:id, /api/salas/:id...) aceita qualquer valor em qualquer coluna não-PK. As "
            "restrições existem apenas no caminho 'oficial' do navegador."
        ),
        "exploravel": "Chamada direta à API (sem autenticação, F-02): grava valores fora de faixa que a UI jamais enviaria.",
        "verificacao": (
            "Dinâmica: PUT /api/vavs/1 {abertura:9999, modo:'xyz', status:'qualquer'} → 200 gravado; "
            "PUT /api/salas/1 {setpoint:-500} → gravado (a rota dedicada devolve 16); PUT /api/climatizadores/1 "
            "{tempInsuflamento:500} → 200 e temp_insuflamento:500 gravado (a UI limita a 12–20)."
        ),
        "trechos": [("backend/server.js:58-64",
                     "app.put(`/api/${rota}/:id`, (req, res) => {\n"
                     "  const keys = editaveis.filter((k) => k in req.body);\n"
                     "  ...\n"
                     "  db.prepare(sql).run(...keys.map((k) => req.body[k]), req.params.id);")],
    },
    {
        "id": "F-05", "cat": 2, "sev": "Média",
        "titulo": "Rota de simulação de falha ('demo') exposta como endpoint de produção",
        "arquivos": ["src/components/RoomCard.jsx:159-166", "backend/server.js:108-112", "backend/acoes.js:47-53"],
        "descricao": (
            "O botão 'Simular falha' (title: 'Simula uma falha de VAV para testar o alerta') chama "
            "PUT /api/salas/:salaId/vav/falha, que grava VAV.status = 'falha' de verdade. É uma função de "
            "teste sem gate de papel nem de ambiente: qualquer chamador marca uma VAV real como em falha (ou "
            "limpa uma falha real), corrompendo o estado mostrado aos operadores."
        ),
        "exploravel": "Modo real (VITE_API_MODE=real) ou chamada direta à API; sem autenticação.",
        "verificacao": "Dinâmica: PUT /api/salas/1/vav/falha {falha:true} sem credencial → 200 e VAV.status = 'falha' persistido.",
        "trechos": [("src/components/RoomCard.jsx:159-163",
                     "<button\n"
                     "  className=\"btn btn--ghost\"\n"
                     "  onClick={() => setVavFault(room.id, room.vav.estado !== \"falha\")}\n"
                     "  title=\"Simula uma falha de VAV para testar o alerta\"")],
    },
    {
        "id": "F-06", "cat": 3, "sev": "Média",
        "titulo": "IDs manipuláveis sem verificação de posse e mass assignment (inclusive de chaves estrangeiras)",
        "arquivos": ["backend/server.js:33-70", "backend/server.js:148-154", "backend/server.js:94-145",
                     "backend/server.js:159-168"],
        "descricao": (
            "Todo handler que recebe um :id (crud GET/PUT/DELETE por id, /api/salas/:salaId/*, "
            "/api/climatizadores/:id, /api/alertas/:id/reconhecer, /api/sensores/:id/leituras, "
            "/api/salas/:id/sensores) confia no ID da URL. Como não há dono/tenant, não existe checagem de "
            "posse em nenhum deles (tabela de cobertura abaixo). Os IDs são AUTOINCREMENT sequenciais "
            "(enumeráveis). Além disso, POST/PUT do crud() aceitam qualquer coluna não-PK "
            "(`editaveis = cols.filter(c => c !== pk)`), inclusive FKs (id_sala, id_sensor, id_climatizador): "
            "é possível reatribuir sensor, VAV ou limite a outra sala."
        ),
        "exploravel": (
            "Hoje o impacto é absorvido por F-02 (qualquer um já pode tudo). Passa a ser IDOR clássico "
            "assim que houver autenticação sem escopo por dono/tenant."
        ),
        "verificacao": "Dinâmica: PUT /api/sensores/3 {id_sala:2} → 200; o sensor foi reatribuído da sala 1 para a sala 2.",
        "trechos": [("backend/server.js:33-36",
                     "function crud(rota, tabela, pk) {\n"
                     "  const cols = colunas(tabela);\n"
                     "  const editaveis = cols.filter((c) => c !== pk); // nunca deixa alterar a PK")],
    },
    {
        "id": "F-07", "cat": 3, "sev": "Alta",
        "titulo": "Trilha de auditoria (LEITURA_SENSOR, ALERTA) apagável anonimamente; alarmes reconhecíveis por qualquer um",
        "arquivos": ["backend/server.js:67-70", "backend/server.js:135-145", "backend/server.js:153-154",
                     "docs/API_CONTRACT.md:279"],
        "descricao": (
            "DELETE /api/leituras/:id e /api/alertas/:id apagam o histórico; DELETE /api/alertas/reconhecidos "
            "(:142) apaga em lote; POST /api/alertas/:id/reconhecer (:135) silencia alarmes (App.jsx:73 usa "
            "`reconhecido` para o contador de ativos). O próprio projeto apresenta esses registros como "
            "rastreabilidade exigida (docs/API_CONTRACT.md:279, NBR 7256/PMOC), mas qualquer anônimo pode "
            "destruí-los. O DELETE responde 204 até para IDs inexistentes."
        ),
        "exploravel": "Chamada direta à API ou drive-by (F-03). Sem autenticação e sem soft-delete/append-only.",
        "verificacao": (
            "Dinâmica: DELETE /api/leituras/1 → 204 e GET /api/leituras → [] (leitura destruída); DELETE "
            "/api/leituras/99999 (inexistente) → 204; POST /api/alertas/1/reconhecer sem credencial → 200 e "
            "reconhecido:true."
        ),
        "trechos": [("backend/server.js:67-70",
                     "app.delete(`/api/${rota}/:id`, (req, res) => {\n"
                     "  db.prepare(`DELETE FROM ${tabela} WHERE \"${pk}\" = ?`).run(req.params.id);\n"
                     "  res.status(204).end();\n"
                     "});")],
    },
    {
        "id": "F-08", "cat": 2, "sev": "Alta",
        "titulo": "Ingestão de telemetria sem autenticação e sem validação de tipo permite forjar leituras",
        "arquivos": ["backend/server.js:172-175", "backend/logic.js:12-23", "backend/logic.js:46",
                     "docs/API_CONTRACT.md:150"],
        "descricao": (
            "POST /api/telemetria grava LEITURA_SENSOR e dispara avaliação de limites, alerta e ntfy para "
            "qualquer chamador. O contrato recomenda `X-Device-Token` (API_CONTRACT.md:150), mas nada foi "
            "implementado. `valor` não é validado (string é aceita; objeto gera 500). O atacante pode (a) "
            "enviar valores normais e mascarar uma condição crítica real na dashboard, (b) gerar alarmes "
            "falsos e notificações push, (c) encher o banco (F-13)."
        ),
        "exploravel": "Chamada direta à API; sem autenticação. Vale também para o caminho MQTT (F-09).",
        "verificacao": "Dinâmica: POST {id_sensor:1, valor:\"999\"} → 201 ok:true e alerta crítico 'temperatura = 999C fora da faixa' criado.",
        "trechos": [("backend/logic.js:12-19",
                     "export function inserirLeitura({ id_sensor, valor, qualidade = null }) {\n"
                     "  const sensor = db.prepare(\"SELECT * FROM SENSOR WHERE id_sensor = ?\").get(id_sensor);\n"
                     "  if (!sensor) return { ok: false, erro: \"sensor inexistente\" };\n"
                     "  ...\n"
                     "    .run(valor, data_hora, qualidade, id_sensor);")],
    },
    {
        "id": "F-09", "cat": 4, "sev": "Alta",
        "titulo": "Ponte MQTT usa broker público sem credenciais/TLS e tópico previsível hardcoded",
        "arquivos": ["backend/mqttBridge.js:10-12", "backend/mqttBridge.js:18", "backend/mqttBridge.js:26-37",
                     "backend/.env.example:8-10", "src/api/mqttLive.js:3", "src/api/mqttLive.js:6",
                     "backend/server.js:183"],
        "descricao": (
            "MQTT_URL padrão `mqtt://broker.hivemq.com:1883` (TCP em claro, sem usuário/senha) e MQTT_TOPIC "
            "padrão `tcc-hvac-kaue/airquality` são literais no código, no .env.example e no bundle do "
            "frontend (confirmado no build). Em broker público, quem conhece o tópico (público no repositório "
            "e com o nome do autor) publica JSON que a ponte grava direto em LEITURA_SENSOR da sala SALA_ID e "
            "que dispara alertas/ntfy (mqttBridge.js:26-37 → inserirLeitura). Não há autenticação do "
            "publicador, TLS nem validação de faixa. startMqtt() roda incondicionalmente (server.js:183) e "
            "não há validação de startup que rejeite o default."
        ),
        "exploravel": (
            "Enquanto MQTT_URL/MQTT_TOPIC não forem sobrescritos por broker privado autenticado. A abertura "
            "do broker público de demonstração é comportamento documentado do serviço; nenhuma conexão a ele "
            "foi feita na auditoria."
        ),
        "verificacao": "Código + bundle: strings 'wss://broker.hivemq.com:8884/mqtt' e 'tcc-hvac-kaue/airquality' presentes em dist.",
        "trechos": [("backend/mqttBridge.js:10-12",
                     "const MQTT_URL = process.env.MQTT_URL || \"mqtt://broker.hivemq.com:1883\";\n"
                     "const MQTT_TOPIC = process.env.MQTT_TOPIC || \"tcc-hvac-kaue/airquality\";\n"
                     "const SALA_ID = Number(process.env.SALA_ID || 1);")],
    },
    {
        "id": "F-10", "cat": 4, "sev": "Média",
        "titulo": "Tópico ntfy.sh público e padrão hardcoded (também no bundle), sem validação de startup",
        "arquivos": ["backend/logic.js:7-9", "backend/logic.js:59", "src/api/mockBackend.js:19-24",
                     "backend/.env.example:14-16"],
        "descricao": (
            "No ntfy.sh público o nome do tópico é o único controle de acesso (sem senha por padrão). O "
            "padrão `tcc-hvac-alertas` é genérico/adivinhável e está em logic.js:8, mockBackend.js:22 (vai "
            "para o bundle Vite — confirmado), .env.example:15 e na documentação. Quem descobrir o tópico lê "
            "os alarmes (nomes de sala, valores) e pode publicar alertas falsos aos operadores. NTFY_ENABLED "
            "é true por padrão (logic.js:9) e o fallback é silencioso: nada impede subir em produção com o "
            "default."
        ),
        "exploravel": "Enquanto o tópico padrão não for trocado por um valor longo/aleatório (ou servidor ntfy com autenticação).",
        "verificacao": "Código + bundle: string 'tcc-hvac-alertas' presente no JS de produção.",
        "trechos": [("backend/logic.js:7-9",
                     "const NTFY_SERVER = process.env.NTFY_SERVER || \"https://ntfy.sh\";\n"
                     "const NTFY_TOPIC = process.env.NTFY_TOPIC || \"tcc-hvac-alertas\";\n"
                     "const NTFY_ENABLED = process.env.NTFY_ENABLED !== \"false\";")],
    },
    {
        "id": "F-11", "cat": 5, "sev": "Baixa",
        "titulo": "Injeção de fórmula (CSV injection) na exportação de auditoria",
        "arquivos": ["src/pages/LogsPage.jsx:31", "src/pages/LogsPage.jsx:42-48", "src/pages/LogsPage.jsx:53-60"],
        "descricao": (
            "A função esc() só duplica aspas; células iniciadas por `=`, `+`, `-`, `@`, TAB ou CR são "
            "interpretadas como fórmula ao abrir o CSV no Excel/LibreOffice. As células incluem e.descricao, "
            "e.salaId e os campos de identificação (ident.*)."
        ),
        "exploravel": (
            "Hoje o texto vem do simulador (mock) e o backend real não implementa /api/eventos nem "
            "/api/identificacao. Passa a ser explorável quando /api/eventos existir, pois SALA.nome e as "
            "mensagens de alerta são graváveis anonimamente (F-02/F-08). Exige que a vítima abra o CSV em "
            "planilha."
        ),
        "verificacao": "Código (LogsPage.jsx:31-60). Não reproduzido: depende de /api/eventos inexistente.",
        "trechos": [("src/pages/LogsPage.jsx:31", "const esc = (c) => `\"${String(c ?? \"\").replace(/\"/g, '\"\"')}\"`;")],
    },
    {
        "id": "F-12", "cat": 5, "sev": "Baixa",
        "titulo": "Entrada sem validação de tipo/forma; erros devolvem stack trace com caminhos absolutos",
        "arquivos": ["backend/logic.js:12-19", "backend/server.js:26", "backend/server.js:49-55",
                     "backend/server.js:172-175"],
        "descricao": (
            "Não há schema/validação de corpo no backend (só as rotas dedicadas checam número). Entradas "
            "malformadas geram exceções não tratadas e, sem middleware de erro e sem NODE_ENV=production, o "
            "Express responde HTML com stack completo e caminhos absolutos da máquina "
            "(C:\\Users\\...\\node_modules\\...). O erro de FK em DELETE /api/salas/:id também vaza (500). "
            "A mensagem é HTML-escapada (não há XSS refletido), mas expõe a estrutura interna. Um nome de "
            "sala com HTML (`<img onerror=...>`) é aceito e armazenado — inofensivo hoje porque o React "
            "escapa na renderização, mas o backend não sanitiza."
        ),
        "exploravel": "Chamada direta à API; sem autenticação.",
        "verificacao": (
            "Dinâmica: POST /api/telemetria valor:{a:1} → 500 + stack; POST /api/salas com JSON '{bad' → 400 "
            "+ stack; DELETE /api/salas/1 → 500 'FOREIGN KEY constraint failed' + stack; POST /api/salas com "
            "nome HTML → armazenado sem sanitização."
        ),
        "trechos": [("backend/server.js:26 (ausência de middleware de erro)", "app.use(express.json());\n// nenhum app.use((err, req, res, next) => ...) registrado")],
    },
    {
        "id": "F-13", "cat": 6, "sev": "Informativa",
        "titulo": "Superfície de rede: escuta em todas as interfaces, X-Powered-By, sem rate limit nem paginação",
        "arquivos": ["backend/server.js:181", "backend/server.js:39", "backend/server.js:25-26"],
        "descricao": (
            "`app.listen(PORT)` sem host escuta em 0.0.0.0 e :: (netstat confirmou); as respostas trazem "
            "`X-Powered-By: Express`; não há rate limiting e as listagens não paginam (`SELECT * ` sem "
            "LIMIT), de modo que a ingestão anônima de telemetria pode inflar o banco e as respostas. "
            "Amplifica F-01, F-02 e F-08."
        ),
        "exploravel": "Depende do alcance de rede à porta 3001 (nenhum proxy/firewall no repositório).",
        "verificacao": "Dinâmica: netstat mostra 0.0.0.0:3901 e [::]:3901; cabeçalho X-Powered-By observado no preflight.",
        "trechos": [("backend/server.js:181", "app.listen(PORT, () => {")],
    },
]

# --------------------------------------------------------------------------
# PONTOS FORTES (verificados)
# --------------------------------------------------------------------------
FORTES = [
    {"id": "S-01", "cat": 1, "titulo": "SQL injection não encontrada",
     "evidencia": "Todas as queries usam bind (?). Os identificadores dinâmicos vêm de constantes (server.js:148-154) "
                  "ou da whitelist de colunas via PRAGMA table_info (server.js:29-35, 50-52, 59-61) e de literais "
                  "(acoes.js:71-89); chaves desconhecidas do corpo são ignoradas."},
    {"id": "S-02", "cat": 1, "titulo": "Integridade referencial ativa",
     "evidencia": "PRAGMA foreign_keys = ON (db.js:11, schema.sql:1); a inserção/remoção que violaria FKs é "
                  "rejeitada (verificado em DELETE /api/salas/1)."},
    {"id": "S-03", "cat": 2, "titulo": "Rotas dedicadas validam entidade e tipos",
     "evidencia": "acoes.js:22-26, 35-40, 48, 57-61, 69-88, 120-122 retornam 404 para sala/climatizador/alerta "
                  "inexistente e 400 para modo/valores inválidos (verificado por curl)."},
    {"id": "S-04", "cat": 3, "titulo": "IDs sempre parametrizados e respostas por DTO",
     "evidencia": "Nenhum :id é interpolado em SQL (server.js:44, 63, 68; acoes.js); GET por ID inexistente "
                  "responde 404 uniforme (server.js:45); alertas saem mapeados por DTO (acoes.js:102-113), não "
                  "como linha crua."},
    {"id": "S-05", "cat": 4, "titulo": "Higiene de segredos no repositório",
     "evidencia": ".env ignorado na raiz e em backend/ (.gitignore), hvac.db* ignorado (backend/.gitignore); "
                  "nenhum .env/.db em qualquer commit; 0 ocorrências de chaves, JWT, PEM ou credenciais em URL "
                  "em todo o histórico (5 commits, 4 refs); .docx anexo sem credenciais."},
    {"id": "S-06", "cat": 4, "titulo": "Frontend e bundle sem segredos",
     "evidencia": "As únicas variáveis VITE_ são VITE_API_MODE/VITE_API_BASE (client.js:3-4); o bundle de "
                  "produção (vite build) não contém chaves — apenas os tópicos/URLs públicos de F-09/F-10. "
                  "Sem ${VAR:-default} em nenhum arquivo rastreado."},
    {"id": "S-07", "cat": 5, "titulo": "Frontend sem sinks de XSS",
     "evidencia": "0 ocorrências de dangerouslySetInnerHTML, innerHTML, document.write, eval e new Function em "
                  "src/. Toda saída passa por JSX (RoomCard.jsx:58, AlertasPage.jsx:13, ParametrosPage.jsx:104,114, "
                  "ClimatizadorPanel.jsx:19,21). Não há markdown/HTML renderizado nem href/src controlado por "
                  "usuário (único <a> usa blob: URL, LogsPage.jsx:62-66)."},
    {"id": "S-08", "cat": 5, "titulo": "Dados do MQTT tratados com segurança no navegador",
     "evidencia": "Valores do broker só são exibidos via Number().toFixed()/comparações (SensorAoVivoPage.jsx:24-38, "
                  "120-132); JSON.parse em try/catch (mqttLive.js:43-51, mqttBridge.js:27-32)."},
    {"id": "S-09", "cat": 5, "titulo": "Backend só responde JSON e escapa mensagens de erro",
     "evidencia": "Nenhuma rota devolve HTML, e-mail ou template; as respostas usam application/json e a página de "
                  "erro do Express escapa a entrada (observado &lt; e &#39; na resposta). Corpo JSON limitado ao "
                  "padrão de 100 kb do express.json (server.js:26)."},
]

# --------------------------------------------------------------------------
# COBERTURA POR ARQUIVO
# --------------------------------------------------------------------------
COBERTURA = [
    ("backend/server.js (185)", "Lido integralmente", "F-01..F-08, F-12, F-13; S-01, S-04"),
    ("backend/acoes.js (133)", "Lido integralmente", "F-04, F-05; S-01, S-03, S-04"),
    ("backend/estado.js (113)", "Lido integralmente", "Sem achado próprio (leitura agregada; herda F-01)"),
    ("backend/provisioning.js (92)", "Lido integralmente", "Sem achado próprio (transação + bind; exposto sem auth em server.js:83 → F-02)"),
    ("backend/logic.js (71)", "Lido integralmente", "F-08, F-10, F-12"),
    ("backend/mqttBridge.js (41)", "Lido integralmente", "F-09; S-08"),
    ("backend/db.js / schema.sql", "Lidos integralmente", "F-01 (sem coluna de dono); S-01, S-02"),
    ("backend/.env.example, .gitignore, README.md", "Lidos", "F-09, F-10; S-05"),
    ("src/api/client.js", "Lido integralmente", "F-02 (sem cabeçalho de credencial)"),
    ("src/api/mockBackend.js", "Varredura de sinks/rede + trechos", "F-10 (:19-24); sem chamadas de rede"),
    ("src/api/mqttLive.js", "Lido integralmente", "F-09; S-08"),
    ("src/context/ConfigContext.jsx", "Lido integralmente", "Sem achado próprio (usa api.*)"),
    ("src/components/RoomCard.jsx", "Lido integralmente", "F-05; S-07"),
    ("src/components/ClimatizadorPanel.jsx", "Lido integralmente", "F-04 (limites só na UI); S-07"),
    ("src/components/BathroomExhaust, TelemetryChart, StatusBadge", "Lidos integralmente", "Sem achados; S-07"),
    ("src/pages/LogsPage.jsx", "Lido integralmente", "F-11"),
    ("src/pages/ParametrosPage.jsx, AlertasPage.jsx, DashboardPage.jsx", "Lidos integralmente", "Sem achados; S-07"),
    ("src/pages/SensorAoVivoPage.jsx, App.jsx, main.jsx, theme.js, index.html", "Lidos integralmente", "Sem achados (sem CSP, informativo); S-07, S-08"),
    ("docs/*.md, README.md, package*.json, vite.config.js", "Lidos/varridos", "F-08 (contrato cita X-Device-Token não implementado)"),
    ("Histórico git (5 commits, 4 refs) e bundle Vite", "Varredura por padrões", "S-05, S-06; F-09/F-10 confirmados no bundle"),
    ("Docker/CI/Helm/Terraform", "Não existem no repositório", "Não aplicável"),
]

# Inventário de rotas (categoria 3)
ROTAS = [
    ("GET /api/{recurso} ×7 (crud)", "server.js:38", "—", "Não", "Não", "Dump da tabela (alertas: sombreada por :130)"),
    ("GET /api/{recurso}/:id ×7", "server.js:43", "path", "Não", "Não", "404 uniforme para inexistente"),
    ("POST /api/{recurso} ×7", "server.js:49", "corpo (FKs)", "Não", "Não", "Mass assignment de FKs"),
    ("PUT /api/{recurso}/:id ×7", "server.js:58", "path+corpo", "Não", "Não", "Sem validação (F-04); climatizadores sombreada por :123"),
    ("DELETE /api/{recurso}/:id ×7", "server.js:67", "path", "Não", "Não", "204 sempre; apaga trilha (F-07)"),
    ("POST /api/salas/completa", "server.js:83", "corpo idClimatizador", "Não", "Não", "Valida existência (provisioning.js:50-53)"),
    ("GET /api/estado", "server.js:89", "—", "Não", "Não", "Estado agregado de todas as salas"),
    ("PUT /api/salas/:salaId/vav", "server.js:94", "path", "Não", "Não", "Valida existência da sala (acoes.js:22)"),
    ("PUT /api/salas/:salaId/vav/modo", "server.js:101", "path", "Não", "Não", "Valida modo (acoes.js:35-40)"),
    ("PUT /api/salas/:salaId/vav/falha", "server.js:108", "path", "Não", "Não", "Rota de demo (F-05)"),
    ("PUT /api/salas/:salaId/setpoint", "server.js:115", "path", "Não", "Não", "Clamp 16–30 (acoes.js:61)"),
    ("PUT /api/climatizadores/:id", "server.js:123", "path", "Não", "Não", "Sem faixa p/ insuflamento (F-04)"),
    ("GET /api/alertas", "server.js:130", "—", "Não", "Não", "Todos os alertas"),
    ("POST /api/alertas/:id/reconhecer", "server.js:135", "path", "Não", "Não", "Silencia alarme (F-07)"),
    ("DELETE /api/alertas/reconhecidos", "server.js:142", "—", "Não", "Não", "Apaga em lote (F-07)"),
    ("GET /api/sensores/:id/leituras", "server.js:159", "path", "Não", "Não", "LIMIT 500"),
    ("GET /api/salas/:id/sensores", "server.js:166", "path", "Não", "Não", "—"),
    ("POST /api/telemetria", "server.js:172", "corpo id_sensor", "Não", "Não", "Forja leituras (F-08)"),
    ("GET /api/health", "server.js:178", "—", "Não", "n/a", "Público por natureza (ok)"),
]

# --------------------------------------------------------------------------
# ISSUES DO GITHUB
# --------------------------------------------------------------------------
ISSUES = [
    {
        "titulo": "[Segurança] Backend sem autenticação e autorização: qualquer cliente lê, comanda equipamentos e altera dados",
        "sev": "crítica", "cobre": ["F-01", "F-02", "F-05", "F-06"],
        "descricao": (
            "O backend Express não possui nenhuma camada de autenticação ou autorização: os únicos middlewares são "
            "`cors()` e `express.json()`. Todas as rotas (leitura, comando de VAV/climatizador, CRUD das 7 tabelas, "
            "provisionamento e telemetria) respondem a qualquer chamador, e o frontend também não envia credencial "
            "nem tem gates de papel. Não há isolamento por dono/tenant na DER. É explorável por qualquer cliente com "
            "alcance à porta 3001 (o servidor escuta em todas as interfaces) e, com o CORS `*`, por qualquer página "
            "web aberta no navegador de um operador."
        ),
        "evidencias": [
            ("backend/server.js:25-26", "js", "app.use(cors());\napp.use(express.json());"),
            ("backend/server.js:123-127", "js",
             "app.put(\"/api/climatizadores/:id\", (req, res) => {\n"
             "  const r = setClimatizador(req.params.id, req.body);\n"
             "  ..."),
            ("src/api/client.js:8-11", "js",
             "const res = await fetch(`${BASE}${path}`, {\n"
             "  headers: { \"Content-Type\": \"application/json\" },"),
            ("Verificação dinâmica", "text",
             "PUT /api/climatizadores/1 {\"ligado\":false} (Origin: https://evil.example) -> 200, ligado:0 gravado"),
        ],
        "impacto": (
            "Um atacante na rede (ou uma página maliciosa) pode desligar climatizadores, fechar VAVs, alterar "
            "setpoints, apagar/silenciar alertas e ler todo o estado operacional. Em ambiente hospitalar isso afeta "
            "temperatura, umidade e renovação de ar de áreas controladas e destrói a confiabilidade dos registros."
        ),
        "correcao": [
            "Adicionar middleware de autenticação global (JWT/sessão) antes de todas as rotas; `/api/health` pode ficar público.",
            "Definir papéis (ex.: `viewer` só GET; `operator` ações de VAV/climatizador/alertas; `admin` CRUD/provisionamento; `device` telemetria) e autorizar por rota no servidor.",
            "Proteger a rota de demonstração `PUT /api/salas/:id/vav/falha` (somente `admin` ou `NODE_ENV !== 'production'`).",
            "Enviar a credencial em `src/api/client.js` (header `Authorization`) e tratar 401/403; esconder UI por papel é só conveniência.",
            "Registrar o usuário autenticado nas ações (base para a trilha de auditoria).",
        ],
        "criterios": [
            "Requisição sem credencial a qualquer rota (exceto `/api/health`) retorna 401.",
            "Usuário `viewer` recebe 403 em qualquer PUT/POST/DELETE.",
            "Teste automatizado cobre 401/403/200 para cada grupo de rotas.",
            "A rota `vav/falha` não responde 200 em produção para usuário sem papel `admin`.",
            "O frontend em modo real envia a credencial e trata 401 redirecionando ao login.",
        ],
    },
    {
        "titulo": "[Segurança] CORS aberto (*) e servidor escutando em todas as interfaces",
        "sev": "alta", "cobre": ["F-03", "F-13"],
        "descricao": (
            "`cors()` sem opções responde `Access-Control-Allow-Origin: *` e aprova preflight para PUT/PATCH/DELETE, "
            "de modo que qualquer site aberto por um operador consegue ler e comandar o backend (drive-by). Além "
            "disso `app.listen(PORT)` sem host escuta em 0.0.0.0/::, e a resposta expõe `X-Powered-By: Express`."
        ),
        "evidencias": [
            ("backend/server.js:25", "js", "app.use(cors());"),
            ("backend/server.js:181", "js", "app.listen(PORT, () => {"),
            ("Verificação dinâmica", "text",
             "OPTIONS + Origin https://evil.example -> 204, Access-Control-Allow-Origin: *, "
             "Allow-Methods GET,HEAD,PUT,PATCH,POST,DELETE; netstat: 0.0.0.0:3901 e [::]:3901"),
        ],
        "impacto": "Qualquer página web deixa de estar isolada do backend; sem autenticação isso equivale a controle remoto do HVAC.",
        "correcao": [
            "Configurar `cors({ origin: [<origens do dashboard>], credentials: false })` com allowlist vinda de variável de ambiente.",
            "Escutar apenas em interface interna (`app.listen(PORT, HOST)`) e publicar atrás de proxy reverso com TLS.",
            "Desabilitar `X-Powered-By` (`app.disable('x-powered-by')`) e adicionar `helmet`.",
        ],
        "criterios": [
            "Preflight com `Origin` fora da allowlist não recebe `Access-Control-Allow-Origin`.",
            "O servidor não aceita conexões em interfaces não configuradas (verificado com netstat).",
            "Respostas não trazem o header `X-Powered-By`.",
        ],
    },
    {
        "titulo": "[Segurança] Ingestão de telemetria (REST) sem autenticação nem validação permite forjar leituras",
        "sev": "alta", "cobre": ["F-08"],
        "descricao": (
            "`POST /api/telemetria` grava leituras e dispara alertas/ntfy para qualquer chamador. O contrato "
            "recomenda `X-Device-Token`, mas não foi implementado, e `valor` não é validado (string aceita; objeto "
            "gera 500). É explorável por chamada direta, sem pré-condição."
        ),
        "evidencias": [
            ("backend/server.js:172-175", "js",
             "app.post(\"/api/telemetria\", (req, res) => {\n"
             "  const r = inserirLeitura(req.body);\n"
             "  res.status(r.ok ? 201 : 400).json(r);\n"
             "});"),
            ("backend/logic.js:12-19", "js",
             "export function inserirLeitura({ id_sensor, valor, qualidade = null }) {\n"
             "  ...\n"
             "    .run(valor, data_hora, qualidade, id_sensor);"),
            ("Verificação dinâmica", "text",
             "POST {\"id_sensor\":1,\"valor\":\"999\"} -> 201 e alerta crítico 'temperatura = 999C fora da faixa'"),
        ],
        "impacto": (
            "Mascarar uma condição crítica real (enviando valores normais), gerar alarmes/notificações falsos e "
            "inflar o banco com leituras inválidas."
        ),
        "correcao": [
            "Exigir token por dispositivo (ex.: `X-Device-Token`, comparado em tempo constante) e associá-lo ao(s) sensor(es) permitidos.",
            "Validar o corpo com schema (`id_sensor` inteiro, `valor` número finito, faixa plausível por tipo).",
            "Aplicar rate limit por dispositivo.",
        ],
        "criterios": [
            "Chamada sem token válido retorna 401; token de um dispositivo não grava em sensor de outro (403).",
            "`valor` não numérico/NaN/objeto retorna 400 sem stack trace.",
            "Teste automatizado cobre token ausente, inválido, sensor não autorizado e valor inválido.",
        ],
    },
    {
        "titulo": "[Segurança] Trilha de auditoria pode ser apagada anonimamente e alertas reconhecidos por qualquer um",
        "sev": "alta", "cobre": ["F-07"],
        "descricao": (
            "O `crud()` genérico expõe `DELETE /api/leituras/:id` e `DELETE /api/alertas/:id`; "
            "`DELETE /api/alertas/reconhecidos` apaga em lote e `POST /api/alertas/:id/reconhecer` silencia "
            "alarmes. O projeto apresenta esses registros como rastreabilidade exigida (NBR 7256/PMOC, "
            "`docs/API_CONTRACT.md`), mas nenhuma rota exige autenticação e não há soft-delete."
        ),
        "evidencias": [
            ("backend/server.js:67-70", "js",
             "app.delete(`/api/${rota}/:id`, (req, res) => {\n"
             "  db.prepare(`DELETE FROM ${tabela} WHERE \"${pk}\" = ?`).run(req.params.id);\n"
             "  res.status(204).end();\n"
             "});"),
            ("backend/server.js:135-145", "js",
             "app.post(\"/api/alertas/:id/reconhecer\", ...\napp.delete(\"/api/alertas/reconhecidos\", ..."),
            ("Verificação dinâmica", "text", "DELETE /api/leituras/1 -> 204; GET /api/leituras -> []"),
        ],
        "impacto": "Perda/adulteração de registros de rastreabilidade e supressão de alarmes críticos sem deixar rastro.",
        "correcao": [
            "Remover DELETE de `LEITURA_SENSOR` e `ALERTA` da API (registros append-only); usar arquivamento/soft-delete com retenção definida.",
            "Reconhecimento restrito a `operator`/`admin`, gravando usuário e data/hora (colunas novas em ALERTA).",
            "Substituir a limpeza em lote por arquivamento (`arquivado = 1`), nunca `DELETE`.",
        ],
        "criterios": [
            "`DELETE /api/leituras/:id` e `DELETE /api/alertas/:id` retornam 404/405 (rota inexistente).",
            "Reconhecer alerta exige autenticação e grava quem reconheceu e quando.",
            "Teste automatizado garante que nenhuma rota remove linhas de LEITURA_SENSOR/ALERTA.",
        ],
    },
    {
        "titulo": "[Segurança] Defaults públicos de MQTT e ntfy.sh (broker aberto, tópicos previsíveis) sem validação na inicialização",
        "sev": "alta", "cobre": ["F-09", "F-10"],
        "descricao": (
            "A ponte MQTT usa por padrão `mqtt://broker.hivemq.com:1883` (público, sem credenciais nem TLS) e o "
            "tópico `tcc-hvac-kaue/airquality`; os alertas usam o tópico público `tcc-hvac-alertas` no ntfy.sh. "
            "Esses valores estão no código, no `.env.example`, na documentação e no bundle do frontend. Quem "
            "conhece os tópicos pode publicar leituras falsas (que a ponte grava em LEITURA_SENSOR e que geram "
            "alertas) e ler/forjar as notificações. Nada na inicialização rejeita os defaults."
        ),
        "evidencias": [
            ("backend/mqttBridge.js:10-12", "js",
             "const MQTT_URL = process.env.MQTT_URL || \"mqtt://broker.hivemq.com:1883\";\n"
             "const MQTT_TOPIC = process.env.MQTT_TOPIC || \"tcc-hvac-kaue/airquality\";"),
            ("backend/logic.js:7-9", "js",
             "const NTFY_SERVER = process.env.NTFY_SERVER || \"https://ntfy.sh\";\n"
             "const NTFY_TOPIC = process.env.NTFY_TOPIC || \"tcc-hvac-alertas\";"),
            ("src/api/mqttLive.js:3,6 e src/api/mockBackend.js:22", "js",
             "export const DEFAULT_URL = \"wss://broker.hivemq.com:8884/mqtt\";\n"
             "export const DEFAULT_TOPIC = \"tcc-hvac-kaue/airquality\";\n"
             "topic: \"tcc-hvac-alertas\","),
        ],
        "impacto": "Falsificação de dados de sensores, alarmes falsos, mascaramento de condições reais e vazamento do conteúdo dos alertas.",
        "correcao": [
            "Usar broker MQTT próprio com TLS, usuário/senha por dispositivo e ACL por tópico; credenciais só via variáveis de ambiente.",
            "Usar ntfy com autenticação (ou tópico longo e aleatório gerado por instalação) e nunca embutir tópicos no bundle do frontend.",
            "Falhar a inicialização quando `MQTT_URL`, `MQTT_TOPIC` ou `NTFY_TOPIC` estiverem ausentes ou iguais aos defaults públicos (fail-fast).",
            "Validar o payload MQTT (tipos, faixas) antes de `inserirLeitura`.",
        ],
        "criterios": [
            "O backend não sobe com `MQTT_URL`/`NTFY_TOPIC` ausentes ou iguais aos defaults (mensagem de erro clara).",
            "A conexão MQTT usa TLS e credenciais; publicação sem credencial é negada pelo broker.",
            "O bundle de produção não contém o tópico ntfy nem o tópico MQTT (grep no `dist/`).",
            "`.env.example` traz apenas placeholders (`change-me`), nunca valores reais.",
        ],
    },
    {
        "titulo": "[Segurança] CRUD genérico contorna validações e permite mass assignment de colunas e chaves estrangeiras",
        "sev": "média", "cobre": ["F-04", "F-06"],
        "descricao": (
            "As validações de negócio (abertura 0–100, modo auto|manual, setpoint 16–30) existem apenas nas rotas "
            "dedicadas de `acoes.js` e na UI (slider de insuflamento 12–20 °C). O `crud()` genérico aceita qualquer "
            "valor em qualquer coluna não-PK — inclusive FKs (`id_sala`, `id_sensor`, `id_climatizador`) — e "
            "`tempInsuflamento` só é checado como número. Nenhum handler por ID verifica posse/escopo."
        ),
        "evidencias": [
            ("backend/server.js:33-36, 58-64", "js",
             "const editaveis = cols.filter((c) => c !== pk); // nunca deixa alterar a PK\n"
             "...\n"
             "const keys = editaveis.filter((k) => k in req.body);"),
            ("backend/acoes.js:80-84", "js", "const valor = Number(patch.tempInsuflamento);\nif (Number.isNaN(valor)) return { ok: false, ... };"),
            ("Verificação dinâmica", "text",
             "PUT /api/vavs/1 {\"abertura\":9999,\"modo\":\"xyz\",\"status\":\"qualquer\"} -> 200 gravado; "
             "PUT /api/salas/1 {\"setpoint\":-500} -> gravado"),
        ],
        "impacto": "Estados inconsistentes/perigosos gravados no banco e reatribuição de sensores/VAVs entre salas.",
        "correcao": [
            "Restringir o `crud()` a leitura (ou a recursos administrativos) e rotear toda escrita operacional pelas rotas dedicadas.",
            "Quando mantido, usar allowlist explícita de colunas por recurso (sem FKs) e validação central (zod/ajv) com os mesmos limites da UI.",
            "Validar `tempInsuflamento` (12–20 °C) e rejeitar alteração com o climatizador desligado, se essa for a regra.",
            "Após implementar autenticação, escopar cada consulta por dono/tenant.",
        ],
        "criterios": [
            "`PUT /api/vavs/:id` com `abertura` fora de 0–100 ou `modo` inválido retorna 400.",
            "Nenhuma rota permite alterar colunas de FK via corpo.",
            "`PUT /api/climatizadores/:id` com `tempInsuflamento` fora de 12–20 retorna 400.",
            "Testes automatizados cobrem cada limite de negócio no servidor.",
        ],
    },
    {
        "titulo": "[Segurança] Tratamento de erros e validação de entrada: stack traces expostos e tipos não validados",
        "sev": "baixa", "cobre": ["F-12", "F-13"],
        "descricao": (
            "Não há middleware de erro nem validação de corpo. Entradas malformadas geram exceções não tratadas e o "
            "Express responde HTML com stack completo e caminhos absolutos da máquina. Também não há rate limit nem "
            "paginação (`SELECT *` sem LIMIT)."
        ),
        "evidencias": [
            ("backend/server.js:26", "js", "app.use(express.json());\n// nenhum middleware de erro registrado"),
            ("backend/logic.js:12-19", "js", "export function inserirLeitura({ id_sensor, valor, qualidade = null }) {\n  ... // sem validação de tipo"),
            ("Verificação dinâmica", "text",
             "POST /api/telemetria {valor:{a:1}} -> 500 + stack; POST /api/salas '{bad' -> 400 + stack; "
             "DELETE /api/salas/1 -> 500 'FOREIGN KEY constraint failed' + stack (C:\\Users\\...)"),
        ],
        "impacto": "Vazamento de estrutura interna e caminhos; superfície maior para abuso e negação de serviço.",
        "correcao": [
            "Registrar middleware de erro global que responda JSON genérico (sem stack) e logue o detalhe no servidor; definir `NODE_ENV=production`.",
            "Validar corpo/params com schema (zod/ajv) e responder 400.",
            "Mapear violações de FK (`SqliteError`) para 409/400.",
            "Adicionar `express-rate-limit` e paginação (`LIMIT/OFFSET`) nas listagens.",
        ],
        "criterios": [
            "Nenhuma resposta de erro contém stack trace ou caminho de arquivo.",
            "Entradas inválidas retornam 400 com JSON `{ erro }`.",
            "Listagens aceitam `limit` (máx. definido) e retornam 429 sob excesso de requisições.",
        ],
    },
    {
        "titulo": "[Segurança] Exportação CSV vulnerável a injeção de fórmula",
        "sev": "baixa", "cobre": ["F-11"],
        "descricao": (
            "`esc()` em `LogsPage.jsx` apenas duplica aspas. Células iniciadas por `=`, `+`, `-`, `@`, TAB ou CR são "
            "interpretadas como fórmula ao abrir o CSV no Excel/LibreOffice. As células incluem `descricao`, `salaId` "
            "e campos de identificação. Hoje o dado vem do simulador; passa a ser explorável quando o backend "
            "implementar `/api/eventos`, pois nomes de sala e mensagens de alerta são graváveis anonimamente."
        ),
        "evidencias": [
            ("src/pages/LogsPage.jsx:31", "js", "const esc = (c) => `\"${String(c ?? \"\").replace(/\"/g, '\"\"')}\"`;"),
        ],
        "impacto": "Execução de fórmulas (exfiltração/comandos, conforme o leitor de planilha) na máquina de quem abrir o relatório.",
        "correcao": [
            "Prefixar com apóstrofo (`'`) qualquer célula de texto iniciada por `=`, `+`, `-`, `@`, TAB ou CR antes de aplicar as aspas.",
            "Aplicar a mesma regra aos campos de identificação (`ident.*`).",
        ],
        "criterios": [
            "Uma descrição `=HYPERLINK(\"http://x\")` é exportada como texto literal (`'=HYPERLINK...`).",
            "Teste unitário de `esc()` cobre `= + - @ TAB CR` e valores normais.",
        ],
    },
]

# --------------------------------------------------------------------------
# RECOMENDAÇÕES PRIORIZADAS
# --------------------------------------------------------------------------
RECOMENDACOES = [
    ("P1", "Implementar autenticação e autorização no backend (papéis viewer/operator/admin/device) e enviar a credencial pelo frontend.", "Issue 1 · F-01, F-02, F-05, F-06"),
    ("P1", "Restringir CORS a uma allowlist, escutar só em interface interna e publicar atrás de proxy com TLS.", "Issue 2 · F-03, F-13"),
    ("P1", "Autenticar dispositivos na ingestão (token por dispositivo em REST; broker MQTT próprio, com TLS e ACL) e validar o payload.", "Issues 3 e 5 · F-08, F-09"),
    ("P2", "Tornar a trilha de auditoria imutável (sem DELETE), com reconhecimento autenticado e rastreável.", "Issue 4 · F-07"),
    ("P2", "Trocar defaults públicos de MQTT/ntfy por configuração obrigatória (fail-fast) e retirar tópicos do bundle.", "Issue 5 · F-09, F-10"),
    ("P2", "Restringir o CRUD genérico (allowlist de colunas, sem FKs) e centralizar as validações no servidor.", "Issue 6 · F-04, F-06"),
    ("P3", "Middleware de erro sem stack, validação por schema, rate limit e paginação.", "Issue 7 · F-12, F-13"),
    ("P3", "Neutralizar fórmulas na exportação CSV.", "Issue 8 · F-11"),
    ("P3", "Preventivo: as rotas que o frontend chama e o backend ainda não tem (/api/parametros, /api/ntfy, /api/banheiros, /api/eventos, /api/identificacao, /api/fonte-externa) devem nascer com autorização; em PUT /api/ntfy não aceitar `server` arbitrário (SSRF) — usar allowlist.", "Sem achado (não implementadas)"),
]
