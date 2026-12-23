#!/usr/bin/env bash
# Remplace les tags d'images par "tag@sha256:digest" (a lancer une fois, avec Docker).
set -euo pipefail
cd "$(dirname "$0")/.."
pin() {
  local image="$1" digest; shift
  digest="$(docker buildx imagetools inspect "$image" --format '{{.Manifest.Digest}}')"
  # Le digest deja present (optionnel dans le motif) est remplace, pas ajoute une seconde fois.
  sed -i -E "s#${image//./\\.}(@sha256:[0-9a-f]{64})?#$image@$digest#g" "$@"
  echo "$image@$digest"
}
pin python:3.13-alpine Dockerfile
pin postgres:17-alpine compose.yaml infra/main.tf .github/workflows/ci.yml
pin ghcr.io/gitleaks/gitleaks:v8.30.1 .github/workflows/ci.yml
pin ghcr.io/zaproxy/zaproxy:2.17.1 .github/workflows/ci.yml
pin ghcr.io/sigstore/cosign/cosign:v3.1.5 scripts/verify.sh
