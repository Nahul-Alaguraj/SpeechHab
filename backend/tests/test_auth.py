"""Accounts: signing up keeps earlier practice, and nobody gets in without the login."""
import inspect

import pytest
from fastapi.testclient import TestClient

from backend import auth, main, storage
from backend.tests.test_api import attempt, client  # noqa: F401

DEVICE, DOC_DEVICE = "device-aaaaaaaaaaaa", "t-device-aaaaaaaaaaaa"
ME = {"email": "asha@example.com", "password": "seven words"}
L = {"lang": "hi-IN"}


def sign_up(client, **extra):
    return client.post("/api/auth/signup", json={**ME, "name": "Asha", **extra})


def tries(client, user="me"):
    return client.get("/api/progress", params={"user": user, **L}).json()["attempts"]


def account_id():
    with storage.db() as con:
        return con.execute("SELECT id FROM accounts").fetchone()["id"]


def test_sign_up_brings_this_devices_practice_along(client):  # noqa: F811
    attempt(client, main.WORDS["hi-phal"], "right", user=DEVICE)
    assert client.get("/api/config").json()["account"] is None
    assert sign_up(client, device=DEVICE).status_code == 200
    assert client.get("/api/config").json()["account"] == {"email": ME["email"], "name": "Asha", "lang": "hi-IN", "setup": None}
    assert tries(client) == 1 and tries(client, DEVICE) == 0
    attempt(client, main.WORDS["hi-phal"], "right", user="me")
    phone = TestClient(main.app)
    assert phone.post("/api/auth/login", json={**ME, "email": " Asha@Example.com "}).status_code == 200
    assert tries(phone) == 2


def test_languages_and_daily_goal_follow_the_account(client):  # noqa: F811
    sign_up(client)
    for langs, minutes in ((["te-IN", "hi-IN", "te-IN"], 10), (["mr-IN"], 5)):
        assert client.post("/api/setup", json={"user": "me", "langs": langs, "minutes": minutes}).status_code == 200
        phone = TestClient(main.app)
        phone.post("/api/auth/login", json=ME)
        assert phone.get("/api/config").json()["account"]["setup"] == {"langs": list(dict.fromkeys(langs)), "minutes": minutes}


@pytest.mark.parametrize("change", [{"langs": []}, {"langs": ["xx-IN"]}, {"minutes": 7}, {"user": DEVICE}])
def test_bad_setup_is_refused(client, change):  # noqa: F811
    sign_up(client)
    assert client.post("/api/setup", json={"user": "me", "langs": ["hi-IN"], "minutes": 3, **change}).status_code in (400, 404, 422)
    assert client.get("/api/config").json()["account"]["setup"] is None


def test_without_the_box_ticked_device_practice_stays_on_the_device(client):  # noqa: F811
    attempt(client, main.WORDS["hi-phal"], "right", user=DEVICE)
    sign_up(client)
    assert tries(client) == 0 and tries(client, DEVICE) == 1


def test_an_account_id_is_not_a_key(client):  # noqa: F811
    sign_up(client)
    attempt(client, main.WORDS["hi-phal"], "right", user="me")
    stranger, theirs = TestClient(main.app), auth.ACCOUNT + account_id()
    for who in (theirs, "me"):
        assert stranger.get("/api/progress", params={"user": who, **L}).status_code == 401
        assert stranger.delete("/api/my-data", params={"user": who}).status_code == 401
        assert stranger.post("/api/feel", json={"user": who, **L, "session": "s", "score": 3}).status_code == 401
    assert stranger.get("/api/therapist/people", params={"therapist": auth.THERAPIST + account_id()}).status_code == 401
    # nor can someone claim it for their own new account
    stranger.post("/api/auth/signup", json={"email": "x@example.com", "password": "12345678", "device": theirs})
    assert tries(stranger) == 0 and tries(client) == 1


def test_every_field_that_names_a_person_is_checked():
    """A new endpoint with a plain `user: str` would skip the login check."""
    found = 0
    for module in (main, auth.guard, __import__("backend.care", fromlist=["x"])):
        for _, model in inspect.getmembers(module, inspect.isclass):
            for name in ("user", "therapist"):
                field = getattr(model, "model_fields", {}).get(name)
                if field:
                    found += 1
                    assert field.metadata, f"{model.__name__}.{name}"
    schema = main.app.openapi()["paths"]
    c = TestClient(main.app, raise_server_exceptions=False)
    for path, methods in schema.items():
        for method, spec in methods.items():
            for p in spec.get("parameters", []):
                if p["name"] in ("user", "therapist"):
                    found += 1
                    query = {q["name"]: "x" for q in spec["parameters"] if q["in"] == "query"} | {p["name"]: "acct-1"}
                    assert c.request(method, path.replace("{", "").replace("}", ""), params=query).status_code == 401, path
    assert found > 15


