"""Analytics dashboard: locked behind a login, and the numbers add up."""

from conftest import ADMIN_PASSWORD, get_csrf
from vault.admin import summarize
from vault.content import load_missions


def login(client, username="admin", password=ADMIN_PASSWORD):
    token = get_csrf(client, "/admin/login")
    return client.post("/admin/login", data={"username": username, "password": password, "csrf_token": token})


def test_dashboard_requires_login(client):
    resp = client.get("/admin/")
    assert resp.status_code == 302
    assert "/admin/login" in resp.headers["Location"]


def test_wrong_password_is_refused(client):
    assert login(client, password="nope").status_code == 401
    assert client.get("/admin/").status_code == 302


def test_correct_login_shows_dashboard(client):
    assert login(client).status_code == 302
    html = client.get("/admin/").get_data(as_text=True)
    assert "How students are doing" in html


def test_password_guessing_is_locked_out(client):
    for _ in range(5):
        login(client, password="guess")
    assert login(client).status_code == 429  # even the right password, while locked


def test_login_cannot_redirect_to_another_site(client):
    token = get_csrf(client, "/admin/login")
    resp = client.post(
        "/admin/login?next=https://evil.example.com",
        data={"username": "admin", "password": ADMIN_PASSWORD, "csrf_token": token},
    )
    assert resp.headers["Location"].endswith("/admin/")


def test_dashboard_disabled_when_no_password_configured(client, app):
    app.config["ADMIN_PASSWORD"] = ""
    assert client.get("/admin/login").status_code == 503


def test_playing_the_game_shows_up_in_the_numbers(player, events):
    from test_app import MISSIONS, submit

    submit(player, MISSIONS[0], correct=False)
    submit(player, MISSIONS[0], correct=True)
    stats = summarize(events.since(30), 30)
    assert stats["players"] == 1
    assert stats["per_mission"][0]["attempts"] == 2
    assert stats["per_mission"][0]["rate"] == 50


def test_hardest_questions_are_ranked_lowest_first():
    missions = load_missions()
    events = [{"type": "answer", "mission": 1, "question": 0, "correct": c, "day": "x"} for c in (True, True, True)]
    events += [{"type": "answer", "mission": 2, "question": 1, "correct": c, "day": "x"} for c in (False, False, True)]
    hardest = summarize(events, 7)["hardest"]
    assert hardest[0]["prompt"] == missions[1].questions[1].prompt
    assert hardest[0]["rate"] == 33


def test_jargon_beacon_counts_each_word_once_per_visitor(client, events):
    for _ in range(3):
        client.post("/api/jargon-open", data="load-balancer", content_type="text/plain")
    client.post("/api/jargon-open", data="not-a-real-term", content_type="text/plain")
    opens = [e for e in events.since(1) if e["type"] == "jargon_open"]
    assert [e["term"] for e in opens] == ["load-balancer"]


def test_events_never_contain_nicknames(player, events):
    from test_app import MISSIONS, submit

    submit(player, MISSIONS[0])
    assert "TestNinja" not in str(events.since(1))
