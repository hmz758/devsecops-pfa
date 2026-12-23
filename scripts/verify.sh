#!/usr/bin/env bash
# Verifie que l'image a ete signee par le workflow ci.yml de la branche main de CE depot.
# Usage : scripts/verify.sh ghcr.io/proprietaire/depot@sha256:...
set -euo pipefail
image="$1"
repo="${GITHUB_REPOSITORY:-$(git remote get-url origin | sed -E 's#^.*github\.com[:/]##; s#\.git$##')}"
if command -v cosign >/dev/null; then
  cosign=(cosign)
else
  cosign=(docker run --rm ghcr.io/sigstore/cosign/cosign:v3.1.5@sha256:191099139868a6cd02abae63f2919e0915dcaa7bcc22bda6fbd11fd0dd5599e7)
fi
identity=(
  --certificate-identity "https://github.com/$repo/.github/workflows/ci.yml@refs/heads/main"
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com"
)
"${cosign[@]}" verify "${identity[@]}" "$image" >/dev/null
"${cosign[@]}" verify-attestation --type cyclonedx "${identity[@]}" "$image" >/dev/null
echo "Signature et SBOM valides : $image"