def test_form_fields_are_checked(client):  # noqa: F811
    form = {**L, "word_id": "hi-phal", "session": "s", "target": "hi-phal", "choices": "hi-phal", "line": "x", "kind": "onair"}
    for path in ("/api/attempt", "/api/pick/hear", "/api/line"):
        assert client.post(path, data={**form, "user": "acct-1"}).status_code == 401, path
    r = client.post("/api/family-voice", data={**L, "name": "a", "user": "acct-1"}, files={"audio": ("a.wav", b"x")})
    assert r.status_code == 401


@pytest.mark.parametrize("change", [{"password": "wrong words"}, {"email": "nobody@example.com"}])
def test_wrong_details_look_the_same(client, change):  # noqa: F811
    sign_up(client)
    r = TestClient(main.app).post("/api/auth/login", json={**ME, **change})
    assert r.status_code == 401 and r.json()["detail"] == auth.WRONG


def test_bad_sign_ups_are_refused(client):  # noqa: F811
    assert client.post("/api/auth/signup", json={**ME, "email": "asha"}).status_code == 400
    assert client.post("/api/auth/signup", json={**ME, "password": "short"}).status_code == 400
    assert sign_up(client).status_code == 200
    again = TestClient(main.app).post("/api/auth/signup", json={"email": "ASHA@example.com", "password": "another one"})
    assert again.status_code == 409 and "set-cookie" not in again.headers


def test_log_out_ends_the_login_on_the_server(client):  # noqa: F811
    sign_up(client)
    token = client.cookies[auth.COOKIE]
    client.post("/api/auth/logout")
    thief = TestClient(main.app, cookies={auth.COOKIE: token})
    assert client.get("/api/config").json()["account"] is None and thief.get("/api/config").json()["account"] is None


def test_an_old_login_expires(client):  # noqa: F811
    sign_up(client)
    with storage.db() as con:
        con.execute("UPDATE logins SET expires=1")
    assert client.get("/api/config").json()["account"] is None


def test_secrets_are_stored_scrambled_and_the_cookie_is_locked_down(client):  # noqa: F811
    r = client.post("/api/auth/signup", json=ME, headers={"x-forwarded-proto": "https"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    token = cookie.split("=", 1)[1].split(";")[0]
    with storage.db() as con:
        saved = str([dict(x) for t in ("accounts", "logins") for x in con.execute(f"SELECT * FROM {t}").fetchall()]).lower()
    assert ME["password"] not in saved and token not in saved


def test_other_websites_cannot_log_someone_in(client):  # noqa: F811
    sign_up(client)
    r = TestClient(main.app).post("/api/auth/login", json=ME, headers={"sec-fetch-site": "cross-site"})
    assert r.status_code == 403


def test_guessing_passwords_is_limited(client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("SPEECHHAB_CAP_LOGIN", "3,100")
    codes = [client.post("/api/auth/login", json=ME).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_deleting_everything_removes_the_account(client):  # noqa: F811
    sign_up(client)
    attempt(client, main.WORDS["hi-phal"], "right", user="me")
    client.post("/api/setup", json={"user": "me", "langs": ["hi-IN"], "minutes": 3})
    assert client.delete("/api/my-data", params={"user": "me"}).status_code == 200
    with storage.db() as con:
        for table in ("accounts", "logins", "attempts", "prefs"):
            assert con.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()[0] == 0, table
    assert TestClient(main.app).post("/api/auth/login", json=ME).status_code == 401


def test_a_therapist_can_sign_in_anywhere_and_keep_their_people(client):  # noqa: F811
    code = client.post("/api/invites", json={"user": DEVICE, **L}).json()["code"]
    client.post("/api/therapist/join", json={"therapist": DOC_DEVICE, "name": "Dr. Rao", "code": code})
    sign_up(client, device_therapist=DOC_DEVICE)
    laptop = TestClient(main.app)
    laptop.post("/api/auth/login", json=ME)
    assert len(laptop.get("/api/therapist/people", params={"therapist": "me"}).json()) == 1
    second = client.post("/api/invites", json={"user": "me", **L}).json()["code"]
    other = TestClient(main.app)
    other.post("/api/auth/signup", json={"email": "rao@example.com", "password": "12345678"})
    assert other.post("/api/therapist/join", json={"therapist": "me", "name": "Rao", "code": second}).status_code == 200


def test_pages_open(client):  # noqa: F811
    assert all(client.get(p).status_code == 200 for p in ("/", "/login", "/signup", "/app", "/therapist"))
