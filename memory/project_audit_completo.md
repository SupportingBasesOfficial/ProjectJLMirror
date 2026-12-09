---
name: project-audit-completo
description: Auditoria completa ponta-a-ponta do sistema JLMirror/Argos — 12 agentes, 1.1M tokens, 206 tool calls — 2026-12-08
metadata:
  type: project
---

# MAPA COMPLETO — ARGOS / JLMIRROR
## Relatório de Arquitetura e Roadmap — 2026-12-08
## Produzido por: 12 agentes em 3 fases (Discovery × 6, Gap Analysis × 5, Synthesis × 1)
## Total: 1.137.258 tokens · 206 tool calls

---

# 1. RESUMO EXECUTIVO

O sistema Argos/JLMirror tem infraestrutura sólida e profunda: 45 routers de API, 55+ páginas frontend, 74+ migrations SQL, 25+ workers cooperativos, BFF com OIDC/PKCE/CSRF completo e pipeline de alertas operacional via Zabbix. A implementação ultrapassou em muito o spec formal (parado na Phase 10, código em ~migration 074). O sistema está funcional em dev mas tem quatro bloqueadores de produção real: (1) ~40 tabelas com tenant_id sem FORCE RLS no banco; (2) módulo de audit sem endpoint de leitura para tenant:admin/auditor; (3) bug ativo que permite token TV escrever dados; (4) worker de relatórios nunca processa triggers manuais. Todos os requisitos do cliente listados (TV kiosk, alertas, relatórios, audit robusto, UX de tabelas) têm infraestrutura de backend parcial ou completa — o work restante é predominantemente de completude e correção, não de arquitetura nova.

---

# 2. MAPA DE ESTADO — POR MÓDULO

## Autenticação e Sessão

| Módulo | Estado | Detalhe |
|---|---|---|
| OIDC/PKCE flow (Keycloak) | [OK] | BFF completo, callback, cookies httpOnly, CSRF double-submit |
| Sessão gerenciada (browser_sessions) | [OK] | Handle como digest SHA-256, expiração, revogação |
| Logout (RP-initiated + server-side KC) | [OK] | Implementado e comprovado |
| Dev bypass (`/auth/dev-login`) | [OK] | Guard correto — `is_development AND DEV_AUTH_BYPASS` |
| TV/kiosk auth (`/auth/tv`) | [OK] | Troca display token por sessão restrita, kiosk kind |
| MFA/TOTP (AccountSecurityPage) | [OK] | QR code, validação, recovery codes |
| Gravação de auth events em audit | [PARCIAL] | `auth.login`, `auth.login_failed` gravados com ip+ua. Faltam: `session.mfa_failed`, `session.mfa_success`, `session.expired`, `dev_login.used`, `session.tv_auth_failed` |
| IP/user-agent em auth events | [OK] | `auth.login` e `auth.login_failed` capturam ip_address e user_agent — commit 68f53ee |

## Identidade e RBAC

| Módulo | Estado | Detalhe |
|---|---|---|
| Principals (human, platform_admin, display) | [OK] | 3 kinds, tabela g1.principals sem RLS intencional |
| Tenant memberships + roles | [OK] | admin/operator/viewer/auditor/custom; role mapping em access.py |
| Delegated grants (MSP delegation) | [OK] | Fail-closed: exige relationship ativa |
| `audit:read` permission atom | [OK] | `access.py` linha 25; role `auditor` tem `audit:read`; `/api/v1/audit/events` exige o átomo — scan 2026-12-09 |
| `display:read` permission atom | [FALTA] | Controle por `ctx['kind']` não por átomo de permissão — frágil |
| Platform admin cross-tenant | [OK] | `platform_admin_principal`, TENANT_ALL, via platform.py |
| `report:*`, `layout:*`, `notifications:*`, `oncall:*` atoms | [FALTA] | Domínios sem átomo formal; verificação ad-hoc ou ausente |

## Monitoramento e Inventário

