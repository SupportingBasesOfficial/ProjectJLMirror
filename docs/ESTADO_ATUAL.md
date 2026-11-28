# Argos — Documento de Estado e Referência de Desenvolvimento
> **Fonte de verdade** | Atualizado: 2026-11-28 (PlatformAdminShell — workspace exclusivo para admins, bifurcação em App.tsx) | Auditado diretamente no código

---

## 1. O Produto

**Nome do produto:** Argos  
**Empresa operadora:** JL Informática  
**Tipo:** Plataforma SaaS B2B multi-tenant de monitoramento e operações de TI  
**Não é:** um frontend de Zabbix, um MVP descartável, uma ferramenta interna

O Argos é vendido para múltiplas empresas (50+). Cada empresa é um **tenant** isolado. A JL Informática é a operadora — tem acesso privilegiado cross-tenant para gerenciar a plataforma e os clientes.

### Identidade visual

| Token | Hex | Uso |
|---|---|---|
| Azul JL | `#1b3f82` | Empresa JL Informática |
| Azul escuro | `#122a58` | Variação escura |
| Teal Argos/JLMirror | `#0b5c50` | Produto — fundo claro |
| Teal claro | `#2dd4c0` | Destaque em fundo escuro |
| Cinza secundário | `#4a5568` | Texto secundário no wordmark |

**Ícone JL** = mesmo mark para empresa e produto; a **cor** diferencia (azul = JL empresa, teal = Argos produto). O M foi testado e rejeitado. Fonte: Inter (Google Fonts).

---

## 2. Arquitetura

### Dois repositórios — papéis distintos

| Repo | Caminho | GitHub | Papel |
|---|---|---|---|
| **ReadyJLMirror** | `C:\Projects\ReadyJLMirror` | `SupportingBasesOfficial/ReadyJLMirror` | Produto rodando — código, deploy, testes |
| **JLMIRROR-PROD** | `C:\Users\maure\OneDrive\Projects\JLMIRROR-PROD` | `SupportingBasesOfficial/ProjectJLMirror` | Especificação — ADRs, fases arquiteturais, governance |

> **Regra**: JLMIRROR-PROD define **o que** deve ser feito. ReadyJLMirror **implementa**. Nunca deixar o código histórico virar autoridade de arquitetura.

### Stack técnica (ReadyJLMirror)

| Camada | Tecnologia | Versão |
|---|---|---|
| API backend | FastAPI | ≥0.115 |
| Servidor ASGI | Uvicorn | ≥0.30 |
| Driver DB | psycopg3 (async) | ≥3.2 |
| Validação | Pydantic v2 | ≥2.7 |
| HTTP client | httpx | ≥0.27 |
| JWT | PyJWT[crypto] | ≥2.8 |
| SSH | paramiko | ≥3.4 |
| IA (AIOps) | anthropic | ≥0.40 |
| DB | TimescaleDB 2.17.2 (PostgreSQL 16) | — |
| Identidade | Keycloak 26.0 | — |
| Secrets | OpenBao (Vault fork) | latest |
| Provider | Zabbix 7.4 | — |
| Frontend | React + TypeScript + Vite + Tailwind | — |
| i18n | react-i18next | — |
| Data fetching | TanStack Query | — |
| Python runtime | ≥3.11 | — |

### Serviços e portas

| Serviço | Porta host | Porta interna | Descrição |
|---|---|---|---|
| **BFF** | **8080** | 8080 | Ponto de entrada público — sessão, OIDC, proxy para API |
| **API** | 8000 | 8000 | Backend FastAPI — sem exposição direta ao browser |
| **DB** | 5434 | 5432 | TimescaleDB (PostgreSQL) |
| **Keycloak** | 8180 | 8080 | OIDC/SSO — porta interna Docker é 8080, não 8180 |
| **OpenBao** | — | 8200 | Secrets vault — sem binding de porta para o host |
| **Worker** | — | — | Background jobs — sem porta |

> **Crítico**: Keycloak interno (`KEYCLOAK_INTERNAL_URL`) usa `http://keycloak:8080` (porta interna), nunca `8180`. A porta 8180 é apenas o mapeamento para o host.

### Fluxo de comunicação

```
Browser
  │
  ▼
BFF (:8080)          ← único ponto público
  │  - gerencia sessão Keycloak (OIDC)
  │  - assina contexto com HMAC (BFF_INTERNAL_SECRET)
  │  - rate limiting de sessão
  │  - injeta header X-JLMirror-Context → API
  │
  ▼
API (:8000)          ← interno, nunca direto do browser
  │  - valida header HMAC do BFF
  │  - resolve permissões (effective_permissions)
  │  - aplica RLS via GUC jlmirror.tenant_id
  │  - executa lógica de domínio
  │
  ▼
TimescaleDB (:5432)  ← schemas: g1, monitoring, alerting, itsm, aiops
  │  - RLS em monitoring.* e alerting.*
  │  - worker usa role jlmirror_worker (grants separados)
  │
  ▼
Zabbix 7.4           ← provider externo (adapter, não domínio)
  │  - acessado apenas pelo Worker via API Zabbix
  │  - tokens armazenados em /run/secret-bindings
  │  - NUNCA aparece como identidade pública da plataforma
```

```
Worker
  - poll de outbox (5s interval, batch 10)
  - executa jobs: sync Zabbix, automação SSH, webhooks, AIOps
  - usa role jlmirror_worker (somente leitura de credenciais)
  - acessa Keycloak para notificações
  - acessa API para sink de webhooks
```

---

## 3. Autenticação e Autorização

### Fluxo de autenticação normal (produção)

```
1. Browser → GET /auth/login → BFF
2. BFF → redirect para Keycloak (OIDC Authorization Code Flow)
3. Keycloak autentica → redirect com code para BFF callback
4. BFF troca code por access_token + refresh_token (confidential client)
5. BFF cria sessão server-side + cookie seguro
6. Tokens Keycloak NUNCA chegam ao browser JavaScript
7. A cada request: BFF valida sessão → assina contexto HMAC → repassa à API
```

### Dev Auth Bypass (`DEV_AUTH_BYPASS=true`)

Ativo em desenvolvimento. Permite login sem Keycloak:

```
GET /auth/dev-login?subject=<subject>
```

Subjects disponíveis (definidos em `sql/g1/999_seed_e2e_test_users.sql`):

| Subject | Persona | Tenant | Role |
|---|---|---|---|
| `platform-admin` | JL Platform Admin | todos | platform_admin_principal |
| `msp-admin` | MSP Alpha Admin | msp-alpha + grant tenant:a | admin |
| `msp-operator` | MSP Operator | msp-alpha + grant tenant:a | operator |
| `dev-admin` | Dev Admin | tenant:dev | admin |
| `dev-operator` | Dev Operator | tenant:dev | operator |
| `dev-viewer` | Dev Viewer | tenant:dev | viewer |
| `dev-auditor` | Dev Auditor | tenant:dev | auditor |
| `client-admin` | Client A Admin | tenant:a | admin |
| `client-viewer` | Client A Viewer | tenant:a | viewer |
| `multi-tenant` | Multi-Tenant | tenant:dev (op) + tenant:a (viewer) | misto |

> **NUNCA** definir `DEV_AUTH_BYPASS=true` em produção. Só funciona quando `APP_ENVIRONMENT=development`.

### Modelo de permissões (`shared/access.py`)

**Permissões disponíveis** (vocabulário completo):
```
tenant:read      tenant:admin
monitoring:read  monitoring:operate
alerting:read    alerting:operate
observability:read  audit:read
```

**Roles e suas permissões:**

| Role | Permissões |
|---|---|
| `admin` / `tenant_admin` | TODAS (TENANT_ALL) |
| `operator` / `member` | tenant:read, monitoring:r+op, alerting:r+op, observability:read, audit:read |
| `viewer` | tenant:read, monitoring:read, alerting:read, observability:read |
| `auditor` | tenant:read, observability:read, audit:read, monitoring:read |
| `display_principal` | tenant:read, monitoring:read, alerting:read, observability:read |

**Função central:** `effective_permissions(conn, principal_id, tenant_id) → frozenset[str]`

Resolve em ordem:
1. Verifica `kind` do principal (platform_admin → TENANT_ALL, display → DISPLAY_PERMISSIONS)
2. Une permissões de `g1.tenant_memberships` (roles padrão e custom)
3. Une permissões de `g1.delegated_grants` (grants ativos com janela de tempo)
4. Platform admin sempre recebe TENANT_ALL além do cross-tenant reach

**Três formas legais de um principal acessar um tenant:**
1. Membership direto (`g1.tenant_memberships`)
2. Delegated grant ativo (`g1.delegated_grants`)
3. Principal é `platform_admin_principal`

---

## 4. Banco de Dados

### Schemas

| Schema | Papel |
|---|---|
| `g1` | Identidade, tenants, memberships, billing, automation, ITSM, etc. |
| `monitoring` | Fontes, hosts, métricas, estados de saúde, histórico |
| `alerting` | Alertas, políticas, transições, escalonamento |
| `itsm` | Incidentes ITSM (G10), incident response (G11) |
| `aiops` | Findings de AIOps (G12) |

### RLS (Row Level Security)

| Schema | Status | Mecanismo |
|---|---|---|
| `monitoring.*` (29 tabelas) | ✅ FORCE RLS | GUC `jlmirror.tenant_id` via `set_config()` |
| `alerting.*` (7 tabelas) | ✅ FORCE RLS | Mesmo mecanismo |
| `itsm.*` | ⚠️ SEM RLS formal | Isolamento via filtro `WHERE tenant_id = %s` no código |
| `g1.*` | Misto | RLS em tabelas críticas; demais filtram por tenant_id |

**Como funciona o RLS no código:**
```python
# Para queries tenant-scoped em monitoring/alerting:
async with db_tenant_connection(tenant_id) as conn:
    # GUC jlmirror.tenant_id já está definido — RLS aplica automaticamente
    result = await conn.execute("SELECT * FROM monitoring.monitoring_source")

# Para queries sem RLS (g1 tables, platform admin):
async with db_connection() as conn:
    result = await conn.execute("SELECT * FROM g1.tenants WHERE tenant_id = %s", (tid,))
```

### Migrations SQL

