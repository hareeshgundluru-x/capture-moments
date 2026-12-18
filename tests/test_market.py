import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

import pytest
from werkzeug.security import check_password_hash

from app import create_app
from app import domain as d
from app.events import Notifications
from app.store import Conflict

PASSWORD = uuid4().hex
DAY = (date.today() + timedelta(days=5)).isoformat()
HOURS = {"day": DAY, "start": "10:00", "end": "12:00", "weeks": "2"}
PROFILE = {
    "action": "profile",
    "categories": ["Wedding", "Travel"],
    "bio": "Studio",
    "location": "Delhi",
    "experience": "5",
    "portfolio": "/static/1.jpg",
    "avatar": "/static/10.jpg",
    "package1": "Basic",
    "price1": "4500",
}


@pytest.fixture
def app():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": uuid4().hex,
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": False,
            "NOTIFICATION_BACKEND": "test",
            "CLOUDWATCH_GROUP": "",
            "SESSION_COOKIE_SECURE": False,
            "DYNAMODB_ENDPOINT_URL": "http://127.0.0.1:8000",
            "DYNAMODB_TABLE_PREFIX": "test_" + uuid4().hex,
        }
    )
    db = app.db
    db.init()
    try:
        yield app
    finally:
        db.db.delete_table(TableName=db.table)


def signup(app, role, name):
    return d.register(app.db, name, name + "@example.com", PASSWORD, role)


def login(app, name):
    c = app.test_client()
    assert (
        c.post(
            "/login", data={"email": name + "@example.com", "password": PASSWORD}
        ).status_code
        == 302
    )
    return c


@pytest.fixture
def market(app):
    signup(app, "ADMIN", "boss")
    p = signup(app, "PHOTOGRAPHER", "studio")
    client = signup(app, "CLIENT", "pat")
    a = login(app, "boss")
    assert (
        a.post("/admin/users/" + p["id"], data={"state": "activate"}).status_code == 302
    )
    s = login(app, "studio")
    for url, data in [("/account", PROFILE), ("/schedule", HOURS)]:
        assert s.post(url, data=data, follow_redirects=True).status_code == 200
    return a, s, login(app, "pat"), app.db.get(p["id"]), client


def details(p):
    return {
        "start": min(p["slots"]),
        "package": "1",
        "event": "Wedding",
        "location": "Town",
        "notes": "Outdoor",
    }


def request_booking(c, p):
    path = "/photographers/" + p["id"] + "/request"
    f = details(p)
    r = c.post(path, data=f)
    assert r.status_code == 200
    f["proof"] = re.search('name="proof" value="([^"]+)"', r.text)[1]
    r = c.post(path, data=f)
    assert r.status_code == 302
    assert c.get(r.location).status_code == 200
    return r.location


def test_registration(app):
    c = app.test_client()
    f = {
        "role": "CLIENT",
        "name": "Test",
        "email": "Test@example.com",
        "password": PASSWORD,
    }
    assert c.post("/register", data=f).status_code == 302
    u = app.db.query("CLIENT")[0]
    assert check_password_hash(u["hash"], PASSWORD) and u["hash"] != PASSWORD
    assert (
        c.post("/register", data=dict(f, email="test@example.com")).status_code == 409
    )
    assert len(app.db.query("CLIENT")) == 1
    assert c.post("/register", data=dict(f, role="ADMIN")).status_code == 403
    assert c.post("/register", data=dict(f, email="bad")).status_code == 400
    assert c.post("/login", data=dict(f, password="invalid")).status_code == 401
    c = login(app, "test")
    assert c.post("/logout").status_code == 302
    assert c.get("/dashboard").status_code == 302


def test_csrf_and_cookies(app):
    app.config["WTF_CSRF_ENABLED"] = True
    c = app.test_client()
    assert c.post("/login").status_code == 400
    r = c.get("/login")
    assert (
        "HttpOnly" in r.headers["Set-Cookie"]
        and "SameSite=Lax" in r.headers["Set-Cookie"]
    )
    token = re.search('name="csrf_token" value="([^"]+)"', r.text)[1]
    assert (
        c.post(
            "/login", data={"csrf_token": token, "email": "no@example.com"}
        ).status_code
        == 401
    )


def test_roles(market, app):
    a, s, c, p, _ = market
    for path in ["/admin", "/schedule"]:
        assert c.get(path).status_code == 403
    assert s.get("/admin").status_code == 403
    assert c.post("/account", data=PROFILE).status_code == 403
    assert s.post("/admin/users/" + p["id"]).status_code == 403
    assert s.post("/photographers/" + p["id"] + "/request").status_code == 403
    assert a.get("/admin").status_code == 200
    assert (
        a.post("/admin/users/" + p["id"], data={"state": "suspend"}).status_code == 302
    )
    assert s.get("/account").status_code == 302
    assert c.get("/photographers/" + p["id"]).status_code == 404
    assert len(app.db.query("AUDIT")) == 2


