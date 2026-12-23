#!/usr/bin/env bash
# Deploie sur ce poste l'image promue en production, apres verification de sa signature.
# Usage (dans WSL) : scripts/deploy.sh            deployer
#                    scripts/deploy.sh --destroy  tout supprimer
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "${1:-}" = "--destroy" ]; then
  none="none@sha256:$(printf '0%.0s' {1..64})"
  exec terraform -chdir=infra destroy -var environment=production -var port=8090 -var "image=$none"
fi
repo="$(git remote get-url origin | sed -E 's#^.*github\.com[:/]##; s#\.git$##')"
name="ghcr.io/${repo,,}"
digest="$(docker buildx imagetools inspect "$name:production" --format '{{.Manifest.Digest}}')"
image="$name@$digest"
bash scripts/verify.sh "$image"
terraform -chdir=infra init -input=false
terraform -chdir=infra apply -var environment=production -var port=8090 -var "image=$image"
