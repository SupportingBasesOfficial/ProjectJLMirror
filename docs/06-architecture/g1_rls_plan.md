# Plano de RLS para schema g1

**Estado: Decidido, não implementado (análise 2026-11-24)**  
**Autorização necessária:** Mauricio (formal PO unlock) antes de qualquer implementação  
**Restrição permanente:** 6 tabelas NUNCA implementar sem prova end-to-end (ver CLAUDE.md)

---

## Contexto

O schema `monitoring` tem FORCE ROW LEVEL SECURITY em 27 tabelas desde
`monitoring/009_tenant_rls.sql`. O schema `g1` não tem RLS — isolamento de
tenant é feito exclusivamente por `WHERE tenant_id = %s` em cada query.

Referência arquitetural:
> "Exceção arquitetural com justificativa técnica — precisa de prova formal de
> equivalência de segurança." (project_architecture_decisions.md)

A abordagem de `WHERE tenant_id` é válida SE: toda query recebe o tenant do
contexto autenticado (nunca do cliente), o contexto é transacional e não
sobrevive ao reaproveitamento de conexão, e os testes comprovam isolamento.
Sprint 3 adicionou testes HTTP cross-tenant que provam isolamento parcialmente.

---

## Padrão existente (monitoring)

```sql
-- Função helper (uma por schema):
CREATE OR REPLACE FUNCTION monitoring.tenant_matches(tenant_id TEXT)
RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT tenant_id = NULLIF(current_setting('jlmirror.tenant_id', true), '')
        OR current_user IN ('jlmirror_owner', 'jlmirror_worker')
$$;

-- Para cada tabela tenant-scoped:
ALTER TABLE monitoring.<table> ENABLE ROW LEVEL SECURITY;
ALTER TABLE monitoring.<table> FORCE ROW LEVEL SECURITY;
CREATE POLICY <table>_tenant_policy ON monitoring.<table>
    USING (monitoring.tenant_matches(tenant_id))
    WITH CHECK (monitoring.tenant_matches(tenant_id));
```

GUC usado: `jlmirror.tenant_id` — já setado por `db_tenant_connection()` em
`shared/db.py`.

---

## Classificação das tabelas g1

### Categoria A — Cross-tenant por design (NÃO adicionar RLS)

Essas tabelas são acessadas sem contexto de tenant ou precisam de visibilidade
cross-tenant por natureza da operação.

| Tabela | Motivo |
|--------|--------|
| `g1.principals` | Identidade global — login não sabe o tenant antecipadamente |
| `g1.tenants` | Listagem de tenants requer visão cross-tenant |
| `g1.tenant_memberships` | Resolução de acesso cross-tenant |
| `g1.organizations` | MSP precisa ver todas as orgs sob sua gestão |
| `g1.organization_tenants` | Join cross-tenant |
| `g1.permissions_catalog` | Catálogo global |
| `g1.role_definitions` | Catálogo global |
| `g1.delegated_grants` | Precisam de visão cross-tenant para MSP |
| `g1.browser_sessions` | Autenticação — sem tenant no momento do lookup |
| `g1.api_keys` | Lookup por chave — resolve tenant depois |
| `g1.credential_binding` | Cross-tenant por design |
| `g1.apm_request_log` | tenant_id nullable (requests não autenticados) |

### Categoria B — Tenant-scoped, candidatas a RLS

Tabelas cujas queries já incluem `WHERE tenant_id = %s` em toda operação de
leitura/escrita. RLS seria uma defesa em profundidade.

| Tabela | Migration origem | Complexidade de adicionar RLS |
|--------|-----------------|-------------------------------|
| `g1.helpdesk_category` | 037 | Baixa |
| `g1.helpdesk_ticket` | 037 | Baixa |
| `g1.helpdesk_comment` | 037 | Baixa |
| `g1.billing_invoice` | 038 | Baixa |
| `g1.usage_meters` | 008 | Baixa |
| `g1.report_template` | 018 | Baixa |
| `g1.report_schedule` | 018 | Baixa |
| `g1.report_delivery` | 018 | Baixa |
| `g1.oncall_schedule` | 027 | Baixa |
| `g1.oncall_shift` | 027 | Baixa |
| `g1.synthetic_check` | 024 | Baixa |
| `g1.synthetic_result` | 024 | Baixa |
| `g1.feature_flag` | 031 | Baixa |
| `g1.push_subscription` | 034 | Baixa |
| `g1.helpdesk_category` | 037 | Baixa |
| `g1.tenant_settings` | 032 | Baixa |
| `g1.lgpd_deletion_requests` | 030/040 | Baixa |

### Categoria C — BLOQUEADAS (ver CLAUDE.md — restrição permanente)

Requerem prova de rotação end-to-end e autorização formal antes de qualquer
implementação de RLS ou rotação de credentials.

