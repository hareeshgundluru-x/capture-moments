import json
import re
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
from unittest.mock import Mock

import pytest

from app import domain as d
from app import outbox
from app.events import Structured
from app.store import Conflict

from .test_market import HOURS, PASSWORD, details, login, request_booking, signup


def test_resubmit_after_cancel(market, app):
    _, _, c, p, _ = market
    url = f"/photographers/{p['id']}/request"
    data = details(p)
    data["proof"] = re.search(
        'name="proof" value="([^"]+)"', c.post(url, data=data).text
    )[1]
    first = c.post(url, data=data).location
    assert first and c.post(url, data=data).location == first
    assert c.post(first, data={"status": "CANCELLED"}).status_code == 302
    assert c.post(url, data=data).location == first
    assert len(app.db.query("BOOKING")) == 1
    assert request_booking(c, p) != first
    assert len(app.notify.events) == 3


def test_parallel_overlap_and_rollback(market, app):
    _, _, _, p, user = market
    db = app.db
    before = deepcopy(p)
    first = deepcopy(p)
    first["slots"] = {}
    db.save(first)
    stale = deepcopy(first)
    d.schedule(first, HOURS, "UTC")
    d.schedule(stale, dict(HOURS, start="11:00", end="13:00"), "UTC")
    db.save(first)
    with pytest.raises(Conflict):
        db.save(stale)
    assert db.get(p["id"])["slots"] == first["slots"]
    with pytest.raises(Conflict):
        d.reserve(db, app.notify, before, user, d.quote(before, user, details(before)))
    assert not db.query("BOOKING") and not db.query("OUTBOX") and not app.notify.events
    assert len(d.available(db.get(p["id"]))) == 2


def test_same_time_different_studios(market, app):
    _, _, _, p, user = market
    second = signup(app, "PHOTOGRAPHER", "newstudio")
    for k in ("slots", "packages", "categories", "active"):
        second[k] = deepcopy(p[k])
    app.db.save(second)

    def reserve(profile):
        return d.reserve(
            app.db, app.notify, profile, user, d.quote(profile, user, details(profile))
        )

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(reserve, [p, second])
    assert a["start"] == b["start"] and a["id"] != b["id"]
    assert len(app.db.query(user["id"], "client")) == 2


def test_expiry_and_mismatched_hold(app, market, monkeypatch):
    _, s, c, p, _ = market
    path = request_booking(c, p)
    record = app.db.get(p["id"])
    slot = record["slots"][min(p["slots"])]
    bid = slot["held"]
    slot["held"] = "another"
    app.db.save(record)
    assert s.post(path, data={"status": "REJECTED"}).status_code == 400
    monkeypatch.setattr(d, "now", lambda: "2038-01-01T00:00:00+00:00")
    assert d.expire_requests(app.db, app.notify) == 0
    slot["held"] = bid
    app.db.save(record)
    assert app.test_cli_runner().invoke(args=["expire-requests"]).exit_code == 0
    assert app.db.get(bid)["status"] == "REJECTED"
    assert "held" not in app.db.get(p["id"])["slots"][min(p["slots"])]
    assert d.expire_requests(app.db, app.notify) == 0


def test_worker_retries_and_claims(market, app, monkeypatch):
    _, _, c, p, _ = market
    sender = Mock(side_effect=[RuntimeError("offline"), False, True])
    monkeypatch.setattr(app.notify, "send", sender)
    path = request_booking(c, p)
    bid = path.split("/")[-1]
    assert app.db.get(bid)["status"] == "PENDING"
    item = app.db.query("OUTBOX")[0]
    delay = (
        datetime.fromisoformat(item["due"]) - datetime.fromisoformat(item["updated"])
    ).total_seconds()
    assert 25 < delay <= 30
    assert item["attempts"] == 1 and item["state"] == "retry"
    assert outbox.process(app.db, app.notify, 10) == 0

    def due():
        row = app.db.get(item["id"])
        row["due"] = "2000"
        app.db.save(row)
        return row

    row = due()
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda x: outbox.deliver(app.db, app.notify, x),
                [deepcopy(row), deepcopy(row)],
            )
        )
    assert sorted(results) == [False, True]
    retry = app.db.get(row["id"])
    delay = (
        datetime.fromisoformat(retry["due"]) - datetime.fromisoformat(retry["updated"])
    ).total_seconds()
    assert 55 < delay <= 60
    assert sender.call_count == 2
    due()
    cli = app.test_cli_runner()
    assert cli.invoke(args=["process-notifications"]).exit_code == 0
    assert "requested test" in cli.invoke(args=["notification-history", bid]).output
    assert sender.call_count == 3 and not app.db.query("OUTBOX")
    assert len(app.db.query("DELIVERED")[0]["history"]) == 3
    assert outbox.process(app.db, app.notify, 10) == 0


def test_sns_deferred_failure(market, app, monkeypatch):
    _, _, c, p, _ = market
    monkeypatch.setattr(app.notify, "mode", "sns")
    monkeypatch.setattr(app.notify, "max_attempts", 1)
    sender = Mock(return_value=False)
    monkeypatch.setattr(app.notify, "send", sender)
    path = request_booking(c, p)
    sender.assert_not_called()
    assert outbox.process(app.db, app.notify, 1) == 1
    assert app.db.query("FAILED")[0]["state"] == "exhausted"
    assert "PENDING" in c.get(path).text
    assert outbox.process(app.db, app.notify, 1) == 0


