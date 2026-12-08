# JLMIRROR-PROD — Spec & Governança

## Este repositório

Spec, decisões arquiteturais, runbooks e memória do projeto Argos/JLMirror.
O código está em `C:\Projects\ReadyJLMirror` — as regras de merge estão no CLAUDE.md de lá.

## Autorização de merge (vale para ambos os repos)

**Mauricio autoriza todo merge.** CI verde ≠ mudança aprovada. Sem exceções.

## Taxonomia de estados — usar em todo documento, audit, issue

| Estado | Significa |
|---|---|
| **Implementado e comprovado** | Evidência lida do código ou testes |
| **Documentado** | Decisão ou spec formal existe, sem código |
| **Decidido, não implementado** | Decisão tomada, execução pendente |
| **Planejado** | Intenção declarada, não aprovada |
| **Proposto** | Recomendação não acordada |
| **Não confirmado** | Evidência insuficiente |

Regra: prefiro um mapa que exponha 10 pendências reais a um mapa aparentemente completo baseado em 12 suposições.

## Restrições permanentes

| Item | Regra |
|---|---|
| `cred-binding-1` (ee1c102a...) | NUNCA ROTACIONAR sem prova de rotação end-to-end |
| `cred-zbx-prod-1` (098ce32c...) | NUNCA ROTACIONAR sem prova de rotação end-to-end |
| `DEV_AUTH_BYPASS=true` | Manter em dev até todas as features concluídas |
| `EGRESS_ALLOW_ALL_HOSTS=true` | NUNCA em produção |
| G12 | Autorizado — Record #68, Mauricio, 23/09/2026 |
| G13 | Autorizado — Record #69, Mauricio, 25/11/2026 (excluído: gateway de pagamento online) |
| G14–G15 | Requer PO unlock formal antes de qualquer implementação |

## Referências vivas

- **Mapa do sistema**: `docs/SYSTEM_MAP.md` — estado verificado por scan de código
- **Decisões arquiteturais**: `memory/project_architecture_decisions.md`
- **Audit 2026-12-08**: `memory/project_audit_completo.md` — 12 agentes, 1.1M tokens, mapa 100%
- **Deploy produção**: `memory/project_prod_deploy_runbook.md`
- **Identidade visual**: `memory/project_brand_identity.md`

## Antes de classificar qualquer finding como bug

Verificar `memory/project_architecture_decisions.md` — pode ser exceção arquitetural intencional.
Exemplos: G1 sem RLS, `fixture-neutral@1`, worker BYPASSRLS, `credential_binding_ref`.
