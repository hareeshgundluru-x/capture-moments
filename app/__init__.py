import os
import secrets
from datetime import datetime, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo

import click
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from flask import Flask, g, render_template, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager, UserMixin
from flask_wtf import CSRFProtect
from werkzeug.exceptions import HTTPException

from . import outbox
from .domain import CATEGORIES, ValidationError, actions, available, register
from .events import Notifications, configure, log
from .store import Conflict, Store, uid


class User(UserMixin):
    def __init__(self, data):
        self.data = data

    def get_id(self):
        return self.data["id"] + "." + self.data["session"]


def create_app(config=None):
    load_dotenv()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=None,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_REFRESH_EACH_REQUEST=False,
        NOTIFICATION_MAX_ATTEMPTS=5,
        NOTIFICATION_RETRY_SECONDS=30,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=False,
        MAX_CONTENT_LENGTH=65536,
        APP_TIMEZONE="Asia/Kolkata",
        AWS_DEFAULT_REGION="ap-south-1",
        DYNAMODB_ENDPOINT_URL="http://localhost:8000",
        DYNAMODB_TABLE_PREFIX="capture_moments_dev",
        NOTIFICATION_BACKEND="console",
        SNS_TOPIC_ARN="",
        CLOUDWATCH_GROUP="",
        LOG_LEVEL="INFO",
        RATELIMIT_STORAGE_URI="memory://",
    )
    for key in list(app.config):
        if key in os.environ and key in [
            "SECRET_KEY",
            "NOTIFICATION_MAX_ATTEMPTS",
            "NOTIFICATION_RETRY_SECONDS",
            "APP_TIMEZONE",
            "AWS_DEFAULT_REGION",
            "DYNAMODB_ENDPOINT_URL",
            "DYNAMODB_TABLE_PREFIX",
            "NOTIFICATION_BACKEND",
            "SNS_TOPIC_ARN",
            "CLOUDWATCH_GROUP",
            "LOG_LEVEL",
            "RATELIMIT_STORAGE_URI",
        ]:
            app.config[key] = os.environ[key]
    app.config["SESSION_COOKIE_SECURE"] = (
        os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )
    app.config.update(config or {})
    c = app.config
    if not c["SECRET_KEY"] or c["SECRET_KEY"].startswith("replace-"):
        if not c["DYNAMODB_ENDPOINT_URL"]:
            raise RuntimeError("Set SECRET_KEY")
        c["SECRET_KEY"] = secrets.token_hex(32)
    if c["DYNAMODB_ENDPOINT_URL"] and (
        c["NOTIFICATION_BACKEND"] == "sns" or c["CLOUDWATCH_GROUP"]
    ):
        raise RuntimeError("Local mode cannot use AWS notifications or logging")
    if not c["DYNAMODB_ENDPOINT_URL"]:
        c["SESSION_COOKIE_SECURE"] = True
    zone = ZoneInfo(c["APP_TIMEZONE"])
    if not c["DYNAMODB_ENDPOINT_URL"] and len(c["SECRET_KEY"]) < 32:
        raise RuntimeError("Use a random SECRET_KEY of at least 32 characters")
    configure(c)
    db = app.db = Store(c)
    app.notify = Notifications(c)

    @app.before_request
    def identify():
        g.rid = uid()
        g.started = perf_counter()

    CSRFProtect(app)
    manager = LoginManager(app)
    manager.login_view = "web.login"

    @manager.user_loader
    def load(key):
        ident, _, token = key.partition(".")
        u = db.get(ident)
        if u.get("active") and u["session"] == token:
            return User(u)

    from .web import web

    app.register_blueprint(web)
    limiter = app.limiter = Limiter(key_func=get_remote_address, app=app)
    for endpoint, limit in [
        ("web.login", "6 per minute"),
        ("web.register", "10 per minute"),
    ]:
        app.view_functions[endpoint] = limiter.limit(limit, methods=["POST"])(
            app.view_functions[endpoint]
        )
    app.jinja_env.globals.update(
        categories=CATEGORIES, actions=actions, available=available, zone=zone.key
    )
    app.jinja_env.filters["local"] = lambda value, fmt="%d %b %Y · %H:%M": (
        datetime.fromisoformat(value).astimezone(zone).strftime(fmt)
    )

    @app.after_request
    def finish(response):
        response.headers.update(
            {
                "X-Request-ID": g.rid,
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' https:; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
            }
        )
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        log.info(
            "http %s %s",
            request.method,
            request.endpoint,
            extra={
                "status": response.status_code,
                "duration_ms": round((perf_counter() - g.started) * 1000, 2),
            },
        )
        return response

    @app.errorhandler(Exception)
    def error(e):
        code = 500
        msg = "Please try again later."
        if isinstance(e, HTTPException):
            code, msg = e.code, e.description
        elif isinstance(e, (ValidationError, Conflict)):
            code, msg = (409 if isinstance(e, Conflict) else 400), str(e)
        else:
            if isinstance(e, (BotoCoreError, ClientError)):
                # Avoid re-entering Flask-Login's database loader in the error page.
                log.exception("database.error")
                return {
                    "error": "Database temporarily unavailable",
                    "request_id": g.rid,
                }, 503
            log.exception("application.error")
        return render_template("error.html", code=code, msg=msg), code

    @app.cli.command("init-db")
    def init_db():
        db.init()
        click.echo("Database ready")

    @app.cli.command("create-admin")
    @click.argument("email")
    @click.password_option()
    def admin(email, password):
        register(db, "Administrator", email, password, "ADMIN")
        click.echo("Admin created")

    @app.cli.command("seed-demo")
    @click.password_option()
    @click.option(
        "--reset-passwords",
        is_flag=True,
        help="Rotate passwords for existing local demo studios.",
    )
    @click.option("--sample-bookings", is_flag=True)
    def seed_demo(password, reset_passwords, sample_bookings):
        from .seed import seed

        if not c["DYNAMODB_ENDPOINT_URL"]:
            raise click.ClickException("Local only")
        seed(db, password, zone, reset_passwords)
        if sample_bookings:
            from .seed import seed_history

            seed_history(db, password)
        click.echo("Demo studios ready")

    @app.cli.command("expire-requests")
    def expire():
        from .domain import expire_requests

        click.echo(f"Expired {expire_requests(db, app.notify)} requests")

    @app.cli.command("reminders")
    def reminders():
        from datetime import UTC, timedelta

        for b in db.iter_rows("BOOKING"):
            if (
                b["status"] == "CONFIRMED"
                and timedelta(0)
                < datetime.fromisoformat(b["start"]) - datetime.now(UTC)
                <= timedelta(days=1)
                and not b.get("reminded")
            ):
                b["reminded"] = True
                try:
                    outbox.commit(db, app.notify, b, "reminder")
                except Conflict:
                    log.info("reminder.changed")

    @app.cli.command("process-notifications")
    @click.option("--limit", type=click.IntRange(1, 1000), default=100)
    def notifications(limit):
        click.echo(f"Processed {outbox.process(db, app.notify, limit)} events")

    @app.cli.command("notification-history")
    @click.argument("booking_id")
    def notification_history(booking_id):
        for row in outbox.history(db, booking_id):
            click.echo(f"{row['event']} {row['state']} {row['history']}")

    return app
