from __future__ import annotations

import logging
import re
import uuid
from itertools import groupby

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from .content import get_mission, load_glossary, load_missions
from .store import Progress, ProgressStore

bp = Blueprint("vault", __name__)
log = logging.getLogger("vault")

CATEGORY_ORDER = ["The Basics", "Computing", "Storage", "Networking", "Security", "Money", "Monitoring"]
NICKNAME_RE = re.compile(r"^[A-Za-z0-9 _-]{3,20}$")


def _store() -> ProgressStore:
    return current_app.extensions["store"]


def _events():
    return current_app.extensions["events"]


def _current_player() -> Progress | None:
    player_id = session.get("player_id")
    if not player_id:
        return None
    return _store().get(player_id)


def _is_unlocked(mission_id: int, progress: Progress) -> bool:
    return mission_id == 1 or (mission_id - 1) in progress.completed


# ---------------------------------------------------------------- pages


@bp.get("/")
def index():
    return render_template("index.html", player=_current_player(), missions=load_missions())


@bp.post("/start")
def start():
    nickname = request.form.get("nickname", "").strip()
    if not NICKNAME_RE.fullmatch(nickname):
        error = "Pick a nickname with 3-20 letters, numbers, spaces, dashes or underscores."
        return render_template("index.html", player=None, missions=load_missions(), error=error), 400

    progress = Progress(player_id=uuid.uuid4().hex, nickname=nickname)
    _store().save(progress)
    session.clear()
    session["player_id"] = progress.player_id
    session.permanent = True
    log.info("player_started", extra={"player_id": progress.player_id})
    _events().record("player_started", player_id=progress.player_id)
    return redirect(url_for("vault.mission_map"))


@bp.post("/restart")
def restart():
    session.clear()
    return redirect(url_for("vault.index"))


@bp.get("/map")
def mission_map():
    player = _current_player()
    if not player:
        return redirect(url_for("vault.index"))
    missions = load_missions()
    statuses = {
        m.id: "done" if m.id in player.completed else ("open" if _is_unlocked(m.id, player) else "locked")
        for m in missions
    }
    return render_template("map.html", player=player, missions=missions, statuses=statuses)


@bp.get("/missions/<int:mission_id>")
def mission(mission_id: int):
    player = _current_player()
    if not player:
        return redirect(url_for("vault.index"))
    m = get_mission(mission_id) or abort(404)
    if not _is_unlocked(m.id, player):
        return redirect(url_for("vault.mission_map"))
    return render_template("mission.html", player=player, mission=m, total=len(load_missions()))


@bp.post("/missions/<int:mission_id>")
def submit_mission(mission_id: int):
    player = _current_player()
    if not player:
        return redirect(url_for("vault.index"))
    m = get_mission(mission_id) or abort(404)
    if not _is_unlocked(m.id, player):
        return redirect(url_for("vault.mission_map"))

    results = []
    for i, question in enumerate(m.questions):
        raw = request.form.get(f"q{i}", "")
        chosen = int(raw) if raw.isdigit() and int(raw) < len(question.options) else None
        results.append(
            {
                "question": question,
                "chosen": chosen,
                "correct": chosen == question.correct_index,
                "feedback": question.options[chosen].feedback if chosen is not None else "You skipped this one.",
            }
        )
    passed = all(r["correct"] for r in results)
    newly_completed = passed and m.id not in player.completed
    if newly_completed:
        player.completed.append(m.id)
        _store().save(player)
    _events().record(
        "mission_submitted",
        player_id=player.player_id,
        mission=m.id,
        passed=passed,
        score=sum(r["correct"] for r in results),
    )
    for i, r in enumerate(results):
        _events().record("answer", mission=m.id, question=i, correct=r["correct"])
    log.info(
        "mission_submitted",
        extra={
            "player_id": player.player_id,
            "mission": m.id,
            "score": sum(r["correct"] for r in results),
            "out_of": len(results),
            "passed": passed,
        },
    )
    next_mission = get_mission(m.id + 1)
    return render_template(
        "result.html",
        player=player,
        mission=m,
        results=results,
        passed=passed,
        newly_completed=newly_completed,
        next_mission=next_mission,
    )


