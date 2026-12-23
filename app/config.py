"""Configuration lue uniquement depuis l'environnement : aucun secret dans le code."""

import os


def load() -> dict:
    missing = [k for k in ("DATABASE_URL", "SECRET_KEY") if not os.environ.get(k)]
    if missing:
        raise RuntimeError(f"Variables d'environnement manquantes : {', '.join(missing)}")
    return {
        "DATABASE_URL": os.environ["DATABASE_URL"],
        "SECRET_KEY": os.environ["SECRET_KEY"],
        # A mettre a "false" uniquement en HTTP local (staging du runner, poste de dev).
        "SESSION_COOKIE_SECURE": os.environ.get("COOKIE_SECURE", "true").lower() != "false",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Strict",
        "MAX_CONTENT_LENGTH": 64 * 1024,
    }