def test_discover(market):
    _a, s, c, p, _ = market
    for path in [
        "/",
        "/health",
        "/register",
        "/photographers/" + p["id"],
        "/account",
        "/dashboard",
        "/photographers?q=delhi&category=Wedding&max=4500&available=on",
    ]:
        r = c.get(path)
        assert r.status_code == 200
    assert p["id"] in r.text
    for q in ["q=london", "category=Portrait", "min=5000", "max=3000", "page=2"]:
        assert p["id"] not in c.get("/photographers?" + q).text
    assert c.get("/photographers?min=-100").status_code == 400
    assert (
        s.post("/account", data=dict(PROFILE, avatar="javascript:alert(1)")).status_code
        == 400
    )
    assert s.get("/dashboard").status_code == 200


@pytest.mark.parametrize(
    "change",
    [
        {"day": "1990-01-01"},
        {"start": "13:00"},
        {"day": "invalid"},
        {"start": "11:00", "end": "15:00"},
        {"weeks": "99"},
    ],
)
def test_invalid_hours(change):
    u = {"slots": {}, "blocked": []}
    d.schedule(u, HOURS, "UTC")
    with pytest.raises(ValueError):
        d.schedule(u, dict(HOURS, **change), "UTC")


def test_dst():
    for day, hour in [("2028-03-12", "02:30"), ("2028-11-05", "01:30")]:
        with pytest.raises(ValueError):
            d.local_time(day, hour, "America/New_York")


def test_booking_lifecycle(market, app):
    a, s, c, p, _ = market
    path = request_booking(c, p)
    assert "Notification history" in a.get(path).text
    assert "Notification history" not in c.get(path).text
    for actor in [c, s, a]:
        assert path in actor.get("/dashboard", follow_redirects=True).text
    assert c.post(path, data={"status": "CONFIRMED"}).status_code == 400
    assert s.post(path, data={"status": "CONFIRMED"}).status_code == 302
    assert "studio@example.com" in c.get(path).text
    assert s.post(path, data={"status": "COMPLETED"}).status_code == 400
    assert (
        c.post("/photographers/" + p["id"] + "/request", data=details(p)).status_code
        == 400
    )
    assert (
        s.post(
            "/schedule", data={"action": "remove", "start": min(p["slots"])}
        ).status_code
        == 400
    )
    assert c.post(path, data={"status": "CANCELLED"}).status_code == 302
    assert c.post(path, data={"status": "CANCELLED"}).status_code == 400
    path = request_booking(c, p)
    assert s.post(path, data={"status": "REJECTED"}).status_code == 302
    assert min(p["slots"]) in d.available(app.db.get(p["id"]))
    assert [e.split()[0] for e in app.notify.events] == [
        "booking.requested",
        "booking.confirmed",
        "booking.cancelled",
        "booking.requested",
        "booking.rejected",
    ]


def test_ownership_and_admin(market, app):
    a, _s, c, p, _ = market
    path = request_booking(c, p)
    signup(app, "CLIENT", "other")
    other = login(app, "other")
    assert other.get(path).status_code == 403
    assert other.post(path, data={"status": "CANCELLED"}).status_code == 403
    rival = signup(app, "PHOTOGRAPHER", "rival")
    a.post("/admin/users/" + rival["id"], data={"state": "activate"})
    r = login(app, "rival")
    assert r.post(path, data={"status": "CONFIRMED"}).status_code == 403
    assert (
        r.post(
            "/account", data=dict(PROFILE, id=p["id"], location="Mumbai")
        ).status_code
        == 302
    )
    assert app.db.get(p["id"])["location"] == "Delhi"
    assert a.post(path, data={"status": "CANCELLED"}).status_code == 302
    assert "CANCELLED" in c.get(path).text


def test_block_and_invalid_booking(market, app):
    _a, s, c, p, _ = market
    url = "/photographers/" + p["id"] + "/request"
    for changes in [
        {"start": "invalid"},
        {"event": "Other"},
        {"location": ""},
        {"package": "5"},
        {"proof": "bad"},
    ]:
        assert c.post(url, data=dict(details(p), **changes)).status_code == 400
    assert s.post("/schedule", data={"action": "block", "day": DAY}).status_code == 302
    assert c.post(url, data=details(p)).status_code == 400
    assert not app.db.query("BOOKING")


def test_concurrent_reservations(app, market):
    _, _, _, p, client = market
    other = signup(app, "CLIENT", "other")
    barrier = Barrier(2)

    def run(user):
        u = app.db.get(p["id"])
        b = d.quote(u, user, details(p))
        barrier.wait(timeout=10)
        try:
            return d.reserve(app.db, app.notify, u, user, b)["id"]
        except Conflict:
            return None

    with ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(run, [client, other]))
    assert ids.count(None) == 1
    assert len(app.db.query("BOOKING")) == 1
    assert app.db.get(p["id"])["slots"][min(p["slots"])]["held"] == next(
        filter(bool, ids)
    )
    assert len(app.notify.events) == 1


def test_password_rotation(app):
    signup(app, "CLIENT", "pat")
    c = login(app, "pat")
    other = login(app, "pat")
    assert (
        c.post(
            "/account",
            data={"action": "password", "current": PASSWORD, "password": uuid4().hex},
        ).status_code
        == 302
    )
    assert other.get("/account").status_code == 302
    assert c.get("/account").status_code == 200


