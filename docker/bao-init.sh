#!/bin/sh
# OpenBao initialization / unseal script.
# Runs once as a one-shot container (profile: secrets).
#
# On first boot: initializes OpenBao, writes the unseal key to
# OPENBAO_UNSEAL_KEY_PATH, and writes the root token to
# ${OPENBAO_UNSEAL_KEY_PATH%.key}.token for the operator to copy into BAO_TOKEN.
# On subsequent boots: reads the unseal key from disk and unseals.
set -e

: "${BAO_ADDR:=http://openbao:8200}"
: "${OPENBAO_UNSEAL_KEY_PATH:=/secrets/openbao/unseal.key}"

TOKEN_PATH="${OPENBAO_UNSEAL_KEY_PATH%.key}.token"
KEY_DIR=$(dirname "$OPENBAO_UNSEAL_KEY_PATH")
mkdir -p "$KEY_DIR"

echo "OpenBao addr: $BAO_ADDR"

HEALTH=$(bao status -format=json 2>/dev/null || true)
INITIALIZED=$(echo "$HEALTH" | grep -o '"initialized":[^,}]*' | grep -o 'true\|false' || echo "false")
SEALED=$(echo "$HEALTH" | grep -o '"sealed":[^,}]*' | grep -o 'true\|false' || echo "true")

if [ "$INITIALIZED" = "false" ]; then
    echo "Initializing OpenBao..."
    INIT_OUT=$(bao operator init -key-shares=1 -key-threshold=1 -format=json)
    echo "$INIT_OUT" | grep -o '"unseal_keys_b64":\["[^"]*"\]' | \
        grep -o '"[A-Za-z0-9+/=]*"' | tail -1 | tr -d '"' > "$OPENBAO_UNSEAL_KEY_PATH"
    echo "$INIT_OUT" | grep -o '"root_token":"[^"]*"' | \
        grep -o '"[^"]*"$' | tr -d '"' > "$TOKEN_PATH"
    echo "Unseal key saved to: $OPENBAO_UNSEAL_KEY_PATH"
    echo "Root token saved to: $TOKEN_PATH"
    echo "IMPORTANT: Copy the root token to BAO_TOKEN in your .env file."
    SEALED="true"
fi

if [ "$SEALED" = "true" ]; then
    if [ ! -f "$OPENBAO_UNSEAL_KEY_PATH" ]; then
        echo "ERROR: OpenBao is sealed but no unseal key found at $OPENBAO_UNSEAL_KEY_PATH"
        exit 1
    fi
    UNSEAL_KEY=$(cat "$OPENBAO_UNSEAL_KEY_PATH")
    echo "Unsealing OpenBao..."
    bao operator unseal "$UNSEAL_KEY"
fi

echo "OpenBao is ready."

# Enable KV v2 secrets engine if not already enabled.
export VAULT_TOKEN
VAULT_TOKEN=$(cat "$TOKEN_PATH" 2>/dev/null || echo "${BAO_TOKEN:-}")
if [ -z "$VAULT_TOKEN" ]; then
    echo "WARNING: No root token available; skipping KV engine setup."
    exit 0
fi

KV_STATUS=$(bao secrets list -format=json 2>/dev/null | grep -o '"secret/"' || true)
if [ -z "$KV_STATUS" ]; then
    echo "Enabling KV v2 secrets engine at secret/..."
    bao secrets enable -path=secret kv-v2
fi

echo "bao-init complete."
