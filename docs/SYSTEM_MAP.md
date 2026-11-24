# Argos — Mapa Vivo do Sistema
_Estado: 2026-11-23 | Taxonomia: 6 estados epistêmicos | Princípio: prefiro expor 10 pendências reais a parecer completo com 12 suposições_

---

## 1. O que é o Sistema

**Argos** é uma plataforma de gestão inteligente de operações de TI multiempresa, com isolamento, rastreabilidade e governança de ponta a ponta.

**Propósito comprovado** [Implementado e comprovado]: gerenciar a identidade de tenants, monitorar fontes de infraestrutura, criar e escalar alertas operacionais, gerenciar incidentes e mudanças, despachar notificações, executar automações, e gerar análises via AIOps — tudo dentro de uma hierarquia de personas JL → MSP → Cliente → Auto-gerenciado.

**Diferencial pretendido** [Proposto — não comprovado]: cada domínio tem responsabilidade explícita e não pode assumir autoridade de outro. A separação de autoridades é descrita na arquitetura, mas não foi verificada formalmente por testes de cruzamento de fronteira entre domínios. O único invariante ativamente comprovado por código é: AIOps nunca cria nem resolve Alertas.

**O que está comprovado**: 7 domínios com código legível e routers funcionais. Fundação de identidade operacional. RLS parcial na maioria dos domínios. Dois arquivos de teste em ITSM, um em Alerting, um em Notification — cobertura concentrada no núcleo.

**O que é aspiracional**: isolamento seguro sem RLS no schema g1; prova formal da separação de autoridades entre domínios; matriz completa de 12 personas testada end-to-end.

---

## 2. Arquitetura de Domínios

| Domínio | Chave | Autoridade | Estado Geral | Routers | Endpoints | Nota |
|---|---|---|---|---|---|---|
| Identity & Authorization | g1 | Identidade, tenant, autorização | [Implementado e comprovado] — 6/7 routers | 6 de 7 | 29 | platform_admin.py ausente; schema g1 sem RLS (exceção arquitetural) |
| Monitoring | monitoring | Evidências de provedores | [Implementado e comprovado] | 4 de 5 | 61 | alertmanager.py ausente; tabelas novas (024, 025) fora da cobertura RLS de 009 |
| Alerting | alerting | Ciclo de vida dos alertas | [Implementado e comprovado] | 1 | 9 | Queries sem defense-in-depth de tenant_id; FORCE RLS ausente em snooze e escalação |
| ITSM | itsm | Incidentes e mudanças | [Implementado e comprovado] — com gaps críticos | 1 | 9 | 3 funções SQL ausentes causam runtime error em produção |
| Notification | notification | Dispatch de notificações | [Implementado e comprovado] | 2 | 14 | IDOR em list e detail; FORCE RLS ausente em destination_config |
| HumanOps & AIOps | humanops_aiops | Responsabilidades humanas; análise | [Implementado e comprovado] — sem testes | 3 | 14 | executive.py com fallback dev hardcoded; analysis_run sem RLS |
| Automation, BFF & Support | automation_support | Automação, APM, SLA, manutenção | [Implementado e comprovado] — SQL não rastreável | 4 de 5 | 22 | knowledge_base.py ausente; migrations SQL não encontradas; nenhum teste |

---

## 3. Modelo de Segurança — Cobertura RLS

### Schema: `audit`

| Tabela | ENABLE RLS | FORCE RLS | Defense-in-depth | Estado |
|---|---|---|---|---|
| audit.audit_event | Sim | Sim | Append-only (REVOKE UPDATE/DELETE) | [Implementado e comprovado] |

### Schema: `g1` — Exceção Arquitetural

> **Nota**: Nenhuma tabela do schema g1 possui ENABLE nem FORCE ROW LEVEL SECURITY. Confirmado por grep em todos os 43 arquivos SQL de sql/g1/. O isolamento depende inteiramente de tenant-scoped DB connections. Esta é uma **exceção arquitetural pendente de prova formal** (ver Seção 7).

| Tabela | ENABLE RLS | FORCE RLS | Mitigação declarada | Estado |
|---|---|---|---|---|
| g1.tenants | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.principals | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.tenant_memberships | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.browser_sessions | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.oidc_pending_states | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.webhook_delivery | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.organizations | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.organization_relationships | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.delegated_grants | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.tenant_roles | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.display_tokens | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.commercial_accounts | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.contracts | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.entitlements | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.usage_meters | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.lgpd_deletion_requests | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.feature_flag | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.tenant_settings | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.change_request | Não | Não | tenant-scoped connection (comentário SQL explícito) | [Não confirmado como seguro] |
| g1.change_task | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.change_approval | Não | Não | tenant-scoped connection | [Não confirmado como seguro] |
| g1.push_subscription | Não | Não | WHERE principal_id = %s nas queries | [Não confirmado como seguro] |

### Schema: `monitoring`

> **Nota**: 009_tenant_rls.sql aplica ENABLE + FORCE RLS para 26 tabelas explicitamente via DO block. Tabelas criadas por migrations posteriores (024, 025) **não são cobertas retroativamente**.

| Tabela | ENABLE RLS | FORCE RLS | Defense-in-depth | Estado |
|---|---|---|---|---|
| monitoring.monitoring_source | Sim (via 009) | Sim (via 009) | tenant_id obrigatório + db_tenant_connection | [Implementado e comprovado] |
| monitoring.monitoring_source_generation | Sim (via 009) | Sim (via 009) | tenant_id obrigatório | [Implementado e comprovado] |
| monitoring.monitoring_sync_operation | Sim (via 009) | Sim (via 009) | tenant_id obrigatório | [Implementado e comprovado] |
| monitoring.monitoring_source_create_idempotency | Sim (via 009) | Sim (via 009) | tenant_id obrigatório | [Implementado e comprovado] |
| monitoring.monitoring_source_validation_evidence | Sim (via 009) | Sim (via 009) | tenant_id obrigatório | [Implementado e comprovado] |
| monitoring.synthetic_check | **Não** | **Não** | Nenhuma | **Gap crítico** [Implementado e comprovado] |
| monitoring.synthetic_result | **Não** | **Não** | Nenhuma | **Gap crítico** [Implementado e comprovado] |
| monitoring.config_baseline | **Não** | **Não** | Nenhuma | **Gap crítico** [Implementado e comprovado] |
| monitoring.config_drift_event | **Não** | **Não** | Nenhuma | **Gap crítico** [Implementado e comprovado] |

### Schema: `alerting`