| Tabela | Restrição |
|--------|-----------|
| `g1.automation_script` | NUNCA implementar sem prova + autorização formal |
| `g1.automation_schedule` | NUNCA implementar sem prova + autorização formal |
| `g1.automation_run` | NUNCA implementar sem prova + autorização formal |
| `g1.automation_credential` | NUNCA implementar sem prova + autorização formal |
| `g1.alertmanager_source_config` | NUNCA implementar sem prova + autorização formal |
| `g1.alertmanager_event` | NUNCA implementar sem prova + autorização formal |

**Razão do bloqueio:** essas tabelas são acessadas pelo `jlmirror_worker` que tem
`BYPASSRLS`. A combinação de RLS + worker cross-tenant sem prova formal de que o
worker não pode vazar dados entre tenants é um risco não quantificado.

---

## Template de migration para Categoria B

Quando autorizado para uma tabela específica:

```sql
-- g1/XXX_rls_<tablename>.sql
-- REQUER: Mauricio authorization (formal PO unlock)
-- REQUER: Tests proving equivalence with WHERE tenant_id approach

BEGIN;

-- Passo 1: criar função helper se ainda não existe
CREATE OR REPLACE FUNCTION g1.tenant_matches(tenant_id TEXT)
RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT tenant_id = NULLIF(current_setting('jlmirror.tenant_id', true), '')
        OR current_user IN ('jlmirror_owner', 'jlmirror_worker')
$$;

-- Passo 2: habilitar RLS na tabela
ALTER TABLE g1.<tablename> ENABLE ROW LEVEL SECURITY;
ALTER TABLE g1.<tablename> FORCE ROW LEVEL SECURITY;

-- Passo 3: criar policy
DROP POLICY IF EXISTS <tablename>_tenant_policy ON g1.<tablename>;
CREATE POLICY <tablename>_tenant_policy ON g1.<tablename>
    USING (g1.tenant_matches(tenant_id))
    WITH CHECK (g1.tenant_matches(tenant_id));

COMMIT;
```

**Nota crítica sobre `FORCE ROW LEVEL SECURITY`:** com FORCE, `jlmirror_app`
não pode ver dados de outros tenants mesmo com `jlmirror.tenant_id` não setado —
a policy retornaria `false` e a query retornaria 0 linhas. Isso é o comportamento
desejado. `jlmirror_worker` tem `BYPASSRLS` → não afetado. `jlmirror_owner`
está excluído pela função `tenant_matches` → não afetado.

---

## Pré-condições para implementação

### Provas técnicas necessárias (qualquer tabela Categoria B)

1. **Teste de isolamento cross-tenant via RLS:** query direta ao banco com
   `jlmirror.tenant_id` de um tenant tentando ler linhas de outro → deve retornar 0
   linhas, não erro.
2. **Teste de operação sem contexto:** query com `jlmirror.tenant_id` não setado →
   deve retornar 0 linhas (FORCE RLS), não erro de permissão.
3. **Teste de worker cross-tenant:** query com role `jlmirror_worker` sem
   `jlmirror.tenant_id` setado → deve retornar TODAS as linhas (BYPASSRLS).
4. **Teste de regressão:** todos os testes de integração HTTP existentes continuam
   passando após a migration.

### Autorização formal necessária

- Approval de Mauricio documentado em record (como Record #68 para G12)
- Tabelas Categoria C: additionally require "prova de rotação end-to-end"
  (ver `cred-binding-1` e `cred-zbx-prod-1` constraints em CLAUDE.md)

---

## Prioridade de implementação sugerida

| Prioridade | Tabelas | Risco de RLS | Valor |
|-----------|---------|-------------|-------|
| Alta | `helpdesk_ticket`, `billing_invoice` | Baixo | Alto — dados sensíveis do cliente |
| Média | `report_template`, `oncall_schedule`, `synthetic_check` | Baixo | Médio |
| Baixa | `feature_flag`, `push_subscription` | Baixo | Baixo — já isolado por query |
| Bloqueada | Categoria C (6 tabelas) | Não quantificado | Requer prova formal |

---

## Relação com testes existentes

Os testes `tests/test_cross_tenant_isolation.py` (Sprint 3) provam isolamento
HTTP mas NÃO provam isolamento SQL direto. Para qualquer tabela Categoria B
receber RLS, os testes de prova técnica acima (SQL direto via psycopg) precisam
ser escritos e passados primeiro.

---

## Referências

- `memory/project_architecture_decisions.md` — estado epistêmico do g1 sem RLS
- `memory/project_audit_completo.md` — findings originais de segurança
- `sql/monitoring/009_tenant_rls.sql` — implementação de referência
- `tests/test_cross_tenant_isolation.py` — testes HTTP de isolamento
- `tests/test_adversarial_isolation.py` — testes SQL de isolamento (monitoring)