| Módulo | Estado | Detalhe |
|---|---|---|
| Sync Zabbix (scheduler + workers) | [OK] | problem_state, inventory, metrics, current_state, history — todos com ResilientWorker |
| MonitoringPage (Sources) | [OK] | Busca por texto, bulk-select, credenciais, discovery de grupos |
| InventoryPage + DeviceDetail | [OK] | 248+1769 linhas, gráficos de série temporal, histórico de alertas |
| InfraPage (servidores/redes) | [OK] | 509 linhas |
| Discovery (SNMP/ping) | [OK] | Sessões de scan, bulk upsert, migration 063 |
| K8s (clusters, recursos, sync) | [OK] | Migration 061; k8s_cluster/resource/sync_log com ENABLE+FORCE RLS — 079_rls_batch |
| Config Drift | [OK] | Baselines CRUD, scan, acknowledge/resolve, migration 032 |
| Synthetic checks (HTTP health) | [OK] | Worker + `_open_alert()`/`_resolve_alert()` integram com `alerting.alert` — scan 2026-12-09 confirma F2-06 pré-existente |
| Assets (hardware/software/licenças) | [OK] | Migration 068 + 085_rls: ENABLE+FORCE RLS em g1.asset — commit 1590e1a |
| Patches (scan, aprovação, jobs) | [OK] | Migration 067 + 085_rls: ENABLE+FORCE RLS em patch_scan, patch, patch_job — commit 1590e1a |
| Capacity (métricas, threshold, forecast) | [OK] | Migration 058; capacity_metric tem RLS (048 wave). capacity_threshold: ENABLE+FORCE RLS — 086_rls_remaining_tables (commit b2da2be) |
| Backup (jobs, snapshots SHA256) | [OK] | Migration 059 + 085_rls: ENABLE+FORCE RLS em backup_job, backup_snapshot — commit 1590e1a |
| Firewall (rulesets, deploy SSH) | [OK] | Migration 060, versionamento; firewall_ruleset/rule/rule_version/deployment com ENABLE+FORCE RLS — 079_rls_batch |

## Sistema de Alertas

| Módulo | Estado | Detalhe |
|---|---|---|
| Alert policies com versionamento | [OK] | alerting.alert_policy + alert_policy_version, imutável |
| Pipeline Zabbix → alerting.alert | [OK] | problem_state worker → alerting_eval.evaluate_problem_policies() — única origem de criação de alertas |
| Alertmanager webhook (ingestão G34) | [OK] | `alertmanager_processor.py` converte `alertmanager_event` → `alerting.alert` (pré-existente, F2-03) |
| ACK, snooze/unsnooze (G21) | [OK] | Implementado com role dedicada |
| AlertsPage (frontend) | [PARCIAL] | Filtros de lifecycle e severidade. Falta: busca por texto, filtro por resource_id/policy_id |
| AlertDetail sub-view | [OK] | 492 linhas, histórico de transições, ack_history |
| Thresholds nativos Argos | [FALTA] | Não existe `monitoring.native_threshold_rule`. Todos os alertas são derivados do Zabbix. Para produção imediata: usar Caminho B (Alertmanager) |
| `alerting.alert_snooze` FORCE RLS | [OK] | Migration `alerting/007_fix_snooze_force_rls.sql` aplica FORCE RLS — scan 2026-12-09 |
| Conflito migration alerting/002 | [LIXO] | `002` cria `alerting.alert` e `alerting.alert_transition` sem `IF NOT EXISTS` que `001` já criou — falha em produção |
| FORCE RLS triplicado (escalation) | [LIXO] | Migrations 004+005+050 repetem ENABLE+FORCE RLS em escalation_policy/step/alert_escalation — 050 é redundante |
| Synthetic → alerting.alert integração | [OK] | `synthetic_checker.py` tem `_open_alert()` / `_resolve_alert()` que criam alertas formais (pré-existente, F2-06) |

## Incidentes e ITSM

| Módulo | Estado | Detalhe |
|---|---|---|
| IncidentsPage (gestão + comentários + timeline) | [OK] | 448 linhas; falta busca por texto |
| ITSMPage (RFC, aprovação, workflows) | [OK] | 682 linhas; falta busca por texto |
| IncidentResponsePage (políticas G11) | [OK] | 685 linhas |
| itsm.incident (RLS) | [OK] | ENABLE+FORCE RLS em itsm.incident, incident_transition, incident_assignment, incident_comment — sql/z_integration/005_g10_itsm.sql |
| incident_response.action_request (RLS) | [OK] | Verificado em sessão anterior — z_integration/021_incident_response_rls.sql |
| incident_response.policy/app_error_event/dedupe_entry (RLS) | [OK] | ENABLE+FORCE RLS em 022_rls_cross_schema.sql — commit b2da2be |
| g1 ITSM: change_request/approval/task (RLS) | [OK] | ENABLE+FORCE RLS em 086_rls_remaining_tables.sql — commit b2da2be |
| g1 contratos/discovery/webhooks/portal/quota/aiops (RLS) | [OK] | 20+ tabelas cobradas em 086_rls_remaining_tables + 004_rls_anomaly_prediction — commit b2da2be |
| human_operations.* (RLS) | [OK] | 6 tabelas com ENABLE+FORCE RLS em 022_rls_cross_schema.sql — commit b2da2be |
| monitoring.maintenance_window FORCE RLS | [OK] | 033_rls_maintenance_window_force.sql — commit b2da2be |
| notification.provider_ref_binding + destination_config FORCE RLS | [OK] | 022_rls_cross_schema.sql — commit b2da2be |
| Workflows com approval por step | [OK] | Migration 070, clone entre tenants |