As migrations ficam em `sql/` e são aplicadas pelo script `migrate` em ordem. Numeração sequencial por schema. Atualmente:
- `sql/g1/001` → `053` (última: aiops.prediction_outcome table)
- `sql/monitoring/001` → `033` (última: fix config_drift tenant_id UUID→TEXT)
- `sql/alerting/001` → `005` (última: FORCE RLS nas tabelas G23 de escalation)
- `sql/aiops/001` → `003` (última: ENABLE+FORCE RLS em analysis_run)
- `sql/z_integration/001` → `020` (última: g10 itsm_adapter_ref dinâmico)

**Para aplicar migrations:** migrations são aplicadas automaticamente no `docker compose up` pelo serviço `migrate`.

---

## 5. Variáveis de Ambiente

| Variável | Padrão dev | Produção | Descrição |
|---|---|---|---|
| `APP_ENVIRONMENT` | `development` | `production` | Controla fail-close de secrets |
| `DB_HOST` | `localhost` | endereço do DB | — |
| `DB_PORT` | `5432` | — | Porta interna Docker |
| `DB_NAME` | `jlmirror` | — | — |
| `DB_USER` | `jlmirror_app` | — | Role da aplicação |
| `DB_PASSWORD` | `jlmirror_dev` | **obrigatório** | Ou arquivo em SECRETS_DIR |
| `BFF_INTERNAL_SECRET` | `dev-internal-secret-change-me` | **obrigatório** | HMAC BFF→API |
| `KEYCLOAK_INTERNAL_URL` | `http://localhost:8180` | URL interna | Em Docker: `http://keycloak:8080` |
| `KEYCLOAK_PUBLIC_URL` | `http://localhost:8180` | URL pública | Para redirect do browser |
| `KEYCLOAK_CLIENT_SECRET` | `dev-bff-secret-change-me` | **obrigatório** | Secret do client OIDC |
| `DEV_AUTH_BYPASS` | `true` | **false OBRIGATÓRIO** | Bypass de autenticação — dev only |
| `VAPID_PRIVATE_KEY` | — | **obrigatório** | Web Push |
| `VAPID_PUBLIC_KEY` | — | **obrigatório** | Web Push |
| `EGRESS_ALLOW_HOSTS` | — | lista allowlist | Hosts permitidos para egress (automação) |
| `EGRESS_ALLOW_PRIVATE_IPS` | — | **nunca `true` em prod** | Permite IPs privados — só dev |
| `ALERTING_WEBHOOK_URL` | `http://api:8000/dev/outbox-sink` | URL real | Sink do worker de alertas |
| `TLS_CERT_FILE` | — | path do cert | TLS no BFF — pendente |
| `TLS_KEY_FILE` | — | path da key | TLS no BFF — pendente |

**Secrets via arquivo** (padrão Docker Secrets): `SECRETS_DIR` (default `/run/secrets`). Arquivos montados no container sobrescrevem variáveis de ambiente. Fora de `development`, ausência de secret causa falha no startup.

---

## 6. Padrões de Código

### Estrutura de um novo router

```python
# api/routers/meu_modulo.py
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from shared import access
from shared.db import db_tenant_connection, db_connection

router = APIRouter(prefix="/api/v1/meu-modulo", tags=["meu-modulo"])

# Helper padrão para extrair tenant do contexto injetado pelo BFF
def _require_tenant(request: Request) -> str:
    ctx = getattr(request.state, "jlmirror_context", None) or {}
    tid = ctx.get("tenant_id")
    if not tid:
        raise HTTPException(status_code=403, detail="tenant context required")
    return tid

# Para endpoints que exigem permissão específica:
async def _require_perm(request: Request, perm: str) -> tuple[str, str]:
    ctx = getattr(request.state, "jlmirror_context", None) or {}
    principal_id = ctx.get("principal_id")
    tenant_id = ctx.get("tenant_id")
    if not principal_id or not tenant_id:
        raise HTTPException(status_code=403)
    async with db_connection() as conn:
        perms = await access.effective_permissions(conn, principal_id, tenant_id)
    if perm not in perms:
        raise HTTPException(status_code=403, detail=f"{perm} required")
    return principal_id, tenant_id

class MeuItem(BaseModel):
    nome: str
    valor: int = 0

@router.get("")
async def listar(request: Request) -> list[dict]:
    tenant_id = _require_tenant(request)
    async with db_tenant_connection(tenant_id) as conn:  # RLS ativo
        cur = await conn.execute(
            "SELECT item_id, nome FROM g1.meu_item WHERE tenant_id = %s",
            (tenant_id,)
        )
        rows = await cur.fetchall()
    return [{"item_id": r[0], "nome": r[1]} for r in rows]

@router.post("", status_code=201)
async def criar(request: Request, body: MeuItem) -> dict:
    principal_id, tenant_id = await _require_perm(request, "tenant:admin")
    async with db_connection() as conn:
        item_id = str(uuid.uuid4())
        await conn.execute(
            "INSERT INTO g1.meu_item (item_id, tenant_id, nome) VALUES (%s, %s, %s)",
            (item_id, tenant_id, body.nome)
        )
    return {"item_id": item_id}
```

### Passo a passo para adicionar uma feature completa

```
1. SQL migration
   sql/g1/0NN_nome.sql
   - CREATE TABLE com tenant_id NOT NULL e FK para g1.tenants
   - GRANT SELECT, INSERT, UPDATE ON ... TO jlmirror_app
   - Se worker precisar: GRANT SELECT ON ... TO jlmirror_worker
   - Índice em (tenant_id, campo_relevante)

2. API router
   api/routers/nome.py
   - router = APIRouter(prefix="/api/v1/nome")
   - Registrar em api/main.py: app.include_router(nome.router)

3. Frontend page
   frontend/src/pages/NomePage.tsx
   - Registrar em Shell.tsx: import + VIEW_TO_PATH entry + route case

4. Testes
   tests/test_nome.py
   - pytestmark: pytest.mark.integration + asyncio(loop_scope="module")
   - fixture api_client com patch("api.main._verify_bff_context")
   - skip automático quando DB não alcançável
```

### `db_tenant_connection` vs `db_connection`

| Função | Quando usar |
|---|---|
| `db_tenant_connection(tenant_id)` | Queries em `monitoring.*` ou `alerting.*` (FORCE RLS ativo) — obrigatório |
| `db_connection()` | Queries em `g1.*`, plataforma, platform admin cross-tenant |

---

## 7. Personas e o que cada uma vê

### 4 perfis de operação

| Persona | Descrição | Visibilidade |
|---|---|---|
| **JL Platform Admin** | JL Informática — donos da plataforma | TUDO: todos tenants, billing, infra global, configurações globais |
| **MSP (fonte própria)** | MSP que traz o próprio Zabbix | Seus clientes e os dados deles — não vê infra da JL |
| **MSP (serviço gerenciado)** | JL opera a coleta; MSP acessa painel | Dados dos clientes — JL é "invisível" |
| **Auto-gerenciado** | Empresa que monitora a própria infra | Só o próprio ambiente |

### Perfis de uso dentro de cada tenant

| Perfil | O que precisa | Tela principal |
|---|---|---|
| NOC Técnico | O que está quebrando agora | NOC Dashboard |
| Analista de Infra | Drill-down, histórico, dependências | Monitoramento, Inventário, Infra |
| Gestor de TI | SLA, tickets, custo, capacidade | Executive Dashboard, SLA, FinOps |
| Segurança / Compliance | Audit log, vulnerabilidades, patches | Auditoria, AIOps |
| Desenvolvedor interno | APM, traces, logs | APM |
| Diretor / C-level | Verde / amarelo / vermelho, sem técnico | Executive Dashboard |

### Cliente final (em todos os modelos)
- Acessa via `/portal` (sem autenticação de tenant)
- Vê: status do próprio ambiente, alertas, SLA, pode abrir chamado
- Nunca acessa dados de outros clientes

---

## 8. Estado da Implementação — O que existe

### Frontend e API (confirmado no código — 2026-11-09)

