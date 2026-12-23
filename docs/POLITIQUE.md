# Politique de sécurité du pipeline

## Seuils

Les seuils sont dans `security/policy.json`. Une vulnérabilité au-dessus du seuil bloque la livraison.
Une vulnérabilité d'image sans correctif disponible est signalée mais ne bloque pas : l'équipe ne peut rien
corriger. Le scan hebdomadaire la bloquera dès qu'un correctif sortira.

Le champ `mode` accepte `audit` (tout est signalé, rien n'est bloqué) ou `block`. On commence en audit sur un
projet existant, puis on passe en `block`.

## Délais de correction visés

| Sévérité | Délai |
|---|---|
| Critique | 2 jours |
| Haute | 7 jours |
| Moyenne | 30 jours |
| Basse | au fil de l'eau |

## Secrets

Un secret poussé est considéré comme compromis : **le révoquer d'abord**, puis nettoyer l'historique.
Aucune exception, sauf faux positif démontré.

## Faux positifs et exceptions

Une exception s'ajoute dans `security/exceptions.json`, par pull request relue :

```json
[
  {
    "tool": "trivy-deps",
    "id": "CVE-2026-00000",
    "where": "nom-du-paquet",
    "reason": "Fonction vulnérable non utilisée",
    "owner": "nom du responsable",
    "created": "2027-01-10",
    "expires": "2027-02-10"
  }
]
```

Tous les champs sont obligatoires, la durée maximale est de 90 jours, et une exception expirée bloque le pipeline.

## Protection de la chaîne

| Risque (OWASP Top 10 CI/CD) | Mesure |
|---|---|
| CICD-SEC-1 Contrôle de flux insuffisant | Branche `main` protégée, approbation avant production |
| CICD-SEC-3 Dépendances détournées | Versions et empreintes figées (`--require-hashes`), délai de 7 jours sur les mises à jour |
| CICD-SEC-4 Exécution de pipeline empoisonné | Les jobs qui exécutent le code n'ont qu'un accès en lecture |
| CICD-SEC-5 Droits excessifs | `permissions: {}` par défaut, droits accordés job par job |
| CICD-SEC-6 Hygiène des secrets | Gitleaks, jeton GitHub temporaire, signature sans clé (OIDC) |
| CICD-SEC-8 Services tiers | Actions figées par empreinte de commit |
| CICD-SEC-9 Intégrité des artefacts | Image signée (Cosign), SBOM attesté, vérification avant chaque déploiement |

Limite connue : la signature est vérifiée par les scripts de déploiement. Une personne ayant un accès direct à
Docker sur la machine peut la contourner ; sur Kubernetes, Kyverno l'imposerait à l'admission.