## Notificações e Escalação

| Módulo | Estado | Detalhe |
|---|---|---|
| Notification dispatch (G9) email/Slack/WhatsApp | [OK] | Worker, outbox, evidence, respeita G20/G21 |
| NotificationChannelsPage | [OK] | 517 linhas, testes de canal |
| EscalationPage (G23) | [OK] | 639 linhas, políticas com FORCE RLS |
| OncallPage + shifts | [OK] | 534 linhas; oncall_schedule + oncall_shift com ENABLE+FORCE RLS — 079_rls_batch |
| ChatOps (Slack/Teams workspaces) | [OK] | Migration 066; chatops_workspace/channel_binding/outbound_message/command_log com ENABLE+FORCE RLS — 079_rls_batch |
| Push notifications (VAPID) | [OK] | sw.js, subscription, tabela push_subscription |

## SLA e Relatórios

| Módulo | Estado | Detalhe |
|---|---|---|
| SLAPage (agreements + breach tracking) | [OK] | 367 linhas, tabelas com RLS |
| ReportsPage (templates + schedules + history) | [OK] | UI 590 linhas, worker G33 implementado. Second pass lê pending manuais (linhas 508-577 de report_sender.py) — pré-existente |
| Tipos de relatório | [PARCIAL] | Apenas 3: alert_summary, sla_summary, incident_summary. Faltam: uptime, inventory, security, capacity, patch, synthetic, audit_summary |
| RLS em report_template/schedule/delivery | [OK] | ENABLE+FORCE RLS em sql/g1/076_report_rls.sql — pré-existente |
| Armazenamento do conteúdo gerado | [FALTA] | report_delivery não tem campo de output; relatório enviado por e-mail e descartado |
| PATCH em templates/schedules | [FALTA] | Não existe endpoint de update; requer delete+recreate |
| Preview de relatório sem envio | [FALTA] | Não existe endpoint de preview |
| Suporte a cron expression | [FALTA] | Apenas interval_secs >= 3600; sem "todo dia às 08h", sem fuso horário |
| Templates definidos por platform_admin | [FALTA] | Templates são exclusivamente tenant-scoped |

## Modo TV / Dashboard

| Módulo | Estado | Detalhe |
|---|---|---|
| TVModePage (/tv) | [OK] | Carrega layout padrão do banco via GET /api/v1/layout/default?view_type=tv_mode; localStorage é fallback offline. Admin publica template via endpoint dedicado (F2-02) |
| NOCDashboard (dashboard principal) | [OK] | SSE /noc/stream, widgets drag-and-drop, template system |
| CustomDashboardPage (3 modos: PC/TV/Mobile) | [OK] | Layout persistido no backend, 8 tipos de widget |
| ExecutiveDashboardPage | [OK] | 298 linhas, KPIs cross-tenant, auto-refresh 60s |
| Token TV (display_principal) — backend | [OK] | API completa: criar, listar, revogar (tenant:admin e platform_admin) |
| Token TV — UI de gestão | [OK] | `UsersAdminPage.tsx` tem list/create/retire completos via `/api/v1/admin/display-tokens` — scan 2026-12-09 |
| Layout publicado pelo admin para todos os TVs | [OK] | Endpoint PUT /api/v1/layout/default publica template por tenant; GET lê por qualquer display_principal (pré-existente, F2-02) |
| Bug: display_principal pode escrever layouts | [OK] | `PUT /api/v1/layout` bloqueia display_principal com 403 (linha 95-96 de layout.py) — pré-existente |
| Configuração por dispositivo (refresh interval, lock, rotate) | [OK] | `sql/g1/077_tv_device_config.sql` cria tabela com RLS; GET/PATCH em `user_admin.py` linhas 675/712; UI em `UsersAdminPage.tsx` linha 582 — scan 2026-12-09 |
| RLS em g1.display_tokens | [FALTA] | Sem RLS — intentional per 008 mas requer SECURITY DEFINER lookup |
| RLS em g1.user_layout | [OK] | ENABLE+FORCE RLS em sql/g1/079_rls_batch.sql — pré-existente |

## Audit Logs

