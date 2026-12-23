import os
import uuid

import pytest

from app.config import load
from app.db import init_schema
from app.main import create_app

URL = os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="DATABASE_URL non defini")
PASSWORD = "un-mot-de-passe-de-test"


@pytest.fixture(scope="module")
def app():
    init_schema(URL)
    return create_app({"DATABASE_URL": URL, "SECRET_KEY": uuid.uuid4().hex, "TESTING": True})


@pytest.fixture
def client(app):
    return app.test_client()


def signup(client):
    name = "u" + uuid.uuid4().hex[:12]
    response = client.post("/api/register", json={"username": name, "password": PASSWORD})
    assert response.status_code == 201
    return name


def add_course(client, title):
    response = client.post("/api/courses", json={"title": title, "description": "x"})
    assert response.status_code == 201
    return response.json["id"]


def test_health_and_headers(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert client.get("/healthz").json == {"status": "ok"}


def test_register_login_logout(client):
    name = signup(client)
    credentials = {"username": name, "password": PASSWORD}
    assert client.post("/api/register", json=credentials).status_code == 409
    assert client.post("/api/logout").status_code == 204
    assert client.post("/api/courses", json={"title": "a", "description": "b"}).status_code == 401
    assert client.post("/api/login", json={**credentials, "password": "faux"}).status_code == 401
    assert client.post("/api/login", json=credentials).status_code == 200


@pytest.mark.parametrize(
    "payload",
    [
        {},
        [],
        {"username": "ab", "password": PASSWORD},
        {"username": "abcd", "password": "court"},
        {"username": 5, "password": PASSWORD},
    ],
)
def test_register_rejects_bad_input(client, payload):
    assert client.post("/api/register", json=payload).status_code == 400


def test_form_post_is_refused(client):
    """Un formulaire d'un autre site ne peut pas envoyer de JSON : protection CSRF."""
    assert client.post("/api/login", data={"username": "a"}).status_code == 415


def test_courses_search_and_enrol(client):
    signup(client)
    title = "Cours " + uuid.uuid4().hex
    course = add_course(client, title)
    assert client.post(f"/api/courses/{course}/enrol").status_code == 204
    assert client.post(f"/api/courses/{course}/enrol").status_code == 409
    rows = client.get("/api/courses", query_string={"q": title}).json
    assert [(r["id"], r["enrolled"]) for r in rows] == [(course, 1)]


def test_search_is_not_injectable(client):
    signup(client)
    add_course(client, "visible")
    assert client.get("/api/courses", query_string={"q": "' OR '1'='1"}).json == []


def test_cannot_delete_someone_elses_course(app):
    owner, other = app.test_client(), app.test_client()
    signup(owner)
    signup(other)
    course = add_course(owner, "prive")
    assert other.delete(f"/api/courses/{course}").status_code == 404
    assert owner.delete(f"/api/courses/{course}").status_code == 204


def test_huge_id_is_not_a_server_error(client):
    signup(client)
    assert client.delete("/api/courses/" + "9" * 40).status_code == 404


def test_config_requires_secrets(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        load()