def test_notifications(monkeypatch, caplog):
    sns = Mock()
    factory = Mock(return_value=sns)
    monkeypatch.setattr("app.events.boto3.client", factory)
    b = {"id": "sample"}
    Notifications({"NOTIFICATION_BACKEND": "console"}).send(b, "requested")
    factory.assert_not_called()
    topic = "arn:aws:sns:ap-south-1:123456789012:demo"
    adapter = Notifications(
        {
            "NOTIFICATION_BACKEND": "sns",
            "SNS_TOPIC_ARN": topic,
            "AWS_DEFAULT_REGION": "ap-south-1",
        }
    )
    adapter.send(b, "confirmed")
    sns.publish.assert_called_once_with(
        TopicArn=topic, Message="booking.confirmed sample"
    )
    sns.publish.side_effect = RuntimeError()
    adapter.send(b, "cancelled")
    assert "notification.failed" in caplog.text


def test_completion_review_and_reminder(market, app, monkeypatch):
    from datetime import UTC, datetime

    _, studio, c, p, _ = market
    path = request_booking(c, p)
    assert studio.post(path, data={"status": "CONFIRMED"}).status_code == 302
    # Move the service clock past the booked session.
    monkeypatch.setattr(d, "now", lambda: "2099-01-01T00:00:00+00:00")
    assert studio.post(path, data={"status": "COMPLETED"}).status_code == 302
    f = {"stars": "4", "review": "Excellent experience"}
    assert c.post(path + "/review", data=f).status_code == 302
    assert c.post(path + "/review", data=f).status_code == 400
    assert "Excellent experience" in c.get("/photographers/" + p["id"]).text
    app.db.save(
        {
            "id": d.uid(),
            "kind": "BOOKING",
            "status": "CONFIRMED",
            "start": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        }
    )
    for _ in range(2):
        assert app.test_cli_runner().invoke(args=["reminders"]).exit_code == 0
    assert sum("reminder" in e for e in app.notify.events) == 1


def test_cli(app):
    cli = app.test_cli_runner()
    for args in [
        ["init-db"],
        ["create-admin", "boss@example.com"],
        ["seed-demo"],
        ["seed-demo"],
    ]:
        result = cli.invoke(args=args, input=PASSWORD + "\n" + PASSWORD + "\n")
        assert result.exit_code == 0, result.exception
    assert len(app.db.query("PHOTOGRAPHER")) == 9
    assert login(app, "boss").get("/admin").status_code == 200
    studio = login(app, "studio1")
    assert studio.get("/schedule").status_code == 200
    new = uuid4().hex
    assert (
        cli.invoke(
            args=["seed-demo", "--reset-passwords"], input=new + "\n" + new + "\n"
        ).exit_code
        == 0
    )
    assert studio.get("/schedule").status_code == 302
    assert (
        app.test_client()
        .post("/login", data={"email": "studio1@example.com", "password": new})
        .status_code
        == 302
    )


def test_rate_limit(app):
    limited = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "DYNAMODB_TABLE_PREFIX": app.db.table.removesuffix("_market"),
            "DYNAMODB_ENDPOINT_URL": "http://127.0.0.1:8000",
            "CLOUDWATCH_GROUP": "",
            "NOTIFICATION_BACKEND": "test",
            "RATELIMIT_STORAGE_URI": "memory://",
        }
    )
    c = limited.test_client()
    codes = [
        c.post("/login", data={"email": "unknown@example.com"}).status_code
        for _ in range(7)
    ]
    assert codes == [401] * 6 + [429]


def test_cloudwatch_configuration(monkeypatch):
    import logging

    from app.events import configure, log

    handler = logging.NullHandler()
    factory = Mock(return_value=handler)
    client = Mock()
    monkeypatch.setattr("app.events.watchtower.CloudWatchLogHandler", factory)
    monkeypatch.setattr("app.events.boto3.client", client)
    configure(
        {
            "CLOUDWATCH_GROUP": "/capture-moments/prod",
            "AWS_DEFAULT_REGION": "ap-south-1",
            "LOG_LEVEL": "INFO",
        }
    )
    client.assert_called_once_with("logs", region_name="ap-south-1")
    factory.assert_called_once_with(
        log_group_name="/capture-moments/prod",
        create_log_group=False,
        boto3_client=client.return_value,
    )
    assert handler in log.handlers
    log.removeHandler(handler)


def test_stale_schedule_and_quote(market, app):
    _, s, c, p, _ = market
    path = "/photographers/" + p["id"] + "/request"
    f = details(p)
    r = c.post(path, data=f)
    f["proof"] = re.search('name="proof" value="([^"]+)"', r.text)[1]
    assert s.post("/account", data=dict(PROFILE, price1="5200")).status_code == 302
    assert c.post(path, data=f).status_code == 400
    assert not app.db.query("BOOKING")
    request_booking(c, p)
    d.schedule(p, {"action": "remove", "start": min(p["slots"])}, "UTC")
    with pytest.raises(Conflict):
        app.db.save(p)
    assert app.db.get(p["id"])["slots"][f["start"]]["held"]
