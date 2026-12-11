# G13 — Mapa de Módulos por Persona

**Record #69 — G13 autorizado 2026-11-25 (Mauricio)**  
Estado: **Implementado e comprovado** (scan de código 2026-11-25)

---

## Taxonomia de Personas

| Persona | `org_kind` / `principal.kind` | Descrição |
|---|---|---|
| **JL** | `platform_operator` + `platform_admin_principal` | Dona da plataforma — acesso cross-tenant total |
| **MSP** | `msp` | Empresa que gerencia clientes; vende/opera o serviço |
| **Cliente** | `client` (gerenciado por MSP) | Empresa monitorada com MSP prestando suporte |
| **Auto-gerenciado** | `client` (sem MSP parent) | Empresa que contrata diretamente e opera sozinha |
| **Display/TV** | `display_principal` | Acesso read-only restrito para painéis físicos |

---

## Mapa Completo de Módulos

### Módulos Comercializáveis (Capabilities nos Planos)

| Capability Key | Módulo | JL | MSP | Cliente | Auto | Display | Router |
|---|---|:---:|:---:|:---:|:---:|:---:|---|
| `monitoring` | Monitoramento (Zabbix) | ✓ | ✓ | ✓ | ✓ | ✓ | monitoring.py |
| `alerting` | Alertas e Políticas | ✓ | ✓ | ✓ | ✓ | — | alerting.py |
| `alertmanager_integration` | Integração Alertmanager | ✓ | ✓ | ✓ | ✓ | — | alertmanager_ingest.py |
| `notifications` | Canais de Notificação | ✓ | ✓ | ✓ | ✓ | — | notifications.py |
| `maintenance` | Janelas de Manutenção | ✓ | ✓ | ✓ | ✓ | — | maintenance.py |
| `escalation` | Escalonamento de Alertas | ✓ | ✓ | ✓ | ✓ | — | escalation.py |
| `itsm_incidents` | ITSM — Incidentes | ✓ | ✓ | ✓ | ✓ | — | itsm.py |
| `itsm_changes` | ITSM — Mudanças (RFC) | ✓ | ✓ | ✓ | ✓ | — | changes.py |
| `sla` | SLA | ✓ | ✓ | ✓ | ✓ | — | sla.py |
| `kb` | Base de Conhecimento | ✓ | ✓ | ✓ | ✓ | — | kb.py |
| `helpdesk` | Helpdesk (Tickets de Suporte) | ✓ | ✓ | ✓ | ✓ | — | helpdesk.py |
| `human_ops` | Responsabilidade / ACK | ✓ | ✓ | ✓ | ✓ | — | human_ops.py |
| `oncall` | On-Call / Plantão | ✓ | ✓ | ✓ | ✓ | — | oncall.py |
| `synthetic` | Monitoramento Sintético | ✓ | ✓ | ✓ | ✓ | — | synthetic.py |
| `infra` | Governança de Infraestrutura | ✓ | ✓ | ✓ | ✓ | — | infra.py |
| `config_drift` | Config Drift | ✓ | ✓ | ✓ | ✓ | — | config_drift.py |
| `automation` | Automação (Runbooks) | ✓ | ✓ | ✓ | ✓ | — | automation.py |
| `reports` | Relatórios Agendados | ✓ | ✓ | ✓ | ✓ | — | reports.py |
| `aiops` | AIOps (Análise Inteligente) | ✓ | ✓ | ✓ | ✓ | — | aiops.py |
| `incident_response` | Resposta a Incidentes de App | ✓ | ✓ | ✓ | ✓ | — | incident_response.py |
| `apm` | APM (Performance de API) | ✓ | ✓ | ✓ | ✓ | — | apm.py |
| `executive_dashboard` | Dashboard Executivo | ✓ | ✓ | ✓ | ✓ | — | executive.py |
| `finops` | FinOps (Visibilidade Comercial) | ✓ | ✓ | ✓ | ✓ | — | finops.py |
| `billing` | Cobrança / Faturas | ✓ | ✓ | ✓ | ✓ | — | billing.py |
| `status_page` | Status Page Pública | ✓ | ✓ | ✓ | ✓ | público | status_page.py |
| `noc_stream` | NOC Live Stream (SSE) | ✓ | ✓ | ✓ | ✓ | ✓ | noc_stream.py |
| `branding` | White-label Branding | ✓ | ✓ | ✓ | ✓ | — | branding.py |
| `api_keys` | Chaves de API | ✓ | ✓ | ✓ | ✓ | — | api_keys.py |
| `msp_overview` | Visão Geral MSP (Multi-Tenant) | ✓ | ✓ | — | — | — | msp.py |
| `client_companies` | Empresas Clientes (Agrupamento) | ✓ | ✓ | — | — | — | client_companies.py |
| `client_portal` | Portal do Cliente (Read-only) | — | — | ✓ | — | — | client_portal.py |