| Módulo | Página | Router API | SQL | Estado |
|---|---|---|---|---|
| NOC Dashboard | `NOCDashboard.tsx` | `monitoring.py` | monitoring/* | ✅ |
| Alertas | `AlertsPage.tsx` + `AlertDetail.tsx` | `alerting.py` | alerting/001-005 | ✅ |
| Políticas de Alerta | `AlertPoliciesPage.tsx` | `alerting.py` | alerting/006 | ✅ |
| Incidentes ITSM (G10) | `IncidentsPage.tsx` | `itsm.py` | z_integration/005-006 | ✅ |
| Incident Response (G11) | `IncidentResponsePage.tsx` | `incident_response.py` | z_integration/008-009 | ✅ |
| Changes / RFC | `ITSMPage.tsx` | `changes.py` | g1/015 | ✅ |
| SLA | `SLAPage.tsx` | `sla.py` | g1/016 | ✅ |
| Automação (webhook + SSH) | `AutomationPage.tsx` | `automation.py` | g1/017 + g1/039 | ✅ |
| Relatórios | `ReportsPage.tsx` | `reports.py` | g1/018 | ✅ |
| Alertmanager | `AlertmanagerPage.tsx` | `alertmanager_ingest.py` | g1/019 | ✅ |
| Monitoramento | `MonitoringPage.tsx` | `monitoring.py` | monitoring/* | ✅ |
| Inventário | `InventoryPage.tsx` | `monitoring.py` | monitoring/002 | ✅ |
| Dispositivo (detalhe) | `DeviceDetail.tsx` | `monitoring.py` | monitoring/* | ✅ |
| Infra | `InfraPage.tsx` | `infra.py` | g1/020 | ✅ |
| AIOps (anomaly+pred+capacity) | `AIOpsPage.tsx` | `aiops.py` | aiops/001-002 | ✅ |
| FinOps | `FinOpsPage.tsx` | `finops.py` | g1/036 (index) | ✅ |
| Executive Dashboard | `ExecutiveDashboardPage.tsx` | `executive.py` | — | ✅ |
| Manutenção | `MaintenancePage.tsx` | `maintenance.py` | monitoring/020 | ✅ |
| Escalonamento | `EscalationPage.tsx` | `escalation.py` | alerting/004 | ✅ |
| Synthetic Monitoring | `SyntheticPage.tsx` | `synthetic.py` | monitoring/024 | ✅ |
| OnCall | `OncallPage.tsx` | `oncall.py` | g1/027 | ✅ |
| Canais de Notificação | `NotificationChannelsPage.tsx` | `notifications.py` | z_integration/004 | ✅ |
| Knowledge Base | `KnowledgeBasePage.tsx` | `kb.py` | g1/021 | ✅ |
| Config Drift | `ConfigDriftPage.tsx` | `config_drift.py` | monitoring/025 | ✅ |
| APM | `APMPage.tsx` | `apm.py` | g1/033 | ✅ |
| Feature Flags | `FeatureFlagsPage.tsx` | `feature_flags.py` | g1/031 | ✅ |
| Tenant Settings | `TenantSettingsPage.tsx` | `tenant_settings.py` | g1/032 | ✅ |
| Account Security / MFA | `AccountSecurityPage.tsx` | `account_security.py` | g1/030, g1/050 | ✅ TOTP + LGPD + recovery codes |
| API Keys | `ApiKeysPage.tsx` | `api_keys.py` | g1/013 | ✅ |
| Equipe / Usuários | `TeamPage.tsx` + `UsersAdminPage.tsx` | `tenant.py` + `user_admin.py` | g1/004 | ✅ |
| Auditoria | `AuditPage.tsx` | `observability.py` | g1/002 | ✅ |
| Bug Reports | `BugReportsPage.tsx` | `bugreport.py` | g1/025 | ✅ |
| Branding | parte de `TenantSettingsPage.tsx` | `branding.py` | g1/014 | ✅ |
| Status Page (admin) | `StatusPageAdminPage.tsx` | `status_page.py` | g1/011 + g1/025 | ✅ |
| Status Page (pública) | `StatusPublicPage.tsx` | `status_page.py` | g1/011 | ✅ sem auth |
| MSP Overview | `MSPOverviewPage.tsx` | `msp.py` | z_integration/017 | ✅ self-onboarding |
| Client Companies | `ClientCompaniesPage.tsx` | `client_companies.py` | g1/028 | ✅ |
| Client Portal | `ClientPortalPage.tsx` | `client_portal.py` | — | ✅ |
| Onboarding | `OnboardingPage.tsx` | `onboarding.py` | g1/012 | ✅ self-managed |
| Platform (geral) | `PlatformPage.tsx` | `platform.py` | — | ✅ |
| Platform Admin | `PlatformAdminPage.tsx` | `platform.py` | g1/072 | ✅ |
| Permissões | `PermissionCatalogPage.tsx` | `tenant.py` | g1/004 + g1/007 | ✅ via API |
| TV Mode | `TVModePage.tsx` | — | g1/025 | ✅ |
| Custom Dashboard | `CustomDashboardPage.tsx` | `layout.py` | g1/026 | ✅ server-side |
| Teia (tenant) | `TeiaPage.tsx` | `tenant.py` + `monitoring.py` | — | ✅ visão single-tenant |
| Teia (platform) | `PlatformTeiaPage.tsx` | `platform.py` → `/teia` | — | ✅ visão cross-tenant (Platform Admin) |
| **Billing** | `BillingPage.tsx` | `billing.py` | g1/038 | ✅ summary tiles, usage meters, invoice CRUD, fmtCents BRL/USD |
| **Helpdesk** | `HelpDeskPage.tsx` | `helpdesk.py` | g1/037 | ✅ tickets, SLA, status tabs, comments, internal notes |
| Push Notifications | — (via AccountSecurity) | `push.py` | g1/034 | ✅ backend + SW |

### Segurança e infraestrutura

| Item | Estado | Detalhe |
|---|---|---|
| RLS monitoring | ✅ | 29 tabelas FORCE ROW LEVEL SECURITY |
| RLS alerting | ✅ | 7 tabelas FORCE ROW LEVEL SECURITY |
| RLS itsm | ⚠️ | Apenas filtros de código — sem RLS formal |
| Rate limit BFF (sessão) | ✅ | 300/min normal; 20/min heavy (aiops, executive, synthetic, apm) |
| SSRF guard automation | ✅ | `shared/ssrf.py` → `validate_outbound_url()` |
| SSH paramiko | ✅ | Suporta RSA, Ed25519, ECDSA; known_hosts estrito |
| Docker healthchecks | ✅ | db, keycloak, api, bff, worker |
| DEV_AUTH_BYPASS | ✅ dev | `true` em dev (mantido até fim do desenvolvimento) |
| TLS BFF | ✅ implementado | `bff/main.py:_tls_paths()` — só falta cert em produção (config: TLS_CERT_FILE + TLS_KEY_FILE) |
| Tokens Zabbix | 🔒 PERMANENTE | NÃO rotacionar — ver seção Constraints |

### Cobertura de testes

| Suite | O que cobre |
|---|---|
| `test_access.py` | Permissões, roles, delegações |
| `test_alerting.py` | Alertas end-to-end |
| `test_api.py` | Smoke da API |
| `test_rls_isolation.py` | RLS tenant isolation |
| `test_adversarial_isolation.py` | Ataques cross-tenant |
| `test_platform_admin.py` | Platform admin endpoints |
| `test_wave_routers.py` | Routers Wave 1-3 (account_security, executive, apm, etc.) |
| `test_routers_bloco4a/4b` | Routers bloco 4 |
| `test_routers_bloco5.py` | billing, automation, sla, kb, layout, infra, branding, bugs, api-keys, maintenance, status, changes, escalation |
| `test_routers_bloco6.py` | backup, firewall, k8s, correlation, discovery, data_transfer, sql_console, chatops — list + create/get + validação; sql_console rejeita non-SELECT |
| `test_ssrf_ratelimit_unit.py` | SSRF + rate limit unit |
| `test_credentials.py` | Credentials Zabbix |
| `test_contract_conformance.py` | Conformidade de contratos |
| `test_g1_integration.py` / `test_g1_unit.py` | Schema g1 |
| `test_itsm.py` | ITSM flow |
| `test_outbox*.py` / `test_scheduler.py` | Workers, outbox |
| `test_wave_routers.py` | feature_flags, config_drift, tenant_settings, apm, push, account_security (LGPD+MFA), executive, client_portal |
| `test_noc_stream.py` | SSE NOC stream — content-type, shape, headers, multi-tick, auth gate |
| `test_cross_tenant_isolation.py` | IDOR cross-tenant: billing, helpdesk, reports, alerting list scope |

---

## 9. O que Falta — Priorizado

### ALTA PRIORIDADE (impacto direto no produto)

| # | Item | Detalhe | Tipo |
|---|---|---|---|
| 1 | ~~**Teia cross-tenant (Platform Admin)**~~ | ✅ **Implementado 2026-11-24** — `GET /api/v1/platform/teia` + `PlatformTeiaPage.tsx`; Shell.tsx branch em `is_platform_admin`; source_count via `asyncio.gather` com `db_tenant_connection` por tenant | Frontend + API |
| — | ~~**Platform Admin mega-tech**~~ | ✅ **Implementado 2026-11-27** — 4 capacidades novas: (1) Audit Log cross-tenant via SECURITY DEFINER `audit.list_all_events()` + migration 072 + `GET /api/v1/platform/audit` + aba AuditTab com filtros e autorefresh 15s; (2) Quota Health por tenant com progress bars por quota_key, member_count + source_count via db_tenant_connection, autorefresh 30s; (3) Suspend/Restore tenant via `PATCH /api/v1/platform/tenants/{id}/state` + ConfirmModal na TenantsTab; (4) Billing Overview cross-tenant com stat cards (ativos/expirando/encerrados) + tabela de contratos com days_remaining colorido — commit d5bc1ca, migration 072 | Frontend + API |
| 2 | ~~**Device view — layout customizável**~~ | ✅ **Implementado 2026-11-24** — `SECTION_DEFS` + `SectionHeader` (↑↓ + eye toggle); `sectionOrder`/`hiddenSections` state; `DeviceDetail.tsx` return() refatorado com `sectionOrder.map`; persistência via `GET/PUT /api/v1/layout?view_type=device_panel` | Frontend |
| 3 | ~~**Fluxo completo de gestão de contas**~~ | ✅ **Implementado 2026-11-24** — `api/routers/user_admin.py` com `GET/POST /api/v1/admin/users`, PATCH profile, PATCH role, POST deactivate/reactivate/reset-password, DELETE; TV Mode via `GET/POST /api/v1/admin/display-tokens` + retire; `UsersAdminPage.tsx` paths corrigidos de `/api/admin/` → `/api/v1/admin/`; Keycloak rollback automático em falha de DB; delete seguro (remove membro do tenant, só deleta KC se zero memberships restantes) | Frontend + API |

### MÉDIA PRIORIDADE (qualidade e segurança)

| # | Item | Detalhe |
|---|---|---|
| 6 | ~~**RLS formal no ITSM**~~ | ✅ **Implementado 2026-11-24** — Auditoria completa: 6 tabelas `itsm.*` já tinham `FORCE RLS` + policy `NULLIF`. Gap encontrado: `itsm.incident_time_entry` tinha `ENABLE` sem `FORCE`. Migration `017_g10_time_entry_force_rls.sql` aplica `FORCE ROW LEVEL SECURITY` + recria policy com padrão `NULLIF`. Tabelas `g1.change_*` usam isolamento via tenant-scoped connection (by design, sem RLS). |
| 7 | ~~**MFA timing attack**~~ | ✅ **Corrigido 2026-11-25** — `hmac.compare_digest()` em `account_security.py:197-200` em vez de `==` para comparação de código TOTP. |
| 8 | ~~**ITSM adapter_instance_ref hardcoded**~~ | ✅ **Corrigido 2026-11-25** — `g10_create_incident` lê `itsm_adapter_instance_ref` dinamicamente de `g1.tenant_settings`. Migrations: `z_integration/020_g10_itsm_adapter_ref.sql` + `g1/033_itsm_adapter_ref.sql`. Coluna per-tenant, exception explícita `g10.itsm_adapter_not_configured` quando NULL. |
| 9 | ~~**config_drift tenant_id tipo errado**~~ | ✅ **Corrigido 2026-11-26** — `config_baseline.tenant_id` e `config_drift_event.tenant_id` eram `UUID` mas devem ser `TEXT` (igual a `g1.tenants.tenant_id`). Worker falhava silenciosamente. Migrations: `monitoring/025` corrigido + `monitoring/033_fix_config_drift_tenant_id.sql` novo. |
| 10 | ~~**G13 Phase 3 — enforcement de quota**~~ | ✅ **Corrigido 2026-11-26** — `shared/quota.py` existia mas tinha 2 bugs: (a) query de resolução `tenant → plan` usava `c.tenant_id` inexistente em `g1.contracts` — corrigido com JOIN `tenants → commercial_accounts → contracts → plan_quotas`; (b) grant em `g1.quota_events` era só para `jlmirror_owner`, app não conseguia inserir — migration `049` adiciona grant para `jlmirror_app`. Enforcement ativo em: `max_devices` (monitoring.py), `max_users` (user_admin.py), `max_client_tenants` (client_companies.py). **Phase 3b** ✅ **Implementado 2026-11-27** — `_send_quota_email()` async (run_in_executor sobre smtplib síncrono, best-effort); `_record_and_notify()` envia e-mail real via `asyncio.gather()` para destinatários deduplicados (jl_admins + tenant_admins + msp_admins); template `quota_exceeded` PT-BR em `providers/email.py`. commit 4637e5b. **Phase 3c** ✅ **Implementado 2026-11-27** — enforcement estendido para 5 quota keys adicionais: `max_oncall_schedules` (oncall.py), `max_automation_rules` (automation.py), `max_reports` (reports.py), `max_api_keys` (api_keys.py), `max_monitors` (synthetic.py). Padrão: COUNT → check_quota → INSERT. 8 de 10 quota keys com enforcement ativo. commits 6e55f1e + b6ef0ce |

### PRÉ-PRODUÇÃO (obrigatório antes do piloto)

| # | Item | Estado |
|---|---|---|
| P1 | `DEV_AUTH_BYPASS=false` | **Implementado** — código bloqueia bypass em produção por 3 camadas; falta teste end-to-end com Keycloak real (depende de P2+P3) |
| P2 | TLS no BFF | **Decidido, não implementado** — código suporta (`_tls_paths()`); falta provisionar cert + configurar env de deploy |
| P3 | Secrets em produção (não usar defaults de dev) | **Decidido, não implementado** — falta provisionar secrets reais no OpenBao |
| P4 | EGRESS allowlist restrita | ✅ **Implementado 2026-11-27** — `production_preflight.py` verifica `EGRESS_ALLOW_ALL_HOSTS=false` e `EGRESS_ALLOW_HOSTS` não-vazio; `docker-compose.prod.yml` força `EGRESS_ALLOW_ALL_HOSTS="false"` em api e worker; `.env.prod.example` documenta como obrigatório (commit af0d5e8) |
| P5 | Worker heartbeat | ✅ **Implementado 2026-11-27** — `g1.worker_heartbeat` (migration 073); `ResilientWorker._write_heartbeat()` faz UPSERT após cada tick (best-effort); `GET /api/v1/platform/health` retorna lista de workers com `alive` (last_seen_at < 60s) e `status=degraded` se algum parado (commit e1093b5) |
| P6 | Keycloak theme Argos | ✅ **Implementado 2026-11-27** — volume `keycloak-theme/argos` montado em `docker-compose.yml`; `loginTheme=argos` no `realm-jlmirror.json`; páginas: `login.ftl`, `login-reset-password.ftl`, `login-update-password.ftl`, `error.ftl` — identidade teal Argos + logo JL, PT-BR (commit 56a593a) |
| P7 | Testes de integração — módulos Nov 2026 | ✅ **Implementado 2026-11-27** — `test_routers_bloco6.py`: 8 módulos sem cobertura (backup, firewall, k8s, correlation, discovery, data_transfer, sql_console, chatops); padrão bloco5 — module-scoped fixtures, `db_available` skip guard, BFF context mockado; 24 testes (commit 6b6c634) |

### BACKLOG DE LONGO PRAZO (feature parity TS→Python)

**15 features completamente ausentes:**

| Feature | Complexidade |
|---|---|
| ~~`backup`~~ | ✅ **Implementado 2026-11-26** — `g1.backup_job` (cron, target_type, pre/post_commands, retenção) + `g1.backup_snapshot` (status, size_bytes, checksum_sha256, snapshot_path, output, error_message); 10 endpoints: CRUD jobs, trigger manual, histórico de snapshots, update por worker, delete, stats 24h. BackupPage.tsx: 6 cards de stats, lista com último snapshot, expandir histórico com SHA256/duração/tamanho, modal add/edit. commit a9db944, migration 059 |
| ~~`firewall`~~ | ✅ **Implementado 2026-11-26** — `g1.firewall_ruleset` (backend iptables/nftables/ufw, target SSH, credential_ref) + `g1.firewall_rule` (action/direction/protocol/IP/port, position) + `g1.firewall_rule_version` (snapshot JSONB) + `g1.firewall_deployment` (status, output, duration); 15 endpoints: CRUD rulesets/regras, reordenação por position, deploy cria snapshot+pending, histórico de deploys e versões. FirewallPage.tsx: 3 panels (Regras/Deploys/Versões), tabela com ↑↓, modal add/edit. commit cbaac25, migration 060 |
| ~~`k8s`~~ | ✅ **Implementado 2026-11-26** — `g1.k8s_cluster`, `g1.k8s_resource` (UNIQUE cluster+kind+name+ns para upsert ON CONFLICT), `g1.k8s_sync_log`; 13 endpoints: CRUD clusters, upsert/clear/list/summary de recursos por kind, trigger sync, update por worker; K8sPage.tsx: lista de clusters com status do último sync, detalhe por kind (Pods/Deployments/StatefulSets/DaemonSets/Services/Ingress/Nodes/Namespaces), botão sync, histórico de sync logs. commit 92b46ad, migration 061 |
| ~~`correlation`~~ | ✅ **Implementado 2026-11-26** — `g1.correlation_rule` (match_severity[], match_labels JSONB, group_by[], janela/espera/auto-resolve), `g1.alert_group` (UNIQUE tenant+fingerprint, status CHECK firing/acknowledged/resolved), `g1.alert_group_member`; trigger pg_notify por canal `alert_group_<tenant_id>`; 13 endpoints: CRUD regras, list/create/get/ack/resolve grupos, add membro, stats 24h, GET /stream SSE polling asyncio 5s; CorrelationPage.tsx: 6 cards stats, tabs Grupos/Regras, filtro status, SSE via EventSource, modal detalhe com membros e ações ack/resolve. commit 819216b, migration 062 |
| ~~`discovery`~~ | ✅ **Implementado 2026-11-26** — `g1.discovery_session` (CHECK scan_type/snmp_version/status), `g1.discovery_scan_log`, `g1.discovery_result` (UNIQUE session_id+ip para ON CONFLICT bulk upsert); 12 endpoints: CRUD sessões, trigger scan (cria scan_log status=running), PUT scan-log por worker (completed/failed/cancelled + discovered_count), bulk POST results ON CONFLICT DO UPDATE, list results (filtros: snmp_only/device_type/imported/search), mark-as-imported, stats; DiscoveryPage.tsx: 6 cards stats, lista expandível com tabs Dispositivos/Scan Logs, SNMP badge/RTT/portas abertas, botão import, refetchInterval 5s quando rodando. commit 5a1f2b2, migration 063 |
| ~~`data-transfer`~~ | ✅ **Implementado 2026-11-26** — `g1.export_template` (entity_type, columns/filters JSONB, format), `g1.export_job` (status pending/running/completed/failed, row_count, file_key, worker PUT), `g1.import_job` (status pending/validating/importing/completed/failed/cancelled, mapping JSONB, errors JSONB por linha, confirm validating→importing, cancel); 18 endpoints; DataTransferPage.tsx: 6 cards stats, tabs Exportações/Importações/Templates, import rows expansíveis com erros por linha, botão confirm/cancel, refetchInterval 5s quando ativo. commit 56f5e53, migration 064 |
| ~~`sql-console`~~ | ✅ **Implementado 2026-11-26** — `g1.sql_console_history`; POST /execute (regex SELECT-only, SET LOCAL READ ONLY + statement_timeout 10s, asyncio.wait_for, LIMIT 500 auto-injetado, audit); GET/DELETE /history; GET /tables e /tables/{schema}/{table}/columns via information_schema; SqlConsolePage.tsx: editor textarea (Ctrl+Enter), tabela dinâmica com NULL destacado, barra status (linhas/ms/aviso limite 500), sidebar com schema-tree (clique insere SELECT ou coluna) e histórico com delete individual. Nav em Equipe & Acesso sob tenant:admin. commit 4cb3ff8, migration 065 |
| ~~`chatops`~~ | ✅ **Implementado 2026-11-26** — `g1.chatops_workspace` (platform/slack/teams, webhook_url, inbound_secret, status check), `g1.chatops_channel_binding` (UNIQUE workspace+channel+entity_type, event_types[]), `g1.chatops_outbound_message`, `g1.chatops_command_log`; 14 endpoints: CRUD workspaces, ping (POST webhook_url via httpx + status update), bindings CRUD, send/list outbound, GET /inbound/{tenant_id} (sem auth ctx — validação hmac.compare_digest), GET /commands, stats; `_handle_command()`: help/status/ping/alerts; ChatOpsPage.tsx: 6 cards stats, tabs Workspaces/Mensagens/Comandos, WorkspaceCard expansível com bindings, BindingModal (entity_type + event_types multi-select), WorkspaceModal, botão Ping (Zap icon). Nav em Notificações, Hash icon. commit d658e29, migration 066 |
| ~~`contracts`~~ | ✅ **Implementado 2026-11-26** — `g1.contract` + `g1.contract_hour_entry` + `g1.contract_closure`; CRUD contratos, lançamento de horas, fechamento mensal com auto-soma e cálculo de valor. ContractsPage.tsx: gauge horas usadas/contratadas, filtro status, modal add/edit, painel expandível. commit 4e59aa0, migration 057 |
| ~~`capacity`~~ | ✅ **Implementado 2026-11-26** — `g1.capacity_metric` (hypertable TimescaleDB FORCE RLS) + `g1.capacity_threshold` (upsert por resource+metric); 8 endpoints: ingest unitário e batch (até 500), lista recursos com estado warn/crit, summary, thresholds CRUD, forecast linear OLS (stdlib Python) e trend time_bucket horário. CapacityPage.tsx: cards ok/warn/crit, barras coloridas com marcadores de threshold, ForecastPanel, config inline de thresholds. commit 1e6bd4d, migration 058 |
| ~~`patches`~~ | ✅ **Implementado 2026-11-26** — 3 tabelas (`patch_scan`, `patch`, `patch_job`) com state machine (available→approved→installing→installed/failed); 16 endpoints: scans CRUD, patches CRUD + bulk-approve/ingest, jobs CRUD + cancel, stats. PatchesPage.tsx: 6 stat cards, tabs Patches/Scans/Jobs, approve/reject/bulk-approve, job modal com allow_reboot, cancel job. commit a12240a, migration 067 |
| ~~`webhooks`~~ | ✅ **Implementado 2026-11-26** — `g1.webhook_endpoint` + `g1.webhook_delivery`, 7 endpoints: CRUD completo, POST /test (HMAC-SHA256 + SSRF guard), GET /deliveries (últimas 50). WebhooksPage.tsx: lista, modal add/edit, histórico expandível. commit 1db2ea3, migration 056 |
| ~~`logs`~~ | ✅ **Implementado 2026-11-26** — `g1.log_entry` (hypertable TimescaleDB, FORCE RLS), 5 endpoints: POST /logs, POST /logs/batch (até 1000), GET /logs (regex ~*, paginação), GET /logs/stats (by_level/top_resources/tendência 24h), DELETE /logs (purge por admin). LogsPage.tsx: aba Logs + aba Estatísticas. commit 1a5cee6, migration 055 | Baixa |
| ~~`assets`~~ | ✅ **Implementado 2026-11-26** — `g1.asset` (tabela única, asset_type: hardware/software/license); 7 endpoints: list+search, create, get, update, delete, stats (total/hw/sw/lic/expiring_soon/expired). AssetsPage.tsx: 6 stat cards, tabs Todos/Hardware/Software/Licenças, modal dinâmico por tipo, ExpiryBadge (amarelo ≤30d, vermelho expirado). commit 4cf6646, migration 068 |
| ~~`marketplace`~~ | ✅ **Implementado 2026-11-27** — `g1.marketplace_integration` (catálogo global, 12 integrações seed: Slack/Teams/PagerDuty/Opsgenie/Jira/ServiceNow/Grafana/Prometheus/S3/Telegram/Webhook/Ansible) + `g1.tenant_integration` (instalações por tenant, UNIQUE tenant+integration); 9 endpoints: catálogo list/get/create/patch, installed list, install/uninstall/toggle/stats; MarketplacePage.tsx: 5 stat cards, tabs Catálogo/Instaladas, filtro por categoria (pills), cards com install/uninstall/toggle ativo-inativo, error_detail display. commit f5a1c0a, migration 074 |

**12 features parcialmente implementadas (gaps):**
- Anomaly: ✅ config por device/metric (threshold + enable/disable), scan on-demand ("Scan agora"), false-positive marking — commit a7d5e41, migration 054. Fix de bug latente: api/client.ts tratava 204 como JSON (todos os DELETE)
- Audit: ✅ filtros completos (action, subject_type, actor_id, date range) + CSV export — FALSE POSITIVE no gap original (2026-11-26)
- Devices: frontend usa `/sources/{source_id}/resources/{resource_id}` — funcional; gap era rota cross-source (/devices/{id}) que não é usada
- MFA: ✅ TOTP + recovery codes implementados (2026-11-26)
- ~~Scripts/tasks~~ | ✅ Implementado 2026-11-27 — approval flow (submit/approve/reject) + version history automático por update de conteúdo; block de trigger se approval_required e não aprovado — commit 813420c, migration 069
- Security-audit: ✅ CRUD de regras (severity/condition_type), scan ativo (metric_threshold + manual, deduplicado), findings com status/remediation — commit 6c9d7ec, migration 052
- Traces: ✅ busca por traceId implementada (2026-11-26) — trace_id = X-Correlation-Id gravado no apm_request_log; GET /apm/requests?trace_id=... + UI no APMPage
- Workflows: ✅ Implementado 2026-11-27 — CRUD de fluxos, passos com approval_required, execução step-a-step (pending→running→waiting_approval→approved/rejected), clone entre tenants (platform admin), WorkflowsPage.tsx — commit 362e0dc, migration 070
- Profile: ✅ Implementado 2026-11-27 — sessões + revogação + avatar (upload 128x128 canvas-resize, GET/POST/DELETE /api/v1/account/avatar, aba na AccountSecurityPage, sidebar Shell) — commit 9c99148, migration 071
- Predictions: ✅ lifecycle implementado (mitigated/occurred/false_positive) — upsert por resource_id+metric_id, botões no card, audit event — commit 2c11612, migration 053
- Settings: ✅ usage stats (dispositivos/usuários/automações/clientes + limites de plano) e módulos on/off por tenant — commit a10358b, sem migration (usa g1.feature_flag + g1.plan_quotas existentes)
- Helpdesk: ~~falta recovery codes para MFA~~ ✅ implementado 2026-11-26

### BLOQUEADO — decisão explícita

| Item | Razão |
|---|---|
| G12–G15 (spec repo — Phases 12-15) | Precisa unlock formal do PO |

---

## 10. Spec Repo — Estado das Fases Arquiteturais

> Track **independente** da implementação. Governa decisões estruturais de longo prazo.
> **Regra operacional**: nenhum merge sem autorização explícita do Mauricio.

| Fase | Estado |
|---|---|
| Phase 09 — API & Contracts | ✅ ACEITA — squash `2473fed` |
| Phase 10 — Events & Async | ✅ ACEITA — squash `897d388` |
| Post-Phase-10 Roadmap | ✅ ACEITA — squash `6d8550b` |
| PR #10 — corrective gate Phase 10 | 🟡 OPEN/MERGEABLE — panorâmica manual CLEAN — aguarda autorização |
| PR #11 — corrective paralelo (overlaps #10) | 🟡 OPEN/MERGEABLE — precisa reconciliação com #10 antes |
| Phase 11 — Reliability & Resilience (PR #9) | 🟡 DRAFT — 13 docs, 35 threads históricos, bloqueada pelo PR #10 |
| Phase 12 — Observability & SRE | ⛔ Não desbloqueada |
| Phase 13 — Platform & Runtime | ⛔ Não desbloqueada |
| Phase 14 — Deploy & Supply Chain | ⛔ Não desbloqueada |
| Phase 15 — Ops & Recovery | ⛔ Não desbloqueada |
| Implementation Readiness Gate | ⛔ Não desbloqueado |

**Próxima ação obrigatória:**
1. Comparar PR #10 × PR #11 → determinar qual é canônico
2. Autorizar merge do corrective gate
3. Atualizar Phase 11 sobre o novo main → validação adversarial exact-HEAD → resolver 35 threads
4. Autorizar merge Phase 11
5. Só então: Phase 12

---

## 11. Constraints Permanentes — Nunca Violar

| Constraint | Detalhe |
|---|---|
| 🔒 `cred-binding-1` (ee1c102a...) | Token Zabbix **PERMANENTE** — NUNCA rotacionar |
| 🔒 `cred-zbx-prod-1` (098ce32c...) | Token Zabbix prod **PERMANENTE** — NUNCA rotacionar |
| 🔒 `DEV_AUTH_BYPASS=true` em dev | Mantido até TODAS as features estarem implementadas |
| 🔒 G12 AIOps invariant | Findings de AIOps **NUNCA** criam nem resolvem Alerts — são categorias distintas |
| 🔒 `EGRESS_ALLOW_ALL_HOSTS=true` | **NUNCA** em produção |
| 🔒 Merge sem autorização | **NUNCA** em nenhum dos dois repos sem autorização explícita do Mauricio |
| 🔒 Resposta em português | Sempre responder ao Mauricio em português; documentação técnica em inglês |

---

## 12. Como Rodar

```bash
# Iniciar tudo
cd C:\Projects\ReadyJLMirror
docker compose up -d

# Verificar saúde dos serviços
docker compose ps

# Logs em tempo real
docker compose logs -f api
docker compose logs -f bff
docker compose logs -f worker
```

**URLs:**
- Aplicação: http://localhost:8080
- Dev login (qualquer usuário): http://localhost:8080/auth/dev-login?subject=dev-admin
- Platform Admin: http://localhost:8080/auth/dev-login?subject=platform-admin
- MSP Admin: http://localhost:8080/auth/dev-login?subject=msp-admin
- Keycloak admin: http://localhost:8180 (admin/admin)

```bash
# Rodar testes de integração (requer DB rodando)
cd C:\Projects\ReadyJLMirror
python -m pytest tests/ -m integration -v

# Apenas testes unitários (sem DB)
python -m pytest tests/ -m "not integration" -v

# Suite completa
python -m pytest tests/ -v
```

```bash
# Aplicar nova migration manualmente (já aplicadas pelo docker compose)
docker compose run --rm migrate

# Frontend dev (hot reload)
cd C:\Projects\ReadyJLMirror\frontend
npm run dev
```

---

## 13. Worker — Jobs e Cadências

O `workers/` é um processo separado (entrypoint `ready-jlmirror-worker`) que roda em loop contínuo. Usa `psycopg` síncrono (não async) e acessa o banco diretamente como role `jlmirror_worker`.

### Scheduler (workers/scheduler.py)

Enfileira ops de Zabbix por fonte de monitoramento nas cadências configuradas. Usa advisory locks para evitar enfileiramento duplo em cenários multi-réplica.

| Job kind | Cadência padrão | Env var | Descrição |
|---|---|---|---|
| `problem_state_sync` | 60s | `SCHED_PROBLEM_SECONDS` | Sincroniza triggers/problemas ativos do Zabbix → alertas |
| `current_state_poll` | 300s | `SCHED_CURRENT_SECONDS` | Poll de estado atual (hosts up/down, itens) |
| `host_inventory_sync` | 1800s | `SCHED_INVENTORY_SECONDS` | Inventário completo de hosts |
| `metric_definition_poll` | 3600s | `SCHED_METRICS_SECONDS` | Definições de métricas (itens Zabbix) |
| `metric_history_sync` | 3600s | `SCHED_HISTORY_SECONDS` | Histórico de valores (janela: `SCHED_HISTORY_WINDOW_SECONDS`, default 3600s) |

**Dedup:** ops pendentes com mais de 15 min não bloqueiam novo enfileiramento.  
**Evidence states:** `problem_state_sync` só roda em fontes `current`; demais rodam em `current/stale/reconciliation_required`.

### Outros workers

| Arquivo | Responsabilidade |
|---|---|
| `workers/health.py` | Projeta saúde de recursos (derived, não polling) |
| `workers/notification_dispatch.py` | Dequeue de notificações: email, Slack, WhatsApp — at-least-once com dedup por `dispatch_identity`. Respeita G20 (manutenção) e G21 (snooze) |
| `workers/sla_checker.py` | Verifica breaches de SLA |
| `workers/finops.py` | Agrega métricas de uso para cobrança |
| `workers/cert_checker.py` | Verifica certificados TLS de endpoints sintéticos |
| `workers/reconciliation.py` | Reconcilia estado divergente de fontes |
| `workers/validation.py` | Valida credenciais de fontes |
| `workers/itsm_sync.py` | Sincroniza ITSM |
| `workers/metrics.py` | Coleta métricas de itens Zabbix |
| `workers/history.py` | Coleta histórico de métricas Zabbix |
| `workers/inventory.py` | Inventário de recursos Zabbix |
| `workers/problem_state.py` | Problemas/triggers Zabbix |

### Tabela de outbox e ops

Ops de monitoramento ficam em `monitoring.monitoring_sync_operation` com state `pending → running → succeeded/failed_terminal/reconciliation_required`. O worker usa `SELECT ... FOR UPDATE SKIP LOCKED` para distribuir trabalho.

---

## 14. Frontend — Arquitetura Interna

### Cookies de sessão (BFF)

| Cookie | Tipo | Descrição |
|---|---|---|
| `jl_session` | HttpOnly, Secure | Handle opaco da sessão server-side — nunca lido por JS |
| `jl_csrf` | Readable por JS | Token de double-submit CSRF |
| `jl_id_hint` | HttpOnly | Hint do ID token Keycloak (para logout com hint) |

### API client (frontend/src/api/client.ts)

Todo request inclui:
- `credentials: "same-origin"` — envia `jl_session` automaticamente
- `X-CSRF-Token: <valor de jl_csrf>` — protege mutações
- `Content-Type: application/json`

Respostas `401` disparam evento `jlm:session-expired` → Shell detecta e redireciona para login.

### Padrão TanStack Query

```typescript
// Hook de sessão — base de tudo (useSession.ts)
export function useSession() {
  return useQuery<Session>({
    queryKey: ["session"],
    queryFn: () => api.get<Session>("/api/session"),
    staleTime: 30_000,  // 30s — não refetch em toda navegação
    retry: false,       // 401 não retenta; dispara jlm:session-expired
  });
}

// Hook de permissão — derivado de useSession
export function usePermission(permission: string): boolean {
  const { data: session } = useSession();
  return session?.permissions?.includes(permission) ?? false;
}

// Helpers prontos
useCanOperate()  // "monitoring:operate"
useCanAdmin()    // "tenant:admin"
```

**Convenção de query key**: `["entidade"]` para listagens, `["entidade", id]` para itens. Invalidação após mutação via `queryClient.invalidateQueries({ queryKey: ["entidade"] })`.

### Feature flags no frontend (frontend/src/components/Shell.tsx)

```typescript
flagEnabled("feature_name")  // lê de session.feature_flags (mapa carregado no login)
```

14 flags definidas na tabela `g1.feature_flag` por tenant.

---

## 15. Keycloak — Configuração do Realm

Realm exportado em `docker/keycloak/realm-jlmirror.json`. Importado automaticamente no `docker compose up`.

| Campo | Valor |
|---|---|
| **Realm** | `jlmirror` |
| **Display name** | `Argos` |
| **Client ID** | `jlmirror-bff` |
| **Tipo** | Confidential (não público) |
| **Flow** | Authorization Code + PKCE S256 |
| **Direct Access Grants** | Desabilitado (sem password grants) |
| **Implicit Flow** | Desabilitado |
| **Self-registration** | Desabilitado |
| **SSL** | Requerido apenas para conexões externas |
| **Redirect URIs** | `localhost:8080/*`, `127.0.0.1:8080/*`, `argos.jlinformatica.com.br/*` |
| **Backchannel logout** | Habilitado (session required) |

**Usuários de seed para dev** (`realm-jlmirror.json`): `alice/alice`, `bob/bob` (e outros). São usuários Keycloak genéricos — o mapeamento para principal/tenant é feito pelo BFF no primeiro login via `resolve_or_provision_principal()`.

**Secret do client** (dev): `hZ1Q_s6M3_DOH24KMvni6tbkhE034yuVCTMtaSdBgV4` — só válido em dev. Em produção: `KEYCLOAK_CLIENT_SECRET` de secret montado.

---

## 16. Credenciais Zabbix — Como Funcionam

O token de API do Zabbix **nunca entra no banco de dados**. Apenas o `credential_binding_ref` (ex: `cred-binding-1`) fica em `g1.credential_binding`.

### Cadeia de resolução (providers/credentials.py)

```
1. OpenBao KV v2  (se BAO_ADDR + BAO_TOKEN configurados)
   secret/data/jlmirror/credentials → {binding_ref: token}
   Cache local: 30s TTL — rotação propaga sem reinício
   
2. Arquivo montado  (CREDENTIALS_DIR, default /run/secrets)
   /run/secrets/<binding_ref>.token
   Escrita: atômica (tempfile + rename + chmod 0600)
   
3. Variável de ambiente  (dev fallback)
   ZABBIX_CRED_<REF_MAIUSC_SEM_ESPECIAIS>
```

Primeira que resolver ganha. Se todas falharem: `CredentialResolutionError` → worker emite evidência `credential.unavailable`.

**Escrita de token** (onboarding): dual-write para OpenBao (se configurado) + arquivo montado. Worker tem apenas permissão de leitura.

**CAS (compare-and-swap)** no OpenBao: previne clobber em escritas concorrentes — 3 tentativas com retry em conflito.

---

## 17. Formato de Erros da API

FastAPI retorna `{"detail": "..."}` por padrão nas HTTPExceptions:

```json
// 403 sem permissão
{"detail": "monitoring:operate required"}

// 403 sem tenant context
{"detail": "tenant context required"}

// 404 não encontrado
{"detail": "not found"}

// 422 validação Pydantic (formato automático FastAPI)
{"detail": [{"loc": ["body", "campo"], "msg": "...", "type": "..."}]}
```

**Rate limits:**
- Sessão (BFF): 429 implícito → response `{"detail": "rate limit exceeded"}`
- API keys (API): 60 req/min, PostgreSQL-backed cross-replica, fail-open se DB indisponível

---

## 18. Git Workflow

### ReadyJLMirror (implementação)

- Branch única: `main`
- Trabalho diário vai direto para `main` (produto em pilot ainda)
- Sem staging branch separado — docker compose + DEV_AUTH_BYPASS para desenvolvimento local

### JLMIRROR-PROD (spec)

- `main` = estado aceito e validado
- `staging` = trabalho em andamento (branch atual da sessão)
- Fase ou PR são mergeados em `main` somente após autorização explícita do Mauricio
- Nunca criar commit de merge no JLMIRROR-PROD sem autorização

---

## 20. Routers Não Mapeados na Tabela de Módulos

Estes routers existem no `api/main.py` mas não aparecem na tabela de implementação da seção 8:

### `noc_stream` — SSE em tempo real (GET `/api/v1/noc/stream`)

Server-Sent Events para o NOC Dashboard. Mantém conexão aberta e envia snapshot a cada 5 segundos.

```
Payload: { "alerts": [alertas ativos, limit 50, ordered desc], "sources": [todas as fontes] }
Erro de DB: envia heartbeat ": ping\n\n" e retenta no próximo ciclo
Headers: Cache-Control: no-cache, X-Accel-Buffering: no (desabilita buffer nginx)
Autenticação: herdada do middleware de sessão — sem gate adicional
```

### `human_ops` — G8 Operações Humanas (prefixo `/api/v1/alerting`)

Responsabilidade, atribuição de ação, ACK e visibilidade de alertas. Toda escrita é **idempotente** por `logical_action_id` — repetir a mesma operação retorna o registro existente com `"replayed": true`.

| Endpoint | Descrição |
|---|---|
| `POST /alerts/{id}/assign` | Atribui ação a um alert (reassignment atômico: fecha anterior, abre novo) |
| `POST /alerts/{id}/ack` | Registra ACK (append-only, não muda lifecycle) |
| `POST /resources/responsibilities` | Atribui responsável a recurso de monitoramento |
| `POST /resources/responsibilities/{id}/end` | Encerra responsabilidade |
| `POST /alerts/{id}/visibility-requirements` | Requer que principal específico visualize alert |
| `POST /visibility-requirements/{id}/receipts` | Principal registra que visualizou (pode ser late) |
| `GET /alerts/{id}/timeline` | Timeline de todas as operações do alert |

Schema: `human_operations.*` — tabelas: `alert_action_assignment`, `current_action_projection`, `alert_acknowledgement`, `resource_responsibility_assignment`, `visibility_requirement`, `visibility_receipt`.

### `release` — Classificação de Mudanças (POST `/api/v1/release/outcome/classify`)

Classifica o resultado de uma mudança baseado em evidências de rollback e compatibilidade. Usa lib `jlmirror_release` — sem DB, sem auth gate adicional, modelo puro. Usado pelo fluxo de RFC/change management.

### `async_ops` — Outbox DEV ONLY (`/api/v1/async/outbox/*`)

Endpoints de manipulação do outbox em memória (`InMemoryOutboxLedger`). Retornam 403 fora de `development`. Usados em testes e debugging do pipeline de mensagens.

### `authority` — Sessão/Fence DEV ONLY (`/api/v1/auth/session/*`, `/api/v1/fence/*`)

Emitir/retirar sessões e bootstrapar/adquirir fences de forma programática. Retornam 403 fora de `development`. Usados em testes de contrato do modelo de autoridade.

---

## 21. Schemas de Banco Completos

A seção 4 listava 5 schemas. O schema correto completo:

| Schema | Papel |
|---|---|
| `g1` | Identidade, tenants, memberships, billing, automation, ITSM, feature flags, etc. |
| `monitoring` | Fontes, hosts, métricas, estados de saúde, histórico, operações de sync |
| `alerting` | Alertas, políticas, transições, escalonamento, snooze |
| `itsm` | ITSM/CMDB |
| `aiops` | Findings de AIOps |
| `human_operations` | Operações humanas: ACK, assignment, responsibility, visibility |
| `notification` | Intents e dispatches de notificação (email, Slack, WhatsApp) |
| `z_integration` | Tabelas de integração Zabbix (fontes de migração) |

---

## 22. Tipos Principais do Frontend (frontend/src/api/types.ts)

### `Session` — objeto central carregado no login

```typescript
interface Session {
  state: "unauthenticated" | "forbidden" | "needs_tenant" | "ready" | "unavailable";
  principal_id?: string;
  tenant_id?: string;
  tenant?: Tenant;             // tenant ativo
  display_name?: string;
  email?: string;
  permissions?: string[];      // frozenset do backend → array aqui
  memberships?: Tenant[];      // todos os tenants que o usuário pode acessar
  environment?: string;        // "development" ou "production"
  is_platform_admin?: boolean;
  principal_kind?: "human_browser_session" | "platform_admin_principal" | "display_principal";
}

interface Tenant {
  tenant_id: string;
  display_name?: string;
  role?: string;
}
```

**Estados de session:**
- `unauthenticated` — sem sessão → redireciona para `/auth/login`
- `forbidden` — autenticado mas sem acesso → tela de erro
- `needs_tenant` — autenticado, mas sem tenant selecionado (MSP com múltiplos clientes)
- `ready` — tudo pronto, Shell renderiza
- `unavailable` — erro de serviço

**Outros tipos definidos:** `MonitoringSource`, `Resource`, `Alert`, `AlertDetail`, `AckEntry`, `HealthStat` — usados nas páginas correspondentes.

---

## 23. Shared Modules — Papéis

| Módulo | Papel |
|---|---|
| `shared/access.py` | Permissões, roles, delegated grants, platform admin — ver seção 3 |
| `shared/db.py` | Pool de conexões, `db_tenant_connection`, `db_connection` — ver seção 4 |
| `shared/config.py` | Settings singleton, resolução de secrets — ver seção 5 |
| `shared/audit.py` | `record_audit_event()` — escreve audit trail na mesma transação da mutação. Nunca logar secrets ou tokens no `detail`. |
| `shared/telemetry.py` | ContextVars: `correlation_id_var`, `tenant_id_var`, `principal_id_var`. W3C `traceparent` honored para OTel. JSON lines estruturados. Correlation ID flui BFF→API→worker→outbox. |
| `shared/slo.py` | Ring buffer in-process (512 amostras) de latências por endpoint. Calcula p50/p95/p99. Substituído por stack de métricas governada em produção. Exposto em `/api/v1/observability/slo`. |
| `shared/alerting_eval.py` | G7: avaliação de policy de alertas após problem_state/health projection. Cria ou resolve Alert occurrence. Idempotente por `(subject, source_revision, effect, policy)`. |
| `shared/alerting_repo.py` | Repositório de leitura/escrita para alertas — usado pela avaliação e pelos workers. |
| `shared/ssrf.py` | `validate_outbound_url()` — guard de SSRF para automation. |
| `shared/auth.py` | Utilitários de auth: `utcnow()`, `fence_store`, `session_store`, `make_dev_principal()`, `default_session_lifetime()`. |
| `shared/context.py` | Extração e validação do contexto HMAC do BFF. |
| `shared/itsm_adapter.py` | Adapter para operações ITSM (abstração do provider). |
| `shared/metrics.py` | Coleta de métricas internas. |
| `shared/notification.py` | `claim_dispatch()` — claim de dispatch de notificação com SKIP LOCKED. |
| `shared/slo.py` | Ver acima. |
| `shared/tenant.py` | `make_dev_tenant_context()` — context de tenant para dev. |
| `shared/usage.py` | Métricas de uso por tenant para FinOps/billing. |

---

## 24. Scripts Operacionais (scripts/)

| Script | Quando usar | Como rodar |
|---|---|---|
| `bao_sync.py` | Sincronizar secrets do OpenBao → arquivos locais `secrets/`. Mesmo que o Vault Agent faz em produção. | `python -m scripts.bao_sync --seed` (seed+sync) ou `python -m scripts.bao_sync` (só sync) |
| `redrive_quarantined.py` | Após incidente onde `ALERTING_WEBHOOK_URL` estava errado e mensagens foram quarentenadas (5 tentativas falhas). Idempotente. | `python -m scripts.redrive_quarantined` ou `--dry-run` |
| `restore_verify.py` | Validar backup ANTES de restaurar em produção. Restaura em banco isolado `jlmirror_restore_rehearsal`, valida schema+RLS+row counts, depois dropa. NUNCA sobrescreve banco live. | `python -m scripts.restore_verify [backups/<timestamp>]` |
| `dev_e2e_fake_zabbix.py` | Exercitar o pipeline completo (source create → validation → inventory → metrics → problem_state → health → outbox) sem Zabbix real. Requer DB com migrations. | `python -m scripts.dev_e2e_fake_zabbix` |
| `zabbix_seed.py` | Semear dados Zabbix em dev. | `python -m scripts.zabbix_seed` |
| `chaos_matrix.py` | Testar cenários de falha (simulação de chaos). | Usar com cautela — só em dev |
| `migrate.py` | Aplicar migrations SQL. Já rodado automaticamente no docker compose. | `python -m scripts.migrate` |
| `purge_test_tenant.py` | Remover tenant de teste criado em E2E. | `python -m scripts.purge_test_tenant <tenant_id>` |
| `backup.py` | Criar backup do DB. | `python -m scripts.backup` |
| `mtls_probe.py` / `mtls_probe2.py` | Verificar mTLS (pre-produção). | Exploratório |
| `dev_tls.py` | Gerar certificados TLS auto-assinados para dev. | `python -m scripts.dev_tls` |

---

## 25. Vendor Folder — O que é

`vendor/ProjectJLMirror/` contém o **código histórico TypeScript** do projeto original (versões G1–G11 em TypeScript). Serve como **referência de comportamento esperado**, não como código ativo.

- Não é rodado em produção
- Não é deployado
- Usado para: entender contratos de comportamento de features que ainda não foram portadas; fonte de verdade para features do backlog TS→Python
- Quando portar uma feature: ler a implementação TypeScript correspondente em `vendor/ProjectJLMirror/apps/g<N>-*/` como spec de comportamento

---

## 26. Dois Modos de Autenticação na API

A API aceita dois modos em paralelo — o middleware verifica na ordem abaixo:

### 1. Sessão via BFF (padrão — browser)
- BFF assina contexto HMAC com `BFF_INTERNAL_SECRET`
- Header `X-JLMirror-Context: <json_base64>.<hmac>` + `X-JLMirror-Timestamp: <unix>`
- API verifica HMAC e freshness (skew máximo: 60s)
- Principal e tenant vêm do contexto assinado

### 2. API Key (automação, integrações)
- Header: `Authorization: Bearer <api_key>`
- API key hashed (SHA-256) em `g1.api_keys`
- Rate limit: 60 req/min, PostgreSQL-backed cross-replica
- Fail-open se DB indisponível (não bloqueia tráfego legítimo em blip de DB)
- Escopo de tenant: derivado da API key criada em contexto de tenant específico

**Prioridade:** contexto HMAC do BFF tem precedência sobre API key quando ambos presentes.

---

## 28. BFF — Session Storage e JIT Provisioning

### Session storage (`bff/sessions.py`)

Sessões são **duráveis no PostgreSQL** (`g1.browser_sessions`) — não in-memory. Apenas o digest SHA-256 do handle é persistido. O handle opaco bruto existe SOMENTE no cookie `jl_session` do browser.

```
Raw handle (cookie) → SHA-256 → handle_digest (banco)
```

Fail-closed: qualquer erro de DB durante resolve/rotate/retire nega a sessão.

A tabela armazena: `handle_digest`, `principal_id`, `kind`, `credential_generation`, `session_generation`, `authenticated_at`, `created_at`, `expires_at`, `retired`.

### JIT Provisioning (`bff/identity.py`)

**Primeiro login** de um usuário Keycloak:

```
Keycloak callback → BFF extrai idp_subject_ref + idp_issuer + display_name + email
                  → resolve_or_provision_principal()
