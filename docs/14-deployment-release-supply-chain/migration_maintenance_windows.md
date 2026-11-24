# Migration Maintenance Windows — g1 + monitoring schemas

**Estado: Implementado e comprovado (análise do código-fonte em 2026-11-24)**  
**Escopo:** Sprint 3 — revisão de todas as migrations g1/monitoring para produção

---

## Sumário executivo

A maioria das migrations é segura para apply online sem janela de manutenção.
O único risco real em produção são as **migrations de índice** sem `CONCURRENTLY`.
Para o **primeiro deploy** (pilot do zero), não há dados — índices sem CONCURRENTLY
são seguros. Para **upgrades futuros** de um banco com dados, essas migrations
precisam de atenção.

---

## Classificação por risco

### SEGURAS — apply online sem manutenção

| Migration | Operação | Por quê é segura |
|-----------|----------|-----------------|
| `g1/033_itsm_adapter_ref.sql` | `ADD COLUMN ... TEXT CHECK(IS NULL OR != '')` | Coluna nullable sem DEFAULT. PG não reescreve a tabela. NULL satisfaz a constraint — sem scan de validação. |
| `g1/040_lgpd_complete.sql` | `ADD COLUMN resolved_at TIMESTAMPTZ` | Coluna nullable — metadado instantâneo. |
| `g1/037_helpdesk.sql` | `CREATE TABLE` | Tabela nova — sem dados existentes, sem lock. |
| `g1/038_billing_invoice.sql` | `CREATE TABLE` | Tabela nova. |
| `g1/039_automation_credential.sql` | `CREATE TABLE` | Tabela nova. |
| `g1/042_grant_remediation.sql` | `GRANT` | Sem lock em dados. |
| `g1/043_grant_g27_apikey_role.sql` | `GRANT USAGE ON SCHEMA` | Sem lock em dados. |
| `monitoring/027_worker_bypassrls.sql` | `ALTER ROLE jlmirror_worker BYPASSRLS` | Operação de metadado de role — sem lock em tabelas. |

### RISCO MODERADO — sem CONCURRENTLY (ver instrução abaixo)

| Migration | Tabela afetada | Nível de risco |
|-----------|---------------|---------------|
| `g1/023_perf_indexes.sql` | `g1.browser_sessions` | Médio — tabela cresce com usuários ativos; lock durante build. |
| `g1/036_finops_perf_index.sql` | `g1.usage_meters` | Médio — cresce com uso; lock pode durar segundos a minutos. |
| `monitoring/022_perf_indexes.sql` | `monitoring.monitoring_problem` | Baixo-médio — depende do número de problems ativos. |
| `monitoring/023_outbox_claimed_expired_idx.sql` | `monitoring.monitoring_outbox` | Baixo — tabela de outbox tende a ser pequena (processa rápido). |
| `monitoring/023_perf_indexes.sql` | Vários — ver SQL | Baixo-médio — `CREATE INDEX IF NOT EXISTS`, idempotente. |

**Todos usam `CREATE INDEX IF NOT EXISTS`** — idempotentes. Mas sem `CONCURRENTLY`
tomam `ShareLock` exclusivo na tabela durante o build do índice.

---

## Regra para o primeiro deploy (pilot)

**Não é necessária janela de manutenção.** O banco parte do zero — sem dados
históricos. Todos os índices são construídos em milissegundos sobre tabelas vazias.
Apply sequencial das migrations é suficiente.

Ordem obrigatória dentro do g1:
```
001_* → 002_* → ... → 032_* → 033_itsm_adapter_ref → 033_apm → 034_* → ... → 043_*
```

Dependências críticas:
- **`g1/033_itsm_adapter_ref.sql`** deve ser aplicada antes de qualquer uso de
  `g10_create_incident` em produção (ADD COLUMN `itsm_adapter_instance_ref` que a
  função SQL lê).

---

## Regra para upgrades futuros (banco com dados em produção)

### Índices sem CONCURRENTLY

Para upgrades a um banco vivo, substituir a migration com passos manuais:

```sql
-- Fora de transação explícita (CONCURRENTLY não pode estar em bloco BEGIN)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_browser_session_expires
    ON g1.browser_sessions (expires_at)
    WHERE retired = FALSE;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_usage_meters_tenant_window
    ON g1.usage_meters (tenant_id, window_end DESC);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_usage_meters_window_end
    ON g1.usage_meters (window_end DESC);
```

Após confirmar que o índice foi criado com sucesso, marcar a migration como
aplicada no controle de versão do banco (se houver tabela de tracking).

**Nota:** `CONCURRENTLY` cria o índice sem bloquear leituras/escritas, mas
demora ~2× mais e pode falhar se houver transação longa aberta. Monitorar com
`pg_stat_progress_create_index`.

### ALTER TABLE com ADD COLUMN NOT NULL sem DEFAULT

Atualmente não há migrations desse tipo no catálogo. Se aparecerem no futuro:
- PG ≥ 11: `ADD COLUMN NOT NULL DEFAULT valor_constante` é instantâneo (não
  reescreve).
- PG < 11 (descontinuado): requer rewrite — janela de manutenção necessária.

---

## Checklist pré-apply em produção

- [ ] Backup completo verificável antes de qualquer migration
- [ ] Conexões de worker paradas antes de migrations que alteram `jlmirror_worker`
- [ ] `migration/033_itsm_adapter_ref` confirmada antes de habilitar ITSM por tenant
- [ ] Índices de perf aplicados com `CONCURRENTLY` se banco já tem dados
- [ ] `monitoring/027_worker_bypassrls.sql` aplicada antes de reiniciar workers
  (workers precisam de BYPASSRLS para operar cross-tenant)
- [ ] `g1/042_grant_remediation.sql` aplicada antes de habilitar feature flags,
  APM e push notifications

---

## Migrations fora do fluxo padrão (attention)

### `g1/009_worker_usage_grants.sql`
Grants de leitura para `jlmirror_worker` em tabelas g1. Deve ser aplicada ANTES
de reiniciar qualquer worker em produção.

### `monitoring/009_tenant_rls.sql`
Habilita FORCE ROW LEVEL SECURITY em 27 tabelas de monitoring. Operação pesada
em banco com dados — executa ALTER TABLE + CREATE POLICY por tabela em uma
transação. Em banco com centenas de milhares de linhas, pode demorar segundos.
Idempotente (`DROP POLICY IF EXISTS` antes de criar).

### `monitoring/027_worker_bypassrls.sql`
`ALTER ROLE jlmirror_worker BYPASSRLS` — deve ser aplicada ANTES de
`monitoring/009_tenant_rls.sql` ser ativada em produção; caso contrário o
worker não consegue ler cross-tenant.

---

## Estado atual (2026-11-24)

| Schema | Total migrations | Aplicadas no dev | Pendentes para prod |
|--------|-----------------|-----------------|---------------------|
| g1 | 043 (+ 002a, 025x3) | Todas | Todas (primeiro deploy) |
| monitoring | 031 | Todas | Todas (primeiro deploy) |
| alerting | 010 (estimado) | Verificar | Verificar |
| notification | — | — | Verificar |
| itsm | — | — | Verificar |

> Recomendação: gerar lista definitiva via `\d <schema>.*` no banco de dev e
> comparar com prod antes do deploy.
