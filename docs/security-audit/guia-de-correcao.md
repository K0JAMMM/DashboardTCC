# Guia de correção das vulnerabilidades — Dashboard de Automação HVAC (TCC)

Este guia explica **como corrigir cada achado** do [relatório de auditoria](relatorio-auditoria-seguranca.pdf)
(13 achados, IDs `F-01` a `F-13`) e como **provar que foi corrigido**. As 8 issues prontas para o GitHub
estão em [`issues-github.md`](issues-github.md); aqui está o "como fazer".

> Os trechos de código são **propostas** adaptadas à stack do projeto (Node ESM, Express 4, better-sqlite3,
> React/Vite). Nada disso foi aplicado ao repositório. Os números de linha citados são os da versão auditada
> (`6b09e2f`, branch `feature/framework`).

---

## 1. Visão geral

| Achado | Sev. | Tema | Seção | Issue |
|--------|------|------|-------|-------|
| F-02 | Crítica | Backend sem autenticação/autorização | [5](#5-fase-2--autenticação-e-autorização) | 1 |
| F-01 | Média | Sem isolamento; listagens abertas | [5](#5-fase-2--autenticação-e-autorização) | 1 |
| F-05 | Média | Rota de "simular falha" em produção | [5.6](#56-rota-de-demonstração-f-05) | 1 |
| F-03 | Alta | CORS `*` | [4.3](#43-cors-bind-helmet-e-rate-limit-f-03-f-13) | 2 |
| F-13 | Info | Escuta em todas as interfaces, `X-Powered-By`, sem rate limit | [4.3](#43-cors-bind-helmet-e-rate-limit-f-03-f-13) | 2 e 7 |
| F-08 | Alta | Telemetria REST sem autenticação/validação | [6.1](#61-telemetria-rest-autenticada-e-validada-f-08) | 3 |
| F-07 | Alta | Trilha de auditoria apagável | [7.1](#71-trilha-de-auditoria-imutável-f-07) | 4 |
| F-09 | Alta | MQTT público, sem TLS/credenciais | [6.2](#62-mqtt-com-tls-e-credenciais-f-09) | 5 |
| F-10 | Média | Tópico ntfy público e padrão | [6.3](#63-ntfy-f-10) | 5 |
| F-04 | Média | Limites só na UI/rota dedicada | [7.2](#72-crud-genérico-restrito-f-04-f-06) | 6 |
| F-06 | Média | Mass assignment / sem posse por ID | [7.2](#72-crud-genérico-restrito-f-04-f-06) | 6 |
| F-12 | Baixa | Stack trace e entrada sem validação | [4.4](#44-tratamento-de-erros-e-validação-f-12) | 7 |
| F-11 | Baixa | Injeção de fórmula no CSV | [8](#8-fase-5--exportação-csv-f-11) | 8 |

### Ordem recomendada (do maior risco para o menor)

| Fase | O que fazer | Achados | Esforço estimado* |
|------|-------------|---------|-------------------|
| 0 | Mitigações imediatas (sem mudar arquitetura) | F-03, F-13, F-09, F-10 | ~1 h |
| 1 | Configuração fail-fast, helmet, CORS, rate limit, erros | F-03, F-12, F-13, F-09/10 | ~½ dia |
| 2 | Autenticação, papéis e login no frontend | F-01, F-02, F-05 | ~1–2 dias |
| 3 | Dispositivos (ESP32) e MQTT/ntfy seguros | F-08, F-09, F-10 | ~1 dia |
| 4 | Trilha de auditoria imutável e CRUD restrito | F-04, F-06, F-07 | ~1 dia |
| 5 | CSV + testes automatizados | F-11 | ~½ dia |

\* Estimativa grosseira para uma pessoa que já conhece o projeto.

**Regra de ouro:** as correções P1 (fases 0–3) dependem umas das outras. Autenticação sem CORS restrito
ainda permite ataque a partir do navegador do operador; CORS restrito sem autenticação deixa a rede inteira
mandar no HVAC.

---

## 2. Dependências e organização

Instale só o necessário (no diretório `backend/`):

```bash
npm install jsonwebtoken zod helmet express-rate-limit
```

- `jsonwebtoken` — emitir/validar o token de sessão.
- `zod` — validar corpo/params (3 ou 4; a API usada abaixo é a mesma).
- `helmet` — cabeçalhos de segurança.
- `express-rate-limit` — limitar requisições.

Hash de senha usa o `crypto.scrypt` nativo do Node (sem dependência extra).

**Carregar o `.env` sem biblioteca:** o Node 20.6+ suporta `--env-file`. Ajuste `backend/package.json`:

```json
"scripts": {
  "start": "node --env-file=.env server.js",
  "dev": "node --env-file=.env --watch server.js"
}
```

**Separe `app` de `server`** para poder testar sem abrir porta: mova toda a criação do Express para
`backend/app.js` (que faz `export const app = express()` e registra as rotas) e deixe em `backend/server.js`
apenas `app.listen(...)` e `startMqtt()`.

---

## 3. Fase 0 — mitigações imediatas (≈1 hora, sem novo código de arquitetura)

Faça agora, mesmo antes do restante:

1. **Não exponha a porta 3001.** Rode o backend só em localhost enquanto não houver autenticação:
   em `server.js:181` use `app.listen(PORT, "127.0.0.1", ...)`. O frontend em dev já fala com o backend pelo
   proxy do Vite (`vite.config.js`), então funciona igual.
2. **Troque `app.use(cors())` (`server.js:25`) por CORS fechado.** Com o proxy do Vite (mesma origem) você
   não precisa de CORS nenhum: remova a linha ou use `cors({ origin: false })`.
3. **Troque os tópicos públicos.** Gere valores novos e configure por `.env`:
   ```bash
   node -e "console.log('hvac-' + require('crypto').randomBytes(16).toString('hex'))"
   ```
   Use um valor para o tópico MQTT e outro para o tópico ntfy, e atualize o firmware do ESP32 com o novo tópico
   MQTT. **Trocar é obrigatório, apagar do código não basta**: os valores antigos
   (`tcc-hvac-alertas`, `tcc-hvac-kaue/airquality`) continuam no histórico do git e no remoto (`origin`),
   então devem ser considerados públicos para sempre.
4. **Não deixe o ntfy ligado com o tópico antigo:** `NTFY_ENABLED=false` até trocar o tópico.

---

## 4. Fase 1 — base de configuração e endurecimento

### 4.1 Configuração com falha na inicialização (F-09, F-10)

Crie `backend/config.js`. Ele lê todas as variáveis num só lugar e **recusa subir** se algo estiver ausente
ou igual a um default público — é o que impede "o default vira segredo real" sem ninguém perceber.

```js
// backend/config.js
const DEFAULTS_PUBLICOS = new Set([
  "change-me", "changeme", "secret", "password",
  "tcc-hvac-alertas", "tcc-hvac-kaue/airquality",
  "mqtt://broker.hivemq.com:1883", "https://ntfy.sh",   // valores antigos do projeto
]);

function obrigatoria(nome, { minLen = 1 } = {}) {
  const v = process.env[nome];
  if (!v || v.length < minLen || DEFAULTS_PUBLICOS.has(v)) {
    throw new Error(`Configuração inválida: ${nome} ausente, curta demais ou igual a um default público.`);
  }
  return v;
}

const producao = process.env.NODE_ENV === "production";
const ntfyAtivo = process.env.NTFY_ENABLED !== "false";

export const config = {
  producao,
  port: Number(process.env.PORT || 3001),
  host: process.env.HOST || "127.0.0.1",                       // nunca 0.0.0.0 por padrão
  corsOrigins: (process.env.CORS_ORIGINS || "").split(",").map((s) => s.trim()).filter(Boolean),
  jwtSecret: obrigatoria("JWT_SECRET", { minLen: 32 }),
  mqtt: {
    url: obrigatoria("MQTT_URL"),
    topic: obrigatoria("MQTT_TOPIC"),
    username: obrigatoria("MQTT_USERNAME"),
    password: obrigatoria("MQTT_PASSWORD"),
    salaId: Number(process.env.SALA_ID || 1),
  },
  ntfy: ntfyAtivo
    ? { ativo: true, server: obrigatoria("NTFY_SERVER"), topic: obrigatoria("NTFY_TOPIC"), token: process.env.NTFY_TOKEN || null }
    : { ativo: false },
};

if (producao && !/^(mqtts|wss|ssl|tls):\/\//.test(config.mqtt.url)) {
  throw new Error("Em produção, MQTT_URL deve usar TLS (mqtts://).");
}
```

Depois, faça `logic.js`, `mqttBridge.js` e `server.js` lerem de `config` em vez de `process.env.X || "literal"`
(`logic.js:7-9`, `mqttBridge.js:10-12`, `server.js:180`).

**`backend/.env.example`** passa a ter apenas placeholders e instruções de geração (nunca valores reais):

```dotenv
NODE_ENV=production
PORT=3001
HOST=127.0.0.1
CORS_ORIGINS=                      # vazio = nenhuma origem cross-site (use proxy reverso na mesma origem)

# node -e "console.log(require('crypto').randomBytes(48).toString('hex'))"
JWT_SECRET=

MQTT_URL=mqtts://SEU-BROKER:8883
MQTT_USERNAME=
MQTT_PASSWORD=
MQTT_TOPIC=                        # ex.: hvac/<instalacao>/telemetria (gere um sufixo aleatório)
SALA_ID=1

NTFY_ENABLED=true
NTFY_SERVER=
NTFY_TOPIC=                        # node -e "console.log('hvac-'+require('crypto').randomBytes(16).toString('hex'))"
NTFY_TOKEN=                        # se o servidor ntfy exigir autenticação
```

> `.env` continua no `.gitignore` (já está, na raiz e em `backend/`). Não há segredo real no repositório
> hoje — a meta é manter assim.

### 4.2 Remover os valores públicos do frontend (F-09, F-10)

Tudo que está em `src/` ou em `VITE_*` **vai para o bundle e para o navegador de qualquer um**. Portanto:

- `src/api/mockBackend.js:22` — troque `topic: "tcc-hvac-alertas"` por `topic: ""`.
- `src/api/mqttLive.js:3,6` — troque `DEFAULT_URL`/`DEFAULT_TOPIC` por strings vazias; o operador já digita
  broker e tópico na tela "Sensor ao vivo" (`SensorAoVivoPage.jsx:84,88`).
- Nunca coloque senha de broker em `VITE_*`. Se a tela ao vivo precisar de broker autenticado, use um usuário
  MQTT **somente leitura**, restrito por ACL ao tópico (ver 6.2), ou faça o backend repassar os dados por
  uma rota autenticada.

Confirme depois com o build:

```bash
npm run build && grep -r "tcc-hvac" dist/ || echo "bundle limpo"
```

### 4.3 CORS, bind, helmet e rate limit (F-03, F-13)

No `app.js`, no lugar de `app.use(cors())`:

```js
import helmet from "helmet";
import cors from "cors";
import { rateLimit } from "express-rate-limit";
import { config } from "./config.js";

app.disable("x-powered-by");                       // F-13
app.use(helmet());

// F-03: allowlist explícita. Array vazio => nenhuma origem cross-site é aceita.
app.use(cors({
  origin: config.corsOrigins,
  methods: ["GET", "POST", "PUT"],                 // DELETE removido (ver 7.1)
  allowedHeaders: ["Content-Type", "Authorization"],
}));

app.use(express.json({ limit: "20kb" }));          // corpo pequeno basta neste sistema

app.use("/api", rateLimit({ windowMs: 60_000, limit: 300, standardHeaders: "draft-7", legacyHeaders: false }));
```

E no `server.js`:

```js
app.listen(config.port, config.host, () => { /* ... */ });   // F-13: era app.listen(PORT)
```

**Em produção**, publique o backend atrás de um proxy reverso com TLS (Nginx/Caddy) que sirva o frontend e
a API **na mesma origem** — assim `CORS_ORIGINS` pode ficar vazio e o navegador nunca faz requisição
cross-site.

### 4.4 Tratamento de erros e validação (F-12)

Registre **depois de todas as rotas**:

```js
import { ZodError } from "zod";

app.use((err, _req, res, _next) => {
  if (err instanceof ZodError) {
    return res.status(400).json({
      erro: "entrada inválida",
      detalhes: err.issues.map((i) => ({ campo: i.path.join("."), mensagem: i.message })),
    });
  }
  if (err.type === "entity.parse.failed") return res.status(400).json({ erro: "JSON inválido" });
  if (err.code?.startsWith("SQLITE_CONSTRAINT")) return res.status(409).json({ erro: "violação de integridade" });
  console.error(err);                               // detalhe só no log do servidor
  res.status(500).json({ erro: "erro interno" });   // nunca stack nem caminho de arquivo
});
```

Como o Express 4 **não** captura rejeições de handlers `async`, envolva-os com `try/catch` + `next(e)` (como
no login, mais abaixo) ou use um pequeno wrapper.

Nas listagens, adicione paginação para acabar com o `SELECT *` sem `LIMIT` (`server.js:39`):

```js
const limite = Math.min(Number(req.query.limit) || 100, 500);
const offset = Math.max(Number(req.query.offset) || 0, 0);
db.prepare(`SELECT * FROM ${tabela} ORDER BY "${pk}" DESC LIMIT ? OFFSET ?`).all(limite, offset);
```

---

## 5. Fase 2 — autenticação e autorização

Hoje **nenhuma rota** exige credencial (F-02) e nada separa quem lê de quem comanda (F-01). A correção tem
quatro peças: usuários com papéis, login, middleware e a matriz de permissões.

### 5.1 Tabela de usuários

Em `backend/schema.sql` (o mesmo padrão aditivo já usado no projeto):

```sql
CREATE TABLE IF NOT EXISTS USUARIO (
  id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
  login      TEXT NOT NULL UNIQUE,
  senha_hash TEXT NOT NULL,
  papel      TEXT NOT NULL CHECK (papel IN ('viewer', 'operator', 'admin'))
);
```

Papéis: **viewer** só lê · **operator** comanda VAV/climatizador/alertas · **admin** gerencia estrutura e usuários.

### 5.2 Hash de senha (sem dependência)

```js
// backend/senha.js
import crypto from "node:crypto";

const scrypt = (senha, salt) =>
  new Promise((ok, erro) => crypto.scrypt(senha, salt, 64, (e, k) => (e ? erro(e) : ok(k))));

export async function hashSenha(senha) {
  const salt = crypto.randomBytes(16);
  return `${salt.toString("hex")}:${(await scrypt(senha, salt)).toString("hex")}`;
}

export async function verificarSenha(senha, armazenado) {
  const [salt, hash] = armazenado.split(":");
  const esperado = Buffer.from(hash, "hex");
  const calculado = await scrypt(senha, Buffer.from(salt, "hex"));
  return calculado.length === esperado.length && crypto.timingSafeEqual(calculado, esperado);
}
```

**Criar o primeiro admin sem hardcode** — script `backend/scripts/criar-usuario.js`:

```js
import { db } from "../db.js";
import { hashSenha } from "../senha.js";

const [login, papel] = process.argv.slice(2);
const senha = process.env.NOVA_SENHA;              // nunca como argumento de linha de comando
if (!login || !["viewer", "operator", "admin"].includes(papel) || !senha || senha.length < 12) {
  console.error("uso: NOVA_SENHA='(12+ caracteres)' node scripts/criar-usuario.js <login> <viewer|operator|admin>");
  process.exit(1);
}
db.prepare("INSERT INTO USUARIO (login, senha_hash, papel) VALUES (?, ?, ?)").run(login, await hashSenha(senha), papel);
console.log(`usuário ${login} (${papel}) criado`);
```

### 5.3 Middleware de autenticação e de papel

```js
// backend/auth.js
import jwt from "jsonwebtoken";
import { config } from "./config.js";

export function autenticar(req, res, next) {
  const m = /^Bearer (.+)$/.exec(req.get("authorization") || "");
  if (!m) return res.status(401).json({ erro: "não autenticado" });
  try {
    req.usuario = jwt.verify(m[1], config.jwtSecret, { algorithms: ["HS256"] });   // fixa o algoritmo
    next();
  } catch {
    res.status(401).json({ erro: "token inválido ou expirado" });
  }
}

const NIVEL = { viewer: 1, operator: 2, admin: 3 };
export const exigir = (minimo) => (req, res, next) =>
  NIVEL[req.usuario?.papel] >= NIVEL[minimo] ? next() : res.status(403).json({ erro: "sem permissão" });
```

### 5.4 Login (com limite de tentativas)

```js
import jwt from "jsonwebtoken";
import { z } from "zod";
import { rateLimit } from "express-rate-limit";
import { hashSenha, verificarSenha } from "./senha.js";

const limiteLogin = rateLimit({ windowMs: 15 * 60_000, limit: 10, standardHeaders: "draft-7", legacyHeaders: false });
const loginSchema = z.object({ login: z.string().min(1).max(64), senha: z.string().min(1).max(200) }).strict();
const HASH_FALSO = await hashSenha("nao-importa");   // iguala o tempo quando o usuário não existe

app.post("/api/login", limiteLogin, async (req, res, next) => {
  try {
    const { login, senha } = loginSchema.parse(req.body);
    const u = db.prepare("SELECT * FROM USUARIO WHERE login = ?").get(login);
    const ok = await verificarSenha(senha, u?.senha_hash ?? HASH_FALSO);
    if (!u || !ok) return res.status(401).json({ erro: "credenciais inválidas" });
    const token = jwt.sign({ sub: u.id_usuario, login: u.login, papel: u.papel }, config.jwtSecret,
                           { algorithm: "HS256", expiresIn: "8h" });
    res.json({ token, papel: u.papel });
  } catch (e) { next(e); }
});
```

### 5.5 Ordem das rotas e matriz de permissões

A ordem de registro importa: rotas públicas/de dispositivo **antes** do `autenticar`; o resto depois.

```js
// 1) públicas
app.get("/api/health", ...);
app.post("/api/login", ...);

// 2) dispositivos (ESP32) — token próprio, ver 6.1
app.post("/api/telemetria", autenticarDispositivo, ...);

// 3) tudo daqui para baixo exige usuário autenticado
app.use("/api", autenticar);
app.use("/api", (req, res, next) =>                       // escrita exige, no mínimo, operator
  req.method === "GET" ? next() : exigir("operator")(req, res, next));

// 4) rotas de administração
app.post("/api/salas/completa", exigir("admin"), ...);
```

| Rota | Papel mínimo |
|------|--------------|
| `GET /api/health`, `POST /api/login` | público |
| `POST /api/telemetria` | dispositivo (token próprio) |
| Todos os `GET /api/*` | viewer |
| `PUT /api/salas/:id/vav`, `/vav/modo`, `/setpoint`, `PUT /api/climatizadores/:id` | operator |
| `POST /api/alertas/:id/reconhecer` | operator (grava quem e quando — ver 7.1) |
| `POST /api/salas/completa`, escrita estrutural do `crud()` | admin |
| `PUT /api/salas/:id/vav/falha` (demo) | admin **e** fora de produção (ver 5.6) |

### 5.6 Rota de demonstração (F-05)

A rota `PUT /api/salas/:salaId/vav/falha` (`server.js:108`) é uma função de teste. Deixe-a existir **só
fora de produção**:

```js
if (!config.producao) {
  app.put("/api/salas/:salaId/vav/falha", exigir("admin"), (req, res) => { /* handler atual */ });
}
```

E no frontend esconda o botão em produção (`RoomCard.jsx:159-166`) — `import.meta.env.DEV` é substituído em
tempo de build e o código morto sai do bundle:

```jsx
{import.meta.env.DEV && (
  <button className="btn btn--ghost" onClick={() => setVavFault(room.id, room.vav.estado !== "falha")}>
    {room.vav.estado === "falha" ? "Limpar falha" : "Simular falha"}
  </button>
)}
```

### 5.7 Frontend: login e credencial (`src/api/client.js`)

Hoje `client.js:8-11` envia só `Content-Type`. Passe a enviar o token e a tratar 401:

```js
let token = sessionStorage.getItem("hvac_token");
export const setToken = (t) => {
  token = t;
  t ? sessionStorage.setItem("hvac_token", t) : sessionStorage.removeItem("hvac_token");
};

async function http(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  if (res.status === 401) { setToken(null); window.dispatchEvent(new Event("auth:expired")); }
  if (!res.ok) throw new Error(`HTTP ${res.status} em ${path}`);
  if (res.status === 204) return null;
  return res.json();
}
```

Crie uma `LoginPage.jsx` (formulário de login/senha → `POST /api/login` → `setToken`) e faça o `App.jsx`
redirecionar para ela quando não houver token ou quando o evento `auth:expired` disparar.

> **Esconder botões por papel na UI é só conveniência.** A barreira real é o `exigir(...)` no servidor —
> exatamente a lição de F-04: tudo que a UI restringe precisa ser imposto também no backend.

**Sobre onde guardar o token:** `sessionStorage` é simples, e hoje o frontend não tem sinks de XSS
(auditoria S-07). Se um dia renderizar HTML/markdown de terceiros, prefira cookie `HttpOnly; SameSite=Strict`
(com CORS restrito e sem `credentials` para outras origens).

### 5.8 (Opcional) Isolamento por estabelecimento — F-01

Hoje o sistema é single-tenant (um EAS), e o F-01 se resolve com os papéis acima. **Só se um dia o sistema
atender mais de um estabelecimento**, adicione `id_estabelecimento` em `CLIMATIZADOR` e `USUARIO`, coloque
o valor no JWT e derive o escopo de tudo por junção (`SALA → CLIMATIZADOR → estabelecimento`):

```js
// toda leitura/escrita de sala passa por UMA função de acesso a dados:
const salaDoUsuario = (idSala, usuario) => db.prepare(`
  SELECT s.* FROM SALA s JOIN CLIMATIZADOR c ON c.id_climatizador = s.id_climatizador
  WHERE s.id_sala = ? AND c.id_estabelecimento = ?`).get(idSala, usuario.est);
```

Se o resultado for `undefined`, responda **404** (não 403, para não revelar que o ID existe).

---

## 6. Fase 3 — dispositivos, MQTT e ntfy

### 6.1 Telemetria REST autenticada e validada (F-08)

**a) Um token por dispositivo.** Tabela nova (guarde só o **hash** do token):

```sql
CREATE TABLE IF NOT EXISTS DISPOSITIVO (
  id_dispositivo INTEGER PRIMARY KEY AUTOINCREMENT,
  nome           TEXT NOT NULL,
  token_hash     TEXT NOT NULL UNIQUE,
  id_sala        INTEGER NOT NULL REFERENCES SALA (id_sala)
);
```

Gere o token uma vez (mostre-o na tela e grave só o hash):

```js
const token = crypto.randomBytes(32).toString("hex");                 // 256 bits: coloque no firmware
const hash  = crypto.createHash("sha256").update(token).digest("hex"); // isto vai para o banco
```

**b) Middleware do dispositivo** (implementa o `X-Device-Token` já recomendado em `docs/API_CONTRACT.md:150`):

```js
export function autenticarDispositivo(req, res, next) {
  const token = req.get("x-device-token") || "";
  const hash = crypto.createHash("sha256").update(token).digest("hex");
  const disp = db.prepare("SELECT * FROM DISPOSITIVO WHERE token_hash = ?").get(hash);
  if (!disp) return res.status(401).json({ erro: "dispositivo não autorizado" });
  req.dispositivo = disp;
  next();
}
```

**c) O dispositivo só grava nos sensores da própria sala:**

```js
app.post("/api/telemetria", autenticarDispositivo, (req, res, next) => {
  try {
    const { id_sensor, valor, qualidade } = leituraSchema.parse(req.body);
    const sensor = db.prepare("SELECT id_sala FROM SENSOR WHERE id_sensor = ?").get(id_sensor);
    if (!sensor || sensor.id_sala !== req.dispositivo.id_sala) return res.status(403).json({ erro: "sensor não pertence a este dispositivo" });
    const r = inserirLeitura({ id_sensor, valor, qualidade });
    res.status(r.ok ? 201 : 400).json(r);
  } catch (e) { next(e); }
});
```

**d) Validação de tipo e de faixa física — dentro de `inserirLeitura`** (`logic.js:12`), para valer tanto no
caminho REST quanto no MQTT:

```js
const leituraSchema = z.object({
  id_sensor: z.number().int().positive(),
  valor: z.number().finite(),                       // rejeita string, objeto, NaN, Infinity
  qualidade: z.string().max(20).optional(),
}).strict();

const FAIXA_FISICA = { temperatura: [-40, 85], umidade: [0, 100], co2: [0, 10000] };

export function inserirLeitura({ id_sensor, valor, qualidade = null }) {
  if (!Number.isInteger(id_sensor)) return { ok: false, erro: "id_sensor inválido" };
  if (typeof valor !== "number" || !Number.isFinite(valor)) return { ok: false, erro: "valor deve ser número finito" };
  const sensor = db.prepare("SELECT * FROM SENSOR WHERE id_sensor = ?").get(id_sensor);
  if (!sensor) return { ok: false, erro: "sensor inexistente" };
  const faixa = FAIXA_FISICA[sensor.tipo];
  if (faixa && (valor < faixa[0] || valor > faixa[1])) return { ok: false, erro: "valor fora da faixa física do sensor" };
  /* ... resto igual ... */
}
```

> Uma leitura fisicamente impossível (ex.: 999 °C) não deve virar "dado normal" nem sumir sem rastro: registre-a
> num log (ou tabela própria) — falha de sensor também é informação operacional.

Depois disso, o teste que antes gerava um alerta falso (`{"id_sensor":1,"valor":"999"}`) passa a retornar **401**
sem token e **400** com token.

### 6.2 MQTT com TLS e credenciais (F-09)

O ponto central: **não use broker público** (HiveMQ público) para dado operacional. Use um broker próprio
(ex.: Mosquitto) com TLS, usuário/senha e ACL por tópico.

`mosquitto.conf`:

```conf
listener 8883
cafile   /mosquitto/certs/ca.crt
certfile /mosquitto/certs/server.crt
keyfile  /mosquitto/certs/server.key
allow_anonymous false
password_file /mosquitto/config/passwd
acl_file      /mosquitto/config/acl
```

`acl` — cada cliente só faz o que precisa:

```conf
user hvac-backend
topic read hvac/inst-XXXX/telemetria

user esp32-sala1
topic write hvac/inst-XXXX/telemetria
```

(Crie os usuários com `mosquitto_passwd -c /mosquitto/config/passwd hvac-backend`.)

Na ponte (`mqttBridge.js:18`), conecte com TLS e credenciais e valide o tópico de entrada:

```js
const client = mqtt.connect(config.mqtt.url, {          // mqtts://...
  username: config.mqtt.username,
  password: config.mqtt.password,
  rejectUnauthorized: true,                             // valida o certificado do broker
  reconnectPeriod: 5000,
});
```

O `client.on("message")` já usa `inserirLeitura`, então herda a validação de tipo/faixa de 6.1. Com ACL, o
tópico só aceita quem tem credencial — fechando o vetor de "qualquer um publica leitura falsa".

> **Ajuste relacionado:** `ConfigContext.jsx` envia telemetria do navegador para `POST /api/telemetria` com
> o formato `{salaId, temperatura, ...}`, que não é o do backend (`{id_sensor, valor}`) — hoje já falha com
> 400. Com token de dispositivo, o navegador **não deve** postar telemetria: o backend já assina o MQTT.
> Remova esse caminho e deixe a tela "Sensor ao vivo" apenas como visualização.

### 6.3 ntfy (F-10)

- **Tópico não adivinhável** (gerado no passo 3.3) ou, melhor, **servidor ntfy próprio/com controle de acesso**
  e um token de acesso enviado no cabeçalho:

```js
// logic.js — enviarNtfy
await fetch(`${config.ntfy.server}/${config.ntfy.topic}`, {
  method: "POST",
  headers: {
    Title: ..., Priority: ..., Tags: ...,
    ...(config.ntfy.token ? { Authorization: `Bearer ${config.ntfy.token}` } : {}),
  },
  body: mensagem,
});
```

- O `config.js` (4.1) já **recusa subir** com o tópico padrão ou ausente.
- Ao implementar no futuro o `PUT /api/ntfy` (o frontend já chama), **não aceite um `server` arbitrário**
  vindo do cliente — o backend faria requisições para qualquer URL (SSRF). Use uma allowlist ou deixe o
  servidor apenas em variável de ambiente.

---

## 7. Fase 4 — trilha de auditoria e CRUD genérico

### 7.1 Trilha de auditoria imutável (F-07)

**Problema:** `DELETE /api/leituras/:id`, `DELETE /api/alertas/:id` e `DELETE /api/alertas/reconhecidos`
(`server.js:67-70`, `:142`) apagam o que o projeto declara ser registro de rastreabilidade (NBR 7256/PMOC).

**a) Tire o DELETE da API.** Com o `crud()` reformulado (7.2), `LEITURA_SENSOR` e `ALERTA` ficam
**somente leitura** — não há rota de escrita/remoção para eles.

**b) Defesa em profundidade no próprio banco.** Em `schema.sql` (roda a cada start, `IF NOT EXISTS`):

```sql
CREATE TRIGGER IF NOT EXISTS trg_leitura_sem_delete BEFORE DELETE ON LEITURA_SENSOR
BEGIN SELECT RAISE(ABORT, 'LEITURA_SENSOR é append-only'); END;

CREATE TRIGGER IF NOT EXISTS trg_leitura_sem_update BEFORE UPDATE ON LEITURA_SENSOR
BEGIN SELECT RAISE(ABORT, 'LEITURA_SENSOR é append-only'); END;

CREATE TRIGGER IF NOT EXISTS trg_alerta_sem_delete BEFORE DELETE ON ALERTA
BEGIN SELECT RAISE(ABORT, 'ALERTA não pode ser removido (use arquivado)'); END;

CREATE TRIGGER IF NOT EXISTS trg_alerta_campos_imutaveis
BEFORE UPDATE OF tipo, mensagem, nivel, data_hora, id_sala, id_sensor ON ALERTA
BEGIN SELECT RAISE(ABORT, 'campos do ALERTA são imutáveis'); END;
```

**c) "Limpar reconhecidos" vira arquivamento**, e o reconhecimento passa a registrar **quem** e **quando**.
Migração no padrão existente de `db.js` (`migrar()`):

```js
if (!colunas("ALERTA").includes("arquivado")) {
  db.exec(`ALTER TABLE ALERTA ADD COLUMN arquivado INTEGER DEFAULT 0`);
}
if (!colunas("ALERTA").includes("reconhecido_por")) {
  db.exec(`ALTER TABLE ALERTA ADD COLUMN reconhecido_por INTEGER REFERENCES USUARIO (id_usuario)`);
  db.exec(`ALTER TABLE ALERTA ADD COLUMN reconhecido_em TEXT`);
}
```

E em `acoes.js`:

```js
export function reconhecerAlerta(idAlerta, idUsuario) {
  const a = db.prepare("SELECT id_alerta FROM ALERTA WHERE id_alerta = ?").get(idAlerta);
  if (!a) return { ok: false, status: 404, erro: `alerta ${idAlerta} nao existe` };
  db.prepare("UPDATE ALERTA SET reconhecido = 1, reconhecido_por = ?, reconhecido_em = ? WHERE id_alerta = ?")
    .run(idUsuario, new Date().toISOString(), idAlerta);
  return { ok: true, alertas: listarAlertas() };
}

export function limparReconhecidos() {                       // antes: DELETE
  db.prepare("UPDATE ALERTA SET arquivado = 1 WHERE reconhecido = 1").run();
  return { ok: true, alertas: listarAlertas() };
}

// listarAlertas(): acrescente  WHERE arquivado = 0
```

No handler: `reconhecerAlerta(req.params.id, req.usuario.sub)`.

**d) Retenção e cópia.** Defina o prazo de guarda com o responsável técnico (PMOC/EAS) e faça backup do
`hvac.db` (com `sqlite3 hvac.db ".backup 'copia.db'"`, que é seguro com o modo WAL). Expurgo por prazo deve
ser um **script de manutenção** deliberado, nunca uma rota da API.

### 7.2 CRUD genérico restrito (F-04, F-06)

**Problema:** o `crud()` (`server.js:33-70`) aceita **qualquer coluna não-PK**, inclusive chaves estrangeiras,
e ignora as validações de `acoes.js`. A correção é trocar "tudo que não é PK" por **allowlist com schema estrito**.

**a) Um único lugar com os limites de negócio** — `backend/limites.js`, usado pelo servidor (e espelhado na UI):

```js
export const LIMITES = {
  abertura: [0, 100],
  setpoint: [16, 30],
  insuflamento: [12, 20],
};
```

**b) `crud()` com leitura por padrão e escrita apenas quando houver schema:**

```js
function crud(rota, tabela, pk, { criar = null, atualizar = null } = {}) {
  // Leitura (viewer): listagem paginada e por id
  app.get(`/api/${rota}`, (req, res) => { /* com LIMIT/OFFSET (4.4) */ });
  app.get(`/api/${rota}/:id`, (req, res) => { /* como hoje */ });

  if (criar) {
    app.post(`/api/${rota}`, exigir("admin"), (req, res, next) => {
      try {
        const dados = criar.parse(req.body);                       // .strict(): chave desconhecida => 400
        const cols = Object.keys(dados);                           // vêm do schema, não do cliente
        const info = db.prepare(
          `INSERT INTO ${tabela} (${cols.map((c) => `"${c}"`).join(", ")}) VALUES (${cols.map(() => "?").join(", ")})`
        ).run(...cols.map((c) => dados[c]));
        res.status(201).json(db.prepare(`SELECT * FROM ${tabela} WHERE "${pk}" = ?`).get(info.lastInsertRowid));
      } catch (e) { next(e); }
    });
  }
  if (atualizar) {
    app.put(`/api/${rota}/:id`, exigir("admin"), (req, res, next) => { /* idem, com atualizar.parse */ });
  }
  // Sem DELETE genérico: remoção de entidade estrutural deve ser uma rota explícita, com checagem de dependências.
}
```

**c) Registro — só o que faz sentido é gravável, e nunca FKs no PUT:**

```js
import { z } from "zod";
import { LIMITES } from "./limites.js";

const climaCriar = z.object({
  nome: z.string().min(1).max(80),
  capacidade: z.number().positive().max(1e6),
}).strict();

const salaAtualizar = z.object({                     // sem id_climatizador: não reatribui sala
  nome: z.string().min(1).max(80),
  andar: z.string().max(10),
  setpoint: z.number().min(...LIMITES.setpoint),
}).partial().strict();

crud("climatizadores", "CLIMATIZADOR", "id_climatizador", { criar: climaCriar, atualizar: climaCriar.partial().strict() });
crud("salas",          "SALA",          "id_sala",          { atualizar: salaAtualizar });   // criação só por /completa
crud("vavs",           "VAV",           "id_vav");                                         // leitura; escrita só via acoes
crud("sensores",       "SENSOR",        "id_sensor");
crud("limites",        "LIMITE_ALERTA", "id_limite");
crud("alertas",        "ALERTA",        "id_alerta");                                      // leitura
crud("leituras",       "LEITURA_SENSOR","id_leitura");                                     // leitura
```

Com isso: `PUT /api/vavs/1 {"abertura":9999,...}` e `PUT /api/sensores/3 {"id_sala":2}` deixam de existir
(404), e `PUT /api/salas/1 {"setpoint":-500}` responde **400**. (Se precisar editar `SENSOR`/`LIMITE_ALERTA`,
crie schemas `.strict()` sem o campo `id_sala`.)

**d) Feche a brecha no `acoes.js`** — `tempInsuflamento` só checava `NaN` (`acoes.js:80-84`), e `Number.isNaN`
deixa passar `Infinity` (`Number("Infinity")`). Use `Number.isFinite` e a faixa:

```js
import { LIMITES } from "./limites.js";

const [min, max] = LIMITES.insuflamento;
const valor = Number(patch.tempInsuflamento);
if (!Number.isFinite(valor) || valor < min || valor > max) {
  return { ok: false, status: 400, erro: `tempInsuflamento deve estar entre ${min} e ${max}` };
}
```

Aplique `Number.isFinite` também em `abertura` e `setpoint` (`acoes.js:24, 59`). O clamp atual (0–100 e
16–30) é aceitável; o essencial é que **todo caminho de escrita** passe pelos mesmos limites.

---

## 8. Fase 5 — exportação CSV (F-11)

Em `src/pages/LogsPage.jsx:31`, neutralize células que o Excel/LibreOffice interpretaria como fórmula
(`=`, `+`, `-`, `@`, TAB, CR), prefixando com apóstrofo **antes** de aplicar as aspas:

```js
const PERIGOSO = /^[=+\-@\t\r]/;

const esc = (c) => {
  let t = String(c ?? "");
  if (PERIGOSO.test(t)) t = "'" + t;
  return `"${t.replace(/"/g, '""')}"`;
};
```

Aplique a todas as colunas de **texto** (descrição, sala, e os campos de identificação `ident.*` das linhas
42-48). Um teste rápido: uma descrição `=HYPERLINK("http://x")` deve sair como `'=HYPERLINK(...)` (texto
literal).

