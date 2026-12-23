# Chaîne CI/CD sécurisée (DevSecOps)

PFA 5ème année CIR, 2026-2027, sujet 2. Une application web (Flask + PostgreSQL) est livrée par un pipeline
GitHub Actions qui cherche les vulnérabilités à chaque étape et refuse de livrer si la politique n'est pas respectée.

```mermaid
flowchart LR
  A[Commit] --> B[Pre-commit<br>secrets, lint]
  B --> C[Lint et tests]
  B --> D[Secrets, SAST, SCA<br>IaC, CI/CD]
  D --> G1{Gate code}
  C --> E[Image + SBOM + scan]
  G1 -- OK --> E
  E --> G2{Gate image}
  G2 -- OK --> F[Publication<br>+ signature Cosign]
  F --> H[Staging Terraform<br>+ DAST ZAP]
  H --> G3{Gate staging}
  G3 -- OK --> I[Approbation<br>puis production]
  G1 & G2 & G3 -- KO --> K[Blocage + notification]
```

| Étape | Outils | Bloque à partir de |
|---|---|---|
| Secrets | Gitleaks | toute détection |
| SAST | Bandit, Semgrep | moyenne |
| SCA (dépendances) | Trivy | haute |
| IaC | Checkov (+ 3 règles maison), Hadolint | moyenne / haute |
| Workflows CI/CD | zizmor | moyenne |
| Image | Trivy | haute, si un correctif existe |
| DAST | OWASP ZAP | haute |

Les scanners produisent des rapports JSON ; seul [`security/gate.py`](security/gate.py) décide, d'après
[`security/policy.json`](security/policy.json). Un rapport manquant bloque aussi la livraison.

## Contenu

- `app/`, `tests/` : application de démonstration CourseBox et tests
- `security/` : politique, exceptions, quality gate, règles Semgrep et Checkov
- `.github/workflows/ci.yml` : le pipeline
- `infra/` : déploiement Terraform (staging et production)
- `scripts/` : vérification de signature, déploiement, épinglage des images
- `demo/` : introduction volontaire de trois failles
- [`docs/GUIDE.md`](docs/GUIDE.md) : installation, démonstration et questions du jury
- [`docs/POLITIQUE.md`](docs/POLITIQUE.md) : politique de sécurité

## Lancer l'application en local

```bash
printf 'DB_PASSWORD=%s\nSECRET_KEY=%s\n' "$(openssl rand -hex 24)" "$(openssl rand -hex 32)" > .env
docker compose up --build
```

Puis ouvrir http://localhost:8080.