```

| Ambiente | Comportamento se principal não existe |
|---|---|
| **production** | Retorna `None` → fail closed, sem leakage de existência |
| **development** | Cria principal em `g1.principals` + membership em `DEV_TENANT_ID` com role `DEV_JIT_ROLE` |

**A cada login** (mesmo principal conhecido): `display_name` e `email` são atualizados via UPSERT de `g1.principals` — sem job de sync separado.

**Variables de dev relevantes:**
- `DEV_TENANT_ID` (default `tenant:dev`) — tenant onde novo usuário recebe membership
- `DEV_JIT_ROLE` (default `operator`) — role do membership criado por JIT

---

## 29. Worker — Entrypoint Completo

**Entrypoint:** `workers/run_all.py:main` (script: `ready-jlmirror-worker`)

24 processors em sequência por tick, cada um com **conexão psycopg própria e persistente** (reconecta lazy em falha de DB):

| Ordem | Processor | Responsabilidade |
|---|---|---|
| 1 | `reaper` | Reap orphans/zombies antes de agendar |
| 2 | `scheduler` | Enfileira ops de sync devidas |
| 3 | `validation` | Valida credenciais de fontes |
| 4 | `inventory` | Inventário de hosts Zabbix |
| 5 | `metrics` | Coleta definições de métricas |
| 6 | `current_state` | Poll de estado atual |
| 7 | `history` | Histórico de métricas |
| 8 | `problem_state` | Problemas/triggers Zabbix |
| 9 | `health` | Projeta saúde de recursos |
| 10 | `outbox` | Dispatch durable do outbox |
| 11 | `alerting_inbox` | Inbox de alertas do Zabbix |
| 12 | `notification_dispatch` | Envia notificações (email/Slack/WhatsApp) |
| 13 | `itsm_sync` | Sincroniza ITSM |
| 14 | `incident_response` | Incident response |
| 15 | `aiops` | Jobs de AIOps (anomaly/prediction) |
| 16 | `finops` | Agrega uso para billing |
| 17 | `escalation` | Verifica escalação de alertas |
| 18 | `sla_checker` | Verifica SLA breaches |
| 19 | `automation_runner` | Executa automações agendadas |
| 20 | `report_sender` | Envia relatórios agendados |
| 21 | `cert_checker` | Verifica certificados TLS |
| 22 | `synthetic_checker` | Executa checks sintéticos |
| 23 | `config_drift` | Detecta drift de configuração |
| 24 | `lgpd_processor` | Processa pedidos LGPD |

**Heartbeat:** a cada tick, upsert em `monitoring.worker_heartbeat` com `last_seen_at` + `tick_count`. Alertas Prometheus disparam se heartbeat parar por > 2 min.

**Backoff:** em erro de tick loop, dobra o intervalo de sleep até máximo de 30s.

**Em produção:** cada processor rodaria como serviço próprio — o `run_all.py` é o consolidado de desenvolvimento.

---

## 30. Pacotes de Domínio `jlmirror_*`

São bibliotecas Python de domínio geradas a partir da spec repo (JLMIRROR-PROD). Ficam em:

```
vendor/ProjectJLMirror/src/
  jlmirror_authority/   — modelo de sessão, fencing, admissão
  jlmirror_async/       — modelo de outbox, mensagens, MessageClass/Scope
  jlmirror_monitoring/  — sync operations, claim/fencing, credenciais, validação
  jlmirror_release/     — classificação de outcomes de mudança
  jlmirror_g1/          — domínio de identidade/tenant G1
  jlmirror_observability/ — telemetria/observabilidade
