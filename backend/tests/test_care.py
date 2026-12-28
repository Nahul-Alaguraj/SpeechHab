"""Who can see whose results. Everything here is about saying no."""
import time

import pytest

from backend import care, main, storage
from backend.tests.test_api import attempt, client  # noqa: F401

ME, OTHER, DOC, DOC2 = "person-aaaaaaaa", "person-bbbbbbbb", "therapist-aaaaaaaaaa", "therapist-bbbbbbbbbb"
L = {"lang": "hi-IN"}


def invite(client, user=ME):
    return client.post("/api/invites", json={"user": user, **L}).json()["code"]


def join(client, code, who=DOC, name="Dr. Rao"):
    return client.post("/api/therapist/join", json={"therapist": who, "name": name, "code": code})


def link_up(client, user=ME, who=DOC):
    join(client, invite(client, user), who)
    link = client.get("/api/people", params={"user": user, **L}).json()["therapists"][-1]["id"]
    client.post(f"/api/care/{link}/answer", json={"user": user, "yes": True})
    return link


def see(client, link, who=DOC):
    return client.get(f"/api/therapist/people/{link}", params={"therapist": who})


def test_share_link_is_read_only_and_hides_the_device_id(client):  # noqa: F811
    attempt(client, main.WORDS["hi-phal"], "right", user=ME)
    token = client.post("/api/shares", json={"user": ME, **L}).json()["token"]
    r = client.get(f"/api/shared/{token}")
    assert r.json()["progress"]["attempts"] == 1 and ME not in r.text
    client.delete("/api/my-data", params={"user": token})  # the token is not a key to anything else
    assert client.get(f"/api/shared/{token}").json()["progress"]["attempts"] == 1


def test_share_link_can_be_turned_off_and_expires(client, monkeypatch):  # noqa: F811
    first, second = (client.post("/api/shares", json={"user": ME, **L}).json()["token"] for _ in range(2))
    newest = client.get("/api/people", params={"user": ME, **L}).json()["shares"][0]["id"]
    assert client.delete(f"/api/shares/{newest}", params={"user": OTHER}).status_code == 404
    assert client.delete(f"/api/shares/{newest}", params={"user": ME}).status_code == 200
    assert client.get(f"/api/shared/{second}").status_code == 404
    later = time.time() + care.SHARE_DAYS * 86400 + 1
    monkeypatch.setattr(care.time, "time", lambda: later)
    assert client.get(f"/api/shared/{first}").status_code == 404


def test_therapist_sees_nothing_before_the_person_says_yes(client):  # noqa: F811
    assert join(client, invite(client)).status_code == 200
    asked = client.get("/api/path", params={"user": ME, **L}).json()["requests"]
    assert asked[0]["name"] == "Dr. Rao"
    assert see(client, asked[0]["id"]).status_code == 404
    client.post(f"/api/care/{asked[0]['id']}/answer", json={"user": OTHER, "yes": True})  # only the person can agree
    assert see(client, asked[0]["id"]).status_code == 404
    client.post(f"/api/care/{asked[0]['id']}/answer", json={"user": ME, "yes": True})
    seen = see(client, asked[0]["id"])
    assert seen.status_code == 200 and ME not in seen.text


def test_a_code_works_once_and_only_for_a_day(client, monkeypatch):  # noqa: F811
    code = invite(client)
    assert join(client, code.lower()).status_code == 200 and join(client, code, DOC2).status_code == 404
    code, later = invite(client, OTHER), time.time() + care.INVITE_HOURS * 3600 + 1
    monkeypatch.setattr(care.time, "time", lambda: later)
    assert join(client, code).status_code == 404


def test_two_therapists_are_separate_and_either_can_be_removed(client):  # noqa: F811
    a, b = link_up(client), link_up(client, who=DOC2)
    assert see(client, a, DOC2).status_code == 404 and see(client, b).status_code == 404
    client.post(f"/api/care/{a}/answer", json={"user": ME, "yes": False})
    assert see(client, a).status_code == 404 and see(client, b, DOC2).status_code == 200


def test_plan_reaches_the_person_and_private_notes_do_not(client):  # noqa: F811
    link = link_up(client)
    client.post(f"/api/therapist/people/{link}/notes", json={"therapist": DOC, "label": "A.", "private": "secret note"})
    bad = {"therapist": DOC, "units": ["no-such-sound"], "sessions": 3}
    assert client.post(f"/api/therapist/people/{link}/plan", json=bad).status_code == 400
    client.post(f"/api/therapist/people/{link}/plan", json={"therapist": DOC, "units": ["sibilants"], "sessions": 4, "note": "Slowly."})
    mine = client.get("/api/path", params={"user": ME, **L})
    assert mine.json()["plan"] == {"name": "Dr. Rao", "units": ["sibilants"], "sessions": 4, "note": "Slowly."}
    assert "secret note" not in mine.text + client.get("/api/people", params={"user": ME, **L}).text
    assert client.post(f"/api/therapist/people/{link}/plan", json={**bad, "therapist": DOC2}).status_code == 404


def test_deleting_my_data_ends_all_access(client):  # noqa: F811
    link, token = link_up(client), client.post("/api/shares", json={"user": ME, **L}).json()["token"]
    client.delete("/api/my-data", params={"user": ME})
    assert see(client, link).status_code == 404 and client.get(f"/api/shared/{token}").status_code == 404
    with storage.db() as con:
        assert con.execute("SELECT COUNT(*) FROM care").fetchone()[0] == con.execute("SELECT COUNT(*) FROM care_log").fetchone()[0] == 0


def test_demo_therapist_is_made_up_and_read_only(client):  # noqa: F811
    people = client.get("/api/therapist/people", params={"therapist": "demo"}).json()
    assert len(people) == 3 and all("(demo)" in p["label"] for p in people)
    assert see(client, "demo-1", "demo").json()["progress"]["sample"]
    assert client.post("/api/therapist/people/demo-1/plan", json={"therapist": "demo", "units": []}).status_code == 404


def test_guessing_codes_is_limited(client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("SPEECHHAB_CAP_LINK", "3,100")
    assert [join(client, "ABCD-EFGH").status_code for _ in range(4)] == [404, 404, 404, 429]


def test_a_therapists_private_notes_are_saved_and_stay_private(client):  # noqa: F811
    link = link_up(client)
    r = client.post(f"/api/therapist/people/{link}/notes", json={"therapist": DOC, "label": "A.", "private": "tires quickly"})
    assert r.status_code == 200
    assert (see(client, link).json()["label"], see(client, link).json()["private"]) == ("A.", "tires quickly")
    assert "tires quickly" not in client.get("/api/path", params={"user": ME, **L}).text
