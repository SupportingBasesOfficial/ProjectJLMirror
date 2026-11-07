#!/bin/sh
# BFF entrypoint: generate a self-signed TLS cert once, then exec the BFF server.
# The cert is stored in /run/tls (backed by a named Docker volume) so it
# survives container restarts without regenerating on every boot.
set -e

TLS_DIR=/run/tls
mkdir -p "$TLS_DIR"

if [ ! -f "$TLS_DIR/cert.pem" ] || [ ! -f "$TLS_DIR/key.pem" ]; then
    echo "Generating self-signed TLS certificate for BFF..."
    openssl req -x509 -newkey rsa:4096 \
        -keyout "$TLS_DIR/key.pem" \
        -out "$TLS_DIR/cert.pem" \
        -days 3650 -nodes \
        -subj "/CN=jlmirror-bff-internal"
fi

exec "$@"
