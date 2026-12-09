"""End-to-end tests of the web app using Flask's test client (no browser, no Azure)."""

from conftest import get_csrf
from vault.content import load_missions

MISSIONS = load_missions()


def answers_for(mission, correct=True):
    data = {}
    for i, q in enumerate(mission.questions):
        idx = q.correct_index if correct else (q.correct_index + 1) % len(q.options)
        data[f"q{i}"] = str(idx)
    return data


def submit(client, mission, correct=True):
    token = get_csrf(client, f"/missions/{mission.id}")
    return client.post(f"/missions/{mission.id}", data={**answers_for(mission, correct), "csrf_token": token})


# ------------------------------------------------------------ health & basics


def test_healthz(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_readyz_reports_storage(client):
    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "storage": True, "blob_storage": True}


def test_readyz_returns_503_when_storage_is_down(client, store, monkeypatch):
    monkeypatch.setattr(store, "ping", lambda: False)
    assert client.get("/readyz").status_code == 503


def test_home_page_highlights_jargon(client):
    html = client.get("/").get_data(as_text=True)
    assert 'class="jargon"' in html
    assert 'class="term-card"' in html  # the explanation cards are on the page


def test_glossary_lists_every_category(client):
    html = client.get("/jargon-buster").get_data(as_text=True)
    for category in ["The Basics", "Security", "Money"]:
        assert category in html


def test_unknown_page_is_404(client):
    assert client.get("/does-not-exist").status_code == 404


# ------------------------------------------------------------ security


def test_security_headers_are_set(client):
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]


def test_post_without_csrf_token_is_rejected(client):
    resp = client.post("/start", data={"nickname": "Hacker"})
    assert resp.status_code == 400


def test_bad_nicknames_are_rejected(client):
    for bad in ["", "ab", "<script>alert(1)</script>", "x" * 21, "Robert'); DROP TABLE"]:
        token = get_csrf(client)
        resp = client.post("/start", data={"nickname": bad, "csrf_token": token})
        assert resp.status_code == 400, bad


def test_session_cookie_is_httponly(client):
    token = get_csrf(client)
    resp = client.post("/start", data={"nickname": "CookieCheck", "csrf_token": token})
    cookie = resp.headers["Set-Cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


# ------------------------------------------------------------ game flow


def test_missions_require_a_player(client):
    resp = client.get("/missions/1")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_mission_2_is_locked_until_mission_1_is_done(player):
    resp = player.get("/missions/2")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/map")


def test_wrong_answers_do_not_complete_a_mission(player, store):
    resp = submit(player, MISSIONS[0], correct=False)
    assert resp.status_code == 200
    assert "Not quite" in resp.get_data(as_text=True)
    with player.session_transaction() as s:
        assert store.get(s["player_id"]).completed == []


def test_correct_answers_complete_a_mission_and_save_progress(player, store):
    resp = submit(player, MISSIONS[0], correct=True)
    assert MISSIONS[0].badge_name in resp.get_data(as_text=True)
    with player.session_transaction() as s:
        assert store.get(s["player_id"]).completed == [1]
    assert player.get("/missions/2").status_code == 200


def test_full_playthrough_reaches_the_certificate(player, store):
    for m in MISSIONS:
        resp = submit(player, m, correct=True)
        assert resp.status_code == 200, m.title

    final = MISSIONS[-1]
    token = get_csrf(player, f"/missions/{final.id}")
    resp = player.post(
        f"/missions/{final.id}/ending",
        data={"ending": final.ending_choices[1].id, "csrf_token": token},
    )
    assert resp.status_code == 302

    html = player.get("/finish").get_data(as_text=True)
    assert "Certificate of completion" in html
    assert "TestNinja" in html
    with player.session_transaction() as s:
        progress = store.get(s["player_id"])
    assert progress.completed == [m.id for m in MISSIONS]
    assert progress.ending == final.ending_choices[1].id


def test_certificate_is_locked_until_all_missions_are_done(player):
    resp = player.get("/finish")
    assert resp.status_code == 302


def test_scaling_simulator_only_loads_on_mission_2(player):
    submit(player, MISSIONS[0])
    assert "scaling-sim.js" in player.get("/missions/2").get_data(as_text=True)
    assert "scaling-sim.js" not in player.get("/missions/1").get_data(as_text=True)