```

**Como ficam disponíveis:** `PYTHONPATH=/srv/vendor/ProjectJLMirror/src` (Dockerfile, linha 33). Localmente: adicionar o mesmo path ao PYTHONPATH do ambiente Python.

**Não são dependências pip** — não estão em `pyproject.toml`. O `ruff` os exclui via `extend-exclude = ["vendor"]`.

**Papel:** implementam os contratos de domínio formais (types, invariants, protocol classes) que o código de aplicação implementa. São a fronteira entre spec e implementação — os tipos Python que provam que o comportamento está conforme o design arquitetural.

---

## 31. Providers (`providers/`)

Adapters para serviços externos. Todos seguem o padrão: **dev mode** via env var ou URL ausente; **produção** via URL + credencial.

| Provider | Env var | Dev behavior | Uso |
|---|---|---|---|
| `zabbix.py` | `EGRESS_ALLOW_HOSTS` | Fake Zabbix (`dev_e2e_fake_zabbix.py`) | Fonte de monitoramento |
| `credentials.py` | `CREDENTIALS_DIR`, `BAO_ADDR`, `BAO_TOKEN` | Env var fallback `ZABBIX_CRED_*` | Resolução de tokens Zabbix |
| `billing.py` | `BILLING_ADAPTER` (default `stub`) | Log-only stub — sem chamada externa | Submissão de uso para billing |
| `itsm.py` | `ITSM_PROVIDER_URL` (ausente = dev) | Ticket ref determinístico simulado | Linkage de tickets ITSM |
| `slack.py` | `SLACK_DEV_MODE=1` | Log para stderr — sem HTTP | Notificação via incoming webhook |
| `email.py` | `SMTP_*` vars | Configurado pelo SMTP configurado | Notificação por email |
| `whatsapp.py` | `WHATSAPP_API_URL` | Log dev | Notificação WhatsApp |
| `egress.py` | `EGRESS_ALLOW_HOSTS`, `EGRESS_ALLOW_PRIVATE_IPS` | `EGRESS_ALLOW_ALL_HOSTS=true` permite tudo (dev only) | Admission de saída — 4 camadas: scheme, allowlist, DNS screen, sem redirect |
| `pins.py` | — | — | Pins/bookmarks de itens |

**`egress.py`** — 4 camadas de segurança:
1. Scheme: só `https`
2. Allowlist: `EGRESS_ALLOW_HOSTS` obrigatório em produção
3. DNS screen: resolve UMA vez, pin do IP, bloqueia privado/loopback/link-local (exceto `EGRESS_ALLOW_PRIVATE_IPS=true` para Zabbix intranet)
4. Sem redirect following

---

## 32. Feature Flags — Lista Completa

14 flags por tenant, seeded pela migration `031_feature_flags.sql`:

| Flag key | Default | Descrição |
|---|---|---|
| `module_aiops` | ✅ ON | AIOps e análise inteligente |
| `module_finops` | ✅ ON | FinOps e gestão de custos |
| `module_synthetic` | ✅ ON | Monitoramento sintético |
| `module_oncall` | ✅ ON | Gestão de plantão |
| `module_kb` | ✅ ON | Base de conhecimento |
| `module_drift` | ✅ ON | Config drift detection |
| `module_executive` | ✅ ON | Executive dashboard |
| `module_reports` | ✅ ON | Relatórios agendados |
| `module_automation` | ✅ ON | Automação e scripts |
| `module_sla` | ✅ ON | SLA e serviços |
| `module_maintenance` | ✅ ON | Janelas de manutenção |
| `module_chatops` | ❌ OFF | Integração Slack/Teams (beta) |
| `module_push` | ❌ OFF | Notificações push (beta) |
| `module_client_portal` | ❌ OFF | Portal do cliente (beta) |

---

## 33. Infraestrutura de Testes (`tests/conftest.py`)

```python
# Tenant isolado para testes — nunca contamina tenant:dev
os.environ["DEV_TENANT_ID"] = "tenant:test"