| Tabela | ENABLE RLS | FORCE RLS | Defense-in-depth | Estado |
|---|---|---|---|---|
| alerting.alert | Sim | Sim | Sem AND tenant_id nas queries do router | [Implementado e comprovado] — sem defense-in-depth |
| alerting.alert_transition | Sim | Sim | Append-only (REVOKE UPDATE/DELETE) | [Implementado e comprovado] |
| alerting.alert_policy | Sim | Sim | — | [Implementado e comprovado] |
| alerting.alert_policy_version | Sim | Sim | — | [Implementado e comprovado] |
| alerting.alert_policy_effective_version | Sim | Sim | — | [Implementado e comprovado] |
| alerting.alert_decision | Sim | Sim | — | [Implementado e comprovado] |
| alerting.alert_snooze | Sim | **Não** | Superuser e table owner bypassam RLS | Gap: FORCE ausente [Implementado e comprovado] |
| alerting.escalation_policy | Sim | **Não** | — | Gap: FORCE ausente [Implementado e comprovado] |
| alerting.escalation_step | Sim | **Não** | — | Gap: FORCE ausente [Implementado e comprovado] |
| alerting.alert_escalation | Sim | **Não** | — | Gap: FORCE ausente [Implementado e comprovado] |

### Schema: `itsm`

| Tabela | ENABLE RLS | FORCE RLS | Defense-in-depth | Estado |
|---|---|---|---|---|
| itsm.incident | Sim | Sim | set_config('jlmirror.tenant_id') em cada SECURITY DEFINER fn | [Implementado e comprovado] |
| itsm.incident_transition | Sim | Sim | Imutável (trigger bloqueia UPDATE/DELETE) | [Implementado e comprovado] |
| itsm.incident_assignment | Sim | Sim | — | [Implementado e comprovado] |
| itsm.incident_comment | Sim | Sim | Imutável | [Implementado e comprovado] |
| itsm.incident_provider_link | Sim | Sim | Imutável | [Implementado e comprovado] |
| itsm.incident_sync_outbox | Sim | Sim | — | [Implementado e comprovado] |

### Schema: `notification`

| Tabela | ENABLE RLS | FORCE RLS | Defense-in-depth | Estado |
|---|---|---|---|---|
| notification.notification_intent | Sim | Sim | Sem AND tenant_id nas queries do router (IDOR) | [Implementado e comprovado] — sem defense-in-depth |
| notification.notification_attempt | Sim | Sim | Sem filtro tenant_id nas sub-queries | [Implementado e comprovado] — sem defense-in-depth |
| notification.notification_provider_evidence | Sim | Sim | Sem filtro tenant_id nas sub-queries | [Implementado e comprovado] — sem defense-in-depth |
| notification.notification_dispatch_outbox | Sim | Sim | Sem filtro tenant_id nas sub-queries | [Implementado e comprovado] — sem defense-in-depth |
| notification.notification_callback_inbox | Sim | Sim | — | [Implementado e comprovado] |
| notification.notification_projection | Sim | Sim | Sem filtro tenant_id nas sub-queries | [Implementado e comprovado] — sem defense-in-depth |
| notification.provider_ref_binding | **Não** | **Não** | Routing index global — intencional, documentado no SQL | [Documentado como exceção intencional] |
| notification.notification_destination_config | Sim | **Não** | — | Gap: FORCE ausente [Implementado e comprovado] |

### Schema: `aiops`

| Tabela | ENABLE RLS | FORCE RLS | Defense-in-depth | Estado |
|---|---|---|---|---|
| aiops.finding | Sim | Sim | Policy: jlmirror.tenant_id session variable | [Implementado e comprovado] |
| aiops.analysis_run | **Não** | **Não** | Nenhuma | **Gap** [Implementado e comprovado] |

### Schema: `automation` / `apm` / `sla` (Automation & Support)

| Tabela | ENABLE RLS | FORCE RLS | Estado |
|---|---|---|---|
| automation_script, automation_run, automation_schedule, automation_credential, apm_request_log, sla_policy, sla_alert_tracker, sla_breach | Não verificável | Não verificável | **[Não confirmado]** — migrations SQL não encontradas em sql/automation/ |

---

## 4. Hierarquia de Personas

### Os 4 Níveis

```
JL (MSP próprio)
  └── MSP gerenciado (cliente de JL que revende)
        └── Cliente do MSP (empresa gerenciada pelo MSP)
              └── Auto-gerenciado (empresa que usa Argos diretamente)
```

**Fundação de identidade e autorização** [Implementado e comprovado]:
- `g1.principals` — identidades
- `g1.tenants` — workspaces
- `g1.tenant_memberships` — vinculação principal ↔ tenant
- `g1.organizations` + `g1.organization_relationships` + `g1.delegated_grants` — hierarquia MSP ↔ cliente
- `effective_permissions()` — função SQL que calcula permissões efetivas por principal + tenant

**Matriz completa de 12 personas testada** [Não confirmado]: a fundação existe, mas não há evidência de testes que percorram os 12 perfis (JL-admin, JL-operator, MSP-admin, MSP-operator, MSP-read-only, cliente-admin, cliente-operator, cliente-read-only, auto-admin, auto-operator, auto-read-only, platform_admin_principal) em fluxos reais.

### Gaps Conhecidos

- `platform_admin.py` ausente em `api/routers/` — rotas de administração de plataforma não encontradas [Não confirmado]
- `tenant_settings._tenant_ctx()` verifica `ctx.get('role')` contra strings hardcoded `('admin', 'platform_admin_principal')` em vez de chamar `effective_permissions()` — resulta em 403 para qualquer principal com role válida diferente dessas strings exatas [Implementado e comprovado como bug]
- `msp._actor()` tem fallback para string `'dev-operator'` quando `principal_id` está ausente — pode permitir acesso não autenticado em MSP overview em produção se middleware falhar [Implementado e comprovado como risco]
- `executive.py` tem fallback hardcoded `tenant_id='dev-tenant'` quando contexto é None — deve ser removido antes de produção [Implementado e comprovado como risco]
- `apm.py` tem fallback `'dev-tenant'` em `_get_context` — mesmo padrão de risco [Implementado e comprovado como risco]

---

## 5. Estado por Domínio

---

### 5.1 Identity & Authorization (g1)

**Propósito**: Autoridade de identidade da plataforma — identidade, tenant, autorização, memberships, permissões efetivas, feature flags, audit trail.

**Estado geral**: [Implementado e comprovado] — 6 de 7 routers encontrados e legíveis.

**Routers**: `tenant.py`, `account_security.py`, `msp.py`, `feature_flags.py`, `tenant_settings.py`, `onboarding.py` | **Ausente**: `platform_admin.py`

**Endpoints**: 29

**Destaques de endpoints**:
- `GET /api/v1/tenant/members` — lista membros do tenant
- `POST /api/v1/tenant/members` — adiciona membro com role; suporta `custom:<name>`
- `GET /api/v1/tenant/permissions` — retorna catálogo + `effective_permissions()` do caller
- `POST /api/v1/msp/clients` — MSP self-onboarding: cria org cliente + tenant + delegated grant
- `POST /api/v1/account/mfa/verify` — verifica TOTP; `body.secret` aceito do cliente (flaw)
- `POST /api/v1/account/lgpd/deletion-request` — cria solicitação LGPD
- `POST /api/v1/onboarding/register` — cria primeiro workspace para principal sem tenant

