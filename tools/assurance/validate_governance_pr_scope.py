#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

DOCS_ALLOWED_PREFIXES = (
    "docs/",
    "governance/adversarial/learning-ledger.d/",
)
DOCS_ALLOWED_EXACT = {
    "tools/assurance/validate_governance_pr_scope.py",
    "tools/assurance/validate_governance_decision_records.py",
    "tools/assurance/test_validate_adversarial_learning.py",
    ".github/workflows/deterministic-assurance.yml",
}
GOVERNANCE_ALLOWED_PREFIXES = (
    "docs/",
    "governance/",
    "tools/assurance/",
    ".github/workflows/",
)
# SQL and implementation artifacts are permitted only when explicitly declared here.
# Governance branches may not carry arbitrary implementation paths.
GOVERNANCE_ALLOWED_EXACT = DOCS_ALLOWED_EXACT | {
    "sql/itsm/001_incident.sql",
    ".python-version",
}

RUNTIME_FORBIDDEN_PREFIXES = (
    "apps/",
    "src/",
    "sql/",
    "tests/",
    "docker/",
    "contracts/",
)
GOVERNANCE_FORBIDDEN_PREFIXES = (
    "apps/",
    "src/",
    "sql/",
    "implementation/",
    "tests/",
    "docker/",
    "contracts/",
)
RUNTIME_FORBIDDEN_EXACT = {
    "Makefile",
    "compose.yml",
    "docker-compose.yml",
    "pyproject.toml",
    "package.json",
    "pnpm-lock.yaml",
}


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def scope_errors(*, head_ref: str, changed_paths: list[str]) -> list[str]:
    if not head_ref:
        return []
    if head_ref.startswith("docs/"):
        allowed_prefixes = DOCS_ALLOWED_PREFIXES
        allowed_exact = DOCS_ALLOWED_EXACT
        scope = "docs"
    elif head_ref.startswith("governance/"):
        allowed_prefixes = GOVERNANCE_ALLOWED_PREFIXES
        allowed_exact = GOVERNANCE_ALLOWED_EXACT
        scope = "governance"
    else:
        return []

    forbidden_prefixes = RUNTIME_FORBIDDEN_PREFIXES if scope == "docs" else GOVERNANCE_FORBIDDEN_PREFIXES
    errors: list[str] = []
    for path in changed_paths:
        # exact allowlist takes precedence over prefix forbids (e.g. a declared SQL artifact on a governance branch)
        if path in allowed_exact:
            continue
        if path in RUNTIME_FORBIDDEN_EXACT or path.startswith(forbidden_prefixes):
            errors.append(f"{scope}-scope branch carries forbidden runtime/substrate path: {path}")
            continue
        if not path.startswith(allowed_prefixes):
            errors.append(f"{scope}-scope branch carries undeclared path outside governance allowlist: {path}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--base")
    parser.add_argument("--head")
    parser.add_argument("--head-ref", default="")
    args = parser.parse_args()

    if not args.base or not args.head or not args.head_ref:
        print("governance_pr_scope=SKIP non_pull_request_or_unclassified")
        return 0

    root = args.root.resolve()
    changed = [
        p for p in git(root, "diff", "--name-only", "--no-renames", f"{args.base}...{args.head}").splitlines()
        if p
    ]
    errors = scope_errors(head_ref=args.head_ref, changed_paths=changed)
    for error in errors:
        print(f"GOVERNANCE_PR_SCOPE_ERROR: {error}")
    if errors:
        return 1
    print(f"governance_pr_scope=PASS head_ref={args.head_ref} changed_paths={len(changed)} no_runtime_contamination=true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