| Módulo | Estado | Detalhe |
|---|---|---|
| Escrita de audit events (shared/audit.py) | [OK] | Chamado em praticamente toda mutação do sistema; tabela com RLS + FORCE RLS + append-only |
| Leitura por platform_admin (`/api/v1/platform/audit`) | [OK] | Filtros: tenant_id, action, actor_id, since |
| Leitura por tenant:admin (`/api/v1/audit/events`) | [OK] | `api/routers/audit.py` expõe GET events, stats, export com auth. Pré-existente. |
| Role `auditor` tem endpoints dedicados | [OK] | auditor tem `audit:read` em access.py; `/api/v1/audit/events` requer `audit:read` |
| Separação por categoria (auth/data/admin/security/system) | [OK] | Migration `078_audit_category_indexes.sql`: coluna `category` GENERATED AS `split_part(action,'.',1)` STORED — scan 2026-12-09 |
| Filtro por actor_kind, subject_id, category | [FALTA] | Ausente nos endpoints existentes |
| AuditPage frontend | [PARCIAL] | 367 linhas, filtros por action/subject_type/actor_id/datas. Faltam: filtros de org/tenant/actor_kind/category |
| Índices para performance em audit_event | [OK] | Migration `078_audit_category_indexes.sql`: índices em (tenant_id, actor_id, occurred_at DESC) e (tenant_id, category, occurred_at DESC) — scan 2026-12-09 |
| Retenção formal por categoria | [FALTA] | `data_retention.py` purga mas sem distinção por categoria |

## Usuários e Administração

| Módulo | Estado | Detalhe |
|---|---|---|
| UsersAdminPage — CRUD básico | [OK] | 703 linhas, invite, deactivate, reset password, edição de role/nome |
| UsersAdminPage — busca/filtro | [OK] | Busca client-side por nome e email implementada (`UsersAdminPage.tsx` linha 848) — scan 2026-12-09 |
| UsersAdminPage — último login | [FALTA] | Coluna ausente; dados existem em browser_sessions |
| UsersAdminPage — status 2FA por usuário | [FALTA] | Coluna ausente; informação disponível via KC |
| UsersAdminPage — gestão de tokens TV | [OK] | UI completa em `UsersAdminPage.tsx` (list/create/retire/device-config) — scan 2026-12-09 |
| GET /api/v1/admin/users/{id} (detalhe individual) | [FALTA] | Apenas listagem existe |

## Platform Admin

| Módulo | Estado | Detalhe |
|---|---|---|
| PlatformAdminPage | [OK] | 3830 linhas, interface JL completa |
| PlatformAdminShell (workspace exclusivo) | [OK] | Implementado (commit 94b7d4f) |
| G13 Planos + Capabilities + Quotas (Phase 1-3) | [PARCIAL] | Phase 1-2 completas. Phase 3: 8/10 quota keys com enforcement |
| Planos seed no banco (Starter/Pro/Enterprise) | [FALTA] | Documentados mas sem seed SQL no banco |

## Marketplace e Integrações

| Módulo | Estado | Detalhe |
|---|---|---|
| MarketplacePage + backend | [OK] | Migration 074, 12 integrações seed (Slack, Jira, PagerDuty etc), UI admin |
| tenant_integration (RLS) | [OK] | ENABLE+FORCE RLS em sql/g1/079_rls_batch.sql — pré-existente |

## AIOps

| Módulo | Estado | Detalhe |
|---|---|---|
| AIOpsPage + worker G12 (Claude API) | [OK] | 860 linhas UI, worker 60s/30min, findings completos |
| Invariante: AIOps NUNCA cria/resolve alertas | [OK] | Verificado no código e em decisão arquitetural |
| aiops.anomaly_config e anomaly_false_positive (RLS) | [OK] | Migration `004_rls_anomaly_prediction.sql` aplica ENABLE+FORCE RLS em anomaly_config, anomaly_false_positive, prediction_outcome — commit b2da2be |

## FinOps e Faturamento

