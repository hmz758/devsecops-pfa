"""CourseBox : application de demonstration (interface web + API JSON + PostgreSQL)."""

import re
from functools import wraps

import psycopg
from flask import Flask, jsonify, request, send_from_directory, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from app import config, db

USERNAME = re.compile(r"[A-Za-z0-9_.-]{3,32}")
# Verifie meme quand l'utilisateur n'existe pas, pour ne pas reveler les comptes par le temps.
DUMMY_HASH = generate_password_hash("compte-inexistant")


def error(message: str, status: int):
    return jsonify(error=message), status


def body(*fields: str) -> dict | None:
    """Champs texte attendus dans le JSON, ou None si l'un d'eux est absent."""
    data = request.get_json()
    if not isinstance(data, dict):
        return None
    values = {f: data.get(f) for f in fields}
    if not all(isinstance(v, str) and v.strip() and "\x00" not in v for v in values.values()):
        return None
    return values


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            return error("Authentification requise", 401)
        return view(*args, **kwargs)

    return wrapper


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(overrides if overrides is not None else config.load())
    app.teardown_appcontext(db.close)

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return error(exc.name, exc.code)

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/healthz")
    def healthz():
        try:
            db.get().execute("SELECT 1")
        except psycopg.Error:
            return error("Base de donnees indisponible", 503)
        return jsonify(status="ok")

    @app.post("/api/register")
    def register():
        data = body("username", "password")
        if data is None or not USERNAME.fullmatch(data["username"]):
            return error("Nom invalide (3 a 32 caracteres : lettres, chiffres, _ . -)", 400)
        if not 12 <= len(data["password"]) <= 128:
            return error("Le mot de passe doit contenir de 12 a 128 caracteres", 400)
        try:
            user = (
                db.get()
                .execute(
                    "INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING id",
                    (data["username"], generate_password_hash(data["password"])),
                )
                .fetchone()
            )
        except psycopg.errors.UniqueViolation:
            return error("Nom deja utilise", 409)
        session.clear()
        session["uid"] = user["id"]
        return jsonify(username=data["username"]), 201

    @app.post("/api/login")
    def login():
        data = body("username", "password")
        if data is None:
            return error("Champs manquants", 400)
        user = (
            db.get()
            .execute(
                "SELECT id, username, password_hash FROM users WHERE username = %s",
                (data["username"],),
            )
            .fetchone()
        )
        valid = check_password_hash(
            user["password_hash"] if user else DUMMY_HASH, data["password"][:128]
        )
        if not user or not valid:
            return error("Identifiants incorrects", 401)
        session.clear()
        session["uid"] = user["id"]
        return jsonify(username=user["username"])

    @app.post("/api/logout")
    def logout():
        session.clear()
        return "", 204

    @app.get("/api/courses")
    def list_courses():
        search = request.args.get("q", "").replace("\x00", "")[:100]
        rows = (
            db.get()
            .execute(
                "SELECT c.id, c.title, c.description, u.username AS author, "
                "(SELECT count(*) FROM enrolments e WHERE e.course_id = c.id) AS enrolled "
                "FROM courses c JOIN users u ON u.id = c.author_id "
                "WHERE c.title ILIKE %s ORDER BY c.id DESC LIMIT 100",
                (f"%{search}%",),
            )
            .fetchall()
        )
        return jsonify(rows)

    @app.post("/api/courses")
    @login_required
    def create_course():
        data = body("title", "description")
        if data is None or len(data["title"]) > 120 or len(data["description"]) > 2000:
            return error("Titre (120 max) et description (2000 max) obligatoires", 400)
        row = (
            db.get()
            .execute(
                "INSERT INTO courses (title, description, author_id) VALUES (%s, %s, %s) "
                "RETURNING id",
                (data["title"].strip(), data["description"].strip(), session["uid"]),
            )
            .fetchone()
        )
        return jsonify(id=row["id"]), 201

    @app.delete("/api/courses/<int(max=2147483647):course_id>")
    @login_required
    def delete_course(course_id: int):
        # Le filtre sur author_id empeche de supprimer le cours d'un autre utilisateur (IDOR).
        done = db.get().execute(
            "DELETE FROM courses WHERE id = %s AND author_id = %s",
            (course_id, session["uid"]),
        )
        return ("", 204) if done.rowcount else error("Cours introuvable", 404)

    @app.post("/api/courses/<int(max=2147483647):course_id>/enrol")
    @login_required
    def enrol(course_id: int):
        done = db.get().execute(
            "INSERT INTO enrolments (user_id, course_id) "
            "SELECT %s, id FROM courses WHERE id = %s ON CONFLICT DO NOTHING",
            (session["uid"], course_id),
        )
        return ("", 204) if done.rowcount else error("Cours introuvable ou deja suivi", 409)

    return app