---

## 9. Testes automatizados

Com `app.js` separado do `server.js` (seção 2), use o runner nativo do Node (`node --test`) e um banco
temporário. Exemplo mínimo cobrindo os critérios de aceite:

```js
// backend/test/seguranca.test.js
import test from "node:test";
import assert from "node:assert/strict";
import os from "node:os";
import path from "node:path";

process.env.DB_PATH = path.join(os.tmpdir(), `hvac-test-${process.pid}.db`);
process.env.JWT_SECRET = "x".repeat(40);
process.env.MQTT_URL = "mqtts://127.0.0.1:1"; process.env.MQTT_USERNAME = "u"; process.env.MQTT_PASSWORD = "p";
process.env.MQTT_TOPIC = "t-teste-aleatorio"; process.env.NTFY_ENABLED = "false";

const { app } = await import("../app.js");
const srv = app.listen(0);
const base = `http://127.0.0.1:${srv.address().port}`;
test.after(() => srv.close());

const req = (p, o = {}) => fetch(base + p, o);

test("sem credencial => 401", async () => {
  assert.equal((await req("/api/estado")).status, 401);
});

test("CORS: origem fora da allowlist não recebe Allow-Origin", async () => {
  const r = await req("/api/estado", { method: "OPTIONS", headers: { Origin: "https://evil.example", "Access-Control-Request-Method": "PUT" } });
  assert.equal(r.headers.get("access-control-allow-origin"), null);
});

