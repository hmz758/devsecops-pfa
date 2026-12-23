"""Introduit volontairement trois failles, pour montrer que le pipeline bloque la livraison.

A lancer sur une branche jetable :
    git switch -c demo/vulnerable && python demo/introduce_vulns.py
Retour arriere : git restore .
"""

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def replace(name: str, old: str, new: str) -> None:
    path = ROOT / name
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise SystemExit(f"{name} a change : texte attendu introuvable, rien n'a ete modifie ici")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


# 1. SAST : injection SQL dans la recherche.
replace(
    "app/main.py",
    '"WHERE c.title ILIKE %s ORDER BY c.id DESC LIMIT 100",\n                (f"%{search}%",),',
    "f\"WHERE c.title ILIKE '%{search}%' ORDER BY c.id DESC LIMIT 100\"",
)
# 2. Secrets : fausse cle, aleatoire et sans valeur, ecrite en dur dans le code.
replace(
    "app/config.py",
    "import os\n",
    f'import os\n\nPAYMENT_API_KEY = "{secrets.token_hex(20)}"\n',
)
# 3. SCA : version de PyJWT touchee par CVE-2022-29217 (severite haute).
with (ROOT / "requirements.txt").open("a", encoding="utf-8", newline="\n") as f:
    f.write(
        "pyjwt==2.3.0 \\\n"
        "    --hash=sha256:e0c4bb8d9f0af0c7f5b1ec4c5036309617d03d56932877f2f7a0beeb5318322f\n"
    )
print("3 failles introduites : injection SQL, secret en dur, dependance vulnerable")