# DB padrão (sobrescrito por env var do CI)
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "5434")
os.environ.setdefault("DB_NAME", "jlmirror")
```

**Marks:**
- `@pytest.mark.integration` — requer PostgreSQL acessível; skip automático quando DB inacessível
- `asyncio_mode = "auto"` — todos os testes async rodam sem `@pytest.mark.asyncio`

**Cleanup automático:** após a suite, `scripts.purge_test_tenant.purge()` remove todas as linhas do `tenant:test` do banco de desenvolvimento. Falha silenciosa — sem quebrar a suite.

**Padrão de test:** cada arquivo de teste faz `patch("api.main._verify_bff_context")` para simular o contexto do BFF sem um BFF real.

---

## 34. Variáveis de Ambiente — Tabela Completa

Complemento da seção 5 com as vars não listadas anteriormente:

| Variável | Padrão | Descrição |
|---|---|---|
| `DEV_TENANT_ID` | `tenant:dev` | Tenant de dev para JIT provisioning |
| `DEV_JIT_ROLE` | `operator` | Role atribuído no JIT provisioning |
| `CREDENTIALS_DIR` | `/run/secrets` | Diretório de tokens Zabbix montados |
| `BAO_ADDR` | — | URL do OpenBao (ex: `http://localhost:8200`) |
| `BAO_TOKEN` | — | Token de acesso ao OpenBao |
| `BAO_CACHE_SECONDS` | `30` | TTL de cache do resolver OpenBao |
| `BILLING_ADAPTER` | `stub` | Adapter de billing: `stub` (dev) ou futuro `stripe`/`chargebee` |
| `ITSM_PROVIDER_URL` | — | URL do bridge ITSM (ausente = modo dev simulado) |
| `SLACK_DEV_MODE` | — | `1` = log stderr sem HTTP para Slack |
| `EGRESS_ALLOW_HOSTS` | — | Comma-separated allowlist de hosts para egress |
| `EGRESS_ALLOW_PRIVATE_IPS` | `false` | Permite IPs privados (Zabbix intranet) |
| `EGRESS_ALLOW_ALL_HOSTS` | `false` | **NUNCA em produção** — permite qualquer host |
| `ALERTING_WEBHOOK_URL` | `http://api:8000/dev/outbox-sink` | URL do sink do worker de alertas |
| `SCHED_PROBLEM_SECONDS` | `60` | Cadência `problem_state_sync` |
| `SCHED_CURRENT_SECONDS` | `300` | Cadência `current_state_poll` |
| `SCHED_INVENTORY_SECONDS` | `1800` | Cadência `host_inventory_sync` |
| `SCHED_METRICS_SECONDS` | `3600` | Cadência `metric_definition_poll` |
| `SCHED_HISTORY_SECONDS` | `3600` | Cadência `metric_history_sync` |
| `SCHED_HISTORY_WINDOW_SECONDS` | `3600` | Janela de histórico para `metric_history_sync` |
| `WORKER_POLL_INTERVAL_SECONDS` | `5` | Intervalo entre ticks do worker |