test("não expõe X-Powered-By", async () => {
  assert.equal((await req("/api/health")).headers.get("x-powered-by"), null);
});

test("JSON malformado => 400 sem stack", async () => {
  const r = await req("/api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{bad" });
  assert.equal(r.status, 400);
  assert.ok(!(await r.text()).includes("node_modules"));
});

test("telemetria sem token => 401", async () => {
  const r = await req("/api/telemetria", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id_sensor: 1, valor: 22 }) });
  assert.equal(r.status, 401);
});
```

Acrescente casos para: `viewer` recebendo **403** em `PUT`; token de dispositivo escrevendo em sensor de
**outra** sala (403); `valor:"999"` e `valor:{a:1}` (400); `DELETE /api/leituras/1` (404) e `DELETE` direto no
SQLite abortado pelo trigger; `PUT /api/sensores/3 {"id_sala":2}` (404); o `esc()` do CSV (`= + - @`).

---

## 10. Como verificar cada correção

Repita as verificações da auditoria; o resultado esperado **depois** da correção:

| Achado | Comando (exemplo) | Esperado depois |
|--------|-------------------|-----------------|
| F-02 / F-01 | `curl -i http://localhost:3001/api/estado` | **401** |
| F-02 | login como *viewer* e `curl -X PUT .../api/climatizadores/1 -H "Authorization: Bearer <token>"` | **403** |
| F-03 | `curl -i -X OPTIONS .../api/climatizadores/1 -H "Origin: https://evil.example" -H "Access-Control-Request-Method: PUT"` | **sem** `Access-Control-Allow-Origin` |
| F-13 | `netstat -ano \| findstr :3001` e `curl -i .../api/health` | escuta em `127.0.0.1`; sem `X-Powered-By` |
| F-08 | `curl -X POST .../api/telemetria -d '{"id_sensor":1,"valor":"999"}'` | **401** (sem token) · **400** (com token, valor inválido) · **403** (sensor de outra sala) |
| F-07 | `curl -X DELETE .../api/leituras/1` | **404**; `sqlite3 hvac.db "DELETE FROM LEITURA_SENSOR"` → erro do trigger |
| F-04 / F-06 | `curl -X PUT .../api/vavs/1 -d '{"abertura":9999}'` · `curl -X PUT .../api/sensores/3 -d '{"id_sala":2}'` | **404** (rota inexistente) |
| F-04 | `curl -X PUT .../api/climatizadores/1 -d '{"tempInsuflamento":500}'` | **400** |
| F-12 | `curl -X POST .../api/salas -d '{bad'` · `curl -X DELETE .../api/salas/1` | **400/404** com JSON `{erro}`, **sem** stack nem caminho |
| F-09 / F-10 | subir o backend sem `.env` (ou com tópico antigo) | processo **encerra** com mensagem de configuração inválida |
| F-09 / F-10 | `npm run build && grep -r "tcc-hvac" dist/` | **nenhuma** ocorrência |
| F-05 | build de produção + `PUT .../vav/falha` | botão ausente; rota **404** |
| F-11 | teste unitário do `esc()` | `'=HYPERLINK(...)` |