def test_anonymous_and_cross_studio(app, market):
    a, studio, _, p, _ = market
    anonymous = app.test_client()
    for path in ["/dashboard", "/account", "/schedule", "/admin", "/bookings/example"]:
        assert anonymous.get(path).status_code == 302
    assert anonymous.post("/schedule", data=HOURS).status_code == 302
    rival = signup(app, "PHOTOGRAPHER", "rival")
    a.post("/admin/users/" + rival["id"], data={"state": "activate"})
    other = login(app, "rival")
    assert (
        other.post(
            "/schedule",
            data={"action": "remove", "id": p["id"], "start": min(p["slots"])},
        ).status_code
        == 400
    )
    assert app.db.get(p["id"])["slots"] == p["slots"]
    assert (
        studio.post(
            "/account", data={"name": "<script>alert(1)</script>", "role": "ADMIN"}
        ).status_code
        == 302
    )
    assert "<script>alert(1)" not in studio.get("/account").text
    assert studio.get("/admin").status_code == 403


def test_log_redaction_session_and_redirect(app, caplog):
    signup(app, "CLIENT", "guest")
    c = app.test_client()
    r = c.post(
        "/login?next=https://example.com",
        data={"email": "guest@example.com", "password": PASSWORD},
    )
    assert r.location == "/dashboard"
    cookie = c.get_cookie("session").value
    assert "Expires=" in r.headers["Set-Cookie"]
    c.post("/logout")
    c.set_cookie("session", cookie)
    assert c.get("/account").status_code == 302
    messages = [
        Structured().format(record)
        for record in caplog.records
        if record.name == "capture"
    ]
    assert not any(
        v in "".join(messages) for v in (cookie, PASSWORD, "guest@example.com")
    )
    assert any(
        json.loads(m)["status"] == 302 and json.loads(m)["duration_ms"] >= 0
        for m in messages
    )


def test_dashboard_pages(app):
    result = app.test_cli_runner().invoke(
        args=["seed-demo", "--sample-bookings"], input=PASSWORD + "\n" + PASSWORD + "\n"
    )
    assert result.exit_code == 0, result.exception
    signup(app, "ADMIN", "boss")
    admin = login(app, "boss")
    for c, url in [
        (admin, "/admin"),
        (login(app, "guest1"), "/dashboard"),
        (login(app, "studio1"), "/dashboard"),
    ]:
        first = c.get(url).text
        assert "bound method" not in first and "<h2>24</h2>" in first
        second = c.get(url + "?page=2").text
        ids = lambda h: set(
            re.findall('class="line row booking" href="/bookings/([^"]+)"', h)
        )
        assert len(ids(first)) == len(ids(second)) == 10
        assert not ids(first) & ids(second)
        assert len(ids(c.get(url + "?status=COMPLETED").text)) == 8
    assert "Page 2 of 3" in admin.get("/admin?accounts=2").text
    assert "studio1@example.com" in admin.get("/admin?user=studio1%40").text


def test_database_outage_is_safe(app, monkeypatch):
    from botocore.exceptions import EndpointConnectionError

    signup(app, "CLIENT", "pat")
    c = login(app, "pat")
    monkeypatch.setattr(
        app.db,
        "get",
        Mock(side_effect=EndpointConnectionError(endpoint_url="private-db")),
    )
    response = c.get("/dashboard")
    assert response.status_code == 503
    assert "private-db" not in response.text
    assert response.json["request_id"] == response.headers["X-Request-ID"]


def test_cookie_expiration_and_local_guard(app):
    from datetime import timedelta

    from app import create_app

    signup(app, "CLIENT", "pat")
    client = login(app, "pat")
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(seconds=-1)
    assert client.get("/dashboard").status_code == 302
    with pytest.raises(RuntimeError, match="Local mode"):
        create_app(
            {
                "DYNAMODB_ENDPOINT_URL": "http://localhost:8000",
                "NOTIFICATION_BACKEND": "sns",
            }
        )


def test_worker_crash_recovery_and_obsolete_reminder(app):
    b = {"id": d.uid(), "kind": "BOOKING", "status": "CANCELLED"}
    app.notify.mode = "sns"
    outbox.commit(app.db, app.notify, b, "reminder")
    item = app.db.query("OUTBOX")[0]
    item.update(state="leased", due="2099")
    app.db.save(item)
    assert outbox.process(app.db, app.notify, 10) == 0
    item["due"] = "2000"
    app.db.save(item)
    app.notify.mode = "test"
    assert outbox.process(app.db, app.notify, 10) == 1
    assert app.db.get(item["id"])["state"] == "obsolete"
    assert not app.notify.events


def test_aws_mode_configuration_is_offline(monkeypatch):
    from app import create_app

    store = Mock()
    monkeypatch.setattr("app.Store", store)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app({"SECRET_KEY": "short", "DYNAMODB_ENDPOINT_URL": ""})
    aws = create_app(
        {
            "SECRET_KEY": d.uid(),
            "DYNAMODB_ENDPOINT_URL": "",
            "CLOUDWATCH_GROUP": "",
            "NOTIFICATION_BACKEND": "console",
        }
    )
    assert aws.config["SESSION_COOKIE_SECURE"]
    store.assert_called_once()


def test_transaction_failure_outbox_collision(app, market):
    _, _, _, studio, user = market
    bid = d.uid()
    db = app.db
    db.save({"id": f"event:{bid}:requested", "kind": "DELIVERED"})
    with pytest.raises(Conflict):
        d.reserve(
            db, app.notify, studio, user, d.quote(studio, user, details(studio)), bid
        )
    assert not db.get(bid)
    assert len(d.available(db.get(studio["id"]))) == 2
    assert not app.notify.events