**Auth check** [Implementado e comprovado]: Middleware-injected context (`request.state.jlmirror_context`). Nenhum `Depends(verify_access_token)` por rota. Cada router tem helper local (`_ctx()`, `_tenant_ctx()`). `tenant_settings._tenant_ctx()` verifica `ctx.get('role')` contra strings hardcoded em vez de `effective_permissions()` — bug que causa 403 para roles válidas que não sejam exatamente `'admin'` ou `'platform_admin_principal'`.

**Tenant binding** [Implementado e comprovado]: `tenant_id` extraído de `request.state.jlmirror_context['tenant_id']` injetado pelo middleware. `onboarding.py` é exceção — não requer `tenant_id`, apenas principal autenticado.

**Estado SQL**: Schema g1 sem RLS em nenhuma tabela. Isolamento depende de tenant-scoped DB connections. `audit.audit_event` tem ENABLE + FORCE RLS (schema `audit`, não `g1`). Ver Seção 7.

**Cobertura de testes**: [Crítico] — 1 de 6 arquivos esperados. `test_platform_admin.py` existe (integração, pula sem DB). `test_auth.py`, `test_msp.py`, `test_account_security.py`, `test_tenant.py`, `test_onboarding.py` ausentes.

**Gaps**:
1. `platform_admin.py` ausente — rotas de administração de plataforma [Não confirmado]
2. Nenhuma tabela g1.* com RLS — exceção arquitetural pendente de prova [ver Seção 7]
3. `POST /mfa/verify`: `body.secret` (segredo TOTP) aceito do cliente — segredo deveria permanecer server-side entre setup e verify [Implementado e comprovado como flaw]
4. `tenant_settings._tenant_ctx()`: hardcoded role check em vez de `effective_permissions()` — 403 para roles válidas [Implementado e comprovado como bug]
5. `msp._actor()`: fallback para `'dev-operator'` quando `principal_id` ausente — risco de acesso não autenticado em produção [Implementado e comprovado como risco]
6. 5 de 6 arquivos de teste ausentes

**Invariantes** [Implementado e comprovado]:
- Browser nunca carrega credencial de longa duração — handle opaco como SHA-256 digest
- External IdP `sub` nunca vira `principal_id` — vinculado como `idp_subject_ref` externo
- Revogação é durável — estado `retired/revoked/suspended` verificado em cada resolução
- `audit.audit_event` é append-only — REVOKE UPDATE, DELETE para app e worker roles
- Delegated grants são narrowing authority — MSP opera tenant cliente sem ser membro falso
- `platform_admin_principal` é privilegiado e atribuível — nunca wildcard implícito

---

### 5.2 Monitoring

**Propósito**: Autoridade sobre evidências — coleta e normalização de evidências dos provedores (Zabbix, alertmanager, synthetic, config drift).

**Estado geral**: [Implementado e comprovado] — 4 de 5 routers.

**Routers**: `monitoring.py`, `infra.py`, `synthetic.py`, `config_drift.py` | **Ausente**: `alertmanager.py`

**Endpoints**: 61

**Destaques de endpoints**:
- `POST /api/v1/monitoring/sources` — cria fonte Zabbix durável, enfileira worker op
- `GET /api/v1/monitoring/sources/{source_id}/health` — projeção G5 com `problem_refs`
- `POST /api/v1/monitoring/sources/plan` — planeja criação em memória (**`tenant_id` do body, sem verificação de BFF**)
- `POST /api/v1/monitoring/health/derive` — deriva saúde de evidências (**`tenant_id` do body, sem verificação de BFF**)
- `POST /api/v1/synthetic/checks/{check_id}/run` — execução imediata com SSRF guard
- `POST /api/v1/drift/scan` — compara baselines contra `metric_current_state`
- `POST /api/v1/monitoring/outbox/{record_id}/redrive` — operador DLQ redrive com audit event

**Auth check** [Implementado e comprovado]: Helpers inline por rota — sem `Depends()` global. `monitoring.py` e `synthetic.py` usam `_authoritative_tenant()` (BFF wins; body fallback). `infra.py` e `config_drift.py` usam `_require_tenant()` (BFF only, sem fallback). `POST /sources/plan` e `POST /health/derive` aceitam `tenant_id` do body **sem nenhuma verificação de authority**, mesmo em produção.

**Tenant binding** [Implementado e comprovado]: `request.state.jlmirror_context.tenant_id` em produção (maioria). `/sources/plan` e `/health/derive` ligam `tenant_id` exclusivamente do body — inconsistência confirmada.

**Estado SQL** [Implementado e comprovado]: `009_tenant_rls.sql` cobre 26 tabelas core com ENABLE + FORCE RLS. Tabelas criadas após 009 (synthetic_check, synthetic_result, config_baseline, config_drift_event) não são cobertas retroativamente. `025_config_drift.sql` sem BEGIN/COMMIT — risco de estado parcial sem rollback.

**Cobertura de testes**: [Não confirmado] — zero arquivos de teste para o domínio inteiro (61 endpoints, 0 testes).

**Gaps**:
1. [Crítico] `synthetic_check` e `synthetic_result` sem RLS — exposição cross-tenant
2. [Crítico] `config_baseline` e `config_drift_event` sem RLS — exposição cross-tenant
3. [Crítico] `/sources/plan` e `/health/derive` aceitam `tenant_id` do body sem verificar BFF context, mesmo em produção
4. [Alto] `025_config_drift.sql` sem `BEGIN/COMMIT` — risco de migration incompleta sem rollback
5. [Alto] Zero testes para 61 endpoints
6. [Médio] `infra.py` usa `g1.cert_tracker` e `g1.infra_asset` — cobertura RLS depende de migration separada não verificada
7. [Médio] Tabelas criadas após `009` não são retroativamente cobertas

**Invariantes** [Implementado e comprovado]:
- `tenant_id` obrigatório em todas as tabelas; queries filtram `WHERE tenant_id = %s`
- `jlmirror_worker` tem `BYPASSRLS` — workers operam cross-tenant por design
- BFF signed context é autoridade de tenant para endpoints com `_authoritative_tenant()` ou `_require_tenant()`
- `db_tenant_connection(tenant_id)` em todos os endpoints persistentes — garante `SET LOCAL jlmirror.tenant_id`
- API token nunca logado nem persiste no banco — escrito apenas em CREDENTIALS_DIR e OpenBao
- FORCE RLS em 26 tabelas core força `jlmirror.tenant_id` configurado na sessão

---

### 5.3 Alerting

**Propósito**: Autoridade sobre alertas operacionais — criação, transição, escalação, acknowledge.

**Estado geral**: [Implementado e comprovado]

**Router**: `alerting.py`