---

## 35. Build e Deploy

### Dockerfile (multi-stage)

```
Stage 1: node:20-slim
  npm ci + npm run build
  Vite compila frontend → output em bff/shell/

Stage 2: python:3.11-slim
  pip install -e . (instala pacotes de shared/, api/, bff/, workers/, providers/, scripts/)
  COPY vendor/ProjectJLMirror/src/
  ENV PYTHONPATH=/srv/vendor/ProjectJLMirror/src
  EXPOSE 8000 8080
```

O frontend compilado (SPA estático) é servido pelo BFF em `/` via `StaticFiles`. Não há servidor de frontend separado em produção.

### Alertas Prometheus (`docker/prometheus-rules.yml`)

| Alerta | Condição | Severidade |
|---|---|---|
| `JLMirrorWorkerDead` | Heartbeat parado > 2 min | critical |
| `JLMirrorOutboxBacklog` | Outbox pendente > 5 min | warning |
| `JLMirrorOutboxQuarantine` | Mensagens quarentenadas > 0 por 5 min | warning |
| `JLMirrorInboxQuarantine` | Receipts quarentenados > 0 por 5 min | info |
| `JLMirrorSyncBacklog` | Sync op pendente > 15 min | warning |
| `JLMirrorSyncTerminalFailures` | Falhas terminais em 10 min > 0 | warning |
| `JLMirrorHttpErrorRate` | 5xx share > 5% por 5 min | warning |

**Redrive:** quando `JLMirrorOutboxQuarantine` dispara → `python -m scripts.redrive_quarantined`.

---

## 37. Manutenção deste Documento

**Atualizar sempre que:**
- Uma feature for concluída → marcar ✅ na tabela do item 8
- Um novo item for descoberto → adicionar na seção 9
- Uma constraint mudar → atualizar seção 11
- Uma migration nova for aplicada → atualizar contagem na seção 4

**Fonte de verdade do código:** sempre verificar no código antes de assumir que uma memória está correta — arquivos podem ter mudado desde a última atualização deste documento.