### Módulos de Infraestrutura (Sempre Inclusos — Não são Capabilities de Plano)

| Módulo | Motivo | Router |
|---|---|---|
| Gestão de Usuários | Baseline — todo tenant precisa | user_admin.py |
| Gestão de Memberships/Delegações | Baseline | tenant.py |
| Configurações do Tenant | Baseline | tenant_settings.py |
| Feature Flags | Baseline | feature_flags.py |
| Layout Personalizado | UX — sempre disponível | layout.py |
| Segurança da Conta (MFA/TOTP) | Segurança — sempre disponível | account_security.py |
| Onboarding Self-Service | Único — bootstrap | onboarding.py |
| Push Notifications (VAPID) | Infra de notificação | push.py |
| Bug Reports (Feedback) | Interno | bugreport.py |
| Sessão / Autenticação | Infra | authority.py |
| Observabilidade Interna | Infra analítica | observability.py |

### Módulos Exclusivos JL (Não Comercializáveis)

| Módulo | Router |
|---|---|
| Administração de Plataforma (orgs, tenants, planos, contratos) | platform.py |
| Operações Assíncronas (Outbox interno) | async_ops.py |
| Classificação de Release | release.py |

---

## Quotas Canônicas Sugeridas

| quota_key | Descrição | -1 = ilimitado |
|---|---|---|
| `max_devices` | Máximo de dispositivos monitorados | Sim |
| `max_users` | Máximo de usuários no tenant | Sim |
| `max_agents` | Máximo de agentes Zabbix | Sim |
| `max_monitors` | Máximo de checks sintéticos | Sim |
| `max_oncall_schedules` | Máximo de rotações de plantão | Sim |
| `max_automation_rules` | Máximo de regras de automação | Sim |
| `max_reports` | Máximo de relatórios agendados | Sim |
| `max_api_keys` | Máximo de chaves de API | Sim |
| `data_retention_days` | Retenção de dados (dias) | Sim |
| `max_client_tenants` | (MSP) Máximo de tenants clientes gerenciados | Sim |

---

## Sugestão de Planos Iniciais

| Plano | Capabilities Incluídas | Quotas Notáveis |
|---|---|---|
| **Starter** | monitoring, alerting, notifications, maintenance, noc_stream | max_devices=50, max_users=5 |
| **Professional** | + alertmanager, itsm_incidents, itsm_changes, sla, escalation, kb, helpdesk, oncall, synthetic, reports, finops, billing, status_page, human_ops | max_devices=500, max_users=20 |
| **Enterprise** | + automation, aiops, incident_response, apm, executive_dashboard, config_drift, infra, branding, api_keys | ilimitado |
| **MSP** | Professional + msp_overview, client_companies | max_client_tenants=50 |
| **MSP Enterprise** | Enterprise + msp_overview, client_companies | ilimitado |

---

## Notas de Implementação

- **Phase 1 (concluído)**: tabelas `g1.plans`, `g1.plan_capabilities`, `g1.plan_quotas` + 10 endpoints `/platform/plans/*` + UI na aba "Planos" do PlatformAdminPage
- **Phase 2 (este documento)**: mapa formal de módulos e capability keys canônicas
- **Phase 3 (pendente)**: enforcement de quota nas rotas de criação (monitoring, user_admin, etc.) + notificação tripla (JL + responsável + cliente) ao exceder limite
- **Migration pendente**: `sql/g1/044_g13_plan_catalog.sql` — aplicar quando Docker estiver no ar

---

*Gerado por scan de código em 2026-11-25. Verificar `memory/project_architecture_decisions.md` antes de qualquer alteração de scope.*