**Endpoints**: 9

**Destaques de endpoints**:
- `GET /api/v1/alerting/policies` — lista versões de policy com estado efetivo
- `POST /api/v1/alerting/policies` — cria versão imutável de policy
- `POST /api/v1/alerting/policies/{policy_id}/effective` — seleciona versão efetiva ou desabilita
- `GET /api/v1/alerting/alerts` — lista alertas com filtros (sem `AND tenant_id` explícito)
- `GET /api/v1/alerting/alerts/{alert_id}` — detalhe com histórico de transições
- `GET /api/v1/alerting/inbox` — G6 transport receipts (não alertas)
- `POST /api/v1/alerting/alerts/{alert_id}/snooze` — G21 via SET LOCAL ROLE invoker
- `POST /api/v1/alerting/alerts/{alert_id}/unsnooze` — cancela snooze ativo
- `POST /api/v1/alerting/alerts/{alert_id}/acknowledge` — merge em `source_evidence_summary` JSONB

**Auth check** [Implementado e comprovado]: `_authoritative_tenant()` importado de `api.routers.monitoring`. Sem `Depends(verify_access_token)` ou `effective_permissions()` explícito por rota. Sem enforcement de escopos `alerting:read` / `alerting:operate` — documentado no docstring mas não aplicado.

**Tenant binding** [Implementado e comprovado]: `_authoritative_tenant()` lê `request.state.jlmirror_context`. Query param `tenant_id` aceito como fallback. NOT bound do request body. Para snooze/unsnooze/acknowledge, actor resolvido de `request.state` ou header `X-Principal-Id`.

**Estado SQL**: `alerting.alert` e `alerting.alert_transition` têm ENABLE + FORCE RLS (002, substituindo 001). `alert_snooze` tem ENABLE sem FORCE (003). Tabelas de escalação têm ENABLE sem FORCE (004). `001_alert_core.sql` é superseded — `002` dropa e recria com schema G7 canônico. Ordering das migrations é load-bearing.

**Cobertura de testes**: [Implementado e comprovado] — `test_alerting.py` existe; usa psycopg direct com fixture `_seed_monitoring`; cobre G7 alert policy lifecycle.

**Gaps**:
1. IDOR — `GET /alerts`, `GET /alerts/{alert_id}`, acknowledge e inbox sem `AND tenant_id = %s` nas queries; defesa única é o RLS
2. `alert_snooze` (003): FORCE RLS ausente — superuser e table owner bypassam
3. `escalation_policy`, `escalation_step`, `alert_escalation` (004): FORCE RLS ausente
4. Sem enforcement de escopos de permissão por rota
5. `001_alert_core.sql` droppado por `002` — ordering de migrations é crítico

**Invariantes** [Implementado e comprovado]:
- `alerting.alert` e `alerting.alert_transition` (002): ENABLE + FORCE RLS
- `alerting.alert_policy`, `alert_policy_version`, `alert_policy_effective_version`, `alert_decision` (002): ENABLE + FORCE RLS
- `alert_transition` é append-only — REVOKE UPDATE, DELETE
- Snooze e escalação via SET LOCAL ROLE invoker pattern (SECURITY DEFINER functions)
- Um alerta ativo por `(policy, source_kind, source_subject_id)` — partial unique index
- Acknowledge merge em `source_evidence_summary` JSONB; não altera `lifecycle_state`
- G23 (escalação) é SQL-only via SECURITY DEFINER — não exposto via HTTP router

---

### 5.4 ITSM

**Propósito**: Autoridade sobre registros de incidente — incidentes, mudanças, problemas, ciclo de vida e rastreabilidade.

**Estado geral**: [Implementado e comprovado] — núcleo de incidentes totalmente implementado. Gap crítico: 3 funções SQL ausentes causam runtime error.

**Router**: `itsm.py`

**Endpoints**: 9

**Destaques de endpoints**:
- `POST /api/v1/alerting/alerts/{alert_id}/incidents` — cria incidente vinculado; idempotente por `logical_action_id`
- `GET /api/v1/alerting/incidents` — lista incidentes (**chama `g10_list_incidents` — FUNÇÃO AUSENTE NO SQL**)
- `POST /api/v1/alerting/incidents/{incident_id}/transition` — transição de estado com `authority_snapshot`
- `POST /api/v1/alerting/incidents/{incident_id}/time-entries` — registra tempo (**chama `g10_log_time` — FUNÇÃO AUSENTE NO SQL**)
- `GET /api/v1/alerting/incidents/{incident_id}` — detalhe completo com transições, atribuições, comentários, sync status

**Auth check** [Implementado e comprovado]: `_authoritative_tenant()` importado de `api.routers.monitoring`. Sem `Depends(verify_access_token)` ou `effective_permissions()` explícito.

**Tenant binding** [Implementado e comprovado]: `_authoritative_tenant()` lê `request.state.jlmirror_context.tenant_id`. Dentro do SQL, todas as SECURITY DEFINER functions chamam `set_config('jlmirror.tenant_id', p_tenant_id, true)` antes de qualquer acesso.

**Estado SQL**: `005_g10_itsm.sql` em `sql/z_integration/` — migration monolítica com schema + tabelas + funções + RLS + grants + bloco de verificação de invariantes. Todas as 6 tabelas `itsm.*` têm ENABLE + FORCE RLS. `g1.change_request/task/approval` em `015_g30_itsm_changes.sql` sem RLS. `006_g10_itsm_invokers.sql` sem RLS (apenas invokers). Diretório `sql/itsm/` não existe — migrations em `sql/z_integration/` e `sql/g1/`.

**Cobertura de testes**: [Implementado e comprovado] — `test_itsm.py` (integração do router) e `test_itsm_adapter_unit.py` (unitários do adaptador).

