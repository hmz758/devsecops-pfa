# Guide : installer, démontrer, défendre

## 1. Installer (une fois)

Dans PowerShell **administrateur**, puis redémarrer :

```powershell
wsl --install -d Ubuntu
winget install Docker.DockerDesktop
```

Ouvrir Docker Desktop, puis Settings > Resources > WSL integration > activer Ubuntu.
Avec 16 Go de RAM, limiter WSL en créant `C:\Users\<nom>\.wslconfig` :

```ini
[wsl2]
memory=6GB
```

Le pipeline tourne chez GitHub : Terraform n'est nécessaire en local que pour l'étape 5
([instructions pour Ubuntu](https://developer.hashicorp.com/terraform/install), à suivre dans WSL).

## 2. Tester en local

Dans le terminal Ubuntu, depuis le dossier du projet, suivre « Lancer l'application en local » du README.
Créer un compte et un cours, puis arrêter avec `docker compose down`.

## 3. Mettre sur GitHub

1. Créer un dépôt **public** et vide (l'approbation avant production n'est pas offerte aux dépôts privés gratuits).
2. **Avant le premier push** : Settings > Environments > New environment > `production` > Required reviewers >
   s'ajouter. Sinon, la première mise en production part sans approbation.
3. Figer les images Docker puis pousser :

   ```bash
   bash scripts/pin-images.sh
   git init -b main && git add -A && git commit -m "Chaine CI/CD securisee"
   git remote add origin https://github.com/PSEUDO/DEPOT.git
   git push -u origin main
   ```

4. Suivre l'onglet Actions. Chaque job affiche le résumé de sa quality gate.
5. Settings > Rules > Rulesets > New branch ruleset sur `main` : exiger une pull request et les contrôles
   `Lint et tests`, `Securite du code (secrets, SAST, SCA, IaC)`, `Construction et scan de l'image`.
   À deux ou plus, exiger aussi une approbation.
6. Profil > Packages > le paquet > Package settings > rendre public (nécessaire pour l'étape 5).
7. Facultatif : ajouter les secrets `TELEGRAM_TOKEN` et `TELEGRAM_CHAT` pour être notifié des échecs.

Si le premier passage bloque sur une vraie vulnérabilité, c'est le comportement attendu : mettre à jour le
composant, ou documenter une exception. Garder la capture pour le rapport.

## 4. Démonstration

```bash
git switch -c demo/vulnerable
python3 demo/introduce_vulns.py
git commit -am "Recherche plus rapide"
git push -u origin demo/vulnerable
```

Ouvrir la pull request : la gate « code » bloque sur l'injection SQL, le secret et PyJWT. Pour prouver que
l'injection est réelle, lancer l'application depuis cette branche et mettre dans la recherche :

```text
zz' UNION SELECT id, username, left(password_hash,12), 'x', 0 FROM users --
```

Correction :

```bash
git reset --hard main
# faire une vraie petite modification, puis :
git commit -am "Correction" && git push --force
```

Un simple commit qui efface le secret ne suffit pas : Gitleaks lit l'historique, et le secret y reste. C'est un
bon point à expliquer au jury. Après la fusion : signature, staging, DAST, approbation, production.

## 5. Déployer « en production » sur le poste

Dans WSL, avec Docker et Terraform : `bash scripts/deploy.sh`, puis http://localhost:8090.
Le script vérifie la signature et refuse une image qui ne vient pas du pipeline.
Pour tout supprimer : `bash scripts/deploy.sh --destroy`.

## 6. Questions probables du jury

- **SAST, SCA, DAST ?** SAST lit notre code, SCA cherche les CVE de nos dépendances, DAST attaque l'application
  en marche. Aucun ne remplace les autres.
- **Pourquoi signer par digest et non par tag ?** Un tag peut être déplacé vers une autre image, un digest est
  l'empreinte du contenu.
- **Où est la clé de signature ?** Il n'y en a pas : GitHub prouve l'identité du workflow (OIDC), Sigstore délivre
  un certificat de courte durée et inscrit la signature dans un journal public.
- **Et si un scanner tombe en panne ?** La gate bloque : pas de rapport, pas de livraison.
- **À quoi sert le SBOM ?** À savoir en quelques minutes si on est touché par la prochaine faille type Log4Shell.
- **Pourquoi pas Vault ?** Aucun secret durable à stocker ici : jeton GitHub temporaire, signature sans clé, mots
  de passe générés par Terraform. Vault se justifie avec plusieurs services et de la rotation.
- **Pourquoi pas Kubernetes ?** Une application, un serveur. Limite assumée, voir `POLITIQUE.md`.

## 7. À conserver pour le rapport

Pour chaque passage : captures de la gate, durée du pipeline et rapports JSON (gardés 90 jours dans Actions).
Ils servent à la comparaison avant / après.