Depois de corrigir tudo, **rode a auditoria de novo** (mesmas 5 categorias) e regenere o relatório
(`docs/security-audit/gerar_relatorio.py`, atualizando `dados_auditoria.py`); guarde o PDF atual como
"antes" para mostrar a evolução no TCC.

---

## 11. Checklist final

- [ ] `JWT_SECRET`, credenciais MQTT e tópicos **novos** gerados; valores antigos considerados públicos
- [ ] `config.js` recusa subir com defaults ausentes/públicos
- [ ] Backend escuta só em `HOST` configurado; `X-Powered-By` desligado; helmet e rate limit ativos
- [ ] CORS com allowlist (ou proxy na mesma origem)
- [ ] Todas as rotas (exceto `health`/`login`/`telemetria` de dispositivo) exigem JWT; papéis aplicados
- [ ] Frontend envia `Authorization`, trata 401 e tem tela de login; botão de demo só em desenvolvimento
- [ ] Telemetria REST e MQTT autenticadas; valor validado (tipo e faixa física)
- [ ] `LEITURA_SENSOR`/`ALERTA` sem DELETE (API e trigger); reconhecimento grava quem/quando; limpeza = arquivamento
- [ ] `crud()` restrito por allowlist estrita; sem FKs graváveis; limites de negócio só em `limites.js`
- [ ] Middleware de erro sem stack; entradas validadas; listagens paginadas
- [ ] CSV neutraliza fórmulas
- [ ] Testes automatizados passando; auditoria repetida sem os achados

### Fora do escopo deste guia (recomendado como próximo passo)

- **Auditoria de dependências** (`npm audit`) e atualização periódica (Dependabot/Renovate).
- **Firmware do ESP32:** guardar o token do dispositivo fora do código-fonte versionado e usar TLS na conexão MQTT.
- **TLS na borda:** certificado no proxy reverso que serve frontend + API.
- **Backup e restauração** do `hvac.db` testados, conforme a política de retenção do PMOC.