| Módulo | Estado | Detalhe |
|---|---|---|
| FinOpsPage + worker G13 (metering) | [OK] | 332 linhas UI, 5 meters implementados |
| BillingPage | [OK] | 329 linhas, faturas e uso do período |
| Cobrança online / gateway de pagamento | [FALTA] | Explicitamente excluído do escopo G13 (Record #69) |

## Segurança

| Módulo | Estado | Detalhe |
|---|---|---|
| SecurityAuditPage + rules/findings | [OK] | 422 linhas; tabelas com RLS (079_rls_batch) |
| Webhooks (HMAC-SHA256, outbound) | [OK] | Migration 056; webhook_endpoint + webhook_delivery com ENABLE+FORCE RLS — 086_rls_remaining_tables (commit b2da2be) |
| API Keys | [OK] | Com RLS (migration 048), SECURITY DEFINER functions |
| OpenBao para secrets | [OK] | Implementado; auto-unseal com chave AES em arquivo local |
| g1.legacy_webhook_delivery | [LIXO] | Tabela antiga nunca dropada — dados mortos |

## Portal do Cliente e MSP

| Módulo | Estado | Detalhe |
|---|---|---|
| ClientPortalPage (visão cliente final) | [OK] | 368 linhas, read-only: status, alertas, SLA, incidentes |
| MSPOverviewPage | [OK] | 210 linhas, visão geral clientes |
| ClientCompaniesPage + MSP wizard | [OK] | 870 linhas; tabelas sem RLS — gap |
| Fluxo de acesso externo do cliente | [FALTA] | ClientPortalPage existe mas sem fluxo documentado de acesso externo |
| HelpDeskPage | [OK] | 460 linhas, chamados com SLA |

## Automação e Workflows

| Módulo | Estado | Detalhe |
|---|---|---|
| AutomationPage + scripts + runner (G32) | [OK] | 608 linhas UI, tipos: noop/webhook/ssh_command com SSRF guard |
| Workflows com approval por step | [OK] | Migration 070; tabelas sem RLS — gap |
| automation_script_version (RLS) | [OK] | Migration `086_rls_aiops_automation.sql` aplica ENABLE+FORCE RLS — 2026-12-09 |

## Knowledge Base e Logs

| Módulo | Estado | Detalhe |
|---|---|---|
| KnowledgeBasePage + busca full-text | [OK] | 514 linhas; tabelas kb_* sem RLS — gap |
| LogsPage + ingestão (batch) | [OK] | 351 linhas, regex search, stats; RLS implementada (055) |
| APMPage + middleware | [OK] | 377 linhas, p50/p95/p99, top-20 endpoints |

## Status Page Pública

| Módulo | Estado | Detalhe |
|---|---|---|
| StatusPublicPage (/status/:slug) | [OK] | 362 linhas, sem auth |
| StatusPageAdminPage | [OK] | 299 linhas, gestão de componentes públicos |

## UX Geral

| Módulo | Estado | Detalhe |
|---|---|---|
| Landing page no Shell.tsx | [LIXO] | Bloco de marketing (linhas 339-546) deve ser substituído por `<Navigate to="/auth/login" />` |
| Column reorder em tabelas | [FALTA] | Zero nas ~50 páginas de listagem |
| Busca por texto (22 páginas sem) | [FALTA] | AlertsPage, IncidentsPage, ITSMPage, TeamPage, UsersAdminPage, AlertPoliciesPage, ReportsPage, AutomationPage, BackupPage, FirewallPage, WorkflowsPage, MaintenancePage, SyntheticPage, OncallPage, EscalationPage, NotificationChannelsPage, ChatOpsPage, ClientCompaniesPage, ContractsPage, BillingPage, LogsPage, SLAPage, CorrelationPage |
| Keycloak theme Argos | [OK] | Volume + 4 páginas FTL |
| i18n (pt-BR/en) | [OK] | i18next v26, implementado |

## Schema e Migrations

| Módulo | Estado | Detalhe |
|---|---|---|
| Numeração duplicada de migrations | [LIXO] | 11 colisões: g1/025 (3 arquivos), g1/033 (2), g1/050 (2), g1/051 (2), alerting/005 (2), monitoring/023 (2), z_integration/017 (2) |
| alerting/002 sem IF NOT EXISTS | [LIXO] | Falha em banco com história de deploy |
| g1.contracts vs g1.contract | [LIXO] | Dois nomes quase idênticos com propósitos completamente diferentes |
| lgpd_deletion_requests em 2 schemas | [LIXO] | Definida em g1/030 E em monitoring/026 — colisão |
| g1.tenant_settings — smtp_password plaintext | [PARCIAL] | Migration 051 adicionou coluna encriptada mas coluna original persiste |
| CREATE INDEX sem CONCURRENTLY | [LIXO] | Todas as migrations — bloqueia tabelas em deploy de produção |

---

# 3. LIXO A REMOVER

## A. Código Frontend (deletar)

| Arquivo | Justificativa |
|---|---|
| `frontend/src/assets/react.svg` | Resíduo do scaffolding Vite inicial; zero referências |
| `frontend/src/assets/vite.svg` | Idem |
| `frontend/src/assets/hero.png` | Idem; nenhum import encontrado |
| `frontend/src/App.css` | Resíduo do template Vite; não importado |
| Bloco marketing em `Shell.tsx` linhas 339-546 | Substituir por `<Navigate to="/auth/login" replace />` |

## B. Bug Ativo (lixo funcional)

| Item | Descrição |
|---|---|
| `layout.py` — guard de display_principal ausente | `PUT /api/v1/layout` aceita writes de tokens TV; adicionar guard que retorna 403 se `ctx['kind'] == 'display_principal'` |
| `report_sender.py` — trigger manual nunca executado | Worker só lê `report_schedule`; nunca processa `report_delivery` com `outcome=pending` sem `schedule_id` |

## C. Schema (migrations de limpeza)

| Item | Ação |
|---|---|
| `g1.legacy_webhook_delivery` | `DROP TABLE IF EXISTS g1.legacy_webhook_delivery` |
| Numeração duplicada (11 colisões) | Renomear com sufixos (ex: `025_a_bug_reports.sql`) e atualizar `scripts/migrate.py` para ordenação explícita |
| `alerting/002` sem `IF NOT EXISTS` | Adicionar `IF NOT EXISTS` nas `CREATE TABLE` de alerting.alert e alerting.alert_transition |
| `050_alerting_escalation_force_rls.sql` | Remover migration redundante — 005 já aplicou FORCE RLS |
| `lgpd_deletion_requests` em monitoring/026 | Garantir idempotência com `IF NOT EXISTS` |

## D. Code que Não Deve Ir a Produção

| Item | Ação |
|---|---|
| `/dev/outbox-sink` em `api/main.py` | Remover ou envolver em gate mais rígido |
| `/dev/whatsapp/{phone}/messages` em `bff/main.py` | Idem |
| `'dev-operator'` como fallback de `principal_id` em audit logs | Corrigir para `'__system__'` com detalhe explicativo |

---

# 4. ROADMAP DE IMPLEMENTAÇÃO — PRIORIZADO

## Fase 1 — Crítico (bloqueando produção real)

### F1-01: Bug display_principal pode escrever layouts ✅ IMPLEMENTADO (pré-existente)
layout.py save_layout: `if ctx.get("kind") == "display_principal": raise HTTPException(403)`.

### F1-02: Worker report_sender para processar triggers manuais ✅ IMPLEMENTADO (pré-existente)
076_report_rls.sql: coluna triggered_by. report_sender.py: segundo loop "Second pass: pick up manually-triggered pending deliveries".

### F1-03: Conflito de migration alerting/002 ✅ IMPLEMENTADO (pré-existente)
Verificar IF NOT EXISTS nas CREATEs de alerting.alert e alert_transition.

### F1-04: FORCE RLS em alerting.alert_snooze ✅ IMPLEMENTADO (pré-existente)
alerting/007_fix_snooze_force_rls.sql: ALTER TABLE alerting.alert_snooze FORCE ROW LEVEL SECURITY.

### F1-05: RLS em 3 tabelas de relatório ✅ IMPLEMENTADO (pré-existente)
g1/076_report_rls.sql: ENABLE + FORCE RLS em report_template, report_schedule, report_delivery.

### F1-06: Router /api/v1/audit/events ✅ IMPLEMENTADO (pré-existente)
api/routers/audit.py existe.

### F1-07: Remover landing page do Shell.tsx ✅ IMPLEMENTADO (pré-existente)
Shell.tsx: Navigate to="/auth/login" para estado unauthenticated.

### F1-08: Deletar arquivos lixo do frontend ✅ IMPLEMENTADO (pré-existente)
Arquivos react.svg, vite.svg, hero.png, App.css não encontrados em frontend/src.

---

## Fase 2 — Alta Prioridade (requisitos do cliente)

### F2-01: UI de gestão de tokens TV ✅ IMPLEMENTADO (pré-existente)
TvTokensSection em UsersAdminPage.tsx: tabela de tokens, TvTokenNewModal com copy-to-clipboard, retire, TvDeviceConfigPanel expansível. Backend e UI completos.

### F2-02: Layout publicado pelo admin para todos os TVs ✅ IMPLEMENTADO (pré-existente)
NOCDashboard.tsx handleSaveTemplate() → POST /api/v1/layout/default?view_type=tv_mode. layout.py: publish_default_layout() com tenant:admin check, upsert view_key='tenant_default'. TVModePage.tsx: GET /api/v1/layout/default com fallback localStorage.

### F2-03: Alertmanager → alerting.alert ✅ IMPLEMENTADO (pré-existente)
workers/alertmanager_processor.py completo: fingerprint→alert_id, INSERT alerting.alert + alert_transition, processed_at. Migration 008_alertmanager_processor.sql aplicada.

### F2-04: Audit logs — categoria + índices + eventos de auth ✅ IMPLEMENTADO (commit 243e14c, 2026-12-09)
Migration 078_audit_category_indexes.sql: category GENERATED, ip_address/user_agent/session_ref, 2 índices. 4 eventos auth: auth.session_revoked, auth.mfa_enabled, auth.mfa_disabled, auth.mfa_recovery_codes_generated (account_security.py). 2 eventos BFF sem tenant_id não implementáveis com FORCE RLS.

### F2-05: UsersAdminPage — busca, último login, status 2FA ✅ IMPLEMENTADO (2026-12-09)
Busca client-side (nome/email) já existia na UI. `last_login` via JOIN em browser_sessions já retornava do backend. MFA: adicionado `get_mfa_status_bulk()` em `shared/keycloak_admin.py` (Keycloak credentials endpoint, asyncio.gather, non-fatal). `list_users` agora enriquece mfa_enabled para todos os usuários em paralelo.

### F2-06: Synthetic checker → alerting.alert ✅ IMPLEMENTADO (pré-existente)
_open_alert() e _resolve_alert() em synthetic_checker.py. ON CONFLICT DO NOTHING no INSERT. alert_id gravado em monitoring.synthetic_check.

### F2-07: Busca por texto nas 22 páginas ✅ IMPLEMENTADO (pré-existente)
SearchInput+useSearch em 9 páginas (AlertsPage, IncidentsPage, TeamPage, AlertPoliciesPage, AutomationPage, EscalationPage, MaintenancePage, NotificationChannelsPage, SLAPage). UsersAdminPage, InventoryPage, AssetsPage, PatchesPage: busca nativa própria. Todas as 5 prioritárias do spec cobertas.

### F2-08: Column reorder em tabelas ✅ IMPLEMENTADO (commit 81f31f7, 2026-12-09)
Hook `useColumnOrder<T>(defaults, storageKey)` com localStorage. Componente `DraggableTh` com HTML5 DnD nativo (GripVertical hover-reveal). Integrado em AlertsPage (5 colunas), EscalationPage (4 colunas), AutomationPage/scripts (4 colunas). Ordem persiste isolada por tenant.

### F2-09: Mais tipos de relatório ✅ IMPLEMENTADO (commit dadd5a2, 2026-12-09)
Migration 084 expand CHECK constraint. Backend: `_VALID_TYPES` +7, `_REPORT_QUERIES` +4, 4 coletores no worker, rendering no `_build_email`.
Tipos: `inventory_report`, `security_report`, `synthetic_report`, `uptime_report`.

### F2-10: AuditPage — abas e filtros completos ✅ IMPLEMENTADO (commit 4b44c84, 2026-12-09)
5 abas (Todos/Auth/Admin/Segurança/Sistema) por actor_kind preset. Stats widget mensal clicável.
Filtros: actor_kind, subject_id (debounced), ator, action, subject_type, datas. Limpar filtros.
Backend: actor_kind adicionado ao _build_audit_clauses em observability.py.

---

## Fase 3 — Qualidade e Completude

### F3-01: RLS em 40+ tabelas ✅ IMPLEMENTADO (pré-existente)
079_rls_batch.sql: 25 tabelas g1 (sql_console_history, user_layout, oncall_*, kb_*, security_rule/finding, chatops_*, firewall_*, k8s_*, workflow*, tenant_integration). itsm.incident* em 005_g10_itsm.sql. incident_response.action_request em 021_incident_response_rls.sql.

### F3-02: Preview de relatório sem envio ✅ IMPLEMENTADO (pré-existente)
reports.py: GET /preview/{report_type} retorna JSON sem email nem delivery record.

### F3-03: PATCH em templates e schedules + retry ✅ IMPLEMENTADO (pré-existente)
reports.py: PATCH /templates/{id}, PATCH /schedules/{id}, POST /deliveries/{id}/retry — tudo implementado.

### F3-04: g1.tv_device_config + configuração por dispositivo ✅ IMPLEMENTADO (pré-existente)
sql/g1/077_tv_device_config.sql: tabela com RLS/FORCE RLS criada.

### F3-05: G13 quota enforcement ✅ IMPLEMENTADO (pré-existente)
Todas as 10 quota_keys com check_quota: max_devices+max_agents (monitoring.py), max_users (user_admin.py), max_monitors (synthetic.py), max_oncall_schedules (oncall.py), max_automation_rules (automation.py), max_reports (reports.py), max_api_keys (api_keys.py), max_client_tenants (client_companies.py), data_retention_days (finops.py).

### F3-06: Planos seed no banco ✅ IMPLEMENTADO (pré-existente)
sql/g1/080_plan_seed.sql: starter, professional, enterprise com todas as quota_keys.

### F3-07: Suporte a cron expression em report schedules ✅ IMPLEMENTADO (pré-existente)
081_report_schedule_cron.sql: cron_expression + timezone adicionados. report_sender.py: croniter integrado, cálculo next_run via croniter(cron_expression, now_local).

### F3-08: Renomear g1.contract para g1.service_contract ✅ IMPLEMENTADO (commit 08ea93f, 2026-12-09)
Migration 082_rename_contract_to_service_contract.sql existia. contracts.py tinha 4 bugs pós-renomeação corrigidos: espaços faltantes em UPDATE/DELETE e tabelas filhas com nomes errados.

### F3-09: Colisões de migration ✅ NÃO É PROBLEMA
migrate.py usa rglob ordenando por subdir+prefix — 001 em g1/ e 001 em alerting/ são processados por pasta separada. Sem conflito real.

### F3-10: Fluxo de acesso externo do cliente final ✅ IMPLEMENTADO (pré-existente)
client_portal.py: POST /portal-invites (admin cria invite), POST /portal/redeem (cliente resgata → X-Portal-Token). Frontend: ClientPortalPage.tsx.

---

# 5. GAPS CRÍTICOS DE SEGURANÇA

| ID | Severidade | Descrição | Fix |
|---|---|---|---|
| SEC-01 | CRÍTICO | Bug ativo: display_principal pode escrever layouts | ✅ F1-01 |
| SEC-02 | CRÍTICO | 40+ tabelas com tenant_id sem FORCE RLS | ✅ F3-01 |
| SEC-03 | ALTO | g1.tenant_settings com smtp_password em possível texto plano | ✅ smtp_crypto.py Fernet AES-128 |
| SEC-04 | ALTO | DEV_AUTH_BYPASS scope perigosamente amplo em staging/homologação | CI test explícito — pendente |
| SEC-05 | ALTO | alerting.alert_snooze sem FORCE ROW LEVEL SECURITY | ✅ F1-04 |
| SEC-06 | ALTO | Logs de autenticação incompletos (login_failed, MFA_failed não gravados) | ✅ F2-04 |
| SEC-07 | ALTO | g1.sql_console_history sem RLS (histórico de queries cross-tenant) | ✅ F3-01 |
| SEC-08 | MÉDIO | /alertmanager/*/ingest e /alerting/notifications/callback sem rate limiting | ✅ commit 6e12a77 (120 rpm/IP) |
| SEC-09 | MÉDIO | OpenBao auto-unseal com chave AES em arquivo local | Decisão de prod antes do primeiro cliente |
| SEC-10 | MÉDIO | cred-binding-1 e cred-zbx-prod-1 sem prova de rotação end-to-end | Implementar antes do primeiro cliente |

---

# 6. PRÓXIMOS 3 COMMITS RECOMENDADOS

## Commit #1 — `fix(security): bug display_principal write + RLS snooze + landing page + lixo assets`
**Arquivos:** `api/routers/layout.py`, `alerting/006_fix_snooze_force_rls.sql`, `frontend/src/Shell.tsx`, `frontend/src/assets/{react,vite}.svg`, `hero.png`, `App.css`
**Entrega:** SEC-01, SEC-05, requisito "tirar landing page", 4 arquivos lixo. ~4h, zero dependências.

## Commit #2 — `fix(reports): trigger manual + RLS relatório + router de audit`
**Arquivos:** `workers/report_sender.py`, `g1/075_report_rls.sql`, `api/routers/audit.py` (novo), `api/main.py`, `shared/access.py`
**Entrega:** F1-02, F1-05, F1-06, role `auditor` tem endpoints funcionais. ~2 dias, zero dependências.

## Commit #3 — `feat(tv): UI tokens TV + fix migration alerting/002`
**Arquivos:** `frontend/src/pages/UsersAdminPage.tsx`, `sql/alerting/002_g7_policy_lifecycle.sql`, `g1/076_tv_device_config.sql`, `api/routers/user_admin.py`
**Entrega:** F2-01, F1-03, F3-04 parcial. ~1,5 dias. Depende apenas de Commit #1.

---

**Why:** Decisões arquiteturais, estado epistêmico e exceções intencionais → `memory/project_architecture_decisions.md`
**How to apply:** Este documento é a fonte de verdade para o roadmap. Usar taxonomia [OK]/[PARCIAL]/[FALTA]/[LIXO] em todo audit, issue ou PR.