**Gaps**:
1. [Crítico] `g10_list_incidents` chamada em `itsm.py:109` mas ausente do SQL — `GET /incidents` falha em runtime
2. [Crítico] `g10_log_time` chamada em `itsm.py:199` mas ausente do SQL — `POST /time-entries` falha em runtime
3. [Crítico] `g10_list_time_entries` chamada em `itsm.py:209` mas ausente do SQL — `GET /time-entries` falha em runtime
4. `g1.change_request/task/approval` sem RLS — isolamento depende exclusivamente de conexão tenant-scoped
5. `fixture-neutral@1` hardcoded como `adapter_instance_ref` — placeholder; adaptador ITSM definitivo para produção não decidido [Decidido, mas não implementado — awaiting Dívida #6]
6. Diretório `sql/itsm/` não existe — migrations dispersas sem namespace dedicado

**Invariantes** [Implementado e comprovado]:
- Todas as 6 tabelas `itsm.*` com ENABLE + FORCE RLS — sem exceção
- Nenhum acesso direto a `itsm.*` pelo app role — todas mutações via SECURITY DEFINER functions
- Toda operação de escrita carrega `authority_snapshot` JSONB validado por `g10_validate_authority()`
- Idempotência por `logical_action_id` com `content_hash`
- `incident_transition`, `incident_comment`, `incident_provider_link` imutáveis — trigger `g10_reject_immutable_mutation()`
- Separação de invokers: `jlmirror_g10_itsm_app_invoker` vs `jlmirror_g10_itsm_worker_invoker` — NOINHERIT, SET LOCAL ROLE obrigatório
- Bloco `DO $$ ... $$` ao final da migration valida todas as funções, owners, SECURITY DEFINER e ACLs — funciona como teste de deploy

---

### 5.5 Notification

**Propósito**: Autoridade sobre dispatch de notificações — intenção e tentativas (email, push, webhook).

**Estado geral**: [Implementado e comprovado]

**Routers**: `notifications.py`, `push.py`

**Endpoints**: 14

**Destaques de endpoints**:
- `POST /api/v1/alerting/alerts/{alert_id}/notifications` — cria intent + enfileira dispatch; chama `effective_permissions()`
- `GET /api/v1/alerting/notifications` — lista; **IDOR confirmado: query sem `WHERE tenant_id`**
- `GET /api/v1/alerting/notifications/{intent_id}` — detalhe; **IDOR confirmado: 5 sub-queries sem filtro `tenant_id`**
- `POST /api/v1/alerting/notifications/callback` — callback externo HMAC-SHA256, sem JWT, replay-window 600s
- `GET/POST/DELETE /api/v1/alerting/notification-channels` — CRUD de destinos via SECURITY DEFINER
- `POST /api/v1/push/subscribe` — registra `push_subscription` (user-scoped)
- `GET /api/v1/push/latest` — service worker fetches após trigger push
- `POST /api/v1/push/send-test` — dispara push de teste

**Auth check** [Implementado e comprovado — mixed]: `notifications.py` usa `_authoritative_tenant()` + `effective_permissions()` apenas em `create_intent`. `push.py` usa `_ctx(request)` que rejeita 401 se `jlmirror_context` ausente. Callback endpoint usa apenas HMAC-SHA256, sem JWT. Sem `Depends(verify_access_token)` global.

**Tenant binding** [Implementado e comprovado — mixed]: `_authoritative_tenant()` em `notifications.py`. `push.py` sem tenant binding — user-scoped via `principal_id`. Callback deriva tenant de `provider_ref_binding` (routing index), nunca do payload.

**Estado SQL**: 6 tabelas core (`004_g9_notification.sql`) com ENABLE + FORCE RLS. `notification_destination_config` (`012_g22_email_notification.sql`) com ENABLE sem FORCE. `provider_ref_binding` (`007_g9_callback_binding.sql`) sem RLS — intencional, documentado. `g1.push_subscription` sem RLS — user-scoped por design. Diretório `sql/notification/` não existe — migrations em `sql/z_integration/` e `sql/g1/`.

**Cobertura de testes**: [Implementado e comprovado] — `test_notifications.py` com 9 testes: retry scheduling, retry exhaustion + fallback flag, evidence dedup + monotonic projection, out-of-order evidence, `provider_ref_binding` routing, replay window, unknown vs failed distinction, `channel_class` CHECK violation, `dispatch_identity` dedup. `test_push.py` ausente.

**Gaps**:
1. [Crítico] IDOR confirmado — `GET /notifications`: query em `notification_intent` sem `WHERE tenant_id`
2. [Crítico] IDOR confirmado — `GET /notifications/{intent_id}`: 5 sub-queries sem filtro `tenant_id`
3. `notification_destination_config`: ENABLE RLS mas não FORCE — superuser bypassa
4. `provider_ref_binding` sem RLS — intencional mas não documentado como risco aceito no migration file
5. `g1.push_subscription` sem RLS — isolamento depende de `WHERE principal_id = %s` nas queries
6. `test_push.py` ausente — zero cobertura de endpoints push
7. `notification_channels/{dest_id}/test` suporta apenas `slack@1` — retorna 422 para `email_smtp@1` e `whatsapp_business@1` sem sinalização na spec

**Invariantes** [Implementado e comprovado]:
- 6 tabelas core (`notification_intent`, `attempt`, `provider_evidence`, `dispatch_outbox`, `callback_inbox`, `projection`): ENABLE + FORCE RLS
- `provider_ref_binding` deliberadamente sem RLS — comentário SQL explica routing index global
- HMAC-SHA256 sobre raw body com `hmac.compare_digest()` timing-safe; replay window configurável; timestamp futuro além da janela rejeitado
- `create_intent` grava `authority_snapshot` imutável com quem criou e com quais permissões
- `logical_action_id` garante idempotência em `create_intent`
- `g22_add_destination` e `g22_delete_destination`: SECURITY DEFINER com `search_path` fixo
- Callback falha fechado fora de desenvolvimento: `NOTIFICATION_CALLBACK_SECRET` ausente ou igual a `'dev-callback-secret'` retorna 503 em produção

---

### 5.6 HumanOps & AIOps

**Propósito**: HumanOps — responsabilidades humanas, oncall. AIOps — análise, anomalias, previsões. Invariante permanente: AIOps NUNCA cria ou resolve Alertas.

**Estado geral**: [Implementado e comprovado] — routers existem e foram lidos. Zero testes.

**Routers**: `oncall.py`, `aiops.py`, `executive.py`

**Endpoints**: 14

**Destaques de endpoints**:
- `GET /api/v1/oncall/schedules` — lista schedules do tenant
- `POST /api/v1/oncall/schedules/{id}/shifts` — cria turno
- `GET /api/v1/oncall/current` — quem está on-call agora em todos schedules habilitados
- `GET /api/v1/aiops/anomalies` — detecção Z-score sobre `metric_observation`
- `GET /api/v1/aiops/predictions` — regressão linear PostgreSQL (`regr_slope/intercept/r2`)
- `GET /api/v1/aiops/capacity` — histórico 30d + forecast 30/60/90 dias
- `POST /api/v1/aiops/findings/{id}/dismiss` — única ação de escrita em findings (não resolve Alert)
- `GET /api/v1/executive/overview` — KPIs agregados (alerts, incidents, changes, sources, SLA breaches)

**Auth check** [Implementado e comprovado — mixed]: `oncall.py` usa `_authoritative_tenant()`. `aiops.py` usa `_get_context()` com 401 se ausente. `executive.py` usa `_get_context()` mas tem fallback hardcoded `tenant_id='dev-tenant'` quando `ctx` é None — risco em produção.

**Tenant binding** [Implementado e comprovado]: `aiops.py` e `executive.py` extraem `tenant_id` de `request.state.jlmirror_context['tenant_id']`. `oncall.py` usa `_authoritative_tenant()` com fallback para query param. `executive.py` usa `db_connection()` global (não `db_tenant_connection`) com branch `is_platform_admin` para queries cross-tenant.

**Estado SQL**: `aiops.finding` tem ENABLE + FORCE RLS (`001_g12_aiops_core.sql`). `aiops.analysis_run` não tem RLS. `002_g12_aiops_enrich.sql` sem RLS. `g1.oncall_schedule` e `g1.oncall_shift` usados por `oncall.py` — migrations não encontradas em `sql/aiops/`.

**Cobertura de testes**: [Não confirmado] — zero arquivos de teste para oncall, aiops e executive.

**Gaps**:
1. `aiops.analysis_run` sem RLS — qualquer role com acesso ao schema `aiops` pode ler runs de outros tenants
2. `executive.py`: fallback dev hardcoded `tenant_id='dev-tenant'` quando context é None — deve ser removido antes de produção
3. Zero arquivos de teste para todos os 3 routers
4. `oncall.py` usa `g1.oncall_schedule` e `g1.oncall_shift` — migrations não encontradas em `sql/aiops/`

**Invariantes** [Implementado e comprovado]:
- AIOps NUNCA cria ou resolve Alertas — `aiops.py` não tem nenhum endpoint que escreva em `alerting.alert`; apenas `POST /findings/{id}/dismiss` escreve, somente em `aiops.finding`
- `aiops.finding` tem ENABLE + FORCE RLS — comprovado em `001_g12_aiops_core.sql`
- `aiops.analysis_run` NÃO tem RLS — gap confirmado

---

### 5.7 Automation, BFF & Support

**Propósito**: Automação de scripts/tasks (webhook, noop, ssh_command), APM (percentis p50/p95/p99, error rate), SLA (políticas, trackers, breaches), Maintenance Windows (supressão de notificações). BFF: fronteira de segurança browser-plataforma.

**Estado geral**: [Implementado e comprovado] para automation, apm, sla, maintenance. `knowledge_base.py` ausente. SQL migrations não encontradas. Zero testes.

**Routers**: `automation.py` (11 ep), `apm.py` (2 ep), `sla.py` (6 ep), `maintenance.py` (3 ep) | **Ausente**: `knowledge_base.py`

**Endpoints**: 22

**Destaques de endpoints**:
- `GET /api/v1/automation/scripts` — lista scripts por tenant
- `POST /api/v1/automation/scripts/{id}/trigger` — enfileira run manual (202 Accepted)
- `POST /api/v1/automation/credentials` — cria SSH credential (**`key_pem` como TEXT plaintext — gap de segurança**)
- `GET /api/v1/apm/overview` — percentis p50/p95/p99 + hourly breakdown; platform_admin vê todos tenants
- `DELETE /api/v1/apm/purge` — remove logs >7 dias; restrito a `platform_admin`
- `GET /api/v1/sla/trackers` — SLA trackers ativos
- `GET /api/v1/maintenance/windows` — janelas ativas via SET LOCAL ROLE `g20_mw_app_invoker`
- `POST /api/v1/maintenance/windows` — cria janela via função PG `g20_create_window`

**Auth check** [Implementado e comprovado]: `automation` e `sla` usam `_require_tenant` (leitura) + `effective_permissions()` (escrita). `apm` usa `_get_context` com fallback `'dev-tenant'`. `maintenance` usa `_require_operate` + `effective_permissions()`.

**Tenant binding** [Implementado e comprovado]: `tenant_id` extraído de `request.state.jlmirror_context`. `maintenance.py` aceita `tenant_id` do request body como fallback via `_authoritative_tenant`.

**Estado SQL**: [Não confirmado] — nenhum arquivo `.sql` encontrado em `sql/automation/`. Schema pode estar em `sql/migrations/` ou aplicado manualmente (ver Schema Debt). RLS/FORCE RLS não verificável.

**Cobertura de testes**: [Não confirmado] — zero arquivos de teste para o domínio inteiro.

**Gaps**:
1. `knowledge_base.py` ausente em `api/routers/` [Não confirmado]
2. Nenhuma migration SQL rastreável para automation, APM, SLA — RLS não verificável [Não confirmado]
3. `automation_credential.key_pem` armazenado como TEXT plaintext — sem criptografia em repouso [Implementado e comprovado como gap de segurança]
4. `apm.py` `_get_context` com fallback `'dev-tenant'` — potencial bypass em produção
5. Zero testes automatizados
6. `jlmirror_worker` com `BYPASSRLS` — design intencional, mas sem fencing formal documentado em código encontrado
7. BFF como camada explícita de segurança browser-plataforma não mapeada em router dedicado [Não confirmado]

**Invariantes** [Implementado e comprovado]:
- `tenant_id` sempre extraído de auth context, nunca de header arbitrário
- Operações de escrita verificam `effective_permissions()` antes de agir
- `automation.py` aplica `validate_outbound_url` (SSRF guard) em webhooks e SSH hosts
- `maintenance.py` usa SET LOCAL ROLE para funções PG (`g20_*`)
- Soft-delete preferido: `sla.py` e `automation/schedules` usam `enabled=false`
- Todos routers com escrita usam `db_tenant_connection`, não `db_connection` direta

---

## 6. Invariantes Permanentes

Estes são invariantes arquiteturais que não podem ser violados sem revisão explícita de Mauricio.

### INV-1: AIOps nunca cria nem resolve Alertas
**Estado**: [Implementado e comprovado]

**Por quê**: O AIOps é autoridade de análise, não de operação. Se AIOps pudesse criar alertas, violaria a separação de autoridades entre análise e operação. Um alerta criado por análise automatizada sem um ciclo de vida operacional explícito poderia desaparecer silenciosamente. A separação é o mecanismo que garante que toda ação operacional tem um ator humano ou policy explícita responsável.

**Prova**: `aiops.py` não tem nenhum endpoint que escreva em `alerting.alert`. O único endpoint de escrita é `POST /findings/{id}/dismiss`, que escreve apenas em `aiops.finding`.

---

### INV-2: BFF é fronteira de segurança — não duplicação desnecessária
**Estado**: [Implementado e comprovado] como princípio; [Não confirmado] como router dedicado

**Por quê**: O BFF é o único ponto de entrada confiável do browser para a plataforma. Session, CSRF e contexto assinado são estabelecidos aqui. Sem BFF, qualquer script no browser poderia forjar `tenant_id`. O princípio distingue BFF de um proxy simples — é o ponto onde `jlmirror_context` ganha autoridade.

---

### INV-3: `credential_binding_ref` não é segredo — rotação é possível
**Estado**: [Implementado e comprovado] como princípio

**Por quê**: Separar referência de credencial do segredo em si permite rotação sem re-emissão de tokens. Se a referência fosse o segredo, qualquer log do sistema seria uma exposição de credencial. A rotação end-to-end para credenciais Zabbix ainda precisa de prova completa (ver Dívida #5).

**Exceção permanente**: NUNCA rotacionar `cred-binding-1` (`ee1c102a...`) nem `cred-zbx-prod-1` (`098ce32c...`).

---

### INV-4: Autorização de merge é separada do CI/CD
**Estado**: [Documentado]

**Por quê**: CI verde significa que os testes passaram, não que a mudança é desejável. Merge sem autorização explícita de Mauricio poderia introduzir features incompletas ou decisões de design não revisadas em produção. O processo PO unlock é o mecanismo formal para features além do núcleo já autorizado.

---

### INV-5: `DEV_AUTH_BYPASS=true` até conclusão do desenvolvimento
**Estado**: [Implementado e comprovado] como configuração; [Decidido, mas não implementado] sua remoção para produção

**Por quê**: O bypass de auth em desenvolvimento permite iterar rapidamente sem tokens reais. O risco de vazar esse bypass para produção é alto — vários fallbacks hardcoded nos routers (`'dev-tenant'`, `'dev-operator'`) precisam ser auditados antes do deploy de produção (ver Dívida de producão no Runbook).

---

### INV-6: `audit.audit_event` é append-only
**Estado**: [Implementado e comprovado]

**Por quê**: O audit trail é a única fonte de verdade sobre o que aconteceu. Se eventos puderem ser deletados ou modificados, o trail perde integridade. REVOKE UPDATE, DELETE para `jlmirror_app` e `jlmirror_worker` está implementado em `002_audit_event.sql`. Evento é escrito na mesma transação da mutação — não pode haver mutação sem evento correspondente.

---

### INV-7: Handle opaco de browser — credencial longa nunca exposta
**Estado**: [Implementado e comprovado]

**Por quê**: Se o browser armazenasse a credencial longa diretamente, qualquer XSS teria acesso imediato ao token completo. O handle SHA-256 é inútil sem o server-side validation. Implementado em `001_g1_identity.sql`.

---

### INV-8: External IdP `sub` nunca vira `principal_id`
**Estado**: [Implementado e comprovado]

**Por quê**: Vinculação direta de `sub` do IdP como `principal_id` criaria dependência de namespace externo — se o IdP mudar o `sub`, o `principal_id` mudaria, corrompendo todas as referências. Mantido como `idp_subject_ref` externo.

---

## 7. Exceções Arquiteturais Pendentes de Prova

### 7.1 Schema g1 sem Row Level Security

**Situação atual**: Nenhuma das ~35 tabelas do schema `g1` possui ENABLE ou FORCE ROW LEVEL SECURITY. Confirmado por grep em todos os 43 arquivos SQL de `sql/g1/`. A exceção é `audit.audit_event` (schema `audit`, não `g1`).

**Mecanismo de mitigação declarado** [Implementado e comprovado como existente, não comprovado como suficiente]: Isolamento via tenant-scoped DB connections. `db_tenant_connection(tenant_id)` chama `SET LOCAL jlmirror.tenant_id = %s` antes de qualquer query. `jlmirror_app` não tem BYPASSRLS. `jlmirror_worker` tem BYPASSRLS por design.

**O que precisa ser provado**:
1. Prova formal (ou análise documentada e revisada) de que tenant-scoped connections são equivalentes a RLS para isolamento de leitura e escrita
2. Demonstração por testes que nenhum código path permite que `db_tenant_connection` seja chamado com `tenant_id` errado
3. Demonstração que `db_connection()` (conexão sem contexto de tenant) não é usado para queries em tabelas `g1.*` que contenham dados de múltiplos tenants
4. Verificação que `jlmirror_worker` (BYPASSRLS) nunca lê dados de tenants diferentes do `tenant_id` para o qual foi invocado

**Risco se não provado**: Vazamento cross-tenant silencioso em toda a fundação de identidade — tenants, memberships, feature flags, configurações, webhooks, delegated grants. Nenhum erro de runtime — apenas exposição silenciosa de dados.

**Estado da prova**: [Não confirmado]

---

### 7.2 Tabelas Novas Fora da Cobertura de 009_tenant_rls.sql

**Situação atual**: `009_tenant_rls.sql` cobre 26 tabelas explicitamente. Tabelas criadas por migrations posteriores (`024_synthetic_monitoring.sql`, `025_config_drift.sql`) não são cobertas retroativamente.

**O que precisa ser provado ou corrigido**: Cada nova migration que cria tabelas com dados multi-tenant deve incluir ENABLE + FORCE RLS ou ser explicitamente incluída em uma migration de RLS posterior.

**Risco se não resolvido**: Novas features ficam sem RLS silenciosamente até descoberta manual.

---

### 7.3 `jlmirror_worker` Authority sem Fencing Formal

**Situação atual**: `jlmirror_worker` tem `BYPASSRLS` privilege. Design intencional para operações cross-tenant (workers de sync, background jobs). Sem limites de autoridade formalmente documentados em código encontrado.

**O que precisa ser provado ou formalizado**: Quais operações o worker tem autoridade para executar. Quais tabelas o worker nunca deveria escrever. Como auditoria de ações do worker é feita.

**Risco se não resolvido**: Worker comprometido ou bugado tem acesso irrestrito a todos os dados de todos os tenants.

---

## 8. Estado do Piloto

**Cliente real**: [Implementado e comprovado] — um cliente piloto real existe.

**Critérios de sucesso** [Proposto — não formalmente commitados]: 12 critérios de sucesso foram identificados mas não foram formalmente acordados com o cliente nem documentados como escopo contratual.

**Aceitação formal** [Não confirmado]: Escopo, commitments e critérios de aceitação formais com o cliente não foram confirmados em nenhum arquivo ou documento rastreável.

**O que ainda precisa de documentação formal**:
1. Os 12 critérios de sucesso precisam ser revisados e confirmados pelo cliente como condições de aceite
2. O escopo do piloto precisa ser definido por escrito — o que está incluído, o que não está
3. Um processo de saída do piloto precisa ser definido — o que constitui sucesso e habilita produção completa
4. A decisão sobre o adaptador ITSM para produção (ver Dívida #6) é bloqueante para o piloto se incidentes forem parte do escopo

**Risco**: Sem critérios formais, qualquer estado pode ser declarado "suficiente" ou "insuficiente" sem base objetiva. Retrabalho após aceite informal é comum neste cenário.

---

## 9. Dívidas Reais Acordadas

Estas são as 8 dívidas formalmente reconhecidas por Mauricio como reais e pendentes de resolução.

### D1: Demonstrar isolamento seguro de G1 sem RLS
**Descrição**: O schema `g1` não tem RLS. A arquitetura usa tenant-scoped connections como mitigação. Esta equivalência nunca foi provada formalmente.

**Consequência se não resolvida**: O fundamento de identidade de toda a plataforma pode vazar dados cross-tenant sem nenhum erro visível. Este é o debt de maior superfície de risco da plataforma.

---

### D2: Fechar a matriz de cobertura RLS para todos os domínios
**Descrição**: Tabelas sem FORCE RLS: `alert_snooze`, `escalation_policy/step/alert_escalation`, `notification_destination_config`, `aiops.analysis_run`, `synthetic_check/result`, `config_baseline/config_drift_event`. Schema `automation/apm/sla` sem migrations rastreáveis.

**Consequência se não resolvida**: Superusers e owners de tabela bypassam RLS silenciosamente. Novas tabelas ficam sem proteção até auditoria manual.

---

### D3: Formalizar os limites de autoridade do `jlmirror_worker`
**Descrição**: `jlmirror_worker` tem `BYPASSRLS` por design. Nenhum documento formal descreve quais tabelas e operações são autorizadas para o worker.

**Consequência se não resolvida**: Um worker bugado ou comprometido tem acesso irrestrito a todos os dados de todos os tenants. Sem limites formais, auditoria de worker é impossível.

---

### D4: Corrigir tenant binding em `plan_source` e `derive_health`
**Descrição**: `POST /sources/plan` e `POST /health/derive` aceitam `tenant_id` do request body sem verificar BFF context, mesmo em produção.

**Consequência se não resolvida**: Qualquer chamador autenticado pode executar operações de planejamento e derivação de saúde em nome de qualquer tenant, passando um `tenant_id` arbitrário.

---

### D5: Provar rotação de credencial Zabbix end-to-end
**Descrição**: O princípio `credential_binding_ref ≠ secret` está implementado, mas o fluxo completo de rotação de uma credencial Zabbix (sem downtime, sem perda de dados) nunca foi demonstrado.

**Consequência se não resolvida**: Em caso de comprometimento de credencial, a rotação pode causar downtime ou requer intervenção manual não documentada.

---

### D6: Decidir o adaptador ITSM para produção
**Descrição**: `fixture-neutral@1` está hardcoded como `adapter_instance_ref` em `g10_create_incident`. É um placeholder deliberado. O adaptador definitivo para o cliente piloto não foi decidido.

**Consequência se não resolvida**: Incidentes criados em produção ficam vinculados a um adaptador placeholder. Integração com ferramenta ITSM real do cliente (Jira, ServiceNow, etc.) requer migration de dados existentes.

---

### D7: Formalizar critérios de aceitação do piloto com cliente real
**Descrição**: 12 critérios de sucesso existem como proposta. Nenhum foi formalmente commitado pelo cliente.

**Consequência se não resolvida**: "Piloto bem-sucedido" não tem definição objetiva. Decisão de go-live fica subjetiva.

---

### D8: Formalizar o processo PO unlock para G13-G15
**Descrição**: Record #68 registra autorização de G12 por Mauricio em 23/09/2026. G13-G15 não têm registro formal de autorização.

**Consequência se não resolvida**: Features de G13-G15 podem ser implementadas sem autorização formal, violando INV-4 (autorização de merge separada de CI/CD).

---

## 10. Governança

### Autorização de Merge

**Princípio** [Documentado]: Todo merge requer autorização explícita de Mauricio. CI verde não é condição suficiente para merge. Esta separação é INV-4 e não pode ser delegada.

**Mecanismo atual**: Revisão manual e aprovação via PR no GitHub. Sem sistema automatizado de enforcement além da proteção de branch.

---

### Processo PO Unlock

**Propósito**: Features além do núcleo autorizado requerem uma decisão formal ("PO unlock") antes de implementação. Isso separa a decisão técnica de "é possível" da decisão de produto de "é desejável agora".

**Record #68** [Implementado e comprovado]: G12 (AIOps) autorizado formalmente por Mauricio em 23/09/2026.

**G13-G15**: [Não confirmado] — nenhum registro formal de autorização encontrado. Status de autorização não verificável a partir dos arquivos atuais.

---

### Restrições Permanentes

| Restrição | Motivo | Estado |
|---|---|---|
| NUNCA rotacionar `cred-binding-1` (`ee1c102a...`) | Credencial ativa em uso; rotação sem prova completa causaria downtime | [Implementado e comprovado como restrição ativa] |
| NUNCA rotacionar `cred-zbx-prod-1` (`098ce32c...`) | Mesmo motivo | [Implementado e comprovado como restrição ativa] |
| `DEV_AUTH_BYPASS=true` em dev até features completas | Habilita iteração rápida; deve ser auditado antes de produção | [Implementado e comprovado] |

---

## 11. Usando Este Mapa

### Como interpretar os estados

| Tag | Significado | O que você pode assumir |
|---|---|---|
| `[Implementado e comprovado]` | Código lido do filesystem durante scan | Existe no código. Comportamento inferido da leitura. |
| `[Documentado]` | Decisão ou spec formal existe, sem código | Decisão foi tomada. Não está implementado. |
| `[Decidido, mas não implementado]` | Decisão conhecida, código ausente | Vai ser implementado. Não está feito. |
| `[Planejado]` | Intenção declarada, não decidida | Pode mudar. Não é compromisso. |
| `[Proposto]` | Recomendação não acordada | Não é compromisso de ninguém. |
| `[Não confirmado]` | Evidência insuficiente no scan | Pode existir, pode não existir. Não assuma nada. |

### Como atualizar este documento

1. **Novo código implementado**: altere o estado de `[Decidido, mas não implementado]` ou `[Planejado]` para `[Implementado e comprovado]`. Adicione o arquivo router/migration ao campo correspondente. Execute o scan para confirmar.
2. **Gap resolvido**: remova o gap da lista, adicione nota de quando foi resolvido.
3. **Nova decisão arquitetural**: adicione como `[Documentado]` com referência ao record de decisão (issue, PR, ou reunião).
4. **Nova feature sem código**: adicione como `[Decidido, mas não implementado]` somente após PO unlock formal (ver Seção 10).
5. **Nova dívida**: adicione à Seção 9 com descrição e consequência. Marque como `[Proposto]` até Mauricio confirmar que é dívida real.

### O que NÃO confiar sem verificação

- **Contagem de endpoints**: derivada de leitura estática de routers. Endpoints condicionados a feature flags ou ambientes podem não estar ativos em produção.
- **Estado de RLS de schemas sem migrations rastreáveis**: `automation/apm/sla` têm código mas sem SQL encontrado. RLS não verificável.
- **Cobertura de testes**: a ausência de arquivo de teste encontrado não garante ausência de testes — podem estar em diretórios não escaneados. A presença garante existência, não qualidade.
- **Estado do piloto**: descrito com base em memória do projeto. Verificar diretamente com Mauricio para decisões atuais.
- **G13-G15**: nenhum dado de scan disponível. Nenhuma afirmação sobre esses domínios é confiável sem scan explícito.

### O que este mapa não substitui

- Leitura direta do código antes de modificar comportamento de segurança
- Revisão de PR por Mauricio antes de merge
- Testes de integração para comportamento cross-tenant
- Decisão formal (PO unlock) antes de implementar features novas