@bp.post("/missions/<int:mission_id>/ending")
def choose_ending(mission_id: int):
    player = _current_player()
    if not player:
        return redirect(url_for("vault.index"))
    m = get_mission(mission_id) or abort(404)
    choice_ids = {c.id for c in m.ending_choices}
    choice = request.form.get("ending", "")
    if m.id not in player.completed or choice not in choice_ids:
        return redirect(url_for("vault.mission", mission_id=m.id))
    player.ending = choice
    _store().save(player)
    log.info("ending_chosen", extra={"player_id": player.player_id, "ending": choice})
    _events().record("ending_chosen", player_id=player.player_id, ending=choice)
    return redirect(url_for("vault.finish"))


@bp.get("/finish")
def finish():
    player = _current_player()
    if not player:
        return redirect(url_for("vault.index"))
    missions = load_missions()
    if len(player.completed) < len(missions):
        return redirect(url_for("vault.mission_map"))
    final = missions[-1]
    ending = next((c for c in final.ending_choices if c.id == player.ending), None)
    return render_template(
        "finish.html",
        player=player,
        missions=missions,
        ending=ending,
        term_count=len(load_glossary()),
    )


@bp.get("/jargon-buster")
def glossary():
    order = {c: i for i, c in enumerate(CATEGORY_ORDER)}
    terms = sorted(load_glossary(), key=lambda t: (order.get(t.category, 99), t.term.lower()))
    grouped = [(cat, list(items)) for cat, items in groupby(terms, key=lambda t: t.category)]
    return render_template("glossary.html", player=_current_player(), grouped=grouped)


@bp.get("/behind-the-scenes")
def behind_the_scenes():
    cfg = current_app.config
    version = cfg["APP_VERSION"]
    build = {
        "version": version,
        "short": version[:7],
        "time": cfg["BUILD_TIME"],
        "run_url": cfg["BUILD_RUN_URL"],
        "commit_url": f"{cfg['REPO_URL']}/commit/{version}" if cfg["REPO_URL"] and version != "dev" else "",
        "repo_url": cfg["REPO_URL"],
    }
    return render_template("behind.html", player=_current_player(), build=build)


@bp.post("/api/jargon-open")
def jargon_open():
    """Counts which scary words students tap (for the dashboard). Anonymous; once per word per visitor."""
    term = (request.get_data(as_text=True) or "")[:60].strip()
    if term not in current_app.extensions["jargon"].terms:
        return "", 204
    seen = session.get("jb_seen", [])
    if term not in seen:
        session["jb_seen"] = [*seen, term][-60:]
        _events().record("jargon_open", term=term)
    return "", 204


# ---------------------------------------------------------------- health


@bp.get("/healthz")
def healthz():
    """Liveness: the web server is up and answering."""
    return jsonify(status="ok", version=current_app.config["APP_VERSION"])


@bp.get("/readyz")
def readyz():
    """Readiness: the app can reach its database (Azure Table Storage)."""
    ok = _store().ping()
    sb = current_app.extensions["sandbox"]
    blob_ok = sb.blobs.ping() if sb.enabled else None  # None = sandbox not provisioned
    healthy = ok and blob_ok is not False
    return jsonify(status="ok" if healthy else "degraded", storage=ok, blob_storage=blob_ok), (200 if healthy else 503)


# ---------------------------------------------------------------- errors


@bp.app_errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, message="This page got deleted... or did it?"), 404


@bp.app_errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, message=e.description), 400


@bp.app_errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, message="That's not yours to see. (Least privilege!)"), 403


@bp.app_errorhandler(429)
def too_many(_e):
    return render_template("error.html", code=429, message="Slow down! Too many tries. Wait a bit and try again."), 429


@bp.app_errorhandler(413)
def too_large(_e):
    return render_template("error.html", code=413, message="That file is too big. Photos can be up to 8 MB."), 413


@bp.app_errorhandler(500)
def server_error(_e):
    log.exception("Unhandled error")
    return render_template("error.html", code=500, message="Something broke on our end. It's been logged."), 500
