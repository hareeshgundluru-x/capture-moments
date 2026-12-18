from functools import wraps

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    request,
    session,
    url_for,
)
from flask import current_app as app
from flask import render_template as page
from flask_login import current_user, login_required, login_user, logout_user
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug.security import check_password_hash

from . import User, lists
from . import domain as d
from .events import log
from .outbox import history
from .store import Conflict

web = Blueprint("web", __name__)


def role(kind):
    def decorate(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.data["kind"] != kind:
                abort(403)
            return fn(*args, **kwargs)

        return wrapped

    return decorate


@web.get("/health")
def health():
    app.db.get("health")
    return {"status": "ok"}


@web.get("/")
def home():
    return page("home.html", rows=d.discover(app.db, {})[:3])


@web.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        kind = f.get("role")
        if kind not in d.ROLES[:2]:
            abort(403)
        d.register(
            app.db,
            d.field(f, "name"),
            d.field(f, "email", 254),
            f.get("password", ""),
            kind,
        )
        log.info("auth.registered")
        flash(
            "Application received. An administrator must approve your studio before login."
            if kind == "PHOTOGRAPHER"
            else "Your account is ready. Please sign in."
        )
        return redirect("/login")
    return page("auth.html", signup=True)


@web.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        key = d.email_key(request.form.get("email", ""))
        user = app.db.get(app.db.get(key).get("user", "missing"))
        if not user.get("active") or not check_password_hash(
            user["hash"], request.form.get("password", "")
        ):
            log.warning("auth.denied")
            return page(
                "auth.html", error="Check your credentials and account approval."
            ), 401
        session.clear()
        session.permanent = True
        login_user(User(user))
        log.info("auth.login")
        return redirect("/dashboard")
    return page("auth.html")


@web.post("/logout")
@login_required
def logout():
    user = current_user.data
    user["session"] = d.uid()
    app.db.save(user)
    logout_user()
    session.clear()
    log.info("auth.logout")
    return redirect("/")


@web.route("/account", methods=["GET", "POST"])
@login_required
def account():
    u = current_user.data
    if request.method == "POST":
        f = request.form
        if f.get("action") == "password":
            d.require(
                check_password_hash(u["hash"], f.get("current", "")),
                "Incorrect current password.",
            )
            u.update(hash=d.password(f.get("password", "")), session=d.uid())
        elif f.get("action") == "profile":
            if u["kind"] != "PHOTOGRAPHER":
                abort(403)
            d.profile(u, f)
        else:
            u["name"] = d.field(f, "name", 70)
        app.db.save(u)
        login_user(User(u))
        flash("Changes saved.")
        return redirect("/account")
    return page("account.html", u=u)


@web.get("/photographers")
def browse():
    rows = d.discover(app.db, request.args)
    n = d.number(request.args.get("page", 1), 10000, 1)
    params = {
        k: v
        for k, v in request.args.items()
        if k in ("q", "category", "min", "max", "available", "sort")
    }
    return page(
        "browse.html",
        rows=rows[(n - 1) * 6 : n * 6],
        total=len(rows),
        n=n,
        params=params,
    )


def artist(pid):
    u = app.db.get(pid)
    if not d.visible(u):
        abort(404)
    return u


@web.get("/photographers/<pid>")
def detail(pid):
    return page("detail.html", p=artist(pid))


@web.post("/photographers/<pid>/request")
@role("CLIENT")
def book(pid):
    user = current_user.data
    f = request.form
    signer = URLSafeTimedSerializer(app.secret_key, salt="booking-review-v2")
    if "proof" not in f:
        b = d.quote(artist(pid), user, f)
        proof = {k: str(v) for k, v in b.items()}
        return page("review.html", b=b, token=signer.dumps([d.uid(), proof]))
    try:
        bid, proof = signer.loads(f["proof"], max_age=900)
    except BadData:
        abort(400)
    if proof["client"] != user["id"] or proof["artist"] != pid:
        abort(403)
    u = app.db.get(pid)
    previous = app.db.get(bid)
    if previous:
        return redirect("/bookings/" + bid)
    b = d.quote(u, user, f)
    d.require(
        proof == {k: str(v) for k, v in b.items()},
        "Details changed. Review the session again.",
    )
    try:
        d.reserve(app.db, app.notify, u, user, b, bid)
    except Conflict:
        if app.db.get(bid):
            return redirect("/bookings/" + bid)
        raise
    flash("Request sent. Awaiting photographer confirmation.")
    return redirect("/bookings/" + b["id"])


@web.route("/schedule", methods=["GET", "POST"])
@role("PHOTOGRAPHER")
def schedule():
    u = current_user.data
    if request.method == "POST":
        d.schedule(u, request.form, app.config["APP_TIMEZONE"])
        app.db.save(u)
        flash("Calendar updated.")
        return redirect("/schedule")
    return page("schedule.html", u=u)


@web.get("/dashboard")
@login_required
def dashboard():
    u = current_user.data
    if u["kind"] == "ADMIN":
        return redirect("/admin")
    return board(u)


def board(u, **extra):
    def link(name, n):
        args = {
            k: v
            for k, v in request.args.items()
            if k in {"page", "accounts", "q", "status", "user"}
        }
        args[name] = n
        return url_for(
            request.endpoint,
            _anchor="accounts" if name == "accounts" else "history",
            **args,
        )

    return page(
        "dashboard.html",
        u=u,
        link=link,
        size=lists.PAGE_SIZE,
        **lists.bookings(app.db, u, request.args),
        **extra,
    )


def booking(bid):
    b = app.db.get(bid)
    user = current_user.data
    if b.get("kind") != "BOOKING":
        abort(404)
    if user["kind"] != "ADMIN" and user["id"] not in (b["client"], b["artist"]):
        abort(403)
    return b


@web.route("/bookings/<bid>", methods=["GET", "POST"])
@login_required
def booking_detail(bid):
    b = booking(bid)
    u = current_user.data
    if request.method == "POST":
        d.transition(app.db, app.notify, b, u, request.form.get("status"))
        flash("Booking updated.")
        return redirect(request.path)
    contact = None
    if b["status"] == "CONFIRMED":
        contact = app.db.get(
            b["client"] if u["kind"] == "PHOTOGRAPHER" else b["artist"]
        )["email"]
    events = history(app.db, bid) if u["kind"] == "ADMIN" else []
    return page("booking.html", b=b, u=u, contact=contact, events=events)


@web.get("/admin")
@role("ADMIN")
def admin():
    return board(
        current_user.data,
        **lists.accounts(app.db, request.args),
        audit=app.db.query("AUDIT", limit=30),
    )


@web.post("/admin/users/<ident>")
@role("ADMIN")
def manage(ident):
    u = app.db.get(ident)
    if u.get("kind") not in d.ROLES[:2]:
        abort(404)
    state = request.form.get("state")
    d.require(
        state in ("activate", "suspend") and u["active"] != (state == "activate"),
        "Account state changed.",
    )
    u.update(active=state == "activate", suspended=state == "suspend", session=d.uid())
    app.db.save(u, d.audit(current_user.data, ident, state), guards=[current_user.data])
    flash("Account updated.")
    return redirect("/admin#accounts")


@web.post("/bookings/<bid>/review")
@role("CLIENT")
def leave_review(bid):
    d.review(app.db, booking(bid), current_user.data, request.form)
    flash("Thank you for reviewing your session.")
    return redirect("/bookings/" + bid)
